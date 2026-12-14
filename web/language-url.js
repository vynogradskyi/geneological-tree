/* The interface language and the address (STORY-043).
   One place decides the language at start: a valid `?lang=` of the address, else the saved choice
   (localStorage 'genealogy-language'), else Polish. Only the exact lower-case values pl, ru, en, uk are accepted; any
   other value, an empty one and any repeated `lang` are ignored (the browser language is not used). A valid value of the
   address is saved as the new choice; a fallback or the default is not. The address always carries exactly one
   `lang=<shown language>`: it is written at start and after every change with history.replaceState (no reload, no new
   history entry, no request; also after Back/Forward); every other `lang` entry is removed, other parameters and the hash are kept byte for byte.
   Nothing here touches the network, and a browser that refuses replaceState or storage only loses the address / the choice. */
window.GenealogyLanguage = (() => {
  const languages = ['pl', 'ru', 'en', 'uk'], KEY = 'genealogy-language';
  const valid = value => languages.includes(value);
  const saved = () => { try { const value = localStorage.getItem(KEY); return valid(value) ? value : null; } catch { return null; } };
  /* The language of a query string, or null (absent, invalid, empty or repeated `lang`; `lang[]` is another name). */
  function fromSearch(search) {
    let values;
    try { values = new URLSearchParams(search).getAll('lang'); } catch { return null; }
    return values.length === 1 && valid(values[0]) ? values[0] : null;
  }
  const isLangKey = key => { try { return decodeURIComponent(key.replace(/\+/g, ' ')) === 'lang'; } catch { return false; } };
  /* The query string with exactly one `lang=<language>` (in the place of the first `lang` entry, else at the end). */
  function searchFor(search, language) {
    const raw = String(search || '').replace(/^\?/, ''), out = [];
    let placed = false;
    for (const part of raw === '' ? [] : raw.split('&')) {
      if (isLangKey(part.split('=')[0])) { if (!placed) { out.push('lang=' + language); placed = true; } }
      else out.push(part);
    }
    if (!placed) out.push('lang=' + language);
    return '?' + out.join('&');
  }
  let shown = 'pl';
  function writeAddress(language) {
    try {
      const search = searchFor(location.search, language);
      if (search !== location.search) history.replaceState(history.state, '', location.pathname + search + location.hash);
    } catch { /* the address stays as it is; the language still changes */ }
  }
  function start() {
    const fromUrl = fromSearch(location.search);
    if (fromUrl) { try { localStorage.setItem(KEY, fromUrl); } catch { /* storage blocked */ } }
    shown = fromUrl || saved() || 'pl';
    writeAddress(shown);
  }
  /* A change made by the user (GenealogyI18n.setLanguage): the address follows; the choice is saved there. */
  function set(language) { if (!valid(language)) return; shown = language; writeAddress(language); }
  start();
  /* Back/Forward can land on an entry the page pushed before the language was changed (`?lang=pl#stories`): the page does not
     reload, so the entry is rewritten (replace, never a new entry) to the language that is shown. Registered before app.js. */
  window.addEventListener?.('popstate', () => writeAddress(shown));
  return {languages, fromSearch, searchFor, set, get current() { return shown; }};
})();
