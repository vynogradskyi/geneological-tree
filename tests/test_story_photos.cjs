// TC-STORY-034 (unit): the checks of a chosen photo without a browser — type by the first bytes (a renamed file is not an image),
// the size limit to the byte, the reasons, the request with the photos, the draft that keeps no photo, and the captions in four languages.
// Synthetic bytes only.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const root=path.join(__dirname,'..'),read=file=>fs.readFileSync(path.join(root,file),'utf8');
const context={window:{},globalThis:{},structuredClone};vm.createContext(context);
vm.runInContext(read('web/story-write.js'),context);vm.runInContext(read('web/story-photos.js'),context);
const P=context.window.GenealogyStoryPhotos,W=context.window.GenealogyStoryWrite;
const same=(a,b)=>assert.equal(JSON.stringify(a),JSON.stringify(b));
const bytes=(...parts)=>Uint8Array.from(parts.flatMap(part=>typeof part==='string'?[...part].map(char=>char.charCodeAt(0)):part));
const file=(size,head,name='x')=>({name,size,slice:()=>({arrayBuffer:async()=>head.buffer.slice(head.byteOffset,head.byteOffset+head.byteLength)})});
const JPEG=bytes([0xFF,0xD8,0xFF,0xE1],'....Exif'),PNG=bytes([0x89],'PNG',[0x0D,0x0A,0x1A,0x0A],'....IHDR'),WEBP=bytes('RIFF....WEBPVP8 '),HEIC=bytes('....ftypheic....'),HEIF=bytes('....ftypmif1....');

(async()=>{
 same(P.LIMITS,{count:3,bytes:10485760});
 {  // TC-STORY-034-01: the type is the first bytes, never the name or the declared type
  assert.equal(P.sniff(JPEG),'image/jpeg');assert.equal(P.sniff(PNG),'image/png');assert.equal(P.sniff(WEBP),'image/webp');
  assert.equal(P.sniff(HEIC),'image/heic');assert.equal(P.sniff(HEIF),'image/heif');
  assert.equal(P.sniff(bytes('Hello, this is plain text.')),null);  // a text file renamed to .jpg
  assert.equal(P.sniff(bytes('<svg xmlns="http://www.w3.org/2000/svg"></svg>')),null);
  assert.equal(P.sniff(bytes('....ftypmp42....')),null);  // a video container is not a photo
  assert.equal(P.sniff(bytes([0xFF,0xD8])),null);  // too short
  assert.equal(P.sniff(null),null);
 }
 {  // the size to the byte: 10 485 760 passes, 10 485 761 does not; an empty file never
  same(await P.inspect(file(10485760,JPEG,'a.jpg')),{ok:true,type:'image/jpeg'});
  same(await P.inspect(file(10485761,JPEG,'a.jpg')),{ok:false,reason:'size'});
  same(await P.inspect(file(0,JPEG,'a.jpg')),{ok:false,reason:'empty'});
  same(await P.inspect(file(100,bytes('just text, renamed'),'photo.jpg')),{ok:false,reason:'type'});
  same(await P.inspect(file(100,HEIC,'IMG_0001.HEIC')),{ok:true,type:'image/heic'});
  same(await P.inspect(file(100,PNG,'looks-like.txt')),{ok:true,type:'image/png'});  // the bytes decide, not the name
  same(await P.inspect({size:10,slice(){throw new Error('unreadable');}}),{ok:false,reason:'type'});
 }
 {  // the reasons of «Zdjęcie N nie zostało wysłane (…)»
  const key=value=>P.reasonOf(value).key;
  assert.equal(key({reason:'size'}),'większe niż 10 MB');assert.equal(key({code:'photo_too_large'}),'większe niż 10 MB');
  assert.equal(key({reason:'type'}),'to nie jest zdjęcie JPEG, PNG, WebP ani HEIC');assert.equal(key({code:'photo_type'}),key({reason:'type'}));
  assert.equal(key('limit'),'historia może mieć najwyżej 3 zdjęcia');assert.equal(key({reason:'empty'}),'plik jest pusty');
  assert.equal(key({code:'photo_unreadable'}),'plik jest uszkodzony lub nie da się go odczytać');
  assert.equal(key({code:'photo_missing'}),'plik nie dotarł na serwer — wybierz zdjęcie ponownie');
  assert.equal(key({type:'network'}),'brak sieci');assert.equal(key({type:'rate'}),'zbyt wiele prób, spróbuj za chwilę');
  assert.equal(key({type:'forbidden'}),'brak uprawnień do wysyłania zdjęć');assert.equal(key({type:'server'}),'serwer nie odpowiada');
 }
 {  // the request: the ids of the photos in order, nothing else; without the field the server keeps the stored photos
  const form={title:'T',body:[{type:'text',text:'x'}],participants:['person_0001'],plus:['person_0001']};
  const photos=[{fileId:'A'.repeat(20),secret:'no'},{fileId:'B'.repeat(20)}];
  same(W.request(form,{id:'C'.repeat(20),language:'pl',photos}).photos,[{fileId:'A'.repeat(20)},{fileId:'B'.repeat(20)}]);
  assert.equal('photos' in W.request(form,{baseVersion:2,language:'pl'}),false);
  same(W.request(form,{baseVersion:2,language:'pl',photos:[]}).photos,[]);
  same(W.failure({type:'validation',code:'photo_type',index:1}),{kind:'photo',code:'photo_type',index:1});
  same(W.failure({type:'validation',code:'photo_missing'}),{kind:'photo',code:'photo_missing',index:null});
  same(W.failure({type:'validation',code:'photos_invalid'}),{kind:'photo',code:'photos_invalid',index:null});
 }
 {  // TC-STORY-034-07: the draft keeps how many photos there were, never a photo
  const map=new Map(),storage={getItem:key=>map.has(key)?map.get(key):null,setItem:(key,value)=>map.set(key,String(value)),removeItem:key=>map.delete(key),get length(){return map.size;},key:index=>[...map.keys()][index]??null};
  const drafts=W.drafts({storage,flagged:()=>true,now:()=>Date.parse('2026-12-08T10:00:00Z')});drafts.bind('u-a');
  assert.ok(drafts.write({title:'a',body:[{type:'text',text:'b'}],participants:['person_0001'],plus:['person_0001'],photos:2}));
  same(JSON.parse(map.get('familyTree.storyDraft.u-a')),{v:2,title:'a',body:[{type:'text',text:'b'}],participants:['person_0001'],plus:['person_0001'],photos:2,savedAt:'2026-12-08T10:00:00.000Z'});
  assert.equal(drafts.read().photos,2);
  assert.ok(drafts.write({title:'a',body:[{type:'text',text:'b'}],participants:['person_0001'],plus:[],photos:0}));assert.equal('photos' in JSON.parse(map.get('familyTree.storyDraft.u-a')),false);
  assert.ok(drafts.write({title:'a',body:[{type:'text',text:'b'}],participants:['person_0001'],plus:[],photos:9}));assert.equal(JSON.parse(map.get('familyTree.storyDraft.u-a')).photos,3);
  map.set('familyTree.storyDraft.u-a',JSON.stringify({v:1,title:'a',text:'b',participants:[],photos:4,savedAt:'2026-12-08T10:00:00.000Z'}));
  assert.equal(drafts.read(),null);assert.equal(map.has('familyTree.storyDraft.u-a'),false);  // a damaged record is deleted
  map.set('familyTree.storyDraft.u-a',JSON.stringify({v:1,title:'a',text:'b',participants:[],photos:'x',savedAt:'2026-12-08T10:00:00.000Z'}));assert.equal(drafts.read(),null);
  assert.ok(!/data:|blob:|base64/i.test(JSON.stringify([...map.values()])));
 }
 {  // TC-STORY-034-08: every caption of the photo pieces is in the four dictionaries, with the same placeholders
  const locales=Object.fromEntries(['pl','ru','en','uk'].map(lang=>[lang,JSON.parse(read(`locales/${lang}.json`))]));
  const source=read('web/story-photos.js');
  const keys=new Set([...source.matchAll(/(?<![\w.$])t\('((?:[^'\\]|\\.)*)'/g)].map(match=>match[1].replace(/\\'/g,"'")));
  for(const match of source.matchAll(/\{key: '((?:[^'\\]|\\.)*)'\}/g))keys.add(match[1]);  // the reasons
  for(const key of read('web/app.js').match(/t\('Zdjęcie \{index\} z \{total\}: \{value\}'/g)||[])keys.add(key.slice(3,-1));
  assert(keys.size>=25,'the photo pieces have their captions: '+keys.size);
  for(const key of keys){
   assert(key in locales.pl,'pl: '+key);
   for(const lang of ['ru','en','uk']){
    assert(locales[lang][key]&&locales[lang][key].trim(),`${lang}: ${key}`);
    assert.notEqual(locales[lang][key],key,`${lang} is translated: ${key}`);
    assert.deepEqual((locales[lang][key].match(/\{\w+\}/g)||[]).sort(),(key.match(/\{\w+\}/g)||[]).sort(),`${lang}: placeholders of ${key}`);
   }
  }
 }
 console.log('Story photos: type by bytes, size to the byte, reasons, request, draft without photos and captions in four languages verified.');
})().catch(error=>{console.error(error);process.exit(1);});
