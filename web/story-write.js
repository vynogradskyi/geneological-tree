/* Writing a family story (STORY-033): the rules of the form, the request of the API and the draft on the device. No DOM
   and no network here (the editor draws, the page sends), so every rule can be checked in Node.

   Limits (the mirror of platform-api, familyTree/story@1 — the server decides, the client only says it early):
   title 1..200 and text 1..20 000 Unicode code points, 1..50 participants; a title or a text of whitespace only is empty.
   The author's text is kept exactly as written; only the ends of the title and of the text are trimmed and the line
   breaks of the text are written as \n.

   GenealogyStoryWrite.LIMITS                         {title, text, participants}
   GenealogyStoryWrite.normalize(form)                {title, text, participants} as it is sent
   GenealogyStoryWrite.validate(form)                 {title?, text?, participants?}: 'required' | 'tooLong' | 'tooMany' | 'invalid'
   GenealogyStoryWrite.request(form, {id, language, baseVersion})   the body of POST (id) or PUT (baseVersion)
   GenealogyStoryWrite.fromStory(story)               the form of a story to edit (a mention becomes its plain text)
   GenealogyStoryWrite.same(a, b)                     the same form (the dirty check of the editor)
   GenealogyStoryWrite.newId()                        a story id: 20 characters [A-Za-z0-9]
   GenealogyStoryWrite.failure(error)                 {kind, field?} of a SourceError of a write (what the screen says)
   GenealogyStoryWrite.drafts({storage, flagged, now})   the draft of a NEW story, one per account:
       key familyTree.storyDraft.<uid>, value {v, title, text, participants: [personId], photos?: how many photos
       the form had (STORY-034: a number only, the photos are never kept), savedAt} — nothing else
       bind(uid)    the account of the family mode: the drafts of every other account are deleted
       unbind()     nobody (sign-out, another account, revoked access, a guest): every draft is deleted, writes stop
       read()       the draft of the bound account or null (a damaged record is deleted and counts as none)
       write(form)  saves it; returns the saved record, or null when it could not be saved or nobody is bound or the
                    browser is no longer signed in (the flag of another tab says so)
       remove()     deletes the draft of the bound account
       purge()      deletes every draft whoever it belongs to (a guest page)
       has(), available() */
window.GenealogyStoryWrite = (() => {
  const LIMITS = Object.freeze({title: 200, text: 20000, participants: 50});
  const PREFIX = 'familyTree.storyDraft.';
  const DRAFT_MAX = Object.freeze({chars: 1000000, participants: 1000});  // a generous bound of a draft on the device, not a story limit
  const PERSON = /^person_[0-9]{4,}$/, ID_CHARS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';
  const lines = value => String(value ?? '').replace(/\r\n?/g, '\n');
  const length = value => [...value].length;
  const LONE_SURROGATE = /[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/;
  const storable = value => !value.includes('\u0000') && !LONE_SURROGATE.test(value);

  function normalize(form) {
    const seen = new Set(), participants = [];
    for (const id of form.participants || []) if (!seen.has(id)) { seen.add(id); participants.push(id); }
    return {title: lines(form.title).trim(), text: lines(form.text).trim(), participants};
  }
  function validate(form) {
    const value = normalize(form), errors = {};
    if (!value.title) errors.title = 'required';
    else if (length(value.title) > LIMITS.title) errors.title = 'tooLong';
    else if (!storable(value.title)) errors.title = 'invalid';
    if (!value.text) errors.text = 'required';
    else if (length(value.text) > LIMITS.text) errors.text = 'tooLong';
    else if (!storable(value.text)) errors.text = 'invalid';
    if (!value.participants.length) errors.participants = 'required';
    else if (value.participants.length > LIMITS.participants) errors.participants = 'tooMany';
    return errors;
  }
  /* POST: {id, title, language, body, participants}; PUT: the same with baseVersion instead of id. The people are added
     by the button (via 'plus'); marks in the text are STORY-035. */
  const flat = story => story.body.map(segment => (segment.type === 'text' ? segment.text : segment.text || segment.savedName)).join('');
  function request(form, {id, language, baseVersion, base, photos}) {
    const value = normalize(form);
    // An edit that leaves the text as it was keeps the marks of the story (and how each person was added).
    // The server wants 'mention' in a person's via exactly when the body marks that person, and every marked person to be a participant:
    // so the marks stay only while the text is the same and every marked person is still a participant.
    const marked = new Set((base?.body || []).filter(segment => segment.type === 'mention').map(segment => segment.personId));
    const keep = !!base && lines(flat(base)).trim() === value.text && [...marked].every(personId => value.participants.includes(personId));
    const body = keep ? base.body.map(segment => (segment.type === 'text' ? {type: 'text', text: segment.text} : {type: 'mention', personId: segment.personId, text: segment.text ?? null}))
      : [{type: 'text', text: value.text}];
    const via = new Map((base?.participants || []).map(item => [item.personId, item.via]));
    return {...(id !== undefined ? {id} : {baseVersion}), title: value.title, language, body,
      participants: value.participants.map(personId => {
        const known = (via.get(personId) || []).filter(kind => keep || kind !== 'mention');
        return {personId, via: known.length ? [...known] : ['plus']};
      }),
      // The photos of the story (STORY-034): the ids of the files in the order of the author; without the field the server
      // keeps the stored photos, with an empty list it removes them.
      ...(Array.isArray(photos) ? {photos: photos.map(photo => ({fileId: photo.fileId}))} : {})};
  }
  function fromStory(story) {
    return {title: story.title,
      text: story.body.map(segment => (segment.type === 'text' ? segment.text : segment.text || segment.savedName)).join(''),
      participants: story.participants.map(item => item.personId)};
  }
  const same = (a, b) => lines(a.title) === lines(b.title) && lines(a.text) === lines(b.text)
    && a.participants.length === b.participants.length && a.participants.every((id, index) => id === b.participants[index]);

  function newId(random) {
    let id = '';
    if (random) { for (let index = 0; index < 20; index++) id += ID_CHARS[Math.floor(random() * ID_CHARS.length)]; return id; }
    const bytes = new Uint8Array(20), crypto = globalThis.crypto;
    if (crypto?.getRandomValues) crypto.getRandomValues(bytes);
    else for (let index = 0; index < bytes.length; index++) bytes[index] = Math.floor(Math.random() * 256);
    for (const byte of bytes) id += ID_CHARS[byte % ID_CHARS.length];
    return id;
  }

  /* What the screen says about a failed write. kind: network | rate | server | auth | forbidden | not_linked | gone |
     version_conflict | story_exists | unknown_person | invalid | photo (a photo the server refused: {code, index}), or a
     field of the form (title | text | participants). */
  function failure(error) {
    const code = error?.code;
    switch (error?.type) {
      case 'network': return {kind: 'network'};
      case 'rate': return {kind: 'rate'};
      case 'auth': return {kind: 'auth'};
      case 'forbidden': return {kind: code === 'not_linked' ? 'not_linked' : 'forbidden'};
      case 'notfound': return {kind: 'gone'};
      case 'conflict': return {kind: code === 'story_exists' ? 'story_exists' : 'version_conflict'};
      case 'toolarge': return {kind: 'field', field: 'text'};
      case 'validation': {
        const field = {title_invalid: 'title', text_invalid: 'text', participants_invalid: 'participants'}[code];
        if (field) return {kind: 'field', field};
        if (['photo_missing', 'photo_too_large', 'photo_type', 'photo_unreadable', 'photos_invalid'].includes(code)) return {kind: 'photo', code, index: Number.isInteger(error.index) ? error.index : null};
        return {kind: code === 'unknown_person' ? 'unknown_person' : 'invalid'};
      }
      default: return {kind: 'server'};
    }
  }

  /* The draft of a new story on this device. Only the title, the text and the ids of the participants: no photos and
     nothing else about the family. */
  function drafts({storage, flagged, now} = {}) {
    let uid = null, broken = false;
    const area = () => { try { return storage ?? window.localStorage; } catch { return null; } };
    const keys = () => {
      const place = area(), found = [];
      try { for (let index = 0; index < place.length; index++) { const key = place.key(index); if (key?.startsWith(PREFIX)) found.push(key); } } catch {}
      return found;
    };
    const drop = key => { try { area().removeItem(key); } catch {} };
    const purgeExcept = keep => { for (const key of keys()) if (key !== keep) drop(key); };
    const own = () => (uid ? PREFIX + uid : null);
    function valid(value) {
      return value && typeof value === 'object' && value.v === 1 && typeof value.title === 'string' && typeof value.text === 'string'
        && Array.isArray(value.participants) && value.participants.length <= DRAFT_MAX.participants && value.participants.every(id => typeof id === 'string' && PERSON.test(id))
        && (value.photos === undefined || (Number.isInteger(value.photos) && value.photos >= 0 && value.photos <= 3))  // how many photos there were (STORY-034): never the photos
        && typeof value.savedAt === 'string' && !Number.isNaN(Date.parse(value.savedAt))
        && value.title.length <= DRAFT_MAX.chars && value.text.length <= DRAFT_MAX.chars;  // over the story limits is still the author's text: Save says «too long», nothing is lost
    }
    return {
      bind(next) { uid = typeof next === 'string' && next ? next : null; purgeExcept(own()); },  // no account id: no draft at all, and every draft is deleted (the privacy-safe side)
      unbind() { uid = null; purgeExcept(null); },
      purge() { purgeExcept(null); },
      get uid() { return uid; },
      read() {
        const key = own();
        if (!key) return null;
        let raw = null, value = null;
        try { raw = area().getItem(key); } catch { return null; }
        if (raw === null) return null;
        try { value = JSON.parse(raw); } catch { value = null; }
        if (!valid(value)) { drop(key); return null; }
        return {title: value.title, text: value.text, participants: [...value.participants], ...(value.photos ? {photos: value.photos} : {}), savedAt: value.savedAt};
      },
      has() { const key = own(); try { return !!key && area().getItem(key) !== null; } catch { return false; } },
      write(form) {
        const key = own();
        if (!key || (flagged && !flagged()) || String(form.title ?? '').length > DRAFT_MAX.chars || String(form.text ?? '').length > DRAFT_MAX.chars || form.participants.length > DRAFT_MAX.participants) return null;
        const record = {v: 1, title: String(form.title ?? ''), text: String(form.text ?? ''), participants: [...form.participants],
          ...(form.photos > 0 ? {photos: Math.min(3, Math.floor(form.photos))} : {}), savedAt: new Date((now || Date.now)()).toISOString()};
        try { area().setItem(key, JSON.stringify(record)); broken = false; } catch { broken = true; return null; }
        return {title: record.title, text: record.text, participants: record.participants, ...(record.photos ? {photos: record.photos} : {}), savedAt: record.savedAt};
      },
      remove() { const key = own(); if (key) drop(key); },
      available() { return !!uid && !broken && !!area(); }
    };
  }

  return {LIMITS, PREFIX, normalize, validate, request, fromStory, same, newId, failure, drafts};
})();
