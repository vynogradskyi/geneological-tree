"""Browser tests of the reduced guest snapshot (STORY-040): the guest view from the reduced files, on the site and from the
`file://` package. Synthetic data only. Run: python3 tests/test_guest_reduced_e2e.py [-k name].

TC-STORY-040-05 (the same view from the full v3 and the reduced snapshot), -06 (the years line rules), -08 (the family mode on the
reduced site, with the network log), -10 (the guest page asks for nothing it should not), -11 (the package opened from a disk).
The family suites of STORY-027..038 run unchanged on the reduced site (tests/test_e2e.py and the other *_e2e.py files: their
site is the reduced one, the mock of the family API serves the snapshot v3 of the same tree). Manual: M-STORY-040-01, the 320 px look
of the package and the real phones.
"""
import json
from pathlib import Path
import re
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_mock
import test_e2e
import test_guest_view_e2e as guest_e2e
from e2e_site import build_site, serve
from test_guest_view_e2e import DESKTOP, LANGS, P, PHONE, GuestCase, special_records

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
SITE_FULL = SITE_REDUCED = URL_FULL = URL_REDUCED = _servers = None
PACKAGE = None
REMOVED_PATHS = re.compile(r'/data/view/details/|/data/tree[./]|/photos/(?!thumb/)')
OUTSIDE = re.compile(r'firebase|googleapis|gstatic|google\.com|/v1/family-tree|\.run\.app|identitytoolkit|securetoken', re.I)


def setUpModule():
    global SITE_FULL, SITE_REDUCED, URL_FULL, URL_REDUCED, _servers, PACKAGE
    test_e2e.setUpModule()
    SITE_FULL, SITE_REDUCED = (tempfile.TemporaryDirectory(prefix='e2e-site-') for _ in range(2))
    build_site(SITE_FULL.name, config=family_mock.CONFIG, edit=special_records, legacy_v3=True)   # before STORY-040: Details and full dates
    build_site(SITE_REDUCED.name, config=family_mock.CONFIG, edit=special_records)               # the published format
    _servers = [serve(SITE_FULL.name), serve(SITE_REDUCED.name)]
    URL_FULL, URL_REDUCED = (server.__enter__() for server in _servers)


def tearDownModule():
    for server in _servers:
        server.__exit__(None, None, None)
    for site in (SITE_FULL, SITE_REDUCED):
        site.cleanup()
    if PACKAGE:
        PACKAGE.cleanup()
    test_e2e.tearDownModule()


def view_state(ui):
    """What the guest sees: the text lines of every card, its box, the layout of the model."""
    cards = {p: ui.line_text(p) for p in P.values()}
    boxes = {p: {k: round(v, 1) for k, v in ui.rect(p).items()} for p in P.values()}
    layout = ui.page.evaluate('JSON.stringify([window.GENEALOGY.nodes, window.GENEALOGY.edges, window.GENEALOGY.width, window.GENEALOGY.height])')
    return cards, boxes, layout


class SameView(GuestCase):
    def test_TC_STORY_040_05_the_reduced_snapshot_renders_the_same_as_the_full_one_in_four_languages(self):
        for lang in LANGS:
            states, related = [], []
            for base in (URL_FULL, URL_REDUCED):
                ui = self.guest(base=base, lang=lang)
                states.append(view_state(ui))
                ui.click_card(P[5])
                related.append((ui.selected(), ui.related()))
                self.assertTrue(related[-1][1], 'a selected person highlights relatives')
                ui.close()
                self.ui = None
            self.assertEqual(states[0][0], states[1][0], f'card text {lang}')
            self.assertEqual(states[0][1], states[1][1], f'card boxes {lang}')
            self.assertEqual(states[0][2], states[1][2], f'layout and connection points {lang}')
            self.assertEqual(related[0], related[1], f'highlight {lang}')

    def test_TC_STORY_040_06_the_years_line_follows_the_rules_without_a_day_or_a_month(self):
        """The years line of the reduced page, against the years, notes and living flag of the FULL snapshot (not of its own files)."""
        for lang in LANGS:
            ui = self.guest(base=URL_REDUCED, lang=lang)
            cards = json.loads((Path(SITE_FULL.name) / f'data/view/people.{lang}.json').read_text())['people']
            seen = set()
            for pid, card in cards.items():
                born, died = card.get('birthYear'), card.get('deathYear')
                birth = ('~' if card.get('birthDateNote') else '') + (str(born) if born else '?')
                death = '...' if card.get('isLiving') else ('~' if card.get('deathDateNote') else '') + (str(died) if died else '?')
                line = ui.line_text(pid)[2].replace(' ', '').replace('\u00a0', '')
                self.assertEqual(line, f'{birth}–{death}', (lang, pid, line))
                seen.add(('?' in line, '...' in line, '~' in line))
                self.assertNotRegex(' '.join(ui.line_text(pid)), r'\d{1,2}[./-]\d{1,2}', (lang, pid))
            self.assertGreaterEqual(len(seen), 3, 'the fixture has unknown, living and approximate years')
            ui.close()
            self.ui = None


class Requests(GuestCase):
    def test_TC_STORY_040_10_the_guest_asks_for_nothing_it_should_not(self):
        for viewport, mobile in ((DESKTOP, False), (test_e2e.PHONE, True)):  # 1280x800 and 390x844
            ui = self.guest(viewport, mobile, base=URL_REDUCED, open=False)
            responses = []
            ui.page.on('response', lambda r: responses.append((r.status, r.url)))
            ui.open()
            ui.page.select_option('#guest-language', 'ru')
            ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "ru"')
            ui.click_card(P[5])
            ui.click_card(P[5])
            ui.page.mouse.click(*ui.empty_spot())
            ui.page.wait_for_timeout(300)
            before = list(ui.requests)
            self.assertFalse([u for u in before if OUTSIDE.search(u) and not u.startswith(URL_REDUCED + 'web/')], before)
            self.assertFalse([u for u in before if 'firebase' in u.lower()], 'no Firebase SDK before the sign-in')
            self.assertFalse([u for u in before if REMOVED_PATHS.search(u)], 'no removed path is requested')
            self.assertFalse([r for r in responses if r[0] >= 400 and not r[1].endswith(('favicon.ico', '/api/state'))], responses)
            self.assertEqual(ui.mock.requests(), [], 'no request to Firebase, Storage or the API')
            self.assertEqual(ui.errors, [], 'no console error')  # the tearDown checks it again after the sign-in
            ui.sign_in('member', '#guest-sign-in')  # BUG-009: the pointer enters the button, the preload ends, then the click
            ui.wait_family()
            self.assertTrue([u for u in ui.requests if 'firebase-auth' in u], 'the sign-in loads the SDK only at the click')
            self.assertTrue(ui.mock.requests('api'), 'the family mode asks the API')
            ui.close()
            self.ui = None

    def test_TC_STORY_040_08_the_family_mode_on_the_reduced_site_makes_no_request_to_a_removed_file(self):
        """A signed-in member of the reduced site gets the full card and Details (full dates) from the API, never from a snapshot file."""
        ui = self.guest(base=URL_REDUCED)
        ui.sign_in('member', '#guest-sign-in')
        ui.wait_family()
        ui.open_details(P[1])
        ui.page.wait_for_function('document.getElementById("person-details").innerText.includes("14.05.2010")', timeout=15000)
        self.assertFalse([u for u in ui.requests if REMOVED_PATHS.search(u)], 'a removed file is requested')
        self.assertTrue(ui.mock.requests('api', '/details'), 'Details come from the API')
        self.assertIn('Notatka testowa', ui.page.inner_text('#person-details'))  # a Details field the guest snapshot no longer has
        ui.page.click('#close-person')
        ui.page.click('#family-sign-out')
        ui.page.wait_for_selector('.guest-card')
        self.assertFalse([u for u in ui.requests if REMOVED_PATHS.search(u)])


class PackagePage(guest_e2e.GuestPage):
    """A guest page without the mock of the family API: the package opened from a disk has no sign-in and no outside address."""

    def __init__(self, viewport=DESKTOP, mobile=False, **kwargs):
        test_e2e.Page.__init__(self, viewport, mobile, classic=False, **kwargs)
        self.requests = []
        self.page.on('request', lambda request: self.requests.append(request.url))
        self.allowed = []


class Package(GuestCase):
    """TC-STORY-040-11: the ZIP of a build, unpacked into a clean folder, opened from a disk."""

    @classmethod
    def setUpClass(cls):
        global PACKAGE
        import test_guest_snapshot_reduced as reduced
        from build_readonly import build_readonly
        PACKAGE = tempfile.TemporaryDirectory(dir=ROOT / 'tmp')
        root = Path(PACKAGE.name) / 'root'
        reduced.write_root(root)
        site, archive, _ = build_readonly(root)
        cls.folder = Path(PACKAGE.name) / 'unpacked'
        with zipfile.ZipFile(archive) as zipped:
            cls.names = zipped.namelist()
            zipped.extractall(cls.folder)
        cls.server = serve(cls.folder)
        cls.url = cls.server.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.server.__exit__(None, None, None)

    def package(self, base, lang=None):
        self.ui = PackagePage(base=base)
        if lang:
            self.ui.context.add_init_script(f'localStorage.setItem("genealogy-language", "{lang}")')
        self.page = self.ui.page
        return self.ui

    def test_TC_STORY_043_07_the_package_keeps_the_language_with_or_without_a_query(self):
        base = f'file://{self.folder}/'
        ui = self.package(base)
        ui.open('index.html')
        ui.page.select_option('#guest-language', 'ru')
        ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "ru"')
        ui.page.reload()
        ui.page.wait_for_selector('.guest-card')
        ui.page.wait_for_function('window.GENEALOGY?.cardsLanguage')
        self.assertEqual(ui.page.evaluate('[document.documentElement.lang, GenealogyI18n.language]'), ['ru', 'ru'])  # the saved choice, no query needed
        ui.open('index.html?lang=en')  # a query on file:// is handled the same way, if the browser accepts it
        accepted = ui.page.evaluate('location.search') == '?lang=en'
        expected = 'en' if accepted else 'ru'
        self.assertEqual(ui.page.evaluate('[document.documentElement.lang, GenealogyI18n.language, GENEALOGY.cardsLanguage]'), [expected] * 3)
        # Chrome keeps the query of a file:// address; another browser may drop it (then the saved choice is shown; not verified there)
        self.assertTrue(all(url.startswith(('file://', 'data:', 'blob:')) for url in ui.requests), ui.requests)

    def test_TC_STORY_040_11_the_package_from_a_disk_shows_the_same_guest_view_as_the_site(self):
        base = f'file://{self.folder}/'
        self.assertFalse([n for n in self.names if n.lower().endswith('.pdf')], 'no PDF in the package')
        self.assertFalse([n for n in self.names if n.startswith('data/view/details') or n.startswith('data/tree')])
        for lang in LANGS:
            states = []
            for where in (base, self.url):
                ui = self.package(where, lang)
                ui.open('index.html')
                if where == base:
                    self.assertTrue(all(url.startswith(('file://', 'data:', 'blob:')) for url in ui.requests), ui.requests)
                cards = {p: ui.line_text(p) for p in P.values()}
                layout = ui.page.evaluate('JSON.stringify([window.GENEALOGY.nodes, window.GENEALOGY.edges])')
                states.append((cards, layout))
                self.assertEqual(ui.line_text(P[1])[0], f'KEEPFIRST_{lang}_{P[1]}')
                self.assertEqual(ui.line_text(P[1])[3], f'KEEPCITY_{lang}_{P[1]}')
                self.assertEqual(ui.page.locator('#guest-sign-in').is_visible(), False, 'a package has no sign-in')
                ui.close()
                self.ui = None
            self.assertEqual(states[0], states[1], f'{lang}: the package and the site show the same view')

    def test_TC_STORY_040_11_the_package_fits_a_phone(self):
        """390x844: the guest view of the package, no horizontal scroll, no console error (the 320 px look is manual)."""
        ui = self.package(f'file://{self.folder}/')
        ui.close()
        self.ui = PackagePage(PHONE, True, base=f'file://{self.folder}/')
        self.page = self.ui.page
        self.ui.open('index.html')
        self.assertEqual(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'), True)
        self.assertEqual(self.ui.line_text(P[1])[0], f'KEEPFIRST_pl_{P[1]}')
        self.assertEqual(self.page.locator('#guest-sign-in').is_visible(), False)

    def test_TC_STORY_040_11_the_package_shows_portraits_from_its_own_thumbnails_and_switches_language(self):
        ui = self.package(f'file://{self.folder}/').open('index.html')
        ui.page.wait_for_function('document.querySelectorAll(".guest-card img.gc-portrait").length > 0', timeout=15000)
        self.assertTrue(ui.page.evaluate('[...document.querySelectorAll(".guest-card img.gc-portrait")].every(i => i.src.startsWith("blob:") && i.naturalWidth > 0)'))
        ui.page.select_option('#guest-language', 'uk')
        ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "uk" && document.querySelectorAll(".gc-skeleton").length === 0')
        self.assertEqual(ui.line_text(P[1])[0], f'KEEPFIRST_uk_{P[1]}')


    def test_TC_STORY_044_05_the_package_is_the_guest_view_and_has_the_same_background_as_the_site(self):
        """TC-STORY-044-05: the package from a disk IS the guest view (STORY-040: the same view as the site), so it shows the calmer background
        and the paper panel exactly as the site does; the values are equal on both (this differs from the wording of criterion 6, see the card)."""
        values = []
        for where in (f'file://{self.folder}/', self.url):
            ui = self.package(where)
            ui.open('index.html')
            values.append(ui.page.evaluate("""() => { const b = getComputedStyle(document.body, '::before'), p = document.querySelector('.guest-panel').getBoundingClientRect();
                return [b.filter, b.backgroundImage.replace(/url\\([^)]*\\)/g, 'url'), b.top, getComputedStyle(document.querySelector('.guest-panel')).backgroundImage, p.width, p.height, document.getElementById('world').firstElementChild.className]; }"""))
            ui.close()
            self.ui = None
        self.assertEqual(values[0], values[1])
        self.assertEqual(values[0][0], 'saturate(0.7) blur(2px)')


if __name__ == '__main__':
    unittest.main()
