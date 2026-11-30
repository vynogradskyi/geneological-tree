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
               'deathYear', 'birthDate', 'deathDate', 'isLiving', 'birthPlace', 'photo')
DETAILS_FIELDS = ('patronymic', 'notes', 'deathCircumstances', 'birthDateNote', 'deathDateNote', 'deathPlace')
# Key order of a person in Data/Information files (unknown keys would follow; the schema forbids them).
PERSON_ORDER = ('id', 'firstName', 'lastName', 'patronymic', 'maidenName', 'formerLastNames', 'birthYear',
                'deathYear', 'birthDate', 'deathDate', 'isLiving', 'birthPlace', 'deathPlace', 'Mommy', 'Daddy',
                'siblings', 'photo', 'notes', 'title', 'occupation', 'deathCircumstances', 'birthDateNote',
                'deathDateNote')
OPEN_ISSUE = 'otwarte'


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


def to_documents(data, translations, review=None, limit=MAX_DOCUMENT_BYTES):
    """Polish records + language overlays (family_store) + review -> {Firestore path: document}."""
    unknown = {k for p in data['people'] for k in p} - {'id', *TREE_FIELDS, *CARD_FIELDS, *DETAILS_FIELDS}
    if unknown:
        raise ValueError(f'Pola bez poziomu w modelu Firestore: {", ".join(sorted(unknown))}.')
    people = [p['id'] for p in data['people']]
    issues, unassigned = _open_issues(review, people)
    documents = {}
    documents[tree_path()] = {
        'schema': TREE_SCHEMA, 'treeId': TREE_ID, 'sourceVersion': data['version'], 'languages': list(LANGUAGES),
        'rootPersonId': data['rootPersonId'], 'personOrder': people,
        'people': {p['id']: {**{k: copy.deepcopy(p[k]) for k in TREE_FIELDS}, 'hasPortrait': bool(p.get('photo'))}
                   for p in data['people']},
        'relationships': copy.deepcopy(data['relationships'])}
    documents[cards_path('pl')] = {
        'schema': CARDS_SCHEMA, 'treeId': TREE_ID, 'language': 'pl',
        'people': {p['id']: {k: copy.deepcopy(p[k]) for k in CARD_FIELDS if k in p} for p in data['people']}}
    for p in data['people']:
        documents[details_path(p['id'], 'pl')] = {
            'schema': DETAILS_SCHEMA, 'treeId': TREE_ID, 'personId': p['id'], 'language': 'pl',
            'fields': {k: copy.deepcopy(p[k]) for k in DETAILS_FIELDS if k in p}, 'issues': issues[p['id']]}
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
            part = _split(entries.get(pid, {}), CARD_FIELDS)
            if part['values']:
                cards[pid] = part
        documents[cards_path(lang)] = {'schema': CARDS_SCHEMA, 'treeId': TREE_ID, 'language': lang, 'base': 'pl',
                                       'people': cards}
        translated = overlay.get('issues', {})
        placed = set()
        for pid in people:
            own = {item['id']: copy.deepcopy(translated[item['id']]) for item in issues[pid] if item['id'] in translated}
            placed |= own.keys()
            documents[details_path(pid, lang)] = {
                'schema': DETAILS_SCHEMA, 'treeId': TREE_ID, 'personId': pid, 'language': lang, 'base': 'pl',
                **_split(entries.get(pid, {}), DETAILS_FIELDS), 'issues': own}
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


def from_documents(documents):
    """{Firestore path: document} -> {lang: Data/Information document} (the four family-tree.{lang}.json)."""
    extra = [p for p in documents if p != ROOT_PATH and not p.startswith(ROOT_PATH + '/')]
    if extra:
        raise ValueError(f'Dokumenty spoza {ROOT_PATH}: {", ".join(sorted(extra))}.')
    tree = _get(documents, tree_path())
    cards = _get(documents, cards_path('pl'))
    people = []
    for pid in tree['personOrder']:
        details = _get(documents, details_path(pid, 'pl'))
        merged = {'id': pid, **tree['people'][pid], **cards['people'][pid], **details['fields']}
        merged.pop('hasPortrait')
        ordered = {k: merged[k] for k in PERSON_ORDER if k in merged}
        ordered.update({k: v for k, v in merged.items() if k not in ordered})
        people.append(copy.deepcopy(ordered))
    data = {'$schema': f'./{family_store.SCHEMA_NAME}', 'version': tree['sourceVersion'], 'language': 'pl',
            'rootPersonId': tree['rootPersonId'], 'people': people,
            'relationships': copy.deepcopy(tree['relationships'])}
    translations = {}
    for lang in TRANSLATED:
        overlay = {'language': lang, 'people': {}, 'issues': {}}
        card_overlay = _get(documents, cards_path(lang))['people']
        for pid in [*tree['personOrder'], TREE_DETAILS]:
            details = _get(documents, details_path(pid, lang))
            overlay['issues'].update(copy.deepcopy(details['issues']))
            if pid == TREE_DETAILS:
                continue
            entry = {'source': {}, 'values': {}}
            for part in (card_overlay.get(pid, {'values': {}, 'source': {}}), details):
                entry['values'].update(copy.deepcopy(part['values']))
                entry['source'].update(copy.deepcopy(part['source']))
            if entry['values']:
                overlay['people'][pid] = entry
        translations[lang] = overlay
    return family_store.information_documents(data, translations)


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
