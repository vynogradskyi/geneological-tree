/* The text field of a family story with marks «@» (STORY-035, design-rules «Участники и отметки», «Редактор истории»).

   The field is a contenteditable <div>: the text of the author and the marks (<span class="story-mark" contenteditable="false">),
   each mark one object that is erased as a whole. The DOM is only the view: the model is read from it after every change
   (parse), so it is always {body: [{type:'text', text} | {type:'mention', personId, text: own text | null}]}, the text of
   the author is read from `data` / `dataset` only and never as HTML, and a paste or a drop is taken as plain text.
   Marks are made from the list of suggestions only: a name typed without a choice and a pasted «@name» are plain text.

   The marks need a text node on both sides to hold the caret, so the field keeps a zero-width space (U+200B) in such nodes;
   it is stripped when the text is read and never counted.

   GenealogyStoryMentions.field({page, uid, labelId, describedBy, selected, onChange, announce}) → controller
     page: {nameOf(personId) → name | saved name | null, known(personId) → in the tree, find(query, selectedIds) → [{view, detail}],
            escapeHandled()}; selected() → the ids of the participants (for the relationship hint of the suggestions)
     onChange({body, lost, gained, changed}): after every change of the text or of a mark. lost: marks that are gone
       [{personId, text, offset}] (offset in the text where each mark counts as one character); gained: marks that appeared
       [{personId}]; changed: [{from, to}] the person of a mark was changed
   controller: element, editable, body (read), setBody(body), setBusy(flag), paint() (captions, names), focus(),
     openPrompt() («@ Oznacz w tekście»), insertMark({personId, text}, offset), closeAll(), dispose() */
window.GenealogyStoryMentions = (() => {
  const ZW = '​', MAX_ROWS = 8, MAX_QUERY = 40, OWN_MAX = 100;
  const i18n = () => window.GenealogyI18n;
  const t = (key, values) => (i18n() ? i18n().t(key, values) : key.replace(/\{(\w+)\}/g, (match, name) => values?.[name] ?? match));
  const strip = value => String(value ?? '').split(ZW).join('');
  let counter = 0;

  function h(tag, props = {}, ...children) {
    const element = document.createElement(tag);
    for (const [name, value] of Object.entries(props)) {
      if (value === undefined || value === null || value === false) continue;
      if (name === 'class') element.className = value;
      else if (name === 'text') element.textContent = value;
      else element.setAttribute(name, value === true ? '' : value);
    }
    element.append(...children.filter(child => child !== null && child !== undefined));
    return element;
  }
  const isMarkEl = node => node?.nodeType === 1 && node.classList.contains('story-mark');
  const limit = (value, max) => { const chars = [...value]; return chars.length > max ? chars.slice(0, max).join('') : value; };

  function field({page, uid: given, labelId, describedBy, selected = () => [], onChange = () => {}, announce = () => {}}) {
    const uid = given || `story-mentions-${++counter}`;
    const state = {marks: new Map(), body: [], busy: false, composing: false, trig: null, items: [], active: -1, promptAt: null, dismissed: null,
      pasted: null, range: null, pop: null, nextId: 0, listId: `${uid}-list`, disposed: false};

    const root = h('div', {id: `${uid}-text`, class: 'story-input story-text-field', contenteditable: 'true', role: 'textbox', 'aria-multiline': 'true', 'aria-required': 'true',
      'aria-haspopup': 'listbox', 'aria-controls': state.listId, 'aria-labelledby': labelId, 'aria-describedby': describedBy, spellcheck: 'true',
      autocapitalize: 'sentences', enterkeyhint: 'enter', 'data-i18n-ignore': true});
    const hint = h('p', {class: 'story-mention-hint', id: `${uid}-hint`});
    const list = h('ul', {class: 'story-mention-list', id: state.listId, role: 'listbox'});
    const popup = h('div', {class: 'story-mention-popup', hidden: true}, hint, list);
    const wrap = h('div', {class: 'story-mention-field'}, root, popup);

    /* ---- reading the DOM ---- */
    // {items: [{type:'text', text} | {type:'mention', personId, text, id}], marks: Map id → {personId, text, offset}, at: the offset of the point asked for}
    function parse(point) {
      const items = [], marks = new Map();
      let pos = 0, last = '', at = null;
      const push = value => {
        if (!value) return;
        const tail = items[items.length - 1];
        if (tail?.type === 'text') tail.text += value; else items.push({type: 'text', text: value});
        pos += value.length; last = value[value.length - 1];
      };
      const visit = (parent, top) => {
        const nodes = [...parent.childNodes];
        nodes.forEach((child, index) => {
          if (point && point.node === parent && point.offset === index) at = pos;
          if (child.nodeType === 3) {
            if (point && point.node === child) at = pos + strip(child.data.slice(0, point.offset)).length;
            push(strip(child.data));
          } else if (child.nodeType === 1) {
            if (isMarkEl(child)) {
              let id = child.dataset.markId;
              if (!id || marks.has(id)) { id = `m${++state.nextId}`; child.dataset.markId = id; }
              const text = child.dataset.text || null;
              items.push({type: 'mention', personId: child.dataset.personId, text, id});
              marks.set(id, {personId: child.dataset.personId, text, offset: pos});
              pos += 1; last = '';
            } else if (child.tagName === 'BR') {
              if (!child.hasAttribute('data-pad') && index < nodes.length - 1) push('\n');  // a last <br> is the placeholder of a browser, not a line break
            } else {
              if (/^(DIV|P)$/.test(child.tagName) && pos > 0 && last !== '\n') push('\n');
              visit(child, false);
            }
          }
        });
        if (point && point.node === parent && point.offset >= nodes.length) at = pos;
      };
      visit(root, true);
      return {items, marks, at, length: pos, body: window.GenealogyStoryWrite.canonBody(items)};
    }
    const offsetOf = (node, offset) => parse({node, offset}).at;
    function selectionPoint() {
      const selection = window.getSelection();
      if (!selection || !selection.rangeCount || !root.contains(selection.anchorNode)) return null;
      return {node: selection.anchorNode, offset: selection.anchorOffset};
    }
    const caretOffset = () => { const point = selectionPoint(); return point ? offsetOf(point.node, point.offset) : null; };
    function locate(offset) {
      let pos = 0;
      for (const child of root.childNodes) {
        if (child.nodeType === 3) {
          const length = strip(child.data).length;
          if (offset <= pos + length) {
            let need = offset - pos, raw = 0;
            while (need > 0 && raw < child.data.length) { if (child.data[raw] !== ZW) need -= 1; raw += 1; }
            if (raw === 0) while (child.data[raw] === ZW) raw += 1;  // after a mark: behind the filler
            return [child, raw];
          }
          pos += length;
        } else if (isMarkEl(child)) pos += 1;
      }
      return [root, root.childNodes.length];
    }
    function setCaret(offset) {
      const [node, at] = locate(Math.max(0, offset));
      const range = document.createRange(), selection = window.getSelection();
      range.setStart(node, at); range.collapse(true);
      selection.removeAllRanges(); selection.addRange(range);
    }

    /* ---- the marks ---- */
    function paintMark(el) {
      const name = page.nameOf(el.dataset.personId) || '—', own = el.dataset.text;
      el.textContent = own || name;
      el.classList.toggle('story-mark-gone', !page.known(el.dataset.personId));
      el.setAttribute('aria-label', t('Oznaczenie: {value}. Naciśnij, aby zmienić.', {value: own ? `${own} — ${name}` : name}));
    }
    function markEl({personId, text, id}) {
      const el = h('span', {class: 'story-mark', contenteditable: 'false', tabindex: '0', role: 'button', 'aria-haspopup': 'dialog', 'data-i18n-ignore': true,
        'data-mark-id': id || `m${++state.nextId}`, 'data-person-id': personId, draggable: 'false'});
      if (text) el.dataset.text = text;
      paintMark(el);
      return el;
    }
    // The DOM of a body: a text node on both sides of every mark, and a line break that shows a last empty line.
    function build(items) {
      const nodes = [];
      for (const item of items) {
        if (item.type === 'text') nodes.push(document.createTextNode(item.text));
        else {
          if (!nodes.length || nodes[nodes.length - 1].nodeType !== 3) nodes.push(document.createTextNode(ZW));
          nodes.push(markEl(item));
        }
      }
      if (nodes.length && nodes[nodes.length - 1].nodeType === 1) nodes.push(document.createTextNode(ZW));
      if (nodes.length && nodes[nodes.length - 1].data.endsWith('\n')) nodes.push(h('br', {'data-pad': ''}));
      root.replaceChildren(...nodes);
    }
    function ensure() {
      const strange = [...root.childNodes].some(child => child.nodeType !== 3 && !isMarkEl(child) && !child.matches?.('br[data-pad]'));
      const point = selectionPoint(), where = point ? offsetOf(point.node, point.offset) : null;
      if (strange) {  // a browser made blocks or breaks: the DOM is made again from what it says
        build(parse().items);
        if (where !== null && window.getSelection().rangeCount) setCaret(where);
        return;
      }
      let changed = false;
      for (const pad of root.querySelectorAll('br[data-pad]')) { pad.remove(); changed = true; }
      for (const el of [...root.querySelectorAll(':scope > .story-mark')]) {
        if (el.previousSibling?.nodeType !== 3) { el.before(document.createTextNode(ZW)); changed = true; }
        if (el.nextSibling?.nodeType !== 3) { el.after(document.createTextNode(ZW)); changed = true; }
      }
      const tail = root.lastChild;
      if (tail?.nodeType === 3 && tail.data.endsWith('\n')) { root.append(h('br', {'data-pad': ''})); changed = true; }
      if (changed && where !== null && point?.node === root) setCaret(where);
    }
    function sync({light = false} = {}) {
      if (!light) ensure();
      const parsed = parse(), before = state.marks;
      state.marks = parsed.marks; state.body = parsed.body;
      const lost = [], gained = [], changed = [];
      for (const [id, mark] of before) {
        const now = parsed.marks.get(id);
        if (!now) lost.push({personId: mark.personId, text: mark.text, offset: mark.offset});
        else if (now.personId !== mark.personId) changed.push({from: mark.personId, to: now.personId});
      }
      for (const [id, mark] of parsed.marks) if (!before.has(id)) gained.push({personId: mark.personId});
      onChange({body: parsed.body, lost, gained, changed});
      if (!light) refresh();
    }
    function removeMark(el) {
      const where = offsetOf(el.parentNode, [...el.parentNode.childNodes].indexOf(el));
      el.remove();
      root.normalize();
      sync();
      setCaret(where);
      refresh();
    }

    /* ---- typing: the trigger «@» and the suggestions ---- */
    function trigger() {
      if (state.busy) return null;  // during an IME composition too: the letters after «@» are a composition on Android
      const selection = window.getSelection();
      if (!selection || !selection.rangeCount || !selection.isCollapsed || !root.contains(selection.anchorNode) || selection.anchorNode.nodeType !== 3
        || selection.anchorNode.parentNode !== root) return null;
      const node = selection.anchorNode, caret = selection.anchorOffset, before = node.data.slice(0, caret), at = before.lastIndexOf('@');
      if (at < 0) return null;
      const query = before.slice(at + 1);
      if (query.includes('\n') || query.length > MAX_QUERY || /^\s/.test(query) || query.includes(ZW)) return null;
      const offset = offsetOf(node, at), prefix = strip(before.slice(0, at));
      if (prefix && !/\s$/.test(prefix) && offset !== state.promptAt) return null;
      if (state.pasted && offset >= state.pasted.from && offset < state.pasted.to) return null;  // pasted text never makes a mark
      return {node, at, caret, query, offset};
    }
    function closePopup() {
      state.trig = null; state.items = []; state.active = -1;
      popup.hidden = true; list.replaceChildren(); hint.textContent = '';
      root.removeAttribute('aria-activedescendant');
    }
    function refresh(force = false) {
      if (state.disposed) return;
      const trig = trigger();
      if (!trig) { state.dismissed = null; state.promptAt = null; closePopup(); return; }
      if (state.dismissed !== null && state.dismissed === trig.offset) { closePopup(); return; }
      const prompt = trig.query === '';
      if (prompt && state.promptAt !== trig.offset) { closePopup(); return; }  // a plain «@»: nothing to suggest
      const previous = state.trig;
      if (!force && !popup.hidden && previous && previous.query === trig.query && previous.offset === trig.offset) { state.trig = trig; return; }  // the same question: the rows stay
      state.trig = trig;
      list.setAttribute('aria-label', t('Podpowiedzi osób'));
      if (prompt) {
        state.items = []; state.active = -1; list.replaceChildren();
        hint.textContent = t('Zacznij wpisywać imię'); hint.hidden = false;
      } else {
        const found = page.find(trig.query, selected()).slice(0, MAX_ROWS);
        if (!found.length && /\s/.test(trig.query)) { closePopup(); return; }  // prose after an «@», not a name
        state.items = found;
        if (previous?.query !== trig.query || state.active >= found.length) state.active = found.length ? 0 : -1;
        list.replaceChildren(...found.map((item, index) => option(item, index)));
        hint.textContent = found.length ? '' : t('Nie znaleziono osoby.'); hint.hidden = !!found.length;
      }
      popup.hidden = false;
      if (force || !previous || previous.query !== trig.query || previous.offset !== trig.offset) {  // said once per question: how many people, or what to do
        announce(prompt ? t('Zacznij wpisywać imię') : state.items.length ? t('Podpowiedzi: {value}', {value: state.items.length}) : t('Nie znaleziono osoby.'));
      }
      paintActive(false);
      place();
    }
    function option(item, index) {
      const li = h('li', {class: 'story-mention-option', role: 'option', id: `${uid}-opt-${index}`, 'aria-selected': 'false', 'data-person-id': item.view.personId});
      li.append(window.GenealogyMiniCard.render(item.view, {still: true, detail: item.detail}));
      li.addEventListener('mousedown', event => event.preventDefault());  // the focus stays in the text
      li.addEventListener('click', () => choose(index));
      return li;
    }
    function paintActive(say = true) {
      [...list.children].forEach((li, index) => li.setAttribute('aria-selected', index === state.active ? 'true' : 'false'));
      const li = list.children[state.active];
      if (li) {
        root.setAttribute('aria-activedescendant', li.id);
        li.scrollIntoView({block: 'nearest'});
        if (say) announce(t('Wybrano: {value}, {index} z {total}', {value: [state.items[state.active].view.name, state.items[state.active].view.years].filter(Boolean).join(', '), index: state.active + 1, total: state.items.length}));
      } else root.removeAttribute('aria-activedescendant');
    }
    function scroller() {
      for (let node = wrap.parentElement; node; node = node.parentElement) if (/(auto|scroll)/.test(getComputedStyle(node).overflowY) && node.scrollHeight > node.clientHeight) return node;
      return document.scrollingElement;
    }
    function caretRect() {
      const selection = window.getSelection();
      if (!selection.rangeCount) return root.getBoundingClientRect();
      const range = selection.getRangeAt(0).cloneRange();
      const rect = range.getClientRects()[0] || range.getBoundingClientRect();
      if (rect && (rect.width || rect.height)) return rect;
      const node = selection.anchorNode.nodeType === 3 ? selection.anchorNode.parentElement : selection.anchorNode;
      return node.getBoundingClientRect();
    }
    function place() {
      const phone = document.body.classList.contains('mobile-view'), view = window.visualViewport;
      popup.classList.toggle('story-mention-popup-fixed', phone);
      if (phone) {
        // pressed to the keyboard: the bottom of the visible part of the screen; the text above it scrolls
        const height = view ? view.height : window.innerHeight, bottom = view ? window.innerHeight - (view.offsetTop + view.height) : 0;
        popup.style.bottom = `${Math.max(0, bottom)}px`; popup.style.top = ''; popup.style.left = '0'; popup.style.right = '0';
        popup.style.maxHeight = `${Math.round(Math.max(120, Math.min(260, height * 0.42)))}px`;
        const gap = caretRect().bottom - (popup.getBoundingClientRect().top - 12);
        if (gap > 0) scroller().scrollBy({top: gap});
      } else {
        const box = wrap.getBoundingClientRect(), caret = caretRect();
        popup.style.bottom = ''; popup.style.right = ''; popup.style.maxHeight = '';
        popup.style.left = `${Math.max(0, Math.min(caret.left - box.left, box.width - 240))}px`;
        popup.style.top = `${caret.bottom - box.top + 4}px`;
        const room = window.innerHeight - caret.bottom - 12, need = popup.offsetHeight;
        if (need > room && caret.top > room) popup.style.top = `${caret.top - box.top - need - 4}px`;
      }
    }
    function choose(index) {
      const item = state.items[index], trig = state.trig;
      if (!item || !trig || !trig.node.isConnected) return;
      const raw = trig.node.data, after = raw.slice(trig.caret);
      trig.node.data = raw.slice(0, trig.at) || ZW;
      const mark = markEl({personId: item.view.personId, text: null}), next = document.createTextNode(after || ZW);
      trig.node.after(mark, next);
      const range = document.createRange(), selection = window.getSelection();
      range.setStart(next, after ? 0 : 1); range.collapse(true);
      selection.removeAllRanges(); selection.addRange(range);
      state.promptAt = null; closePopup();
      sync();
      announce(t('Dodano oznaczenie: {value}', {value: item.view.name}));
    }
    function move(step) {
      if (!state.items.length) return;
      state.active = (state.active + step + state.items.length) % state.items.length;
      paintActive();
    }
    function dismiss() {
      if (state.trig) state.dismissed = state.trig.offset;
      state.promptAt = null; closePopup();
    }

    /* ---- the text: insertion that never makes blocks, deletion of a whole mark ---- */
    function insertText(value, {pasted = false} = {}) {
      const text = strip(value).replace(/\r\n?/g, '\n');
      if (!text || state.busy) return;
      const selection = window.getSelection();
      if (!selection.rangeCount || !root.contains(selection.anchorNode)) setCaret(parse().length);
      const range = selection.getRangeAt(0);
      if (!range.collapsed) range.deleteContents();
      let node = range.startContainer, at = range.startOffset;
      let from;
      if (node.nodeType === 3 && node.parentNode === root) {
        from = offsetOf(node, at);
        node.insertData(at, text);
        selection.collapse(node, at + text.length);
      } else {
        const fill = document.createTextNode(text);
        if (node === root) root.insertBefore(fill, root.childNodes[at] || null); else root.append(fill);
        from = offsetOf(fill, 0);
        selection.collapse(fill, text.length);
      }
      state.pasted = pasted ? {from, to: from + text.length} : null;
      sync();
    }
    function markNextToCaret(direction) {
      const selection = window.getSelection();
      if (!selection.rangeCount || !selection.isCollapsed) return null;
      const node = selection.anchorNode, at = selection.anchorOffset;
      if (node === root) { const side = root.childNodes[direction < 0 ? at - 1 : at]; return isMarkEl(side) ? side : null; }
      if (node.nodeType !== 3 || node.parentNode !== root) return null;
      if (strip(direction < 0 ? node.data.slice(0, at) : node.data.slice(at)) !== '') return null;
      const side = direction < 0 ? node.previousSibling : node.nextSibling;
      return isMarkEl(side) ? side : null;
    }

    root.addEventListener('beforeinput', event => {
      if (state.busy) { event.preventDefault(); return; }
      const type = event.inputType;
      if (type === 'insertParagraph' || type === 'insertLineBreak') { event.preventDefault(); insertText('\n'); return; }
      if (type === 'insertText' && typeof event.data === 'string' && /[\r\n]/.test(event.data)) { event.preventDefault(); insertText(event.data); return; }
      if (type.startsWith('format') || type === 'insertFromPaste' || type === 'insertFromDrop' || type === 'insertFromYank' || type === 'insertTranspose') { event.preventDefault(); return; }
      if (type === 'deleteContentBackward' || type === 'deleteWordBackward' || type === 'deleteSoftLineBackward' || type === 'deleteHardLineBackward' || type === 'deleteContentForward' || type === 'deleteWordForward') {
        const mark = markNextToCaret(type.endsWith('Forward') ? 1 : -1);
        if (mark) { event.preventDefault(); removeMark(mark); }
      }
    });
    root.addEventListener('paste', event => {
      event.preventDefault();
      insertText(event.clipboardData?.getData('text/plain') ?? '', {pasted: true});
    });
    for (const name of ['dragover', 'drop', 'dragstart']) root.addEventListener(name, event => event.preventDefault());
    root.addEventListener('input', () => {
      if (state.composing) { sync({light: true}); refresh(); return; }  // the suggestions follow the letters of the composition
      const where = caretOffset();
      if (state.pasted && (where === null || where - 1 < state.pasted.from || where - 1 > state.pasted.to)) state.pasted = null;
      sync();
    });
    root.addEventListener('compositionstart', () => { state.composing = true; });
    root.addEventListener('compositionend', () => { state.composing = false; sync(); });
    root.addEventListener('keydown', event => {
      if (state.busy || event.isComposing || event.keyCode === 229) return;  // Enter of an IME commits its composition: nothing of ours
      const mark = isMarkEl(event.target) ? event.target : null;
      if (mark) {
        if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); openPop(mark); return; }
        if (event.key === 'Backspace' || event.key === 'Delete') { event.preventDefault(); removeMark(mark); root.focus(); }
        return;
      }
      if (popup.hidden) return;
      if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); page.escapeHandled(); dismiss(); return; }
      if (!state.items.length) return;
      if (event.key === 'ArrowDown') { event.preventDefault(); move(1); }
      else if (event.key === 'ArrowUp') { event.preventDefault(); move(-1); }
      else if (event.key === 'Enter') { event.preventDefault(); choose(state.active < 0 ? 0 : state.active); }  // Tab is not taken: it leaves the field
    });
    root.addEventListener('click', event => {
      const mark = event.target.closest?.('.story-mark');
      if (mark && !state.busy) openPop(mark);
    });
    const onSelection = () => {
      const point = selectionPoint();
      if (point) state.range = window.getSelection().getRangeAt(0).cloneRange();
      if (state.pop || !point) return;
      refresh();
    };
    document.addEventListener('selectionchange', onSelection);
    const onViewport = () => { if (!popup.hidden) place(); };
    window.visualViewport?.addEventListener('resize', onViewport);
    window.visualViewport?.addEventListener('scroll', onViewport);
    root.addEventListener('focusout', event => {
      if (event.relatedTarget && wrap.contains(event.relatedTarget)) return;
      setTimeout(() => { if (!state.disposed && !wrap.contains(document.activeElement)) { closePopup(); closePop(false); } }, 120);
    });

    /* ---- a mark pressed: the own text, another person ---- */
    function closePop(back = true) {
      const pop = state.pop;
      if (!pop) return;
      state.pop = null;
      pop.box.remove();
      document.removeEventListener('pointerdown', pop.outside, true);
      if (back && pop.mark.isConnected) pop.mark.focus({preventScroll: true});
    }
    function openPop(mark) {
      closePop(false); closePopup();
      const id = `${uid}-pop`;
      const own = h('input', {type: 'text', id: `${id}-own`, class: 'story-input', autocomplete: 'off', 'data-i18n-ignore': true});
      own.value = mark.dataset.text || '';
      const ownLabel = h('label', {for: `${id}-own`, class: 'story-mark-pop-label'});
      const card = h('button', {type: 'button', class: 'story-mark-pop-card'});
      const change = h('button', {type: 'button', class: 'story-mark-pop-change'});
      const done = h('button', {type: 'button', class: 'story-mark-pop-done'});
      const search = h('input', {type: 'search', id: `${id}-search`, class: 'story-input', autocomplete: 'off', role: 'combobox', 'aria-expanded': 'false', 'aria-controls': `${id}-list`, 'aria-autocomplete': 'list'});
      const found = h('ul', {class: 'story-mention-list story-mark-pop-list', id: `${id}-list`, role: 'listbox'});
      const searchLabel = h('label', {for: `${id}-search`, class: 'story-mark-pop-label'});
      const other = h('div', {class: 'story-mark-pop-search', hidden: true}, searchLabel, search, found);
      const box = h('div', {class: 'story-mark-pop', role: 'dialog', 'aria-label': t('Ustawienia oznaczenia')}, ownLabel, own, h('div', {class: 'story-mark-pop-actions'}, card, change, done), other);
      const outside = event => { if (!box.contains(event.target) && !mark.contains(event.target)) closePop(false); };
      const pop = {box, mark, outside, items: [], active: -1};
      state.pop = pop;
      const captions = () => {
        ownLabel.textContent = t('Własny tekst oznaczenia'); card.textContent = t('Użyj imienia z karty'); change.textContent = t('Zmień osobę');
        done.textContent = t('Gotowe'); searchLabel.textContent = t('Znajdź osobę'); found.setAttribute('aria-label', t('Podpowiedzi osób'));
        own.placeholder = page.nameOf(mark.dataset.personId) || ''; card.disabled = !mark.dataset.text;
      };
      captions();
      const paintFound = () => {
        const query = search.value.trim();
        pop.items = query ? page.find(query, selected()).slice(0, MAX_ROWS) : [];
        pop.active = pop.items.length ? Math.min(Math.max(pop.active, 0), pop.items.length - 1) : -1;
        found.replaceChildren(...pop.items.map((item, index) => {
          const li = h('li', {class: 'story-mention-option', role: 'option', id: `${id}-opt-${index}`, 'aria-selected': index === pop.active ? 'true' : 'false', 'data-person-id': item.view.personId});
          li.append(window.GenealogyMiniCard.render(item.view, {still: true, detail: item.detail}));
          li.addEventListener('mousedown', event => event.preventDefault());
          li.addEventListener('click', () => pick(index));
          return li;
        }));
        if (query && !pop.items.length) found.append(h('li', {class: 'story-mention-none', text: t('Nie znaleziono osoby.')}));
        search.setAttribute('aria-expanded', pop.items.length ? 'true' : 'false');
        if (pop.active >= 0) search.setAttribute('aria-activedescendant', `${id}-opt-${pop.active}`); else search.removeAttribute('aria-activedescendant');
      };
      function pick(index) {
        const item = pop.items[index];
        if (!item) return;
        mark.dataset.personId = item.view.personId;
        paintMark(mark);
        sync();
        announce(t('Zmieniono oznaczenie: {value}', {value: item.view.name}));
        closePop();
      }
      own.addEventListener('input', () => {
        const limited = limit(own.value, OWN_MAX);
        if (limited !== own.value) own.value = limited;
        const text = own.value.trim();
        if (text) mark.dataset.text = text; else delete mark.dataset.text;
        paintMark(mark); card.disabled = !text;
        sync();
      });
      card.addEventListener('click', () => { own.value = ''; delete mark.dataset.text; paintMark(mark); card.disabled = true; sync(); own.focus(); });
      change.addEventListener('click', () => { other.hidden = false; search.focus(); });
      done.addEventListener('click', () => closePop());
      search.addEventListener('input', () => { pop.active = 0; paintFound(); });
      search.addEventListener('keydown', event => {
        if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
          event.preventDefault();
          if (pop.items.length) { pop.active = (pop.active + (event.key === 'ArrowDown' ? 1 : -1) + pop.items.length) % pop.items.length; paintFound(); }
        } else if (event.key === 'Enter') { event.preventDefault(); pick(Math.max(0, pop.active)); }
      });
      box.addEventListener('keydown', event => { if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); page.escapeHandled(); closePop(); } });
      pop.captions = captions;
      wrap.append(box);
      const area = wrap.getBoundingClientRect(), at = mark.getBoundingClientRect();
      box.style.left = `${Math.max(0, Math.min(at.left - area.left, area.width - 260))}px`;
      box.style.top = `${at.bottom - area.top + 4}px`;
      document.addEventListener('pointerdown', outside, true);
      own.focus(); own.select();
    }

    /* ---- the controller ---- */
    function setBody(body) {
      closePopup(); closePop(false); state.promptAt = null; state.dismissed = null; state.pasted = null;
      build(window.GenealogyStoryWrite.canonBody(body));
      const parsed = parse();
      state.marks = parsed.marks; state.body = parsed.body;
    }
    function insertMark({personId, text}, offset) {
      const mark = markEl({personId, text: text || null});
      const [node, at] = locate(Math.min(offset, parse().length));
      if (node.nodeType === 3) {
        const after = node.data.slice(at);
        node.data = node.data.slice(0, at) || ZW;
        const next = document.createTextNode(after || ZW);
        node.after(mark, next);
        const range = document.createRange();
        range.setStart(next, after ? 0 : 1); range.collapse(true);
        const selection = window.getSelection(); selection.removeAllRanges(); selection.addRange(range);
      } else root.append(mark);
      sync();
    }
    function openPrompt() {
      if (state.busy) return;
      closePop(false);
      root.focus({preventScroll: true});
      const selection = window.getSelection();
      if (state.range && root.contains(state.range.startContainer)) { selection.removeAllRanges(); selection.addRange(state.range); }
      else if (!selectionPoint()) setCaret(parse().length);
      const range = selection.getRangeAt(0);
      if (!range.collapsed) range.collapse(true);
      state.dismissed = null;
      insertText('@');
      state.promptAt = caretOffset() - 1;
      refresh();
    }
    function paint() {
      for (const el of root.querySelectorAll('.story-mark')) paintMark(el);
      list.setAttribute('aria-label', t('Podpowiedzi osób'));
      if (!popup.hidden) refresh(true);
      state.pop?.captions();
      if (state.pop) state.pop.box.setAttribute('aria-label', t('Ustawienia oznaczenia'));
    }
    function setBusy(flag) {
      state.busy = !!flag;
      root.contentEditable = flag ? 'false' : 'true';
      root.setAttribute('aria-readonly', flag ? 'true' : 'false');
      if (flag) { closePopup(); closePop(false); }
    }
    const labelClick = () => root.focus();
    function dispose() {
      state.disposed = true;
      closePop(false);
      document.removeEventListener('selectionchange', onSelection);
      window.visualViewport?.removeEventListener('resize', onViewport);
      window.visualViewport?.removeEventListener('scroll', onViewport);
    }
    return {
      element: wrap, editable: root,
      get body() { return state.body.map(item => ({...item})); },
      setBody, setBusy, paint, openPrompt, insertMark, dispose, labelClick,
      focus() { root.focus(); },
      closeAll() { closePopup(); closePop(false); },
      get popupOpen() { return !popup.hidden; },
      get popOpen() { return !!state.pop; }
    };
  }

  return {field};
})();
