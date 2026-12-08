/* The mini card of a person of the tree (STORY-030, design-rules «Полная история», «Комментарии», «Лайки»): the author of
   a story, of a comment, somebody who liked. Portrait or initials under the colour band of the branch, the name as on
   the card in the current language, the years; pressing it opens that person in the tree. Without a person (the link
   of the account was removed, or the person is no longer in the tree) it is the plain caption "Członek rodziny" in
   --muted: no card, no portrait, no link. Neither UID nor email ever reaches this module: the author comes as a
   personId of the server answer (authorPersonId), resolved by the page against the people it shows.

   GenealogyMiniCard.render(view, {onOpen})  view {personId, name, years, initials, band, portraitUrl} or null → element
     options (STORY-031, the choice of one's own card): label — the template of the accessible name ('Wybierz: {value}'
     instead of 'Otwórz: {value}'); detail — one more line (the maiden name); still — a card that is not a button
   GenealogyMiniCard.bind({view, open})      the page gives its people (view(personId) → view | null) and navigation
   GenealogyMiniCard.forPerson(personId)     the element for a person of the page (the screens of STORY-032/037/038)
   GenealogyMiniCard.paintPortrait(id, url)  a portrait that finished loading replaces the initials of shown cards
   GenealogyMiniCard.unbind()                the page left the family mode: nothing to resolve any more

   The caption is written in Polish and translated by GenealogyI18n.dom (it follows a later change of language); names,
   years and the accessible name are in the language of the moment (data-i18n-ignore): the screen draws the card again
   when the cards change language. */
window.GenealogyMiniCard = (() => {
  let page = null;
  const i18n = () => window.GenealogyI18n;
  const translate = element => { i18n()?.dom(element); return element; };

  function avatar(view) {
    const box = document.createElement('span');
    box.className = 'mini-card-avatar';
    box.setAttribute('aria-hidden', 'true');
    if (view.portraitUrl) {
      const image = document.createElement('img');
      image.src = view.portraitUrl; image.alt = ''; image.draggable = false;
      box.append(image);
    } else {
      const initials = document.createElement('b');
      initials.textContent = view.initials || '?';
      initials.setAttribute('data-i18n-ignore', '');
      box.append(initials);
    }
    return box;
  }

  function render(view, {onOpen, label: template = 'Otwórz: {value}', detail = '', still = false} = {}) {
    if (!view) {
      const caption = document.createElement('span');
      caption.className = 'mini-member';
      caption.textContent = 'Członek rodziny';
      return translate(caption);
    }
    const button = document.createElement(still ? 'span' : 'button');
    if (!still) button.type = 'button';
    button.className = still ? 'mini-card mini-card-still' : 'mini-card';
    button.dataset.personId = view.personId;
    if (view.band) button.style.setProperty('--mini-band', view.band);
    const text = document.createElement('span');
    text.className = 'mini-card-text';
    text.setAttribute('data-i18n-ignore', '');
    const name = document.createElement('span');
    name.className = 'mini-card-name';
    name.textContent = view.name;
    text.append(name);
    if (view.years) {
      const years = document.createElement('small');
      years.className = 'mini-card-years';
      years.textContent = view.years;
      text.append(years);
    }
    if (detail) {
      const extra = document.createElement('small');
      extra.className = 'mini-card-detail';
      extra.textContent = detail;
      text.append(extra);
    }
    button.append(avatar(view), text);
    if (still) return translate(button);  // the text of the card is its name; nothing to press
    const label = [view.name, view.years, detail].filter(Boolean).join(', ');  // in the current language: the screen draws the card again on a change
    button.setAttribute('aria-label', i18n() ? i18n().t(template, {value: label}) : template.replace('{value}', label));
    button.addEventListener('click', () => onOpen?.(view.personId));
    return translate(button);
  }

  function paintPortrait(personId, url) {
    for (const card of document.querySelectorAll('.mini-card')) {
      if (card.dataset.personId !== personId) continue;
      card.querySelector('.mini-card-avatar')?.replaceWith(avatar({portraitUrl: url}));
    }
  }

  return {
    render, paintPortrait,
    bind(next) { page = next; },
    unbind() { page = null; },
    forPerson(personId) { return render(page ? page.view(personId) : null, {onOpen: id => page?.open(id)}); }
  };
})();
