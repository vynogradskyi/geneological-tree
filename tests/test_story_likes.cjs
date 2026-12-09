// TC-UNIT-STORY-LIKES (STORY-038): the plural names of the counter in four languages, every caption of the screen in the dictionaries, and the
// no-storage / no-HTML rules of web/story-likes.js. Synthetic data only. The screen itself is checked by tests/test_story_likes_e2e.py.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const root=path.join(__dirname,'..'),read=file=>fs.readFileSync(path.join(root,file),'utf8');
const dictionaries=Object.fromEntries(['pl','ru','en','uk'].map(lang=>[lang,JSON.parse(read(`locales/${lang}.json`))]));

{  // the accessible name of the counter: the plural form of the language, 0 too
 const box={window:{GenealogyI18n:{language:'pl',t:(key,values)=>(dictionaries[box.window.GenealogyI18n.language][key]??key).replace(/\{(\w+)\}/g,(match,name)=>values?.[name]??match)}},document:{},Intl};
 vm.createContext(box);vm.runInContext(read('web/story-likes.js'),box);
 const L=box.window.GenealogyStoryLikes;
 const expected={
  pl:{0:'0 polubień',1:'1 polubienie',2:'2 polubienia',5:'5 polubień',12:'12 polubień',22:'22 polubienia',100:'100 polubień'},
  ru:{0:'0 лайков',1:'1 лайк',2:'2 лайка',5:'5 лайков',11:'11 лайков',21:'21 лайк',22:'22 лайка'},
  en:{0:'0 likes',1:'1 like',2:'2 likes',200:'200 likes'},
  uk:{0:'0 вподобань',1:'1 вподобання',2:'2 вподобання',5:'5 вподобань',11:'11 вподобань',21:'21 вподобання',22:'22 вподобання'}};
 for(const [lang,cases] of Object.entries(expected)){box.window.GenealogyI18n.language=lang;for(const [count,text] of Object.entries(cases))assert.equal(L.countLabel(Number(count)),text,`${lang} ${count}`);}
}
{  // every caption of the screen is in the dictionaries of the four languages, written the same way in Polish (the key), and translated
 const code=read('web/story-likes.js')+read('web/family-stories.js'),keys=new Set();
 for(const match of code.matchAll(/\bt\(\s*'((?:[^'\\]|\\.)*)'/g))keys.add(match[1].replace(/\\'/g,"'"));
 const table=code.match(/const FAILURES = \{([\s\S]*?)\n  \};/)[1];
 for(const line of table.matchAll(/:\s*'((?:[^'\\]|\\.)*)'/g))keys.add(line[1]);
 for(const form of ['one','few','many','other']){keys.add(`like.${form}`);keys.add(`liker.anon.${form}`);}
 assert.ok(keys.size>=20,`found ${keys.size} captions`);
 for(const key of keys){
  assert.ok(Object.hasOwn(dictionaries.pl,key),`missing in pl: ${key}`);
  if(!/^like/.test(key))assert.equal(dictionaries.pl[key],key,`pl differs from its key: ${key}`);
  for(const lang of ['ru','en','uk']){
   assert.ok(typeof dictionaries[lang][key]==='string'&&dictionaries[lang][key].trim(),`missing in ${lang}: ${key}`);
   assert.deepEqual([...dictionaries.pl[key].matchAll(/\{(\w+)\}/g)].map(m=>m[1]).sort(),[...dictionaries[lang][key].matchAll(/\{(\w+)\}/g)].map(m=>m[1]).sort(),`placeholders of ${lang}: ${key}`);
  }
 }
 for(const key of ['Lubię to','likers.and','{a} i jeszcze {n}','{a}, {b} i jeszcze {n}','Polubienia ({value})','Twoje polubienie','Brak sieci — polubienie nie zostało zmienione.'])for(const lang of ['ru','en','uk'])assert.notEqual(dictionaries[lang][key],dictionaries.pl[key],`${lang} is still Polish: ${key}`);
 // the line of the likers: the templates carry the names and the number the way each language says it
 assert.equal(dictionaries.pl['{a}, {b} i jeszcze {n}'],'{a}, {b} i jeszcze {n}');assert.equal(dictionaries.ru['{a}, {b} i jeszcze {n}'],'{a}, {b} и ещё {n}');
 assert.equal(dictionaries.en['{a}, {b} i jeszcze {n}'],'{a}, {b} and {n} more');assert.equal(dictionaries.uk['{a}, {b} i jeszcze {n}'],'{a}, {b} та ще {n}');
 // a key with placeholders is read by the translator of the page as a pattern of ANY text: those of the line are not such patterns
 for(const key of Object.keys(dictionaries.pl))assert.ok(!/^\{\w+\} \S{1,3} \{\w+\}$/.test(key),`a key that matches any two words: ${key}`);  // «{a} i {b}» would
}
{  // nothing of a like goes to a storage of the browser, no global holds one, and nothing of the server is read as HTML
 const code=read('web/story-likes.js').replace(/\/\*[\s\S]*?\*\//g,'');
 for(const word of ['localStorage','sessionStorage','indexedDB','caches','cookie','innerHTML','outerHTML','insertAdjacentHTML','document.write','eval(','new Function','console.'])assert.ok(!code.includes(word),`story-likes.js uses ${word}`);
 assert.ok(!/window\.\w+\s*=/.test(code.replace(/window\.GenealogyStoryLikes\s*=/,'')),'no other global');
 const forbidden=text=>['localStorage','innerHTML','sessionStorage'].some(word=>text.replace(/\/\*[\s\S]*?\*\//g,'').includes(word));
 assert.equal(forbidden(read('web/story-likes.js')),false);
 assert.equal(forbidden(read('web/story-likes.js').replace("authored(make('span', 'likers-text', text))","Object.assign(make('span'),{innerHTML:text})")),true);
 assert.ok(read('web/story-likes.js').includes("authored(make('span', 'likers-text', text))"),'the names go in through textContent');
}
console.log('Story likes: plural names of the counter in four languages, the captions of the screen and the no-storage rules verified.');
