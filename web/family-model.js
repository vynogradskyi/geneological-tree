/* The model G of the viewer from the views of the data source (STORY-021): the tree first, the cards of a language
   when they arrive, Details of one person on demand. The result has the shape the viewer has always used
   (window.GENEALOGY: data.people, data.relationships, data.rootPersonId, presentation, credits, …), so the layout,
   colours, lineage and cards do not know where the data come from.

   Texts of the language are already in the views (the server applies translations), so a person of this model is
   already translated: `viewData` tells web/i18n.js not to translate it again, `translation` of a card tells what is
   shown in Polish because the translation is missing or outdated. */
window.GenealogyFamilyModel = (() => {
  const CARD_FIELDS = ['firstName', 'lastName', 'maidenName', 'formerLastNames', 'title', 'occupation', 'birthYear',
    'deathYear', 'birthDate', 'deathDate', 'isLiving', 'birthPlace', 'birthDateNote', 'deathDateNote', 'deathCircumstances'];
  const blank = () => ({firstName: null, lastName: null, maidenName: null, formerLastNames: [], title: null, occupation: null,
    birthYear: null, deathYear: null, birthDate: null, deathDate: null, isLiving: null,
    birthPlace: {city: null, country: null, region: null}, birthDateNote: null, deathDateNote: null, deathCircumstances: null});

  /* People who are not connected to the root person by parents, siblings or marriages (as scripts/build_html.py). */
  function disconnectedPeople(data) {
    const adjacency = new Map(data.people.map(p => [p.id, new Set()]));
    const link = (a, b) => { if (adjacency.has(a) && adjacency.has(b)) { adjacency.get(a).add(b); adjacency.get(b).add(a); } };
    for (const p of data.people) for (const ref of [p.Mommy, p.Daddy, ...p.siblings]) if (ref) link(p.id, ref);
    for (const relation of data.relationships) link(relation.personIds[0], relation.personIds[1]);
    const connected = new Set(), pending = [data.rootPersonId];
    while (pending.length) {
      const id = pending.pop();
      if (connected.has(id)) continue;
      connected.add(id);
      pending.push(...[...adjacency.get(id)].filter(other => !connected.has(other)));
    }
    return [...adjacency.keys()].filter(id => !connected.has(id)).sort();
  }

  /* meta + tree view -> model without the texts of people. */
  function fromTree(meta, tree) {
    const portraits = meta.portraits || {};
    const people = tree.personOrder.map(id => {
      const person = tree.people[id];
      return {id, ...blank(), Mommy: person.Mommy ?? null, Daddy: person.Daddy ?? null, siblings: [...(person.siblings || [])],
        hasPortrait: !!person.hasPortrait, photo: portraits[id]?.original || null};
    });
    const data = {rootPersonId: tree.rootPersonId, people, relationships: structuredClone(tree.relationships)};
    return {viewData: true, cardsLanguage: null, treeVersion: tree.version, data, presentation: meta.presentation || {},
      credits: meta.credits || [], updatedOn: meta.updatedOn, isExample: !!meta.isExample, issues: [], thumbnails: {},
      translations: {}, portraits, disconnectedPeople: disconnectedPeople(data)};
  }

  /* The cards of a language into the people of the model, in place: the people keep their identity. */
  function applyPeople(model, view) {
    const byId = new Map(model.data.people.map(p => [p.id, p]));
    for (const [id, card] of Object.entries(view.people)) {
      const person = byId.get(id);
      if (!person) continue;
      Object.assign(person, blank(), card);
      if (!card.translation) delete person.translation;
    }
    model.cardsLanguage = view.language;
    return model;
  }

  /* A person with the Details fields and open questions of the language, for the Details panel. */
  function withDetails(person, details) {
    return {...person, ...details.fields, detailsTranslation: details.translation};
  }

  return {CARD_FIELDS, fromTree, applyPeople, withDetails, disconnectedPeople};
})();
