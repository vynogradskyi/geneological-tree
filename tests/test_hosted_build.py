"""Synthetic-only checks for preserving hosted photos across code deployments."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
import re
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from build_hosted import build_hosted
from readonly_assets import DATA_FILE, MANIFEST


# The only files of the site that may name the Firebase hosts: they hold the code of the sign-in and of the family mode.
FAMILY_CODE = {'web/family-source.js', 'web/family-session.js', 'web/vendor/firebase-auth.js', 'web/vendor/firebase-README.md'}


class HostedBuildTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / 'tmp')
        self.root = Path(self.temp.name)
        self.output = self.root / 'output/site'
        self.photo = 'photos/synthetic.jpg'
        payload = {'data': {'people': [{'id': 'test_1', 'photo': self.photo}]},
                   'nodes': {'test_1': {'x': 1}}, 'isExample': False}
        self.files = {
            DATA_FILE: ('window.GENEALOGY = ' + json.dumps(payload) + ';\n').encode(),
            'data/tree.json': json.dumps(payload).encode(),
            **{f'data/tree.{lang}.json': json.dumps({'language': lang, 'people': {}, 'issues': {}}).encode()
               for lang in ('pl', 'ru', 'en', 'uk')},
            self.photo: b'synthetic test media - not a real family photo',
        }
        self.manifest = {'version': 2, 'files': {
            name: hashlib.sha256(content).hexdigest() for name, content in self.files.items()}}
        # Copy source assets only, never local family data.
        import shutil
        shutil.copyfile(ROOT / 'index.html', self.root / 'index.html')
        from readonly_assets import ASSETS
        for asset in ASSETS:
            path = self.root / asset
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / asset, path)

    def tearDown(self):
        self.temp.cleanup()

    def fetch(self, url):
        path = urlsplit(url).path.lstrip('/')
        return json.dumps(self.manifest).encode() if path == MANIFEST else self.files[path]

    def build(self):
        return build_hosted('https://synthetic.web.app', self.output, self.root, self.fetch)

    def test_preserves_data_and_media_as_read_only_viewer(self):
        self.assertEqual(self.build(), (1, 1))
        for name, content in self.files.items():
            self.assertEqual((self.output / name).read_bytes(), content)
        self.assertEqual(json.loads((self.output / MANIFEST).read_text()), self.manifest)
        html = (self.output / 'index.html').read_text()
        self.assertNotIn('family-login', html)
        self.assertNotIn('toggle-card-drag', html)
        self.assertFalse((self.output / 'web/family-users.json').exists())
        self.assertIn('id="download-pdf"', html)
        self.assertEqual(self.build(), (1, 1))

    def test_TC_STORY_023_04_portraits_stay_on_hosting_without_storage_hosts(self):
        self.build()
        self.assertEqual((self.output / self.photo).read_bytes(), self.files[self.photo])
        self.assertTrue(self.photo.startswith('photos/'))  # a path on the site itself, never an absolute Storage URL
        forbidden = ('storage.googleapis.com', 'firebasestorage', 'appspot.com')
        for path in self.output.rglob('*'):
            if path.is_file() and path.suffix in ('.html', '.js', '.json', '.css', '.md'):
                text = path.read_text(errors='ignore')
                if path.relative_to(self.output).as_posix() in FAMILY_CODE:  # STORY-027: the code of the family mode names the hosts, never an object
                    self.assertIsNone(re.search(r'apps/familyTree/photos/[0-9a-f]{64}|firebaseStorageDownloadTokens|[?&]token=', text), path.name)
                    continue
                for host in forbidden:
                    self.assertNotIn(host, text, f'{host} in {path.relative_to(self.output)}')
        self.assertNotIn('storage', (ROOT / 'firebase.json').read_text().lower())  # Hosting only: no Storage deploy target

    def test_TC_STORY_030_test_hooks_are_never_defined_by_the_site(self):
        """The page shows its account state only to an object the browser tests define (tests/family_mock.py); the built
        site itself never creates it, so the published page exposes nothing (STORY-030, criterion 9)."""
        self.build()
        # The one allowed mention: app.js reads the object once and only fills a plain object (not a DOM element).
        allowed = 'const hooks=window.GENEALOGY_TEST_HOOKS;'
        users = []
        for path in self.output.rglob('*'):
            if not path.is_file():
                continue
            text = path.read_bytes().decode('utf-8', errors='ignore')
            name = path.relative_to(self.output).as_posix()
            if name == 'web/app.js':
                self.assertEqual(text.count(allowed), 1)
                self.assertIn('!(hooks instanceof Node)', text)
                text = text.replace(allowed, '')
            if re.search(r'GENEALOGY_TEST_HOOKS', text, re.IGNORECASE):
                users.append(name)  # any other mention in any published file: an assignment, a read, an id, a string
        self.assertEqual(users, [])

    def test_TC_STORY_039_09_guest_view_assets_are_published_and_small(self):
        """Every file the guest view CSS names is in the built site; images and fonts together are at most 3 MB; the classic-guest flag of the tests is read once by app.js and defined nowhere."""
        self.build()
        css = (self.output / 'web/guest-view.css').read_text()
        files = sorted({m for m in re.findall(r'url\(["\']?([^)"\']+)', css) if not m.startswith('data:')})
        self.assertTrue(files)
        total = 0
        for name in files:
            path = self.output / 'web' / name
            self.assertTrue(path.is_file(), name)
            total += path.stat().st_size
        for font in (self.output / 'web/fonts').glob('*.woff2'):
            total += font.stat().st_size
        self.assertTrue((self.output / 'web/fonts/OFL.txt').is_file())
        self.assertLessEqual(total, 3 * 1024 * 1024)
        self.assertNotRegex(css, r'https?://')
        users = [path.relative_to(self.output).as_posix() for path in self.output.rglob('*')
                 if path.is_file() and b'GENEALOGY_CLASSIC_GUEST' in path.read_bytes()]
        self.assertEqual(users, ['web/app.js'])
        self.assertEqual((self.output / 'web/app.js').read_text().count('GENEALOGY_CLASSIC_GUEST'), 1)

    def test_rejects_unsupported_manifest_and_inconsistent_json(self):
        self.manifest['version'] = 1
        with self.assertRaisesRegex(ValueError, 'No supported'):
            self.build()
        self.manifest['version'] = 2
        altered=json.loads(self.files['data/tree.json'])
        altered['data']['people'][0]['photo']=None
        self.files['data/tree.json']=json.dumps(altered).encode()
        self.manifest['files']['data/tree.json']=hashlib.sha256(self.files['data/tree.json']).hexdigest()
        with self.assertRaisesRegex(ValueError,'does not match'):
            self.build()

    def test_changed_or_missing_media_keeps_previous_build(self):
        self.build()
        previous = (self.output / self.photo).read_bytes()
        self.files[self.photo] = b'different media'
        with self.assertRaisesRegex(ValueError, 'checksum'):
            self.build()
        self.assertEqual((self.output / self.photo).read_bytes(), previous)
        del self.files[self.photo]
        with self.assertRaises(KeyError):
            self.build()
        self.assertEqual((self.output / self.photo).read_bytes(), previous)

    def test_rejects_path_traversal_and_extra_files(self):
        for path in ('../secret', 'photos/../../secret.jpg', 'web/editor.js', '/photos/test.jpg'):
            with self.subTest(path=path):
                original = copy.deepcopy(self.manifest)
                self.manifest['files'][path] = 'a' * 64
                with self.assertRaisesRegex(ValueError, 'Unexpected path'):
                    self.build()
                self.manifest = original

    def test_manifest_must_cover_exact_photo_set(self):
        del self.manifest['files'][self.photo]
        with self.assertRaisesRegex(ValueError, 'does not match'):
            self.build()

    def test_rejects_wrong_source_or_output(self):
        for source in ('http://synthetic.web.app', 'https://user:secret@synthetic.web.app', 'https://synthetic.web.app/path'):
            with self.assertRaises(ValueError):
                build_hosted(source, self.output, self.root, self.fetch)
        with self.assertRaises(ValueError):
            build_hosted('https://synthetic.web.app', self.root / 'web', self.root, self.fetch)


class HostedGuestSnapshotTest(unittest.TestCase):
    """STORY-021 (criterion 8, TC-STORY-021-08): the manifest of format 3 carries the guest snapshot; every file is checked.
    Format 3 is what the live site had before STORY-040: the CI must still build with it (TC-STORY-040-12), see tests/legacy_v3.py."""

    @classmethod
    def setUpClass(cls):
        sys.path.insert(0, str(ROOT / 'tests'))
        from e2e_site import build_site
        from readonly_assets import write_manifest
        cls.source = tempfile.TemporaryDirectory(dir=ROOT / 'tmp')
        site = Path(cls.source.name)
        build_site(site, all_portraits=True, legacy_v3=True)
        names = sorted(p.relative_to(site).as_posix() for folder in ('data/view', 'photos/thumb') for p in (site / folder).rglob('*') if p.is_file())
        photos = {p.relative_to(site).as_posix() for p in (site / 'photos').glob('*.png')}
        write_manifest(site, photos, names)
        cls.site = site

    @classmethod
    def tearDownClass(cls):
        cls.source.cleanup()

    def setUp(self):
        import shutil
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / 'tmp')
        self.root = Path(self.temp.name)
        shutil.copyfile(ROOT / 'index.html', self.root / 'index.html')
        from readonly_assets import ASSETS
        for asset in ASSETS:
            path = self.root / asset
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / asset, path)
        self.output = self.root / 'output/site'
        self.manifest = json.loads((self.site / MANIFEST).read_text())
        self.changed = {}  # name -> content served instead of the file of the site

    def tearDown(self):
        self.temp.cleanup()

    def fetch(self, url):
        path = urlsplit(url).path.lstrip('/')
        if path == MANIFEST:
            return json.dumps(self.manifest).encode()
        return self.changed[path] if path in self.changed else (self.site / path).read_bytes()

    def build(self):
        return build_hosted('https://synthetic.web.app', self.output, self.root, self.fetch)

    def alter(self, name, change):
        """Serve a changed file and make the manifest say so (the checksum matches, the content is inconsistent)."""
        content = json.loads((self.site / name).read_text())
        change(content)
        raw = json.dumps(content, ensure_ascii=False, separators=(',', ':')).encode()
        self.changed[name] = raw
        self.manifest['files'][name] = hashlib.sha256(raw).hexdigest()

    def test_format_3_is_built_and_every_file_is_byte_identical(self):
        self.assertEqual(self.manifest['version'], 3)
        self.assertEqual(self.build(), (12, 12))
        for name in self.manifest['files']:
            self.assertEqual((self.output / name).read_bytes(), (self.site / name).read_bytes(), name)
        self.assertTrue((self.output / 'web/data-source.js').is_file())  # the code of the current repository
        names = set(self.manifest['files'])
        self.assertIn('data/view/meta.json', names)
        self.assertEqual(sum(1 for n in names if n.startswith('photos/thumb/')), 12)
        self.assertEqual(sum(1 for n in names if n.startswith('data/view/details/')), 12 * 4)

    def test_changed_or_missing_view_and_thumbnail_stop_the_build(self):
        for name in ('data/view/people.pl.json', 'data/view/details/ru/person_0003.json', next(n for n in self.manifest['files'] if n.startswith('photos/thumb/'))):
            self.changed = {name: b'different'}
            with self.assertRaisesRegex(ValueError, 'checksum'):
                self.build()
        self.changed = {}
        self.build()
        missing = 'data/view/tree.json'
        self.fetch_missing = missing
        original = self.fetch

        def fetch(url):
            if urlsplit(url).path.lstrip('/') == missing:
                raise KeyError(missing)
            return original(url)
        self.fetch = fetch
        with self.assertRaises(KeyError):
            self.build()

    def test_manifest_must_list_exactly_the_snapshot(self):
        for name in ('data/view/details/en/person_0002.json', 'data/view/people.uk.json', 'data/view/meta.json'):
            manifest = json.loads(json.dumps(self.manifest))
            del self.manifest['files'][name]
            with self.assertRaises(ValueError, msg=name):
                self.build()
            self.manifest = manifest
        for name in ('data/view/details/pl/person_9999.json', 'photos/thumb/ffffffffffff.jpg'):
            manifest = json.loads(json.dumps(self.manifest))
            self.changed[name] = b'{}'
            self.manifest['files'][name] = hashlib.sha256(b'{}').hexdigest()
            with self.assertRaises(ValueError, msg=name):
                self.build()
            self.manifest, self.changed = manifest, {}

    def test_unexpected_paths_and_formats(self):
        for name in ('data/view/other.json', 'data/view/details/pl/../../../secret.json', 'photos/thumb/ABCDEF123456.jpg', 'photos/thumb/x/y.jpg'):
            manifest = json.loads(json.dumps(self.manifest))
            self.manifest['files'][name] = 'a' * 64
            with self.assertRaisesRegex(ValueError, 'Unexpected path', msg=name):
                self.build()
            self.manifest = manifest
        manifest_2 = json.loads(json.dumps(self.manifest))
        manifest_2['version'] = 2  # the older format does not carry the guest snapshot
        self.manifest = manifest_2
        with self.assertRaisesRegex(ValueError, 'Unexpected path'):
            self.build()
        self.manifest['version'] = 5  # an unknown future format (4 is the reduced snapshot, see HostedGuestSnapshotV4Test)
        with self.assertRaisesRegex(ValueError, 'No supported'):
            self.build()
        self.manifest['version'] = 3
        self.manifest['files'].update({f'data/view/details/pl/person_{i:04d}.json': 'a' * 64 for i in range(1, 5001)})
        with self.assertRaisesRegex(ValueError, 'Too many'):
            self.build()

    def serve(self, name, raw):
        self.changed[name] = raw
        self.manifest['files'][name] = hashlib.sha256(raw).hexdigest()

    def test_required_files_limit_and_extra_checks(self):  # TC-STORY-021-08: required files, 5000 files, thumbnails, versions, config
        for name in ('data/view/meta.json', 'data/view/tree.json'):
            manifest = json.loads(json.dumps(self.manifest))
            del self.manifest['files'][name]
            with self.assertRaisesRegex(ValueError, 'missing from the manifest', msg=name):
                self.build()
            self.manifest = manifest
        self.manifest['files'].update({f'photos/thumb/{i:012x}.jpg': 'a' * 64 for i in range(5000)})
        with self.assertRaisesRegex(ValueError, 'Too many'):
            self.build()
        self.manifest = json.loads((self.site / MANIFEST).read_text())
        thumb = next(n for n in self.manifest['files'] if n.startswith('photos/thumb/'))
        raw = (self.site / thumb).read_bytes()
        self.changed[thumb] = raw + b'0'  # the content no longer matches the name and the size is still right
        self.manifest['files'][thumb] = hashlib.sha256(raw + b'0').hexdigest()
        with self.assertRaisesRegex(ValueError, 'name does not match'):
            self.build()
        self.changed, self.manifest = {}, json.loads((self.site / MANIFEST).read_text())

        def wrong_size(meta):
            meta['portraits']['person_0001']['width'] += 1
        self.alter('data/view/meta.json', wrong_size)
        with self.assertRaisesRegex(ValueError, 'size does not match'):
            self.build()
        self.changed, self.manifest = {}, json.loads((self.site / MANIFEST).read_text())
        self.alter('data/view/details/ru/person_0002.json', lambda d: d.update(version='nothex'))
        with self.assertRaises(ValueError):  # the schema already refuses a version that is no sha256
            self.build()
        self.changed, self.manifest = {}, json.loads((self.site / MANIFEST).read_text())
        self.alter('data/view/details/ru/person_0002.json', lambda d: d.update(language='en'))
        with self.assertRaises(ValueError):
            self.build()
        self.changed, self.manifest = {}, json.loads((self.site / MANIFEST).read_text())
        good = {'schema': 'familyTree/web-config@1', 'firebase': {'apiKey': 'k', 'authDomain': 'd.example', 'projectId': 'demo',
                'appId': 'a', 'storageBucket': 'demo.firebasestorage.app'}, 'api': {'baseUrl': 'https://api.example'}}
        self.alter('data/view/meta.json', lambda meta: meta['family'].update(signIn=True))
        self.serve('data/view/config.json', json.dumps(good).encode())
        self.build()  # the public web configuration of the family mode is accepted
        for name, broken in {'array': [1], 'secret': {**good, 'firebase': {**good['firebase'], 'privateKey': 'x'}},
                             'http': {**good, 'api': {'baseUrl': 'http://api.example'}}, 'path': {**good, 'api': {'baseUrl': 'https://api.example/v1'}},
                             'schema': {**good, 'schema': 'other'}}.items():
            self.serve('data/view/config.json', json.dumps(broken).encode())
            with self.assertRaisesRegex(ValueError, 'config.json', msg=name):
                self.build()
        self.serve('data/view/config.json', json.dumps(good).encode())
        self.alter('data/view/meta.json', lambda meta: meta['family'].update(signIn=False))
        with self.assertRaisesRegex(ValueError, 'signIn'):
            self.build()  # a configuration the guest is never told about

    def test_card_key_order_is_not_the_person_order(self):
        """The API serialises the cards with sorted keys while personOrder follows the tree: the order of keys carries no meaning."""
        def shuffle(cards):
            cards['people'] = dict(reversed(list(cards['people'].items())))
        for lang in ('pl', 'ru', 'en', 'uk'):
            self.changed, self.manifest = {}, json.loads((self.site / MANIFEST).read_text())
            self.alter(f'data/view/people.{lang}.json', shuffle)
            self.build()
        self.changed, self.manifest = {}, json.loads((self.site / MANIFEST).read_text())
        self.build()

    def test_inconsistent_snapshot_with_valid_checksums_is_refused(self):
        def person_order(tree):
            tree['personOrder'].reverse()

        def other_portrait(meta):
            meta['portraits']['person_0001']['original'] = 'photos/person_0002.png'

        def no_portrait(meta):
            del meta['portraits']['person_0001']

        def foreign_card(cards):
            cards['people']['person_0001']['photo'] = 'photos/person_0001.png'  # the view schema forbids the portrait path

        def example(meta):
            meta['isExample'] = True
        for name, change in (('data/view/tree.json', person_order), ('data/view/meta.json', other_portrait), ('data/view/meta.json', no_portrait),
                             ('data/view/people.ru.json', foreign_card), ('data/view/meta.json', example)):
            self.changed, self.manifest = {}, json.loads((self.site / MANIFEST).read_text())
            self.alter(name, change)
            with self.assertRaises(ValueError, msg=f'{name} {change.__name__}'):
                self.build()
        self.changed, self.manifest = {}, json.loads((self.site / MANIFEST).read_text())
        self.build()  # nothing stayed behind


class FamilyConfigTest(unittest.TestCase):
    """STORY-027: the public web configuration of the family mode; the guest files do not change because of it."""

    def test_TC_STORY_027_17_guest_files_are_the_same_with_and_without_the_configuration(self):
        sys.path.insert(0, str(ROOT / 'tests'))
        from e2e_site import build_site
        import family_mock
        with tempfile.TemporaryDirectory() as plain, tempfile.TemporaryDirectory() as family:
            build_site(plain)
            build_site(family, config=family_mock.CONFIG)
            plain_files = {p.relative_to(plain).as_posix(): p.read_bytes() for p in Path(plain).rglob('*') if p.is_file()}
            family_files = {p.relative_to(family).as_posix(): p.read_bytes() for p in Path(family).rglob('*') if p.is_file()}
        self.assertEqual(set(family_files) - set(plain_files), {'data/view/config.json'})
        self.assertEqual(set(plain_files) - set(family_files), set())
        changed = {name for name in plain_files if plain_files[name] != family_files[name]}
        self.assertEqual(changed, {'data/view/meta.json'})  # the announcement of the sign-in, nothing else
        plain_meta, family_meta = (json.loads(files['data/view/meta.json']) for files in (plain_files, family_files))
        self.assertEqual(family_meta['family'].pop('signIn'), True)
        self.assertEqual(plain_meta, family_meta)

    def test_web_config_takes_only_public_identifiers(self):
        import static_snapshot
        with tempfile.TemporaryDirectory() as root:
            self.assertIsNone(static_snapshot.web_config(root))
            path = Path(root) / static_snapshot.WEB_CONFIG
            path.parent.mkdir(parents=True)
            source = {'apiKey': 'k', 'authDomain': 'd.example', 'projectId': 'demo', 'appId': 'a', 'apiBase': 'https://api.example',
                      'authEmulator': 'http://127.0.0.1:9099', 'serviceAccount': 'must never be copied'}
            path.write_text(json.dumps(source))
            config = static_snapshot.web_config(root)
            self.assertEqual(config, {'schema': 'familyTree/web-config@1', 'api': {'baseUrl': 'https://api.example'},
                'firebase': {'apiKey': 'k', 'authDomain': 'd.example', 'projectId': 'demo', 'appId': 'a', 'storageBucket': 'demo.firebasestorage.app'}})
            for broken in ({**source, 'apiKey': ''}, {**source, 'apiBase': 'http://api.example'}, {**source, 'apiBase': 'https://api.example/v1'}):
                path.write_text(json.dumps(broken))
                with self.assertRaises(ValueError):
                    static_snapshot.web_config(root)


class PresentationPreferencesTest(unittest.TestCase):
    def test_private_preferences_validate_without_changing_family_facts(self):
        from presentation import load_presentation
        with tempfile.TemporaryDirectory(dir=ROOT / 'tmp') as directory:
            root = Path(directory)
            data = {'people': [{'id': 'mother', 'Mommy': None, 'Daddy': None},
                               {'id': 'father', 'Mommy': None, 'Daddy': None}]}
            before = copy.deepcopy(data)
            self.assertEqual(load_presentation(root, data), {})
            path = root / 'Data/Project/family-presentation.json'
            path.parent.mkdir(parents=True)
            settings = {'version': 1, 'layout': {'adjacentParents': [['mother', 'father']]},
                        'colors': {'father': '#a46b42'}}
            path.write_text(json.dumps(settings))
            self.assertEqual(load_presentation(root, data), settings)
            self.assertEqual(data, before)
            for invalid in [dict(settings, colors={'missing': '#a46b42'}),
                            dict(settings, colors={'father': 'red<script>'}),
                            dict(settings, layout={'before': [['mother', 'missing']]}),
                            dict(settings, arbitraryFacts=True)]:
                path.write_text(json.dumps(invalid))
                with self.assertRaises(ValueError):
                    load_presentation(root, data)


if __name__ == '__main__':
    (ROOT / 'tmp').mkdir(exist_ok=True)
    unittest.main()
