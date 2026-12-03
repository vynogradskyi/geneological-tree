const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict');
const context={window:{},structuredClone};vm.createContext(context);
for(const name of ['card-metrics','line-routing','family-layout'])vm.runInContext(fs.readFileSync(`web/${name}.js`,'utf8'),context);
const create=context.window.GenealogyFamilyLayout.create;
const person=(id,Mommy=null,Daddy=null,siblings=[])=>({id,Mommy,Daddy,siblings,photo:null});
const relationship=(id,a,b,status=null)=>({id,personIds:[a,b],status,previousRelationshipId:null});
function check(data){
 const original=JSON.stringify(data),layout=create(data),n=layout.nodes;
 assert.equal(JSON.stringify(data),original);assert.equal(Object.keys(n).length,data.people.length);
 for(const p of data.people)if(p.Mommy&&p.Daddy)assert(n[p.Mommy].x<n[p.Daddy].x,`Mother/father: ${p.id}`);
 for(const ids of Object.values(layout.layoutPolicy.rowOrder))for(let i=1;i<ids.length;i++)assert(n[ids[i]].x>=n[ids[i-1]].x+n[ids[i-1]].w+24,`Collision: ${ids}`);
 for(const r of data.relationships.filter(r=>r.status==='trwa')){const row=layout.layoutPolicy.rowOrder[layout.ranks[r.personIds[0]]],indices=r.personIds.map(id=>row.indexOf(id));assert.equal(Math.abs(indices[0]-indices[1]),1,'Current couple must be adjacent');}
 const families=new Map();
 for(const p of data.people)if(p.Mommy||p.Daddy){const key=JSON.stringify([p.Mommy,p.Daddy]);if(!families.has(key))families.set(key,[]);families.get(key).push(p);}
 for(const group of families.values())if(group.length===1){
  const child=group[0],parents=[child.Mommy,child.Daddy].filter(Boolean);
  const axis=parents.reduce((sum,id)=>sum+n[id].x+n[id].w/2,0)/parents.length;
  assert(Math.abs(n[child.id].x+n[child.id].w/2-axis)<1e-5,`Child axis: ${child.id}`);
  const joint=layout.edges.find(edge=>edge.kind==='parent'&&edge.head===child.id);
  assert(joint.paths.length,'Parenthood remains routed');
  for(const path of joint.paths)for(const point of path)assert(Math.abs(point[0]-axis)<1e-5,'Singleton child leg is vertical');
 }
 for(const node of Object.values(n))assert(Number.isFinite(node.x)&&node.x>=64-1e-5&&node.x+node.w<=layout.width-64+1e-5);
 return layout;
}
const data={rootPersonId:'root',people:[person('root','mother','father'),person('mother','mm','mf',['sister']),person('father','fm','ff'),person('mm','mmm','mmf'),person('mf'),person('fm'),person('ff'),person('mmm'),person('mmf'),person('sister','mm','mf',['mother']),person('uncle'),person('cousin','sister','uncle')],relationships:[relationship('parents','mother','father','trwa'),relationship('lateral','sister','uncle','trwa')]};
let layout=check(data);
assert.equal(layout.branches.mother,'mother');assert.equal(layout.branches.father,'father');
const area=layout.layoutPolicy.areas[layout.layoutPolicy.personAreas.mother];
for(const id of ['sister','cousin','uncle'])assert(layout.nodes[id].x>=area.left&&layout.nodes[id].x+200<=area.right,'Lateral family stays in its maternal area');
const remarried={rootPersonId:'child',people:[person('child','mother','ex'),person('mother',null,null,['sister']),person('sister',null,null,['mother']),person('current'),person('ex'),person('sibling-child','sister',null)],relationships:[relationship('old','mother','ex','rozwiedzeni'),relationship('new','mother','current','trwa')]};
layout=check(remarried);assert(Math.abs(layout.nodes.mother.x-layout.nodes.sister.x)<Math.abs(layout.nodes.mother.x-layout.nodes.ex.x));
assert.equal(layout.layoutPolicy.pairs.length,1);
assert.deepEqual([...layout.layoutPolicy.pairs[0]].sort(),['current','mother'],'Only the current couple is a pair');
remarried.relationships[1].status=null;layout=check(remarried);assert.equal(layout.layoutPolicy.pairs.length,0,'Unknown marriage is not current');
for(const role of ['Mommy','Daddy']){
 const chain={rootPersonId:'youngest',people:[person('youngest'),person('middle'),person('oldest')],relationships:[]};
 chain.people[0][role]='middle';chain.people[1][role]='oldest';
 const n=check(chain).nodes;
 assert(Math.abs(n.youngest.x-n.oldest.x)<1e-5,'Three generations stay on one axis');
}
const marriedChild={rootPersonId:'child',people:[person('child','mom','dad'),person('mom','grandma','grandpa'),person('dad'),person('grandma'),person('grandpa'),person('partner'),person('neighbor',null,null,['dad'])],relationships:[relationship('child-pair','child','partner','trwa')]};
check(marriedChild);
const multiple={rootPersonId:'child',people:[person('child','mom','dad'),person('sibling','mom','dad'),person('mom'),person('dad'),person('detached')],relationships:[]};
layout=check(multiple);assert.notEqual(layout.nodes.child.x,layout.nodes.sibling.x,'Siblings have separate cards');
assert.equal(JSON.stringify(create(multiple)),JSON.stringify(layout),'Deterministic reset geometry');
const bad=structuredClone(data);bad.people.find(p=>p.id==='mmm').Mommy='root';assert.throws(()=>create(bad),/pokolenia/);
console.log('Family layout: child axes, vertical legs, chains, spouses, siblings, uneven branches, reset, bounds and unchanged records verified.');

// Independent families occupy their own child spans, with a movable parent.
// An unrelated selected/root family must not pull the other children inward.
for(const rootPersonId of ['a1','b1','outside']) {
 const separate={rootPersonId,people:[person('pa'),person('pb'),person('a1','pa'),person('a2','pa'),person('b1','pb'),person('b2','pb'),person('grandchild','a1'),person('outside')],relationships:[]};
 const n=check(separate).nodes;
 for(const [parent,kids] of [['pa',['a1','a2']],['pb',['b1','b2']]]) {
  const midpoint=(n[kids[0]].x+n[kids[1]].x)/2;
  assert(Math.abs(n[parent].x-midpoint)<1,'A movable parent centres on its own child span');
 }
 const a=['a1','a2'].map(id=>n[id].x),b=['b1','b2'].map(id=>n[id].x);
 assert(Math.max(...a)+224<=Math.min(...b)+1e-5||Math.max(...b)+224<=Math.min(...a)+1e-5,'Independent child spans remain separate');
}
const broad={rootPersonId:'leaf',people:[person('ancestor'),...Array.from({length:7},(_,i)=>person('child'+i,'ancestor')),person('leaf','child0'),person('partner'),person('grandchild','child6'),person('greatgrandchild','grandchild')],relationships:[relationship('pair','leaf','partner','trwa')]};
layout=check(broad);
const children=broad.people.filter(p=>p.Mommy==='ancestor').map(p=>layout.nodes[p.id].x);
assert(Math.abs(layout.nodes.ancestor.x-(Math.min(...children)+Math.max(...children))/2)<2,'Broad family parent moves above the children, including the remote descendant chain');
assert.equal(JSON.stringify(create(broad)),JSON.stringify(layout),'New geometry remains deterministic');
console.log('Independent child areas, movable broad-family parent, root independence and descendant-chain clearance verified.');

// Independently generated synthetic uneven families, then reduced from seed261.
// This exercises the packed starting order. The exact original failure is checked
// locally on private data; the previous solver can solve this synthetic tree too.
const fallbackBranches={rootPersonId:"q0",people:[
 person("q0","q1","q2"),
 person("q1","q4",null),
 person("q2",null,null),
 person("q3","q4",null),
 person("q4","q5","q6"),
 person("q5","q7",null),
 person("q6","q44","q45"),
 person("q7","q8",null),
 person("q8","q9",null),
 person("q9",null,null),
 person("q10","q9",null),
 person("q11","q10",null),
 person("q12","q10",null),
 person("q13","q11",null),
 person("q14","q11",null),
 person("q15","q13",null),
 person("q16","q13",null),
 person("q17","q15",null),
 person("q18",null,null),
 person("q19","q17","q18"),
 person("q20","q17","q18"),
 person("q21","q9",null),
 person("q22",null,null),
 person("q23","q21","q22"),
 person("q24","q21","q22"),
 person("q25","q23",null),
 person("q26","q8",null),
 person("q27","q26",null),
 person("q28","q27",null),
 person("q29","q27",null),
 person("q30","q28",null),
 person("q31","q28",null),
 person("q32","q7",null),
 person("q33","q32",null),
 person("q34","q32",null),
 person("q35",null,null),
 person("q36","q33","q35"),
 person("q37","q33","q35"),
 person("q38","q7",null),
 person("q39","q38",null),
 person("q40","q38",null),
 person("q41","q39",null),
 person("q42","q39",null),
 person("q43","q41",null),
 person("q44","q46",null),
 person("q45",null,null),
 person("q46","q47",null),
 person("q47",null,null),
 person("q48","q47",null),
 person("q49","q48",null),
 person("q50","q48",null),
 person("q51","q49",null),
 person("q52","q47",null),
 person("q53","q52",null),
 person("q81",null,null),
 person("q84","q85",null),
 person("q85",null,null),
 person("q87","q85",null),
 person("q88","q87",null),
 person("q89","q84",null),
],relationships:[
 relationship("r0","q1","q2","rozwiedzeni"),
 relationship("r1","q3","q2",null),
 relationship("r2","q1","q81",null),
 relationship("r3","q2","q84",null),
]};
layout=check(fallbackBranches);
assert.equal(JSON.stringify(create(fallbackBranches)),JSON.stringify(layout),'Packed family-area fallback remains deterministic');
console.log('Packed family-area starting order: child axes, family gaps, parent order, unchanged data and deterministic reset verified.');

// STORY-025, synthetic: a half/full sibling clique of a paternal grandmother where one sibling is the only
// child of the shared father and a second (outside) parent and has a partner with known parents and a child
// (pattern a), plus a great-grandmother whose child got a sibling and whose own sister has a family (pattern b).
// The singleton child's axis links rows: its row order must agree with its parents' row order.
const cliqueAndAunt={rootPersonId:'root',people:[
 person('root','rm','rf'),person('rm'),person('rf','gm','gf'),person('gm'),person('gf','h','v'),
 person('h','hm','hf',['h2']),person('h2','hm','hf',['h']),person('hm','gg',null,['hm2']),person('hf'),
 person('v','w','x',['v2']),person('v2','w','x',['v']),person('x'),
 person('w',null,'y',['s','s2','s3','s4','s5','s6']),person('s','z','y',['w','s2','s3','s4','s5','s6']),
 person('s2',null,null,['w','s','s3','s4','s5','s6']),person('s3',null,'y',['w','s','s2','s4','s5','s6']),
 person('s4',null,null,['w','s','s2','s3','s5','s6']),person('s5',null,'y',['w','s','s2','s3','s4','s6']),
 person('s6',null,'y',['w','s','s2','s3','s4','s5']),person('y'),person('z'),
 person('p','pm','pf'),person('pm'),person('pf'),person('c','p','s'),
 person('gg',null,null,['ga']),person('hm2','gg',null,['hm']),person('ga',null,null,['gg']),person('gu'),
 person('d1','ga','gu',['d2']),person('d2','ga','gu',['d1'])],
 relationships:[relationship('r1','w','x'),relationship('r2','y','z'),relationship('r3','s','p'),relationship('r4','ga','gu')]};
layout=check(cliqueAndAunt);
assert.equal(JSON.stringify(create(cliqueAndAunt)),JSON.stringify(layout),'Sibling clique layout is deterministic');
const nc=layout.nodes;
assert(nc.p.x<nc.s.x&&(nc.pm.x+nc.pf.x)/2<(nc.z.x+nc.y.x)/2,'Partner and sibling keep the order of their parents');
console.log('STORY-025 sibling clique with an outside parent and a great-aunt family: consistent rows verified.');

// STORY-025, generated synthetic tree (reduced): a grandmother's brother is the only child's father of an
// outside family, and a paternal half-brother is the father of the only child of a partner with known parents.
// Each row sorted on its own crossed the next row through these exact child axes; the previous solver gave up
// with "Nie można wyrównać rodzin bez nakładania kart" on this tree.
const crossedRows={rootPersonId:'f0',people:[
 person('f0',null,'f1'),person('f1','f2','f9',['f15']),person('f2',null,'f3',['f4','f5']),person('f3'),
 person('f4',null,null,['f2','f5']),person('f5',null,null,['f2','f4']),person('f6'),person('f7',null,'f6'),
 person('f8','f7','f5'),person('f9'),person('f10',null,'f9'),person('f11'),person('f12'),person('f13','f11','f12'),
 person('f14','f10','f13'),person('f15',null,null,['f1'])],
 relationships:[relationship('f-r0','f5','f7'),relationship('f-r1','f2','f9'),relationship('f-r2','f10','f13'),relationship('f-r3','f11','f12')]};
layout=check(crossedRows);
assert.equal(JSON.stringify(create(crossedRows)),JSON.stringify(layout),'Cross-row consistent order is deterministic');
console.log('STORY-025 rows consistent across exact child axes: generated tree that the previous solver rejected now fits.');

// STORY-025 QA: a relative moved to the outer side by a saved preference (rightBranches) takes along the
// other parent of his descendants. Two siblings, each with a spouse, one couple with a child; the couple
// must stay side by side instead of the partner remaining in the sibling's region (another couple between).
for(const status of [null,'trwa']){
 const siblingsWithSpouses={rootPersonId:'kid',people:[
  person('kid','sister','sister-husband'),person('sister','gm','gf',['brother']),person('brother','gm','gf',['sister']),
  person('gm'),person('gf'),person('sister-husband'),person('brother-wife','bw-mother','bw-father'),person('bw-mother'),person('bw-father'),
  person('nephew','brother-wife','brother')],
  relationships:[relationship('s','sister','sister-husband',status),relationship('b','brother','brother-wife',status)]};
 const presentation={layout:{adjacentParents:[['sister','sister-husband']],rightBranches:[{person:'brother',after:['sister','sister-husband']}]}};
 const result=create(siblingsWithSpouses,presentation),row=result.layoutPolicy.rowOrder[result.ranks.brother];
 for(const [a,b] of [['sister','sister-husband'],['brother-wife','brother']])assert.equal(row.indexOf(b)-row.indexOf(a),1,`Couple ${a}+${b} side by side (${status})`);
 assert(row.indexOf('sister-husband')<row.indexOf('brother-wife'),'The moved couple is outside the other couple');
 for(const ids of Object.values(result.layoutPolicy.rowOrder))for(let i=1;i<ids.length;i++)assert(result.nodes[ids[i]].x>=result.nodes[ids[i-1]].x+224-1e-5,'No overlap');
}
console.log('STORY-025 moved relative keeps the other parent of the descendants: couples stay adjacent.');

// STORY-025 review: a moved partner never makes the tree fail. The partner stays put when he or she has
// children outside the moved branch (B, B2, F, G) or when the moved descendants' other parent has parents in a
// row of the family the branch moves past (D); if the rows still cannot hold the partner, the layout repeats
// without moving partners. Unknown marriage status (null), as in the data.
{
 const base=()=>({rootPersonId:'kid',people:[person('kid','sister','sister-husband'),person('sister','gm','gf',['brother']),person('brother','gm','gf',['sister']),person('gm'),person('gf'),person('sister-husband'),person('brother-wife','bw-mother','bw-father'),person('bw-mother'),person('bw-father'),person('nephew','brother-wife','brother')],relationships:[relationship('s','sister','sister-husband'),relationship('b','brother','brother-wife')]});
 const at=(d,id)=>d.people.find(p=>p.id===id);
 const scenarios={
  B:d=>{d.people.push(person('other'),person('half','brother-wife','other'));d.relationships.push(relationship('o','brother-wife','other'));},
  B2:d=>{d.people.push(person('om'),person('of'),person('other','om','of'),person('half','brother-wife','other'),person('half2','brother-wife','other'));},
  D:d=>{d.people.push(person('in-law','ilm','ilf'),person('ilm'),person('ilf'),person('grandchild','in-law','nephew'));},
  F:d=>{d.people.push(person('kid2','brother-wife','sister-husband'));},
  G:d=>{d.people.push(person('brother2','gm','gf',['sister','brother']),person('n2','brother-wife','brother2'));at(d,'sister').siblings.push('brother2');at(d,'brother').siblings.push('brother2');},
 };
 const presentation={layout:{adjacentParents:[['sister','sister-husband']],rightBranches:[{person:'brother',after:['sister','sister-husband']}]}};
 for(const [name,extend] of Object.entries(scenarios)){
  const d=base();extend(d);
  const result=create(d,presentation),n=result.nodes;
  for(const ids of Object.values(result.layoutPolicy.rowOrder))for(let i=1;i<ids.length;i++)assert(n[ids[i]].x>=n[ids[i-1]].x+224-1e-5,`${name}: no overlap`);
  for(const p of d.people)if(p.Mommy&&p.Daddy)assert(n[p.Mommy].x<n[p.Daddy].x,`${name}: mother/father ${p.id}`);
  assert.equal(JSON.stringify(create(d,presentation)),JSON.stringify(result),`${name}: deterministic`);
 }
}
console.log('STORY-025 moved partner with other children, in-law parents or a second sibling: the tree is still laid out.');
