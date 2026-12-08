// TC-UNIT-STORY-WRITE (STORY-033): the rules of writing a family story without a browser — limits, trimming, the request of
// the API, the failure kinds, and the draft on the device (one per account, deleted for everybody else). Synthetic text only.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const root=path.join(__dirname,'..'),read=file=>fs.readFileSync(path.join(root,file),'utf8');
const context={window:{},globalThis:{},structuredClone};vm.createContext(context);
vm.runInContext(read('web/story-write.js'),context);
const W=context.window.GenealogyStoryWrite;
const same=(a,b)=>assert.equal(JSON.stringify(a),JSON.stringify(b));  // objects of the vm context are not reference-equal to ours
const F=(title,text,participants,plus)=>({title,body:text?[{type:'text',text}]:[],participants,plus:plus??participants});  // a form of a story with a plain text
const M=(personId,text=null)=>({type:'mention',personId,text});
const T=text=>({type:'text',text});

{  // limits: the mirror of platform-api (title 200, text 20 000 code points, 50 participants)
 same(W.LIMITS,{title:200,text:20000,participants:50,mention:100,marks:200,segments:2000});
 const form=(title,text,participants=['person_0001'])=>F(title,text,participants);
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
 // marks (STORY-035): a text of marks alone is a text; the limit counts the text segments only; the own text of a mark is 1..100 code points
 const mark=(text,personId='person_0001')=>M(personId,text);
 same(W.validate({title:'T',body:[mark(null)],participants:['person_0001'],plus:[]}),{});
 same(W.validate({title:'T',body:[T('  '),mark(null),T('\n')],participants:['person_0001'],plus:[]}),{});
 same(W.validate({title:'T',body:[T('  '),T('\n')],participants:['person_0001'],plus:[]}),{text:'required'});
 same(W.validate({title:'T',body:[T('b'.repeat(20000)),mark(null)],participants:['person_0001'],plus:[]}),{});  // the labels of marks are not counted
 same(W.validate({title:'T',body:[T('b'.repeat(20001)),mark(null)],participants:['person_0001'],plus:[]}),{text:'tooLong'});
 same(W.validate({title:'T',body:[mark('😀'.repeat(100))],participants:['person_0001'],plus:[]}),{});
 same(W.validate({title:'T',body:[mark('😀'.repeat(101))],participants:['person_0001'],plus:[]}),{text:'invalid'});
 same(W.validate({title:'T',body:Array.from({length:200},()=>mark(null)),participants:['person_0001'],plus:[]}),{});
 same(W.validate({title:'T',body:Array.from({length:201},()=>mark(null)),participants:['person_0001'],plus:[]}),{text:'tooManyMarks'});
}
{  // normalisation: trimmed ends, \n line breaks, one person once, the author's inside kept as written
 same(W.normalize({title:'  Tytuł \n',body:[T('\r\n a\r\n\r\nb\r  ')],participants:['person_0001','person_0002','person_0001'],plus:['person_0002','person_0009']}),
  {title:'Tytuł',body:[T('a\n\nb')],participants:['person_0001','person_0002'],plus:['person_0002']});
 const kept='  wcięcie\n\n  <b>nie HTML</b> „cytat” 😀';
 assert.equal(W.normalize({title:'T',body:[T(kept)],participants:[],plus:[]}).body[0].text,kept.trim());
 // the body: joined texts, trimmed ends of the WHOLE text (not around a mark), own text trimmed and blank = the name of the card, zero-width fillers dropped
 same(W.normalizeBody([T('  a'),T(' '),M('person_0001','  babcia  '),T(' b\u200B '),M('person_0002','   '),T('  ')]),[T('a '),M('person_0001','babcia'),T(' b '),M('person_0002',null)]);
 same(W.normalizeBody([T(' '),M('person_0001'),T(' ')]),[M('person_0001')]);
 same(W.canonBody([T(' a'),T(''),T('b ')]),[T(' ab ')]);  // what the author sees is not trimmed
 same([...W.markCounts([M('person_0001'),T('x'),M('person_0002'),M('person_0001')])],[['person_0001',2],['person_0002',1]]);
 assert.equal(W.bodyKey([T('a'),M('person_0001','x')]),W.bodyKey([T('a'),M('person_0001','x')]));
 assert.notEqual(W.bodyKey([M('person_0001','x')]),W.bodyKey([M('person_0001',null)]));
 assert.equal(W.bodyKey([T('a\r\nb')]),W.bodyKey([T('a\nb')]));
}
{  // the request: POST has the id, PUT the baseVersion and no id; people added by the button
 const form=F(' Tytuł ',' Treść\r\n2 ',['person_0003','person_0004']);
 same(W.request(form,{id:'A'.repeat(20),language:'uk'}),{id:'A'.repeat(20),title:'Tytuł',language:'uk',body:[{type:'text',text:'Treść\n2'}],participants:[{personId:'person_0003',via:['plus']},{personId:'person_0004',via:['plus']}]});
 const update=W.request(form,{baseVersion:3,language:'pl'});
 same(Object.keys(update),['baseVersion','title','language','body','participants']);assert.equal(update.baseVersion,3);assert.equal('id' in update,false);
}
{  // the request with marks (STORY-035): {type:'mention', personId, text|null} without a saved name; via follows the marks and the button
 const form={title:'T',body:[T(' Dziś '),M('person_0004','babcia'),T(' z '),M('person_0005'),T(' i '),M('person_0004',null),T('. ')],participants:['person_0003','person_0004','person_0005','person_0006'],plus:['person_0003','person_0004']};
 const request=W.request(form,{id:'B'.repeat(20),language:'pl'});
 same(request.body,[T('Dziś '),M('person_0004','babcia'),T(' z '),M('person_0005',null),T(' i '),M('person_0004',null),T('.')]);
 same(request.participants,[{personId:'person_0003',via:['plus']},{personId:'person_0004',via:['mention','plus']},{personId:'person_0005',via:['mention']},{personId:'person_0006',via:['plus']}]);
 for(const segment of request.body)assert.equal('savedName' in segment,false);
 // the rule of the platform: 'mention' in via exactly when the body marks the person, every mark is of a participant
 const marked=new Set(request.body.filter(s=>s.type==='mention').map(s=>s.personId));
 for(const p of request.participants)assert.equal(p.via.includes('mention'),marked.has(p.personId));
 // a person that is not in plus and not marked still goes as plus (never an empty via)
 same(W.request({...form,plus:[]},{id:'B'.repeat(20),language:'pl'}).participants.map(p=>p.via),[['plus'],['mention'],['mention'],['plus']]);
 // the blank own text is the name of the card
 same(W.request({title:'T',body:[M('person_0003','  ')],participants:['person_0003'],plus:[]},{id:'B'.repeat(20),language:'pl'}).body,[M('person_0003',null)]);
}
{  // a story to edit: the marks, their own texts and the way each person was added are kept; the people in order
 const story={title:'Tyt',body:[{type:'text',text:'Latem '},{type:'mention',personId:'person_0001',text:'babcia',savedName:'Anna Testowa'},{type:'text',text:' i '},{type:'mention',personId:'person_0002',text:null,savedName:'Jan Testowy'}],
  participants:[{personId:'person_0001',via:['mention']},{personId:'person_0002',via:['mention','plus']},{personId:'person_0003',via:['plus']}]};
 same(W.fromStory(story),{title:'Tyt',body:[T('Latem '),M('person_0001','babcia'),T(' i '),M('person_0002',null)],participants:['person_0001','person_0002','person_0003'],plus:['person_0002','person_0003']});
 const a=F('a','b',['person_0001'],[]);
 assert.equal(W.same(a,{...a,participants:['person_0001']}),true);
 assert.equal(W.same(a,{...a,title:'a '}),false);assert.equal(W.same(a,{...a,body:[T('c')]}),false);assert.equal(W.same(a,{...a,participants:['person_0001','person_0002']}),false);
 assert.equal(W.same(a,{...a,participants:[]}),false);assert.equal(W.same({...a,body:[T('x\r\ny')]},{...a,body:[T('x\ny')]}),true);  // the line break style is not a change
 assert.equal(W.same(a,{...a,plus:['person_0001']}),false);  // a person added by the button is a change
 assert.equal(W.same({...a,body:[M('person_0001','x')]},{...a,body:[M('person_0001',null)]}),false);  // so is an own text
 assert.equal(W.same({...a,body:[M('person_0001')]},{...a,body:[M('person_0002')]}),false);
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
 assert.equal(drafts.write(F('a','b',['person_0001'])),null);assert.equal(drafts.read(),null);assert.equal(drafts.has(),false);
 drafts.bind('u-a');
 assert.equal(drafts.read(),null);
 const saved=drafts.write(F('Tytuł','Treść',['person_0001','person_0002']));
 assert.equal(saved.savedAt,'2026-12-08T14:32:00.000Z');
 same([...storage.items.keys()].filter(key=>key.startsWith('familyTree.storyDraft.')),['familyTree.storyDraft.u-a']);  // one key, with the UID
 same(Object.keys(JSON.parse(storage.getItem('familyTree.storyDraft.u-a'))).sort(),['body','participants','plus','savedAt','title','v']);  // nothing else about the family
 same(drafts.read(),{title:'Tytuł',body:[T('Treść')],participants:['person_0001','person_0002'],plus:['person_0001','person_0002'],savedAt:'2026-12-08T14:32:00.000Z'});assert.equal(drafts.has(),true);
 drafts.write(F('Zmieniony','Treść',['person_0001']));  // one draft per account: the same key
 assert.equal([...storage.items.keys()].filter(key=>key.startsWith('familyTree.storyDraft.')).length,1);assert.equal(drafts.read().title,'Zmieniony');
 // a draft with marks: the person ids and own texts only, never a name; a mark of a participant
 const withMarks={title:'T',body:[T('Dziś '),M('person_0002','babcia'),T(' i '),M('person_0001')],participants:['person_0001','person_0002','person_0003'],plus:['person_0001','person_0003']};
 drafts.write(withMarks);
 same(JSON.parse(storage.getItem('familyTree.storyDraft.u-a')).body,withMarks.body);
 const back=drafts.read();same(back.body,withMarks.body);same(back.plus,['person_0001','person_0003']);
 assert.equal(W.same({title:back.title,body:back.body,participants:back.participants,plus:back.plus},withMarks),true);  // the marks come back as marks
 assert.equal(drafts.write({...withMarks,plus:['person_0009','person_0001']}).plus.join(),'person_0001');  // plus is a part of the participants
 // a record of the first format (before the marks) is a text without marks, every participant added by the button
 storage.setItem('familyTree.storyDraft.u-a',JSON.stringify({v:1,title:'Stary',text:'Dawny tekst',participants:['person_0001','person_0002'],savedAt:'2026-12-08T10:00:00.000Z'}));
 same(drafts.read(),{title:'Stary',body:[T('Dawny tekst')],participants:['person_0001','person_0002'],plus:['person_0001','person_0002'],savedAt:'2026-12-08T10:00:00.000Z'});
 drafts.write(F('Zmieniony','Treść',['person_0001']));
 // another account never gets this draft; binding it deletes the draft of the first (even one written by another tab)
 storage.setItem('familyTree.storyDraft.u-old',JSON.stringify({v:1,title:'x',text:'y',participants:[],savedAt:'2026-12-08T10:00:00.000Z'}));
 drafts.bind('u-b');
 same([...storage.items.keys()].filter(key=>key.startsWith('familyTree.storyDraft.')),[]);assert.equal(drafts.read(),null);
 assert.equal(storage.getItem('familyTree.signedIn'),'1');assert.equal(storage.getItem('genealogy-language'),'pl');assert.equal(storage.getItem('fake-auth-session'),'{}');  // only drafts are touched
 // a signed-out browser (the flag of another tab) writes nothing
 signed=false;assert.equal(drafts.write(F('a','b',['person_0001'])),null);assert.equal(drafts.has(),false);signed=true;
 // sign-out, another account, revoked access: unbind deletes everything and later writes do nothing
 drafts.write(F('a','b',['person_0001']));assert.equal(drafts.has(),true);
 drafts.unbind();assert.equal(drafts.has(),false);assert.equal(drafts.uid,null);
 assert.equal(drafts.write(F('a','b',['person_0001'])),null);
 same([...storage.items.keys()].filter(key=>key.startsWith('familyTree.storyDraft.')),[]);
 // a guest page deletes whatever is left
 storage.setItem('familyTree.storyDraft.u-z',JSON.stringify({v:1,title:'x',text:'y',participants:[],savedAt:'2026-12-08T10:00:00.000Z'}));
 drafts.purge();assert.equal(storage.getItem('familyTree.storyDraft.u-z'),null);
 // a damaged or foreign record is deleted and counts as none
 drafts.bind('u-c');
 for(const bad of ['not json','{}','{"v":2,"title":"a","text":"b","participants":[],"savedAt":"2026-12-08T10:00:00.000Z"}','{"v":3,"title":"a","body":[],"participants":[],"plus":[],"savedAt":"2026-12-08T10:00:00.000Z"}',
  '{"v":2,"title":"a","body":[{"type":"mention","personId":"person_0001","text":null}],"participants":[],"plus":[],"savedAt":"2026-12-08T10:00:00.000Z"}',  // a mark of nobody
  '{"v":2,"title":"a","body":[{"type":"mention","personId":"person_0001","text":null,"savedName":"Anna Testowa"}],"participants":["person_0001"],"plus":[],"savedAt":"2026-12-08T10:00:00.000Z"}',  // a name must never be stored
  '{"v":2,"title":"a","body":[{"type":"mention","personId":"a@example.test","text":null}],"participants":[],"plus":[],"savedAt":"2026-12-08T10:00:00.000Z"}','{"v":2,"title":"a","body":[{"type":"html","text":"<b>"}],"participants":[],"plus":[],"savedAt":"2026-12-08T10:00:00.000Z"}',
  '{"v":2,"title":"a","body":"text","participants":[],"plus":[],"savedAt":"2026-12-08T10:00:00.000Z"}','{"v":1,"title":1,"text":"b","participants":[],"savedAt":"2026-12-08T10:00:00.000Z"}',
  '{"v":1,"title":"a","text":"b","participants":["u-a@example.test"],"savedAt":"2026-12-08T10:00:00.000Z"}','{"v":1,"title":"a","text":"b","participants":[],"savedAt":"yesterday"}']){
  storage.setItem('familyTree.storyDraft.u-c',bad);assert.equal(drafts.read(),null,bad);assert.equal(storage.getItem('familyTree.storyDraft.u-c'),null,bad);
 }
 // an over-limit text is still the author's text: kept as a draft, Save says «too long» (the form is invalid, the draft is not)
 drafts.bind('u-big');const big=F('t'.repeat(300),'x'.repeat(50000),['person_0001']);
 assert.ok(drafts.write(big));assert.equal(W.textOf(drafts.read().body).length,50000);assert.equal(W.validate(drafts.read()).text,'tooLong');
 assert.equal(drafts.write(F('a','x'.repeat(1000001),[])),null);
 // no account id: no draft, nothing purged by mistake
 storage.setItem('familyTree.storyDraft.u-keep',JSON.stringify({v:1,title:'x',text:'y',participants:[],savedAt:'2026-12-08T10:00:00.000Z'}));
 drafts.bind(null);assert.equal(drafts.uid,null);assert.equal(drafts.available(),false);assert.equal(drafts.write(F('a','b',[])),null);
 assert.equal(storage.getItem('familyTree.storyDraft.u-keep'),null);  // no account id: every draft goes
 drafts.unbind();
 drafts.remove();drafts.write(F('a','b',[]));drafts.remove();assert.equal(drafts.has(),false);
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
 for(const file of ['web/story-editor.js','web/story-mentions.js','web/family-stories.js','web/story-write.js'])for(const key of literals(read(file)))keys.add(key);
 for(const key of ['Wpisz tytuł historii.','Wpisz tekst historii.','Dodaj co najmniej jednego uczestnika.','Tytuł może mieć najwyżej {value} znaków.','Tekst może mieć najwyżej {value} znaków.','Tekst może mieć najwyżej {value} oznaczeń.','Historia może mieć najwyżej {value} uczestników.',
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
{  // STORY-033 note: the text of a story with marks is edited between the marks - nothing is flattened
 const base={title:'T',language:'pl',version:2,body:[{type:'text',text:'Dziś '},{type:'mention',personId:'person_0004',text:'Piotr',savedName:'Piotr Testowy'},{type:'text',text:' wrócił.'}],
  participants:[{personId:'person_0003',via:['plus']},{personId:'person_0004',via:['mention','plus']}]};
 const form=W.fromStory(base);
 same(form.plus,['person_0003','person_0004']);
 const edited={...form,title:'Nowy',body:[T('Wczoraj, dziś '),M('person_0004','Piotr'),T(' wrócił!')]};
 const kept=W.request(edited,{baseVersion:2,language:'pl'});
 same(kept.body,[T('Wczoraj, dziś '),M('person_0004','Piotr'),T(' wrócił!')]);
 same(kept.participants,[{personId:'person_0003',via:['plus']},{personId:'person_0004',via:['mention','plus']}]);
 // a new person is a plus; the person of an erased mark who stays by the button is a plus again
 const more=W.request({...edited,body:[T('Wczoraj, dziś Piotr wrócił!')],participants:[...form.participants,'person_0005'],plus:[...form.plus,'person_0005']},{baseVersion:2,language:'pl'});
 same(more.participants.map(p=>p.via),[['plus'],['plus'],['plus']]);
 // the rule of the platform holds for every shape: 'mention' in via exactly when the body marks the person
 const rule=request=>{
  const marked=new Set(request.body.filter(s=>s.type==='mention').map(s=>s.personId));
  for(const m of marked)assert.ok(request.participants.some(p=>p.personId===m),'mention_not_participant');
  for(const p of request.participants)assert.equal(p.via.includes('mention'),marked.has(p.personId),'participant_via_mismatch '+p.personId);
 };
 rule(kept);rule(more);
 rule(W.request({...edited,participants:['person_0003','person_0004','person_0006'],plus:['person_0003']},{baseVersion:2,language:'pl'}));
}
