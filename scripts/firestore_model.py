"""Firestore model of the family tree (STORY-011): three levels, four languages, one document per path.

    apps/familyTree/trees/main                          tree: links, marriages, portrait flags; no texts about people
    apps/familyTree/trees/main/cards/{lang}             cards: pl — card fields of every person;
                                                        ru/en/uk — overlay {values, source} of the translated card fields
    apps/familyTree/trees/main/details/{personId}_{lang} Details of one person: pl — the remaining fields and open
                                                        questions «Do wyjaśnienia»; ru/en/uk — overlay and question
                                                        translations {issueId: {source, value}}
    apps/familyTree/trees/main/details/_tree_{lang}     questions not tied to a person (and their translations)

Every person field of Data/Information/family-tree.schema.json belongs to exactly one level (TREE_FIELDS,
CARD_FIELDS, DETAILS_FIELDS); `id` is the key on every level. `source` of a translation is the Polish text it was
made from, so an outdated translation is recognised the same way as on the site (web/i18n.js). The version of a
document is the sha256 of its canonical JSON (sort_keys, ensure_ascii=False, without the `sha256` field itself);
scripts/family-sync.ts in the platform repository computes the same value.

The model only converts; it never writes to Data/. to_documents() and from_documents() are inverse:
from_documents(to_documents(...)) == family_store.information_documents(...).
"""
import copy
import hashlib
import json

import family_store
from family_store import FIELDS, LANGUAGES, TRANSLATED

TREE_ID = 'main'
ROOT_PATH = f'apps/familyTree/trees/{TREE_ID}'
BUNDLE_SCHEMA = 'familyTree/firestore-bundle@1'
TREE_SCHEMA = 'familyTree/tree@1'
CARDS_SCHEMA = 'familyTree/cards@1'
DETAILS_SCHEMA = 'familyTree/details@1'
STORE_SCHEMA_NAME = 'family-tree-store.schema.json'
TREE_DETAILS = '_tree'  # details/_tree_{lang}: questions without a person
MAX_DOCUMENT_BYTES = 900_000  # Firestore allows 1 MiB per document; keep a margin for field-name overhead

TREE_FIELDS = ('Mommy', 'Daddy', 'siblings')
CARD_FIELDS = ('firstName', 'lastName', 'maidenName', 'formerLastNames', 'title', 'occupation', 'birthYear',
               'deathYear', 'birthDate', 'deathDate', 'isLiving', 'birthPlace', 'birthDateNote', 'deathDateNote',
               'deathCircumstances', 'photo')  # the notes and the circumstances are shown on the card (STORY-021, Q1)
DETAILS_FIELDS = ('patronymic', 'notes', 'deathPlace')
# Key order of a person in Data/Information files (unknown keys would follow; the schema forbids them).
PERSON_ORDER = ('id', 'firstName', 'lastName', 'patronymic', 'maidenName', 'formerLastNames', 'birthYear',
                'deathYear', 'birthDate', 'deathDate', 'isLiving', 'birthPlace', 'deathPlace', 'Mommy', 'Daddy',
                'siblings', 'photo', 'notes', 'title', 'occupation', 'deathCircumstances', 'birthDateNote',
                'deathDateNote')
PLACE_ORDER = ('city', 'country', 'region')  # as Data/Information writes places
MARRIAGE_ORDER = ('id', 'type', 'personIds', 'status', 'startYear', 'endYear', 'previousRelationshipId')
OPEN_ISSUE = 'otwarte'


def _ordered(value, order):
    """Keys in the given order, unknown keys after them in sorted order (Firestore keeps maps without order)."""
    return {**{k: value[k] for k in order if k in value}, **{k: value[k] for k in sorted(value) if k not in order}}


def _canonical_person(person):
    """A person with the key order Data/Information is written in (records from Firestore read back byte for byte
    the same whatever order the base returned the maps in; scripts/import_firestore_bundle.py)."""
    person = _ordered(copy.deepcopy(person), PERSON_ORDER)
    for key in ('birthPlace', 'deathPlace'):
        if isinstance(person.get(key), dict):
            person[key] = _ordered(person[key], PLACE_ORDER)
    return person


def _canonical_entry(entry):
    """A translation overlay entry {source, values} with fields in family_store.FIELDS order, places ordered."""
    result = {}
    for part in ('source', 'values'):
        fields = _ordered(entry.get(part, {}), FIELDS)
        result[part] = {k: _ordered(v, PLACE_ORDER) if k in ('birthPlace', 'deathPlace') and isinstance(v, dict) else v
                        for k, v in fields.items()}
    return result


def tree_path():
    return ROOT_PATH


def cards_path(lang):
    return f'{ROOT_PATH}/cards/{lang}'


def details_path(person_id, lang):
    return f'{ROOT_PATH}/details/{person_id}_{lang}'


def store_schema_path(root):
    return family_store.schema_path(root).with_name(STORE_SCHEMA_NAME)


def canonical_json(document):
    """The text hashed for a document version; scripts/family-sync.ts (platform) reproduces it byte for byte."""
    return json.dumps({k: v for k, v in document.items() if k != 'sha256'}, sort_keys=True, ensure_ascii=False)


def document_sha256(document):
    return hashlib.sha256(canonical_json(document).encode()).hexdigest()


def _check_values(value, path):
    """Only JSON values Firestore keeps unchanged and both languages serialise identically."""
    if value is None or isinstance(value, (str, bool)) or type(value) is int:
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str) or not key:
                raise ValueError(f'{path}: klucz musi być niepustym tekstem.')
            _check_values(item, f'{path}.{key}')
        return
    if isinstance(value, list):
        for i, item in enumerate(value):
            if isinstance(item, list):
                raise ValueError(f'{path}[{i}]: Firestore nie przechowuje list w listach.')
            _check_values(item, f'{path}[{i}]')
        return
    raise ValueError(f'{path}: nieobsługiwany typ wartości ({type(value).__name__}).')


def seal(path, document, limit=MAX_DOCUMENT_BYTES):
    """Add the sha256 version and enforce the document size limit."""
    _check_values(document, path)
    size = len(canonical_json(document).encode())
    if size >= limit:
        raise ValueError(f'{path}: dokument ma {size} B, limit to {limit} B. Podziel dane przed przeniesieniem.')
    document = dict(document)
    document['sha256'] = document_sha256(document)
    return document


def _open_issues(review, people):
    """Open questions by person ID; questions without a known person go to the tree-level Details."""
    by_person = {pid: [] for pid in people}
    unassigned = []
    for issue in (review or {}).get('issues', []):
        if issue.get('status') != OPEN_ISSUE:
            continue
        item = {'id': issue['id'], 'text': issue.get('question') or issue.get('topic')}
        targets = [pid for pid in issue.get('personIds') or [] if pid in by_person]
        for pid in dict.fromkeys(targets):
            by_person[pid].append(item)
        if not targets:
            unassigned.append(item)
    return by_person, unassigned


def _split(entry, fields):
    values = {k: copy.deepcopy(v) for k, v in entry.get('values', {}).items() if k in fields}
    return {'values': values, 'source': {k: copy.deepcopy(entry.get('source', {}).get(k)) for k in values}}


def tree_document(data):
    return {
        'schema': TREE_SCHEMA, 'treeId': TREE_ID, 'sourceVersion': data['version'], 'languages': list(LANGUAGES),
        'rootPersonId': data['rootPersonId'], 'personOrder': [p['id'] for p in data['people']],
        'people': {p['id']: {**{k: copy.deepcopy(p[k]) for k in TREE_FIELDS}, 'hasPortrait': bool(p.get('photo'))}
                   for p in data['people']},
        'relationships': copy.deepcopy(data['relationships'])}


def cards_polish_document(data):
    return {'schema': CARDS_SCHEMA, 'treeId': TREE_ID, 'language': 'pl',
            'people': {p['id']: {k: copy.deepcopy(p[k]) for k in CARD_FIELDS if k in p} for p in data['people']}}


def details_polish_document(person, issues):
    return {'schema': DETAILS_SCHEMA, 'treeId': TREE_ID, 'personId': person['id'], 'language': 'pl',
            'fields': {k: copy.deepcopy(person[k]) for k in DETAILS_FIELDS if k in person}, 'issues': issues}


def card_translation(entry):
    """Card part {values, source} of a person's language overlay entry, or None when nothing is translated."""
    part = _split(entry or {}, CARD_FIELDS)
    return part if part['values'] else None


def details_translation_document(person_id, lang, entry, issues):
    return {'schema': DETAILS_SCHEMA, 'treeId': TREE_ID, 'personId': person_id, 'language': lang, 'base': 'pl',
            **_split(entry or {}, DETAILS_FIELDS), 'issues': issues}


def to_documents(data, translations, review=None, limit=MAX_DOCUMENT_BYTES):
    """Polish records + language overlays (family_store) + review -> {Firestore path: document}."""
    unknown = {k for p in data['people'] for k in p} - {'id', *TREE_FIELDS, *CARD_FIELDS, *DETAILS_FIELDS}
    if unknown:
        raise ValueError(f'Pola bez poziomu w modelu Firestore: {", ".join(sorted(unknown))}.')
    people = [p['id'] for p in data['people']]
    issues, unassigned = _open_issues(review, people)
    documents = {}
    documents[tree_path()] = tree_document(data)
    documents[cards_path('pl')] = cards_polish_document(data)
    for p in data['people']:
        documents[details_path(p['id'], 'pl')] = details_polish_document(p, issues[p['id']])
    documents[details_path(TREE_DETAILS, 'pl')] = {
        'schema': DETAILS_SCHEMA, 'treeId': TREE_ID, 'personId': None, 'language': 'pl', 'fields': {},
        'issues': unassigned}
    for lang in TRANSLATED:
        overlay = translations.get(lang) or {}
        entries = overlay.get('people', {})
        if set(entries) - set(people):
            raise ValueError(f'{lang}: tłumaczenie dotyczy nieznanej osoby.')
        cards = {}
        for pid in people:
            part = card_translation(entries.get(pid))
            if part:
                cards[pid] = part
        documents[cards_path(lang)] = {'schema': CARDS_SCHEMA, 'treeId': TREE_ID, 'language': lang, 'base': 'pl',
                                       'people': cards}
        translated = overlay.get('issues', {})
        placed = set()
        for pid in people:
            own = {item['id']: copy.deepcopy(translated[item['id']]) for item in issues[pid] if item['id'] in translated}
            placed |= own.keys()
            documents[details_path(pid, lang)] = details_translation_document(pid, lang, entries.get(pid), own)
        documents[details_path(TREE_DETAILS, lang)] = {
            'schema': DETAILS_SCHEMA, 'treeId': TREE_ID, 'personId': None, 'language': lang, 'base': 'pl',
            'values': {}, 'source': {},
            'issues': {qid: copy.deepcopy(entry) for qid, entry in translated.items() if qid not in placed}}
    return {path: seal(path, document, limit) for path, document in documents.items()}


def _get(documents, path):
    if path not in documents:
        raise ValueError(f'Brak dokumentu {path}.')
    document = documents[path]
    if document.get('sha256') != document_sha256(document):
        raise ValueError(f'{path}: suma sha256 nie zgadza się z treścią.')
    return document


def polish_data(documents):
    """The Polish records (family-tree.pl.json) from the tree, cards/pl and every details/{id}_pl document."""
    tree = _get(documents, tree_path())
    cards = _get(documents, cards_path('pl'))
    people = []
    for pid in tree['personOrder']:
        details = _get(documents, details_path(pid, 'pl'))
        merged = {'id': pid, **tree['people'][pid], **cards['people'][pid], **details['fields']}
        merged.pop('hasPortrait')
        people.append(_canonical_person(merged))
    return {'$schema': f'./{family_store.SCHEMA_NAME}', 'version': tree['sourceVersion'], 'language': 'pl',
            'rootPersonId': tree['rootPersonId'], 'people': people,
            'relationships': [_ordered(copy.deepcopy(r), MARRIAGE_ORDER) for r in tree['relationships']]}


def translation_entry(documents, person_id, lang):
    """One person's overlay entry {source, values} on a language, merged from cards/{lang} and Details; None if empty."""
    entry = {'source': {}, 'values': {}}
    card = _get(documents, cards_path(lang))['people'].get(person_id, {'values': {}, 'source': {}})
    for part in (card, _get(documents, details_path(person_id, lang))):
        entry['values'].update(copy.deepcopy(part['values']))
        entry['source'].update(copy.deepcopy(part['source']))
    return _canonical_entry(entry) if entry['values'] else None


def _part_sha(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def document_parts(documents):
    """{part: sha256} of the tree, finer than documents (STORY-024, checkout of a local change).

    The tree and cards/{lang} hold every person, so a whole-document version would mix the edits of different
    people. Parts follow the per-person lock of write_model (basePerson / baseMarriages / baseTranslation):
        <tree>#person/{id}, <tree>#marriage/{id}, <tree>#rest              links of one person, one marriage, the rest
        <cards/{lang}>#person/{id}, <cards/{lang}>#rest                     one person's card (pl) or card overlay
        <details/{id}_{lang}>#issues, <details/{id}_{lang}>#rest            open questions (review journal, Q8), the rest
    A part that is absent (e.g. no card overlay) has no key."""
    parts = {}
    for path, document in documents.items():
        body = {k: v for k, v in document.items() if k != 'sha256'}
        if path == tree_path():
            for pid, person in body.get('people', {}).items():
                parts[f'{path}#person/{pid}'] = _part_sha(person)
            for relation in body.get('relationships', []):
                parts[f"{path}#marriage/{relation.get('id')}"] = _part_sha(relation)
            parts[f'{path}#rest'] = _part_sha({k: v for k, v in body.items() if k not in ('people', 'relationships')})
        elif path.startswith(ROOT_PATH + '/cards/'):
            for pid, person in body.get('people', {}).items():
                parts[f'{path}#person/{pid}'] = _part_sha(person)
            parts[f'{path}#rest'] = _part_sha({k: v for k, v in body.items() if k != 'people'})
        else:
            parts[f'{path}#issues'] = _part_sha(body.get('issues'))
            parts[f'{path}#rest'] = _part_sha({k: v for k, v in body.items() if k != 'issues'})
    return parts


def documents_version(documents):
    """One version of the whole tree: sha256 of {path: sha256}. Changes whenever any document changes."""
    return hashlib.sha256(json.dumps({path: doc['sha256'] for path, doc in documents.items()},
                                     sort_keys=True).encode()).hexdigest()


def records(documents):
    """{Firestore path: document} -> (Polish records, language overlays) as family_store keeps them in memory."""
    extra = [p for p in documents if p != ROOT_PATH and not p.startswith(ROOT_PATH + '/')]
    if extra:
        raise ValueError(f'Dokumenty spoza {ROOT_PATH}: {", ".join(sorted(extra))}.')
    tree = _get(documents, tree_path())
    data = polish_data(documents)
    translations = {}
    for lang in TRANSLATED:
        overlay = {'language': lang, 'people': {}, 'issues': {}}
        for pid in [*tree['personOrder'], TREE_DETAILS]:
            overlay['issues'].update(copy.deepcopy(_get(documents, details_path(pid, lang))['issues']))
            if pid != TREE_DETAILS:
                entry = translation_entry(documents, pid, lang)
                if entry:
                    overlay['people'][pid] = entry
        overlay['issues'] = {qid: _ordered(item, ('source', 'value')) if isinstance(item, dict) else item
                             for qid, item in sorted(overlay['issues'].items())}
        translations[lang] = overlay
    return data, translations


def from_documents(documents):
    """{Firestore path: document} -> {lang: Data/Information document} (the four family-tree.{lang}.json)."""
    return family_store.information_documents(*records(documents))


def _filled(value):
    if isinstance(value, dict):
        return any(_filled(v) for v in value.values())
    if isinstance(value, list):
        return bool(value)
    return value is not None


def summary(data, translations, review, documents):
    """Numbers for the export/sync report (no names or texts)."""
    people = data['people']
    current = {p['id']: p for p in people}
    stats = {
        'people': len(people), 'marriages': len(data['relationships']),
        'parentLinks': sum(1 for p in people for k in ('Mommy', 'Daddy') if p[k]),
        'siblingPairs': len({frozenset((p['id'], s)) for p in people for s in p['siblings']}),
        'portraits': sum(1 for p in people if p.get('photo')),
        'openIssues': len([i for i in (review or {}).get('issues', []) if i.get('status') == OPEN_ISSUE]),
        'fieldsByLanguage': {'pl': sum(1 for p in people for k, v in p.items() if k != 'id' and _filled(v))},
        'translations': {}, 'staleTranslations': {}, 'issueTranslations': {},
        'documents': {'tree': 0, 'cards': {}, 'details': {}},
    }
    for lang in TRANSLATED:
        overlay = translations.get(lang) or {}
        entries = overlay.get('people', {})
        values = [(pid, k) for pid, e in entries.items() for k in e.get('values', {}) if k in FIELDS]
        stats['fieldsByLanguage'][lang] = len(values)
        stats['translations'][lang] = len(values)
        stats['staleTranslations'][lang] = sum(1 for pid, k in values if entries[pid]['source'].get(k) != current[pid].get(k))
        stats['issueTranslations'][lang] = len(overlay.get('issues', {}))
    for path in documents:
        if path == ROOT_PATH:
            stats['documents']['tree'] += 1
        else:
            level, name = path[len(ROOT_PATH) + 1:].split('/', 1)
            lang = name.rsplit('_', 1)[-1]
            stats['documents'][level][lang] = stats['documents'][level].get(lang, 0) + 1
    stats['documents']['total'] = len(documents)
    return stats


def validate_documents(documents, schema):
    """Check every document against Data/Information/family-tree-store.schema.json and the model invariants."""
    from editor_validation import validate_schema
    kinds = {'tree': '#/$defs/tree', 'cards-pl': '#/$defs/cardsPolish', 'cards': '#/$defs/cardsTranslation',
             'details-pl': '#/$defs/detailsPolish', 'details': '#/$defs/detailsTranslation'}
    for path, document in documents.items():
        if path == ROOT_PATH:
            kind = 'tree'
        elif path.startswith(ROOT_PATH + '/cards/'):
            kind = 'cards-pl' if path.endswith('/pl') else 'cards'
        elif path.startswith(ROOT_PATH + '/details/'):
            kind = 'details-pl' if path.endswith('_pl') else 'details'
        else:
            raise ValueError(f'{path}: ścieżka spoza modelu.')
        validate_schema(document, schema, {'$ref': kinds[kind]}, path)
        if document['sha256'] != document_sha256(document):
            raise ValueError(f'{path}: suma sha256 nie zgadza się z treścią.')
    from_documents(documents)  # every level of every person and language is present and consistent
    return True
