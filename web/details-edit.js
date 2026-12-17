/* The editor of the Details of a person (STORY-045; design-rules.md, "Editing Details on the site (STORY-045)"): one form in the panel of
   Details - patronymic, the place of death (city, region, country; not for a living person) and notes - for an account that the server says
   may edit the tree. It is requested (with web/details-write.js and web/details-edit.css) only by web/app.js, only in the family mode, only for
   such an account, only with the switch of web/details-edit-flag.js on; a guest, a viewer and a page with the switch off never load it.

   The text is the editor's: it is written to `value` and `textContent` only, never as HTML, never translated (data-i18n-ignore), never put in an
   announcement, the title of the page or any storage of the browser (no draft: the text lives in this form and nowhere else). The edit language is
   the language of the page; the strip PL/RU/EN/UK is the same switch as the panel's select. The marks are characters (✓ current, ! outdated, ○ empty)
   with an accessible name; an outdated or empty translation shows the Polish text in a read-only box; nothing is filled in or translated for the editor.

   GenealogyDetailsEdit.open({page, personId, name, language}) -> controller
     page: {language() -> 'pl'|'ru'|'en'|'uk', load(personId, lang) -> Promise<edit state>, save(personId, body) -> Promise<result>,
            saved(result, {message, stay}), close(reason: 'cancel' | 'discard', run?), switchLanguage(lang) -> Promise, restoreEntry(),
            signIn() -> Promise, escapeHandled()}
       load and save reject with a SourceError (web/data-source.js); the page has already asked the server whether the right of the account is still
       there after a 403 (a 403 that is not the end of the right comes as a server error); nothing is retried here.
     controller: element, personId, dirty(), busy, requestLanguage(lang), requestLeave(run, kind), languageChanged(), escape(), popped(), paint(),
                 focusFirst(), focusHeading(), dispose()
   Leaving with text typed (another language, another person, closing the panel, Back, «Anuluj», Escape) asks first with the inline box .story-confirm;
   «Zapisz i przełącz» is offered for the switch of the language only. */
window.GenealogyDetailsEdit = (() => {
  const W = () => window.GenealogyDetailsEditWrite;
  const i18n = () => window.GenealogyI18n;
  const t = (key, values) => (i18n() ? i18n().t(key, values) : key.replace(/\{(\w+)\}/g, (match, name) => values?.[name] ?? match));
  let counter = 0;

  function h(tag, attrs = {}, ...children) {
    const element = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs)) {
      if (value === false || value === undefined || value === null) continue;
      if (key === 'text') element.textContent = value;
      else element.setAttribute(key, value === true ? '' : value);
    }
    for (const child of children) if (child) element.append(child);
    return element;
  }

  const LANGUAGES = [['pl', 'PL'], ['ru', 'RU'], ['en', 'EN'], ['uk', 'UK']];
  const EDITING = {pl: 'Edytujesz polską wersję (źródłową)', ru: 'Edytujesz rosyjskie tłumaczenie. Tekst polski się nie zmienia.',
    en: 'Edytujesz angielskie tłumaczenie. Tekst polski się nie zmienia.', uk: 'Edytujesz ukraińskie tłumaczenie. Tekst polski się nie zmienia.'};
  const LABELS = {patronymic: 'Imię odojcowskie', notes: 'Historia i uwagi', deathPlace: 'Miejsce śmierci', city: 'Miasto', region: 'Region', country: 'Kraj'};
  const MARK_NAMES = {current: 'Aktualne', stale: 'Nieaktualne', empty: 'Puste'};
  const placeText = value => (value && typeof value === 'object' ? [value.city, value.region, value.country].filter(Boolean).join(', ') : value || '');

  function open({page, personId, name, language}) {
    const uid = `de${++counter}`, ids = {heading: `${uid}-heading`, live: `${uid}-live`};
    const state = {language, base: null, form: null, status: 'loading', busy: false, errors: {}, summary: false, banner: null, conflict: null, leave: null,
      rightGone: false, disposed: false, focusOnLoad: true, loadToken: 0, signingIn: false};
    const fieldIds = {};
    for (const key of ['patronymic', 'notes', 'city', 'region', 'country']) fieldIds[key] = `${uid}-${key}`;

    /* ---- the skeleton: built once, so the typed text and the focus survive every repaint ---- */
    const controls = {
      patronymic: h('input', {id: fieldIds.patronymic, type: 'text', class: 'de-input', autocomplete: 'off', spellcheck: 'false', enterkeyhint: 'next', 'data-field': 'patronymic'}),
      notes: h('textarea', {id: fieldIds.notes, class: 'de-input de-textarea', rows: '7', autocomplete: 'off', 'data-field': 'notes'}),
      city: h('input', {id: fieldIds.city, type: 'text', class: 'de-input', autocomplete: 'off', enterkeyhint: 'next', 'data-field': 'city'}),
      region: h('input', {id: fieldIds.region, type: 'text', class: 'de-input', autocomplete: 'off', enterkeyhint: 'next', 'data-field': 'region'}),
      country: h('input', {id: fieldIds.country, type: 'text', class: 'de-input', autocomplete: 'off', enterkeyhint: 'next', 'data-field': 'country'})
    };
    const ref = {
      cancel: h('button', {type: 'button', class: 'de-cancel', 'data-act': 'cancel'}),
      title: h('span', {class: 'de-bar-title'}),
      dirty: h('span', {class: 'de-dirty', role: 'status'}),
      save: h('button', {type: 'submit', class: 'primary de-save'}),
      heading: h('h2', {id: ids.heading, class: 'de-heading', tabindex: '-1'}),
      person: h('p', {class: 'de-person', 'data-i18n-ignore': true}),
      strip: h('div', {class: 'de-strip', role: 'group'}),
      line: h('p', {class: 'de-line'}),
      banner: h('div', {class: 'de-banner', role: 'alert', hidden: true, tabindex: '-1'}),
      summary: h('p', {class: 'de-summary', role: 'alert', hidden: true, tabindex: '-1'}),
      group: h('fieldset', {class: 'de-group'}),
      groupLegend: h('legend'),
      wait: h('p', {class: 'de-wait', role: 'status'}),
      leave: h('div', {class: 'story-confirm de-leave', role: 'alertdialog', hidden: true}),
      live: h('p', {class: 'sr-only', id: ids.live, role: 'status', 'aria-live': 'polite'})
    };
    const fields = {};  // name -> {root, label, mark, chip, polish, help, error, clash, keep, counter}
    function fieldBlock(name, {labelFor, legend = false}) {
      const f = {root: h('div', {class: 'de-field', 'data-field-block': name}), mark: h('span', {class: 'de-mark', role: 'img'}), chip: h('span', {class: 'de-chip'}),
        polishLabel: h('p', {class: 'de-polish-label'}), polishText: h('p', {class: 'de-polish-text', 'data-i18n-ignore': true}), polish: h('div', {class: 'de-polish', hidden: true}),
        help: h('p', {class: 'de-help', id: `${uid}-${name}-help`, hidden: true}), error: h('p', {class: 'de-error', id: `${uid}-${name}-error`, hidden: true}),
        keep: h('button', {type: 'button', class: 'de-keep', 'data-act': 'confirm', 'data-field': name, hidden: true}),
        clash: h('div', {class: 'de-clash', hidden: true}), counter: h('p', {class: 'de-counter', id: `${uid}-${name}-counter`, hidden: true})};
      f.label = legend ? h('legend', {class: 'de-label'}) : h('label', {class: 'de-label', for: labelFor});
      f.polish.append(f.polishLabel, f.polishText);
      return f;
    }
    fields.patronymic = fieldBlock('patronymic', {labelFor: fieldIds.patronymic});
    fields.notes = fieldBlock('notes', {labelFor: fieldIds.notes});
    fields.deathPlace = fieldBlock('deathPlace', {legend: true});
    const placeParts = {};
    for (const part of W().PARTS) placeParts[part] = {label: h('label', {class: 'de-sublabel', for: fieldIds[part]}), control: controls[part]};
    const head = f => h('div', {class: 'de-field-head'}, f.label, f.mark, f.chip);
    fields.patronymic.root.append(head(fields.patronymic), controls.patronymic, fields.patronymic.help, fields.patronymic.error, fields.patronymic.polish, fields.patronymic.keep, fields.patronymic.clash);
    const placeBody = h('fieldset', {class: 'de-place', 'aria-describedby': `${uid}-deathPlace-error`}, h('div', {class: 'de-field-head'}, fields.deathPlace.label, fields.deathPlace.mark, fields.deathPlace.chip));
    for (const part of W().PARTS) placeBody.append(h('div', {class: 'de-subfield'}, placeParts[part].label, placeParts[part].control));
    placeBody.append(fields.deathPlace.help, fields.deathPlace.error, fields.deathPlace.polish, fields.deathPlace.keep, fields.deathPlace.clash);
    fields.deathPlace.root.append(placeBody);
    fields.notes.root.append(head(fields.notes), controls.notes, fields.notes.counter, fields.notes.help, fields.notes.error, fields.notes.polish, fields.notes.keep, fields.notes.clash);
    controls.patronymic.setAttribute('aria-describedby', `${uid}-patronymic-help ${uid}-patronymic-error`);
    controls.notes.setAttribute('aria-describedby', `${uid}-notes-counter ${uid}-notes-help ${uid}-notes-error`);
    for (const part of W().PARTS) controls[part].setAttribute('aria-describedby', `${uid}-deathPlace-help ${uid}-deathPlace-error`);
    ref.group.append(ref.groupLegend, fields.patronymic.root, fields.deathPlace.root, fields.notes.root);
    const bar = h('div', {class: 'de-bar'}, ref.cancel, ref.save, ref.title, ref.dirty);
    const element = h('form', {id: 'details-edit-host', class: 'details-editor', novalidate: true, 'aria-labelledby': ids.heading, 'data-i18n-ignore': true, 'data-person': personId},
      bar,
      h('div', {class: 'de-body'}, ref.heading, ref.person, ref.strip, ref.line, ref.banner, ref.summary, ref.wait, ref.group, ref.leave, ref.live));
    ref.person.textContent = name || '';

    /* ---- helpers ---- */
    const say = message => { ref.live.textContent = ''; setTimeout(() => { if (!state.disposed) ref.live.textContent = message; }, 20); };
    const isPolish = () => state.language === 'pl';
    const changedNames = () => (state.base && state.form ? W().changed(state.form, state.base) : []);
    const dirty = () => changedNames().length > 0;
    const living = () => !!state.base?.isLiving;
    const nameText = fieldName => t(LABELS[fieldName]);
    const typedText = fieldName => (fieldName === 'deathPlace' ? placeText(Object.fromEntries(W().PARTS.map(part => [part, W().clean(state.form[part])]))) : W().clean(state.form[fieldName]) || '');
    const currentText = (edit, fieldName) => placeText(edit.fields[fieldName].value);
    const setValues = form => { for (const key of Object.keys(controls)) controls[key].value = form[key]; };

    function errorText(code, fieldName) {
      if (code === 'tooLong') return t('Tekst jest za długi (maksymalnie {value} znaków).', {value: fieldName === 'notes' ? W().LIMITS.notes : fieldName === 'patronymic' ? W().LIMITS.patronymic : W().LIMITS.deathPlacePart});
      if (code === 'cyrillic') return t('Polski tekst nie może zawierać cyrylicy.');
      return t('Ten tekst zawiera niedozwolone znaki lub podział wiersza.');
    }

    /* ---- painting: captions, marks, errors; the inputs themselves are never recreated ---- */
    function paintBanner() {
      const banner = state.banner;
      ref.banner.hidden = !banner;
      ref.banner.replaceChildren();
      if (!banner) return;
      for (const line of banner.lines) ref.banner.append(h('p', {class: 'de-banner-text', text: line}));
      if (banner.actions.length) ref.banner.append(h('div', {class: 'de-banner-actions'}, ...banner.actions.map(action => h('button', {type: 'button', 'data-act': action.act, text: action.label}))));
      ref.banner.setAttribute('role', banner.kind === 'info' ? 'status' : 'alert');
    }
    function paintLeave() {
      const leave = state.leave;
      ref.leave.hidden = !leave;
      ref.leave.replaceChildren();
      if (!leave) return;
      const question = h('p', {id: `${uid}-leave`, text: t('Masz niezapisane zmiany. Co zrobić?')});
      const keep = h('button', {type: 'button', class: 'story-confirm-safe', 'data-act': 'keep', text: t('Wróć do edycji')});
      const actions = h('div', {class: 'story-confirm-actions'}, keep);
      if (leave.kind === 'language') actions.append(h('button', {type: 'button', 'data-act': 'save-switch', text: t('Zapisz i przełącz')}));
      actions.append(h('button', {type: 'button', class: 'story-confirm-danger', 'data-act': 'discard', text: t(leave.kind === 'language' || leave.kind === 'person' ? 'Odrzuć i przełącz' : 'Odrzuć i zamknij')}));
      ref.leave.setAttribute('aria-labelledby', `${uid}-leave`);
      ref.leave.append(question, actions);
    }
    function paintField(fieldName) {
      const f = fields[fieldName], edit = state.base?.fields[fieldName];
      const keys = fieldName === 'deathPlace' ? W().PARTS : [fieldName];
      f.root.hidden = fieldName === 'deathPlace' && living();
      f.label.textContent = nameText(fieldName);
      if (fieldName === 'deathPlace') for (const part of W().PARTS) placeParts[part].label.textContent = t(LABELS[part]);
      const code = state.errors[fieldName] || (fieldName === 'deathPlace' ? W().PARTS.map(part => state.errors[part]).find(Boolean) : null);
      const bad = fieldName === 'deathPlace' ? W().PARTS.filter(part => state.errors[part]) : state.errors[fieldName] ? [fieldName] : [];
      for (const key of keys) {
        controls[key].toggleAttribute('readonly', state.busy);
        controls[key].setAttribute('aria-invalid', bad.includes(key) ? 'true' : 'false');
        controls[key].classList.toggle('de-invalid', bad.includes(key));
        if (state.status !== 'ready') controls[key].setAttribute('readonly', '');
      }
      f.error.hidden = !code;
      f.error.replaceChildren();
      if (code) f.error.append(h('span', {class: 'de-bang', 'aria-hidden': 'true', text: '!'}), document.createTextNode(' ' + errorText(code, bad[0] && !['patronymic', 'notes'].includes(bad[0]) ? 'part' : fieldName)));
      // marks, chips and the Polish source: only in a translation, only for what the server said
      const showState = edit && !isPolish() && !(fieldName === 'deathPlace' && living());
      f.mark.hidden = !showState;
      f.chip.hidden = true;
      f.polish.hidden = true;
      f.keep.hidden = true;
      if (showState) {
        const mark = W().marks[edit.state];
        f.mark.textContent = mark.char;
        f.mark.setAttribute('aria-label', t(MARK_NAMES[edit.state]));
        f.mark.dataset.state = edit.state;
        const polishText = placeText(edit.polish);
        if (edit.state === 'stale') { f.chip.hidden = false; f.chip.textContent = t('Nieaktualne'); }
        else if (edit.state === 'empty' && polishText) { f.chip.hidden = false; f.chip.textContent = t('Puste: pokazano tekst polski'); }
        if (edit.state !== 'current' && polishText) {
          f.polish.hidden = false;
          f.polishLabel.textContent = t('Tekst polski (źródło, tylko do odczytu)');
          f.polishText.textContent = polishText;
          f.polishText.dataset.readonly = 'true';
        }
        f.keep.hidden = !(edit.state === 'stale' && !changedNames().includes(fieldName) && !state.busy);
        f.keep.textContent = t('Potwierdź bez zmian');
      }
      // the help line of a removal: only when the field has a value on the server and the editor emptied it
      const emptied = edit && edit.value !== null && (fieldName === 'deathPlace' ? W().PARTS.every(part => !W().clean(state.form[part])) : !W().clean(state.form[fieldName]));
      f.help.hidden = !emptied;
      f.help.textContent = emptied ? t('Puste pole usuwa wartość: {value}', {value: nameText(fieldName)}) : '';
      if (fieldName === 'notes') {
        const info = W().counter(state.form?.notes ?? '', 'notes');
        f.counter.hidden = !info.show;
        f.counter.textContent = info.show ? `${info.count} / ${info.max}` : '';
        f.counter.classList.toggle('de-over', info.over);
      }
      // the 409: my version and the current one, field by field
      const clash = state.conflict?.clash.includes(fieldName) ? state.conflict : null;
      f.clash.hidden = !clash;
      f.clash.replaceChildren();
      if (clash) {
        f.clash.append(
          h('div', {class: 'de-clash-box'}, h('p', {class: 'de-clash-label', text: t('Twoja wersja')}), h('p', {class: 'de-clash-text', 'data-i18n-ignore': true, text: typedText(fieldName) || t('Puste')})),
          h('div', {class: 'de-clash-box de-clash-current', tabindex: '-1'}, h('p', {class: 'de-clash-label', text: t('Aktualna wersja')}), h('p', {class: 'de-clash-text', 'data-i18n-ignore': true, text: currentText(clash.current, fieldName) || t('Puste')})),
          h('button', {type: 'button', 'data-act': 'use', 'data-field': fieldName, text: t('Użyj aktualnej')}));
      }
    }
    function paintCaptions() {
      ref.cancel.textContent = t('Anuluj');
      ref.title.textContent = t('Edycja');
      ref.heading.textContent = t('Edycja');
      ref.groupLegend.textContent = t('Szczegóły');
      ref.strip.setAttribute('aria-label', t('Język edycji'));
      ref.line.textContent = t(EDITING[state.language]);
      ref.wait.hidden = state.status !== 'loading';
      ref.wait.textContent = state.status === 'loading' ? t('Wczytuję dane do edycji…') : '';
      ref.group.hidden = state.status === 'loading' || (state.status === 'failed' && (!state.base || state.base.language !== state.language));  // never the old language's text as if it were the new one
      for (const button of ref.strip.children) button.setAttribute('aria-pressed', String(button.dataset.lang === state.language));
      const isDirty = dirty();
      ref.dirty.textContent = isDirty ? t('Niezapisane zmiany') : '';
      ref.dirty.hidden = !isDirty;
      ref.save.textContent = state.busy ? t('Zapisuję…') : t('Zapisz');
      ref.save.disabled = state.busy || state.rightGone || state.status !== 'ready';
      element.setAttribute('aria-busy', String(state.busy || state.status === 'loading'));
      for (const name of W().FIELDS) paintField(name);
      ref.summary.hidden = !state.summary;
      ref.summary.textContent = state.summary ? t('Nie zapisano. Popraw zaznaczone pola.') : '';
      paintBanner();
      paintLeave();
    }

    /* ---- loading the state of the server ---- */
    async function load({focus = false} = {}) {
      const token = ++state.loadToken;
      state.status = 'loading'; state.banner = null; state.conflict = null; state.leave = null; state.errors = {}; state.summary = false;
      paintCaptions();
      let edit;
      try { edit = await page.load(personId, state.language); }
      catch (failure) {
        if (state.disposed || token !== state.loadToken || failure?.stale) return;
        state.status = 'failed';
        const kind = W().failure(failure).kind;
        state.banner = kind === 'session' ? bannerFor('session') : kind === 'forbidden' ? bannerFor('forbidden') : {kind: 'error', lines: [t('Nie udało się wczytać danych do edycji.')], actions: [{act: 'reload', label: t('Spróbuj ponownie')}]};
        if (kind === 'forbidden') state.rightGone = true;
        paintCaptions();
        ref.banner.focus({preventScroll: true});
        return;
      }
      if (state.disposed || token !== state.loadToken) return;
      state.base = edit; state.form = W().fromEdit(edit); state.status = 'ready';
      setValues(state.form); paintCaptions();
      if (focus || state.focusOnLoad) { state.focusOnLoad = false; focusFirst(); }
    }
    const focusFirst = () => { if (state.status === 'ready') controls.patronymic.focus({preventScroll: true}); else ref.heading.focus({preventScroll: true}); };

    /* ---- the banners of a write that did not happen ---- */
    function bannerFor(kind, extra = {}) {
      const retry = {act: 'retry', label: t('Spróbuj ponownie')};
      const nothing = t('Nic nie zostało zapisane; Twój tekst został w polu.');
      if (kind === 'session') return {kind, lines: [t('Sesja wygasła. Zaloguj się ponownie; Twój tekst został w polu.')], actions: [{act: 'signin', label: t('Zaloguj się')}]};
      if (kind === 'forbidden') return {kind, lines: [t('Nie masz już prawa edycji. Nic nie zostało zapisane; tekst zostaje widoczny do zamknięcia panelu.')], actions: []};
      if (kind === 'off') return {kind, lines: [t('Edycja jest teraz wyłączona.') + ' ' + nothing], actions: [retry]};
      if (kind === 'offline') return {kind, lines: [t('Brak połączenia.') + ' ' + nothing], actions: [retry]};
      if (kind === 'rate') return {kind, lines: [t('Zbyt wiele zapisów. Spróbuj za chwilę. Nic nie zostało zapisane.')], actions: [retry]};
      if (kind === 'tooLarge') return {kind, lines: [t('Tekst jest za duży do zapisania. Nic nie zostało zapisane.')], actions: []};
      if (kind === 'gone') return {kind, lines: [t('Tej osoby nie ma już w drzewie. Nic nie zostało zapisane.')], actions: []};
      if (kind === 'validation') return {kind, lines: [extra.field === 'cyrillic' ? t('Polski tekst nie może zawierać cyrylicy.') : extra.field === 'tooLong' ? t('Tekst jest za długi. Nic nie zostało zapisane.')
        : extra.field === 'living' ? t('Osoba żyje: miejsce śmierci nie może być zapisane.') : extra.field === 'notStale' ? t('To pole nie jest już nieaktualne. Wczytaj dane jeszcze raz.') : t('Ten tekst zawiera niedozwolone znaki lub podział wiersza.')],
        actions: extra.field === 'notStale' ? [{act: 'reload', label: t('Spróbuj ponownie')}] : []};
      return {kind: 'error', lines: [t('Nie udało się zapisać.') + ' ' + nothing], actions: [retry]};
    }
    function adopt(next) {
      // what the editor did not touch follows the server; what was typed stays as typed
      const mine = W().changed(state.form, state.base);
      state.form = W().useCurrent(state.form, next, W().FIELDS.filter(fieldName => !mine.includes(fieldName)));
      state.base = next;
      setValues(state.form);
    }
    function conflict(failure, sent) {
      const current = failure.edit;
      const before = state.base;
      const differing = W().differing(before, current);
      const clash = W().clashes(state.form, before, current);
      const mine = W().changed(state.form, before), others = differing.filter(name => !mine.includes(name));
      adopt(current);
      state.conflict = {current, clash, differing};
      state.errors = {}; state.summary = false;
      // Somebody else changed a field (a clash, or another field): say so. Only fields the editor changed differ and none clashes: the first answer was probably lost.
      const lines = clash.length || others.length ? [t('Ktoś zmienił tę osobę. Nic nie zostało nadpisane.')] : [t('Wczytano aktualną wersję. Sprawdź tekst i zapisz jeszcze raz.')];
      if (clash.length || others.length) lines.push(t('Różnią się: {value}', {value: differing.map(nameText).join(', ')}));
      if (!clash.length && others.length) lines.push(t('Zmieniono inne pole tej osoby; Twoje pola nie kolidują. Możesz zapisać jeszcze raz.'));
      state.banner = {kind: 'conflict', lines, actions: clash.length ? [{act: 'load', label: t('Wczytaj aktualną wersję')}] : []};
      void sent;
    }

    function focusAfterConflict() {  // the first clash is brought into view and focused; the banner (role alert) has announced the conflict already
      const box = state.conflict?.clash.length ? element.querySelector('.de-clash-current:not([hidden])') : null;
      if (box && box.offsetParent !== null) { box.focus({preventScroll: true}); box.scrollIntoView({block: 'center'}); }
      else ref.banner.focus({preventScroll: false});
    }
    async function refresh() {  // the current state of the server is read again; what was typed stays (a 409 that came without a state)
      if (state.busy || state.disposed) return;
      state.busy = true; paintCaptions(); say(t('Wczytuję dane do edycji…'));
      let current;
      try { current = await page.load(personId, state.language); }
      catch (failure) {
        if (state.disposed || failure?.stale) return;
        state.busy = false;
        const info = W().failure(failure);
        if (info.kind === 'forbidden') state.rightGone = true;
        state.banner = info.kind === 'session' ? bannerFor('session') : info.kind === 'forbidden' ? bannerFor('forbidden')
          : {kind: 'error', lines: [t('Nie udało się wczytać danych do edycji.')], actions: [{act: 'refresh', label: t('Spróbuj ponownie')}]};
        paintCaptions(); ref.banner.focus({preventScroll: false});
        return;
      }
      if (state.disposed) return;
      state.busy = false;
      conflict({edit: current}, null);
      paintCaptions(); focusAfterConflict();
    }

    /* ---- saving ---- */
    function validateForm() {
      const errors = W().validate(state.form, {language: state.language, isLiving: living()});
      state.errors = errors;
      state.summary = Object.keys(errors).length > 0;
      return !state.summary;
    }
    function focusFirstInvalid() {
      const order = ['patronymic', 'city', 'region', 'country', 'notes'];
      const first = order.find(key => state.errors[key]);
      if (first) controls[first].focus({preventScroll: false});
    }
    async function submit({confirm = [], thenSwitch = null} = {}) {
      if (state.busy || state.disposed || state.status !== 'ready' || state.rightGone) return false;
      state.leave = null;
      if (!confirm.length) {
        if (!validateForm()) { paintCaptions(); focusFirstInvalid(); return false; }
      }
      const base = state.base;
      const body = W().request({language: state.language, baseVersion: base.version, form: confirm.length ? W().fromEdit(base) : state.form, edit: base, confirm});
      if (!Object.keys(body.fields).length && !body.confirm.length) {  // nothing changed: nothing is sent
        say(t('Nic nie zmieniono.'));
        if (thenSwitch) { await page.switchLanguage(thenSwitch); return true; }
        page.saved(null, {message: t('Nic nie zmieniono.'), stay: false});
        return true;
      }
      state.busy = true; state.banner = null; state.conflict = null; state.errors = {}; state.summary = false;
      paintCaptions(); say(t('Zapisuję…'));
      let result;
      try { result = await page.save(personId, body); }
      catch (failure) {
        if (state.disposed || failure?.stale) return false;
        state.busy = false;
        const info = W().failure(failure);
        if (info.kind === 'conflict' && failure.edit) conflict(failure, body);
        else {
          if (info.kind === 'forbidden') state.rightGone = true;
          state.banner = info.kind === 'conflict' ? {kind: 'conflict', lines: [t('Ktoś zmienił tę osobę. Nic nie zostało nadpisane.')], actions: [{act: 'refresh', label: t('Wczytaj aktualną wersję')}]} : bannerFor(info.kind, info);  // a 409 without a usable state: never a retry with the same stale version
        }
        paintCaptions();
        if (state.banner) focusAfterConflict();
        return false;
      }
      if (state.disposed) return false;
      state.busy = false;
      const confirmedOnly = confirm.length > 0;
      adopt(result.edit);
      const message = composeMessage(result, confirmedOnly);
      if (confirmedOnly || thenSwitch) {
        paintCaptions(); say(message);
        page.saved(result, {message, stay: true});
        if (thenSwitch) await page.switchLanguage(thenSwitch);
        else keepFocusAfterConfirm();
        return true;
      }
      page.saved(result, {message, stay: false});
      return true;
    }
    const keepFocusAfterConfirm = () => { controls.patronymic.focus({preventScroll: true}); };
    function composeMessage(result, confirmedOnly) {
      if (confirmedOnly) return t('Potwierdzono tłumaczenie bez zmian.');
      if (result.unchanged) return t('Nic nie zmieniono.');
      const parts = [t('Zapisano zmiany w szczegółach.')];
      if (result.staleLanguages.length) parts.push(t('Nieaktualne tłumaczenia: {value}.', {value: result.staleLanguages.map(code => code.toUpperCase()).join(', ')}));
      parts.push(t('Publiczna strona nie zmieni się do czasu publikacji.'));
      return parts.join(' ');
    }

    /* ---- leaving with text typed ---- */
    function ask(kind, run, lang) {
      state.leave = {kind, run, lang, returnTo: element.contains(document.activeElement) ? document.activeElement : null};
      state.banner = state.banner?.kind === 'conflict' ? null : state.banner;
      paintCaptions();
      ref.leave.querySelector('.story-confirm-safe')?.focus({preventScroll: false});
    }
    function keepEditing() {
      const leave = state.leave;
      state.leave = null; paintCaptions();
      if (leave?.kind === 'back') page.restoreEntry();
      (leave?.returnTo?.isConnected ? leave.returnTo : controls.patronymic).focus({preventScroll: true});
    }
    function leaveNow(run) { page.close('discard', run); }
    function requestLeave(run, kind = 'close') {
      if (state.busy || state.disposed) return;
      if (!dirty()) { page.close('cancel', run); return; }
      ask(kind, run);
    }
    function requestLanguage(code) {
      if (state.busy || state.disposed || code === state.language || !W().LANGUAGES.includes(code)) return;
      if (!dirty()) { page.switchLanguage(code); return; }
      ask('language', () => page.switchLanguage(code), code);
    }
    function escape() {
      if (state.busy || state.disposed) return;
      if (state.leave) { keepEditing(); return; }
      requestLeave(null, 'cancel');
    }
    function popped() {
      if (state.disposed) return;
      if (state.busy) { page.restoreEntry(); return; }
      if (!dirty()) { page.close('cancel', null); return; }
      ask('back', null);
    }

    /* ---- wiring ---- */
    for (const key of Object.keys(controls)) {
      controls[key].addEventListener('input', () => {
        if (state.busy) return;
        state.form[key] = controls[key].value;
        if (Object.keys(state.errors).length) {  // a mistake that was shown goes away as soon as it is mended; no new one is shown before «Zapisz»
          const now = W().validate(state.form, {language: state.language, isLiving: living()});
          for (const code of Object.keys(state.errors)) if (!now[code]) delete state.errors[code];
          if (!Object.keys(state.errors).length) state.summary = false;
        }
        paintCaptions();
      });
      if (key !== 'notes') controls[key].addEventListener('keydown', event => {  // Enter in a line moves on; only «Zapisz» saves
        if (event.key !== 'Enter' || event.isComposing) return;
        event.preventDefault();
        const order = ['patronymic', ...(living() ? [] : W().PARTS), 'notes'], next = order[order.indexOf(key) + 1];
        controls[next]?.focus();
      });
    }
    element.addEventListener('submit', event => { event.preventDefault(); submit(); });
    element.addEventListener('click', event => {
      const target = event.target.closest?.('[data-act]');
      if (!target || !element.contains(target)) return;
      const act = target.dataset.act, fieldName = target.dataset.field;
      if (act === 'cancel') { requestLeave(null, 'cancel'); }
      else if (act === 'language') requestLanguage(target.dataset.lang);
      else if (act === 'keep') keepEditing();
      else if (act === 'discard') { const leave = state.leave; if (leave?.kind === 'language') { state.form = W().fromEdit(state.base); setValues(state.form); state.leave = null; paintCaptions(); leave.run(); } else { state.leave = null; leaveNow(leave?.run); } }
      else if (act === 'save-switch') { const lang = state.leave?.lang; state.leave = null; submit({thenSwitch: lang}); }
      else if (act === 'confirm') submit({confirm: [fieldName]});
      else if (act === 'retry') submit();
      else if (act === 'reload') load({focus: true});
      else if (act === 'refresh') refresh();
      else if (act === 'use') {
        state.form = W().useCurrent(state.form, state.conflict.current, [fieldName]); setValues(state.form);
        state.conflict.clash = state.conflict.clash.filter(item => item !== fieldName);
        if (!state.conflict.clash.length) state.banner = {kind: 'conflict', lines: [t('Ktoś zmienił tę osobę. Nic nie zostało nadpisane.'), t('Zmieniono inne pole tej osoby; Twoje pola nie kolidują. Możesz zapisać jeszcze raz.')], actions: []};
        paintCaptions(); say(t('Wczytano aktualną wersję.'));
        (fieldName === 'deathPlace' ? controls.city : controls[fieldName]).focus({preventScroll: true});
      } else if (act === 'load') {
        const current = state.conflict.current, names = state.conflict.clash;
        state.form = W().useCurrent(state.form, current, names); setValues(state.form);
        state.conflict = null; state.banner = null; paintCaptions(); say(t('Wczytano aktualną wersję.'));
        controls.patronymic.focus({preventScroll: true});
      } else if (act === 'signin') {
        if (state.signingIn) return;
        state.signingIn = true;
        page.signIn().then(() => {
          if (state.disposed) return;
          state.banner = {kind: 'info', lines: [t('Zalogowano. Możesz zapisać jeszcze raz.')], actions: []}; paintCaptions(); say(t('Zalogowano. Możesz zapisać jeszcze raz.'));
        }, () => {}).finally(() => { state.signingIn = false; });
      }
    });
    const beforeUnload = event => { if (dirty() && !state.disposed) { event.preventDefault(); event.returnValue = ''; } };
    window.addEventListener('beforeunload', beforeUnload);
    function dispose() {
      if (state.disposed) return;
      state.disposed = true;
      window.removeEventListener('beforeunload', beforeUnload);
    }

    ref.strip.append(...LANGUAGES.map(([code, label]) => h('button', {type: 'button', class: 'de-lang', 'data-act': 'language', 'data-lang': code, lang: code, text: label})));
    paintCaptions();
    load({focus: true});
    return {
      element, personId, headingId: ids.heading,
      dirty, requestLanguage, requestLeave, escape, popped, dispose,
      paint() { paintCaptions(); },
      languageChanged() { state.language = page.language(); state.focusOnLoad = false; load(); },
      focusFirst, focusHeading() { ref.heading.focus({preventScroll: true}); },
      get busy() { return state.busy; },
      get disposed() { return state.disposed; },
      get language() { return state.language; },
      get leaving() { return !!state.leave; }
    };
  }

  return {open};
})();
