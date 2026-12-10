/* Which data the page shows (STORY-021).
     file://                             the offline package: web/family-data.js holds the reduced guest snapshot (STORY-040,
                                         window.GENEALOGY_GUEST), read like the static views; a full legacy snapshot
                                         (window.GENEALOGY, the local copy of the owner) is still understood
     http(s), data/view/meta.json found  the guest snapshot: static views, loaded in stages (tree → cards; Details only in the
                                         family mode, from the API)
     http(s), no data/view/meta.json     the site of the older format: data/tree.json and data/tree.{lang}.json (legacy)
   The family mode (STORY-027) is entered here only by a browser where somebody has signed in before (the flag
   familyTree.signedIn, decision Q3): the SDK and the session are restored, and the tree comes from the API of the
   family. Everybody else — every guest — gets the snapshot; the explicit "Sign in" is handled by the page (app.js).
   The result then has family:true and the source 'family'; when the API does not answer it is
   {static:true, blocked:{error, session}}: the page shows the error only (no snapshot in its place, decision Q4).
   The result of GENEALOGY_READY is either the legacy state of the page or, for the snapshot,
   {static: true, source, meta, tree, language, people}: the meta and the tree view are loaded, the cards of the
   language are still on their way (`people` is a promise; the layout starts without waiting for it). */
window.GENEALOGY_READY = (async () => {
  const languages = ['pl', 'ru', 'en', 'uk'];
  const savedLanguage = () => {
    try { const saved = localStorage.getItem('genealogy-language'); if (languages.includes(saved)) return saved; } catch {}
    return 'pl';
  };
  async function snapshot(language = savedLanguage()) {
    const source = window.GenealogyDataSource.create('static');
    // The meta file, the tree and the cards of the language start together; the layout waits only for the first two.
    // On this computer (the local editor serves no snapshot) the meta file goes first: no needless failed requests.
    const local = ['127.0.0.1', 'localhost'].includes(location.hostname);
    const meta = source.meta();
    meta.catch(() => {});
    if (local) { try { await meta; } catch (error) { if (error.type === 'notfound') { source.dispose(); return null; } throw error; } }
    const people = source.people(language), tree = source.tree();
    for (const request of [meta, tree, people]) request.catch(() => {});  // the page reports a failure itself
    try { return {static: true, source, meta: await meta, tree: await tree, language, people}; }
    catch (error) {
      if (error.type === 'notfound') { source.dispose(); return null; }  // a site without the guest snapshot
      throw error;
    }
  }
  /* The package opened from a disk: the same state as the site's snapshot, from the views inside the script. */
  function embedded(data) {
    const source = window.GenealogyDataSource.create('embedded', {data}), language = savedLanguage();
    const meta = source.meta(), tree = source.tree(), people = source.people(language);
    for (const request of [meta, tree, people]) request.catch(() => {});  // the page reports a failure itself
    return Promise.all([meta, tree]).then(([metaValue, treeValue]) => ({static: true, source, meta: metaValue, tree: treeValue, language, people}));
  }
  const flagSet = () => { try { return localStorage.getItem(window.GenealogyFamilySession.FLAG) === '1'; } catch { return false; } };
  window.GenealogyGuestSnapshot = snapshot;  // the page returns to the guest snapshot through this (sign-out)
  /* A browser that has signed in before: restore the session, then the family tree. null: continue as a guest. */
  async function family() {
    const wait = document.getElementById('family-wait');
    if (wait) wait.hidden = false;
    const session = window.GenealogyFamilySession.create();
    window.GENEALOGY_SESSION = session;
    const guest = window.GenealogyDataSource.create('static');
    try {
      const blocked = error => ({static: true, blocked: {error, session}});
      let meta;
      try { meta = await guest.meta(); } catch (error) { if (error.type === 'notfound') return null; return blocked(error); }  // the page offers a retry
      if (!meta.family?.signIn) { return null; }
      let account;
      try { account = await session.restore(); }
      catch (error) {
        if (error.type === 'config') return null;  // the site has no usable configuration: a guest site
        return blocked(error);
      }
      if (!account) return null;  // the session is gone: the flag is removed, the site opens as for a guest
      const language = savedLanguage(), config = await session.config();
      const source = window.GenealogyDataSource.create('family', {session, config, base: {presentation: meta.presentation, credits: meta.credits}});
      let tree;
      try { tree = await source.tree(); }
      catch (error) {
        source.dispose();
        if (error.type === 'auth' || error.type === 'forbidden') { await session.signOut(); return {notice: error.type, guestNotice: true}; }
        return blocked(error);
      }
      session.markSignedIn();
      const people = source.people(language);
      people.catch(() => {});
      // No account here (STORY-030): the page reads it from the session; it also empties this result once taken (app.js).
      return {static: true, family: true, source, session, meta: await source.meta(), tree, language, people};
    } finally { guest.dispose(); }
  }
  if (location.protocol !== 'file:') {
    let notice = null;
    if (window.GenealogyFamilySession?.create && flagSet()) {
      const result = await family();
      if (result?.guestNotice) notice = result.notice; else if (result) return result;
    }
    const staticSnapshot = await snapshot();
    if (staticSnapshot) return notice ? {...staticSnapshot, notice} : staticSnapshot;
    const response = await fetch('data/tree.json', {cache: 'no-store'});
    if (response.ok) {
      const state = await response.json(); state.translations = {};
      for (const lang of languages) {
        const localized = await fetch(`data/tree.${lang}.json`, {cache: 'no-store'});
        if (!localized.ok) throw Error('Missing tree translation: ' + lang);
        state.translations[lang] = await localized.json();
      }
      return state;
    }
  }
  return new Promise((resolve, reject) => {
    function load(path, fallback) {
      const script = document.createElement('script');
      script.src = path;
      script.onload = () => {
        if (window.GENEALOGY_GUEST?.tree) { resolve(embedded(window.GENEALOGY_GUEST)); return; }
        if (window.GENEALOGY?.data) resolve(window.GENEALOGY); else fallback();
      };
      script.onerror = fallback;
      document.head.append(script);
    }
    load('web/family-data.js', () => load('web/example-data.js', () => reject(Error('Nie udało się odczytać danych przykładowych.'))));
  });
})();
