/* Likes of a family story (STORY-038, design-rules «Лайки», «Аккаунт не связан с карточкой»): the heart with the number under a full
   story, who liked it («Anna, Tomasz i jeszcze 6», a press opens the people as mini cards) and the notice of an account without a card
   in place of the heart. One like per PERSON of the tree (not per account): two accounts linked to one card see the same heart.

   Pressing sends the state that is wanted now (PUT /like for «liked», DELETE /like for «not liked»): one request is in flight at a time,
   presses made meanwhile only change what is wanted, and when the answer comes the next request is sent if the server is not yet at
   the wanted state, so quick presses end in the state of the last press and never create a second like. The heart and the number
   change at once (a guess), and after every answer they are the ones of the server. A failure (offline, 5xx, 403, 429, 404) takes
   the heart and the number back to what the server last said and tells why, in the language of the moment.

   What is kept, and where: the likers, the count and the confirmed state live in this module only, in memory, while the story is open
   (reset() when it is left, at a sign-out, another account, a lost right); nothing goes to localStorage, sessionStorage, IndexedDB or
   the Cache Storage and no property of window holds a like. The list is read once per opening of the story and never cached.
   Names and mini cards are written through textContent / the mini card module; nothing of the server is read as HTML.

   GenealogyStoryLikes.section(story, page)  the .story-likes block: [data-write-slot="story-actions"] (the page puts there the button,
                                    or the notice of the self-link), the number for an account that has no button, the line of the
                                    likers and its list. A guest never gets here
   GenealogyStoryLikes.button()      the button (an element) for the place of the heart
   GenealogyStoryLikes.countLabel(n) «3 polubienia», the accessible name of the counter of a row
   GenealogyStoryLikes.heart(filled) the svg of the heart (the counters of the rows)
   GenealogyStoryLikes.reset()       the story was left: nothing is kept
   page: {miniCard(personId|null) → element, nameOf(personId) → name | null, myPersonId() → personId | null, escapeHandled(), storyGone(storyId),
          likeState(storyId, {likeCount, likedByMe}) (what the server said: the rows and the cards follow),
          likes: {list(storyId) → Promise<{likeCount, likedByMe, likes}>, put(storyId) → Promise<{likeCount, likedByMe}>,
                  remove(storyId) → Promise<{likeCount, likedByMe}>} (they reject with SourceError)} */
window.GenealogyStoryLikes = (() => {
  const SVG = 'http://www.w3.org/2000/svg';
  const HEART = 'M12 20.5s-7.5-4.6-9.3-9.2C1.4 8 3.4 4.5 7 4.5c2.1 0 3.6 1.2 5 3 1.4-1.8 2.9-3 5-3 3.6 0 5.6 3.5 4.3 6.8-1.8 4.6-9.3 9.2-9.3 9.2z';
  const RED = '#b4463a';
  const i18n = () => window.GenealogyI18n;
  const t = (key, values) => (i18n() ? i18n().t(key, values) : key.replace(/\{(\w+)\}/g, (match, name) => values?.[name] ?? match));
  const make = (tag, className, text) => {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  };
  const button = (className, text) => { const element = make('button', className, text); element.type = 'button'; return element; };
  const authored = element => { element.setAttribute('data-i18n-ignore', ''); return element; };
  const form = count => {
    try { return new Intl.PluralRules(i18n()?.language || 'pl').select(count); } catch { return count === 1 ? 'one' : 'other'; }
  };
  const countLabel = count => `${count} ${t(`like.${form(count)}`)}`;
  function heart(filled) {
    const icon = document.createElementNS(SVG, 'svg');
    icon.setAttribute('viewBox', '0 0 24 24'); icon.setAttribute('aria-hidden', 'true'); icon.setAttribute('class', 'story-count-icon like-heart');
    const path = document.createElementNS(SVG, 'path');
    path.setAttribute('d', HEART); path.setAttribute('stroke-width', '1.8'); path.setAttribute('stroke-linejoin', 'round');
    path.setAttribute('fill', filled ? RED : 'none'); path.setAttribute('stroke', filled ? RED : 'currentColor');
    icon.append(path);
    return icon;
  }

  /* One story at a time: {storyId, status: loading|ready|error, list, error, confirmed: {liked, count}, liked, count (shown),
     inflight, seq, failure: kind|null, open} */
  let state = null, page = null, root = null, ui = null, trigger = null;
  const cleanups = new Set();  // what an open list holds on the document: reset() lets it go

  const FAILURES = {
    network: 'Brak sieci — polubienie nie zostało zmienione.',
    rate: 'Zbyt wiele zapisów. Spróbuj ponownie za chwilę.',
    forbidden: 'Nie udało się zmienić polubienia — brak uprawnień.',
    not_linked: 'Twoje konto nie jest powiązane z kartą w drzewie — polubienie nie zostało zmienione.',
    gone: 'Ta historia już nie istnieje.',
    server: 'Serwer nie odpowiada — polubienie nie zostało zmienione.'
  };
  function failureKind(error) {
    switch (error?.type) {
      case 'network': return 'network';
      case 'rate': return 'rate';
      case 'auth': return 'forbidden';
      case 'forbidden': return error.code === 'not_linked' ? 'not_linked' : 'forbidden';
      case 'notfound': return 'gone';
      default: return 'server';
    }
  }

  /* ---- what is shown ---- */
  const named = () => state.list.filter(item => item.personId && page.nameOf?.(item.personId));
  function lineText() {
    const names = named().slice(0, 2).map(item => page.nameOf(item.personId));
    const rest = state.confirmed.count - names.length;
    if (!names.length) {
      if (rest <= 0) return '';
      return rest === 1 ? t('Członek rodziny') : `${rest} ${t(`liker.anon.${form(rest)}`)}`;
    }
    if (rest <= 0) return names.length === 1 ? names[0] : `${names[0]} ${t('likers.and')} ${names[1]}`;
    return names.length === 1 ? t('{a} i jeszcze {n}', {a: names[0], n: rest}) : t('{a}, {b} i jeszcze {n}', {a: names[0], b: names[1], n: rest});
  }
  function paintButton() {
    const like = ui?.like;
    if (!like || !like.isConnected) return;
    like.setAttribute('aria-pressed', state.liked ? 'true' : 'false');
    like.classList.toggle('on', state.liked);
    like.setAttribute('aria-label', `${t('Lubię to')}: ${countLabel(state.count)}`);
    like.dataset.count = String(state.count);
    like.replaceChildren(heart(state.liked), authored(make('span', 'story-like-text', `${t('Lubię to')} · ${state.count}`)));
  }
  function paint() {
    if (!root || !state) return;
    paintButton();
    const fixed = root.querySelector('.like-static');
    fixed.replaceChildren(heart(state.liked), authored(make('span', 'story-count-number', String(state.count))), make('span', 'sr-only', countLabel(state.count)));
    fixed.dataset.count = String(state.count);
    root.setAttribute('aria-busy', state.status === 'loading' ? 'true' : 'false');
    const line = root.querySelector('.likers-btn');
    const text = state.status === 'ready' ? lineText() : '';
    line.hidden = !text;
    if (text) {
      line.replaceChildren(authored(make('span', 'likers-text', text)));
      line.setAttribute('aria-label', `${text}. ${t('Pokaż, kto polubił')}`);
    }
    const message = root.querySelector('.likes-error');
    message.replaceChildren();
    if (state.failure) message.append(make('span', '', t(FAILURES[state.failure] || FAILURES.server)));
    else if (state.status === 'error') {
      message.append(make('span', '', t(state.error?.type === 'network' ? 'Brak sieci — polubienia nie zostały wczytane.' : 'Nie udało się wczytać polubień. Spróbuj ponownie.')));
      const retry = button('likes-retry', t('Spróbuj ponownie'));
      retry.addEventListener('click', () => { load(); line.focus({preventScroll: true}); });
      message.append(' ', retry);
    }
    if (!text || state.status !== 'ready') closeList(false);
    else if (state.open) fillList();
  }

  /* ---- the list of the likers ---- */
  function fillList() {
    const box = root?.querySelector('.likers');
    if (!box) return;
    box.hidden = false;
    box.setAttribute('aria-label', t('Polubienia ({value})', {value: state.confirmed.count}));
    const head = make('div', 'likers-head', t('Polubienia ({value})', {value: state.confirmed.count}));
    const close = button('likers-close', '×');
    close.setAttribute('aria-label', t('Zamknij'));
    close.addEventListener('click', () => closeList(true));
    head.append(close);
    const list = make('ul', 'likers-list');
    for (const item of state.list) {
      const entry = make('li');
      entry.append(page.miniCard(item.personId && page.nameOf?.(item.personId) ? item.personId : null));
      list.append(entry);
    }
    box.replaceChildren(head, list);
    ui.close = close;
  }
  function openList() {
    if (!root || state.open || !lineText()) return;
    state.open = true;
    trigger = root.querySelector('.likers-btn');
    trigger.setAttribute('aria-expanded', 'true');
    fillList();
    const swallow = event => {
      if (event.key !== 'Escape') return;
      event.preventDefault(); event.stopPropagation();  // in the full story Escape goes back: here it closes the list only
      page?.escapeHandled?.();
      closeList(true);
    };
    const outside = event => {
      const box = root?.querySelector('.likers');
      if (box?.contains(event.target) || trigger?.contains(event.target)) return;
      const line = root?.querySelector('.likers-btn');
      closeList(false);
      // a press on something that takes the focus keeps it there; a press on a plain area gives the focus back to the line
      // (after the press has moved the focus itself)
      if (event.target.closest?.('a[href], button, input, select, textarea, summary, [contenteditable], [tabindex]:not([tabindex="-1"])')) return;
      setTimeout(() => { if (line?.isConnected && !line.hidden) line.focus({preventScroll: true}); });
    };
    document.addEventListener('keydown', swallow, true);
    document.addEventListener('pointerdown', outside, true);
    const release = () => { document.removeEventListener('keydown', swallow, true); document.removeEventListener('pointerdown', outside, true); };
    ui.release = release; cleanups.add(release);
    ui.close?.focus({preventScroll: true});
  }
  function closeList(back) {
    if (ui?.release) { ui.release(); cleanups.delete(ui.release); ui.release = null; }
    if (state) state.open = false;
    const box = root?.querySelector('.likers');
    if (box) { box.hidden = true; box.replaceChildren(); }
    const line = root?.querySelector('.likers-btn');
    line?.setAttribute('aria-expanded', 'false');
    if (back && line && !line.hidden) line.focus({preventScroll: true});
  }

  /* ---- reading ---- */
  function mine(list) {  // the entry of the card of this account is in the list exactly when the story is liked
    const person = page?.myPersonId?.();
    if (!person) return list;
    if (!state.confirmed.liked) return list.filter(item => item.personId !== person);
    return list.some(item => item.personId === person) ? list : [...list, {personId: person, createdAt: new Date().toISOString()}];
  }
  function load() {
    const current = state;
    current.status = 'loading'; current.error = null;
    paint();
    Promise.resolve().then(() => page.likes.list(current.storyId)).then(answer => {
      if (state !== current) return;
      current.status = 'ready';
      if (!current.inflight && current.liked === current.confirmed.liked) {  // no press of this account is pending: the server's state is the state
        current.confirmed = {liked: answer.likedByMe, count: answer.likeCount};
        current.liked = answer.likedByMe; current.count = answer.likeCount;
      }
      current.list = answer.likes;
      current.list = mine(current.list);
      paint();
      page.likeState?.(current.storyId, {likeCount: current.confirmed.count, likedByMe: current.confirmed.liked});
    }, error => {
      if (state !== current || error?.stale) return;
      if (error?.type === 'notfound') page.storyGone?.(current.storyId);
      current.status = 'error'; current.error = error;
      paint();
    });
  }

  /* ---- writing ---- */
  function press() {
    const current = state;
    if (!current) return;
    current.failure = null;
    current.liked = !current.liked;
    current.count = current.confirmed.count + (current.liked ? 1 : 0) - (current.confirmed.liked ? 1 : 0);
    paint();
    pump();
  }
  async function pump() {
    const current = state;
    if (!current || current.inflight || current.liked === current.confirmed.liked) return;
    const want = current.liked, seq = ++current.seq;
    current.inflight = true;
    let answer;
    try { answer = await (want ? page.likes.put(current.storyId) : page.likes.remove(current.storyId)); }
    catch (error) {
      current.inflight = false;  // always, a stale answer too
      if (state !== current || error?.stale) return;
      current.liked = current.confirmed.liked; current.count = current.confirmed.count;  // back to what the server last said
      const kind = failureKind(error);
      current.failure = kind;
      if (kind === 'gone') page.storyGone?.(current.storyId);
      paint();
      return;
    }
    if (state !== current || seq !== current.seq) return;
    current.inflight = false;
    current.confirmed = {liked: answer.likedByMe, count: answer.likeCount};
    current.list = mine(current.list);
    if (current.liked === current.confirmed.liked) current.count = answer.likeCount;  // settled: the number of the server
    else current.count = answer.likeCount + (current.liked ? 1 : 0) - (current.confirmed.liked ? 1 : 0);
    paint();
    page.likeState?.(current.storyId, {likeCount: answer.likeCount, likedByMe: answer.likedByMe});
    if (current.liked !== current.confirmed.liked) pump();  // pressed again while the answer was on its way
  }

  /* ---- the block and the button ---- */
  function section(story, next) {
    page = next;
    if (!state || state.storyId !== story.id) {
      const liked = story.likedByMe === true, count = story.likeCount ?? 0;
      state = {storyId: story.id, status: 'loading', list: [], error: null, confirmed: {liked, count}, liked, count, inflight: false, seq: 0, failure: null, open: false};
      root = null; ui = null;
    }
    const element = make('div', 'story-likes');
    const slot = make('div', 'story-write-slot story-likes-slot');
    slot.dataset.writeSlot = 'story-actions';
    slot.hidden = true;
    const fixed = make('span', 'story-count story-count-likes like-static');
    const line = button('likers-btn');
    line.hidden = true; line.setAttribute('aria-expanded', 'false'); line.setAttribute('aria-haspopup', 'dialog');
    line.addEventListener('click', () => (state.open ? closeList(true) : openList()));
    const box = make('div', 'likers');
    box.setAttribute('role', 'dialog'); box.hidden = true;
    const message = make('p', 'likes-error');
    message.setAttribute('role', 'alert');  // a live region that stays rendered: it is filled when there is something to say
    element.append(slot, fixed, line, box, message);
    if (ui?.release) { ui.release(); cleanups.delete(ui.release); }
    root = element;
    ui = {like: null, close: null, release: null};
    state.open = false;
    const first = state.status === 'loading' && !state.started;
    if (first) { state.started = true; load(); } else paint();
    return authored(element);
  }
  function makeButton() {
    const like = button('story-like');
    like.addEventListener('click', press);
    if (ui) ui.like = like;
    queueMicrotask(paintButton);
    return like;
  }
  function reset() {
    for (const release of [...cleanups]) release();
    cleanups.clear();
    state = null; page = null; root = null; ui = null; trigger = null;
  }

  return {section, button: makeButton, countLabel, heart, reset};
})();
