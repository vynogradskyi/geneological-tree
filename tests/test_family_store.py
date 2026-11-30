"""TC-UNIT-STORE: Data/Information keeps three readable language files in sync (synthetic data only)."""
import copy
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import family_store
from family_store import FIELDS
from editor_validation import validate_document


def person(pid, **values):
    record = {'id': pid, 'firstName': 'Anna', 'lastName': 'Testowa', 'patronymic': None, 'maidenName': None,
              'formerLastNames': [], 'birthYear': 1950, 'deathYear': None, 'isLiving': None,
              'birthPlace': {'city': 'Kraków', 'country': 'Polska', 'region': None}, 'Mommy': None, 'Daddy': None,
              'siblings': [], 'photo': None, 'notes': 'Notatka po polsku.',
              'birthDate': '1950', 'deathDate': None, 'deathPlace': {'city': None, 'country': None, 'region': None}}
    record.update(values)
    return record


class FamilyStoreTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / family_store.INFORMATION).mkdir(parents=True)
        family_store.schema_path(self.root).write_text(family_store.schema_path(ROOT).read_text())
        self.data = {'$schema': './family-tree.schema.json', 'version': '1.2', 'language': 'pl', 'rootPersonId': 'person_0001',
                     'people': [person('person_0001'), person('person_0002', firstName='Jan', notes=None)], 'relationships': []}
        self.translations = {'ru': {'language': 'ru', 'issues': {'Q01': {'source': 'Pytanie?', 'value': 'Вопрос?'}},
                                    'people': {'person_0001': {'source': {'notes': 'Notatka po polsku.', 'firstName': 'Anna'},
                                                               'values': {'notes': 'Заметка по-русски.', 'firstName': 'Анна'}}}},
                             'en': {'language': 'en', 'people': {}, 'issues': {}},
                             'uk': {'language': 'uk', 'people': {}, 'issues': {}}}
        family_store.save_information(self.root, self.data, self.translations)

    def tearDown(self):
        self.temp.cleanup()

    def document(self, lang):
        return json.loads(family_store.information_path(self.root, lang).read_text())

    def write(self, lang, document):
        family_store.information_path(self.root, lang).write_text(family_store.dumps(document))

    def test_language_files_are_complete_and_round_trip(self):
        russian, english = self.document('ru'), self.document('en')
        for document in (russian, english):
            self.assertEqual([p['id'] for p in document['people']], ['person_0001', 'person_0002'])
            for copy_, original in zip(document['people'], self.data['people']):
                for key in original.keys() - set(FIELDS):
                    self.assertEqual(copy_[key], original[key], 'Facts are shared by every language file')
        self.assertEqual(russian['people'][0]['firstName'], 'Анна')
        self.assertEqual(russian['people'][1]['firstName'], 'Jan', 'Untranslated text keeps the Polish value')
        self.assertEqual(english['people'][0]['notes'], 'Notatka po polsku.')
        self.assertEqual(family_store.load_translations(self.root), self.translations)

    def test_hand_edit_of_language_file_becomes_translation(self):
        russian = self.document('ru')
        russian['people'][1]['notes'] = 'Новая заметка.'
        self.write('ru', russian)
        entry = family_store.load_translations(self.root)['ru']['people']['person_0002']
        self.assertEqual(entry, {'source': {'notes': None}, 'values': {'notes': 'Новая заметка.'}})

    def test_facts_changed_in_language_file_are_rejected(self):
        russian = self.document('ru')
        russian['people'][0]['isLiving'] = True
        self.write('ru', russian)
        with self.assertRaisesRegex(ValueError, 'family-tree.ru.json.*isLiving'):
            family_store.load_translations(self.root)
        russian = self.document('ru')
        russian['people'][0]['isLiving'] = None
        russian['language'] = 'en'
        self.write('ru', russian)
        with self.assertRaisesRegex(ValueError, 'language'):
            family_store.load_translations(self.root)

    def test_polish_edit_by_hand_keeps_translations_and_marks_them_outdated(self):
        changed = copy.deepcopy(self.data)
        changed['people'][0]['notes'] = 'Poprawiona notatka.'
        changed['people'][0]['birthYear'] = 1949
        changed['people'][0]['birthDate'] = '1949'
        changed['people'].append(person('person_0003'))
        family_store.information_path(self.root).write_text(family_store.dumps(changed))
        entry = family_store.load_translations(self.root, changed)['ru']['people']['person_0001']
        self.assertEqual(entry['source']['notes'], 'Notatka po polsku.', 'The old source shows the translation is outdated')
        self.assertNotIn('person_0003', family_store.load_translations(self.root, changed)['ru']['people'])
        family_store.save_information(self.root, changed, family_store.load_translations(self.root, changed))
        self.assertEqual(self.document('ru')['people'][0]['birthYear'], 1949)
        self.assertEqual(len(self.document('en')['people']), 3)

    def test_missing_language_files_are_empty_and_photo_paths_stay_inside_data(self):
        family_store.information_path(self.root, 'en').unlink()
        self.assertEqual(family_store.load_translations(self.root)['en'], {'language': 'en', 'people': {}, 'issues': {}})
        self.assertEqual(family_store.photo_file(self.root, 'photos/a.png'), self.root / 'Data/Photos/a.png')
        for bad in ('../a.png', 'photos/../a.png', 'photos/x/a.png', '/photos/a.png', 'other/a.png'):
            with self.subTest(path=bad), self.assertRaises(ValueError):
                family_store.photo_file(self.root, bad)

    def test_extended_branch_keeps_ids_unknown_status_and_four_language_facts(self):
        """STORY-019-02/03: explicit IDs, no invented facts, repeatable save."""
        self.data['people'][1]['firstName'] = 'Anna'
        family_store.save_information(self.root, self.data, self.translations)
        original = copy.deepcopy(self.data)
        changed = copy.deepcopy(self.data)
        child = changed['people'][0]
        child.update(birthYear=1951, birthDate='1951', Mommy='person_0003', siblings=['person_0004'])
        changed['people'].extend([
            person('person_0003', firstName='Ewa', birthYear=1920, birthDate='1920'),
            person('person_0004', firstName='Anna', birthYear=1953, birthDate='1953',
                   Mommy='person_0003', siblings=['person_0001'])])
        translations = family_store.load_translations(self.root, self.data)
        schema = family_store.read_json(family_store.schema_path(self.root))
        for document in family_store.information_documents(changed, translations).values():
            validate_document(document, schema)
        family_store.save_information(self.root, changed, translations)
        self.assertEqual(changed['people'][1], original['people'][1], 'The other Anna keeps her existing record')
        for lang in family_store.LANGUAGES:
            document = self.document(lang)
            self.assertEqual([p['id'] for p in document['people']], [f'person_{i:04}' for i in range(1, 5)])
            self.assertEqual(document['people'][0]['birthDate'], '1951')
            self.assertIsNone(document['people'][0]['isLiving'])
            self.assertIsNone(document['people'][0]['Daddy'])
            self.assertIsNone(document['people'][0]['photo'])
            for before, after in zip(changed['people'], document['people']):
                for field in before.keys() - set(FIELDS):
                    self.assertEqual(before[field], after[field])
        before = {lang: family_store.information_path(self.root, lang).read_bytes() for lang in family_store.LANGUAGES}
        family_store.save_information(self.root, family_store.load_data(self.root), family_store.load_translations(self.root))
        self.assertEqual(before, {lang: family_store.information_path(self.root, lang).read_bytes()
                                  for lang in family_store.LANGUAGES}, 'Second save produces no changes or duplicates')

    def test_extended_branch_rejects_cycles_and_one_way_siblings(self):
        """STORY-019-03: schema consistency must reject an invalid extended family."""
        schema = family_store.read_json(family_store.schema_path(self.root))
        cycle = copy.deepcopy(self.data)
        cycle['people'][0]['Mommy'] = 'person_0002'
        cycle['people'][1]['Daddy'] = 'person_0001'
        with self.assertRaisesRegex(ValueError, 'cykl'):
            validate_document(cycle, schema)
        siblings = copy.deepcopy(self.data)
        siblings['people'][0]['siblings'] = ['person_0002']
        with self.assertRaisesRegex(ValueError, 'rodzeństwa'):
            validate_document(siblings, schema)

    def test_confirmed_photo_keeps_existing_person_and_four_language_round_trip(self):
        """TC-STORY-020-02: one existing ID gets a photo; unknown facts stay unknown."""
        self.data['people'][0]['Mommy'] = 'person_0003'
        self.data['people'][1]['photo'] = 'photos/other.png'
        self.data['people'].append(person('person_0003', birthYear=1920, birthDate='1920'))
        family_store.save_information(self.root, self.data, self.translations)
        before = {lang: self.document(lang) for lang in family_store.LANGUAGES}
        changed = copy.deepcopy(self.data)
        changed['people'][0]['photo'] = 'photos/confirmed.jpg'
        family_store.save_information(self.root, changed, family_store.load_translations(self.root))
        schema = family_store.read_json(family_store.schema_path(self.root))
        for lang in family_store.LANGUAGES:
            document = self.document(lang)
            validate_document(document, schema)
            expected = copy.deepcopy(before[lang])
            expected['people'][0]['photo'] = 'photos/confirmed.jpg'
            if lang != 'pl':
                expected['translation']['plSha256'] = family_store.facts_digest(changed)
            self.assertEqual(document, expected, 'Only the existing photo and source digest change')
            self.assertIsNone(document['people'][0]['Daddy'])
            self.assertIsNone(document['people'][0]['isLiving'])
        saved = {lang: family_store.information_path(self.root, lang).read_bytes()
                 for lang in family_store.LANGUAGES}
        family_store.save_information(self.root, family_store.load_data(self.root),
                                      family_store.load_translations(self.root))
        self.assertEqual(saved, {lang: family_store.information_path(self.root, lang).read_bytes()
                                 for lang in family_store.LANGUAGES}, 'Repeat save is a byte-for-byte no-op')


if __name__ == '__main__':
    unittest.main()
