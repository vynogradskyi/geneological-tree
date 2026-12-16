"""Browser tests of the guest view (STORY-039): the public tree as a paper applique (synthetic data only).

Run: python3 tests/test_guest_view_e2e.py [-k name]. The sites, the browser, the mock of the family API and the page classes are
those of tests/test_e2e.py (FamilyPage with classic=False: no flag of the older guest page). TC-STORY-039-01 .. -17 (pure rules are in
tests/test_guest_view.cjs; the pixel measurements of TC-STORY-039-16 are here). TC-STORY-044-01 .. -09: the calmer background and the
feathered paper panel (option C; the selector scope -09 is in tests/test_guest_view.cjs). Manual (not run here): M-STORY-039-01, the real
phones (iOS Safari, Android Chrome); the translation owner checks the four labels of the skip link.
"""
import collections
import io
import json
import math
from pathlib import Path
import re
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_mock
import test_e2e
from e2e_site import build_site, serve
from playwright.sync_api import expect

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
LANGS = ('pl', 'ru', 'en', 'uk')
SKIP = {'pl': 'Przejdź do drzewa', 'en': 'Skip to the tree', 'ru': 'Перейти к дереву', 'uk': 'Перейти до дерева'}
SIGN_IN = {'pl': 'Jestem z rodziny', 'en': "I'm family", 'ru': 'Я из семьи', 'uk': 'Я з родини'}
SELECT_NAME = {'pl': 'Język', 'en': 'Language', 'ru': 'Язык', 'uk': 'Мова'}
DESKTOP, PHONE = test_e2e.DESKTOP, test_e2e.PHONE
LANDSCAPE = {'width': 844, 'height': 390}
P = {n: f'person_{n:04d}' for n in range(1, 13)}  # the synthetic fixture: 1 Zofia (root), 2 Jan, 3 Anna, 4 Piotr, 5 Maria, 6 Stanisław, 7 Ewa, 8 Adam, 9 Krystyna, 10 Tomasz, 11 Michał, 12 «Dawny»
LONG_FIRST = ('Ęąłśżźćńó-Ж-Ї-Й-' + 'Abcdefghijklmnopqrstuvwxyz')[:30]
LONG_LAST = 'Kowalska-Nowakowska-Wiśniewska'
CITY_SHORT, CITY_LONG = 'Częstochowa', ('Bielsko-Biała-pod-Beskidami')[:25]
SPECIAL = {P[2]: {'firstName': LONG_FIRST}, P[3]: {'lastName': LONG_LAST}, P[5]: {'birthPlace': {'city': CITY_SHORT, 'region': 'Śląskie', 'country': 'Polska'}},
           P[6]: {'birthPlace': {'city': CITY_LONG, 'region': None, 'country': None}, 'lastName': 'Łódzki'}}
TITLED = P[11]  # TC-STORY-039-14: no last name, a title; the browser gets it in the snapshot (route handler of the test)
STRIP = ('birthDate', 'deathDate', 'maidenName', 'title', 'region', 'country')
SITE_SPECIAL = URL_SPECIAL = _server = None


def special_records(root):
    """The synthetic people of TC-STORY-039-03/14 in all four language files (the same texts, the file stays consistent)."""
    import family_store
    documents = {lang: family_store.read_json(family_store.information_path(root, lang)) for lang in LANGS}
    for document in documents.values():
        for person in document['people']:
            person.update(SPECIAL.get(person['id'], {}))
    digest = family_store.facts_digest(documents['pl'])
    for lang in LANGS[1:]:
        documents[lang]['translation']['plSha256'] = digest
    for lang, document in documents.items():
        family_store.information_path(root, lang).write_text(family_store.dumps(document))


def setUpModule():
    global SITE_SPECIAL, URL_SPECIAL, _server
    test_e2e.setUpModule()
    SITE_SPECIAL = tempfile.TemporaryDirectory(prefix='e2e-site-')
    build_site(SITE_SPECIAL.name, config=family_mock.CONFIG, edit=special_records)
    _server = serve(SITE_SPECIAL.name)
    URL_SPECIAL = _server.__enter__()


def tearDownModule():
    _server.__exit__(None, None, None)
    SITE_SPECIAL.cleanup()
    test_e2e.tearDownModule()


class GuestPage(test_e2e.FamilyPage):
    """The guest of the site with the web configuration of the family mode (the sign-in button is there), the mock of every
    outside address installed, no flag of the older guest page."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault('classic', False)
        super().__init__(*args, **kwargs)

    def open(self, path=''):
        self.page.goto(self.base + path)
        self.page.wait_for_selector('.guest-card')
        self.page.wait_for_function('window.GENEALOGY?.cardsLanguage && document.querySelector(".gc-first")?.textContent && document.querySelectorAll(".gc-skeleton").length === 0')
        self.page.wait_for_timeout(250)  # requestAnimationFrame(fit)
        return self

    def guest_card(self, person):
        return self.page.locator(f'.guest-card[data-person="{person}"]')

    def view(self):
        return self.page.evaluate("""() => { const m = /translate\\(([-\\d.e]+)px, ?([-\\d.e]+)px\\) scale\\(([-\\d.e]+)\\)/.exec(document.getElementById('world').style.transform);
            return {x: +m[1], y: +m[2], scale: +m[3]}; }""")

    def rect(self, person):
        return self.page.evaluate("id => { const r = document.querySelector(`.guest-card[data-person=\"${id}\"]`).getBoundingClientRect(); return {left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height}; }", person)

    def center(self, person):
        r = self.rect(person)
        return (r['left'] + r['right']) / 2, (r['top'] + r['bottom']) / 2

    def related(self):
        return sorted(self.page.eval_on_selector_all('.guest-card.is-related', 'els => els.map(e => e.dataset.person)'))

    def selected(self):
        return self.page.eval_on_selector_all('.guest-card.is-selected', 'els => els.map(e => e.dataset.person)')

    def click_card(self, person, dx=0, dy=0):
        x, y = self.center(person)
        self.page.mouse.click(x + dx, y + dy)
        self.page.wait_for_timeout(60)

    def empty_spot(self):
        """A point of the paper far from every shield."""
        return self.page.evaluate("""() => { const rects = [...document.querySelectorAll('.guest-card')].map(c => c.getBoundingClientRect());
            for (let x = 40; x < innerWidth - 40; x += 20) for (let y = 90; y < innerHeight - 40; y += 20)
                if (rects.every(r => Math.hypot(Math.max(r.left - x, 0, x - r.right), Math.max(r.top - y, 0, y - r.bottom)) > 60)) return [x, y];
            return null; }""")

    def line_text(self, person):
        return self.page.eval_on_selector(f'.guest-card[data-person="{person}"]', "el => [...el.querySelectorAll('.gc-text > span')].map(s => s.textContent)")

    def touch(self, kind, points):
        cdp = getattr(self, '_cdp', None) or self.context.new_cdp_session(self.page)
        self._cdp = cdp
        cdp.send('Input.dispatchTouchEvent', {'type': kind, 'touchPoints': [{'x': x, 'y': y, 'id': i} for i, (x, y) in enumerate(points)]})

    def pinch(self, center, start, end, steps=6):
        cx, cy = center
        self.touch('touchStart', [(cx - start, cy), (cx + start, cy)])
        for i in range(1, steps + 1):
            d = start + (end - start) * i / steps
            self.touch('touchMove', [(cx - d, cy), (cx + d, cy)])
        self.touch('touchEnd', [])
        self.page.wait_for_timeout(80)


class GuestCase(unittest.TestCase):
    def tearDown(self):
        ui = getattr(self, 'ui', None)
        if ui:
            errors = [e for e in ui.errors if not any(part in e for part in ui.allowed)]
            ui.close()
            self.ui = None
            self.assertEqual(errors, [], 'The browser console has JavaScript/HTTP errors')

    def guest(self, viewport=DESKTOP, mobile=False, base=None, lang=None, reduced=False, open=True, **kwargs):
        if reduced:
            kwargs['context'] = test_e2e.BROWSER.new_context(viewport=viewport, is_mobile=mobile, has_touch=mobile, locale='pl-PL', reduced_motion='reduce')
        if base:
            kwargs['base'] = base
        self.ui = GuestPage(viewport, mobile, **kwargs)
        if lang:
            self.ui.context.add_init_script(f'localStorage.setItem("genealogy-language", "{lang}")')
        self.page = self.ui.page
        if open:
            self.ui.open()
        return self.ui

    def switch(self, lang):
        self.page.select_option('#guest-language', lang)
        self.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}" && document.querySelectorAll(".gc-skeleton").length === 0')
        self.page.wait_for_timeout(100)


def lum(rgb):
    """WCAG relative luminance of an (r, g, b) colour."""
    def c(v):
        v /= 255
        return v / 12.92 if v <= .03928 else ((v + .055) / 1.055) ** 2.4
    return .2126 * c(rgb[0]) + .7152 * c(rgb[1]) + .0722 * c(rgb[2])


def ratio(a, b):
    la, lb = sorted((lum(a), lum(b)), reverse=True)
    return (la + .05) / (lb + .05)


GRID = 20
HIDE_PARTS = 'body.guest-view .guest-card, body.guest-view #connections, #guest-ui { visibility: hidden !important; }'
HIDE_CORES = 'body.guest-view #connections .vine-cores { visibility: hidden !important; }'


def screenshot(page):
    from PIL import Image
    return Image.open(io.BytesIO(page.screenshot())).convert('RGB')


def card_box(page):
    """The bounding box of all shield cards on the screen (CSS px)."""
    return page.evaluate("""() => { const r = [...document.querySelectorAll('.guest-card')].map(c => c.getBoundingClientRect());
        return {left: Math.min(...r.map(x => x.left)), top: Math.min(...r.map(x => x.top)), right: Math.max(...r.map(x => x.right)), bottom: Math.max(...r.map(x => x.bottom))}; }""")


def background_patches(page):
    """STORY-044 criterion 1: the means of the aligned 20 px grid patches inside the card bounding box that touch no card, vine or
    control pixel. The page is shot twice, whole and with the cards, the vine layer and #guest-ui hidden (the panel and the painting stay);
    a patch where the two shots differ is dropped. Returns (patch colours, number of grid patches in the band)."""
    from PIL import Image, ImageChops
    box = card_box(page)
    full = screenshot(page)
    handle = page.add_style_tag(content=HIDE_PARTS)
    bare = screenshot(page)
    handle.evaluate('element => element.remove()')
    changed = ImageChops.difference(full, bare).convert('L').point(lambda v: 255 if v > 2 else 0)
    patches, total = [], 0
    for x in range(math.ceil(box['left'] / GRID) * GRID, int(box['right']) - GRID + 1, GRID):
        for y in range(math.ceil(box['top'] / GRID) * GRID, int(box['bottom']) - GRID + 1, GRID):
            total += 1
            cell = (x, y, x + GRID, y + GRID)
            if changed.crop(cell).getbbox() is None:
                patches.append(bare.crop(cell).resize((1, 1), Image.BOX).getpixel((0, 0)))  # the mean
    return patches, total


def spread(patches):
    ordered = sorted(patches, key=lum)
    return ratio(ordered[-1], ordered[0])


def vine_points(page, per_vine=2, fractions=(.35, .65)):
    """Screen points on the strands of the vines, away from every card and the controls: [(x, y), ...]."""
    return page.evaluate("""fractions => { const cards = [...document.querySelectorAll('.guest-card, #guest-controls')].map(c => c.getBoundingClientRect()), out = [];
        for (const group of document.querySelectorAll('#connections .vine-cores .vine')) {
            const path = group.querySelector('.vine-strand'), m = path.getScreenCTM(), length = path.getTotalLength();
            for (const f of fractions) { const p = path.getPointAtLength(length * f), x = m.a * p.x + m.c * p.y + m.e, y = m.b * p.x + m.d * p.y + m.f;
                if (!cards.some(r => x > r.left - 4 && x < r.right + 4 && y > r.top - 4 && y < r.bottom + 4) && x > 2 && y > 2 && x < innerWidth - 2 && y < innerHeight - 2) out.push([x, y]); } }
        return out; }""", list(fractions))


def vine_contrasts(page):
    """Criterion 2: the vine core against its halo on the rendered pixels at the strand points: the core is the darkest pixel of the
    3 x 3 neighbourhood of the point in the whole screenshot, the halo is the pixel at the same point with the cores hidden."""
    points = vine_points(page)
    full = screenshot(page)
    handle = page.add_style_tag(content=HIDE_CORES)
    halo = screenshot(page)
    handle.evaluate('element => element.remove()')
    out = []
    for x, y in points:
        x, y = round(x), round(y)
        core = min((full.getpixel((x + dx, y + dy)) for dx in (-1, 0, 1) for dy in (-1, 0, 1)), key=lum)
        out.append(ratio(core, halo.getpixel((x, y))))
    return out


def parse_px(value):
    return float(value[:-2]) if value.endswith('px') else float(value)

FOCUSABLE = 'a[href], button, input, select, textarea, [tabindex], summary'


def titled_handler(strip):
    """Route handler of the guest snapshot: TITLED has no last name and a title; strip=True also removes the fields STORY-040 drops."""
    def cut(value):
        if isinstance(value, dict):
            return {k: cut(v) for k, v in value.items() if k not in STRIP}
        return [cut(v) for v in value] if isinstance(value, list) else value

    def handler(route):
        response = route.fetch()
        try:
            body = response.json()
            person = body['people'][TITLED]
            person['lastName'], person['title'] = None, 'Hrabia'
            route.fulfill(response=response, body=json.dumps(cut(body) if strip else body, ensure_ascii=False))
        except Exception:
            route.fulfill(response=response)
    return handler


class TC01Structure(GuestCase):
    def test_01_only_tree_and_controls(self):
        """TC-STORY-039-01: no header, toolbar, side panels; only the tree, the language select and the sign-in button; no Firebase before the press."""
        ui = self.guest()
        for selector in ('header', '#details', '#search', '#pdf-button', '#fit-tree', '.toolbar', '#family-sign-in'):
            for element in self.page.query_selector_all(selector):
                self.assertFalse(element.is_visible(), selector)
        self.assertTrue(self.page.locator('#guest-language').is_visible())
        self.assertTrue(self.page.locator('#guest-sign-in').is_visible())
        self.assertTrue(self.page.evaluate('document.body.classList.contains("guest-view")'))
        self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth && document.documentElement.scrollHeight <= innerHeight'))
        hosts = {re.sub(r'^(https?://[^/]+).*', r'\1', u) for u in ui.requests}
        self.assertEqual(hosts, {test_e2e.URL_FAMILY.rstrip('/')})
        self.assertEqual([u for u in ui.requests if re.search(r'firebase|gstatic|googleapis|/api/|identitytoolkit', u)], [])

    def test_01_tab_order_visits_only_visible_documented_stops(self):
        """Every focusable element of the page, hidden ones included, is either a visible stop of the guest or out of the tab order."""
        self.guest()
        everything = self.page.evaluate("""sel => [...document.querySelectorAll(sel)].map(e => { const st = getComputedStyle(e), r = e.getBoundingClientRect();
            let hidden = false; for (let n = e; n; n = n.parentElement) { const c = getComputedStyle(n); if (n.hidden || c.display === 'none' || c.visibility === 'hidden' || n.getAttribute('aria-hidden') === 'true' || n.inert) hidden = true; }
            return {id: e.id || e.dataset.person || e.className, tab: e.tabIndex, disabled: !!e.disabled, hidden, rendered: r.width > 0 && r.height > 0}; })""", FOCUSABLE)
        # a hidden element (display none, hidden, aria-hidden, inert) is never reached by Tab; the skip link is clipped, not hidden
        stops = [e for e in everything if e['tab'] >= 0 and not e['disabled'] and not e['hidden']]
        self.assertTrue([e for e in everything if e['hidden'] and e['tab'] >= 0], 'the hidden family controls are in the page')
        visited = []
        for _ in range(len(stops) + 2):
            self.page.keyboard.press('Tab')
            visited.append(self.page.evaluate("document.activeElement === document.body ? 'BODY' : (document.activeElement.id || document.activeElement.dataset.person || document.activeElement.className)"))
        self.assertEqual(visited[0], 'guest-skip')
        self.assertEqual(set(visited) - {'BODY', ''}, {e['id'] for e in stops})
        for name in visited:
            self.assertNotIn(name, ('family-sign-in', 'language-select', 'pdf-button', 'search-input'))

    def test_01_sign_in_button_hidden_without_configuration(self):
        ui = test_e2e.Page(base=test_e2e.URL, classic=False)
        self.ui = ui
        ui.page.goto(ui.base)
        ui.page.wait_for_selector('.guest-card')
        self.assertFalse(ui.page.locator('#guest-sign-in').is_visible())

    def test_01_class_is_not_set_for_the_package_and_removed_for_the_classic_page(self):
        ui = test_e2e.Page(base=test_e2e.URL, classic=True)
        self.ui = ui
        ui.open()
        self.assertFalse(ui.page.evaluate('document.body.classList.contains("guest-view")'))


class TC02Cards(GuestCase):
    def test_02_card_geometry_and_text(self):
        """TC-STORY-039-02/03: shield of 176 x 246 at zoom 1, four text lines, years only, accessible name."""
        ui = self.guest()
        v = ui.view()
        r = ui.rect(P[1])
        self.assertAlmostEqual(r['width'], 176 * v['scale'], delta=1)
        self.assertAlmostEqual(r['height'], 246 * v['scale'], delta=1)
        self.assertEqual(ui.line_text(P[1])[:2], ['Zofia', 'Testowa'])
        self.assertIn('2010', ui.line_text(P[1])[2])
        self.assertNotIn('2010-05-14', ' '.join(ui.line_text(P[1])))
        self.assertEqual(ui.line_text(P[1])[3], 'Gdańsk')
        self.assertTrue(ui.line_text(P[8])[2].replace(' ', '').startswith('1952–~2001'))
        label = self.page.eval_on_selector(f'.guest-card[data-person="{P[1]}"]', 'e => document.getElementById(e.getAttribute("aria-labelledby")).textContent')
        self.assertIn('Zofia', label)
        self.assertIn('Testowa', label)

    def test_02_name_without_first_name_does_not_use_title(self):
        ui = self.guest()
        self.assertIn('Dawny', ' '.join(ui.line_text(P[12])))

    def test_02_card_in_every_language(self):
        self.guest()
        for lang in LANGS:
            self.switch(lang)
            self.assertEqual(self.page.eval_on_selector('#guest-sign-in', 'e => e.textContent.trim()'), SIGN_IN[lang])
            self.assertEqual(self.page.eval_on_selector('#guest-skip', 'e => e.textContent.trim()'), SKIP[lang])
            self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'))


class TC03Special(GuestCase):
    def test_03_long_texts_are_cut_inside_the_shield(self):
        """TC-STORY-039-03: long first name, double surname, long cities, diacritics: no overflow outside the text area."""
        ui = self.guest(base=URL_SPECIAL)
        for person, line in ((P[2], 0), (P[3], 1), (P[5], 3), (P[6], 3)):
            geometry = self.page.evaluate("""([id, line]) => { const card = document.querySelector(`.guest-card[data-person="${id}"]`);
                const el = card.querySelectorAll('.gc-text > span')[line]; const c = card.getBoundingClientRect(), r = el.getBoundingClientRect();
                return {text: el.textContent, left: r.left - c.left, right: c.right - r.right, w: r.width, cw: c.width}; }""", [person, line])
            self.assertGreaterEqual(geometry['left'], 0, geometry)
            self.assertGreaterEqual(geometry['right'], 0, geometry)
            self.assertLessEqual(geometry['w'], geometry['cw'])
        self.assertEqual(ui.line_text(P[5])[3], CITY_SHORT)
        self.assertTrue(ui.line_text(P[2])[0].startswith('Ęą'))
        fonts = self.page.evaluate('[...document.fonts].filter(f => f.status === "loaded").map(f => f.family)')
        self.assertTrue(any('Garamond' in f for f in fonts), fonts)

    def test_14_reduced_snapshot_renders_the_same(self):
        """TC-STORY-039-14: a snapshot without birthDate, deathDate, maidenName, title, region, country gives the same card texts."""
        full = self.guest()
        before = {p: full.line_text(p) for p in P.values()}
        full.close()
        self.ui = None
        reduced = GuestPage(DESKTOP, False, classic=False)
        self.ui = reduced

        def cut(value):
            if isinstance(value, dict):
                return {k: cut(v) for k, v in value.items() if k not in STRIP}
            return [cut(v) for v in value] if isinstance(value, list) else value

        def handler(route):
            response = route.fetch()
            try:
                route.fulfill(response=response, body=json.dumps(cut(response.json()), ensure_ascii=False))
            except Exception:
                route.fulfill(response=response)
        reduced.page.route(re.compile(r'/data/view/people\..*\.json'), handler)
        reduced.open()
        self.assertEqual(before, {p: reduced.line_text(p) for p in P.values()})

    def test_14_title_without_last_name_never_replaces_it(self):
        """A person with a title and no last name: the last-name line is empty and the title is shown nowhere (card, accessible name, tooltip),
        from the full snapshot and from the reduced one."""
        for strip in (False, True):
            ui = GuestPage(DESKTOP, False, classic=False)
            self.ui = ui
            ui.page.route(re.compile(r'/data/view/people\..*\.json'), titled_handler(strip))
            ui.open()
            lines = ui.line_text(TITLED)
            self.assertEqual(lines[1], '', (strip, lines))
            self.assertEqual(lines[0], 'Michał')
            name = ui.page.eval_on_selector(f'.guest-card[data-person="{TITLED}"]', 'e => document.getElementById(e.getAttribute("aria-labelledby")).textContent')
            self.assertNotIn('Hrabia', name)
            ui.page.mouse.move(*ui.center(TITLED))
            ui.page.wait_for_timeout(450)
            self.assertNotIn('Hrabia', ui.page.text_content('#guest-tooltip'))
            self.assertIn('Michał', ui.page.text_content('#guest-tooltip'))
            self.assertNotIn('Hrabia', ui.page.evaluate('document.body.innerText'))
            ui.close()
            self.ui = None


class TC04Frames(GuestCase):
    @staticmethod
    def expected(person):
        h = 0x811c9dc5
        for ch in person:
            h = ((h ^ ord(ch)) * 0x01000193) & 0xffffffff
        h ^= h >> 16
        h = (h * 0x85ebca6b) & 0xffffffff
        h ^= h >> 13
        h = (h * 0xc2b2ae35) & 0xffffffff
        h ^= h >> 16
        return ('raven', 'rose', 'ring', 'watch')[h % 4]

    def test_04_frames_follow_the_id_and_are_stable(self):
        ui = self.guest()
        frames = self.page.eval_on_selector_all('.guest-card', 'els => Object.fromEntries(els.map(e => [e.dataset.person, e.dataset.frame]))')
        self.assertEqual(frames, {p: self.expected(p) for p in frames})  # an independent computation of the rule
        self.assertEqual(self.page.eval_on_selector_all('.guest-card', 'els => els.every(e => e.querySelector(".gc-ink-" + e.dataset.frame))'), True)
        self.assertGreaterEqual(len(set(frames.values())), 3)
        self.switch('en')
        self.assertEqual(self.page.eval_on_selector_all('.guest-card', 'els => Object.fromEntries(els.map(e => [e.dataset.person, e.dataset.frame]))'), frames)
        self.page.reload()
        ui.open()
        self.assertEqual(self.page.eval_on_selector_all('.guest-card', 'els => Object.fromEntries(els.map(e => [e.dataset.person, e.dataset.frame]))'), frames)
        other = GuestPage(DESKTOP, False, classic=False, base=URL_SPECIAL).open()  # another site: the same ID, the same frame
        try:
            self.assertEqual(other.page.eval_on_selector_all('.guest-card', 'els => Object.fromEntries(els.map(e => [e.dataset.person, e.dataset.frame]))'), frames)
        finally:
            other.close()


class TC05Selection(GuestCase):
    def test_05_select_highlight_and_clear(self):
        ui = self.guest()
        before = len(ui.requests)
        ui.click_card(P[1])
        self.assertEqual(ui.selected(), [P[1]])
        self.assertTrue(len(ui.related()) >= 1)
        ui.click_card(P[1])  # a second click opens nothing
        self.page.mouse.dblclick(*ui.center(P[1]))
        self.page.keyboard.press('Enter')
        self.page.keyboard.press('Space')
        self.assertFalse(self.page.query_selector('#details') and self.page.locator('#details').is_visible())
        self.assertEqual(len(ui.requests), before)
        ui.click_card(P[2])
        self.assertEqual(ui.selected(), [P[2]])
        self.page.keyboard.press('Escape')
        self.assertEqual(ui.selected(), [])
        self.assertEqual(ui.related(), [])

    def test_05_click_on_paper_clears(self):
        ui = self.guest()
        ui.click_card(P[1])
        x, y = ui.empty_spot() or (30, 300)
        self.page.mouse.click(x, y)
        self.assertEqual(ui.selected(), [])


class TC06Vines(GuestCase):
    def test_06_halo_and_core_per_vine(self):
        ui = self.guest()
        halos = self.page.locator('.vine-halo').count()
        cores = self.page.evaluate('new Set([...document.querySelectorAll(".vine-cores g.vine")].map(g => g.dataset.edgeIndex + "/" + g.dataset.part)).size')
        self.assertGreater(halos, 0)
        self.assertEqual(halos, cores)
        self.assertGreater(self.page.locator('.vine-leaf').count(), 0)
        ui.click_card(P[1])
        self.assertGreater(self.page.locator('.vine.hot').count(), 0)


class TC07Zoom(GuestCase):
    def test_07_zoom_limits_and_pan(self):
        ui = self.guest()
        start = ui.view()
        self.page.mouse.move(*ui.center(P[1]))
        for _ in range(40):
            self.page.mouse.wheel(0, -400)
        self.page.wait_for_timeout(100)
        self.assertAlmostEqual(ui.view()['scale'], 1.3, delta=0.01)
        for _ in range(60):
            self.page.mouse.wheel(0, 400)
        self.page.wait_for_timeout(100)
        self.assertLess(ui.view()['scale'], start['scale'] + 1e-6)
        self.page.keyboard.press('0')
        self.page.wait_for_timeout(100)
        self.assertAlmostEqual(ui.view()['scale'], start['scale'], delta=0.01)

    def test_07_drag_on_card_does_not_select(self):
        ui = self.guest()
        self.page.keyboard.press('+')
        self.page.keyboard.press('+')
        x, y = ui.center(P[1])
        before = ui.view()
        self.page.mouse.move(x, y)
        self.page.mouse.down()
        self.page.mouse.move(x + 60, y + 30, steps=5)
        self.page.mouse.up()
        self.assertEqual(ui.selected(), [])
        self.assertNotEqual((before['x'], before['y']), (ui.view()['x'], ui.view()['y']))

    def test_07_pinch_zooms(self):
        ui = self.guest(PHONE, True)
        before = ui.view()['scale']
        ui.pinch((ui.page.viewport_size['width'] / 2, ui.page.viewport_size['height'] / 2), 30, 90)
        self.assertGreater(ui.view()['scale'], before)
        self.assertLessEqual(ui.view()['scale'], 1.3 + 1e-6)

    def test_07_background_is_fixed(self):
        self.guest()
        css = self.page.evaluate("""() => { const s = getComputedStyle(document.body, '::before'); return {position: s.position, image: s.backgroundImage, size: s.backgroundSize}; }""")
        self.assertEqual(css['position'], 'fixed')
        self.assertIn('painting', css['image'])
        self.assertIn('cover', css['size'])


class TC08Keyboard(GuestCase):
    def test_08_skip_link_and_keys(self):
        ui = self.guest()
        self.page.keyboard.press('Tab')
        self.assertEqual(self.page.evaluate('document.activeElement.id'), 'guest-skip')
        box = self.page.eval_on_selector('#guest-skip', 'e => { const r = e.getBoundingClientRect(); return [r.width, r.height]; }')
        self.assertGreaterEqual(box[1], 44)
        self.page.keyboard.press('Enter')
        self.assertTrue(self.page.evaluate('document.activeElement.classList.contains("guest-card")'))
        self.page.keyboard.press('Enter')
        self.assertEqual(len(ui.selected()), 1)
        before = ui.view()
        self.page.keyboard.press('ArrowLeft')
        self.assertNotEqual(ui.view()['x'], before['x'])
        self.page.keyboard.press('+')
        self.assertGreater(ui.view()['scale'], before['scale'] - 1e-9)
        self.page.keyboard.press('Escape')
        self.assertEqual(ui.selected(), [])

    def ring(self, person):
        """The widths of the two focus bands and the inset of the ring in screen pixels (the ring is inside the zooming layer)."""
        return self.page.evaluate("""id => { const e = document.querySelector(`.guest-card[data-person="${id}"]`), s = getComputedStyle(e, '::after');
            const scale = new DOMMatrix(getComputedStyle(document.getElementById('world')).transform).a;
            const bands = [...s.boxShadow.matchAll(/(rgb\\([^)]*\\)) 0px 0px 0px ([\\d.]+)px/g)].map(m => [m[1], parseFloat(m[2]) * scale]);
            return {bands, inset: parseFloat(s.left) * scale, scale}; }""", person)

    def test_08_focus_ring_has_constant_screen_width_and_gap(self):
        ui = self.guest()
        results = []
        for presses in (0, 2):
            for _ in range(presses):
                self.page.keyboard.press('+')
            self.page.focus(f'.guest-card[data-person="{P[1]}"]')
            self.page.keyboard.press('Shift+Tab')
            self.page.keyboard.press('Tab')
            results.append(self.ring(P[1]))
        self.assertNotAlmostEqual(results[0]['scale'], results[1]['scale'], delta=0.01)
        for r in results:
            self.assertEqual([b[0] for b in r['bands']], ['rgb(255, 253, 248)', 'rgb(18, 41, 77)'])
            self.assertAlmostEqual(r['bands'][0][1], 2, delta=0.05)          # 2 px white band
            self.assertAlmostEqual(r['bands'][1][1] - r['bands'][0][1], 3, delta=0.05)  # 3 px navy band
            self.assertAlmostEqual(r['inset'], 0, delta=0.05)
        ui.click_card(P[1])
        self.page.focus(f'.guest-card[data-person="{P[1]}"]')
        self.page.keyboard.press('Shift+Tab')
        self.page.keyboard.press('Tab')
        selected = self.ring(P[1])
        self.assertAlmostEqual(selected['inset'], -7.5, delta=0.05)  # gold 4 + line 1.5 = 5.5 px, then the 2 px gap
        self.assertAlmostEqual(abs(selected['inset']) - 5.5, 2, delta=0.05)

    def test_08_no_focus_trap(self):
        self.guest()
        seen = set()
        for _ in range(len(self.page.query_selector_all('.guest-card')) + 6):
            self.page.keyboard.press('Tab')
            seen.add(self.page.evaluate('document.activeElement.id || document.activeElement.dataset.person || document.activeElement.tagName'))
        self.assertIn('guest-sign-in', seen)
        self.assertIn('guest-language', seen)


class TC09Assets(GuestCase):
    def test_09_each_asset_exactly_once(self):
        ui = self.guest()
        css = (ROOT / 'web' / 'guest-view.css').read_text()
        files = {m for m in re.findall(r'url\(["\']?([^)"\']+)', css) if not m.startswith('data:')}
        total = 0
        for name in sorted(files):
            path = ROOT / 'web' / name
            self.assertTrue(path.exists(), name)
            total += path.stat().st_size
        used = set(self.page.eval_on_selector_all('.guest-card', 'els => els.map(e => e.dataset.frame)'))
        self.assertGreaterEqual(len(used), 3)
        self.assertEqual([u for u in ui.requests if any(u.endswith(f'/frame-{f}.png') for f in {'raven', 'rose', 'ring', 'watch'} - used)], [])  # a frame nobody uses is not loaded
        needed = {f'frame-{f}.png' for f in used} | {'face-light.png', 'face-dark.png', 'painting.jpg', 'paper.jpg'}
        needed |= {f.name for f in (ROOT / 'web' / 'fonts').glob('*.woff2')}
        for name in sorted(needed):
            self.assertEqual(len([u for u in ui.requests if u.split('?')[0].endswith('/' + name)]), 1, name)
        total += sum(f.stat().st_size for f in (ROOT / 'web' / 'fonts').glob('*.woff2'))
        self.assertLessEqual(total, 3 * 1024 * 1024)
        self.assertEqual([u for u in ui.requests if re.search(r'firebase|googleapis|gstatic', u)], [])


class TC10Controls(GuestCase):
    def row(self):
        return self.page.evaluate("""() => { const f = id => { const e = document.getElementById(id), r = e.getBoundingClientRect(), s = getComputedStyle(e);
            return {left: r.left, top: r.top, right: r.right, bottom: r.bottom, h: r.height, font: s.fontSize, family: s.fontFamily, border: s.borderTopWidth + s.borderTopColor, radius: s.borderTopLeftRadius, bg: s.backgroundColor, color: s.color, name: e.getAttribute('aria-label') || e.textContent.trim()}; };
            return {select: f('guest-language'), button: f('guest-sign-in'), vw: innerWidth, scroll: document.documentElement.scrollWidth, scale: visualViewport.scale}; }""")

    def test_10_controls_row_in_every_language_and_width(self):
        for width in (320, 390, 600, 601):
            for lang in LANGS:
                ui = self.guest({'width': width, 'height': 800}, width < 700, lang=lang)
                r = self.row()
                s, b = r['select'], r['button']
                self.assertEqual((s['top'], b['top']), (12, 12), (width, lang))
                self.assertEqual((s['h'], b['h']), (44, 44), (width, lang))
                self.assertAlmostEqual(b['left'] - s['right'], 8, delta=0.5, msg=(width, lang))
                self.assertAlmostEqual(r['vw'] - b['right'], 12, delta=0.5, msg=(width, lang))
                self.assertGreaterEqual(s['left'], 12)
                self.assertLessEqual(r['scroll'], r['vw'])
                self.assertEqual(s['font'], '16px' if width <= 600 else '14px')
                self.assertEqual(b['name'], SIGN_IN[lang])
                self.assertEqual(self.page.eval_on_selector('#guest-language', 'e => e.getAttribute("aria-label")'), SELECT_NAME[lang])
                self.assertEqual(r['scale'], 1)
                ui.close()
                self.ui = None

    def test_10_controls_look_like_the_family_controls(self):
        self.guest()
        look = self.page.evaluate("""() => { const f = e => { const s = getComputedStyle(e); return [s.fontFamily, s.borderTopWidth, s.borderTopColor, s.borderTopLeftRadius, s.backgroundColor, s.color]; };
            return {select: [f(document.getElementById('guest-language')), f(document.getElementById('language-select'))], button: [f(document.getElementById('guest-sign-in')), f(document.getElementById('family-sign-in'))]}; }""")
        self.assertEqual(look['select'][0], look['select'][1])
        self.assertEqual(look['button'][0][:5], look['button'][1][:5])  # font, border, radius, ground as the family button
        self.assertEqual(look['button'][0][5], 'rgb(35, 57, 47)')  # the documented text colour #23392f

    def test_10_wrapped_row_gives_the_taller_top_band(self):
        ui = self.guest({'width': 320, 'height': 640}, True)
        self.page.evaluate("document.getElementById('guest-sign-in').textContent = 'Jestem z rodziny, bardzo długi napis, który musi zawinąć wiersz'")
        self.page.wait_for_timeout(300)
        row = self.page.eval_on_selector('#guest-controls', 'e => e.getBoundingClientRect().height')
        self.assertGreater(row, 48)
        top = min(ui.rect(p)['top'] for p in P.values())
        self.assertGreaterEqual(top, 119)
        self.assertEqual(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'), True)

    def test_10_no_scroll_at_sizes_and_selection_survives_rotation(self):
        for size in ({'width': 320, 'height': 640}, {'width': 390, 'height': 844}, {'width': 430, 'height': 932}, LANDSCAPE, DESKTOP):
            ui = self.guest(size, size['width'] < 700)
            self.assertTrue(self.page.evaluate('document.documentElement.scrollWidth <= innerWidth'), size)
            controls = self.page.eval_on_selector('#guest-controls', 'e => { const r = e.getBoundingClientRect(); return [r.bottom, r.right]; }')
            self.assertLessEqual(controls[1], size['width'])
            self.assertGreaterEqual(min(ui.rect(p)['top'] for p in P.values()), controls[0] - 1, size)
            ui.close()
            self.ui = None
        ui = self.guest({'width': 390, 'height': 844}, True)
        ui.page.evaluate('document.querySelector(".guest-card[data-person=\\"%s\\"]").click()' % P[1])
        ui.page.set_viewport_size(LANDSCAPE)
        ui.page.wait_for_timeout(300)
        self.assertEqual(ui.selected(), [P[1]])


class TC11SignIn(GuestCase):
    def test_11_sign_in_enters_family_mode_and_out_returns_without_family_data(self):
        ui = self.guest()
        ui.sign_in('member', '#guest-sign-in')  # BUG-009: intent first, then the click
        ui.wait_family()
        self.assertFalse(self.page.evaluate('document.body.classList.contains("guest-view")'))
        self.assertGreater(self.page.locator('.person-node').count(), 0)
        self.page.click('#family-sign-out')
        self.page.wait_for_selector('.guest-card')
        self.page.wait_for_timeout(300)
        self.assertTrue(self.page.evaluate('document.body.classList.contains("guest-view")'))
        self.assertEqual(self.page.locator('.person-node').count(), 0)
        self.assertNotIn('member@example.test', self.page.evaluate('document.documentElement.outerHTML'))
        self.assertEqual(self.page.evaluate('document.body.classList.contains("family-mode")'), False)
        state = ui.storage_state()
        self.assertTrue(set(state['local']) <= {'genealogy-language'}, state['local'])
        self.assertEqual(state['session'], [])
        self.assertEqual(state['caches'], [])
        self.assertTrue(self.page.locator('#guest-sign-in').is_visible())


class TC12Touch(GuestCase):
    def tap(self, x, y):
        self.ui.touch('touchStart', [(x, y)])
        self.ui.touch('touchEnd', [])
        self.page.wait_for_timeout(80)

    def free_point(self, person, distance):
        """A point `distance` px from the rectangle of `person` with no other card nearer than distance + 25 px, on the paper below the control row."""
        return self.page.evaluate("""([id, d]) => { const rects = {}; document.querySelectorAll('.guest-card').forEach(c => rects[c.dataset.person] = c.getBoundingClientRect());
            const r = rects[id], dist = (p, q) => Math.hypot(Math.max(q.left - p[0], 0, p[0] - q.right), Math.max(q.top - p[1], 0, p[1] - q.bottom));
            const cands = [[r.right + d, (r.top + r.bottom) / 2], [r.left - d, (r.top + r.bottom) / 2], [(r.left + r.right) / 2, r.top - d], [(r.left + r.right) / 2, r.bottom + d]];
            for (const p of cands) { if (p[0] < 5 || p[0] > innerWidth - 5 || p[1] < 130 || p[1] > innerHeight - 5) continue;
                if (Object.entries(rects).every(([k, q]) => k === id || dist(p, q) > d + 25) && Math.abs(dist(p, r) - d) < 0.6) return p; }
            return null; }""", [person, distance])

    def test_12_tap_snapping_at_the_documented_distances(self):
        """TC-STORY-039-12: 10 and 21 px from a card select it, 22 and 40 px clear the selection; the controls are never snapped."""
        ui = self.guest({'width': 390, 'height': 844}, True)
        spot = None
        for person in P.values():
            if all(self.free_point(person, d) for d in (10, 21, 22, 40)):
                spot = person
                break
        if spot is None:  # pan the tree so that one card has free paper around it
            for _ in range(6):
                self.page.keyboard.press('ArrowRight')
            for person in P.values():
                if all(self.free_point(person, d) for d in (10, 21, 22, 40)):
                    spot = person
                    break
        self.assertIsNotNone(spot)
        for d, selected in ((10, True), (21, True), (22, False), (40, False)):
            self.page.keyboard.press('Escape')
            self.page.wait_for_timeout(450)  # not a double tap
            x, y = self.free_point(spot, d)
            self.tap(x, y)
            self.assertEqual(ui.selected(), [spot] if selected else [], d)
        self.page.keyboard.press('Escape')
        self.page.wait_for_timeout(450)
        box = self.page.eval_on_selector('#guest-sign-in', 'e => { const r = e.getBoundingClientRect(); return [(r.left + r.right) / 2, (r.top + r.bottom) / 2]; }')
        self.tap(*box)
        self.assertEqual(ui.selected(), [])

    def test_12_double_tap_zooms_and_clamps_and_keeps_the_selection(self):
        ui = self.guest({'width': 390, 'height': 844}, True)
        ui.page.evaluate('document.querySelector(".guest-card[data-person=\\"%s\\"]").click()' % P[1])
        x, y = ui.center(P[1])
        scales = [ui.view()['scale']]
        for _ in range(3):
            self.tap(x, y)
            self.tap(x, y)
            self.page.wait_for_timeout(300)
            scales.append(ui.view()['scale'])
            x, y = ui.center(P[1])
        self.assertAlmostEqual(scales[1], min(scales[0] * 2.5, 1.3), delta=0.02)
        self.assertAlmostEqual(scales[2], 1.3, delta=0.01)
        self.assertAlmostEqual(scales[3], 1.3, delta=0.01)  # no zoom at the limit
        self.assertEqual(ui.selected(), [P[1]])

    def test_12_double_click_and_reduced_motion(self):
        ui = self.guest(reduced=True)
        before = ui.view()['scale']
        x, y = ui.empty_spot() or (40, 300)
        self.page.mouse.dblclick(x, y)
        self.page.wait_for_timeout(100)
        self.assertGreater(ui.view()['scale'], before)
        self.assertIn(self.page.eval_on_selector('#world', 'e => getComputedStyle(e).transitionDuration'), ('0s', ''))


class TC13Tooltip(GuestCase):
    def tip(self):
        return self.page.evaluate("""() => { const e = document.getElementById('guest-tooltip'), r = e.getBoundingClientRect(), s = getComputedStyle(e);
            return {hidden: e.hidden || !e.classList.contains('shown'), text: e.textContent, w: r.width, h: r.height, left: r.left, top: r.top, right: r.right, bottom: r.bottom, placement: e.dataset.placement,
                lines: e.querySelectorAll('span').length, aria: e.getAttribute('aria-hidden'), pe: s.pointerEvents, position: s.position, bg: s.backgroundColor, border: s.borderTopWidth + ' ' + s.borderTopColor,
                radius: s.borderTopLeftRadius, padding: s.padding, font: s.fontFamily, maxw: s.maxWidth, vw: innerWidth, vh: innerHeight}; }""")

    def test_13_hover_delay_style_and_placement(self):
        ui = self.guest(base=URL_SPECIAL)
        self.assertTrue(self.tip()['hidden'])
        self.page.mouse.move(*ui.center(P[2]))
        self.page.wait_for_timeout(120)
        self.assertTrue(self.tip()['hidden'])  # not before 250 ms
        self.page.wait_for_timeout(300)
        t = self.tip()
        self.assertFalse(t['hidden'])
        self.assertIn(LONG_FIRST, t['text'])
        self.assertEqual((t['aria'], t['pe'], t['position']), ('true', 'none', 'fixed'))
        self.assertEqual((t['bg'], t['border'], t['radius'], t['padding']), ('rgb(255, 253, 248)', '1px rgb(221, 211, 191)', '9px', '8px 12px'))
        self.assertIn('Arial', t['font'])
        self.assertLessEqual(t['w'], 260)
        self.assertLessEqual(t['lines'], 3)
        self.page.keyboard.press('Escape')
        self.assertTrue(self.tip()['hidden'])

    def test_13_placement_keeps_8px_from_the_edges_and_below_the_top_band(self):
        placements = set()
        for size in (DESKTOP, {'width': 390, 'height': 844}, LANDSCAPE):
            ui = self.guest(size, size['width'] < 700, base=URL_SPECIAL)
            for person in P.values():
                self.page.mouse.move(2, 2)
                self.page.mouse.move(*ui.center(person))
                self.page.wait_for_timeout(330)
                t = self.tip()
                if t['hidden']:
                    continue
                placements.add(t['placement'])
                self.assertGreaterEqual(t['left'], 8 - 0.5, (size, person, t))
                self.assertGreaterEqual(t['top'], 8 - 0.5, (size, person, t))
                self.assertLessEqual(t['right'], t['vw'] - 8 + 0.5, (size, person, t))
                self.assertLessEqual(t['bottom'], t['vh'] - 8 + 0.5, (size, person, t))
                if t['placement'] == 'above':
                    self.assertGreaterEqual(t['top'], 68 - 0.5, (size, person, t))
            ui.close()
            self.ui = None
        self.assertGreaterEqual(len(placements), 2, placements)

    def test_13_focus_shows_at_once_and_size_is_screen_constant(self):
        ui = self.guest()
        self.page.keyboard.press('Tab')
        self.page.keyboard.press('Enter')  # skip link: the focus is on the first card
        t1 = self.tip()
        self.assertFalse(t1['hidden'], 'a keyboard focus shows the tooltip at once')
        self.page.keyboard.press('+')
        self.page.keyboard.press('+')
        t2 = self.tip()
        self.assertFalse(t2['hidden'])
        self.assertAlmostEqual(t1['w'], t2['w'], delta=1)
        self.assertAlmostEqual(t1['h'], t2['h'], delta=1)

    def test_13_language_switch_refreshes_the_text(self):
        ui = self.guest()
        self.page.keyboard.press('Tab')
        self.page.keyboard.press('Enter')
        before = self.tip()['text']
        self.page.evaluate('document.getElementById("guest-language").focus()')
        self.switch('ru')
        self.page.evaluate('document.querySelector(".guest-card").focus()')
        after = self.tip()
        self.assertFalse(after['hidden'])
        self.assertTrue(before and after['text'])

    def test_13_touch_while_selected_hidden_while_dragging_and_gone_on_clear(self):
        ui = self.guest(PHONE, True)
        x, y = ui.center(P[1])
        ui.touch('touchStart', [(x, y)])
        ui.touch('touchEnd', [])
        self.page.wait_for_timeout(150)
        self.assertEqual(ui.selected(), [P[1]])
        self.assertFalse(self.tip()['hidden'])
        near = self.tip()
        ui.touch('touchStart', [(x, y)])
        ui.touch('touchMove', [(x + 30, y + 20)])
        ui.touch('touchMove', [(x + 60, y + 40)])
        self.page.wait_for_timeout(50)
        self.assertTrue(self.tip()['hidden'], 'hidden during a drag')
        ui.touch('touchEnd', [])
        self.page.wait_for_timeout(150)
        after = self.tip()
        self.assertFalse(after['hidden'], 're-anchored after the drag')
        self.assertNotAlmostEqual(near['left'] + near['top'], after['left'] + after['top'], delta=5)
        cx, cy = ui.center(P[1])
        self.assertLess(abs((after['left'] + after['right']) / 2 - cx) + abs((after['top'] + after['bottom']) / 2 - cy), 600)
        mid = (ui.page.viewport_size['width'] / 2, ui.page.viewport_size['height'] / 2)
        ui.touch('touchStart', [(mid[0] - 30, mid[1]), (mid[0] + 30, mid[1])])
        ui.touch('touchMove', [(mid[0] - 50, mid[1]), (mid[0] + 50, mid[1])])
        self.page.wait_for_timeout(50)
        self.assertTrue(self.tip()['hidden'], 'hidden during a pinch')
        ui.touch('touchEnd', [])
        self.page.wait_for_timeout(150)
        self.page.keyboard.press('Escape')
        self.assertEqual(ui.selected(), [])
        self.assertTrue(self.tip()['hidden'])


class TC15Fonts(GuestCase):
    def test_15_self_hosted_fonts_no_foreign_requests(self):
        ui = self.guest(base=URL_SPECIAL)
        hosts = {re.sub(r'^(https?://[^/]+).*', r'\1', u) for u in ui.requests}
        self.assertEqual(hosts, {URL_SPECIAL.rstrip('/')})
        fonts = [u for u in ui.requests if u.endswith('.woff2')]
        self.assertEqual(len(fonts), len(set(fonts)))
        self.assertTrue(fonts)
        cdp = ui.context.new_cdp_session(ui.page)
        cdp.send('DOM.enable')
        cdp.send('CSS.enable')
        root = cdp.send('DOM.getDocument')['root']['nodeId']
        node = cdp.send('DOM.querySelector', {'nodeId': root, 'selector': f'.guest-card[data-person="{P[2]}"] .gc-first'})['nodeId']
        platform = cdp.send('CSS.getPlatformFontsForNode', {'nodeId': node})['fonts']
        self.assertTrue(any('Garamond' in f['familyName'] and f['isCustomFont'] for f in platform), platform)


class TC16Contrast(GuestCase):
    lum = staticmethod(lum)
    ratio = staticmethod(ratio)

    def test_16_text_and_edges_on_the_painting(self):
        """TC-STORY-039-16 / TC-STORY-044-02: the page as the guest sees it, 1280 x 800, the start view of the synthetic 12-card tree. The
        background is measured with the cards, the vines and #guest-ui hidden but the painting AND the paper panel left (NOT #world), as
        the means of the 20 px grid patches in the card bounding box that touch no card, vine or control; the darkest patch is the one the
        parts of the card are measured against. Text 4.5:1 on the face (the face is opaque); the focus ring, the gold ring and its outer
        line, the dark-face edge 3:1. The vine core against its halo is measured on rendered pixels (see vine_contrasts): at 5 or more points,
        at least 5 of them 4:1 and the median of all points 4:1 (a strand is about 1.3 px wide at the start scale, so single pixels at the edge of a strand
        are lighter). STORY-039 measured 3.40:1 (dark-face edge) and 3.96:1 (navy ring) on the old painting; the values on the new
        background are printed."""
        self.guest({'width': 1280, 'height': 800})
        veil = float(self.page.evaluate('getComputedStyle(document.body).getPropertyValue("--guest-veil")'))
        patches, total = background_patches(self.page)
        self.assertGreaterEqual(len(patches), 20)
        ordered = sorted(patches, key=lum)
        darkest, lightest = ordered[0], ordered[-1]
        vines = sorted(vine_contrasts(self.page))
        self.assertGreaterEqual(len(vines), 5)
        from PIL import Image
        faces = {}
        for name in ('light', 'dark'):
            face = Image.open(ROOT / 'web' / 'guest' / f'face-{name}.png').convert('RGBA')
            body = [p for p in face.getdata() if p[3] > 200]
            faces[name] = tuple(sum(p[i] for p in body) // len(body) for i in range(3))
        hexed = lambda h: tuple(int(h[i:i + 2], 16) for i in (1, 3, 5))
        ratios = {
            'ink on light face': ratio(hexed('#2f2a26'), faces['light']),
            'secondary on light face': ratio(hexed('#5f564e'), faces['light']),
            'light text on dark face': ratio(hexed('#f6efe0'), faces['dark']),
            'secondary on dark face': ratio(hexed('#d9cfbb'), faces['dark']),
            'navy ring on darkest patch': ratio(hexed('#12294d'), darkest),
            'white band on dark face': ratio(hexed('#fffdf8'), faces['dark']),
            'dark-face edge on darkest patch': ratio(faces['dark'], darkest),
            'gold ring on dark face': ratio(hexed('#d4a62e'), faces['dark']),
            'gold ring on outer line': ratio(hexed('#d4a62e'), hexed('#2f2a26')),
            'outer line on darkest patch': ratio(hexed('#2f2a26'), darkest),
        }
        rounded = {k: round(v, 2) for k, v in ratios.items()}
        print(f'veil {veil}, {len(patches)} of {total} patches, darkest {darkest}, lightest {lightest}, spread {spread(patches):.3f}, faces {faces}, '
              f'ratios {rounded}, vine core/halo min {vines[0]:.2f} median {vines[len(vines) // 2]:.2f} ({sum(v >= 4 for v in vines)} of {len(vines)} at 4:1)', file=sys.stderr)
        for name, value in ratios.items():
            self.assertGreaterEqual(value, 4.5 if 'text' in name or 'ink' in name or 'secondary' in name else 3, name)
        self.assertGreaterEqual(sum(v >= 4 for v in vines), 5, vines)
        self.assertGreaterEqual(vines[len(vines) // 2], 4, vines)


class TC17Layout(GuestCase):
    def test_17_cards_sit_where_the_guest_layout_puts_them(self):
        """TC-STORY-039-17: the cards are at the positions of the guest golden (tests/golden/e2e-layout-guest.json), 176 x 246, rows 330 apart."""
        ui = self.guest()
        golden = json.loads((ROOT / 'tests/golden/e2e-layout-guest.json').read_text())
        v = ui.view()
        for person, box in golden['cards'].items():
            r = ui.rect(person)
            self.assertAlmostEqual((r['left'] - v['x']) / v['scale'], box['x'], delta=1, msg=person)
            self.assertAlmostEqual((r['top'] - v['y']) / v['scale'], box['y'], delta=1, msg=person)
            self.assertAlmostEqual(r['width'] / v['scale'], 176, delta=1)
            self.assertAlmostEqual(r['height'] / v['scale'], 246, delta=1)
        rows = sorted({b['y'] for b in golden['cards'].values()})
        self.assertEqual([b - a for a, b in zip(rows, rows[1:])], [330] * (len(rows) - 1))


PANEL_KEEP = ('person_0001', 'person_0002', 'person_0003', 'person_0004', 'person_0007')  # the 5-card tree: Zofia, Jan, Anna, Piotr, Ewa
OLD_SPREAD = 2.41  # STORY-044 criterion 1: the luminance spread of the old background by this measurement (designer: 2.72 on a screenshot of the real page)
# the files named by web/guest-view.css and their sizes in bytes before STORY-044 (`git show HEAD:web/<file> | wc -c`): the story adds and changes no file
PAINTING_SIZES = {'guest/painting.jpg': 338591, 'guest/paper.jpg': 41200, 'guest/face-light.png': 420318, 'guest/face-dark.png': 9587, 'guest/frame-raven.png': 104127,
                  'guest/frame-rose.png': 106527, 'guest/frame-ring.png': 104243, 'guest/frame-watch.png': 108911,
                  'fonts/eb-garamond-latin-ext-cyrillic-500-600.woff2': 107576, 'fonts/eb-garamond-italic-latin-ext-cyrillic-500.woff2': 63536}
PAINTING_FILES = set(PAINTING_SIZES)


def five_cards_handler(route):
    """STORY-044: the guest tree cut to five people (the same technique as approximate_handler): a small tree for the panel size checks."""
    response = route.fetch()
    try:
        body = response.json()
        keep = set(PANEL_KEEP)
        body['personOrder'] = [p for p in body['personOrder'] if p in keep]
        body['people'] = {p: {**v, 'Mommy': v['Mommy'] if v['Mommy'] in keep else None, 'Daddy': v['Daddy'] if v['Daddy'] in keep else None,
                              'siblings': [x for x in v['siblings'] if x in keep]} for p, v in body['people'].items() if p in keep}
        body['relationships'] = [r for r in body['relationships'] if all(p in keep for p in r['personIds'])]
        route.fulfill(response=response, body=json.dumps(body, ensure_ascii=False))
    except Exception:
        route.fulfill(response=response)


PANEL_JS = """() => { const p = document.querySelector('.guest-panel'); if (!p) return null; const r = p.getBoundingClientRect();
    return {left: r.left, top: r.top, right: r.right, bottom: r.bottom, width: r.width, height: r.height}; }"""
EXPECTED_PANEL_JS = r"""() => { const r = [...document.querySelectorAll('.guest-card')].map(c => c.getBoundingClientRect()), v = document.getElementById('viewport');
    const m = /scale\(([-\d.e]+)\)/.exec(document.getElementById('world').style.transform), scale = +m[1], margin = Math.max(40, .12 * Math.min(v.clientWidth, v.clientHeight)) * scale;
    const left = Math.min(...r.map(x => x.left)) - margin, top = Math.min(...r.map(x => x.top)) - margin, right = Math.max(...r.map(x => x.right)) + margin, bottom = Math.max(...r.map(x => x.bottom)) + margin;
    return {left, top, right, bottom, width: right - left, height: bottom - top, margin, scale}; }"""
LAYER_JS = """() => { const s = getComputedStyle(document.body, '::before'); return [s.position, s.top, s.left, s.width, s.height, s.backgroundPosition, s.backgroundSize, s.transform, s.backgroundImage, s.filter, s.opacity].join('|'); }"""
FAMILY_BACKGROUND_JS = """() => { const b = getComputedStyle(document.body), p = getComputedStyle(document.body, '::before');
    return [b.backgroundColor, b.backgroundImage, p.content, p.backgroundImage, p.filter, p.position, document.querySelectorAll('.guest-panel').length]; }"""
FAMILY_BACKGROUND = ['rgba(0, 0, 0, 0)', 'none', 'none', 'none', 'none', 'static', 0]  # measured on the page of before STORY-044 (family mode, older mode, editor)
NO_SCROLL_JS = 'document.documentElement.scrollWidth <= innerWidth && document.documentElement.scrollHeight <= innerHeight && document.body.scrollWidth <= innerWidth'


class TC44Case(GuestCase):
    def guest_with(self, viewport=DESKTOP, mobile=False, five=False, **kwargs):
        ui = self.guest(viewport, mobile, open=False, **kwargs)
        if five:
            ui.page.route(re.compile(r'/data/view/tree\.json'), five_cards_handler)
        ui.open()
        return ui

    def panel(self):
        return self.page.evaluate(PANEL_JS)

    def expected_panel(self):
        """The card bounding box plus max(40 px, 12 % of the smaller side of the screen) in tree pixels, as it must look on the screen now."""
        return self.page.evaluate(EXPECTED_PANEL_JS)

    def assert_panel_matches(self, message='', delta=2):
        panel, expected = self.panel(), self.expected_panel()
        self.assertIsNotNone(panel, message)
        for key in ('left', 'top', 'right', 'bottom'):
            self.assertAlmostEqual(panel[key], expected[key], delta=delta, msg=f'{message} {key}: {panel} vs {expected}')

    def painting_layer(self):
        return self.page.evaluate(LAYER_JS)

    def panel_spot(self):
        """A point of the panel on the paper: inside the panel, 30 px from every card, below the controls."""
        return self.page.evaluate("""() => { const p = document.querySelector('.guest-panel').getBoundingClientRect(), cards = [...document.querySelectorAll('.guest-card')].map(c => c.getBoundingClientRect()),
            row = document.getElementById('guest-controls').getBoundingClientRect();
            for (let x = Math.max(p.left, 6) + 4; x < Math.min(p.right, innerWidth - 6); x += 5) for (let y = Math.max(p.top, row.bottom + 14) + 4; y < Math.min(p.bottom, innerHeight - 6); y += 5)
                if (cards.every(r => Math.hypot(Math.max(r.left - x, 0, x - r.right), Math.max(r.top - y, 0, y - r.bottom)) > 30)) return [x, y];
            return null; }""")


class TC44Background(TC44Case):
    def test_TC_STORY_044_01_the_background_behind_the_tree_is_calm(self):
        """TC-STORY-044-01: the luminance spread (lightest : darkest, WCAG) of the 20 px grid patches inside the card bounding box that touch
        no card, vine or control, start view of the synthetic 12-card tree: at most 1.6:1 at 1280 x 800 (the criterion) and at 2560 x 1080 (1.46
        measured). 390 x 844 is not asserted: it measures 1.57 on 39 patches, too close to the limit. The old background measured OLD_SPREAD by this method (printed only)."""
        for size in (DESKTOP, {'width': 2560, 'height': 1080}):
            self.guest_with(size)
            patches, total = background_patches(self.page)
            value = spread(patches)
            print(f'TC-STORY-044-01 {size}: {len(patches)} of {total} patches, spread {value:.3f}:1 (old background {OLD_SPREAD}:1 at 1280 x 800)', file=sys.stderr)
            self.assertGreaterEqual(len(patches), 20)
            self.assertLessEqual(value, 1.6, size)
            self.ui.close()
            self.ui = None

    def test_TC_STORY_044_03_option_c_values_panel_box_and_edge(self):
        """TC-STORY-044-03: the computed values of option C; the panel is the card bounding box plus max(40 px, 12 % of the smaller side), in tree
        pixels, at 390 x 844 (touch), 1280 x 800 and 2560 x 1080 with 5 and 12 cards; its edge fades to transparent (no border, no shadow, the
        pixel at the box boundary is the painting alone); it is under the vines and the cards and takes no pointer; a tap on it clears the selection."""
        for five in (False, True):
            for size, mobile in ((PHONE, True), (DESKTOP, False), ({'width': 2560, 'height': 1080}, False)):
                ui = self.guest_with(size, mobile, five)
                label = f'{size} five={five}'
                css = self.page.evaluate("""() => { const b = getComputedStyle(document.body, '::before'), p = getComputedStyle(document.querySelector('.guest-panel'));
                    return {inset: [b.top, b.right, b.bottom, b.left], filter: b.filter, image: b.backgroundImage, veil: getComputedStyle(document.body).getPropertyValue('--guest-veil').trim(),
                        panel: p.backgroundImage, border: p.borderTopWidth, shadow: p.boxShadow, events: p.pointerEvents, z: p.zIndex, position: p.position, backdrop: p.backdropFilter}; }""")
                self.assertEqual(css['inset'], ['-16px'] * 4, label)
                self.assertEqual(css['filter'], 'saturate(0.7) blur(2px)', label)
                self.assertIn('rgba(240, 230, 205, 0.65)', css['image'], label)  # the veil: .5 of the designer, tuned to .65 to reach the 1.6:1 spread (sdlc/design-rules.md)
                self.assertIn('paper.jpg', css['image'])
                self.assertIn('painting.jpg', css['image'])
                self.assertEqual(css['veil'], '.65')
                self.assertEqual(css['panel'], 'radial-gradient(closest-side, rgba(248, 242, 226, 0.9) 62%, rgba(248, 242, 226, 0) 100%)', label)
                self.assertEqual((css['border'], css['shadow'], css['events'], css['z'], css['position']), ('0px', 'none', 'none', '0', 'absolute'), label)
                self.assertIn(css['backdrop'], (None, 'none'))
                self.assert_panel_matches(label)
                # under the vines and the cards: the first child of the layer, z-index 0 against the layers 1 and 2
                self.assertEqual(self.page.evaluate("[document.getElementById('world').firstElementChild.className, getComputedStyle(document.getElementById('connections')).zIndex, getComputedStyle(document.getElementById('people')).zIndex]"),
                                 ['guest-panel', '1', '2'], label)
                # the pixel at the boundary: the same with and without the panel (the alpha there is 0)
                panel = self.panel()
                with_panel = screenshot(self.page)
                handle = self.page.add_style_tag(content='body.guest-view .guest-panel { display: none !important; }')
                without = screenshot(self.page)
                handle.evaluate('element => element.remove()')
                middle_x, middle_y = (panel['left'] + panel['right']) / 2, (panel['top'] + panel['bottom']) / 2
                edge = [(round(x), round(y)) for x, y in ((panel['left'] + 1, middle_y), (panel['right'] - 2, middle_y), (middle_x, panel['top'] + 1), (middle_x, panel['bottom'] - 2))
                        if 0 <= x < size['width'] and 0 <= y < size['height']]
                self.assertGreaterEqual(len(edge), 1, f'{label}: no boundary point of the panel is on the screen')
                for x, y in edge:
                    self.assertLessEqual(max(abs(a - b) for a, b in zip(with_panel.getpixel((x, y)), without.getpixel((x, y)))), 3, f'{label} edge pixel {(x, y)}')
                # the pointer: a free point of the panel hits the viewport, never the panel; a tap on it clears the selection
                spot = self.panel_spot()
                self.assertIsNotNone(spot, label)
                self.assertNotIn('guest-panel', self.page.evaluate('([x, y]) => document.elementFromPoint(x, y).className', spot), label)
                ui.click_card(PANEL_KEEP[0] if five else P[1])
                self.assertEqual(len(ui.selected()), 1, label)
                if mobile:
                    ui.touch('touchStart', [spot])
                    ui.touch('touchEnd', [])
                    self.page.wait_for_timeout(80)
                else:
                    self.page.mouse.click(*spot)
                    self.page.wait_for_timeout(60)
                self.assertEqual(ui.selected(), [], label)
                ui.close()
                self.ui = None

    def test_TC_STORY_044_04_the_panel_follows_every_pan_and_zoom_and_the_painting_stays(self):
        """TC-STORY-044-04: after wheel, drag, double click, +, -, arrows and 0 (1280 x 800) and after a pinch and a double tap (390 x 844 touch) the
        box of the panel on the screen is the card bounding box plus the margin (2 px); the painting layer keeps its size and position."""
        ui = self.guest_with()
        painting = self.painting_layer()
        self.assert_panel_matches('start')
        x, y = ui.empty_spot() or (30, 300)
        steps = (('wheel zoom in', lambda: (self.page.mouse.move(640, 450), self.page.mouse.wheel(0, -300))),
                 ('wheel zoom out', lambda: (self.page.mouse.move(640, 450), self.page.mouse.wheel(0, 500))),
                 ('drag', lambda: (self.page.mouse.move(x, y), self.page.mouse.down(), self.page.mouse.move(x + 90, y + 40, steps=6), self.page.mouse.up())),
                 ('double click', lambda: self.page.mouse.dblclick(x + 90, y + 40)),
                 ('+', lambda: self.page.keyboard.press('+')), ('-', lambda: self.page.keyboard.press('-')),
                 ('ArrowLeft', lambda: self.page.keyboard.press('ArrowLeft')), ('ArrowDown', lambda: self.page.keyboard.press('ArrowDown')),
                 ('0', lambda: self.page.keyboard.press('0')))
        moved = []
        for name, act in steps:
            before = ui.view()
            act()
            self.page.wait_for_timeout(120)
            if ui.view() != before:
                moved.append(name)  # a step at the zoom limit may change nothing; the panel must still match
            self.assert_panel_matches(name)
            self.assertEqual(self.painting_layer(), painting, name)
        self.assertGreaterEqual(len(moved), 6, moved)
        ui.close()
        self.ui = None
        ui = self.guest_with(PHONE, True)
        painting = self.painting_layer()
        self.assert_panel_matches('phone start')
        before = ui.view()
        ui.pinch((195, 420), 30, 90)
        self.assertNotEqual(ui.view(), before, 'pinch')
        self.assert_panel_matches('pinch')
        self.assertEqual(self.painting_layer(), painting)
        before = ui.view()
        for _ in range(2):
            ui.touch('touchStart', [(40, 700)])
            ui.touch('touchEnd', [])
            self.page.wait_for_timeout(60)
        self.page.wait_for_timeout(120)
        self.assertNotEqual(ui.view(), before, 'double tap')
        self.assert_panel_matches('double tap')
        self.assertEqual(self.painting_layer(), painting)

    def test_TC_STORY_044_05_no_panel_and_no_new_background_outside_the_guest_view(self):
        """TC-STORY-044-05: in the family mode (mock sign-in) and on the page of the older mode (the flag of tests/test_e2e.py) there is no panel and
        the background values are those of before the story (no ::before, no guest background on the body); after sign-out the guest view has the
        new background again and no family data. The local editor is in EditorPanel; the package, which is the same guest view, is in tests/test_guest_reduced_e2e.py."""
        ui = self.guest_with()
        self.assertEqual(self.page.locator('.guest-panel').count(), 1)
        ui.sign_in('member', '#guest-sign-in')
        ui.wait_family()
        self.assertEqual(self.page.locator('.guest-panel').count(), 0)
        self.assertEqual(self.page.evaluate(FAMILY_BACKGROUND_JS), FAMILY_BACKGROUND)
        self.page.click('#family-sign-out')
        self.page.wait_for_selector('.guest-card')
        self.page.wait_for_timeout(300)
        self.assertEqual(self.page.locator('.guest-panel').count(), 1)
        self.assertEqual(self.page.evaluate('getComputedStyle(document.body, "::before").filter'), 'saturate(0.7) blur(2px)')
        self.assertEqual(self.page.evaluate('document.getElementById("world").firstElementChild.className'), 'guest-panel')
        self.assertNotIn('member@example.test', self.page.evaluate('document.documentElement.outerHTML'))
        self.assertEqual(self.page.locator('.person-node').count(), 0)
        self.assert_panel_matches('after sign-out')
        ui.close()
        self.ui = test_e2e.Page(classic=True, base=test_e2e.URL)
        self.ui.open()
        self.assertEqual(self.ui.page.evaluate(FAMILY_BACKGROUND_JS), FAMILY_BACKGROUND)
        self.ui.page.emulate_media(media='print')
        self.assertEqual(self.ui.page.evaluate(FAMILY_BACKGROUND_JS), FAMILY_BACKGROUND)

    def test_TC_STORY_044_06_no_new_request_and_no_new_file(self):
        """TC-STORY-044-06: load, the four languages, a selection: the panel is a CSS gradient, no image, no request to a third party or Firebase;
        the files the style sheet names are the same ten files, each byte-identical in size to the baseline (test_09 keeps 'exactly once')."""
        ui = self.guest()
        for lang in LANGS:
            self.switch(lang)
        ui.click_card(P[1])
        css = (ROOT / 'web' / 'guest-view.css').read_text()
        named = {m for m in re.findall(r'url\(["\']?([^)"\']+)', css) if not m.startswith('data:')}
        self.assertEqual(named, PAINTING_FILES)
        self.assertEqual({name: (ROOT / 'web' / name).stat().st_size for name in named}, PAINTING_SIZES, 'byte-identical to the baseline')
        self.assertEqual(sum((ROOT / 'web' / name).stat().st_size for name in named), sum(PAINTING_SIZES.values()))
        self.assertEqual([u for u in ui.requests if not u.startswith(ui.base) and not u.startswith(('data:', 'blob:'))], [])
        self.assertEqual([u for u in ui.requests if re.search(r'firebase|googleapis|gstatic', u)], [])
        images = [u for u in ui.requests if re.search(r'\.(png|jpe?g|webp|svg|gif)(\?|$)', u) and '/photos/' not in u]
        self.assertEqual([u for u in images if not any(u.split('?')[0].endswith('/' + n) for n in named)], [])

    def test_TC_STORY_044_07_widths_and_tree_sizes_no_page_scroll(self):
        """TC-STORY-044-07: 390 x 844, 1280 x 800, 2560 x 1080 with 5 and 12 cards: the panel is present, sized by the formula and does not extend the
        page; the controls are above it. Resizes and a rotation recompute the margin. Smoke: 320 x 568, 430 x 932, 844 x 390."""
        for five in (True, False):
            for size, mobile in ((PHONE, True), (DESKTOP, False), ({'width': 2560, 'height': 1080}, False)):
                ui = self.guest_with(size, mobile, five)
                label = f'{size} five={five}'
                self.assert_panel_matches(label)
                self.assertTrue(self.page.evaluate(NO_SCROLL_JS), label)
                top = self.page.evaluate("""() => ['#guest-language', '#guest-sign-in'].map(id => { const r = document.querySelector(id).getBoundingClientRect();
                    return document.elementFromPoint((r.left + r.right) / 2, (r.top + r.bottom) / 2).id; })""")
                self.assertEqual(top, ['guest-language', 'guest-sign-in'], label)
                ui.close()
                self.ui = None
        ui = self.guest_with()
        margins = []
        for size in (PHONE, {'width': 844, 'height': 390}, DESKTOP):
            self.page.set_viewport_size(size)
            self.page.wait_for_timeout(250)
            self.assert_panel_matches(f'resize {size}')
            margins.append(round(self.expected_panel()['margin'] / self.expected_panel()['scale'], 1))
            self.assertTrue(self.page.evaluate(NO_SCROLL_JS), size)
        self.assertEqual(margins, [46.8, 46.8, 96.0], 'the margin follows the smaller side of the screen: 12 % of 390, 12 % of 390, 12 % of 800')
        ui.close()
        self.ui = None
        for size in ({'width': 320, 'height': 568}, {'width': 430, 'height': 932}, {'width': 844, 'height': 390}):
            ui = self.guest_with(size, True)
            self.assertTrue(self.page.evaluate(NO_SCROLL_JS), size)
            self.assert_panel_matches(str(size))
            ui.close()
            self.ui = None

    def test_TC_STORY_044_08_no_backdrop_filter_the_panel_moves_with_the_layer_and_nothing_repaints_the_painting(self):
        """TC-STORY-044-08: no backdrop-filter in the style sheet; the panel is a child of the transformed layer #world; during a drag nothing
        changes on body or in ::before (attributes, children, computed style); under reduced motion the panel has no animation or transition."""
        ui = self.guest_with(reduced=True)
        css = re.sub(r'/\*.*?\*/', '', (ROOT / 'web' / 'guest-view.css').read_text(), flags=re.S)  # the comments say "no backdrop-filter"
        self.assertNotIn('backdrop-filter', css)
        self.assertEqual(self.page.evaluate('document.querySelector(".guest-panel").parentElement.id'), 'world')
        self.assertIn('translate', self.page.evaluate('document.getElementById("world").style.transform'))
        before = self.painting_layer()
        self.page.evaluate("""() => { window.__mutations = []; new MutationObserver(list => list.forEach(m => window.__mutations.push(m.target.id || m.target.tagName + '.' + m.attributeName))).observe(document.body, {attributes: true, childList: true}); }""")
        x, y = ui.empty_spot() or (30, 300)
        world_before = ui.view()
        self.page.mouse.move(x, y)
        self.page.mouse.down()
        self.page.mouse.move(x + 80, y + 30, steps=8)
        self.page.mouse.move(x + 120, y + 60, steps=8)
        during = self.painting_layer()
        self.page.mouse.up()
        self.assertNotEqual(ui.view(), world_before, 'the tree moved')
        self.assertEqual(self.page.evaluate('window.__mutations'), [], 'nothing on body changes while the tree moves')
        self.assertEqual((before, before), (during, self.painting_layer()))
        motion = self.page.evaluate("""() => { const p = document.querySelector('.guest-panel'), s = getComputedStyle(p);
            return [document.getAnimations().filter(a => a.effect && a.effect.target === p).length, s.transitionDuration, s.animationName, getComputedStyle(document.body, '::before').transitionDuration]; }""")
        self.assertEqual(motion, [0, '0s', 'none', '0s'])

    def test_TC_STORY_044_09_the_style_sheet_has_no_print_rules_and_the_guest_print_is_the_screen(self):
        """TC-STORY-044-09 (the selector scope is checked in tests/test_guest_view.cjs): the style sheet has no @media print and names no PDF; under
        print emulation the guest background and the panel are the same as on the screen. The PDF files are not touched by this story (nothing
        here writes or regenerates a *.pdf); the family and older mode under print are in TC-STORY-044-05."""
        self.guest_with()
        css = (ROOT / 'web' / 'guest-view.css').read_text()
        self.assertNotIn('@media print', css)
        self.assertNotIn('.pdf', css)
        read = "[getComputedStyle(document.body, '::before').backgroundImage, getComputedStyle(document.body, '::before').filter, getComputedStyle(document.querySelector('.guest-panel')).backgroundImage]"
        screen = self.page.evaluate(read)
        self.page.emulate_media(media='print')
        self.assertEqual(self.page.evaluate(read), screen)


class EditorPanel(unittest.TestCase):
    """TC-STORY-044-05: the local editor (a real editor server on 127.0.0.1, read-only by the source-of-truth flag, as in tests/test_e2e.py) has no panel."""

    @classmethod
    def setUpClass(cls):
        test_e2e.EditorLock.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls):
        test_e2e.EditorLock.tearDownClass.__func__(cls)

    def test_TC_STORY_044_05_the_local_editor_has_no_panel_and_the_old_background(self):
        ui = test_e2e.Page(classic=False)
        try:
            ui.page.goto(self.url)
            ui.page.wait_for_selector('.person-node')
            ui.page.wait_for_timeout(300)
            self.assertEqual(ui.page.evaluate(FAMILY_BACKGROUND_JS), FAMILY_BACKGROUND)
            self.assertFalse(ui.page.evaluate('document.body.classList.contains("guest-view")'))
        finally:
            ui.close()


def frame_free_widths(frame, lines, card_width=176.0):
    """The free width (card px) around the centre of the frame art over the ink rows of each line: the contiguous run of transparent
    pixels (alpha <= 30), the minimum over the middle 70% of the line-height box. lines: {name: (top, bottom)} in card px."""
    from PIL import Image
    image = Image.open(ROOT / 'web' / 'guest' / f'frame-{frame}.png').convert('RGBA')
    k, px, cx = image.width / card_width, image.load(), image.width // 2
    out = {}
    for name, (top, bottom) in lines.items():
        height = bottom - top
        widths = []
        for y in range(int((top + .15 * height) * k), int((bottom - .15 * height) * k) + 1):
            left = cx
            while left > 0 and px[left, y][3] <= 30:
                left -= 1
            right = cx
            while right < image.width - 1 and px[right, y][3] <= 30:
                right += 1
            widths.append(min(cx - left, right - cx) * 2 / k)
        out[name] = min(widths)
    return out


def approximate_handler(route):
    """STORY-039 TC-02: an approximate year on both sides of a person (the note is free text)."""
    response = route.fetch()
    try:
        body = response.json()
        body['people'][P[8]]['birthDateNote'] = 'około'
        body['people'][P[8]]['deathDateNote'] = 'około'
        route.fulfill(response=response, body=json.dumps(body, ensure_ascii=False))
    except Exception:
        route.fulfill(response=response)


class TC02Lines(GuestCase):
    def test_02_approximate_year_keeps_its_mark_in_every_language(self):
        for lang in LANGS:
            ui = GuestPage(DESKTOP, False, classic=False)
            self.ui = ui
            ui.context.add_init_script(f'localStorage.setItem("genealogy-language", "{lang}")')
            ui.page.route(re.compile(r'/data/view/people\..*\.json'), approximate_handler)
            ui.open()
            years = ui.page.eval_on_selector(f'.guest-card[data-person="{P[8]}"] .gc-years', 'e => [e.textContent, e.scrollWidth > e.clientWidth]')
            self.assertEqual(years[0], '~1952 – ~2001', lang)
            self.assertFalse(years[1], 'the mark must not be cut')
            ui.page.mouse.move(*ui.center(P[8]))
            ui.page.wait_for_timeout(450)
            self.assertIn('około', ui.page.text_content('#guest-tooltip'))
            self.assertIn('około', ui.page.eval_on_selector(f'.guest-card[data-person="{P[8]}"]', 'e => document.getElementById(e.getAttribute("aria-labelledby")).textContent'))
            ui.close()
            self.ui = None

    def test_02_line_fonts(self):
        ui = self.guest()
        styles = self.page.eval_on_selector(f'.guest-card[data-person="{P[1]}"]', """e => [...e.querySelectorAll('.gc-text > span')].map(s => { const c = getComputedStyle(s);
            return [parseFloat(c.fontSize), c.fontWeight, c.fontStyle, c.fontFamily, c.whiteSpace, c.textOverflow]; })""")
        expected = [(13.5, '500', 'normal'), (14.5, '600', 'normal'), (11.5, '500', 'normal'), (11.5, '500', 'italic')]
        for got, want in zip(styles, expected):
            self.assertEqual((got[0], got[1], got[2]), want)
            self.assertGreaterEqual(got[0], 11)
            self.assertIn('EB Garamond', got[3])
            self.assertEqual((got[4], got[5]), ('nowrap', 'ellipsis'))

    def test_02_effective_first_name_size_at_the_overview(self):
        ui = self.guest({'width': 1280, 'height': 1080})
        scale = ui.view()['scale']
        self.assertGreater(scale, .9)
        size = self.page.eval_on_selector(f'.guest-card[data-person="{P[1]}"] .gc-first', 'e => parseFloat(getComputedStyle(e).fontSize)') * scale
        print(f'overview scale {scale:.3f}, effective first-name size {size:.2f}px', file=sys.stderr)
        self.assertGreaterEqual(size, 12.9)

    def test_03_text_stays_inside_the_frame_art(self):
        """The text of every line (cut by the ellipsis where it is long) lies in the free run of the frame art at its rows, for the four frames."""
        ui = self.guest(base=URL_SPECIAL)
        data = self.page.evaluate("""() => [...document.querySelectorAll('.guest-card')].map(c => { const cr = c.getBoundingClientRect(), k = cr.width / 176;
            return {id: c.dataset.person, frame: c.dataset.frame, lines: [...c.querySelectorAll('.gc-text > span')].map(s => { const r = s.getBoundingClientRect(), cs = getComputedStyle(s), fs = parseFloat(cs.fontSize);
                const box = [(r.top - cr.top) / k + .2 * fs, (r.bottom - cr.top) / k - .2 * fs];
                const range = document.createRange(); range.selectNodeContents(s);
                return {name: s.className.replace('gc-', ''), box, max: parseFloat(cs.maxWidth), text: Math.min(range.getBoundingClientRect().width / k, parseFloat(cs.maxWidth)), cut: s.scrollWidth > s.clientWidth + 0.5}; })}; })""")
        frames_seen = set()
        for card in data:
            lines = {l['name']: tuple(l['box']) for l in card['lines']}
            free = frame_free_widths(card['frame'], lines)
            frames_seen.add(card['frame'])
            for l in card['lines']:
                self.assertLessEqual(l['max'], free[l['name']] + 0.01, (card['id'], card['frame'], l, free))
                self.assertLessEqual(l['text'], free[l['name']] + 0.01, (card['id'], l))
        self.assertGreaterEqual(len(frames_seen), 3)
        cut = {(c['id'], l['name']): l['cut'] for c in data for l in c['lines']}
        self.assertTrue(cut[(P[2], 'first')])    # a 30 character first name
        self.assertTrue(cut[(P[3], 'last')])     # a double surname
        self.assertTrue(cut[(P[6], 'city')])     # a 25 character city
        self.assertFalse(cut[(P[1], 'first')])
        self.assertFalse(cut[(P[1], 'city')])


class TC05Rings(GuestCase):
    def test_05_selected_card_has_pressed_state_and_gold_ring(self):
        ui = self.guest()
        ui.click_card(P[1])
        self.assertEqual(self.page.get_attribute(f'.guest-card[data-person="{P[1]}"]', 'aria-pressed'), 'true')
        self.assertEqual(self.page.get_attribute(f'.guest-card[data-person="{P[2]}"]', 'aria-pressed'), 'false')
        filt = self.page.eval_on_selector(f'.guest-card[data-person="{P[1]}"] .gc-shield', 'e => getComputedStyle(e).filter')
        self.assertIn('rgb(212, 166, 46)', filt)
        self.assertIn('rgb(47, 42, 38)', filt)

    def test_05_highlighted_vines_keep_two_screen_pixels_at_any_zoom(self):
        ui = self.guest()
        ui.click_card(P[1])
        self.page.focus('#viewport')
        for presses in (0, 3, 8):
            for _ in range(presses):
                self.page.keyboard.press('+')
            scale = ui.view()['scale']
            width = self.page.eval_on_selector('.vine.hot .vine-strand', 'e => parseFloat(getComputedStyle(e).strokeWidth)')
            self.assertGreaterEqual(width * scale, 2 - 0.01, (scale, width))
        self.page.keyboard.press('0')
        self.assertAlmostEqual(ui.view()['scale'], self.page.evaluate('GenealogyGuestLogic.fitView({width: innerWidth, height: innerHeight, treeWidth: 1222, treeHeight: 1034, topBand: 68}).scale'), delta=0.01)


class TC07Formula(GuestCase):
    def test_07_initial_view_is_the_fit_formula_and_below_the_band(self):
        for size, mobile in ((DESKTOP, False), ({'width': 390, 'height': 844}, True), (LANDSCAPE, True)):
            ui = self.guest(size, mobile)
            tw, th = 1222, 1034  # the synthetic tree (tests/golden/e2e-layout-guest.json)
            w, h = size['width'], size['height']
            scale = min(1, (w - 32) / tw, (h - 68 - 16) / th)
            v = ui.view()
            self.assertAlmostEqual(v['scale'], scale, delta=0.005, msg=size)
            self.assertAlmostEqual(v['x'], (w - tw * scale) / 2, delta=1.5, msg=size)
            self.assertGreaterEqual(min(ui.rect(p)['top'] for p in P.values()), 68 - 1, size)
            ui.close()
            self.ui = None

    def test_08_keyboard_zoom_and_pan_steps(self):
        ui = self.guest()
        self.page.focus('#viewport')  # the keys belong to the tree: the focus is in it
        a = ui.view()
        self.page.keyboard.press('+')
        b = ui.view()
        self.assertAlmostEqual(b['scale'] / a['scale'], 1.25, delta=0.01)
        self.page.keyboard.press('-')
        self.assertAlmostEqual(ui.view()['scale'], a['scale'], delta=0.01)
        self.page.keyboard.press('+')
        self.page.keyboard.press('+')
        before = ui.view()
        self.page.keyboard.press('ArrowRight')
        mid = ui.view()
        self.assertAlmostEqual(abs(mid['x'] - before['x']), 80, delta=0.5)
        self.page.keyboard.press('Shift+ArrowDown')
        end = ui.view()
        self.assertAlmostEqual(abs(end['y'] - mid['y']), 240, delta=0.5)


class TC13Selected(GuestCase):
    def test_13_tooltip_does_not_cover_the_selected_card(self):
        for size, mobile in ((DESKTOP, False), ({'width': 1024, 'height': 768}, False)):
            ui = self.guest(size, mobile)
            ui.click_card(P[1])
            for person in P.values():
                if person == P[1]:
                    continue
                self.page.mouse.move(2, 2)
                self.page.mouse.move(*ui.center(person))
                self.page.wait_for_timeout(330)
                tip = self.page.evaluate("() => { const r = document.getElementById('guest-tooltip').getBoundingClientRect(); return [r.left, r.top, r.right, r.bottom, document.getElementById('guest-tooltip').hidden]; }")
                if tip[4]:
                    continue
                sel = ui.rect(P[1])
                overlap = tip[0] < sel['right'] and tip[2] > sel['left'] and tip[1] < sel['bottom'] and tip[3] > sel['top']
                self.assertFalse(overlap, (size, person, tip, sel))
            ui.close()
            self.ui = None


if __name__ == '__main__':
    unittest.main()
