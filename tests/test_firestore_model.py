"""TC-STORY-011: Firestore model, store schema, bundle contract and the source-of-truth lock (synthetic data only).

Regenerate the contract fixture after an intended model change:
    UPDATE_GOLDEN=1 python3 tests/test_firestore_model.py
"""
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import family_store
import firestore_model as model
from family_store import FIELDS, LANGUAGES, TRANSLATED
import export_firestore_bundle as export
import import_firestore_bundle as importer
import source_of_truth

FIXTURE = ROOT / 'tests/fixtures/e2e'
GOLDEN = ROOT / 'tests/fixtures/firestore/expected-bundle.json'
GENERATED_AT = '2026-11-30T00:00:00+00:00'
I18N_CHECK = r"""
const fs=require('node:fs'),vm=require('node:vm');
const input=JSON.parse(fs.readFileSync(0,'utf8'));
const context={window:{GENEALOGY_LOCALES:{}},localStorage:{getItem:()=>input.language,setItem(){}},location:{protocol:'file:'},
  document:{documentElement:{},body:{querySelectorAll:()=>[]},createTreeWalker:()=>({nextNode:()=>null})},NodeFilter:{SHOW_TEXT:4},structuredClone};
vm.createContext(context);vm.runInContext(fs.readFileSync(input.script,'utf8'),context);
const I=context.window.GenealogyI18n;
process.stdout.write(JSON.stringify({person:I.person(input.raw,input.state),stale:I.hasStale(input.raw,input.state)}));
"""


def tree_files(root):
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest()
            for path in sorted(Path(root).rglob('*')) if path.is_file()}


def load(root):
    data = family_store.load_data(root)
    translations = family_store.load_translations(root, data)
    return data, translations, family_store.load_review(root)


def site_view(documents, person_id, lang):
    """What a client of the three levels gets: the Polish person and the overlay merged from cards + Details."""
    tree = documents[model.tree_path()]
    raw = {'id': person_id, **tree['people'][person_id], **documents[model.cards_path('pl')]['people'][person_id],
           **documents[model.details_path(person_id, 'pl')]['fields']}
    entry = {'values': {}, 'source': {}}
    for part in (documents[model.cards_path(lang)]['people'].get(person_id, {}), documents[model.details_path(person_id, lang)]):
        entry['values'].update(part.get('values', {}))
        entry['source'].update(part.get('source', {}))
    state = {'translations': {lang: {'people': {person_id: entry}}}}
    result = subprocess.run(['node', '-e', I18N_CHECK], input=json.dumps(
        {'script': str(ROOT / 'web/i18n.js'), 'language': lang, 'raw': raw, 'state': state}),
        capture_output=True, text=True, check=True)
    return json.loads(result.stdout)


class FirestoreModelTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        shutil.copytree(FIXTURE / 'Data', self.root / 'Data')
        shutil.copyfile(family_store.schema_path(ROOT), family_store.schema_path(self.root))
        self.schema = family_store.read_json(model.store_schema_path(ROOT))

    def tearDown(self):
        self.temp.cleanup()

    def documents(self, **kwargs):
        return model.to_documents(*load(self.root), **kwargs)

    def test_every_person_field_has_exactly_one_level(self):
        tree_schema = family_store.read_json(family_store.schema_path(ROOT))
        person = tree_schema['$defs']['person']['properties']
        levels = [set(model.TREE_FIELDS), set(model.CARD_FIELDS), set(model.DETAILS_FIELDS)]
        self.assertEqual(set().union(*levels), set(person) - {'id'},
                         'A new person field in family-tree.schema.json needs a level in scripts/firestore_model.py')
        self.assertEqual(sum(map(len, levels)), len(set().union(*levels)), 'A field belongs to one level only')
        self.assertLessEqual(set(FIELDS), set(model.CARD_FIELDS) | set(model.DETAILS_FIELDS), 'Translated fields are texts')
        self.assertEqual(set(model.PERSON_ORDER), set(person))
        # The store schema repeats the field rules of family-tree.schema.json exactly.
        defs = self.schema['$defs']
        strip = lambda rule: {k: v for k, v in rule.items() if k != 'description'}
        for name, fields in (('tree', model.TREE_FIELDS), ('cardsPolish', model.CARD_FIELDS), ('detailsPolish', model.DETAILS_FIELDS)):
            rule = defs[name]['properties']
            rule = rule['people']['additionalProperties']['properties'] if name != 'detailsPolish' else rule['fields']['properties']
            for field in fields:
                self.assertEqual(rule[field], strip(person[field]), f'{name}.{field}')
        data, translations, review = load(self.root)
        data['people'][0]['newField'] = 'x'
        with self.assertRaisesRegex(ValueError, 'newField'):
            model.to_documents(data, translations, review)

    def test_schema_and_round_trip(self):
        documents = self.documents()
        self.assertTrue(model.validate_documents(documents, self.schema))
        data, translations, _ = load(self.root)
        self.assertEqual(model.from_documents(documents), family_store.information_documents(data, translations))
        broken = copy.deepcopy(documents)
        broken[model.cards_path('pl')]['people']['person_0001']['firstName'] = 7
        broken[model.cards_path('pl')]['sha256'] = model.document_sha256(broken[model.cards_path('pl')])
        with self.assertRaises(ValueError):
            model.validate_documents(broken, self.schema)
        tampered = copy.deepcopy(documents)
        tampered[model.tree_path()]['rootPersonId'] = 'person_0002'
        with self.assertRaisesRegex(ValueError, 'sha256'):
            model.from_documents(tampered)

    def test_all_levels_languages_and_separation(self):  # TC-STORY-011-02 (model part), criterion 5
        documents = self.documents()
        data, translations, review = load(self.root)
        people = [p['id'] for p in data['people']]
        expected = {model.tree_path(), *(model.cards_path(lang) for lang in LANGUAGES),
                    *(model.details_path(pid, lang) for pid in [*people, model.TREE_DETAILS] for lang in LANGUAGES)}
        self.assertEqual(set(documents), expected)
        tree = documents[model.tree_path()]
        self.assertEqual(tree['personOrder'], people)
        self.assertEqual(tree['relationships'], data['relationships'])
        tree_text = model.canonical_json(tree)
        for person in data['people']:
            self.assertEqual(set(tree['people'][person['id']]), {*model.TREE_FIELDS, 'hasPortrait'})
            for key in FIELDS:  # no texts about people in the tree document
                value = person.get(key)
                for text in (value if isinstance(value, list) else value.values() if isinstance(value, dict) else [value]):
                    if isinstance(text, str):
                        self.assertNotIn(json.dumps(text, ensure_ascii=False), tree_text, f'{person["id"]}.{key}')
        for lang in LANGUAGES:
            cards = documents[model.cards_path(lang)]['people']
            for entry in cards.values():
                keys = set(entry) if lang == 'pl' else set(entry['values']) | set(entry['source'])
                self.assertFalse(keys & set(model.DETAILS_FIELDS), 'A card holds no Details fields')
                self.assertFalse(keys & set(model.TREE_FIELDS))
        issue = documents[model.details_path('person_0006', 'pl')]['issues']
        self.assertEqual(issue, [{'id': 'issue_0001', 'text': review['issues'][0]['question']}])
        self.assertIn('issue_0001', documents[model.details_path('person_0006', 'ru')]['issues'])
        self.assertEqual(documents[model.details_path('person_0002', 'en')]['values'], {})
        self.assertEqual(documents[model.details_path('person_0001', 'en')]['values'], {'notes': translations['en']['people']['person_0001']['values']['notes']})
        self.assertEqual(documents[model.cards_path('ru')]['people']['person_0003']['values'], {'maidenName': translations['ru']['people']['person_0003']['values']['maidenName']})
        closed = copy.deepcopy(review)
        closed['issues'][0]['status'] = 'rozstrzygnięte'
        moved = model.to_documents(data, translations, closed)
        self.assertEqual(moved[model.details_path('person_0006', 'pl')]['issues'], [], 'Only open questions are migrated')
        self.assertIn('issue_0001', moved[model.details_path(model.TREE_DETAILS, 'ru')]['issues'], 'No translation is lost')
        self.assertEqual(model.from_documents(moved), family_store.information_documents(data, translations))

    def test_outdated_translation_is_recognised_like_the_site(self):  # TC-STORY-011-03
        data, translations, _ = load(self.root)
        person = next(p for p in data['people'] if p['id'] == 'person_0001')
        translations['ru']['people']['person_0001']['source']['notes'] = person['notes']
        translations['ru']['people']['person_0001']['values']['notes'] = 'Синтетическая русская заметка.'
        family_store.save_information(self.root, data, translations)
        current = site_view(self.documents(), 'person_0001', 'ru')
        self.assertEqual(current['person']['notes'], 'Синтетическая русская заметка.')
        person['notes'] = 'Nowa syntetyczna notatka po polsku.'
        family_store.save_information(self.root, data, translations)  # translation remembers the old Polish text
        documents = self.documents()
        entry = documents[model.details_path('person_0001', 'ru')]
        self.assertNotEqual(entry['source']['notes'], person['notes'])
        stale = site_view(documents, 'person_0001', 'ru')
        self.assertEqual(stale['person']['notes'], person['notes'], 'The site shows Polish instead of an outdated translation')
        self.assertTrue(stale['stale'])
        self.assertNotEqual(stale['person']['firstName'], person['firstName'], 'Current translations stay')

    def test_deterministic_and_one_change_touches_one_document(self):  # TC-STORY-011-04 (model part)
        first, second = self.documents(), self.documents()
        self.assertEqual(first, second)
        data, translations, review = load(self.root)
        next(p for p in data['people'] if p['id'] == 'person_0006')['notes'] = 'Zmieniona notatka testowa.'
        changed = model.to_documents(data, translations, review)
        self.assertEqual([p for p in first if first[p]['sha256'] != changed[p]['sha256']], [model.details_path('person_0006', 'pl')])
        next(p for p in data['people'] if p['id'] == 'person_0006')['occupation'] = 'Zawód testowy'
        changed = model.to_documents(data, translations, review)
        self.assertEqual(sorted(p for p in first if first[p]['sha256'] != changed[p]['sha256']),
                         sorted([model.details_path('person_0006', 'pl'), model.cards_path('pl')]))

    def test_size_limit_and_value_types(self):
        with self.assertRaisesRegex(ValueError, 'limit'):
            self.documents(limit=2_000)
        with self.assertRaises(ValueError):
            model.seal('x', {'value': 1.5})
        with self.assertRaises(ValueError):
            model.seal('x', {'value': [[1]]})
        self.assertEqual(model.seal('x', {'b': 'ą', 'a': 1})['sha256'],
                         hashlib.sha256('{"a": 1, "b": "ą"}'.encode()).hexdigest(), 'Canonical JSON shared with platform')

    def test_export_reads_only_and_matches_contract(self):  # criterion 6: Data/ unchanged byte for byte
        before = tree_files(self.root)
        output = self.root / 'Data/Project/firestore-sync/bundle-test.json'
        export.main(['--root', str(self.root), '--output', str(output)])
        after = tree_files(self.root)
        self.assertEqual({k: v for k, v in after.items() if k != 'Data/Project/firestore-sync/bundle-test.json'}, before)
        bundle = json.loads(output.read_text())
        self.assertEqual(bundle['schema'], model.BUNDLE_SCHEMA)
        self.assertEqual(model.from_documents(bundle['documents']), family_store.information_documents(*load(self.root)[:2]))
        self.assertEqual(bundle['summary']['people'], 12)
        self.assertEqual(bundle['summary']['openIssues'], 1)
        # The bundle holds family data: only paths no Git working tree tracks (ignored, or outside Git).
        with tempfile.TemporaryDirectory() as temp:
            repo, other, outside = Path(temp) / 'tree', Path(temp) / 'other', Path(temp) / 'plain'
            shutil.copytree(self.root / 'Data', repo / 'Data')
            for folder in (repo, other):
                folder.mkdir(exist_ok=True)
                subprocess.run(['git', 'init', '-q', str(folder)], check=True)
            (repo / '.gitignore').write_text('/Data/*\n')
            (other / '.gitignore').write_text('/private/\n')
            def export_to(target):
                export.main(['--root', str(repo), '--output', str(target)])
            for refused in (repo / 'Data/Information/bundle.json', repo / 'tests/bundle.json', repo / 'bundle.json',
                            other / 'tests/fixtures/bundle.json'):
                with self.subTest(refused=str(refused)), self.assertRaises(SystemExit):
                    export_to(refused)
                self.assertFalse(refused.exists())
            for allowed in (repo / 'Data/Project/firestore-sync/bundle.json', other / 'private/bundle.json',
                            outside / 'bundle.json'):
                export_to(allowed)
                self.assertTrue(allowed.exists(), allowed)
        fixture_before = tree_files(FIXTURE)
        expected, _ = export.build_bundle(FIXTURE, generated_at=GENERATED_AT)
        self.assertEqual(tree_files(FIXTURE), fixture_before)
        if os.environ.get('UPDATE_GOLDEN'):
            export.write_bundle(GOLDEN, expected)
        self.assertEqual(json.loads(GOLDEN.read_text()), expected,
                         'Модель или фикстура e2e изменились: проверьте разницу, перегенерируйте эталон '
                         '`UPDATE_GOLDEN=1 python3 tests/test_firestore_model.py` и скопируйте его в platform '
                         'tests/fixtures/family-tree/expected-bundle.json')

    def test_source_of_truth_flag_blocks_local_writes(self):  # TC-STORY-011-06 (store part)
        self.assertIsNone(family_store.local_writes_lock(self.root))
        data, translations, _ = load(self.root)
        project = 'vynogradskyi-platform'
        good = {'mode': 'verify', 'ok': True, 'project': project, 'emulator': False, 'root': model.ROOT_PATH,
                'sourceSha256': export.source_sha256(self.root), 'verification': {'missing': [], 'extra': [], 'fields': []}}
        report = self.root / 'verify.json'
        def switch(**changes):
            report.write_text(json.dumps({**good, **changes}))
            return source_of_truth.main(['--root', str(self.root), '--switch', '--project', project, '--report', str(report)])
        refusals = {'test project': {}, 'other root': {'root': 'apps/familyTree/trees/other'},
                    'no verification': {'verification': None}, 'fields not a list': {'verification': {'missing': [], 'extra': [], 'fields': {}}},
                    'missing report': None, 'empty': {}, 'plan report': {'mode': 'plan'}, 'apply report': {'mode': 'apply'},
                    'not ok': {'ok': False}, 'differences': {'verification': {'missing': [], 'extra': [], 'fields': [{'path': 'x', 'field': 'y'}]}},
                    'other project': {'project': 'family-tree-test'}, 'emulator': {'emulator': True},
                    'stale source': {'sourceSha256': {**good['sourceSha256'], 'Data/Information/family-tree.pl.json': '0' * 64}}}
        for name, changes in refusals.items():
            with self.subTest(name), self.assertRaises(SystemExit):
                if changes is None:
                    source_of_truth.main(['--root', str(self.root), '--switch', '--project', project,
                                          '--report', str(self.root / 'missing.json')])
                elif name == 'test project':
                    report.write_text(json.dumps({**good, 'project': 'family-tree-test'}))
                    source_of_truth.main(['--root', str(self.root), '--switch', '--project', 'family-tree-test',
                                          '--report', str(report)])
                elif changes == {}:
                    report.write_text('{}')
                    source_of_truth.main(['--root', str(self.root), '--switch', '--project', project, '--report', str(report)])
                else:
                    switch(**changes)
            self.assertIsNone(family_store.local_writes_lock(self.root), name)
        switch()
        flag = json.loads(family_store.source_of_truth_path(self.root).read_text())
        self.assertEqual((flag['source'], flag['project'], flag['path']), ('firestore', project, model.ROOT_PATH))
        before = tree_files(self.root / 'Data/Information')
        with self.assertRaises(family_store.LocalWritesLocked):
            family_store.save_information(self.root, data, translations)
        self.assertEqual(tree_files(self.root / 'Data/Information'), before)
        with self.assertRaises(SystemExit):
            switch()
        family_store.source_of_truth_path(self.root).write_text('{broken')
        self.assertIsNotNone(family_store.local_writes_lock(self.root), 'A damaged flag keeps the lock')


    def firestore_export(self, project='demo-platform', emulator=True, documents=None, name='export.json'):
        """A bundle as `npm run family:export` (platform) writes it: the documents of the base, source firestore."""
        bundle, _ = export.build_bundle(self.root, generated_at=GENERATED_AT)
        bundle['documents'] = documents or bundle['documents']
        bundle['source'] = {'kind': 'firestore', 'project': project, 'emulator': emulator}
        path = Path(self.temp.name) / name
        path.write_text(json.dumps(bundle, ensure_ascii=False))
        return path

    def switch_to_firestore(self, project='demo-platform'):
        family_store.source_of_truth_path(self.root).write_text(json.dumps(
            {'source': 'firestore', 'project': project, 'path': model.ROOT_PATH, 'switchedAt': GENERATED_AT}))

    def test_firestore_export_round_trip(self):  # TC-STORY-024-04: migration -> export -> the same four files
        information = self.root / 'Data/Information'
        originals = {p.name: p.read_text() for p in information.glob('family-tree.*.json') if 'schema' not in p.name}
        before = tree_files(self.root / 'Data')
        bundle = self.firestore_export()
        good = self.firestore_export(name='good.json')
        with self.assertRaises(SystemExit):  # before the switch Data/ is the source and is never replaced
            importer.main([str(bundle), '--root', str(self.root), '--allow-emulator'])
        self.assertEqual(tree_files(self.root / 'Data'), before)
        self.switch_to_firestore()
        damaged = copy.deepcopy(json.loads(bundle.read_text())['documents'])
        damaged[model.cards_path('pl')]['people']['person_0002']['firstName'] = 'Bez sumy'
        refusals = {'emulator': ([str(bundle)], None), 'damaged': ([str(self.firestore_export(documents=damaged)), '--allow-emulator'], None),
                    'other project': ([str(self.firestore_export(project='family-tree-test')), '--allow-emulator'], None)}
        for name, (args, _) in refusals.items():
            with self.subTest(name), self.assertRaises(SystemExit):
                importer.main([*args, '--root', str(self.root)])
        data_bundle = Path(self.temp.name) / 'data-bundle.json'
        export.write_bundle(data_bundle, export.build_bundle(self.root, generated_at=GENERATED_AT)[0])
        with self.assertRaises(SystemExit):  # a bundle made from Data/ is not an export of the base
            importer.main([str(data_bundle), '--root', str(self.root), '--allow-emulator'])
        self.assertEqual({k: v for k, v in tree_files(self.root / 'Data').items() if 'source-of-truth' not in k},
                         before)
        for path in information.glob('family-tree.*.json'):
            if 'schema' not in path.name:
                path.write_text('{}')  # the import replaces whatever the copy held
        importer.main([str(good), '--root', str(self.root), '--allow-emulator'])
        schema = family_store.read_json(family_store.schema_path(self.root))
        for name, original in originals.items():
            # Same data; only the order of map keys may differ (Firestore keeps maps without order).
            document = json.loads((information / name).read_text())
            self.assertEqual(document, json.loads(original), name)
            from editor_validation import validate_document
            validate_document(document, schema)
        record = json.loads(family_store.firestore_export_path(self.root).read_text())
        self.assertEqual((record['project'], record['checkout'], len(record['documentsSha256'])), ('demo-platform', False, 57))
        self.assertEqual(record['documentsVersion'], model.documents_version(json.loads(GOLDEN.read_text())['documents']))
        backups = list((self.root / 'Data/Backups/export').iterdir())
        self.assertTrue(backups and all(p.read_text() == '{}' for p in backups[-1].glob('family-tree.*.json')))
        after = tree_files(self.root / 'Data')
        self.assertEqual(after['Project/family-tree-review.json'], before['Project/family-tree-review.json'])
        self.assertIsNotNone(family_store.local_writes_lock(self.root), 'An import keeps the editor locked')

    def test_local_change_checkout_and_restore(self):  # Q6: data tasks after the switch
        with self.assertRaises(SystemExit):  # --restore before the switch
            export.main(['--root', str(self.root), '--restore', '--output', str(Path(self.temp.name) / 'r.json')])
        self.switch_to_firestore()
        data, translations, _ = load(self.root)
        with self.assertRaises(SystemExit):  # after the switch a plain bundle from Data/ would overwrite API edits
            export.main(['--root', str(self.root), '--output', str(Path(self.temp.name) / 'plain.json')])
        with self.assertRaises(SystemExit):  # --restore without an open local change
            export.main(['--root', str(self.root), '--restore', '--output', str(Path(self.temp.name) / 'r.json')])
        importer.main([str(self.firestore_export()), '--root', str(self.root), '--allow-emulator', '--checkout'])
        self.assertIsNone(family_store.local_writes_lock(self.root))
        data['people'][1]['notes'] = 'Lokalna zmiana zadania z danymi.'
        family_store.save_information(self.root, data, translations)
        output = Path(self.temp.name) / 'restore.json'
        export.main(['--root', str(self.root), '--restore', '--output', str(output)])
        bundle = json.loads(output.read_text())
        record = json.loads(family_store.firestore_export_path(self.root).read_text())
        self.assertEqual(bundle['source'], {'kind': 'data', 'project': 'demo-platform', 'emulator': True, 'restore': True})
        self.assertEqual(bundle['base']['documentsSha256'], record['documentsSha256'])
        self.assertEqual(bundle['base']['documentsVersion'], record['documentsVersion'])
        changed = [p for p, d in bundle['documents'].items() if d['sha256'] != record['documentsSha256'][p]]
        self.assertEqual(changed, [model.details_path(data['people'][1]['id'], 'pl')])
        # The local change has not reached the base: an export without it would overwrite it silently.
        stale_export = self.firestore_export(documents=json.loads(Path(self.temp.name, 'export.json').read_text())['documents'],
                                             name='stale.json')
        before = tree_files(self.root / 'Data/Information')
        with self.assertRaises(SystemExit):
            importer.main([str(stale_export), '--root', str(self.root), '--allow-emulator'])
        self.assertEqual(tree_files(self.root / 'Data/Information'), before)
        self.assertIsNone(family_store.local_writes_lock(self.root), 'The refused import keeps the change open')
        # After family:sync the new export holds the change: the import closes the change and locks again.
        synced = self.firestore_export(name='synced.json')
        importer.main([str(synced), '--root', str(self.root), '--allow-emulator'])
        self.assertIsNotNone(family_store.local_writes_lock(self.root))
        self.assertEqual(model.polish_data(json.loads(synced.read_text())['documents'])['people'][1]['notes'],
                         family_store.load_data(self.root)['people'][1]['notes'])
        # --discard-local drops an unreturned change explicitly.
        importer.main([str(stale_export), '--root', str(self.root), '--allow-emulator', '--checkout'])
        data = family_store.load_data(self.root)
        data['people'][1]['notes'] = 'Druga lokalna zmiana.'
        family_store.save_information(self.root, data, family_store.load_translations(self.root, data))
        with self.assertRaises(SystemExit):
            importer.main([str(stale_export), '--root', str(self.root), '--allow-emulator'])
        importer.main([str(stale_export), '--root', str(self.root), '--allow-emulator', '--discard-local'])
        self.assertNotEqual(family_store.load_data(self.root)['people'][1]['notes'], 'Druga lokalna zmiana.')
        # A checkout of another project neither unlocks nor allows --restore.
        family_store.source_of_truth_path(self.root).write_text(json.dumps({'source': 'firestore', 'project': 'other'}))
        importer_record = json.loads(family_store.firestore_export_path(self.root).read_text())
        importer_record['checkout'] = True
        family_store.firestore_export_path(self.root).write_text(json.dumps(importer_record))
        self.assertIsNotNone(family_store.local_writes_lock(self.root), 'A checkout of another project does not unlock')
        with self.assertRaises(SystemExit):
            export.main(['--root', str(self.root), '--restore', '--output', str(Path(self.temp.name) / 'r2.json')])


    def test_import_after_sync_and_damaged_record(self):  # review STORY-024 A: no false refusals, no silent loss
        import write_model
        self.switch_to_firestore()
        importer.main([str(self.firestore_export()), '--root', str(self.root), '--allow-emulator', '--checkout'])
        data, translations, _ = load(self.root)
        data['people'][1]['notes'] = 'Lokalna zmiana zadania z danymi.'
        family_store.save_information(self.root, data, translations)
        # family:sync returned the change; meanwhile another person was edited through the API.
        synced = json.loads(self.firestore_export(name='synced.json').read_text())
        documents = synced['documents']
        other = next(p for p in model.polish_data(documents)['people'] if p['id'] == 'person_0005')
        marriages = [r for r in model.polish_data(documents)['relationships'] if 'person_0005' in r['personIds']]
        edited = dict(other, notes='Zmiana przez API.')
        documents.update(write_model.apply(documents, {'person': edited, 'basePerson': other, 'baseMarriages': marriages,
                                                       'marriages': marriages}, self.schema_person())['documents'])
        later = Path(self.temp.name) / 'later.json'
        later.write_text(json.dumps(synced, ensure_ascii=False, sort_keys=True))
        importer.main([str(later), '--root', str(self.root), '--allow-emulator', '--checkout'])
        people = {p['id']: p for p in family_store.load_data(self.root)['people']}
        self.assertEqual(people[data['people'][1]['id']]['notes'], 'Lokalna zmiana zadania z danymi.')
        self.assertEqual(people['person_0005']['notes'], 'Zmiana przez API.')
        # A damaged import record may hide an open change: the import stops unless local changes are discarded.
        data = family_store.load_data(self.root)
        data['people'][1]['notes'] = 'Druga lokalna zmiana.'
        family_store.save_information(self.root, data, family_store.load_translations(self.root, data))
        family_store.firestore_export_path(self.root).write_text('{broken')
        before = tree_files(self.root / 'Data/Information')
        with self.assertRaises(SystemExit):
            importer.main([str(later), '--root', str(self.root), '--allow-emulator'])
        self.assertEqual(tree_files(self.root / 'Data/Information'), before)
        importer.main([str(later), '--root', str(self.root), '--allow-emulator', '--discard-local'])
        self.assertIsNotNone(family_store.local_writes_lock(self.root))
        # Same key order whatever order the base returned: imports of a sorted and a plain export are byte-identical.
        plain = Path(self.temp.name) / 'later-plain.json'
        plain.write_text(json.dumps(synced, ensure_ascii=False))
        sorted_files = tree_files(self.root / 'Data/Information')
        importer.main([str(plain), '--root', str(self.root), '--allow-emulator'])
        self.assertEqual(tree_files(self.root / 'Data/Information'), sorted_files)

    def test_checkout_needs_a_named_project_and_a_complete_record(self):
        family_store.source_of_truth_path(self.root).write_text(json.dumps({'source': 'firestore'}))
        family_store.firestore_export_path(self.root).write_text(json.dumps({'checkout': True}))
        self.assertIsNotNone(family_store.local_writes_lock(self.root), 'No project on either side keeps the lock')
        self.switch_to_firestore()
        family_store.firestore_export_path(self.root).write_text(json.dumps({'checkout': True, 'project': 'demo-platform'}))
        self.assertIsNone(family_store.local_writes_lock(self.root))
        with self.assertRaises(SystemExit):  # an incomplete record: a clear refusal, not a KeyError
            export.main(['--root', str(self.root), '--restore', '--output', str(Path(self.temp.name) / 'r.json')])

    def api_edit(self, documents, pid, **fields):
        import write_model
        people = model.polish_data(documents)
        person = next(p for p in people['people'] if p['id'] == pid)
        marriages = [r for r in people['relationships'] if pid in r['personIds']]
        documents.update(write_model.apply(documents, {'person': dict(person, **fields), 'basePerson': person,
                                                       'baseMarriages': marriages, 'marriages': marriages},
                                           self.schema_person())['documents'])

    def test_local_change_is_compared_per_person_in_shared_documents(self):  # final review #1
        self.switch_to_firestore()
        checked_out = json.loads(self.firestore_export(name='checkout.json').read_text())
        importer.main([str(Path(self.temp.name) / 'checkout.json'), '--root', str(self.root), '--allow-emulator', '--checkout'])
        data, translations, _ = load(self.root)
        a = data['people'][1]['id']
        data['people'][1]['occupation'] = 'Lokalnie'  # a card field: cards/pl is shared by everybody
        family_store.save_information(self.root, data, translations)
        # A's change came back (family:sync); then B was edited through the API in the same cards/pl document.
        synced = json.loads(self.firestore_export(name='synced.json').read_text())
        self.api_edit(synced['documents'], 'person_0005', occupation='Przez API')
        returned = Path(self.temp.name) / 'returned.json'
        returned.write_text(json.dumps(synced, ensure_ascii=False))
        # A's change never came back, B was edited: the same document differs, but A's part is the old one.
        self.api_edit(checked_out['documents'], 'person_0005', occupation='Przez API')
        lost = Path(self.temp.name) / 'lost.json'
        lost.write_text(json.dumps(checked_out, ensure_ascii=False))
        before = tree_files(self.root / 'Data/Information')
        with self.assertRaises(SystemExit) as refused:
            importer.main([str(lost), '--root', str(self.root), '--allow-emulator', '--checkout'])
        self.assertIn('część', str(refused.exception.code))
        self.assertEqual(tree_files(self.root / 'Data/Information'), before)
        importer.main([str(returned), '--root', str(self.root), '--allow-emulator', '--checkout'])
        people = {p['id']: p for p in family_store.load_data(self.root)['people']}
        self.assertEqual((people[a]['occupation'], people['person_0005']['occupation']), ('Lokalnie', 'Przez API'))
        # An older record without parts compares whole documents and says so.
        record = json.loads(family_store.firestore_export_path(self.root).read_text())
        self.assertIn('partsSha256', record)
        data = family_store.load_data(self.root)
        data['people'][1]['occupation'] = 'Jeszcze raz lokalnie'
        family_store.save_information(self.root, data, family_store.load_translations(self.root, data))
        del record['partsSha256']
        family_store.firestore_export_path(self.root).write_text(json.dumps(record))
        with self.assertRaises(SystemExit) as refused:
            importer.main([str(returned), '--root', str(self.root), '--allow-emulator'])
        self.assertIn('całe dokumenty', str(refused.exception.code))

    def test_restore_warns_about_questions_and_rejects_bad_records(self):  # final review #3-#5
        import contextlib, io
        self.switch_to_firestore()
        importer.main([str(self.firestore_export()), '--root', str(self.root), '--allow-emulator', '--checkout'])
        review = family_store.load_review(self.root)
        review['issues'][0]['question'] = 'Syntetyczne pytanie zmienione lokalnie?'
        family_store.review_path(self.root).write_text(family_store.dumps(review))
        printed = io.StringIO()
        with contextlib.redirect_stdout(printed):
            export.main(['--root', str(self.root), '--restore', '--output', str(Path(self.temp.name) / 'r.json')])
        self.assertIn('Do wyjaśnienia', printed.getvalue())
        record = json.loads(family_store.firestore_export_path(self.root).read_text())
        for damage in ({'documentsVersion': 'not-hex'}, {'documentsSha256': {model.tree_path(): 'XYZ'}}):
            family_store.firestore_export_path(self.root).write_text(json.dumps({**record, **damage}))
            with self.subTest(damage), self.assertRaises(SystemExit):
                export.main(['--root', str(self.root), '--restore', '--output', str(Path(self.temp.name) / 'r2.json')])
        family_store.firestore_export_path(self.root).write_text(json.dumps(record))
        fresh = self.firestore_export(name='fresh.json')
        review_file = family_store.review_path(self.root)
        review_file.unlink()
        review_file.mkdir()  # unreadable journal: a clear refusal, not a traceback
        with self.assertRaises(SystemExit):
            importer.main([str(fresh), '--root', str(self.root), '--allow-emulator'])
        review_file.rmdir()

    def schema_person(self):
        return family_store.read_json(family_store.schema_path(self.root))

if __name__ == '__main__':
    unittest.main()
