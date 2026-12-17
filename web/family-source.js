/* The family source of the viewer (STORY-027): the views of the family API (platform-api, contract familyTree/view@1)
   and the portraits of Cloud Storage, both with the ID token of the signed-in account. It plugs into the adapter of
   STORY-021 as the mode 'family' and returns exactly what the guest source returns (same views, same portrait
   entries), so the rest of the page does not know the difference.

   - The views: GET <api>/v1/family-tree/{tree, people?lang=, people/<id>/details?lang=} with `Authorization: Bearer`;
     GET <api>/v1/family-tree/me — who the account is in the tree (STORY-030), never kept beyond the session;
     POST <api>/v1/family-tree/me/link {personId} — the self-link of an unlinked account (STORY-031), the same answer;
     GET <api>/v1/family-tree/stories?people=<id>&limit=100[&cursor=] — the stories of a person, newest first, every
     page (STORY-032; no ETag, never kept: the screen holds them while it shows them); without `people` — every story
     of the family, up to STORY_PAGES pages (the tab of STORY-036);
     GET /stories/<id>, POST /stories (id made by the client: a repeat of the same story is answered 200, no duplicate),
     PUT /stories/<id> (baseVersion), DELETE /stories/<id>?baseVersion= — writing a story (STORY-033). A failed write is
     a SourceError: validation (400, `code`), forbidden (403, `code` forbidden | not_linked), notfound (404), conflict
     (409, `code` version_conflict | story_exists), toolarge (413), rate (429), server, network (no answer or timeout).
     GET /stories/<id>/comments, POST /stories/<id>/comments {id, language, body} (id made by the client: a repeat of the same
     comment is answered 200), DELETE /stories/<id>/comments/<commentId> — the comments of a story (STORY-037; never kept, the
     screen holds them while it shows them). Their failures are the same SourceErrors: forbidden (`code` forbidden | not_linked),
     notfound (`code` story_not_found | comment_not_found), conflict (`code` comment_exists | comments_limit), validation
     (`code` text_invalid | request_invalid), rate, server, network.
     GET /stories/<id>/likes, PUT and DELETE /stories/<id>/like (no body; STORY-038) — the likes of a story, one per person; never kept.
     Their failures are the same SourceErrors (forbidden `code` forbidden | not_linked, notfound, rate, server, network).
     The ETag of an answer is kept in the memory of the tab (never in a persistent store) and sent back as
     If-None-Match; a 304 returns the kept answer. fetch uses cache:'no-store': the browser's HTTP cache keeps nothing.
   - 401: one more try with a fresh token; then SourceError 'auth'. 403: 'forbidden' (no right to the family tree).
     429 'rate', 5xx 'server', no answer or timeout 'network', not a view of this tree 'corrupt'.
   - The portraits: the links are the documents apps/familyTree/photos/{personId} (familyTree/photo@1), listed through
     the Firestore REST API with the same token; the objects are read through the Cloud Storage REST API
     (firebasestorage.googleapis.com … ?alt=media, `Authorization: Firebase <token>`), no download tokens, no public
     links. A thumbnail is requested with low priority; the original only when the full-size view is opened.
   Nothing here is stored beyond the memory of the tab; GenealogySource.reset() revokes the object URLs.
   meta(): presentation and credits are the public data of the guest snapshot (given as `base`); portraits(): the
   portraits of the documents, asked only when a portrait is needed; there is no publication date in the family mode (Q8). */
window.GenealogyFamilySource = (() => {
  const {SourceError, GenealogySource} = window.GenealogyDataSource;
  const VIEW = 'familyTree/view@1', ME = 'familyTree/me@1', STORY = 'familyTree/story@1', PREFIX = '/v1/family-tree', TIMEOUT = 20000;
  const PERSON = /^person_[0-9]{4,}$/, STORY_ID = /^[A-Za-z0-9]{20}$/, LANGUAGES = ['pl', 'ru', 'en', 'uk'];
  /* Pages of the story list (STORY-032): 100 stories each (LIST_MAX of platform-api), at most STORY_PAGES of them. */
  const STORY_PAGE = 100, STORY_PAGES = 20;
  const UNKNOWN = Object.freeze({personId: null, linkSource: null, isAdmin: false, canEditTree: false, stories: false, known: false});
  const typeOf = status => status === 401 ? 'auth' : status === 403 ? 'forbidden' : status === 404 ? 'notfound' : status === 429 ? 'rate' : 'server';

  /* Firestore REST value → plain value (the fields of familyTree/photo@1 are strings, integers and maps). */
  function plain(value) {
    if ('stringValue' in value) return value.stringValue;
    if ('integerValue' in value) return Number(value.integerValue);
    if ('mapValue' in value) return Object.fromEntries(Object.entries(value.mapValue.fields || {}).map(([key, item]) => [key, plain(item)]));
    return null;
  }
  /* One story of the API (familyTree/story@1, $defs/storyView), checked field by field; only what the screen reads is
     kept. Anything else is 'corrupt': a page never draws a story it does not understand. */
  const text = (value, max) => typeof value === 'string' && value.length > 0 && [...value].length <= max;
  const count = value => Number.isSafeInteger(value) && value >= 0;  // commentCount: a platform before STORY-037 has none (read as 0), a wrong one is corrupt
  function story(value) {
    const ok = value && typeof value === 'object' && value.schema === STORY && STORY_ID.test(value.id) && text(value.title, 200)
      && LANGUAGES.includes(value.language) && typeof value.createdAt === 'string' && !Number.isNaN(Date.parse(value.createdAt))
      && (value.authorPersonId === null || PERSON.test(value.authorPersonId)) && typeof value.canEdit === 'boolean'
      && Number.isSafeInteger(value.version) && value.version >= 1 && (value.commentCount === undefined || count(value.commentCount)) && (value.likeCount === undefined || count(value.likeCount)) && (value.likedByMe === undefined || typeof value.likedByMe === 'boolean') && Array.isArray(value.photos) && value.photos.length <= 3 && value.photos.every(photoRef) && Array.isArray(value.body) && value.body.length > 0 && value.body.every(segment => segment && (
        segment.type === 'text' ? text(segment.text, 20000)
          : segment.type === 'mention' && PERSON.test(segment.personId) && (segment.text === null || text(segment.text, 100)) && text(segment.savedName, 200)))
      && Array.isArray(value.participants) && value.participants.length > 0
      && value.participants.every(item => item && PERSON.test(item.personId) && (item.savedName === undefined || text(item.savedName, 200)) && Array.isArray(item.via));
    if (!ok) throw new SourceError('corrupt', 'Not a story of the family tree');
    return Object.freeze({id: value.id, title: value.title, language: value.language, createdAt: value.createdAt,
      version: value.version, authorPersonId: value.authorPersonId, canEdit: value.canEdit, commentCount: value.commentCount ?? 0, likeCount: value.likeCount ?? 0, likedByMe: value.likedByMe === true, photos: value.photos.map(item => Object.freeze({fileId: item.fileId, contentType: item.contentType, width: item.width, height: item.height})),
      body: value.body.map(segment => Object.freeze(segment.type === 'text' ? {type: 'text', text: segment.text}
        : {type: 'mention', personId: segment.personId, text: segment.text, savedName: segment.savedName})),
      participants: value.participants.map(item => Object.freeze({personId: item.personId, savedName: item.savedName ?? null, via: [...item.via]}))});
  }
  /* One comment of the API (familyTree/story-comment@1, $defs/commentView): no UID, the author is a person of the tree or null
     («Członek rodziny»). Checked field by field; a comment of another story is not this story's. */
  const COMMENT = 'familyTree/story-comment@1', COMMENT_ID = /^[A-Za-z0-9]{20}$/, COMMENT_LIMIT = 200;
  function comment(value, storyId) {
    const ok = value && typeof value === 'object' && value.schema === COMMENT && COMMENT_ID.test(value.id) && value.storyId === storyId
      && LANGUAGES.includes(value.language) && text(value.body, 2000) && typeof value.createdAt === 'string' && !Number.isNaN(Date.parse(value.createdAt))
      && (value.authorPersonId === null || PERSON.test(value.authorPersonId)) && typeof value.mine === 'boolean' && typeof value.canDelete === 'boolean';
    if (!ok) throw new SourceError('corrupt', 'Not a comment of the family tree');
    return Object.freeze({id: value.id, storyId: value.storyId, language: value.language, body: value.body, createdAt: value.createdAt,
      authorPersonId: value.authorPersonId, mine: value.mine, canDelete: value.canDelete});
  }
  const byOldest = (a, b) => (a.createdAt < b.createdAt ? -1 : a.createdAt > b.createdAt ? 1 : a.id < b.id ? -1 : a.id > b.id ? 1 : 0);
  /* A photo of a story (familyTree/story@1, $defs/photoRef); the screen needs the id, the type and the size. */
  const FILE_ID = /^[A-Za-z0-9]{20}$/, PHOTO_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
  const photoRef = item => item && typeof item === 'object' && FILE_ID.test(item.fileId) && PHOTO_TYPES.includes(item.contentType)
    && Number.isSafeInteger(item.width) && item.width > 0 && Number.isSafeInteger(item.height) && item.height > 0;
  const EXTENSION = {'image/jpeg': 'jpg', 'image/png': 'png', 'image/webp': 'webp'};
  const objectPath = /^apps\/familyTree\/photos\/[0-9a-f]{64}\/(original\.[a-z0-9]+|thumb-[a-z0-9-]+\.jpg)$/;

  function transport({session, config, base = {}, fetchImpl, timeout = TIMEOUT}) {
    const doFetch = fetchImpl || ((...args) => window.fetch(...args));
    const api = config.api.baseUrl.replace(/\/$/, ''), project = config.firebase.projectId, bucket = config.firebase.storageBucket;
    let limit = timeout;  // the time limit of a request; the page lets the browser tests shorten it (limitTo)
    const etags = new Map();  // url → {etag, text}: the memory of this tab only
    const stats = {api: 0, notModified: 0, photoDocuments: 0, objects: 0, bytes: 0, uploads: 0};

    /* One request. `consume(response)` reads the answer inside the same time limit (a stalled body is a failure too).
       A token that cannot be had is a failure of the request: 'network' when the SDK could not reach its servers,
       otherwise 'auth'. 401: one more try with a fresh token. */
    async function send(url, headers, kind, init, consume) {
      for (let attempt = 0; ; attempt++) {
        let token;
        try { token = await session.token(attempt > 0); }
        catch (error) { throw new SourceError(/network|timeout/i.test(`${error?.code} ${error?.message}`) ? 'network' : 'auth', 'No token', {cause: error}); }
        if (!token) throw new SourceError('auth', 'No signed-in account', {status: 401});
        const controller = new AbortController(), timer = setTimeout(() => controller.abort(), limit);
        try {
          let response;
          try {
            response = await doFetch(url, {...init, cache: 'no-store', credentials: 'omit', signal: controller.signal,
              headers: {...headers, Authorization: (kind === 'storage' ? 'Firebase ' : 'Bearer ') + token}});
          } catch (error) { throw new SourceError('network', `Request failed: ${kind}`, {cause: error}); }
          if (response.status === 401 && attempt === 0) continue;  // the token may have just expired: ask for a fresh one once
          return await consume(response);
        } finally { clearTimeout(timer); }
      }
    }
    const cut = (what, error) => error instanceof SourceError ? error : new SourceError('network', `${what} was cut off`, {cause: error});
    async function view(path, expected) {
      const url = api + PREFIX + path, known = etags.get(url);
      stats.api++;
      const text = await send(url, {Accept: 'application/json', ...(known ? {'If-None-Match': known.etag} : {})}, 'api', {}, async response => {
        if (response.status === 304 && known) { stats.notModified++; return known.text; }
        if (!response.ok) throw new SourceError(typeOf(response.status), `HTTP ${response.status}: ${path}`, {status: response.status});
        let body;
        try { body = await response.text(); } catch (error) { throw cut('The answer', error); }
        const etag = response.headers.get('ETag');
        if (etag) etags.set(url, {etag, text: body});
        return body;
      });
      let value;
      try { value = JSON.parse(text); } catch (error) { throw new SourceError('corrupt', `Not JSON: ${path}`, {cause: error}); }
      if (!value || value.schema !== VIEW || value.kind !== expected) throw new SourceError('corrupt', `Not a ${expected} view: ${path}`);
      return value;
    }

    /* The account view familyTree/me@1 of /me and /me/link, checked field by field. */
    function account(text, path) {
      let value;
      try { value = JSON.parse(text); } catch (error) { throw new SourceError('corrupt', `Not JSON: ${path}`, {cause: error}); }
      const flags = ['isAdmin', 'canEditTree', 'stories'];
      if (!value || value.schema !== ME || !(value.personId === null || PERSON.test(value.personId))
        || ![null, 'admin', 'self'].includes(value.linkSource) || !flags.every(key => typeof value[key] === 'boolean')) throw new SourceError('corrupt', `Not an account view: ${path}`);
      return {personId: value.personId, linkSource: value.linkSource, isAdmin: value.isAdmin, canEditTree: value.canEditTree, stories: value.stories, known: true};
    }
    /* GET /me (STORY-030): the link and the role of the signed-in account, familyTree/me@1. Personal and never cached:
       no ETag is kept for it. An API without /me (404) gives an unknown account, not an error: the family mode works,
       only the writing actions of the stories stay hidden. */
    async function me() {
      stats.api++;
      const text = await send(api + PREFIX + '/me', {Accept: 'application/json'}, 'api', {}, async response => {
        if (response.status === 404) return null;
        if (!response.ok) throw new SourceError(typeOf(response.status), `HTTP ${response.status}: /me`, {status: response.status});
        try { return await response.text(); } catch (error) { throw cut('The answer', error); }
      });
      return text === null ? {...UNKNOWN} : account(text, '/me');
    }
    /* POST /me/link (STORY-031): links the signed-in account (the token says which) to `personId` and answers the
       account after the link. 409: SourceError 'conflict' with code card_taken (another account has the card) or
       already_linked (this account has a link); 404: no such person, or the self-link is off. Never cached; the
       server answers the same card again with 200, so a retry after a lost answer is safe. */
    async function linkSelf(personId) {
      if (typeof personId !== 'string' || !PERSON.test(personId)) throw new SourceError('notfound', 'Not a person of the tree');
      stats.api++;
      const text = await send(api + PREFIX + '/me/link', {Accept: 'application/json', 'Content-Type': 'application/json'}, 'api',
        {method: 'POST', body: JSON.stringify({personId})}, async response => {
          if (response.status === 409) {
            let code = null;
            try { code = (await response.json())?.error; } catch {}
            throw new SourceError('conflict', 'HTTP 409: /me/link', {status: 409, code: code === 'already_linked' ? 'already_linked' : 'card_taken'});
          }
          if (!response.ok) throw new SourceError(typeOf(response.status), `HTTP ${response.status}: /me/link`, {status: response.status});
          try { return await response.text(); } catch (error) { throw cut('The answer', error); }
        });
      return account(text, '/me/link');
    }

    /* GET /stories[?people=<ids>] (STORY-032, STORY-036): every story of the people (all the stories without `people`), newest
       first by the date of adding, page after page (the cursor of the server). 404: the stories API is off (SourceError
       'notfound'). Never cached. */
    async function storyPages(people) {
      const found = [], seen = new Set();
      let cursor = null;
      for (let page = 0; page < STORY_PAGES; page++) {
        const path = `/stories?${people ? `people=${encodeURIComponent(people)}&` : ''}limit=${STORY_PAGE}${cursor ? '&cursor=' + encodeURIComponent(cursor) : ''}`;
        stats.api++;
        const body = await send(api + PREFIX + path, {Accept: 'application/json'}, 'api', {}, async response => {
          if (!response.ok) throw new SourceError(typeOf(response.status), `HTTP ${response.status}: /stories`, {status: response.status});
          try { return await response.text(); } catch (error) { throw cut('The answer', error); }
        });
        let value;
        try { value = JSON.parse(body); } catch (error) { throw new SourceError('corrupt', 'Not JSON: /stories', {cause: error}); }
        if (!value || !Array.isArray(value.stories) || !(value.nextCursor === null || typeof value.nextCursor === 'string')) throw new SourceError('corrupt', 'Not a story list');
        for (const item of value.stories.map(story)) if (!seen.has(item.id)) { seen.add(item.id); found.push(item); }  // a faulty cursor repeats a page
        cursor = value.nextCursor;
        if (!cursor) break;
      }
      return found;
    }
    async function stories(personId) {
      if (typeof personId !== 'string' || !PERSON.test(personId)) throw new SourceError('notfound', 'Not a person of the tree');
      return storyPages(personId);
    }
    /* Every story of the family (the tab «Rodzinne historie», STORY-036): the same list without a filter. */
    const allStories = () => storyPages(null);

    /* Writing a story (STORY-033). One request, no automatic repeat except the fresh token of a 401 (send): the screen
       decides what a failure means. The answer of a write is one story (familyTree/story@1) or, for DELETE, nothing. */
    async function writeError(response, path) {
      let body = null;
      try { body = await response.json(); } catch {}
      const status = response.status, code = typeof (status === 400 ? body?.code : body?.error) === 'string' ? (status === 400 ? body.code : body.error) : null;
      const type = status === 400 ? 'validation' : status === 413 ? 'toolarge' : status === 409 ? 'conflict' : typeOf(status);
      return new SourceError(type, `HTTP ${status}: ${path}`, {status, code, index: status === 400 && Number.isInteger(body?.index) ? body.index : null});
    }
    async function call(path, init, wanted) {
      const headers = {Accept: 'application/json', ...(init.body ? {'Content-Type': 'application/json'} : {})};
      stats.api++;
      const text = await send(api + PREFIX + path, headers, 'api', init, async response => {
        if (!response.ok) throw await writeError(response, path.split('?')[0].replace(/\/[A-Za-z0-9]{20}$/, '/{id}'));
        if (wanted === 'none') return null;
        try { return await response.text(); } catch (error) { throw cut('The answer', error); }
      });
      if (wanted === 'none') return null;
      try { return JSON.parse(text); } catch (error) { throw new SourceError('corrupt', 'Not JSON: /stories', {cause: error}); }
    }
    const storyCall = async (path, init, wanted) => (wanted === 'none' ? call(path, init, wanted) : story((await call(path, init, wanted))?.story));
    const storyPath = id => {
      if (typeof id !== 'string' || !STORY_ID.test(id)) throw new SourceError('notfound', 'Not a story of the family tree');
      return `/stories/${id}`;
    };
    const createStory = async body => storyCall('/stories', {method: 'POST', body: JSON.stringify(body)}, 'story');
    const updateStory = async (id, body) => storyCall(storyPath(id), {method: 'PUT', body: JSON.stringify(body)}, 'story');
    const deleteStory = async (id, baseVersion) => {
      if (!Number.isSafeInteger(baseVersion) || baseVersion < 1) throw new SourceError('validation', 'No version', {code: 'request_invalid'});
      return storyCall(`${storyPath(id)}?baseVersion=${baseVersion}`, {method: 'DELETE'}, 'none');
    };
    const oneStory = async id => storyCall(storyPath(id), {}, 'story');

    /* Editing the Details of a person (STORY-045, contract familyTree/details-contract@1): GET /people/<id>/details/edit?lang= gives the state of
       the three fields (editors and admins only), PUT /people/<id>/details writes the changed ones. Never cached, no ETag. The failures are
       SourceErrors: 409 conflict (`code` version_conflict, `edit`: the current state), 422 validation (`code` of the server), 503 server
       with `code` editing_off, 413 toolarge, 429 rate, 403 forbidden, 401 auth, 404 notfound, no answer network. */
    const detailsPath = (id, tail) => {
      if (typeof id !== 'string' || !PERSON.test(id)) throw new SourceError('notfound', 'Not a person of the tree');
      return `/people/${encodeURIComponent(id)}/details${tail}`;
    };
    const HASH = /^[0-9a-f]{64}$/, EDIT = 'familyTree/details-edit@1', EDIT_FIELDS = ['patronymic', 'notes', 'deathPlace'], PLACE_PARTS = ['city', 'region', 'country'];
    const optionalText = value => value === null || (typeof value === 'string' && value.length > 0);
    const placeValue = value => value && typeof value === 'object' && !Array.isArray(value) && Object.keys(value).sort().join() === [...PLACE_PARTS].sort().join() && PLACE_PARTS.every(part => optionalText(value[part]));
    const fieldValue = (name, value) => (name === 'deathPlace' ? value === null || placeValue(value) : optionalText(value));
    /* familyTree/details-edit@1 ($defs/editView), checked field by field and frozen: a page never edits a state it does not understand. */
    function editView(value, personId, language) {
      const fields = value?.fields;
      const ok = value && typeof value === 'object' && value.schema === EDIT && value.personId === personId && (language === undefined || value.language === language)
        && LANGUAGES.includes(value.language) && typeof value.version === 'string' && HASH.test(value.version) && typeof value.isLiving === 'boolean'
        && fields && typeof fields === 'object' && Object.keys(fields).sort().join() === [...EDIT_FIELDS].sort().join()
        && EDIT_FIELDS.every(name => {
          const field = fields[name];
          return field && typeof field === 'object' && ['current', 'stale', 'empty'].includes(field.state) && typeof field.version === 'string' && HASH.test(field.version)
            && fieldValue(name, field.value) && fieldValue(name, field.polish);
        });
      if (!ok) throw new SourceError('corrupt', 'Not an edit state of Details');
      const copy = item => (item && typeof item === 'object' ? Object.freeze({...item}) : item);
      return Object.freeze({schema: EDIT, personId: value.personId, language: value.language, version: value.version, isLiving: value.isLiving,
        fields: Object.freeze(Object.fromEntries(EDIT_FIELDS.map(name => [name, Object.freeze({state: fields[name].state, value: copy(fields[name].value), polish: copy(fields[name].polish), version: fields[name].version})])))});
    }
    async function detailsFailure(response, path) {
      let body = null;
      try { body = await response.json(); } catch {}
      const status = response.status, code = typeof body?.error === 'string' ? body.error : null;
      if (status === 409) {
        let edit = null;
        try { edit = editView(body?.edit, body?.edit?.personId); } catch {}
        return new SourceError('conflict', `HTTP 409: ${path}`, {status, code: 'version_conflict', edit});
      }
      const type = status === 400 || status === 422 ? 'validation' : status === 413 ? 'toolarge' : typeOf(status);
      return new SourceError(type, `HTTP ${status}: ${path}`, {status, code});
    }
    async function detailsCall(path, init) {
      stats.api++;
      const text = await send(api + PREFIX + path, {Accept: 'application/json', ...(init.body ? {'Content-Type': 'application/json'} : {})}, 'api', init, async response => {
        if (!response.ok) throw await detailsFailure(response, path.split('?')[0].replace(/person_[0-9]{4,}/, '{id}'));
        try { return await response.text(); } catch (error) { throw cut('The answer', error); }
      });
      try { return JSON.parse(text); } catch (error) { throw new SourceError('corrupt', 'Not JSON: details edit', {cause: error}); }
    }
    async function detailsEdit(id, lang) {
      if (!LANGUAGES.includes(lang)) throw new SourceError('validation', 'Not a language', {code: 'request_invalid'});
      return editView(await detailsCall(detailsPath(id, `/edit?lang=${lang}`), {}), id, lang);
    }
    const RESULT = 'familyTree/details-write-result@1';
    async function saveDetails(id, body) {
      const path = detailsPath(id, '');
      if (!body || typeof body !== 'object') throw new SourceError('validation', 'Not a write', {code: 'request_invalid'});
      const value = await detailsCall(path, {method: 'PUT', body: JSON.stringify(body)});
      const names = list => Array.isArray(list) && list.every(name => EDIT_FIELDS.includes(name));
      if (!value || value.schema !== RESULT || value.personId !== id || !names(value.changedFields) || !names(value.confirmedFields) || typeof value.unchanged !== 'boolean'
        || !Array.isArray(value.staleLanguages) || !value.staleLanguages.every(lang => ['ru', 'en', 'uk'].includes(lang))) throw new SourceError('corrupt', 'Not a Details write result');
      return Object.freeze({changedFields: [...value.changedFields], confirmedFields: [...value.confirmedFields], unchanged: value.unchanged,
        staleLanguages: [...value.staleLanguages], edit: editView(value.edit, id, body.language)});
    }

    /* The comments of a story (STORY-037): oldest first, at most COMMENT_LIMIT. Never cached, no ETag. The answer of a create is
       the comment and the number of comments now (201, or 200 for a repeat of the same one); of a delete the number now. */
    const commentsPath = id => `${storyPath(id)}/comments`;
    const countOf = value => {
      if (!value || !count(value.commentCount)) throw new SourceError('corrupt', 'Not a comment count');
      return value.commentCount;
    };
    async function comments(storyId) {
      const value = await call(commentsPath(storyId), {}, 'json');
      if (!value || !Array.isArray(value.comments) || value.comments.length > COMMENT_LIMIT) throw new SourceError('corrupt', 'Not a comment list');
      return value.comments.map(item => comment(item, storyId)).sort(byOldest);
    }
    async function createComment(storyId, body) {
      const path = commentsPath(storyId);
      if (!body || typeof body !== 'object' || Object.keys(body).sort().join() !== 'body,id,language' || !COMMENT_ID.test(body.id)) throw new SourceError('validation', 'Not a comment', {code: 'request_invalid'});
      const value = await call(path, {method: 'POST', body: JSON.stringify({id: body.id, language: body.language, body: body.body})}, 'json');
      return {comment: comment(value?.comment, storyId), commentCount: countOf(value)};
    }
    async function deleteComment(storyId, commentId) {
      if (typeof commentId !== 'string' || !COMMENT_ID.test(commentId)) throw new SourceError('notfound', 'Not a comment', {code: 'comment_not_found'});
      return {commentCount: countOf(await call(`${commentsPath(storyId)}/${commentId}`, {method: 'DELETE'}, 'json'))};
    }

    /* The likes of a story (STORY-038): one like per person of the tree. GET gives the likers (old first; personId null = «Członek rodziny»),
       PUT and DELETE (no body, repeatable) say the state after the call. Never cached, no ETag. */
    const LIKE_LIMIT = 500;
    const likeState = value => {
      if (!value || typeof value !== 'object' || !count(value.likeCount) || typeof value.likedByMe !== 'boolean') throw new SourceError('corrupt', 'Not a like state');
      return {likeCount: value.likeCount, likedByMe: value.likedByMe};
    };
    const likePath = (id, tail) => `${storyPath(id)}/${tail}`;
    async function likes(storyId) {
      const value = await call(likePath(storyId, 'likes'), {}, 'json');
      const state = likeState(value);
      if (!Array.isArray(value.likes) || value.likes.length > LIKE_LIMIT) throw new SourceError('corrupt', 'Not a like list');
      const list = value.likes.map(item => {
        if (!item || typeof item !== 'object' || !(item.personId === null || PERSON.test(item.personId)) || typeof item.createdAt !== 'string' || Number.isNaN(Date.parse(item.createdAt))) throw new SourceError('corrupt', 'Not a like');
        return Object.freeze({personId: item.personId, createdAt: item.createdAt});
      });
      return {...state, likes: list};
    }
    const putLike = async storyId => likeState(await call(likePath(storyId, 'like'), {method: 'PUT'}, 'json'));
    const deleteLike = async storyId => likeState(await call(likePath(storyId, 'like'), {method: 'DELETE'}, 'json'));

    /* The photos of the stories (STORY-034). Upload: one simple request to the incoming prefix of the account (the rules
       allow a create only, no overwrite), with the progress of the bytes; the server checks and processes the file when
       the story is saved. The photos are read like the portraits, only under the token: `Authorization: Firebase <token>`,
       no download tokens, no public links. */
    const storageUrl = (path, query) => `https://firebasestorage.googleapis.com/v0/b/${encodeURIComponent(bucket)}/o${path}${query}`;
    async function uploadStoryPhoto(fileId, file, type, {onProgress, signal} = {}) {
      if (typeof fileId !== 'string' || !FILE_ID.test(fileId)) throw new SourceError('validation', 'Not a photo id', {code: 'request_invalid'});
      for (let attempt = 0; ; attempt++) {
        let token;
        try { token = await session.token(attempt > 0); }
        catch (error) { throw new SourceError(/network|timeout/i.test(`${error?.code} ${error?.message}`) ? 'network' : 'auth', 'No token', {cause: error}); }
        if (!token) throw new SourceError('auth', 'No signed-in account', {status: 401});
        const uid = session.user?.uid;
        if (!uid) throw new SourceError('auth', 'No signed-in account', {status: 401});
        const url = storageUrl('', `?name=${encodeURIComponent(`apps/familyTree/storyIncoming/${uid}/${fileId}`)}&uploadType=media`);
        let body;  // the bytes are read once per try: a request with a plain buffer is one a proxy or a test double can see in full
        try { body = await file.arrayBuffer(); } catch (error) { throw new SourceError('network', 'The file cannot be read', {cause: error}); }
        const status = await new Promise((resolve, reject) => {
          const request = new XMLHttpRequest();
          const abort = () => request.abort();
          if (signal) { if (signal.aborted) { reject(new SourceError('network', 'Upload cancelled', {cancelled: true})); return; } signal.addEventListener('abort', abort, {once: true}); }
          request.open('POST', url);
          request.setRequestHeader('Authorization', 'Firebase ' + token);
          request.setRequestHeader('Content-Type', type);
          request.timeout = 10 * 60 * 1000;
          if (onProgress) request.upload.onprogress = event => { if (event.lengthComputable && event.total) onProgress(Math.min(100, Math.floor(event.loaded * 100 / event.total))); };
          const done = fn => value => { signal?.removeEventListener('abort', abort); fn(value); };
          request.onload = done(() => resolve(request.status));
          request.onerror = done(() => reject(new SourceError('network', 'Upload failed')));
          request.ontimeout = done(() => reject(new SourceError('network', 'Upload timed out')));
          request.onabort = done(() => reject(new SourceError('network', 'Upload cancelled', {cancelled: true})));
          request.send(body);
        });
        if (status === 401 && attempt === 0) continue;  // the token may have just expired
        stats.uploads++;
        if (status >= 200 && status < 300) { onProgress?.(100); return null; }
        throw new SourceError(typeOf(status), `HTTP ${status}: story photo upload`, {status});
      }
    }
    /* Removes an uploaded file that no story will use (× or Cancel); the rules let only its owner do it. A failure is
       not an error of the screen: the bucket's lifecycle rule removes what is left. */
    async function discardStoryPhoto(fileId) {
      const uid = session.user?.uid;
      if (typeof fileId !== 'string' || !FILE_ID.test(fileId) || !uid) return null;
      try {
        await send(storageUrl(`/${encodeURIComponent(`apps/familyTree/storyIncoming/${uid}/${fileId}`)}`, ''), {}, 'storage', {method: 'DELETE'}, async response => response.status);
      } catch {}
      return null;
    }
    async function storyPhotoBlob(storyId, photo, kind) {
      if (!STORY_ID.test(storyId) || !photoRef(photo) || !['thumb', 'original'].includes(kind)) throw new SourceError('notfound', 'Not a photo of a story');
      const name = kind === 'thumb' ? 'thumb.webp' : `original.${EXTENSION[photo.contentType]}`;
      const path = `apps/familyTree/storyPhotos/${storyId}/${photo.fileId}/${name}`;
      stats.objects++;
      return send(storageUrl(`/${encodeURIComponent(path)}`, '?alt=media'), {}, 'storage', kind === 'thumb' ? {priority: 'low'} : {}, async response => {
        if (!response.ok) throw new SourceError(typeOf(response.status), `HTTP ${response.status}: story photo`, {status: response.status});
        try { const blob = await response.blob(); stats.bytes += blob.size; return blob; } catch (error) { throw cut('The photo', error); }
      });
    }

    async function photoLinks() {
      const portraits = {};
      let page = '';
      do {
        const url = `https://firestore.googleapis.com/v1/projects/${encodeURIComponent(project)}/databases/(default)/documents/apps/familyTree/photos?pageSize=300${page ? '&pageToken=' + encodeURIComponent(page) : ''}`;
        const body = await send(url, {Accept: 'application/json'}, 'firestore', {}, async response => {
          if (!response.ok) throw new SourceError(typeOf(response.status), `HTTP ${response.status}: photos`, {status: response.status});
          try { return await response.json(); } catch (error) { throw error instanceof SyntaxError ? new SourceError('corrupt', 'Photo documents are not JSON', {cause: error}) : cut('The list', error); }
        });
        for (const document of body.documents || []) {
          stats.photoDocuments++;
          const id = document.name.split('/').pop(), fields = plain({mapValue: {fields: document.fields}});
          const {original, thumb} = fields;
          if (fields.personId !== id || !objectPath.test(original?.object || '') || !objectPath.test(thumb?.object || '')) continue;  // not a portrait of this format: initials
          portraits[id] = {thumb: thumb.object, original: original.object, width: thumb.width, height: thumb.height};
        }
        page = body.nextPageToken || '';
      } while (page);
      return portraits;
    }
    async function object(path, priority) {
      stats.objects++;
      return send(`https://firebasestorage.googleapis.com/v0/b/${encodeURIComponent(bucket)}/o/${encodeURIComponent(path)}?alt=media`,
        {}, 'storage', priority ? {priority} : {}, async response => {
          if (!response.ok) throw new SourceError(typeOf(response.status), `HTTP ${response.status}: portrait`, {status: response.status});
          try { const blob = await response.blob(); stats.bytes += blob.size; return blob; } catch (error) { throw cut('The portrait', error); }
        });
    }

    return {
      stats,
      limitTo(milliseconds) { if (Number.isFinite(milliseconds) && milliseconds > 0) limit = milliseconds; },
      /* The public part of the meta (presentation, credits) needs no request. */
      async meta() {
        return {schema: 'familyTree/family-meta@1', treeVersion: null, updatedOn: null, isExample: false, family: {signIn: true},
          presentation: base.presentation || {}, credits: base.credits || [], portraits: {}};
      },
      /* The portraits of the documents. A failure is not cached (the next request asks again) and costs the portraits
         only: they stay initials; it never ends the session (the views of the API decide about the right). */
      portraits: photoLinks,
      tree: () => view('/tree', 'tree'),
      people: lang => view(`/people?lang=${encodeURIComponent(lang)}`, 'people'),
      details: (id, lang) => view(`/people/${encodeURIComponent(id)}/details?lang=${encodeURIComponent(lang)}`, 'details'),
      me,
      linkSelf,
      stories,
      allStories,
      story: oneStory,
      detailsEdit,
      saveDetails,
      createStory,
      updateStory,
      deleteStory,
      comments,
      createComment,
      deleteComment,
      likes,
      putLike,
      deleteLike,
      uploadStoryPhoto,
      discardStoryPhoto,
      storyPhotoBlob,
      thumbBlob: portrait => object(portrait.thumb, 'low'),
      originalBlob: portrait => object(portrait.original)
    };
  }

  window.GenealogyDataSource.register('family', options => {
    const source = new GenealogySource(transport(options), options.adapter);
    source.stats = source.transport.stats;
    return source;
  });
  return {transport, plain, story, comment, UNKNOWN};
})();
