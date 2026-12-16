// STORY-039 — the pure rules of the guest view (web/guest-logic.js, web/dates.js in guest mode, the guest layout).
// Test cases: TC-STORY-039-03 (card text, same from the full and the reduced snapshot), -04 (frame by ID), -05 (highlight set),
// -06 (connection points, guest layout), -07 (fit zoom), -12 (tap snapping, double tap), -13 (tooltip placement), -16 (contrast).
const fs=require('node:fs'),vm=require('node:vm'),assert=require('node:assert/strict'),path=require('node:path');
const root=path.join(__dirname,'..');
const context={window:{},structuredClone};vm.createContext(context);
for(const name of ['card-metrics','dates','line-routing','family-layout','branch-colors','card-view','lineage','guest-logic'])vm.runInContext(fs.readFileSync(path.join(root,'web',name+'.js'),'utf8'),context);
const W=context.window,L=W.GenealogyGuestLogic,Dates=W.GenealogyDates,plain=value=>JSON.parse(JSON.stringify(value));  // the code runs in its own realm: compare plain copies
const css=fs.readFileSync(path.join(root,'web/guest-view.css'),'utf8');
const fixture=JSON.parse(fs.readFileSync(path.join(__dirname,'fixtures/e2e/Data/Information/family-tree.pl.json'),'utf8'));

/* ---- TC-STORY-039-04: the frame is a fixed function of the permanent ID ---- */
{
  const ids=Array.from({length:150},(_,i)=>'person_'+String(i+1).padStart(4,'0'));
  const frames=ids.map(L.frameFor);
  assert.deepEqual(plain(L.FRAMES),['raven','rose','ring','watch']);
  assert.deepEqual([...new Set(frames)].sort(),[...L.FRAMES].sort(),'all four frames appear');
  assert.deepEqual([...new Set(frames.slice(0,62))].sort(),[...L.FRAMES].sort(),'all four appear among 62 people (the size of the real tree)');
  assert.deepEqual(ids.slice().reverse().map(L.frameFor).reverse(),frames,'the order of the input does not matter');
  assert.deepEqual(ids.slice(0,3).map(L.frameFor),frames.slice(0,3),'the other people do not matter');
  assert.deepEqual(ids.map(L.frameFor),frames,'the same on every call');
  for(const id of ['person_0001','person_0042','x'])assert.equal(L.frameFor(id),L.FRAMES[L.frameIndex(id)]);
  const counts=L.FRAMES.map(frame=>frames.filter(f=>f===frame).length);
  assert(Math.min(...counts)>=150*0.1,'no frame is rare: '+counts);
  assert.equal(L.frameFor.length,1,'the frame is a function of the ID alone: not of sex, marriage or status');
  const source=fs.readFileSync(path.join(root,'web/guest-logic.js'),'utf8');
  assert(!/Math\.random|crypto\.getRandomValues/.test(source+fs.readFileSync(path.join(root,'web/guest-view.js'),'utf8').replace(/prng[^\n]*\n/,'')),'no random generator at run time');
  console.log('Guest frames: stable function of the ID, all four present, no random generator.');
}

/* ---- TC-STORY-039-03: the card from the current snapshot (v3) and from the reduced one (STORY-040) is the same ---- */
const full=(extra)=>({firstName:'Zofia',lastName:'Testowa',maidenName:'Dawna',formerLastNames:['Stara'],title:'dr',occupation:'Lekarz',birthYear:1950,deathYear:2015,
  birthDate:'1950-03-07',deathDate:'2015-11-02',isLiving:false,birthPlace:{city:'Gdańsk',region:'Pomorze',country:'Polska'},birthDateNote:null,deathDateNote:null,deathCircumstances:'okoliczności',...extra});
const reduced=person=>{  // what the reduced snapshot keeps (STORY-040): no dates, maiden name, title, region, country, ...
  const {birthDate,deathDate,maidenName,title,formerLastNames,occupation,deathCircumstances,...rest}=person;
  return {...rest,formerLastNames:[],maidenName:null,title:null,occupation:null,birthDate:null,deathDate:null,deathCircumstances:null,birthPlace:{city:person.birthPlace?.city??null,region:null,country:null}};
};
{
  const unknown='Imię nieznane';
  const people={
    plain:full({}),
    approximate:full({birthYear:1952,birthDate:'1952',deathYear:2001,deathDate:'2001',birthDateNote:'ok.',deathDateNote:'około'}),
    living:full({birthYear:1980,birthDate:'1980-02-01',deathYear:null,deathDate:null,isLiving:true}),
    deathUnknown:full({birthYear:1949,birthDate:'1949',deathYear:null,deathDate:null,isLiving:null}),
    unknownBirth:full({birthYear:null,birthDate:null,deathYear:null,deathDate:null,isLiving:null}),
    titleOnly:full({lastName:null,title:'dr hab.',firstName:'Marek'}),
    noFirst:full({firstName:null,lastName:'Dawny'}),
    noCity:full({birthPlace:{city:null,region:'Pomorze',country:'Polska'}}),
    livingWithStaleDeath:full({isLiving:true,deathYear:2020,deathDate:'2020-01-01'}),
    longNames:full({firstName:'Aleksandra-Maria Wiktoria',lastName:'Kowalska-Nowakowska-Wiśniewska',birthPlace:{city:'Częstochowa',region:null,country:null}})
  };
  const text=card=>JSON.stringify([card.first,card.last,card.years,card.city,card.name,card.title,card.initials]);
  for(const [name,person] of Object.entries(people)){
    const a=L.cardOf(person,unknown),b=L.cardOf(reduced(person),unknown);
    assert.equal(text(a),text(b),`${name}: the same card from the full and the reduced snapshot`);
    assert(!/\d{2}\.\d{2}\.\d{4}|\d{4}-\d{2}-\d{2}/.test(a.name),`${name}: no full date`);
    assert(!a.name.includes('Dawna')||name==='noFirst','no maiden name');
    assert(!a.name.includes('Pomorze')&&!a.name.includes('Polska'),`${name}: no region or country`);
  }
  assert.equal(L.cardOf(people.plain,unknown).years,'1950 – 2015');
  assert.equal(L.cardOf(people.approximate,unknown).years,'~1952 – ~2001','an approximate year keeps its mark on the card');
  assert.equal(L.cardOf(people.approximate,unknown).yearsFull,'1952 (ok.) – 2001 (około)','the note itself is in the tooltip and the accessible name');
  assert(L.cardOf(people.approximate,unknown).name.includes('1952 (ok.) – 2001 (około)'));
  assert.equal(L.cardOf(people.living,unknown).years,'1980 – ...','... only for a confirmed living person');
  assert.equal(L.cardOf(people.livingWithStaleDeath,unknown).years,'1950 – ...','a living person never shows a death year');
  assert.equal(L.cardOf(people.deathUnknown,unknown).years,'1949 – ?');
  assert.equal(L.cardOf(people.unknownBirth,unknown).years,'? – ?');
  assert.equal(L.cardOf(people.titleOnly,unknown).last,'','never the title in place of the last name');
  assert.equal(L.cardOf(reduced(people.titleOnly),unknown).last,'');
  assert.equal(L.cardOf(people.noFirst,unknown).first,unknown);
  assert.equal(L.cardOf(people.noCity,unknown).city,'');
  assert.equal(L.cardOf(people.plain,unknown).name,'Zofia Testowa, 1950 – 2015, Gdańsk','the accessible name has all four values');
  assert.equal(L.cardOf(people.noCity,unknown).name,'Zofia Testowa, 1950 – 2015');
  // the date formatter in guest mode: years from birthYear / deathYear, else the year of the full date; the family formatter is unchanged
  assert.equal(Dates.lifeYears({birthDate:'1950-03-07',deathDate:'2015-11-02',isLiving:false}),'1950 – 2015');
  assert.equal(Dates.lifeYears({birthYear:1950,deathYear:2015,isLiving:false}),'1950 – 2015');
  assert.equal(Dates.life({birthDate:'1950-03-07',deathDate:'2015-11-02',isLiving:false}),'07.03.1950 – 02.11.2015','family mode keeps the full dates');
  assert.equal(Dates.year({birthYear:'1950'},'birth'),null,'a year is an integer');
  console.log('Guest card: the same text from the full and the reduced snapshot; years only, ?, notes, ..., no title for the last name.');
}

/* ---- the guest layout (separate from the family layout) and its connection points (TC-STORY-039-06) ---- */
const guest=W.GenealogyGuestCardMetrics;
const layout=W.GenealogyFamilyLayout.create(fixture,{},guest);
{
  assert.deepEqual([guest.width,guest.height,guest.gap,guest.level],[176,246,28,330]);
  const nodes=Object.values(layout.nodes);
  assert(nodes.every(n=>n.w===176&&n.h===246),'the shield size in the guest layout');
  const rows=[...new Set(nodes.map(n=>n.y))].sort((a,b)=>a-b);
  assert(rows.every((y,i)=>i===0||y-rows[i-1]===330),'330 px between rows');
  for(const ids of Object.values(layout.layoutPolicy.rowOrder))for(let i=1;i<ids.length;i++)assert(layout.nodes[ids[i]].x-layout.nodes[ids[i-1]].x>=176+28-1e-9,'pitch of at least 204 px');
  W.GenealogyCardView.normalize(layout,guest);
  assert.equal(layout.nodes.person_0001.w,176,'normalize with the guest size does not rescale');
  const family=W.GenealogyFamilyLayout.create(fixture,{});
  assert.equal(JSON.stringify(family),JSON.stringify(W.GenealogyFamilyLayout.create(fixture,{},W.GenealogyCardMetrics)),'the family layout does not depend on the guest metrics');
  assert(Object.values(family.nodes).every(n=>n.w===200&&n.h===312),'the family site keeps its card size');
  const byKind=kind=>layout.edges.map((edge,index)=>({edge,index})).filter(item=>item.edge.kind===kind);
  const near=(a,b)=>Math.abs(a-b)<1e-9;
  for(const {edge} of byKind('parent'))for(const points of edge.paths){
    const first=points[0],last=points.at(-1);
    if(layout.nodes[edge.head]){const n=layout.nodes[edge.head];assert(near(last[0],n.x+n.w/2)&&near(last[1],n.y+guest.routing.top),'the vine to a child ends at the top of the shield');}
    if(layout.nodes[edge.tail]){const n=layout.nodes[edge.tail];assert(near(first[0],n.x+n.w/2)&&near(first[1],n.y+n.h),'the vine of a parent starts at the tip of the shield');}
  }
  let straight=0;
  for(const {edge} of byKind('marriage')){
    const a=layout.nodes[edge.tail],b=layout.nodes[edge.head],[p]=edge.paths,left=a.x<b.x?a:b,right=left===a?b:a;
    const between=Object.values(layout.nodes).some(n=>n!==a&&n!==b&&Math.abs(n.y-a.y)<1&&n.x+n.w/2>left.x+left.w/2&&n.x+n.w/2<right.x+right.w/2);
    if(Math.abs(a.y-b.y)<1&&!between){
      straight++;
      const ends=[p[0],p.at(-1)].sort((u,v)=>u[0]-v[0]);
      assert(near(ends[0][0],left.x+left.w-guest.routing.side)&&near(ends[1][0],right.x+guest.routing.side),'a spouse vine joins the facing sides');
      assert(p.every(point=>near(point[1],a.y+a.h/2)),'at half height');
    }
  }
  assert(straight>=3,'neighbouring spouses have a straight vine between them ('+straight+')');
  const familyMarriage=family.edges.find(edge=>edge.kind==='marriage');
  assert.equal(familyMarriage.paths[0].length,4);assert(familyMarriage.paths[0][1][1]<family.nodes[familyMarriage.tail].y,'the family site keeps the arch above the cards');
  console.log('Guest layout: 176 x 246 shields, 330 px rows, 204 px pitch, connection points, straight spouse vines; the family layout is untouched.');
}

/* ---- TC-STORY-039-05: the highlighted set is the selected person, all ancestors and all descendants ---- */
{
  const line=id=>W.GenealogyLineage.collect(fixture,layout.edges,id);
  const set=id=>[...line(id).people].sort();
  assert.deepEqual(set('person_0003'),['person_0001','person_0003','person_0004','person_0005','person_0006'],'Anna: her parents and her children; no spouse, no sibling');
  assert.deepEqual(set('person_0005'),['person_0001','person_0003','person_0004','person_0005','person_0009','person_0010'],'Maria: her descendants; no spouse of any of them');
  assert.deepEqual(set('person_0001'),['person_0001','person_0002','person_0003','person_0005','person_0006','person_0007','person_0008'],'Zofia: all ancestors; no sibling');
  assert.deepEqual(set(null),[]);
  const hot=line('person_0003').edges;
  assert(hot.size>0&&[...hot].every(index=>layout.edges[index].kind==='parent'),'only parent→child vines are darker');
  console.log('Guest highlight: selected person, ancestors and descendants; vines of their parent links only.');
}

/* ---- TC-STORY-039-07: the whole-tree view, zoom, the card that stays in view ---- */
{
  const fit=(width,height,treeWidth,treeHeight,safe)=>L.fitView({width,height,treeWidth,treeHeight,safe});
  const expected=(w,h,tw,th,s={top:0,right:0,bottom:0,left:0})=>Math.min(1,(w-32-s.left-s.right)/tw,(h-68-16-s.top-s.bottom)/th);
  for(const [w,h,tw,th] of [[1280,800,4200,1300],[390,844,4200,1300],[2560,1080,2000,1200],[320,640,1500,900]])
    assert.equal(fit(w,h,tw,th).scale,expected(w,h,tw,th),`${w}x${h}`);
  const safe={top:47,right:0,bottom:34,left:0};
  assert.equal(fit(390,844,4200,1300,safe).scale,expected(390,844,4200,1300,safe),'with the safe-area insets');
  assert.equal(fit(2560,1440,600,500).scale,1,'a tree that fits is not enlarged');
  const f=fit(1280,800,600,500);
  assert.equal(f.x,16+(1280-32-600)/2);assert.equal(f.y,68+(800-68-16-500)/2,'centred below the top band');
  const wrapped=L.fitView({width:320,height:640,treeWidth:300,treeHeight:900,topBand:120});
  assert.equal(wrapped.scale,Math.min(1,(320-32)/300,(640-120-16)/900),'a 120 px band when the controls wrap');
  assert.equal(L.MAX_ZOOM,1.3);
  const v={scale:.5,x:10,y:20};
  const z=L.zoomAround(v,1.25,300,200,.1);
  assert(Math.abs((300-v.x)/v.scale-(300-z.x)/z.scale)<1e-9&&Math.abs((200-v.y)/v.scale-(200-z.y)/z.scale)<1e-9,'the tree point under the pointer stays under it');
  assert.equal(L.zoomAround({scale:1.2,x:0,y:0},2.5,0,0,.1).scale,1.3,'the zoom stops at 1.3');
  assert.equal(L.zoomAround({scale:.2,x:0,y:0},.1,0,0,.2).scale,.2,'and at the whole-tree view');
  assert.equal(L.zoomTo({scale:.4,x:0,y:0},.4*2.5,100,100,.1).scale,1);
  assert.equal(L.zoomTo({scale:1.3,x:5,y:6},3.25,100,100,.1).scale,1.3,'no zoom at 1.3');
  const boxes=[{x:0,y:0,w:176,h:246},{x:1000,y:0,w:176,h:246}],viewport={width:800,height:600};
  assert.deepEqual(plain(L.keepOneCard({scale:1,x:100,y:100},boxes,viewport)),{scale:1,x:100,y:100},'a card in view: nothing moves');
  const away=L.keepOneCard({scale:1,x:-5000,y:-4000},boxes,viewport),r=L.screenRect(boxes[1],away);
  assert(r.right>0&&r.left<800&&r.bottom>0&&r.top<600,'dragged far away: a card is brought back');
  const far=L.keepOneCard({scale:1,x:9000,y:9000},boxes,viewport),r0=L.screenRect(boxes[0],far);
  assert(r0.left<800&&r0.top<600,'and in the other direction');
  const inside=L.shiftIntoView({left:700,top:50,right:900,bottom:300},{left:8,right:792,top:68,bottom:592});
  assert.deepEqual(plain(inside),{dx:-108,dy:18},'focus brings the card into the free area');
  assert.deepEqual(plain(L.shiftIntoView({left:100,top:100,right:200,bottom:200},{left:8,right:792,top:68,bottom:592})),{dx:0,dy:0});
  assert.deepEqual(plain(L.readingOrder({a:{x:50,y:300},b:{x:10,y:0},c:{x:0,y:300},d:{x:90,y:0}})),['b','d','c','a'],'generation by generation, left to right');
  console.log('Guest view: fit zoom formula, margins and band, zoom around the pointer, max 1.3, one card always in view.');
}

/* ---- TC-STORY-039-12: tap snapping and double tap ---- */
{
  const rects=[{id:'a',left:100,top:100,right:140,bottom:160},{id:'b',left:200,top:100,right:240,bottom:160}];
  assert.equal(L.TAP_SNAP,22);
  assert.equal(L.snapTap({x:150,y:130},rects),'a','10 px outside a shield');
  assert.equal(L.snapTap({x:161,y:130},rects),'a','21 px outside a shield');
  assert.equal(L.snapTap({x:162,y:130},rects),null,'22 px or more is a tap on the paper');
  assert.equal(L.snapTap({x:60,y:130},rects),null,'40 px outside');
  assert.equal(L.snapTap({x:120,y:130},rects),'a','inside is a hit');
  const close=[{id:'a',left:100,top:100,right:140,bottom:160},{id:'b',left:162,top:100,right:242,bottom:160}];  // 22 px between them
  assert.equal(L.snapTap({x:150,y:130},close),'a','between two shields: the nearer');
  assert.equal(L.snapTap({x:152,y:130},close),'b');
  assert.equal(L.snapTap({x:151,y:130},close),'a','equal distance: the nearest centre');
  assert.equal(L.snapTap({x:151,y:130},[close[1],close[0]]),'a','whatever the order');
  assert.equal(L.snapTap({x:0,y:0},[]),null);
  const first={x:100,y:100,time:1000};
  assert(L.isDoubleTap(first,{x:120,y:110,time:1300}),'300 ms and 30 px');
  assert(!L.isDoubleTap(first,{x:120,y:110,time:1301}),'later than 300 ms');
  assert(!L.isDoubleTap(first,{x:131,y:100,time:1100}),'further than 30 px');
  assert(!L.isDoubleTap(null,first));
  assert.equal(L.DOUBLE_TAP.zoom,2.5);
  console.log('Guest taps: 22 px snapping to the nearest shield, double tap 300 ms / 30 px x2.5.');
}

/* ---- TC-STORY-039-13: where the tooltip goes ---- */
{
  const viewport={width:1280,height:800},size={width:200,height:70};
  const place=(anchor,extra={})=>L.placeTooltip({anchor,size,viewport,...extra});
  const card=(left,top)=>({left,top,right:left+120,bottom:top+160});
  const above=place(card(600,300));
  assert.deepEqual([above.placement,above.left,above.top],['above',560,300-8-70],'centred above, 8 px gap');
  const below=place(card(600,100));
  assert.equal(below.placement,'below','the top band (68 px) counts as occupied');
  assert.equal(below.top,100+160+8);
  const nearTop=place(card(600,150));  // 150-8-70 = 72 >= 68: above
  assert.equal(nearTop.placement,'above');
  assert.equal(place(card(600,145)).placement,'below');
  const edge=place(card(2,300));
  assert.equal(edge.left,8,'at least 8 px from the left edge');
  assert.equal(place(card(1170,300)).left,1280-8-200,'and from the right edge');
  const safe=place(card(2,300),{safe:{left:20,top:0,right:0,bottom:0}});
  assert.equal(safe.left,28,'plus the safe area');
  const tall={left:500,top:60,right:700,bottom:760};   // a large card in a low window: neither above nor below
  const side=place(tall);
  assert(['right','left'].includes(side.placement),'right, then left: '+side.placement);
  assert.equal(side.left,700+8);
  assert.equal(place({left:1000,top:60,right:1270,bottom:760}).placement,'left');
  const avoid=card(600,300),cover=L.placeTooltip({anchor:card(560,300),size,viewport,avoid:{left:600,top:300-8-70,right:800,bottom:300}});
  assert.notEqual(cover.placement,'above','it does not cover the selected card where another placement allows it');
  const clamped=L.placeTooltip({anchor:{left:0,top:0,right:1280,bottom:800},size:{width:300,height:100},viewport});
  assert.equal(clamped.placement,'clamped');
  assert(clamped.left>=8&&clamped.left+300<=1272&&clamped.top>=8&&clamped.top+100<=792,'the last resort stays 8 px from every edge');
  for(const [x,y] of [[0,0],[1200,0],[0,700],[1200,700],[640,400]]){
    const at=place({left:x,top:y,right:x+80,bottom:y+100}),r={left:at.left,top:at.top,right:at.left+200,bottom:at.top+70};
    assert(r.left>=8&&r.top>=8&&r.right<=1272&&r.bottom<=792,'always 8 px from every edge: '+JSON.stringify([x,y,at]));
  }
  console.log('Guest tooltip: above, below, right, left, clamped; 8 px from every edge; the top band; the selected card.');
}

/* ---- TC-STORY-039-16 (the colours of the style sheet) and the constants of TC-STORY-039-03 ---- */
{
  const pairs=[['#2f2a26','#e6e0cc',10.7,'ink on the light face'],['#5f564e','#e6e0cc',5.4,'secondary on the light face'],['#f6efe0','#3a332d',10.8,'ink on the dark face'],['#d9cfbb','#3a332d',8.0,'secondary on the dark face'],
    ['#2f2a26','#fffdf8',14.0,'tooltip'],['#23392f','#ffffff',12.4,'skip link and button'],['#d4a62e','#3a332d',5.5,'gold on the dark face'],['#d4a62e','#2f2a26',6.3,'gold on the outer line'],['#12294d','#fffdf8',14.3,'navy ring on the white band'],['#fffdf8','#3a332d',12.2,'white band on the dark face']];
  for(const [fg,bg,minimum,label] of pairs){
    const value=L.contrast(fg,bg);
    assert(value>=Math.min(minimum-0.3,4.5)&&value>=(label.includes('secondary on the light')?4.7:3),`${label}: ${value.toFixed(2)}`);
    assert(Math.abs(value-minimum)<0.25,`${label}: ${value.toFixed(2)} is the value of the design notes (${minimum})`);
  }
  assert.equal(L.contrast('#000000','#ffffff').toFixed(2),'21.00');
  for(const [fg,bg] of [['#2f2a26','#e6e0cc'],['#5f564e','#e6e0cc'],['#f6efe0','#3a332d'],['#d9cfbb','#3a332d']])assert(L.contrast(fg,bg)>=4.5);
  // the text widths: one named constant per line, in the code and in the style sheet
  for(const [line,px] of Object.entries({first:74,last:69,dates:70,city:56})){
    assert.equal(L.TEXT_WIDTH[line],px);
    assert(css.includes(`--gc-width-${line}: ${px}px`),`the style sheet has the width of the ${line} line`);
  }
  assert.deepEqual({...L.FONT},{first:13.5,last:14.5,dates:11.5,city:11.5,floor:11});
  assert(Math.min(L.FONT.first,L.FONT.last,L.FONT.dates,L.FONT.city)>=L.FONT.floor,'every card line is at least 11 px');
  for(const [rule,size] of [['gc-first','13.5px'],['gc-last','14.5px'],['gc-years','11.5px'],['gc-city','11.5px']])assert(new RegExp(`\\.${rule}\\b[^}]*font-size: ${size}`).test(css),rule+' size');
  assert(/\.gc-last[^}]*font-weight: 600/.test(css)&&/\.gc-first[^}]*font-weight: 500/.test(css)&&/\.gc-city[^}]*font-style: italic/.test(css));
  assert(/font-family: "EB Garamond"/.test(css)&&css.includes('"Iowan Old Style", Georgia, serif'));
  assert(!/https?:\/\//.test(css.replace(/\/\*[\s\S]*?\*\//g,'')),'the style sheet names no third-party host');
  assert(/--guest-veil: \.65;/.test(css),'the veil knob stays; STORY-044 tuned it from .5 to .65 to reach the 1.6:1 spread');
  console.log('Guest colours and text constants: contrasts of the design notes, widths, sizes, weights, font stack, no third-party host.');
}

/* ---- TC-STORY-044-09: the rules STORY-044 added or changed (body, body::before and .guest-panel) start with body.guest-view; the rest of the
   style sheet was not touched by the story (the controls and the tooltip classes are the older ones and are not checked here) ---- */
{
  const bare=css.replace(/\/\*[\s\S]*?\*\//g,'');
  const rules=[...bare.matchAll(/(^|\})\s*([^{}@][^{}]*)\{/g)].map(m=>m[2].trim()).filter(Boolean);
  const changed=rules.filter(text=>/guest-panel|::before|--guest-veil/.test(text)||/^body\.guest-view\s*$/.test(text));
  assert(changed.length>=3,'the background rules are found: '+changed.join(' | '));
  for(const selector of changed.join(',').split(',').map(s=>s.trim()))assert(selector.startsWith('body.guest-view'),'the selector starts with body.guest-view: '+selector);
  assert(/body\.guest-view \.guest-panel \{/.test(css)&&/body\.guest-view::before \{/.test(css));
  assert(!/backdrop-filter/.test(bare),'no backdrop-filter in the guest style sheet');
  assert(/inset: -16px/.test(bare)&&/filter: saturate\(\.7\) blur\(2px\)/.test(bare)&&bare.includes('rgba(240,230,205,var(--guest-veil))'));
  assert(bare.includes('radial-gradient(closest-side, rgba(248,242,226,.9) 62%, rgba(248,242,226,0) 100%)'));
  assert(!bare.includes('224,215,193'),'the old veil colour is gone');
  // the pure panel box: all cards plus max(40 px, 12 % of the smaller screen side) on every side
  const boxes=[{x:0,y:0,w:176,h:246},{x:400,y:330,w:176,h:246}];
  assert.deepEqual(plain(L.panelBox(boxes,{width:1280,height:800})),{x:-96,y:-96,w:768,h:768,margin:96});
  assert.deepEqual(plain(L.panelBox(boxes,{width:390,height:844})),{x:-46.8,y:-46.8,w:669.6,h:669.6,margin:46.8});
  assert.equal(L.panelBox(boxes,{width:320,height:200}).margin,40,'the margin is at least 40 px');
  assert.equal(L.panelBox([],{width:1280,height:800}),null);
  console.log('Guest background (STORY-044): selectors under body.guest-view, option C values, no backdrop-filter, the panel box.');
}
