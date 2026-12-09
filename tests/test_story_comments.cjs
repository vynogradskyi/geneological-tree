// TC-UNIT-STORY-COMMENTS (STORY-037): the rules of writing a comment without a browser — the text, the limit in code points, the request of
// the API, the failure kinds, the accessible name of the counter in four languages, and every caption of the screen in the dictionaries.
// Synthetic text only. The screen itself is checked by tests/test_story_comments_e2e.py.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const root=path.join(__dirname,'..'),read=file=>fs.readFileSync(path.join(root,file),'utf8');
const same=(a,b)=>assert.equal(JSON.stringify(a),JSON.stringify(b));  // objects of the vm context are not reference-equal to ours
const context={window:{},globalThis:{},structuredClone,Intl,document:{}};vm.createContext(context);
vm.runInContext(read('web/story-write.js'),context);
const W=context.window.GenealogyStoryWrite;
const dictionaries=Object.fromEntries(['pl','ru','en','uk'].map(lang=>[lang,JSON.parse(read(`locales/${lang}.json`))]));

{  // the limit: 2000 code points, as the server counts them; the text is trimmed and its line breaks are \n before counting
 assert.equal(W.COMMENT_MAX,2000);
 assert.equal(W.validateComment('Dziękuję!'),null);
 for(const blank of ['','   ','\n\t \r\n','　','   '])assert.equal(W.validateComment(blank),'required',JSON.stringify(blank));  // nothing is sent
 assert.equal(W.validateComment('a'.repeat(2000)),null);assert.equal(W.validateComment('a'.repeat(2001)),'tooLong');
 assert.equal(W.validateComment('😀'.repeat(2000)),null);assert.equal(W.validateComment('😀'.repeat(2001)),'tooLong');  // code points, not UTF-16 units
 assert.equal(W.validateComment('  '+'a'.repeat(2000)+'  \n'),null);  // the ends are trimmed before counting
 assert.equal(W.validateComment('a\r\n'.repeat(1000).trim()),null);  // CRLF counts as one character
 assert.equal(W.validateComment('a\u0000b'),'invalid');assert.equal(W.validateComment('x\ud800y'),'invalid');  // NUL and a lone surrogate cannot be stored
}
{  // what is sent: CRLF and CR become LF, the ends are trimmed, nothing else is changed (markup stays characters)
 assert.equal(W.normalizeComment('  a\r\nb\rc  \n'),'a\nb\nc');
 assert.equal(W.normalizeComment('<b>x</b> &amp; "q"\n\n  y'),'<b>x</b> &amp; "q"\n\n  y');
 same(W.commentRequest({id:'AbCdEfGhIjKlMnOpQrSt',language:'uk',body:' Привіт\r\nсвіт '}),{id:'AbCdEfGhIjKlMnOpQrSt',language:'uk',body:'Привіт\nсвіт'});
 assert.deepEqual(Object.keys(W.commentRequest({id:'x',language:'pl',body:'y',authorUid:'forged'})),['id','language','body']);  // nobody can ask for an author
 const id=W.newId();assert.match(id,/^[A-Za-z0-9]{20}$/);assert.notEqual(id,W.newId());  // a comment id is a story id
}
{  // the failure kinds the screen tells apart
 const kind=(type,code)=>W.failure({type,code}).kind;
 assert.equal(kind('network'),'network');assert.equal(kind('rate','rate_limited'),'rate');assert.equal(kind('server'),'server');assert.equal(kind('auth'),'auth');
 assert.equal(kind('forbidden','forbidden'),'forbidden');assert.equal(kind('forbidden','not_linked'),'not_linked');
 assert.equal(kind('notfound','story_not_found'),'gone');assert.equal(kind('notfound','comment_not_found'),'comment_gone');
 assert.equal(kind('conflict','comment_exists'),'comment_exists');assert.equal(kind('conflict','comments_limit'),'comments_limit');
 assert.equal(kind('conflict','story_exists'),'story_exists');assert.equal(kind('conflict','version_conflict'),'version_conflict');  // the story kinds are as before
 same(W.failure({type:'validation',code:'text_invalid'}),{kind:'field',field:'text'});same(W.failure({type:'toolarge'}),{kind:'field',field:'text'});
 assert.equal(kind('validation','request_invalid'),'invalid');
}
{  // the accessible name of the counter: the plural form of the language, 0 too
 const box={window:{GenealogyI18n:{language:'pl',t:(key,values)=>(dictionaries[box.window.GenealogyI18n.language][key]??key).replace(/\{(\w+)\}/g,(match,name)=>values?.[name]??match)}},document:{},Intl};
 vm.createContext(box);vm.runInContext(read('web/story-comments.js'),box);
 const C=box.window.GenealogyStoryComments;
 const expected={
  pl:{0:'0 komentarzy',1:'1 komentarz',2:'2 komentarze',5:'5 komentarzy',12:'12 komentarzy',22:'22 komentarze',200:'200 komentarzy'},
  ru:{0:'0 комментариев',1:'1 комментарий',2:'2 комментария',5:'5 комментариев',11:'11 комментариев',21:'21 комментарий',22:'22 комментария'},
  en:{0:'0 comments',1:'1 comment',2:'2 comments',200:'200 comments'},
  uk:{0:'0 коментарів',1:'1 коментар',2:'2 коментарі',5:'5 коментарів',11:'11 коментарів',21:'21 коментар',22:'22 коментарі'}};
 for(const [lang,cases] of Object.entries(expected)){box.window.GenealogyI18n.language=lang;for(const [count,text] of Object.entries(cases))assert.equal(C.countLabel(Number(count)),text,`${lang} ${count}`);}
}
{  // every caption of the screen is in the dictionaries of the four languages, written the same way in Polish (the key), and translated
 const code=read('web/story-comments.js')+read('web/family-stories.js'),keys=new Set();
 for(const match of code.matchAll(/\bt\(\s*'((?:[^'\\]|\\.)*)'/g))keys.add(match[1].replace(/\\'/g,"'"));
 const tables=[...code.matchAll(/^\s*(?:const\s+)?(?:FAILURES|FIELD)\s*=\s*\{([\s\S]*?)\n\s*\};/gm)].flatMap(match=>[...match[1].matchAll(/:\s*'((?:[^'\\]|\\.)*)'/g)].map(item=>item[1]));
 for(const text of tables)keys.add(text);
 for(const line of code.matchAll(/(?:gone|network|rate|server):\s*'((?:[^'\\]|\\.)*)'/g))keys.add(line[1]);
 for(const form of ['one','few','many','other'])keys.add(`comment.${form}`);
 assert.ok(keys.size>=25,`found ${keys.size} captions`);
 for(const key of keys){
  assert.ok(Object.hasOwn(dictionaries.pl,key),`missing in pl: ${key}`);
  assert.equal(dictionaries.pl[key],key.startsWith('comment.')?dictionaries.pl[key]:key,`pl differs from its key: ${key}`);
  for(const lang of ['ru','en','uk']){
   assert.ok(typeof dictionaries[lang][key]==='string'&&dictionaries[lang][key].trim(),`missing in ${lang}: ${key}`);
   assert.deepEqual([...key.matchAll(/\{(\w+)\}/g)].map(m=>m[1]).sort(),[...dictionaries[lang][key].matchAll(/\{(\w+)\}/g)].map(m=>m[1]).sort(),`placeholders of ${lang}: ${key}`);
  }
 }
 for(const key of ['Komentarze ({value})','Usunąć komentarz? Nie będzie można go przywrócić.','Wyślij','ty'])for(const lang of ['ru','en','uk'])assert.notEqual(dictionaries[lang][key],key,`${lang} is still Polish: ${key}`);
}
{  // nothing of a comment goes to a storage of the browser, and no global holds one
 const code=read('web/story-comments.js').replace(/\/\*[\s\S]*?\*\//g,'');
 for(const word of ['localStorage','sessionStorage','indexedDB','caches','cookie','innerHTML','outerHTML','insertAdjacentHTML','document.write','eval(','new Function'])assert.ok(!code.includes(word),`story-comments.js uses ${word}`);
 assert.ok(!/window\.\w+\s*=/.test(code.replace(/window\.GenealogyStoryComments\s*=/,'')),'no other global');
}
{  // mutation checks: the rules above must notice a wrong limit, a missing trim, a lost CRLF rule, the raw HTML way and a storage
 const rules=W=>{
  assert.equal(W.validateComment('a'.repeat(2000)),null);assert.equal(W.validateComment('a'.repeat(2001)),'tooLong');
  assert.equal(W.validateComment('😀'.repeat(2000)),null);assert.equal(W.validateComment('   '),'required');
  assert.equal(W.normalizeComment('  a\r\nb  '),'a\nb');assert.equal(W.validateComment('a\u0000'),'invalid');
 };
 const build=(file,from,to)=>{
  const source=read(file);assert.ok(source.includes(from),`the mutation does not apply: ${from}`);
  const box={window:{},globalThis:{},structuredClone,Intl,document:{}};vm.createContext(box);vm.runInContext(source.replace(from,to),box);return box.window.GenealogyStoryWrite;
 };
 rules(W);  // the real code passes
 for(const [from,to] of [['const COMMENT_MAX = 2000','const COMMENT_MAX = 2001'],['const COMMENT_MAX = 2000','const COMMENT_MAX = 1999'],
   ['const normalizeComment = value => lines(value).trim();','const normalizeComment = value => lines(value);'],
   ['const normalizeComment = value => lines(value).trim();','const normalizeComment = value => String(value).trim();'],
   ['if (length(body) > COMMENT_MAX) return','if (body.length > COMMENT_MAX) return'],
   ['return storable(body) ? null : \'invalid\';','return null;']])
  assert.throws(()=>rules(build('web/story-write.js',from,to)),`survived: ${from} -> ${to}`);
 // the screen: a text put in as HTML, or kept in a storage, is noticed by the static rules
 const forbidden=code=>['localStorage','innerHTML','sessionStorage'].some(word=>code.replace(/\/\*[\s\S]*?\*\//g,'').includes(word));
 assert.equal(forbidden(read('web/story-comments.js')),false);
 assert.equal(forbidden(read('web/story-comments.js').replace("make('p', 'comment-text', comment.body)","Object.assign(make('p'),{innerHTML:comment.body})")),true);
 assert.ok(read('web/story-comments.js').includes("make('p', 'comment-text', comment.body)"),'the text of a comment goes in through textContent');
}
console.log('Story comments: limit in code points, the request, failure kinds, plural names of the counter in four languages, the captions and the no-storage rules verified.');
