/* The photos of a family story on the site (STORY-034, design-rules «Фото истории», «Состояния»): the checks of a chosen
   file, the field «Zdjęcia (N z 3)» of the editor (upload with progress, ×, retry, no duplicates) and the pieces of the
   reading screens (the thumbnail of a row with «+N», the gallery of the full story). Only the family mode draws them; a
   guest never gets here (no field, no request, no photo).

   The files never go through this page's storage: a chosen file lives in memory (and as a blob: preview of the editor)
   until the story is saved or the editor is left; the draft of a new story keeps no photo (only how many there were, so the
   page can say «choose them again»). An uploaded file that no story will use is deleted at once (× or Cancel); what is
   left is removed by the lifecycle rule of the bucket.

   GenealogyStoryPhotos.LIMITS                        {count: 3, bytes: 10485760}
   GenealogyStoryPhotos.sniff(bytes)                  'image/jpeg' | 'image/png' | 'image/webp' | 'image/heic' | 'image/heif' | null (by the first bytes, never by the name)
   GenealogyStoryPhotos.inspect(file)                 Promise<{ok: true, type} | {ok: false, reason: 'size' | 'empty' | 'type'}>
   GenealogyStoryPhotos.reasonOf(error)               the reason of a failed upload or a refused photo: {key, values?} (a caption key of this file)
   GenealogyStoryPhotos.field({page, story, onChange, announce}) → controller (the editor draws it)
     page.photos: {upload(file, {fileId, type, onProgress, signal}) → Promise, discard(fileId), url(story, photoRef, 'thumb'|'original') → Promise<url>}
     controller: element, paint(), request() → [{fileId}], pending() → number still uploading, count(), changed(), setBusy(on),
                 restoreHint(count) (the draft had photos), reject(index, code) (the server refused photo `index`),
                 discardAll() (delete what was uploaded and not saved), dispose() (stop requests, release the previews)
   GenealogyStoryPhotos.thumb(story, page, {size})    the thumbnail of the first photo with «+N» for a row of a list
   GenealogyStoryPhotos.gallery(story, page)          the gallery of the full story: page.openPhoto(story, index)
   page (reading): {photoUrl(story, photo, kind) → Promise<url>, openPhoto(story, index)} */
window.GenealogyStoryPhotos = (() => {
  const LIMITS = Object.freeze({count: 3, bytes: 10485760});
  const i18n = () => window.GenealogyI18n;
  const t = (key, values) => (i18n() ? i18n().t(key, values) : key.replace(/\{(\w+)\}/g, (match, name) => values?.[name] ?? match));
  const ACCEPT = 'image/*,.heic,.heif';
  const HEIF_BRANDS = ['heic', 'heix', 'hevc', 'hevx', 'heim', 'heis', 'mif1', 'msf1', 'heif'];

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

  /* ---- the checks of a file (the server checks again: its answer decides) ---- */
  function sniff(bytes) {
    const at = (index, text) => [...text].every((char, offset) => bytes[index + offset] === char.charCodeAt(0));
    if (!bytes || bytes.length < 12) return null;
    if (bytes[0] === 0xFF && bytes[1] === 0xD8 && bytes[2] === 0xFF) return 'image/jpeg';
    if (bytes[0] === 0x89 && at(1, 'PNG') && bytes[4] === 0x0D && bytes[5] === 0x0A && bytes[6] === 0x1A && bytes[7] === 0x0A) return 'image/png';
    if (at(0, 'RIFF') && at(8, 'WEBP')) return 'image/webp';
    if (at(4, 'ftyp')) {
      const brand = String.fromCharCode(...bytes.slice(8, 12));
      if (HEIF_BRANDS.includes(brand)) return brand === 'mif1' || brand === 'heif' || brand === 'msf1' ? 'image/heif' : 'image/heic';
    }
    return null;
  }
  async function inspect(file) {
    if (!file || file.size === 0) return {ok: false, reason: 'empty'};
    if (file.size > LIMITS.bytes) return {ok: false, reason: 'size'};
    let head;
    try { head = new Uint8Array(await file.slice(0, 32).arrayBuffer()); } catch { return {ok: false, reason: 'type'}; }
    const type = sniff(head);
    return type ? {ok: true, type} : {ok: false, reason: 'type'};
  }
  /* What the message «Zdjęcie N nie zostało wysłane (…)» gives as the reason. */
  function reasonOf(error) {
    if (typeof error === 'string') error = {reason: error};
    const code = error?.code, reason = error?.reason;
    if (reason === 'size' || code === 'photo_too_large') return {key: 'większe niż 10 MB'};
    if (reason === 'empty') return {key: 'plik jest pusty'};
    if (reason === 'type' || code === 'photo_type') return {key: 'to nie jest zdjęcie JPEG, PNG, WebP ani HEIC'};
    if (reason === 'limit' || code === 'photos_invalid') return {key: 'historia może mieć najwyżej 3 zdjęcia'};
    if (code === 'photo_unreadable') return {key: 'plik jest uszkodzony lub nie da się go odczytać'};
    if (code === 'photo_missing') return {key: 'plik nie dotarł na serwer — wybierz zdjęcie ponownie'};
    if (error?.type === 'network') return {key: 'brak sieci'};
    if (error?.type === 'rate') return {key: 'zbyt wiele prób, spróbuj za chwilę'};
    if (error?.type === 'forbidden') return {key: 'brak uprawnień do wysyłania zdjęć'};
    return {key: 'serwer nie odpowiada'};
  }

  /* ---- the image of a tile or a row: the object URL comes from the session of the source and is released with it ---- */
  function loadInto(img, box, story, photo, kind, page) {
    box.classList.add('photo-loading');
    (page.photoUrl || page.photos.url)(story, photo, kind).then(url => {
      img.onload = () => { box.classList.remove('photo-loading'); };
      img.onerror = () => { box.classList.remove('photo-loading'); box.classList.add('photo-failed'); };
      img.src = url;
    }, error => {
      if (error?.stale) return;
      box.classList.remove('photo-loading'); box.classList.add('photo-failed');
    });
  }
  function thumb(story, page) {
    const box = h('span', {class: 'story-row-thumb'});
    if (!story.photos.length) { box.hidden = true; return box; }
    const img = h('img', {class: 'story-thumb-image', alt: '', draggable: 'false', decoding: 'async'});
    box.append(img);
    if (story.photos.length > 1) {
      box.append(h('i', {class: 'story-thumb-more', text: `+${story.photos.length - 1}`, 'aria-label': t('Jeszcze zdjęć: {value}', {value: story.photos.length - 1}), role: 'img'}));
    }
    box.dataset.photos = String(story.photos.length);
    loadInto(img, box, story, story.photos[0], 'thumb', page);
    return box;
  }
  function gallery(story, page) {
    const box = h('div', {class: 'story-gallery', role: 'group', 'aria-label': t('Zdjęcia historii ({value})', {value: story.photos.length})});
    if (!story.photos.length) { box.hidden = true; return box; }
    story.photos.forEach((photo, index) => {
      const img = h('img', {class: 'story-photo-image', alt: '', draggable: 'false', decoding: 'async'});
      const button = h('button', {type: 'button', class: 'story-photo', 'data-index': String(index),
        'aria-label': t('Powiększ zdjęcie {index} z {total}', {index: index + 1, total: story.photos.length})}, img);
      loadInto(img, button, story, photo, 'thumb', page);
      button.addEventListener('click', () => page.openPhoto(story, index));
      box.append(button);
    });
    return box;
  }

  /* ---- the field of the editor ---- */
  let serial = 0;
  function field({page, story, onChange = () => {}, announce = () => {}}) {
    const uid = `story-photos-${++serial}`, api = page.photos, W = () => window.GenealogyStoryWrite;
    const items = [];  // {key, fileId, status: saved | uploading | ready | failed, percent, file, type, reason, attempts, preview, removed, abort, signature}
    let busy = false, errors = [], hint = 0, disposed = false, key = 0;
    const reserved = new Set();  // files being checked: the same file chosen twice at once is one photo
    const initial = (story?.photos || []).map(photo => photo.fileId);
    for (const photo of story?.photos || []) items.push({key: ++key, fileId: photo.fileId, status: 'saved', photo, percent: 100});

    const input = h('input', {type: 'file', id: `${uid}-input`, class: 'story-photo-input', accept: ACCEPT, multiple: true, hidden: true, tabindex: '-1', 'aria-hidden': 'true'});
    const legend = h('legend'), help = h('p', {class: 'story-hint', id: `${uid}-hint`}), list = h('ul', {class: 'story-photo-grid'});
    const add = h('button', {type: 'button', class: 'story-photo-add'}), full = h('p', {class: 'story-hint story-photo-full', hidden: true});
    const problems = h('div', {class: 'story-photo-errors', role: 'alert'}), note = h('p', {class: 'story-photo-note', hidden: true});
    const element = h('fieldset', {class: 'story-photos', 'aria-describedby': `${uid}-hint`}, legend, help, list, add, input, full, problems, note);
    element.dataset.storyPhotos = '';

    const included = () => items.filter(item => item.status === 'saved' || item.status === 'ready');
    const pending = () => items.filter(item => item.status === 'uploading').length;
    const number = item => items.indexOf(item) + 1;

    function paintTile(item) {
      const n = number(item), tile = item.element;
      tile.dataset.state = item.status; tile.dataset.fileId = item.fileId;
      const view = tile.querySelector('.story-photo-view'), over = tile.querySelector('.story-photo-over');
      view.classList.toggle('photo-failed', item.status === 'failed');
      const remove = tile.querySelector('.story-photo-remove');
      remove.setAttribute('aria-label', t('Usuń zdjęcie {value}', {value: n})); remove.disabled = busy;
      over.replaceChildren();
      if (item.status === 'uploading') {
        const bar = h('span', {class: 'story-photo-bar', role: 'progressbar', 'aria-valuemin': '0', 'aria-valuemax': '100', 'aria-valuenow': String(item.percent),
          'aria-label': t('Wysyłanie zdjęcia {value}', {value: n})}, h('i', {style: `width:${item.percent}%`}));
        over.append(bar, h('span', {class: 'story-photo-percent', text: t('Wysyłanie {value}%', {value: item.percent})}));
      } else if (item.status === 'failed') {
        const retry = h('button', {type: 'button', class: 'story-photo-retry', text: t('Spróbuj ponownie')});
        retry.disabled = busy || !item.file;
        retry.addEventListener('click', () => start(item));
        over.append(h('span', {class: 'story-photo-percent story-photo-bad', text: t('Nie wysłano')}), item.file ? retry : null);
      }
      const img = view.querySelector('img');
      img.setAttribute('alt', item.type === 'image/heic' || item.type === 'image/heif' ? t('Zdjęcie {value}: format HEIC, podgląd niedostępny', {value: n}) : t('Zdjęcie {value}: podgląd', {value: n}));
    }
    function makeTile(item) {
      const img = h('img', {class: 'story-photo-preview', alt: '', draggable: 'false'});
      const view = h('span', {class: 'story-photo-view'}, img, h('span', {class: 'story-photo-heic', hidden: true, 'aria-hidden': 'true', text: 'HEIC'}));
      const remove = h('button', {type: 'button', class: 'story-photo-remove'}, h('span', {'aria-hidden': 'true', text: '×'}));
      remove.addEventListener('click', () => drop(item));
      item.element = h('li', {class: 'story-photo-tile'}, view, h('span', {class: 'story-photo-over'}), remove);
      if (item.status === 'saved') loadInto(img, view, story, item.photo, 'thumb', page);
      else if (item.type === 'image/heic' || item.type === 'image/heif') { view.querySelector('.story-photo-heic').hidden = false; img.hidden = true; }
      else { item.preview = URL.createObjectURL(item.file); img.src = item.preview; }
    }
    function paint() {
      legend.textContent = t('Zdjęcia ({count} z {max})', {count: items.length, max: LIMITS.count});
      help.textContent = t('Do 3 zdjęć, do 10 MB każde: JPEG, PNG, WebP lub HEIC z iPhone’a (zamieniamy go automatycznie). Dane o lokalizacji (GPS) są usuwane przy wysyłaniu. Zdjęć nie przycinamy i nie stają się portretem osoby.');
      add.textContent = t('+ Dodaj zdjęcie');
      add.disabled = busy || items.length >= LIMITS.count;
      add.setAttribute('aria-disabled', add.disabled ? 'true' : 'false');
      full.hidden = items.length < LIMITS.count;
      full.textContent = full.hidden ? '' : t('Jest już 3 zdjęcia — to najwięcej. Usuń jedno, aby dodać inne.');
      for (const item of items) { if (!item.element) makeTile(item); paintTile(item); }
      list.replaceChildren(...items.map(item => item.element));
      problems.replaceChildren(...errors.map(text => h('p', {class: 'story-error', text})));
      problems.hidden = !errors.length;
      note.hidden = !hint || items.length > 0;
      note.textContent = note.hidden ? '' : t('Zdjęcia nie są zapisywane w szkicu. Wybierz je ponownie (było ich: {value}).', {value: hint});
    }
    function changed() { paint(); onChange(); }
    function say(text) { announce(text); }

    async function start(item) {
      if (item.status === 'uploading' || disposed) return;
      item.status = 'uploading'; item.percent = 0; item.reason = null; item.attempts = (item.attempts || 0) + 1;
      const controller = new AbortController();
      item.abort = () => controller.abort();
      errors = errors.filter(text => text !== item.message); item.message = null;
      changed();
      try {
        await api.upload(item.file, {fileId: item.fileId, type: item.type, signal: controller.signal, onProgress: percent => {
          if (item.status !== 'uploading' || item.removed) return;
          item.percent = percent;
          const bar = item.element?.querySelector('.story-photo-bar'), text = item.element?.querySelector('.story-photo-percent');
          if (bar) { bar.setAttribute('aria-valuenow', String(percent)); bar.firstChild.style.width = `${percent}%`; }
          if (text) text.textContent = t('Wysyłanie {value}%', {value: percent});
        }});
        if (item.removed || disposed) return;
        item.status = 'ready';
      } catch (error) {
        if (item.removed || disposed || error?.cancelled || error?.stale) return;
        // A repeat of a try whose answer was lost: the first one may have stored the file, and the rules forbid a second
        // create of the same name. The server then finds the file when the story is saved, or says it is missing.
        if (error?.type === 'forbidden' && item.attempts > 1) item.status = 'ready';
        else {
          item.status = 'failed'; item.reason = reasonOf(error);
          item.message = t('Zdjęcie {value} nie zostało wysłane ({reason}). Historia zostanie zapisana bez niego — albo wybierz inne zdjęcie.', {value: number(item), reason: t(item.reason.key)});
          errors.push(item.message);
        }
      }
      item.abort = null;
      changed();
    }
    function drop(item) {
      if (busy) return;
      const index = items.indexOf(item), n = index + 1;
      if (index < 0) return;
      item.removed = true; item.abort?.();
      if (item.status === 'uploading' || item.status === 'ready' || (item.status === 'failed' && item.attempts > 1)) api.discard(item.fileId);
      if (item.preview) { URL.revokeObjectURL(item.preview); item.preview = null; }
      errors = errors.filter(text => text !== item.message);
      items.splice(index, 1);
      changed();
      say(t('Usunięto zdjęcie {value}.', {value: n}));
      (list.querySelectorAll('.story-photo-remove')[Math.min(index, items.length - 1)] || add).focus();
    }
    let queue = Promise.resolve();  // choices are handled one after another: a second one never overlaps (or drops files of) the first
    function choose(files) { queue = queue.then(() => pick(files), () => pick(files)); return queue; }
    async function pick(files) {
      if (disposed) return;
      if (busy) { errors = [t('Trwa zapisywanie historii — dodaj zdjęcia po zapisie albo po jego zakończeniu.')]; paint(); return; }  // not dropped silently
      errors = errors.filter(text => items.some(item => item.message === text));  // the messages of the other tiles stay
      let rejected = 0;
      for (const file of files) {
        const signature = `${file.name}|${file.size}|${file.lastModified}`;
        if (reserved.has(signature) || items.some(item => item.signature === signature)) { errors.push(t('To zdjęcie jest już dodane.')); continue; }  // the same file twice
        const slot = items.length + 1 + rejected;
        reserved.add(signature);
        if (items.length >= LIMITS.count) {
          reserved.delete(signature);
          errors.push(t('Zdjęcie {value} nie zostało dodane ({reason}). Historia zostanie zapisana bez niego — albo wybierz inne zdjęcie.', {value: slot, reason: t(reasonOf('limit').key)}));
          rejected++; continue;
        }
        const verdict = await inspect(file);
        reserved.delete(signature);
        if (disposed) return;
        if (!verdict.ok) {
          errors.push(t('Zdjęcie {value} nie zostało dodane ({reason}). Historia zostanie zapisana bez niego — albo wybierz inne zdjęcie.', {value: slot, reason: t(reasonOf(verdict).key)}));
          rejected++; continue;
        }
        if (items.length >= LIMITS.count) {  // the limit was reached while this file was checked
          errors.push(t('Zdjęcie {value} nie zostało dodane ({reason}). Historia zostanie zapisana bez niego — albo wybierz inne zdjęcie.', {value: slot, reason: t(reasonOf('limit').key)}));
          rejected++; continue;
        }
        const item = {key: ++key, fileId: W().newId(), status: 'new', percent: 0, file, type: verdict.type, signature, attempts: 0};
        items.push(item);
        start(item);
        say(t('Dodano zdjęcie {value}.', {value: items.length}));
      }
      paint(); onChange();
    }
    add.addEventListener('click', () => { if (!add.disabled) input.click(); });
    input.addEventListener('change', () => { const files = [...input.files]; input.value = ''; choose(files); });

    return {
      element, paint,
      request: () => included().map(item => ({fileId: item.fileId})),
      pending, count: () => items.length,
      /* Is the list of photos not what the story had (a new story: any photo is a change). */
      changed: () => JSON.stringify(included().map(item => item.fileId)) !== JSON.stringify(initial) || items.some(item => item.status === 'uploading'),
      setBusy(on) { busy = on; paint(); },
      restoreHint(count) { hint = Number.isInteger(count) && count > 0 ? count : 0; paint(); },
      /* The server refused the photo at `index` of the request: it stays on the screen as failed (× removes it; Save without it). */
      reject(index, code) {
        const item = included()[index];
        if (!item) return false;
        item.status = 'failed'; item.reason = reasonOf({code}); item.file = null;  // the same bytes would be refused again: no retry, only ×
        item.message = t('Zdjęcie {value} nie zostało wysłane ({reason}). Historia zostanie zapisana bez niego — albo wybierz inne zdjęcie.', {value: number(item), reason: t(item.reason.key)});
        errors = [...errors, item.message];
        paint(); onChange();
        return true;
      },
      /* Cancel, discard: what was uploaded and will not be saved is deleted at once (best effort). */
      discardAll() {
        for (const item of items) {
          item.removed = true; item.abort?.();
          if (item.status !== 'saved') api.discard(item.fileId);
        }
      },
      /* Draft deleted: the form starts again, without photos. */
      reset() {
        for (const item of items) {  // a running upload is stopped and its file deleted; it must not call back into a tile that is gone
          item.removed = true; item.abort?.();
          if (item.status !== 'saved') api.discard(item.fileId);
          if (item.preview) { URL.revokeObjectURL(item.preview); item.preview = null; }
        }
        items.length = 0; errors = []; hint = 0; paint();
      },
      dispose() {
        disposed = true;
        for (const item of items) { item.abort?.(); if (item.preview) { URL.revokeObjectURL(item.preview); item.preview = null; } }
      },
      get items() { return items; }
    };
  }

  return {LIMITS, ACCEPT, sniff, inspect, reasonOf, field, thumb, gallery};
})();
