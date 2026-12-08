/* The self-link of a family member (STORY-031, design-rules «Аккаунт не связан с карточкой»): an account of the family
   mode that is not linked to a card reads everything, but in the places of writing (the add button of the stories,
   the like button, the comment form — screens of STORY-032/033/037/038; in this story the place of the stories in
   Details) it sees the notice and the button «To ja — wybierz kartę». The button opens the choice of the card: a search
   of the tree as «Znajdź osobę» (name, years, the colour band of the branch), then the mini card of the chosen person
   with «Tak, to ja» and «Anuluj». Cancel, × and Escape save nothing and give the focus back to the button. The link is
   saved by the server at once (POST /me/link through the page); there is no way to change or remove it here.

   GenealogySelfLink.bind({find, link, focusAfter})  the page of the family mode: find(query) → [{view, detail}] (views
                     of GenealogyMiniCard), link(personId) → promise of the account (rejects with SourceError),
                     focusAfter() — where the focus goes when no button «To ja…» is left (after a successful link)
   GenealogySelfLink.notice()     the notice with the button (an element), for a place of writing
   GenealogySelfLink.refresh()    the language changed: the open dialog draws its cards again
   GenealogySelfLink.unbind()     the page left the family mode: the dialog is removed, nothing is kept

   The dialog exists only while it is open (a guest never has it); its texts are Polish and translated by
   GenealogyI18n.dom; names and years are in the language of the moment (data-i18n-ignore of the mini card). */
window.GenealogySelfLink = (() => {
  const NOTICE = 'Twoje konto nie jest jeszcze powiązane z kartą w drzewie. Wskaż siebie, aby pisać historie, komentować i dawać polubienia.';
  const BUTTON = 'To ja — wybierz kartę';
  const TAKEN = 'Ta karta jest już powiązana z innym kontem — skontaktuj się z właścicielem drzewa';
  const NETWORK = 'Brak sieci — powiązanie nie zostało zapisane.';
  const FAILED = 'Nie udało się zapisać powiązania. Spróbuj ponownie.';
  const GONE = 'Tej karty nie można teraz wybrać — mogła zostać usunięta z drzewa. Wybierz inną kartę albo odśwież stronę.';
  const RATE = 'Zbyt wiele prób. Poczekaj chwilę i spróbuj ponownie.';
  const MORE = 'Pokazano pierwsze wyniki — doprecyzuj wyszukiwanie.';
  const MAX_RESULTS = 30;
  let page = null, dialog = null, opener = null, chosen = null, busy = false, token = 0;
  const i18n = () => window.GenealogyI18n;
  const translate = element => { i18n()?.dom(element); return element; };
  const make = (tag, props = {}, ...children) => { const element = Object.assign(document.createElement(tag), props); element.append(...children); return element; };
  const part = name => dialog?.querySelector(`[data-part="${name}"]`);

  function notice() {
    const box = make('div', {className: 'note-link self-link-notice'});
    box.setAttribute('role', 'note');
    const button = make('button', {type: 'button', className: 'self-link-open', textContent: BUTTON});
    button.addEventListener('click', () => open(button));
    box.append(make('p', {textContent: NOTICE}), button);
    return translate(box);
  }

  function build() {
    const element = make('dialog', {className: 'self-link-dialog', id: 'self-link-dialog'});
    element.setAttribute('aria-labelledby', 'self-link-title');
    element.innerHTML = `<header class="mobile-dialog-header"><h2 id="self-link-title">Wybierz swoją kartę</h2><button class="icon-button" type="button" data-part="close" aria-label="Zamknij wybór karty">×</button></header>
      <p class="self-link-error" data-part="error" role="alert" hidden></p>
      <div class="self-link-step" data-part="search"><label for="self-link-query">Znajdź siebie w drzewie</label>
        <input id="self-link-query" data-part="query" type="search" autocomplete="off" aria-describedby="self-link-hint" aria-controls="self-link-results">
        <p id="self-link-hint" class="self-link-hint">Wpisz imię, nazwisko lub rok urodzenia.</p>
        <ul id="self-link-results" class="self-link-results" data-part="results" aria-label="Wyniki wyszukiwania"></ul></div>
      <div class="self-link-step" data-part="confirm" hidden><h3 data-part="question" tabindex="-1">Czy to Ty?</h3><div class="self-link-card" data-part="card"></div>
        <p class="self-link-hint">Konto zostanie od razu powiązane z tą kartą. Zmienić lub usunąć powiązanie może tylko właściciel drzewa.</p>
        <div class="self-link-actions"><button type="button" data-part="cancel">Anuluj</button><button type="button" class="primary" data-part="save">Tak, to ja</button></div></div>`;
    element.addEventListener('cancel', event => { if (busy) event.preventDefault(); });  // Escape while the server answers: the answer decides
    element.addEventListener('close', closed);
    element.addEventListener('click', event => {  // a press on the backdrop closes, as in the other dialogs of the page
      if (event.target !== element || busy) return;
      const r = element.getBoundingClientRect();
      if (event.clientX < r.left || event.clientX > r.right || event.clientY < r.top || event.clientY > r.bottom) element.close();
    });
    element.querySelector('[data-part="close"]').addEventListener('click', () => { if (!busy) element.close(); });
    element.querySelector('[data-part="cancel"]').addEventListener('click', () => { if (!busy) element.close(); });
    element.querySelector('[data-part="save"]').addEventListener('click', save);
    const query = element.querySelector('[data-part="query"]');
    query.addEventListener('input', () => search());
    query.addEventListener('keydown', event => {
      if (event.key === 'Escape') { event.preventDefault(); if (!busy) element.close(); return; }  // a search field would only clear itself
      if (event.key === 'ArrowDown') { event.preventDefault(); part('results')?.querySelector('button')?.focus(); }
      if (event.key === 'Enter') { event.preventDefault(); part('results')?.querySelector('button')?.click(); }
    });
    element.querySelector('[data-part="results"]').addEventListener('keydown', event => {
      if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
      event.preventDefault();
      const buttons = [...part('results').querySelectorAll('button')], at = buttons.indexOf(document.activeElement);
      if (event.key === 'ArrowUp' && at <= 0) { part('query').focus(); return; }
      buttons[Math.min(buttons.length - 1, at + (event.key === 'ArrowDown' ? 1 : -1))]?.focus();
    });
    return element;
  }

  function open(button) {
    if (!page || dialog) return;
    opener = button; chosen = null; busy = false;
    dialog = build();
    document.body.append(dialog);
    translate(dialog);
    dialog.showModal();
    part('query').focus();
  }

  function error(text) {
    const box = part('error');
    if (!box) return;
    box.hidden = !text;
    box.textContent = text || '';
    if (text) translate(box);
  }

  function search() {
    const results = part('results'), query = part('query')?.value.trim() || '';
    if (!results) return;
    results.replaceChildren();
    if (!query || !page) return;
    const all = page.find(query), found = all.slice(0, MAX_RESULTS);
    if (!found.length) { results.append(translate(make('li', {className: 'no-results', textContent: 'Nie znaleziono osoby.'}))); return; }
    for (const {view, detail} of found) {
      const card = window.GenealogyMiniCard.render(view, {label: 'Wybierz: {value}', detail, onOpen: () => choose({view, detail})});
      results.append(make('li', {}, card));
    }
    if (all.length > found.length) results.append(translate(make('li', {className: 'no-results self-link-more', textContent: MORE})));
  }

  function choose(item) {
    chosen = item;
    error('');
    part('search').hidden = true;
    part('confirm').hidden = false;
    showCard();
    const save = part('save');
    save.textContent = 'Tak, to ja'; translate(save);
    part('question').focus();
  }
  function showCard() {
    if (!chosen) return;
    part('card').replaceChildren(window.GenealogyMiniCard.render(chosen.view, {detail: chosen.detail, still: true}));
  }
  function backToSearch() {
    chosen = null;
    part('confirm').hidden = true;
    part('search').hidden = false;
    search();
    part('query').focus();
  }

  async function save() {
    if (busy || !chosen || !page) return;
    busy = true;
    const mine = ++token, button = part('save');
    button.disabled = true; part('cancel').disabled = true; part('close').disabled = true;
    button.textContent = 'Zapisuję…'; translate(button);
    error('');
    let failure = null;
    try { await page.link(chosen.view.personId); } catch (caught) { failure = caught || new Error('failed'); }
    if (mine !== token || !dialog) return;  // the dialog was closed meanwhile (sign-out): nothing of it is shown again
    busy = false;
    button.disabled = false; part('cancel').disabled = false; part('close').disabled = false;
    if (!failure) { dialog.close(); return; }
    if (failure.stale || failure.type === 'auth' || failure.type === 'forbidden') { dialog.close(); return; }  // the page ends the session
    if (failure.type === 'conflict' && failure.code === 'already_linked') { dialog.close(); return; }  // the page asks who the account is now
    if (failure.type === 'conflict') { backToSearch(); error(TAKEN); return; }  // the card of another account: choose another one
    if (failure.type === 'notfound') { backToSearch(); error(GONE); return; }  // the person left the tree or the self-link is off: no retry of this card (the page asks /me again)
    button.textContent = 'Spróbuj ponownie'; translate(button);
    error(failure.type === 'network' ? NETWORK : failure.type === 'rate' ? RATE : FAILED);
  }

  function closed() {
    const element = dialog, back = opener;
    token++; dialog = null; opener = null; chosen = null; busy = false;
    element?.remove();
    // The button that opened the dialog, or — when Details were drawn again meanwhile (language, new data) — the button
    // of the same place now; only when no such button is left, the page decides.
    const button = back?.isConnected ? back : document.querySelector('.self-link-open');
    if (button) button.focus();
    else page?.focusAfter?.();
  }

  return {
    notice,
    bind(next) { page = next; },
    refresh() {
      if (!dialog) return;
      if (!part('search').hidden) search();
      else if (chosen) { const view = page?.view?.(chosen.view.personId); if (view) chosen = {...chosen, view}; showCard(); }
    },
    unbind() {
      page = null;
      if (dialog) {  // at once, not at the (asynchronous) close event: nothing of the choice stays for the next account
        const element = dialog;
        element.removeEventListener('close', closed);
        token++; dialog = null; opener = null; chosen = null; busy = false;
        element.close(); element.remove();
      }
      document.querySelectorAll('.self-link-notice,.self-link-dialog').forEach(element => element.remove());
    },
    get isOpen() { return !!dialog; }
  };
})();
