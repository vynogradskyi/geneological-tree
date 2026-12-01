"""Read views of the family tree (STORY-022): what the family API and the future static snapshot return.

Contract familyTree/view@1, JSON Schema Data/Information/family-tree-view.schema.json. Three views are built
from the Firestore documents of scripts/firestore_model.py (STORY-011); the platform API
(api/src/familyTree/view.ts in the platform repository) reproduces this module and is checked against the same
fixture tests/fixtures/firestore/expected-view.json.

    tree                     GET /v1/family-tree/tree                          links, marriages, portrait flags;
                                                                               no texts about people
    people/{lang}            GET /v1/family-tree/people?lang=…                 card fields of every person, no
                                                                               Details fields and no photo path
    details/{personId}/{lang} GET /v1/family-tree/people/{id}/details?lang=…   Details of one person and their
                                                                               open questions

The server applies translations itself: a value is translated when the language overlay holds it and its
`source` equals the current Polish value (compared as canonical JSON, so the key order of a place does not
matter); otherwise the Polish value is shown. Every person and question of a translated view carries
`translation`:
    pl       Polish values of the fields shown translated (search by Polish names, “original” display)
    stale    fields whose translation exists but was made from an older Polish text (shown in Polish)
    missing  fields other than names that have Polish text and no translation (shown in Polish)
The site's notice “translation outdated or missing” (web/i18n.js hasStale) corresponds to a non-empty `missing`
or a `stale` field that is not a name and still has text.

Unlike web/i18n.js (JSON.stringify, key order matters), `source` is compared as canonical JSON: Firestore returns
map keys in its own order, so a place {city, country, region} must not look outdated after a round trip.

`version` is the sha256 of the contract name, VIEW_IMPLEMENTATION and the sha256 versions of the source documents;
the API sends it as the weak ETag. Raise VIEW_IMPLEMENTATION (here and in the platform view.ts) whenever the way
views are built changes, so clients do not keep a cached response of the old logic. Every source document is
checked against its own sha256 before use. Details are served only for IDs of the tree's personOrder; service
documents details/_tree_{lang} are never served.
"""
import copy
import hashlib
import json

import firestore_model as model
from family_store import FIELDS, LANGUAGES

VIEW_SCHEMA = 'familyTree/view@1'
VIEW_IMPLEMENTATION = 1  # mirrored in platform api/src/familyTree/view.ts
VIEW_SCHEMA_NAME = 'family-tree-view.schema.json'
FIXTURE_SCHEMA = 'familyTree/view-fixture@1'
NAME_FIELDS = ('firstName', 'lastName', 'maidenName', 'patronymic', 'formerLastNames')
VIEW_CARD_FIELDS = tuple(k for k in model.CARD_FIELDS if k != 'photo')  # portraits: public snapshot until STORY-023
API_PREFIX = '/v1/family-tree'


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def view_version(*documents):
    """sha256 of the contract and the versions of the source documents, in the order given."""
    text = ' '.join([f'{VIEW_SCHEMA}#{VIEW_IMPLEMENTATION}', *(document['sha256'] for document in documents)])
    return hashlib.sha256(text.encode()).hexdigest()


def _has_text(value):
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, dict):
        return any(_has_text(v) for v in value.values())
    if isinstance(value, list):
        return any(_has_text(v) for v in value)
    return False


def translate(polish, overlay):
    """Polish fields + {values, source} overlay -> (shown fields, translation)."""
    values, source = overlay.get('values', {}), overlay.get('source', {})
    shown = copy.deepcopy(polish)
    translation = {'pl': {}, 'stale': [], 'missing': []}
    for key in polish:
        if key not in FIELDS:
            continue
        if key in values:
            if key in source and canonical(source[key]) == canonical(polish[key]):
                shown[key] = copy.deepcopy(values[key])
                translation['pl'][key] = copy.deepcopy(polish[key])
            else:
                translation['stale'].append(key)
        elif key not in NAME_FIELDS and _has_text(polish[key]):
            translation['missing'].append(key)
    return shown, translation


def source(documents, path):
    """A source document whose content still matches its sha256 version."""
    document = documents[path]
    if document.get('sha256') != model.document_sha256(document):
        raise ValueError('Dokument źródłowy nie zgadza się ze swoją sumą sha256.')
    return document


TREE_PERSON_FIELDS = (*model.TREE_FIELDS, 'hasPortrait')
MARRIAGE_FIELDS = ('id', 'type', 'personIds', 'status', 'startYear', 'endYear', 'previousRelationshipId')


def tree_view(documents):
    tree = source(documents, model.tree_path())
    return {'schema': VIEW_SCHEMA, 'kind': 'tree', 'treeId': tree['treeId'], 'version': view_version(tree),
            'sourceVersion': tree['sourceVersion'], 'languages': copy.deepcopy(tree['languages']),
            'rootPersonId': tree['rootPersonId'], 'personOrder': copy.deepcopy(tree['personOrder']),
            'people': {pid: {k: copy.deepcopy(p[k]) for k in TREE_PERSON_FIELDS if k in p} for pid, p in tree['people'].items()},
            'relationships': [{k: copy.deepcopy(r[k]) for k in MARRIAGE_FIELDS if k in r} for r in tree['relationships']]}


def people_view(documents, lang):
    if lang not in LANGUAGES:
        raise ValueError(f'Nieznany język: {lang}.')
    polish = source(documents, model.cards_path('pl'))
    sources = [polish] if lang == 'pl' else [polish, source(documents, model.cards_path(lang))]
    people = {}
    for pid, card in polish['people'].items():
        fields = {k: copy.deepcopy(card[k]) for k in VIEW_CARD_FIELDS if k in card}
        if lang != 'pl':
            fields, translation = translate(fields, sources[1]['people'].get(pid, {}))
            fields['translation'] = translation
        people[pid] = fields
    return {'schema': VIEW_SCHEMA, 'kind': 'people', 'treeId': polish['treeId'], 'language': lang,
            'version': view_version(*sources), 'people': people}


def details_view(documents, person_id, lang):
    if lang not in LANGUAGES:
        raise ValueError(f'Nieznany język: {lang}.')
    if person_id not in source(documents, model.tree_path())['personOrder']:
        raise KeyError(person_id)
    polish = source(documents, model.details_path(person_id, 'pl'))
    view = {'schema': VIEW_SCHEMA, 'kind': 'details', 'treeId': polish['treeId'], 'personId': person_id,
            'language': lang}
    if lang == 'pl':
        view.update(version=view_version(polish), fields=copy.deepcopy(polish['fields']),
                    issues=copy.deepcopy(polish['issues']))
        return view
    overlay = source(documents, model.details_path(person_id, lang))
    fields, translation = translate(polish['fields'], overlay)
    issues = []
    for issue in polish['issues']:
        entry = overlay['issues'].get(issue['id'])
        shown = {'pl': {}, 'stale': [], 'missing': []}
        text = issue['text']
        if entry is None:
            shown['missing'].append('text')
        elif entry.get('source') == issue['text']:
            text, shown['pl']['text'] = entry['value'], issue['text']
        else:
            shown['stale'].append('text')
        issues.append({'id': issue['id'], 'text': text, 'translation': shown})
    view.update(version=view_version(polish, overlay), fields=fields, translation=translation, issues=issues)
    return view


def all_views(documents):
    """API path -> view for every view of the tree (the contract fixture)."""
    tree = documents[model.tree_path()]
    views = {f'{API_PREFIX}/tree': tree_view(documents)}
    for lang in LANGUAGES:
        views[f'{API_PREFIX}/people?lang={lang}'] = people_view(documents, lang)
    for pid in tree['personOrder']:
        for lang in LANGUAGES:
            views[f'{API_PREFIX}/people/{pid}/details?lang={lang}'] = details_view(documents, pid, lang)
    return views


def schema_path(root):
    return model.store_schema_path(root).with_name(VIEW_SCHEMA_NAME)


def validate_view(view, schema):
    from editor_validation import validate_schema
    kinds = {'tree': '#/$defs/treeView', 'people': '#/$defs/peopleView', 'details': '#/$defs/detailsView'}
    if view.get('kind') not in kinds:
        raise ValueError('Nieznany rodzaj widoku.')
    validate_schema(view, schema, {'$ref': kinds[view['kind']]}, view['kind'])
    return True
