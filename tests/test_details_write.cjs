// TC-UNIT-DETAILS-WRITE (STORY-045): the rules of editing the Details of a person on the site, without a browser - limits and
// the mirror of the server, the request of the API (against the shared contract), the 409 choice, the failure kinds, and the
// transport of the family mode (GET .../details/edit, PUT .../details). Synthetic text only; typed text is never printed.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const root=path.join(__dirname,'..'),read=file=>fs.readFileSync(path.join(root,file),'utf8');
const contract=JSON.parse(read('tests/fixtures/details-edit/contract.json'));
const context={window:{addEventListener(){}},structuredClone,URL,AbortController,setTimeout,clearTimeout};vm.createContext(context);
for(const name of ['data-source','family-session','family-source','details-write'])vm.runInContext(read('web/'+name+'.js'),context);
const W=context.window.GenealogyDetailsEditWrite,S=context.window.GenealogyDataSource,Family=context.window.GenealogyFamilySource;
const same=(a,b)=>assert.equal(JSON.stringify(a),JSON.stringify(b));  // objects of the vm context are not reference-equal to ours
const rejects=async(promise,type)=>{try{await promise;}catch(error){assert(error instanceof S.SourceError,String(error));assert.equal(error.type,type,error.message);return error;}assert.fail('did not reject: '+type);};
const clone=value=>JSON.parse(JSON.stringify(value));
const H=char=>char.repeat(64);
const field=(state,value,polish,version)=>({state,value,polish,version:version||H('a')});
const edit=(over={},fields={})=>({schema:'familyTree/details-edit@1',personId:'person_0005',language:'pl',version:H('b'),isLiving:false,
  fields:{patronymic:field('empty',null,null,H('1')),notes:field('empty',null,null,H('2')),deathPlace:field('empty',null,null,H('3')),...fields},...over});
const PLACE={city:'Kraków',region:null,country:'Polska'};

const cases={};
const test=(name,run)=>{cases[name]=run;};

test('test_TC_STORY_045_10_limits_are_the_contract_and_the_boundaries_hold',()=>{
  const L=contract.limits;
  same(W.LIMITS,{patronymic:L.patronymic,deathPlacePart:L.deathPlacePart,notes:L.notes,bodyBytes:L.bodyBytes,counterFromPercent:L.counterFromPercent});
  const form=(over={})=>({patronymic:'',notes:'',city:'',region:'',country:'',...over});
  const run=(f,language='pl')=>W.validate(f,{language,isLiving:false});
  same(run(form({patronymic:'a'.repeat(80),notes:'b'.repeat(5000),city:'c'.repeat(120),region:'d'.repeat(120),country:'e'.repeat(120)})),{});
  same(run(form({patronymic:'a'.repeat(81),notes:'b'.repeat(5001),city:'c'.repeat(121),region:'d'.repeat(121),country:'e'.repeat(121)})),
    {patronymic:'tooLong',notes:'tooLong',city:'tooLong',region:'tooLong',country:'tooLong'});
  same(run(form({notes:'😀'.repeat(5000),patronymic:'😀'.repeat(80)})),{});  // code points, not UTF-16 units
  same(run(form({notes:'😀'.repeat(5001)})),{notes:'tooLong'});
  same(run(form({patronymic:'  '+'a'.repeat(80)+'  ',notes:'\n\n'+'b'.repeat(5000)+'\r\n'})),{});  // trimmed before counting
  same(run(form({patronymic:'   ',notes:' \n\t ',city:' '})),{});  // spaces only = empty = a removal, not an error
  same(run(form({patronymic:'a\nb',city:'x\ty'})),{patronymic:'invalid',city:'invalid'});  // no line break or tab in a one-line field
  same(run(form({notes:'a\nb\tc'})),{});  // line breaks and tabs stay in the notes
  same(run(form({notes:'a\u0000b',patronymic:'a\u0007'})),{patronymic:'invalid',notes:'invalid'});
  same(run(form({notes:'a\u0085b'})),{notes:'invalid'});  // C1 control characters: as the server
  same(run(form({notes:'a\uD800b'})),{notes:'invalid'});  // a lone surrogate
  same(run(form({notes:'тест',patronymic:'Иванович'}),'pl'),{patronymic:'cyrillic',notes:'cyrillic'});  // no Cyrillic in the Polish record
  same(run(form({notes:'тест',patronymic:'Иванович'}),'ru'),{});
  same(W.validate(form({city:'x'.repeat(500)}),{language:'pl',isLiving:true}),{});  // a living person has no death place: not checked, not sent
  assert.equal(W.length('😀a'),2);assert.equal(W.normalize(' a\r\nb \n'),'a\nb');assert.equal(W.clean('  '),null);assert.equal(W.clean(' x '),'x');
});

test('test_TC_STORY_045_23_counter_shows_from_ninety_percent',()=>{
  same(W.counter('a'.repeat(4499)),{show:false,count:4499,max:5000,over:false});
  same(W.counter('a'.repeat(4500)),{show:true,count:4500,max:5000,over:false});
  same(W.counter('a'.repeat(5001)),{show:true,count:5001,max:5000,over:true});
  same(W.counter(' '+'a'.repeat(100)+' '),{show:false,count:100,max:5000,over:false});  // counted as the server counts: trimmed
  same(W.counter('a'.repeat(72),'patronymic'),{show:true,count:72,max:80,over:false});
  assert.equal(W.counter('a'.repeat(108),'part').show,true);
});

test('test_TC_STORY_045_01_request_equals_the_contract_and_carries_only_the_changed_fields',()=>{
  const before=contract.get.response,form=W.fromEdit(before);
  same(form,{patronymic:'',notes:'Outdated synthetic test note.',city:'',region:'',country:''});
  same(W.changed(form,before),[]);
  const body=W.request({language:'en',baseVersion:before.version,form:{...form,notes:'Synthetic corrected note.'},edit:before});
  same(body,contract.put.request.body);  // byte for byte the example of the shared contract
  same(W.changed({...form,notes:'Synthetic corrected note.'},before),['notes']);
  same(W.changed({...form,notes:'  Outdated synthetic test note.\r\n'},before),[]);  // only the ends differ: no change, nothing is sent
  // remove: an emptied field is null, not an empty string; spaces only is a removal too
  same(W.request({language:'en',baseVersion:before.version,form:{...form,notes:'  \n'},edit:before}).fields,{notes:null});
  same(W.request({language:'en',baseVersion:before.version,form:{...form,notes:''},edit:before}),{...contract.put.removeRequestBody,confirm:[]});
  // confirm only: no field, one name
  same(W.request({language:'en',baseVersion:before.version,form,edit:before,confirm:['notes']}),contract.put.confirmRequestBody);
  const body2=W.request({language:'en',baseVersion:before.version,form:{...form,patronymic:' Ola ',notes:'x'},edit:before,confirm:['notes','bogus']});
  same(Object.keys(body2.fields),['patronymic','notes']);same(body2.confirm,['notes']);
  assert.equal(JSON.stringify(body).includes('author'),false);assert.equal(JSON.stringify(body).includes('uid'),false);  // the author is the token's, never the body's
});

test('test_TC_STORY_045_23_death_place_is_all_three_parts_or_null_and_never_for_a_living_person',()=>{
  const dead=edit({},{deathPlace:field('current',PLACE,PLACE,H('4'))}),form=W.fromEdit(dead);
  same(form,{patronymic:'',notes:'',city:'Kraków',region:'',country:'Polska'});
  const body=W.request({language:'pl',baseVersion:dead.version,form:{...form,region:' Małopolska '},edit:dead});
  same(body.fields,{deathPlace:{city:'Kraków',region:'Małopolska',country:'Polska'}});  // all three parts, trimmed
  same(W.request({language:'pl',baseVersion:dead.version,form:{...form,city:'',country:''},edit:dead}).fields,{deathPlace:null});  // every part emptied
  same(W.request({language:'pl',baseVersion:dead.version,form:{...form,city:'',country:'',region:'R'},edit:dead}).fields,{deathPlace:{city:null,region:'R',country:null}});
  const living=edit({isLiving:true});
  same(W.changed({patronymic:'',notes:'',city:'X',region:'Y',country:'Z'},living),[]);  // hidden for a living person: never sent
  same(W.request({language:'pl',baseVersion:living.version,form:{patronymic:'',notes:'',city:'X',region:'Y',country:'Z'},edit:living}).fields,{});
});

test('test_TC_STORY_045_28_the_409_choice_is_by_field_version',()=>{
  const y=contract.put.response409.yourEditBase,c=contract.put.response409.body.edit;
  same(W.differing(y,c),contract.put.response409.differingFields);  // the oracle of the shared contract
  const mine=W.fromEdit(y);
  // I typed a note; the other editor changed patronymic and notes: notes clash, patronymic is not mine
  same(W.clashes({...mine,notes:'My own note'},y,c),['notes']);
  same(W.clashes({...mine,notes:'Synthetic note from the other editor.'},y,c),[]);  // I typed what is there now: no clash
  same(W.clashes({...mine,patronymic:'Mine'},y,c),['patronymic']);
  same(W.clashes(mine,y,c),[]);  // nothing of mine changed: nothing to choose
  // another field only: no clash on my field
  const other=clone(y);other.fields.patronymic.version=H('9');other.fields.patronymic.value='Cudzy';
  same(W.differing(y,other),['patronymic']);same(W.clashes({...mine,notes:'Mine'},y,other),[]);
  // "Użyj aktualnej" and "Wczytaj aktualną wersję": the current value, only of the fields named
  const typed={...mine,notes:'Mine',patronymic:'Mine too'};
  same(W.useCurrent(typed,c,['notes']),{...typed,notes:'Synthetic note from the other editor.'});
  same(W.useCurrent(typed,c,['patronymic','notes']),{...typed,patronymic:'Syntetyczny',notes:'Synthetic note from the other editor.'});
  same(W.useCurrent({...mine,city:'X'},c,['deathPlace']),{...mine,city:'Kraków',region:'',country:'Polska'});
  // the second save carries the version the page last saw, and the changes against that state
  const next=W.request({language:'pl',baseVersion:c.version,form:{...typed},edit:c});
  assert.equal(next.baseVersion,c.version);same(Object.keys(next.fields),['patronymic','notes']);
});

test('test_TC_STORY_045_29_marks_are_characters',()=>{
  same(W.marks.current,{char:'✓',key:'current'});same(W.marks.stale,{char:'!',key:'stale'});same(W.marks.empty,{char:'○',key:'empty'});
});

test('test_TC_STORY_045_20_failure_kinds',()=>{
  const e=(type,extra={})=>new S.SourceError(type,type,extra);
  same(W.failure(e('auth',{status:401})),{kind:'session'});
  same(W.failure(e('forbidden',{status:403})),{kind:'forbidden'});
  same(W.failure(e('conflict',{status:409})),{kind:'conflict'});
  same(W.failure(e('network')),{kind:'offline'});
  same(W.failure(e('rate',{status:429})),{kind:'rate'});
  same(W.failure(e('toolarge',{status:413})),{kind:'tooLarge'});
  same(W.failure(e('notfound',{status:404})),{kind:'gone'});
  same(W.failure(e('server',{status:503,code:'editing_off'})),{kind:'off'});
  same(W.failure(e('server',{status:503,code:'unavailable'})),{kind:'error'});
  same(W.failure(e('server',{status:500})),{kind:'error'});
  same(W.failure(e('validation',{status:422,code:'text_too_long'})),{kind:'validation',code:'text_too_long',field:'tooLong'});
  same(W.failure(e('validation',{status:422,code:'cyrillic_in_polish'})).field,'cyrillic');
  same(W.failure(e('validation',{status:422,code:'death_place_living'})).field,'living');
  same(W.failure(e('validation',{status:422,code:'not_stale'})).field,'notStale');
  same(W.failure(e('validation',{status:400,code:'request_invalid'})).field,'invalid');
  same(W.failure(null),{kind:'error'});
});

// ---- the transport of the family mode -----------------------------------------------------------------------------
const config={schema:'familyTree/web-config@1',firebase:{apiKey:'k',authDomain:'d.example',projectId:'demo',appId:'a',storageBucket:'demo.firebasestorage.app'},api:{baseUrl:'https://api.example'}};
const reply=(status,body)=>({ok:status>=200&&status<300,status,headers:{get:()=>null},text:async()=>typeof body==='string'?body:JSON.stringify(body),json:async()=>typeof body==='string'?JSON.parse(body):body});
const session={async token(force){return force?'fresh':'tok';},current:true};
const transportOf=handler=>{const log=[];return {log,transport:Family.transport({session,config,base:{},fetchImpl:async(url,init)=>{log.push({url,init});return handler(url,init);}})};};
const P='/v1/family-tree';

test('test_TC_STORY_045_01_transport_reads_and_writes_as_the_contract',async()=>{
  const get=contract.get,put=contract.put;
  const {transport,log}=transportOf(()=>reply(200,get.response));
  const view=await transport.detailsEdit('person_0001','en');
  same(view,get.response);assert.equal(log[0].url,'https://api.example'+get.request.path);assert.equal(log[0].init.method,undefined);
  assert.equal(log[0].init.headers.Authorization,'Bearer tok');assert.equal(log[0].init.cache,'no-store');assert.equal(log[0].init.credentials,'omit');
  assert.equal(Object.isFrozen(view)&&Object.isFrozen(view.fields.notes),true);
  const w=transportOf(()=>reply(200,put.response200));
  const result=await w.transport.saveDetails('person_0001',put.request.body);
  same(result.changedFields,['notes']);same(result.edit,put.response200.edit);assert.equal(result.unchanged,false);
  assert.equal(w.log[0].url,'https://api.example'+put.request.path);assert.equal(w.log[0].init.method,'PUT');
  assert.equal(w.log[0].init.body,JSON.stringify(put.request.body));assert.equal(w.log[0].init.headers['Content-Type'],'application/json');
  assert.equal(w.log.length,1);
  // a person that is not of the tree and a language that is not one: nothing is sent
  const none=transportOf(()=>{throw new Error('no request');});
  for(const bad of ['../x','person_1',null])await rejects(none.transport.detailsEdit(bad,'pl'),'notfound');
  await rejects(none.transport.detailsEdit('person_0001','de'),'validation');
  await rejects(none.transport.saveDetails('person_0001',null),'validation');
  assert.equal(none.log.length,0);
});

test('test_TC_STORY_045_09_transport_errors_carry_the_server_code_and_the_current_state',async()=>{
  const c=contract.put.response409.body;
  const conflict=await rejects(transportOf(()=>reply(409,c)).transport.saveDetails('person_0005',{...contract.put.request.body}),'conflict');
  assert.equal(conflict.code,'version_conflict');same(conflict.edit,c.edit);
  const damaged=await rejects(transportOf(()=>reply(409,{error:'version_conflict',edit:{schema:'x'}})).transport.saveDetails('person_0005',{}),'conflict');assert.equal(damaged.edit,null);
  for(const [status,type,code] of [[401,'auth',null],[403,'forbidden','forbidden'],[404,'notfound','person_not_found'],[413,'toolarge','request_too_large'],[429,'rate','rate_limited'],[400,'validation','request_invalid'],
    [422,'validation','text_too_long'],[422,'validation','cyrillic_in_polish'],[503,'server','editing_off'],[503,'server','unavailable'],[500,'server',null]]){
    const error=await rejects(transportOf(()=>reply(status,code?{error:code}:{})).transport.saveDetails('person_0001',{}),type);
    assert.equal(error.code,code);assert.equal(error.status,status);
  }
  await rejects(transportOf(()=>{throw new TypeError('Failed to fetch');}).transport.saveDetails('person_0001',{}),'network');
  await rejects(transportOf(()=>reply(200,'not json')).transport.saveDetails('person_0001',{}),'corrupt');
  await rejects(transportOf(()=>reply(200,{...contract.put.response200,personId:'person_0002'})).transport.saveDetails('person_0001',{language:'en'}),'corrupt');
  await rejects(transportOf(()=>reply(200,{...contract.put.response200,staleLanguages:['pl']})).transport.saveDetails('person_0001',{language:'en'}),'corrupt');
  // a 401 asks for a fresh token once and sends the same write again (the first was never processed)
  const answers=[reply(401,{}),reply(200,contract.put.response200)],t=transportOf(()=>answers.shift());
  await t.transport.saveDetails('person_0001',contract.put.request.body);
  assert.equal(t.log.length,2);assert.equal(t.log[1].init.headers.Authorization,'Bearer fresh');
});

test('test_TC_STORY_045_01_edit_view_is_checked_field_by_field',async()=>{
  const good=contract.get.response;
  for(const bad of [{...good,schema:'familyTree/view@1'},{...good,personId:'person_0002'},{...good,language:'ru'},{...good,version:'abc'},{...good,isLiving:'yes'},
    {...good,fields:{patronymic:good.fields.patronymic}},{...good,fields:{...good.fields,extra:good.fields.notes}},
    {...good,fields:{...good.fields,notes:{...good.fields.notes,state:'old'}}},{...good,fields:{...good.fields,notes:{...good.fields.notes,value:''}}},
    {...good,fields:{...good.fields,deathPlace:{...good.fields.deathPlace,value:{city:'x'}}}},{...good,fields:{...good.fields,notes:{...good.fields.notes,value:{city:'x',region:null,country:null}}}}])
    await rejects(transportOf(()=>reply(200,bad)).transport.detailsEdit('person_0001','en'),'corrupt');
});

test('test_TC_STORY_045_01_adapter_never_caches_and_drops_the_details_view_after_a_write',async()=>{
  let writes=0,reads=0;
  const handler=(url,init)=>{
    if(init.method==='PUT'){writes++;return reply(200,contract.put.response200);}
    if(url.includes('/details/edit'))return reply(200,contract.get.response);
    if(url.includes('/details?lang=')){reads++;return reply(200,{schema:'familyTree/view@1',kind:'details',personId:'person_0001'});}
    return reply(404,{});
  };
  const family=new S.GenealogySource(transportOf(handler).transport,{decode:async()=>{},createUrl:()=>'blob:x',revokeUrl(){}});
  await family.details('person_0001','en');await family.details('person_0001','en');await family.details('person_0001','ru');assert.equal(reads,2);  // cached per language
  await family.detailsEdit('person_0001','en');await family.detailsEdit('person_0001','en');  // never cached
  await family.saveDetails('person_0001',contract.put.request.body);await family.saveDetails('person_0001',contract.put.request.body);assert.equal(writes,2);
  assert.equal(typeof family.forgetDetails,'function');
  family.forgetDetails('person_0001');
  await family.details('person_0001','en');assert.equal(reads,3);  // the next opening asks again
  await family.details('person_0001','ru');assert.equal(reads,4);
  await family.details('person_0002','en').catch(()=>{});  // another person's view is not dropped by forgetting this one
  // a guest snapshot has no editing at all: no request, notfound
  await rejects(new S.GenealogySource(new S.StaticSource({fetchImpl:async()=>{throw new Error('no request');}})).detailsEdit('person_0001','pl'),'notfound');
  await rejects(new S.GenealogySource(new S.StaticSource({fetchImpl:async()=>{throw new Error('no request');}})).saveDetails('person_0001',{}),'notfound');
  // an answer that arrives after the session was closed is stale
  let release;const held=new S.GenealogySource({detailsEdit:()=>new Promise(resolve=>{release=resolve;})});
  const late=held.detailsEdit('person_0001','pl');held.reset();release(contract.get.response);const error=await rejects(late,'network');assert.equal(error.stale,true);
});

test('test_TC_STORY_045_15_the_flag_file_is_off_and_names_only_the_two_site_hosts',()=>{
  const sandbox={window:{}};vm.createContext(sandbox);vm.runInContext(read('web/details-edit-flag.js'),sandbox);
  const flag=sandbox.window.GenealogyDetailsEditFlag;
  assert.equal(flag.enabled,false);  // the production value of this story: the owner turns it on last
  same(flag.hosts,['family-tree.vynogradskyi.com','familytree-9505c.web.app']);
});

test('test_TC_STORY_045_10_normalisation_mirrors_the_contract_invisible_marks_cyrillic_ranges_and_blank_values',()=>{
  assert(contract.limits.normalisation.includes('U+200B-200F')&&contract.limits.normalisation.includes('U+A640-A69F'));  // the text of the contract this mirrors
  const form=(over={})=>({patronymic:'',notes:'',city:'',region:'',country:'',...over});
  const run=(f,language='pl',isLiving=false)=>W.validate(f,{language,isLiving});
  for(const code of [0x200B,0x200C,0x200D,0x200E,0x200F,0x202A,0x202C,0x202E,0x2066,0x2069,0xFEFF]){
    const mark=String.fromCharCode(code);
    same(run(form({patronymic:'a'+mark+'b'})),{patronymic:'invalid'});
    same(run(form({notes:'a'+mark+'b'})),{notes:'invalid'});
    same(run(form({city:'a'+mark+'b'}),'en'),{city:'invalid'});  // also outside Polish
  }
  for(const code of [0x0400,0x04FF,0x0500,0x052F,0x1C80,0x1C8F,0x2DE0,0x2DFF,0xA640,0xA69F])same(run(form({notes:'x'+String.fromCharCode(code)})),{notes:'cyrillic'});
  same(run(form({notes:'x'+String.fromCharCode(0x0530)})),{});  // just outside the ranges
  same(run(form({notes:'Иван'}),'ru'),{});  // Cyrillic is only refused in a Polish value
  // spaces, tabs and line breaks only remove the field, in a one-line field too (no "invalid")
  same(run(form({patronymic:' \t\n ',city:'\n',notes:'\r\n\t'})),{});
  const base=edit();
  const body=W.request({language:'pl',baseVersion:base.version,form:form({patronymic:' \t\n ',notes:'x'}),edit:edit({}, {patronymic:field('current','Jan','Jan',H('1'))}),confirm:[]});
  same(body.fields,{patronymic:null,notes:'x'});
  // a living person: the death place is neither validated nor sent; nothing is an error unless a non-empty changed value is sent
  const living=edit({isLiving:true});
  same(run(form({city:'x'.repeat(500)}),'pl',true),{});
  same(W.request({language:'pl',baseVersion:living.version,form:form({city:'Kraków',country:'Polska'}),edit:living,confirm:[]}).fields,{});
});

(async()=>{
  for(const [name,run] of Object.entries(cases)){await run();console.log('ok',name);}
})().catch(error=>{console.error(error);process.exit(1);});
