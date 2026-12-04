"""TC-STORY-023 (tree side): portrait inventory and transfer package. Synthetic images only; Data/ is never read.

The upload itself (SHA-256 verification, resume, Storage Rules) is tested in the platform repository.
"""
import base64
import contextlib
import hashlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

import PIL
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build_html
import family_store
import photo_inventory as inventory
from editor_validation import validate_schema
from photo_thumbs import THUMB_BOX, THUMB_SPEC, thumbnail_bytes

FIXTURE = ROOT / 'tests/fixtures/e2e'
REFERENCE_PILLOW = '12.3.0'
REFERENCE_SIZE = 32771
REFERENCE_SHA = '96fc13e5847c69a05cbb95da761d2e4e426822263d021ff0191834b1e778dcc3'


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def tree_hashes(folder):
    return {p.relative_to(folder).as_posix(): sha(p) for p in sorted(Path(folder).rglob('*')) if p.is_file()}


class PhotoInventoryTest(unittest.TestCase):
    def setUp(self):
        (ROOT / 'tmp').mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / 'tmp')
        self.root = Path(self.temp.name) / 'project'
        shutil.copytree(FIXTURE / family_store.DATA, self.root / family_store.DATA)
        path = family_store.information_path(self.root, 'pl')
        document = family_store.read_json(path)
        self.ids = [p['id'] for p in document['people']][:4]
        files = ['photos/p1.png', 'photos/p2.jpg', 'photos/p3.png', 'photos/p1.png']  # the 4th shares the 1st file
        for person in document['people']:
            person['photo'] = None
        for pid, name in zip(self.ids, files):
            next(p for p in document['people'] if p['id'] == pid)['photo'] = name
        path.write_text(family_store.dumps(document))
        photos = self.root / family_store.PHOTOS
        photos.mkdir()
        Image.new('RGB', (300, 400), '#6e8a74').save(photos / 'p1.png')
        Image.new('RGB', (1200, 600), '#3b6ea5').save(photos / 'p2.jpg')           # wide: must fit, not crop
        Image.new('RGB', (1500, 2000), '#112233').save(photos / 'big.png')          # tall: scaled to 360x480
        Image.new('RGBA', (90, 90), '#aa4455').save(photos / 'p3.png')             # small: never enlarged
        self.photos = photos

    def tearDown(self):
        self.temp.cleanup()

    def test_manifest_matches_originals_and_thumbnails(self):  # TC-STORY-023-01 (tree side, criterion 1)
        manifest, thumbs = inventory.build_inventory(self.root)
        by_person = {item['personId']: item for item in manifest['photos']}
        self.assertEqual(list(by_person), self.ids)
        for item in manifest['photos']:
            original = self.photos / Path(item['sourcePath']).name
            self.assertEqual(item['original']['sha256'], sha(original))
            self.assertEqual(item['original']['size'], original.stat().st_size)
            self.assertEqual(item['photoId'], original.stem)
            self.assertEqual(item['accessClass'], 'public-portrait')
            self.assertEqual(item['original']['object'], f"apps/familyTree/photos/{sha(original)}/original{original.suffix}")
            self.assertEqual(item['thumb']['object'], f"apps/familyTree/photos/{sha(original)}/thumb-{THUMB_SPEC}.jpg")
            jpeg = thumbs[item['thumb']['file']]
            self.assertEqual(hashlib.sha256(jpeg).hexdigest(), item['thumb']['sha256'])
            self.assertEqual(len(jpeg), item['thumb']['size'])
        self.assertEqual(by_person[self.ids[0]]['original']['contentType'], 'image/png')
        self.assertEqual(by_person[self.ids[1]]['original']['contentType'], 'image/jpeg')
        self.assertEqual(manifest['summary']['people'], 4)
        self.assertEqual(manifest['summary']['uniqueOriginals'], 3)   # one file, two people: one pair of objects
        self.assertEqual(by_person[self.ids[0]]['original'], by_person[self.ids[3]]['original'])
        self.assertEqual(manifest['thumbSpec'], THUMB_SPEC)
        self.assertRegex(manifest['pillow'], r'^\d+\.\d+')

    def test_thumbnail_fits_without_crop_and_equals_the_site_thumbnail(self):
        _, thumbs = inventory.build_inventory(self.root)
        sizes = {}
        for name in ('p1.png', 'p2.jpg', 'p3.png', 'big.png'):
            jpeg, width, height = thumbnail_bytes(self.photos / name)
            sizes[name] = (width, height)
            self.assertLessEqual(width, THUMB_BOX[0])
            self.assertLessEqual(height, THUMB_BOX[1])
            # the site thumbnail (build_html) is exactly these bytes: the portrait on the site is unchanged
            self.assertEqual(build_html.thumbnail(self.photos / name), 'data:image/jpeg;base64,' + base64.b64encode(jpeg).decode())
        self.assertEqual(sizes['p1.png'], (300, 400))   # never enlarged
        self.assertEqual(sizes['p2.jpg'], (360, 180))
        self.assertEqual(sizes['big.png'], (360, 480))
        self.assertEqual(sizes['p3.png'], (90, 90))
        self.assertTrue(all(name.startswith('thumbs/') and name.endswith(f'-{THUMB_SPEC}.jpg') for name in thumbs))

    def test_thumbnail_is_a_valid_fitted_jpeg_by_an_independent_decoder(self):
        # parsed by Pillow's JPEG decoder from the bytes, not by calling the production function again
        expected = {'p1.png': (300, 400), 'p2.jpg': (360, 180), 'big.png': (360, 480), 'p3.png': (90, 90)}
        for name, (width, height) in expected.items():
            jpeg, _, _ = thumbnail_bytes(self.photos / name)
            self.assertEqual(jpeg[:3], b'\xff\xd8\xff')
            self.assertEqual(jpeg[-2:], b'\xff\xd9')
            with Image.open(io.BytesIO(jpeg)) as decoded:
                self.assertEqual(decoded.format, 'JPEG')
                self.assertEqual(decoded.mode, 'RGB')
                self.assertEqual(decoded.size, (width, height))
                self.assertLessEqual(decoded.width, THUMB_BOX[0])
                self.assertLessEqual(decoded.height, THUMB_BOX[1])
            with Image.open(self.photos / name) as original:   # proportions kept: no crop, no stretch
                self.assertAlmostEqual(original.width / original.height, width / height, delta=0.02)

    def test_thumbnail_bytes_equal_the_pinned_reference(self):
        # Pinned bytes of a deterministic synthetic picture. The JPEG encoder may change with Pillow/libjpeg:
        # then the test is skipped, and the reference is renewed on purpose together with the bucket note in sdlc/deploy.md.
        if PIL.__version__ != REFERENCE_PILLOW:
            self.skipTest(f'reference made with Pillow {REFERENCE_PILLOW}, installed {PIL.__version__}')
        image = Image.new('RGB', (1500, 2000))
        pixels = image.load()
        for y in range(2000):
            for x in range(1500):
                pixels[x, y] = ((x * 255) // 1499, (y * 255) // 1999, ((x // 50 + y // 50) % 2) * 200)
        stream = io.BytesIO()
        image.save(stream, 'PNG')
        jpeg, width, height = thumbnail_bytes(io.BytesIO(stream.getvalue()))
        self.assertEqual((width, height, len(jpeg)), (360, 480, REFERENCE_SIZE))
        self.assertEqual(hashlib.sha256(jpeg).hexdigest(), REFERENCE_SHA)

    def test_thumbnail_comes_from_the_bytes_already_read_and_unique_originals_count_object_names(self):
        manifest, thumbs = inventory.build_inventory(self.root)
        by_person = {item['personId']: item for item in manifest['photos']}
        # a second file with the same bytes and extension is the same object (the content must agree with the extension, so a second extension is impossible)
        shutil.copy(self.photos / 'p1.png', self.photos / 'p1copy.png')
        path = family_store.information_path(self.root, 'pl')
        document = family_store.read_json(path)
        next(p for p in document['people'] if p['id'] == self.ids[3])['photo'] = 'photos/p1copy.png'
        path.write_text(family_store.dumps(document))
        again, _ = inventory.build_inventory(self.root)
        self.assertEqual(again['summary']['people'], 4)
        self.assertEqual(again['summary']['uniqueOriginals'], 3)       # counted by object name
        self.assertEqual(len({i['original']['sha256'] for i in again['photos']}), 3)
        self.assertEqual(again['summary']['originalBytes'], manifest['summary']['originalBytes'])
        self.assertEqual(again['summary']['thumbBytes'], manifest['summary']['thumbBytes'])
        self.assertEqual(by_person[self.ids[0]]['thumb']['object'], next(i for i in again['photos'] if i['personId'] == self.ids[3])['thumb']['object'])

    def test_inventory_never_changes_data_and_is_repeatable(self):  # criterion 5 (tree side)
        before = tree_hashes(self.root / family_store.DATA)
        first, thumbs = inventory.build_inventory(self.root)
        output = self.root / inventory.DEFAULT_OUTPUT
        inventory.write_package(first, thumbs, output)
        after = tree_hashes(self.root / family_store.DATA)
        self.assertEqual({k: v for k, v in after.items() if '/photo-sync/' not in k}, before)
        self.assertTrue((output / 'photo-manifest.json').exists())
        self.assertEqual(sorted(p.name for p in (output / 'thumbs').iterdir()),
                         sorted(Path(n).name for n in thumbs))
        written = json.loads((output / 'photo-manifest.json').read_text())
        second, _ = inventory.build_inventory(self.root)
        for key in ('photos', 'summary', 'thumbSpec', 'pillow'):
            self.assertEqual(written[key], second[key])

    def test_photo_documents_follow_the_published_schema(self):
        schema = family_store.read_json(inventory.schema_path(ROOT))
        manifest, _ = inventory.build_inventory(self.root)
        for item in manifest['photos']:
            document = {'schema': inventory.DOCUMENT_SCHEMA, 'personId': item['personId'], 'photoId': item['photoId'],
                        'sourcePath': item['sourcePath'], 'original': item['original'],
                        'thumb': {k: v for k, v in item['thumb'].items() if k != 'file'},
                        'accessClass': item['accessClass'], 'uploadedAt': '2026-12-04T10:00:00.000Z',
                        'sourceVersion': item['sourceVersion']}
            validate_schema(document, schema, {'$ref': '#/$defs/photoDocument'}, 'photo')
            broken = {**document, 'accessClass': 'private-original'}
            with self.assertRaises(ValueError):
                validate_schema(broken, schema, {'$ref': '#/$defs/photoDocument'}, 'photo')
            with self.assertRaises(ValueError):
                validate_schema({**document, 'token': 'x'}, schema, {'$ref': '#/$defs/photoDocument'}, 'photo')

    def test_stops_on_missing_damaged_escaping_or_unsupported_files(self):  # criterion 2 (stop)
        (self.photos / 'p3.png').write_bytes(b'not an image')
        with self.assertRaisesRegex(inventory.InventoryError, 'повреждённый'):
            inventory.build_inventory(self.root)
        (self.photos / 'p3.png').unlink()
        with self.assertRaisesRegex(inventory.InventoryError, 'не существует'):
            inventory.build_inventory(self.root)
        outside = Path(self.temp.name) / 'outside.png'
        Image.new('RGB', (10, 10)).save(outside)
        (self.photos / 'p3.png').symlink_to(outside)
        with self.assertRaisesRegex(inventory.InventoryError, 'не существует'):
            inventory.build_inventory(self.root)
        (self.photos / 'p3.png').unlink()
        Image.new('RGB', (10, 10)).save(self.photos / 'p3.png')
        path = family_store.information_path(self.root, 'pl')
        document = family_store.read_json(path)
        for bad in ('photos/../../outside.png', '/etc/passwd', 'photos/sub/p1.png', 'other/p1.png', 'photos/p1.tiff'):
            document['people'][0]['photo'] = bad
            path.write_text(family_store.dumps(document))
            with self.subTest(photo=bad), self.assertRaises(inventory.InventoryError):
                inventory.build_inventory(self.root)

    def test_stops_when_the_content_does_not_match_the_extension(self):
        Image.new('RGB', (10, 10)).save(self.photos / 'p3.png', format='JPEG')   # JPEG bytes named .png
        with self.assertRaisesRegex(inventory.InventoryError, 'не соответствует расширению'):
            inventory.build_inventory(self.root)
        Image.new('RGB', (10, 10)).save(self.photos / 'p3.png', format='PNG')
        Image.new('RGB', (10, 10)).save(self.photos / 'p2.jpg', format='PNG')    # PNG bytes named .jpg
        with self.assertRaisesRegex(inventory.InventoryError, 'не соответствует расширению'):
            inventory.build_inventory(self.root)

    def test_command_prints_counters_only_and_writes_nothing_on_error(self):
        # recognisable synthetic file names and person names must never reach stdout or stderr
        secret_files = {'p1.png': 'Zygmunt_Zielinski_secret.png', 'p2.jpg': 'Hieronim_Wisniewski_secret.jpg'}
        path = family_store.information_path(self.root, 'pl')
        document = family_store.read_json(path)
        for person in document['people']:
            if person.get('photo'):
                name = Path(person['photo']).name
                if name in secret_files:
                    person['photo'] = f'photos/{secret_files[name]}'
        path.write_text(family_store.dumps(document))
        for old, new in secret_files.items():
            (self.photos / old).rename(self.photos / new)
        names = {value for person in document['people'] for key in ('firstName', 'lastName') if (value := person.get(key))}
        forbidden = {*secret_files.values(), *(Path(n).stem for n in secret_files.values()), 'Zygmunt', 'Hieronim', *names}
        output = self.root / 'package'
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(inventory.main(['--root', str(self.root), '--output', str(output)]), 0)
        self.assertRegex(out.getvalue(), r'photos: 4, unique originals: 3')
        for pid in self.ids:
            self.assertNotIn(pid, out.getvalue())
        (self.photos / secret_files['p2.jpg']).write_bytes(b'not an image')   # damaged file with a recognisable name
        shutil.rmtree(output)
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            self.assertEqual(inventory.main(['--root', str(self.root), '--output', str(output)]), 1)
        self.assertFalse(output.exists())
        self.assertIn('Stop:', err.getvalue())
        for text in (out.getvalue(), err.getvalue()):
            for word in forbidden:
                self.assertNotIn(word, text)
            self.assertNotIn('.png', text)
            self.assertNotIn('.jpg', text)

    def test_check_mode_writes_nothing(self):
        import contextlib, io
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(inventory.main(['--root', str(self.root), '--check']), 0)
        self.assertFalse((self.root / inventory.DEFAULT_OUTPUT).exists())


if __name__ == '__main__':
    unittest.main()
