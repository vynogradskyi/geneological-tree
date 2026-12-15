"""TC-STORY-025-02/03/04: change packages applied to Data/ (scripts/apply_family_changes.py). Synthetic data only."""
import contextlib
import copy
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import family_store
from apply_family_changes import ChangeError, apply_package, main
from editor_validation import validate_document

FIXTURES = ROOT / 'tests' / 'fixtures' / 'family-changes'
OLD_IDS = ['person_0001', 'person_0002', 'person_0003', 'person_0004']
NEW_IDS = ['person_0010', 'person_0009', 'person_0011', 'person_0012']


def fixture(name):
    return json.loads((FIXTURES / name).read_text())


class ChangesTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        (self.root / family_store.INFORMATION).mkdir(parents=True)
        (self.root / family_store.PROJECT).mkdir(parents=True)
        family_store.schema_path(self.root).write_text(family_store.schema_path(ROOT).read_text())
        family_store.save_information(self.root, fixture('base.pl.json'), fixture('base.translations.json'))
        family_store.review_path(self.root).write_text(family_store.dumps(fixture('review.json')))
        self.package = fixture('package.json')

    def tearDown(self):
        self.temp.cleanup()

    def files(self):
        return {p.relative_to(self.root): p.read_bytes() for p in sorted(self.root.rglob('*')) if p.is_file()}

    def doc(self, lang='pl'):
        return json.loads(family_store.information_path(self.root, lang).read_text())

    def people(self, lang='pl'):
        return {p['id']: p for p in self.doc(lang)['people']}

    def review(self):
        return family_store.load_review(self.root)

    def apply(self, package=None, **kwargs):
        return apply_package(self.root, package or self.package, layout=kwargs.pop('layout', False), **kwargs)

    def refused(self, package, fragment):
        before = self.files()
        with self.assertRaises(ChangeError) as caught:
            self.apply(package)
        self.assertIn(fragment, str(caught.exception))
        self.assertEqual(self.files(), before, 'a refused package must not write anything')

    def run_main(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
            return main([str(FIXTURES / 'package.json'), '--root', str(self.root), '--no-layout'])

    def op(self, package, **match):
        return next(o for o in package['operations'] if all(o.get(k) == v for k, v in match.items()))

    # ---- TC-STORY-025-02 ----------------------------------------------------------------------------------------
    def test_apply_twice_keeps_ids_and_second_run_is_noop(self):
        result = self.apply(layout=True)
        self.assertTrue(result['changed'])
        counts = result['counts']
        self.assertEqual(counts['addedPeople'], 4)
        self.assertEqual(counts['siblingPairs'], 3)  # 3-4 existed; 3-11, 4-11, 9-11 are new
        self.assertEqual(counts['marriages'], 1)
        self.assertEqual(counts['parentLinks'], 2)
        self.assertEqual(counts['disabled'], 1)
        people = self.people()
        self.assertEqual([p['id'] for p in self.doc()['people']], OLD_IDS + NEW_IDS)
        self.assertEqual(len(people), 8)
        self.assertEqual(people['person_0003']['Daddy'], 'person_0010')
        self.assertEqual(sorted(people['person_0003']['siblings']), ['person_0004', 'person_0011'])
        self.assertEqual(sorted(people['person_0011']['siblings']), ['person_0003', 'person_0004', 'person_0009'])
        self.assertNotIn('person_0009', self.review()['reservedPersonIds'])
        backups = list((self.root / family_store.BACKUPS / 'changes').iterdir())
        self.assertEqual(len(backups), 1)
        self.assertEqual(json.loads((backups[0] / 'family-tree.pl.json').read_text()), fixture('base.pl.json'))
        before = self.files()
        again = self.apply(layout=True)
        self.assertFalse(again['changed'])
        self.assertEqual(again['counts']['addedPeople'], 0)
        self.assertEqual(self.files(), before, 'the repeated package writes no file (no backup, no review entry)')

    def test_enabling_a_disabled_operation_applies_only_it(self):
        self.apply()
        package = copy.deepcopy(self.package)
        self.op(package, op='updatePerson', id='person_0004')['enabled'] = True
        result = self.apply(package)
        self.assertEqual(result['counts']['parentLinks'], 1)
        self.assertEqual(result['addedPersonIds'], [])
        self.assertEqual(result['updatedPersonIds'], ['person_0004'])
        self.assertEqual(self.people()['person_0004']['Daddy'], 'person_0010')
        updates = [u for u in self.review()['updates'] if u['id'] == 'STORY-900']
        self.assertEqual(len(updates), 1, 'one review entry per package, merged')
        self.assertEqual(len(updates[0]['appliedOn']), 2)
        self.assertEqual(updates[0]['changes']['person_0004']['Daddy'], {'before': None, 'after': 'person_0010'})
        self.assertFalse(self.apply(package)['changed'])

    def test_conflicting_before_value_is_refused(self):
        package = copy.deepcopy(self.package)
        self.op(package, op='updatePerson', id='person_0003')['fields']['notes']['before'] = 'Inna notatka.'
        self.refused(package, 'neither "before" nor "after"')

    def test_cycle_and_contradicting_generations_are_refused(self):
        package = copy.deepcopy(self.package)
        package['operations'].append({'op': 'updatePerson', 'id': 'person_0010',
                                      'fields': {'Daddy': {'before': None, 'after': 'person_0001'}}})
        self.refused(package, 'cycle')
        package = copy.deepcopy(self.package)  # a sibling of Jan becomes his grandmother's... mother: generations clash
        package['operations'].append({'op': 'updatePerson', 'id': 'person_0002',
                                      'fields': {'Mommy': {'before': None, 'after': 'person_0009'}}})
        before = self.files()
        with self.assertRaises(ChangeError):
            self.apply(package, layout=True)
        self.assertEqual(self.files(), before)

    def test_duplicates_and_reserved_ids_are_refused(self):
        package = copy.deepcopy(self.package)
        package['operations'].append({'op': 'addPerson', 'id': 'person_0013', 'fields': {
            'firstName': 'Zofia', 'patronymic': 'Iwanowna', 'birthDate': '1899-03-01', 'birthDateNote': 'wyliczone z wieku',
            'isLiving': False}, 'kinds': {'birthDate': 'calculated', 'birthDateNote': 'calculated'},
            'translations': self.op(self.package, id='person_0009')['translations']})
        self.refused(package, 'duplicates person_0009')
        package = copy.deepcopy(self.package)
        del self.op(package, id='person_0009')['useReservedId']
        self.refused(package, 'reserved')
        package = copy.deepcopy(self.package)
        self.op(package, op='addMarriage')['personIds'] = ['person_0003', 'person_0002']
        self.refused(package, 'already have a marriage')

    def test_writes_respect_the_source_of_truth_lock(self):
        flag = {'source': 'firestore', 'project': 'demo-project', 'path': 'apps/familyTree/trees/main'}
        family_store.source_of_truth_path(self.root).write_text(family_store.dumps(flag))
        before = self.files()
        with self.assertRaises(family_store.LocalWritesLocked):
            self.apply()
        self.assertEqual(self.files(), before)
        self.assertTrue(self.apply(dry_run=True)['changed'], 'a dry run only reads')
        self.assertEqual(self.files(), before)
        self.assertEqual(self.run_main(), 1)
        self.assertEqual(self.files(), before)
        family_store.firestore_export_path(self.root).write_text(family_store.dumps({'checkout': True, 'project': 'demo-project'}))
        self.assertEqual(self.run_main(), 0)
        self.assertEqual(len(self.people()), 8)

    # ---- TC-STORY-025-03 ----------------------------------------------------------------------------------------
    def test_same_name_sisters_and_kinds_of_facts(self):
        self.apply()
        people = self.people()
        elder, younger = people['person_0009'], people['person_0011']
        self.assertEqual((elder['firstName'], younger['firstName']), ('Zofia', 'Zofia'))
        self.assertEqual((elder['patronymic'], younger['patronymic']), ('Iwanowna', None), 'patronymic is not copied')
        self.assertEqual((elder['birthDate'], elder['birthYear'], elder['birthDateNote']), ('1899-03-01', 1899, 'wyliczone z wieku'))
        self.assertEqual((younger['birthDate'], younger['birthYear'], younger['birthDateNote']), (None, None, 'ok. 1909'))
        self.assertIsNone(younger['isLiving'], 'no death date does not mean alive')
        variant = people['person_0012']
        self.assertEqual((variant['deathDate'], variant['deathYear']), (None, None))
        self.assertEqual(variant['deathDateNote'], '13.09.1954 lub 13.09.1953')
        buried = people['person_0010']
        self.assertEqual(buried['deathPlace'], {'city': None, 'country': None, 'region': None}, 'burial is not death place')
        self.assertIn('Lublinie', buried['notes'])
        self.assertEqual(people['person_0003']['birthPlace']['city'], 'Kraków', 'fields outside the package are kept')

    def test_wrong_kinds_are_refused(self):
        cases = [
            ('person_0011', {'birthDate': '1909'}, {'birthDate': 'approximate'}, 'only an exact or calculated date'),
            ('person_0009', {'birthDateNote': None}, {}, 'calculated date needs birthDateNote'),
            ('person_0010', {'deathPlace': {'city': 'Lublin', 'country': 'Polska', 'region': None}}, {'deathPlace': 'burial'},
             'burial is not a place'),
            ('person_0010', {'deathPlace': {'city': 'Lublin', 'country': 'Polska', 'region': None}}, {}, 'only an exact place'),
            ('person_0011', {'isLiving': True}, {}, 'never sets isLiving to true'),
            ('person_0012', {}, {'deathDateNote': None}, 'kind of the date note'),
        ]
        for pid, fields, kinds, fragment in cases:
            with self.subTest(fragment):
                package = copy.deepcopy(self.package)
                op = self.op(package, id=pid)
                op['fields'].update(fields)
                op['kinds'].update(kinds)
                op['kinds'] = {k: v for k, v in op['kinds'].items() if v}
                for lang in op['translations'].values():
                    for field in fields:
                        lang.pop(field, None)
                self.refused(package, fragment)

    # ---- TC-STORY-025-04 ----------------------------------------------------------------------------------------
    def test_four_languages_and_review_diff(self):
        self.apply()
        schema = family_store.read_json(family_store.schema_path(self.root))
        pl = self.doc()
        facts = lambda d: ([{k: v for k, v in p.items() if k not in family_store.FIELDS} for p in d['people']], d['relationships'])
        for lang in family_store.LANGUAGES:
            document = self.doc(lang)
            validate_document(document, schema)
            self.assertEqual(facts(document), facts(pl), lang)
        self.assertEqual(self.people('ru')['person_0009']['firstName'], 'Софья')
        self.assertEqual(self.people('uk')['person_0009']['firstName'], 'Софія')
        self.assertEqual(self.people('en')['person_0009']['firstName'], 'Zofia', 'EN keeps the Polish spelling')
        self.assertEqual(self.people('ru')['person_0003']['notes'], 'Сын Петра.')
        self.assertEqual(self.people('uk')['person_0003']['firstName'], 'Ян', 'untouched translations are kept')
        self.assertEqual(len(pl['people']), 8, 'variants of names and dates do not create people')
        review = self.review()
        entry = review['updates'][-1]
        self.assertEqual(entry['id'], 'STORY-900')
        self.assertEqual(entry['source'], 'synthetic')
        self.assertEqual(entry['addedPersonIds'], sorted(NEW_IDS))
        self.assertEqual(entry['updatedPersonIds'], ['person_0003', 'person_0004'])
        self.assertEqual(entry['changes']['person_0003']['notes'], {'before': 'Daty nieznane.', 'after': 'Syn Piotra.'})
        self.assertEqual(entry['changes']['person_0003']['birthYear'], {'before': None, 'after': 1920})
        self.assertEqual(entry['changes']['person_0004']['siblings'], {'before': ['person_0003'], 'after': ['person_0003', 'person_0011']})
        self.assertEqual(entry['addedRelationshipIds'], ['relation_0002'])
        self.assertEqual([r['id'] for r in entry['addedRecords']], sorted(NEW_IDS))
        self.assertTrue(entry['backupDirectories'][0].startswith('Data/Backups/changes/'))
        self.assertEqual(review['renderStatus']['pendingPersonIds'], sorted(NEW_IDS + ['person_0003', 'person_0004']))
        self.assertTrue(review['renderStatus']['dataChangedSinceRender'])
        self.assertEqual(review['summary']['totalPeople'], 8)
        q01 = next(q for q in review['issues'] if q['id'] == 'Q01')
        self.assertEqual((q01['status'], q01['resolution']), ('rozstrzygnięte', 'Ojciec i matka dodani z pakietu.'))
        self.assertEqual(review['unconfirmedPeople'][0]['personId'], 'person_0009')
        ru = self.doc('ru')['translation']['issues']['STORY900_Q01']
        self.assertEqual(ru, {'source': 'Czy Ewa zmarła w 1954 czy w 1953 roku?', 'value': 'Ева умерла в 1954 или в 1953 году?'})

    def test_translation_rules(self):
        package = copy.deepcopy(self.package)
        self.op(package, id='person_0011')['translations']['ru']['firstName'] = 'Софія'
        self.refused(package, 'letters of another alphabet')
        package = copy.deepcopy(self.package)
        del self.op(package, id='person_0012')['translations']['uk']['deathDateNote']
        self.refused(package, 'missing uk translation of deathDateNote')
        package = copy.deepcopy(self.package)
        del self.op(package, op='addIssue')['translations']['en']
        self.refused(package, 'missing en translation')

    def test_en_is_required_except_for_names(self):
        package = copy.deepcopy(self.package)
        del self.op(package, id='person_0003')['translations']['en']['notes']
        self.refused(package, 'missing en translation of notes')
        package = copy.deepcopy(self.package)  # a name without EN keeps the Polish spelling; the outdated EN name is dropped
        op = self.op(package, id='person_0003')
        op['fields']['lastName'] = {'before': 'Przykładowy', 'after': 'Przykładowski'}
        op['translations']['ru']['lastName'] = 'Пшикладовски'
        op['translations']['uk']['lastName'] = 'Пшикладовськи'
        self.apply(package)
        self.assertEqual(self.people('en')['person_0003']['lastName'], 'Przykładowski', 'outdated EN text is not kept')
        self.assertEqual(self.people('en')['person_0003']['notes'], 'Son of Piotr.')

    def test_repeat_with_a_field_added_then_updated_is_noop(self):
        """addPerson sets notes, a later updatePerson changes them: the repeat must not restore the old translation."""
        package = copy.deepcopy(self.package)
        package['operations'].append({'op': 'updatePerson', 'id': 'person_0011', 'fields': {
            'notes': {'before': 'Według rodzinnego przekazu miała wiele dzieci.', 'after': 'Nowa notatka.'}},
            'kinds': {'notes': 'tradition'},
            'translations': {'ru': {'notes': 'Новая заметка.'}, 'uk': {'notes': 'Нова нотатка.'}, 'en': {'notes': 'New note.'}}})
        self.apply(package)
        before = self.files()
        again = self.apply(package)
        self.assertFalse(again['changed'])
        self.assertEqual(again['counts']['translations'], 0)
        self.assertEqual(self.files(), before)
        self.assertEqual(self.people('en')['person_0011']['notes'], 'New note.')
        self.assertEqual(self.people('ru')['person_0011']['notes'], 'Новая заметка.')

    def test_refusals_write_nothing_and_bad_packages_are_refused(self):
        self.review_entry = {'id': 'STORY-900', 'date': '2025-01-01', 'changes': {}}  # an older entry without the run log
        review = self.review()
        review['updates'].append(self.review_entry)
        family_store.review_path(self.root).write_text(family_store.dumps(review))
        self.apply()
        self.assertEqual(len(self.review()['updates'][-1]['appliedOn']), 1)
        before = self.files()
        broken = self.root / 'broken.json'
        for text in ('{not json', '[]', '{"format": "familyTree/changes@1", "id": "STORY-900"}'):
            broken.write_text(text)
            out = io.StringIO()
            with contextlib.redirect_stdout(out), contextlib.redirect_stderr(out):
                code = main([str(broken), '--root', str(self.root), '--no-layout'])
            self.assertEqual(code, 1, text)
            self.assertIn('REFUSED', out.getvalue())
        broken.unlink()
        self.assertEqual(self.files(), before)

    def test_package_id_is_a_story_bug_or_data_task(self):
        for bad in ('DATA-', 'DATA-Upper', 'DATA_x', 'TASK-001', 'data-x', 'DATA--x'):
            self.refused({**self.package, 'id': bad}, 'task ID')
        self.assertTrue(self.apply({**self.package, 'id': 'DATA-person-0005-birth-year'})['changed'])

    def test_failed_write_leaves_no_backup(self):
        original = family_store.atomic_write
        def fail(files):
            raise OSError('disk full')
        family_store.atomic_write = fail
        try:
            with self.assertRaises(OSError):
                self.apply()
        finally:
            family_store.atomic_write = original
        self.assertFalse((self.root / family_store.BACKUPS / 'changes').exists() and
                         any((self.root / family_store.BACKUPS / 'changes').iterdir()))

    def test_repeat_with_review_items_updated_later_is_noop(self):
        package = copy.deepcopy(self.package)
        package['operations'] += [
            {'op': 'updateReview', 'list': 'issues', 'match': {'id': 'STORY900_Q01'},
             'fields': {'status': {'before': 'otwarte', 'after': 'rozstrzygnięte'}}},
            {'op': 'addReview', 'list': 'unconfirmedPeople', 'match': {'sourceKey': 'syntetyczny'},
             'item': {'sourceKey': 'syntetyczny', 'status': 'a', 'personId': None}},
            {'op': 'updateReview', 'list': 'unconfirmedPeople', 'match': {'sourceKey': 'syntetyczny'},
             'fields': {'status': {'before': 'a', 'after': 'b'}}}]
        self.apply(package)
        before = self.files()
        self.assertFalse(self.apply(package)['changed'])
        self.assertEqual(self.files(), before)
        self.assertEqual(next(q for q in self.review()['issues'] if q['id'] == 'STORY900_Q01')['status'], 'rozstrzygnięte')

    def test_malformed_operations_are_refused_before_applying(self):
        bad = [{'op': 'updatePerson', 'id': ['person_0003'], 'fields': {}},
               {'op': 'addPerson', 'id': 'person_0020', 'fields': {}, 'kinds': []},
               {'op': 'addPerson', 'id': 'person_0020', 'fields': {}, 'translations': {'ru': 'x'}},
               {'op': 'updateReview', 'list': 'issues', 'match': [], 'fields': {}},
               {'op': 'addIssue', 'issue': 'x'},
               {'op': 'siblings', 'personIds': 5},
               {'op': 'addPerson', 'id': 'person_0020', 'fields': {'birthDate': 1900}},
               {'op': 'siblings', 'personIds': ['person_0001', 'person_0002'], 'enabled': 'false'}]
        for op in bad:
            with self.subTest(op=op):
                package = copy.deepcopy(self.package)
                package['operations'].append(op)
                self.refused(package, 'Operation ')

    def test_repeat_never_overwrites_a_corrected_translation(self):
        self.apply()
        for lang, path in (('ru', ('people', 'person_0011')), ('uk', ('issues', 'STORY900_Q01'))):
            with self.subTest(lang=lang):
                translations = family_store.load_translations(self.root)
                data = family_store.load_data(self.root)
                saved = copy.deepcopy(translations)
                if path[0] == 'people':
                    translations[lang]['people'][path[1]]['values']['notes'] = 'Исправлено в редакторе.'
                else:
                    translations[lang]['issues'][path[1]]['value'] = 'Виправлено в редакторі.'
                family_store.save_information(self.root, data, translations)
                self.refused(self.package, 'differs from the package')
                family_store.save_information(self.root, data, saved)
        self.assertFalse(self.apply()['changed'])

    def test_new_question_without_translations_drops_the_old_ones(self):
        package = copy.deepcopy(self.package)
        package['operations'].append({'op': 'updateReview', 'list': 'issues', 'match': {'id': 'STORY900_Q01'},
                                      'fields': {'question': {'before': 'Czy Ewa zmarła w 1954 czy w 1953 roku?',
                                                              'after': 'Kiedy zmarła Ewa?'}}})
        self.apply(package)
        for lang in family_store.TRANSLATED:
            self.assertNotIn('STORY900_Q01', self.doc(lang)['translation']['issues'], lang)
        self.assertFalse(self.apply(package)['changed'])

    def test_translation_correction_alone_and_follow_up_package(self):
        self.apply()
        fix = {'format': 'familyTree/changes@1', 'id': 'STORY-900-fix', 'date': '2026-01-02', 'source': 'synthetic',
               'operations': [
                   {'op': 'updatePerson', 'id': 'person_0011', 'fields': {}, 'translationChanges': {
                       'ru': {'notes': {'before': 'По семейному преданию у неё было много детей.', 'after': 'Исправлено.'}}}},
                   {'op': 'updateReview', 'list': 'updates', 'match': {'id': 'STORY-900'}, 'fields': {'status': {
                       'before': 'applied locally to Data/ (checkout); not synced to Firestore; not published',
                       'after': 'synced'}}}]}
        result = self.apply(fix)
        self.assertEqual(result['updatedPersonIds'], ['person_0011'])
        self.assertEqual(self.people('ru')['person_0011']['notes'], 'Исправлено.')
        self.assertEqual(self.people()['person_0011']['notes'], 'Według rodzinnego przekazu miała wiele dzieci.')
        updates = {u['id']: u for u in self.review()['updates']}
        self.assertEqual(updates['STORY-900']['status'], 'synced')
        self.assertEqual(updates['STORY-900-fix']['changes']['person_0011']['translation.ru.notes']['after'], 'Исправлено.')
        before = self.files()
        self.assertFalse(self.apply(fix)['changed'])
        self.assertEqual(self.files(), before)
        stale = copy.deepcopy(fix)
        stale['operations'][0]['translationChanges']['ru']['notes'] = {'before': 'Inny tekst.', 'after': 'Ещё раз.'}
        self.refused(stale, 'neither "before" nor "after"')
        both = copy.deepcopy(fix)
        both['operations'][0]['translations'] = {'ru': {'notes': 'Другое.'}}
        self.refused(both, 'both in translations and translationChanges')

    def removal(self, pid, *extra):
        return {'format': 'familyTree/changes@1', 'id': 'STORY-900-fix2', 'date': '2026-01-03', 'source': 'synthetic',
                'operations': [*extra, {'op': 'removePerson', 'id': pid, 'before': self.people()[pid]}]}

    def test_remove_a_duplicate_person(self):
        self.apply()
        package = self.removal('person_0011')
        result = self.apply(package)
        self.assertEqual(result['removedPersonIds'], ['person_0011'])
        self.assertEqual(result['counts']['siblingPairsRemoved'], 3)
        for lang in family_store.LANGUAGES:
            self.assertNotIn('person_0011', {p['id'] for p in self.doc(lang)['people']}, lang)
            self.assertNotIn('person_0011', json.dumps(self.doc(lang), ensure_ascii=False), lang)
        self.assertEqual(self.people()['person_0003']['siblings'], ['person_0004'])
        self.assertEqual(self.people()['person_0009']['siblings'], [])
        review = self.review()
        entry = next(u for u in review['updates'] if u['id'] == 'STORY-900-fix2')
        self.assertEqual(entry['removedPersonIds'], ['person_0011'])
        self.assertEqual(entry['removedRecords'][0]['record']['firstName'], 'Zofia')
        self.assertEqual(entry['removedRecords'][0]['translations']['ru']['values']['firstName'], 'Софья')
        self.assertEqual(entry['changes']['person_0009']['siblings'], {'before': ['person_0011'], 'after': []})
        self.assertNotIn('person_0011', review['renderStatus']['pendingPersonIds'])
        self.assertIn('person_0011', json.dumps(next(u for u in review['updates'] if u['id'] == 'STORY-900')),
                      'history is not rewritten')
        before = self.files()
        self.assertFalse(self.apply(package)['changed'])
        self.assertEqual(self.files(), before)

    def test_remove_is_refused_while_references_remain(self):
        self.apply()
        self.refused(self.removal('person_0010'), 'still referenced by person_0003, relation_0002')
        self.refused(self.removal('person_0012'), 'review.issues')
        package = self.removal('person_0011')
        package['operations'][0]['before'] = dict(package['operations'][0]['before'], notes='Inna.')
        self.refused(package, 'differs from "before"')
        presentation = {'version': 1, 'layout': {'before': [['person_0011', 'person_0004']]}}
        family_store.presentation_path(self.root).write_text(json.dumps(presentation))
        self.refused(self.removal('person_0011'), 'family-presentation.json')

    def test_remove_with_explicit_review_retarget(self):
        self.apply()
        retarget = {'op': 'updateReview', 'list': 'issues', 'match': {'id': 'STORY900_Q01'},
                    'fields': {'personIds': {'before': ['person_0012'], 'after': ['person_0003']}}}
        unlink = {'op': 'updatePerson', 'id': 'person_0003', 'fields': {'Mommy': {'before': 'person_0012', 'after': None}}}
        package = self.removal('person_0012', retarget, unlink)
        self.refused(package, 'relation_0002')

    def test_removed_id_is_never_added_again(self):
        self.apply()
        self.apply(self.removal('person_0011'))
        self.refused(self.package, 'person_0011 was removed by STORY-900-fix2')
        reuse = {'format': 'familyTree/changes@1', 'id': 'STORY-901', 'date': '2026-01-04', 'source': 'synthetic',
                 'operations': [{'op': 'addPerson', 'id': 'person_0011', 'fields': {'firstName': 'Nowa'},
                                 'translations': {'ru': {'firstName': 'Новая'}, 'uk': {'firstName': 'Нова'}}}]}
        self.refused(reuse, 'never added again or reused')

    def test_removed_person_takes_part_in_no_other_operation(self):
        self.apply()
        before = self.people()['person_0011']
        for op in ({'op': 'updatePerson', 'id': 'person_0011', 'fields': {'notes': {'before': before['notes'], 'after': 'X.'}}},
                   {'op': 'siblings', 'personIds': ['person_0011', 'person_0001']},
                   {'op': 'updatePerson', 'id': 'person_0001', 'fields': {'Mommy': {'before': 'person_0002', 'after': 'person_0011'}}}):
            with self.subTest(op=op['op']):
                self.refused(self.removal('person_0011', op), 'which this package removes')
        package = copy.deepcopy(self.package)  # added and removed by the same package
        package['operations'].append({'op': 'removePerson', 'id': 'person_0011', 'before': {'id': 'person_0011'}})
        self.refused(package, 'which this package removes')

    def test_reference_search_respects_id_boundaries(self):
        self.apply()
        review = self.review()
        review['issues'].append({'id': 'Q99', 'status': 'otwarte', 'personIds': [], 'topic': 'Inna osoba person_00110',
                                 'question': 'Pytanie o person_00110?', 'effect': '-'})
        family_store.review_path(self.root).write_text(family_store.dumps(review))
        self.assertTrue(self.apply(self.removal('person_0011'))['changed'])

if __name__ == '__main__':
    unittest.main(verbosity=1)
