// STORY-043: the language of the address (web/language-url.js): precedence, whitelist, final address, no storage of a fallback.
const assert=require('assert'),fs=require('fs'),vm=require('vm');
const source=fs.readFileSync('web/language-url.js','utf8');
function load(url,{saved=null,replace=true,storage=true}={}){
  const u=new URL(url),store=new Map(saved?[['genealogy-language',saved]]:[]),calls=[];
  const location={get search(){return u.search},get pathname(){return u.pathname},get hash(){return u.hash},get href(){return u.href}};
  const history={state:{keep:1},replaceState(state,title,next){if(!replace)throw Error('blocked');calls.push({state,next});const target=new URL(next,u.href);u.search=target.search;u.hash=target.hash;u.pathname=target.pathname;}};
  const localStorage=storage?{getItem:key=>store.has(key)?store.get(key):null,setItem:(key,value)=>store.set(key,String(value))}:{getItem(){throw Error('blocked')},setItem(){throw Error('blocked')}};
  const listeners=[];
  const context={window:{addEventListener:(type,fn)=>listeners.push([type,fn])},location,history,localStorage,URL,URLSearchParams,decodeURIComponent};
  vm.createContext(context);vm.runInContext(source,context);
  return {L:context.window.GenealogyLanguage,store,calls,listeners,navigate:next=>{const t=new URL(next,u.href);u.search=t.search;u.hash=t.hash;for(const [type,fn] of listeners)if(type==='popstate')fn();},address:()=>u.pathname+u.search+u.hash};
}
const base='http://x.test/';
// precedence: a valid value of the address > the saved one > pl; only the address value is saved
for(const lang of ['pl','ru','en','uk']){
  const r=load(`${base}?lang=${lang}`,{saved:lang==='ru'?'en':'ru'});
  assert.equal(r.L.current,lang);assert.equal(r.store.get('genealogy-language'),lang);assert.equal(r.address(),`/?lang=${lang}`);
}
let r=load(base);assert.equal(r.L.current,'pl');assert.equal(r.store.size,0,'the default is not saved');assert.equal(r.address(),'/?lang=pl');
r=load(base,{saved:'ru'});assert.equal(r.L.current,'ru');assert.equal(r.address(),'/?lang=ru');assert.equal(r.store.get('genealogy-language'),'ru');
// a fallback never changes the saved value; the final address holds one lang=<shown>
const values=['EN','en-GB','en%20','en+','','%00','%22onerror%3D','x'.repeat(300),'..%2Fx','%3Cscript%3Ealert(1)%3C%2Fscript%3E','xx'];
for(const value of values)for(const saved of [null,'ru']){
  r=load(`${base}?lang=${value}`,{saved});const shown=saved||'pl';
  assert.equal(r.L.current,shown,value);assert.equal(r.address(),`/?lang=${shown}`,value);assert.equal(r.store.get('genealogy-language')??null,saved,value);
  assert.ok(!r.address().includes('script')&&!JSON.stringify([...r.store]).includes(value.slice(0,5)||'~'));
}
r=load(`${base}?lang=en&lang=ru`,{saved:'uk'});assert.equal(r.L.current,'uk');assert.equal(r.address(),'/?lang=uk');
r=load(`${base}?lang=en&lang=ru`);assert.equal(r.address(),'/?lang=pl');
r=load(`${base}?lang=en&lang=en`);assert.equal(r.L.current,'pl','a repeated lang falls back even if both are valid');assert.equal(r.address(),'/?lang=pl');
r=load(`${base}?l%61ng=en&lang=en`);assert.equal(r.L.current,'pl');assert.equal(r.address(),'/?lang=pl','an encoded name counts as lang');
r=load(`${base}?lang[]=en`);assert.equal(r.L.current,'pl');assert.equal(r.address(),'/?lang[]=en&lang=pl','lang[] is an ordinary parameter');
r=load(`${base}?lang=xx&a=1#stories?people=ID1`);assert.equal(r.address(),'/?lang=pl&a=1#stories?people=ID1');
r=load(`${base}?a=b%20c&lang=ru&z=%2F+1#stories`);assert.equal(r.address(),'/?a=b%20c&lang=ru&z=%2F+1#stories','other parameters are kept byte for byte');
r=load(`${base}?x=1`);assert.equal(r.address(),'/?x=1&lang=pl');
// no replaceState when the address is already right; the history state is kept
r=load(`${base}?lang=ru`);assert.equal(r.calls.length,0);
r=load(`${base}?x=1`);assert.deepEqual(r.calls[0].state,{keep:1});assert.equal(r.calls.length,1);
// a change: the address follows, nothing else
r=load(`${base}?lang=pl&x=1#stories?people=ID1,ID2`);r.L.set('en');
assert.equal(r.address(),'/?lang=en&x=1#stories?people=ID1,ID2');assert.equal(r.L.current,'en');assert.equal(r.calls.length,1);
r.L.set('xx');assert.equal(r.L.current,'en','an invalid value is ignored');assert.equal(r.calls.length,1);
// Back/Forward to an entry of another language: the entry is rewritten to the shown one
r=load(`${base}?lang=pl#stories`);r.L.set('en');r.navigate('/?lang=pl');assert.equal(r.address(),'/?lang=en');assert.equal(r.L.current,'en');
r.navigate('/?lang=en&q=1#stories?people=A');assert.equal(r.address(),'/?lang=en&q=1#stories?people=A');
// blocked history or storage: the language is still decided and changes
r=load(`${base}?lang=en`,{replace:false});assert.equal(r.L.current,'en');r.L.set('ru');assert.equal(r.L.current,'ru');
r=load(`${base}?x=1`,{replace:false,saved:'uk'});assert.equal(r.L.current,'uk');
r=load(`${base}?lang=en`,{storage:false});assert.equal(r.L.current,'en');r.L.set('ru');assert.equal(r.L.current,'ru');
r=load(base,{storage:false});assert.equal(r.L.current,'pl');
r=load(`${base}?lang=ru`);
// searchFor on its own
assert.equal(r.L.searchFor('','en'),'?lang=en');assert.equal(r.L.searchFor('?',"uk"),'?lang=uk');assert.equal(r.L.searchFor('?a=1&&b','pl'),'?a=1&&b&lang=pl');
assert.equal(r.L.fromSearch('?lang=ru'),'ru');assert.equal(r.L.fromSearch('?lang=RU'),null);assert.equal(r.L.fromSearch('?lang=ru&lang=ru'),null);
console.log('Language of the address: whitelist, precedence, saving, one lang=<shown> at start and after a change, other parameters and hash kept, blocked history/storage verified.');
