"""Checks of the built site for search-engine hygiene (STORY-046, criterion 2; TC-STORY-046-04 .. 06): synthetic data only.

Run: python3 tests/test_closure_046_site.py. Every published HTML page carries exactly one `<meta name="robots" content="noindex, nofollow">`; the
hosted build (the site of Firebase Hosting) has `robots.txt` with exactly `User-agent: *` / `Disallow: /`; the ZIP and the `file://` package are
prepared by the same `prepare_viewer`, get the meta tag and no `robots.txt`. The live headers and content of both hosts are checked after the
deploy (TC-STORY-046-17, manual); noindex and robots.txt are not a privacy lock.
"""
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))
from build_hosted import build_hosted
from readonly_assets import ASSETS, MANIFEST, prepare_viewer, write_manifest
import static_snapshot

META = '<meta name="robots" content="noindex, nofollow">'
META_ANY = re.compile(r'<meta\s+name=["\']robots["\']', re.I)
ROBOTS = 'User-agent: *\nDisallow: /\n'


def pages(folder):
    return sorted(Path(folder).rglob('*.html'))


class SiteHygieneTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from e2e_site import build_site
        (ROOT / 'tmp').mkdir(exist_ok=True)
        cls.source = tempfile.TemporaryDirectory(dir=ROOT / 'tmp')
        cls.site = Path(cls.source.name)
        build_site(cls.site)  # the production format: the reduced guest snapshot, version 4
        names = sorted(p.relative_to(cls.site).as_posix() for folder in ('data/view', 'photos/thumb') for p in (cls.site / folder).rglob('*') if p.is_file())
        write_manifest(cls.site, (), names, version=static_snapshot.MANIFEST_VERSION)
        cls.work = tempfile.TemporaryDirectory(dir=ROOT / 'tmp')
        cls.root = Path(cls.work.name)
        prepare_viewer(ROOT, cls.root)  # code only, as the CI checkout has it
        for name in ('index.html', *ASSETS):
            assert (cls.root / name).exists(), name
        (cls.root / 'robots.txt').unlink(missing_ok=True)
        cls.output = cls.root / 'output/site'

        def fetch(url):
            path = urlsplit(url).path.lstrip('/')
            return (cls.site / path).read_bytes()

        build_hosted('https://synthetic.web.app', cls.output, cls.root, fetch)

    @classmethod
    def tearDownClass(cls):
        cls.source.cleanup()
        cls.work.cleanup()

    def test_TC_STORY_046_04_every_published_page_has_exactly_one_noindex_meta(self):
        found = pages(self.output)
        self.assertEqual([p.name for p in found], ['index.html'])  # the site is one page; a new page must come with the tag
        for page in found:
            html = page.read_text(encoding='utf-8')
            self.assertEqual(html.count(META), 1, page)
            self.assertEqual(len(META_ANY.findall(html)), 1, page)  # no second, conflicting robots meta
            self.assertLess(html.index(META), html.index('</head>'))
        self.assertEqual((ROOT / 'index.html').read_text(encoding='utf-8').count(META), 1)  # the source of every package

    def test_TC_STORY_046_05_robots_txt_is_at_the_root_and_disallows_everything(self):
        path = self.output / 'robots.txt'
        self.assertTrue(path.is_file())
        self.assertEqual(path.read_bytes(), ROBOTS.encode())
        self.assertEqual([line for line in path.read_text().splitlines() if line.strip()], ['User-agent: *', 'Disallow: /'])
        firebase = json.loads((ROOT / 'firebase.json').read_text())['hosting']
        self.assertNotIn('robots.txt', ' '.join(firebase['ignore']))  # Hosting would not publish it
        self.assertEqual(firebase['public'], 'output/firebase/site')
        self.assertNotIn('X-Robots-Tag', json.dumps(firebase))  # owner decision: meta and robots.txt only
        self.assertNotIn('robots.txt', json.loads((self.output / MANIFEST).read_text())['files'])  # not part of the data manifest

    def test_TC_STORY_046_06_the_package_gets_only_the_meta_tag(self):
        package = Path(tempfile.mkdtemp(dir=self.root))
        prepare_viewer(ROOT, package)
        files = sorted(p.relative_to(package).as_posix() for p in package.rglob('*') if p.is_file())
        self.assertEqual(files, sorted({'index.html', *ASSETS}))  # no robots.txt, nothing else is added
        html = (package / 'index.html').read_text(encoding='utf-8')
        self.assertEqual(html.count(META), 1)
        # the page is the repository page without the tag, byte for byte
        self.assertEqual(html.replace('  ' + META + '\n', '', 1), (ROOT / 'index.html').read_text(encoding='utf-8').replace('  ' + META + '\n', '', 1))
        self.assertFalse(re.search(r'X-Robots-Tag', html))


if __name__ == '__main__':
    unittest.main()
