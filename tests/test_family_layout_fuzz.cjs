// STORY-025 review: deterministic synthetic trees ("the new solver is not worse than the previous one").
// The generator is seeded (no real people). CASES lists trees the previous layout (Hildreth sweeps and
// block exchanges) solved, including those a first version of the exact solver lost. Each must still fit
// without overlaps, with exact singleton child axes, deterministically.
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const context={window:{},structuredClone};vm.createContext(context);
for(const name of ['card-metrics','line-routing','family-layout'])vm.runInContext(fs.readFileSync(path.join(__dirname,'../web',name+'.js'),'utf8'),context);
const create=context.window.GenealogyFamilyLayout.create;
const SEED=7,CASES=new Set(process.env.FUZZ_ALL?[...Array(150).keys()]:[7,23,54,61,62,70,82,92]);
let seed=SEED;const rnd=()=>(seed=(seed*1103515245+12345)%2147483648)/2147483648;
const person=(id,Mommy=null,Daddy=null)=>({id,Mommy,Daddy,siblings:[],photo:null});
function generate(){
 const P=new Map();let k=0;const nid=()=>'p'+(k++);
 const root=nid();P.set(root,person(root));const rels=[];
 let frontier=[root];
 for(let g=0;g<4;g++){const nf=[];for(const id of frontier){if(rnd()<0.85){const m=nid(),f=nid();P.set(m,person(m));P.set(f,person(f));P.get(id).Mommy=m;P.get(id).Daddy=f;rels.push({id:'r'+k,personIds:[m,f],status:rnd()<.5?'trwa':null,previousRelationshipId:null});nf.push(m,f);}else if(rnd()<.3){const m=nid();P.set(m,person(m));P.get(id).Mommy=m;nf.push(m);}}frontier=nf;}
 for(const p of [...P.values()]){if(!(p.Mommy||p.Daddy))continue;const ns=Math.floor(rnd()*3);
  for(let s=0;s<ns;s++){const sid=nid();const sp=person(sid,rnd()<.8?p.Mommy:null,rnd()<.8?p.Daddy:null);if(!sp.Mommy&&!sp.Daddy)sp.Mommy=p.Mommy||null,sp.Daddy=p.Daddy||null;P.set(sid,sp);
   if(rnd()<.5){const pa=nid();P.set(pa,person(pa));if(rnd()<.5){const a=nid(),b=nid();P.set(a,person(a));P.set(b,person(b));P.get(pa).Mommy=a;P.get(pa).Daddy=b;}
    const nc=1+Math.floor(rnd()*2);for(let c=0;c<nc;c++){const cid=nid();P.set(cid,person(cid,sid,pa));}rels.push({id:'r'+k,personIds:[sid,pa],status:null,previousRelationshipId:null});}}}
 for(const p of P.values())p.siblings=[...P.values()].filter(q=>q!==p&&((p.Mommy&&q.Mommy===p.Mommy)||(p.Daddy&&q.Daddy===p.Daddy))).map(q=>q.id);
 return {rootPersonId:root,people:[...P.values()],relationships:rels};
}
let checked=0;
for(let t=0;t<150;t++){
 const data=generate();if(!CASES.has(t))continue;
 const layout=create(structuredClone(data)),n=layout.nodes;
 for(const ids of Object.values(layout.layoutPolicy.rowOrder))for(let i=1;i<ids.length;i++)assert(n[ids[i]].x>=n[ids[i-1]].x+n[ids[i-1]].w+24-1e-4,`Case ${t}: collision`);
 const families=new Map();
 for(const p of data.people)if(p.Mommy||p.Daddy){const key=JSON.stringify([p.Mommy,p.Daddy]);if(!families.has(key))families.set(key,[]);families.get(key).push(p);}
 for(const group of families.values())if(group.length===1){const c=group[0],ps=[c.Mommy,c.Daddy].filter(Boolean);assert(Math.abs(n[c.id].x-ps.reduce((s,id)=>s+n[id].x,0)/ps.length)<1e-4,`Case ${t}: child axis`);}
 assert.equal(JSON.stringify(create(structuredClone(data))),JSON.stringify(layout),`Case ${t}: deterministic`);
 checked++;
}
console.log(`STORY-025 synthetic trees solved by the previous layout still fit: ${checked} cases.`);
