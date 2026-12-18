"""Editing Details on the site never puts Details into the guest snapshot, the file:// package, the PDF input or Git (STORY-045, TC-STORY-045-13).
Synthetic data only; needs Pillow like the other snapshot tests.

The editor code ships with the site (and the package) like the rest of web/, holds no person data and is exactly the file of the repository; the
contract names, the paths of the edit API and the synthetic edit texts are found nowhere in the data files, the manifest, the payload or Git history of Data/.
"""
import hashlib
import json
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
CODE = {'web/details-write.js', 'web/details-edit.js', 'web/details-edit.css', 'web/details-edit-flag.js'}
# Distinctive synthetic markers: what an editor types and the names of the contract.
TEXTS = ['SyntheticPatronymicMarker045', 'SyntheticNotesMarker045', 'SyntheticDeathCityMarker045']
NAMES = ['familyTree/details-write@1', 'familyTree/details-edit@1', 'familyTree/details-write-result@1', 'details-audit', 'detailsAudit',
         'baseVersion', 'version_conflict', 'FAMILY_TREE_DETAILS_WRITE_ENABLED']
MARKERS = TEXTS + NAMES


class DetailsEditPrivacyTest(unittest.TestCase):
    def setUp(self):
        from PIL import Image
        import family_store
        (ROOT / 'tmp').mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / 'tmp')
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT / 'tests/fixtures/e2e/Data', self.root / 'Data')
        shutil.copyfile(family_store.schema_path(ROOT), family_store.schema_path(self.root))
        review = json.loads(family_store.review_path(self.root).read_text())
        review['isExample'] = False
        family_store.review_path(self.root).write_text(family_store.dumps(review))
        (self.root / 'Data/Photos').mkdir()
        Image.new('RGB', (30, 40), (120, 90, 60)).save(self.root / 'Data/Photos/person_0001.png')
        # A private copy of an edit answer lying in the owner's Data/ (the recommended backup place) must not leak.
        backups = self.root / 'Data/Backups/details'
        backups.mkdir(parents=True)
        (backups / 'details-20261217.json').write_text(json.dumps({'schema': 'familyTree/details-edit@1', 'fields': {'patronymic': {'value': TEXTS[0]}, 'notes': {'value': TEXTS[1]}}}))
        shutil.copyfile(ROOT / 'index.html', self.root / 'index.html')
        from readonly_assets import ASSETS
        for asset in ASSETS:
            path = self.root / asset
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / asset, path)
        import export_firestore_bundle
        bundle, _ = export_firestore_bundle.build_bundle(self.root, generated_at='2026-12-17T00:00:00+00:00')
        bundle['source'] = {'kind': 'firestore', 'project': 'demo-platform', 'emulator': True}
        self.bundle = self.root / 'export.json'
        self.bundle.write_text(json.dumps(bundle, ensure_ascii=False, sort_keys=True))

    def tearDown(self):
        self.temp.cleanup()

    def assert_clean(self, name, text):
        for marker in MARKERS:
            self.assertNotIn(marker, text, f'{marker!r} found in {name}')

    def tree_hash(self, folder):
        digest = hashlib.sha256()
        for path in sorted(p for p in folder.rglob('*') if p.is_file()):
            digest.update(path.relative_to(folder).as_posix().encode() + b'\0' + path.read_bytes())
        return digest.hexdigest()

    def bundle_with(self, tag):
        """The synthetic bundle with unique markers in the Details of person_0001 in all four languages (patronymic, notes, deathPlace);
        `tag` is the version of the text: the "edit" of the site is the same bundle with other markers."""
        import firestore_model
        bundle = json.loads(self.bundle.read_text(encoding='utf-8'))
        fields = lambda lang: {'patronymic': f'SyntheticPatronymicMarker045{tag}{lang}', 'notes': f'SyntheticNotesMarker045{tag}{lang}',
                               'deathPlace': {'city': f'SyntheticDeathCityMarker045{tag}{lang}', 'region': f'SyntheticRegionMarker045{tag}{lang}', 'country': f'SyntheticCountryMarker045{tag}{lang}'}}
        for lang in ('pl', 'ru', 'en', 'uk'):
            document = bundle['documents'][f'apps/familyTree/trees/main/details/person_0001_{lang}']
            if lang == 'pl':
                document['fields'] = fields('pl')
            else:  # a translation: its values and the Polish source it was made from
                document['values'] = fields(lang)
                document['source'] = fields('pl')
            document['sha256'] = firestore_model.document_sha256(document)
        path = self.root / f'export-{tag}.json'
        path.write_text(json.dumps(bundle, ensure_ascii=False, sort_keys=True), encoding='utf-8')
        return path

    def test_TC_STORY_045_13_an_edit_of_details_in_the_bundle_changes_nothing_public(self):
        import publish_family
        from build_readonly import build_snapshot
        from readonly_assets import DATA_FILE, MANIFEST
        before_data = self.tree_hash(self.root / 'Data')
        hashes, files, manifests, stamped_text = {}, {}, {}, {}
        for tag in ('A', 'B'):  # A: the details of the bundle; B: after an edit on the site (other texts in all fields and languages)
            path = self.bundle_with(tag)
            publish_family.main(['--build-only', '--bundle', str(path), '--allow-emulator'], self.root)  # the explicit command of the owner, no deploy
            for name in ('hosting-data.json', 'data/view/meta.json', 'web/family-data.js'):
                stamped_text.setdefault(name, {})[tag] = re.sub(r'[0-9a-f]{64}', 'H', (self.root / 'output/firebase/site' / name).read_text(encoding='utf-8'))
            manifests[tag] = json.loads((self.root / 'output/firebase/site/hosting-data.json').read_text())
            hashes[tag] = self.tree_hash(self.root / 'output/firebase/site')
            files[tag] = {p.relative_to(self.root / 'output/firebase/site').as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in (self.root / 'output/firebase/site').rglob('*') if p.is_file()}
            texts = '\n'.join(p.read_text(encoding='utf-8', errors='ignore') for p in (self.root / 'output/firebase/site').rglob('*') if p.is_file() and p.suffix in ('.json', '.js', '.html', '.css'))
            for lang in ('pl', 'ru', 'en', 'uk'):
                for name in ('PatronymicMarker045', 'NotesMarker045', 'DeathCityMarker045', 'RegionMarker045', 'CountryMarker045'):
                    self.assertNotIn(f'Synthetic{name}{tag}{lang}', texts)
            self.assertNotIn('Marker045', texts)  # no marker of any kind in the published folder
            site, archive, payload, _ = build_snapshot(self.root, path, allow_emulator=True)
            with zipfile.ZipFile(archive) as package:  # the file:// package
                for name in package.namelist():
                    if name not in CODE and (name.startswith('data/') or name in (DATA_FILE, MANIFEST) or name.endswith(('.html', '.json'))):
                        self.assertNotIn('Marker045', package.read(name).decode('utf-8', 'ignore'), 'zip:' + name)
            # the in-memory payload is the private input of the PDF and of the local tools, never published: it is not part of this check
        # The public output is byte-identical except three files that repeat the version stamp of the whole export (documentsVersion, a sha256 that
        # changes with any document, no content of Details); with the 64-hex stamps masked those files are identical too.
        differing = {n for n in files['A'] if files['A'][n] != files['B'].get(n)}
        self.assertLessEqual(differing, {'hosting-data.json', 'data/view/meta.json', 'web/family-data.js'})
        for name in differing:
            self.assertEqual(stamped_text[name]['A'], stamped_text[name]['B'], name)
        self.assertEqual(set(files['A']), set(files['B']))
        self.assertEqual(self.tree_hash(self.root / 'Data'), before_data)  # nothing written into Data/

    def test_TC_STORY_045_13_snapshot_manifest_package_and_payload_have_no_details_and_no_editor_data(self):
        from build_readonly import build_snapshot
        from readonly_assets import DATA_FILE, MANIFEST
        before = self.tree_hash(self.root / 'Data')
        site, archive, payload, _ = build_snapshot(self.root, self.bundle, allow_emulator=True)
        self.assertEqual(self.tree_hash(self.root / 'Data'), before)  # the build writes nothing into Data/
        data_files = [path for path in site.rglob('*') if path.is_file() and (
            path.relative_to(site).as_posix().startswith('data/') or path.relative_to(site).as_posix() in (DATA_FILE, MANIFEST))]
        self.assertGreater(len(data_files), 5)
        for path in data_files:
            self.assert_clean(path.relative_to(site).as_posix(), path.read_text(encoding='utf-8'))
        for name in CODE:  # the code ships with the site and holds only the code
            self.assertTrue((site / name).is_file(), name)
            self.assertEqual((site / name).read_bytes(), (ROOT / name).read_bytes(), name)
            for marker in TEXTS:
                self.assertNotIn(marker, (site / name).read_text(encoding='utf-8'), name)
        with zipfile.ZipFile(archive) as package:  # the file:// package
            names = set(package.namelist())
            self.assertTrue(CODE <= names, CODE - names)
            for name in names:
                if name in CODE:
                    self.assertEqual(package.read(name), (ROOT / name).read_bytes(), name)
                elif name.startswith('data/') or name in (DATA_FILE, MANIFEST):
                    self.assert_clean('zip:' + name, package.read(name).decode('utf-8'))
        self.assert_clean('payload', json.dumps(payload, ensure_ascii=False))  # the PDF input
        flag = (site / 'web/details-edit-flag.js').read_text(encoding='utf-8')
        self.assertIn('enabled:true', flag.replace(' ', ''))  # the shipped switch is on since 18.12.2026 (owner step of STORY-045)

    def test_TC_STORY_045_25_an_edit_of_the_site_in_the_export_is_read_by_the_import_helpers(self):
        """The site step of TC-25: what an editor saved is in the export of the database (the bundle) and the helpers of the tree repository read it
        back into Data/Information form (the real write to Firestore and the export are the platform emulator's test)."""
        import firestore_model
        from import_firestore_bundle import read_bundle
        path = self.bundle_with('E')
        bundle = read_bundle(path, allow_emulator=True, schema_root=ROOT)
        information = firestore_model.from_documents(bundle['documents'])
        text = json.dumps(information, ensure_ascii=False)
        for lang in ('pl', 'ru', 'en', 'uk'):
            self.assertIn(f'SyntheticPatronymicMarker045E{lang}', text)
            self.assertIn(f'SyntheticDeathCityMarker045E{lang}', text)
        self.assertIn('SyntheticNotesMarker045Epl', text)

    def test_TC_STORY_045_13_git_tracks_only_code_tests_and_synthetic_fixtures(self):
        tracked = subprocess.run(['git', 'ls-files', '--cached', '--others', '--exclude-standard'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
        self.assertFalse([name for name in tracked if name.startswith('Data/') and not name.endswith('.schema.json')])
        allowed = {'tests/fixtures/details-edit/contract.json', 'tests/fixtures/details-edit/family-details.schema.json'}
        fixtures = {name for name in tracked if name.startswith('tests/fixtures/details-edit/')}
        self.assertEqual(fixtures, allowed)
        for path in ('Data/Backups/details/details-20261217.json', 'Data/Project/details-export.json'):
            self.assertEqual(subprocess.run(['git', 'check-ignore', '-q', path], cwd=ROOT).returncode, 0, path)
        for name in ('web/details-write.js', 'web/details-edit.js'):
            code = (ROOT / name).read_text(encoding='utf-8')
            for storage in ('localStorage', 'sessionStorage', 'indexedDB'):
                self.assertNotIn(storage, code, name)  # typed text is never kept on the device
        for name in CODE:
            self.assertIn(name, tracked, name)


if __name__ == '__main__':
    unittest.main(verbosity=1)
