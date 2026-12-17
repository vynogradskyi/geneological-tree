(async () => {
  'use strict';
  const I=window.GenealogyI18n;await I.ready;
  const t=(key,values)=>I.t(key,values);
  const responsive=window.GenealogyResponsive;responsive.init();
  const failureText=error=>t(error?.type==='network'?'Brak połączenia z siecią. Sprawdź internet i spróbuj ponownie.':error?.type==='rate'?'Zbyt wiele zapytań. Spróbuj ponownie za chwilę.':'Nie udało się wczytać danych. Spróbuj ponownie.');
  /* The message panel of the family mode: an error with the buttons that make sense, or a notice with OK. */
  const byId=id=>document.getElementById(id);
  const panel={
    show(text,{retry,signOut,ok}={}){
      byId('family-panel-text').textContent=text;
      for(const [name,action] of [['retry',retry],['signout',signOut],['ok',ok]]){const button=byId('family-panel-'+name);button.hidden=!action;button.onclick=action?()=>{panel.hide();action();}:null;}
      byId('family-panel').hidden=false;[...byId('family-panel').querySelectorAll('button')].find(button=>!button.hidden)?.focus();
    },
    hide(){byId('family-panel').hidden=true;}
  };
  // A signed-in user whose API does not answer at the start of the page: the message only (decision Q4), no snapshot.
  function blockedBoot({error,session}){
    byId('family-wait').hidden=true;document.body.classList.add('family-blocked');byId('family-account').hidden=true;
    panel.show(failureText(error),{retry:()=>location.reload(),signOut:async()=>{await session.signOut();location.reload();}});I.dom(byId('family-panel'));
  }
  const seed = await (window.GENEALOGY_READY || Promise.resolve(window.GENEALOGY));
  byId('family-wait').hidden=true;
  if(seed?.blocked){blockedBoot(seed.blocked);return;}
  // The guest snapshot (STORY-021): the model starts from the tree and gets the cards of the language when they arrive.
  let snapshot=seed?.static?{...seed}:null,source=snapshot?.source||null;
  // A restored family session (STORY-027 Q3): GENEALOGY_READY resolves to this object for the life of the tab, so it must
  // not keep the source, the session, the tree or the cards of the family after a sign-out (STORY-030 criterion 9).
  if(seed?.family)for(const key of Object.keys(seed))if(key!=='static'&&key!=='family')delete seed[key];
  /* The guest view (STORY-039): the public tree for a guest of the static snapshot (web/guest-view.js) and, since STORY-040, of the
     offline package opened from a disk (the same views, from web/family-data.js). The family site after the sign-in and the local
     editor keep the page below as it is. classicGuest: the browser tests of the
     older guest page set this flag before the page starts (tests/test_e2e.py); the site never defines it. */
  const classicGuest=window.GENEALOGY_CLASSIC_GUEST===true;
  const guest=()=>!!snapshot&&!snapshot.family&&!classicGuest;
  const layoutMetrics=()=>guest()?window.GenealogyGuestCardMetrics:window.GenealogyCardMetrics;
  const storage=snapshot?{mode:'readonly',state:null}:await GenealogyStorage.open(seed);
  const G = snapshot?GenealogyFamilyModel.fromTree(snapshot.meta,snapshot.tree):structuredClone(storage.state);
  let layoutKeys=[];  // keys the layout adds to the model (nodes, edges, sizes…), kept for reuse by replace()
  // JSON without key order: Firestore returns map keys in its own order, the local copy in the file order.
  const canonical=value=>JSON.stringify(value,(key,item)=>item&&typeof item==='object'&&!Array.isArray(item)?Object.fromEntries(Object.keys(item).sort().map(name=>[name,item[name]])):item);
  const layOut=()=>{const layout=GenealogyFamilyLayout.create(G.data,G.presentation,layoutMetrics());layoutKeys=Object.keys(layout);Object.assign(G,layout);};
  /* The local editor server computes the layout with this same web/family-layout.js (scripts/layout_runner.cjs) for
     the records it sends; recomputing it here cost 1.7 s in Chrome and 4+ s in WebKit for 133 people. The published
     site keeps computing it: its data snapshot may be older than the deployed layout code. */
  const LAYOUT_KEYS=['nodes','edges','ranks','branches','direct','generations','width','height','disconnectedPeople','layoutPolicy','layoutWarnings'];
  // layoutCode: the editor server states that this layout comes from the layout code it serves (scripts/editor_server).
  const serverLayout=model=>storage.mode==='project'&&typeof model.layoutCode==='string'&&model.layoutPolicy?.version===GenealogyFamilyLayout.version&&model.nodes&&Array.isArray(model.edges)
    &&Object.keys(model.nodes).length===model.data.people.length&&model.data.people.every(p=>model.nodes[p.id]);
  if(serverLayout(G))layoutKeys=LAYOUT_KEYS.filter(key=>Object.hasOwn(G,key));else layOut();
  GenealogyCardView.normalize(G,layoutMetrics());
  window.GENEALOGY = G;
  const textReady=()=>!snapshot||G.cardsLanguage!==null;  // the cards (names, dates) of a language are loaded
  const metrics=window.GenealogyCardMetrics;
  document.documentElement.style.setProperty('--card-width',metrics.width+'px');
  document.documentElement.style.setProperty('--card-height',metrics.height+'px');
  document.documentElement.style.setProperty('--card-photo',metrics.photo+'px');
  const people = new Map(G.data.people.map(p => [p.id, p]));
  const $ = id => document.getElementById(id);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const normal = value => String(value).normalize('NFD').replace(/[\u0300-\u036f]/g,'').replace(/ł/g,'l').replace(/Ł/g,'L').toLowerCase();
  const display=p=>I.person(p,G);
  const fullName = raw => {const p=display(raw);return [p.firstName || t('Imię nieznane'),p.lastName].filter(Boolean).join(' ');};
  const shortName = p => {if(p.firstName||p.lastName)return fullName(p);const child=[...people.values()].find(c=>(c.Mommy===p.id||c.Daddy===p.id)&&(c.firstName||c.lastName));return child?t(child.Mommy===p.id?'Matka osoby {value} · imię nieznane':'Ojciec osoby {value} · imię nieznane',{value:fullName(child)}):fullName(p);};
  const date = value => GenealogyDates.date(value);
  const life = p => GenealogyDates.life(p);
  const place = value => value ? [value.city, value.region, value.country].filter(Boolean).join(', ') || 'nieznane' : 'nieznane';
  const extraLines = raw => {const p=display(raw);return [p.maidenName ? `z domu ${p.maidenName}` : '', p.formerLastNames.length ? `poprz. ${p.formerLastNames.join(', ')}` : '', p.title || '', p.occupation || '', p.deathCircumstances || ''].filter(Boolean).map(I.translate);};
  const pathData = points => `M ${points[0].join(' ')} C ${points.slice(1).map(p => p.join(' ')).join(' ')}`;
  const viewport = $('viewport'), world = $('world'), personDialog = $('person-dialog'), photoDialog = $('photo-dialog');
  const state = {scale:1,x:0,y:0,selected:null};let sheetReturn=null;
  let view='tree',tab=null,viewReady=false;  // the view of the page (STORY-036): 'tree' | 'stories'; the tab of the stories, built on the first opening; the hash of the address was read
  /* Portraits: the snapshot loads a thumbnail per person after the tree is shown (see `portraits` below); the offline
     snapshot and the editor have them all in G.thumbnails. loading → skeleton, ready → image, failed → initials. */
  const portraitState=new Map();
  const portraitOf=id=>snapshot?(people.get(id).hasPortrait?portraitState.get(id)||{status:'loading'}:null):(G.thumbnails[id]?{status:'ready',url:G.thumbnails[id]}:null);
  const photoSlot=(id,initials)=>{
    const portrait=portraitOf(id);
    if(portrait?.status==='ready')return `<img class="node-photo" src="${esc(portrait.url)}" alt="" draggable="false">`;
    if(portrait?.status==='loading')return '<span class="node-photo node-skeleton" aria-hidden="true"></span>';
    return `<span class="node-photo node-placeholder"><b>${esc(initials)}</b><span>brak zdjęcia</span></span>`;
  };
  const generations=GenealogyGenerations.create({element:$('generation-scale'),model:G,t});
  const viewArea=()=>{const left=$('generation-scale').offsetWidth;return {left,width:Math.max(1,viewport.clientWidth-left),centerX:(viewport.clientWidth+left)/2};};
  function updateGenerations(){generations.update(state);}
  personDialog.addEventListener('close',()=>{
    if(detailsEditor)closeDetailsEditor();else paintEditEntry();  // the panel closed with the form open (not by the form): the text is gone, nothing is kept
    GenealogyStoryComments.reset();GenealogyStoryLikes.reset();  // the comments and the likes of a story live while it is open (STORY-037/038)
    if(storyPanel?.editor){const editor=storyPanel.editor;storyPanel.editor=null;editor.flush();editor.dispose();storyPanel.level=storyPanel.editFrom||'details';}  // the panel closed with the editor open: the draft is on the device, the form is gone
    if(storyPanel&&storyPanel.personId===null){const back=storyPanel.back;storyPanel=null;if(back==='add')tab?.focusAdd();else tab?.focusCard(back);return;}  // a story opened from the tab (STORY-036): the focus goes back to its card, the tree is not touched
    if(sheetReturn){Object.assign(state,sheetReturn);sheetReturn=null;transform();}personButtons.get(state.selected)?.focus({preventScroll:true});});
  const svg = $('connections'), personButtons = new Map();
  const guestView=GenealogyGuestView.create({active:guest,model:()=>G,people,buttons:personButtons,state,elements:{viewport,world,svg,layer:$('people')},transform:()=>transform(),t,display,textReady,portrait:portraitOf,unknownName:()=>t('Imię nieznane')});
  if(guest())guestView.enter();else guestView.leave();
  let colors=GenealogyColors.create(G.data,G.edges,G.presentation);
  const fields=GenealogyFields.create($('family-fields'));
  let lineage=GenealogyLineage.collect(G.data,G.edges,state.selected);
  function paintLineage(){
    if(guest()){guestView.paintSelection();return;}
    lineage=GenealogyLineage.collect(G.data,G.edges,state.selected);state.selected=lineage.selected;
    for(const[id,button]of personButtons){
      button.classList.toggle('selected',id===state.selected);
      button.classList.toggle('lineage-member',lineage.people.has(id));
      if(id===state.selected)button.setAttribute('aria-current','true');else button.removeAttribute('aria-current');
      const dark=lineage.people.has(id),person=people.get(id);
      button.setAttribute('aria-label',textReady()?t(dark?'{value}. Otwórz szczegóły':'{value}. Podświetl linię rodzinną',{value:`${shortName(person)}, ${life(display(person))}`}):t('Wczytuję dane osoby…'));
      if(dark)button.setAttribute('aria-haspopup','dialog');else button.removeAttribute('aria-haspopup');
    }
    svg.querySelectorAll('[data-edge-index]').forEach(path=>path.classList.toggle('lineage-link',lineage.edges.has(+path.dataset.edgeIndex)));
    GenealogyLineage.paint(svg,G.edges,lineage);
    $('lineage-controls').hidden=!state.selected;
  }
  function selectPerson(id){state.selected=id;paintLineage();}
  function highlightPerson(id){
    selectPerson(id);
    $('announcer').textContent=textReady()?t('Podświetlono linię osoby {value}. Naciśnij ciemną kartę, aby otworzyć szczegóły.',{value:fullName(people.get(id))}):'';
  }
  $('clear-lineage').onclick=()=>{const old=state.selected;selectPerson(null);$('announcer').textContent=t('Podświetlenie wyczyszczone.');personButtons.get(old)?.focus({preventScroll:true});};
  document.addEventListener('keydown',event=>{
    if(event.key==='Escape'&&!guest()&&!event.defaultPrevented&&view==='tree'&&!document.querySelector('dialog[open]')){
      if(state.selected){$('clear-lineage').click();event.preventDefault();}
    }
  });
  function paintConnections(){
    fields.update(G,colors);
    svg.replaceChildren();
    const defs=document.createElementNS('http://www.w3.org/2000/svg','defs');svg.append(defs);
    let gradientNumber=0;
  for (const [edgeIndex,edge] of G.edges.entries()) {
    for (const points of edge.paths) {
      const path = document.createElementNS('http://www.w3.org/2000/svg','path');
      path.setAttribute('d',pathData(points)); path.setAttribute('class',`connection ${edge.kind}`);path.dataset.edgeIndex=edgeIndex;
      if(edge.kind==='parent'){
        const {from,to}=colors.edge(edge),id='family-color-'+gradientNumber++;
        if(from===to){path.style.stroke=from;svg.append(path);continue;}
        const gradient=document.createElementNS('http://www.w3.org/2000/svg','linearGradient');
        gradient.id=id;gradient.setAttribute('gradientUnits','userSpaceOnUse');
        for(const[key,value]of Object.entries({x1:points[0][0],y1:points[0][1],x2:points.at(-1)[0],y2:points.at(-1)[1]}))gradient.setAttribute(key,value);
        for(const[offset,color]of GenealogyColors.stops(from,to)){const stop=document.createElementNS('http://www.w3.org/2000/svg','stop');stop.setAttribute('offset',offset);stop.setAttribute('stop-color',color);gradient.append(stop);}
        defs.append(gradient);path.style.stroke=`url(#${id})`;
      }
      svg.append(path);
    }
    for (const label of edge.labels) {
      const text = document.createElementNS('http://www.w3.org/2000/svg','text');
      text.setAttribute('x',label.x);text.setAttribute('y',label.y);text.setAttribute('text-anchor','middle');text.setAttribute('class','edge-label');text.textContent=t(label.text);svg.append(text);
    }
  }
  }
  function drawTree(){
    if(guest()){guestView.draw();return;}
    colors=GenealogyColors.create(G.data,G.edges,G.presentation);
    svg.replaceChildren();$('people').replaceChildren();personButtons.clear();
  world.style.width = G.width+'px'; world.style.height = G.height+'px';
  svg.setAttribute('width',G.width); svg.setAttribute('height',G.height);
  paintConnections();
  for (const raw of people.values()) {
    const p=display(raw);
    const pos=G.nodes[p.id],button=document.createElement('button');
    button.type='button';button.className=`person-node branch-${G.branches[p.id]}`;button.dataset.person=p.id;
    Object.assign(button.style,{left:pos.x+'px',top:pos.y+'px',width:pos.w+'px',height:pos.h+'px'});button.classList.toggle('selected',state.selected===p.id);
    const theme=colors.people[p.id];button.style.setProperty('--branch-color',theme.color);button.style.setProperty('--branch-tint',theme.tint);button.style.setProperty('--branch-band',`linear-gradient(90deg,${theme.bands[0]} 0 50%,${theme.bands[1]} 50% 100%)`);
    const known=textReady(),initials=[p.firstName?.[0],p.lastName?.[0]].filter(Boolean).join('') || (known?'?':'');
    const image=photoSlot(p.id,initials);
    if(known){
      const subtitles=extraLines(p);
      button.innerHTML=image+`<span class="node-names"><span class="node-name">${esc(p.firstName || t('Imię nieznane'))}</span>`+`<span class="node-name">${esc(p.lastName || p.title || '')}</span></span>`+(subtitles.length?`<span class="node-subtitle">${esc(subtitles.filter(s=>s!==p.title).slice(0,2).join(' · '))}</span>`:'')+`<span class="node-dates">${esc(life(p))}</span>`;
    }else button.innerHTML=image+'<span class="node-names"><span class="node-name skeleton-line" aria-hidden="true"></span><span class="node-name skeleton-line" aria-hidden="true"></span></span><span class="node-dates skeleton-line" aria-hidden="true"></span>';
    if(!known){button.setAttribute('aria-busy','true');button.tabIndex=-1;}
    button.addEventListener('click',()=>{if(!panMoved){if(lineage.people.has(p.id)){if(textReady())openPerson(p.id);}else highlightPerson(p.id);}});
    $('people').append(button);GenealogyCardView.fit(button);personButtons.set(p.id,button);
  }
  const known=textReady(),author=known?fullName(people.get(G.data.rootPersonId)):'';$('author-name').textContent=author;
  document.title=t('Moje drzewo genealogiczne')+(known?' · '+author:'');
  $('go-root').textContent=known&&display(people.get(G.data.rootPersonId)).firstName||t('Osoba główna');
  $('summary').textContent=I.summary(people.size,G.generations);
  $('updated-on').textContent=G.updatedOn||t('dane z bazy');$('mobile-root-name').textContent=author;
  paintLineage();I.dom();generations.refresh();updateGenerations();
  }
  const early=snapshot&&source.peek(`people:${snapshot.language}`);
  if(early)GenealogyFamilyModel.applyPeople(G,early);
  drawTree();
  function transform(){svg.style.setProperty('--lineage-scale',state.scale);world.style.transform=`translate(${state.x}px,${state.y}px) scale(${state.scale})`;$('zoom-label').textContent=Math.round(state.scale*100)+'%';updateGenerations();if(guest())guestView.sync();}
  function focusPerson(id, scale=1){const n=G.nodes[id];state.scale=scale;state.x=viewArea().centerX-(n.x+n.w/2)*scale;state.y=Math.min(viewport.clientHeight*.72,viewport.clientHeight-n.h*scale/2-(responsive.mobile?88:24))-(n.y+n.h/2)*scale;transform();}
  function zoom(factor,x=viewArea().centerX,y=viewport.clientHeight/2){const old=state.scale;state.scale=Math.max(.01,Math.min(2.5,old*factor));state.x=x-(x-state.x)*state.scale/old;state.y=y-(y-state.y)*state.scale/old;transform();}
  $('zoom-in').onclick=()=>zoom(1.25);$('zoom-out').onclick=()=>zoom(.8);
  function goRoot(){
    if(!responsive.mobile){focusPerson(G.data.rootPersonId,1);return;}
    if(viewport.clientHeight<500){focusPerson(G.data.rootPersonId,.75);return;}
    const p=people.get(G.data.rootPersonId),nodes=[p.id,p.Mommy,p.Daddy].filter(Boolean).map(id=>G.nodes[id]);
    const left=Math.min(...nodes.map(n=>n.x)),right=Math.max(...nodes.map(n=>n.x+n.w)),top=Math.min(...nodes.map(n=>n.y)),bottom=Math.max(...nodes.map(n=>n.y+n.h));
    const area=viewArea(),familyScale=Math.min(.9,(area.width-24)/(right-left),(viewport.clientHeight-96)/(bottom-top));
    // Expanded ancestor branches can put the parents several screens apart.
    // Keep the root readable; relatives remain accessible through the person sheet.
    if(familyScale<.5){focusPerson(p.id,.75);return;}
    state.scale=familyScale;
    state.x=area.left+(area.width-(right-left)*state.scale)/2-left*state.scale;state.y=(viewport.clientHeight-76-(bottom-top)*state.scale)/2-top*state.scale;transform();
  }
  $('go-root').onclick=goRoot;
  $('fit-tree').onclick=()=>{const area=viewArea(),height=viewport.clientHeight-(responsive.mobile?90:0);state.scale=Math.max(.01,Math.min((area.width-50)/G.width,(height-70)/G.height));state.x=area.left+(area.width-G.width*state.scale)/2;state.y=(height-G.height*state.scale)/2+12;transform();};
  // Dragging pans the tree; two fingers zoom. A click right after panning is ignored.
  let pan=null,panMoved=false;
  const pointers=new Map();let pinch=null;
  viewport.addEventListener('pointerdown',e=>{
    if(guest()||e.button!==0||e.target.closest('#mobile-quick-actions,#lineage-controls'))return;
    pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});
    pan={id:e.pointerId,startX:e.clientX,startY:e.clientY,x:state.x,y:state.y};panMoved=false;
    if(pointers.size===2){const[a,b]=[...pointers.values()];const rect=viewport.getBoundingClientRect();pinch={distance:Math.hypot(a.x-b.x,a.y-b.y),scale:state.scale,worldX:((a.x+b.x)/2-rect.left-state.x)/state.scale,worldY:((a.y+b.y)/2-rect.top-state.y)/state.scale};}
    if(!e.target.closest('.person-node'))viewport.setPointerCapture(e.pointerId);
  });
  viewport.addEventListener('pointermove',e=>{
    if(!pointers.has(e.pointerId))return;
    pointers.set(e.pointerId,{x:e.clientX,y:e.clientY});
    if(pinch&&pointers.size===2){const[a,b]=[...pointers.values()];const distance=Math.hypot(a.x-b.x,a.y-b.y),rect=viewport.getBoundingClientRect();state.scale=Math.max(.01,Math.min(2.5,pinch.scale*distance/pinch.distance));state.x=(a.x+b.x)/2-rect.left-pinch.worldX*state.scale;state.y=(a.y+b.y)/2-rect.top-pinch.worldY*state.scale;transform();panMoved=true;return;}
    if(pan?.id!==e.pointerId)return;
    const dx=e.clientX-pan.startX,dy=e.clientY-pan.startY;
    if(Math.hypot(dx,dy)>6)panMoved=true;
    if(!panMoved)return;
    if(!viewport.hasPointerCapture(e.pointerId))viewport.setPointerCapture(e.pointerId);
    state.x=pan.x+dx;state.y=pan.y+dy;viewport.classList.add('dragging');transform();
  });
  function stopPan(e){
    pointers.delete(e.pointerId);pinch=null;pan=null;viewport.classList.remove('dragging');
    if(pointers.size===1){const[id,point]=[...pointers][0];pan={id,startX:point.x,startY:point.y,x:state.x,y:state.y};}
    if(viewport.hasPointerCapture(e.pointerId))viewport.releasePointerCapture(e.pointerId);
    setTimeout(()=>{panMoved=false;},0);
  }
  viewport.addEventListener('pointerup',e=>{if(!guest())stopPan(e);});
  viewport.addEventListener('pointercancel',e=>{if(!guest())stopPan(e);});
  viewport.addEventListener('lostpointercapture',e=>{if(pan?.id===e.pointerId)stopPan(e);});
  window.addEventListener('blur',()=>{if(pan)stopPan({pointerId:pan.id});});
  viewport.addEventListener('wheel',e=>{if(guest())return;e.preventDefault();const r=viewport.getBoundingClientRect();if(e.ctrlKey||e.metaKey){zoom(Math.exp(-e.deltaY*.008),e.clientX-r.left,e.clientY-r.top);}else{state.x-=e.deltaX;state.y-=e.deltaY;transform();}},{passive:false});
  function relationButton(id){const p=people.get(id);return `<button class="relative-link" type="button" data-relative="${esc(id)}">${esc(shortName(p))}${p.birthYear?` <small>(${p.birthYear})</small>`:''}</button>`;}
  function relativeRow(label, ids){return `<div class="relative-row"><span>${esc(label)}</span><div class="relative-list">${ids.length?ids.map(relationButton).join(''):'<span class="unknown">brak danych</span>'}</div></div>`;}
  let onPersonView = () => {},clearSources=()=>{};
  let detailsToken=0,enlargeToken=0,shown=null;  // shown: {id, detail} of the open Details panel; detailsToken drops answers of an earlier request
  /* The panel of the stories (STORY-032): which level of the panel of `personId` is shown — 'details' or 'story' (storyFrom:
     the level it was opened from) — and the scroll of the levels left behind. A panel opened from the tab «Rodzinne historie»
     (STORY-036) has no person (personId null): only the levels 'story' and 'edit', the way back closes the panel
     (storyFrom/editFrom 'tab'), back is what gets the focus then ('add' or the id of a story).
     storyState: the stories of that person, {personId, token, status: pending|off|loading|ready|error, list, error};
     only here, in the memory of this page (not in G, the DOM between screens, or any storage of the browser). */
  let storyPanel=null,storyState=null,storiesToken=0;
  /* The editor of the Details of a person (STORY-045, web/details-edit.js): its controller, whether its one history entry is on the stack, the number of
     popstates of its own Back that are to be ignored, whether the language is being switched by it. See «Editing the Details» below. */
  let detailsEditor=null,detailsHistory=false,detailsPops=0,detailsSwitching=false,detailsCode=null,detailsRestore=null;
  /* A fifth level (STORY-033): 'edit' — the editor of a new story or of a story of the author (web/story-editor.js), in the
     same panel. storyPanel.editor is its controller, editFrom the level it was opened from, opener what had the focus;
     storyPanel.story is the story the 'story' level shows when it is not in the list of the person (a story that was
     just saved without them, or changed by an edit), notice the line above its title ('saved' | 'changed'). */
  /* Details of a person (notes, open questions, …). The offline snapshot and the editor have them in the record; the
     guest snapshot loads them when the card is opened, once per person and language in a session (STORY-021). */
  function detailState(id){
    if(!snapshot)return {};
    const cached=source.peek(`details:${I.language}:${id}`);
    return cached?{details:cached}:{loading:true};
  }
  function loadDetails(id){
    const token=++detailsToken;
    source.details(id,I.language).then(details=>{if(token!==detailsToken)return;if(storyPanel?.personId===id&&storyPanel.level!=='details'){shown={id,detail:{details}};return;}fillDetails(id,{details});}).catch(error=>{if(token!==detailsToken||error.stale)return;if(familyMode)familyFailure(error);else fillDetails(id,{error});});
  }
  /* The portrait block of the Details hero (also replaced alone when the thumbnail arrives, see paintPortrait). */
  function heroPortrait(id,p){
    const portrait=snapshot?portraitOf(id):(p.photo?{status:'ready'}:null);
    if(portrait?.status==='loading')portraits.request(id);
    const html=portrait?.status==='ready'?`<button class="portrait-button" type="button" id="enlarge-portrait" aria-label="Powiększ zdjęcie ${esc(fullName(p))}"><img src="${esc(snapshot?portrait.url:p.photo)}" alt="Portret: ${esc(fullName(p))}"><span>Powiększ zdjęcie</span></button>`
      :portrait?.status==='loading'?'<div class="hero-skeleton node-skeleton" aria-hidden="true"></div>':`<div class="detail-initials">${esc(p.firstName?.[0]||'?')}</div>`;
    return {portrait,html};
  }
  function bindEnlarge(id,p,portrait){
    if(!$('enlarge-portrait'))return;
    $('enlarge-portrait').onclick=()=>{
      const full=$('full-photo'),token=++enlargeToken;full.alt=fullName(p);
      if(!snapshot){full.src=p.photo;photoDialog.showModal();return;}
      full.src=portrait.url;photoDialog.showModal();  // the thumbnail at once, the original replaces it when it has loaded
      source.original(id).then(url=>{const big=new Image();big.onload=()=>{if(token===enlargeToken)full.src=url;};big.src=url;}).catch(error=>{if(!error.stale)message(failureText(error));});
    };
  }
  function fillDetails(id,detail){
    const previousScroll=personDialog.scrollTop;clearSources();shown={id,detail};
    const card=display(people.get(id));
    const p=detail.details?GenealogyFamilyModel.withDetails(card,detail.details):card;
    if(storyPanel&&storyPanel.personId===id&&storyPanel.level!=='details'){paintStoryLevel();return p;}  // a story or the list is open: Details wait behind it (STORY-032)
    const children=[...people.values()].filter(c=>c.Mommy===id||c.Daddy===id).map(c=>c.id);
    const siblings=new Set(p.siblings);
    for(const other of people.values())if(other.id!==id&&((p.Mommy&&other.Mommy===p.Mommy)||(p.Daddy&&other.Daddy===p.Daddy)))siblings.add(other.id);
    const marriages=G.data.relationships.filter(r=>r.personIds.includes(id));
    const spouseIds=marriages.map(r=>r.personIds.find(pid=>pid!==id));
    const issues=snapshot?(detail.details?.issues||[]).map(q=>q.text):G.issues.filter(q=>q.personIds?.includes(id)).map(q=>I.issue(q,G));
    const {portrait,html:portraitHtml}=heroPortrait(id,p);
    const status=p.isLiving===true?'żyje':p.isLiving===false?'osoba zmarła':'nieustalony';
    const facts=[['Data urodzenia',GenealogyDates.part(p,'birth')],['Miejsce urodzenia',place(p.birthPlace)],['Status życia',status]];
    if(p.isLiving!==true)facts.push(['Data śmierci',GenealogyDates.part(p,'death')],['Miejsce śmierci',place(p.deathPlace)]);
    if(!p.lastName)facts.unshift(['Nazwisko','nieznane']);
    if(p.deathCircumstances)facts.push(['Okoliczności śmierci',p.deathCircumstances]);
    if(p.patronymic)facts.push(['Imię odojcowskie',p.patronymic]);
    if(p.formerLastNames.length)facts.push(['Poprzednie nazwiska',p.formerLastNames.join(', ')]);
    const sourceContent=`${G.credits.filter(c=>c.personId===id).map(c=>`<p class="photo-credit">Wcześniej wskazane źródło zdjęcia: <a href="${esc(c.sourcePage)}" target="_blank" rel="noopener noreferrer">${esc(c.author)}</a> · <a href="${esc(c.licenseUrl)}" target="_blank" rel="noopener noreferrer">${esc(c.license)}</a>. Obecny plik dostarczony przez użytkownika.</p>`).join('')}`;
    const hasSources=G.credits.some(c=>c.personId===id);
    const sourceInfo=hasSources?`<div class="source-info"><button class="source-info-button" type="button" aria-label="Źródła informacji" aria-expanded="false" aria-controls="person-sources"><span aria-hidden="true">ⓘ</span></button><section id="person-sources" class="sources-popover" role="region" aria-label="Źródła informacji" tabindex="0" hidden>${sourceContent}</section></div>`:'';
    // While Details load (or failed), only what the cards and the tree already say is shown; the rest follows.
    const waiting=detail.loading?`<section class="details-section details-wait" role="status"><p>Wczytuję szczegóły…</p></section>`:detail.error?`<section class="details-section details-error" role="alert"><p>${esc(failureText(detail.error))}</p><button type="button" id="retry-details">Spróbuj ponownie</button></section>`:'';
    const complete=!detail.loading&&!detail.error;
    const lifeHtml=complete?`<section class="details-section life-section"><h3>Życie</h3><dl class="facts">${facts.map(([label,value])=>`<dt>${esc(label)}</dt><dd>${esc(value)}</dd>`).join('')}</dl></section>`:waiting;
    const familyHtml=`<section class="details-section family-section"><h3>Rodzina</h3>${relativeRow('Matka',p.Mommy?[p.Mommy]:[])}${relativeRow('Ojciec',p.Daddy?[p.Daddy]:[])}${relativeRow('Małżeństwa',spouseIds)}${relativeRow('Dzieci',children)}${relativeRow('Rodzeństwo',[...siblings])}${marriages.filter(r=>r.status==='rozwiedzeni').map(r=>`<p class="photo-credit">Rozwód: ${esc(fullName(people.get(r.personIds.find(pid=>pid!==id))))}.</p>`).join('')}</section>`;
    // The family mode (owner decision 08.12.2026, STORY-032): «Rodzina», «Historie», «Życie»; the guest keeps «Życie», «Rodzina».
    const sections=familyMode?familyHtml+(storiesShown(id)?'<section data-stories-place hidden></section>':'')+lifeHtml:lifeHtml+familyHtml;
    $('person-details').innerHTML=`<section class="details-hero">${portraitHtml}<div class="person-title"><h2 id="person-name">${esc(shortName(p))}</h2>${sourceInfo}</div><p class="hero-life">${esc(life(p))}</p>${p.maidenName?`<p class="detail-subtitle">z domu ${esc(p.maidenName)}</p>`:''}${[p.title,p.occupation].filter(Boolean).map(t=>`<span class="role-label">${esc(t)}</span>`).join('')}${I.hasStale(p,G)?`<p class="translation-notice">${esc(t('Brak aktualnego tłumaczenia — pokazano tekst polski.'))}</p>`:''}${G.disconnectedPeople?.includes(p.id)?'<p class="issue">Brak ustalonego połączenia z osobą główną. Sprawdź powiązania rodzinne.</p>':''}</section>`+
      sections+
      (complete&&p.notes?`<section class="details-section"><h3>Historia i uwagi</h3><p class="notes">${esc(p.notes)}</p></section>`:'')+
      (complete&&issues.length?`<section class="details-section"><h3>Do wyjaśnienia</h3>${issues.map(text=>`<p class="issue">${esc(text)}</p>`).join('')}</section>`:'');
    clearSources=GenealogySourceInfo.mount($('person-details').querySelector('.source-info')||$('person-details'),personDialog);
    $('person-details').querySelectorAll('[data-relative]').forEach(button=>button.onclick=()=>goToPerson(button.dataset.relative));
    if($('retry-details'))$('retry-details').onclick=()=>{fillDetails(id,{loading:true});loadDetails(id);};
    bindEnlarge(id,p,portrait);
    $('person-details').querySelector('[data-stories-place]')?.replaceWith(storiesSection());
    paintHeading();
    paintWriteSlots();
    I.dom($('person-details'));personDialog.scrollTop=previousScroll;
    return p;
  }
  /* A person named elsewhere (a relative, the mini card of an author): the tree moves to the card, Details opens. */
  function goToPerson(id){if(!people.has(id))return;if(detailsEditor&&id!==detailsEditor.personId){detailsEditor.requestLeave(()=>goToPerson(id),'person');return;}if(storyPanel?.personId===null){showPersonInTree(id);return;}focusPerson(id,state.scale<.65?.9:state.scale);if(responsive.mobile)sheetReturn={x:state.x,y:state.y,scale:state.scale};openPerson(id);}
  function openPerson(id,{preserveView=false}={}){
    if(detailsEditor&&id!==detailsEditor.personId){detailsEditor.requestLeave(()=>openPerson(id,{preserveView}),'person');return;}
    const previousScroll=personDialog.scrollTop,previousView={...state};
    if(!(preserveView&&storyPanel?.personId===id)){storyPanel={personId:id,level:'details',storyId:null,storyFrom:null,scroll:{}};startStories(id);}  // another person: Details first, the stories asked again
    onPersonView();detailsToken++;selectPerson(id);
    const detail=detailState(id),p=fillDetails(id,detail);
    if(detail.loading)loadDetails(id);
    if(!personDialog.open){if(responsive.mobile)sheetReturn={x:state.x,y:state.y,scale:state.scale};personDialog.classList.remove('sheet-expanded');$('toggle-person-size').setAttribute('aria-expanded','false');personDialog.showModal();}if(responsive.mobile&&!personDialog.classList.contains('sheet-expanded')){const node=G.nodes[id],free=Math.max(120,viewport.clientHeight-personDialog.offsetHeight);state.x=viewport.clientWidth/2-(node.x+node.w/2)*state.scale;state.y=free/2-(node.y+node.h/2)*state.scale;transform();}personDialog.scrollTop=0;
    if(preserveView){Object.assign(state,previousView);transform();personDialog.scrollTop=previousScroll;}
    $('announcer').textContent=t('Otwarta karta: {value}',{value:fullName(p)});I.dom(personDialog);paintEditEntry();
  }
  /* Closing the panel while a story is being written: a new story keeps its draft (the 'close' event flushes it); a change
     with unsaved edits asks «Odrzucić zmiany?» first; nothing closes while the server is answering. */
  function closePanel(){
    if(detailsEditor){detailsEditor.requestLeave(()=>personDialog.close(),'close');return;}  // unsaved text asks first (STORY-045)
    const editing=storyPanel?.level==='edit'&&storyPanel.editor;
    if(editing){if(storyPanel.editor.busy)return;if(storyPanel.editor.mode==='edit'&&storyPanel.editor.dirty()){storyPanel.editor.requestClose();return;}}
    personDialog.close();
  }
  $('close-person').onclick=closePanel;$('close-photo').onclick=()=>photoDialog.close();
  for(const dialog of [personDialog,photoDialog])dialog.addEventListener('click',e=>{if(e.target===dialog){const r=dialog.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom){if(dialog===personDialog)closePanel();else dialog.close();}}});
  let toastTimer;
  function message(text){text=I.translate(text);clearTimeout(toastTimer);const box=$('export-message');box.textContent=text;box.hidden=false;const status=$('person-status');if(personDialog.open){status.textContent=text;status.hidden=false;}toastTimer=setTimeout(()=>{box.hidden=true;status.hidden=true;},7000);}
  let editor;
  if(storage.mode==='project')editor=GenealogyEditor.mount({storage,display,state:()=>G,selected:()=>state.selected,name:fullName,open:openPerson,message,onView:callback=>{onPersonView=callback;},apply:(next,id)=>{
    Object.assign(G,structuredClone(next));if(serverLayout(next))layoutKeys=LAYOUT_KEYS.filter(key=>Object.hasOwn(next,key));else layOut();GenealogyCardView.normalize(G);people.clear();G.data.people.forEach(p=>people.set(p.id,p));drawTree();focusPerson(id,state.scale);openPerson(id);
  },replace:next=>{  // records loaded from Firestore after the sign-in (STORY-024): redraw, keep the view and the open card
    // The layout (~1.7 s for 130+ people, main thread) is recomputed only when what web/family-layout.js reads differs
    // from the shown tree; names, dates, notes and photos always come from `next`.
    const layoutInputs=model=>JSON.stringify([model.data.rootPersonId,
      model.data.people.map(p=>[p.id,p.Mommy??null,p.Daddy??null,p.siblings||[]]),
      model.data.relationships.map(r=>[r.id,r.personIds,r.status??null,r.previousRelationshipId??null]),
      canonical(model.presentation??null)]);
    const previous={...G},kept=layoutInputs(next)===layoutInputs(G)?Object.fromEntries(layoutKeys.map(key=>[key,G[key]])):null;
    try{
      Object.assign(G,structuredClone(next));if(kept)Object.assign(G,kept);else layOut();
    }catch(error){  // the shown tree stays as it was: no new records with the old card positions
      for(const key of Object.keys(G))if(!Object.hasOwn(previous,key))delete G[key];
      Object.assign(G,previous);
      throw Error(t('Nie udało się ułożyć drzewa z danych bazy: {value}',{value:I.translate(error.message)}));
    }
    GenealogyCardView.normalize(G);people.clear();G.data.people.forEach(p=>people.set(p.id,p));drawTree();transform();
    if(personDialog.open&&state.selected&&people.has(state.selected)&&!editor?.isDirty())openPerson(state.selected,{preserveView:true});
  }});
  else{$('edit-person').remove();$('save-mode').textContent='Wersja tylko do odczytu';}
  const languageSelectors=[$('language-select'),$('person-language-select'),$('guest-language')];let languageToken=0;
  /* The page keeps working when the cards cannot be loaded; the error says so and offers a retry. */
  let retryLoad=null;
  function showLoadError(error,retry){
    retryLoad=retry;$('load-error-text').textContent=failureText(error);$('load-error').hidden=false;
    if(personDialog.open){const status=$('person-status');status.textContent=failureText(error);status.setAttribute('role','alert');status.hidden=false;}  // the page below the dialog is not reachable
  }
  function hideLoadError(){retryLoad=null;$('load-error').hidden=true;const status=$('person-status');if(status.getAttribute('role')==='alert'){status.hidden=true;status.setAttribute('role','status');}}
  $('load-error-retry').onclick=()=>{const retry=retryLoad;hideLoadError();retry?.();};
  for(const select of languageSelectors){
    select.value=I.language;
    select.onchange=async()=>{
      if(detailsEditor&&!detailsSwitching){const wanted=select.value;languageSelectors.forEach(other=>other.value=I.language);detailsEditor.requestLanguage(wanted);return;}  // unsaved text asks first (STORY-045)
      if(editor?.isDirty()){select.value=I.language;message(t('Najpierw zapisz lub anuluj edycję, aby zmienić język.'));return;}
      const wanted=select.value,token=++languageToken;
      languageSelectors.forEach(other=>other.value=wanted);
      if(snapshot&&G.cardsLanguage!==wanted){  // the cards of the new language first; a later choice replaces this one
        let cards;
        try{cards=await source.people(wanted);}
        catch(error){
          if(token!==languageToken||error.stale)return;
          languageSelectors.forEach(other=>other.value=I.language);
          if(familyMode){familyFailure(error);return;}
          showLoadError(error,()=>{select.value=wanted;select.onchange();});return;
        }
        if(token!==languageToken)return;
        GenealogyFamilyModel.applyPeople(G,cards);hideLoadError();
      }
      I.setLanguage(wanted);
      drawTree();editor?.refresh();
      refreshPanel();tab?.paint();paintViewSwitch();
      closeSearch();I.dom();GenealogySelfLink.refresh();
      signInPanel?.relabel();  // the open sign-in panel is relabelled in place (STORY-042)
      detailsEditor?.languageChanged();  // the editor of Details reads the state of the new language (STORY-045)
    };
  }
  const search=$('person-search'),results=$('search-results');
  function closeSearch(){responsive.closeSearch();results.hidden=true;search.setAttribute('aria-expanded','false');}
  /* The people whose names, places or birth year contain the query (diacritics and ł ignored): «Znajdź osobę» and the
     choice of one's own card (STORY-031). */
  function findPeople(text){const query=normal(String(text).trim());return query?[...people.values()].filter(p=>normal(I.searchText(p,G)).includes(query)):[];}
  search.addEventListener('input',()=>{const query=normal(search.value.trim());if(!query){closeSearch();return;}const matches=findPeople(query);results.innerHTML=matches.length?matches.map(p=>`<button type="button" data-result="${esc(p.id)}">${esc(shortName(p))}<small>${esc(life(p))}${display(p).maidenName?' · '+esc(t('z domu {value}',{value:display(p).maidenName})):''}</small></button>`).join(''):'<p class="no-results">Nie znaleziono osoby.</p>';results.hidden=false;search.setAttribute('aria-expanded','true');I.dom(results);results.querySelectorAll('button').forEach(button=>button.onclick=()=>{const id=button.dataset.result;closeSearch();search.value='';focusPerson(id,1);highlightPerson(id);personButtons.get(id)?.focus({preventScroll:true});});});
  search.addEventListener('keydown',e=>{if(e.key==='Escape')closeSearch();if(e.key==='ArrowDown'){e.preventDefault();results.querySelector('button')?.focus();}if(e.key==='Enter')results.querySelector('button')?.click();});
  document.addEventListener('click',e=>{if(!responsive.mobile&&!e.target.closest('.search-box'))closeSearch();});
  let previousViewport={centerX:viewArea().centerX,height:viewport.clientHeight};
  function resizeView(){if(!viewport.clientWidth)return;if(guest()){guestView.resize();return;}/* the tree is hidden by the tab (STORY-036): the next real size is compared with the last one seen */const next={centerX:viewArea().centerX,height:viewport.clientHeight};const dx=next.centerX-previousViewport.centerX,dy=(next.height-previousViewport.height)*.72;state.x+=dx;state.y+=dy;if(sheetReturn){sheetReturn.x+=dx;sheetReturn.y+=dy;}previousViewport=next;transform();}
  window.addEventListener('resize',resizeView);
  if(window.ResizeObserver)new ResizeObserver(resizeView).observe(viewport);
  /* Portraits of the guest snapshot: visible cards first, then the rest, six requests at a time. */
  const portraits=(()=>{
    const jobs=new Map(),waiting=[];let active=0;
    const settle=(id,status,url)=>{portraitState.set(id,{status,url});paintPortrait(id);if(status==='ready')GenealogyMiniCard.paintPortrait(id,url);};
    async function run({id,done}){
      const from=source,epoch=from.epoch;  // the source of this request: another one may have replaced it meanwhile
      try{const url=await from.thumb(id);if(from===source&&epoch===from.epoch)settle(id,'ready',url);}
      catch(error){if(!error.stale&&from===source&&epoch===from.epoch)settle(id,'failed');}  // a late answer of a replaced source changes nothing
      finally{done();}
    }
    function pump(){while(active<6&&waiting.length){active++;run(waiting.shift()).finally(()=>{active--;pump();});}}
    function request(id){
      if(!snapshot||!people.get(id)?.hasPortrait)return Promise.resolve();
      if(!jobs.has(id)){let done;const promise=new Promise(resolve=>done=resolve);jobs.set(id,promise);waiting.push({id,done});pump();}
      return jobs.get(id);
    }
    function visible(){
      const area=viewArea(),scale=state.scale,left=(area.left-state.x)/scale,right=(viewport.clientWidth-state.x)/scale,top=-state.y/scale,bottom=(viewport.clientHeight-state.y)/scale;
      return new Set([...people.keys()].filter(id=>{const n=G.nodes[id];return n.x<right&&n.x+n.w>left&&n.y<bottom&&n.y+n.h>top;}));
    }
    function start(){
      if(!snapshot)return;
      const shownNow=visible(),ids=[...people.keys()];
      for(const id of [...ids.filter(id=>shownNow.has(id)),...ids.filter(id=>!shownNow.has(id))])request(id);
    }
    // Every portrait of the tree, for the PDF: {id: url} of those that loaded (a failed one stays initials).
    async function ensureAll(){
      if(!snapshot)return Object.fromEntries(Object.entries(G.thumbnails));
      await Promise.all([...people.keys()].map(request));
      return Object.fromEntries([...portraitState].filter(([,item])=>item.status==='ready').map(([id,item])=>[id,item.url]));
    }
    const pending=()=>snapshot?[...people.values()].some(p=>p.hasPortrait&&!portraitState.has(p.id)):false;
    function retryFailed(){for(const [id,item] of portraitState)if(item.status==='failed'){portraitState.delete(id);jobs.delete(id);}}
    const reset=()=>{jobs.clear();waiting.length=0;};  // the source was replaced: nothing of the old one is waited for
    return {request,start,ensureAll,pending,retryFailed,reset};
  })();
  // A finished portrait replaces the skeleton of its card (and of the open Details) without touching the layout.
  function paintPortrait(id){
    if(guest()){guestView.paintPortrait(id);return;}
    const button=personButtons.get(id),slot=button?.querySelector('.node-photo');
    if(slot){
      const p=display(people.get(id)),holder=document.createElement('template');
      holder.innerHTML=photoSlot(id,[p.firstName?.[0],p.lastName?.[0]].filter(Boolean).join('')||(textReady()?'?':''));
      slot.replaceWith(holder.content.firstElementChild);I.dom(button);
    }
    const block=shown?.id===id&&personDialog.open&&$('person-details').querySelector('.details-hero>.portrait-button,.details-hero>.hero-skeleton,.details-hero>.detail-initials');
    if(block){  // only the portrait block: the rest of the panel (focus, sources popover, scroll) stays
      const p=display(people.get(id)),{portrait,html}=heroPortrait(id,p),holder=document.createElement('template');
      holder.innerHTML=html;block.replaceWith(holder.content.firstElementChild);bindEnlarge(id,p,portrait);I.dom($('person-details').querySelector('.details-hero'));
    }
  }
  requestAnimationFrame(()=>{if(guest())guestView.fit();else goRoot();portraits.start();});
  if(snapshot&&!early){  // the cards were not there when the tree was drawn: names and dates replace the skeletons
    const first=languageToken;
    const showCards=async()=>{
      const lang=I.language;
      let cards;
      try{cards=await source.people(lang);}
      catch(error){if(!error.stale){if(familyMode)familyFailure(error);else showLoadError(error,showCards);}return;}
      // A language chosen meanwhile has its own request; cards of another language or an older answer are dropped.
      if(first!==languageToken||G.cardsLanguage!==null||cards.language!==I.language)return;
      GenealogyFamilyModel.applyPeople(G,cards);hideLoadError();drawTree();
      refreshPanel();
    };
    showCards();
  }

  /* ---- The family mode (STORY-027) ----
     The guest sees the snapshot; "Zaloguj się" opens the Google popup, the server decides (API) whether the account may
     read the family tree. A member gets the same page on the data of the API and the portraits of Cloud Storage; an
     account without the right is signed out at once. When the API does not answer a signed-in user, the page shows
     only the message (retry, sign out), never the snapshot in its place (decision Q4). Signing out, a revoked right
     or another account bring back the guest snapshot with nothing of the family left in the page. */
  const session=window.GENEALOGY_SESSION||(snapshot&&snapshot.meta.family?.signIn&&location.protocol!=='file:'?GenealogyFamilySession.create():null);
  let familyMode=!!snapshot?.family,transition=false,subscribed=false,blanked=false;
  /* The draft of a new story (STORY-033) lives in localStorage under the UID of the account of the family mode and nowhere
     else: bound when the family mode starts, deleted at sign-out, another account and a right that is gone, and for a guest. */
  const drafts=GenealogyStoryWrite.drafts({flagged:()=>!!session?.flagged?.()});
  if(session&&!snapshot?.family)drafts.purge();
  /* Who the signed-in account is in the tree (STORY-030): GET /me of the API, familyTree/me@1 without UID or email —
     {personId|null, linkSource, isAdmin, canEditTree, stories, known}. Only here, in the memory of this page: not in G,
     the DOM or any storage of the browser; dropped with the page of the family (clearPage). Entry points of the screens
     of STORY-031/032/033/037/038 (not used by this story yet):
       account()       the answer, or null until it arrives / when it could not be had (no writing actions then);
       accountReady()  a promise of the answer: after a failure (429, 5xx, network, corrupt) it asks /me again — the
                       source keeps no failed request — so a screen that needs the account retries when it opens; one
                       request per failure, and none for ME_PAUSE ms after it (the last error is given back meanwhile).
     The rights themselves are checked by the server anyway. */
  let familyAccount=null,testTimeout;  // testTimeout: the time limit of a request that the browser tests shorten (undefined: the default)
  const account=()=>familyAccount;
  const accountReady=()=>familyAccount?Promise.resolve(familyAccount):familyMode&&source?loadAccount(source):Promise.resolve(null);
  /* The mini card of a person of the page (web/mini-card.js): null for an unknown or removed person. */
  function miniCardView(personId){
    const raw=typeof personId==='string'&&people.get(personId);if(!raw)return null;
    const p=display(raw),portrait=portraitOf(personId),theme=colors.people[personId];
    if(raw.hasPortrait&&!portrait?.url)portraits.request(personId);  // the portrait comes later: GenealogyMiniCard.paintPortrait
    return {personId,name:fullName(raw),years:life(p),initials:[p.firstName?.[0],p.lastName?.[0]].filter(Boolean).join('')||'?',
      band:theme?`linear-gradient(90deg,${theme.bands[0]} 0 50%,${theme.bands[1]} 50% 100%)`:null,portraitUrl:portrait?.status==='ready'?portrait.url:null};
  }
  /* All /me requests go through askMe: callers at the same moment share one request (the early one of loadFamily and
     loadAccount of enterFamily), and after a failure there is no new request for ME_PAUSE ms. */
  const ME_PAUSE=5000,meAsks=new WeakMap();
  function askMe(current){
    let state=meAsks.get(current);if(!state)meAsks.set(current,state={pending:null,error:null,failedAt:0});
    if(state.pending)return state.pending;
    if(state.error&&Date.now()-state.failedAt<ME_PAUSE)return Promise.reject(state.error);
    const asked=state.pending=current.me();
    asked.then(()=>{state.error=null;},error=>{state.error=error;state.failedAt=Date.now();}).then(()=>{if(state.pending===asked)state.pending=null;});
    return asked;
  }
  /* An answer is taken only for the source (session) that asked: a late answer after a sign-out or of another account
     changes nothing (the closed source rejects it as stale, the check of `source` covers the rest). */
  function loadAccount(current){
    return askMe(current).then(value=>{if(current===source&&familyMode&&value){familyAccount=Object.freeze({...value});paintWriteSlots();accountArrived();initView();}return current===source?familyAccount:null;},error=>{
      if(error?.stale||current!==source||!familyMode)return null;
      if(error.type==='auth'||error.type==='forbidden'){familyFailure(error);return null;}  // the right is gone: as for the other answers
      familyAccount=null;return null;  // not known (network, server): no writing actions until accountReady() asks again
    });
  }
  /* The places of writing (STORY-031; the screens of STORY-032/033/037/038 add theirs): an account of the family mode
     that the server says is not linked, with the stories on, sees the notice and the button «To ja — wybierz kartę»
     (web/self-link.js); anybody else sees nothing there. Not known yet (no answer of /me): nothing, and the account is
     asked again (accountReady keeps a pause after a failure). */
  const canLinkSelf=()=>!!(familyMode&&familyAccount?.known&&familyAccount.stories&&familyAccount.personId===null);
  const canAddStory=()=>!!(familyMode&&familyAccount?.known&&familyAccount.stories&&familyAccount.personId);
  /* The story a slot of the full story belongs to: the one the panel shows. */
  const shownStory=()=>storyPanel?.level==='story'?(storyState?.personId===storyPanel.personId&&storyState.list?.find(item=>item.id===storyPanel.storyId))||(storyPanel.story?.id===storyPanel.storyId?storyPanel.story:null)||null:null;
  /* What a place of writing holds: the notice of the self-link (an unlinked account; one per screen, so not in the
     empty state under the heading that has it already), the button «+ Dodaj historię» of a linked account (it opens the
     editor, STORY-033), «Edytuj» / «Usuń» under the title of a story the server says the account may change (the author
     and an admin — an admin needs no link), or nothing. Not known yet (no answer of /me): nothing, and the account is
     asked again (accountReady keeps a pause after a failure). */
  function writeFor(kind){
    if(kind==='story-manage')return storiesOn()&&shownStory()?.canEdit?'manage':null;
    if(kind==='add-story-empty'||kind==='tab-add')return canAddStory()?'add':null;
    if(kind==='tab-note')return canLinkSelf()?'notice':null;
    if(kind==='comment-form')return canAddStory()?'comment':null;  // the form of a linked account (STORY-037); a guest has no comments at all
    if(kind==='story-actions')return canAddStory()?'like':canLinkSelf()?'notice':null;  // the heart of a linked account (STORY-038), the one notice of the self-link of an unlinked one (it covers the comments too)
    if(canLinkSelf())return 'notice';
    return kind==='add-story'&&canAddStory()?'add':null;
  }
  function addStoryButton(){
    const button=document.createElement('button');button.type='button';button.className='story-add';button.textContent=t('+ Dodaj historię');
    button.addEventListener('click',()=>openEditor({mode:'new',opener:{kind:'add',slot:button.closest('[data-write-slot]')?.dataset.writeSlot,tab:!!button.closest('#stories-tab')}}));
    return button;
  }
  function paintWriteSlots(){
    const slots=document.querySelectorAll('[data-write-slot]');
    for(const slot of slots){
      const want=writeFor(slot.dataset.writeSlot);
      if(want==='notice'&&!slot.querySelector('.self-link-notice'))slot.replaceChildren(GenealogySelfLink.notice());
      else if(want==='add'&&!slot.querySelector('.story-add'))slot.replaceChildren(addStoryButton());
      else if(want==='comment'&&!slot.querySelector('.comment-form'))slot.replaceChildren(GenealogyStoryComments.form());
      else if(want==='like'&&!slot.querySelector('.story-like'))slot.replaceChildren(GenealogyStoryLikes.button());
      else if(want==='manage'&&!slot.querySelector('.story-manage'))slot.replaceChildren(GenealogyStories.manage(shownStory(),managePage()));
      else if(!want)slot.replaceChildren();
      slot.hidden=!want;
    }
    paintEditEntry();
    if(slots.length&&familyMode&&!familyAccount&&source)accountReady();
  }
  /* The self-link: the server links the account of the token (POST /me/link); its answer is the account from now on,
     the notice gives way to the writing actions at once. A refusal that ends the right ends the family mode as any
     other answer; an account that turns out to be linked already is asked again. */
  function linkSelf(personId){
    const current=source;
    if(!familyMode||!current)return Promise.reject(new GenealogyDataSource.SourceError('auth','Not in the family mode'));
    return current.linkSelf(personId).then(value=>{
      if(current!==source||!familyMode)throw new GenealogyDataSource.SourceError('network','Stale answer',{stale:true});
      familyAccount=Object.freeze({...value});paintWriteSlots();
      const person=people.get(value.personId);
      if(person)$('announcer').textContent=t('Konto powiązane z kartą: {value}',{value:fullName(person)});
      return familyAccount;
    },error=>{
      if(!error?.stale&&current===source&&familyMode){
        if(error.type==='auth'||error.type==='forbidden')familyFailure(error);
        else if((error.type==='conflict'&&error.code==='already_linked')||error.type==='notfound'){familyAccount=null;paintWriteSlots();}  // asks /me again (linked meanwhile; the person or the self-link is gone)
      }
      throw error;
    });
  }
  const LINE_NAMES={mother:'Linia matki',father:'Linia ojca',root:'Osoba główna'};
  function selfLinkPage(){
    return {
      // the line in words too (not only the colour of the band): people of one name are told apart by a screen reader as well
      find:query=>findPeople(query).map(p=>({view:miniCardView(p.id),detail:[display(p).maidenName?t('z domu {value}',{value:display(p).maidenName}):'',LINE_NAMES[G.branches?.[p.id]]?t(LINE_NAMES[G.branches[p.id]]):''].filter(Boolean).join(' · ')})).filter(item=>item.view),
      view:miniCardView,link:linkSelf,
      focusAfter:()=>{const heading=$('person-name')||$('story-title');if(heading&&personDialog.open){heading.tabIndex=-1;heading.focus();}}
    };
  }
  /* ---- The stories in Details (STORY-032) ----
     The section «Historie» exists for an account of the family mode whose /me says the stories are on; with the stories
     off, an older API without /me or an account not known yet, there is no section and no request (owner decision
     08.12.2026). Every opening of a person asks the server again; a story, the list of all and the way back stay in the
     same panel (no new dialog), the tree under it does not move. */
  const storiesOn=()=>!!(familyMode&&familyAccount?.known&&familyAccount.stories);
  const storiesShown=id=>storiesOn()&&storyState?.personId===id&&['loading','ready','error'].includes(storyState.status);
  function startStories(id){
    const token=++storiesToken;
    if(!familyMode){storyState=null;return;}
    if(!familyAccount){storyState={personId:id,token,status:'pending'};if(source)accountReady();return;}  // asked again after a failure; accountArrived follows
    if(!storiesOn()){storyState={personId:id,token,status:'off'};return;}
    storyState={personId:id,token,status:'loading',list:[]};
    const current=source;
    current.stories(id).then(list=>{
      if(token!==storiesToken||current!==source||!familyMode)return;
      storyState={personId:id,token,status:'ready',list};paintStories();
    },error=>{
      if(error?.stale||token!==storiesToken||current!==source||!familyMode)return;
      if(error.type==='auth'||error.type==='forbidden'){familyFailure(error);return;}  // the right is gone: as for the other answers
      storyState=error.type==='notfound'?{personId:id,token,status:'off'}:{personId:id,token,status:'error',error,list:[]};  // 404: the stories were turned off
      paintStories();
    });
  }
  /* /me answered after the person was opened: the stories of that person, if they are on. */
  function accountArrived(){
    if(storyState?.status!=='pending'||!personDialog.open||shown?.id!==storyState.personId)return;
    startStories(shown.id);
    if(storyPanel?.level==='details'&&storiesShown(shown.id))fillDetails(shown.id,shown.detail);
  }
  const storiesFailure=error=>error?.type==='network'||error?.type==='rate'?failureText(error):t('Nie udało się wczytać historii. Spróbuj ponownie.');
  /* The photos of a story (STORY-034): an object URL of the session of the source (released with it, so nothing is left after a
     sign-out), read under the token. The viewer is the one of the portraits: the thumbnail at once, the original after it. */
  const storyPhotoUrl=(story,photo,kind)=>{
    const current=source;
    if(!familyMode||!current)return Promise.reject(new GenealogyDataSource.SourceError('auth','Not in the family mode'));
    return current.storyPhotoUrl(story.id,photo,kind);
  };
  function openStoryPhoto(story,index){
    const photo=story.photos[index],current=source;
    if(!photo||!familyMode||!current)return;
    const full=$('full-photo'),token=++enlargeToken;
    full.alt=t('Zdjęcie {index} z {total}: {value}',{index:index+1,total:story.photos.length,value:story.title});full.removeAttribute('src');
    current.storyPhotoUrl(story.id,photo,'thumb').then(url=>{if(token===enlargeToken&&familyMode)full.src=url;},()=>{});
    photoDialog.showModal();
    current.storyPhotoUrl(story.id,photo,'original').then(url=>{const big=new Image();big.onload=()=>{if(token===enlargeToken&&familyMode)full.src=url;};big.src=url;}).catch(error=>{if(!error.stale)message(failureText(error));});
  }
  function storiesPage(){
    return {
      nameOf:id=>people.has(id)?fullName(people.get(id)):null,
      miniCard:id=>GenealogyMiniCard.forPerson(id),
      language:()=>I.language,escapeHandled:markEscape,comments:commentsApi,storyGone:commentsStoryGone,commentCount:patchCommentCount,likes:likesApi,likeState:patchLikeState,myPersonId:()=>familyAccount?.personId||null,
      open:goToPerson,openStory,openAll,failureText:storiesFailure,photoUrl:storyPhotoUrl,openPhoto:openStoryPhoto,notice:()=>storyPanel?.level==='story'?storyPanel.notice||null:null,
      retry:()=>{if(!storyPanel)return;startStories(storyPanel.personId);paintStories();const section=$('person-details').querySelector('[data-stories-section]');if(section){section.tabIndex=-1;section.focus({preventScroll:true});}}
    };
  }
  function storiesSection(){
    const s=storyState;
    return GenealogyStories.section({status:s.status,list:s.list||[],error:s.error,name:fullName(people.get(s.personId))},storiesPage());
  }
  /* The answer arrived (or failed): only the section of the open Details changes; focus and scroll stay. */
  function paintStories(){
    if(!storyPanel||storyPanel.level!=='details'||!personDialog.open||shown?.id!==storyState?.personId)return;
    const place=$('person-details').querySelector('[data-stories-section]');
    if(!place)return;
    if(!storiesShown(shown.id)){
      const hadFocus=place.contains(document.activeElement);
      place.remove();
      if(hadFocus)focusHeading('person-name');  // the stories were turned off: the focus does not fall to the page
      return;
    }
    place.replaceWith(storiesSection());paintWriteSlots();
  }
  /* The heading of the panel: «KARTA OSOBY» in Details; in the list and the story the button back «‹ [imię]»
     (<button id="story-back">, only while one of them is shown). */
  function paintHeading(){
    const heading=personDialog.querySelector('.person-heading'),label=heading.querySelector(':scope>span');
    let back=$('story-back');
    personDialog.classList.toggle('story-editing',storyPanel?.level==='edit');personDialog.classList.toggle('from-tab',storyPanel?.personId===null);  // on a phone the editor has its own bar: «Anuluj», «Zapisz»
    if(!storyPanel||storyPanel.level==='details'){
      back?.remove();
      if(label.dataset.level!=='details'){label.dataset.level='details';label.textContent='KARTA OSOBY';I.dom(label);}
      personDialog.setAttribute('aria-labelledby','person-name');
      return;
    }
    if(!back){back=document.createElement('button');back.type='button';back.id='story-back';back.className='story-back';back.setAttribute('data-i18n-ignore','');back.onclick=goBack;heading.prepend(back);}
    const fromTab=storyPanel.personId===null;
    const name=fromTab?t('Rodzinne historie'):fullName(people.get(storyPanel.personId)),editing=storyPanel.level==='edit',from=editing?storyPanel.editFrom:storyPanel.level==='story'?storyPanel.storyFrom:null;
    const toStory=editing&&from==='story';
    const text=document.createElement('span');text.className='story-back-name';text.textContent=name;
    back.replaceChildren(Object.assign(document.createElement('span'),{textContent:'‹',className:'story-back-arrow'}),text);
    back.setAttribute('aria-label',toStory?t('Wróć do historii: {value}',{value:storyPanel.story?.title||shownStory()?.title||name}):t(fromTab?'Wróć do: {value}':'Wróć do karty: {value}',{value:name}));
    label.dataset.level=storyPanel.level;label.textContent=editing?(storyPanel.editor?.mode==='edit'?'EDYCJA HISTORII':'NOWA HISTORIA'):'HISTORIA';I.dom(label);
    personDialog.setAttribute('aria-labelledby',editing&&storyPanel.editor?storyPanel.editor.headingId:'story-title');
  }
  function paintStoryLevel(){
    const content=$('person-details'),list=storyState?.personId===storyPanel.personId?storyState.list||[]:[];
    clearSources();
    if(storyPanel.level==='edit'&&storyPanel.editor){
      content.replaceChildren(storyPanel.editor.element);storyPanel.editor.paint();
    }else if(storyPanel.level==='story'){
      const story=list.find(item=>item.id===storyPanel.storyId)||(storyPanel.story?.id===storyPanel.storyId?storyPanel.story:null);
      if(!story){if(storyPanel.personId===null){personDialog.close();return;}storyPanel.level='details';fillDetails(shown.id,shown.detail);return;}
      content.replaceChildren(GenealogyStories.full(story,storiesPage()));
    }
    paintHeading();paintWriteSlots();
  }
  const focusHeading=id=>{const heading=$(id);if(heading){heading.tabIndex=-1;heading.focus({preventScroll:true});}};
  function openStory(storyId){
    if(!storyPanel)return;
    storyPanel.scroll[storyPanel.level]=personDialog.scrollTop;storyPanel.storyFrom=storyPanel.level;storyPanel.level='story';storyPanel.storyId=storyId;storyPanel.story=null;storyPanel.notice=null;
    if(responsive.mobile){personDialog.classList.add('sheet-expanded');$('toggle-person-size').setAttribute('aria-expanded','true');$('toggle-person-size').textContent=t('Zwiń');}  // the tree under the sheet stays where it is
    GenealogyStoryComments.reset();GenealogyStoryLikes.reset();  // a new opening reads the comments and the likes again
    paintStoryLevel();personDialog.scrollTop=0;focusHeading('story-title');
  }
  /* «Wszystkie historie (N) →»: the tab «Rodzinne historie» with the filter of this person (STORY-036). */
  function openAll(){
    if(!storyPanel||storyPanel.personId===null)return;
    const id=storyPanel.personId;
    personDialog.close();
    setView('stories',{filter:[id],push:true});
  }
  /* One level back: a story goes back to Details (or, opened from the tab, closes the panel); the scroll of the level and the
     focus on the row of the story come back. */
  function goBack(){
    if(!storyPanel||storyPanel.level==='details')return;
    if(storyPanel.level==='edit'){storyPanel.editor?.requestClose();return;}  // «Anuluj»: the editor asks «Odrzucić zmiany?» when it has to
    if(storyPanel.personId===null){personDialog.close();return;}
    storyPanel.notice=null;
    const storyId=storyPanel.level==='story'?storyPanel.storyId:null;
    GenealogyStoryComments.reset();GenealogyStoryLikes.reset();
    storyPanel.level='details';fillDetails(shown.id,shown.detail);personDialog.scrollTop=storyPanel.scroll.details||0;
    const target=storyId?$('person-details').querySelector(`.story-row[data-story-id="${CSS.escape(storyId)}"]`):$('person-details').querySelector('.stories-all');
    (target||$('person-name'))?.focus({preventScroll:true});
  }
  // a browser may still send «cancel» after the handled Escape: it must not go back a second time (and close the panel)
  let escHandled=false;
  // Escape in a story or the list goes one level back (owner decision 08.12.2026); in Details it closes the panel.
  personDialog.addEventListener('keydown',event=>{
    if(event.key==='Escape'&&detailsEditor&&!event.defaultPrevented&&event.target.closest?.('dialog')===personDialog){event.preventDefault();markEscape();detailsEditor.escape();return;}  // STORY-045: a clean form closes, text typed asks, the box means «keep editing»
    if(event.key==='Escape')escHandled=false;  // a new Escape: only its own «cancel» may be swallowed
    if(event.key!=='Escape'||event.defaultPrevented||!storyPanel||storyPanel.level==='details'||event.target.closest?.('dialog')!==personDialog)return;
    event.preventDefault();escHandled=true;setTimeout(()=>{escHandled=false;},100);goBack();
  });
  personDialog.addEventListener('cancel',event=>{
    if(detailsEditor){event.preventDefault();return;}
    if(escHandled){event.preventDefault();return;}
    if(storyPanel&&storyPanel.level!=='details'){event.preventDefault();goBack();}
  });

  /* ---- Editing the Details of a person (STORY-045) ----
     «Edytuj» in the bar of the panel (#edit-details) exists only for an account of the family mode that the server says may edit the tree (GET /me
     canEditTree), with the switch of web/details-edit-flag.js on and on one of its hosts; for anybody else it is not in the DOM at all. The code of the
     editor (web/details-write.js, web/details-edit.js, web/details-edit.css) is requested when «Edytuj» is pressed, never before. The form is one
     sibling of #person-details (#details-edit-host) in the same panel; it opens with ONE history entry, so Back asks before text typed is lost. The right
     is checked by the server at every save: a 403 asks /me again, and the text typed stays in the form until the panel is closed. Nothing typed is kept
     in this page, the address or any storage of the browser. */
  const canEditDetails=()=>{
    const flag=window.GenealogyDetailsEditFlag;
    return !!(flag&&flag.enabled===true&&Array.isArray(flag.hosts)&&flag.hosts.includes(location.hostname)&&familyMode&&source&&familyAccount?.known&&familyAccount.canEditTree);
  };
  function paintEditEntry(){
    const existing=$('edit-details');
    const want=!detailsEditor&&personDialog.open&&canEditDetails()&&storyPanel?.level==='details'&&storyPanel.personId!==null&&shown?.id===storyPanel.personId&&people.has(shown.id);
    if(!want){existing?.remove();return;}
    let button=existing;
    if(!button){
      button=document.createElement('button');button.type='button';button.id='edit-details';button.setAttribute('data-i18n-ignore','');
      button.addEventListener('click',openDetailsEditor);$('close-person').before(button);
    }
    button.textContent=t('Edytuj');button.setAttribute('aria-label',t('Edytuj szczegóły: {value}',{value:fullName(people.get(shown.id))}));
  }
  function loadDetailsCode(){
    if(window.GenealogyDetailsEdit&&window.GenealogyDetailsEditWrite)return Promise.resolve();
    const load=src=>new Promise((resolve,reject)=>{const script=document.createElement('script');script.src=src;script.onload=resolve;script.onerror=()=>reject(new Error(src));document.head.append(script);});
    return detailsCode||=Promise.all([
      new Promise((resolve,reject)=>{const link=document.createElement('link');link.rel='stylesheet';link.href='web/details-edit.css';link.onload=resolve;link.onerror=()=>reject(new Error('css'));document.head.append(link);}),
      load('web/details-write.js').then(()=>load('web/details-edit.js'))
    ]).catch(error=>{detailsCode=null;throw error;});
  }
  const staleAnswer=()=>new GenealogyDataSource.SourceError('network','Stale answer',{stale:true});
  /* A refused read or write of the editor: a 403 asks the server whether the right of the account is still there (a 401 or 403 of /me ends the family mode as
     for every other answer); the answer of the operation itself never does, so the text typed stays. A 403 that is not the end of the right is a server error. */
  async function detailsFailure(current,error){
    if(error?.stale||current!==source||!familyMode)return error;
    if(error.type==='forbidden'){
      try{
        const value=await current.recheckAccount();
        if(current===source&&familyMode&&value?.known){
          familyAccount=Object.freeze({...value});paintWriteSlots();
          if(value.canEditTree)return new GenealogyDataSource.SourceError('server','The right is still there',{status:403,code:error.code});
        }
      }catch(check){
        if(!check?.stale&&current===source&&familyMode&&(check.type==='auth'||check.type==='forbidden'))familyFailure(check);
      }
    }
    return error;
  }
  const pushDetailsEntry=()=>{try{history.pushState({detailsEdit:true},'');  /* a flag only: the address bar and the history never carry a person id */detailsHistory=true;}catch{}};
  async function openDetailsEditor(){
    if(detailsEditor||!canEditDetails()||!storyPanel||storyPanel.level!=='details'||!shown||shown.id!==storyPanel.personId)return;
    const id=shown.id,current=source;
    try{await loadDetailsCode();}
    catch{message(t('Nie udało się wczytać edytora. Spróbuj ponownie.'));return;}
    if(detailsEditor||current!==source||!familyMode||!personDialog.open||shown?.id!==id||!canEditDetails())return;
    detailsRestore={expanded:personDialog.classList.contains('sheet-expanded'),label:$('toggle-person-size').textContent};
    detailsEditor=GenealogyDetailsEdit.open({page:detailsPage(current,id),personId:id,name:fullName(people.get(id)),language:I.language});
    $('person-details').after(detailsEditor.element);
    personDialog.classList.add('details-editing');
    if(responsive.mobile){personDialog.classList.add('sheet-expanded');$('toggle-person-size').setAttribute('aria-expanded','true');$('toggle-person-size').textContent=t('Zwiń');}  // full screen on a phone
    pushDetailsEntry();paintEditEntry();personDialog.scrollTop=0;
  }
  function closeDetailsEditor(){
    const editor=detailsEditor;
    if(!editor)return;
    detailsEditor=null;editor.dispose();editor.element.remove();
    personDialog.classList.remove('details-editing');
    if(detailsRestore){
      if(!detailsRestore.expanded){personDialog.classList.remove('sheet-expanded');$('toggle-person-size').setAttribute('aria-expanded','false');$('toggle-person-size').textContent=detailsRestore.label;}
      detailsRestore=null;
    }
    if(detailsHistory){detailsHistory=false;detailsPops++;try{history.back();}catch{detailsPops--;}setTimeout(()=>{detailsPops=Math.max(0,detailsPops-1);},1000);}  // the entry of the form goes; its popstate is not a Back of the person
    paintEditEntry();
  }
  window.addEventListener('popstate',()=>{
    if(detailsPops>0){detailsPops--;return;}
    if(detailsEditor&&detailsHistory){detailsHistory=false;detailsEditor.popped();}
  });
  async function switchLanguage(lang){
    const select=$('person-language-select');detailsSwitching=true;
    try{select.value=lang;await select.onchange();}finally{detailsSwitching=false;}
  }
  /* A sign-in again without a reload: the Google pop-up, as at the first sign-in (a result for the same account changes nothing else). With the
     e-mail and password panel on there is no pop-up: the family mode ends with the usual message and the panel is there (the text is lost, nothing was kept). */
  async function reauthenticate(){
    if(!session||!familyMode)throw new GenealogyDataSource.SourceError('auth','Not in the family mode');
    if(passwordSignIn){leaveFamily('auth');throw new GenealogyDataSource.SourceError('auth','Signed out');}
    if(!session.ready)await session.prepare();
    await session.signInNow();session.markSignedIn();
  }
  function detailsSaved(current,id,result,text,stay){
    if(current!==source||!familyMode)return;
    current.forgetDetails(id);  // the next reading of Details is the server's, not the kept answer
    if(!stay)closeDetailsEditor();
    if(storyPanel?.personId===id&&storyPanel.level==='details'){fillDetails(id,{loading:true});loadDetails(id);}
    if(text){message(text);if(personDialog.open)$('export-message').hidden=true;}  // the panel says it in its own status line; the page toast under the modal would only repeat it
    if(!stay){personDialog.scrollTop=0;$('person-status').scrollIntoView({block:'start'});$('edit-details')?.focus({preventScroll:true});}  // the answer is seen where the editor was
  }
  function detailsPage(current,id){
    const run=async work=>{
      if(current!==source||!familyMode)throw staleAnswer();
      try{return await work();}
      catch(error){throw await detailsFailure(current,error);}
    };
    return {
      language:()=>I.language,
      load:(personId,lang)=>run(()=>current.detailsEdit(personId,lang)),
      save:(personId,body)=>run(()=>current.saveDetails(personId,body)),
      saved:(result,{message:text,stay})=>detailsSaved(current,id,result,text,stay),
      close:(reason,after)=>{closeDetailsEditor();$('edit-details')?.focus({preventScroll:true});after?.();},
      switchLanguage,
      restoreEntry:()=>pushDetailsEntry(),
      signIn:reauthenticate,
      escapeHandled:markEscape
    };
  }

  /* ---- Writing a story (STORY-033) ----
     «+ Dodaj historię» opens the editor (web/story-editor.js) in the same panel as a fifth level; «Edytuj» of a story
     opens it with that story. The page sends the write, re-checks the right of the account after a 403 (decision of
     08.12.2026: the answer of the operation does not end the family mode by itself — only a 401, or a 401/403 of /me, which
     says the right is gone) and keeps the stories of the open person in step with what the server answered. */
  const markEscape=()=>{escHandled=true;setTimeout(()=>{escHandled=false;},100);};
  function relationHint(id,selected){
    const person=people.get(id);
    for(const other of selected){
      const relative=people.get(other);
      if(!person||!relative||other===id)continue;
      const value=fullName(relative);
      if(relative.Mommy===id)return t('Matka osoby {value}',{value});
      if(relative.Daddy===id)return t('Ojciec osoby {value}',{value});
      if(person.Mommy===other||person.Daddy===other)return t('Dziecko osoby {value}',{value});
      if(G.data.relationships.some(item=>item.personIds.includes(id)&&item.personIds.includes(other)))return t('Małżonek osoby {value}',{value});
      if((person.Mommy&&person.Mommy===relative.Mommy)||(person.Daddy&&person.Daddy===relative.Daddy)||(relative.siblings||[]).includes(id)||(person.siblings||[]).includes(other))return t('Rodzeństwo osoby {value}',{value});
    }
    return '';
  }
  /* The choice of a participant: the search of «Znajdź osobę» with years, the line of the branch and who the person is to
     somebody already in the story. */
  const findForStory=(query,selected)=>findPeople(query).map(p=>({view:miniCardView(p.id),
    detail:[display(p).maidenName?t('z domu {value}',{value:display(p).maidenName}):'',relationHint(p.id,selected),LINE_NAMES[G.branches?.[p.id]]?t(LINE_NAMES[G.branches[p.id]]):''].filter(Boolean).join(' · ')})).filter(item=>item.view);
  const byNewest=(a,b)=>a.createdAt<b.createdAt?1:a.createdAt>b.createdAt?-1:a.id<b.id?1:-1;
  /* The list of the person follows what the server answered: a story in it (changed or new), or not (the person is no
     longer a participant, or it is deleted). The place of a story never changes: the date of adding does not. */
  function upsertStory(story){
    if(storyPanel?.personId===null)tab?.upsert(story);  // a story of the panel opened from the tab: its list follows
    if(storyState?.status!=='ready')return;
    const list=storyState.list.filter(item=>item.id!==story.id);
    if(story.participants.some(item=>item.personId===storyState.personId))list.push(story);
    list.sort(byNewest);
    storyState={...storyState,list};
  }
  const dropStory=id=>{if(storyPanel?.personId===null)tab?.drop(id);if(storyState?.status==='ready')storyState={...storyState,list:storyState.list.filter(item=>item.id!==id)};};
  function focusOpener(opener){
    if(storyPanel?.personId===null)return;  // from the tab the panel closes and the focus goes back there (the 'close' of the dialog)
    const root=$('person-details');
    const target=opener?.kind==='edit'?root.querySelector('.story-edit'):opener?.kind==='add'?(root.querySelector(`[data-write-slot="${opener.slot}"] .story-add`)||root.querySelector('.story-add')):null;
    if(target&&!target.closest('[hidden]')){target.focus({preventScroll:true});return;}
    const heading=root.querySelector('#story-title,#person-name');
    if(heading){heading.tabIndex=-1;heading.focus({preventScroll:true});}
  }
  function openEditor({mode,story=null,opener=null}){
    // «+ Dodaj historię» of the tab (STORY-036): a panel without a person; the people of the filter are the first participants
    const fromTab=opener?.kind==='add'&&opener.tab===true;
    if(fromTab){
      if(!familyMode||!source||!canAddStory()||personDialog.open)return;
      storyPanel={personId:null,level:'tab',storyId:null,storyFrom:null,story:null,scroll:{},back:'add'};
    }
    if(!storyPanel||!familyMode||!source||storyPanel.level==='edit')return;
    if(mode==='new'?!canAddStory():!(storiesOn()&&story?.canEdit))return;
    const level=storyPanel.level;
    storyPanel.scroll[level]=personDialog.scrollTop;storyPanel.editFrom=level;storyPanel.opener=opener;
    if(mode==='edit')storyPanel.story=story;
    storyPanel.editor=GenealogyStoryEditor.open({page:editorPage(),mode,personId:storyPanel.personId,story,participants:fromTab?(tab?.filter()||[]):[]});
    storyPanel.level='edit';
    if(!personDialog.open){personDialog.classList.remove('sheet-expanded');$('toggle-person-size').setAttribute('aria-expanded','false');personDialog.showModal();}
    if(responsive.mobile){personDialog.classList.add('sheet-expanded');$('toggle-person-size').setAttribute('aria-expanded','true');$('toggle-person-size').textContent=t('Zwiń');}  // the tree under the sheet stays where it is
    paintStoryLevel();personDialog.scrollTop=0;storyPanel.editor.focusHeading();
  }
  /* «Anuluj», «Odrzuć zmiany» (or the story is gone): back to the level the editor was opened from, the focus on its button. */
  function closeEditor(reason){
    const panel=storyPanel;
    if(!panel||panel.level!=='edit')return;
    const opener=panel.opener,gone=reason==='gone'?panel.story:null;
    let level=panel.editFrom||'details';
    panel.editor=null;panel.opener=null;
    if(gone){dropStory(gone.id);panel.story=null;panel.storyId=null;level=panel.personId===null?'tab':'details';}
    if(level==='tab'){panel.level='tab';personDialog.close();return;}  // opened from the tab: the way back is the tab
    panel.level=level;
    if(level==='details'){fillDetails(shown.id,shown.detail);personDialog.scrollTop=panel.scroll.details||0;}
    else{paintStoryLevel();personDialog.scrollTop=panel.scroll[level]||0;}
    focusOpener(opener);
  }
  function storySaved(story,mode){
    const panel=storyPanel;
    if(!panel)return;
    panel.editor=null;panel.opener=null;
    upsertStory(story);
    panel.story=story;panel.storyId=story.id;panel.notice='saved';
    if(mode==='new')panel.storyFrom=panel.personId===null?'tab':'details';  // «‹» leads back to Details, where the new story now is (from the tab: to the tab)
    if(panel.personId===null)panel.back=story.id;
    panel.level='story';
    paintStoryLevel();personDialog.scrollTop=0;focusHeading('story-title');
    $('announcer').textContent=t('Zapisano. Historia jest widoczna dla całej rodziny.');
  }
  /* After a refused write: a 401 ends the session as for every other answer; a 403 first asks the server whether the right
     of the account is still there — only if /me says 401/403 too the family mode ends (and the draft with it), otherwise
     the 403 belongs to the operation (no link yet, somebody else's story) and the editor shows it. */
  async function afterWriteFailure(current,error){
    if(error?.stale||current!==source||!familyMode)return error;
    if(error.type==='auth'){familyFailure(error);return error;}
    if(error.type==='forbidden'){
      try{
        const value=await current.recheckAccount();
        if(current===source&&familyMode&&value?.known){familyAccount=Object.freeze({...value});paintWriteSlots();}
      }catch(check){
        if(!check?.stale&&current===source&&familyMode&&(check.type==='auth'||check.type==='forbidden'))familyFailure(check);
      }
    }
    return error;
  }
  async function submitStory(request,{mode,id}){
    const current=source;
    if(!familyMode||!current)throw new GenealogyDataSource.SourceError('auth','Not in the family mode');
    try{return mode==='new'?await current.createStory(request):await current.updateStory(id,request);}
    catch(error){throw await afterWriteFailure(current,error);}
  }
  async function latestStory(id){
    const current=source;
    if(!familyMode||!current)throw new GenealogyDataSource.SourceError('auth','Not in the family mode');
    try{return await current.story(id);}
    catch(error){throw await afterWriteFailure(current,error);}
  }
  /* The upload of a photo of the editor and the clean-up of a file that will not be used (STORY-034): through the source of the
     family mode, with the token; a refused upload goes through the same check of the right as a refused write. */
  async function uploadStoryPhoto(file,{fileId,type,onProgress,signal}){
    const current=source;
    if(!familyMode||!current)throw new GenealogyDataSource.SourceError('auth','Not in the family mode');
    try{await current.uploadStoryPhoto(fileId,file,type,{onProgress,signal});}
    catch(error){throw await afterWriteFailure(current,error);}
  }
  function discardStoryPhoto(fileId){const current=source;if(familyMode&&current)current.discardStoryPhoto(fileId).catch(()=>{});}
  function refreshStory(latest){upsertStory(latest);if(storyPanel)storyPanel.story=latest;}
  function editorPage(){
    return {nameOf:id=>people.has(id)?fullName(people.get(id)):null,view:miniCardView,find:findForStory,language:()=>I.language,drafts,
      photos:{upload:uploadStoryPhoto,discard:discardStoryPhoto,url:storyPhotoUrl},
      submit:submitStory,latest:latestStory,refreshStory,saved:storySaved,close:closeEditor,escapeHandled:markEscape};
  }
  /* The delete of «Usuń» (after its confirmation): the server removes the story completely; the person's list, the lists of
     the other participants and the full story all stop showing it. A story that is gone already counts as deleted. */
  async function removeStory(story){
    const current=source;
    if(!familyMode||!current)throw new GenealogyDataSource.SourceError('auth','Not in the family mode');
    try{await current.deleteStory(story.id,story.version);}
    catch(error){
      if(error?.stale||current!==source||!familyMode)throw error;
      if(error.type!=='notfound'){
        const failure=await afterWriteFailure(current,error);
        if(failure.type==='conflict')await showCurrent(current,story.id);
        throw failure;
      }
    }
    if(current===source&&familyMode)storyDeleted(story.id);
  }
  /* The story was changed meanwhile (409 on delete): the current version replaces what was shown, and says so. */
  async function showCurrent(current,id){
    try{
      const fresh=await current.story(id);
      if(current!==source||!familyMode||!storyPanel||storyPanel.level!=='story'||storyPanel.storyId!==id)return;
      refreshStory(fresh);storyPanel.notice='changed';paintStoryLevel();focusHeading('story-title');
    }catch(error){if(error?.type==='notfound'&&current===source&&familyMode)storyDeleted(id);}
  }
  function storyDeleted(id){
    const panel=storyPanel;
    if(!panel)return;
    dropStory(id);GenealogyStoryComments.reset();GenealogyStoryLikes.reset();
    panel.notice=null;panel.story=null;panel.storyId=null;
    if(panel.personId===null){panel.back='add';personDialog.close();message('Historia została usunięta.');return;}  // opened from the tab: the panel closes, the list has dropped the story
    panel.level='details';
    fillDetails(shown.id,shown.detail);personDialog.scrollTop=panel.scroll.details||0;
    focusHeading('person-name');
    message('Historia została usunięta.');
  }
  /* The comments of the open story (STORY-037): the list (a 401 or 403 of a read means the right is gone), the writes (the same check of
     the right as a story's write) and the number of comments in the lists the page keeps: the rows of Details and the cards of the
     tab show what the server last said, after the comment was added or deleted. Nothing of a comment is kept here. */
  const commentsApi={
    async list(id){
      const current=source;
      if(!familyMode||!current)throw new GenealogyDataSource.SourceError('auth','Not in the family mode');
      try{return await current.comments(id);}
      catch(error){
        if(!error?.stale&&current===source&&familyMode&&(error.type==='auth'||error.type==='forbidden'))familyFailure(error);
        throw error;
      }
    },
    async create(id,request){
      const current=source;
      if(!familyMode||!current)throw new GenealogyDataSource.SourceError('auth','Not in the family mode');
      try{return await current.createComment(id,request);}
      catch(error){throw await afterWriteFailure(current,error);}
    },
    async remove(id,commentId){
      const current=source;
      if(!familyMode||!current)throw new GenealogyDataSource.SourceError('auth','Not in the family mode');
      try{return await current.deleteComment(id,commentId);}
      catch(error){throw await afterWriteFailure(current,error);}
    }
  };
  function patchCommentCount(id,count){
    const patch=story=>story&&story.id===id&&story.commentCount!==count?Object.freeze({...story,commentCount:count}):story;
    if(storyState?.status==='ready')storyState={...storyState,list:storyState.list.map(patch)};
    if(storyPanel?.story)storyPanel.story=patch(storyPanel.story);
    const found=tab?.find(id);if(found&&found.commentCount!==count)tab.upsert(patch(found));
  }
  /* The likes of the open story (STORY-038): the list (a 401 or 403 of a read means the right is gone), the two writes (the same check of
     the right as a story's write) and the number and the heart in the lists the page keeps: the rows of Details and the cards of the tab
     show what the server last said. Nothing of a like is kept here. */
  const likesApi={
    async list(id){
      const current=source;
      if(!familyMode||!current)throw new GenealogyDataSource.SourceError('auth','Not in the family mode');
      try{return await current.likes(id);}
      catch(error){
        if(!error?.stale&&current===source&&familyMode&&(error.type==='auth'||error.type==='forbidden'))familyFailure(error);
        throw error;
      }
    },
    async put(id){
      const current=source;
      if(!familyMode||!current)throw new GenealogyDataSource.SourceError('auth','Not in the family mode');
      try{return await current.putLike(id);}
      catch(error){throw await afterWriteFailure(current,error);}
    },
    async remove(id){
      const current=source;
      if(!familyMode||!current)throw new GenealogyDataSource.SourceError('auth','Not in the family mode');
      try{return await current.deleteLike(id);}
      catch(error){throw await afterWriteFailure(current,error);}
    }
  };
  function patchLikeState(id,{likeCount,likedByMe}){
    const patch=story=>story&&story.id===id&&(story.likeCount!==likeCount||story.likedByMe!==likedByMe)?Object.freeze({...story,likeCount,likedByMe}):story;
    if(storyState?.status==='ready')storyState={...storyState,list:storyState.list.map(patch)};
    if(storyPanel?.story)storyPanel.story=patch(storyPanel.story);
    const found=tab?.find(id);if(found&&(found.likeCount!==likeCount||found.likedByMe!==likedByMe))tab.upsert(patch(found));
  }
  /* The server says the story of the comments is gone (404): the story itself is asked, and if it is gone the panel leaves it. */
  function commentsStoryGone(id){
    const current=source;
    if(current&&familyMode&&storyPanel?.level==='story'&&storyPanel.storyId===id)showCurrent(current,id);
  }
  const managePage=()=>({escapeHandled:markEscape,edit:story=>openEditor({mode:'edit',story,opener:{kind:'edit'}}),remove:removeStory});
  /* ---- The tab «Rodzinne historie» (STORY-036) ----
     A second view of the page next to the tree, only for an account of the family mode whose /me says the stories are on (a
     guest, a site without the family mode and an API with the stories off get no switch, no tab, no request and no change of
     the address). The view and its filter are in the memory of the page and in the address: `#stories` and
     `#stories?people=ID1,ID2` (the people of the tree, unique, at most 10; anything else is dropped from the address without
     an error). Every change the user makes pushes an address, Back/Forward read it again without pushing. The tree is hidden
     (display:none), never redrawn: its position, scale and selected person are as they were when it comes back. The tab
     reads the stories once per opening and is destroyed when it is left, at a sign-out and when the right is gone. */
  const sanitizeFilter=ids=>GenealogyStoriesTab.sanitize(ids,id=>people.has(id));
  const hashPath=()=>location.pathname+location.search;
  function writeHash(mode){
    if(!storiesOn())return;
    const hash=view==='stories'?GenealogyStoriesTab.formatHash(tab?.filter()||[]):'';
    if(hashPath()+hash===hashPath()+location.hash)return;
    try{history[mode==='push'?'pushState':'replaceState'](null,'',hashPath()+hash);}catch{}
  }
  function tabPage(){
    const base=storiesPage();
    const page={...base,
      openStory:openTabStory,showPerson:showPersonInTree,find:(query,selected)=>findForStory(query,selected),language:()=>I.language,
      load:()=>{const current=source;if(!familyMode||!current)return Promise.reject(new GenealogyDataSource.SourceError('auth','Not in the family mode',{stale:true}));return current.allStories();},
      fatal:error=>{
        if(error.type==='auth'||error.type==='forbidden'){familyFailure(error);return true;}
        if(error.type==='notfound'){  // the stories were turned off meanwhile
          if(familyAccount)familyAccount=Object.freeze({...familyAccount,stories:false});
          if(view==='stories')showTree();removeSwitch();if(GenealogyStoriesTab.parseHash(location.hash)){try{history.replaceState(null,'',hashPath());}catch{}}return true;
        }
        return false;
      },
      card:(story,matched)=>GenealogyStories.card(story,page,{matched}),slots:paintWriteSlots,
      filterChanged:()=>writeHash('push')};
    return page;
  }
  function ensureTab(){
    if(tab)return tab;
    tab=GenealogyStoriesTab.create({page:tabPage()});
    document.querySelector('main').append(tab.element);
    return tab;
  }
  function showStories(ids,{push=false,focus=true}={}){
    if(!storiesOn())return;
    if(personDialog.open)personDialog.close();
    const entering=view!=='stories';
    ensureTab();
    view='stories';document.body.classList.add('view-stories');
    paintViewSwitch();
    if(entering)tab.open(ids);else tab.setFilter(ids);
    if(push)writeHash('push');
    if(focus&&entering)tab.focusHeading();
  }
  function showTree({push=false}={}){
    if(view==='tree')return;
    if(personDialog.open)personDialog.close();
    view='tree';document.body.classList.remove('view-stories');
    tab?.destroy();tab=null;  // the stories are dropped with the tab
    paintViewSwitch();
    if(push)writeHash('push');
  }
  function setView(next,{filter=[],push=false,focus=true}={}){
    if(next==='stories')showStories(sanitizeFilter(filter),{push,focus});else showTree({push});
  }
  /* The address → the view (the first time the account is known, and on Back/Forward): unknown people are ignored and the
     address is cleaned. Nothing for a guest or while the stories are off: the address is left as it is. */
  function readHash(){
    if(!storiesOn()||!viewReady)return;
    const parsed=GenealogyStoriesTab.parseHash(location.hash);
    if(parsed&&detailsEditor&&!detailsEditor.disposed&&detailsEditor.dirty()){  // a view switch by the address with text typed asks like every other exit (STORY-045)
      const target=location.hash;
      try{history.replaceState(history.state,'',hashPath());}catch{}
      detailsEditor.requestLeave(()=>setTimeout(()=>{try{history.replaceState(null,'',hashPath()+target);}catch{}readHash();},350),'view');  // after the entry of the form has gone back
      return;
    }
    if(!parsed){if(view==='stories')showTree();return;}
    const ids=sanitizeFilter(parsed.people);
    const same=view==='stories'&&tab&&JSON.stringify(tab.filter())===JSON.stringify(ids);
    if(!same)showStories(ids,{focus:false});
    const clean=GenealogyStoriesTab.formatHash(ids);
    if(location.hash!==clean){try{history.replaceState(null,'',hashPath()+clean);}catch{}}
  }
  function initView(){
    if(viewReady||!storiesOn())return;
    viewReady=true;ensureSwitch();readHash();
  }
  window.addEventListener('popstate',readHash);
  window.addEventListener('hashchange',readHash);
  /* The switch «Drzewo | Rodzinne historie»: in the toolbar (desktop) and first in the menu (phone). */
  function switchNav(id){
    const nav=document.createElement('nav');nav.id=id;nav.className='view-switch';nav.setAttribute('data-i18n-ignore','');
    for(const name of ['tree','stories']){
      const item=document.createElement('button');item.type='button';item.dataset.view=name;
      item.addEventListener('click',()=>{
        if(view===name)return;
        const fromMenu=!!item.closest('#mobile-menu');
        if(fromMenu)responsive.closeMenu();
        setView(name,{push:true,focus:fromMenu});  // from the toolbar the focus stays on the switch
        if(fromMenu)setTimeout(()=>{if(view==='stories')tab?.focusHeading();else personButtons.get(state.selected)?.focus({preventScroll:true});},0);
      });
      nav.append(item);
    }
    return nav;
  }
  function ensureSwitch(){
    if(document.querySelector('#view-switch'))return;
    document.querySelector('.toolbar').prepend(switchNav('view-switch'));
    $('mobile-menu').querySelector('.mobile-menu-body').prepend(switchNav('menu-view-switch'));
    paintViewSwitch();
  }
  function removeSwitch(){
    document.querySelectorAll('.view-switch').forEach(nav=>nav.remove());
    document.body.classList.remove('view-stories');
    $('mobile-tab-title').hidden=true;$('mobile-tab-title').textContent='';
  }
  function paintViewSwitch(){
    for(const nav of document.querySelectorAll('.view-switch')){
      nav.setAttribute('aria-label',t('Sekcja'));
      for(const item of nav.children){
        item.textContent=t(item.dataset.view==='tree'?'Drzewo':'Rodzinne historie');
        if(item.dataset.view===view)item.setAttribute('aria-current','page');else item.removeAttribute('aria-current');
      }
    }
    const title=$('mobile-tab-title');
    if(!document.querySelector('#view-switch')){title.hidden=true;return;}
    title.textContent=view==='stories'?t('Rodzinne historie'):'';title.hidden=view!=='stories';
  }
  /* A person named in a card of the tab (or in a story opened from it): the tab gives way to the tree, which shows and selects them. */
  function showPersonInTree(id){
    if(!people.has(id))return;
    if(personDialog.open)personDialog.close();
    showTree({push:true});
    focusPerson(id,state.scale<.65?.9:state.scale);highlightPerson(id);personButtons.get(id)?.focus({preventScroll:true});
  }
  /* A story of a card: the full story in the panel of Details, without a person (only the levels «story» and «edit»). */
  function openTabStory(storyId){
    const story=tab?.find(storyId);
    if(!story||!familyMode||personDialog.open)return;
    storyPanel={personId:null,level:'story',storyId,storyFrom:'tab',story,scroll:{},notice:null,back:storyId};
    personDialog.classList.remove('sheet-expanded');$('toggle-person-size').setAttribute('aria-expanded','false');$('toggle-person-size').textContent=t('Rozwiń');
    if(responsive.mobile){personDialog.classList.add('sheet-expanded');$('toggle-person-size').setAttribute('aria-expanded','true');$('toggle-person-size').textContent=t('Zwiń');}
    paintStoryLevel();personDialog.showModal();personDialog.scrollTop=0;focusHeading('story-title');
  }
  /* The language changed: the open panel is drawn again (a story from the tab keeps its level). */
  function refreshPanel(){
    if(!personDialog.open)return;
    if(storyPanel?.personId===null){paintStoryLevel();return;}
    if(state.selected)openPerson(state.selected,{preserveView:true});
  }

  // Observation for the browser tests only: tests/family_mock.py defines the test hooks object before the page starts;
  // nothing of the site defines it (tests/test_hosted_build.py), so the published page exposes nothing.
  const hooks=window.GENEALOGY_TEST_HOOKS;  // a plain object only: an element with that id (DOM clobbering) is not it
  if(hooks&&typeof hooks==='object'&&!(hooks instanceof Node)&&Object.getPrototypeOf(hooks)===Object.prototype)Object.assign(hooks,{account,accountReady,openPerson:goToPerson,mePause:ME_PAUSE,requestTimeout:milliseconds=>{testTimeout=milliseconds;source?.transport?.limitTo?.(milliseconds);},signInReady:()=>!!session?.ready});
  const signInButton=$('family-sign-in'),guestSignIn=$('guest-sign-in');
  /* STORY-042: with the switch on, the sign-in buttons open the one sign-in panel (Google first, then e-mail and password); with it off they start the
     Google pop-up at once, as before, and no panel exists (web/sign-in-flag.js). */
  const passwordSignIn=window.GenealogySignInFlag?.emailPassword===true&&!!window.GenealogySignInPanel;
  let signInPanel=null;
  function paintAccount(){
    $('family-account').hidden=!session;
    $('family-user').hidden=!familyMode;signInButton.hidden=familyMode;signInButton.disabled=transition;
    signInButton.textContent=transition?'Logowanie…':'Zaloguj się';
    // the guest view has its own button, the same sign-in (STORY-039): no session (no web configuration), no button
    guestSignIn.hidden=!session||familyMode;guestSignIn.disabled=transition;guestSignIn.textContent=transition?'Logowanie…':'Jestem z rodziny';
    if(guest())guestView.enter();else guestView.leave();
    I.dom($('guest-ui'));
    for(const id of ['family-badge','family-badge-mobile'])$(id).hidden=!familyMode;
    signInPanel?.setBusy(transition);signInPanel?.relabel();
    $('family-email').textContent=familyMode?(session.user?.email||session.user?.name||''):'';
    $('family-sign-out').setAttribute('aria-label',familyMode&&session.user?.email?`Wyloguj się: ${session.user.email}`:'Wyloguj się');
    document.body.classList.toggle('family-mode',familyMode);
    I.dom($('family-account'));I.dom(document.querySelector('.mobile-title'));
  }
  /* Forget what is shown: dialogs, Details, the search, the portraits (their object URLs go with the source). */
  function clearPage(){
    detailsToken++;enlargeToken++;languageToken++;
    closeDetailsEditor();  // the form and its text go with the page of the family (STORY-045)
    personDialog.close();photoDialog.close();$('full-photo').removeAttribute('src');$('full-photo').alt='';
    $('person-details').replaceChildren();shown=null;clearSources();
    if(storyPanel?.editor){storyPanel.editor.flush();storyPanel.editor.dispose();}  // the draft of a new story stays on the device unless the account is leaving (drafts.unbind)
    GenealogyStoryComments.reset();GenealogyStoryLikes.reset();
    storyPanel=null;storyState=null;storiesToken++;paintHeading();  // the stories, the list and the story of the old session are gone
    const leftTab=view==='stories';  // the tab, its stories, the switch and its address go with the family page (STORY-036)
    tab?.destroy();tab=null;view='tree';viewReady=false;removeSwitch();
    if(leftTab&&GenealogyStoriesTab.parseHash(location.hash)){try{history.replaceState(null,'',hashPath());}catch{}}
    search.value='';closeSearch();results.replaceChildren();
    portraitState.clear();portraits.reset();hideLoadError();
    familyAccount=null;$('edit-details')?.remove();GenealogySelfLink.unbind();GenealogyMiniCard.unbind();document.querySelectorAll('.mini-card,.mini-member').forEach(element=>element.remove());
  }
  /* Nothing of the tree stays in the page while only the message is shown. */
  function blank(){
    clearPage();svg.replaceChildren();$('people').replaceChildren();personButtons.clear();
    document.body.classList.add('family-blocked');blanked=true;
    for(const id of ['family-badge','family-badge-mobile'])$(id).hidden=true;  // the mode of the database is not shown while nothing of it is
    for(const id of ['author-name','summary','mobile-root-name','updated-on','announcer'])$(id).textContent='';  // nor its names and counts
    document.title=t('Moje drzewo genealogiczne');
  }
  /* The page shows `next` ({source, meta, tree, cards}) in place of what it showed. */
  function adopt(next,family){
    const view={...state},selected=state.selected,wasGuest=guest();
    snapshot={static:true,family,source:next.source,meta:next.meta,tree:next.tree,language:I.language};source=next.source;
    for(const key of Object.keys(G))delete G[key];
    Object.assign(G,GenealogyFamilyModel.fromTree(next.meta,next.tree));
    GenealogyFamilyModel.applyPeople(G,next.cards);
    layOut();GenealogyCardView.normalize(G,layoutMetrics());
    people.clear();G.data.people.forEach(p=>people.set(p.id,p));
    state.selected=people.has(selected)?selected:null;lineage=GenealogyLineage.collect(G.data,G.edges,state.selected);
    familyMode=family;blanked=false;document.body.classList.remove('family-blocked');paintAccount();
    if(family)drafts.bind(session?.user?.uid);else drafts.unbind();
    if(family){GenealogyMiniCard.bind({view:miniCardView,open:goToPerson});GenealogySelfLink.bind(selfLinkPage());}else{GenealogyMiniCard.unbind();GenealogySelfLink.unbind();}
    drawTree();
    if(guest())guestView.fit();  // the whole tree of the guest (STORY-039)
    else if(wasGuest){goRoot();previousViewport={centerX:viewArea().centerX,height:viewport.clientHeight};}  // the family site opens on the root person, as after a restored session
    else{Object.assign(state,view);transform();}
    portraits.start();
  }
  /* Messages of the page for the reasons a signed-in user is sent back to the guest snapshot. */
  // with the e-mail/password sign-in on, one neutral text for both providers (STORY-042)
  const REASONS={forbidden:passwordSignIn?'To konto nie ma dostępu do drzewa rodzinnego. Wylogowano.':'To konto Google nie ma dostępu do drzewa rodzinnego. Wylogowano.',auth:'Sesja wygasła lub dostęp został cofnięty. Wylogowano.',
    signedout:'Wylogowano. Pokazano wersję dla gości.',changed:'Konto zostało zmienione. Pokazano wersję dla gości.'};
  const reasonText=type=>REASONS[type]||REASONS.auth;
  function notify(text){panel.show(text,{ok:()=>{}});I.dom($('family-panel'));}
  /* Back to the guest snapshot: the family data are dropped first, the guest files are fetched after. */
  let leaving=false;
  async function leaveFamily(reason,{signOut=true}={}){
    if(leaving)return;leaving=true;  // a second click or event while the first sign-out runs changes nothing
    try{
      const old=source;familyMode=false;
      signInPanel?.clear();  // the typed e-mail and password go with the session (STORY-042)
      drafts.unbind();  // first of all: no draft of this account is left on the device, and nothing more is written to it
      blank();
      old.dispose();  // first: from now on every answer of the old source is stale, nothing is written into the cleared page
      if(signOut)await session.signOut();
      drafts.purge();  // a tab that had not heard of the sign-out may have written one meanwhile
      paintAccount();
      if(reason)notify(reasonText(reason));
      const restore=async()=>{
        try{
          const guest=await window.GenealogyGuestSnapshot(I.language);
          if(!guest)throw new window.GenealogyDataSource.SourceError('notfound','No guest snapshot');
          let cards=await guest.people;
          while(cards.language!==I.language)cards=await guest.source.people(I.language);  // the language was changed meanwhile
          adopt({source:guest.source,meta:guest.meta,tree:guest.tree,cards},false);
        }catch(error){showLoadError(error,restore);}
      };
      await restore();
    }finally{leaving=false;}
  }
  /* The family API failed (not a matter of rights): only the message, with retry and sign out. */
  function familyFailure(error){
    if(error?.stale)return;
    if(error.type==='auth'||error.type==='forbidden'){leaveFamily('auth');return;}  // the right is gone or the session ended
    blank();
    panel.show(failureText(error),{retry:enterFamily,signOut:()=>leaveFamily(null)});I.dom($('family-panel'));
  }
  async function loadFamily(){  // tree, then the cards: what the API says about the family, in the language of the page
    const next=GenealogyDataSource.create('family',{session,config:await session.config(),base:{presentation:snapshot.meta.presentation,credits:snapshot.meta.credits},timeout:testTimeout});
    try{
      const asked=next.tree();
      askMe(next).catch(()=>{});  // asked right after the tree (one request of the session, see loadAccount), never blocks it
      const tree=await asked,[meta,cards]=await Promise.all([next.meta(),next.people(I.language)]);
      return {source:next,meta,tree,cards};  // enterFamily checks the language again: it may have been changed meanwhile
    }catch(error){next.dispose();throw error;}
  }
  /* Returns 'ok', 'forbidden' (a guest who has just signed in has no right: signed out again, the reason is shown by `say`) or 'failed'. */
  async function enterFamily(say=notify){
    const previous=source;
    let next;
    try{
      next=await loadFamily();
      while(next.cards.language!==I.language)next.cards=await next.source.people(I.language);  // a language chosen during the sign-in is not lost
    }
    catch(error){
      if(error.type==='auth'||error.type==='forbidden'){  // no right: a guest who has just signed in stays where he is
        if(blanked){await leaveFamily('auth');return 'failed';}
        await session.signOut();paintAccount();say(reasonText(error.type));return 'forbidden';
      }
      familyFailure(error);return 'failed';
    }
    session.markSignedIn();clearPage();previous.dispose();adopt(next,true);loadAccount(next.source);watchSession();
    return 'ok';
  }
  function watchSession(){
    if(subscribed)return;subscribed=true;
    session.on(type=>{if(familyMode)leaveFamily(type,{signOut:type==='changed'});});  // another account: no new session is left behind
  }
  const signInText=error=>error.type==='blocked'?'Przeglądarka zablokowała okno logowania. Zezwól na okna i spróbuj ponownie.':error.type==='network'?failureText(error):error.type==='config'?'Logowanie jest niedostępne.':'Nie udało się zalogować. Spróbuj ponownie.';
  const signIn=async(fromPanel=false)=>{
    if(transition||!session)return;
    // From the panel (STORY-042) every message goes to its slot and the panel stays open until the family page is there.
    const say=text=>fromPanel&&signInPanel?.isOpen?signInPanel.show(text,'error'):notify(text);
    if(!fromPanel)responsive.closeMenu();  // on a phone the button is in the menu: messages must not stay under it
    transition=true;paintAccount();
    try{
      if(!session.ready){  // BUG-009: the popup must not open after a wait (Safari blocks it): finish the preload, ask for another tap
        try{await session.prepare();if(fromPanel&&signInPanel?.isOpen)signInPanel.show('Gotowe. Naciśnij przycisk logowania jeszcze raz.','status');else notify('Gotowe. Naciśnij przycisk logowania jeszcze raz.');}
        catch(error){say(signInText(error));}
        return;
      }
      try{await session.signInNow();session.markSignedIn();}  // called in this task of the click; the flag goes with the live SDK session, a sign-out removes both
      catch(error){
        if(error.type!=='cancelled')say(signInText(error));
        return;
      }
      const outcome=await enterFamily(say);
      if(outcome!=='forbidden')signInPanel?.closeSilently();
    }finally{transition=false;paintAccount();}
  };
  /* E-mail and password (STORY-042). One answer for the panel: {ok:true} or {error: key}; nothing is kept here (neither value, no counter, no storage). */
  const passwordErrors={credentials:'credentials',toomany:'toomany',network:'network',config:'config'};
  async function signInPassword(email,password){
    if(transition||!session)return {error:'failed'};
    transition=true;paintAccount();
    try{
      try{await session.signInWithPassword(email,password);session.markSignedIn();}
      catch(error){return {error:passwordErrors[error?.type]||'failed'};}
      const outcome=await enterFamily(()=>{});  // the reason of a refusal is the panel's own message below
      return outcome==='forbidden'?{error:'noaccess'}:{ok:true};
    }finally{transition=false;paintAccount();}
  }
  function anchorBottom(){
    const row=guest()?$('guest-controls'):document.querySelector('.page-header');
    return row?row.getBoundingClientRect().bottom:56;
  }
  function ensurePanel(){
    return signInPanel||=GenealogySignInPanel.create({
      t:(key,values)=>I.t(key,values),language:()=>I.language,anchorBottom,anchorElement:()=>guest()?$('guest-controls'):document.querySelector('.page-header'),
      inertTargets:()=>[document.querySelector('main')].filter(Boolean),
      onGoogle:()=>signIn(true),onPassword:signInPassword,
      onReset:email=>session.sendReset(email),onIntent:prepareSignIn,
      onToggle:(open,opener)=>{document.body.classList.toggle('signin-open',open);if(open)guestView.hideTooltip();for(const button of [signInButton,guestSignIn])button.setAttribute('aria-expanded',String(open&&button===opener));}
    });
  }
  const openPanelFrom=button=>{if(transition||!session)return;const inMenu=!!button.closest('#mobile-menu');if(!signInPanel?.isOpen)responsive.closeMenu();ensurePanel().toggle(button,inMenu?$('open-mobile-menu'):button);};  // the menu closes first
  // BUG-009: the configuration and the SDK are requested when somebody shows the intent to sign in, never on the page load
  const prepareSignIn=()=>{session?.prepare?.().catch(()=>{});};
  for(const button of [signInButton,guestSignIn])for(const type of ['pointerenter','focus','touchstart'])button.addEventListener(type,prepareSignIn,{passive:true});
  if(passwordSignIn){
    for(const button of [signInButton,guestSignIn]){button.setAttribute('aria-expanded','false');button.setAttribute('aria-controls','signin-panel');button.onclick=()=>openPanelFrom(button);}
  }else{signInButton.onclick=()=>signIn();guestSignIn.onclick=()=>signIn();}
  $('family-sign-out').onclick=()=>{responsive.closeMenu();leaveFamily(null);};
  if(session&&snapshot?.family)watchSession();
  if(snapshot?.family){drafts.bind(session?.user?.uid);GenealogyMiniCard.bind({view:miniCardView,open:goToPerson});GenealogySelfLink.bind(selfLinkPage());loadAccount(source);}  // a browser that signed in before (STORY-027 Q3)
  if(session)for(const select of languageSelectors)select.addEventListener('change',()=>paintAccount());
  paintAccount();
  if(snapshot?.notice)notify(reasonText(snapshot.notice));

  async function exportPDF(){
    const button=$('download-pdf'),message=$('export-message');button.disabled=true;message.hidden=false;message.textContent=t('Przygotowuję PDF całego drzewa…');
    try{
      await new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
      if(snapshot){  // the cards and every portrait are needed, however little of them was on the screen
        if(portraits.pending())message.textContent=t('Czekam na portrety…');
        await source.people(I.language);
        for(let waited=0;G.cardsLanguage!==I.language;waited+=50){if(waited>=10000)throw Error('Cards are not ready.');await new Promise(resolve=>setTimeout(resolve,50));}
        portraits.retryFailed();  // a portrait that failed on the screen gets one more try before the PDF
      }
      const thumbnails=await portraits.ensureAll();message.textContent=t('Przygotowuję PDF całego drzewa…');
      const missing=snapshot?[...people.values()].filter(p=>p.hasPortrait&&!thumbnails[p.id]).length:0;
      const images=new Map();await Promise.all(Object.entries(thumbnails).map(([id,src])=>new Promise((resolve,reject)=>{const image=new Image();image.onload=()=>{images.set(id,image);resolve();};image.onerror=()=>snapshot?resolve():reject(new Error('Nie udało się odczytać portretu.'));image.src=src;})));
      const pad=70,top=160,bottom=100,W=G.width+pad*2,H=G.height+top+bottom;
      const resolution=Math.min(2.25,11500/Math.max(W,H));
      const canvas=document.createElement('canvas');canvas.width=Math.ceil(W*resolution);canvas.height=Math.ceil(H*resolution);const ctx=canvas.getContext('2d');ctx.scale(resolution,resolution);ctx.fillStyle=GenealogyColors.palette.background;ctx.fillRect(0,0,W,H);
      ctx.fillStyle='#24422e';ctx.font='42px Georgia';ctx.fillText(t('Moje drzewo genealogiczne'),pad,64);ctx.font='20px Arial';ctx.fillText(t('Autor/Autorka:')+' '+fullName(people.get(G.data.rootPersonId)),pad,99);ctx.font='16px Arial';ctx.fillStyle='#667867';ctx.fillText(I.summary(people.size,G.generations)+' · '+(G.updatedOn||t('dane z bazy')),pad,129);
      ctx.save();ctx.translate(pad,top);
      for(const edge of G.edges){ctx.strokeStyle=edge.kind==='marriage'?'#997ca3':edge.kind==='sibling'?'#9b8a62':'#9eaea0';ctx.lineWidth=1.6;ctx.setLineDash(edge.kind==='marriage'?[3,4]:edge.kind==='sibling'?[7,5]:[]);for(const points of edge.paths){ctx.strokeStyle=GenealogyColors.canvasStroke(ctx,edge,points,colors);ctx.lineWidth=edge.kind==='parent'?2:1.6;ctx.beginPath();ctx.moveTo(...points[0]);for(let i=1;i+2<points.length;i+=3)ctx.bezierCurveTo(...points[i],...points[i+1],...points[i+2]);ctx.stroke();}ctx.setLineDash([]);for(const label of edge.labels){ctx.font='11px Arial';ctx.textAlign='center';ctx.strokeStyle='#f8faf5';ctx.lineWidth=4;ctx.strokeText(t(label.text),label.x,label.y);ctx.fillStyle='#82618e';ctx.fillText(t(label.text),label.x,label.y);}}
      for(const raw of people.values()){
        const p=display(raw);
        GenealogyCardView.drawPDF(ctx,{node:G.nodes[p.id],branch:G.branches[p.id],theme:colors.people[p.id],root:p.id===G.data.rootPersonId,image:images.get(p.id),
          names:[p.firstName||t('Imię nieznane'),p.lastName||p.title||''],
          subtitle:extraLines(p).filter(text=>text!==p.title).slice(0,2).join(' · '),dates:life(p),initials:[p.firstName?.[0],p.lastName?.[0]].filter(Boolean).join('')||'?',noPhoto:t('brak zdjęcia')});
      }
      ctx.restore();ctx.textAlign='left';ctx.font='15px Arial';ctx.fillStyle='#65745f';ctx.fillText(t('Źródła: rozmowy rodzinne, dokumenty i podpisy fotografii. Szczegóły w kartach osób.'),pad,H-62);ctx.font='12px Arial';ctx.fillText(G.credits?.length?G.credits.map(c=>[c.author,c.sourcePage,c.license].filter(Boolean).join(' · ')).join('; '):t('Zdjęcia: materiały użytkownika.'),pad,H-39);ctx.fillText(t('? — brak danych. Wielokropek — osoba żyje według przekazanych informacji. Brak daty śmierci nie potwierdza statusu życia.'),pad,H-20);
      const pdf=await PDFLib.PDFDocument.create();pdf.setTitle(t('Moje drzewo genealogiczne')+' — '+fullName(people.get(G.data.rootPersonId)));pdf.setAuthor(fullName(people.get(G.data.rootPersonId)));pdf.setSubject(`Wersja robocza, ${people.size} osób, ${G.generations} pokoleń`);
      const pw=3370.394,ph=2383.937,page=pdf.addPage([pw,ph]),image=await pdf.embedPng(canvas.toDataURL('image/png'));const s=Math.min((pw-48)/W,(ph-48)/H);page.drawImage(image,{x:(pw-W*s)/2,y:(ph-H*s)/2,width:W*s,height:H*s});
      const bytes=await pdf.save(),url=URL.createObjectURL(new Blob([bytes],{type:'application/pdf'})),a=document.createElement('a');a.href=url;a.download='moje-drzewo-genealogiczne.pdf';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),60000);canvas.width=1;canvas.height=1;message.textContent=missing?t('PDF jest gotowy, ale {value} portretów nie udało się wczytać (zamiast nich są inicjały).',{value:missing}):t('PDF jest gotowy.');setTimeout(()=>{message.hidden=true;},missing?9000:3500);
    }catch(error){console.error(error);message.textContent=t('Nie udało się utworzyć PDF. Spróbuj ponownie.');}finally{button.disabled=false;}
  }
  $('download-pdf').onclick=()=>{responsive.closeMenu();exportPDF();};
})().catch(error=>{console.error(error);const text=window.GenealogyI18n?.t('Nie udało się wczytać strony. Odśwież stronę.')||'Nie udało się wczytać strony. Odśwież stronę.';const box=document.getElementById('save-mode');if(box)box.textContent=text;const notice=document.getElementById('export-message');if(notice){notice.textContent=text;notice.setAttribute('role','alert');notice.hidden=false;}});
