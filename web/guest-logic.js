/* Guest view (STORY-039): the pure rules of the public tree, with no DOM, so that Node tests run them as they are.
   web/guest-view.js draws and wires them. Nothing here reads family data other than what the guest card shows. */
window.GenealogyGuestLogic = (() => {
  const FRAMES = ['raven', 'rose', 'ring', 'watch'];
  const MAX_ZOOM = 1.3;
  const TOP_BAND = 68;       // 12 px gap + 44 px controls + 12 px gap; the safe-area inset is added to it
  const TOP_BAND_WRAPPED = 120;  // the band when the select and the button do not fit in one row and the button wraps
  const MARGIN = 16;         // left, right and bottom margin of the whole-tree view, plus the safe-area insets
  const TAP_SNAP = 22;       // a touch tap that misses every shield by less than this many screen px selects the nearest one
  const DOUBLE_TAP = {ms: 300, px: 30, zoom: 2.5};
  const KEY_ZOOM = 1.25, PAN_STEP = 80, PAN_STEP_FAST = 240;
  /* The room for each text line of the card at 100 % zoom (px), measured from the four frame images (web/guest/frame-*.png,
     530 x 742 px drawn at 176 x 246): for every line the rows it occupies (text block at 64 % of the height, line height
     1 and the 2 px gap before the years), the widest box centred on the card that touches no frame pixel, after ignoring
     the thin thorn tips (erosion by 5 image px); the smallest of the four frames, rounded down. */
  const TEXT_WIDTH = Object.freeze({first: 74, last: 69, dates: 70, city: 56});
  const FONT = Object.freeze({first: 13.5, last: 14.5, dates: 11.5, city: 11.5, floor: 11});

  /* The frame of a person: a fixed function of the permanent ID (32-bit hash, murmur3 finalizer, modulo 4). The same on
     every load, language and device, independent of the order and of the other people, of sex, marriage and status. No
     random generator at run time. */
  function frameIndex(id) {
    let h = 0x811c9dc5;
    for (const ch of String(id)) { h ^= ch.codePointAt(0); h = Math.imul(h, 0x01000193); }
    h ^= h >>> 16; h = Math.imul(h, 0x85ebca6b); h ^= h >>> 13; h = Math.imul(h, 0xc2b2ae35); h ^= h >>> 16;
    return (h >>> 0) % FRAMES.length;
  }
  const frameFor = id => FRAMES[frameIndex(id)];

  /* What the guest card shows, from a person of the model (a card of the current guest snapshot v3 or of the reduced one
     of STORY-040: the same text from both). Never the title in place of the last name, never a full date, no maiden name,
     no region or country. `unknown` is the text of an unknown first name. */
  function cardOf(person, unknown) {
    const dates = window.GenealogyDates;
    const first = person.firstName || unknown || '', last = person.lastName || '', yearsFull = dates.lifeYears(person), years = dates.lifeYearsCompact(person);
    const city = person.birthPlace?.city || '';
    const initials = [person.firstName?.[0], person.lastName?.[0]].filter(Boolean).join('') || '?';
    const name = [[first, last].filter(Boolean).join(' '), yearsFull, city].filter(Boolean).join(', ');
    return {first, last, years, yearsFull, city, name, initials, title: [first, last].filter(Boolean).join(' ')};
  }

  /* The whole-tree view: scale = min(1, (width - 32 - insets) / treeWidth, (height - 68 - 16 - insets) / treeHeight), the tree
     centred in what is left. A tree that fits at 100 % is not enlarged. */
  function fitView({width, height, treeWidth, treeHeight, safe = {}, topBand = TOP_BAND}) {
    const s = {top: 0, right: 0, bottom: 0, left: 0, ...safe};
    const areaWidth = width - 2 * MARGIN - s.left - s.right, areaHeight = height - topBand - s.top - MARGIN - s.bottom;
    const scale = Math.min(1, areaWidth / treeWidth, areaHeight / treeHeight);
    return {scale, x: s.left + MARGIN + (areaWidth - treeWidth * scale) / 2, y: topBand + s.top + (areaHeight - treeHeight * scale) / 2, areaWidth, areaHeight};
  }
  const clampScale = (scale, min) => Math.max(min, Math.min(MAX_ZOOM, scale));

  /* A new view after zooming by `factor` around the screen point (px, py): the tree point under it stays under it. */
  function zoomAround(view, factor, px, py, min) {
    const scale = clampScale(view.scale * factor, min);
    return {scale, x: px - (px - view.x) * scale / view.scale, y: py - (py - view.y) * scale / view.scale};
  }
  /* The view after a zoom to `scale` itself (double tap: x2.5 clamped to 1.3). */
  function zoomTo(view, scale, px, py, min) { return zoomAround(view, clampScale(scale, min) / view.scale, px, py, min); }

  const screenRect = (box, view) => ({left: view.x + box.x * view.scale, top: view.y + box.y * view.scale, right: view.x + (box.x + box.w) * view.scale, bottom: view.y + (box.y + box.h) * view.scale});
  /* The tree can never be dragged completely out of view: at least `need` px (or the whole card, if it is smaller) of one card
     stay inside the viewport on both axes. Returns the view, moved by the smallest shift that brings a card back. */
  function keepOneCard(view, boxes, viewport, need = 12) {
    let best = null;
    for (const box of boxes) {
      const r = screenRect(box, view), nx = Math.min(need, r.right - r.left), ny = Math.min(need, r.bottom - r.top);
      const dx = r.right < nx ? nx - r.right : r.left > viewport.width - nx ? viewport.width - nx - r.left : 0;
      const dy = r.bottom < ny ? ny - r.bottom : r.top > viewport.height - ny ? viewport.height - ny - r.top : 0;
      if (!dx && !dy) return view;
      const cost = Math.hypot(dx, dy);
      if (!best || cost < best.cost) best = {cost, dx, dy};
    }
    return best ? {...view, x: view.x + best.dx, y: view.y + best.dy} : view;
  }

  /* The shift that brings a screen rectangle fully into the free area (below the top band, inside the margins). */
  function shiftIntoView(rect, area) {
    const shift = (low, high, start, end) => end - start > high - low ? low - start : start < low ? low - start : end > high ? high - end : 0;
    return {dx: shift(area.left, area.right, rect.left, rect.right), dy: shift(area.top, area.bottom, rect.top, rect.bottom)};
  }

  const distanceToRect = (point, r) => Math.hypot(Math.max(r.left - point.x, 0, point.x - r.right), Math.max(r.top - point.y, 0, point.y - r.bottom));
  /* A touch tap on the paper: the id of the nearest shield when the tap misses it by less than `radius` screen px (the nearest
     centre on a tie), else null (a tap on the paper). rects: [{id, left, top, right, bottom}]. */
  function snapTap(point, rects, radius = TAP_SNAP) {
    let best = null;
    for (const r of rects) {
      const d = distanceToRect(point, r);
      if (d >= radius) continue;
      const c = Math.hypot((r.left + r.right) / 2 - point.x, (r.top + r.bottom) / 2 - point.y);
      if (!best || d < best.d || (d === best.d && c < best.c)) best = {id: r.id, d, c};
    }
    return best ? best.id : null;
  }
  /* Two taps within 300 ms and 30 px of each other. */
  const isDoubleTap = (previous, next) => !!previous && next.time - previous.time <= DOUBLE_TAP.ms && Math.hypot(next.x - previous.x, next.y - previous.y) <= DOUBLE_TAP.px;

  /* Where the tooltip of a card goes: centred above with an 8 px gap; else below (the top band counts as occupied); then right,
     then left; the last resort is clamped. Always at least `margin` px (plus the safe area) from every edge. Where a
     placement allows it, the tooltip does not cover `avoid` (the selected card). Rectangles are screen px. */
  function placeTooltip({anchor, size, viewport, safe = {}, avoid = null, topBand = TOP_BAND, margin = 8, gap = 8}) {
    const s = {top: 0, right: 0, bottom: 0, left: 0, ...safe};
    const region = {left: margin + s.left, right: viewport.width - margin - s.right, top: margin + s.top, bottom: viewport.height - margin - s.bottom};
    const band = Math.max(region.top, topBand + s.top);
    const within = (v, low, high) => Math.min(Math.max(v, low), Math.max(low, high));
    const cx = (anchor.left + anchor.right) / 2, cy = (anchor.top + anchor.bottom) / 2;
    const x = within(cx - size.width / 2, region.left, region.right - size.width);
    const candidates = [
      {placement: 'above', left: x, top: anchor.top - gap - size.height, fits: anchor.top - gap - size.height >= band},
      {placement: 'below', left: x, top: anchor.bottom + gap, fits: anchor.bottom + gap + size.height <= region.bottom},
      {placement: 'right', left: anchor.right + gap, top: within(cy - size.height / 2, band, region.bottom - size.height), fits: anchor.right + gap + size.width <= region.right && size.height <= region.bottom - band},
      {placement: 'left', left: anchor.left - gap - size.width, top: within(cy - size.height / 2, band, region.bottom - size.height), fits: anchor.left - gap - size.width >= region.left && size.height <= region.bottom - band}
    ];
    const rect = c => ({left: c.left, top: c.top, right: c.left + size.width, bottom: c.top + size.height});
    const overlaps = (a, b) => a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top;
    const pick = candidates.find(c => c.fits && !(avoid && overlaps(rect(c), avoid))) || candidates.find(c => c.fits);
    if (pick) return {placement: pick.placement, left: pick.left, top: pick.top};
    return {placement: 'clamped', left: x, top: within(anchor.top - gap - size.height, region.top, region.bottom - size.height)};
  }

  /* WCAG 2.x contrast of two #rrggbb colours (or [r,g,b] arrays). */
  function luminance(color) {
    const rgb = typeof color === 'string' ? [1, 3, 5].map(i => parseInt(color.slice(i, i + 2), 16)) : color;
    const [r, g, b] = rgb.map(v => { v /= 255; return v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4; });
    return 0.2126 * r + 0.7152 * g + 0.0722 * b;
  }
  function contrast(a, b) {
    const [high, low] = [luminance(a), luminance(b)].sort((p, q) => q - p);
    return (high + 0.05) / (low + 0.05);
  }

  /* Cards in reading order: generation by generation (top to bottom), left to right. */
  const readingOrder = nodes => Object.entries(nodes).sort(([, a], [, b]) => a.y - b.y || a.x - b.x).map(([id]) => id);

  /* The feathered paper panel behind the tree (STORY-044): the box of all cards plus max(40 px, 12 % of the smaller screen side) on every
     side, in tree pixels. Returns null for no card. */
  const PANEL_MARGIN_MIN = 40, PANEL_MARGIN_SHARE = .12;
  function panelBox(boxes, {width, height}) {
    if (!boxes.length) return null;
    const margin = Math.max(PANEL_MARGIN_MIN, PANEL_MARGIN_SHARE * Math.min(width, height));
    const left = Math.min(...boxes.map(b => b.x)), top = Math.min(...boxes.map(b => b.y));
    const right = Math.max(...boxes.map(b => b.x + b.w)), bottom = Math.max(...boxes.map(b => b.y + b.h));
    return {x: left - margin, y: top - margin, w: right - left + 2 * margin, h: bottom - top + 2 * margin, margin};
  }

  return {panelBox, FRAMES, MAX_ZOOM, TOP_BAND, TOP_BAND_WRAPPED, MARGIN, TAP_SNAP, DOUBLE_TAP, KEY_ZOOM, PAN_STEP, PAN_STEP_FAST, TEXT_WIDTH, FONT,
    frameIndex, frameFor, cardOf, fitView, clampScale, zoomAround, zoomTo, screenRect, keepOneCard, shiftIntoView, distanceToRect,
    snapTap, isDoubleTap, placeTooltip, luminance, contrast, readingOrder};
})();
