"""TC-STORY-022 (contract part): read views of the family API, their JSON Schema and the shared fixture.

Synthetic data only (tests/fixtures/e2e). Regenerate the contract fixture after an intended change:
    UPDATE_GOLDEN=1 python3 tests/test_view_model.py
then copy tests/fixtures/firestore/expected-view.json to platform tests/fixtures/family-tree/expected-view.json.
"""
import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import family_store
import firestore_model as model
import view_model as view
from family_store import LANGUAGES, TRANSLATED
import export_firestore_bundle as export

FIXTURE = ROOT / 'tests/fixtures/e2e'
GOLDEN = ROOT / 'tests/fixtures/firestore/expected-view.json'
BUNDLE = ROOT / 'tests/fixtures/firestore/expected-bundle.json'
SITE = r"""
const fs=require('node:fs'),vm=require('node:vm');
const input=JSON.parse(fs.readFileSync(0,'utf8'));
const context={window:{GENEALOGY_LOCALES:{}},localStorage:{getItem:()=>input.language,setItem(){}},location:{protocol:'file:'},
  document:{documentElement:{},body:{querySelectorAll:()=>[]},createTreeWalker:()=>({nextNode:()=>null})},NodeFilter:{SHOW_TEXT:4},structuredClone};
vm.createContext(context);vm.runInContext(fs.readFileSync(input.script,'utf8'),context);
const I=context.window.GenealogyI18n,out={};
for(const raw of input.people)out[raw.id]={person:I.person(raw,input.state),stale:I.hasStale(raw,input.state)};
out.issues=Object.fromEntries(input.issues.map(raw=>[raw.id,I.issue(raw,input.state)]));
process.stdout.write(JSON.stringify(out));
"""


def documents():
    return json.loads(BUNDLE.read_text())['documents']


def build_fixture():
    bundle, _ = export.build_bundle(FIXTURE, generated_at='2026-11-30T00:00:00+00:00')
    return {'schema': view.FIXTURE_SCHEMA, 'bundle': 'expected-bundle.json', 'views': view.all_views(bundle['documents'])}


def site(lang):
    """What the static site shows for every person and question of the synthetic fixture (web/i18n.js)."""
    data = family_store.load_data(FIXTURE)
    translations = family_store.load_translations(FIXTURE, data)
    review = family_store.load_review(FIXTURE)
    result = subprocess.run(['node', '-e', SITE], input=json.dumps({
        'script': str(ROOT / 'web/i18n.js'), 'language': lang, 'people': data['people'],
        'issues': review['issues'], 'state': {'translations': translations}}), capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


class ViewModelTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.docs = documents()
        cls.schema = family_store.read_json(view.schema_path(ROOT))
        cls.views = view.all_views(cls.docs)

    def test_fixture_matches_model_and_bundle(self):  # contract shared with the platform API
        expected = build_fixture()
        self.assertEqual(json.loads(BUNDLE.read_text())['documents'], export.build_bundle(FIXTURE)[0]['documents'],
                         'expected-bundle.json is stale: UPDATE_GOLDEN=1 python3 tests/test_firestore_model.py')
        if os.environ.get('UPDATE_GOLDEN'):
            GOLDEN.write_text(json.dumps(expected, ensure_ascii=False, indent=1, sort_keys=True) + '\n')
        self.assertEqual(json.loads(GOLDEN.read_text()), expected,
                         'Перегенерируйте эталон `UPDATE_GOLDEN=1 python3 tests/test_view_model.py` и скопируйте '
                         'tests/fixtures/firestore/expected-view.json в platform tests/fixtures/family-tree/expected-view.json')
        people = self.docs[model.tree_path()]['personOrder']
        self.assertEqual(len(self.views), 1 + len(LANGUAGES) + len(people) * len(LANGUAGES))

    def test_every_view_matches_the_schema(self):  # TC-STORY-022-01 (contract part)
        for path, item in self.views.items():
            with self.subTest(path):
                self.assertTrue(view.validate_view(item, self.schema))
        broken = copy.deepcopy(self.views[f'{view.API_PREFIX}/people?lang=pl'])
        broken['people']['person_0001']['photo'] = 'photos/person_0001.png'
        with self.assertRaises(ValueError):
            view.validate_view(broken, self.schema)
        broken = copy.deepcopy(self.views[f'{view.API_PREFIX}/people/person_0001/details?lang=ru'])
        broken['fields']['firstName'] = 'x'
        with self.assertRaises(ValueError):
            view.validate_view(broken, self.schema)

    def test_schema_repeats_the_field_rules(self):
        store = family_store.read_json(model.store_schema_path(ROOT))['$defs']
        cards = self.schema['$defs']['peopleView']['properties']['people']['additionalProperties']['properties']
        polish = store['cardsPolish']['properties']['people']['additionalProperties']['properties']
        self.assertEqual(set(cards) - {'translation'}, set(view.VIEW_CARD_FIELDS))
        for field in view.VIEW_CARD_FIELDS:
            self.assertEqual(cards[field], polish[field], field)
        details = self.schema['$defs']['detailsView']['properties']['fields']
        self.assertEqual(details, store['detailsPolish']['properties']['fields'])
        self.assertEqual(set(self.schema['$defs']['translation']['properties']['stale']['items']['enum']), set(family_store.FIELDS))

    def test_notes_and_circumstances_belong_to_the_card(self):  # STORY-021, Q1: shown on the card, not in Details
        notes = ('birthDateNote', 'deathDateNote', 'deathCircumstances')
        self.assertLessEqual(set(notes), set(view.VIEW_CARD_FIELDS))
        self.assertFalse(set(notes) & set(model.DETAILS_FIELDS))
        shown = [p for p in self.views[f'{view.API_PREFIX}/people?lang=pl']['people'].values() if any(p.get(k) for k in notes)]
        self.assertTrue(shown, 'the fixture has people with a date note or circumstances')
        for lang in LANGUAGES:
            for pid in self.docs[model.tree_path()]['personOrder']:
                self.assertFalse(set(notes) & set(self.views[f'{view.API_PREFIX}/people/{pid}/details?lang={lang}']['fields']))
        self.assertEqual(view.VIEW_IMPLEMENTATION, 2)

    def test_levels_hold_only_their_fields(self):  # TC-STORY-022-04 (contract part)
        data = family_store.load_data(FIXTURE)
        tree = self.views[f'{view.API_PREFIX}/tree']
        tree_text = json.dumps(tree, ensure_ascii=False)
        for person in data['people']:
            self.assertEqual(set(tree['people'][person['id']]), {*model.TREE_FIELDS, 'hasPortrait'})
            for key in family_store.FIELDS:
                value = person.get(key)
                for text in (value if isinstance(value, list) else value.values() if isinstance(value, dict) else [value]):
                    if isinstance(text, str):
                        self.assertNotIn(json.dumps(text, ensure_ascii=False), tree_text, f'{person["id"]}.{key}')
        for lang in LANGUAGES:
            people = self.views[f'{view.API_PREFIX}/people?lang={lang}']['people']
            for entry in people.values():
                self.assertFalse(set(entry) & {*model.DETAILS_FIELDS, *model.TREE_FIELDS, 'photo'})
                self.assertEqual('translation' in entry, lang != 'pl')
            for pid in tree['personOrder']:
                details = self.views[f'{view.API_PREFIX}/people/{pid}/details?lang={lang}']
                self.assertEqual(details['personId'], pid)
                self.assertFalse(set(details['fields']) - set(model.DETAILS_FIELDS))
                self.assertNotIn('people', details)
        with self.assertRaises(KeyError):
            view.details_view(self.docs, model.TREE_DETAILS, 'pl')
        with self.assertRaises(KeyError):
            view.details_view(self.docs, 'person_9999', 'pl')
        with self.assertRaises(ValueError):
            view.people_view(self.docs, 'de')

    def test_translations_match_the_site(self):  # the server applies translations exactly like web/i18n.js
        data = family_store.load_data(FIXTURE)
        review = family_store.load_review(FIXTURE)
        for lang in TRANSLATED:
            shown = site(lang)
            people = self.views[f'{view.API_PREFIX}/people?lang={lang}']['people']
            for person in data['people']:
                pid = person['id']
                details = self.views[f'{view.API_PREFIX}/people/{pid}/details?lang={lang}']
                merged = {**people[pid], **details['fields']}
                with self.subTest(lang=lang, person=pid):
                    for key, value in merged.items():
                        if key != 'translation':
                            self.assertEqual(value, shown[pid]['person'][key], key)
                    card, more = people[pid]['translation'], details['translation']
                    hidden = [k for k in card['stale'] + more['stale']
                              if k not in view.NAME_FIELDS and view._has_text(merged[k])]
                    self.assertEqual(bool(card['missing'] or more['missing'] or hidden), shown[pid]['stale'])
                    for key, original in {**card['pl'], **more['pl']}.items():
                        self.assertEqual(original, person[key])
                for issue in details['issues']:
                    self.assertEqual(issue['text'], shown['issues'][issue['id']])
            self.assertTrue(review['issues'])

    def test_fixture_covers_every_translation_case(self):
        ru = self.views[f'{view.API_PREFIX}/people?lang=ru']['people']
        self.assertEqual(ru['person_0001']['translation']['pl']['birthPlace']['city'], 'Gdańsk', 'object field translated')
        self.assertNotEqual(ru['person_0001']['birthPlace'], ru['person_0001']['translation']['pl']['birthPlace'])
        self.assertEqual(ru['person_0002']['translation']['stale'], ['occupation'], 'outdated translation')
        self.assertEqual(ru['person_0002']['occupation'], 'Inżynier testów', 'outdated translation shows Polish')
        self.assertIn('birthPlace', self.views[f'{view.API_PREFIX}/people?lang=en']['people']['person_0001']['translation']['missing'])
        ru_death = self.views[f'{view.API_PREFIX}/people/person_0005/details?lang=ru']
        self.assertIn('deathPlace', ru_death['translation']['pl'], 'Details translation')
        en = self.views[f'{view.API_PREFIX}/people/person_0001/details?lang=en']
        self.assertEqual(en['translation']['stale'], ['notes'])
        issues = {lang: self.views[f'{view.API_PREFIX}/people/person_0006/details?lang={lang}']['issues'][0]['translation']
                  for lang in TRANSLATED}
        self.assertEqual((issues['ru']['pl'] != {}, issues['en']['stale'], issues['uk']['pl'] != {}), (True, ['text'], True))
        # Key order of a place inside Firestore must not make a current translation look outdated.
        docs = copy.deepcopy(self.docs)
        place = docs[model.cards_path('ru')]['people']['person_0001']['source']['birthPlace']
        docs[model.cards_path('ru')]['people']['person_0001']['source']['birthPlace'] = dict(reversed(list(place.items())))
        self.assertEqual(view.people_view(docs, 'ru')['people']['person_0001']['translation']['stale'], [])
        # A translation without a remembered Polish source is never current (web/i18n.js: undefined !== null).
        shown, state = view.translate({'occupation': None, 'title': 'Tytuł testowy'}, {'values': {'occupation': 'x'}, 'source': {}})
        self.assertEqual((shown['occupation'], state), (None, {'pl': {}, 'stale': ['occupation'], 'missing': ['title']}))

    def test_sources_are_checked_and_only_tree_members_have_details(self):
        docs = copy.deepcopy(self.docs)
        docs[model.cards_path('ru')]['people']['person_0001']['values']['firstName'] = 'Подмена'
        with self.assertRaisesRegex(ValueError, 'sha256'):
            view.people_view(docs, 'ru')
        docs = copy.deepcopy(self.docs)
        tree = docs[model.tree_path()]
        tree['personOrder'].remove('person_0012')
        tree['people']['person_0001']['extra'] = 'x'
        tree['relationships'][0]['extra'] = 'x'
        tree['sha256'] = model.document_sha256(tree)
        with self.assertRaises(KeyError):  # the Details document still exists, but the person left the tree
            view.details_view(docs, 'person_0012', 'pl')
        built = view.tree_view(docs)
        self.assertNotIn('extra', built['people']['person_0001'])
        self.assertNotIn('extra', built['relationships'][0])
        overlay = docs[model.details_path('person_0006', 'en')]
        overlay['issues']['issue_0001'] = {'value': 'Synthetic question without source?'}
        overlay['sha256'] = model.document_sha256(overlay)
        issue = view.details_view(docs, 'person_0006', 'en')['issues'][0]
        self.assertEqual((issue['text'], issue['translation']['stale']), (docs[model.details_path('person_0006', 'pl')]['issues'][0]['text'], ['text']))

    def test_version_follows_only_the_source_documents(self):  # ETag basis (TC-STORY-022-05)
        docs = copy.deepcopy(self.docs)
        before = {path: item['version'] for path, item in view.all_views(docs).items()}
        details = docs[model.details_path('person_0006', 'ru')]
        details['issues']['issue_0001']['value'] = 'Изменённый синтетический вопрос?'
        details['sha256'] = model.document_sha256(details)
        after = {path: item['version'] for path, item in view.all_views(docs).items()}
        self.assertEqual([p for p in before if before[p] != after[p]], [f'{view.API_PREFIX}/people/person_0006/details?lang=ru'])
        self.assertEqual(len(set(before.values())), len(before), 'every view has its own version')


if __name__ == '__main__':
    unittest.main()
