// TC-UNIT-STORY-WRITE (STORY-033): the rules of writing a family story without a browser — limits, trimming, the request of
// the API, the failure kinds, and the draft on the device (one per account, deleted for everybody else). Synthetic text only.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const root=path.join(__dirname,'..'),read=file=>fs.readFileSync(path.join(root,file),'utf8');
const context={window:{},globalThis:{},structuredClone};vm.createContext(context);
vm.runInContext(read('web/story-write.js'),context);
const W=context.window.GenealogyStoryWrite;
const same=(a,b)=>assert.equal(JSON.stringify(a),JSON.stringify(b));  // objects of the vm context are not reference-equal to ours

{  // limits: the mirror of platform-api (title 200, text 20 000 code points, 50 participants)
 same(W.LIMITS,{title:200,text:20000,participants:50});
 const form=(title,text,participants=['person_0001'])=>({title,text,participants});
 same(W.validate(form('Tytuł','Tekst')),{});
 same(W.validate(form('','')),{title:'required',text:'required'});
 same(W.validate(form(' \n\t ','  \n\n ')),{title:'required',text:'required'});  // spaces and line breaks only are empty
 same(W.validate(form('  ','　')),{title:'required',text:'required'});  // non-breaking and wide spaces too (trim)
 same(W.validate(form('T','x',[])),{participants:'required'});
 same(W.validate(form('a'.repeat(200),'b'.repeat(20000))),{});
 same(W.validate(form('a'.repeat(201),'b'.repeat(20001))),{title:'tooLong',text:'tooLong'});
 same(W.validate(form('😀'.repeat(200),'😀'.repeat(20000))),{});  // code points, not UTF-16 units
 same(W.validate(form('😀'.repeat(201),'x')),{title:'tooLong'});
 same(W.validate(form('  '+'a'.repeat(200)+'  ','x')),{});  // the ends are trimmed before counting
 const many=Array.from({length:51},(_,index)=>'person_'+String(index+1).padStart(4,'0'));
 same(W.validate(form('T','x',many.slice(0,50))),{});
 same(W.validate(form('T','x',many)),{participants:'tooMany'});
 same(W.validate(form('T','x',['person_0001','person_0001'])),{});  // a repeat is one person
 same(W.validate(form('a\u0000b','x')),{title:'invalid'});
 same(W.validate(form('T','x\ud800y')),{text:'invalid'});  // a lone surrogate cannot be stored
}
{  // normalisation: trimmed ends, \n line breaks, one person once, the author's inside kept as written
 same(W.normalize({title:'  Tytuł \n',text:'\r\n a\r\n\r\nb\r  ',participants:['person_0001','person_0002','person_0001']}),{title:'Tytuł',text:'a\n\nb',participants:['person_0001','person_0002']});
 const kept='  wcięcie\n\n  <b>nie HTML</b> „cytat” 😀';
 assert.equal(W.normalize({title:'T',text:kept,participants:[]}).text,kept.trim());
}
{  // the request: POST has the id, PUT the baseVersion and no id; one text segment, people added by the button
 const form={title:' Tytuł ',text:' Treść\r\n2 ',participants:['person_0003','person_0004']};
 same(W.request(form,{id:'A'.repeat(20),language:'uk'}),{id:'A'.repeat(20),title:'Tytuł',language:'uk',body:[{type:'text',text:'Treść\n2'}],participants:[{personId:'person_0003',via:['plus']},{personId:'person_0004',via:['plus']}]});
 const update=W.request(form,{baseVersion:3,language:'pl'});
 same(Object.keys(update),['baseVersion','title','language','body','participants']);assert.equal(update.baseVersion,3);assert.equal('id' in update,false);
}
{  // a story to edit: a mention becomes its own text, or the saved name; the people in order
 const story={title:'Tyt',body:[{type:'text',text:'Latem '},{type:'mention',personId:'person_0001',text:'babcia',savedName:'Anna Testowa'},{type:'text',text:' i '},{type:'mention',personId:'person_0002',text:null,savedName:'Jan Testowy'}],
  participants:[{personId:'person_0001',via:['mention']},{personId:'person_0002',via:['mention','plus']},{personId:'person_0003',via:['plus']}]};
 same(W.fromStory(story),{title:'Tyt',text:'Latem babcia i Jan Testowy',participants:['person_0001','person_0002','person_0003']});
 const a={title:'a',text:'b',participants:['person_0001']};
 assert.equal(W.same(a,{...a,participants:['person_0001']}),true);
 assert.equal(W.same(a,{...a,title:'a '}),false);assert.equal(W.same(a,{...a,text:'c'}),false);assert.equal(W.same(a,{...a,participants:['person_0001','person_0002']}),false);
 assert.equal(W.same(a,{...a,participants:[]}),false);assert.equal(W.same({...a,text:'x\r\ny'},{...a,text:'x\ny'}),true);  // the line break style is not a change
}
{  // the id of a story: 20 characters [A-Za-z0-9], different every time
 const seen=new Set();
 for(let index=0;index<200;index++){const id=W.newId();assert.match(id,/^[A-Za-z0-9]{20}$/);seen.add(id);}
 assert.equal(seen.size,200);
 assert.equal(W.newId(()=>0),'A'.repeat(20));assert.equal(W.newId(()=>0.9999999),'9'.repeat(20));
}
{  // what the screen says about a failed write
 const kind=(type,code)=>W.failure({type,code});
 same(kind('network'),{kind:'network'});same(kind('rate'),{kind:'rate'});same(kind('auth'),{kind:'auth'});same(kind('server'),{kind:'server'});same(kind('corrupt'),{kind:'server'});
 same(kind('forbidden','not_linked'),{kind:'not_linked'});same(kind('forbidden','forbidden'),{kind:'forbidden'});same(kind('forbidden'),{kind:'forbidden'});
 same(kind('notfound','story_not_found'),{kind:'gone'});
 same(kind('conflict','version_conflict'),{kind:'version_conflict'});same(kind('conflict','story_exists'),{kind:'story_exists'});
 same(kind('toolarge'),{kind:'field',field:'text'});
 same(kind('validation','title_invalid'),{kind:'field',field:'title'});same(kind('validation','text_invalid'),{kind:'field',field:'text'});same(kind('validation','participants_invalid'),{kind:'field',field:'participants'});
 same(kind('validation','unknown_person'),{kind:'unknown_person'});same(kind('validation','request_invalid'),{kind:'invalid'});
 same(W.failure(new Error('x')),{kind:'server'});same(W.failure(undefined),{kind:'server'});
}
{  // the draft on the device
 const memory=()=>{const items=new Map();return {items,getItem:key=>items.has(key)?items.get(key):null,setItem:(key,value)=>items.set(key,String(value)),removeItem:key=>items.delete(key),
  get length(){return items.size;},key:index=>[...items.keys()][index]??null};};
 const storage=memory();let signed=true,clock=Date.UTC(2026,11,8,14,32);
 storage.setItem('familyTree.signedIn','1');storage.setItem('genealogy-language','pl');storage.setItem('fake-auth-session','{}');
 const drafts=W.drafts({storage,flagged:()=>signed,now:()=>clock});
 // nobody is bound: nothing is read or written
 assert.equal(drafts.write({title:'a',text:'b',participants:['person_0001']}),null);assert.equal(drafts.read(),null);assert.equal(drafts.has(),false);
 drafts.bind('u-a');
 assert.equal(drafts.read(),null);
 const saved=drafts.write({title:'Tytuł',text:'Treść',participants:['person_0001','person_0002']});
 assert.equal(saved.savedAt,'2026-12-08T14:32:00.000Z');
 same([...storage.items.keys()].filter(key=>key.startsWith('familyTree.storyDraft.')),['familyTree.storyDraft.u-a']);  // one key, with the UID
 same(Object.keys(JSON.parse(storage.getItem('familyTree.storyDraft.u-a'))).sort(),['participants','savedAt','text','title','v']);  // nothing else about the family
 same(drafts.read(),{title:'Tytuł',text:'Treść',participants:['person_0001','person_0002'],savedAt:'2026-12-08T14:32:00.000Z'});assert.equal(drafts.has(),true);
 drafts.write({title:'Zmieniony',text:'Treść',participants:['person_0001']});  // one draft per account: the same key
 assert.equal([...storage.items.keys()].filter(key=>key.startsWith('familyTree.storyDraft.')).length,1);assert.equal(drafts.read().title,'Zmieniony');
 // another account never gets this draft; binding it deletes the draft of the first (even one written by another tab)
 storage.setItem('familyTree.storyDraft.u-old',JSON.stringify({v:1,title:'x',text:'y',participants:[],savedAt:'2026-12-08T10:00:00.000Z'}));
 drafts.bind('u-b');
 same([...storage.items.keys()].filter(key=>key.startsWith('familyTree.storyDraft.')),[]);assert.equal(drafts.read(),null);
 assert.equal(storage.getItem('familyTree.signedIn'),'1');assert.equal(storage.getItem('genealogy-language'),'pl');assert.equal(storage.getItem('fake-auth-session'),'{}');  // only drafts are touched
 // a signed-out browser (the flag of another tab) writes nothing
 signed=false;assert.equal(drafts.write({title:'a',text:'b',participants:['person_0001']}),null);assert.equal(drafts.has(),false);signed=true;
 // sign-out, another account, revoked access: unbind deletes everything and later writes do nothing
 drafts.write({title:'a',text:'b',participants:['person_0001']});assert.equal(drafts.has(),true);
 drafts.unbind();assert.equal(drafts.has(),false);assert.equal(drafts.uid,null);
 assert.equal(drafts.write({title:'a',text:'b',participants:['person_0001']}),null);
 same([...storage.items.keys()].filter(key=>key.startsWith('familyTree.storyDraft.')),[]);
 // a guest page deletes whatever is left
 storage.setItem('familyTree.storyDraft.u-z',JSON.stringify({v:1,title:'x',text:'y',participants:[],savedAt:'2026-12-08T10:00:00.000Z'}));
 drafts.purge();assert.equal(storage.getItem('familyTree.storyDraft.u-z'),null);
 // a damaged or foreign record is deleted and counts as none
 drafts.bind('u-c');
 for(const bad of ['not json','{}','{"v":2,"title":"a","text":"b","participants":[],"savedAt":"2026-12-08T10:00:00.000Z"}','{"v":1,"title":1,"text":"b","participants":[],"savedAt":"2026-12-08T10:00:00.000Z"}',
  '{"v":1,"title":"a","text":"b","participants":["u-a@example.test"],"savedAt":"2026-12-08T10:00:00.000Z"}','{"v":1,"title":"a","text":"b","participants":[],"savedAt":"yesterday"}']){
  storage.setItem('familyTree.storyDraft.u-c',bad);assert.equal(drafts.read(),null,bad);assert.equal(storage.getItem('familyTree.storyDraft.u-c'),null,bad);
 }
 // an over-limit text is still the author's text: kept as a draft, Save says «too long» (the form is invalid, the draft is not)
 drafts.bind('u-big');const big={title:'t'.repeat(300),text:'x'.repeat(50000),participants:['person_0001']};
 assert.ok(drafts.write(big));assert.equal(drafts.read().text.length,50000);assert.equal(W.validate(drafts.read()).text,'tooLong');
 assert.equal(drafts.write({title:'a',text:'x'.repeat(1000001),participants:[]}),null);
 // no account id: no draft, nothing purged by mistake
 storage.setItem('familyTree.storyDraft.u-keep',JSON.stringify({v:1,title:'x',text:'y',participants:[],savedAt:'2026-12-08T10:00:00.000Z'}));
 drafts.bind(null);assert.equal(drafts.uid,null);assert.equal(drafts.available(),false);assert.equal(drafts.write({title:'a',text:'b',participants:[]}),null);
 assert.equal(storage.getItem('familyTree.storyDraft.u-keep'),null);  // no account id: every draft goes
 drafts.unbind();
 drafts.remove();drafts.write({title:'a',text:'b',participants:[]});drafts.remove();assert.equal(drafts.has(),false);
}
{  // a browser that refuses to store: no draft, no error, and the editor can say so
 const broken={getItem:()=>null,setItem:()=>{throw new Error('quota');},removeItem:()=>{},length:0,key:()=>null};
 const drafts=W.drafts({storage:broken,flagged:()=>true});drafts.bind('u-a');
 assert.equal(drafts.available(),true);assert.equal(drafts.write({title:'a',text:'b',participants:[]}),null);assert.equal(drafts.available(),false);assert.equal(drafts.read(),null);
 const blocked=W.drafts({storage:{get length(){throw new Error('denied');},getItem(){throw new Error('denied');},setItem(){throw new Error('denied');},removeItem(){throw new Error('denied');},key(){throw new Error('denied');}},flagged:()=>true});
 blocked.bind('u-a');blocked.unbind();assert.equal(blocked.read(),null);assert.equal(blocked.write({title:'a',text:'b',participants:[]}),null);
}
{  // every caption of the editor is in the four dictionaries: a literal given to t() / one() in the new modules is a key
 const locales=Object.fromEntries(['pl','ru','en','uk'].map(lang=>[lang,JSON.parse(read(`locales/${lang}.json`))]));
 const literals=source=>{
  const found=new Set();
  for(const match of source.matchAll(/(?<![\w.$])(?:t|one)\(/g)){
   let depth=1,index=match.index+match[0].length,quote=null,current='';
   for(;index<source.length&&depth>0;index++){
    const char=source[index];
    if(quote){if(char==='\\'){current+=source[++index];}else if(char===quote){found.add(current);quote=null;current='';}else current+=char;continue;}
    if(char==="'"){quote=char;continue;}
    if(char==='(')depth++;else if(char===')')depth--;
   }
  }
  return found;
 };
 const keys=new Set();
 for(const file of ['web/story-editor.js','web/family-stories.js','web/story-write.js'])for(const key of literals(read(file)))keys.add(key);
 for(const key of ['Wpisz tytuł historii.','Wpisz tekst historii.','Dodaj co najmniej jednego uczestnika.','Tytuł może mieć najwyżej {value} znaków.','Tekst może mieć najwyżej {value} znaków.','Historia może mieć najwyżej {value} uczestników.',
  'Tytuł zawiera niedozwolone znaki.','Tekst zawiera niedozwolone znaki.','Serwer nie przyjął tej listy uczestników. Sprawdź ją i spróbuj ponownie.','Serwer nie przyjął tej wartości. Sprawdź ją i spróbuj ponownie.',
  'Matka osoby {value}','Ojciec osoby {value}','Dziecko osoby {value}','Małżonek osoby {value}','Rodzeństwo osoby {value}','Wróć do historii: {value}','EDYCJA HISTORII','NOWA HISTORIA','Historia została usunięta.','Zapisano. Historia jest widoczna dla całej rodziny.'])keys.add(key);
 const real=[...keys].filter(key=>/[A-Za-zĄĆĘŁŃÓŚŹŻąćęłńóśźż]/.test(key)&&!/^(story-|\.|#|data-|aria-|button|submit|alert|status|group|img|polite|true|false|text|search|ul|input|click|keydown|input|form|none)/.test(key)||/^[+]/.test(key));
 const missing=real.filter(key=>!(key in locales.pl)&&/\s|[ąćęłńóśźż]|\{value\}|^[A-Z]/.test(key));
 assert.deepEqual(missing,[],'Captions without a dictionary entry: '+missing.join(' | '));
 assert(real.filter(key=>key in locales.pl).length>=60,'the editor has its captions in the dictionaries');
 for(const key of real)if(key in locales.pl)for(const lang of ['ru','en','uk']){
  assert(locales[lang][key]&&locales[lang][key].trim(),`${lang}: ${key}`);
  assert.deepEqual((locales[lang][key].match(/\{\w+\}/g)||[]).sort(),(key.match(/\{\w+\}/g)||[]).sort(),`${lang}: placeholders of ${key}`);
 }
 // a label of the story form must not be a word the dictionary already uses for something else («Tytuł» of a person is a noble title)
 assert.notEqual(locales.ru['Tytuł historii'],locales.ru['Tytuł']);
}
console.log('Story write: limits, trimming, request, failure kinds, the draft per account and the captions in four languages verified.');
{  // an edit keeps the marks and the way each person was added while the text stays the same
 const base={title:'T',language:'pl',version:2,body:[{type:'text',text:'Dziś '},{type:'mention',personId:'person_0004',text:'Piotr',savedName:'Piotr Testowy'},{type:'text',text:' wrócił.'}],
  participants:[{personId:'person_0003',via:['plus']},{personId:'person_0004',via:['mention','plus']}]};
 const form=W.fromStory(base);form.title='Nowy';
 const kept=W.request(form,{baseVersion:2,language:'pl',base});
 same(kept.body,[{type:'text',text:'Dziś '},{type:'mention',personId:'person_0004',text:'Piotr'},{type:'text',text:' wrócił.'}]);
 same(kept.participants,[{personId:'person_0003',via:['plus']},{personId:'person_0004',via:['mention','plus']}]);
 const changed=W.request({...form,text:form.text+'!',participants:[...form.participants,'person_0005']},{baseVersion:2,language:'pl',base});
 same(changed.body,[{type:'text',text:'Dziś Piotr wrócił.!'}]);
 same(changed.participants[2],{personId:'person_0005',via:['plus']});
}
{  // the server wants 'mention' in via exactly when the body marks the person, and a marked person to be a participant
 const base={title:'T',language:'pl',version:2,body:[{type:'text',text:'Dziś '},{type:'mention',personId:'person_0004',text:'Piotr',savedName:'Piotr Testowy'},{type:'text',text:' wrócił.'}],
  participants:[{personId:'person_0003',via:['plus']},{personId:'person_0004',via:['mention']},{personId:'person_0006',via:['plus']}]};
 const rule=request=>{  // the platform rule, restated
  const marked=new Set(request.body.filter(s=>s.type==='mention').map(s=>s.personId));
  for(const m of marked)assert.ok(request.participants.some(p=>p.personId===m),'mention_not_participant');
  for(const p of request.participants)assert.equal(p.via.includes('mention'),marked.has(p.personId),'participant_via_mismatch '+p.personId);
 };
 const form=W.fromStory(base);
 // happy path: nothing changed but the title
 let r=W.request({...form,title:'Nowy'},{baseVersion:2,language:'pl',base});rule(r);assert.equal(r.body.length,3);
 // A: the text changed - the marks are gone, so no via keeps 'mention' (a person who was only marked becomes a plus)
 r=W.request({...form,text:form.text+'!'},{baseVersion:2,language:'pl',base});rule(r);
 same(r.participants.map(p=>p.via),[['plus'],['plus'],['plus']]);
 // B: the text is the same but the marked person was removed - plain text, still consistent
 r=W.request({...form,participants:['person_0003','person_0006']},{baseVersion:2,language:'pl',base});rule(r);
 same(r.body,[{type:'text',text:'Dziś Piotr wrócił.'}]);
 // a new person added with the marks kept
 r=W.request({...form,participants:[...form.participants,'person_0009']},{baseVersion:2,language:'pl',base});rule(r);assert.equal(r.body.length,3);
}
