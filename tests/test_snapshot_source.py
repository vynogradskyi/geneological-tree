"""TC-STORY-024-05: the site snapshot built from a Firestore export equals the one built from Data/ (synthetic only).

Needs Pillow (portrait thumbnails), like the editor tests.
"""
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
from readonly_assets import DATA_FILE


class SnapshotFromFirestoreTest(unittest.TestCase):  # TC-STORY-024-05
    def setUp(self):
        import shutil
        from PIL import Image
        import family_store
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / 'tmp')
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT / 'tests/fixtures/e2e/Data', self.root / 'Data')
        shutil.copyfile(family_store.schema_path(ROOT), family_store.schema_path(self.root))
        review = json.loads(family_store.review_path(self.root).read_text())
        review['isExample'] = False  # synthetic records play a family tree here; nothing is deployed
        family_store.review_path(self.root).write_text(family_store.dumps(review))
        (self.root / 'Data/Photos').mkdir()
        Image.new('RGB', (30, 40), (120, 90, 60)).save(self.root / 'Data/Photos/person_0001.png')
        shutil.copyfile(ROOT / 'index.html', self.root / 'index.html')
        from readonly_assets import ASSETS
        for asset in ASSETS:
            path = self.root / asset
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / asset, path)
        import export_firestore_bundle
        bundle, _ = export_firestore_bundle.build_bundle(self.root, generated_at='2026-12-01T00:00:00+00:00')
        bundle['source'] = {'kind': 'firestore', 'project': 'demo-platform', 'emulator': True}
        self.bundle = self.root / 'export.json'
        # Firestore returns map keys in its own order: the export is written with sorted keys (QA D-1).
        self.bundle.write_text(json.dumps(bundle, ensure_ascii=False, sort_keys=True))

    def tearDown(self):
        self.temp.cleanup()

    @staticmethod
    def content(site):
        """Every file of the site; JSON compared as data (map key order may differ), updatedOn ignored."""
        result = {}
        for path in sorted(Path(site).rglob('*')):
            if not path.is_file():
                continue
            name = path.relative_to(site).as_posix()
            raw = path.read_bytes()
            if name.endswith('.json') or name == DATA_FILE:
                text = raw.decode()
                value = json.loads(text.removeprefix('window.GENEALOGY = ').rstrip().removesuffix(';'))
                if isinstance(value, dict):
                    value.pop('updatedOn', None)
                    if 'files' in value:  # the manifest hashes the JSON bytes; compared through the files themselves
                        value['files'] = sorted(value['files'])
                result[name] = value
            else:
                result[name] = hashlib.sha256(raw).hexdigest()
        return result

    def test_snapshot_from_firestore_equals_snapshot_from_data(self):
        from build_readonly import build_readonly
        from_data, _, payload = build_readonly(self.root)
        from_base, _, payload_base = build_readonly(self.root, self.bundle, allow_emulator=True)
        self.assertEqual(self.content(from_base), self.content(from_data))
        self.assertEqual(payload_base['translationSha256'], payload['translationSha256'])
        self.assertEqual(payload_base['sourceSha256'], payload['sourceSha256'])
        # Any other key order of the export (here: every map reversed) builds the same records and sourceSha256.
        def reverse(value):
            if isinstance(value, dict):
                return {k: reverse(value[k]) for k in reversed(list(value))}
            return [reverse(v) for v in value] if isinstance(value, list) else value
        scrambled = self.root / 'scrambled.json'
        scrambled.write_text(json.dumps(reverse(json.loads(self.bundle.read_text())), ensure_ascii=False))
        _, _, payload_scrambled = build_readonly(self.root, scrambled, allow_emulator=True)
        self.assertEqual(payload_scrambled['sourceSha256'], payload['sourceSha256'])
        self.assertEqual(json.dumps(payload_scrambled['data'], ensure_ascii=False),
                         json.dumps(payload['data'], ensure_ascii=False))  # same key order as Data/ writes
        with self.assertRaises(SystemExit):  # an emulator export never builds the family site by default
            build_readonly(self.root, self.bundle)

    def test_after_switch_only_explicit_bundle_and_no_deploy_without_command(self):
        from unittest import mock
        import family_store
        import publish_family
        from build_readonly import build_readonly
        with mock.patch.object(publish_family, 'deploy') as deploy:  # before the switch a bundle never deploys
            cloud = json.loads(self.bundle.read_text())
            cloud['source']['emulator'] = False
            early = self.root / 'early.json'
            early.write_text(json.dumps(cloud, ensure_ascii=False))
            with self.assertRaises(SystemExit):
                publish_family.main(['--bundle', str(early)], self.root)
            deploy.assert_not_called()
        family_store.source_of_truth_path(self.root).write_text(json.dumps({'source': 'firestore', 'project': 'demo-platform'}))
        other = json.loads(self.bundle.read_text())
        other['source'] = {'kind': 'firestore', 'project': 'family-tree-test', 'emulator': False}
        other_path = self.root / 'other-project.json'
        other_path.write_text(json.dumps(other, ensure_ascii=False))
        with self.assertRaises(SystemExit):  # an export of a test project never reaches the family site
            build_readonly(self.root, other_path)
        with self.assertRaises(SystemExit):  # Data/ is only a copy now
            build_readonly(self.root)
        with mock.patch.object(publish_family, 'deploy') as deploy:
            for argv in ([], ['--build-only'], ['--translations-only', '--build-only'],
                         ['--bundle', str(self.bundle), '--allow-emulator'], ['--bundle', str(other_path)],
                         ['--bundle', str(other_path), '--build-only']):
                with self.subTest(argv), self.assertRaises(SystemExit):
                    publish_family.main(argv, self.root)
            publish_family.main(['--build-only', '--bundle', str(self.bundle), '--allow-emulator'], self.root)
            deploy.assert_not_called()
            self.assertTrue((self.root / 'output/firebase/site/data/tree.json').is_file())
            self.assertFalse((self.root / publish_family.PUBLISHED).exists())
            cloud = json.loads(self.bundle.read_text())
            cloud['source']['emulator'] = False
            self.bundle.write_text(json.dumps(cloud, ensure_ascii=False))
            publish_family.main(['--bundle', str(self.bundle)], self.root)  # the explicit command deploys
            deploy.assert_called_once()
        import firestore_model
        published = json.loads((self.root / publish_family.PUBLISHED).read_text())
        self.assertEqual(published['documentsVersion'], firestore_model.documents_version(cloud['documents']))


if __name__ == '__main__':
    (ROOT / 'tmp').mkdir(exist_ok=True)
    unittest.main()
