/* Reading the family stories (STORY-032, design-rules «Секция «Истории» в Details», «Участники и отметки», «Полная
   история», «Состояния»): the section «Historie» of Details, the temporary list «Wszystkie historie (N)» (until the tab
   of STORY-036) and the full story, all inside the panel of Details. Only the family mode draws them; a guest never
   gets here (no section, no request).

   The text of a story is the author's: it is never translated (data-i18n-ignore on every part that carries it) and never
   read as HTML — every piece goes in through textContent; line breaks are kept by CSS (pre-wrap). The captions are
   written through GenealogyI18n.t in the language of the moment: the page draws the screen again on a change of language.

   GenealogyStories.section(state, page)   <section> «Historie»: state {status: loading|error|ready, list, error, name}
   GenealogyStories.list(list, page)       the temporary list of every story of the person (same rows)
   GenealogyStories.full(story, page)      the full story
   GenealogyStories.excerpt(story, nameOf) the plain text of a story (mentions as plain text), for the rows
   GenealogyStories.mentionLabel(segment, nameOf)  what a mention shows: its own text, or the name as on the card
   page: {nameOf(personId) → name in the current language | null (not in the tree), miniCard(personId) → element,
          open(personId) (a person in the tree), openStory(id), openAll(), retry(), failureText(error)}
   Headings the page focuses and names the panel by: the full story <h2 id="story-title">, the list <h2 id="stories-list-title">.
   Places of writing (filled by the page, STORY-031/033): [data-write-slot="add-story"] in the heading of the section,
   [data-write-slot="add-story-empty"] in the empty state, [data-write-slot="story-actions"] under the full story. */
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
  function row(story, page) {
    const button = make('button', 'story-row');
    button.type = 'button';
    button.dataset.storyId = story.id;
    const body = make('span', 'story-row-body');
    body.append(authored(make('strong', 'story-row-title', story.title)), byline(story, page),
      authored(make('span', 'story-row-excerpt', excerpt(story, page.nameOf))));
    const thumb = make('span', 'story-row-thumb');  // the first photo with «+N» (STORY-034)
    thumb.hidden = true;
    const counts = make('span', 'story-row-counts');  // the counters of likes and comments (STORY-037/038)
    counts.hidden = true;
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

  function list(stories, page) {
    const element = make('section', 'stories-list');
    element.append(make('h2', 'stories-list-title', t('Wszystkie historie ({value})', {value: stories.length})));
    element.querySelector('h2').id = 'stories-list-title';
    const rows = make('div', 'story-rows');
    rows.append(...stories.map(story => row(story, page)));
    element.append(rows);
    return authored(element);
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
    const title = authored(make('h2', 'story-title', story.title));
    title.id = 'story-title';
    title.lang = story.language;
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
    const gallery = make('div', 'story-gallery');  // the photos (STORY-034)
    gallery.hidden = true;
    const reactions = make('div', 'story-reactions');  // the likes and the comments (STORY-037/038)
    reactions.append(slot('story-actions'));
    article.append(title, author, people, text, gallery, reactions);
    return authored(article);  // the captions are already in the language of the moment
  }

  return {section, list, full, excerpt, mentionLabel, SHOWN};
})();
