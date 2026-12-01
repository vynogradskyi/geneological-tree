"""STORY-024: reference write model and the shared write contract (synthetic data only).

tests/fixtures/firestore/write-cases.json (familyTree/write-cases@1) is run by this file and, in the platform
repository, by the TypeScript port of the write API. Regenerate after an intended change of the model or checks:
    UPDATE_GOLDEN=1 python3 tests/test_write_model.py
and copy the file to platform tests/fixtures/family-tree/write-cases.json.
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import family_store
from family_store import FIELDS
import firestore_model as model
import person_change
import view_model
import write_model
from editor_validation import ValidationError

FIXTURE = ROOT / 'tests/fixtures/e2e'
BUNDLE = ROOT / 'tests/fixtures/firestore/expected-bundle.json'
CASES = ROOT / 'tests/fixtures/firestore/write-cases.json'
SCHEMA = family_store.schema_path(ROOT)
CASES_SCHEMA = 'familyTree/write-cases@1'
REQUIRED_CODES = {'version_conflict', 'unknown_person', 'unknown_reference', 'cycle', 'date_invalid', 'year_mismatch',
                  'parent_invalid', 'sibling_invalid', 'living_with_death', 'death_before_birth', 'cyrillic_in_polish',
                  'marriage_invalid', 'marriage_id_taken', 'translation_invalid', 'photo_unsupported', 'schema',
                  'request_invalid'}


def documents():
    return json.loads(BUNDLE.read_text())['documents']


def person(docs, pid):
    return copy.deepcopy(next(p for p in model.polish_data(docs)['people'] if p['id'] == pid))


def base(docs, pid):
    data = model.polish_data(docs)
    original = next(p for p in data['people'] if p['id'] == pid)
    marriages = [r for r in data['relationships'] if pid in r['personIds']]
    return {'person': copy.deepcopy(original), 'basePerson': copy.deepcopy(original),
            'baseMarriages': copy.deepcopy(marriages), 'marriages': copy.deepcopy(marriages),
            'photo': None, 'removePhoto': False, 'translation': None, 'baseTranslation': None}


def edit(pid, **fields):
    def build(docs):
        request = base(docs, pid)
        request['person'].update(copy.deepcopy(fields))
        return request
    return build


def translate(pid, lang, values, **fields):
    def build(docs):
        request = base(docs, pid)
        original = request['basePerson']
        request['person'].update(copy.deepcopy(fields))
        request['translation'] = {'language': lang, 'source': {k: original.get(k) for k in FIELDS},
                                  'values': copy.deepcopy(values)}
        request['baseTranslation'] = model.translation_entry(docs, pid, lang) if lang in family_store.TRANSLATED else None
        return request
    return build


def change(builder, apply):
    def build(docs):
        request = builder(docs)
        apply(request)
        return request
    return build


def marriage(rid, a, b, **fields):
    return {'id': rid, 'type': 'małżeństwo', 'personIds': [a, b], 'status': None, 'startYear': None, 'endYear': None,
            'previousRelationshipId': None, **fields}


# (name, test case, request builder). Names are stable: the TypeScript port reports failures by name.
CASE_LIST = [
    ('pl-notes', 'TC-STORY-024-01', edit('person_0002', notes='Nowa syntetyczna notatka.')),
    ('pl-birth-date', 'TC-STORY-024-01', edit('person_0002', birthDate='1980-06-01', birthYear=1980)),
    ('pl-first-name-makes-translations-stale', 'TC-STORY-024-06', edit('person_0001', firstName='Zofia Maria')),
    ('pl-no-change', 'TC-STORY-024-01', edit('person_0002')),
    ('pl-death-with-status', 'TC-STORY-024-01', edit('person_0007', isLiving=False, deathDate='2020-01-05', deathYear=2020)),
    ('pl-change-mother', 'TC-STORY-024-01', edit('person_0011', Mommy='person_0005')),
    ('pl-add-sibling-both-sides', 'TC-STORY-024-01', edit('person_0011', siblings=['person_0008'])),
    ('pl-remove-sibling-both-sides', 'TC-STORY-024-01', edit('person_0003', siblings=[])),
    ('pl-add-marriage', 'TC-STORY-024-01',
        change(lambda d: base(d, 'person_0011'), lambda r: r['marriages'].append(marriage('relation_0006', 'person_0011', 'person_0007', startYear=1999)))),
    ('pl-edit-marriage', 'TC-STORY-024-01',
        change(lambda d: base(d, 'person_0011'), lambda r: r['marriages'][0].update(status='zakończone', startYear=1990, endYear=2000))),
    ('pl-remove-marriage', 'TC-STORY-024-01', change(lambda d: base(d, 'person_0012'), lambda r: r['marriages'].clear())),
    ('ru-notes-only-translation', 'TC-STORY-024-06', translate('person_0002', 'ru', {'notes': 'Синтетическая заметка.'})),
    ('ru-first-name-card-translation', 'TC-STORY-024-06', translate('person_0002', 'ru', {'firstName': 'Ян'})),
    ('ru-translation-with-shared-date', 'TC-STORY-024-06',
        translate('person_0002', 'ru', {'notes': 'Синтетическая заметка.'}, birthDate='1980-06-01', birthYear=1980)),
    ('ru-keeps-other-and-stale-fields', 'TC-STORY-024-06', translate('person_0003', 'ru', {'title': 'Синтетический титул'})),
    ('en-clear-translation-value', 'TC-STORY-024-06', translate('person_0002', 'en', {'occupation': None})),
    ('en-former-last-names', 'TC-STORY-024-06', translate('person_0003', 'en', {'formerLastNames': ['Synthetic']})),
    ('uk-birth-place', 'TC-STORY-024-06',
        translate('person_0001', 'uk', {'birthPlace': {'city': 'Гданськ', 'region': None, 'country': 'Польща'}})),
    ('conflict-person-changed', 'TC-STORY-024-02',
        change(edit('person_0002', notes='Druga karta.'), lambda r: r['basePerson'].update(notes='Stara wersja.'))),
    ('conflict-marriages-changed', 'TC-STORY-024-02',
        change(edit('person_0011', notes='Druga karta.'), lambda r: r['baseMarriages'].clear())),
    ('conflict-translation-changed', 'TC-STORY-024-02',
        change(translate('person_0002', 'ru', {'notes': 'Вторая вкладка.'}),
               lambda r: r.update(baseTranslation={'source': {'notes': None}, 'values': {'notes': 'Старое.'}}))),
    ('refuse-cycle', 'TC-STORY-024-03', edit('person_0002', Mommy='person_0001')),
    ('refuse-calendar-date', 'TC-STORY-024-03', edit('person_0002', birthDate='1980-02-30', birthYear=1980)),
    ('refuse-unknown-mother', 'TC-STORY-024-03', edit('person_0011', Mommy='person_9999')),
    ('refuse-unknown-sibling', 'TC-STORY-024-03', edit('person_0011', siblings=['person_9999'])),
    ('refuse-unknown-spouse', 'TC-STORY-024-03',
        change(lambda d: base(d, 'person_0011'), lambda r: r['marriages'].append(marriage('relation_0006', 'person_0011', 'person_9999')))),
    ('refuse-year-mismatch', 'TC-STORY-024-03', edit('person_0002', birthDate='1981-01-01', birthYear=1980)),
    ('refuse-same-mother-and-father', 'TC-STORY-024-03', edit('person_0011', Mommy='person_0008', Daddy='person_0008')),
    ('refuse-own-parent', 'TC-STORY-024-03', edit('person_0011', Daddy='person_0011')),
    ('refuse-own-sibling', 'TC-STORY-024-03', edit('person_0011', siblings=['person_0011'])),
    ('refuse-living-with-death', 'TC-STORY-024-03', edit('person_0007', deathDate='2000', deathYear=2000)),
    ('refuse-death-before-birth', 'TC-STORY-024-03', edit('person_0008', deathDate='1950', deathYear=1950)),
    ('refuse-cyrillic-in-polish', 'TC-STORY-024-03', edit('person_0002', notes='Синтетика')),
    ('refuse-unknown-field', 'TC-STORY-024-03', edit('person_0002', nickname='Syntetyk')),
    ('refuse-wrong-type', 'TC-STORY-024-03', edit('person_0002', title=7)),
    ('refuse-unknown-person', 'TC-STORY-024-03', edit('person_0002', id='person_0999')),
    ('refuse-marriage-without-person', 'TC-STORY-024-03',
        change(lambda d: base(d, 'person_0011'), lambda r: r['marriages'].append(marriage('relation_0006', 'person_0007', 'person_0008')))),
    ('refuse-marriage-id-taken', 'TC-STORY-024-03',
        change(lambda d: base(d, 'person_0011'), lambda r: r['marriages'].append(marriage('relation_0004', 'person_0011', 'person_0007')))),
    ('refuse-marriage-end-before-start', 'TC-STORY-024-03',
        change(lambda d: base(d, 'person_0011'), lambda r: r['marriages'][0].update(startYear=2000, endYear=1990))),
    ('refuse-unknown-previous-marriage', 'TC-STORY-024-03',
        change(lambda d: base(d, 'person_0011'), lambda r: r['marriages'][0].update(previousRelationshipId='relation_0999'))),
    ('refuse-translation-old-source', 'TC-STORY-024-06',
        change(translate('person_0002', 'ru', {'notes': 'Заметка.'}), lambda r: r['translation']['source'].update(notes='Inny tekst'))),
    ('refuse-translation-changes-polish', 'TC-STORY-024-06',
        translate('person_0002', 'ru', {'notes': 'Заметка.'}, notes='Polski tekst zmieniony w trybie RU.')),
    ('refuse-translation-unknown-language', 'TC-STORY-024-06', translate('person_0002', 'de', {'notes': 'Notiz.'})),
    ('refuse-translation-of-fact', 'TC-STORY-024-06', translate('person_0002', 'ru', {'birthDate': '1980'})),
    ('refuse-photo-upload', 'Q1', change(edit('person_0002'), lambda r: r.update(photo={'dataUrl': 'data:image/png;base64,AAAA'}))),
    ('refuse-photo-removal', 'Q1', change(edit('person_0001'), lambda r: r.update(removePhoto=True))),
    ('refuse-photo-path', 'Q1', edit('person_0002', photo='photos/person_0001.png')),
    ('refuse-request-without-person', 'TC-STORY-024-03', lambda d: {'basePerson': None}),
    ('refuse-request-without-base-person', 'TC-STORY-024-02',
        change(edit('person_0002', notes='Bez bazy.'), lambda r: r.pop('basePerson'))),
    ('refuse-request-without-base-marriages', 'TC-STORY-024-02',
        change(edit('person_0002', notes='Bez bazy.'), lambda r: r.pop('baseMarriages'))),
    ('refuse-request-without-marriages', 'TC-STORY-024-03',
        change(edit('person_0002', notes='Bez małżeństw.'), lambda r: r.pop('marriages'))),
    ('refuse-translation-without-base-translation', 'TC-STORY-024-02',
        change(translate('person_0002', 'ru', {'notes': 'Заметка.'}), lambda r: r.pop('baseTranslation'))),
    ('pl-base-keys-in-other-order', 'TC-STORY-024-02',
        change(edit('person_0002', notes='Inna kolejność kluczy.'),
               lambda r: r.update(basePerson=dict(reversed(list(r['basePerson'].items()))),
                                  baseMarriages=[dict(reversed(list(m.items()))) for m in r['baseMarriages']]))),
    ('refuse-unknown-language-before-conflict', 'TC-STORY-024-06',
        change(translate('person_0002', 'de', {'notes': 'Notiz.'}),
               lambda r: r.update(baseTranslation={'source': {'notes': None}, 'values': {'notes': 'Alt.'}}))),
    # The editor form sends every optional field; keys absent in the base that arrive as null are no change for the
    # audit (changedFields lists only notes), although the stored document gains the null keys.
    ('pl-absent-fields-sent-as-null', 'TC-STORY-024-01',
        edit('person_0001', notes='Syntetyczna notatka.', occupation=None, deathDateNote=None)),
]


def schema():
    return family_store.read_json(SCHEMA)


def outcome(docs, request):
    try:
        result = write_model.apply(docs, request, schema())
    except ValidationError as error:
        return {'ok': False, 'error': error.code}
    return {'ok': True, 'changed': {path: doc['sha256'] for path, doc in sorted(result['documents'].items())},
            'changedFields': result['changedFields'], 'translatedFields': result['translatedFields']}


def build_cases():
    docs = documents()
    return {
        'schema': CASES_SCHEMA,
        'description': 'Shared write contract (STORY-024): request -> sha256 of every changed document (plus sorted '
                       'changedFields and translatedFields), or the error code. Base: the documents of expected-bundle.json; '
                       'person schema: Data/Information/family-tree.schema.json (both copied to platform next to this file). '
                       'basePerson/baseMarriages/baseTranslation are compared with the stored values canonically: objects '
                       'regardless of key order, arrays in order. The first failing check names the code (order: '
                       'scripts/person_change.py, editor_validation.py). Record metadata (updatedAt/updatedBy) is not part '
                       'of the sealed documents; it belongs to the audit record. Reference: scripts/write_model.py.',
        'bundleVersion': model.documents_version(docs),
        'personSchemaSha256': hashlib.sha256(SCHEMA.read_bytes()).hexdigest(),
        'cases': [{'name': name, 'testCase': tc, 'request': build(docs), 'expect': outcome(docs, build(docs))}
                  for name, tc, build in CASE_LIST]}


class WriteModelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = documents()
        cls.schema = schema()

    def apply(self, request, docs=None):
        return write_model.apply(self.docs if docs is None else docs, request, self.schema)

    def code(self, request, docs=None):
        with self.assertRaises(ValidationError) as caught:
            self.apply(request, docs)
        return caught.exception.code

    def test_fixture_matches_reference(self):  # the contract the TypeScript port runs
        expected = build_cases()
        if os.environ.get('UPDATE_GOLDEN'):
            CASES.write_text(json.dumps(expected, ensure_ascii=False, indent=2) + '\n')
        self.assertEqual(json.loads(CASES.read_text()), expected,
                         'Модель записи изменилась: проверьте разницу, перегенерируйте '
                         '`UPDATE_GOLDEN=1 python3 tests/test_write_model.py` и скопируйте в platform.')
        names = [case['name'] for case in expected['cases']]
        self.assertEqual(len(names), len(set(names)))
        codes = {case['expect']['error'] for case in expected['cases'] if not case['expect']['ok']}
        self.assertLessEqual(REQUIRED_CODES, codes)
        self.assertGreaterEqual(sum(case['expect']['ok'] for case in expected['cases']), 15)

    def test_same_result_as_the_local_editor(self):  # Firestore documents == to_documents(local edit of Data/)
        data = family_store.load_data(FIXTURE)
        translations = family_store.load_translations(FIXTURE, data)
        review = family_store.load_review(FIXTURE)
        self.assertEqual(model.to_documents(data, translations, review), self.docs)
        for case in json.loads(CASES.read_text())['cases']:
            if not case['expect']['ok']:
                continue
            with self.subTest(case['name']):
                new_data, new_translations, _, _ = person_change.apply_change(data, translations, case['request'], self.schema)
                expected = model.to_documents(new_data, new_translations, review)
                result = self.apply(case['request'])['documents']
                self.assertEqual({**self.docs, **result}, expected)
                self.assertEqual(set(result), {p for p in expected if expected[p] != self.docs[p]})

    def test_refusals_change_nothing(self):  # TC-STORY-024-03
        before = copy.deepcopy(self.docs)
        cases = {case['name']: case for case in json.loads(CASES.read_text())['cases']}
        for name, code in {'refuse-cycle': 'cycle', 'refuse-calendar-date': 'date_invalid',
                           'refuse-unknown-mother': 'unknown_reference', 'refuse-unknown-sibling': 'unknown_reference',
                           'refuse-unknown-spouse': 'unknown_reference'}.items():
            with self.subTest(name):
                with self.assertRaises(ValidationError) as caught:
                    self.apply(cases[name]['request'])
                self.assertEqual(caught.exception.code, code)
                self.assertTrue(str(caught.exception))  # the Polish message the editor shows
        self.assertEqual(self.docs, before)

    def test_translation_changes_only_the_translation_and_stays_recognisable(self):  # TC-STORY-024-06
        request = translate('person_0002', 'ru', {'notes': 'Синтетическая заметка.'})(self.docs)
        changed = self.apply(request)['documents']
        self.assertEqual(set(changed), {model.details_path('person_0002', 'ru')})
        docs = {**self.docs, **changed}
        details = view_model.details_view(docs, 'person_0002', 'ru')
        self.assertEqual(details['fields']['notes'], 'Синтетическая заметка.')
        self.assertNotIn('notes', details['translation']['stale'])
        # The Polish text changes afterwards: the Russian translation is kept but recognised as outdated.
        polish = edit('person_0002', notes='Nowa polska notatka.')(docs)
        changed = self.apply(polish, docs)['documents']
        self.assertEqual(set(changed), {model.details_path('person_0002', 'pl')})
        docs = {**docs, **changed}
        details = view_model.details_view(docs, 'person_0002', 'ru')
        self.assertIn('notes', details['translation']['stale'])
        self.assertEqual(details['fields']['notes'], 'Nowa polska notatka.')
        self.assertEqual(model.translation_entry(docs, 'person_0002', 'ru')['values']['notes'], 'Синтетическая заметка.')
        # A card field: only cards/ru changes; a Polish name change makes it stale in the people view.
        changed = self.apply(translate('person_0002', 'ru', {'firstName': 'Ян'})(docs), docs)['documents']
        self.assertEqual(set(changed), {model.cards_path('ru')})
        docs = {**docs, **changed}
        self.assertEqual(view_model.people_view(docs, 'ru')['people']['person_0002']['firstName'], 'Ян')
        docs = {**docs, **self.apply(edit('person_0002', firstName='Janusz')(docs), docs)['documents']}
        self.assertIn('firstName', view_model.people_view(docs, 'ru')['people']['person_0002']['translation']['stale'])

    def test_second_tab_gets_a_conflict_and_the_first_edit_stays(self):  # TC-STORY-024-02 (model part)
        first = edit('person_0002', notes='Pierwsza karta.')(self.docs)
        second = edit('person_0002', notes='Druga karta.')(self.docs)
        docs = {**self.docs, **self.apply(first)['documents']}
        self.assertEqual(self.code(second, docs), 'version_conflict')
        self.assertEqual(model.polish_data(docs)['people'][1]['notes'], 'Pierwsza karta.')
        # Translations: a second tab with the old baseTranslation also conflicts.
        ru_first = translate('person_0002', 'ru', {'notes': 'Первая.'})(docs)
        ru_second = translate('person_0002', 'ru', {'notes': 'Вторая.'})(docs)
        docs = {**docs, **self.apply(ru_first, docs)['documents']}
        self.assertEqual(self.code(ru_second, docs), 'version_conflict')

    def test_edits_of_other_people_do_not_conflict(self):
        first = edit('person_0002', notes='Pierwsza osoba.')(self.docs)
        second = edit('person_0005', notes='Druga osoba.')(self.docs)
        ru_first = translate('person_0011', 'ru', {'notes': 'Первая.'})(self.docs)
        ru_second = translate('person_0007', 'ru', {'firstName': 'Ева'})(self.docs)
        docs = self.docs
        for request in (first, second, ru_first, ru_second):
            docs = {**docs, **self.apply(request, docs)['documents']}
        people = {p['id']: p for p in model.polish_data(docs)['people']}
        self.assertEqual((people['person_0002']['notes'], people['person_0005']['notes']), ('Pierwsza osoba.', 'Druga osoba.'))

    def test_inputs_are_not_modified_and_versions_follow_content(self):
        docs = copy.deepcopy(self.docs)
        request = edit('person_0011', siblings=['person_0008'])(docs)
        frozen = copy.deepcopy(request)
        result = self.apply(request, docs)
        self.assertEqual((docs, request), (self.docs, frozen))
        for path, document in result['documents'].items():
            self.assertEqual(document['sha256'], model.document_sha256(document))
            self.assertNotEqual(document['sha256'], docs[path]['sha256'])
        self.assertEqual(result['changedFields'], ['siblings'])
        self.assertNotEqual(model.documents_version({**docs, **result['documents']}), model.documents_version(docs))

    def test_damaged_source_document_is_refused(self):
        docs = copy.deepcopy(self.docs)
        docs[model.cards_path('pl')]['people']['person_0002']['firstName'] = 'Zmienione bez sumy'
        with self.assertRaises(write_model.SourceDocumentsError):  # a server fault, not request_invalid
            self.apply(edit('person_0005', notes='Cokolwiek.')(self.docs), docs)
        docs = copy.deepcopy(self.docs)
        del docs[model.details_path('person_0002', 'pl')]
        with self.assertRaises(write_model.SourceDocumentsError):
            self.apply(edit('person_0005', notes='Cokolwiek.')(self.docs), docs)


if __name__ == '__main__':
    unittest.main()
