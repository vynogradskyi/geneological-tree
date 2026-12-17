/* Data sources of the viewer (STORY-021). One client adapter, one format: the views of the family API
   (contract familyTree/view@1) are what the API returns in the family mode (STORY-027); the guest snapshot (data/view/*,
   StaticSource, or the same views inside web/family-data.js, EmbeddedSource) holds the reduced views of the guest
   (STORY-040, contract familyTree/guest-snapshot@2): the same shape with only the fields the guest card shows.

   A transport (StaticSource here; the API transport of the family mode implements the same methods) offers
     meta()                    snapshot facts: presentation, credits, portraits {id: {thumb, width, height}} (the family
                               mode adds `original`: its portraits come from the API)
     tree()                    view `tree`: links, marriages, portrait flags, no texts about people
     people(lang)              view `people`: cards of everybody in one language
     details(id, lang)         view `details`: Details of one person (family mode only: the guest snapshot has none)
     me()                      (family mode only) the account in the tree: familyTree/me@1, STORY-030
     linkSelf(personId)        (family mode only) the self-link of an unlinked account: familyTree/me@1, STORY-031
     stories(personId)         (family mode only) every story of a person, newest first: familyTree/story@1, STORY-032
     allStories()              (family mode only) every story of the family, newest first (STORY-036)
     story(id), createStory(body), updateStory(id, body), deleteStory(id, baseVersion)
                               (family mode only) one story and its writing, STORY-033
     uploadStoryPhoto(fileId, file, type, {onProgress, signal}), discardStoryPhoto(fileId), storyPhotoBlob(storyId, photo, kind)
                               (family mode only) the photos of a story in Cloud Storage, STORY-034
     detailsEdit(id, lang), saveDetails(id, body)
                               (family mode only) the state of the editable Details fields and their writing, STORY-045
     thumbBlob(portrait)       the thumbnail of a portrait, as a Blob
     originalUrl(portrait)     the address of the full-size portrait (or originalBlob(portrait): the portrait as a Blob)
   and throws SourceError (type: network | server | rate | auth | forbidden | notfound | corrupt | conflict | validation |
   toolarge) on failure; conflict (STORY-031) carries `code`: card_taken | already_linked; the writes of a story
   (STORY-033) carry `code`: validation — the code of the server; forbidden — forbidden | not_linked; conflict —
   version_conflict | story_exists.

   GenealogySource wraps one transport: a session cache with deduplication (one request per view, however many
   callers), retry after a failure (a failed request is not cached), the epoch of the session (reset() drops the
   cache and revokes the portraits; answers that arrive afterwards are rejected with SourceError.stale), and the
   thumbnail as an object URL after a decode check. It never replaces a failing transport by another one: the caller
   gets the error (the family mode shows it, it does not fall back to the guest snapshot). */
window.GenealogyDataSource = (() => {
  const TYPES = ['network', 'server', 'rate', 'auth', 'forbidden', 'notfound', 'corrupt', 'conflict', 'validation', 'toolarge'];
  class SourceError extends Error {
    constructor(type, message, extra = {}) {
      super(message || type);
      this.name = 'SourceError';
      this.type = type;
      Object.assign(this, extra);
    }
  }
  const typeOf = status => status === 401 ? 'auth' : status === 403 ? 'forbidden' : status === 404 ? 'notfound' : status === 429 ? 'rate' : 'server';
  const stale = () => new SourceError('network', 'Stale answer of a closed session.', {stale: true});

  async function request(fetchImpl, url, options) {
    let response;
    try { response = await fetchImpl(url, options); }
    catch (error) { throw new SourceError('network', `Request failed: ${url}`, {cause: error}); }
    if (!response.ok) throw new SourceError(typeOf(response.status), `HTTP ${response.status}: ${url}`, {status: response.status});
    return response;
  }

  /* The guest snapshot: static files of the site (scripts/static_snapshot.py). `base` is the folder of the views,
     `site` the root the portrait paths of meta.json are relative to. */
  class StaticSource {
    constructor({base = 'data/view/', site = '', fetchImpl} = {}) {
      this.base = base;
      this.site = site;
      this.fetchImpl = fetchImpl || ((...args) => window.fetch(...args));
    }
    async json(path) {
      const response = await request(this.fetchImpl, this.base + path);
      try { return await response.json(); }
      catch (error) { throw new SourceError('corrupt', `Not JSON: ${path}`, {cause: error}); }
    }
    meta() { return this.json('meta.json'); }
    tree() { return this.json('tree.json'); }
    people(lang) { return this.json(`people.${lang}.json`); }
    details(id, lang) { return this.json(`details/${lang}/${id}.json`); }
    async thumbBlob(portrait) { return (await request(this.fetchImpl, this.site + portrait.thumb)).blob(); }
    originalUrl(portrait) { return this.site + portrait.original; }
  }

  /* The guest snapshot of the offline package opened from a disk (STORY-040): `file://` cannot fetch, so the same views sit in
     one script, web/family-data.js (window.GENEALOGY_GUEST = {meta, tree, people: {lang: view}, thumbs: {thumb: data URI}}),
     made by scripts/static_snapshot.py guest_data_js. The methods are those of StaticSource; there are no Details and no
     original portraits in the package, so those two ask for what is not there (notfound). */
  class EmbeddedSource {
    constructor({data} = {}) { this.data = data; }
    answer(value, what) {
      return value === undefined ? Promise.reject(new SourceError('notfound', `Not in the package: ${what}`)) : Promise.resolve(structuredClone(value));
    }
    meta() { return this.answer(this.data?.meta, 'meta'); }
    tree() { return this.answer(this.data?.tree, 'tree'); }
    people(lang) { return this.answer(this.data?.people?.[lang], `people ${lang}`); }
    details() { return Promise.reject(new SourceError('notfound', 'The package has no Details')); }
    async thumbBlob(portrait) {
      const uri = this.data?.thumbs?.[portrait.thumb], comma = typeof uri === 'string' ? uri.indexOf(',') : -1;
      if (comma < 0 || !uri.startsWith('data:image/jpeg;base64,')) throw new SourceError('notfound', `Not in the package: ${portrait.thumb}`);
      let bytes;
      try { bytes = Uint8Array.from(atob(uri.slice(comma + 1)), char => char.charCodeAt(0)); }
      catch (error) { throw new SourceError('corrupt', `Broken thumbnail: ${portrait.thumb}`, {cause: error}); }
      return new Blob([bytes], {type: 'image/jpeg'});
    }
    originalUrl() { throw new SourceError('notfound', 'The package has no original portraits'); }
  }

  const browserDecode = blob => new Promise((resolve, reject) => {
    const url = URL.createObjectURL(blob), image = new Image();
    image.onload = () => { URL.revokeObjectURL(url); resolve(); };
    image.onerror = () => { URL.revokeObjectURL(url); reject(new Error('undecodable image')); };
    image.src = url;
  });

  class GenealogySource {
    constructor(transport, {decode = browserDecode, createUrl = blob => URL.createObjectURL(blob), revokeUrl = url => URL.revokeObjectURL(url)} = {}) {
      this.transport = transport;
      this.decode = decode;
      this.createUrl = createUrl;
      this.revokeUrl = revokeUrl;
      this.epoch = 0;
      this.session = this.open();
    }
    open() { return {promises: new Map(), values: new Map(), urls: new Set(), closed: false}; }
    /* One request per key for the whole session; the cache holds the promise, so callers asking at the same
       moment share it. A failed request leaves no entry: the next call tries again. */
    once(key, load) {
      const session = this.session;
      if (session.promises.has(key)) return session.promises.get(key);
      const promise = (async () => {
        let value;
        try { value = await load(session); }
        catch (error) { throw session.closed ? stale() : error; }  // a failure that arrives after the session was closed is not news
        if (session.closed) throw stale();
        session.values.set(key, value);
        return value;
      })();
      session.promises.set(key, promise);
      promise.catch(() => { if (session.promises.get(key) === promise) session.promises.delete(key); });
      return promise;
    }
    /* The value of a finished request, or undefined (no request is started). */
    peek(key) { return this.session.values.get(key); }
    meta() { return this.once('meta', () => this.transport.meta()); }
    tree() { return this.once('tree', () => this.transport.tree()); }
    people(lang) { return this.once(`people:${lang}`, () => this.transport.people(lang)); }
    details(id, lang) { return this.once(`details:${lang}:${id}`, () => this.transport.details(id, lang)); }
    /* Who the signed-in account is (STORY-030, familyTree/me@1): one request per session of the family mode; the guest
       snapshot has no account (null, no request). */
    me() { return this.transport.me ? this.once('me', () => this.transport.me()) : Promise.resolve(null); }
    /* The self-link of the signed-in account (STORY-031): a write, never cached or shared. Its answer (the account after
       the link) becomes the answer of me() for the rest of the session; a refusal that says the account or the card
       changed (conflict; notfound — the person left the tree or the self-link is off) drops the kept account, so the next me() asks the server what is true now. An answer after the session was closed is stale. */
    async linkSelf(personId) {
      if (!this.transport.linkSelf) throw new SourceError('notfound', 'No self-link in this mode');
      const session = this.session;
      let value;
      try { value = await this.transport.linkSelf(personId); }
      catch (error) {
        if (session.closed) throw stale();
        if (error?.type === 'conflict' || error?.type === 'notfound') { session.promises.delete('me'); session.values.delete('me'); }
        throw error;
      }
      if (session.closed) throw stale();
      session.values.set('me', value);
      session.promises.set('me', Promise.resolve(value));
      return value;
    }
    /* The stories of a person (STORY-032): never cached, every opening of Details asks the server again (a story
       changed or deleted meanwhile is seen at once); held only by the screen that shows them. The guest snapshot has
       none (no request). An answer after the session was closed is stale. */
    async stories(personId) {
      if (!this.transport.stories) throw new SourceError('notfound', 'No stories in this mode');
      const session = this.session;
      let value;
      try { value = await this.transport.stories(personId); }
      catch (error) { throw session.closed ? stale() : error; }
      if (session.closed) throw stale();
      return value;
    }
    /* Every story of the family (STORY-036, the tab «Rodzinne historie»): the same rules as stories(). */
    async allStories() {
      if (!this.transport.allStories) throw new SourceError('notfound', 'No stories in this mode');
      const session = this.session;
      let value;
      try { value = await this.transport.allStories(); }
      catch (error) { throw session.closed ? stale() : error; }
      if (session.closed) throw stale();
      return value;
    }
    /* One story and its writing (STORY-033): never cached or shared; a write's answer is the story as the server holds
       it now. recheckAccount() asks /me again, uncached (after a 403 of a write: is the right still there?); its answer
       replaces the kept account. An answer after the session was closed is stale. */
    async guarded(method, ...args) {
      if (!this.transport[method]) throw new SourceError('notfound', `No ${method} in this mode`);
      const session = this.session;
      let value;
      try { value = await this.transport[method](...args); }
      catch (error) { throw session.closed ? stale() : error; }
      if (session.closed) throw stale();
      return value;
    }
    /* Editing the Details of a person (STORY-045): the state of the three fields for the editor and the write, never cached or shared.
       The Details view the page keeps is dropped after a write (forgetDetails), so the next opening reads the new text. */
    detailsEdit(id, lang) { return this.guarded('detailsEdit', id, lang); }
    saveDetails(id, body) { return this.guarded('saveDetails', id, body); }
    forgetDetails(id) {
      for (const key of [...this.session.promises.keys()]) if (key.startsWith('details:') && key.endsWith(`:${id}`)) { this.session.promises.delete(key); this.session.values.delete(key); }
    }
    story(id) { return this.guarded('story', id); }
    createStory(body) { return this.guarded('createStory', body); }
    updateStory(id, body) { return this.guarded('updateStory', id, body); }
    deleteStory(id, baseVersion) { return this.guarded('deleteStory', id, baseVersion); }
    /* The comments of a story (STORY-037): never cached or shared, held only by the screen that shows them; a create and a
       delete answer with the number of comments now. */
    comments(storyId) { return this.guarded('comments', storyId); }
    createComment(storyId, body) { return this.guarded('createComment', storyId, body); }
    deleteComment(storyId, commentId) { return this.guarded('deleteComment', storyId, commentId); }
    /* The likes of a story (STORY-038): never cached or shared, held only by the screen that shows them. */
    likes(storyId) { return this.guarded('likes', storyId); }
    putLike(storyId) { return this.guarded('putLike', storyId); }
    deleteLike(storyId) { return this.guarded('deleteLike', storyId); }
    /* The photos of a story (STORY-034): the upload and the clean-up of an uploaded file are writes, never cached. The
       object URL of a photo (kind 'thumb' | 'original') belongs to the session and is released with it (reset()), so after
       a sign-out or another account no photo address works and none is left in the page. */
    uploadStoryPhoto(fileId, file, type, options) { return this.guarded('uploadStoryPhoto', fileId, file, type, options); }
    discardStoryPhoto(fileId) { return this.guarded('discardStoryPhoto', fileId); }
    storyPhotoUrl(storyId, photo, kind) {
      if (!this.transport.storyPhotoBlob) return Promise.reject(new SourceError('notfound', 'No story photos in this mode'));
      return this.once(`story-photo:${storyId}:${photo.fileId}:${kind}`, async session => {
        const blob = await this.transport.storyPhotoBlob(storyId, photo, kind);
        try { await this.decode(blob); }
        catch (error) { throw new SourceError('corrupt', 'Broken story photo', {cause: error}); }
        const url = this.createUrl(blob);
        if (session.closed) { this.revokeUrl(url); throw stale(); }
        session.urls.add(url);
        return url;
      });
    }
    async recheckAccount() {
      const value = await this.guarded('me');
      this.session.values.set('me', value);
      this.session.promises.set('me', Promise.resolve(value));
      return value;
    }
    /* The portraits {id: {thumb, original, width, height}}: part of the meta file of the guest snapshot; the family
       mode asks for them separately (portraits() of its transport), when the first portrait is needed. */
    async portraits() {
      if (this.transport.portraits) return this.once('portraits', () => this.transport.portraits());
      return (await this.meta()).portraits || {};
    }
    async portrait(id) {
      const entry = (await this.portraits())[id];
      if (!entry) throw new SourceError('notfound', `No portrait: ${id}`);
      return entry;
    }
    /* Object URL of the thumbnail of a person; shared by the people who share the file. */
    async thumb(id) {
      const entry = await this.portrait(id);
      return this.once(`thumb:${entry.thumb}`, async session => {
        const blob = await this.transport.thumbBlob(entry);
        try { await this.decode(blob); }
        catch (error) { throw new SourceError('corrupt', `Broken thumbnail: ${entry.thumb}`, {cause: error}); }
        const url = this.createUrl(blob);
        if (session.closed) { this.revokeUrl(url); throw stale(); }
        session.urls.add(url);
        return url;
      });
    }
    /* The address of the full-size portrait: a plain address of the site (guest) or, when the transport needs the
       user's token (originalBlob, the family mode), an object URL of the session, released with it. */
    async original(id) {
      const entry = await this.portrait(id);
      if (!this.transport.originalBlob) return this.transport.originalUrl(entry);
      return this.once(`original:${entry.original}`, async session => {
        const url = this.createUrl(await this.transport.originalBlob(entry));
        if (session.closed) { this.revokeUrl(url); throw stale(); }
        session.urls.add(url);
        return url;
      });
    }
    /* A new session (another account, another language of the whole page…): the cache is dropped, the thumbnails
       are released, answers to requests of the old session are rejected. */
    reset() {
      const old = this.session;
      old.closed = true;
      for (const url of old.urls) this.revokeUrl(url);
      this.epoch++;
      this.session = this.open();
    }
    dispose() { this.reset(); }
  }

  /* Modes of the page: 'static' is the guest snapshot. The family mode of STORY-027 registers 'family' here (an
     adapter over the API transport); the loader never selects it for a guest. */
  const modes = new Map([['static', options => new GenealogySource(new StaticSource(options))],
    ['embedded', options => new GenealogySource(new EmbeddedSource(options))]]);
  const register = (name, factory) => modes.set(name, factory);
  const create = (name, options) => {
    if (!modes.has(name)) throw new SourceError('notfound', `Unknown source: ${name}`);
    return modes.get(name)(options);
  };
  return {SourceError, StaticSource, EmbeddedSource, GenealogySource, TYPES, register, create};
})();
