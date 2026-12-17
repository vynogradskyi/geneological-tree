/* Editing the Details of a person on the site (STORY-045): the rules of the form, the request of the API and the reading of its answers.
   No DOM and no network here (web/details-edit.js draws, the page sends), so every rule is checked in Node (tests/test_details_write.cjs).

   The contract is tests/fixtures/details-edit/contract.json (an identical copy lives in platform, `familyTree/details-contract@1`): three
   fields, `patronymic` and `notes` (plain text) and `deathPlace` (city, region, country). Limits (developer-chosen, the server decides,
   the page only says it early): patronymic 80, each part of the death place 120, notes 5000 Unicode code points after CRLF becomes LF and
   the ends are trimmed; patronymic and the parts refuse a line break and a tab; control characters and lone surrogates are refused;
   no zero-width or bidi marks (U+200B-200F, U+202A-202E, U+2066-2069, U+FEFF); no Cyrillic (U+0400-052F, U+1C80-1C8F, U+2DE0-2DFF, U+A640-A69F) in a Polish value; an empty value or spaces, tabs and line breaks only removes the field. The counter of the notes shows from 90 % of the limit.

   The form: {patronymic, notes, city, region, country}, all strings ('' = no value), as the editor sees it. `base` is the state of the
   server the form was made from (familyTree/details-edit@1, per field {state, value, polish, version}).

   GenealogyDetailsEditWrite
     LIMITS, FIELDS, PARTS, LANGUAGES
     normalize(text)                      CRLF -> LF, the ends trimmed
     length(text)                         Unicode code points
     clean(text)                          the normalized text, or null when it is empty
     fromEdit(edit)                       the form of a state of the server (the value of every field)
     check(kind, text, language)          null | 'tooLong' | 'invalid' | 'cyrillic'; kind: 'patronymic' | 'notes' | 'part'
     validate(form, {language, isLiving}) {patronymic?, notes?, city?, region?, country?} -> 'tooLong' | 'invalid' | 'cyrillic'
     changed(form, edit)                  the fields whose text differs from the state of the server ('deathPlace' is not asked for a living person)
     request({language, baseVersion, form, edit, confirm})   the body of PUT: only the changed fields (a removed one is null, a place is all three parts)
     counter(text, kind)                  {show, count, max, over}: the counter of a field with a limit
     differing(before, current)           the fields whose version of the server differs between two states (a 409)
     clashes(form, before, current)       the differing fields that the editor changed and whose text is not the current one (the choice of the 409)
     useCurrent(form, current, fields)    the form with the current value of these fields
     failure(error)                       what the screen says about a SourceError of a write or a read: {kind, code?}
     marks                                state -> {char, key}: the mark of a field by a character, not by colour only */
window.GenealogyDetailsEditWrite = (() => {
  const LIMITS = Object.freeze({patronymic: 80, deathPlacePart: 120, notes: 5000, bodyBytes: 32768, counterFromPercent: 90});
  const FIELDS = Object.freeze(['patronymic', 'notes', 'deathPlace']), PARTS = Object.freeze(['city', 'region', 'country']);
  const LANGUAGES = Object.freeze(['pl', 'ru', 'en', 'uk']), SCHEMA = 'familyTree/details-write@1';
  const MAX = {patronymic: LIMITS.patronymic, notes: LIMITS.notes, part: LIMITS.deathPlacePart};
  const CONTROL = /[\u0000-\u0008\u000B-\u001F\u007F-\u009F\u2028\u2029]/;
  const LONE_SURROGATE = /[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/;
  const CYRILLIC = /[\u0400-\u052F\u1C80-\u1C8F\u2DE0-\u2DFF\uA640-\uA69F]/;
  const INVISIBLE = /[\u200B-\u200F\u202A-\u202E\u2066-\u2069\uFEFF]/;  // zero-width and bidi marks: refused like control characters
  const BLANK = /^[ \t\r\n]*$/;  // spaces, tabs and line breaks only: removes the field, also in a single-line one
  const marks = Object.freeze({current: Object.freeze({char: '✓', key: 'current'}), stale: Object.freeze({char: '!', key: 'stale'}), empty: Object.freeze({char: '○', key: 'empty'})});

  const normalize = text => String(text ?? '').replace(/\r\n/g, '\n').trim();
  const length = text => [...String(text ?? '')].length;
  const clean = text => { const value = normalize(text); return value === '' ? null : value; };

  const placeOf = value => (value && typeof value === 'object' ? value : {});
  function fromEdit(edit) {
    const fields = edit.fields, place = placeOf(fields.deathPlace.value);
    return {patronymic: fields.patronymic.value ?? '', notes: fields.notes.value ?? '', city: place.city ?? '', region: place.region ?? '', country: place.country ?? ''};
  }

  function check(kind, text, language) {
    const raw = String(text ?? '');
    if (LONE_SURROGATE.test(raw)) return 'invalid';
    if (BLANK.test(raw)) return null;
    if (INVISIBLE.test(raw)) return 'invalid';
    if (kind !== 'notes' && /[\r\n\t]/.test(raw)) return 'invalid';
    const value = normalize(raw);
    if (value === '') return null;
    if (CONTROL.test(value)) return 'invalid';
    if (length(value) > MAX[kind]) return 'tooLong';
    if (language === 'pl' && CYRILLIC.test(value)) return 'cyrillic';
    return null;
  }
  function validate(form, {language, isLiving = false} = {}) {
    const errors = {};
    const patronymic = check('patronymic', form.patronymic, language), notes = check('notes', form.notes, language);
    if (patronymic) errors.patronymic = patronymic;
    if (notes) errors.notes = notes;
    if (!isLiving) for (const part of PARTS) { const code = check('part', form[part], language); if (code) errors[part] = code; }
    return errors;
  }

  const same = (a, b) => (clean(a) ?? '') === (clean(b) ?? '');
  function changed(form, edit) {
    const base = fromEdit(edit), names = [];
    if (!same(form.patronymic, base.patronymic)) names.push('patronymic');
    if (!same(form.notes, base.notes)) names.push('notes');
    if (!edit.isLiving && PARTS.some(part => !same(form[part], base[part]))) names.push('deathPlace');
    return names;
  }
  function valueOf(form, name) {
    if (name !== 'deathPlace') return clean(form[name]);
    const place = Object.fromEntries(PARTS.map(part => [part, clean(form[part])]));
    return PARTS.every(part => place[part] === null) ? null : place;
  }
  function request({language, baseVersion, form, edit, confirm = []}) {
    const fields = {};
    for (const name of changed(form, edit)) fields[name] = valueOf(form, name);
    return {schema: SCHEMA, language, baseVersion, fields, confirm: FIELDS.filter(name => confirm.includes(name))};
  }

  function counter(text, kind = 'notes') {
    const max = MAX[kind], count = length(normalize(text));
    return {show: count >= Math.ceil(max * LIMITS.counterFromPercent / 100), count, max, over: count > max};
  }

  const differing = (before, current) => FIELDS.filter(name => before.fields[name].version !== current.fields[name].version);
  function clashes(form, before, current) {
    const mine = changed(form, before), now = fromEdit(current);
    return differing(before, current).filter(name => mine.includes(name)
      && (name === 'deathPlace' ? PARTS.some(part => !same(form[part], now[part])) : !same(form[name], now[name])));
  }
  function useCurrent(form, current, names) {
    const now = fromEdit(current), next = {...form};
    for (const name of names) for (const key of name === 'deathPlace' ? PARTS : [name]) next[key] = now[key];
    return next;
  }

  /* SourceError (web/data-source.js) of a request of the editing -> what the screen says. */
  function failure(error) {
    const type = error?.type, status = error?.status, code = error?.code ?? null;
    if (type === 'auth') return {kind: 'session'};
    if (type === 'forbidden') return {kind: 'forbidden'};
    if (type === 'conflict') return {kind: 'conflict'};
    if (type === 'network') return {kind: 'offline'};
    if (type === 'rate') return {kind: 'rate'};
    if (type === 'toolarge') return {kind: 'tooLarge'};
    if (type === 'notfound') return {kind: 'gone'};
    if (status === 503 && code === 'editing_off') return {kind: 'off'};
    if (type === 'validation') {
      const kinds = {text_too_long: 'tooLong', text_invalid: 'invalid', cyrillic_in_polish: 'cyrillic', death_place_living: 'living', not_stale: 'notStale'};
      return {kind: 'validation', code, field: kinds[code] || 'invalid'};
    }
    return {kind: 'error'};
  }

  return {LIMITS, FIELDS, PARTS, LANGUAGES, SCHEMA, marks, normalize, length, clean, fromEdit, check, validate, changed, request, counter, differing, clashes, useCurrent, failure};
})();
