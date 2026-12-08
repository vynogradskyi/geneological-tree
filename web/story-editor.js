/* The editor of a family story (STORY-033, design-rules «Редактор истории», «Участники и отметки», «Черновик на
   устройстве», «Состояния»): one form in the panel of Details — a new story (title, participants, text; a draft on this
   device) or the change of a story of the author (no draft; «Odrzucić zmiany?» when closing with changes). Only the
   family mode draws it; a guest never gets here.

   The text of a story is the author's: it is read from and written to `value` / textContent only, never as HTML, and
   never translated (data-i18n-ignore). It is a field with marks «@» (STORY-035, web/story-mentions.js): the people marked
   in the text are participants with a badge «@N»; erasing the last mark of a person removes them («Przywróć» brings back
   the mark and the person); a person added by the button has «+» and a ×. The captions are written through GenealogyI18n.t in the language of the moment;
   the page calls paint() when the language changes, the typed text and the focus stay.

   GenealogyStoryEditor.open({page, mode, personId, story, participants}) → controller
     mode 'new': personId — the person Details were opened from (becomes the first participant); an existing draft of
                 the account is opened instead of a blank form. From the tab «Rodzinne historie» (STORY-036) there is no person:
                 `participants` are the people of its filter (with «+», removable), none without a filter; the draft wins
     mode 'edit': story — the story to change (familyTree/story@1 of the API)
   controller: element, paint(), focusHeading(), requestClose(), dirty(), confirming(), dispose()
   page: {nameOf(personId) → name | null (not in the tree), view(personId) → mini card view | null,
          find(query, selectedIds) → [{view, detail}], language() → 'pl'|'ru'|'en'|'uk', drafts (GenealogyStoryWrite.drafts),
          submit(request, {mode, id}) → Promise<story> (rejects with SourceError; the page has already re-checked the right
          of the account after a 403 and has ended the family mode when it is gone), latest(id) → Promise<story>,
          saved(story, mode), close(reason: 'cancel' | 'gone'), escapeHandled(),
          photos: {upload, discard, url} (STORY-034: the field «Zdjęcia (N z 3)» of web/story-photos.js; without it, no field)} */
window.GenealogyStoryEditor = (() => {
  const W = () => window.GenealogyStoryWrite;
  const i18n = () => window.GenealogyI18n;
  const t = (key, values) => (i18n() ? i18n().t(key, values) : key.replace(/\{(\w+)\}/g, (match, name) => values?.[name] ?? match));
  const MAX_RESULTS = 30, DRAFT_DELAY = 300;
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
  const clone = form => ({title: form.title, body: form.body.map(segment => ({...segment})), participants: [...form.participants], plus: [...(form.plus || [])]});
  const signature = form => JSON.stringify(W().normalize(form));  // what is sent (but the language): a retry reuses the id and the language only while it is the same

  function open({page, mode, personId, story, participants: initial = []}) {
    const uid = `story-editor-${++counter}`, ids = {title: `${uid}-title`, text: `${uid}-text`, heading: `${uid}-heading`};
    const isNew = mode === 'new', drafts = page.drafts;
    const start = personId ? [personId] : [...initial];
    const blank = () => ({title: '', body: [], participants: [...start], plus: [...start]});
    const state = {
      mode, form: blank(), initial: null, names: new Map(), errors: {}, banner: null, busy: false, search: null, confirm: null, removed: [],
      draftAt: null, dropped: 0, draftPhotos: 0, attempt: null, baseVersion: story?.version ?? null, disposed: false, draftFailed: false, timer: 0
    };
    if (isNew) {
      const saved = drafts.read();
      if (saved) {
        const known = saved.participants.filter(id => page.nameOf(id) !== null);
        state.dropped = saved.participants.length - known.length;
        // a mark of a person who left the tree stays as its own text (or goes away without one)
        const body = saved.body.map(segment => (segment.type === 'mention' && !known.includes(segment.personId) ? {type: 'text', text: segment.text || ''} : segment));
        state.form = {title: saved.title, body: W().canonBody(body), participants: known, plus: saved.plus.filter(id => known.includes(id))};
        state.draftAt = saved.savedAt; state.draftPhotos = saved.photos || 0;
      }
    } else {
      state.form = W().fromStory(story);
      for (const item of story.participants) if (item.savedName) state.names.set(item.personId, item.savedName);
      state.initial = clone(state.form);
    }

    /* ---- the skeleton: built once, so typing and the focus survive every repaint ---- */
    const title = h('input', {id: ids.title, type: 'text', class: 'story-input', autocomplete: 'off', 'aria-required': 'true', 'data-i18n-ignore': true});
    title.value = state.form.title;
    const mentions = window.GenealogyStoryMentions.field({uid, labelId: `${ids.text}-label`, describedBy: `${ids.text}-hint ${ids.text}-error`,
      page: {nameOf: id => nameOf(id), known: id => page.nameOf(id) !== null, find: page.find, escapeHandled: page.escapeHandled},
      selected: () => state.form.participants, onChange: info => onText(info), announce: message => say(message)});
    const text = mentions.editable;
    const ref = {
      eyebrow: h('p', {class: 'story-editor-eyebrow'}),
      heading: h('h2', {id: ids.heading, class: 'story-editor-title', tabindex: '-1'}),
      help: h('p', {class: 'story-editor-help'}),
      banner: h('div', {class: 'story-banner', role: 'alert', hidden: true, tabindex: '-1'}),
      titleLabel: h('label', {for: ids.title}), titleHint: h('p', {id: `${ids.title}-hint`, class: 'story-hint'}), titleError: h('p', {id: `${ids.title}-error`, class: 'story-error', hidden: true}),
      legend: h('legend'), people: h('ul', {class: 'story-people-list'}), legendHint: h('p', {class: 'story-hint', id: `${uid}-people-hint`}),
      peopleError: h('p', {id: `${uid}-people-error`, class: 'story-error', hidden: true}), dropped: h('p', {class: 'story-notice', hidden: true}),
      add: h('button', {type: 'button', class: 'story-add-person'}), mark: h('button', {type: 'button', class: 'story-mark-button'}),
      search: h('div', {class: 'story-person-search', hidden: true}), removed: h('div', {class: 'story-removed-list'}),
      textLabel: h('label', {id: `${ids.text}-label`}), textHint: h('p', {id: `${ids.text}-hint`, class: 'story-hint'}), textError: h('p', {id: `${ids.text}-error`, class: 'story-error', hidden: true}),
      draft: h('div', {class: 'story-draft'}), draftText: h('p', {class: 'story-draft-text', role: 'status'}), draftDelete: h('button', {type: 'button', class: 'story-draft-delete'}),
      cancel: h('button', {type: 'button', class: 'story-cancel'}), save: h('button', {type: 'submit', class: 'primary story-save'}),
      photos: h('div', {class: 'story-field story-photos-wrap'}), photosWait: h('p', {class: 'story-error', role: 'alert', hidden: true}),
      confirm: h('div', {class: 'story-confirm', role: 'alertdialog', hidden: true}), live: h('p', {class: 'sr-only', role: 'status', 'aria-live': 'polite'})
    };
    title.setAttribute('aria-describedby', `${ids.title}-hint ${ids.title}-error`);
    ref.draft.append(ref.draftText, ref.draftDelete);
    const fieldset = h('fieldset', {class: 'story-participants', 'aria-describedby': `${uid}-people-hint ${uid}-people-error`}, ref.legend, ref.people, ref.legendHint, ref.peopleError, ref.dropped, h('div', {class: 'story-people-actions'}, ref.add, ref.mark), ref.search);
    const actions = h('div', {class: 'story-editor-actions'}, ref.draft, ref.cancel, ref.save, ref.confirm);
    const element = h('form', {class: 'story-editor', novalidate: true, 'aria-labelledby': ids.heading},
      h('div', {class: 'story-editor-body'}, ref.eyebrow, ref.heading, ref.help, ref.banner,
        h('div', {class: 'story-field'}, ref.titleLabel, title, ref.titleHint, ref.titleError), fieldset,
        h('div', {class: 'story-field'}, ref.textLabel, ref.removed, mentions.element, ref.textHint, ref.textError), ref.photos, ref.live),
      actions);
    if (isNew) { element.dataset.storyEditor = 'new'; } else { element.dataset.storyEditor = 'edit'; element.dataset.storyId = story.id; }

    /* ---- helpers ---- */
    const authored = el => { el.setAttribute('data-i18n-ignore', ''); return el; };
    const say = message => { ref.live.textContent = ''; setTimeout(() => { if (!state.disposed) ref.live.textContent = message; }, 20); };
    const isBlank = () => {
      const start = blank().participants;
      return !state.form.title.trim() && !W().normalizeBody(state.form.body).length && state.form.participants.length === start.length && state.form.participants.every((id, index) => id === start[index]);
    };
    const dirty = () => (isNew ? !isBlank() || photoCount() > 0 : !W().same(state.form, state.initial) || !!photosField?.changed());
    const marksOf = id => W().markCounts(state.form.body).get(id) || 0;
    const nameOf = id => page.nameOf(id) ?? state.names.get(id) ?? null;
    const draftOn = () => isNew && drafts.available() && !state.draftFailed;
    const draftsBound = () => isNew && !!drafts.uid;

    /* ---- the photos (STORY-034): the field draws and uploads; the editor only asks it what to send and when to wait ---- */
    const photosField = page.photos ? window.GenealogyStoryPhotos.field({page, story, announce: message => say(message), onChange: () => {
      ref.photosWait.hidden = true;
      if (state.banner?.kind === 'photo') { state.banner = null; paintBanner(); }
      changed();
    }}) : null;
    if (photosField) { ref.photos.append(photosField.element, ref.photosWait); if (isNew && state.draftPhotos) photosField.restoreHint(state.draftPhotos); }
    const photoCount = () => photosField?.count() || 0;

    /* ---- the draft of a new story ---- */
    function flushDraft() {
      clearTimeout(state.timer); state.timer = 0;
      if (!isNew || state.disposed) return;
      if (isBlank()) { drafts.remove(); state.draftAt = null; paintDraft(); return; }
      const saved = drafts.write({...state.form, photos: photoCount()});
      state.draftFailed = !saved;  // not saved (too big, or this browser signed out elsewhere): say so, never keep an old «saved at»
      if (saved) state.draftAt = saved.savedAt; else { state.draftAt = null; drafts.remove(); }
      paintDraft();
    }
    function changed() {
      if (!isNew) return;
      clearTimeout(state.timer);
      state.timer = setTimeout(flushDraft, DRAFT_DELAY);
    }
    const timeText = iso => {
      const when = new Date(iso);
      try { return new Intl.DateTimeFormat(page.language(), {hour: '2-digit', minute: '2-digit'}).format(when); }
      catch { return when.toISOString().slice(11, 16); }
    };

    /* ---- painting ---- */
    const error = (name, key) => {
      const box = ref[`${name}Error`], input = name === 'title' ? title : name === 'text' ? text : null;
      box.hidden = !key;
      box.textContent = key ? t(...messageFor(name, key)) : '';
      if (input) { if (key) input.setAttribute('aria-invalid', 'true'); else input.removeAttribute('aria-invalid'); }
    };
    function messageFor(name, key) {
      const L = W().LIMITS;
      if (key === 'required') return [{title: 'Wpisz tytuł historii.', text: 'Wpisz tekst historii.', people: 'Dodaj co najmniej jednego uczestnika.'}[name]];
      if (key === 'tooLong') return [{title: 'Tytuł może mieć najwyżej {value} znaków.', text: 'Tekst może mieć najwyżej {value} znaków.'}[name], {value: name === 'title' ? L.title : L.text}];
      if (key === 'tooManyMarks') return ['Tekst może mieć najwyżej {value} oznaczeń.', {value: L.marks}];
      if (key === 'tooMany') return ['Historia może mieć najwyżej {value} uczestników.', {value: L.participants}];
      if (key === 'invalid') return [{title: 'Tytuł zawiera niedozwolone znaki.', text: 'Tekst zawiera niedozwolone znaki.', people: 'Serwer nie przyjął tej listy uczestników. Sprawdź ją i spróbuj ponownie.'}[name]];
      return ['Serwer nie przyjął tej wartości. Sprawdź ją i spróbuj ponownie.'];  // 'refused': a limit of the server this form did not know
    }
    function paintErrors() {
      error('title', state.errors.title); error('text', state.errors.text); error('people', state.errors.participants);
    }
    function paintCaptions() {
      const name = page.nameOf(personId);
      ref.eyebrow.hidden = isNew;
      ref.eyebrow.textContent = isNew ? '' : t('Edycja historii');
      ref.heading.textContent = isNew ? (personId ? t('Nowa historia · {value}', {value: name ?? ''}) : t('Nowa historia')) : story.title;
      if (!isNew) { ref.heading.setAttribute('data-i18n-ignore', ''); ref.heading.lang = story.language; } else ref.heading.removeAttribute('data-i18n-ignore');
      ref.help.textContent = t(isNew ? 'Historia stanie się widoczna dla wszystkich zalogowanych członków rodziny zaraz po „Zapisz”. Goście jej nie widzą.' : 'Zmiany staną się widoczne dla wszystkich zalogowanych członków rodziny zaraz po „Zapisz”. Goście tej historii nie widzą.');
      ref.titleLabel.textContent = t('Tytuł historii'); ref.titleHint.textContent = t('Najwyżej {value} znaków.', {value: W().LIMITS.title});
      ref.textLabel.textContent = t('Tekst'); ref.textHint.textContent = t('Najwyżej {value} znaków. Tekst zostaje w języku, w którym go napiszesz — nie jest tłumaczony.', {value: W().LIMITS.text});
      ref.legend.textContent = t('Uczestnicy ({value})', {value: state.form.participants.length});
      ref.legendHint.textContent = t('@N — oznaczony w tekście N razy; + — dodany przyciskiem, bez oznaczenia w tekście.');
      ref.add.textContent = t('+ Dodaj uczestnika'); ref.mark.textContent = t('@ Oznacz w tekście');
      ref.cancel.textContent = t('Anuluj'); ref.save.textContent = state.busy ? t('Zapisuję…') : t('Zapisz');
      ref.cancel.setAttribute('aria-label', t(isNew ? 'Anuluj i zamknij edytor (szkic zostaje)' : 'Anuluj edycję historii'));
      ref.dropped.hidden = !state.dropped;
      ref.dropped.textContent = state.dropped ? t('Z szkicu usunięto uczestników, których nie ma już w drzewie: {value}.', {value: state.dropped}) : '';
      paintErrors(); paintPeople(); paintSearch(); paintDraft(); paintBanner(); paintConfirm(); paintBusy(); paintRemoved();
      mentions.paint();
      photosField?.paint();
      ref.photosWait.textContent = ref.photosWait.hidden ? '' : t('Poczekaj, aż zdjęcia zostaną wysłane, albo usuń je.');
    }
    function paintDraft() {
      ref.draft.hidden = !draftsBound();  // an edit has no draft, and without an account id there is none to promise
      if (ref.draft.hidden) return;
      const see = t('Inni członkowie rodziny zobaczą historię dopiero po „Zapisz”.');
      ref.draftText.textContent = !drafts.available() || state.draftFailed ? `${t('Przeglądarka nie pozwala zapisać szkicu na tym urządzeniu — nie zamykaj strony przed „Zapisz”.')} ${see}`
        : state.draftAt ? `${t('Szkic zapisany na tym urządzeniu · {value}.', {value: timeText(state.draftAt)})} ${see}`
          : `${t('Szkic zostanie zapisany na tym urządzeniu.')} ${see}`;
      ref.draftDelete.hidden = !state.draftAt;
      ref.draftDelete.textContent = t('Usuń szkic');
    }
    function paintPeople() {
      const marks = W().markCounts(state.form.body);
      ref.legend.textContent = t('Uczestnicy ({value})', {value: state.form.participants.length});
      const rows = state.form.participants.map(id => {
        const view = page.view(id), label = nameOf(id);
        const who = view ? window.GenealogyMiniCard.render(view, {still: true}) : authored(h('span', {class: 'story-person-gone', text: label ?? '—'}));
        const remove = h('button', {type: 'button', class: 'story-person-remove', 'data-person-id': id,
          'aria-label': t('Usuń uczestnika: {value}', {value: label ?? view?.name ?? ''})}, h('span', {'aria-hidden': 'true', text: '×'}));
        const count = marks.get(id) || 0;
        const badge = count
          ? h('span', {class: 'story-badge story-badge-mention', title: t('Oznaczenia w tekście: {value}', {value: count}), role: 'img', 'aria-label': t('Oznaczenia w tekście: {value}', {value: count}), text: `@${count}`})
          : h('span', {class: 'story-badge story-badge-plus', title: t('Dodany przyciskiem'), role: 'img', 'aria-label': t('Dodany przyciskiem'), text: '+'});
        remove.addEventListener('click', () => removePerson(id));
        return h('li', {class: 'story-person', 'data-person-id': id}, who, badge, count ? null : remove);  // a marked person goes only with the last mark
      });
      ref.people.replaceChildren(...rows);
      ref.people.setAttribute('aria-label', t('Uczestnicy ({value})', {value: state.form.participants.length}));
    }
    function paintSearch() {
      const box = ref.search;
      if (!state.search) { box.hidden = true; box.replaceChildren(); return; }
      box.hidden = false;
      let input = box.querySelector('input');
      if (!input) {
        input = h('input', {type: 'search', id: `${uid}-search`, class: 'story-input', autocomplete: 'off', 'aria-controls': `${uid}-results`, 'aria-describedby': `${uid}-search-hint`});
        const results = h('ul', {id: `${uid}-results`, class: 'story-person-results'});
        const done = h('button', {type: 'button', class: 'story-search-done'});
        input.value = state.search.query;
        input.addEventListener('input', () => { state.search.query = input.value; paintResults(); });
        input.addEventListener('keydown', event => {
          if (event.key === 'Escape') { event.preventDefault(); page.escapeHandled(); closeSearch(); return; }
          if (event.key === 'ArrowDown') { event.preventDefault(); results.querySelector('button:not([disabled])')?.focus(); }
          if (event.key === 'Enter') { event.preventDefault(); results.querySelector('button:not([disabled])')?.click(); }
        });
        results.addEventListener('keydown', event => {
          if (event.key === 'Escape') { event.preventDefault(); page.escapeHandled(); closeSearch(); return; }
          if (event.key !== 'ArrowDown' && event.key !== 'ArrowUp') return;
          event.preventDefault();
          const buttons = [...results.querySelectorAll('button:not([disabled])')], at = buttons.indexOf(document.activeElement);
          if (event.key === 'ArrowUp' && at <= 0) { input.focus(); return; }
          buttons[Math.min(buttons.length - 1, at + (event.key === 'ArrowDown' ? 1 : -1))]?.focus();
        });
        done.addEventListener('click', closeSearch);
        box.append(h('label', {for: `${uid}-search`, class: 'story-search-label'}), input, h('p', {id: `${uid}-search-hint`, class: 'story-hint'}), results, done);
      }
      box.querySelector('label').textContent = t('Znajdź osobę');
      box.querySelector('p').textContent = t('Wpisz imię, nazwisko lub rok urodzenia.');
      box.querySelector('ul').setAttribute('aria-label', t('Wyniki wyszukiwania'));
      box.querySelector('.story-search-done').textContent = t('Gotowe');
      box.setAttribute('role', 'group'); box.setAttribute('aria-label', t('Dodawanie uczestników'));
      paintResults();
    }
    function paintResults() {
      const list = ref.search.querySelector('ul');
      if (!list) return;
      list.replaceChildren();
      const query = state.search?.query.trim() || '';
      if (!query) return;
      const all = page.find(query, state.form.participants), found = all.slice(0, MAX_RESULTS);
      if (!found.length) { list.append(h('li', {class: 'no-results', text: t('Nie znaleziono osoby.')})); return; }
      for (const {view, detail} of found) {
        const added = state.form.participants.includes(view.personId);
        const card = window.GenealogyMiniCard.render(view, {label: 'Dodaj: {value}', detail, onOpen: () => addPerson(view.personId)});
        if (added) { card.disabled = true; card.setAttribute('aria-label', t('Już dodany: {value}', {value: [view.name, view.years, detail].filter(Boolean).join(', ')})); }
        list.append(h('li', {class: added ? 'story-result-added' : ''}, card, added ? h('span', {class: 'story-result-note', text: t('Dodano')}) : null));
      }
      if (all.length > found.length) list.append(h('li', {class: 'no-results', text: t('Pokazano pierwsze wyniki — doprecyzuj wyszukiwanie.')}));
    }
    /* What a failed save says (design-rules «Состояния»): the cause, that nothing was saved, and where the text stayed. */
    function failureText(info) {
      const kept = t(draftOn() ? 'Tekst został w szkicu na tym urządzeniu.' : isNew ? 'Tekst został w edytorze.' : 'Zmiany zostały w edytorze.');
      const one = (storyText, changeText) => t(isNew ? storyText : changeText);
      switch (info.kind) {
        case 'network': return `${one('Brak sieci — historia nie została zapisana.', 'Brak sieci — zmiany nie zostały zapisane.')} ${kept}`;
        case 'server': return `${one('Serwer nie odpowiada — historia nie została zapisana.', 'Serwer nie odpowiada — zmiany nie zostały zapisane.')} ${kept}`;
        case 'rate': return `${t('Zbyt wiele zapisów. Spróbuj ponownie za chwilę.')} ${kept}`;
        case 'forbidden': return `${one('Nie masz prawa do tej operacji — historia nie została zapisana.', 'Nie masz prawa do tej operacji — zmiany nie zostały zapisane.')} ${kept}`;
        case 'not_linked': return `${one('Twoje konto nie jest powiązane z kartą w drzewie — historia nie została zapisana. Wskaż siebie w drzewie i spróbuj ponownie.',
          'Twoje konto nie jest powiązane z kartą w drzewie — zmiany nie zostały zapisane. Wskaż siebie w drzewie i spróbuj ponownie.')} ${kept}`;
        case 'unknown_person': return t('Jednej z osób nie ma już w drzewie. Usuń ją z uczestników i zapisz ponownie.');
        case 'version_conflict': return t(info.checking ? 'Sprawdzam aktualną wersję historii…' : 'Ktoś zmienił tę historię, gdy ją edytowałeś. Możesz zapisać swoją wersję albo wczytać aktualną.');
        case 'gone': return t('Tej historii już nie ma — została usunięta.');
        case 'photo': return t('Serwer nie przyjął zdjęć. Usuń je i dodaj ponownie.');
        default: return `${one('Nie udało się zapisać historii. Spróbuj ponownie.', 'Nie udało się zapisać zmian. Spróbuj ponownie.')} ${kept}`;
      }
    }
    function paintBanner() {
      const box = ref.banner, info = state.banner;
      box.hidden = !info;
      box.replaceChildren();
      if (!info) return;
      box.append(h('p', {class: 'story-banner-text', text: failureText(info)}));
      const buttons = h('div', {class: 'story-banner-actions'});
      if (info.kind === 'version_conflict' && info.checking) {
        // the current version is being read: nothing to press yet
      } else if (info.kind === 'version_conflict') {
        buttons.append(h('button', {type: 'button', class: 'story-banner-mine', 'data-act': 'mine', text: t('Zapisz moją wersję')}),
          h('button', {type: 'button', class: 'story-banner-latest', 'data-act': 'latest', text: t('Wczytaj aktualną wersję')}));
      } else if (info.kind === 'gone') {
        buttons.append(h('button', {type: 'button', 'data-act': 'gone', text: t('OK')}));
      } else if (info.kind !== 'unknown_person') {
        buttons.append(h('button', {type: 'button', class: 'story-banner-retry', 'data-act': 'retry', text: t('Spróbuj ponownie')}));
      }
      for (const button of buttons.querySelectorAll('button')) button.addEventListener('click', () => bannerAction(button.dataset.act));
      box.append(buttons);
    }
    function paintConfirm() {
      const box = ref.confirm;
      box.hidden = !state.confirm;
      box.replaceChildren();
      if (!state.confirm) return;
      const draft = state.confirm === 'draft', labelId = `${uid}-confirm`;
      box.setAttribute('aria-labelledby', labelId);
      const safe = h('button', {type: 'button', class: 'story-confirm-safe', 'data-act': 'keep', text: t(draft ? 'Anuluj' : 'Wróć do edycji')});
      const danger = h('button', {type: 'button', class: 'story-confirm-danger', 'data-act': 'confirm', text: t(draft ? 'Usuń szkic' : 'Odrzuć zmiany')});
      safe.addEventListener('click', () => closeConfirm());
      danger.addEventListener('click', () => (draft ? deleteDraft() : discard()));
      box.append(h('p', {id: labelId, text: t(draft ? 'Usunąć szkic? Nie będzie można go przywrócić.' : 'Odrzucić zmiany?')}), h('div', {class: 'story-confirm-actions'}, danger, safe));
      box.onkeydown = event => { if (event.key === 'Escape') { event.preventDefault(); page.escapeHandled(); closeConfirm(); } };
    }
    function paintBusy() {
      element.setAttribute('aria-busy', state.busy ? 'true' : 'false');
      ref.save.disabled = state.busy; ref.cancel.disabled = state.busy; ref.draftDelete.disabled = state.busy; ref.add.disabled = state.busy;
      title.readOnly = state.busy; mentions.setBusy(state.busy); ref.mark.disabled = state.busy;
      for (const button of ref.removed.querySelectorAll('button')) button.disabled = state.busy;
      photosField?.setBusy(state.busy);
      ref.save.textContent = state.busy ? t('Zapisuję…') : t('Zapisz');
      if (state.busy) ref.save.removeAttribute('aria-label'); else ref.save.setAttribute('aria-label', t('Zapisz historię'));  // the name always contains the visible text
      for (const button of ref.people.querySelectorAll('button')) button.disabled = state.busy;
    }

    /* ---- actions ---- */
    function removePerson(id) {
      const index = state.form.participants.indexOf(id);
      if (index < 0 || state.busy || marksOf(id)) return;
      state.form.participants.splice(index, 1);
      state.form.plus = state.form.plus.filter(other => other !== id);
      state.errors.participants = undefined;
      paintPeople(); paintResults(); changed();
      const next = ref.people.querySelectorAll('.story-person-remove')[Math.min(index, state.form.participants.length - 1)];
      (next || ref.add).focus();
      say(t('Usunięto uczestnika: {value}', {value: nameOf(id) ?? ''}));
    }
    function addPerson(id) {
      if (state.busy || state.form.participants.includes(id) || state.form.participants.length >= W().LIMITS.participants) return;
      state.form.participants.push(id);
      if (!state.form.plus.includes(id)) state.form.plus.push(id);
      state.removed = state.removed.filter(item => item.personId !== id);
      state.errors.participants = undefined;
      error('people', undefined);
      paintPeople(); paintResults(); paintRemoved(); changed();
      say(t('Dodano uczestnika: {value}', {value: nameOf(id) ?? ''}));
      const input = ref.search.querySelector('input');
      if (input) { input.focus(); input.select(); }
    }
    /* The text changed (typing, a mark made, erased or changed): the people of the marks follow. */
    function onText({body, lost, gained, changed: moved}) {
      const form = state.form;
      form.body = body;
      const counts = W().markCounts(body), removed = [];
      const join = personId => { if (!form.participants.includes(personId)) form.participants.push(personId); state.removed = state.removed.filter(item => item.personId !== personId); };
      const leave = personId => {
        const index = form.participants.indexOf(personId);
        if (index < 0) return null;
        const plus = form.plus.includes(personId);
        form.participants.splice(index, 1); form.plus = form.plus.filter(other => other !== personId);
        return {index, plus};
      };
      for (const item of gained) join(item.personId);
      for (const item of moved) {
        join(item.to);
        // the person of a mark was changed (nothing was erased): the old person stays only if the button added them
        if (!counts.has(item.from) && !form.plus.includes(item.from) && leave(item.from)) say(t('Usunięto uczestnika: {value}', {value: nameOf(item.from) ?? ''}));
      }
      for (const item of lost) {
        if (counts.has(item.personId) || removed.some(other => other.personId === item.personId)) continue;
        const was = leave(item.personId);
        if (was) removed.push({personId: item.personId, text: item.text, offset: item.offset, index: was.index, plus: was.plus});
      }
      for (const item of removed) {  // one edit may erase several marks: each one is put back at its place once the marks before it are back
        item.fixed = lost.filter(other => other.offset < item.offset && !removed.some(known => known.offset === other.offset)).length;
        item.peers = removed.filter(other => other !== item && other.offset < item.offset);
      }
      if (removed.length) { state.removed = [...state.removed.filter(item => !removed.some(other => other.personId === item.personId)), ...removed]; say(t('{value} usunięty z uczestników: skasowano jego ostatnie oznaczenie w tekście.', {value: nameOf(removed[0].personId) ?? ''})); }
      if (state.errors.text) { state.errors.text = undefined; error('text', undefined); }
      if (state.errors.participants && form.participants.length) { state.errors.participants = undefined; error('people', undefined); }
      paintPeople(); paintRemoved(); changed();
    }
    function paintRemoved() {
      ref.removed.replaceChildren(...state.removed.map(item => {
        const name = nameOf(item.personId) ?? '';
        const back = h('button', {type: 'button', class: 'story-removed-back', 'data-person-id': item.personId, text: t('Przywróć')});
        back.disabled = state.busy;
        back.addEventListener('click', () => restore(item));
        return h('div', {class: 'story-notice story-removed', role: 'status', 'data-person-id': item.personId},
          h('p', {class: 'story-removed-text', text: t('{value} usunięty z uczestników: skasowano jego ostatnie oznaczenie w tekście.', {value: name})}), back);
      }));
    }
    function restore(item) {
      if (state.busy) return;
      state.removed = state.removed.filter(other => other !== item);
      if (!state.form.participants.includes(item.personId)) state.form.participants.splice(Math.min(item.index, state.form.participants.length), 0, item.personId);
      if (item.plus && !state.form.plus.includes(item.personId)) state.form.plus.push(item.personId);
      const offset = item.offset - (item.fixed || 0) - (item.peers || []).filter(other => state.removed.includes(other)).length;
      mentions.insertMark({personId: item.personId, text: item.text}, Math.max(0, offset));  // the mark comes back at its place; the person is a participant already
      mentions.focus();
      paintRemoved();
      say(t('Przywrócono: {value}', {value: nameOf(item.personId) ?? ''}));
    }
    function openSearch() {
      if (state.busy) return;
      state.search = {query: ''};
      paintSearch();
      ref.search.querySelector('input').focus();
    }
    function closeSearch() {
      state.search = null;
      paintSearch();
      ref.add.focus();
    }
    function closeConfirm() {
      const back = state.confirm === 'draft' ? ref.draftDelete : ref.cancel;
      state.confirm = null; paintConfirm();
      (back.isConnected && !back.hidden ? back : ref.cancel).focus();
    }
    function deleteDraft() {
      drafts.remove();
      photosField?.discardAll(); photosField?.reset();
      clearTimeout(state.timer); state.timer = 0;
      state.draftAt = null; state.draftPhotos = 0; state.confirm = null; state.errors = {}; state.banner = null; state.attempt = null; state.dropped = 0;
      state.form = blank(); state.removed = []; title.value = ''; mentions.setBody([]);
      paintCaptions();
      title.focus();
      say(t('Szkic usunięty. Zaczynasz od nowa.'));
    }
    function discard() { photosField?.discardAll(); dispose(); page.close('cancel'); }
    function requestClose() {
      if (state.busy) return;
      if (state.confirm) { closeConfirm(); return; }
      if (isNew) { flushDraft(); photosField?.discardAll(); dispose(); page.close('cancel'); return; }
      if (dirty()) { state.confirm = 'discard'; paintConfirm(); ref.confirm.querySelector('.story-confirm-safe').focus(); return; }
      photosField?.discardAll(); dispose(); page.close('cancel');
    }
    function firstError() {
      if (state.errors.title) return title;
      if (state.errors.participants) return ref.add;
      if (state.errors.text) return text;
      return null;
    }
    async function submit(override = {}) {
      if (state.busy || state.disposed) return;
      state.banner = null; paintBanner();
      state.errors = W().validate(state.form);
      paintErrors();
      const bad = firstError();
      if (bad) { bad.focus(); return; }
      if (photosField?.pending()) {  // a photo is still on its way: its id is not in the request yet
        ref.photosWait.hidden = false; ref.photosWait.textContent = t('Poczekaj, aż zdjęcia zostaną wysłane, albo usuń je.');
        (photosField.element.querySelector('[data-state="uploading"] .story-photo-remove') || photosField.element).focus();
        return;
      }
      ref.photosWait.hidden = true;
      state.confirm = null; paintConfirm();
      state.busy = true; paintBusy();
      if (isNew) flushDraft();
      const photos = photosField ? photosField.request() : undefined;
      const form = state.form, wanted = signature(form) + JSON.stringify(photos || []);
      // A retry of the same attempt keeps the language of its first try: only a change of the story itself starts a new attempt.
      const language = !isNew ? story.language : state.attempt?.signature === wanted ? state.attempt.language : page.language();
      let id, baseVersion;
      if (isNew) {
        if (!state.attempt || state.attempt.signature !== wanted) state.attempt = {id: W().newId(), signature: wanted, language};
        id = state.attempt.id;
      } else baseVersion = override.baseVersion ?? state.baseVersion;
      let saved = null, failure = null, request = null;
      try { saved = await page.submit(request = W().request(form, isNew ? {id, language, photos} : {baseVersion, language, photos}), {mode, id: isNew ? id : story.id}); }
      catch (caught) { failure = caught || new Error('failed'); }
      if (state.disposed) return;  // the family mode ended meanwhile: nothing of the form is shown again
      state.busy = false;
      if (!failure) {
        if (isNew) { drafts.remove(); state.draftAt = null; }
        dispose();
        page.saved(saved, mode);
        return;
      }
      paintBusy();
      await failed(failure, request);
    }
    /* The id is taken: if that story is ours (an answer was lost) it is saved; otherwise the next try gets a fresh id. */
    async function ownStory(request) {  // {found} it is ours | {other} positively another story or none | {unknown} the lookup itself failed
      let found = null;
      try { found = await page.latest(request.id); }
      catch (caught) { const kind = W().failure(caught).kind; return kind === 'gone' ? {other: true} : {unknown: true, auth: kind === 'auth'}; }
      const same = found.title === request.title && found.language === request.language && W().bodyKey(found.body) === W().bodyKey(request.body)
        && found.participants.map(item => `${item.personId}:${[...item.via].sort()}`).join() === request.participants.map(item => `${item.personId}:${[...item.via].sort()}`).join();
      return same ? {found} : {other: true};
    }
    async function failed(caught, request) {
      const info = W().failure(caught);
      if (info.kind === 'auth') return;  // the page ends the session
      if (info.kind === 'story_exists') {
        let verdict = {other: true};
        if (isNew && request) {
          state.busy = true; paintBusy();  // the form stays locked until the lookup answers: no second Save, no edit that could be lost
          verdict = await ownStory(request);
          if (state.disposed) return;
          state.busy = false; paintBusy();
        }
        if (verdict.auth) return;
        if (verdict.found) { drafts.remove(); state.draftAt = null; dispose(); page.saved(verdict.found, mode); return; }
        if (verdict.other) state.attempt = null;  // a positively different (or no) story: the next try is a new one; an unknown answer keeps the id so a retry stays idempotent
      }
      if (info.kind === 'field') {
        const own = W().validate(state.form), name = info.field === 'participants' ? 'participants' : info.field;
        state.errors = {[name]: own[name] || (caught?.type === 'toolarge' ? 'tooLong' : 'refused')};  // 413: the text is too long for the server
        paintErrors();
        (name === 'title' ? title : name === 'text' ? text : ref.add).focus();
        return;
      }
      if (info.kind === 'photo' && photosField?.reject(info.index, info.code)) {  // the photo stays as failed: × removes it, the next «Zapisz» goes without it
        state.attempt = null;
        (photosField.element.querySelector('[data-state="failed"] .story-photo-remove') || photosField.element).focus();
        return;
      }
      if (info.kind === 'unknown_person') { state.banner = info; paintBanner(); ref.banner.focus(); return; }
      if (info.kind === 'version_conflict' && !isNew) {
        state.banner = {kind: 'version_conflict', checking: true}; paintBanner();
        try { state.latest = await page.latest(story.id); }
        catch (more) {
          if (state.disposed) return;
          const again = W().failure(more);
          state.latest = null;
          state.banner = again.kind === 'gone' ? again : {kind: again.kind === 'auth' ? 'server' : again.kind}; paintBanner(); focusBanner(); return;
        }
        if (state.disposed) return;
        state.banner = {kind: 'version_conflict'}; paintBanner(); focusBanner();
        return;
      }
      if (info.kind === 'gone') { state.banner = info; paintBanner(); focusBanner(); return; }
      state.banner = info; paintBanner(); focusBanner();
    }
    function focusBanner() { (ref.banner.querySelector('button') || ref.banner).focus(); }
    function bannerAction(act) {
      if (act === 'retry') submit();
      else if (act === 'mine') { if (state.latest) state.baseVersion = state.latest.version; submit({baseVersion: state.baseVersion}); }
      else if (act === 'latest' && state.latest) {
        const latest = state.latest;
        state.form = W().fromStory(latest); state.initial = clone(state.form); state.baseVersion = latest.version; state.removed = [];
        for (const item of latest.participants) if (item.savedName) state.names.set(item.personId, item.savedName);
        title.value = state.form.title; mentions.setBody(state.form.body); state.banner = null; state.errors = {};
        paintCaptions(); title.focus();
        say(t('Wczytano aktualną wersję historii.'));
        page.refreshStory?.(latest);
      } else if (act === 'gone') { dispose(); page.close('gone'); }
    }

    /* ---- wiring ---- */
    title.addEventListener('keydown', event => { if (event.key === 'Enter') { event.preventDefault(); mentions.focus(); } });  // Enter in the title moves on; only «Zapisz» saves
    title.addEventListener('input', () => { state.form.title = title.value; if (state.errors.title) { state.errors.title = undefined; error('title', undefined); } changed(); });
    ref.add.addEventListener('click', openSearch);
    ref.mark.addEventListener('mousedown', event => event.preventDefault());  // the caret stays where it was
    ref.mark.addEventListener('click', () => mentions.openPrompt());
    ref.textLabel.addEventListener('click', () => mentions.focus());
    ref.cancel.addEventListener('click', requestClose);
    ref.draftDelete.addEventListener('click', () => { if (state.busy) return; state.confirm = 'draft'; paintConfirm(); ref.confirm.querySelector('.story-confirm-safe').focus(); });
    element.addEventListener('submit', event => { event.preventDefault(); submit(); });
    const leaving = () => { if (document.visibilityState !== 'hidden' || !isNew) return; flushDraft(); };  // the tab goes away: the draft is on the device
    document.addEventListener('visibilitychange', leaving);
    window.addEventListener('pagehide', flushDraft);
    function dispose() {
      if (state.disposed) return;
      clearTimeout(state.timer); state.timer = 0;
      photosField?.dispose(); mentions.dispose();
      state.disposed = true;
      document.removeEventListener('visibilitychange', leaving);
      window.removeEventListener('pagehide', flushDraft);
    }
    mentions.setBody(state.form.body);
    paintCaptions();

    return {
      element, mode, personId, storyId: story?.id ?? null, headingId: ids.heading,
      paint() { paintCaptions(); },
      focusHeading() { ref.heading.focus({preventScroll: true}); },
      requestClose, dirty, dispose,
      /* the state of a form that is not on the screen any more: a new story keeps its draft */
      flush() { flushDraft(); },
      confirming: () => !!state.confirm,
      get busy() { return state.busy; },
      get disposed() { return state.disposed; },
      get form() { return clone(state.form); }
    };
  }

  return {open};
})();
