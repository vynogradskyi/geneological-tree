/* Reading the family stories (STORY-032, design-rules «Секция «Истории» в Details», «Участники и отметки», «Полная
   история», «Состояния»): the section «Historie» of Details and the full story inside the panel of Details, and the card of a story of the tab
   «Rodzinne historie» (STORY-036; the tab itself is web/stories-tab.js). Only the family mode draws them; a guest never
   gets here (no section, no request).

   The text of a story is the author's: it is never translated (data-i18n-ignore on every part that carries it) and never
   read as HTML — every piece goes in through textContent; line breaks are kept by CSS (pre-wrap). The captions are
   written through GenealogyI18n.t in the language of the moment: the page draws the screen again on a change of language.

   GenealogyStories.section(state, page)   <section> «Historie»: state {status: loading|error|ready, list, error, name}
   GenealogyStories.card(story, page, {matched}) the card of the tab: title, author and date, 3 lines of the text, the thumbnail of
                                           the first photo, the chips of the participants (those in `matched` — a Set of personIds
                                           of the filter — marked); page.showPerson(personId) for a chip, page.openStory(id) for the card
   GenealogyStories.full(story, page)      the full story
   GenealogyStories.excerpt(story, nameOf) the plain text of a story (mentions as plain text), for the rows
   GenealogyStories.mentionLabel(segment, nameOf)  what a mention shows: its own text, or the name as on the card
   page: {nameOf(personId) → name in the current language | null (not in the tree), miniCard(personId) → element,
          open(personId) (a person in the tree), openStory(id), openAll(), retry(), failureText(error),
          photoUrl(story, photo, kind) → Promise<url>, openPhoto(story, index) (STORY-034: the thumbnail of a row, the gallery)}
   Heading the page focuses and names the panel by: the full story <h2 id="story-title">.
   GenealogyStories.manage(story, page)    «Edytuj» and «Usuń» (STORY-033) with the confirmation of the delete, in the slot
                                           [data-write-slot="story-manage"]; page.edit(story, button), page.remove(story) →
                                           promise (rejects with SourceError; the screen then shows the failure and «Spróbuj ponownie»)
   Places of writing (filled by the page, STORY-031/033): [data-write-slot="add-story"] in the heading of the section,
   [data-write-slot="add-story-empty"] in the empty state, [data-write-slot="story-manage"] under the title of the full
   story (the author and an admin), [data-write-slot="story-actions"] under it (the likes of
   STORY-038: made by web/story-likes.js when the page has page.likes), [data-write-slot="comment-form"] under the list of comments (the form, or the notice of the self-link of an unlinked account).
   STORY-037: the full story also draws the comments (web/story-comments.js) in the reactions, when the page has page.comments (see
   there for the rest of the page's part); a row or a card shows the number of comments (story.commentCount), 0 too.
   page.notice() → 'saved' | 'changed' | null: the line above the title of the full story («Zapisano. …»). */
window.GenealogyStories = (() => {
  const SHOWN = 3;
  const i18n = () => window.GenealogyI18n;
  const t = (key, values) => (i18n() ? i18n().t(key, values) : key.replace(/\{(\w+)\}/g, (match, name) => values?.[name] ?? match));
  const make = (tag, className, text) => {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) element.textContent = text;
    return element;
  };
  const authored = element => { element.setAttribute('data-i18n-ignore', ''); return element; };
  const date = iso => {
    const value = new Date(iso);
    try { return new Intl.DateTimeFormat(i18n()?.language || 'pl', {day: 'numeric', month: 'long', year: 'numeric'}).format(value); }
    catch { return value.toISOString().slice(0, 10); }
  };

  function mentionLabel(segment, nameOf) {
    if (segment.text) return segment.text;
    return nameOf(segment.personId) ?? segment.savedName;
  }
  function excerpt(story, nameOf) {
    return story.body.map(segment => (segment.type === 'text' ? segment.text : mentionLabel(segment, nameOf))).join('');
  }

  /* «Autor · 28 listopada 2026»: the name of the author as on the card, or «Członek rodziny» (--muted) without a link. */
  function byline(story, page) {
    const line = make('span', 'story-row-meta');
    const name = story.authorPersonId ? page.nameOf(story.authorPersonId) : null;
    line.append(name ? authored(make('span', 'story-row-author', name)) : make('span', 'mini-member', t('Członek rodziny')),
      make('span', 'story-row-date', ` · ${date(story.createdAt)}`));
    return line;
  }
  /* The number of comments of a story (STORY-037): the bubble and the number, 0 too; the number is for the eye, the accessible name
     («3 komentarze») for a screen reader. Shared by the row of Details and the card of the tab. */
  function commentCounter(story) {
    const box = make('span', 'story-count story-count-comments');
    const count = story.commentCount ?? 0;
    const icon = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    icon.setAttribute('viewBox', '0 0 24 24'); icon.setAttribute('aria-hidden', 'true'); icon.setAttribute('class', 'story-count-icon');
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', 'M4 5.5h16v10H10l-4.5 3.5v-3.5H4z'); path.setAttribute('fill', 'none'); path.setAttribute('stroke', 'currentColor');
    path.setAttribute('stroke-width', '1.8'); path.setAttribute('stroke-linejoin', 'round');
    icon.append(path);
    const number = make('span', 'story-count-number', String(count));
    number.setAttribute('aria-hidden', 'true');
    box.dataset.count = String(count);
    box.append(icon, number, make('span', 'sr-only', window.GenealogyStoryComments ? window.GenealogyStoryComments.countLabel(count) : String(count)));
    return box;
  }
  /* The number of likes of a story (STORY-038): the heart (filled red when the current person has liked it) and the number, 0 too; no
     button and no list here. The accessible name says the number and, for a liked story, that the like is the reader's. */
  function likeCounter(story) {
    const box = make('span', 'story-count story-count-likes');
    const count = story.likeCount ?? 0, liked = story.likedByMe === true;
    const likes = window.GenealogyStoryLikes;
    const number = make('span', 'story-count-number', String(count));
    number.setAttribute('aria-hidden', 'true');
    box.dataset.count = String(count);
    box.dataset.liked = liked ? 'true' : 'false';
    const label = likes ? likes.countLabel(count) : String(count);
    if (likes) box.append(likes.heart(liked));
    box.append(number, make('span', 'sr-only', liked ? `${label}, ${t('Twoje polubienie')}` : label));
    return box;
  }
  function row(story, page) {
    const button = make('button', 'story-row');
    button.type = 'button';
    button.dataset.storyId = story.id;
    const body = make('span', 'story-row-body');
    body.append(authored(make('strong', 'story-row-title', story.title)), byline(story, page),
      authored(make('span', 'story-row-excerpt', excerpt(story, page.nameOf))));
    // The first photo with «+N» (STORY-034): only a story that has photos gets a thumbnail; the image is read under the token
    const thumb = story.photos?.length && page.photoUrl ? window.GenealogyStoryPhotos.thumb(story, page) : make('span', 'story-row-thumb');
    if (!thumb.dataset.photos) thumb.hidden = true;
    const counts = make('span', 'story-row-counts');  // the counters of the comments (STORY-037) and, before them, of the likes (STORY-038)
    counts.append(likeCounter(story), commentCounter(story));
    body.append(counts);
    button.append(thumb, body);
    button.addEventListener('click', () => page.openStory(story.id));
    return button;
  }
  function skeleton() {
    const box = make('div', 'story-skeletons');
    box.setAttribute('aria-hidden', 'true');
    for (let index = 0; index < SHOWN; index++) {
      const item = make('div', 'story-skeleton');
      for (const kind of ['title', 'meta', 'text', 'text short']) item.append(make('span', `skeleton-line story-skeleton-${kind.replace(' ', ' story-skeleton-')}`));
      box.append(item);
    }
    return box;
  }
  function slot(kind, className = '') {
    const element = make('div', `story-write-slot ${className}`.trim());
    element.dataset.writeSlot = kind;
    element.hidden = true;
    return element;
  }

  function section(state, page) {
    const element = make('section', 'details-section stories-section');
    element.dataset.storiesSection = '';
    const head = make('div', 'stories-head');
    head.append(make('h3', '', t('Historie')), slot('add-story', 'stories-write-slot'));
    element.append(head);
    if (state.status === 'loading') {
      element.setAttribute('aria-busy', 'true');
      element.append(make('p', 'sr-only', t('Wczytuję historie…')), skeleton());
    } else if (state.status === 'error') {
      const box = make('div', 'stories-error');
      box.setAttribute('role', 'alert');
      const retry = make('button', 'stories-retry', t('Spróbuj ponownie'));
      retry.type = 'button';
      retry.addEventListener('click', () => page.retry());
      box.append(make('p', '', page.failureText(state.error)), retry);
      element.append(box);
    } else if (!state.list.length) {
      const empty = make('div', 'stories-empty');
      empty.append(make('p', '', t('{value}: nie ma jeszcze historii. Opowiedz pierwszą — pojawi się u wszystkich jej uczestników.', {value: state.name})),
        slot('add-story-empty'));
      element.append(empty);
    } else {
      const rows = make('div', 'story-rows');
      rows.append(...state.list.slice(0, SHOWN).map(story => row(story, page)));
      element.append(rows);
      if (state.list.length > SHOWN) {
        const all = make('button', 'stories-all', t('Wszystkie historie ({value}) →', {value: state.list.length}));
        all.type = 'button';
        all.addEventListener('click', () => page.openAll());
        element.append(all);
      }
    }
    return authored(element);
  }

  /* The card of the tab (STORY-036): the same row as in Details (title, author and date, the text, the thumbnail) with 3 lines of
     the text, and under it the chips of the participants: those of the filter are marked (not by colour alone). A person who is
     no longer in the tree stays as the saved name without a link. */
  function card(story, page, {matched = new Set()} = {}) {
    const article = make('article', 'story-card');
    article.dataset.storyId = story.id;
    const open = row(story, page);
    open.classList.add('story-card-open');
    const chips = make('div', 'story-card-chips');
    for (const participant of story.participants) {
      const name = page.nameOf(participant.personId);
      if (name === null) { chips.append(authored(make('span', 'story-chip-gone', participant.savedName || '—'))); continue; }
      const chip = make('button', 'story-chip');
      chip.type = 'button';
      chip.dataset.personId = participant.personId;
      chip.append(authored(make('span', 'story-chip-name', name)));
      if (matched.has(participant.personId)) {
        chip.classList.add('on');
        chip.append(make('span', 'sr-only', `, ${t('w filtrze')}`));
      }
      chip.setAttribute('aria-label', `${name}${matched.has(participant.personId) ? `, ${t('w filtrze')}` : ''}. ${t('Pokaż w drzewie')}`);
      chip.addEventListener('click', () => page.showPerson(participant.personId));
      chips.append(chip);
    }
    article.append(open, chips);
    return authored(article);
  }

  /* A mention of the full story: a link to the person in the tree, or (the person was removed or merged) the saved text
     in --muted without a link. */
  function mention(segment, page) {
    const name = page.nameOf(segment.personId);
    if (name === null) return make('span', 'mention-gone', segment.text || segment.savedName);
    const button = make('button', 'mention', segment.text || name);
    button.type = 'button';
    button.dataset.personId = segment.personId;
    button.addEventListener('click', () => page.open(segment.personId));
    return button;
  }
  function full(story, page) {
    const article = make('article', 'story-full');
    article.dataset.storyId = story.id;
    const noticeKey = page.notice?.();
    const notice = noticeKey ? make('p', 'story-saved', t(noticeKey === 'saved' ? 'Zapisano. Historia jest widoczna dla całej rodziny.' : 'Historia została w międzyczasie zmieniona — poniżej jest aktualna wersja.')) : null;
    if (notice) notice.setAttribute('role', 'status');
    const title = authored(make('h2', 'story-title', story.title));
    title.id = 'story-title';
    title.lang = story.language;
    const manage = slot('story-manage', 'story-manage-slot');
    const author = make('div', 'story-byline');
    author.append(make('span', 'story-label', t('Autor')), page.miniCard(story.authorPersonId),
      make('span', 'story-date', t('dodano {value}', {value: date(story.createdAt)})));
    const people = make('div', 'story-people');
    const chips = make('div', 'story-chips');
    for (const participant of story.participants) {
      chips.append(page.nameOf(participant.personId) === null
        ? authored(make('span', 'story-chip-gone', participant.savedName || '—')) : page.miniCard(participant.personId));
    }
    people.append(make('span', 'story-label', t('Uczestnicy ({value})', {value: story.participants.length})), chips);
    const text = authored(make('div', 'story-text'));
    text.lang = story.language;
    for (const segment of story.body) text.append(segment.type === 'text' ? document.createTextNode(segment.text) : mention(segment, page));
    // The photos (STORY-034), after the text: the whole frame on a neutral ground; a photo opens the viewer of the page
    const gallery = story.photos?.length && page.photoUrl ? window.GenealogyStoryPhotos.gallery(story, page) : make('div', 'story-gallery');
    if (!story.photos?.length || !page.photoUrl) gallery.hidden = true;
    const reactions = make('div', 'story-reactions');  // the likes (STORY-038) and the comments (STORY-037)
    if (page.likes && window.GenealogyStoryLikes) reactions.append(window.GenealogyStoryLikes.section(story, page));
    else reactions.append(slot('story-actions'));
    if (page.comments && window.GenealogyStoryComments) reactions.append(window.GenealogyStoryComments.section(story, page));
    article.append(...(notice ? [notice] : []), title, manage, author, people, text, gallery, reactions);
    return authored(article);  // the captions are already in the language of the moment
  }

  /* «Edytuj» / «Usuń» of the author and of an admin (the server decides what is allowed; `canEdit` only shows the buttons).
     «Usuń» asks first (inline, no new dialog): the delete is complete and cannot be undone. */
  function manage(story, page) {
    const box = make('div', 'story-manage');
    const buttons = make('div', 'story-manage-buttons');
    const edit = make('button', 'story-edit', t('Edytuj'));
    edit.type = 'button'; edit.dataset.act = 'edit';
    edit.setAttribute('aria-label', t('Edytuj historię: {value}', {value: story.title}));
    const remove = make('button', 'story-delete', t('Usuń'));
    remove.type = 'button'; remove.dataset.act = 'delete';
    remove.setAttribute('aria-label', t('Usuń historię: {value}', {value: story.title}));
    buttons.append(edit, remove);
    const status = make('p', 'story-manage-error');
    status.setAttribute('role', 'alert'); status.hidden = true;
    const confirm = make('div', 'story-confirm');
    confirm.setAttribute('role', 'alertdialog'); confirm.hidden = true;
    box.append(buttons, status, confirm);
    let busy = false;
    const lock = on => { busy = on; edit.disabled = on; remove.disabled = on; for (const button of confirm.querySelectorAll('button')) button.disabled = on; };
    const failureLine = error => {
      switch (error?.type) {
        case 'network': return t('Brak sieci — historia nie została usunięta.');
        case 'rate': return t('Zbyt wiele zapisów. Spróbuj ponownie za chwilę.');
        case 'forbidden': return t('Nie masz prawa usunąć tej historii.');
        case 'conflict': return t('Historia została w międzyczasie zmieniona. Sprawdź jej aktualną wersję i usuń ją ponownie, jeśli chcesz.');
        default: return t('Serwer nie odpowiada — historia nie została usunięta.');
      }
    };
    function close(back = true) {
      confirm.hidden = true; confirm.replaceChildren();
      if (back) remove.focus();
    }
    function ask() {
      status.hidden = true; status.replaceChildren();
      const id = `story-delete-${story.id}`;
      const keep = make('button', 'story-confirm-safe', t('Anuluj')), go = make('button', 'story-confirm-danger', t('Usuń historię'));
      keep.type = 'button'; go.type = 'button';
      keep.addEventListener('click', () => close());
      go.addEventListener('click', () => run());
      confirm.setAttribute('aria-labelledby', id);
      confirm.replaceChildren(make('p', '', t('Usunąć historię? Nie będzie można jej przywrócić.')), make('div', 'story-confirm-actions', ''));
      confirm.firstChild.id = id;
      confirm.lastChild.append(go, keep);
      confirm.hidden = false;
      confirm.onkeydown = event => { if (event.key === 'Escape' && !busy) { event.preventDefault(); page.escapeHandled?.(); close(); } };
      keep.focus();
    }
    async function run() {
      if (busy) return;
      status.hidden = true;
      lock(true);
      try { await page.remove(story); }
      catch (error) {
        if (!box.isConnected) return;  // the screen was left (sign-out, another person): nothing to show
        lock(false);
        status.replaceChildren(make('span', '', failureLine(error)));
        if (error?.type !== 'conflict') {
          const again = make('button', 'story-manage-retry', t('Spróbuj ponownie'));
          again.type = 'button'; again.addEventListener('click', () => run());
          status.append(' ', again);
        }
        status.hidden = false;
        (status.querySelector('button') || remove).focus();
      }
    }
    edit.addEventListener('click', () => { if (!busy) page.edit(story, edit); });
    remove.addEventListener('click', () => { if (!busy) ask(); });
    return authored(box);
  }

  return {section, card, full, manage, excerpt, mentionLabel, skeleton, SHOWN};
})();
