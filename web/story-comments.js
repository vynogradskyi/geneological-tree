/* Comments on a family story (STORY-037, design-rules «Комментарии», «Состояния», «Аккаунт не связан с карточкой»): the list
   and the form under a full story, in the place of the reactions. A flat list, the oldest first; every comment has the mini
   card of its author (the caption «Członek rodziny» without a card, a portrait or a link when the author has no card in the
   tree), the date, the text and «ty» on one's own. No edit and no reply: «Usuń» only (the author's own, an admin's any: the
   server says which with canDelete), asked in the comment itself (inline, no new dialog).

   The text of a comment is the author's: it is never translated (data-i18n-ignore, lang = the language it was written in)
   and never read as HTML — it goes in through textContent; line breaks are kept by CSS (pre-wrap) and long words wrap.
   The captions are written through GenealogyI18n.t in the language of the moment: the page draws the screen again on a
   change of language, and the section comes back from the state kept here.

   What is kept, and where: the list, the count, the text typed in the field and the id of the attempt to send live in this
   module only, in memory, while the story is open (reset() when it is left, at a sign-out, another account, a lost right):
   nothing goes to localStorage, sessionStorage, IndexedDB or the Cache Storage, and no property of window holds a comment.
   The list is read once per opening of the story and never cached.

   Sending: the id of a comment is made once per attempt and reused by «Spróbuj ponownie» until the text changes (the server
   answers a repeat of the same comment with 200, no duplicate). The comment appears in the list only after the answer of the
   server, and the count comes from it. A failure keeps the text in the field and says what happened.

   GenealogyStoryComments.section(story, page)   the <section> with the heading «Komentarze (N)», the list and the place of the form
                                          [data-write-slot="comment-form"]: the page fills it with the form of a linked account (an unlinked
                                          one has the one notice in the place of the heart, STORY-038) and a guest never gets here
   GenealogyStoryComments.form()           the form (an element) for the place; the text typed so far comes back with it
   GenealogyStoryComments.countLabel(n)    «3 komentarze», the accessible name of the counter of a row
   GenealogyStoryComments.reset()          the story was left: nothing is kept
   page: {miniCard(personId|null) → element, nameOf(personId) → name | null (for the accessible name of «Usuń»), language() → 'pl'|'ru'|'en'|'uk', escapeHandled(), storyGone(storyId),
          commentCount(storyId, count) (the count the server gave: the rows and the cards follow),
          comments: {list(storyId) → Promise<[comment]>, create(storyId, request) → Promise<{comment, commentCount}>,
                     remove(storyId, commentId) → Promise<{commentCount}>} (they reject with SourceError)} */
window.GenealogyStoryComments = (() => {
  const MAX = 2000, NEAR = 1800, SKELETONS = 3;
  const i18n = () => window.GenealogyI18n;
  const write = () => window.GenealogyStoryWrite;
  const t = (key, values) => (i18n() ? i18n().t(key, values) : key.replace(/\{(\w+)\}/g, (match, name) => values?.[name] ?? match));
  const make = (tag, className, text) => {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  };
  const button = (className, text) => { const element = make('button', className, text); element.type = 'button'; return element; };
  const authored = element => { element.setAttribute('data-i18n-ignore', ''); return element; };
  const date = iso => {
    const value = new Date(iso);
    try { return new Intl.DateTimeFormat(i18n()?.language || 'pl', {day: 'numeric', month: 'long', year: 'numeric'}).format(value); }
    catch { return value.toISOString().slice(0, 10); }
  };
  function countLabel(count) {
    let form;
    try { form = new Intl.PluralRules(i18n()?.language || 'pl').select(count); } catch { form = count === 1 ? 'one' : 'other'; }
    return `${count} ${t(`comment.${form}`)}`;
  }

  /* One story at a time: {storyId, status: loading|ready|error, list, error, count, draft, pending: {id, language, body}|null,
     sending, failure: kind|null, field: 'required'|'tooLong'|'invalid'|null, token} */
  let state = null, page = null, root = null, ui = null, viewport = null;
  const cleanups = new Set();  // what a busy delete holds on the document (the Escape catcher): reset() lets it go

  const FAILURES = {
    network: 'Brak sieci — komentarz nie został wysłany. Tekst został w polu.',
    rate: 'Zbyt wiele zapisów. Spróbuj ponownie za chwilę.',
    forbidden: 'Nie udało się wysłać komentarza — brak uprawnień. Tekst został w polu.',
    not_linked: 'Twoje konto nie jest powiązane z kartą w drzewie — komentarz nie został wysłany.',
    gone: 'Ta historia już nie istnieje.',
    comments_limit: 'Ta historia ma już maksymalną liczbę komentarzy (200).',
    exists: 'Nie udało się zapisać komentarza. Spróbuj wysłać go jeszcze raz. Tekst został w polu.',
    server: 'Serwer nie odpowiada — komentarz nie został wysłany. Tekst został w polu.'
  };
  const FIELD = {
    required: 'Napisz komentarz, zanim go wyślesz.',
    tooLong: 'Komentarz jest za długi: najwyżej {value} znaków.',
    invalid: 'Komentarz zawiera niedozwolone znaki.'
  };
  const failureKind = error => {
    const {kind, field} = write().failure(error);
    if (kind === 'field') return field === 'text' && error?.type === 'toolarge' ? 'tooLong' : 'invalid';
    if (['network', 'rate', 'forbidden', 'not_linked', 'gone', 'comments_limit', 'auth'].includes(kind)) return kind;
    if (kind === 'comment_exists') return 'exists';  // the id is taken by another comment: the next try gets a new id
    return 'server';  // 5xx, unknown: the generic line
  };

  function skeleton() {
    const box = make('div', 'comment-skeletons');
    box.setAttribute('aria-hidden', 'true');
    for (let index = 0; index < SKELETONS; index++) {
      const item = make('div', 'comment-skeleton');
      item.append(make('span', 'skeleton-line comment-skeleton-meta'), make('span', 'skeleton-line comment-skeleton-text'), make('span', 'skeleton-line comment-skeleton-text short'));
      box.append(item);
    }
    return box;
  }

  /* ---- the list ---- */
  function authorName(comment) {
    return (comment.authorPersonId && page.nameOf?.(comment.authorPersonId)) || '';
  }
  function row(comment) {
    const item = make('li', 'comment');
    item.dataset.commentId = comment.id;
    const head = make('div', 'comment-head');
    const when = make('time', 'comment-date', date(comment.createdAt));
    when.dateTime = comment.createdAt;
    head.append(page.miniCard(comment.authorPersonId));  // null: «Członek rodziny» in --muted, no card, no portrait, no link
    if (comment.mine) head.append(make('span', 'comment-you', t('ty')));
    head.append(when);
    const text = authored(make('p', 'comment-text', comment.body));
    text.lang = comment.language;
    item.append(head, text);
    if (comment.canDelete) {
      const remove = button('comment-delete', t('Usuń'));
      remove.dataset.act = 'delete';
      remove.setAttribute('aria-label', t('Usuń komentarz: {value}', {value: [authorName(comment) || t('Członek rodziny'), date(comment.createdAt)].join(', ')}));
      head.append(remove);
      const status = make('p', 'comment-delete-error');
      status.setAttribute('role', 'alert'); status.hidden = true;
      const confirm = make('div', 'comment-confirm');
      confirm.setAttribute('role', 'alertdialog'); confirm.hidden = true;
      item.append(status, confirm);
      attachDelete(item, comment, remove, status, confirm);
    }
    return item;
  }

  /* «Usuń» asks first, in the comment itself: the delete is complete and cannot be undone. Escape cancels (the panel does not
     go back), the focus returns to «Usuń»; while the server answers nothing can be pressed twice. */
  function attachDelete(item, comment, remove, status, confirm) {
    const current = state;
    let busy = false;
    /* While the server answers nothing may close the panel under the delete: Escape is taken (the buttons are disabled, the
       focus may be anywhere, so the key is caught on the document before the panel sees it). */
    const release = () => document.removeEventListener('keydown', swallow, true);
    const swallow = event => { if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); page?.escapeHandled?.(); } };
    const lock = on => {
      busy = on; remove.disabled = on;
      if (on) { item.dataset.busy = 'true'; cleanups.add(release); } else { delete item.dataset.busy; cleanups.delete(release); }
      for (const each of confirm.querySelectorAll('button')) each.disabled = on;
      if (on) document.addEventListener('keydown', swallow, true); else release();
    };
    const failureLine = kind => ({
      network: t('Brak sieci — komentarz nie został usunięty.'),
      rate: t('Zbyt wiele zapisów. Spróbuj ponownie za chwilę.'),
      forbidden: t('Nie masz prawa usunąć tego komentarza.')
    }[kind] || t('Serwer nie odpowiada — komentarz nie został usunięty.'));
    function close(back = true) {
      confirm.hidden = true; confirm.replaceChildren();
      if (back) remove.focus();
    }
    function ask() {
      status.hidden = true; status.replaceChildren();
      const id = `comment-delete-${comment.id}`;
      const keep = button('comment-confirm-safe', t('Anuluj')), go = button('comment-confirm-danger', t('Usuń komentarz'));
      keep.addEventListener('click', () => close());
      go.addEventListener('click', () => run());
      const question = make('p', '', t('Usunąć komentarz? Nie będzie można go przywrócić.'));
      question.id = id;
      confirm.setAttribute('aria-labelledby', id);
      const actions = make('div', 'comment-confirm-actions');
      actions.append(go, keep);
      confirm.replaceChildren(question, actions);
      confirm.hidden = false;
      confirm.onkeydown = event => { if (event.key === 'Escape' && !busy) { event.preventDefault(); page.escapeHandled?.(); close(); } };
      keep.focus();
    }
    async function run() {
      if (busy) return;
      status.hidden = true;
      lock(true);
      let answer;
      try { answer = await page.comments.remove(current.storyId, comment.id); }
      catch (error) {
        release(); cleanups.delete(release);
        if (state !== current || error?.stale) return;  // the story was left (sign-out, another account): nothing to show
        const {kind} = write().failure(error);
        if (kind === 'comment_gone') { removed(current, comment.id, null); return; }  // gone already: the same as deleted
        if (kind === 'gone') { page.storyGone?.(current.storyId); return; }
        if (!item.isConnected) return;
        lock(false);
        status.replaceChildren(make('span', '', failureLine(kind === 'auth' ? 'forbidden' : kind === 'network' || kind === 'rate' || kind === 'forbidden' ? kind : 'server')));
        if (kind !== 'forbidden') {
          const again = button('comment-retry', t('Spróbuj ponownie'));
          again.addEventListener('click', () => run());
          status.append(' ', again);
        }
        status.hidden = false;
        (status.querySelector('button') || remove).focus();
        return;
      }
      release(); cleanups.delete(release);
      if (state === current) removed(current, comment.id, answer.commentCount);
    }
    remove.addEventListener('click', () => { if (!busy) ask(); });
  }
  function removed(current, id, count) {
    current.list = current.list.filter(item => item.id !== id);
    current.count = count ?? current.list.length;
    paint();
    announce(t('Komentarz usunięty.'));
    page.commentCount?.(current.storyId, current.count);
    const heading = root?.querySelector('.comments-title');
    if (heading) { heading.tabIndex = -1; heading.focus({preventScroll: true}); }
  }
  const announce = text => { const live = root?.querySelector('.comments-live'); if (live) { live.textContent = ''; setTimeout(() => { live.textContent = text; }, 30); } };

  /* ---- the section ---- */
  function paint() {
    if (!root) return;
    root.querySelector('.comments-title').textContent = t('Komentarze ({value})', {value: state.count});
    const body = root.querySelector('.comments-body');
    root.setAttribute('aria-busy', state.status === 'loading' ? 'true' : 'false');
    if (state.status === 'loading') {
      body.replaceChildren(make('p', 'sr-only', t('Wczytuję komentarze…')), skeleton());
    } else if (state.status === 'error') {
      const box = make('div', 'comments-error');
      box.setAttribute('role', 'alert');
      const kind = state.error?.type === 'notfound' ? 'gone' : state.error?.type === 'network' ? 'network' : state.error?.type === 'rate' ? 'rate' : 'server';
      const lines = {gone: 'Ta historia już nie istnieje.', network: 'Brak sieci — komentarze nie zostały wczytane.', rate: 'Zbyt wiele zapytań. Spróbuj ponownie za chwilę.', server: 'Nie udało się wczytać komentarzy. Spróbuj ponownie.'};
      box.append(make('p', '', t(lines[kind])));
      if (kind !== 'gone') {
        const retry = button('comments-retry', t('Spróbuj ponownie'));
        retry.addEventListener('click', () => { load(); const heading = root.querySelector('.comments-title'); heading.tabIndex = -1; heading.focus({preventScroll: true}); });
        box.append(retry);
      }
      body.replaceChildren(box);
    } else if (!state.list.length) {
      body.replaceChildren(make('p', 'comments-empty', t('Nie ma jeszcze komentarzy.')));
    } else {
      /* A row is made once and kept: an open confirmation, a failed delete and the focus survive a repaint of the list. */
      const focused = document.activeElement;
      const list = make('ul', 'comment-list');
      list.append(...state.list.map(comment => { let item = state.rows.get(comment.id); if (!item) { item = row(comment); state.rows.set(comment.id, item); } return item; }));
      for (const id of [...state.rows.keys()]) if (!state.list.some(comment => comment.id === id)) state.rows.delete(id);
      body.replaceChildren(list);
      if (focused && focused !== document.body && list.contains(focused)) focused.focus({preventScroll: true});
    }
    syncForm();
  }
  function load() {
    const current = state;
    current.status = 'loading'; current.error = null; current.rows.clear();
    paint();
    Promise.resolve().then(() => page.comments.list(current.storyId)).then(list => {
      if (state !== current) return;
      current.status = 'ready'; current.list = list; current.count = list.length;
      paint();
      page.commentCount?.(current.storyId, current.count);
    }, error => {
      if (state !== current || error?.stale) return;
      if (error?.type === 'notfound') page.storyGone?.(current.storyId);
      current.status = 'error'; current.error = error;
      paint();
    });
  }

  function section(story, next) {
    page = next;
    if (!state || state.storyId !== story.id) {
      state = {storyId: story.id, status: 'loading', list: [], error: null, count: story.commentCount ?? 0, rows: new Map(), draft: '', pending: null, sending: false, failure: null, field: null};
      root = null;
      ui = null;
    }
    const element = make('section', 'story-comments');
    element.setAttribute('aria-labelledby', 'comments-title');
    const title = make('h3', 'comments-title');
    title.id = 'comments-title';
    const live = make('p', 'sr-only comments-live');
    live.setAttribute('role', 'status');
    const body = make('div', 'comments-body');
    const slot = make('div', 'story-write-slot comment-form-slot');
    slot.dataset.writeSlot = 'comment-form';
    slot.hidden = true;
    element.append(title, live, body, slot);
    root = element;
    for (const [id, item] of state.rows) if (item.dataset.busy !== 'true') state.rows.delete(id);  // drawn again (another language): the rows are made again, a row under a delete in flight is kept
    const first = state.status === 'loading' && !state.started;
    if (first) { state.started = true; load(); } else paint();
    return authored(element);
  }

  /* ---- the form ---- */
  const normalized = () => write().normalizeComment(state.draft);
  const stepOf = length => length < NEAR ? 0 : length < 1900 ? 1 : length < MAX ? 2 : length === MAX ? 3 : 4;
  function counterText() { return t('Znaków: {value} z {max}', {value: [...state.draft].length, max: MAX}); }
  function syncForm() {
    if (!state || !ui) return;  // the form of the moment, attached or not yet: a new one must show the state it is built from
    const length = [...state.draft].length;
    const field = state.field;
    ui.error.hidden = !field;
    const message = field ? t(FIELD[field], {value: MAX}) : '';
    if (ui.error.textContent !== message) ui.error.textContent = message;
    ui.textarea.setAttribute('aria-invalid', field ? 'true' : 'false');
    ui.counter.hidden = length < NEAR;
    ui.counter.textContent = length < NEAR ? '' : counterText();
    const step = stepOf(length);  // said aloud only on a change of step
    if (step !== ui.step) { if (step > 0) { ui.limit.textContent = ''; setTimeout(() => { if (ui?.limit && ui.step === step) ui.limit.textContent = counterText(); }, 30); } else ui.limit.textContent = ''; ui.step = step; }
    ui.counter.classList.toggle('over', length > MAX);
    ui.textarea.readOnly = state.sending;
    ui.send.disabled = state.sending || state.status !== 'ready';
    ui.element.setAttribute('aria-busy', state.sending ? 'true' : 'false');
    ui.send.textContent = state.sending ? t('Wysyłam…') : t('Wyślij');
    const shown = `${state.failure || ''}|${state.sending}`;
    if (ui.shown !== shown) {  // the alert is rebuilt only when it changes: a keystroke must not make a reader say it again
      ui.shown = shown;
      paintFailure();
    }
  }
  function paintFailure() {
    ui.failure.hidden = !state.failure;
    ui.failure.replaceChildren();
    if (state.failure) {
      ui.failure.append(make('span', '', t(FAILURES[state.failure] || FAILURES.server)));
      if (!['comments_limit', 'gone', 'not_linked'].includes(state.failure)) {
        const again = button('comment-retry', t('Spróbuj ponownie'));
        again.disabled = state.sending;
        again.addEventListener('click', () => submit());
        ui.failure.append(' ', again);
      }
    }
  }
  function form() {
    const element = make('form', 'comment-form');
    element.noValidate = true;
    const label = make('label', 'comment-label', t('Komentarz'));
    label.htmlFor = 'comment-text';
    const textarea = make('textarea', 'comment-input');
    textarea.id = 'comment-text'; textarea.rows = 3; textarea.autocomplete = 'off';
    textarea.setAttribute('data-i18n-ignore', '');
    textarea.value = state?.draft || '';
    textarea.placeholder = t('Napisz komentarz…');
    textarea.setAttribute('aria-describedby', 'comment-hint comment-error comment-counter');
    const error = make('p', 'comment-field-error');
    error.id = 'comment-error'; error.setAttribute('role', 'alert'); error.hidden = true;
    const counter = make('span', 'comment-counter');
    counter.id = 'comment-counter'; counter.hidden = true;
    const limit = make('span', 'sr-only comment-limit-live');  // the spoken counter: only at 1800, 1900, 2000 and over, not on every key
    limit.setAttribute('role', 'status');
    const hint = make('span', 'comment-hint', t('Zobaczą go wszyscy członkowie rodziny. Po wysłaniu nie można go zmienić.'));
    hint.id = 'comment-hint';
    const send = button('comment-send primary', t('Wyślij'));
    send.type = 'submit';
    const failure = make('div', 'comment-failure');
    failure.setAttribute('role', 'alert'); failure.hidden = true;
    const bar = make('div', 'comment-actions');
    bar.append(hint, counter, limit, send);
    element.append(label, textarea, error, failure, bar);
    ui = {element, textarea, error, counter, limit, send, failure, shown: null, step: stepOf([...(state?.draft || '')].length)};
    textarea.addEventListener('input', () => {
      state.draft = textarea.value;
      state.field = null;
      if (state.pending && state.pending.body !== normalized()) state.pending = null;  // another text is another comment: a new id
      syncForm();
    });
    textarea.addEventListener('focus', () => setTimeout(reveal, 250));  // the keyboard of a phone is on its way up
    element.addEventListener('submit', event => { event.preventDefault(); submit(); });
    textarea.addEventListener('keydown', event => { if (event.key === 'Enter' && (event.ctrlKey || event.metaKey)) { event.preventDefault(); submit(); } });
    if (!viewport && window.visualViewport) { viewport = window.visualViewport; viewport.addEventListener('resize', reveal); }
    syncForm();
    return element;
  }
  /* A phone keyboard must not cover the field or «Wyślij»: the panel scrolls them into the visible part. */
  function reveal() {
    if (!ui?.element.isConnected || document.activeElement !== ui.textarea) return;
    ui.element.scrollIntoView({block: 'nearest', inline: 'nearest'});
  }

  async function submit() {
    const current = state;
    if (!current || current.sending || current.status !== 'ready' || !ui) return;
    const problem = write().validateComment(current.draft);
    if (problem) {
      current.field = problem; current.failure = null;
      syncForm();
      ui.textarea.focus();
      return;
    }
    const body = normalized(), language = page.language();
    if (!current.pending || current.pending.body !== body) current.pending = {id: write().newId(), language, body};  // the same text again: the same id
    current.sending = true; current.failure = null; current.field = null;
    syncForm();
    let answer;
    try { answer = await page.comments.create(current.storyId, write().commentRequest(current.pending)); }
    catch (error) {
      if (state !== current || error?.stale) return;
      current.sending = false;
      const kind = failureKind(error);
      if (kind === 'invalid' || kind === 'tooLong') current.field = kind;
      else if (kind === 'gone') { current.failure = 'gone'; page.storyGone?.(current.storyId); }
      else current.failure = kind === 'auth' ? 'forbidden' : kind;
      if (write().failure(error).kind === 'comment_exists') current.pending = null;  // another comment has this id (or text): the next try is a new one
      syncForm();
      (ui?.failure.querySelector('button') || ui?.textarea)?.focus();
      return;
    }
    if (state !== current) return;
    current.sending = false; current.pending = null; current.draft = '';
    if (!current.list.some(item => item.id === answer.comment.id)) current.list = [...current.list, answer.comment];
    current.count = answer.commentCount;
    paint();
    announce(t('Komentarz dodany.'));
    page.commentCount?.(current.storyId, current.count);
    if (ui) { ui.textarea.value = ''; syncForm(); ui.textarea.focus({preventScroll: true}); reveal(); }
  }

  function reset() {
    for (const release of [...cleanups]) release();
    cleanups.clear();
    if (viewport) { viewport.removeEventListener('resize', reveal); viewport = null; }
    state = null; page = null; root = null; ui = null;
  }

  return {section, form, countLabel, reset, MAX};
})();
