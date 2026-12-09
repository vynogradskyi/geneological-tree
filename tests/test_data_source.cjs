// TC-UNIT-SOURCE (STORY-021): the source adapter and the model built from the views. Synthetic fixture only.
// Covers typed errors, one request per view, retry, the session epoch, thumbnails, the model of the viewer built from
// the views, and TC-STORY-021-15: a mock of the family API instead of the static files gives the same model and the
// adapter never falls back to another source.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const root=path.join(__dirname,'..'),read=file=>fs.readFileSync(path.join(root,file),'utf8');
const context={window:{},structuredClone,URL};vm.createContext(context);
for(const name of ['data-source','family-model','card-metrics','line-routing','family-layout'])vm.runInContext(read('web/'+name+'.js'),context);
const W=context.window,S=W.GenealogyDataSource,M=W.GenealogyFamilyModel;
const views=JSON.parse(read('tests/fixtures/firestore/expected-view.json')).views,P='/v1/family-tree';
const tree=views[`${P}/tree`],people=lang=>views[`${P}/people?lang=${lang}`],details=(id,lang)=>views[`${P}/people/${id}/details?lang=${lang}`];
const meta={schema:'familyTree/guest-snapshot@1',presentation:{},credits:[],updatedOn:'01.01.2026',isExample:false,
 portraits:{person_0001:{thumb:'photos/thumb/aaaaaaaaaaaa.jpg',original:'photos/person_0001.png',width:300,height:400},person_0002:{thumb:'photos/thumb/aaaaaaaaaaaa.jpg',original:'photos/person_0002.png',width:300,height:400}}};
const reply=(status,body)=>({ok:status>=200&&status<300,status,json:async()=>{if(body===undefined)throw SyntaxError('no json');return body;},blob:async()=>({size:3,body})});
// A fetch of the snapshot files: path under data/view/ -> view.
function snapshotFetch(log,overrides={}){
 return async url=>{
  log.push(url);
  if(Object.hasOwn(overrides,url)){const answer=overrides[url];if(answer instanceof Error)throw answer;return answer;}
  let m;
  if(url==='data/view/meta.json')return reply(200,meta);
  if(url==='data/view/tree.json')return reply(200,tree);
  if(m=url.match(/^data\/view\/people\.(\w+)\.json$/))return reply(200,people(m[1]));
  if(m=url.match(/^data\/view\/details\/(\w+)\/(\w+)\.json$/))return details(m[2],m[1])?reply(200,details(m[2],m[1])):reply(404,{});
  if(url.startsWith('photos/thumb/'))return reply(200,'image');
  return reply(404,{});
 };
}
const sourceOf=(fetchImpl,options={})=>new S.GenealogySource(new S.StaticSource({fetchImpl}),{decode:async()=>{},createUrl:(()=>{let n=0;return()=>'blob:'+(++n);})(),revokeUrl(){},...options});
const rejects=async(promise,type)=>{try{await promise;}catch(error){assert(error instanceof S.SourceError,String(error));assert.equal(error.type,type,error.message);return error;}assert.fail('No error, expected '+type);};

(async()=>{
 // typed errors
 for(const [status,type] of [[401,'auth'],[403,'forbidden'],[404,'notfound'],[429,'rate'],[500,'server'],[503,'server']]){
  const log=[],source=sourceOf(snapshotFetch(log,{'data/view/tree.json':reply(status,{})}));
  await rejects(source.tree(),type);
 }
 await rejects(sourceOf(snapshotFetch([],{'data/view/tree.json':new TypeError('Failed to fetch')})).tree(),'network');
 await rejects(sourceOf(snapshotFetch([],{'data/view/tree.json':reply(200,undefined)})).tree(),'corrupt');
 assert.deepEqual([...S.TYPES],['network','server','rate','auth','forbidden','notfound','corrupt','conflict','validation','toolarge']);  // validation, toolarge: the writes of a story (STORY-033)

 // one request per view, however many callers; a failure is not cached
 {
  const log=[],source=sourceOf(snapshotFetch(log));
  const [a,b]=await Promise.all([source.people('pl'),source.people('pl')]);
  assert.equal(a,b);assert.equal(log.filter(url=>url.includes('people.pl')).length,1);
  assert.equal(source.peek('people:pl'),a);assert.equal(source.peek('people:ru'),undefined);
  await source.details('person_0001','pl');await source.details('person_0001','pl');
  assert.equal(log.filter(url=>url.includes('details/pl/person_0001')).length,1,'Details are cached in the session');
  await source.details('person_0001','ru');
  assert.equal(log.filter(url=>url.includes('details/ru/person_0001')).length,1,'another language is another request');
  let fail=true;const flaky=sourceOf(async url=>fail?reply(500,{}):snapshotFetch([])(url));
  await rejects(flaky.people('pl'),'server');fail=false;
  assert.equal((await flaky.people('pl')).language,'pl','a failed request is repeated by the next call');
  assert.equal(flaky.peek('people:pl').language,'pl');
 }

 // epoch: after reset() the old answers are rejected and the cache is empty
 {
  const log=[];let release;const gate=new Promise(resolve=>release=resolve);
  const source=sourceOf(async url=>{log.push(url);await gate;return snapshotFetch([])(url);});
  const epoch=source.epoch,late=source.people('pl');
  source.reset();
  assert.equal(source.epoch,epoch+1);release();
  const error=await late.then(()=>assert.fail('stale answer accepted'),error=>error);
  assert.equal(error.stale,true);assert.equal(source.peek('people:pl'),undefined);
  assert.equal((await source.people('pl')).language,'pl');assert.equal(log.filter(url=>url.includes('people.pl')).length,2);
 }

 // the comments of a story (STORY-037): never cached or shared, none for the guest snapshot (no request), an answer of a closed session is stale
 {
  const log=[];
  const guest=sourceOf(snapshotFetch(log));
  for(const call of [()=>guest.comments('AbCdEfGhIjKlMnOpQrSt'),()=>guest.createComment('AbCdEfGhIjKlMnOpQrSt',{}),()=>guest.deleteComment('AbCdEfGhIjKlMnOpQrSt','BbCdEfGhIjKlMnOpQrSt')])await rejects(call(),'notfound');
  assert.equal(log.length,0,'a guest makes no request for comments');
  let asked=0,release;const answers={comments:()=>{asked++;return Promise.resolve([{id:'c'}]);},createComment:()=>new Promise(resolve=>{release=resolve;}),deleteComment:async()=>({commentCount:0})};
  const family=new S.GenealogySource(answers,{decode:async()=>{},createUrl:()=>'blob:x',revokeUrl(){}});
  await family.comments('s');await family.comments('s');assert.equal(asked,2,'every opening asks again');
  assert.equal((await family.deleteComment('s','c')).commentCount,0);
  const late=family.createComment('s',{});family.reset();release({comment:{},commentCount:1});
  const stale=await rejects(late,'network');assert.equal(stale.stale,true);
 }

 // the likes of a story (STORY-038): never cached or shared, none for the guest snapshot (no request), an answer of a closed session is stale
 {
  const log=[];
  const guest=sourceOf(snapshotFetch(log));
  for(const call of [()=>guest.likes('AbCdEfGhIjKlMnOpQrSt'),()=>guest.putLike('AbCdEfGhIjKlMnOpQrSt'),()=>guest.deleteLike('AbCdEfGhIjKlMnOpQrSt')])await rejects(call(),'notfound');
  assert.equal(log.length,0,'a guest makes no request for likes');
  let asked=0,release;const answers={likes:()=>{asked++;return Promise.resolve({likeCount:0,likedByMe:false,likes:[]});},putLike:()=>new Promise(resolve=>{release=resolve;}),deleteLike:async()=>({likeCount:0,likedByMe:false})};
  const family=new S.GenealogySource(answers,{decode:async()=>{},createUrl:()=>'blob:x',revokeUrl(){}});
  await family.likes('s');await family.likes('s');assert.equal(asked,2,'every opening asks again');
  assert.equal((await family.deleteLike('s')).likedByMe,false);
  const late=family.putLike('s');family.reset();release({likeCount:1,likedByMe:true});
  const stale=await rejects(late,'network');assert.equal(stale.stale,true);
 }

 // thumbnails: object URL after a decode check, shared by the files, released with the session
 {
  const log=[],revoked=[];
  const source=sourceOf(snapshotFetch(log),{revokeUrl:url=>revoked.push(url)});
  const first=await source.thumb('person_0001'),second=await source.thumb('person_0002');
  assert.equal(first,second,'one file, one object URL');assert.equal(log.filter(url=>url.startsWith('photos/thumb/')).length,1);
  assert.equal(await source.original('person_0001'),'photos/person_0001.png');
  await rejects(source.thumb('person_0007'),'notfound');
  source.reset();assert.deepEqual(revoked,[first]);
  const broken=sourceOf(snapshotFetch([]),{decode:async()=>{throw Error('bad');}});
  await rejects(broken.thumb('person_0001'),'corrupt');
  const gone=sourceOf(snapshotFetch([],{'photos/thumb/aaaaaaaaaaaa.jpg':reply(404,{})}));
  await rejects(gone.thumb('person_0001'),'notfound');
  // a failed thumbnail is asked for again by the next call
  let down=true;const log2=[],retry=sourceOf(async url=>{log2.push(url);return url.startsWith('photos/thumb/')&&down?reply(500,{}):snapshotFetch([])(url);});
  await rejects(retry.thumb('person_0001'),'server');down=false;
  assert.match(await retry.thumb('person_0001'),/^blob:/);assert.equal(log2.filter(url=>url.startsWith('photos/thumb/')).length,2);
 }

 // the model of the viewer from the views, in the shape the viewer has always used
 const model=M.fromTree(meta,tree);
 assert.equal(model.viewData,true);assert.equal(model.cardsLanguage,null);
 assert.deepEqual(model.data.people.map(p=>p.id),tree.personOrder);
 const mother=model.data.people.find(p=>p.id===tree.people.person_0001.Mommy);
 assert(mother&&mother.Mommy!==undefined&&Array.isArray(mother.siblings)&&Array.isArray(mother.formerLastNames),'tree fields and blank cards');
 assert.equal(model.data.people.find(p=>p.id==='person_0001').photo,'photos/person_0001.png');
 assert.equal(model.data.people.find(p=>p.id==='person_0001').hasPortrait,true);
 const identity=model.data.people[0];
 M.applyPeople(model,people('ru'));
 assert.equal(model.cardsLanguage,'ru');assert.equal(model.data.people[0],identity,'people keep their identity');
 assert.equal(model.data.people[0].firstName,people('ru').people.person_0001.firstName);
 M.applyPeople(model,people('pl'));
 assert.equal(model.data.people[0].translation,undefined,'Polish cards carry no translation block');
 assert.equal(model.data.people[0].deathCircumstances===undefined,false,'Q1: the notes and circumstances are card fields');
 // disconnected people are those the root does not reach (as build_html.disconnected_people)
 const sample=M.disconnectedPeople({rootPersonId:'a',people:[{id:'a',Mommy:null,Daddy:null,siblings:[]},{id:'b',Mommy:'a',Daddy:null,siblings:[]},{id:'c',Mommy:null,Daddy:null,siblings:[]}],relationships:[]});
 assert.deepEqual([...sample],['c']);
 // the layout needs the tree only: it is the layout of the reference tree
 const layout=W.GenealogyFamilyLayout.create(model.data,model.presentation),golden=JSON.parse(read('tests/golden/e2e-layout.json'));
 for(const [id,card] of Object.entries(golden.cards)){assert.equal(Math.round(layout.nodes[id].x),card.x);assert.equal(Math.round(layout.nodes[id].y),card.y);}

 // TC-STORY-021-15: the mock of the family API (STORY-022) instead of the static files; the same views, the same model
 {
  const calls=[];
  const api={ // paths and bodies of the API contract, no sign-in
   async meta(){calls.push('meta');return meta;},
   async tree(){calls.push('tree');return views[`${P}/tree`];},
   async people(lang){calls.push('people:'+lang);return views[`${P}/people?lang=${lang}`];},
   async details(id,lang){calls.push(`details:${lang}:${id}`);return views[`${P}/people/${id}/details?lang=${lang}`];},
   async thumbBlob(){return {size:1};},originalUrl:portrait=>portrait.original};
  const family=new S.GenealogySource(api,{decode:async()=>{},createUrl:()=>'blob:x',revokeUrl(){}});
  const fromApi=M.fromTree(await family.meta(),await family.tree());M.applyPeople(fromApi,await family.people('uk'));
  const fromStatic=M.fromTree(meta,tree);M.applyPeople(fromStatic,people('uk'));
  assert.deepEqual(JSON.parse(JSON.stringify(fromApi)),JSON.parse(JSON.stringify(fromStatic)),'the same three stages and the same format through the adapter');
  assert.deepEqual(calls,['meta','tree','people:uk']);
  assert.equal((await family.details('person_0001','uk')).personId,'person_0001');
  // a failing family source gives its error to the caller; the guest snapshot is neither created nor fetched instead
  let staticCreated=0,fetched=0,familyCalls=0;
  W.fetch=async()=>{fetched++;return reply(200,{});};
  S.register('static',()=>{staticCreated++;return sourceOf(snapshotFetch([]));});
  const broken={...api,async people(){familyCalls++;throw new S.SourceError('server','API down');}};
  const failing=new S.GenealogySource(broken);
  await rejects(failing.people('pl'),'server');
  await rejects(failing.people('pl'),'server');  // a retry asks the family source again, nothing else
  assert.equal(familyCalls,2);assert.equal(staticCreated,0,'no guest source is created after a family failure');assert.equal(fetched,0,'nothing is fetched from the static files');
  S.register('family',()=>failing);
  assert.equal(S.create('family'),failing);await rejects((async()=>S.create('unknown'))(),'notfound');
 }
 console.log('Data source: typed errors, one request per view, retry, session epoch, thumbnails, model of the viewer, family-API mock without fallback verified.');
})().catch(error=>{console.error(error);process.exitCode=1;});
