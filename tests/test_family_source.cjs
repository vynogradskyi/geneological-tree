// TC-UNIT-FAMILY (STORY-027): the sign-in session and the API/Storage source of the family mode, without a browser.
// Synthetic views only; the SDK, the API, Firestore and Storage are stand-ins.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const root=path.join(__dirname,'..'),read=file=>fs.readFileSync(path.join(root,file),'utf8');
const listeners={};
const context={window:{addEventListener:(name,callback)=>{listeners[name]=callback;}},structuredClone,URL,AbortController,setTimeout,clearTimeout};
vm.createContext(context);
for(const name of ['data-source','family-session','family-source'])vm.runInContext(read('web/'+name+'.js'),context);
const W=context.window,S=W.GenealogyDataSource,Session=W.GenealogyFamilySession,Family=W.GenealogyFamilySource;
const views=JSON.parse(read('tests/fixtures/firestore/expected-view.json')).views,P='/v1/family-tree';
const config={schema:'familyTree/web-config@1',firebase:{apiKey:'k',authDomain:'d.example',projectId:'demo',appId:'a',storageBucket:'demo.firebasestorage.app'},api:{baseUrl:'https://api.example'}};
const memory=()=>{const items=new Map();return {getItem:key=>items.has(key)?items.get(key):null,setItem:(key,value)=>items.set(key,String(value)),removeItem:key=>items.delete(key),items};};
const reply=(status,body,headers={})=>({ok:status>=200&&status<300,status,headers:{get:name=>headers[name]??headers[name.toLowerCase()]??null},text:async()=>typeof body==='string'?body:JSON.stringify(body),json:async()=>{if(body===undefined)throw SyntaxError('no json');return typeof body==='string'?JSON.parse(body):body;},blob:async()=>({size:3,body})});
const same=(a,b)=>assert.equal(JSON.stringify(a),JSON.stringify(b));  // objects of the vm context are not reference-equal to ours
const rejects=async(promise,type,Class=S.SourceError)=>{try{await promise;}catch(error){assert(error instanceof Class,String(error));assert.equal(error.type,type,error.message);return error;}assert.fail('No error, expected '+type);};

// A stand-in of the SDK wrapper: the account of the stored session, the sign-in outcome, the order of calls.
function fakeSdk(account=null){
 const calls=[],changes=[];let current=account,outcome={uid:'u1',email:'a@example.test',name:'A'};
 const client={
  onChange(callback){changes.push(callback);setTimeout(()=>callback(current),0);},
  async signIn(){calls.push('signIn');if(outcome instanceof Error)throw outcome;current=outcome;changes.forEach(callback=>callback(current));return current;},
  async signOut(){calls.push('signOut');current=null;changes.forEach(callback=>callback(null));},
  async token(force){calls.push(force?'token!':'token');return current?'t-'+current.uid+(force?'-fresh':''):null;}
 };
 return {calls,changes,client,outcome:value=>{outcome=value;},current:()=>current,sdk:{connect:cfg=>{calls.push('connect:'+cfg.projectId);return client;}}};
}
function sessionOf(fake,{flag=false,fetchStatus=200,body=config}={}){
 const storage=memory(),log=[];
 if(flag)storage.setItem(Session.FLAG,'1');
 const session=Session.create({storage,sdk:()=>fake&&fake.sdk,configUrl:'cfg.json',sdkUrl:'sdk.js',
  fetchImpl:async url=>{log.push(url);return reply(fetchStatus,body);},
  loadScript:async url=>{log.push(url);W.__loaded=true;}});
 return {session,storage,log};
}

(async()=>{
 // ---- the session -------------------------------------------------------------------------------------
 {  // creating a session and asking the flag do not load anything
  const {session,log}=sessionOf(fakeSdk());
  assert.equal(session.flagged(),false);assert.deepEqual(log,[]);
 }
 {  // sign-in: the configuration, the SDK, the popup; the flag only after the server confirms the right
  const fake=fakeSdk(),{session,storage,log}=sessionOf(fake);
  const account=await session.signIn();
  assert.equal(account.uid,'u1');assert.deepEqual(log,['cfg.json']);  // the SDK stub is already there: no script
  assert.equal(storage.getItem(Session.FLAG),null);
  session.markSignedIn();assert.equal(storage.getItem(Session.FLAG),'1');assert.equal(session.flagged(),true);
  assert.equal(await session.token(),'t-u1');assert.equal(await session.token(true),'t-u1-fresh');
  await session.signOut();
  assert.equal(storage.getItem(Session.FLAG),null);assert.equal(session.user,null);assert.equal(fake.calls.filter(call=>call==='signOut').length,1);
 }
 {  // BUG-009: prepare() loads the configuration and the SDK once; signInNow() calls the SDK in the same task, before any wait
  const fake=fakeSdk(),{session,log}=sessionOf(fake);
  assert.equal(session.ready,false);assert.deepEqual(log,[]);
  await rejects(session.signInNow(),'notready',Session.SessionError);assert(!fake.calls.includes('signIn'));
  await Promise.all([session.prepare(),session.prepare()]);
  assert.equal(session.ready,true);assert.deepEqual(log,['cfg.json']);assert.equal(fake.calls.filter(call=>call.startsWith('connect')).length,1);
  const pending=session.signInNow();  // no await between the call and the check: the SDK has been called synchronously
  assert.deepEqual(fake.calls.filter(call=>call==='signIn'),['signIn']);
  assert.equal((await pending).uid,'u1');
 }
 {  // BUG-009: a failed preload leaves the session not ready and gives the typed error (the retry on the next intent is in the browser test)
  const fake=fakeSdk(),{session}=sessionOf(fake,{fetchStatus:503});
  await rejects(session.prepare(),'config',Session.SessionError);assert.equal(session.ready,false);
 }
 {  // the SDK script is loaded only when the stub is absent
  delete W.GenealogyFirebase;const fake=fakeSdk(),holder={};
  const storage=memory(),log=[];
  const session=Session.create({storage,sdk:()=>holder.sdk,configUrl:'cfg.json',sdkUrl:'sdk.js',fetchImpl:async url=>{log.push(url);return reply(200,config);},loadScript:async url=>{log.push(url);holder.sdk=fake.sdk;}});
  await session.signIn();assert.deepEqual(log,['cfg.json','sdk.js']);
 }
 {  // restore: a stored session, or none (the flag is removed)
  const fake=fakeSdk({uid:'u9',email:'z@example.test',name:'Z'}),{session}=sessionOf(fake,{flag:true});
  assert.equal(session.flagged(),true);assert.equal((await session.restore()).uid,'u9');
  const none=sessionOf(fakeSdk(null),{flag:true});
  assert.equal(await none.session.restore(),null);assert.equal(none.storage.getItem(Session.FLAG),null);
 }
 {  // sign-in errors are typed
  for(const [code,type] of [['auth/popup-closed-by-user','cancelled'],['auth/cancelled-popup-request','cancelled'],['auth/popup-blocked','blocked'],['auth/network-request-failed','network'],['auth/internal-error','failed']]){
   const fake=fakeSdk();fake.outcome(Object.assign(new Error('x'),{code}));
   await rejects(sessionOf(fake).session.signIn(),type,Session.SessionError);
  }
 }
 {  // a missing or broken configuration is a 'config' error and is asked again next time
  await rejects(sessionOf(fakeSdk(),{fetchStatus:404}).session.signIn(),'config',Session.SessionError);
  await rejects(sessionOf(fakeSdk(),{body:{firebase:{}}}).session.signIn(),'config',Session.SessionError);
 }
 {  // sign-out in another place and another account are announced only after the right was confirmed
  const fake=fakeSdk(),{session,storage}=sessionOf(fake),events=[];
  session.on(event=>events.push(event));
  await session.signIn();
  fake.changes.forEach(callback=>callback(null));assert.deepEqual(events,[]);  // not confirmed yet: the page is still the guest's
  session.markSignedIn();
  fake.changes.forEach(callback=>callback(null));assert.deepEqual(events,['signedout']);
  session.markSignedIn();
  fake.changes.forEach(callback=>callback({uid:'u1'}));fake.changes.forEach(callback=>callback({uid:'u2'}));assert.deepEqual(events,['signedout','changed']);
  session.markSignedIn();storage.removeItem(Session.FLAG);listeners.storage({key:Session.FLAG,newValue:null});assert.deepEqual(events,['signedout','changed','signedout']);
  storage.removeItem(Session.FLAG);listeners.storage({key:Session.FLAG,newValue:null});assert.equal(events.length,3);  // once
 }
 {  // an own sign-out is not an event
  const fake=fakeSdk(),{session}=sessionOf(fake),events=[];
  session.on(event=>events.push(event));await session.signIn();session.markSignedIn();await session.signOut();assert.deepEqual(events,[]);
 }

 // ---- the source of the family mode ------------------------------------------------------------------------
 const tree=views[`${P}/tree`],people=lang=>views[`${P}/people?lang=${lang}`],details=(id,lang)=>views[`${P}/people/${id}/details?lang=${lang}`];
 const session={tokens:[],async token(force){this.tokens.push(!!force);return this.current?(force?'fresh':'tok'):null;},current:true};
 function transportOf(handler,extra={}){
  const log=[];
  const fetchImpl=async(url,init)=>{log.push({url,init});return handler(url,init,log);};
  return {log,transport:Family.transport({session,config,base:{presentation:{x:1},credits:[]},fetchImpl,...extra})};
 }
 const apiHandler=(overrides={})=>(url,init)=>{
  if(Object.hasOwn(overrides,url)){const answer=overrides[url];if(answer instanceof Error)throw answer;return typeof answer==='function'?answer(url,init):answer;}
  let m;
  if(url===`https://api.example${P}/tree`)return reply(200,tree,{ETag:'W/"t1"'});
  if(m=url.match(/\/people\?lang=(\w+)$/))return reply(200,people(m[1]),{ETag:'W/"p-'+m[1]+'"'});
  if(m=url.match(/\/people\/(\w+)\/details\?lang=(\w+)$/))return details(m[1],m[2])?reply(200,details(m[1],m[2]),{ETag:'W/"d"'}):reply(404,{});
  return reply(404,{});
 };
 {  // headers: Bearer token, no cache, no credentials; the views are the views
  const {transport,log}=transportOf(apiHandler());
  same(await transport.tree(),tree);same(await transport.people('ru'),people('ru'));
  const first=log[0];
  assert.equal(first.url,`https://api.example${P}/tree`);assert.equal(first.init.headers.Authorization,'Bearer tok');
  assert.equal(first.init.cache,'no-store');assert.equal(first.init.credentials,'omit');assert.equal(first.init.headers['If-None-Match'],undefined);
  const id=Object.keys(people('pl').people)[0];
  same(await transport.details(id,'pl'),details(id,'pl'));assert.match(log.at(-1).url,/\/people\/person_\d+\/details\?lang=pl$/);
 }
 {  // ETag is kept in memory and sent back; 304 returns the kept answer; another account's transport has none
  const {transport,log}=transportOf((url,init)=>init.headers['If-None-Match']?reply(304,'',{ETag:'W/"t1"'}):apiHandler()(url,init));
  const one=await transport.tree(),two=await transport.tree();
  same(two,one);assert.equal(log[1].init.headers['If-None-Match'],'W/"t1"');assert.equal(transport.stats.notModified,1);
  const other=transportOf(apiHandler());await other.transport.tree();assert.equal(other.log[0].init.headers['If-None-Match'],undefined);
 }
 {  // 401: one more try with a fresh token, then 'auth'; 403 is 'forbidden'; the rest as in the adapter
  session.tokens.length=0;
  const answers=[reply(401,{}),reply(200,tree,{ETag:'W/"t1"'})];
  const {transport,log}=transportOf(()=>answers.shift());
  same(await transport.tree(),tree);assert.deepEqual(session.tokens,[false,true]);assert.equal(log[1].init.headers.Authorization,'Bearer fresh');
  session.tokens.length=0;
  const always=transportOf(()=>reply(401,{}));await rejects(always.transport.tree(),'auth');assert.equal(always.log.length,2);  // not a loop
  for(const [status,type] of [[403,'forbidden'],[404,'notfound'],[429,'rate'],[500,'server'],[503,'server']])await rejects(transportOf(()=>reply(status,{})).transport.tree(),type);
  await rejects(transportOf(()=>{throw new TypeError('Failed to fetch');}).transport.tree(),'network');
  await rejects(transportOf(()=>reply(200,'not json')).transport.tree(),'corrupt');
  await rejects(transportOf(()=>reply(200,{...tree,kind:'people'})).transport.tree(),'corrupt');  // not the view that was asked for
  await rejects(transportOf(()=>reply(200,{...tree,schema:'other@1'})).transport.tree(),'corrupt');
  session.current=false;await rejects(transportOf(apiHandler()).transport.tree(),'auth');session.current=true;  // no account: nothing is sent
  const hung=transportOf((url,init)=>new Promise((resolve,reject)=>init.signal.addEventListener('abort',()=>reject(new Error('aborted')))),{timeout:20});
  await rejects(hung.transport.tree(),'network');
 }
 {  // GET /me (STORY-030): the account in the tree; personal, never kept as an ETag, an older API without it is "unknown"
  const answer={schema:'familyTree/me@1',personId:'person_0003',linkSource:'admin',isAdmin:false,canEditTree:false,stories:false};
  const me=`https://api.example${P}/me`;
  const {transport,log}=transportOf(apiHandler({[me]:reply(200,answer,{ETag:'W/"m"'})}));
  same(await transport.me(),{...answer,known:true,schema:undefined});
  assert.equal(log[0].url,me);assert.equal(log[0].init.headers.Authorization,'Bearer tok');assert.equal(log[0].init.cache,'no-store');assert.equal(log[0].init.credentials,'omit');
  await transport.me();assert.equal(log[1].init.headers['If-None-Match'],undefined);  // no ETag is kept for a personal answer
  same(await transportOf(apiHandler({[me]:reply(200,{...answer,personId:null,linkSource:null,isAdmin:true,canEditTree:true})})).transport.me(),
   {personId:null,linkSource:null,isAdmin:true,canEditTree:true,stories:false,known:true});
  same(await transportOf(apiHandler({[me]:reply(404,{error:'not_found'})})).transport.me(),Family.UNKNOWN);
  for(const [status,type] of [[401,'auth'],[403,'forbidden'],[429,'rate'],[503,'server']])await rejects(transportOf(()=>reply(status,{})).transport.me(),type);
  for(const bad of [{...answer,schema:'familyTree/view@1'},{...answer,personId:'Zofia'},{...answer,isAdmin:'yes'},{...answer,linkSource:'x'},{...answer,stories:undefined}])
   await rejects(transportOf(()=>reply(200,bad)).transport.me(),'corrupt');
  await rejects(transportOf(()=>reply(200,'not json')).transport.me(),'corrupt');
  // the adapter: one request per session, none for the guest; an answer after the session was closed is stale
  const family=new S.GenealogySource(transportOf(apiHandler({[me]:reply(200,answer)})).transport,{decode:async()=>{},createUrl:()=>'blob:x',revokeUrl(){}});
  const [a,b]=await Promise.all([family.me(),family.me()]);same(a,b);
  assert.equal(await new S.GenealogySource(new S.StaticSource({fetchImpl:async()=>{throw new Error('no request');}})).me(),null);
  let release;const held=new S.GenealogySource({me:()=>new Promise(resolve=>{release=resolve;})});
  const late=held.me();held.reset();release({...answer});const error=await rejects(late,'network');assert.equal(error.stale,true);
 }
 {  // POST /me/link (STORY-031): the self-link; the account comes from the token only, the answer is the account after it
  const answer={schema:'familyTree/me@1',personId:'person_0004',linkSource:'self',isAdmin:false,canEditTree:false,stories:true};
  const link=`https://api.example${P}/me/link`;
  const {transport,log}=transportOf(apiHandler({[link]:reply(200,answer)}));
  same(await transport.linkSelf('person_0004'),{personId:'person_0004',linkSource:'self',isAdmin:false,canEditTree:false,stories:true,known:true});
  assert.equal(log.length,1);assert.equal(log[0].url,link);assert.equal(log[0].init.method,'POST');
  assert.equal(log[0].init.body,'{"personId":"person_0004"}');  // no UID, no email: only the card
  assert.equal(log[0].init.headers.Authorization,'Bearer tok');assert.equal(log[0].init.headers['Content-Type'],'application/json');
  assert.equal(log[0].init.cache,'no-store');assert.equal(log[0].init.credentials,'omit');
  for(const [body,code] of [[{error:'card_taken'},'card_taken'],[{error:'already_linked'},'already_linked'],['not json','card_taken']]){
   const error=await rejects(transportOf(()=>reply(409,body)).transport.linkSelf('person_0004'),'conflict');assert.equal(error.code,code);
  }
  for(const [status,type] of [[401,'auth'],[403,'forbidden'],[404,'notfound'],[429,'rate'],[503,'server']])await rejects(transportOf(()=>reply(status,{})).transport.linkSelf('person_0004'),type);
  await rejects(transportOf(()=>{throw new TypeError('Failed to fetch');}).transport.linkSelf('person_0004'),'network');
  await rejects(transportOf(()=>reply(200,{...answer,schema:'familyTree/view@1'})).transport.linkSelf('person_0004'),'corrupt');
  const none=transportOf(()=>{throw new Error('no request');});
  for(const bad of ['../members/x','person_1',null,42])await rejects(none.transport.linkSelf(bad),'notfound');
  assert.equal(none.log.length,0);
  // the adapter: the answer becomes me() of the session (no new /me); a conflict drops the kept account; late answers are stale
  let meAsked=0;const me=`https://api.example${P}/me`,unlinked={...answer,personId:null,linkSource:null};
  const family=new S.GenealogySource(transportOf(apiHandler({[me]:()=>{meAsked++;return reply(200,unlinked);},[link]:reply(200,answer)})).transport,{decode:async()=>{},createUrl:()=>'blob:x',revokeUrl(){}});
  assert.equal((await family.me()).personId,null);
  assert.equal((await family.linkSelf('person_0004')).personId,'person_0004');
  assert.equal((await family.me()).personId,'person_0004');assert.equal(meAsked,1);
  const refused=new S.GenealogySource(transportOf(apiHandler({[me]:()=>{meAsked++;return reply(200,unlinked);},[link]:reply(409,{error:'already_linked'})})).transport,{decode:async()=>{},createUrl:()=>'blob:x',revokeUrl(){}});
  meAsked=0;await refused.me();await rejects(refused.linkSelf('person_0004'),'conflict');await refused.me();assert.equal(meAsked,2);  // asked again
  await rejects(new S.GenealogySource(new S.StaticSource({fetchImpl:async()=>{throw new Error('no request');}})).linkSelf('person_0004'),'notfound');  // a guest has none
  let release;const held=new S.GenealogySource({linkSelf:()=>new Promise(resolve=>{release=resolve;})});
  const late=held.linkSelf('person_0004');held.reset();release({personId:'person_0004'});const error=await rejects(late,'network');assert.equal(error.stale,true);
 }
 {  // GET /stories?people= (STORY-032): every page of the stories of a person, checked field by field, never cached
  const stored=JSON.parse(read('tests/fixtures/stories/e2e.json')).stories;
  const view=story=>{const {authorUid,updatedBy,...rest}=story;return {...rest,authorPersonId:authorUid==='u-member'?'person_0003':null,canEdit:false};};
  const mine=stored.filter(story=>story.personIds.includes('person_0003')).reverse().map(view);
  const first=`https://api.example${P}/stories?people=person_0003&limit=100`;
  const pages={[first]:reply(200,{stories:mine.slice(0,2),nextCursor:'c2'}),[first+'&cursor=c2']:reply(200,{stories:mine.slice(2),nextCursor:null})};
  const {transport,log}=transportOf(apiHandler(pages));
  const found=await transport.stories('person_0003');
  same(found.map(story=>story.id),mine.map(story=>story.id));
  same(log.map(item=>item.url),[first,first+'&cursor=c2']);
  for(const item of log){assert.equal(item.init.headers.Authorization,'Bearer tok');assert.equal(item.init.cache,'no-store');assert.equal(item.init.credentials,'omit');assert.equal(item.init.headers['If-None-Match'],undefined);}
  same(Object.keys(found[0]).sort(),['authorPersonId','body','canEdit','commentCount','createdAt','id','language','likeCount','likedByMe','participants','photos','title','version']);  // no UID of the author; the version is what a change is based on (STORY-033)
  assert.equal(found.find(story=>story.title==='Wakacje z wnuczką').body.find(s=>s.type==='mention').text,'wnuczka Zosia');
  for(const [status,type] of [[401,'auth'],[403,'forbidden'],[404,'notfound'],[429,'rate'],[503,'server']])await rejects(transportOf(()=>reply(status,{})).transport.stories('person_0003'),type);
  await rejects(transportOf(()=>{throw new TypeError('Failed to fetch');}).transport.stories('person_0003'),'network');
  const good=mine[0];
  for(const bad of [{...good,schema:'familyTree/story@2'},{...good,id:'short'},{...good,title:''},{...good,authorPersonId:'u-member'},{...good,body:[]},
    {...good,body:[{type:'html',text:'<b>x</b>'}]},{...good,body:[{type:'mention',personId:'person_0001',text:null}]},{...good,participants:[]},{...good,createdAt:'yesterday'},{...good,canEdit:'no'},{...good,version:0},{...good,version:'1'}])
   await rejects(transportOf(()=>reply(200,{stories:[bad],nextCursor:null})).transport.stories('person_0003'),'corrupt');
  await rejects(transportOf(()=>reply(200,{stories:{}})).transport.stories('person_0003'),'corrupt');
  await rejects(transportOf(()=>reply(200,'not json')).transport.stories('person_0003'),'corrupt');
  const none=transportOf(()=>{throw new Error('no request');});
  for(const bad of ['../me','person_1',null])await rejects(none.transport.stories(bad),'notfound');
  assert.equal(none.log.length,0);
  // the adapter: no cache (every opening asks again), none for the guest, a late answer is stale
  let asked=0;const family=new S.GenealogySource(transportOf(apiHandler({[first]:()=>{asked++;return reply(200,{stories:mine,nextCursor:null});}})).transport,{decode:async()=>{},createUrl:()=>'blob:x',revokeUrl(){}});
  await family.stories('person_0003');await family.stories('person_0003');assert.equal(asked,2);
  await rejects(new S.GenealogySource(new S.StaticSource({fetchImpl:async()=>{throw new Error('no request');}})).stories('person_0003'),'notfound');
  let release;const held=new S.GenealogySource({stories:()=>new Promise(resolve=>{release=resolve;})});
  const late=held.stories('person_0003');held.reset();release([]);const error=await rejects(late,'network');assert.equal(error.stale,true);
 }
 {  // GET /stories without `people` (STORY-036, the tab «Rodzinne historie»): every story of the family, every page, never cached
  const stored=JSON.parse(read('tests/fixtures/stories/e2e.json')).stories;
  const view=story=>{const {authorUid,updatedBy,...rest}=story;return {...rest,authorPersonId:null,canEdit:false};};
  const every=stored.slice().reverse().map(view),first=`https://api.example${P}/stories?limit=100`;
  const pages={[first]:reply(200,{stories:every.slice(0,5),nextCursor:'c2'}),[first+'&cursor=c2']:reply(200,{stories:[every[4],...every.slice(5)],nextCursor:null})};  // a repeated story is kept once
  const {transport,log}=transportOf(apiHandler(pages));
  const found=await transport.allStories();
  same(found.map(story=>story.id),every.map(story=>story.id));
  same(log.map(item=>item.url),[first,first+'&cursor=c2']);
  assert.equal(log[0].url.includes('people='),false);
  await rejects(transportOf(()=>reply(404,{})).transport.allStories(),'notfound');
  await rejects(transportOf(()=>reply(401,{})).transport.allStories(),'auth');
  await rejects(transportOf(()=>reply(200,{stories:{}})).transport.allStories(),'corrupt');
  let asked=0;const family=new S.GenealogySource(transportOf(apiHandler({[first]:()=>{asked++;return reply(200,{stories:every,nextCursor:null});}})).transport,{decode:async()=>{},createUrl:()=>'blob:x',revokeUrl(){}});
  await family.allStories();await family.allStories();assert.equal(asked,2);
  await rejects(new S.GenealogySource(new S.StaticSource({fetchImpl:async()=>{throw new Error('no request');}})).allStories(),'notfound');  // a guest has none
  let release;const held=new S.GenealogySource({allStories:()=>new Promise(resolve=>{release=resolve;})});
  const late=held.allStories();held.reset();release([]);const error=await rejects(late,'network');assert.equal(error.stale,true);
 }
 {  // writing a story (STORY-033): POST / PUT / DELETE / GET one — the request, the answer and every kind of failure
  const stored=JSON.parse(read('tests/fixtures/stories/e2e.json')).stories[0],{authorUid,updatedBy,...rest}=stored;
  const view={...rest,authorPersonId:'person_0003',canEdit:true},base=`https://api.example${P}/stories`;
  const body={id:stored.id,title:stored.title,language:'pl',body:[{type:'text',text:'x'}],participants:[{personId:'person_0003',via:['plus']}]};
  {  // POST: JSON body and Content-Type, the token, no cache, no credentials; the answer is the story with its version
   const {transport,log}=transportOf((url,init)=>reply(201,{story:view}));
   const saved=await transport.createStory(body);
   assert.equal(saved.id,stored.id);assert.equal(saved.version,1);assert.equal(saved.canEdit,true);
   const call=log[0];assert.equal(call.url,base);assert.equal(call.init.method,'POST');assert.equal(call.init.headers.Authorization,'Bearer tok');
   assert.equal(call.init.headers['Content-Type'],'application/json');assert.equal(call.init.cache,'no-store');assert.equal(call.init.credentials,'omit');
   same(JSON.parse(call.init.body),body);
  }
  {  // PUT with baseVersion at the address of the story; DELETE with ?baseVersion=; GET one
   const {transport,log}=transportOf((url,init)=>init.method==='DELETE'?reply(204,''):reply(200,{story:{...view,version:2}}));
   assert.equal((await transport.updateStory(stored.id,{...body,id:undefined,baseVersion:1})).version,2);
   assert.equal(log[0].url,`${base}/${stored.id}`);assert.equal(log[0].init.method,'PUT');
   assert.equal(await transport.deleteStory(stored.id,2),null);assert.equal(log[1].url,`${base}/${stored.id}?baseVersion=2`);assert.equal(log[1].init.method,'DELETE');assert.equal(log[1].init.body,undefined);
   assert.equal((await transport.story(stored.id)).id,stored.id);assert.equal(log[2].url,`${base}/${stored.id}`);assert.equal(log[2].init.method,undefined);
  }
  {  // every failure is a typed SourceError with the code of the server
   const failing=(status,answer)=>transportOf(()=>reply(status,answer)).transport.createStory(body);
   let error=await rejects(failing(400,{error:'validation',code:'title_invalid'}),'validation');assert.equal(error.code,'title_invalid');
   error=await rejects(failing(403,{error:'not_linked'}),'forbidden');assert.equal(error.code,'not_linked');
   error=await rejects(failing(403,{error:'forbidden'}),'forbidden');assert.equal(error.code,'forbidden');
   error=await rejects(failing(409,{error:'story_exists'}),'conflict');assert.equal(error.code,'story_exists');
   error=await rejects(transportOf(()=>reply(409,{error:'version_conflict'})).transport.updateStory(stored.id,{baseVersion:1}),'conflict');assert.equal(error.code,'version_conflict');
   error=await rejects(transportOf(()=>reply(404,{error:'story_not_found'})).transport.deleteStory(stored.id,1),'notfound');assert.equal(error.code,'story_not_found');
   await rejects(failing(413,{error:'request_too_large'}),'toolarge');
   await rejects(failing(429,{error:'rate_limited'}),'rate');
   for(const status of [500,503])await rejects(failing(status,{error:'unavailable'}),'server');
   await rejects(failing(403,'not json'),'forbidden');  // an answer without a code is still a refusal
   await rejects(transportOf(()=>{throw new TypeError('Failed to fetch');}).transport.createStory(body),'network');
   await rejects(failing(401,{}),'auth');
   await rejects(transportOf(()=>reply(201,{story:{...view,version:0}})).transport.createStory(body),'corrupt');  // a write answered with something else than a story
   await rejects(transportOf(()=>reply(201,'not json')).transport.createStory(body),'corrupt');
   const none=transportOf(()=>{throw new Error('no request');});
   await rejects(none.transport.updateStory('../me',{}),'notfound');await rejects(none.transport.deleteStory(stored.id,0),'validation');await rejects(none.transport.story('short'),'notfound');
   assert.equal(none.log.length,0);
  }
  {  // a request that does not answer in time is a failure of the network; limitTo shortens the limit
   const never=(url,init)=>new Promise((resolve,reject)=>init.signal.addEventListener('abort',()=>reject(new Error('aborted'))));  // a request that does not answer; the time limit aborts it, as fetch does
   const slow=transportOf(never,{timeout:20});
   await rejects(slow.transport.createStory(body),'network');
   const quick=transportOf(never,{timeout:60000});quick.transport.limitTo(20);await rejects(quick.transport.createStory(body),'network');
  }
  {  // the adapter: writes are never cached or shared, a guest has none, an answer after the session was closed is stale
   let asked=0;const family=new S.GenealogySource(transportOf(()=>{asked++;return reply(201,{story:view});}).transport,{decode:async()=>{},createUrl:()=>'blob:x',revokeUrl(){}});
   await family.createStory(body);await family.createStory(body);assert.equal(asked,2);
   const guest=new S.GenealogySource(new S.StaticSource({fetchImpl:async()=>{throw new Error('no request');}}));
   for(const call of [()=>guest.createStory(body),()=>guest.updateStory(stored.id,{}),()=>guest.deleteStory(stored.id,1),()=>guest.story(stored.id),()=>guest.recheckAccount()])await rejects(call(),'notfound');
   let release;const held=new S.GenealogySource({createStory:()=>new Promise(resolve=>{release=resolve;})});
   const late=held.createStory(body);held.reset();release(view);const stale=await rejects(late,'network');assert.equal(stale.stale,true);
   // recheckAccount asks /me again at every call and keeps the answer for me()
   let meAsked=0;const me={schema:'familyTree/me@1',personId:'person_0003',linkSource:'admin',isAdmin:false,canEditTree:false,stories:true};
   const checked=new S.GenealogySource(transportOf(apiHandler({[`https://api.example${P}/me`]:()=>{meAsked++;return reply(200,me);}})).transport,{decode:async()=>{},createUrl:()=>'blob:x',revokeUrl(){}});
   await checked.me();await checked.recheckAccount();await checked.recheckAccount();assert.equal(meAsked,3);await checked.me();assert.equal(meAsked,3);
  }
 }
 {  // the comments of a story (STORY-037): GET / POST / DELETE, the answers checked field by field, every failure a typed SourceError
  const stored=JSON.parse(read('tests/fixtures/stories/e2e.json')),story=stored.stories.find(item=>item.id==='e2eStory000000000005'),id=story.id,base=`https://api.example${P}/stories/${id}/comments`;
  const view=item=>({schema:'familyTree/story-comment@1',id:item.id,storyId:item.storyId,language:item.language,body:item.body,createdAt:item.createdAt,authorPersonId:item.authorUid==='u-gone'?null:'person_0003',mine:item.authorUid==='u-member',canDelete:item.authorUid==='u-member'});
  const mine=stored.comments.filter(item=>item.storyId===id).map(view);
  {  // GET: oldest first even if the answer is not, the token, no cache; nothing but the fields the screen reads is kept
   const {transport,log}=transportOf(()=>reply(200,{comments:[...mine].reverse()}));
   const found=await transport.comments(id);
   same(found.map(item=>item.id),mine.map(item=>item.id));assert.equal(log[0].url,base);assert.equal(log[0].init.method,undefined);
   assert.equal(log[0].init.headers.Authorization,'Bearer tok');assert.equal(log[0].init.cache,'no-store');assert.equal(log[0].init.credentials,'omit');assert.equal(log[0].init.headers['If-None-Match'],undefined);
   same(Object.keys(found[0]).sort(),['authorPersonId','body','canDelete','createdAt','id','language','mine','storyId']);assert.equal(found[2].authorPersonId,null);
   assert.equal(Object.isFrozen(found[0]),true);
   await transport.comments(id);assert.equal(log.length,2);assert.equal(log[1].init.headers['If-None-Match'],undefined);  // never cached, no ETag
  }
  {  // POST: exactly {id, language, body}; the answer is the comment and the number of comments now
   const sent={id:'AbCdEfGhIjKlMnOpQrSt',language:'uk',body:'Дякую!\nДо зустрічі'};
   const answer={comment:{...mine[0],id:sent.id,body:sent.body,language:'uk'},commentCount:4};
   const {transport,log}=transportOf(()=>reply(201,answer));
   const saved=await transport.createComment(id,sent);
   assert.equal(saved.comment.id,sent.id);assert.equal(saved.commentCount,4);assert.equal(log[0].url,base);assert.equal(log[0].init.method,'POST');
   assert.equal(log[0].init.headers['Content-Type'],'application/json');same(JSON.parse(log[0].init.body),sent);assert.equal(log[0].init.cache,'no-store');
   assert.equal((await transportOf(()=>reply(200,answer)).transport.createComment(id,sent)).commentCount,4);  // the repeat of the same comment: 200
   const none=transportOf(()=>{throw new Error('no request');});
   for(const bad of [null,{},{...sent,extra:1},{id:'short',language:'pl',body:'x'},{language:'pl',body:'x'}])await rejects(none.transport.createComment(id,bad),'validation');
   await rejects(none.transport.createComment('short',sent),'notfound');await rejects(none.transport.comments('../me'),'notfound');assert.equal(none.log.length,0);
  }
  {  // DELETE: the address of the comment, the number of comments now; a repeat is 404 comment_not_found
   const {transport,log}=transportOf(()=>reply(200,{commentCount:2}));
   same(await transport.deleteComment(id,mine[1].id),{commentCount:2});assert.equal(log[0].url,`${base}/${mine[1].id}`);assert.equal(log[0].init.method,'DELETE');assert.equal(log[0].init.body,undefined);
   const error=await rejects(transportOf(()=>reply(404,{error:'comment_not_found'})).transport.deleteComment(id,mine[1].id),'notfound');assert.equal(error.code,'comment_not_found');
   await rejects(transportOf(()=>{throw new Error('no request');}).transport.deleteComment(id,'short'),'notfound');
  }
  {  // every failure is a typed SourceError with the code of the server
   const request={id:'AbCdEfGhIjKlMnOpQrSt',language:'pl',body:'x'};
   const failing=(status,answer)=>transportOf(()=>reply(status,answer)).transport.createComment(id,request);
   let error=await rejects(failing(400,{error:'validation',code:'text_invalid'}),'validation');assert.equal(error.code,'text_invalid');
   error=await rejects(failing(403,{error:'not_linked'}),'forbidden');assert.equal(error.code,'not_linked');
   error=await rejects(failing(403,{error:'forbidden'}),'forbidden');assert.equal(error.code,'forbidden');
   error=await rejects(failing(404,{error:'story_not_found'}),'notfound');assert.equal(error.code,'story_not_found');
   error=await rejects(failing(409,{error:'comment_exists'}),'conflict');assert.equal(error.code,'comment_exists');
   error=await rejects(failing(409,{error:'comments_limit'}),'conflict');assert.equal(error.code,'comments_limit');
   await rejects(failing(413,{error:'request_too_large'}),'toolarge');await rejects(failing(429,{error:'rate_limited'}),'rate');await rejects(failing(401,{}),'auth');
   for(const status of [500,503])await rejects(failing(status,{error:'unavailable'}),'server');
   await rejects(transportOf(()=>{throw new TypeError('Failed to fetch');}).transport.comments(id),'network');
   for(const status of [403,404,429,503])await rejects(transportOf(()=>reply(status,{})).transport.comments(id),status===403?'forbidden':status===404?'notfound':status===429?'rate':'server');
   // answers that are not what they say are corrupt: never drawn
   const ok=mine[0];
   for(const bad of [{...ok,schema:'x'},{...ok,id:'short'},{...ok,storyId:'e2eStory000000000003'},{...ok,language:'de'},{...ok,body:''},{...ok,body:'x'.repeat(2001)},{...ok,createdAt:'yesterday'},
     {...ok,authorPersonId:'Anna'},{...ok,mine:'yes'},{...ok,canDelete:undefined}])await rejects(transportOf(()=>reply(200,{comments:[bad]})).transport.comments(id),'corrupt');
   await rejects(transportOf(()=>reply(200,{comments:{}})).transport.comments(id),'corrupt');await rejects(transportOf(()=>reply(200,'not json')).transport.comments(id),'corrupt');
   await rejects(transportOf(()=>reply(200,{comments:Array.from({length:201},(_,index)=>({...ok,id:String(index).padStart(20,'c')}))})).transport.comments(id),'corrupt');
   for(const bad of [{comment:ok},{comment:ok,commentCount:-1},{comment:ok,commentCount:1.5},{comment:ok,commentCount:'2'},{commentCount:2},{comment:{...ok,body:''},commentCount:1}])await rejects(transportOf(()=>reply(201,bad)).transport.createComment(id,request),'corrupt');
   for(const bad of [{},{commentCount:-1},{commentCount:0.5},{commentCount:null}])await rejects(transportOf(()=>reply(200,bad)).transport.deleteComment(id,ok.id),'corrupt');
  }
  {  // commentCount of a story view: missing is 0 (a platform before this story), a negative or fractional one is corrupt
   const {authorUid,updatedBy,...rest}=story,base2={...rest,authorPersonId:'person_0003',canEdit:false};
   assert.equal(Family.story(base2).commentCount,0);assert.equal(Family.story({...base2,commentCount:7}).commentCount,7);assert.equal(Family.story({...base2,commentCount:0}).commentCount,0);
   for(const bad of [-1,1.5,'3',null,Infinity,NaN])assert.throws(()=>Family.story({...base2,commentCount:bad}),error=>error.type==='corrupt');
  }
  {  // the adapter: never cached, a guest has none, an answer after the session was closed is stale
   let asked=0;const family=new S.GenealogySource(transportOf(()=>{asked++;return reply(200,{comments:mine});}).transport,{decode:async()=>{},createUrl:()=>'blob:x',revokeUrl(){}});
   await family.comments(id);await family.comments(id);assert.equal(asked,2);
   const guest=new S.GenealogySource(new S.StaticSource({fetchImpl:async()=>{throw new Error('no request');}}));
   for(const call of [()=>guest.comments(id),()=>guest.createComment(id,{}),()=>guest.deleteComment(id,'AbCdEfGhIjKlMnOpQrSt')])await rejects(call(),'notfound');
   let release;const held=new S.GenealogySource({comments:()=>new Promise(resolve=>{release=resolve;})});
   const late=held.comments(id);held.reset();release([]);const stale=await rejects(late,'network');assert.equal(stale.stale,true);
  }
 }
 {  // the likes of a story (STORY-038): GET /likes, PUT and DELETE /like (no body), the answers checked field by field, every failure a typed SourceError
  const id='e2eStory000000000005',base=`https://api.example${P}/stories/${id}`;
  const list={likeCount:3,likedByMe:true,likes:[{personId:'person_0003',createdAt:'2026-12-01T10:00:00.000Z'},{personId:null,createdAt:'2026-12-02T10:00:00.000Z'},{personId:'person_0001',createdAt:'2026-12-03T10:00:00.000Z'}]};
  {  // GET: the state and the likers as the server ordered them, the token, no cache; PUT and DELETE: no body, the state after the call
   const {transport,log}=transportOf(()=>reply(200,list));
   const found=await transport.likes(id);
   assert.equal(found.likeCount,3);assert.equal(found.likedByMe,true);same(found.likes.map(item=>item.personId),['person_0003',null,'person_0001']);
   assert.equal(log[0].url,`${base}/likes`);assert.ok(log[0].init.headers.Authorization);
   await transport.likes(id);assert.equal(log[1].init.headers['If-None-Match'],undefined);  // never cached, no ETag
   const put=transportOf(()=>reply(200,{likeCount:4,likedByMe:true}));
   same(await put.transport.putLike(id),{likeCount:4,likedByMe:true});assert.equal(put.log[0].url,`${base}/like`);assert.equal(put.log[0].init.method,'PUT');assert.equal(put.log[0].init.body,undefined);assert.equal(put.log[0].init.headers['Content-Type'],undefined);
   const del=transportOf(()=>reply(200,{likeCount:2,likedByMe:false}));
   same(await del.transport.deleteLike(id),{likeCount:2,likedByMe:false});assert.equal(del.log[0].init.method,'DELETE');assert.equal(del.log[0].init.body,undefined);
   const none=transportOf(()=>{throw new Error('no request');});
   await rejects(none.transport.likes('../me'),'notfound');await rejects(none.transport.putLike('short'),'notfound');assert.equal(none.log.length,0);
  }
  {  // the failures
   let error;
   for(const call of ['likes','putLike','deleteLike']){
    error=await rejects(transportOf(()=>reply(403,{error:'not_linked'})).transport[call](id),'forbidden');assert.equal(error.code,'not_linked');
    error=await rejects(transportOf(()=>reply(403,{error:'forbidden'})).transport[call](id),'forbidden');assert.equal(error.code,'forbidden');
    error=await rejects(transportOf(()=>reply(404,{error:'story_not_found'})).transport[call](id),'notfound');assert.equal(error.code,'story_not_found');
    await rejects(transportOf(()=>reply(429,{error:'rate_limited'})).transport[call](id),'rate');
    await rejects(transportOf(()=>reply(503,{error:'unavailable'})).transport[call](id),'server');
    await rejects(transportOf(()=>reply(500,{})).transport[call](id),'server');
    await rejects(transportOf(()=>{throw new TypeError('Failed to fetch');}).transport[call](id),'network');
   }
  }
  {  // a wrong answer is corrupt, never drawn
   for(const bad of [{},{likeCount:-1,likedByMe:true,likes:[]},{likeCount:1.5,likedByMe:true,likes:[]},{likeCount:1,likedByMe:'yes',likes:[]},{likeCount:1,likedByMe:true},
     {...list,likes:[{personId:'Anna',createdAt:'2026-12-01T10:00:00.000Z'}]},{...list,likes:[{personId:'person_0001',createdAt:'yesterday'}]},{...list,likes:[null]},{...list,likes:{}},
     {...list,likes:Array.from({length:501},()=>({personId:null,createdAt:'2026-12-01T10:00:00.000Z'}))}])await rejects(transportOf(()=>reply(200,bad)).transport.likes(id),'corrupt');
   for(const bad of [{},{likeCount:-1,likedByMe:true},{likeCount:1},{likedByMe:true},{likeCount:'1',likedByMe:true},{likeCount:1,likedByMe:1}])for(const call of ['putLike','deleteLike'])await rejects(transportOf(()=>reply(200,bad)).transport[call](id),'corrupt');
   await rejects(transportOf(()=>reply(200,'not json')).transport.likes(id),'corrupt');
  }
  {  // likeCount and likedByMe of a story view: missing is 0 / false (a platform before this story), a wrong one is corrupt
   const base2=JSON.parse(read('tests/fixtures/stories/e2e.json')).stories[0];
   const view={schema:'familyTree/story@1',...Object.fromEntries(Object.entries(base2).filter(([key])=>!['authorUid','updatedBy'].includes(key))),authorPersonId:null,canEdit:false};
   assert.equal(Family.story(view).likeCount,0);assert.equal(Family.story(view).likedByMe,false);
   assert.equal(Family.story({...view,likeCount:7,likedByMe:true}).likeCount,7);assert.equal(Family.story({...view,likeCount:7,likedByMe:true}).likedByMe,true);
   for(const bad of [-1,1.5,'3',null,Infinity,NaN])assert.throws(()=>Family.story({...view,likeCount:bad}),error=>error.type==='corrupt');
   for(const bad of ['true',1,null])assert.throws(()=>Family.story({...view,likedByMe:bad}),error=>error.type==='corrupt');
  }
  {  // the adapter: never cached, a guest has none, an answer after the session was closed is stale
   let asked=0;const family=new S.GenealogySource(transportOf(()=>{asked++;return reply(200,list);}).transport,{decode:async()=>{},createUrl:()=>'blob:x',revokeUrl(){}});
   await family.likes(id);await family.likes(id);assert.equal(asked,2);
   const guest=new S.GenealogySource(new S.StaticSource({fetchImpl:async()=>{throw new Error('no request');}}));
   for(const call of [()=>guest.likes(id),()=>guest.putLike(id),()=>guest.deleteLike(id)])await rejects(call(),'notfound');
   let release;const held=new S.GenealogySource({putLike:()=>new Promise(resolve=>{release=resolve;})});
   const late=held.putLike(id);held.reset();release({likeCount:1,likedByMe:true});const stale=await rejects(late,'network');assert.equal(stale.stale,true);
  }
 }
 {  // the texts of web/family-stories.js: a mention shows its own text, else the name of the card now, else the saved name
  const box={window:{}};vm.createContext(box);vm.runInContext(read('web/family-stories.js'),box);
  const T=box.window.GenealogyStories,names={person_0001:'Zofia Testowa',person_0002:'ApiOjciec Testowy'},nameOf=id=>names[id]??null;
  const story=JSON.parse(read('tests/fixtures/stories/e2e.json')).stories.find(item=>item.title==='Wakacje z wnuczką');
  assert.equal(T.excerpt(story,nameOf),'Latem wnuczka Zosia pojechała z ApiOjciec Testowy i z Henryk Dawny nad jezioro.\nWieczorem stary Henryk opowiadał bajki.');
  assert.equal(T.mentionLabel({personId:'person_0002',text:null,savedName:'Jan Testowy'},nameOf),'ApiOjciec Testowy');
  assert.equal(T.mentionLabel({personId:'person_0099',text:null,savedName:'Henryk Dawny'},nameOf),'Henryk Dawny');
  assert.equal(T.SHOWN,3);
 }
 // the portraits: Firestore documents, Storage objects
 const hash=char=>char.repeat(64),obj=(char,file)=>`apps/familyTree/photos/${hash(char)}/${file}`;
 const doc=(id,char,thumbObject=obj(char,'thumb-fit360x480-q87.jpg'))=>({name:`projects/demo/databases/(default)/documents/apps/familyTree/photos/${id}`,
  fields:{schema:{stringValue:'familyTree/photo@1'},personId:{stringValue:id},original:{mapValue:{fields:{object:{stringValue:obj(char,'original.png')},size:{integerValue:'10'}}}},
   thumb:{mapValue:{fields:{object:{stringValue:thumbObject},width:{integerValue:'270'},height:{integerValue:'360'}}}}}});
 {
  const pages=[{documents:[doc('person_0001','a'),doc('person_0002','b',obj('b','../x.jpg')),{...doc('person_0003','c'),name:'projects/demo/databases/(default)/documents/apps/familyTree/photos/person_0009'}],nextPageToken:'next'},{documents:[doc('person_0004','d')]}];
  const {transport,log}=transportOf(()=>reply(200,pages.shift()));
  const portraits=await transport.portraits();
  assert.deepEqual(Object.keys(portraits),['person_0001','person_0004']);  // a document that is not of this format means initials, not an error
  same(portraits.person_0001,{thumb:obj('a','thumb-fit360x480-q87.jpg'),original:obj('a','original.png'),width:270,height:360});
  assert.match(log[0].url,/^https:\/\/firestore\.googleapis\.com\/v1\/projects\/demo\/databases\/\(default\)\/documents\/apps\/familyTree\/photos\?pageSize=300$/);
  assert.match(log[1].url,/pageToken=next$/);assert.equal(log[0].init.headers.Authorization,'Bearer tok');
  assert.equal(transport.stats.photoDocuments,4);
 }
 {  // an object: Authorization: Firebase, alt=media, a low priority for a thumbnail, no token in the address
  const {transport,log}=transportOf(()=>reply(200,'x'));
  const entry={thumb:obj('a','thumb-fit360x480-q87.jpg'),original:obj('a','original.png')};
  await transport.thumbBlob(entry);await transport.originalBlob(entry);
  assert.equal(log[0].url,`https://firebasestorage.googleapis.com/v0/b/demo.firebasestorage.app/o/${encodeURIComponent(entry.thumb)}?alt=media`);
  assert.equal(log[0].init.headers.Authorization,'Firebase tok');assert.equal(log[0].init.priority,'low');assert.equal(log[1].init.priority,undefined);
  for(const item of log)assert(!/token=/i.test(item.url));
  await rejects(transportOf(()=>reply(404,{})).transport.thumbBlob(entry),'notfound');
  await rejects(transportOf(()=>reply(403,{})).transport.thumbBlob(entry),'forbidden');
 }
 {  // the adapter: the mode 'family', portraits asked once, an original as an object URL of the session, released with it
  const created=[],revoked=[];let n=0;
  const handler=url=>url.startsWith('https://firestore.')?reply(200,{documents:[doc('person_0001','a')]}):url.startsWith('https://firebasestorage.')?reply(200,'image'):apiHandler()(url,{headers:{}});
  const log=[],fetchImpl=async(url,init)=>{log.push(url);return handler(url,init);};
  const source=S.create('family',{session,config,base:{presentation:{},credits:[]},fetchImpl,adapter:{decode:async()=>{},createUrl:()=>{created.push(++n);return 'blob:'+n;},revokeUrl:url=>revoked.push(url)}});
  const [thumb,thumbAgain]=await Promise.all([source.thumb('person_0001'),source.thumb('person_0001')]);
  assert.equal(thumb,thumbAgain);assert.equal(log.filter(url=>url.startsWith('https://firestore.')).length,1);
  const original=await source.original('person_0001');assert.equal(original,'blob:2');assert.equal(await source.original('person_0001'),original);
  await rejects(source.thumb('person_0002'),'notfound');  // no document: no portrait
  source.reset();assert.deepEqual(revoked.sort(),['blob:1','blob:2']);  // nothing of the account stays
  assert.equal((await source.meta()).updatedOn,null);assert.equal(source.stats.objects,2);
 }
 {  // a failed list is not cached: the next thumbnail asks again; the session does not end by it
  let calls=0;
  const source=S.create('family',{session,config,base:{},fetchImpl:async url=>{if(url.startsWith('https://firestore.')){calls++;return calls===1?reply(503,{}):reply(200,{documents:[doc('person_0001','a')]});}return reply(200,'image');},
   adapter:{decode:async()=>{},createUrl:()=>'blob:x',revokeUrl(){}}});
  await rejects(source.thumb('person_0001'),'server');assert.equal(await source.thumb('person_0001'),'blob:x');assert.equal(calls,2);
 }
 {  // an answer that arrives after the session was closed is stale, whatever it says (no state is changed by a late 401/403/network error)
  for(const failure of [()=>reply(401,{}),()=>reply(403,{}),()=>{throw new TypeError('Failed to fetch');}]){
   let release;const gate=new Promise(resolve=>release=resolve);
   const source=S.create('family',{session,config,base:{},fetchImpl:async url=>{await gate;return url.startsWith('https://firestore.')?reply(200,{documents:[doc('person_0001','a')]}):failure();},adapter:{decode:async()=>{},createUrl:()=>'blob:z',revokeUrl(){}}});
   const pending=source.thumb('person_0001');source.reset();release();
   const error=await rejects(pending,'network');assert.equal(error.stale,true);
  }
 }
 {  // a token that cannot be had: network for the SDK's network codes, otherwise auth
  const failing=code=>({async token(){throw Object.assign(new Error('token'),{code});}});
  for(const [code,type] of [['auth/network-request-failed','network'],['auth/user-token-expired','auth'],[undefined,'auth']]){
   const transport=Family.transport({session:failing(code),config,base:{},fetchImpl:async()=>reply(200,tree)});
   await rejects(transport.tree(),type);
  }
 }
 {  // the time limit covers the reading of the body
  const hang=(url,init)=>Promise.resolve({ok:true,status:200,headers:{get:()=>null},text:()=>new Promise((resolve,reject)=>init.signal.addEventListener('abort',()=>reject(new Error('aborted'))))});
  await rejects(Family.transport({session,config,base:{},fetchImpl:hang,timeout:20}).tree(),'network');
 }
 {  // the API address must be an https origin without a path
  for(const baseUrl of ['http://api.example','https://api.example/v1','https://api.example/?x=1','https://user@api.example','api.example',42]){
   await rejects(sessionOf(fakeSdk(),{body:{...config,api:{baseUrl}}}).session.signIn(),'config',Session.SessionError);
  }
  await sessionOf(fakeSdk(),{body:{...config,api:{baseUrl:'https://api.example/'}}}).session.signIn();
 }
 console.log('Family mode: session (flag, SDK on demand, restore, sign-in errors, events), API source (Bearer, ETag/304, 401 refresh, typed errors, timeout), /me (STORY-030), /me/link (STORY-031), stories (STORY-032), portraits (Firestore documents, Storage objects, release) verified.');
})().catch(error=>{console.error(error);process.exit(1);});
