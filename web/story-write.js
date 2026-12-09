/* Writing a family story (STORY-033): the rules of the form, the request of the API and the draft on the device. No DOM
   and no network here (the editor draws, the page sends), so every rule can be checked in Node.

   Limits (the mirror of platform-api, familyTree/story@1 — the server decides, the client only says it early):
   title 1..200 and text 1..20 000 Unicode code points, 1..50 participants; a title or a text of whitespace only is empty.
   The author's text is kept exactly as written; only the ends of the title and of the text are trimmed and the line
   breaks of the text are written as \n.

   The form (STORY-035): {title, body, participants: [personId], plus: [personId]}. body is the text of the story as segments,
   {type:'text', text} and {type:'mention', personId, text: own display text | null}; a person is marked when the body has a
   mention of them; plus lists the people added by the button (they may be marked as well). A text of 20 000 code points
   counts the text segments only, as the server does.

   GenealogyStoryWrite.LIMITS                         {title, text, participants, mention, marks, segments}
   GenealogyStoryWrite.normalizeBody(body)            the body as it is sent: LF, text segments merged, the ends of the text trimmed, own texts trimmed
   GenealogyStoryWrite.canonBody(body)                the same without trimming (what the author sees)
   GenealogyStoryWrite.bodyKey(body)                  a string that is equal for equal bodies
   GenealogyStoryWrite.markCounts(body)               Map personId → number of marks
   GenealogyStoryWrite.normalize(form)                {title, body, participants, plus} as it is sent
   GenealogyStoryWrite.validate(form)                 {title?, text?, participants?}: 'required' | 'tooLong' | 'tooMany' | 'tooManyMarks' | 'invalid'
   GenealogyStoryWrite.request(form, {id, language, baseVersion})   the body of POST (id) or PUT (baseVersion)
   GenealogyStoryWrite.fromStory(story)               the form of a story to edit (marks and the way each person was added are kept)
   GenealogyStoryWrite.same(a, b)                     the same form (the dirty check of the editor)
   GenealogyStoryWrite.newId()                        a story id: 20 characters [A-Za-z0-9] (a comment id the same)
   GenealogyStoryWrite.normalizeComment(text)         a comment as it is sent (STORY-037): LF, the ends trimmed
   GenealogyStoryWrite.validateComment(text)          null | 'required' | 'tooLong' | 'invalid' (blank; over COMMENT_MAX code points; NUL or a lone surrogate)
   GenealogyStoryWrite.commentRequest({id, language, body})   the body of POST /stories/<id>/comments: exactly these three keys, body normalized
   GenealogyStoryWrite.COMMENT_MAX                    2000 code points (the server: the same, and 200 comments per story)
   GenealogyStoryWrite.failure(error)                 {kind, field?} of a SourceError of a write (what the screen says)
   GenealogyStoryWrite.drafts({storage, flagged, now})   the draft of a NEW story, one per account:
       key familyTree.storyDraft.<uid>, value {v: 2, title, body: [segment], participants: [personId], plus: [personId],
       photos?: how many photos the form had (STORY-034: a number only, the photos are never kept), savedAt} — nothing
       else (a mark is the person id and the own text, never a name). A record of v 1 {title, text, participants} is read as
       a text without marks, every participant added by the button.
       bind(uid)    the account of the family mode: the drafts of every other account are deleted
       unbind()     nobody (sign-out, another account, revoked access, a guest): every draft is deleted, writes stop
       read()       the draft of the bound account or null (a damaged record is deleted and counts as none)
       write(form)  saves it; returns the saved record, or null when it could not be saved or nobody is bound or the
                    browser is no longer signed in (the flag of another tab says so)
       remove()     deletes the draft of the bound account
       purge()      deletes every draft whoever it belongs to (a guest page)
       has(), available() */
window.GenealogyStoryWrite = (() => {
  const LIMITS = Object.freeze({title: 200, text: 20000, participants: 50, mention: 100, marks: 200, segments: 2000});
  const COMMENT_MAX = 2000;  // a comment (STORY-037): code points; 200 comments per story are checked by the server
  const PREFIX = 'familyTree.storyDraft.';
  const DRAFT_MAX = Object.freeze({chars: 1000000, participants: 1000, segments: 6000, marks: 1000});  // a generous bound of a draft on the device, not a story limit
  const PERSON = /^person_[0-9]{4,}$/, ID_CHARS = 'ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789';
  const lines = value => String(value ?? '').replace(/\r\n?/g, '\n');
  const length = value => [...value].length;
  const LONE_SURROGATE = /[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/;
  const storable = value => !value.includes('\u0000') && !LONE_SURROGATE.test(value);

  /* ---- the body: text and marks ---- */
  const strip = value => String(value ?? '').replace(/\u200B/g, '');
  const isMark = segment => segment?.type === 'mention';
  const own = value => { const text = lines(strip(value)).trim(); return text || null; };
  // The same body without the empty pieces and with the neighbour texts joined; trim: the ends of the whole text (what is sent).
  function canonBody(body, trim = false) {
    const out = [];
    for (const segment of body || []) {
      if (isMark(segment)) out.push({type: 'mention', personId: segment.personId, text: trim ? own(segment.text) : (segment.text ?? null)});
      else {
        const text = lines(strip(segment.text));
        if (!text) continue;
        if (out.length && out[out.length - 1].type === 'text') out[out.length - 1].text += text; else out.push({type: 'text', text});
      }
    }
    if (trim) {
      if (out[0]?.type === 'text') out[0].text = out[0].text.trimStart();
      const last = out[out.length - 1];
      if (last?.type === 'text') last.text = last.text.trimEnd();
      return out.filter(segment => isMark(segment) || segment.text);
    }
    return out;
  }
  const normalizeBody = body => canonBody(body, true);
  const bodyKey = body => JSON.stringify(canonBody(body).map(segment => (isMark(segment) ? [segment.personId, segment.text] : segment.text)));
  const textOf = body => body.filter(segment => !isMark(segment)).map(segment => segment.text).join('');
  function markCounts(body) {
    const counts = new Map();
    for (const segment of body || []) if (isMark(segment)) counts.set(segment.personId, (counts.get(segment.personId) || 0) + 1);
    return counts;
  }

  function normalize(form) {
    const seen = new Set(), participants = [];
    for (const id of form.participants || []) if (!seen.has(id)) { seen.add(id); participants.push(id); }
    return {title: lines(form.title).trim(), body: normalizeBody(form.body), participants, plus: (form.plus || []).filter((id, at, all) => seen.has(id) && all.indexOf(id) === at)};
  }
  function validate(form) {
    const value = normalize(form), errors = {}, text = textOf(value.body), marks = value.body.filter(isMark);
    if (!value.title) errors.title = 'required';
    else if (length(value.title) > LIMITS.title) errors.title = 'tooLong';
    else if (!storable(value.title)) errors.title = 'invalid';
    if (!value.body.length) errors.text = 'required';
    else if (length(text) > LIMITS.text) errors.text = 'tooLong';
    else if (marks.length > LIMITS.marks || value.body.length > LIMITS.segments) errors.text = 'tooManyMarks';
    else if (!storable(text) || marks.some(mark => mark.text && (length(mark.text) > LIMITS.mention || !storable(mark.text)))) errors.text = 'invalid';
    if (!value.participants.length) errors.participants = 'required';
    else if (value.participants.length > LIMITS.participants) errors.participants = 'tooMany';
    return errors;
  }
  /* POST: {id, title, language, body, participants}; PUT: the same with baseVersion instead of id. A person's via is
     'mention' when the body marks them (the server wants exactly that) and 'plus' when the button added them or nothing
     marks them. The server adds the saved names. */
  function request(form, {id, language, baseVersion, photos}) {
    const value = normalize(form), marked = markCounts(value.body), added = new Set(value.plus);
    return {...(id !== undefined ? {id} : {baseVersion}), title: value.title, language,
      body: value.body.map(segment => (isMark(segment) ? {type: 'mention', personId: segment.personId, text: segment.text} : {type: 'text', text: segment.text})),
      participants: value.participants.map(personId => ({personId, via: [...(marked.has(personId) ? ['mention'] : []), ...(added.has(personId) || !marked.has(personId) ? ['plus'] : [])]})),
      // The photos of the story (STORY-034): the ids of the files in the order of the author; without the field the server
      // keeps the stored photos, with an empty list it removes them.
      ...(Array.isArray(photos) ? {photos: photos.map(photo => ({fileId: photo.fileId}))} : {})};
  }
  function fromStory(story) {
    return {title: story.title,
      body: story.body.map(segment => (isMark(segment) ? {type: 'mention', personId: segment.personId, text: segment.text ?? null} : {type: 'text', text: segment.text})),
      participants: story.participants.map(item => item.personId),
      plus: story.participants.filter(item => item.via.includes('plus')).map(item => item.personId)};
  }
  const sameList = (a, b) => a.length === b.length && a.every((id, index) => id === b[index]);
  const same = (a, b) => lines(a.title) === lines(b.title) && bodyKey(a.body) === bodyKey(b.body)
    && sameList(a.participants, b.participants) && sameList([...(a.plus || [])].sort(), [...(b.plus || [])].sort());

  /* A comment (STORY-037): the text is kept as written, only the line breaks become \n and the ends are trimmed. */
  const normalizeComment = value => lines(value).trim();
  function validateComment(value) {
    const body = normalizeComment(value);
    if (!body) return 'required';
    if (length(body) > COMMENT_MAX) return 'tooLong';
    return storable(body) ? null : 'invalid';
  }
  const commentRequest = ({id, language, body}) => ({id, language, body: normalizeComment(body)});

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
     version_conflict | story_exists | comment_exists | comments_limit | comment_gone (STORY-037) | unknown_person | invalid | photo (a photo the server refused: {code, index}), or a
     field of the form (title | text | participants). */
  function failure(error) {
    const code = error?.code;
    switch (error?.type) {
      case 'network': return {kind: 'network'};
      case 'rate': return {kind: 'rate'};
      case 'auth': return {kind: 'auth'};
      case 'forbidden': return {kind: code === 'not_linked' ? 'not_linked' : 'forbidden'};
      case 'notfound': return {kind: code === 'comment_not_found' ? 'comment_gone' : 'gone'};
      case 'conflict': return {kind: code === 'story_exists' ? 'story_exists' : code === 'comment_exists' ? 'comment_exists' : code === 'comments_limit' ? 'comments_limit' : 'version_conflict'};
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
    const SEGMENT_KEYS = {text: 'text,type', mention: 'personId,text,type'};
    function segmentOk(segment) {
      if (!segment || typeof segment !== 'object') return false;
      const kind = segment.type;
      if (!SEGMENT_KEYS[kind] || Object.keys(segment).sort().join() !== SEGMENT_KEYS[kind]) return false;
      if (kind === 'text') return typeof segment.text === 'string' && segment.text.length <= DRAFT_MAX.chars;
      return PERSON.test(segment.personId) && (segment.text === null || (typeof segment.text === 'string' && segment.text.length <= DRAFT_MAX.chars));
    }
    const idsOk = list => Array.isArray(list) && list.length <= DRAFT_MAX.participants && list.every(id => typeof id === 'string' && PERSON.test(id));
    /* v 2 (STORY-035) {title, body, participants, plus} and v 1 {title, text, participants}: both come back as a form. */
    function parsed(value) {
      if (!value || typeof value !== 'object' || (value.v !== 1 && value.v !== 2) || typeof value.title !== 'string' || !idsOk(value.participants)
        || (value.photos !== undefined && !(Number.isInteger(value.photos) && value.photos >= 0 && value.photos <= 3))  // how many photos there were (STORY-034): never the photos
        || typeof value.savedAt !== 'string' || Number.isNaN(Date.parse(value.savedAt)) || value.title.length > DRAFT_MAX.chars) return null;
      let body, plus;
      if (value.v === 1) {
        if (typeof value.text !== 'string' || value.text.length > DRAFT_MAX.chars) return null;
        body = value.text ? [{type: 'text', text: value.text}] : []; plus = [...value.participants];
      } else {
        if (!Array.isArray(value.body) || value.body.length > DRAFT_MAX.segments || !value.body.every(segmentOk) || !idsOk(value.plus)) return null;
        const marked = value.body.filter(isMark);
        const total = value.body.reduce((sum, segment) => sum + (isMark(segment) ? 0 : segment.text.length), 0);
        // over the story limits is still the author's text: Save says «too long», nothing is lost
        if (marked.length > DRAFT_MAX.marks || total > DRAFT_MAX.chars || !marked.every(segment => value.participants.includes(segment.personId))) return null;
        body = value.body.map(segment => ({...segment})); plus = value.plus.filter(id => value.participants.includes(id));
      }
      return {title: value.title, body, participants: [...value.participants], plus, ...(value.photos ? {photos: value.photos} : {}), savedAt: value.savedAt};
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
        const draft = parsed(value);
        if (!draft) { drop(key); return null; }
        return draft;
      },
      has() { const key = own(); try { return !!key && area().getItem(key) !== null; } catch { return false; } },
      write(form) {
        const key = own();
        const body = canonBody(form.body), total = textOf(body).length, plus = (form.plus || []).filter(id => form.participants.includes(id));
        if (!key || (flagged && !flagged()) || String(form.title ?? '').length > DRAFT_MAX.chars || total > DRAFT_MAX.chars || body.length > DRAFT_MAX.segments
          || body.filter(isMark).length > DRAFT_MAX.marks || form.participants.length > DRAFT_MAX.participants) return null;
        const record = {v: 2, title: String(form.title ?? ''), body: body.map(segment => ({...segment})), participants: [...form.participants], plus,
          ...(form.photos > 0 ? {photos: Math.min(3, Math.floor(form.photos))} : {}), savedAt: new Date((now || Date.now)()).toISOString()};
        try { area().setItem(key, JSON.stringify(record)); broken = false; } catch { broken = true; return null; }
        return {title: record.title, body: record.body.map(segment => ({...segment})), participants: [...record.participants], plus: [...record.plus], ...(record.photos ? {photos: record.photos} : {}), savedAt: record.savedAt};
      },
      remove() { const key = own(); if (key) drop(key); },
      available() { return !!uid && !broken && !!area(); }
    };
  }

  return {LIMITS, COMMENT_MAX, PREFIX, normalizeBody, canonBody, bodyKey, markCounts, textOf, normalize, validate, request, fromStory, same, newId, normalizeComment, validateComment, commentRequest, failure, drafts};
})();
