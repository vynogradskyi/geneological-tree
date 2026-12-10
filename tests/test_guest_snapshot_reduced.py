"""The reduced guest snapshot (STORY-040): nothing of Details is published. Synthetic data only; needs Pillow.

One synthetic bundle: every field of every person and marriage carries a unique marker, in PL/RU/EN/UK. The site, the manifest,
the ZIP and the offline file are searched for the markers of the removed fields (TC-STORY-040-01), the allow-list is checked
(02, 04), the exact file set (03), the notes with a date (07), the portraits (09) and the hosted CI (12).
"""
import contextlib
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import sys
import tempfile
import unittest
from unittest import mock
from urllib.parse import urlsplit
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
import family_store
import static_snapshot
from readonly_assets import ASSETS, DATA_FILE, MANIFEST

LANGS = ('pl', 'ru', 'en', 'uk')
KEPT = ('KEEPFIRST', 'KEEPLAST', 'KEEPCITY', 'KEEPNOTE', 'KEEPDNOTE')            # markers of the fields the guest card shows
REMOVED_TEXT = ('PATRONYMIC', 'NOTES', 'DEATHPLACE', 'MAIDEN', 'FORMER', 'TITLE', 'OCCUPATION', 'CIRCUMSTANCES',
                'BIRTHREGION', 'BIRTHCOUNTRY', 'QUESTION')
FULL_DATES = ('1931-11-27', '27.11.1931', '1999-12-31', '31.12.1999', '27 listopada', '27 ноября')
REMOVED_KEYS = ('"patronymic"', '"notes"', '"deathPlace"', '"maidenName"', '"formerLastNames"', '"title"', '"occupation"',
                '"deathCircumstances"', '"birthDate"', '"deathDate"', '"startYear"', '"endYear"', '"issues"', '"region"', '"country"')


def marker_records(root, note_of=lambda pid: f'KEEPNOTE_pl_{pid}', shared_photo=True, other=False, translated_note=None, death_note_of=lambda pid: f'KEEPDNOTE_pl_{pid}'):
    """Fill every field of every person and marriage of the synthetic tree with a unique marker, in the four languages."""
    data = family_store.load_data(root)
    pl_values = {}
    tag = 'X' if other else ''  # other=True: the same tree with other values in every removed field
    for number, person in enumerate(data['people']):
        pid = person['id']
        person.update(
            firstName=f'KEEPFIRST_pl_{pid}', lastName=f'KEEPLAST_pl_{pid}', patronymic=f'PATRONYMIC{tag}_pl_{pid}',
            maidenName=f'MAIDEN{tag}_pl_{pid}', formerLastNames=[f'FORMER{tag}_pl_{pid}'], title=f'TITLE{tag}_pl_{pid}',
            occupation=f'OCCUPATION{tag}_pl_{pid}', notes=f'NOTES{tag}_pl_{pid}', deathCircumstances=f'CIRCUMSTANCES{tag}_pl_{pid}',
            birthDate='1931-11-27' if not other else '1931-01-02', deathDate='1999-12-31' if not other else '1999-03-04', birthYear=1931, deathYear=1999, isLiving=False,
            birthDateNote=note_of(pid), deathDateNote=death_note_of(pid),
            birthPlace={'city': f'KEEPCITY_pl_{pid}', 'region': f'BIRTHREGION{tag}_pl_{pid}', 'country': f'BIRTHCOUNTRY{tag}_pl_{pid}'},
            deathPlace={'city': f'DEATHPLACE_pl_{pid}', 'region': f'DEATHPLACEREGION_pl_{pid}', 'country': f'DEATHPLACECOUNTRY_pl_{pid}'})
        person['photo'] = (('photos/shared.png' if number in (1, 2) else f'photos/{pid}.png') if shared_photo and number < 4 else None)
        pl_values[pid] = {k: person[k] for k in family_store.FIELDS}
    for number, marriage in enumerate(data['relationships']):
        marriage.update(startYear=1861 + number + (50 if other else 0), endYear=1871 + number + (50 if other else 0))
    translations = {}
    for lang in family_store.TRANSLATED:
        translations[lang] = {'language': lang, 'issues': {}, 'people': {pid: {
            'source': {k: v for k, v in values.items()},
            'values': {k: (re.sub(r'_pl_', f'_{lang}_', v) if isinstance(v, str) else
                           [re.sub(r'_pl_', f'_{lang}_', x) for x in v] if isinstance(v, list) else
                           {c: re.sub(r'_pl_', f'_{lang}_', t) if isinstance(t, str) else t for c, t in v.items()} if isinstance(v, dict) else v)
                       for k, v in values.items() if k in ('firstName', 'lastName', 'patronymic', 'maidenName', 'formerLastNames', 'title',
                                                            'occupation', 'notes', 'deathCircumstances', 'birthPlace', 'deathPlace',
                                                            'birthDateNote', 'deathDateNote')}}
            for pid, values in pl_values.items()}}
        if translated_note:  # a note of the translation only (the Polish note stays plain)
            for pid, entry in translations[lang]['people'].items():
                entry['values']['birthDateNote'] = translated_note(lang, pid) or entry['values']['birthDateNote']
    return data, translations


def write_root(root, **options):
    """A build root with the marker records, portraits and the code assets (like tests/test_snapshot_source.py)."""
    from PIL import Image
    root = Path(root)
    shutil.copytree(ROOT / 'tests/fixtures/e2e/Data', root / 'Data')
    shutil.copyfile(family_store.schema_path(ROOT), family_store.schema_path(root))
    review = json.loads(family_store.review_path(root).read_text())
    review['isExample'] = False
    review['issues'] = [{'id': 'issue_0001', 'personId': 'person_0001', 'status': 'otwarte', 'question': 'QUESTION_pl_0001'}]
    family_store.review_path(root).write_text(family_store.dumps(review))
    data, translations = marker_records(root, **options)
    for lang, document in family_store.information_documents(data, translations).items():
        family_store.information_path(root, lang).write_text(family_store.dumps(document))
    (root / 'Data/Photos').mkdir(exist_ok=True)
    for number, name in enumerate(('shared', 'person_0001', 'person_0004')):
        image = Image.new('RGB', (30, 40), (120 + number * 40, 90, 60))
        image.save(root / f'Data/Photos/{name}.png')
    shutil.copyfile(ROOT / 'index.html', root / 'index.html')
    for asset in ASSETS:
        (root / asset).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / asset, root / asset)


def files_of(folder):
    return {p.relative_to(folder).as_posix(): p.read_bytes() for p in sorted(Path(folder).rglob('*')) if p.is_file()}


class Bundle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        (ROOT / 'tmp').mkdir(exist_ok=True)
        cls.temp = tempfile.TemporaryDirectory(dir=ROOT / 'tmp')
        cls.root = Path(cls.temp.name)
        write_root(cls.root)
        from build_readonly import build_readonly
        cls.site, cls.archive, cls.payload = build_readonly(cls.root)
        cls.files = files_of(cls.site)

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def texts(self):
        """Every searchable text of the output: site files, the manifest, the files inside the ZIP, the data URIs decoded."""
        for name, content in self.files.items():
            if not name.startswith('web/vendor') and name.endswith(('.json', '.js')) and (name.startswith(('data/', 'web/family-data')) or name == MANIFEST):
                yield name, content.decode()
        with zipfile.ZipFile(self.archive) as zipped:
            for name in zipped.namelist():
                if name.startswith('data/') or name in (MANIFEST, DATA_FILE):
                    yield 'zip:' + name, zipped.read(name).decode()

    def view(self, name):
        return json.loads(self.files[name])


class RemovedFieldsTest(Bundle):
    def test_TC_STORY_040_01_no_marker_of_a_removed_field_is_published(self):
        seen = 0
        for name, text in self.texts():
            seen += 1
            for marker in (*REMOVED_TEXT, *FULL_DATES, *REMOVED_KEYS, 'DEATHPLACE'):
                self.assertNotIn(marker, text, f'{name}: {marker}')
        self.assertGreater(seen, 12)  # the views, the offline file, the manifest and their copies in the ZIP
        # The ZIP holds exactly the site (no other file, nothing under data/ that the site does not have).
        with zipfile.ZipFile(self.archive) as zipped:
            self.assertEqual(sorted(zipped.namelist()), sorted(self.files))
        # The kept markers are only where the allow-list puts them (the cards of the four languages and the offline file).
        for lang in LANGS:
            cards = self.view(f'data/view/people.{lang}.json')['people']
            for pid, person in cards.items():
                self.assertEqual(person['firstName'], f'KEEPFIRST_{lang}_{pid}')
                self.assertEqual(person['lastName'], f'KEEPLAST_{lang}_{pid}')
                self.assertEqual(person['birthPlace'], {'city': f'KEEPCITY_{lang}_{pid}'})
                self.assertEqual(person['birthDateNote'], f'KEEPNOTE_{lang}_{pid}')
                self.assertEqual(person['deathDateNote'], f'KEEPDNOTE_{lang}_{pid}')
        for name, content in self.files.items():
            if name.startswith('web/') and not name.startswith('web/family-data') or name in ('index.html', MANIFEST):
                for marker in KEPT:
                    self.assertNotIn(marker.encode(), content, name)
        # Details and the old data are not anywhere on disk or in the ZIP
        self.assertFalse([n for n in self.files if n.startswith(('data/view/details', 'data/tree')) or re.match(r'photos/(?!thumb/)', n)])

    def test_TC_STORY_040_01_the_full_payload_is_never_written_but_stays_in_memory(self):
        self.assertIn('notes', self.payload['data']['people'][0])  # the owner's copy (Firestore export, Data/) is complete
        offline = static_snapshot.read_guest_data_js(self.files[DATA_FILE])
        self.assertEqual(set(offline), {'meta', 'tree', 'people', 'thumbs'})
        self.assertNotIn('signIn', offline['meta']['family'])

    def test_TC_STORY_040_04_keys_of_every_view(self):
        tree = self.view('data/view/tree.json')
        self.assertEqual({k for p in tree['people'].values() for k in p}, {'Mommy', 'Daddy', 'siblings', 'hasPortrait'})
        self.assertTrue(tree['relationships'])
        for marriage in tree['relationships']:
            self.assertEqual(set(marriage), {'id', 'type', 'personIds', 'status', 'previousRelationshipId'})
        allowed = {'id', 'firstName', 'lastName', 'birthYear', 'deathYear', 'isLiving', 'birthDateNote', 'deathDateNote', 'birthPlace', 'translation'}
        for lang in LANGS:
            for person in self.view(f'data/view/people.{lang}.json')['people'].values():
                self.assertLessEqual(set(person), allowed)
                self.assertEqual(set(person['birthPlace']), {'city'})
                self.assertIn('id', person)
                if lang == 'pl':
                    self.assertNotIn('translation', person)
                else:
                    hint = person['translation']
                    self.assertLessEqual(set(hint['pl']), {'firstName', 'lastName', 'birthDateNote', 'deathDateNote', 'birthPlace'})
                    self.assertLessEqual(set(hint['stale']) | set(hint['missing']), {'firstName', 'lastName', 'birthDateNote', 'deathDateNote', 'birthPlace'})
                    self.assertEqual(set(hint['pl'].get('birthPlace', {'city': 0})), {'city'})
                self.assertTrue(all(v not in (None, '', [], {}) for v in person.values()))
        offline = static_snapshot.read_guest_data_js(self.files[DATA_FILE])
        self.assertEqual(offline['tree'], tree)
        for lang in LANGS:
            self.assertEqual(offline['people'][lang], self.view(f'data/view/people.{lang}.json'))
        meta = self.view('data/view/meta.json')
        self.assertEqual(set(meta), set(static_snapshot.META_KEYS))
        self.assertEqual({k for p in meta['portraits'].values() for k in p}, {'thumb', 'width', 'height'})

    def test_TC_STORY_040_03_exact_file_set_with_and_without_sign_in(self):
        manifest = json.loads(self.files[MANIFEST])
        self.assertEqual(manifest['version'], 4)
        names = {'web/family-data.js', 'data/view/meta.json', 'data/view/tree.json',
                 *(f'data/view/people.{lang}.json' for lang in LANGS)} | {p['thumb'] for p in self.view('data/view/meta.json')['portraits'].values()}
        self.assertEqual(set(manifest['files']), names)
        self.assertNotIn('data/view/config.json', self.files)  # sign-in off: no config
        data_files = {n for n in self.files if n.startswith(('data/', 'photos/'))} | {DATA_FILE}
        self.assertEqual(data_files, names)
        for name, digest in manifest['files'].items():
            self.assertEqual(hashlib.sha256(self.files[name]).hexdigest(), digest)
        # sign-in on: one more file, announced by meta.family.signIn
        import family_mock
        with tempfile.TemporaryDirectory(dir=ROOT / 'tmp') as other:
            write_root(other)
            path = Path(other) / static_snapshot.WEB_CONFIG
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({'apiKey': 'k', 'authDomain': 'd.example', 'projectId': 'demo', 'appId': 'a', 'apiBase': 'https://api.example'}))
            from build_readonly import build_readonly
            site, archive, _ = build_readonly(other)
            signed = files_of(site)
            self.assertEqual({n for n in signed if n.startswith('data/')} - {n for n in self.files if n.startswith('data/')}, {'data/view/config.json'})
            self.assertTrue(json.loads(signed['data/view/meta.json'])['family']['signIn'])
            self.assertEqual(signed[DATA_FILE], self.files[DATA_FILE])  # the package has no sign-in either way

    def test_TC_STORY_040_09_one_thumbnail_per_distinct_portrait_and_no_originals(self):
        meta = self.view('data/view/meta.json')
        tree = self.view('data/view/tree.json')
        self.assertEqual(set(meta['portraits']), {pid for pid, p in tree['people'].items() if p['hasPortrait']})
        self.assertEqual(len(meta['portraits']), 4)
        shared = [meta['portraits'][pid]['thumb'] for pid in ('person_0002', 'person_0003') if pid in meta['portraits']]
        thumbs = [p['thumb'] for p in meta['portraits'].values()]
        self.assertEqual(len(set(thumbs)), 3, 'two people share one portrait file: one thumbnail')
        self.assertEqual(len(shared), 2)
        self.assertEqual(shared[0], shared[1])
        under_photos = [n for n in self.files if n.startswith('photos/')]
        self.assertEqual(sorted(under_photos), sorted(set(thumbs)))
        self.assertEqual(len({self.files[n] for n in under_photos}), len(under_photos))
        self.assertFalse(any(n.startswith('photos/') and not n.startswith('photos/thumb/') for n in self.files))


class AllowListTest(Bundle):
    def test_TC_STORY_040_02_a_removed_or_unknown_field_fails_the_build_and_writes_nothing(self):
        from build_readonly import build_snapshot
        output = self.root / 'output/hosting'
        before = sorted(p.name for p in output.iterdir())
        original = static_snapshot.reduce_people

        def leaking(extra):
            def reduce(view):
                result = original(view)
                for person in result['people'].values():
                    person.update(extra)
                return result
            return reduce
        for extra, field in (({'notes': 'x'}, 'notes'), ({'astrology': 'x'}, 'astrology'), ({'birthDate': '1931-11-27'}, 'birthDate')):
            with mock.patch.object(static_snapshot, 'reduce_people', leaking(extra)):
                with self.assertRaisesRegex(ValueError, f'people.pl.json people.person_0001.*{field}'):
                    build_snapshot(self.root)
            self.assertEqual(sorted(p.name for p in output.iterdir()), before, 'nothing is written when the check fails')

    def test_TC_STORY_040_02_the_checker_refuses_each_kind_of_leak_in_any_file(self):
        base = {n: c for n, c in self.files.items() if n.startswith(('data/', 'photos/')) or n == DATA_FILE}

        def changed(name, edit):
            files = dict(base)
            value = json.loads(files[name])
            edit(value)
            files[name] = static_snapshot.dumps(value)
            if name != static_snapshot.DATA_FILE:
                files[DATA_FILE] = static_snapshot.guest_data_js(files).encode()
            return files
        static_snapshot.verify_files(base)
        leaks = {
            'data/view/tree.json': [lambda t: t.update(treeId={'x': 1}), lambda t: t.update(personOrder=[{'x': 1}]), lambda t: t.update(languages='pl'),
                                    lambda t: t['people']['person_0001'].update(hasPortrait='yes'),
                                    lambda t: t['relationships'][0].update(status={'x': 1}),
                                    lambda t: t['people']['person_0001'].update(notes='x'), lambda t: t['relationships'][0].update(startYear=1861),
                                    lambda t: t.update(issues=[])],
            'data/view/people.ru.json': [lambda c: c['people']['person_0001'].update(deathPlace={'city': 'x'}),
                                         lambda c: c['people']['person_0001']['birthPlace'].update(region='x'),
                                         lambda c: c['people']['person_0001']['translation']['pl'].update(notes='x'),
                                         lambda c: c['people']['person_0001']['translation']['missing'].append('notes'),
                                         lambda c: c['people']['person_0001'].update(birthDate='1931-11-27'),
                                         lambda c: c['people']['person_0001'].update(lastName=''),
                                         lambda c: c['people']['person_0001']['birthPlace'].update(city={'city': 'x', 'region': 'y'}),
                                         lambda c: c['people']['person_0001'].update(birthYear='1931'),
                                         lambda c: c['people']['person_0001'].update(isLiving='no'),
                                         lambda c: c['people']['person_0001'].update(firstName=['x'])],
            'data/view/meta.json': [lambda m: m['portraits']['person_0001'].update(original='photos/x.png'), lambda m: m.update(issues=[]),
                                    lambda m: m['credits'][0].update(secret='x') if m['credits'] else m['credits'].append({'secret': 'x'}),
                                    lambda m: m['presentation'].update(notes='x'),
                                    lambda m: m.update(updatedOn={'nested': 'x'}),
                                    lambda m: m['family'].update(people={'x': 1}),
                                    lambda m: m['family'].update(treeId=['x']),
                                    lambda m: m['presentation'].update(layout={'before': [], 'notes': 'x'}),
                                    lambda m: m['presentation'].update(colors={'person_0001': 'red'})],
        }
        for name, edits in leaks.items():
            for number, edit in enumerate(edits):
                with self.assertRaises(static_snapshot.GuestSnapshotError, msg=f'{name} #{number}'):
                    static_snapshot.verify_files(changed(name, edit))
        extra = dict(base, **{'data/view/details/pl/person_0001.json': b'{}'})
        with self.assertRaisesRegex(static_snapshot.GuestSnapshotError, 'exact file set'):
            static_snapshot.verify_files(extra)
        missing = {k: v for k, v in base.items() if k != 'data/view/people.en.json'}
        with self.assertRaisesRegex(static_snapshot.GuestSnapshotError, 'exact file set'):
            static_snapshot.verify_files(missing)
        offline = dict(base)
        offline[DATA_FILE] = base[DATA_FILE].replace(b'KEEPFIRST_pl_person_0001', b'KEEPFIRST_pl_changed')
        with self.assertRaisesRegex(static_snapshot.GuestSnapshotError, 'does not equal'):
            static_snapshot.verify_files(offline)

    def test_TC_STORY_040_05_the_guest_views_do_not_depend_on_the_removed_fields(self):
        """Other values in every removed field build the same guest views (so no layout input is a removed field)."""
        with tempfile.TemporaryDirectory(dir=ROOT / 'tmp') as other:
            write_root(other, other=True)
            from build_readonly import build_readonly
            site, _, _ = build_readonly(other)
            changed = files_of(site)
        for name in ('data/view/tree.json', *(f'data/view/people.{lang}.json' for lang in LANGS), 'data/view/meta.json'):
            a, b = json.loads(self.files[name]), json.loads(changed[name])
            for value in (a, b):
                for key in ('version', 'sourceVersion', 'treeVersion', 'documentsVersion', 'updatedOn'):
                    value.pop(key, None)
            self.assertEqual(a, b, name)


class DateNoteTest(unittest.TestCase):
    def build(self, note_of):
        with tempfile.TemporaryDirectory(dir=ROOT / 'tmp') as directory:
            write_root(directory, note_of=note_of)
            output = Path(directory) / 'output/hosting'
            from build_readonly import build_readonly
            try:
                return build_readonly(directory)[0], None, output
            except static_snapshot.GuestSnapshotError as error:
                return None, error, output

    def test_TC_STORY_040_07_plain_note_passes_and_a_note_with_a_date_stops_the_build(self):
        plain = ('circa', 'około', 'приблизительно', 'приблизно', '1920/1921', '1920/21', 'ok. 1920', 'before 1920', 'przed 1917',
                 '1936 lub 1937', 'prawdopodobnie 1914', 'ok. 1850, 10 lat młodsza od siostry', 'koniec lat 80. XIX w.', 'pocz. lat 50. XX w.',
                 'XIX wiek, według rodzinnego wspomnienia', 'zima', 'lato 1944', 'po 1945', 'brother Jan', 'Marcin', 'czerwony', '1950s',
                 'ca 1920, 3 years older', 'около 1920–1925', 'начало 60-х')
        for note in plain:
            self.assertFalse(static_snapshot.note_has_date(note), note)
        with tempfile.TemporaryDirectory(dir=ROOT / 'tmp') as directory:
            write_root(directory, note_of=lambda pid: 'circa')
            from build_readonly import build_readonly
            site = build_readonly(directory)[0]
            self.assertEqual(json.loads((site / 'data/view/people.pl.json').read_text())['people']['person_0001']['birthDateNote'], 'circa')

    # Notes with a day, a month or a full date, in different formats and the four languages: (note, language, public text, outcome).
    TRIMMED = (
        ('12.03.1920', 'pl', '1920', 'trimmed'), ('ok. 12 marca 1920', 'pl', 'ok. 1920', 'trimmed'), ('dnia 3 lipca 1911, prawdopodobnie', 'pl', '1911, prawdopodobnie', 'trimmed'),
        ('15.VI.1920', 'pl', '1920', 'trimmed'), ('lip. 1920', 'pl', '1920', 'trimmed'), ('w marcu 1920', 'pl', '1920', 'trimmed'), ('1920.03', 'pl', '1920', 'trimmed'),
        ('1920-03-12', 'en', '1920', 'trimmed'), ('about 1920-03-12', 'en', 'about 1920', 'trimmed'), ('March 12, 1920', 'en', '1920', 'trimmed'),
        ('12th March 1920', 'en', '1920', 'trimmed'), ('12/03/1920', 'en', '1920', 'trimmed'), ('3/1920', 'en', '1920', 'trimmed'),
        ('около 12 марта 1920', 'ru', 'около 1920', 'trimmed'), ('15 июня 1920 года', 'ru', '1920 года', 'trimmed'), ('12 янв. 1920', 'ru', '1920', 'trimmed'),
        ('12 серпня 1920', 'uk', '1920', 'trimmed'), ('у березні 1920', 'uk', '1920', 'trimmed'), ('przed marcem 1920', 'pl', 'przed 1920', 'trimmed'), ('ok. 1920 (marzec)', 'pl', 'ok. 1920', 'trimmed'), ('12th of March 1920', 'en', '1920', 'trimmed'), ('12.03.1920–15.03.1920', 'pl', '1920', 'trimmed'), ('1 3 1920', 'uk', '1920', 'trimmed'),
        ('13.09.1954 lub 13.09.1953', 'pl', '1954 lub 1953', 'trimmed'), ('12.03.1920 lub 13.03.1920', 'pl', '1920', 'trimmed'),
    )
    DROPPED = (('1920 (VI)', 'pl', 'około'), ('с мартом', 'ru', 'около'), ('12 marca', 'pl', 'około'), ('akt nr 12', 'pl', 'około'), ('3-4', 'pl', 'około'), ('в сентябре', 'ru', 'около'), ('у жовтні', 'uk', 'близько'),
               ('born in March', 'en', 'circa'), ('12 числа', 'ru', 'около'), ('dnia 12', 'pl', 'około'), ('12-го', 'ru', 'около'))
    KEPT = ('circa', 'ok. 1920', 'przed 1917', '19th century, according to family recollection; exact year unknown.', 'XIX wiek', 'koniec lat 90. XX w.',
            '1936 lub 1937', 'около 1920–1925', 'ca 1920, 3 years older')

    def test_TC_STORY_040_07_a_note_with_a_date_is_trimmed_to_the_year_never_stops_the_build(self):
        for note, lang, public, outcome in self.TRIMMED:
            self.assertEqual(static_snapshot.sanitize_note(note, lang), (public, outcome), note)
            self.assertFalse(static_snapshot.note_has_date(public), note)
        for note, lang, public in self.DROPPED:
            self.assertEqual(static_snapshot.sanitize_note(note, lang), (public, 'dropped'), note)  # the "circa" word keeps the mark "~"
        for note in self.KEPT:
            self.assertEqual(static_snapshot.sanitize_note(note, 'pl'), (note, None), note)
        self.assertEqual(static_snapshot.sanitize_note(None, 'pl'), (None, None))
        self.assertEqual(static_snapshot.sanitize_note('', 'pl'), ('', None))

    def test_TC_STORY_040_07_the_built_snapshot_holds_the_years_only_in_four_languages_and_the_database_keeps_the_notes(self):
        notes = {'person_0001': ('12.03.1920', '12 марта 1920', 'March 12, 1920', '12 серпня 1920'), 'person_0002': ('12 marca', '12 числа', 'March', 'у жовтні'),
                 'person_0003': ('plain circa', 'ok. 1920', 'about 1920', 'близько 1920')}
        index = {'pl': 0, 'ru': 1, 'en': 2, 'uk': 3}
        with tempfile.TemporaryDirectory(dir=ROOT / 'tmp') as directory:
            write_root(directory, note_of=lambda pid: notes.get(pid, ('circa',) * 4)[0], death_note_of=lambda pid: '13.09.1954 lub 13.09.1953' if pid == 'person_0004' else 'circa',
                       translated_note=lambda lang, pid: notes.get(pid, (None,) * 4)[index[lang]])
            from build_readonly import build_readonly
            log = io.StringIO()
            with contextlib.redirect_stdout(log):
                site, _, _ = build_readonly(directory)  # it does not raise
            text = log.getvalue()
            self.assertRegex(text, r'Year notes in the public snapshot: \d+ trimmed \(person_0001 birthDateNote')
            self.assertIn('dropped (person_0002 birthDateNote', text)
            for fragment in ('12.03', 'марта', 'March', 'marca', 'числа', 'жовтні', 'серпня', 'ok. 1920', '13.09'):
                self.assertNotIn(fragment, text)  # the log names person IDs and counts, never the text of a note
            public = {lang: json.loads((site / f'data/view/people.{lang}.json').read_text())['people'] for lang in LANGS}
            for lang, people in public.items():
                for pid, person in people.items():
                    for holder in (person, person.get('translation', {}).get('pl', {})):
                        for field in ('birthDateNote', 'deathDateNote'):
                            self.assertFalse(static_snapshot.note_has_date(holder.get(field)), f'{lang} {pid} {field}')
            self.assertEqual(public['pl']['person_0001']['birthDateNote'], '1920')
            self.assertEqual(public['ru']['person_0001']['birthDateNote'], '1920')
            self.assertEqual(public['en']['person_0001']['birthDateNote'], '1920')
            self.assertEqual(public['uk']['person_0001']['birthDateNote'], '1920')
            self.assertEqual(public['pl']['person_0002']['birthDateNote'], 'około')  # cannot be reduced: the mark stays, the date does not
            self.assertEqual(public['uk']['person_0002']['birthDateNote'], 'близько')
            self.assertEqual(public['pl']['person_0003']['birthDateNote'], 'plain circa')  # plain notes stay as they are
            self.assertEqual(public['uk']['person_0003']['birthDateNote'], 'близько 1920')
            self.assertEqual(public['pl']['person_0004']['deathDateNote'], '1954 lub 1953')
            blob = (site / 'web/family-data.js').read_text() + ''.join((site / f'data/view/people.{lang}.json').read_text() for lang in LANGS)
            for fragment in ('12.03', 'марта', 'March 12', '13.09', '12 серп'):
                self.assertNotIn(fragment, blob)  # the offline package holds no day or month either
            self.assertIn('person_0001', blob)
            # the database keeps the full notes: the records are untouched
            record = next(p for p in family_store.load_data(directory)['people'] if p['id'] == 'person_0001')
            self.assertEqual(record['birthDateNote'], '12.03.1920')
            self.assertEqual(next(p for p in family_store.load_data(directory)['people'] if p['id'] == 'person_0004')['deathDateNote'], '13.09.1954 lub 13.09.1953')

    def test_TC_STORY_040_07_the_verified_snapshot_still_passes_the_hosted_check(self):
        with tempfile.TemporaryDirectory(dir=ROOT / 'tmp') as directory:
            write_root(directory, note_of=lambda pid: '12.03.1920')
            from build_readonly import build_readonly
            with contextlib.redirect_stdout(io.StringIO()):
                site, _, _ = build_readonly(directory)
            self.assertEqual(json.loads((site / 'data/view/people.pl.json').read_text())['people']['person_0001']['birthDateNote'], '1920')


class HostedGuestSnapshotV4Test(Bundle):
    """TC-STORY-040-12: the CI of the hosted site accepts the reduced manifest (version 4) next to versions 2 and 3."""

    def setUp(self):
        from build_hosted import build_hosted
        self.build_hosted = build_hosted
        self.temp_site = tempfile.TemporaryDirectory(dir=ROOT / 'tmp')
        self.work = Path(self.temp_site.name)
        shutil.copyfile(ROOT / 'index.html', self.work / 'index.html')
        for asset in ASSETS:
            (self.work / asset).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / asset, self.work / asset)
        self.manifest = json.loads(self.files[MANIFEST])
        self.changed = {}

    def tearDown(self):
        self.temp_site.cleanup()

    def fetch(self, url):
        path = urlsplit(url).path.lstrip('/')
        if path == MANIFEST:
            return json.dumps(self.manifest).encode()
        return self.changed.get(path, self.files.get(path))

    def build(self):
        return self.build_hosted('https://synthetic.web.app', self.work / 'output/site', self.work, self.fetch)

    def serve(self, name, raw):
        self.changed[name] = raw
        self.manifest['files'][name] = hashlib.sha256(raw).hexdigest()

    def test_version_4_is_built_and_every_file_is_byte_identical(self):
        people, thumbs = self.build()
        self.assertEqual((people, thumbs), (12, 4))
        for name in self.manifest['files']:
            self.assertEqual((self.work / 'output/site' / name).read_bytes(), self.files[name], name)
        built = {p.relative_to(self.work / 'output/site').as_posix() for p in (self.work / 'output/site').rglob('*') if p.is_file()}
        self.assertFalse([n for n in built if n.startswith(('data/view/details', 'data/tree')) or re.match(r'photos/(?!thumb/)', n)])
        self.assertEqual(self.build(), (12, 4))

    def test_unknown_version_a_leftover_file_a_wrong_hash_and_an_extra_file_stop_the_build(self):
        self.manifest['version'] = 5
        with self.assertRaisesRegex(ValueError, 'No supported'):
            self.build()
        self.manifest['version'] = 4
        for name in ('data/view/details/pl/person_0001.json', 'data/tree.json', 'data/tree.pl.json', 'photos/person_0001.png',
                     'photos/other.png', 'data/view/other.json'):
            manifest = json.loads(json.dumps(self.manifest))
            self.manifest['files'][name] = 'a' * 64
            with self.assertRaisesRegex(ValueError, 'Unexpected path', msg=name):
                self.build()
            self.manifest = manifest
        self.changed['data/view/people.pl.json'] = b'different'
        with self.assertRaisesRegex(ValueError, 'checksum'):
            self.build()
        self.changed = {}
        # a file of the right name that is not in the allow-list (checksum matches, content is not allowed)
        leaking = json.loads(self.files['data/view/people.pl.json'])
        leaking['people']['person_0001']['notes'] = 'leak'
        self.serve('data/view/people.pl.json', static_snapshot.dumps(leaking))
        with self.assertRaisesRegex(ValueError, 'notes'):
            self.build()
        self.changed, self.manifest = {}, json.loads(self.files[MANIFEST])
        del self.manifest['files']['data/view/people.uk.json']
        with self.assertRaisesRegex(ValueError, 'exact file set'):
            self.build()
        self.manifest = json.loads(self.files[MANIFEST])
        self.build()  # nothing stayed behind

    def test_version_4_needs_neither_the_full_offline_payload_nor_tree_json_nor_details(self):
        self.assertTrue(all(not n.startswith(('data/tree', 'data/view/details')) for n in self.manifest['files']))
        self.build()
        offline = json.loads(self.files[DATA_FILE].decode().removeprefix('window.GENEALOGY_GUEST = ').removesuffix(';\n'))
        self.assertNotIn('data', offline)  # no window.GENEALOGY payload: no people records, no layout, no translations

    def test_an_example_or_inconsistent_snapshot_with_valid_hashes_is_refused(self):
        def rebuild(edit, name='data/view/meta.json'):
            self.changed, self.manifest = {}, json.loads(self.files[MANIFEST])
            value = json.loads(self.files[name])
            edit(value)
            files = dict(self.files)
            files[name] = static_snapshot.dumps(value)
            files[DATA_FILE] = static_snapshot.guest_data_js(files).encode()
            self.serve(name, files[name])
            self.serve(DATA_FILE, files[DATA_FILE])
        for name, edit in (('data/view/meta.json', lambda m: m.update(isExample=True)),
                           ('data/view/meta.json', lambda m: m['family'].update(people=99)),
                           ('data/view/meta.json', lambda m: m['portraits'].pop('person_0001')),
                           ('data/view/meta.json', lambda m: m['portraits']['person_0001'].update(width=1)),
                           ('data/view/tree.json', lambda t: t['personOrder'].pop()),
                           ('data/view/people.ru.json', lambda c: c['people'].pop('person_0002')),
                           ('data/view/people.ru.json', lambda c: c.update(version='nothex'))):
            rebuild(edit, name)
            with self.assertRaises(ValueError, msg=name):
                self.build()


if __name__ == '__main__':
    (ROOT / 'tmp').mkdir(exist_ok=True)
    unittest.main()
