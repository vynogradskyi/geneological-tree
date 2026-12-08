/* The tab «Rodzinne historie» (STORY-036, design-rules «Вкладка «Семейные истории»»): every story of the family, newest first
   by the date of adding, in one column of cards, with a filter by people «as tags». Only the family mode with the stories on
   builds it (web/app.js creates it on the first opening and destroys it with the family page: a guest has no trace of it in
   the page and makes no request for it).

   The stories are read once per opening of the tab (all pages, GET /stories without `people`) and filtered here: a story
   stays when every person of the filter is among its participants. They live only in this object (memory of the page):
   closing the tab, a sign-out and a lost right drop them. The cards are drawn 30 at a time («Pokaż więcej»).

   The text of a story is the author's (never translated, never HTML): the cards come from web/family-stories.js. Every
   caption here is written through GenealogyI18n.t in the language of the moment; the page calls paint() when the language
   changes.

   GenealogyStoriesTab.parseHash(hash)        '#stories' | '#stories?people=ID1,ID2' → {people: [raw ids]} | null (another address)
   GenealogyStoriesTab.formatHash(people)     [] → '#stories', [ids] → '#stories?people=ID1,ID2'
   GenealogyStoriesTab.sanitize(ids, known)   the ids that are known to the tree, unique, at most MAX_FILTER (10)
   GenealogyStoriesTab.create({page}) → controller
     page: {find(query, selectedIds) → [{view, detail}] (as «Znajdź osobę»), nameOf(personId) → name | null, language(),
            load() → Promise<[story]> (all the stories, newest first), fatal(error) → true when the page dealt with the error
            (the right is gone, the stories are off), card(story, matched: Set) → element, slots() (the places of writing are
            filled by the page), filterChanged(ids) (the user changed the filter: the address follows)}
     controller: element, open(filter), setFilter(ids), filter(), paint(), find(storyId) → story | null, upsert(story),
                 drop(id), focusHeading(), focusCard(storyId), focusAdd(), destroy() */
window.GenealogyStoriesTab = (() => {
  const CHUNK = 30, MAX_FILTER = 10, MAX_RESULTS = 30;
  const PERSON = /^person_[0-9]{4,}$/;
  const i18n = () => window.GenealogyI18n;
  const t = (key, values) => (i18n() ? i18n().t(key, values) : key.replace(/\{(\w+)\}/g, (match, name) => values?.[name] ?? match));
  const make = (tag, className, text) => {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  };
  const button = (className, text) => { const element = make('button', className, text); element.type = 'button'; return element; };

  function parseHash(hash) {
    const match = /^#stories(?:\?(.*))?$/.exec(String(hash || ''));
    if (!match) return null;
    const raw = new URLSearchParams(match[1] || '').get('people') || '';
    return {people: [...new Set(raw.split(',').map(item => item.trim()).filter(item => PERSON.test(item)))]};
  }
  const formatHash = people => (people.length ? `#stories?people=${people.join(',')}` : '#stories');
  const sanitize = (ids, known) => [...new Set(ids)].filter(id => typeof id === 'string' && known(id)).slice(0, MAX_FILTER);

  function create({page}) {
    const state = {status: 'idle', list: [], error: null, filter: [], shown: CHUNK, query: '', token: 0, destroyed: false};
    const ref = {
      title: make('h2', 'stories-tab-title'), sub: make('p', 'stories-tab-sub'),
      addWrap: make('div', 'stories-add-wrap'), addSlot: make('div', 'story-write-slot stories-add-slot'), noteSlot: make('div', 'story-write-slot stories-note-slot'),
      filter: make('div', 'stories-filter'), filterLabel: make('label', 'stories-filter-label'), field: make('div', 'stories-filter-field'),
      chips: make('ul', 'stories-filter-chips'), input: make('input', 'stories-filter-input'), suggestions: make('div', 'stories-suggestions'),
      hint: make('p', 'stories-filter-hint'), result: make('p', 'stories-result'), body: make('div', 'stories-tab-body')
    };
    const uid = `stories-filter-${Math.random().toString(36).slice(2, 8)}`;
    ref.title.id = 'stories-tab-title'; ref.title.tabIndex = -1;
    ref.addSlot.dataset.writeSlot = 'tab-add'; ref.addSlot.hidden = true;
    ref.noteSlot.dataset.writeSlot = 'tab-note'; ref.noteSlot.hidden = true;
    ref.addWrap.append(ref.addSlot);
    ref.input.type = 'search'; ref.input.id = `${uid}-input`; ref.input.autocomplete = 'off';
    ref.input.setAttribute('role', 'combobox'); ref.input.setAttribute('aria-autocomplete', 'list'); ref.input.setAttribute('aria-expanded', 'false');
    ref.input.setAttribute('aria-controls', `${uid}-list`);
    ref.filterLabel.htmlFor = ref.input.id;
    ref.suggestions.id = `${uid}-list`; ref.suggestions.hidden = true;
    ref.hint.id = `${uid}-hint`;
    ref.result.setAttribute('role', 'status');
    ref.field.append(ref.chips, ref.input);
    ref.filter.append(ref.filterLabel, ref.field, ref.suggestions, ref.hint);
    const column = make('div', 'stories-column');
    column.append(make('header', 'stories-tab-head', ''), ref.noteSlot, ref.filter, ref.result, ref.body);
    const head = column.firstChild;
    const headText = make('div', 'stories-tab-heading');
    headText.append(ref.title, ref.sub);
    head.append(headText, ref.addWrap);
    const scroll = make('div', 'stories-scroll');
    scroll.append(column);
    const element = make('section', 'stories-tab');
    element.id = 'stories-tab';
    element.setAttribute('aria-labelledby', 'stories-tab-title');
    element.setAttribute('data-i18n-ignore', '');  // everything here is written in the language of the moment
    element.append(scroll);

    const name = id => page.nameOf(id);
    const matches = () => state.list.filter(story => state.filter.every(id => story.participants.some(item => item.personId === id)));
    const plural = count => { try { return new Intl.PluralRules(page.language()).select(count); } catch { return count === 1 ? 'one' : 'other'; } };
    const countText = count => `${count} ${t(`story.${plural(count)}`)}`;  // «22 historie»: the form of the language, as the summary of the tree does

    /* ---- the filter ---- */
    function paintFilter() {
      const empty = state.status === 'ready' && !state.list.length;
      ref.filter.hidden = empty;  // no story at all: no filter (it is not the «nothing found» state)
      ref.filterLabel.textContent = t('Osoby w filtrze');
      ref.input.placeholder = t('Dodaj osobę…');
      ref.input.setAttribute('aria-label', t('Dodaj osobę do filtra'));
      ref.field.setAttribute('role', 'group');
      ref.field.setAttribute('aria-label', t('Osoby w filtrze'));
      ref.input.setAttribute('aria-describedby', ref.hint.id);
      const full = state.filter.length >= MAX_FILTER;
      ref.input.disabled = full;
      ref.hint.hidden = !full;
      ref.hint.textContent = full ? t('W filtrze może być najwyżej {value} osób.', {value: MAX_FILTER}) : '';
      ref.chips.replaceChildren(...state.filter.filter(id => name(id) != null).map(id => {
        const item = make('li', 'filter-chip');
        item.dataset.personId = id;
        const text = make('span', 'filter-chip-name', name(id));
        const remove = button('filter-chip-remove', '×');
        remove.setAttribute('aria-label', t('Usuń z filtra: {value}', {value: name(id)}));
        remove.addEventListener('click', () => setFilter(state.filter.filter(other => other !== id), {user: true, focus: 'input'}));
        item.append(text, remove);
        return item;
      }));
      ref.chips.hidden = !state.filter.length;
      if (full) closeSuggestions();
    }
    function closeSuggestions({focus = false} = {}) {
      ref.suggestions.hidden = true; ref.suggestions.replaceChildren();
      ref.input.setAttribute('aria-expanded', 'false');
      if (focus) ref.input.focus();
    }
    function paintSuggestions() {
      const query = ref.input.value.trim();
      if (!query || ref.input.disabled) { closeSuggestions(); return; }
      const found = page.find(query, state.filter).filter(item => !state.filter.includes(item.view.personId));
      const box = ref.suggestions;
      box.replaceChildren();
      box.setAttribute('role', 'listbox');
      box.setAttribute('aria-label', t('Wyniki wyszukiwania'));
      if (!found.length) box.append(make('p', 'no-results', t('Nie znaleziono osoby.')));
      for (const {view, detail} of found.slice(0, MAX_RESULTS)) {
        const card = window.GenealogyMiniCard.render(view, {label: 'Dodaj do filtra: {value}', detail, onOpen: id => setFilter([...state.filter, id], {user: true, focus: 'input'})});
        const item = make('div', 'stories-suggestion');
        item.setAttribute('role', 'option');
        item.append(card);
        box.append(item);
      }
      box.hidden = false;
      ref.input.setAttribute('aria-expanded', 'true');
    }
    const suggestionButtons = () => [...ref.suggestions.querySelectorAll('button:not([disabled])')];
    ref.input.addEventListener('input', paintSuggestions);
    ref.input.addEventListener('keydown', event => {
      if (event.key === 'Escape' && !ref.suggestions.hidden) { event.preventDefault(); event.stopPropagation(); ref.input.value = ''; closeSuggestions({focus: true}); }
      else if (event.key === 'ArrowDown') { event.preventDefault(); suggestionButtons()[0]?.focus(); }
      else if (event.key === 'Enter') { event.preventDefault(); suggestionButtons()[0]?.click(); }
    });
    ref.suggestions.addEventListener('keydown', event => {
      if (event.key === 'Escape') { event.preventDefault(); event.stopPropagation(); ref.input.value = ''; closeSuggestions({focus: true}); return; }
      if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
      event.preventDefault();
      const buttons = suggestionButtons(), at = buttons.indexOf(document.activeElement);
      if (event.key === 'ArrowUp' && at <= 0) { ref.input.focus(); return; }
      buttons[Math.min(buttons.length - 1, at + (event.key === 'ArrowDown' ? 1 : -1))]?.focus();
    });
    element.addEventListener('click', event => { if (!event.target.closest('.stories-filter')) closeSuggestions(); });

    function setFilter(ids, {user = false, focus = null} = {}) {
      const next = [...new Set(ids)].slice(0, MAX_FILTER);
      const same = next.length === state.filter.length && next.every((id, index) => id === state.filter[index]);
      state.filter = next;
      if (!same) state.shown = CHUNK;
      ref.input.value = '';
      closeSuggestions();
      paintFilter(); paintResult(); paintBody();
      if (focus === 'input' && !ref.input.disabled) ref.input.focus();
      else if (focus === 'input') ref.chips.querySelector('button')?.focus();
      if (user && !same) page.filterChanged([...state.filter]);
    }

    /* ---- the result line and the body ---- */
    function paintResult() {
      const found = matches();
      const none = state.status !== 'ready' || !state.list.length || (state.filter.length && !found.length);
      ref.result.hidden = !!none;
      ref.result.replaceChildren();
      if (none) return;
      ref.result.append(make('span', 'stories-count', countText(found.length)));
      if (state.filter.length) ref.result.append(' ', resetButton());
    }
    function resetButton() {
      const reset = button('stories-reset', t('Wyczyść filtr'));
      reset.addEventListener('click', () => setFilter([], {user: true, focus: 'input'}));
      return reset;
    }
    function paintBody() {
      const body = ref.body;
      body.replaceChildren();
      body.removeAttribute('aria-busy');
      ref.addWrap.hidden = !(state.status === 'ready' && state.list.length);
      if (state.status === 'loading' || state.status === 'idle') {
        body.setAttribute('aria-busy', 'true');
        body.append(make('p', 'sr-only', t('Wczytuję historie…')), window.GenealogyStories.skeleton());
      } else if (state.status === 'error') {
        const box = make('div', 'stories-error');
        box.setAttribute('role', 'alert');
        const retry = button('stories-retry', t('Spróbuj ponownie'));
        retry.addEventListener('click', () => { load(); ref.title.focus({preventScroll: true}); });
        box.append(make('p', '', page.failureText(state.error)), retry);
        body.append(box);
      } else if (!state.list.length) {
        const empty = make('div', 'stories-empty');
        const slot = make('div', 'story-write-slot');
        slot.dataset.writeSlot = 'add-story-empty'; slot.hidden = true;
        empty.append(make('p', '', t('Nie ma jeszcze rodzinnych historii. Opowiedz pierwszą — zobaczy ją cała rodzina.')), slot);
        body.append(empty);
      } else {
        const found = matches();
        if (!found.length) {
          const none = make('div', 'stories-none');
          none.setAttribute('role', 'status');
          const line = make('p', 'stories-none-text');
          line.append(t('Brak historii, w których są wszystkie wybrane osoby:'), ' ');
          for (const id of state.filter.filter(id => name(id) != null)) line.append(make('span', 'stories-none-chip', name(id)), ' ');
          line.append(t('Usuń kogoś z filtra.'));
          none.append(line, resetButton());
          body.append(none);
        } else {
          const matched = new Set(state.filter);
          const cards = make('div', 'story-cards');
          cards.append(...found.slice(0, state.shown).map(story => page.card(story, matched)));
          body.append(cards);
          if (found.length > state.shown) {
            const more = button('stories-more', t('Pokaż więcej ({value})', {value: found.length - state.shown}));
            more.addEventListener('click', () => {
              const first = state.shown;
              state.shown += CHUNK;
              paintBody();
              ref.body.querySelectorAll('.story-card')[first]?.querySelector('.story-card-open')?.focus({preventScroll: false});
            });
            body.append(more);
          }
        }
      }
      page.slots();
    }
    function paintCaptions() {
      ref.title.textContent = t('Rodzinne historie');
      ref.sub.textContent = t('Najnowsze na górze. Filtr pokazuje historie, w których są wszystkie wybrane osoby.');
      element.setAttribute('role', 'region');
    }
    function paint() {
      ref.addSlot.replaceChildren(); ref.noteSlot.replaceChildren();  // the places of writing are filled again in the language of the moment
      paintCaptions(); paintFilter(); paintResult(); paintBody();
      if (!ref.suggestions.hidden) paintSuggestions();
    }

    /* ---- loading ---- */
    function load() {
      const token = ++state.token;
      state.status = 'loading'; state.list = []; state.error = null; state.shown = CHUNK;
      paintFilter(); paintResult(); paintBody();
      page.load().then(list => {
        if (token !== state.token || state.destroyed) return;
        state.status = 'ready'; state.list = list;
        paintFilter(); paintResult(); paintBody();
      }, error => {
        if (token !== state.token || state.destroyed || error?.stale) return;
        if (page.fatal(error)) return;
        state.status = 'error'; state.error = error; state.list = [];
        paintFilter(); paintResult(); paintBody();
      });
    }
    paintCaptions();

    function open(filter) {
      state.filter = [...filter].slice(0, MAX_FILTER);
      ref.input.value = ''; closeSuggestions();
      paintCaptions();
      load();
    }
    const find = id => state.list.find(story => story.id === id) || null;
    function upsert(story) {
      if (state.status !== 'ready') return;
      state.list = [...state.list.filter(item => item.id !== story.id), story].sort((a, b) => (a.createdAt < b.createdAt ? 1 : a.createdAt > b.createdAt ? -1 : a.id < b.id ? 1 : -1));
      paintFilter(); paintResult(); paintBody();
    }
    function drop(id) {
      if (state.status !== 'ready') return;
      state.list = state.list.filter(item => item.id !== id);
      paintFilter(); paintResult(); paintBody();
    }
    return {
      element, open, setFilter: ids => setFilter(ids), filter: () => [...state.filter], paint, find, upsert, drop,
      focusHeading: () => ref.title.focus({preventScroll: true}),
      focusCard: id => {
        const target = [...ref.body.querySelectorAll('.story-card')].find(card => card.dataset.storyId === id)?.querySelector('.story-card-open');
        (target || ref.title).focus({preventScroll: true});
      },
      focusAdd: () => (ref.body.querySelector('.story-add') || ref.addSlot.querySelector('.story-add') || ref.title).focus({preventScroll: true}),
      destroy() { state.destroyed = true; state.token++; state.list = []; element.remove(); }
    };
  }

  return {parseHash, formatHash, sanitize, create, MAX_FILTER, CHUNK};
})();
