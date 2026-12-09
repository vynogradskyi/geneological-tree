"""Family stories never reach the public snapshot, the file:// package, the PDF input or Git (STORY-029, criterion 11,
TC-STORY-029-09 step 2), nor do the account links of STORY-030 (TC-STORY-030-08 step 2). Synthetic data only; needs Pillow like the other snapshot tests.

Stories live only in Firestore platform (apps/familyTree/stories) and in private exports outside Git
(familyTree/stories-export@1). The guest snapshot is built from the tree export, which has no story documents; a story
export left in the private Data/ folder must not leak into the snapshot either. The guest request check (no request to
Firebase/API/Storage before "Sign in") is TC-STORY-027-01 in tests/test_e2e.py.
"""
import json
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
FIXTURES = ROOT / 'tests/fixtures/stories'
EXAMPLES = json.loads((FIXTURES / 'examples.json').read_text(encoding='utf-8'))
STORY = EXAMPLES['valid']['story'][0]
STORY_NAME = re.compile(r'(?<![a-z])stor(y|ies)(?![a-z])', re.IGNORECASE)  # story/stories, not history
# Markers of the story contract: paths, schema names and distinctive synthetic contents.
MARKERS = ['apps/familyTree/stories', 'storyAudit', 'familyTree/story@1', 'familyTree/stories-export@1', 'familyTree/story-tombstone@1',
           'family-tree-story', STORY['id'], STORY['title'], 'wujkiem Jasiem', 'savedName', 'authorUid']
# Account links (STORY-030, TC-STORY-030-08 step 2): the link, its audit and the answer of /me never reach the snapshot.
MARKERS += ['apps/familyTree/members', 'memberAudit', 'familyTree/me@1', 'familyTree/member-audit@1', 'linkedBy', 'linkSource', 'authorPersonId']
# Code of the site that reads and writes the stories through the API in the family mode (STORY-032/033): it ships with the site and the
# file:// package like the rest of web/, holds no story, and is checked to be exactly the file of the repository.
CODE = {'web/family-stories.js', 'web/story-comments.js', 'web/story-likes.js', 'web/stories-tab.js', 'web/story-write.js', 'web/story-editor.js', 'web/story-photos.js', 'web/story-mentions.js'}
# Photos of stories (STORY-034) live only in Cloud Storage (apps/familyTree/storyIncoming, apps/familyTree/storyPhotos) and in private
# backups outside Git; their paths and references never reach the snapshot, the manifest, the file:// package or the PDF input.
# Comments (STORY-037, TC-STORY-037-07): the schema and audit names, the stored subcollection and the distinctive synthetic comments never reach the snapshot, the
# manifest, the file:// package or the PDF input (a comment lives in platform's Firestore and in the private export only).
MARKERS += ['familyTree/story-comment@1', 'familyTree/comment-audit@1', 'commentCount', 'comment-audit', 'synthComment00000001', 'Piękne wspomnienie', 'Pamiętam ten wyjazd']
# Likes (STORY-038): the stored like, its audit and the counters of the view never reach the snapshot, the manifest, the file:// package or the PDF input.
MARKERS += ['familyTree/story-like@1', 'familyTree/like-audit@1', 'likeCount', 'likedByMe']
MARKERS += ['apps/familyTree/storyPhotos', 'apps/familyTree/storyIncoming', 'storyPhotos', 'storyIncoming', 'photoRef', 'convertedFrom']
SYNTHETIC_HEIC = 'tests/fixtures/stories/photos/synthetic-gps.heic'  # the one committed picture of a story: 96x64, synthetic
IMAGES = re.compile(r'\.(jpe?g|png|webp|heic|heif|gif|avif)$', re.IGNORECASE)


class StoryPrivacyTest(unittest.TestCase):
    def setUp(self):
        import shutil
        from PIL import Image
        import family_store
        self.temp = tempfile.TemporaryDirectory(dir=ROOT / 'tmp')
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT / 'tests/fixtures/e2e/Data', self.root / 'Data')
        shutil.copyfile(family_store.schema_path(ROOT), family_store.schema_path(self.root))
        review = json.loads(family_store.review_path(self.root).read_text())
        review['isExample'] = False
        family_store.review_path(self.root).write_text(family_store.dumps(review))
        (self.root / 'Data/Photos').mkdir()
        Image.new('RGB', (30, 40), (120, 90, 60)).save(self.root / 'Data/Photos/person_0001.png')
        # A private story export lying in the owner's Data/ (the recommended backup place) must not leak.
        backups = self.root / 'Data/Backups/stories'
        backups.mkdir(parents=True)
        export = EXAMPLES['valid']['storiesExport'][1]
        (backups / 'stories-20261207.json').write_text(json.dumps(export, ensure_ascii=False))
        shutil.copyfile(ROOT / 'index.html', self.root / 'index.html')
        from readonly_assets import ASSETS
        for asset in ASSETS:
            path = self.root / asset
            path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / asset, path)
        import export_firestore_bundle
        bundle, _ = export_firestore_bundle.build_bundle(self.root, generated_at='2026-12-07T00:00:00+00:00')
        bundle['source'] = {'kind': 'firestore', 'project': 'demo-platform', 'emulator': True}
        self.bundle_data = bundle
        self.bundle = self.root / 'export.json'
        self.bundle.write_text(json.dumps(bundle, ensure_ascii=False, sort_keys=True))

    def tearDown(self):
        self.temp.cleanup()

    def assert_clean(self, name, text):
        for marker in MARKERS:
            self.assertNotIn(marker, text, f'{marker!r} found in {name}')

    def test_snapshot_manifest_and_file_package_have_no_stories(self):
        from build_readonly import build_snapshot
        from readonly_assets import DATA_FILE, MANIFEST
        site, archive, payload, _ = build_snapshot(self.root, self.bundle, allow_emulator=True)
        data_files = [path for path in site.rglob('*') if path.is_file() and (
            path.relative_to(site).as_posix().startswith('data/') or path.relative_to(site).as_posix() in (DATA_FILE, MANIFEST))]
        self.assertTrue((site / MANIFEST).exists() and (site / DATA_FILE).exists())
        self.assertGreater(len(data_files), 5)
        for path in data_files:
            self.assert_clean(path.relative_to(site).as_posix(), path.read_text(encoding='utf-8'))
        manifest = json.loads((site / MANIFEST).read_text())
        self.assertFalse([name for name in manifest['files'] if STORY_NAME.search(name)])
        with zipfile.ZipFile(archive) as package:  # the file:// package
            for name in package.namelist():
                if name in CODE:
                    self.assertEqual(package.read(name), (ROOT / name).read_bytes(), name)
                    continue
                self.assertIsNone(STORY_NAME.search(name), name)
                if name.startswith('data/') or name in (DATA_FILE, MANIFEST):
                    self.assert_clean('zip:' + name, package.read(name).decode('utf-8'))
        # PDF input: the payload the print layout is built from (records, translations, presentation).
        self.assert_clean('payload', json.dumps(payload, ensure_ascii=False))

    def test_tree_bundle_rejects_story_documents(self):
        """A story document smuggled into the tree export is refused before it can reach Data/ or the snapshot."""
        from import_firestore_bundle import read_bundle
        bundle = json.loads(json.dumps(self.bundle_data))
        bundle['documents'][f'apps/familyTree/stories/{STORY["id"]}'] = STORY
        smuggled = self.root / 'smuggled.json'
        smuggled.write_text(json.dumps(bundle, ensure_ascii=False))
        with self.assertRaises(SystemExit):
            read_bundle(smuggled, allow_emulator=True, schema_root=ROOT)

    def test_git_tracks_only_the_schema_and_synthetic_fixtures(self):
        tracked = subprocess.run(['git', 'ls-files', '--cached', '--others', '--exclude-standard'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
        story_files = {name for name in tracked if STORY_NAME.search(name) and not name.startswith('sdlc/')}
        allowed = {'Data/Information/family-tree-story.schema.json', 'tests/fixtures/stories/examples.json',
                   'tests/fixtures/stories/story-cases.json', 'tests/test_story_model.py', 'tests/test_story_privacy.py',
                   'tests/fixtures/stories/e2e.json', 'tests/test_story_write.cjs', 'tests/test_story_editor_e2e.py',
                   'tests/test_story_photos.cjs', 'tests/test_story_photos_e2e.py', 'tests/test_story_mentions_e2e.py', 'tests/test_stories_tab_e2e.py', 'tests/test_stories_tab.cjs', 'tests/test_story_comments.cjs', 'tests/test_story_comments_e2e.py', 'tests/test_story_likes.cjs', 'tests/test_story_likes_e2e.py', 'tests/fixtures/stories/tab.json', SYNTHETIC_HEIC, *CODE,
                   # STORY-028: the import tool, its test and the invented drafts (no family data; the real drafts stay in Data/stories)
                   'scripts/story_drafts.py', 'tests/test_story_import.py', 'tests/fixtures/stories/drafts-plan.json',
                   *(f'tests/fixtures/stories/drafts/{n}' for n in ('index.json', 'tree.json', '01-synthetic-one.md', '02-synthetic-two.md', '03-synthetic-three.md', '04-synthetic-waiting.md', '05-synthetic-five.md', '06-synthetic-six.md'))}  # synthetic stories of the browser tests (STORY-032) and the code
        self.assertLessEqual(story_files, allowed)  # tracked or committable story files: only these
        self.assertFalse([name for name in tracked if name.startswith('Data/') and not name.endswith('.schema.json')])
        for path in ('Data/Backups/stories/stories-20261207.json', 'Data/Project/stories-export.json', 'Data/stories/x.md',
                     'Data/Backups/story-photos/AAAAAAAAAAAAAAAAAAAA/BBBBBBBBBBBBBBBBBBBB/original.jpg'):
            ignored = subprocess.run(['git', 'check-ignore', '-q', path], cwd=ROOT)
            self.assertEqual(ignored.returncode, 0, path)

    def test_story_photos_are_not_in_git_except_one_tiny_synthetic_file(self):
        """STORY-034, TC-STORY-034-04 step 4: no picture of a story in the repository; the browser tests generate theirs."""
        tracked = subprocess.run(['git', 'ls-files', '--cached', '--others', '--exclude-standard'], cwd=ROOT, capture_output=True, text=True, check=True).stdout.splitlines()
        pictures = [name for name in tracked if 'stor' in name.lower() and IMAGES.search(name)]
        self.assertEqual(pictures, [SYNTHETIC_HEIC])
        self.assertLess((ROOT / SYNTHETIC_HEIC).stat().st_size, 20000)
        self.assertEqual([name for name in tracked if name.startswith(('Data/Photos/', 'Data/Backups/'))], [])
        self.assertFalse([name for name in tracked if re.search(r'story-?photos|storyIncoming', name, re.IGNORECASE) and name not in CODE
                          and not name.startswith(('tests/', 'sdlc/'))])

    def test_the_site_code_for_photos_knows_no_family_data_and_no_download_tokens(self):
        code = (ROOT / 'web/story-photos.js').read_text(encoding='utf-8') + (ROOT / 'web/family-source.js').read_text(encoding='utf-8')
        self.assertNotIn('firebaseStorageDownloadTokens', code)
        self.assertNotIn('alt=media&token', code)
        self.assertNotIn('getDownloadURL', code)
        self.assertNotIn('localStorage', (ROOT / 'web/story-photos.js').read_text(encoding='utf-8'))  # a chosen photo is never kept on the device
        self.assertNotIn('sessionStorage', (ROOT / 'web/story-photos.js').read_text(encoding='utf-8'))


if __name__ == '__main__':
    unittest.main(verbosity=1)
