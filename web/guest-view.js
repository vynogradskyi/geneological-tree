/* Guest view (STORY-039): the public tree as a paper applique. The guest sees only the tree (shield cards, thorny vines),
   a language select and one sign-in button. Everything here is for the static guest snapshot; the family site, the
   local editor and the offline package never call it. The pure rules are in web/guest-logic.js, the look in
   web/guest-view.css. The page (web/app.js) owns the model, the data and the sign-in; it gives this module what it needs:

   host = {active(), model(), people, buttons, state, elements:{viewport, world, svg, layer}, transform(), t, display(raw),
           textReady(), portrait(id), unknownName(), requestPortraits()}

   No request of its own: images and fonts are static files named in the style sheet, loaded once and cached. */
window.GenealogyGuestView = (() => {
  const L = window.GenealogyGuestLogic;
  const NS = 'http://www.w3.org/2000/svg';
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'}[c]));

  /* ---- the vine: two intertwined strands, thorns pointing the way of descent, an ivy leaf at the child ---- */
  const prng = seed => () => { seed = (seed + 0x6D2B79F5) >>> 0; let t = seed; t = Math.imul(t ^ (t >>> 15), t | 1); t ^= t + Math.imul(t ^ (t >>> 7), t | 61); return ((t ^ (t >>> 14)) >>> 0) / 4294967296; };
  function polyline(points) {  // the chain of cubic segments of the layout (M p0 C p1 p2 p3 C …) as points
    const out = [points[0]];
    for (let i = 1; i + 2 < points.length; i += 3) {
      const [p0, p1, p2, p3] = [points[i - 1], points[i], points[i + 1], points[i + 2]];
      const steps = Math.max(6, Math.ceil((Math.hypot(p1[0] - p0[0], p1[1] - p0[1]) + Math.hypot(p2[0] - p1[0], p2[1] - p1[1]) + Math.hypot(p3[0] - p2[0], p3[1] - p2[1])) / 6));
      for (let k = 1; k <= steps; k++) {
        const u = k / steps, v = 1 - u, a = v * v * v, b = 3 * v * v * u, c = 3 * v * u * u, d = u * u * u;
        out.push([a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]]);
      }
    }
    return out;
  }
  function resample(wp, step) {
    const out = [];
    for (let i = 0; i < wp.length - 1; i++) {
      const a = wp[i], b = wp[i + 1], n = Math.max(1, Math.round(Math.hypot(b[0] - a[0], b[1] - a[1]) / step));
      for (let k = 0; k < n; k++) out.push([a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n]);
    }
    out.push(wp[wp.length - 1]);
    return out;
  }
  function smooth(pts, w) {  // the ends stay where the layout put them
    return pts.map((_, i) => {
      if (i === 0 || i === pts.length - 1) return pts[i];
      let sx = 0, sy = 0, c = 0;
      for (let j = Math.max(0, i - w); j <= Math.min(pts.length - 1, i + w); j++) { sx += pts[j][0]; sy += pts[j][1]; c++; }
      return [sx / c, sy / c];
    });
  }
  const fmt = n => n.toFixed(2);
  function vine(points, {amp = 2.2, thorns = true, thornLength = 7, thornGap = 4, leaf = false, seed = 1}) {
    const rnd = prng(seed), pts = smooth(resample(polyline(points), 4), 7), n = pts.length;
    const phase = rnd() * 6;
    let halo = '', a = '', b = '', thorn = '', side = 1, last = -99;
    for (let i = 0; i < n; i++) {
      const p = pts[i], q = pts[Math.min(i + 1, n - 1)], r = pts[Math.max(i - 1, 0)];
      const dx = q[0] - r[0], dy = q[1] - r[1], d = Math.hypot(dx, dy) || 1, tx = dx / d, ty = dy / d, nx = -ty, ny = tx;
      const taper = Math.min(1, i / 3, (n - 1 - i) / 3);  // the strands meet at the ends: the vine starts and ends on the point of the layout
      const w = (Math.sin(i * 0.42 + phase) * amp + (rnd() - .5) * .5) * taper;
      halo += (i ? 'L' : 'M') + fmt(p[0]) + ' ' + fmt(p[1]);
      a += (i ? 'L' : 'M') + fmt(p[0] + nx * w) + ' ' + fmt(p[1] + ny * w);
      b += (i ? 'L' : 'M') + fmt(p[0] - nx * w) + ' ' + fmt(p[1] - ny * w);
      if (thorns && i - last >= thornGap && i > 1 && i < n - 2) {
        last = i; side = -side;
        const len = thornLength * (0.75 + rnd() * .5), bx = p[0] + nx * w * side, by = p[1] + ny * w * side;
        thorn += `M${fmt(bx - tx * 2.2)} ${fmt(by - ty * 2.2)}L${fmt(bx + nx * side * len * .9 + tx * len * .8)} ${fmt(by + ny * side * len * .9 + ty * len * .8)}L${fmt(bx + tx * 2.2)} ${fmt(by + ty * 2.2)}Z`;
      }
    }
    let leafAt = null;
    if (leaf && n > 4) {  // the arrowhead: its tip is the end of the vine
      const e = pts[n - 1], pr = pts[n - 4], angle = Math.atan2(e[1] - pr[1], e[0] - pr[0]) * 180 / Math.PI + 90;
      leafAt = `translate(${fmt(e[0])} ${fmt(e[1])}) rotate(${fmt(angle)}) translate(0 17.85) scale(1.05)`;
    }
    return {halo, a, b, thorn, leaf: leafAt};
  }
  const LEAF = 'M0 0 L-3 -3 L-8 -4 L-6 -8 L-9 -12 L-4 -11 L0 -17 L4 -11 L9 -12 L6 -8 L8 -4 L3 -3Z';
  const make = (tag, attrs = {}, parent) => { const e = document.createElementNS(NS, tag); for (const k in attrs) e.setAttribute(k, attrs[k]); if (parent) parent.append(e); return e; };

  function create(host) {
    const {viewport, world, svg, layer} = host.elements, state = host.state;
    const $ = id => document.getElementById(id);
    const pointers = new Map();
    let gesture = null, lastTap = null, view = null, minScale = 1, lastInv = 0, vines = new Map(), cards = [];
    let tooltipFor = null, tooltipSource = null, hoverTimer = 0, touchSelected = false, line = null;

    const active = () => host.active();
    const safe = () => {  // safe-area insets of the screen (a probe element carries them)
      const probe = $('guest-safe');
      if (!probe) return {top: 0, right: 0, bottom: 0, left: 0};
      const c = getComputedStyle(probe);
      return {top: parseFloat(c.paddingTop) || 0, right: parseFloat(c.paddingRight) || 0, bottom: parseFloat(c.paddingBottom) || 0, left: parseFloat(c.paddingLeft) || 0};
    };
    const wrapped = () => { const row = $('guest-controls'); return !!row && row.offsetHeight > 48; };  // the button under the select: a higher band
    const topBand = () => wrapped() ? L.TOP_BAND_WRAPPED : L.TOP_BAND;
    const size = () => ({width: viewport.clientWidth, height: viewport.clientHeight});
    const fitted = () => { const model = host.model(); return L.fitView({...size(), treeWidth: model.width, treeHeight: model.height, safe: safe(), topBand: topBand()}); };
    const boxes = () => Object.values(host.model().nodes);
    /* ---- the feathered paper panel (STORY-044): the first child of the zooming layer, the box of all cards plus a margin, in tree pixels.
       It exists only in the guest view (enter/draw create it, leave removes it); the margin follows the screen size (resize, rotation). ---- */
    let panel = null;
    function placePanel() {
      const box = active() ? L.panelBox([...host.buttons.keys()].map(id => host.model().nodes[id]).filter(Boolean), size()) : null;
      if (!box) { panel?.remove(); panel = null; return; }
      if (!panel) { panel = document.createElement('div'); panel.className = 'guest-panel'; panel.setAttribute('aria-hidden', 'true'); }
      if (world.firstChild !== panel) world.prepend(panel);
      Object.assign(panel.style, {left: box.x + 'px', top: box.y + 'px', width: box.w + 'px', height: box.h + 'px'});
    }
    const rectOf = id => host.buttons.get(id)?.getBoundingClientRect();

    function apply(next) {
      const kept = L.keepOneCard({scale: next.scale, x: next.x, y: next.y}, boxes(), size());
      state.scale = kept.scale; state.x = kept.x; state.y = kept.y;
      host.transform();
    }
    /* Called by the page after every transform: the screen-constant marks follow the zoom. */
    function sync() {
      const inv = 1 / state.scale;
      if (Math.abs(inv - lastInv) > 1e-6) { lastInv = inv; world.style.setProperty('--inv', String(inv)); }
      if (tooltipFor) placeTooltip();
    }
    function fit() {
      const f = fitted();
      minScale = f.scale;
      state.scale = f.scale; state.x = f.x; state.y = f.y;
      host.transform();
    }
    /* A resize or a rotation: at the whole-tree view the tree stays whole and centred; otherwise the zoom keeps its floor. */
    function resize() {
      if (!size().width) return;
      const f = fitted(), wasFit = Math.abs(state.scale - minScale) < 1e-6;
      minScale = f.scale;
      placePanel();
      if (wasFit) { state.scale = f.scale; state.x = f.x; state.y = f.y; host.transform(); }
      else apply({scale: Math.max(state.scale, minScale), x: state.x, y: state.y});
    }
    const currentView = () => ({scale: state.scale, x: state.x, y: state.y});
    function zoomBy(factor, px, py) { apply(L.zoomAround(currentView(), factor, px, py, minScale)); }

    /* ---- drawing ---- */
    function cardHtml(id) {
      const raw = host.people.get(id), frame = L.frameFor(id), ready = host.textReady();
      const portrait = host.portrait(id);
      let photo = '';
      if (portrait?.status === 'ready') photo = `<img class="gc-portrait" src="${esc(portrait.url)}" alt="" draggable="false">`;
      else if (portrait?.status === 'loading') photo = '<span class="gc-portrait gc-skeleton"></span>';
      else photo = `<span class="gc-portrait gc-placeholder"><b>${esc(ready ? L.cardOf(host.display(raw), host.unknownName()).initials : '')}</b></span>`;
      let text = '', name = '';
      if (ready) {
        const card = L.cardOf(host.display(raw), host.unknownName());
        text = `<span class="gc-first" data-line="first">${esc(card.first)}</span><span class="gc-last" data-line="last">${esc(card.last)}</span><span class="gc-years" data-line="dates">${esc(card.years)}</span><span class="gc-city" data-line="city">${esc(card.city)}</span>`;
        name = `<span class="sr-only" id="gc-name-${esc(id)}" data-i18n-ignore>${esc(card.name)}</span>`;
      } else text = '<span class="gc-first gc-skeleton"></span><span class="gc-last gc-skeleton"></span><span class="gc-years gc-skeleton"></span><span class="gc-city"></span>';
      return `<span class="gc-shield" aria-hidden="true"><span class="gc-face gc-face-light"></span><span class="gc-face gc-face-dark"></span><span class="gc-photo">${photo}</span><span class="gc-ink gc-ink-${frame}"></span><span class="gc-text">${text}</span></span>${name}`;
    }
    function drawVines() {
      svg.replaceChildren(); vines = new Map();
      const model = host.model(), halos = make('g', {class: 'vine-halos'}, svg), cores = make('g', {class: 'vine-cores'}, svg);
      model.edges.forEach((edge, index) => edge.paths.forEach((points, part) => {
        if (points.length < 2) return;
        const kind = edge.kind, toChild = kind === 'parent' && host.people.has(edge.head);
        const v = vine(points, {amp: kind === 'marriage' ? 1.5 : 2.2, thornLength: kind === 'marriage' ? 5 : 7, thornGap: kind === 'marriage' ? 3 : 4, leaf: toChild, seed: index * 131 + part * 17 + 7});
        const halo = make('path', {d: v.halo, class: 'vine-halo', 'data-edge-index': index, 'data-kind': kind}, halos);
        const group = make('g', {class: `vine vine-${kind}`, 'data-edge-index': index, 'data-kind': kind, 'data-part': part}, cores);
        make('path', {d: v.a, class: 'vine-strand'}, group); make('path', {d: v.b, class: 'vine-strand'}, group);
        if (v.thorn) make('path', {d: v.thorn, class: 'vine-thorns'}, group);
        if (v.leaf) make('path', {d: LEAF, transform: v.leaf, class: 'vine-leaf'}, group);
        if (!vines.has(index)) vines.set(index, []);
        vines.get(index).push(halo, group);
      }));
    }
    /* The whole tree again (first draw, language, mode): cards in reading order, so that Tab follows it. */
    function draw() {
      const model = host.model(), focused = document.activeElement?.dataset?.person || null;
      world.style.width = model.width + 'px'; world.style.height = model.height + 'px';
      svg.setAttribute('width', model.width); svg.setAttribute('height', model.height);
      drawVines();
      layer.replaceChildren(); host.buttons.clear(); cards = [];
      const ready = host.textReady();
      for (const id of L.readingOrder(model.nodes)) {
        if (!host.people.has(id)) continue;
        const pos = model.nodes[id], button = document.createElement('button');
        button.type = 'button'; button.className = 'guest-card'; button.dataset.person = id; button.dataset.frame = L.frameFor(id);
        button.setAttribute('data-i18n-ignore', '');
        Object.assign(button.style, {left: pos.x + 'px', top: pos.y + 'px', width: pos.w + 'px', height: pos.h + 'px'});
        if (ready) button.setAttribute('aria-labelledby', 'gc-name-' + id);
        else { button.setAttribute('aria-label', host.t('Wczytuję dane osoby…')); button.setAttribute('aria-busy', 'true'); button.tabIndex = -1; }
        button.setAttribute('aria-pressed', 'false');
        button.innerHTML = cardHtml(id);
        layer.append(button); host.buttons.set(id, button); cards.push(id);
      }
      document.title = host.t('Moje drzewo genealogiczne');
      placePanel();
      paintSelection();
      if (focused) host.buttons.get(focused)?.focus({preventScroll: true});
      if (tooltipFor && host.buttons.has(tooltipFor)) tip().innerHTML = tooltipHtml(tooltipFor);  // a language switch: the same person, the new text
      sync();
    }
    function paintSelection() {
      line = window.GenealogyLineage.collect(host.model().data, host.model().edges, state.selected);
      state.selected = line.selected;
      for (const [id, button] of host.buttons) {
        const on = id === state.selected;
        button.classList.toggle('is-selected', on);
        button.classList.toggle('is-related', line.people.has(id));
        button.setAttribute('aria-pressed', on ? 'true' : 'false');
      }
      for (const [index, parts] of vines) for (const el of parts) el.classList.toggle('hot', line.edges.has(index));
    }
    function paintPortrait(id) {
      const button = host.buttons.get(id), slot = button?.querySelector('.gc-photo');
      if (!slot) return;
      const portrait = host.portrait(id), ready = host.textReady();
      if (portrait?.status === 'ready') slot.innerHTML = `<img class="gc-portrait" src="${esc(portrait.url)}" alt="" draggable="false">`;
      else if (portrait?.status === 'loading') slot.innerHTML = '<span class="gc-portrait gc-skeleton"></span>';
      else slot.innerHTML = `<span class="gc-portrait gc-placeholder"><b>${esc(ready ? L.cardOf(host.display(host.people.get(id)), host.unknownName()).initials : '')}</b></span>`;
    }

    /* ---- selection: one current ID; a second tap on it does nothing, nothing ever opens ---- */
    function select(id, {touch = false} = {}) {
      touchSelected = touch;
      if (id === state.selected) { if (touch && id) showTooltip(id, 'touch'); return; }
      state.selected = id; paintSelection();
      if (touch && id) showTooltip(id, 'touch'); else if (tooltipSource === 'touch') hideTooltip();
    }
    const clear = () => select(null);

    /* ---- tooltip: a fixed overlay outside the zooming layer; screen-constant ---- */
    const tip = () => $('guest-tooltip');
    function tooltipText(id) { const c = L.cardOf(host.display(host.people.get(id)), host.unknownName()); return c; }
    function tooltipHtml(id) {
      const c = tooltipText(id);
      return `<span class="gt-name">${esc(c.title)}</span><span class="gt-years">${esc(c.yearsFull)}</span>${c.city ? `<span class="gt-city">${esc(c.city)}</span>` : ''}`;
    }
    function showTooltip(id, source) {
      if (!host.textReady() || !host.buttons.has(id)) return;
      const el = tip();
      el.innerHTML = tooltipHtml(id);
      tooltipFor = id; tooltipSource = source;
      el.hidden = false; el.style.visibility = 'hidden';
      placeTooltip();
      el.style.visibility = '';
      el.classList.add('shown');
    }
    function placeTooltip() {
      const el = tip(), anchor = rectOf(tooltipFor);
      if (!anchor) { hideTooltip(); return; }
      el.style.left = '0px'; el.style.top = '0px';  // the width of a fixed box depends on its place: measure it where the room is widest
      const box = el.getBoundingClientRect(), selected = state.selected && state.selected !== tooltipFor ? rectOf(state.selected) : null;
      const at = L.placeTooltip({anchor, size: {width: box.width, height: box.height}, viewport: size(), safe: safe(), avoid: selected, topBand: topBand()});
      el.style.left = at.left + 'px'; el.style.top = at.top + 'px'; el.dataset.placement = at.placement;
    }
    function hideTooltip() {
      clearTimeout(hoverTimer); tooltipFor = null; tooltipSource = null;
      const el = tip(); if (!el) return;
      el.classList.remove('shown'); el.hidden = true;
    }

    /* ---- pointer: drag pans, wheel and pinch zoom the tree around the pointer, a tap selects ---- */
    const cardOf = target => target.closest?.('.guest-card')?.dataset.person || null;
    function tapAt(tap, cardId, type) {
      const now = {x: tap.x, y: tap.y, time: tap.time};
      if (L.isDoubleTap(lastTap, now)) {  // zooms; the selection made by the first tap stays; nothing opens
        lastTap = null;
        const rect = viewport.getBoundingClientRect();
        apply(L.zoomTo(currentView(), state.scale * L.DOUBLE_TAP.zoom, tap.x - rect.left, tap.y - rect.top, minScale));
        return;
      }
      lastTap = now;
      if (cardId) { select(cardId, {touch: type !== 'mouse'}); return; }
      if (type === 'touch') {
        const rects = [...host.buttons].map(([id, button]) => ({id, ...button.getBoundingClientRect().toJSON()}));
        const near = L.snapTap({x: tap.x, y: tap.y}, rects);
        if (near) { select(near, {touch: true}); return; }
      }
      clear();
    }
    viewport.addEventListener('pointerdown', event => {
      if (!active() || event.button !== 0) return;
      clearTimeout(hoverTimer);
      pointers.set(event.pointerId, {x: event.clientX, y: event.clientY});
      if (pointers.size === 1) gesture = {id: event.pointerId, startX: event.clientX, startY: event.clientY, x: state.x, y: state.y, moved: false, card: cardOf(event.target), type: event.pointerType || 'mouse', time: performance.now(), pinch: null};
      else if (pointers.size === 2 && gesture) {
        const [a, b] = [...pointers.values()], rect = viewport.getBoundingClientRect();
        gesture.moved = true; gesture.pinch = {distance: Math.hypot(a.x - b.x, a.y - b.y) || 1, scale: state.scale, wx: ((a.x + b.x) / 2 - rect.left - state.x) / state.scale, wy: ((a.y + b.y) / 2 - rect.top - state.y) / state.scale};
        hideTooltip();
      }
    });
    viewport.addEventListener('pointermove', event => {
      if (!active()) return;
      if (event.pointerType === 'mouse' && !pointers.size) return;
      if (!pointers.has(event.pointerId)) return;
      pointers.set(event.pointerId, {x: event.clientX, y: event.clientY});
      if (!gesture) return;
      const rect = viewport.getBoundingClientRect();
      if (gesture.pinch && pointers.size === 2) {
        const [a, b] = [...pointers.values()], distance = Math.hypot(a.x - b.x, a.y - b.y), scale = L.clampScale(gesture.pinch.scale * distance / gesture.pinch.distance, minScale);
        apply({scale, x: (a.x + b.x) / 2 - rect.left - gesture.pinch.wx * scale, y: (a.y + b.y) / 2 - rect.top - gesture.pinch.wy * scale});
        return;
      }
      if (gesture.id !== event.pointerId || gesture.pinch) return;
      const dx = event.clientX - gesture.startX, dy = event.clientY - gesture.startY;
      if (!gesture.moved && Math.hypot(dx, dy) <= 6) return;
      if (!gesture.moved) { gesture.moved = true; viewport.classList.add('dragging'); hideTooltip(); try { viewport.setPointerCapture(event.pointerId); } catch {} }
      apply({scale: state.scale, x: gesture.x + dx, y: gesture.y + dy});
    });
    function release(event, cancelled) {
      if (!pointers.has(event.pointerId)) return;
      const was = gesture, remaining = pointers.size - 1;
      pointers.delete(event.pointerId);
      if (viewport.hasPointerCapture?.(event.pointerId)) viewport.releasePointerCapture(event.pointerId);
      if (!active() || !was) { if (!remaining) gesture = null; return; }
      if (remaining === 1) {  // one finger of a pinch is left: it pans from where it is, and is never a tap
        const [id, point] = [...pointers][0];
        gesture = {id, startX: point.x, startY: point.y, x: state.x, y: state.y, moved: true, card: null, type: was.type, time: 0, pinch: null};
        return;
      }
      if (remaining) return;
      gesture = null; viewport.classList.remove('dragging');
      if (!cancelled && !was.moved && was.id === event.pointerId) tapAt({x: event.clientX, y: event.clientY, time: performance.now()}, was.card, was.type);
      else if (was.moved && touchSelected && state.selected) showTooltip(state.selected, 'touch');  // the drag or pinch ended: re-anchored
    }
    viewport.addEventListener('pointerup', event => release(event, false));
    viewport.addEventListener('pointercancel', event => release(event, true));
    // only the capture of the viewport itself: the implicit capture of a touch on a card is released (and bubbles) when the viewport takes over
    viewport.addEventListener('lostpointercapture', event => { if (event.target === viewport && pointers.has(event.pointerId) && gesture?.moved) release(event, true); });
    window.addEventListener('blur', () => { pointers.clear(); gesture = null; viewport.classList.remove('dragging'); });
    viewport.addEventListener('wheel', event => {
      if (!active()) return;
      event.preventDefault();
      const rect = viewport.getBoundingClientRect(), delta = event.deltaMode === 1 ? event.deltaY * 16 : event.deltaY;
      zoomBy(Math.exp(-delta * (event.ctrlKey ? .01 : .0018)), event.clientX - rect.left, event.clientY - rect.top);
    }, {passive: false});
    // a keyboard or assistive-technology activation of a card (a pointer tap is handled above, once)
    viewport.addEventListener('click', event => {
      if (!active()) return;
      const id = cardOf(event.target);
      if (id && event.detail === 0) select(id);
    });
    viewport.addEventListener('dblclick', event => { if (active()) event.preventDefault(); });
    // the browser's own menu and drag of images must not interfere
    viewport.addEventListener('dragstart', event => { if (active()) event.preventDefault(); });
    viewport.addEventListener('contextmenu', event => { if (active() && event.pointerType === 'touch') event.preventDefault(); });

    /* ---- tooltip triggers: mouse hover after 250 ms, keyboard focus at once, touch while selected ---- */
    viewport.addEventListener('pointerover', event => {
      if (!active() || event.pointerType !== 'mouse' || pointers.size) return;
      const id = cardOf(event.target);
      if (!id || id === cardOf(event.relatedTarget || document.body)) return;
      clearTimeout(hoverTimer);
      hoverTimer = setTimeout(() => { if (active()) showTooltip(id, 'hover'); }, 250);
    });
    viewport.addEventListener('pointerout', event => {
      if (!active() || event.pointerType !== 'mouse') return;
      const id = cardOf(event.target);
      if (!id || id === cardOf(event.relatedTarget || document.body)) return;
      clearTimeout(hoverTimer);
      if (tooltipSource === 'hover') hideTooltip();
    });
    viewport.addEventListener('focusin', event => {
      if (!active()) return;
      const id = cardOf(event.target);
      if (!id) return;
      if (event.target.matches(':focus-visible')) {
        panIntoView(event.target);
        showTooltip(id, 'focus');
      }
    });
    viewport.addEventListener('focusout', event => {
      if (active() && tooltipSource === 'focus' && cardOf(event.target)) hideTooltip();
    });
    function panIntoView(button) {
      const s = safe(), rect = button.getBoundingClientRect(), {width, height} = size();
      const area = {left: 8 + s.left, right: width - 8 - s.right, top: topBand() + s.top, bottom: height - 8 - s.bottom};
      const {dx, dy} = L.shiftIntoView(rect, area);
      if (dx || dy) apply({scale: state.scale, x: state.x + dx, y: state.y + dy});
    }

    /* ---- keyboard: + / - zoom around the focused card (the centre of the screen on the tree), arrows pan, 0 shows the whole tree ---- */
    viewport.addEventListener('keydown', event => {
      if (!active() || event.ctrlKey || event.metaKey || event.altKey) return;
      const rect = viewport.getBoundingClientRect(), key = event.key, step = event.shiftKey ? L.PAN_STEP_FAST : L.PAN_STEP;
      const anchor = () => {
        const card = event.target.closest?.('.guest-card');
        if (!card) return {x: rect.width / 2, y: rect.height / 2};
        const r = card.getBoundingClientRect();
        return {x: (r.left + r.right) / 2 - rect.left, y: (r.top + r.bottom) / 2 - rect.top};
      };
      if (key === '+' || key === '=' || key === 'Add') { const a = anchor(); zoomBy(L.KEY_ZOOM, a.x, a.y); }
      else if (key === '-' || key === 'Subtract') { const a = anchor(); zoomBy(1 / L.KEY_ZOOM, a.x, a.y); }
      else if (key === '0') fit();
      else if (key === 'ArrowLeft') apply({scale: state.scale, x: state.x + step, y: state.y});
      else if (key === 'ArrowRight') apply({scale: state.scale, x: state.x - step, y: state.y});
      else if (key === 'ArrowUp') apply({scale: state.scale, x: state.x, y: state.y + step});
      else if (key === 'ArrowDown') apply({scale: state.scale, x: state.x, y: state.y - step});
      else return;
      event.preventDefault();
    });
    // Esc: one press hides the tooltip and clears the selection
    document.addEventListener('keydown', event => {
      if (!active() || event.key !== 'Escape' || event.defaultPrevented || document.querySelector('dialog[open]')) return;
      const had = !!tooltipFor || !!state.selected;
      hideTooltip(); touchSelected = false;
      if (state.selected) { state.selected = null; paintSelection(); }
      if (had) event.preventDefault();
    });

    /* ---- the skip link: first tab stop; focus goes to the first card (the tree itself if there is none) ---- */
    function skip() {
      const first = [...host.buttons.values()].find(button => button.tabIndex >= 0);
      (first || viewport).focus();
    }
    $('guest-skip')?.addEventListener('click', skip);

    /* ---- the mode: the page toggles it; the tree takes the keyboard only for a guest ---- */
    let rowWatch = null, wasWrapped = false;
    function watchRow() {  // the control row changes its height (the sign-in button appears, a long label wraps): the top band follows
      const row = $('guest-controls');
      if (rowWatch || !row || typeof ResizeObserver !== 'function') return;
      rowWatch = new ResizeObserver(() => { const now = wrapped(); if (now !== wasWrapped) { wasWrapped = now; resize(); if (tooltipFor) placeTooltip(); } });
      rowWatch.observe(row);
    }
    function enter() {
      watchRow();
      document.body.classList.add('guest-view'); window.GenealogyGuestBooted = true;
      viewport.tabIndex = 0; viewport.setAttribute('role', 'group');
    }
    function leave() {
      document.body.classList.remove('guest-view'); window.GenealogyGuestBooted = true;
      viewport.removeAttribute('tabindex'); viewport.removeAttribute('role');
      pointers.clear(); gesture = null; hideTooltip(); viewport.classList.remove('dragging');
      panel?.remove(); panel = null;
    }
    return {draw, paintSelection, paintPortrait, fit, resize, sync, enter, leave, select, clear, hideTooltip, get minScale() { return minScale; }};
  }
  return {create};
})();
