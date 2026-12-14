"""Browser regression tests for the published viewer (synthetic data only).

Each test is tagged with a case ID from sdlc/test-cases.md (TC-...).

Run:
    python3 tests/test_e2e.py              # all cases
    python3 tests/test_e2e.py -k Search    # one group
Requires: pip install playwright pillow; a Chrome/Chromium
(system Google Chrome is used when present, otherwise `python3 -m playwright install chromium`).
E2E_HEADED=1 shows the browser window.
"""
import hashlib
import os
from pathlib import Path
import re
from urllib.parse import unquote
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
from e2e_site import build_site, serve
import family_mock
from family_mock import FamilyMock

try:
    from playwright.sync_api import sync_playwright, expect
except ImportError:  # pragma: no cover - reported clearly to the developer
    sys.exit('Браузерные тесты требуют playwright: pip install playwright pillow')

DESKTOP = {'width': 1280, 'height': 800}
PHONE = {'width': 390, 'height': 844}
ROOT_ID = 'person_0001'
MOTHER, FATHER, SIBLING = 'person_0003', 'person_0002', 'person_0004'
GRANDMOTHER_DEAD, GRANDFATHER_NO_DATES = 'person_0005', 'person_0006'
GRANDFATHER_ABOUT, AUNT, COUSIN, UNKNOWN_NAME = 'person_0008', 'person_0009', 'person_0010', 'person_0012'

ROOT_DIR = Path(__file__).resolve().parents[1]
PREFIX = family_mock.PREFIX
SITE = URL = PLAYWRIGHT = BROWSER = DATA = None
SITE_ALL = URL_ALL = SITE_LEGACY = URL_LEGACY = None  # every person with a portrait; the older format (no data/view)
SITE_FAMILY_V3 = URL_FAMILY_V3 = None  # the family site of before STORY-040 (Details on the site): the older guest page that opens Details as a guest
SITE_API = None  # the API of the family: the snapshot v3 of the same tree (Details, full dates, originals), never served as a site
SITE_FAMILY = URL_FAMILY = None  # every person with a portrait and the web configuration of the family mode (STORY-027)
_contexts = []


def setUpModule():
    global SITE, URL, PLAYWRIGHT, BROWSER, DATA, _server, SITE_ALL, URL_ALL, SITE_LEGACY, URL_LEGACY, _servers, SITE_FAMILY, URL_FAMILY, SITE_API, SITE_FAMILY_V3, URL_FAMILY_V3
    SITE = tempfile.TemporaryDirectory(prefix='e2e-site-')
    # The older guest page (GENEALOGY_CLASSIC_GUEST) and the Details dialog it shares with the family mode are tested against the
    # snapshot v3 of before STORY-040 (tests/legacy_v3.py: Details and originals on the site); the published format is v4
    # (tests/test_guest_view_e2e.py, tests/test_guest_reduced_e2e.py), the family mode below runs on it.
    DATA = build_site(SITE.name, legacy_v3=True)
    _server = serve(SITE.name)
    URL = _server.__enter__()
    SITE_ALL, SITE_LEGACY = (tempfile.TemporaryDirectory(prefix='e2e-site-') for _ in range(2))
    build_site(SITE_ALL.name, all_portraits=True, legacy_v3=True)
    build_site(SITE_LEGACY.name, view=False)
    SITE_FAMILY, SITE_API, SITE_FAMILY_V3 = (tempfile.TemporaryDirectory(prefix='e2e-site-') for _ in range(3))
    build_site(SITE_FAMILY.name, all_portraits=True, config=family_mock.CONFIG)  # the published format (STORY-040): the reduced guest snapshot
    build_site(SITE_API.name, all_portraits=True, legacy_v3=True)
    build_site(SITE_FAMILY_V3.name, all_portraits=True, config=family_mock.CONFIG, legacy_v3=True)
    _servers = [serve(SITE_ALL.name), serve(SITE_LEGACY.name), serve(SITE_FAMILY.name), serve(SITE_FAMILY_V3.name)]
    URL_ALL, URL_LEGACY, URL_FAMILY, URL_FAMILY_V3 = (server.__enter__() for server in _servers)
    PLAYWRIGHT = sync_playwright().start()
    headless = not os.environ.get('E2E_HEADED')
    args = ['--disable-background-networking', '--no-first-run']
    channel = os.environ.get('E2E_BROWSER_CHANNEL', 'chrome')
    try:
        BROWSER = PLAYWRIGHT.chromium.launch(channel=channel or None, headless=headless, args=args)
    except Exception:
        BROWSER = PLAYWRIGHT.chromium.launch(headless=headless, args=args)
    # Smoke check: if the tree does not render at all, stop at once with the browser's error.
    smoke = Page()
    try:
        smoke.page.goto(URL)
        smoke.page.wait_for_selector('.person-node', timeout=15000)
    except Exception as error:
        details = '; '.join(smoke.errors) or smoke.page.text_content('#export-message') or str(error)
        tearDownModule()
        raise RuntimeError(f'Сайт не отрисовал дерево — остальные тесты не запускаются. {details}') from None
    finally:
        if BROWSER is not None and BROWSER.is_connected():
            smoke.close()


def tearDownModule():
    BROWSER.close()
    PLAYWRIGHT.stop()
    for server in (_server, *_servers):
        server.__exit__(None, None, None)
    for site in (SITE, SITE_ALL, SITE_LEGACY, SITE_FAMILY, SITE_API, SITE_FAMILY_V3):
        site.cleanup()


class Page:
    """Thin helper around a Playwright page that records JavaScript errors."""

    def __init__(self, viewport=DESKTOP, mobile=False, context=None, base=None, classic=True):
        self.base = base or URL
        self.classic = classic
        self.context = context or BROWSER.new_context(viewport=viewport, is_mobile=mobile, has_touch=mobile,
                                                      accept_downloads=True, locale='pl-PL')
        if classic:
            # STORY-039: the guest of the static snapshot gets the public tree (web/guest-view.js). The tests of this file
            # check the page every other mode still has (header, search, Details, PDF), so they start it with this flag;
            # the guest view has its own tests (tests/test_guest_view_e2e.py), which do not set it.
            self.context.add_init_script('window.GENEALOGY_CLASSIC_GUEST = true;')
        self.context.set_default_timeout(10000)  # fail fast instead of waiting 30 s per broken step
        self.page = self.context.new_page()
        self.errors = []
        self.page.on('pageerror', lambda error: self.errors.append(str(error)))
        self.page.on('console', lambda msg: msg.type == 'error' and 'favicon' not in msg.text
                     and 'Failed to load resource' not in msg.text and self.errors.append(msg.text))
        # On 127.0.0.1 the viewer probes the local editor server (web/editor-storage.js); the static
        # test server answers 404 and the page falls back to read-only, as the published site does.
        self.page.on('response', lambda r: r.status >= 400 and not r.url.endswith('favicon.ico')
                     and not (r.status == 404 and (r.url == self.base + 'api/state' or r.url.endswith('/data/view/meta.json')))  # probe of a site without the guest snapshot
                     and self.errors.append(f'HTTP {r.status} {r.url}'))

    def open(self, path=''):
        self.page.goto(self.base + path)
        self.page.wait_for_selector('.person-node')
        self.page.wait_for_function('document.querySelectorAll(".person-node").length > 0 && document.getElementById("zoom-label")')
        # Guest snapshot (STORY-021): the cards come after the tree; wait until names and dates replace the skeletons.
        self.page.wait_for_function('!window.GENEALOGY?.viewData || window.GENEALOGY.cardsLanguage')
        self.page.wait_for_timeout(150)  # requestAnimationFrame(goRoot)
        return self

    def card(self, person_id):
        return self.page.locator(f'.person-node[data-person="{person_id}"]')

    def fit(self):
        if self.page.locator('#fit-tree').is_visible():
            self.page.click('#fit-tree')
        else:
            self.page.evaluate('document.getElementById("fit-tree").click()')
        self.page.wait_for_timeout(100)

    def tap_card(self, person_id):
        """Click the visible centre of a card, as a user would (after showing the whole tree)."""
        box = self.card(person_id).bounding_box()
        self.page.mouse.click(box['x'] + box['width'] / 2, box['y'] + box['height'] * 0.4)
        self.page.wait_for_timeout(80)

    def dialog_open(self, dialog_id='person-dialog'):
        return self.page.evaluate(f'document.getElementById("{dialog_id}").open')

    def lineage(self):
        return sorted(self.page.eval_on_selector_all('.person-node.lineage-member', 'els => els.map(e => e.dataset.person)'))

    def selected(self):
        return self.page.eval_on_selector_all('.person-node.selected', 'els => els.map(e => e.dataset.person)')

    def open_details(self, person_id):
        self.fit()
        if person_id not in self.lineage():
            self.tap_card(person_id)
        self.tap_card(person_id)
        assert self.dialog_open(), 'Карточка человека не открылась'
        return self.page.locator('#person-details')

    def transform(self):
        return self.page.evaluate('document.getElementById("world").style.transform')

    def close(self):
        self.context.close()


class E2ETestCase(unittest.TestCase):
    viewport, mobile = DESKTOP, False

    def setUp(self):
        self.ui = Page(self.viewport, self.mobile).open()
        self.page = self.ui.page

    def tearDown(self):
        errors = self.ui.errors
        self.ui.close()
        self.assertEqual(errors, [], 'В консоли браузера есть ошибки JavaScript/HTTP')


class LoadAndTree(E2ETestCase):
    def test_TC_LOAD_01_page_loads_read_only(self):
        self.assertEqual(self.page.title(), 'Moje drzewo genealogiczne · Zofia Testowa')
        expect(self.page.locator('#summary')).to_have_text('12 osób · 3 pokolenia')
        expect(self.page.locator('#author-name')).to_have_text('Zofia Testowa')
        expect(self.page.locator('#save-mode')).to_have_text('Wersja tylko do odczytu')
        for removed in ('#family-login', '#edit-person', '#toggle-card-drag', '#download-changes'):
            expect(self.page.locator(removed)).to_have_count(0)  # read-only viewer: no login, editing or card moving
        expect(self.page.locator('#download-pdf')).to_be_visible()
        expect(self.page.locator('#go-root')).to_have_text('Zofia')
        self.assertFalse(self.page.evaluate('document.body.classList.contains("mobile-view")'), 'Десктоп не в мобильном режиме')

    def test_TC_TREE_01_every_person_has_one_card_without_overlap(self):
        ids = self.page.eval_on_selector_all('.person-node', 'els => els.map(e => e.dataset.person)')
        self.assertEqual(sorted(ids), sorted(p['id'] for p in DATA['people']))
        boxes = self.page.evaluate('''Object.fromEntries([...document.querySelectorAll('.person-node')].map(e =>
            [e.dataset.person, {x: e.offsetLeft, y: e.offsetTop, w: e.offsetWidth, h: e.offsetHeight}]))''')
        items = list(boxes.items())
        for i, (a, ba) in enumerate(items):
            for b, bb in items[i + 1:]:
                overlap = ba['x'] < bb['x'] + bb['w'] and bb['x'] < ba['x'] + ba['w'] and \
                    ba['y'] < bb['y'] + bb['h'] and bb['y'] < ba['y'] + ba['h']
                self.assertFalse(overlap, f'Карточки {a} и {b} перекрываются')
        for person in DATA['people']:
            if person['Mommy'] and person['Daddy']:
                self.assertLess(boxes[person['Mommy']]['x'], boxes[person['Daddy']]['x'],
                                f'{person["id"]}: мать должна быть слева от отца')
            for parent in (person['Mommy'], person['Daddy']):
                if parent:
                    self.assertGreater(boxes[person['id']]['y'], boxes[parent]['y'], 'Ребёнок ниже родителя')

    def test_TC_TREE_02_dates_follow_rules(self):
        expected = {ROOT_ID: '14.05.2010 – ...', MOTHER: '01.03.1982 – ?', GRANDMOTHER_DEAD: '1950 – 02.11.2015',
                    GRANDFATHER_NO_DATES: '? – ?', GRANDFATHER_ABOUT: '1952 – 2001 (około)'}
        for person_id, text in expected.items():
            expect(self.ui.card(person_id).locator('.node-dates')).to_have_text(text)

    def test_TC_TREE_03_names_photos_and_branch_classes(self):
        expect(self.ui.card(UNKNOWN_NAME)).to_contain_text('Imię nieznane')
        expect(self.ui.card(ROOT_ID).locator('img.node-photo')).to_have_count(1)
        expect(self.ui.card(MOTHER).locator('.node-placeholder')).to_contain_text('AT')
        expect(self.ui.card(MOTHER).locator('.node-subtitle')).to_have_text('z domu Łódzka')
        expect(self.ui.card(FATHER).locator('.node-subtitle')).to_have_text('Inżynier testów')
        for person_id, branch in ((ROOT_ID, 'root'), (MOTHER, 'mother'), (FATHER, 'father'), (GRANDMOTHER_DEAD, 'mother')):
            expect(self.ui.card(person_id)).to_have_class(f'person-node branch-{branch}')

    def test_TC_TREE_04_generation_scale(self):
        labels = self.page.eval_on_selector_all('#generation-scale *', 'els => els.map(e => e.textContent.trim())')
        self.assertTrue(any(text == '3' for text in labels), labels)
        self.assertTrue(self.page.locator('#generation-scale').is_visible())

    def test_TC_TREE_05_connections_drawn(self):
        self.assertGreaterEqual(self.page.locator('#connections path.connection.parent').count(), 5)
        self.assertGreaterEqual(self.page.locator('#connections path.connection.marriage').count(), 1)


class Lineage(E2ETestCase):
    def test_TC_LIN_01_light_card_highlights_line_without_opening(self):
        self.ui.fit()
        self.ui.tap_card(MOTHER)
        self.assertFalse(self.ui.dialog_open())
        self.assertEqual(self.ui.selected(), [MOTHER])
        self.assertEqual(self.ui.lineage(), sorted([MOTHER, ROOT_ID, SIBLING, GRANDMOTHER_DEAD, GRANDFATHER_NO_DATES]))
        expect(self.ui.card(MOTHER)).to_have_attribute('aria-current', 'true')
        expect(self.page.locator('#clear-lineage')).to_be_visible()
        expect(self.page.locator('#announcer')).to_contain_text('Anna Testowa')
        self.assertGreater(self.page.locator('#connections .lineage-overlay path').count(), 0)
        expect(self.ui.card(AUNT)).to_have_attribute('aria-label', 'Krystyna Obca, 1978 – .... Podświetl linię rodzinną')

    def test_TC_LIN_02_dark_card_opens_details(self):
        self.ui.fit()
        self.ui.tap_card(MOTHER)
        expect(self.ui.card(GRANDMOTHER_DEAD)).to_have_attribute('aria-haspopup', 'dialog')
        self.ui.tap_card(GRANDMOTHER_DEAD)
        self.assertTrue(self.ui.dialog_open())
        expect(self.page.locator('#person-name')).to_have_text('Maria Łódzka')
        self.assertEqual(self.ui.selected(), [GRANDMOTHER_DEAD], 'Открытая карточка становится выбранной')

    def test_TC_LIN_03_clear_by_button_and_escape(self):
        self.ui.fit()
        self.ui.tap_card(FATHER)
        self.page.click('#clear-lineage')
        self.assertEqual(self.ui.lineage(), [])
        expect(self.page.locator('#lineage-controls')).to_be_hidden()
        self.ui.tap_card(FATHER)
        self.page.keyboard.press('Escape')
        self.assertEqual(self.ui.selected(), [])

    def test_TC_LIN_04_keyboard_activation(self):
        self.ui.card(COUSIN).focus()
        self.page.keyboard.press('Enter')
        self.assertEqual(self.ui.selected(), [COUSIN])
        self.assertFalse(self.ui.dialog_open())
        self.page.keyboard.press('Enter')
        self.assertTrue(self.ui.dialog_open())


class Details(E2ETestCase):
    def facts(self):
        return self.page.evaluate('''Object.fromEntries([...document.querySelectorAll('#person-details dt')]
            .map(dt => [dt.textContent, dt.nextElementSibling.textContent]))''')

    def test_TC_DET_01_mother_unknown_status_and_family(self):
        details = self.ui.open_details(MOTHER)
        self.assertEqual(self.facts(), {'Data urodzenia': '01.03.1982', 'Miejsce urodzenia': 'nieznane',
                                        'Status życia': 'nieustalony', 'Data śmierci': '?', 'Miejsce śmierci': 'nieznane'})
        expect(details.locator('.detail-subtitle')).to_have_text('z domu Łódzka')
        rows = self.page.evaluate('''Object.fromEntries([...document.querySelectorAll('.relative-row')].map(r =>
            [r.firstElementChild.textContent, [...r.querySelectorAll('[data-relative]')].map(b => b.dataset.relative)]))''')
        self.assertEqual(rows['Matka'], [GRANDMOTHER_DEAD])
        self.assertEqual(rows['Ojciec'], [GRANDFATHER_NO_DATES])
        self.assertEqual(sorted(rows['Małżeństwa']), sorted([FATHER, UNKNOWN_NAME]))
        self.assertEqual(sorted(rows['Dzieci']), sorted([ROOT_ID, SIBLING]))
        self.assertEqual(rows['Rodzeństwo'], [AUNT])
        expect(details).to_contain_text('Rozwód: Imię nieznane Dawny.')

    def test_TC_DET_02_living_and_deceased_facts(self):
        self.ui.open_details(ROOT_ID)
        facts = self.facts()
        self.assertEqual(facts['Status życia'], 'żyje')
        self.assertEqual(facts['Miejsce urodzenia'], 'Gdańsk, Polska')
        self.assertNotIn('Data śmierci', facts, 'У живых нет полей смерти')
        self.page.click('#close-person')
        self.ui.open_details(GRANDMOTHER_DEAD)
        facts = self.facts()
        self.assertEqual((facts['Status życia'], facts['Data śmierci'], facts['Miejsce śmierci']),
                         ('osoba zmarła', '02.11.2015', 'Kraków, Polska'))

    def test_TC_DET_03_relative_link_navigates(self):
        details = self.ui.open_details(MOTHER)
        details.locator(f'[data-relative="{AUNT}"]').click()
        expect(self.page.locator('#person-name')).to_have_text('Krystyna Obca')
        self.assertTrue(self.ui.dialog_open())

    def test_TC_DET_04_photo_credit_popover_and_links(self):
        details = self.ui.open_details(AUNT)
        self.assertEqual(details.locator('.source-info-button').count(), 0, 'ⓘ только у фото с атрибуцией')
        self.page.keyboard.press('Escape')
        details = self.ui.open_details(ROOT_ID)
        panel = details.locator('#person-sources')
        details.locator('.source-info-button').click()
        expect(panel).to_be_visible()
        link = panel.locator('a[href="https://example.org/zrodlo-testowe"]')
        expect(link).to_have_attribute('target', '_blank')
        expect(link).to_have_attribute('rel', 'noopener noreferrer')
        self.page.keyboard.press('Escape')
        expect(panel).to_be_hidden()
        self.assertTrue(self.ui.dialog_open(), 'Escape закрывает сначала только источники')

    def test_TC_DET_05_photo_enlarges(self):
        details = self.ui.open_details(ROOT_ID)
        details.locator('#enlarge-portrait').click()
        self.assertTrue(self.ui.dialog_open('photo-dialog'))
        self.assertTrue(self.page.evaluate('document.getElementById("full-photo").naturalWidth > 0'))
        self.page.click('#close-photo')
        self.assertFalse(self.ui.dialog_open('photo-dialog'))

    def test_TC_DET_06_text_is_escaped(self):
        details = self.ui.open_details(ROOT_ID)
        notes = details.locator('.notes')
        expect(notes).to_contain_text('<img src=x onerror="window.__xss=1">')
        self.assertEqual(notes.locator('img').count(), 0)
        self.assertIsNone(self.page.evaluate('window.__xss'))

    def test_TC_DET_07_open_question_and_unknown_dates(self):
        details = self.ui.open_details(GRANDFATHER_NO_DATES)
        expect(details).to_contain_text('Do wyjaśnienia')
        expect(details).to_contain_text('Syntetyczne pytanie testowe: data urodzenia?')
        expect(details.locator('.hero-life')).to_have_text('? – ?')

    def test_TC_DET_08_close_by_button_and_escape(self):
        self.ui.open_details(FATHER)
        self.page.click('#close-person')
        self.assertFalse(self.ui.dialog_open())
        self.ui.open_details(FATHER)
        self.page.keyboard.press('Escape')
        self.assertFalse(self.ui.dialog_open())
        self.assertTrue(self.page.evaluate('document.activeElement.dataset.person') == FATHER, 'Фокус возвращается на карточку')

    def test_TC_DET_09_guest_cannot_edit(self):
        self.ui.open_details(FATHER)
        expect(self.page.locator('#edit-person')).to_have_count(0)


class Search(E2ETestCase):
    def search(self, text):
        self.page.fill('#person-search', text)
        return self.page.locator('#search-results')

    def test_TC_SRCH_01_diacritics_and_maiden_names(self):
        results = self.search('lodzk')
        expect(results).to_be_visible()
        found = sorted(results.locator('[data-result]').evaluate_all('els => els.map(e => e.dataset.result)'))
        self.assertEqual(found, sorted([MOTHER, GRANDMOTHER_DEAD, GRANDFATHER_NO_DATES, AUNT]))
        expect(results.locator(f'[data-result="{MOTHER}"]')).to_contain_text('z domu Łódzka')
        self.assertEqual(self.page.get_attribute('#person-search', 'aria-expanded'), 'true')
        found = self.search('michal').locator('[data-result]').evaluate_all('els => els.map(e => e.dataset.result)')
        self.assertEqual(found, ['person_0011'], 'Строчная ł ищется как l')

    def test_TC_SRCH_02_choose_result_highlights_and_focuses(self):
        self.search('Tomasz').locator(f'[data-result="{COUSIN}"]').click()
        self.assertEqual(self.ui.selected(), [COUSIN])
        self.assertFalse(self.ui.dialog_open())
        self.assertEqual(self.page.input_value('#person-search'), '')
        expect(self.page.locator('#search-results')).to_be_hidden()
        self.assertEqual(self.page.evaluate('document.activeElement.dataset.person'), COUSIN)
        box = self.ui.card(COUSIN).bounding_box()
        self.assertTrue(0 <= box['x'] + box['width'] / 2 <= DESKTOP['width'], 'Карточка выведена на экран')

    def test_TC_SRCH_03_no_results_escape_and_enter(self):
        expect(self.search('Nieistniejący')).to_contain_text('Nie znaleziono osoby.')
        self.page.keyboard.press('Escape')
        expect(self.page.locator('#search-results')).to_be_hidden()
        self.search('Piotr')
        self.page.keyboard.press('Enter')
        self.assertEqual(self.ui.selected(), [SIBLING])

    def test_TC_SRCH_04_search_by_birth_year(self):
        found = self.search('1976').locator('[data-result]').evaluate_all('els => els.map(e => e.dataset.result)')
        self.assertEqual(found, ['person_0011'])


class Languages(E2ETestCase):
    def switch(self, language):
        self.page.select_option('#language-select', language)
        self.page.wait_for_timeout(100)

    def test_TC_I18N_01_switch_and_persist(self):
        self.switch('ru')
        expect(self.page.locator('#fit-tree')).to_have_text('Всё дерево')
        expect(self.page.locator('#download-pdf')).to_contain_text('Скачать PDF')
        expect(self.ui.card(ROOT_ID).locator('.node-name').first).to_have_text('Софья')
        self.page.reload()
        self.page.wait_for_selector('.person-node')
        self.assertEqual(self.page.input_value('#language-select'), 'ru')
        expect(self.ui.card(ROOT_ID).locator('.node-name').first).to_have_text('Софья')
        self.switch('en')
        expect(self.page.locator('#fit-tree')).to_have_text('Entire tree')
        expect(self.ui.card(ROOT_ID).locator('.node-name').first).to_have_text('Sophie')
        self.switch('uk')
        expect(self.page.locator('#fit-tree')).to_have_text('Усе дерево')
        expect(self.ui.card(ROOT_ID).locator('.node-name').first).to_have_text('Софія')
        self.switch('pl')
        expect(self.page.locator('#fit-tree')).to_have_text('Całe drzewo')
        expect(self.ui.card(ROOT_ID).locator('.node-name').first).to_have_text('Zofia')

    def test_TC_I18N_02_details_follow_language(self):
        self.switch('ru')
        details = self.ui.open_details(GRANDFATHER_NO_DATES)
        expect(details).to_contain_text('Синтетический тестовый вопрос: дата рождения?')
        self.assertEqual(self.page.input_value('#person-language-select'), 'ru')
        self.page.select_option('#person-language-select', 'pl')
        expect(details).to_contain_text('Syntetyczne pytanie testowe')
        self.assertEqual(self.page.input_value('#language-select'), 'pl')
        self.assertTrue(self.ui.dialog_open(), 'Смена языка не закрывает карточку')

    def test_TC_I18N_03_untranslated_names_keep_polish_and_facts(self):
        self.switch('en')
        expect(self.ui.card(MOTHER).locator('.node-name').first).to_have_text('Anna')
        expect(self.ui.card(MOTHER).locator('.node-dates')).to_have_text('01.03.1982 – ?')
        self.assertEqual(sorted(self.page.eval_on_selector_all('.person-node', 'els => els.map(e => e.dataset.person)')),
                         sorted(p['id'] for p in DATA['people']))


class Navigation(E2ETestCase):
    def test_TC_VIEW_01_zoom_buttons(self):
        expect(self.page.locator('#zoom-label')).to_have_text('100%')
        self.page.click('#zoom-in')
        expect(self.page.locator('#zoom-label')).to_have_text('125%')
        self.page.click('#zoom-out')
        self.page.click('#zoom-out')
        expect(self.page.locator('#zoom-label')).to_have_text('80%')
        for _ in range(12):
            self.page.click('#zoom-in')
        expect(self.page.locator('#zoom-label')).to_have_text('250%')

    def test_TC_VIEW_02_fit_tree_shows_every_card(self):
        self.ui.fit()
        viewport = self.page.locator('#viewport').bounding_box()
        for card in self.page.locator('.person-node').all():
            box = card.bounding_box()
            self.assertGreaterEqual(box['x'], viewport['x'] - 1)
            self.assertLessEqual(box['x'] + box['width'], viewport['x'] + viewport['width'] + 1)
            self.assertGreaterEqual(box['y'], viewport['y'] - 1)
            self.assertLessEqual(box['y'] + box['height'], viewport['y'] + viewport['height'] + 1)

    def test_TC_VIEW_03_root_button_returns_to_root(self):
        self.ui.fit()
        self.page.click('#go-root')
        expect(self.page.locator('#zoom-label')).to_have_text('100%')
        box, viewport = self.ui.card(ROOT_ID).bounding_box(), self.page.locator('#viewport').bounding_box()
        self.assertTrue(viewport['x'] <= box['x'] + box['width'] / 2 <= viewport['x'] + viewport['width'])
        self.assertTrue(viewport['y'] <= box['y'] + box['height'] / 2 <= viewport['y'] + viewport['height'])

    def test_TC_VIEW_04_drag_background_pans_without_selecting(self):
        self.ui.fit()
        before = self.ui.transform()
        viewport = self.page.locator('#viewport').bounding_box()
        x, y = viewport['x'] + viewport['width'] - 40, viewport['y'] + viewport['height'] - 30
        self.page.mouse.move(x, y)
        self.page.mouse.down()
        self.page.mouse.move(x - 120, y - 60, steps=8)
        self.page.mouse.up()
        self.assertNotEqual(self.ui.transform(), before)
        self.assertEqual(self.ui.selected(), [])
        self.assertFalse(self.ui.dialog_open())

    def test_TC_VIEW_05_wheel_pans_and_ctrl_wheel_zooms(self):
        before = self.ui.transform()
        self.page.mouse.move(640, 500)
        self.page.mouse.wheel(0, 200)
        self.page.wait_for_timeout(50)
        self.assertNotEqual(self.ui.transform(), before)
        self.page.keyboard.down('Control')
        self.page.mouse.wheel(0, -100)
        self.page.keyboard.up('Control')
        self.assertNotEqual(self.page.text_content('#zoom-label'), '100%')


class CardLayout(E2ETestCase):
    def test_TC_LAY_01_dragging_a_card_pans_without_moving_it(self):
        start = self.page.evaluate(f'document.querySelector("[data-person={ROOT_ID}]").offsetLeft')
        self.ui.fit()
        before = self.ui.transform()
        box = self.ui.card(ROOT_ID).bounding_box()
        self.page.mouse.move(box['x'] + 40, box['y'] + 40)
        self.page.mouse.down()
        self.page.mouse.move(box['x'] - 60, box['y'] + 40, steps=8)
        self.page.mouse.up()
        self.assertEqual(self.page.evaluate(f'document.querySelector("[data-person={ROOT_ID}]").offsetLeft'), start,
                         'Карточки не перемещаются, перетаскивание двигает дерево')
        self.assertNotEqual(self.ui.transform(), before)
        self.assertFalse(self.ui.dialog_open(), 'Перетаскивание не открывает карточку')


class Pdf(E2ETestCase):
    def test_TC_PDF_01_download_pdf(self):
        with self.page.expect_download(timeout=60000) as info:
            self.page.click('#download-pdf')
        download = info.value
        self.assertEqual(download.suggested_filename, 'moje-drzewo-genealogiczne.pdf')
        with open(download.path(), 'rb') as handle:
            content = handle.read()
        self.assertTrue(content.startswith(b'%PDF'))
        self.assertGreater(len(content), 10000)
        expect(self.page.locator('#download-pdf')).to_be_enabled()


class Phone(E2ETestCase):
    viewport, mobile = PHONE, True

    def no_horizontal_overflow(self):
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), self.viewport['width'])

    def test_TC_MOB_01_layout_and_menu(self):
        self.no_horizontal_overflow()
        self.assertTrue(self.page.evaluate('document.body.classList.contains("mobile-view")'))
        expect(self.page.locator('#mobile-quick-actions #go-root')).to_be_visible()
        expect(self.ui.card(ROOT_ID)).to_be_in_viewport()
        self.page.click('#open-mobile-menu')
        self.assertTrue(self.ui.dialog_open('mobile-menu'))
        menu = self.page.locator('#mobile-menu')
        for selector in ('#language-select', '#download-pdf', '#open-mobile-search'):
            expect(menu.locator(selector)).to_be_visible()
        self.page.click('#close-mobile-menu')
        self.assertFalse(self.ui.dialog_open('mobile-menu'))

    def test_TC_MOB_02_search_from_menu(self):
        self.page.click('#open-mobile-menu')
        self.page.click('#open-mobile-search')
        self.assertTrue(self.ui.dialog_open('search-dialog'))
        self.page.fill('#person-search', 'Krystyna')
        self.page.locator(f'[data-result="{AUNT}"]').click()
        self.assertFalse(self.ui.dialog_open('search-dialog'))
        self.assertEqual(self.ui.selected(), [AUNT])

    def test_TC_MOB_03_tap_highlight_then_sheet(self):
        self.ui.fit()
        box = self.ui.card(FATHER).bounding_box()
        self.page.touchscreen.tap(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
        self.assertEqual(self.ui.selected(), [FATHER])
        self.assertFalse(self.ui.dialog_open())
        box = self.ui.card(FATHER).bounding_box()
        self.page.touchscreen.tap(box['x'] + box['width'] / 2, box['y'] + box['height'] / 2)
        self.assertTrue(self.ui.dialog_open())
        expect(self.page.locator('#toggle-person-size')).to_be_visible()
        self.page.click('#toggle-person-size')
        expect(self.page.locator('#toggle-person-size')).to_have_attribute('aria-expanded', 'true')
        self.page.click('#show-in-tree')
        self.assertFalse(self.ui.dialog_open())
        self.no_horizontal_overflow()


class SmallPhone(E2ETestCase):
    viewport, mobile = {'width': 320, 'height': 640}, True

    def test_TC_MOB_04_narrow_phone(self):
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), 320)
        expect(self.ui.card(ROOT_ID)).to_be_in_viewport()
        expect(self.page.locator('#open-mobile-menu')).to_be_in_viewport()


class LowLandscape(E2ETestCase):
    viewport, mobile = {'width': 844, 'height': 390}, True

    def test_TC_MOB_05_low_landscape(self):
        self.assertTrue(self.page.evaluate('document.body.classList.contains("mobile-view")'))
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), 844)
        expect(self.ui.card(ROOT_ID)).to_be_in_viewport()
        expect(self.page.locator('#zoom-label')).to_have_text('75%')


class NarrowDesktopWindow(E2ETestCase):
    viewport = {'width': 700, 'height': 900}

    def test_TC_MOB_06_narrow_mouse_window_uses_mobile_layout(self):
        self.assertTrue(self.page.evaluate('document.body.classList.contains("mobile-view")'))
        self.assertLessEqual(self.page.evaluate('document.documentElement.scrollWidth'), 700)
        expect(self.page.locator('#mobile-quick-actions #go-root')).to_be_visible()


class GuestWithoutStorage(E2ETestCase):
    """TC-STORY-023-04: portraits of the guest page come from the site itself; Cloud Storage is never contacted."""
    STORAGE_HOSTS = ('storage.googleapis.com', 'firebasestorage', 'appspot.com')

    def test_TC_STORY_023_04_portraits_from_hosting_and_no_storage_requests(self):
        requests = []
        self.page.on('request', lambda request: requests.append(request.url))
        self.page.reload()
        self.page.wait_for_selector('.person-node')
        details = self.ui.open_details(ROOT_ID)
        details.locator('#enlarge-portrait').click()
        self.assertTrue(self.page.evaluate('document.getElementById("full-photo").naturalWidth > 0'))
        self.page.wait_for_timeout(300)
        self.assertTrue(any(url.startswith(URL + 'photos/') for url in requests), 'Портрет должен идти с Hosting сайта')
        for url in requests:
            self.assertFalse(any(host in url for host in self.STORAGE_HOSTS), f'Обращение к Storage: {url}')
            self.assertTrue(url.startswith(URL) or url.startswith('data:') or url.startswith('blob:'), f'Внешний запрос: {url}')
        # the published snapshot itself does not mention a Storage host
        for path in Path(SITE.name).rglob('*'):
            if path.is_file() and path.suffix in ('.html', '.js', '.json', '.css'):
                text = path.read_text(errors='ignore')
                if path.name in ('family-source.js', 'family-session.js', 'firebase-auth.js'):
                    continue  # STORY-027: the code of the family mode names the hosts (never reached by a guest, TC-STORY-027-01)
                for host in self.STORAGE_HOSTS:
                    self.assertNotIn(host, text, f'{host} в {path.name}')


class EditorLock(unittest.TestCase):
    """TC-STORY-011-06 in the browser: the local editor with the source-of-truth flag is read-only."""

    @classmethod
    def setUpClass(cls):
        import json, shutil, threading
        from functools import partial
        from http.server import ThreadingHTTPServer
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
        import family_store
        from build_html import build_payload
        from editor_server import EditorHandler
        from readonly_assets import prepare_viewer
        root = Path(__file__).resolve().parents[1]
        cls.temp = tempfile.TemporaryDirectory(prefix='e2e-editor-')
        project = Path(cls.temp.name)
        prepare_viewer(root, project)
        shutil.copytree(root / 'tests/fixtures/e2e/Data', project / 'Data')
        shutil.copyfile(family_store.schema_path(root), family_store.schema_path(project))
        (project / family_store.PHOTOS).mkdir()
        from PIL import Image
        for person in family_store.load_data(project)['people']:
            if person['photo']:
                Image.new('RGB', (300, 400), '#6e8a74').save(family_store.photo_file(project, person['photo']))
        cls.flag = family_store.source_of_truth_path(project)
        cls.flag_text = json.dumps({'source': 'firestore', 'project': 'demo-platform', 'path': 'apps/familyTree/trees/main',
                                    'switchedAt': '2026-11-30T00:00:00+00:00', 'report': 'synthetic-verify.json'})
        cls.flag.write_text(cls.flag_text)
        cls.before = {p: p.read_bytes() for p in (project / 'Data').rglob('*') if p.is_file()}
        cls.project = project
        class QuietEditor(EditorHandler):
            def log_message(self, *args):
                pass
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietEditor, directory=str(project)))
        cls.server.edit_lock = threading.Lock()
        cls.server.edit_token = 'synthetic-token'
        cls.server.payload = build_payload(project)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}/'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.temp.cleanup()

    def test_TC_STORY_043_07_the_local_editor_opens_in_the_address_language_and_switches(self):
        ui = Page()
        try:
            page = ui.page
            page.goto(self.url + '?lang=en')
            page.wait_for_selector('.person-node')
            self.assertEqual(page.evaluate('[document.documentElement.lang, location.search, GenealogyI18n.language]'), ['en', '?lang=en', 'en'])
            self.assertEqual(page.input_value('#language-select'), 'en')
            page.select_option('#language-select', 'ru')
            page.wait_for_function('document.documentElement.lang === "ru"')
            self.assertEqual(page.evaluate('location.search'), '?lang=ru')
            page.goto(self.url)  # no parameter: the saved choice, written into the address
            page.wait_for_selector('.person-node')
            self.assertEqual(page.evaluate('[document.documentElement.lang, location.search]'), ['ru', '?lang=ru'])
            self.assertEqual(ui.errors, [], 'В консоли браузера есть ошибки JavaScript/HTTP')
        finally:
            ui.close()

    def test_TC_STORY_011_06_editor_is_locked_with_a_message(self):
        import family_store
        ui = Page()
        try:
            page = ui.page
            page.goto(self.url)
            page.wait_for_selector('.person-node')
            expect(page.locator('#save-mode')).to_have_text(family_store.LOCK_MESSAGE)
            expect(page.locator('#export-message')).to_have_text(family_store.LOCK_MESSAGE)
            ui.open_details(ROOT_ID)
            expect(page.locator('#edit-person')).to_be_hidden()
            status = page.evaluate("""async () => {
                const r = await fetch('api/person', {method: 'POST', headers: {'Content-Type': 'application/json',
                  'X-Editor-Token': 'synthetic-token'}, body: JSON.stringify({person: {id: 'person_0001'}})});
                return [r.status, (await r.json()).error];
            }""")
            self.assertEqual(status, [423, family_store.LOCK_MESSAGE])
            ui.errors[:] = [e for e in ui.errors if '423' not in e]
            self.assertEqual(ui.errors, [], 'В консоли браузера есть ошибки JavaScript/HTTP')
        finally:
            ui.close()
        after = {p: p.read_bytes() for p in (self.project / 'Data').rglob('*') if p.is_file()}
        self.assertEqual(after, self.before, 'Data/ is unchanged byte for byte')

    def test_TC_STORY_011_06b_switch_while_editing_refuses_the_save(self):
        import family_store
        self.flag.unlink()
        ui = Page()
        try:
            page = ui.page
            page.goto(self.url)
            page.wait_for_selector('.person-node')
            ui.open_details(ROOT_ID)
            page.click('#edit-person')
            page.fill('#person-edit-form [name="notes"]', 'Syntetyczna zmiana, która nie może się zapisać.')
            self.flag.write_text(self.flag_text)  # the owner switches the source of truth meanwhile
            page.click('#save-person')
            expect(page.locator('#edit-error')).to_have_text(family_store.LOCK_MESSAGE)
            expect(page.locator('#save-person')).to_be_disabled()
            expect(page.locator('#save-person')).to_have_text('Zapisz')
            expect(page.locator('#save-mode')).to_have_text(family_store.LOCK_MESSAGE)
            expect(page.locator('#person-edit-form [name="notes"]')).to_have_value('Syntetyczna zmiana, która nie może się zapisać.')
            page.click('#cancel-edit')
            expect(page.locator('#edit-person')).to_be_hidden()
            ui.errors[:] = [e for e in ui.errors if '423' not in e]
            self.assertEqual(ui.errors, [], 'В консоли браузера есть ошибки JavaScript/HTTP')
        finally:
            ui.close()
            self.flag.write_text(self.flag_text)
        after = {p: p.read_bytes() for p in (self.project / 'Data').rglob('*') if p.is_file()}
        self.assertEqual(after, self.before, 'Data/ is unchanged byte for byte')


FIREBASE_APP_STUB = 'export function initializeApp(config, name) { return {config, name}; }'
FIREBASE_AUTH_STUB = """
let listener = null, user = null;
const signedIn = {uid: 'synthetic-uid', email: 'editor@example.test', getIdToken: async () => 'synthetic-editor-token'};
export function getAuth(app) { return {app}; }
export function connectAuthEmulator() {}
export class GoogleAuthProvider {}
export function onAuthStateChanged(auth, callback) { listener = callback; setTimeout(() => callback(user)); return () => {}; }
// Defensive case: the real SDK reports a sign-in once, but a repeated report of the same user (e.g. a second
// listener or a reload race) must not load and redraw the records again.
export async function signInWithPopup() { user = signedIn; listener?.(user); setTimeout(() => listener?.(user), 50); return {user}; }
export async function signOut() { user = null; listener?.(null); }
"""


class EditorFirestore(unittest.TestCase):
    """STORY-024 stage C in the browser: Google sign-in on localhost (stubbed Firebase SDK) and saving through the
    local proxy to a synthetic platform API (tests/platform_mock.py)."""

    @classmethod
    def setUpClass(cls):
        import json, shutil, threading
        from functools import partial
        from http.server import ThreadingHTTPServer
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import family_store
        import platform_proxy
        from build_html import build_payload
        from editor_server import EditorHandler
        from readonly_assets import prepare_viewer
        from platform_mock import MockPlatform, project_documents
        root = Path(__file__).resolve().parents[1]
        cls.temp = tempfile.TemporaryDirectory(prefix='e2e-firestore-')
        project = Path(cls.temp.name)
        prepare_viewer(root, project)
        shutil.copytree(root / 'tests/fixtures/e2e/Data', project / 'Data')
        shutil.copyfile(family_store.schema_path(root), family_store.schema_path(project))
        (project / family_store.PHOTOS).mkdir()
        from PIL import Image
        for person in family_store.load_data(project)['people']:
            if person['photo']:
                Image.new('RGB', (300, 400), '#6e8a74').save(family_store.photo_file(project, person['photo']))
        schema = family_store.read_json(family_store.schema_path(project))
        cls.platform = MockPlatform(project_documents(project), schema)
        family_store.source_of_truth_path(project).write_text(json.dumps({
            'source': 'firestore', 'project': 'demo-platform', 'path': 'apps/familyTree/trees/main',
            'switchedAt': '2026-12-01T00:00:00+00:00', 'report': 'synthetic-verify.json'}))
        platform_proxy.config_path(project).write_text(json.dumps({
            'apiKey': 'synthetic-api-key', 'authDomain': 'demo-platform.firebaseapp.com', 'projectId': 'demo-platform',
            'appId': 'synthetic-app', 'apiBase': cls.platform.url}))
        cls.before = {p: p.read_bytes() for p in (project / 'Data').rglob('*') if p.is_file()}
        cls.project, cls.schema = project, schema
        class QuietEditor(EditorHandler):
            def log_message(self, *args):
                pass
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietEditor, directory=str(project)))
        cls.server.edit_lock = threading.Lock()
        cls.server.edit_token = 'synthetic-token'
        cls.server.payload = build_payload(project)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.port = cls.server.server_port

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.platform.close()
        cls.temp.cleanup()

    def page(self):
        ui = Page()
        for name, body in (('firebase-app.js', FIREBASE_APP_STUB), ('firebase-auth.js', FIREBASE_AUTH_STUB)):
            def stub(route, request, body=body):
                route.fulfill(body=body, content_type='text/javascript', headers={'Access-Control-Allow-Origin': '*'})
            ui.page.route('https://www.gstatic.com/firebasejs/*/' + name, stub)
        return ui

    def assert_data_unchanged(self):
        after = {p: p.read_bytes() for p in (self.project / 'Data').rglob('*') if p.is_file()}
        self.assertEqual(after, self.before, 'Data/ (review.json included) is unchanged byte for byte')

    def test_TC_STORY_024_01_sign_in_save_and_conflict(self):
        import platform_proxy, write_model, firestore_model as model
        ui = self.page()
        try:
            page = ui.page
            page.goto(f'http://localhost:{self.port}/')
            page.wait_for_selector('.person-node')
            expect(page.locator('#save-mode')).to_have_text(platform_proxy.SIGN_IN)
            ui.open_details(MOTHER)
            expect(page.locator('#edit-person')).to_be_hidden()
            page.click('#close-person')
            page.click('#open-mobile-menu')
            expect(page.locator('#platform-localhost')).to_be_hidden()
            page.click('#platform-sign-in')
            expect(page.locator('#save-mode')).to_have_text(
                'Edytor projektu · zmiany zapisują się w bazie Firestore przez API platformy; strona publiczna zmieni się dopiero po osobnej publikacji')
            expect(page.locator('#platform-email')).to_have_text('editor@example.test')
            expect(page.locator('#platform-sign-out')).to_be_visible()
            page.click('#close-mobile-menu')
            ui.open_details(MOTHER)
            page.click('#edit-person')
            expect(page.locator('#edit-photo-file')).to_be_disabled()
            expect(page.locator('#remove-photo')).to_be_disabled()
            page.fill('#person-edit-form [name="notes"]', 'Syntetyczna notatka zapisana w bazie.')
            page.click('#save-person')
            expect(page.locator('#export-message')).to_have_text(
                'Zapisano w bazie Firestore. Strona publiczna zmieni się dopiero po osobnej publikacji.')
            stored = next(p for p in model.polish_data(self.platform.documents)['people'] if p['id'] == MOTHER)
            self.assertEqual(stored['notes'], 'Syntetyczna notatka zapisana w bazie.')
            # Another window saves the same person meanwhile: the open form gets a conflict and keeps the input.
            page.click('#edit-person')
            page.fill('#person-edit-form [name="notes"]', 'Zmiana z nieaktualnego formularza.')
            with self.platform.lock:
                data = model.polish_data(self.platform.documents)
                person = next(p for p in data['people'] if p['id'] == MOTHER)
                marriages = [r for r in data['relationships'] if MOTHER in r['personIds']]
                other = dict(person, notes='Zmiana z innego okna.')
                result = write_model.apply(self.platform.documents, {'person': other, 'basePerson': person,
                    'baseMarriages': marriages, 'marriages': marriages}, self.schema)
                self.platform.documents.update(result['documents'])
            page.click('#save-person')
            expect(page.locator('#edit-error')).to_have_text(platform_proxy.CONFLICT)
            expect(page.locator('#person-edit-form [name="notes"]')).to_have_value('Zmiana z nieaktualnego formularza.')
            stored = next(p for p in model.polish_data(self.platform.documents)['people'] if p['id'] == MOTHER)
            self.assertEqual(stored['notes'], 'Zmiana z innego okna.', 'The newer save is not overwritten')
            ui.errors[:] = [e for e in ui.errors if '409' not in e]
            self.assertEqual(ui.errors, [], 'В консоли браузера есть ошибки JavaScript/HTTP')
        finally:
            ui.close()
        self.assert_data_unchanged()

    def test_TC_STORY_024_01b_sign_in_only_on_localhost(self):
        import platform_proxy
        ui = self.page()
        try:
            page = ui.page
            page.goto(f'http://127.0.0.1:{self.port}/')
            page.wait_for_selector('.person-node')
            page.click('#open-mobile-menu')
            expect(page.locator('#platform-sign-in')).to_be_hidden()
            expect(page.locator('#platform-localhost')).to_be_visible()
            expect(page.locator('#platform-note')).to_have_text(platform_proxy.LOCALHOST_ONLY)
            page.click('#platform-localhost')
            page.wait_for_url(f'http://localhost:{self.port}/')
            page.wait_for_selector('.person-node')
            self.assertEqual(ui.errors, [], 'В консоли браузера есть ошибки JavaScript/HTTP')
        finally:
            ui.close()
        self.assert_data_unchanged()


COUNTERS_SCRIPT = """
window.__layoutCalls = 0; window.__draws = 0; window.__longTasks = [];
let layoutModule;
Object.defineProperty(window, 'GenealogyFamilyLayout', {configurable: true, get: () => layoutModule, set(value) {
  layoutModule = {...value, create: (...args) => { window.__layoutCalls++; return value.create(...args); }};
}});
document.addEventListener('DOMContentLoaded', () => new MutationObserver(() => window.__draws++)
  .observe(document.getElementById('people'), {childList: true}));
try { new PerformanceObserver(list => { for (const e of list.getEntries()) window.__longTasks.push(Math.round(e.duration)); })
  .observe({type: 'longtask', buffered: true}); } catch {}
"""


class EditorFirestoreLarge(EditorFirestore):
    """Regression of the sign-in on a larger synthetic tree (151 people): after the sign-in the records are loaded
    once, the layout is not recomputed for the same records and the tree is redrawn once; zoom and clicks after
    that cost the same as before the sign-in (no repeated layout or redraw)."""

    @classmethod
    def setUpClass(cls):
        import json, threading
        from functools import partial
        from http.server import ThreadingHTTPServer
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        import family_store
        import platform_proxy
        from build_html import build_payload
        from editor_server import EditorHandler
        from readonly_assets import prepare_viewer
        from platform_mock import MockPlatform, project_documents, synthetic_family
        cls.temp = tempfile.TemporaryDirectory(prefix='e2e-firestore-large-')
        project = Path(cls.temp.name)
        prepare_viewer(Path(__file__).resolve().parents[1], project)
        cls.count = synthetic_family(project)
        cls.schema = family_store.read_json(family_store.schema_path(project))
        cls.documents = project_documents(project)
        cls.platform = MockPlatform(cls.documents, cls.schema)
        family_store.source_of_truth_path(project).write_text(json.dumps({
            'source': 'firestore', 'project': 'demo-platform', 'path': 'apps/familyTree/trees/main',
            'switchedAt': '2026-12-01T00:00:00+00:00', 'report': 'synthetic-verify.json'}))
        platform_proxy.config_path(project).write_text(json.dumps({
            'apiKey': 'synthetic-api-key', 'authDomain': 'demo-platform.firebaseapp.com', 'projectId': 'demo-platform',
            'appId': 'synthetic-app', 'apiBase': cls.platform.url}))
        cls.before = {p: p.read_bytes() for p in (project / 'Data').rglob('*') if p.is_file()}
        cls.project = project
        class QuietEditor(EditorHandler):
            def log_message(self, *args):
                pass
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietEditor, directory=str(project)))
        cls.server.edit_lock = threading.Lock()
        cls.server.edit_token = 'synthetic-token'
        cls.server.payload = build_payload(project)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.port = cls.server.server_port

    test_TC_STORY_024_01_sign_in_save_and_conflict = None
    test_TC_STORY_024_01b_sign_in_only_on_localhost = None

    def setUp(self):
        import copy
        self.platform.documents = copy.deepcopy(self.documents)
        self.platform.requests.clear()

    def counters(self, page):
        return page.evaluate('({layout: window.__layoutCalls, draws: window.__draws})')

    def database_differs(self, change):
        """Firestore records = the local copy with `change(data)` applied (the Data/ copy is not touched)."""
        import family_store
        from platform_mock import project_documents
        with tempfile.TemporaryDirectory() as temp:
            import shutil
            shutil.copytree(self.project / 'Data', Path(temp) / 'Data')
            data = family_store.load_data(Path(temp))
            change(data)
            family_store.information_path(Path(temp)).write_text(family_store.dumps(data))
            self.platform.documents = project_documents(Path(temp))

    def sign_in(self, page):
        page.add_init_script(COUNTERS_SCRIPT)
        page.goto(f'http://localhost:{self.port}/')
        page.wait_for_selector('.person-node')
        page.wait_for_timeout(300)
        before = self.counters(page)
        page.click('#open-mobile-menu')
        page.click('#platform-sign-in')
        expect(page.locator('#platform-email')).to_have_text('editor@example.test')
        return before

    def position(self, page, person_id):
        return page.eval_on_selector(f'.person-node[data-person="{person_id}"]', 'e => [e.style.left, e.style.top]')

    def test_TC_STORY_024_08_layout_recomputed_only_for_layout_inputs(self):
        leaf = 'person_0006'  # a cousin: child of the root's aunt (person_0004) and her spouse
        ui = self.page()
        try:  # 1) only card texts differ: the layout is reused, the new name is shown
            def rename(data):
                next(p for p in data['people'] if p['id'] == 'person_0001')['firstName'] = 'Nowe imię z bazy'
            self.database_differs(rename)
            page = ui.page
            before = self.sign_in(page)
            expect(page.locator('#save-mode')).to_contain_text('bazie Firestore przez API')
            expect(ui.card('person_0001')).to_contain_text('Nowe imię z bazy')
            self.assertEqual(self.counters(page)['layout'], before['layout'], 'Card texts never recompute the layout')
            self.assertEqual(ui.errors, [], 'В консоли браузера есть ошибки JavaScript/HTTP')
        finally:
            ui.close()
        self.setUp()
        ui = self.page()
        try:  # 2) a parent differs: the layout is recomputed and the card moves
            import family_store
            mother = next(p for p in family_store.load_data(self.project)['people'] if p['id'] == leaf)['Mommy']
            self.assertTrue(mother)
            def orphan(data):
                next(p for p in data['people'] if p['id'] == leaf)['Mommy'] = None
            self.database_differs(orphan)
            page = ui.page
            page.add_init_script(COUNTERS_SCRIPT)
            page.goto(f'http://localhost:{self.port}/')
            page.wait_for_selector('.person-node')
            page.wait_for_timeout(300)
            lines = 'Array.from(document.querySelectorAll("#connections path"), e => e.getAttribute("d")).join("|")'
            before, old, old_lines = self.counters(page), self.position(page, leaf), page.evaluate(lines)
            page.click('#open-mobile-menu')
            page.click('#platform-sign-in')
            expect(page.locator('#platform-email')).to_have_text('editor@example.test')
            page.wait_for_function(f'window.__layoutCalls > {before["layout"]}')
            self.assertEqual(self.counters(page)['layout'], before['layout'] + 1)
            self.assertNotEqual((self.position(page, leaf), page.evaluate(lines)), (old, old_lines),
                                'The tree is drawn from the new layout (the cousin hangs from one parent now)')
            self.assertEqual(ui.errors, [], 'В консоли браузера есть ошибки JavaScript/HTTP')
        finally:
            ui.close()
        self.assert_data_unchanged()

    def test_TC_STORY_024_09_layout_failure_keeps_the_shown_tree(self):
        def two_current_marriages(data):
            first, second = data['relationships'][:2]
            person = first['personIds'][0]
            second['personIds'] = [person, second['personIds'][1] if second['personIds'][1] != person else second['personIds'][0]]
            first['status'] = second['status'] = 'trwa'
        self.database_differs(two_current_marriages)
        ui = self.page()
        try:
            page = ui.page
            page.add_init_script(COUNTERS_SCRIPT)
            page.goto(f'http://localhost:{self.port}/')
            page.wait_for_selector('.person-node')
            page.wait_for_timeout(300)
            before = self.counters(page)
            positions = page.eval_on_selector_all('.person-node', 'els => els.map(e => [e.dataset.person, e.style.left, e.style.top])')
            page.click('#open-mobile-menu')
            page.click('#platform-sign-in')
            expect(page.locator('#save-mode')).to_contain_text('Nie udało się ułożyć drzewa z danych bazy')
            self.assertEqual(self.counters(page)['draws'], before['draws'], 'No half-updated redraw')
            self.assertEqual(page.eval_on_selector_all('.person-node', 'els => els.map(e => [e.dataset.person, e.style.left, e.style.top])'), positions)
            expect(page.locator('#platform-sign-out')).to_be_visible()
            page.click('#close-mobile-menu')
            ui.open_details('person_0001')
            expect(page.locator('#edit-person')).to_be_hidden()
            self.assertEqual(ui.errors, [], 'В консоли браузера есть ошибки JavaScript/HTTP')
        finally:
            ui.close()
        self.assert_data_unchanged()

    def test_TC_STORY_024_07_sign_in_loads_once_without_extra_layout(self):
        import time
        ui = self.page()
        try:
            page = ui.page
            page.add_init_script(COUNTERS_SCRIPT)
            page.goto(f'http://localhost:{self.port}/')
            page.wait_for_selector('.person-node')
            self.assertEqual(page.locator('.person-node').count(), self.count)
            self.assertGreaterEqual(self.count, 150)
            page.wait_for_timeout(300)
            before = self.counters(page)
            self.assertEqual(before['layout'], 0, 'The editor uses the layout its server computed (no 1.7-4 s recompute)')
            same = page.evaluate('''() => {
              const G = window.GENEALOGY, L = GenealogyFamilyLayout.create(G.data, G.presentation);
              const r = v => JSON.stringify(v, (k, x) => typeof x === 'number' ? Math.round(x * 1e4) / 1e4 : x);
              return ['nodes', 'edges', 'ranks', 'branches', 'direct', 'generations', 'width', 'height', 'layoutPolicy']
                .filter(k => r(L[k]) !== r(G[k]));
            }''')
            self.assertEqual(same, [], 'The server layout equals the browser layout of the same records')
            page.evaluate('window.__layoutCalls = 0')
            page.click('#open-mobile-menu')
            page.click('#platform-sign-in')
            expect(page.locator('#platform-email')).to_have_text('editor@example.test')
            page.wait_for_timeout(400)  # the stub reports the same user a second time
            sources = [r for r in self.platform.requests if r[0] == 'GET' and r[1].endswith('/source')]
            self.assertEqual(len(sources), 1, 'The records are loaded once per signed-in account')
            after = self.counters(page)
            self.assertEqual(after['layout'], before['layout'], 'Same records: the layout is reused, not recomputed')
            self.assertEqual(after['draws'], before['draws'] + 1, 'One redraw after the sign-in')
            page.click('#close-mobile-menu')
            for button in ('#zoom-in', '#zoom-out', '#zoom-in'):
                page.click(button)
            page.click('#fit-tree')
            ui.tap_card('person_0001')
            page.wait_for_timeout(200)
            final = self.counters(page)
            self.assertEqual(final['layout'], before['layout'], 'Zoom and clicks never recompute the layout')
            self.assertEqual(final['draws'], after['draws'], 'Zoom and clicks never rebuild the cards')
            self.assertEqual(ui.errors, [], 'В консоли браузера есть ошибки JavaScript/HTTP')
        finally:
            ui.close()
        self.assert_data_unchanged()



class EditorDataLayout(unittest.TestCase):
    """The local editor in the Data/ mode reuses the layout its server computed (layoutCode, layoutPolicy.version)
    on open and after a save; any mismatch falls back to the browser layout."""

    @classmethod
    def setUpClass(cls):
        import shutil, threading
        from functools import partial
        from http.server import ThreadingHTTPServer
        sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
        import family_store
        from editor_server import EditorHandler, editor_payload
        from readonly_assets import prepare_viewer
        root = Path(__file__).resolve().parents[1]
        cls.temp = tempfile.TemporaryDirectory(prefix='e2e-data-layout-')
        project = Path(cls.temp.name)
        prepare_viewer(root, project)
        shutil.copytree(root / 'tests/fixtures/e2e/Data', project / 'Data')
        shutil.copyfile(family_store.schema_path(root), family_store.schema_path(project))
        (project / family_store.PHOTOS).mkdir()
        from PIL import Image
        for person in family_store.load_data(project)['people']:
            if person['photo']:
                Image.new('RGB', (300, 400), '#6e8a74').save(family_store.photo_file(project, person['photo']))
        class QuietEditor(EditorHandler):
            def log_message(self, *args):
                pass
        cls.server = ThreadingHTTPServer(('127.0.0.1', 0), partial(QuietEditor, directory=str(project)))
        cls.server.edit_lock = threading.Lock()
        cls.server.edit_token = 'synthetic-token'
        cls.server.payload = editor_payload(project)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}/'

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.temp.cleanup()

    def open(self, change_state=None):
        ui = Page()
        page = ui.page
        page.add_init_script(COUNTERS_SCRIPT)
        if change_state:
            def handle(route, request):
                response = route.fetch()
                body = response.json()
                change_state(body['state'])
                route.fulfill(response=response, json=body)
            page.route('**/api/state', handle)
        page.goto(self.url)
        page.wait_for_selector('.person-node')
        page.wait_for_timeout(200)
        return ui

    def layout_calls(self, page):
        return page.evaluate('window.__layoutCalls')

    def test_open_and_save_reuse_the_server_layout(self):
        ui = self.open()
        try:
            page = ui.page
            self.assertEqual(self.layout_calls(page), 0, 'Open: the server layout is reused')
            ui.open_details(MOTHER)
            page.click('#edit-person')
            page.fill('#person-edit-form [name="notes"]', 'Syntetyczna notatka zapisana w Data/.')
            page.click('#save-person')
            expect(page.locator('#export-message')).to_have_text('Zapisano dane i zdjęcie w folderze projektu.')
            self.assertEqual(self.layout_calls(page), 0, 'Save in Data/: the layout of the save answer is reused')
            self.assertEqual(ui.errors, [], 'В консоли браузера есть ошибки JavaScript/HTTP')
        finally:
            ui.close()

    def test_mismatch_falls_back_to_the_browser_layout(self):
        def other_version(state):
            state['layoutPolicy']['version'] += 1
        def no_code(state):
            state.pop('layoutCode', None)
        for change in (other_version, no_code):
            ui = self.open(change)
            try:
                self.assertEqual(self.layout_calls(ui.page), 1, change.__name__)
                self.assertGreater(ui.page.locator('.person-node').count(), 0)
                self.assertEqual(ui.errors, [], 'В консоли браузера есть ошибки JavaScript/HTTP')
            finally:
                ui.close()


# ---- STORY-021: guest snapshot, staged loading, skeletons -------------------------------------------------------------

import json
import urllib.request

GOLDEN = json.loads((Path(__file__).resolve().parents[1] / 'tests/golden/e2e-layout.json').read_text())


def site_meta(base):
    with urllib.request.urlopen(base + 'data/view/meta.json') as response:
        return json.load(response)


class Held:
    """Requests of a page that match `pattern`, kept until the test releases them (slow network of the portraits)."""

    def __init__(self, page, pattern='**/photos/thumb/*', hold=True, limit=None):
        """limit: hold only that many requests at once (a paused request keeps one of the 6 HTTP/1.1 connections of the
        test server, so holding six would also block the JSON requests the test makes itself)."""
        self.routes, self.urls, self.page, self.hold, self.limit = [], [], page, hold, limit
        page.route(pattern, self.handle)

    def handle(self, route, request):
        self.urls.append(request.url.rsplit('?', 1)[0])
        if self.hold and (self.limit is None or len(self.routes) < self.limit):
            self.routes.append(route)
        else:
            route.continue_()

    def release(self):
        """Let every request through, also the ones that only start after earlier ones have finished."""
        released = 0
        for _ in range(200):
            while released < len(self.routes):
                self.routes[released].continue_()
                released += 1
            self.page.wait_for_timeout(60)
            if released == len(self.routes):
                return
        raise AssertionError('Held requests keep coming')


def boxes(page):
    return page.evaluate('''Object.fromEntries([...document.querySelectorAll('.person-node')].map(e =>
        [e.dataset.person, [e.offsetLeft, e.offsetTop, e.offsetWidth, e.offsetHeight]]))''')


class SkeletonLoading(unittest.TestCase):
    """STORY-021: the tree is drawn at once, portraits follow (skeletons, order, errors, PDF)."""
    def setUp(self):
        self.ui = None

    def tearDown(self):
        if self.ui:
            errors, _ = self.ui.errors, self.ui.close()
            self.assertEqual(errors, [], 'В консоли браузера есть ошибки JavaScript/HTTP')

    def open(self, base, viewport=DESKTOP, mobile=False, hold=True, limit=None, **context):
        if context:
            browser_context = BROWSER.new_context(viewport=viewport, is_mobile=mobile, has_touch=mobile,
                                                  accept_downloads=True, locale='pl-PL', **context)
            self.ui = Page(context=browser_context, base=base)
        else:
            self.ui = Page(viewport, mobile, base=base)
        self.page = self.ui.page
        self.held = Held(self.page, hold=hold, limit=limit)
        self.ui.open()
        return self.ui

    def settled(self):
        self.page.wait_for_function('document.querySelectorAll(".person-node .node-skeleton").length === 0')

    def test_TC_STORY_021_01_tree_without_images_and_skeletons_for_portraits(self):
        self.open(URL)
        meta = site_meta(URL)
        cards = self.page.locator('.person-node')
        self.assertEqual(cards.count(), 12)
        names = self.page.eval_on_selector_all('.person-node .node-name', 'els => els.map(e => e.textContent.trim()).filter(Boolean)')
        self.assertGreaterEqual(len(names), 12)
        expect(self.ui.card(ROOT_ID).locator('.node-photo')).to_have_class('node-photo node-skeleton')
        self.assertEqual(self.page.locator('.node-skeleton').count(), len(meta['portraits']))
        expect(self.ui.card(MOTHER).locator('.node-placeholder')).to_contain_text('AT')  # no portrait: initials at once
        expect(self.ui.card(MOTHER).locator('.node-placeholder')).to_contain_text('brak zdjęcia')
        self.assertEqual(self.ui.card(MOTHER).locator('.node-skeleton').count(), 0)
        self.assertGreater(self.page.locator('#connections path').count(), 0)
        for name in ('tree', 'people.pl', 'people.ru', 'people.en', 'people.uk'):
            text = urllib.request.urlopen(f'{URL}data/view/{name}.json').read().decode()
            self.assertNotIn('data:image', text)
            self.assertNotIn('base64', text)
        self.assertNotIn('data:image', json.dumps(meta))
        self.held.release()
        self.settled()
        expect(self.ui.card(ROOT_ID).locator('img.node-photo')).to_have_count(1)

    def test_TC_STORY_021_02_portraits_replace_skeletons_without_moving_anything(self):
        self.open(URL_ALL)
        self.assertEqual(self.page.locator('.node-skeleton').count(), 12)
        before = (boxes(self.page), self.transform(), self.page.locator('#connections path').count())
        for pid, (x, y, w, h) in before[0].items():  # the layout is the one of the reference tree
            card = GOLDEN['cards'][pid]
            self.assertEqual((x, y, w, h), (card['x'], card['y'], card['w'], card['h']), pid)
        self.held.release()
        self.settled()
        self.assertEqual(self.page.locator('img.node-photo').count(), 12)
        self.assertEqual((boxes(self.page), self.transform(), self.page.locator('#connections path').count()), before)

    def transform(self):
        return self.page.evaluate('document.getElementById("world").style.transform')

    def test_TC_STORY_021_03_failed_portraits_become_initials(self):
        meta = site_meta(URL_ALL)
        gone, broken = (meta['portraits'][pid]['thumb'] for pid in (FATHER, MOTHER))
        self.ui = Page(base=URL_ALL)
        self.page = self.ui.page
        self.page.route('**/' + gone, lambda route: route.fulfill(status=404, body='missing'))
        self.page.route('**/' + broken, lambda route: route.fulfill(status=200, content_type='image/jpeg', body=b'not an image'))
        self.ui.open()
        self.settled()
        for pid in (FATHER, MOTHER):
            card = self.ui.card(pid)
            self.assertEqual(card.locator('img').count(), 0, pid)
            expect(card.locator('.node-placeholder')).to_contain_text('brak zdjęcia')
        self.assertEqual(self.page.locator('img.node-photo').count(), 10)
        self.assertEqual(self.page.locator('.person-node').count(), 12)
        self.ui.errors[:] = [e for e in self.ui.errors if gone not in e]
        self.ui.tap_card(ROOT_ID)  # the tree keeps working
        self.assertIn(ROOT_ID, self.ui.selected())

    def test_TC_STORY_021_04_everything_works_while_portraits_load(self):
        self.open(URL_ALL, PHONE, True, limit=5)
        self.assertGreater(self.page.locator('.node-skeleton').count(), 0)
        self.page.click('#open-mobile-menu')
        self.page.click('#open-mobile-search')
        self.page.fill('#person-search', 'Testowa')
        self.assertGreater(self.page.locator('#search-results button').count(), 0)
        self.page.locator('#search-results button').first.click()
        self.assertGreater(self.page.locator('.person-node.lineage-member .node-skeleton, .person-node.lineage-member .node-photo').count(), 0,
                           'the family line is lit on cards with skeletons')
        self.assertGreater(self.page.locator('.person-node.lineage-member .node-skeleton').count(), 0)
        self.ui.open_details(self.ui.selected()[0])
        expect(self.page.locator('#person-details .details-hero')).to_be_visible()
        self.page.click('#close-person')
        for language in ('ru', 'en', 'uk', 'pl'):
            self.page.evaluate(f'(() => {{ const s = document.getElementById("language-select"); s.value = "{language}"; s.dispatchEvent(new Event("change")); }})()')
            self.page.wait_for_function(f'document.documentElement.lang === "{language}"')
        before = self.transform()
        self.page.mouse.move(200, 400)
        self.page.mouse.down()
        self.page.mouse.move(120, 330, steps=4)
        self.page.mouse.up()
        self.assertNotEqual(self.transform(), before)
        self.held.release()
        self.settled()
        counts = {}
        for url in self.held.urls:
            counts[url] = counts.get(url, 0) + 1
        self.assertEqual(sorted(counts.values()), [1] * 12, 'A portrait is requested once, language changes do not repeat it')
        self.assertEqual(len(counts), 12)

    def test_TC_STORY_021_05_visible_portraits_first(self):
        self.open(URL_ALL, PHONE, True)
        meta = site_meta(URL_ALL)
        visible = set(self.page.evaluate('''[...document.querySelectorAll('.person-node')].filter(e => {
            const r = e.getBoundingClientRect(), v = document.getElementById('viewport').getBoundingClientRect();
            const left = document.getElementById('generation-scale').getBoundingClientRect().right;  // the scale covers the edge
            return r.right > left && r.left < v.right && r.bottom > v.top && r.top < v.bottom;
        }).map(e => e.dataset.person)'''))
        self.assertTrue(0 < len(visible) < 12, 'a part of the cards is outside the screen')
        self.held.release()
        self.settled()
        order = [pid for url in self.held.urls for pid, item in meta['portraits'].items() if url.endswith(item['thumb'])]
        self.assertEqual(len(order), 12)
        positions = {pid: i for i, pid in enumerate(order)}
        self.assertLess(max(positions[pid] for pid in visible), min(positions[pid] for pid in positions if pid not in visible),
                        'visible portraits are requested before the others')

    def test_TC_STORY_021_06_pdf_waits_for_every_portrait_and_runs_once(self):
        self.page_images = 0
        self.open(URL_ALL)
        self.page.evaluate('''window.__images = 0; const draw = CanvasRenderingContext2D.prototype.drawImage;
            CanvasRenderingContext2D.prototype.drawImage = function (image, ...rest) { if (image instanceof HTMLImageElement) window.__images++; return draw.call(this, image, ...rest); }; true''')
        downloads = []
        self.page.on('download', lambda download: downloads.append(download))
        self.page.click('#download-pdf')
        expect(self.page.locator('#export-message')).to_have_text('Czekam na portrety…')
        expect(self.page.locator('#download-pdf')).to_be_disabled()  # a second click does not start a second PDF
        self.held.release()
        self.page.wait_for_function('document.getElementById("export-message").textContent.includes("gotowy")', timeout=60000)
        self.assertEqual(len(downloads), 1)
        self.assertEqual(self.page.evaluate('window.__images'), 12, 'every assigned portrait is in the PDF')

    def test_TC_STORY_021_09_skeleton_is_visible_and_still_with_reduced_motion(self):
        self.open(URL_ALL, reduced_motion='reduce')
        skeleton = self.ui.card(ROOT_ID).locator('.node-skeleton')
        self.assertEqual(skeleton.evaluate('e => getComputedStyle(e).animationName'), 'none')
        self.assertEqual(skeleton.evaluate('e => [e.offsetWidth, e.offsetHeight]'), [174, 174])
        light = skeleton.evaluate('e => getComputedStyle(e).backgroundColor')
        self.assertNotEqual(light, 'rgba(0, 0, 0, 0)')
        self.ui.tap_card(ROOT_ID)  # the family line turns dark: the skeleton must differ from its surface
        dark = self.ui.card(ROOT_ID).locator('.node-skeleton').evaluate('e => getComputedStyle(e).backgroundColor')
        self.assertTrue(dark.startswith('rgba(255, 255, 255'), dark)
        self.ui.close()
        self.open(URL_ALL, {'width': 320, 'height': 640}, True)
        self.assertNotEqual(self.ui.card(ROOT_ID).locator('.node-skeleton').evaluate('e => getComputedStyle(e).animationName'), 'none')
        self.assertEqual(self.ui.card(ROOT_ID).locator('.node-skeleton').evaluate('e => [e.offsetWidth, e.offsetHeight]'), [174, 174])


class ReviewFixes(unittest.TestCase):
    """STORY-021, findings of the review of stage A."""

    def setUp(self):
        self.ui = None

    def tearDown(self):
        if self.ui:
            errors, _ = self.ui.errors, self.ui.close()
            self.assertEqual(errors, [], 'В консоли браузера есть ошибки JavaScript/HTTP')

    def test_language_changed_before_the_first_cards_arrive_wins(self):
        self.ui = Page(base=URL)
        page, held = self.ui.page, []
        page.route('**/data/view/people.pl.json', lambda route: held.append(route))
        page.goto(URL)
        page.wait_for_selector('.person-node')
        self.assertEqual(page.locator('.person-node').first.get_attribute('aria-busy'), 'true')
        self.assertEqual(page.locator('.person-node').first.get_attribute('tabindex'), '-1')
        page.evaluate('(() => { const s = document.getElementById("language-select"); s.value = "ru"; s.dispatchEvent(new Event("change")); })()')
        page.wait_for_function('window.GENEALOGY.cardsLanguage === "ru"')
        held[0].continue_()
        page.wait_for_timeout(300)
        self.assertEqual(page.evaluate('[window.GENEALOGY.cardsLanguage, document.documentElement.lang]'), ['ru', 'ru'])
        ru = json.loads(urllib.request.urlopen(f'{URL}data/view/people.ru.json').read())['people'][ROOT_ID]['firstName']
        expect(self.ui.card(ROOT_ID).locator('.node-name').first).to_contain_text(ru)
        self.assertEqual(page.locator('[aria-busy="true"]').count(), 0)

    def test_language_failure_with_open_details_is_shown_inside_the_dialog(self):
        self.ui = Page(base=URL)
        self.ui.open()
        page = self.ui.page
        page.route('**/data/view/people.ru.json', lambda route: route.fulfill(status=500, body='{}'))
        self.ui.open_details(ROOT_ID)
        page.evaluate('(() => { const s = document.getElementById("language-select"); s.value = "ru"; s.dispatchEvent(new Event("change")); })()')
        status = page.locator('#person-status')
        expect(status).to_be_visible()
        expect(status).to_have_attribute('role', 'alert')
        self.assertEqual(page.input_value('#language-select'), 'pl')
        self.assertTrue(page.locator('#person-dialog').evaluate('d => d.open'))
        self.ui.errors[:] = [e for e in self.ui.errors if '500' not in e]

    def pdf(self, fail_first_only):
        self.ui = Page(base=URL_ALL)
        page = self.ui.page
        meta = site_meta(URL_ALL)
        thumb, calls = meta['portraits'][FATHER]['thumb'], []

        def handle(route):
            calls.append(1)
            if fail_first_only and len(calls) > 1:
                return route.continue_()
            route.fulfill(status=404, body='gone')
        page.route('**/' + thumb, handle)
        self.ui.open()
        page.wait_for_function('document.querySelectorAll(".person-node .node-skeleton").length === 0')
        page.evaluate("""window.__images = 0; const draw = CanvasRenderingContext2D.prototype.drawImage;
            CanvasRenderingContext2D.prototype.drawImage = function (image, ...rest) { if (image instanceof HTMLImageElement) window.__images++; return draw.call(this, image, ...rest); }; true""")
        with page.expect_download(timeout=60000):
            page.click('#download-pdf')
        page.wait_for_function('document.getElementById("export-message").textContent.includes("gotowy")', timeout=60000)
        self.ui.errors[:] = [e for e in self.ui.errors if thumb not in e and '404' not in e]
        return page, len(calls)

    def test_pdf_retries_a_failed_portrait_once(self):
        page, calls = self.pdf(fail_first_only=True)
        self.assertEqual(calls, 2)
        self.assertEqual(page.evaluate('window.__images'), 12)
        expect(page.locator('#export-message')).to_have_text('PDF jest gotowy.')

    def test_pdf_reports_portraits_that_still_fail(self):
        page, calls = self.pdf(fail_first_only=False)
        self.assertEqual(calls, 2, 'one retry, not a loop')
        self.assertEqual(page.evaluate('window.__images'), 11)
        expect(page.locator('#export-message')).to_contain_text('1 portretów nie udało się wczytać')


class FamilyPage(Page):
    """A page of the family site (STORY-027) with every outside address mocked (tests/family_mock.py)."""

    def __init__(self, *args, **kwargs):
        kwargs.setdefault('base', URL_FAMILY)
        super().__init__(*args, **kwargs)
        self.mock = FamilyMock(SITE_FAMILY.name, self.base, SITE_API.name).install(self.context)
        self.requests = []  # every request of the page: (url, method)
        self.page.on('request', lambda request: self.requests.append(request.url))
        self.allowed = []  # parts of the console errors this test provokes on purpose (HTTP 403, 503 ...)

    def seed(self, account='member', flagged=True):
        """A browser that has signed in before: the flag and the session of the SDK stub are in localStorage."""
        self.page.goto(self.base + 'locales/pl.json')
        self.page.evaluate('([flag, session]) => { if (flag) localStorage.setItem("familyTree.signedIn", "1"); if (session) localStorage.setItem("fake-auth-session", JSON.stringify(session)); }',
                           [flagged, family_mock.ACCOUNTS[account] if account else None])
        return self

    def auth(self, **values):
        self.page.evaluate('values => Object.assign(window.__fakeAuth, values)', values)

    def sign_in(self, account='member', button='#family-sign-in'):
        """BUG-009: a person shows the intent (the pointer on the button) and the preload is over when the click comes."""
        self.auth(next=account)
        self.page.hover(button)
        self.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.signInReady()', timeout=15000)
        self.page.click(button)

    def wait_family(self):
        self.page.wait_for_function('document.body.classList.contains("family-mode") && window.GENEALOGY && window.GENEALOGY.cardsLanguage', timeout=15000)
        self.page.wait_for_timeout(150)
        return self

    def storage_state(self):
        return self.page.evaluate("""async () => ({local: Object.keys(localStorage).sort(), session: Object.keys(sessionStorage),
            indexed: (indexedDB.databases ? await indexedDB.databases() : []).length, caches: await caches.keys()})""")

    def foreign(self):
        """Requests to addresses other than the site."""
        return [url for url in self.requests if not url.startswith(self.base) and not url.startswith('data:') and not url.startswith('blob:')]

    def names(self):
        return self.page.eval_on_selector_all('.person-node .node-name', 'els => els.map(e => e.textContent)')

    def close(self):
        super().close()


class FamilyCase(unittest.TestCase):
    def tearDown(self):
        ui = getattr(self, 'ui', None)
        if ui:
            errors = [e for e in ui.errors if not any(part in e for part in ui.allowed)]
            ui.close()
            self.ui = None
            self.assertEqual(errors, [], 'В консоли браузера есть ошибки JavaScript/HTTP')

    def family(self, **kwargs):
        self.ui = FamilyPage(**kwargs)
        return self.ui

    def member(self, **kwargs):
        ui = self.family(**kwargs).seed()
        ui.open()
        return ui.wait_family()


class FamilyGuest(FamilyCase):
    def test_TC_STORY_027_01_guest_makes_no_request_to_firebase_storage_or_api(self):
        ui = self.family(base=URL_FAMILY_V3).open()  # the older guest page, which opens Details from the site (v3)
        ui.open_details(ROOT_ID)
        ui.page.click('#enlarge-portrait')
        ui.page.click('#close-photo')
        ui.page.click('#close-person')
        for lang in ('ru', 'en', 'uk', 'pl'):
            ui.page.select_option('#language-select', lang)
            ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')
        ui.page.fill('#person-search', 'Os')
        self.assertEqual(ui.foreign(), [])
        self.assertEqual(ui.mock.log, [])
        self.assertFalse([url for url in ui.requests if 'firebase-auth' in url or 'config.json' in url or 'family-' in url and url.endswith('.json')])
        expect(ui.page.locator('#family-sign-in')).to_be_visible()
        expect(ui.page.locator('#family-badge')).to_be_hidden()
        self.assertEqual(ui.storage_state()['local'], ['genealogy-language'])

    def test_a_site_without_the_configuration_has_no_sign_in(self):
        ui = self.family(base=URL).open()
        expect(ui.page.locator('#family-sign-in')).to_be_hidden()
        self.assertEqual(ui.mock.log, [])


class FamilySignIn(FamilyCase):
    def test_TC_STORY_027_02_sign_in_loads_the_sdk_copy_then_asks_the_api(self):
        ui = self.family().open()
        ui.page.evaluate('window.__marker = 1')
        self.assertFalse(ui.mock.requests('sdk'))
        ui.sign_in()
        ui.wait_family()
        log = ui.mock.log
        self.assertEqual([item['kind'] for item in log][:2], ['sdk', 'api'])
        self.assertTrue(log[1]['url'].endswith(PREFIX + '/tree'), log[1]['url'])
        self.assertEqual(ui.foreign(), [item['url'] for item in log if item['kind'] != 'sdk'] and ui.foreign())
        self.assertFalse([url for url in ui.requests if 'gstatic' in url])
        self.assertEqual(ui.page.evaluate('window.__marker'), 1)  # the page was not reloaded
        expect(ui.page.locator('#family-badge')).to_be_visible()
        expect(ui.page.locator('#family-email')).to_have_text('member@example.test')
        self.assertEqual(ui.page.evaluate('window.__fakeAuth.config.projectId'), family_mock.PROJECT)
        self.assertEqual(ui.storage_state()['local'], ['fake-auth-session', 'familyTree.signedIn'])

    def test_TC_STORY_027_02_vendor_copy_agrees_with_its_recorded_hash_and_no_secrets_in_the_site(self):  # consistency of file and record; genuineness is a matter of the review at every SDK update
        vendor = ROOT_DIR / 'web/vendor'
        readme = (vendor / 'firebase-README.md').read_text()
        digest = hashlib.sha256((vendor / 'firebase-auth.js').read_bytes()).hexdigest()
        self.assertIn(f'SHA-256: {digest}', readme)
        self.assertIn('firebase 12.19.0', readme)
        self.assertNotIn('gstatic.com/firebasejs', (vendor / 'firebase-auth.js').read_text())
        pattern = re.compile(r'private_key|BEGIN (RSA )?PRIVATE KEY|"type":\\s*"service_account"|client_secret|Bearer [A-Za-z0-9._-]{20,}')
        for path in Path(SITE_FAMILY.name).rglob('*'):
            if path.is_file() and path.suffix in ('.json', '.js', '.html', '.css') and path.name != 'firebase-auth.js':
                self.assertIsNone(pattern.search(path.read_text(errors='ignore')), str(path))
        tracked = subprocess.run(['git', 'ls-files'], cwd=ROOT_DIR, capture_output=True, text=True).stdout
        self.assertNotRegex(tracked, r'(?i)service[-_]?account|platform-web\\.json$')
        config = json.loads((Path(SITE_FAMILY.name) / 'data/view/config.json').read_text())
        self.assertEqual(set(config['firebase']), {'apiKey', 'authDomain', 'projectId', 'appId', 'storageBucket'})

    def test_TC_STORY_027_03_member_sees_the_data_of_the_api_in_stages(self):
        ui = self.family().open()
        guest_name = ui.card(FATHER).locator('.node-name').first.text_content()
        ui.sign_in()
        ui.wait_family()
        expect(ui.card(FATHER).locator('.node-name').first).to_have_text(family_mock.DIFFERENT_NAME)
        self.assertNotEqual(guest_name, family_mock.DIFFERENT_NAME)
        self.assertEqual([path for path in ui.mock.api_paths() if path != PREFIX + '/me'], [PREFIX + '/tree', PREFIX + '/people?lang=pl'])
        self.assertEqual(len([path for path in ui.mock.api_paths() if path == PREFIX + '/me']), 1)  # STORY-030: who the account is, once (asked right after the tree)
        for headers in (item['headers'] for item in ui.mock.requests('api')):
            self.assertEqual(headers['authorization'], 'Bearer token-u-member')
        ui.open_details(ROOT_ID)
        expect(ui.page.locator('#person-details .details-wait')).to_have_count(0)
        ui.page.click('#close-person')
        ui.open_details(MOTHER)
        expect(ui.page.locator('#person-details .details-wait')).to_have_count(0)
        self.assertEqual(sorted(path.split('?')[0].rsplit('/', 2)[-2] for path in ui.mock.api_paths() if '/details' in path), sorted([MOTHER, ROOT_ID]))
        count = len(ui.mock.log)
        ui.page.click('#close-person')
        ui.open_details(ROOT_ID)
        self.assertEqual(len([item for item in ui.mock.requests('api') if '/details' in item['url']]), 2)  # the second opening is from memory
        ui.page.reload()
        ui.page.wait_for_function('document.body.classList.contains("family-mode") && window.GENEALOGY.cardsLanguage', timeout=15000)
        self.assertFalse(ui.page.evaluate('window.__fakeAuth.signIns'))  # no sign-in window after the reload
        expect(ui.card(FATHER).locator('.node-name').first).to_have_text(family_mock.DIFFERENT_NAME)
        again = [item for item in ui.mock.requests('api')][-2:]
        self.assertTrue(all('if-none-match' not in item['headers'] for item in again))  # the memory of the tab is gone with the reload


class Gate:
    """BUG-009: requests of the site that wait until the test lets them go (a cold load on a slow network)."""

    def __init__(self, page, pattern):
        self.held, self.closed, self.seen = [], True, 0
        page.route(pattern, self.handle)

    def handle(self, route):
        self.seen += 1
        if self.closed:
            self.held.append(route)
        else:
            route.fallback()

    def release(self):
        self.closed = False
        held, self.held = self.held, []
        for route in held:
            route.fallback()

    def fail(self):
        held, self.held = self.held, []
        for route in held:
            route.abort('internetdisconnected')


PRELOAD = re.compile(r'data/view/config\.json|vendor/firebase-auth\.js|firebase|googleapis|api\.family\.test')
SIGN_IN_BUTTONS = (('#family-sign-in', True, DESKTOP), ('#guest-sign-in', False, DESKTOP))
READY_TEXT = {'pl': 'Gotowe. Naciśnij przycisk logowania jeszcze raz.', 'en': 'Ready. Tap the sign-in button again.',
              'ru': 'Готово. Нажмите кнопку входа ещё раз.', 'uk': 'Готово. Натисніть кнопку входу ще раз.'}


class FamilyIntentSignIn(FamilyCase):
    """BUG-009: the configuration and the SDK are loaded on the intent (pointer, focus, touch) on a sign-in button, never
    on the page load, so that the click opens the popup in its own task (Safari drops the gesture after any wait).
    Chrome cannot reproduce the block of Safari: the tests check the cause (the stub records `window.event.type` at the first
    line of signIn()). The check in real Safari (macOS, iOS) is manual and was not performed (TC-BUG-009-07, -08)."""

    def page_of(self, classic, **kwargs):
        """The older guest page (the header button) or the guest view of STORY-039 (the guest button), opened and drawn."""
        ui = self.family(classic=classic, **kwargs)
        return self.opened(ui)

    def opened(self, ui):
        if ui.classic:
            return ui.open()
        ui.page.goto(ui.base)
        ui.page.wait_for_selector('.guest-card')
        ui.page.wait_for_function('window.GENEALOGY?.cardsLanguage && document.querySelectorAll(".gc-skeleton").length === 0')
        ui.page.wait_for_timeout(250)
        return ui

    def preload_requests(self, ui):
        return [url for url in ui.requests if PRELOAD.search(url)]

    def button_state(self, ui, selector):
        return ui.page.evaluate("""selector => { const b = document.querySelector(selector), r = b.getBoundingClientRect();
            return {text: b.textContent, cls: b.className, disabled: b.disabled, box: [r.x, r.y, r.width, r.height], scroll: document.documentElement.scrollWidth}; }""", selector)

    def test_TC_BUG_009_01_no_request_before_the_intent(self):
        for viewport, mobile in ((DESKTOP, False), (PHONE, True)):
            for lang in ('pl', 'en'):
                for classic in (True, False):
                    with self.subTest(viewport=viewport['width'], lang=lang, classic=classic):
                        ui = self.page_of(classic, viewport=viewport, mobile=mobile)
                        selector = '#family-sign-in' if classic else '#guest-sign-in'
                        if classic and mobile:
                            ui.page.click('#open-mobile-menu')
                        ui.page.select_option('#language-select' if classic else '#guest-language', lang)
                        if classic and mobile:
                            ui.page.click('#close-mobile-menu')
                        ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')
                        ui.page.mouse.wheel(0, 300)
                        if classic:
                            ui.page.locator('.person-node').first.click()
                            ui.page.mouse.click(5, 300)
                            if mobile:
                                ui.page.click('#open-mobile-menu')
                                ui.page.click('#close-mobile-menu')
                            if mobile:
                                self.assertNotIn(ui.page.evaluate('document.activeElement && document.activeElement.id'), ('family-sign-in', 'guest-sign-in'))
                        else:
                            ui.page.keyboard.press('Control+=')
                        ui.page.wait_for_timeout(400)
                        self.assertEqual(self.preload_requests(ui), [], 'no request before the intent')
                        self.assertEqual(ui.mock.log, [])
                        self.assertIsNone(ui.page.evaluate('window.__fakeAuth.loads'))
                        self.assertFalse(ui.page.evaluate('window.GENEALOGY_TEST_HOOKS.signInReady()'))
                        self.assertNotIn(ui.page.evaluate('document.activeElement && document.activeElement.id'), ('family-sign-in', 'guest-sign-in'))
                        ui.close()
                        self.ui = None

    def test_TC_BUG_009_01_a_package_and_a_page_without_the_configuration_make_no_request(self):
        ui = self.family(base=URL).open()  # no web configuration: no sign-in button, no session
        expect(ui.page.locator('#family-sign-in')).to_be_hidden()
        ui.page.hover('#language-select')
        ui.page.wait_for_timeout(300)
        self.assertEqual(self.preload_requests(ui), [])
        self.assertEqual(ui.mock.log, [])

    def test_TC_BUG_009_02_the_first_intent_preloads_once_and_changes_nothing_visible(self):
        for classic, selector, mobile, viewport in ((True, '#family-sign-in', False, DESKTOP), (False, '#guest-sign-in', False, DESKTOP),
                                                    (True, '#family-sign-in', True, PHONE), (False, '#guest-sign-in', True, PHONE)):
            with self.subTest(button=selector, phone=mobile):
                ui = self.page_of(classic, viewport=viewport, mobile=mobile)
                if mobile and classic:
                    ui.page.click('#open-mobile-menu')
                before = self.button_state(ui, selector)
                ui.page.hover(selector)
                ui.page.focus(selector)
                ui.page.hover(selector)
                ui.page.mouse.move(2, 2)
                ui.page.hover(selector)
                ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.signInReady()', timeout=15000)
                ui.page.wait_for_load_state('networkidle')
                self.assertEqual(len([u for u in ui.requests if u.endswith('data/view/config.json')]), 1)
                self.assertEqual(len([u for u in ui.requests if u.endswith('vendor/firebase-auth.js')]), 1)
                self.assertEqual(ui.page.evaluate('window.__fakeAuth.loads'), 1)
                self.assertIsNone(ui.page.evaluate('window.__fakeAuth.signIns'))
                self.assertEqual(self.button_state(ui, selector), before)
                self.assertEqual([item['kind'] for item in ui.mock.log], ['sdk'])  # nothing for the API before the sign-in
                ui.close()
                self.ui = None

    def test_TC_BUG_009_03_the_popup_is_opened_inside_the_click(self):
        for classic, selector in ((True, '#family-sign-in'), (False, '#guest-sign-in')):
            for how in ('click', 'enter', 'space'):
                with self.subTest(button=selector, how=how):
                    ui = self.page_of(classic)
                    ui.auth(next='member')
                    ui.page.hover(selector)
                    ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.signInReady()', timeout=15000)
                    ui.page.wait_for_timeout(1000)  # at least 1 s after the pointer entered, the preload is over
                    self.assertEqual(ui.page.evaluate('window.__fakeAuth.loads'), 1)
                    if how == 'click':
                        ui.page.click(selector)
                    else:
                        ui.page.focus(selector)
                        ui.page.keyboard.press('Enter' if how == 'enter' else 'Space')
                    ui.wait_family()
                    self.assertEqual(ui.page.evaluate('window.__fakeAuth.signIns'), 1)
                    self.assertEqual(ui.page.evaluate('window.__fakeAuth.signInEvent'), 'click')
                    ui.close()
                    self.ui = None

    def cold(self, lang='pl', classic=True, **kwargs):
        ui = self.family(classic=classic, **kwargs)
        ui.config_gate, ui.sdk_gate = Gate(ui.page, '**/data/view/config.json'), Gate(ui.page, '**/vendor/firebase-auth.js')
        self.opened(ui)
        if classic:
            ui.page.select_option('#language-select', lang)
        else:
            ui.page.select_option('#guest-language', lang)
        ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')
        return ui

    def test_TC_BUG_009_04_a_click_before_the_preload_asks_for_another_tap_in_the_language(self):
        for lang in ('pl', 'en', 'ru', 'uk'):
            for classic, selector in ((True, '#family-sign-in'), (False, '#guest-sign-in')):
                with self.subTest(lang=lang, button=selector):
                    ui = self.cold(lang, classic)
                    ui.auth(next='member')
                    ui.page.click(selector)  # the pointer has just entered: the load is in flight
                    ui.page.wait_for_timeout(300)
                    self.assertIsNone(ui.page.evaluate('window.__fakeAuth.signIns'), 'no popup after a wait')
                    expect(ui.page.locator('#family-panel')).to_be_hidden()  # nothing to say yet: the load is not over
                    ui.config_gate.release()
                    ui.sdk_gate.release()
                    expect(ui.page.locator('#family-panel-text')).to_have_text(READY_TEXT[lang])
                    expect(ui.page.locator(selector)).to_be_enabled()
                    self.assertNotIn('…', ui.page.locator(selector).text_content())
                    self.assertIsNone(ui.page.evaluate('window.__fakeAuth.signIns'))
                    ui.page.click('#family-panel-ok')
                    ui.page.click(selector)
                    ui.wait_family()
                    self.assertEqual(ui.page.evaluate('window.__fakeAuth.signIns'), 1)
                    self.assertEqual(ui.page.evaluate('window.__fakeAuth.signInEvent'), 'click')
                    ui.close()
                    self.ui = None

    def test_TC_BUG_009_04_a_failed_preload_shows_the_existing_message_and_the_next_intent_retries(self):
        ui = self.cold('pl', True)
        ui.allowed = ['Failed to load', 'net::']
        ui.auth(next='member')
        ui.page.click('#family-sign-in')
        ui.config_gate.fail()
        expect(ui.page.locator('#family-panel-text')).to_have_text('Brak połączenia z siecią. Sprawdź internet i spróbuj ponownie.')
        self.assertIsNone(ui.page.evaluate('window.__fakeAuth.signIns'))
        ui.page.click('#family-panel-ok')
        expect(ui.page.locator('#family-sign-in')).to_be_enabled()
        ui.config_gate.release()  # the network is back
        ui.sdk_gate.release()
        ui.page.hover('#family-sign-in')
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.signInReady()', timeout=15000)
        ui.page.click('#family-sign-in')
        ui.wait_family()
        self.assertEqual(ui.page.evaluate('window.__fakeAuth.signIns'), 1)
        self.assertEqual(ui.page.evaluate('window.__fakeAuth.signInEvent'), 'click')

    def test_TC_BUG_009_05_touch_preloads_on_touchstart_and_keyboard_on_focus(self):
        for classic, selector in ((True, '#family-sign-in'), (False, '#guest-sign-in')):
            with self.subTest(touch=selector):
                ui = self.page_of(classic, viewport=PHONE, mobile=True)
                ui.auth(next='member')
                if classic:
                    ui.page.click('#open-mobile-menu')
                self.assertEqual(self.preload_requests(ui), [])
                ui.page.evaluate("""selector => { window.__order = []; const b = document.querySelector(selector);
                    b.addEventListener('touchstart', () => window.__order.push('touchstart'), {capture: true});
                    b.addEventListener('click', () => window.__order.push('click'), {capture: true}); }""", selector)
                ui.page.locator(selector).dispatch_event('touchstart')  # the finger lands: preload begins
                ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.signInReady()', timeout=15000)
                self.assertEqual(ui.page.evaluate('window.__fakeAuth.loads'), 1)
                ui.page.locator(selector).tap()
                ui.wait_family()
                self.assertEqual(ui.page.evaluate('window.__fakeAuth.signInEvent'), 'click')
                self.assertEqual(ui.page.evaluate('window.__fakeAuth.signIns'), 1)
                self.assertFalse(ui.dialog_open('mobile-menu'))
                ui.close()
                self.ui = None
        for classic, selector in ((True, '#family-sign-in'), (False, '#guest-sign-in')):
            with self.subTest(tab=selector):
                ui = self.page_of(classic)
                ui.auth(next='member')
                ui.page.focus(selector)  # what Tab does
                self.assertTrue(ui.page.evaluate('document.activeElement.id === "%s"' % selector[1:]))
                ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.signInReady()', timeout=15000)
                ui.page.keyboard.press('Enter')
                ui.wait_family()
                self.assertEqual(ui.page.evaluate('window.__fakeAuth.signInEvent'), 'click')
                ui.close()
                self.ui = None

    def test_TC_BUG_009_06_cancel_and_blocked_keep_their_messages_after_a_preload(self):
        ui = self.family().open()
        ui.auth(next='cancel')
        ui.page.hover('#family-sign-in')
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.signInReady()', timeout=15000)
        ui.page.click('#family-sign-in')
        ui.page.wait_for_function('window.__fakeAuth.signIns === 1')
        expect(ui.page.locator('#family-sign-in')).to_be_enabled()
        expect(ui.page.locator('#family-panel')).to_be_hidden()
        ui.auth(next='blocked')
        ui.page.click('#family-sign-in')
        expect(ui.page.locator('#family-panel-text')).to_have_text('Przeglądarka zablokowała okno logowania. Zezwól na okna i spróbuj ponownie.')
        self.assertEqual(ui.page.evaluate('window.__fakeAuth.signIns'), 2)
        self.assertEqual(ui.page.evaluate('window.__fakeAuth.signInEvent'), 'click')


def locale_text(lang, key):
    return json.loads((ROOT_DIR / 'locales' / f'{lang}.json').read_text()).get(key, key)


class FamilyModeBehaviour(FamilyCase):
    def test_TC_STORY_027_04_language_search_lineage_details_and_pdf_work_as_for_the_guest(self):
        ui = self.member()
        page = ui.page
        for lang in ('ru', 'en', 'uk', 'pl'):
            page.select_option('#language-select', lang)
            page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')
        people = [p for p in ui.mock.api_paths() if '/people?' in p]
        self.assertEqual(sorted(people), sorted(f'{PREFIX}/people?lang={lang}' for lang in ('pl', 'ru', 'en', 'uk')))  # one request per language, pl again from memory
        page.fill('#person-search', family_mock.DIFFERENT_NAME)
        expect(page.locator('#search-results button')).to_have_count(1)
        page.fill('#person-search', '')
        ui.fit()
        ui.tap_card(COUSIN)
        self.assertIn(COUSIN, ui.lineage())
        self.assertGreater(len(ui.lineage()), 2)
        ui.open_details(COUSIN)
        page.click('#close-person')
        ui.open_details(COUSIN)
        self.assertEqual(len([p for p in ui.mock.api_paths() if f'/people/{COUSIN}/details' in p]), 1)
        page.click('#close-person')
        page.evaluate("""window.__images = 0; const draw = CanvasRenderingContext2D.prototype.drawImage;
            CanvasRenderingContext2D.prototype.drawImage = function (image, ...rest) { if (image instanceof HTMLImageElement) window.__images++; return draw.call(this, image, ...rest); }; true""")
        with page.expect_download(timeout=60000):
            page.click('#download-pdf')
        page.wait_for_function('document.getElementById("export-message").textContent.includes("gotowy")', timeout=60000)
        self.assertEqual(page.evaluate('window.__images'), 12)  # every portrait of the tree is in the PDF
        expect(page.locator('#export-message')).to_have_text('PDF jest gotowy.')

    def test_TC_STORY_027_05_accounts_without_the_right_are_signed_out_and_see_the_guest_site(self):
        for account in ('nomember', 'disabled', 'otherapp'):
            with self.subTest(account=account):
                ui = self.family().open()
                ui.allowed = ['403']
                guest_name = ui.card(FATHER).locator('.node-name').first.text_content()
                ui.sign_in(account)
                expect(ui.page.locator('#family-panel')).to_be_visible()
                expect(ui.page.locator('#family-panel-text')).to_have_text('To konto Google nie ma dostępu do drzewa rodzinnego. Wylogowano.')
                self.assertEqual(ui.page.evaluate('window.__fakeAuth.signOuts'), 1)
                self.assertEqual(ui.storage_state()['local'], [])
                self.assertEqual([p for p in ui.mock.api_paths() if '/people' in p], [])
                self.assertEqual(ui.mock.requests('firestore') + ui.mock.requests('storage'), [])
                expect(ui.card(FATHER).locator('.node-name').first).to_have_text(guest_name)
                expect(ui.page.locator('#family-badge')).to_be_hidden()
                expect(ui.page.locator('#family-sign-in')).to_be_visible()
                self.tearDown()

    def test_TC_STORY_027_05_the_message_of_a_refused_account_is_in_every_language(self):
        key = 'To konto Google nie ma dostępu do drzewa rodzinnego. Wylogowano.'
        for lang in ('ru', 'en', 'uk'):
            with self.subTest(lang=lang):
                ui = self.family().open()
                ui.allowed = ['403']
                ui.page.select_option('#language-select', lang)
                ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')
                ui.sign_in('nomember')
                expect(ui.page.locator('#family-panel-text')).to_have_text(locale_text(lang, key))
                expect(ui.page.locator('#family-panel-ok')).to_have_text('OK')
                self.tearDown()

    def blocked(self, ui):
        expect(ui.page.locator('#family-panel')).to_be_visible()
        expect(ui.page.locator('#family-panel')).to_have_attribute('role', 'alert')
        expect(ui.page.locator('#family-panel-retry')).to_be_visible()
        expect(ui.page.locator('#family-panel-signout')).to_be_visible()
        self.assertEqual(ui.page.locator('.person-node').count(), 0)
        self.assertEqual(ui.page.locator('#world svg *').count(), 0)
        expect(ui.page.locator('#family-badge')).to_be_hidden()
        text = ui.page.evaluate('document.body.innerText')
        self.assertNotIn(family_mock.DIFFERENT_NAME, text)

    def test_TC_STORY_027_06_api_failure_at_sign_in_shows_only_the_message_and_retry_opens_the_family_mode(self):
        for failure in ('503', 'offline', 'rate'):
            with self.subTest(failure=failure):
                ui = self.family().open()
                ui.allowed = ['503', '429', 'net::']
                guest_name = ui.card(FATHER).locator('.node-name').first.text_content()
                if failure == '503':
                    ui.mock.api_fault = lambda path: (503, {'error': 'unavailable'})
                elif failure == 'offline':
                    ui.mock.offline = True
                else:
                    ui.mock.api_fault = lambda path: (429, {'error': 'rate_limited'})
                ui.sign_in()
                self.blocked(ui)
                self.assertNotIn(guest_name, ui.page.evaluate('document.body.innerText'))
                ui.mock.api_fault, ui.mock.offline = None, False
                ui.page.click('#family-panel-retry')
                ui.wait_family()
                expect(ui.card(FATHER).locator('.node-name').first).to_have_text(family_mock.DIFFERENT_NAME)
                self.tearDown()

    def test_TC_STORY_027_06_sign_out_from_the_error_returns_the_guest_snapshot(self):
        ui = self.family().open()
        ui.allowed = ['503']
        guest_name = ui.card(FATHER).locator('.node-name').first.text_content()
        ui.mock.api_fault = lambda path: (503, {})
        ui.sign_in()
        self.blocked(ui)
        ui.page.click('#family-panel-signout')
        ui.page.wait_for_function('document.querySelectorAll(".person-node .node-name").length > 0')
        expect(ui.card(FATHER).locator('.node-name').first).to_have_text(guest_name)
        expect(ui.page.locator('#family-panel')).to_be_hidden()
        self.assertEqual(ui.storage_state()['local'], [])

    def test_TC_STORY_027_06_failure_when_the_session_is_restored(self):
        ui = self.family().seed()
        ui.allowed = ['503']
        ui.mock.api_fault = lambda path: (503, {})
        ui.page.goto(ui.base)
        self.blocked(ui)
        self.assertEqual(ui.page.locator('[data-person]').count(), 0)
        self.assertFalse([url for url in ui.requests if '/data/view/tree.json' in url or '/data/view/people.' in url])  # no snapshot in its place
        ui.mock.api_fault = None
        ui.page.click('#family-panel-retry')
        ui.page.wait_for_function('document.body.classList.contains("family-mode") && window.GENEALOGY.cardsLanguage', timeout=15000)
        expect(ui.card(FATHER).locator('.node-name').first).to_have_text(family_mock.DIFFERENT_NAME)

    def test_TC_STORY_027_06_failure_in_the_session_hides_the_tree(self):
        ui = self.member()
        ui.allowed = ['503']
        ui.mock.api_fault = lambda path: (503, {}) if 'lang=ru' in path else None
        ui.page.select_option('#language-select', 'ru')
        self.blocked(ui)
        ui.mock.api_fault = None
        ui.page.click('#family-panel-retry')
        ui.wait_family()
        self.assertEqual(ui.page.evaluate('window.GENEALOGY.cardsLanguage'), 'pl')  # the language that was shown stays
        expect(ui.card(FATHER).locator('.node-name').first).to_have_text(family_mock.DIFFERENT_NAME)

    def test_TC_STORY_027_06_failure_of_details_in_the_session_hides_the_tree(self):
        ui = self.member()
        ui.allowed = ['503']
        ui.mock.api_fault = lambda path: (503, {}) if '/details' in path else None
        ui.fit()
        ui.tap_card(ROOT_ID)
        ui.tap_card(ROOT_ID)
        self.blocked(ui)


BLOB_TRACKER = """(() => { const live = new Set(), create = URL.createObjectURL, revoke = URL.revokeObjectURL;
  window.__blobs = {live, created: 0, revoked: 0};
  URL.createObjectURL = function (blob) { const url = create.call(URL, blob); live.add(url); window.__blobs.created++; return url; };
  URL.revokeObjectURL = function (url) { live.delete(url); window.__blobs.revoked++; return revoke.call(URL, url); }; })();"""


class FamilyPortraits(FamilyCase):
    def portraits_page(self, faults=None, **kwargs):
        ui = self.family(**kwargs).seed()
        ui.mock.photo_fault = faults or {}
        ui.open()
        ui.wait_family()
        ui.page.wait_for_function('document.querySelectorAll(".person-node .node-skeleton").length === 0', timeout=15000)
        return ui

    def test_TC_STORY_027_07_portraits_come_from_storage_under_the_token_and_failures_become_initials(self):
        faults = {MOTHER: 'no-document', FATHER: 404, SIBLING: 'broken', GRANDMOTHER_DEAD: 403}
        ui = self.portraits_page(faults)
        ui.allowed = ['404', '403']
        photos = [item for item in ui.mock.requests('storage')]
        self.assertTrue(photos)
        for item in photos:
            self.assertRegex(item['headers']['authorization'], r'^Firebase token-u-member$')
            self.assertIn('alt=media', item['url'])
            self.assertNotIn('token=', item['url'])
        self.assertEqual(len(ui.mock.requests('firestore')), 1)
        self.assertEqual(ui.mock.requests('firestore')[0]['headers']['authorization'], 'Bearer token-u-member')
        self.assertFalse([url for url in ui.requests if url.startswith(ui.base + 'photos/')])  # nothing from the Hosting
        for pid in (MOTHER, FATHER, SIBLING, GRANDMOTHER_DEAD):
            self.assertEqual(ui.card(pid).locator('img.node-photo').count(), 0, pid)
            expect(ui.card(pid).locator('.node-placeholder')).to_have_count(1)
        for pid in (ROOT_ID, COUSIN):
            self.assertTrue(ui.card(pid).locator('img.node-photo').get_attribute('src').startswith('blob:'))
        self.assertEqual(ui.page.evaluate('document.querySelectorAll("img[src]:not([src^=blob]):not([src^=data])").length'), 0)

    def test_TC_STORY_027_07_the_full_view_loads_the_original_from_storage(self):
        ui = self.portraits_page()
        ui.open_details(ROOT_ID)
        before = len(ui.mock.requests('storage'))
        ui.page.click('#enlarge-portrait')
        ui.page.wait_for_function('document.getElementById("full-photo").src.startsWith("blob:") && document.getElementById("full-photo").src !== document.querySelector("#enlarge-portrait img").src', timeout=10000)
        originals = [item for item in ui.mock.requests('storage')[before:] if '%2Foriginal.png' in item['url']]
        self.assertEqual(len(originals), 1)
        self.assertEqual(originals[0]['headers']['authorization'], 'Firebase token-u-member')

    def test_TC_STORY_027_08_no_download_tokens_and_no_object_addresses_in_the_guest_site(self):
        ui = self.portraits_page()
        self.assertFalse([item for item in ui.mock.requests('storage') if 'token' in item['url'].lower()])
        site = Path(SITE_FAMILY.name)
        for path in list((site / 'data').rglob('*.json')) + [site / 'index.html'] + list((site / 'web').glob('*.js')):
            if path.name == 'firebase-auth.js':
                continue
            text = path.read_text(errors='ignore')
            self.assertIsNone(re.search(r'apps/familyTree/photos/[0-9a-f]{64}', text), str(path))  # no address of an object
            self.assertNotIn('firebaseStorageDownloadTokens', text, str(path))
        self.assertTrue(all(portrait['thumb'].startswith('photos/thumb/') for portrait in site_meta(ui.base)['portraits'].values()))

    def test_TC_STORY_027_19_layout_is_the_same_in_both_modes_and_no_shift_when_portraits_arrive(self):
        guest = Page(base=URL_FAMILY).open()
        try:
            guest_boxes = boxes(guest.page)
        finally:
            guest.close()
        ui = self.family().seed()
        held = ui.mock.hold('storage')
        ui.open()
        ui.wait_family()
        skeletons = boxes(ui.page)
        ui.mock.release(held)
        ui.page.wait_for_function('document.querySelectorAll(".person-node .node-skeleton").length === 0', timeout=15000)
        self.assertEqual(skeletons, guest_boxes)
        self.assertEqual(boxes(ui.page), guest_boxes)


class FamilySession(FamilyCase):
    def test_TC_STORY_027_10_sign_out_leaves_nothing_of_the_family(self):
        ui = self.family().seed()
        ui.context.add_init_script(BLOB_TRACKER)
        ui.open()
        ui.wait_family()
        ui.page.wait_for_function('document.querySelectorAll(".person-node .node-skeleton").length === 0', timeout=15000)
        ui.open_details(ROOT_ID)
        ui.page.click('#enlarge-portrait')
        ui.page.wait_for_function('document.getElementById("full-photo").src.startsWith("blob:") && document.getElementById("full-photo").src !== document.querySelector("#enlarge-portrait img").src')
        ui.page.click('#close-photo')
        ui.page.click('#close-person')
        family_urls = ui.page.evaluate('[...window.__blobs.live]')
        self.assertTrue(family_urls)
        mocked = len(ui.mock.log)
        ui.page.click('#family-sign-out')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0 && window.GENEALOGY.cardsLanguage')
        ui.page.wait_for_timeout(300)
        html = ui.page.evaluate('document.documentElement.outerHTML')
        self.assertNotIn(family_mock.DIFFERENT_NAME, html)
        live = ui.page.evaluate('[...window.__blobs.live]')
        self.assertFalse(set(family_urls) & set(live), 'blob URLs of the family portraits stay alive')
        for url in family_urls:
            self.assertNotIn(url, html)
        self.assertEqual(ui.page.evaluate('document.getElementById("full-photo").getAttribute("src")'), None)
        self.assertEqual(ui.page.locator('#person-details').inner_text(), '')
        self.assertEqual(ui.mock.log[mocked:], [])  # no request to the API, Firestore or Storage after the sign-out
        state = ui.storage_state()
        self.assertEqual(state, {'local': [], 'session': [], 'indexed': 0, 'caches': []})
        ui.page.reload()
        ui.page.wait_for_selector('.person-node')
        ui.page.wait_for_timeout(300)
        self.assertEqual(ui.mock.log[mocked:], [])  # the flag is gone: the SDK is not loaded after the reload either
        expect(ui.page.locator('#family-sign-in')).to_be_visible()

    def test_TC_STORY_027_11_sign_out_in_another_tab_brings_the_guest_snapshot(self):
        ui = self.member()
        other = ui.context.new_page()
        other.goto(ui.base)
        other.wait_for_function('document.body.classList.contains("family-mode") && window.GENEALOGY && window.GENEALOGY.cardsLanguage', timeout=15000)
        ui.page.click('#family-sign-out')
        other.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0')
        expect(other.locator('#family-panel-text')).to_have_text('Wylogowano. Pokazano wersję dla gości.')
        self.assertNotIn(family_mock.DIFFERENT_NAME, other.evaluate('document.documentElement.outerHTML'))
        mocked = len(ui.mock.log)
        other.select_option('#language-select', 'ru')
        other.wait_for_function('window.GENEALOGY.cardsLanguage === "ru"')
        self.assertEqual(ui.mock.log[mocked:], [])  # the other tab asks nobody with the old token
        self.assertEqual(other.evaluate('Object.keys(localStorage).filter(key => key !== "genealogy-language")'), [])

    def test_TC_STORY_027_12_revoked_access_returns_to_the_snapshot_with_a_message(self):
        ui = self.member()
        ui.allowed = ['403']
        ui.mock.access['u-member'] = None
        ui.page.select_option('#language-select', 'ru')
        expect(ui.page.locator('#family-panel-text')).to_have_text('Sesja wygasła lub dostęp został cofnięty. Wylogowano.')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0')
        self.assertNotIn(family_mock.DIFFERENT_NAME, ui.page.evaluate('document.documentElement.outerHTML'))
        self.assertEqual(len([p for p in ui.mock.api_paths() if 'lang=ru' in p]), 1)
        self.assertEqual(ui.storage_state()['local'], [])
        self.assertEqual(ui.page.evaluate('window.__fakeAuth.signOuts'), 1)

    def test_TC_STORY_027_12_expired_token_is_refreshed_once_then_the_session_ends(self):
        ui = self.member()
        ui.allowed = ['401']
        ui.mock.expired.add('u-member')
        ui.page.select_option('#language-select', 'ru')
        expect(ui.page.locator('#family-panel-text')).to_have_text('Sesja wygasła lub dostęp został cofnięty. Wylogowano.')
        ru = [item for item in ui.mock.requests('api') if 'lang=ru' in item['url']]
        self.assertEqual([item['headers']['authorization'] for item in ru], ['Bearer token-u-member', 'Bearer token-u-member-fresh'])
        self.assertEqual(ui.page.evaluate('window.__fakeAuth.refreshes'), 1)
        ui.page.wait_for_timeout(300)
        self.assertEqual(len([item for item in ui.mock.requests('api') if 'lang=ru' in item['url']]), 2)  # no more requests with that token
        self.assertEqual(ui.storage_state()['local'], [])

    def test_TC_STORY_027_12_a_token_that_only_needs_a_refresh_keeps_the_session(self):
        ui = self.family().seed()
        ui.allowed = ['401']
        ui.mock.expired_once.add('u-member')
        ui.open()
        ui.wait_family()
        self.assertEqual(ui.page.evaluate('window.__fakeAuth.refreshes'), 1)
        expect(ui.card(FATHER).locator('.node-name').first).to_have_text(family_mock.DIFFERENT_NAME)

    def test_TC_STORY_027_13_another_account_does_not_see_the_data_of_the_first(self):
        ui = self.member()
        ui.open_details(ROOT_ID)
        ui.page.click('#close-person')
        ui.page.click('#family-sign-out')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0')
        mocked = len(ui.mock.log)
        ui.sign_in('member2')
        ui.wait_family()
        later = ui.mock.log[mocked:]
        api = [item for item in later if item['kind'] == 'api']
        self.assertTrue(api)
        for item in api:
            self.assertEqual(item['headers']['authorization'], 'Bearer token-u-member2')
            self.assertNotIn('if-none-match', item['headers'])
        self.assertFalse([item for item in later if '/details' in item['url']])  # the details of the first account are not carried over
        ui.page.click('#family-sign-out')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0')
        ui.allowed = ['403']
        ui.sign_in('nomember')
        expect(ui.page.locator('#family-panel')).to_be_visible()
        self.assertNotIn(family_mock.DIFFERENT_NAME, ui.page.evaluate('document.documentElement.outerHTML'))

    def test_TC_STORY_027_14_only_memory_flag_and_session_remain_in_the_browser(self):
        ui = self.family().seed()
        ui.context.add_init_script('''(() => { window.__fetches = []; const original = window.fetch;
            window.fetch = function (url, init) { window.__fetches.push({url: String(url), cache: init && init.cache}); return original.apply(this, arguments); }; })();''')
        ui.open()
        ui.wait_family()
        ui.page.wait_for_function('document.querySelectorAll(".person-node .node-skeleton").length === 0', timeout=15000)
        ui.open_details(ROOT_ID)
        state = ui.storage_state()
        self.assertEqual(state['local'], ['fake-auth-session', 'familyTree.signedIn'])
        self.assertEqual((state['session'], state['indexed'], state['caches']), ([], 0, []))
        calls = ui.page.evaluate('window.__fetches.filter(call => call.url.startsWith("https://api.family.test"))')
        self.assertTrue(calls)
        self.assertEqual({call['cache'] for call in calls}, {'no-store'})  # the HTTP cache keeps nothing of the API
        documents = len(ui.mock.requests('firestore'))
        objects = ui.mock.requests('storage')
        self.assertLessEqual(len(ui.mock.documents), 87)
        self.assertEqual((documents, len(objects)), (1, len(ui.mock.documents)))  # one list, one thumbnail per portrait, no originals

    def test_TC_STORY_027_15_returning_member_sees_a_wait_then_the_family_mode(self):
        ui = self.family(viewport=PHONE, mobile=True).seed()
        ui.context.add_init_script('window.__fakeAuth = Object.assign(window.__fakeAuth || {}, {restoreDelay: 300});')
        hold = ui.mock.hold('api', '/tree')
        ui.page.goto(ui.base)
        for _ in range(100):
            if hold['routes']:
                break
            ui.page.wait_for_timeout(50)
        self.assertTrue(hold['routes'])
        expect(ui.page.locator('#family-wait')).to_be_visible()
        self.assertEqual(ui.page.locator('.person-node').count(), 0)
        self.assertFalse([url for url in ui.requests if '/data/view/tree.json' in url or '/data/view/people.' in url])  # not the guest snapshot
        self.assertEqual(ui.page.evaluate('window.__fakeAuth.signIns || 0'), 0)
        ui.mock.release(hold)
        ui.wait_family()
        expect(ui.page.locator('#family-wait')).to_be_hidden()
        expect(ui.page.locator('#family-badge-mobile')).to_be_visible()
        expect(ui.card(FATHER).locator('.node-name').first).to_have_text(family_mock.DIFFERENT_NAME)
        self.assertEqual(ui.page.evaluate('window.__fakeAuth.signIns || 0'), 0)

    def test_TC_STORY_027_16_without_a_session_the_flag_goes_and_the_site_opens_as_for_a_guest(self):
        ui = self.family().seed(account=None)
        ui.open()
        expect(ui.page.locator('#family-panel')).to_be_hidden()
        self.assertEqual(ui.storage_state()['local'], [])
        self.assertNotEqual(ui.card(FATHER).locator('.node-name').first.text_content(), family_mock.DIFFERENT_NAME)
        self.assertEqual(ui.mock.requests('api'), [])

    def test_TC_STORY_027_16_a_session_without_the_right_is_signed_out_with_a_message(self):
        ui = self.family().seed(account='nomember')
        ui.allowed = ['403']
        ui.open()
        expect(ui.page.locator('#family-panel-text')).to_have_text('To konto Google nie ma dostępu do drzewa rodzinnego. Wylogowano.')
        self.assertEqual(ui.storage_state()['local'], [])
        self.assertEqual(ui.page.evaluate('window.__fakeAuth.signOuts'), 1)
        self.assertEqual(ui.mock.requests('firestore') + ui.mock.requests('storage'), [])
        self.assertNotEqual(ui.card(FATHER).locator('.node-name').first.text_content(), family_mock.DIFFERENT_NAME)

    def test_TC_STORY_027_20_requests_stay_within_the_limits_and_429_is_a_failure_not_a_snapshot(self):
        ui = self.member()
        for lang in ('ru', 'en', 'uk', 'pl'):
            ui.page.select_option('#language-select', lang)
            ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')
        ui.page.fill('#person-search', 'a')
        ui.page.fill('#person-search', '')
        ui.fit()
        for pid in (ROOT_ID, MOTHER, FATHER, SIBLING, GRANDMOTHER_DEAD, GRANDFATHER_NO_DATES, GRANDFATHER_ABOUT, AUNT, COUSIN, UNKNOWN_NAME):
            ui.page.evaluate(f'document.querySelector(".person-node[data-person={pid}]").click()')
            ui.page.evaluate(f'document.querySelector(".person-node[data-person={pid}]").click()')
            ui.page.wait_for_function(f'document.getElementById("person-dialog").open && !document.querySelector("#person-details .details-wait")')
            ui.page.click('#close-person')
        paths = ui.mock.api_paths()
        self.assertEqual(len([p for p in paths if p.endswith('/tree')]), 1)
        self.assertEqual(len([p for p in paths if '/people?' in p]), 4)
        self.assertEqual(len([p for p in paths if '/details' in p]), 10)
        self.assertLess(len(paths), 120)
        ui.allowed = ['429']
        ui.mock.api_fault = lambda path: (429, {'error': 'rate_limited'}) if 'person_0011' in path else None
        ui.page.evaluate('document.querySelector(".person-node[data-person=person_0011]").click()')
        ui.page.evaluate('document.querySelector(".person-node[data-person=person_0011]").click()')
        expect(ui.page.locator('#family-panel')).to_be_visible()
        self.assertEqual(ui.page.locator('.person-node').count(), 0)


class FamilyInterface(FamilyCase):
    def test_TC_STORY_027_18_texts_in_every_language_and_the_header_does_not_grow(self):
        for lang in ('ru', 'en', 'uk', 'pl'):
            with self.subTest(lang=lang):
                ui = self.family().open()
                ui.page.select_option('#language-select', lang)
                ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')
                expect(ui.page.locator('#family-sign-in')).to_have_text(locale_text(lang, 'Zaloguj się'))
                self.tearDown()
        ui = self.member()
        expect(ui.page.locator('#family-sign-out')).to_have_text('Wyloguj się')
        self.assertIn('member@example.test', ui.page.locator('#family-sign-out').get_attribute('aria-label'))
        expect(ui.page.locator('#family-badge')).to_have_text('Dane z bazy')

    def test_TC_STORY_027_18_keyboard_sign_in_and_focus_visible(self):
        ui = self.family().open()
        ui.page.focus('#family-sign-in')
        self.assertTrue(ui.page.evaluate('document.activeElement.id === "family-sign-in"'))
        self.auth_next = ui.auth(next='member')
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.signInReady()', timeout=15000)  # BUG-009: the focus preloads, Enter comes after it
        ui.page.keyboard.press('Enter')
        ui.wait_family()
        expect(ui.page.locator('#family-sign-out')).to_be_visible()

    def test_TC_STORY_027_18_phone_widths_header_and_no_horizontal_scroll(self):
        for width, height in ((320, 640), (390, 844), (430, 932), (844, 390)):
            with self.subTest(width=width):
                plain = Page(viewport={'width': width, 'height': height}, mobile=True, base=URL)
                plain.page.goto(URL)
                plain.page.wait_for_selector('.person-node')
                reference = plain.page.evaluate('document.querySelector(".page-header").getBoundingClientRect().height')
                plain.close()
                ui = self.family(viewport={'width': width, 'height': height}, mobile=True).seed()
                ui.open()
                ui.wait_family()
                header = ui.page.evaluate('document.querySelector(".page-header").getBoundingClientRect().height')
                self.assertLessEqual(header, reference)
                self.assertLessEqual(ui.page.evaluate('document.documentElement.scrollWidth'), width)
                expect(ui.page.locator('#family-badge-mobile')).to_be_visible()
                ui.page.click('#open-mobile-menu')
                expect(ui.page.locator('#family-sign-out')).to_be_visible()
                box = ui.page.locator('#family-sign-out').bounding_box()
                self.assertLessEqual(box['x'] + box['width'], width)
                self.tearDown()


class FamilyRealSdk(FamilyCase):
    def test_the_vendor_copy_starts_and_finds_no_session(self):
        ui = self.family().seed(account=None)
        ui.mock.stub_sdk = False
        ui.open()
        self.assertTrue(ui.page.evaluate('typeof window.GenealogyFirebase.connect === "function"'))
        self.assertEqual(ui.storage_state()['local'], [])  # no stored session: the flag is removed
        self.assertTrue([url for url in ui.requests if url.endswith('/web/vendor/firebase-auth.js')])
        self.assertEqual([item for item in ui.mock.log if item['kind'] in ('api', 'firestore', 'storage')], [])


class FamilyReviewFixes(FamilyCase):
    """STORY-027, review of stage B: late answers, sign-out races, token failures, language during the sign-in."""

    def hold_then_sign_out(self, how):
        ui = self.family().seed()
        ui.allowed = ['401']
        ui.context.add_init_script(BLOB_TRACKER)
        hold = ui.mock.hold('storage')
        ui.open()
        ui.wait_family()
        for _ in range(100):
            if hold['routes']:
                break
            ui.page.wait_for_timeout(50)
        self.assertTrue(hold['routes'])
        ui.page.click('#family-sign-out')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0 && window.GENEALOGY.cardsLanguage')
        guest_state = ui.page.evaluate('document.body.innerText')
        ui.mock.release(hold, fail=401 if how == '401' else None, abort=how == 'abort')
        ui.page.wait_for_timeout(500)
        return ui, guest_state

    def test_late_answers_of_the_old_source_after_a_sign_out_change_nothing(self):
        for how in ('401', 'abort', 'ok'):
            with self.subTest(how=how):
                ui, before = self.hold_then_sign_out(how)
                expect(ui.page.locator('#family-panel')).to_be_hidden()
                self.assertEqual(ui.page.evaluate('window.__fakeAuth.signOuts'), 1)
                self.assertEqual(ui.storage_state()['local'], [])
                self.assertNotIn(family_mock.DIFFERENT_NAME, ui.page.evaluate('document.documentElement.outerHTML'))
                shown = ui.page.evaluate('[...document.querySelectorAll("img[src]")].map(img => img.getAttribute("src"))')
                live = ui.page.evaluate('[...window.__blobs.live]')
                self.assertTrue(set(live) <= set(shown), 'a blob URL of the old source stays alive')
                self.tearDown()

    def test_a_second_sign_out_while_the_first_runs_is_ignored(self):
        ui = self.member()
        ui.page.evaluate('document.getElementById("family-sign-out").click(); document.getElementById("family-sign-out").click()')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0')
        ui.page.wait_for_timeout(200)
        self.assertEqual(ui.page.evaluate('window.__fakeAuth.signOuts'), 1)
        self.assertEqual(ui.page.locator('.person-node').count(), 12)

    def test_sign_out_while_the_cards_of_another_language_load(self):
        ui = self.member()
        hold = ui.mock.hold('api', 'lang=ru')
        ui.page.select_option('#language-select', 'ru')
        for _ in range(100):
            if hold['routes']:
                break
            ui.page.wait_for_timeout(50)
        ui.page.click('#family-sign-out')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0')
        ui.mock.release(hold)
        ui.page.wait_for_timeout(400)
        expect(ui.page.locator('#family-panel')).to_be_hidden()
        self.assertNotIn(family_mock.DIFFERENT_NAME, ui.page.evaluate('document.documentElement.outerHTML'))

    def test_a_token_that_cannot_be_had_is_a_failure_of_the_request(self):
        ui = self.family().open()
        ui.allowed = ['net::']
        ui.auth(tokenError='auth/network-request-failed')
        ui.sign_in()
        expect(ui.page.locator('#family-panel-retry')).to_be_visible()
        self.assertEqual(ui.page.locator('.person-node').count(), 0)
        ui.auth(tokenError=None)
        ui.page.click('#family-panel-retry')
        ui.wait_family()
        self.tearDown()
        ui = self.family().open()
        ui.auth(tokenError='auth/user-token-expired')
        ui.sign_in()
        expect(ui.page.locator('#family-panel-text')).to_have_text('Sesja wygasła lub dostęp został cofnięty. Wylogowano.')
        self.assertEqual(ui.storage_state()['local'], [])
        self.assertNotEqual(ui.card(FATHER).locator('.node-name').first.text_content(), family_mock.DIFFERENT_NAME)

    def test_a_language_chosen_while_the_sign_in_loads_is_not_lost(self):
        ui = self.family().open()
        hold = ui.mock.hold('api', 'people?lang=pl')
        ui.sign_in()
        for _ in range(100):
            if hold['routes']:
                break
            ui.page.wait_for_timeout(50)
        self.assertTrue(hold['routes'])
        ui.page.select_option('#language-select', 'ru')
        ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "ru"')
        ui.mock.release(hold)
        ui.page.wait_for_function('document.body.classList.contains("family-mode") && window.GENEALOGY.cardsLanguage === "ru"', timeout=15000)
        self.assertEqual(ui.page.evaluate('document.documentElement.lang'), 'ru')
        expect(ui.card(FATHER).locator('.node-name').first).to_have_text(family_mock.DIFFERENT_NAME)

    def test_the_flag_is_set_as_soon_as_the_sign_in_succeeded(self):
        ui = self.family().open()
        hold = ui.mock.hold('api', '/tree')
        ui.sign_in()
        for _ in range(100):
            if hold['routes']:
                break
            ui.page.wait_for_timeout(50)
        self.assertEqual(ui.storage_state()['local'], ['fake-auth-session', 'familyTree.signedIn'])  # the SDK session never lives without the flag
        ui.mock.release(hold)
        ui.wait_family()

    def test_another_account_in_another_tab_ends_the_session_here(self):
        ui = self.member()
        other = ui.context.new_page()
        other.goto(ui.base + 'locales/pl.json')
        other.evaluate('account => localStorage.setItem("fake-auth-session", JSON.stringify(account))', family_mock.ACCOUNTS['member2'])
        expect(ui.page.locator('#family-panel-text')).to_have_text('Konto zostało zmienione. Pokazano wersję dla gości.')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0')
        ui.page.wait_for_timeout(200)
        self.assertGreaterEqual(ui.page.evaluate('window.__fakeAuth.signOuts'), 1)
        self.assertEqual(ui.page.evaluate('localStorage.getItem("fake-auth-session")'), None)  # no session of the new account is left here
        self.assertNotIn(family_mock.DIFFERENT_NAME, ui.page.evaluate('document.documentElement.outerHTML'))

    def test_the_names_of_the_page_go_with_the_tree_while_only_a_message_is_shown(self):
        ui = self.member()
        self.assertNotEqual(ui.page.inner_text('#author-name'), '')
        ui.allowed = ['503']
        ui.mock.api_fault = lambda path: (503, {}) if 'lang=ru' in path else None
        ui.page.select_option('#language-select', 'ru')
        expect(ui.page.locator('#family-panel')).to_be_visible()
        for selector in ('#author-name', '#summary', '#mobile-root-name', '#updated-on', '#announcer'):
            self.assertEqual(ui.page.locator(selector).text_content(), '', selector)

    def test_the_guest_meta_failing_for_a_returning_member_offers_a_retry(self):
        ui = self.family().seed()
        ui.allowed = ['503']
        ui.page.route('**/data/view/meta.json', lambda route: route.fulfill(status=503, body='{}'))
        ui.page.goto(ui.base)
        expect(ui.page.locator('#family-panel-retry')).to_be_visible()
        self.assertEqual(ui.page.locator('.person-node').count(), 0)
        ui.page.unroute('**/data/view/meta.json')
        ui.page.click('#family-panel-retry')
        ui.page.wait_for_function('document.body.classList.contains("family-mode") && window.GENEALOGY.cardsLanguage', timeout=15000)


class FamilyPhoneMenu(FamilyCase):
    """DEF-QA-1: on a phone the sign-in button is in the menu; the menu must not cover what the sign-in shows."""

    def phone(self):
        ui = self.family(viewport=PHONE, mobile=True)
        ui.open()
        ui.page.click('#open-mobile-menu')
        expect(ui.page.locator('#family-sign-in')).to_be_visible()
        return ui

    def on_top(self, ui, selector):
        return ui.page.evaluate("""selector => { const box = document.querySelector(selector).getBoundingClientRect();
            const hit = document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2);
            return !!hit && !!hit.closest(selector); }""", selector)

    def test_failure_from_the_menu_shows_the_panel_over_a_closed_menu(self):
        ui = self.phone()
        ui.allowed = ['503']
        ui.mock.api_fault = lambda path: (503, {})
        ui.sign_in()
        expect(ui.page.locator('#family-panel-retry')).to_be_visible()
        self.assertFalse(ui.dialog_open('mobile-menu'))
        self.assertTrue(self.on_top(ui, '#family-panel'))
        ui.mock.api_fault = None
        ui.page.click('#family-panel-retry')
        ui.wait_family()

    def test_refused_account_from_the_menu_shows_the_notice_over_a_closed_menu(self):
        ui = self.phone()
        ui.allowed = ['403']
        ui.sign_in('nomember')
        expect(ui.page.locator('#family-panel-ok')).to_be_visible()
        self.assertFalse(ui.dialog_open('mobile-menu'))
        self.assertTrue(self.on_top(ui, '#family-panel'))
        ui.page.click('#family-panel-ok')
        expect(ui.page.locator('#family-panel')).to_be_hidden()

    def test_success_from_the_menu_leaves_the_menu_closed_and_sign_out_closes_it_too(self):
        ui = self.phone()
        ui.sign_in()
        ui.wait_family()
        self.assertFalse(ui.dialog_open('mobile-menu'))
        ui.page.click('#open-mobile-menu')
        ui.page.click('#family-sign-out')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0')
        self.assertFalse(ui.dialog_open('mobile-menu'))


class StagedLoading(E2ETestCase):
    """STORY-021: the guest loads the tree and cards, Details only on request."""

    def requests(self):
        urls = []
        self.page.on('request', lambda request: urls.append(request.url))
        return urls

    def test_TC_STORY_021_11_start_loads_only_tree_cards_and_thumbnails(self):
        seen = []
        def record(response):
            if '/data/view/' in response.url:
                seen.append((response.url[len(URL):], response.text()))
        self.page.on('response', record)
        self.page.reload()
        self.page.wait_for_function('window.GENEALOGY?.cardsLanguage')
        self.page.wait_for_function('document.querySelectorAll(".person-node .node-skeleton").length === 0')
        names = sorted(name for name, _ in seen)
        self.assertEqual(names, ['data/view/meta.json', 'data/view/people.pl.json', 'data/view/tree.json'])
        for name, text in seen:
            for word in ('"notes"', '"issues"', '"patronymic"', '"deathPlace"', '"sources"', 'data:image'):
                self.assertNotIn(word, text, name)

    def test_TC_STORY_021_12_details_wait_cache_error_and_retry(self):
        state = {'mother': 0, 'root': []}
        def handle(route, request):
            if request.url.endswith(f'/details/pl/{ROOT_ID}.json'):
                state['root'].append(route)
            elif request.url.endswith(f'/details/pl/{MOTHER}.json'):
                state['mother'] += 1
                if state['mother'] == 1:
                    return route.fulfill(status=500, body='{}')
                route.continue_()
            else:
                route.continue_()
        self.page.route('**/data/view/details/**', handle)
        self.ui.fit()
        self.ui.tap_card(ROOT_ID)
        self.ui.tap_card(ROOT_ID)
        expect(self.page.locator('#person-details .details-wait')).to_be_visible()
        expect(self.page.locator('#person-details .hero-life')).to_be_visible()
        state['root'][0].continue_()
        expect(self.page.locator('#person-details .notes')).to_be_visible()
        self.page.click('#close-person')
        self.ui.tap_card(ROOT_ID)
        expect(self.page.locator('#person-details .notes')).to_be_visible()
        self.assertEqual(len(state['root']), 1, 'the second opening does not ask again')
        self.page.click('#close-person')
        self.ui.tap_card(MOTHER)
        self.ui.tap_card(MOTHER)
        expect(self.page.locator('#person-details .details-error')).to_be_visible()
        self.ui.errors[:] = [e for e in self.ui.errors if '500' not in e]
        self.page.click('#retry-details')
        expect(self.page.locator('#person-details .life-section')).to_be_visible()
        self.assertEqual(self.page.locator('.person-node').count(), 12)

    def test_TC_STORY_021_13_fast_language_switch_keeps_the_last_language(self):
        slow = []
        self.page.route('**/data/view/people.ru.json', lambda route: slow.append(route))
        requests = self.requests()
        self.ui.open_details(ROOT_ID)
        self.page.evaluate('''for (const language of ['ru', 'en', 'uk']) {
            const s = document.getElementById('language-select'); s.value = language; s.dispatchEvent(new Event('change')); }''')
        self.page.wait_for_function('document.documentElement.lang === "uk"')
        slow[0].continue_()
        self.page.wait_for_timeout(300)
        self.assertEqual(self.page.evaluate('document.documentElement.lang'), 'uk')
        self.assertEqual(self.page.input_value('#language-select'), 'uk')
        uk = json.loads(urllib.request.urlopen(f'{URL}data/view/people.uk.json').read())['people'][ROOT_ID]['firstName']
        expect(self.page.locator('#person-name')).to_contain_text(uk)
        for kind in ('people.ru', 'people.en', 'people.uk'):
            self.assertEqual(sum(1 for url in requests if f'/{kind}.json' in url), 1, kind)
        self.assertEqual(sum(1 for url in requests if f'/details/uk/{ROOT_ID}.json' in url), 1)

    def test_TC_STORY_021_14_search_and_pdf_do_not_load_details(self):
        requests = self.requests()
        self.page.fill('#person-search', 'Testowa')
        self.assertGreater(self.page.locator('#search-results button').count(), 0)
        with self.page.expect_download(timeout=60000):
            self.page.click('#download-pdf')
        self.assertEqual([url for url in requests if '/details/' in url], [])


# STORY-030: the account in the tree (GET /me) and the mini card of a person. The screens of the stories (STORY-031/032/
# 037/038) do not exist yet: the mini card is checked as the component the page offers them (GenealogyMiniCard.forPerson),
# placed in the Details panel as those screens will place it.
LINKED, NO_PORTRAIT, LONG_NAME = 'person_0003', 'person_0006', 'Bartłomiej-Konstanty Przybyszewski-Wierzbicki-Szczepańczyk'
ACCOUNT_MARKERS = ('familyTree/me@1', 'linkSource', 'isAdmin', 'canEditTree')


class FamilyAccount(FamilyCase):
    def me_requests(self, ui):
        return ui.mock.requests('api', PREFIX + '/me')

    def wait_me(self, ui, count=1):
        ui.page.wait_for_timeout(100)
        for _ in range(50):
            if len(self.me_requests(ui)) >= count:
                break
            ui.page.wait_for_timeout(100)
        ui.page.wait_for_timeout(200)  # the answer reaches the page

    def place(self, ui, ids, lang='pl'):
        """Mini cards of `ids` in the open Details panel, as the screens of STORY-032/037/038 will place them."""
        ui.page.evaluate("""ids => { document.getElementById('test-authors')?.remove();
            const box = document.createElement('section'); box.id = 'test-authors'; box.className = 'details-section';
            for (const id of ids) { const row = document.createElement('div'); row.append(GenealogyMiniCard.forPerson(id)); box.append(row); }
            document.getElementById('person-details').append(box); }""", ids)
        return ui.page.locator('#test-authors')

    def account(self, ui):
        """The in-memory account state of the page (web/app.js account()), seen through the test-only hooks."""
        return ui.page.evaluate('window.GENEALOGY_TEST_HOOKS.account()')

    def wait_account(self, ui, person):
        ui.page.wait_for_function('expected => window.GENEALOGY_TEST_HOOKS.account?.()?.personId === expected', arg=person)

    def account_text(self, ui):
        """Everything of the page and the browser storage where the answer of /me could be left."""
        return ui.page.evaluate("""() => document.documentElement.outerHTML + JSON.stringify(window.GENEALOGY) + JSON.stringify({...localStorage}) + JSON.stringify({...sessionStorage})""")

    def test_TC_STORY_030_04_the_account_is_asked_once_and_kept_only_in_the_memory_of_the_tab(self):
        ui = self.family().open()
        ui.sign_in()
        ui.wait_family()
        self.wait_me(ui)
        asked = self.me_requests(ui)
        self.assertEqual(len(asked), 1)
        self.assertEqual(asked[0]['headers']['authorization'], 'Bearer token-u-member')
        self.assertEqual(ui.mock.api_paths()[0], PREFIX + '/tree')  # the tree comes first, /me never delays it
        self.wait_account(ui, LINKED)
        self.assertEqual(self.account(ui), {'personId': LINKED, 'linkSource': 'admin', 'isAdmin': False, 'canEditTree': False, 'stories': False, 'known': True})
        self.assertEqual(ui.storage_state(), {'local': ['fake-auth-session', 'familyTree.signedIn'], 'session': [], 'indexed': 0, 'caches': []})
        text = self.account_text(ui)
        for marker in ACCOUNT_MARKERS:
            self.assertNotIn(marker, text)
        self.assertEqual(ui.page.evaluate("Object.keys(window).filter(key => /account|^me$/i.test(key))"), [])
        ui.open_details(ROOT_ID)  # the rest of the family mode does not ask again
        ui.page.click('#close-person')
        self.assertEqual(len(self.me_requests(ui)), 1)

    def test_TC_STORY_030_04_without_me_or_with_a_failing_me_the_family_mode_still_works(self):
        for fault in ('missing', 503, 'corrupt'):
            with self.subTest(fault=fault):
                ui = self.family().open()
                ui.allowed = ['404', '503']
                if fault == 'missing':
                    ui.mock.me_missing = True
                else:
                    answer = (503, {'error': 'unavailable'}) if fault == 503 else (200, {'schema': 'familyTree/me@0'})
                    ui.mock.api_fault = lambda path, answer=answer: answer if path.startswith(PREFIX + '/me') else None
                ui.sign_in()
                ui.wait_family()
                self.wait_me(ui)
                ui.page.wait_for_timeout(500)
                self.assertEqual(len(self.me_requests(ui)), 1)  # the early request and the one after the sign-in are one
                expect(ui.card(FATHER).locator('.node-name').first).to_have_text(family_mock.DIFFERENT_NAME)
                expect(ui.page.locator('#family-panel')).to_be_hidden()
                expect(ui.page.locator('#family-badge')).to_be_visible()
                if fault == 'missing':
                    self.assertEqual(self.account(ui)['known'], False)  # an older API: an unknown account, no writing actions
                else:
                    self.assertIsNone(self.account(ui))
                    ui.mock.api_fault = None  # the API answers again: a screen that needs the account asks once more
                    asked = len(self.me_requests(ui))
                    ready = 'window.GENEALOGY_TEST_HOOKS.accountReady().then(value => value?.personId ?? null)'
                    self.assertIsNone(ui.page.evaluate(ready))  # right after the failure: no request, the pause is kept
                    self.assertIsNone(ui.page.evaluate(ready))
                    self.assertEqual(len(self.me_requests(ui)), asked)
                    ui.page.wait_for_timeout(ui.page.evaluate('window.GENEALOGY_TEST_HOOKS.mePause') + 200)
                    self.assertEqual(ui.page.evaluate('window.GENEALOGY_TEST_HOOKS.accountReady().then(value => value?.personId)'), LINKED)
                    self.assertEqual(self.account(ui)['personId'], LINKED)
                    self.assertEqual(len(self.me_requests(ui)), asked + 1)
                    self.assertEqual(ui.page.evaluate('window.GENEALOGY_TEST_HOOKS.accountReady().then(value => value?.personId)'), LINKED)
                    self.assertEqual(len(self.me_requests(ui)), asked + 1)  # a known account is not asked again
                self.tearDown()

    def test_TC_STORY_030_04_a_revoked_right_seen_by_me_ends_the_family_mode(self):
        ui = self.family().open()
        ui.allowed = ['403']
        ui.mock.api_fault = lambda path: (403, {'error': 'forbidden'}) if path.startswith(PREFIX + '/me') else None
        ui.sign_in()
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0', timeout=15000)
        expect(ui.page.locator('#family-sign-in')).to_be_visible()

    def test_TC_STORY_030_05_mini_card_portrait_initials_band_name_years_and_navigation(self):
        ui = self.family().open()
        ui.mock.photo_fault[NO_PORTRAIT] = 'no-document'
        ui.sign_in()
        ui.wait_family()
        ui.page.wait_for_function('document.querySelectorAll(".person-node .node-skeleton").length === 0', timeout=15000)
        ui.open_details(ROOT_ID)
        box = self.place(ui, [LINKED, NO_PORTRAIT, 'person_9999'])
        cards = box.locator('.mini-card')
        expect(cards).to_have_count(2)
        linked, plain = cards.nth(0), cards.nth(1)
        ui.page.wait_for_function(f'document.querySelector(\'#test-authors .mini-card[data-person-id="{LINKED}"] img\')?.src.startsWith("blob:")')
        storage = [item for item in ui.mock.requests('storage') if 'thumb' in unquote(item['url'])]
        self.assertTrue(storage)
        self.assertTrue(all(item['headers']['authorization'].startswith('Firebase token-u-member') for item in storage))
        expect(plain.locator('img')).to_have_count(0)
        people = json.loads(ui.mock.views['people.pl.json'])['people']
        for card, pid in ((linked, LINKED), (plain, NO_PORTRAIT)):
            person = people[pid]
            expect(card.locator('.mini-card-name')).to_have_text(' '.join(filter(None, [person.get('firstName'), person.get('lastName')])))
            expect(card.locator('.mini-card-years')).to_have_text(ui.card(pid).locator('.node-dates').text_content())
            self.assertIn('linear-gradient', card.evaluate('el => el.style.getPropertyValue("--mini-band")'))
        initials = ''.join(part[0] for part in filter(None, [people[NO_PORTRAIT].get('firstName'), people[NO_PORTRAIT].get('lastName')]))
        expect(plain.locator('.mini-card-avatar b')).to_have_text(initials or '?')
        expect(box.locator('.mini-member')).to_have_text('Członek rodziny')
        html = box.evaluate('el => el.outerHTML')
        for secret in ('member@example.test', 'u-member', 'token-'):
            self.assertNotIn(secret, html)
        linked.click()
        expect(ui.page.locator('#person-name')).to_have_text(' '.join(filter(None, [people[LINKED].get('firstName'), people[LINKED].get('lastName')])))
        self.assertEqual(ui.selected(), [LINKED])

    def test_TC_STORY_030_05_and_07_names_and_the_family_member_caption_in_every_language(self):
        ui = self.member()
        ui.page.evaluate("document.body.append(Object.assign(document.createElement('div'), {id: 'test-outside'})); document.getElementById('test-outside').append(GenealogyMiniCard.forPerson('person_9999'))")
        ui.open_details(ROOT_ID)
        named, names = 'person_0001', {}  # its name differs in every language (person_0003 does not), so a wrong language fails
        for lang in ('ru', 'en', 'uk', 'pl'):
            with self.subTest(lang=lang):
                ui.page.select_option('#language-select', lang)
                ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')
                expect(ui.page.locator('#test-outside .mini-member')).to_have_text(locale_text(lang, 'Członek rodziny'))  # follows the language without a new card
                ui.page.wait_for_function('document.getElementById("person-dialog").open && !document.querySelector("#person-details .details-wait")')
                ui.page.wait_for_timeout(300)  # Details of the new language replace the panel; the screens draw their cards again
                box = self.place(ui, [named, 'person_9999'])
                person = json.loads(ui.mock.views[f'people.{lang}.json'])['people'][named]
                names[lang] = ' '.join(filter(None, [person.get('firstName'), person.get('lastName')]))
                expect(box.locator('.mini-card-name')).to_have_text(names[lang])
                expect(box.locator('.mini-card')).to_have_attribute('aria-label', re.compile('^' + re.escape(locale_text(lang, 'Otwórz: {value}').split('{value}')[0])))
                caption = box.locator('.mini-member')
                expect(caption).to_have_text(locale_text(lang, 'Członek rodziny'))
                muted = ui.page.evaluate("(() => { const probe = Object.assign(document.createElement('span'), {style: 'color: var(--muted)'}); document.body.append(probe); const color = getComputedStyle(probe).color; probe.remove(); return color; })()")
                self.assertEqual(caption.evaluate('el => getComputedStyle(el).color'), muted)  # --muted
                self.assertEqual(caption.evaluate('el => el.querySelectorAll("a,button,img").length + (el.closest("a,button") ? 1 : 0)'), 0)
        self.assertEqual(len(set(names.values())), 4, names)  # the check above could tell the languages apart

    def test_TC_STORY_030_10_mini_card_fits_every_width_wraps_long_names_and_is_large_enough(self):
        for size in ({'width': 320, 'height': 700}, {'width': 390, 'height': 844}, {'width': 430, 'height': 932}, {'width': 844, 'height': 390}, DESKTOP):
            with self.subTest(size=size):
                ui = self.member(viewport=size, mobile=size['width'] < 768)
                details = ui.open_details(ROOT_ID)
                box = self.place(ui, [LINKED, NO_PORTRAIT, 'person_9999'])
                ui.page.evaluate("""name => document.querySelector('#test-authors').append(GenealogyMiniCard.render(
                    {personId: 'person_0007', name, years: '1901–1987', initials: 'BP', band: null, portraitUrl: null}))""", LONG_NAME)
                details.locator('#test-authors').scroll_into_view_if_needed()
                metrics = ui.page.evaluate("""() => { const panel = document.getElementById('person-dialog'), area = panel.getBoundingClientRect();
                    return {page: document.documentElement.scrollWidth - document.documentElement.clientWidth, panel: panel.scrollWidth - panel.clientWidth,
                      cards: [...document.querySelectorAll('#test-authors .mini-card')].map(card => { const r = card.getBoundingClientRect(),
                        name = card.querySelector('.mini-card-name').getBoundingClientRect(); return {w: r.width, h: r.height, left: r.left - area.left, right: area.right - r.right, lines: Math.round(name.height / 18)}; })}; }""")
                self.assertLessEqual(metrics['page'], 0)
                self.assertLessEqual(metrics['panel'], 0)
                for card in metrics['cards']:
                    self.assertGreaterEqual(card['w'], 44)
                    self.assertGreaterEqual(card['h'], 44)
                    self.assertGreaterEqual(card['left'], 0)
                    self.assertGreaterEqual(card['right'], 0)
                if size['width'] <= 430:
                    self.assertGreater(metrics['cards'][-1]['lines'], 1, 'a long name wraps')
                self.tearDown()

    def test_TC_STORY_030_08_sign_out_and_another_account_leave_nothing_of_the_first(self):
        ui = self.family().open()
        ui.sign_in('member')
        ui.wait_family()
        self.wait_me(ui)
        ui.open_details(ROOT_ID)
        self.place(ui, [LINKED])
        ui.page.click('#close-person')
        ui.page.click('#family-sign-out')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0')
        self.assertEqual(ui.page.locator('.mini-card, .mini-member').count(), 0)
        self.assertEqual(ui.page.evaluate(f'GenealogyMiniCard.forPerson("{LINKED}").className'), 'mini-member')  # nothing is resolved any more
        self.assertIsNone(self.account(ui))
        self.assertEqual(ui.storage_state(), {'local': [], 'session': [], 'indexed': 0, 'caches': []})
        mocked = len(ui.mock.log)
        ui.sign_in('admin')
        ui.wait_family()
        self.wait_me(ui, 2)
        self.wait_account(ui, 'person_0001')
        self.assertEqual(self.account(ui), {'personId': 'person_0001', 'linkSource': 'admin', 'isAdmin': True, 'canEditTree': True, 'stories': False, 'known': True})
        later = [item for item in ui.mock.log[mocked:] if item['kind'] == 'api']
        self.assertTrue([item for item in later if item['url'].endswith('/me')])
        self.assertTrue(all(item['headers']['authorization'] == 'Bearer token-u-admin' for item in later))
        text = self.account_text(ui)
        for marker in ACCOUNT_MARKERS + ('member@example.test', 'u-member"'):
            self.assertNotIn(marker, text)
        self.assertEqual(ui.page.locator('.mini-card').count(), 0)

    def test_TC_STORY_030_08_a_late_answer_of_the_first_account_is_not_taken_by_the_next(self):
        ui = self.family().open()
        hold = ui.mock.hold('api', PREFIX + '/me', token='u-member')  # only the answer of A is late
        ui.sign_in('member')
        ui.wait_family()
        self.wait_me(ui)
        self.assertIsNone(self.account(ui))
        ui.page.click('#family-sign-out')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0')
        ui.sign_in('admin')
        ui.wait_family()
        self.wait_account(ui, 'person_0001')
        ui.mock.release(hold)  # A's answer (person_0003) arrives during B's session
        ui.page.wait_for_timeout(400)
        self.assertEqual(self.account(ui)['personId'], 'person_0001')
        self.assertTrue(self.account(ui)['isAdmin'])
        ui.page.click('#family-sign-out')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0')
        self.assertIsNone(self.account(ui))

    # Every public global of the page (window.GENEALOGY*, window.Genealogy*), walked to a depth with cycles cut, plus the
    # answers of its promises (GENEALOGY_READY, GENEALOGY_SESSION.restore()): what the console could get out of the page.
    PAGE_GLOBALS = '''async () => {
      const seen = new WeakSet(), out = [];
      const walk = (value, depth) => {
        if (value === null || value === undefined) return;
        const type = typeof value;
        if (type === 'string' || type === 'number' || type === 'boolean') { out.push(String(value)); return; }
        if ((type !== 'object' && type !== 'function') || depth > 6 || seen.has(value) || value instanceof Node || value === window) return;
        seen.add(value);
        if (value instanceof Map) { for (const [k, v] of value) { walk(k, depth + 1); walk(v, depth + 1); } return; }
        if (value instanceof Set) { for (const v of value) walk(v, depth + 1); return; }
        for (const key of Object.getOwnPropertyNames(value)) {
          if (type === 'function' && ['caller', 'callee', 'arguments', 'prototype'].includes(key)) continue;
          let item; try { item = value[key]; } catch { continue; }
          out.push(key); walk(item, depth + 1);
        }
      };
      for (const key of Object.getOwnPropertyNames(window)) if (/^genealogy/i.test(key) && key !== 'GENEALOGY_TEST_HOOKS') walk(window[key], 0);
      const answers = {ready: await window.GENEALOGY_READY, restored: await window.GENEALOGY_SESSION.restore()};
      walk(answers, 0);
      return {all: out.join('\\n'), answers: JSON.stringify(answers), restored: JSON.stringify(answers.restored)};
    }'''

    def assert_no_account_in_globals(self, ui, uid, email, person_id):
        found = ui.page.evaluate(self.PAGE_GLOBALS)
        for secret in (uid, email, f'token-{uid}'):
            self.assertFalse(secret in found['all'], f'{secret} is in a page global')
        self.assertNotIn(person_id, found['answers'])  # person IDs are in the tree model; the account answers carry none
        return found

    def test_TC_STORY_030_08_restored_session_leaves_nothing_after_sign_out_and_another_account(self):
        """A browser that signed in before (STORY-027 Q3): the page starts through GENEALOGY_READY of web/data-loader.js."""
        ui = self.family().seed('member')
        ui.open()
        ui.wait_family()
        self.wait_account(ui, LINKED)
        ready = 'window.GENEALOGY_READY.then(value => ({keys: Object.keys(value).sort(), text: JSON.stringify(value)}))'
        first = ui.page.evaluate(ready)
        self.assertEqual(first['keys'], ['family', 'static'])  # the page took its copy; the promise keeps nothing of the family
        self.assertIn('u-member', ui.page.evaluate('window.GENEALOGY_SESSION.restore().then(JSON.stringify)'))  # A is signed in now
        ui.page.click('#family-sign-out')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0 && window.GENEALOGY.cardsLanguage')
        self.assertIsNone(self.account(ui))
        ui.sign_in('admin')
        ui.wait_family()
        self.wait_account(ui, 'person_0001')
        after = ui.page.evaluate(ready)
        self.assertEqual(after['keys'], ['family', 'static'])
        for secret in ('member@example.test', 'u-member', family_mock.DIFFERENT_NAME, 'token-'):
            self.assertNotIn(secret, after['text'])
        self.assertEqual(ui.page.evaluate('window.GENEALOGY_SESSION.user?.uid'), 'u-admin')
        found = self.assert_no_account_in_globals(ui, 'u-member', 'member@example.test', LINKED)  # nothing of A while B is signed in
        self.assertIn('u-admin', found['restored'])  # restore() answers the account of now
        text = ui.page.evaluate("""() => document.documentElement.outerHTML + JSON.stringify({...localStorage}) + JSON.stringify({...sessionStorage})""")
        for secret in ('member@example.test', 'u-member"', 'token-u-member'):
            self.assertNotIn(secret, text)
        self.assertEqual(ui.storage_state()['session'], [])
        ui.page.click('#family-sign-out')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0 && window.GENEALOGY.cardsLanguage')
        self.assertIsNone(self.account(ui))
        guest = ui.page.evaluate('JSON.stringify(window.GENEALOGY) + JSON.stringify(window.GENEALOGY_SESSION.user)')
        self.assertNotIn(family_mock.DIFFERENT_NAME, guest)  # the model is the guest snapshot again
        for secret in ('admin@example.test', 'member@example.test'):
            self.assertNotIn(secret, guest)
        self.assertEqual(ui.storage_state(), {'local': [], 'session': [], 'indexed': 0, 'caches': []})
        for uid, email, person_id in (('u-member', 'member@example.test', LINKED), ('u-admin', 'admin@example.test', 'person_0001')):
            found = self.assert_no_account_in_globals(ui, uid, email, person_id)
        self.assertEqual(found['restored'], 'null')


# STORY-031: the self-link of a family member. The screens of the stories (STORY-032/033/037/038) do not exist yet: the
# notice is checked in the place of the stories in Details (the slot those screens take over), the dialog of the choice
# of the card fully. Accounts: member2 (X, not linked), member (Y, linked with MOTHER), admin (linked with ROOT_ID).
NOTICE = 'Twoje konto nie jest jeszcze powiązane z kartą w drzewie. Wskaż siebie, aby pisać historie, komentować i dawać polubienia.'
LINK_BUTTON = 'To ja — wybierz kartę'
TAKEN = 'Ta karta jest już powiązana z innym kontem — skontaktuj się z właścicielem drzewa'
GONE = 'Tej karty nie można teraz wybrać — mogła zostać usunięta z drzewa. Wybierz inną kartę albo odśwież stronę.'
RATE = 'Zbyt wiele prób. Poczekaj chwilę i spróbuj ponownie.'
MORE = 'Pokazano pierwsze wyniki — doprecyzuj wyszukiwanie.'
TWIN, TWIN_OF = 'person_0009', 'person_0007'  # TWIN gets the name of TWIN_OF: two "Ewa Testowa", 1955 and 1978
LINK_KEYS = (NOTICE, LINK_BUTTON, TAKEN, 'Wybierz swoją kartę', 'Zamknij wybór karty', 'Znajdź siebie w drzewie',
             'Wpisz imię, nazwisko lub rok urodzenia.', GONE, RATE, MORE, 'Wyniki wyszukiwania', 'Czy to Ty?', 'Tak, to ja', 'Anuluj',
             'Konto zostanie od razu powiązane z tą kartą. Zmienić lub usunąć powiązanie może tylko właściciel drzewa.')


class SelfLink(FamilyCase):
    # The helpers of STORY-030 (not its tests: a subclass would run them twice).
    me_requests, wait_me, account, wait_account = FamilyAccount.me_requests, FamilyAccount.wait_me, FamilyAccount.account, FamilyAccount.wait_account
    PAGE_GLOBALS, assert_no_account_in_globals = FamilyAccount.PAGE_GLOBALS, FamilyAccount.assert_no_account_in_globals

    def unlinked(self, account='member2', stories=True, twins=False, sign_in=False, **kwargs):
        """The family mode of `account`: signed in by the button (desktop) or restored (a browser that signed in before)."""
        ui = self.family(**kwargs)
        ui.mock.stories_enabled = stories
        if twins:
            ui.mock.same_name(TWIN_OF, TWIN)
        if sign_in:
            ui.open()
            ui.sign_in(account)
        else:
            ui.seed(account)
            ui.open()
        ui.wait_family()
        self.wait_me(ui)
        return ui

    def gets_of_me(self, ui):
        return [item for item in self.me_requests(ui) if item['method'] == 'GET']

    def posts(self, ui):
        return [item for item in ui.mock.log if item['method'] == 'POST']

    def notice(self, ui):
        return ui.page.locator('#person-details .stories-write-slot .self-link-notice')

    def open_choice(self, ui, person=ROOT_ID):
        if not ui.dialog_open():
            ui.open_details(person)
        expect(self.notice(ui)).to_be_visible()
        self.notice(ui).locator('button').click()
        expect(ui.page.locator('#self-link-dialog')).to_be_visible()
        return ui.page.locator('#self-link-dialog')

    def choose(self, ui, query, person):
        dialog = ui.page.locator('#self-link-dialog')
        dialog.locator('#self-link-query').fill(query)
        dialog.locator(f'.self-link-results .mini-card[data-person-id="{person}"]').click()
        expect(dialog.locator('[data-part="confirm"]')).to_be_visible()
        return dialog

    def focused(self, ui):
        return ui.page.evaluate('document.activeElement?.className || ""')

    def test_TC_STORY_031_01_no_invitation_after_sign_in_notice_in_the_place_of_writing(self):
        ui = self.unlinked(sign_in=True)
        self.wait_account(ui, None)
        ui.page.wait_for_timeout(300)
        # 1: nothing invites to link right after the sign-in: no dialog, banner or notice anywhere
        self.assertEqual(ui.page.locator('dialog[open]').count(), 0)
        self.assertEqual(ui.page.locator('.self-link-notice, #self-link-dialog').count(), 0)
        expect(ui.page.locator('#family-panel')).to_be_hidden()
        # 2: everything reads; in the place of the stories (STORY-032 slot) the notice and the button (TC-STORY-030-04 step 2)
        details = ui.open_details(ROOT_ID)
        expect(details.locator('.family-section')).to_be_visible()
        notice = self.notice(ui)
        expect(notice).to_be_visible()
        expect(notice).to_have_attribute('role', 'note')
        expect(notice.locator('p')).to_have_text(NOTICE)
        expect(notice.locator('button')).to_have_text(LINK_BUTTON)
        self.assertEqual(ui.page.locator('#person-details .self-link-notice').count(), 1)
        self.assertEqual(self.posts(ui), [])
        ui.page.click('#close-person')
        ui.open_details(FATHER)  # another person: the same notice, still one
        expect(self.notice(ui)).to_be_visible()
        self.assertEqual(ui.page.locator('.self-link-notice').count(), 1)

    def test_TC_STORY_031_01_no_notice_for_a_linked_account_or_without_the_stories(self):
        for account, stories in (('member', True), ('admin', True), ('member2', False)):
            with self.subTest(account=account, stories=stories):
                ui = self.unlinked(account, stories=stories)
                self.wait_account(ui, {'member': LINKED, 'admin': ROOT_ID, 'member2': None}[account])
                ui.open_details(ROOT_ID)
                ui.page.wait_for_timeout(200)
                self.assertEqual(ui.page.locator('.self-link-notice').count(), 0)
                if stories:  # STORY-032: a linked account has the button «+ Dodaj historię» in this place
                    expect(ui.page.locator('#person-details .stories-write-slot .story-add')).to_be_visible()
                else:  # the stories off: no section at all
                    self.assertEqual(ui.page.locator('#person-details .stories-write-slot').count(), 0)
                # TC-STORY-031-03 step 3: there is no action to change or remove one's own link anywhere
                text = ui.page.evaluate('document.body.innerText')
                for word in (LINK_BUTTON, 'powiązanie', 'Odłącz', 'Zmień kartę'):
                    self.assertNotIn(word, text)
                ui.page.click('#close-person')
                self.tearDown()

    def test_TC_STORY_031_02_search_shows_name_years_and_line_cancel_and_escape_save_nothing(self):
        ui = self.unlinked(twins=True)
        dialog = self.open_choice(ui)
        self.assertEqual(ui.page.evaluate('document.activeElement.id'), 'self-link-query')
        expect(dialog.locator('#self-link-title')).to_have_text('Wybierz swoją kartę')
        dialog.locator('#self-link-query').fill('Ewa Testowa')
        options = dialog.locator('.self-link-results .mini-card')
        expect(options).to_have_count(2)
        cards = options.evaluate_all("""els => els.map(e => ({id: e.dataset.personId, name: e.querySelector('.mini-card-name').textContent,
            years: e.querySelector('.mini-card-years')?.textContent || '', band: getComputedStyle(e).getPropertyValue('--mini-band'),
            label: e.getAttribute('aria-label')}))""")
        self.assertEqual(sorted(card['id'] for card in cards), [TWIN_OF, TWIN])
        self.assertEqual({card['name'] for card in cards}, {'Ewa Testowa'})
        self.assertEqual(len({card['years'] for card in cards}), 2)  # the same name, told apart by the years
        self.assertTrue(all(card['band'] for card in cards))           # and by the band of the line
        self.assertTrue(all(card['label'].startswith('Wybierz: Ewa Testowa') for card in cards))
        dialog.locator('#self-link-query').fill('1978')
        expect(dialog.locator(f'.self-link-results .mini-card[data-person-id="{TWIN}"]')).to_be_visible()
        dialog.locator('#self-link-query').fill('Nikogo-takiego')
        expect(dialog.locator('.self-link-results .no-results')).to_have_text('Nie znaleziono osoby.')
        # 2: choose, see the mini card, cancel
        self.choose(ui, 'Ewa Testowa', TWIN)
        expect(dialog.locator('.self-link-card .mini-card-name')).to_have_text('Ewa Testowa')
        expect(dialog.locator('.self-link-card .mini-card-years')).to_have_text(ui.card(TWIN).locator('.node-dates').text_content())
        self.assertEqual(dialog.locator('.self-link-card button').count(), 0)  # the card shown for the confirmation is not a button
        dialog.locator('[data-part="cancel"]').click()
        expect(ui.page.locator('#self-link-dialog')).to_have_count(0)
        self.assertEqual(self.focused(ui), 'self-link-open')
        self.assertTrue(ui.dialog_open())  # Details stays open under it
        # 3: again, close with Escape (in the confirmation step and in the search step)
        self.open_choice(ui)
        self.choose(ui, 'Ewa', TWIN_OF)
        ui.page.keyboard.press('Escape')
        expect(ui.page.locator('#self-link-dialog')).to_have_count(0)
        self.assertEqual(self.focused(ui), 'self-link-open')
        self.assertTrue(ui.dialog_open())
        self.open_choice(ui)
        ui.page.keyboard.type('Ewa')
        ui.page.keyboard.press('Escape')
        expect(ui.page.locator('#self-link-dialog')).to_have_count(0)
        self.assertEqual(self.focused(ui), 'self-link-open')
        self.assertEqual(self.posts(ui), [])
        self.assertIsNone(self.account(ui)['personId'])
        # 4: again and confirm: one write, the notice gives way at once, no reload
        ui.page.evaluate('window.__marker = 1')
        self.open_choice(ui)
        self.choose(ui, 'Ewa Testowa', TWIN)
        dialog.locator('[data-part="save"]').click()
        expect(ui.page.locator('#self-link-dialog')).to_have_count(0)
        self.wait_account(ui, TWIN)
        posts = self.posts(ui)
        self.assertEqual(len(posts), 1)
        self.assertTrue(posts[0]['url'].endswith(PREFIX + '/me/link'))
        self.assertEqual(posts[0]['headers']['authorization'], 'Bearer token-u-member2')
        self.assertEqual(self.account(ui), {'personId': TWIN, 'linkSource': 'self', 'isAdmin': False, 'canEditTree': False, 'stories': True, 'known': True})
        self.assertEqual(ui.mock.links['u-member2'], TWIN)
        self.assertEqual(ui.page.locator('.self-link-notice').count(), 0)
        expect(ui.page.locator('#person-details .stories-write-slot .story-add')).to_be_visible()  # the notice gives way to the add button (STORY-032)
        self.assertEqual(ui.page.evaluate('document.activeElement.id'), 'person-name')  # the focus stays in Details
        expect(ui.page.locator('#announcer')).to_have_text('Konto powiązane z kartą: Ewa Testowa')
        self.assertEqual(ui.page.evaluate('window.__marker'), 1)
        self.assertEqual(len(self.gets_of_me(ui)), 1)  # the answer of the link is the account: no new /me
        ui.page.click('#close-person')
        ui.open_details(FATHER)  # other Details: no notice any more
        ui.page.wait_for_timeout(200)
        self.assertEqual(ui.page.locator('.self-link-notice').count(), 0)

    def test_TC_STORY_031_02_keyboard_only(self):
        ui = self.unlinked()
        ui.open_details(ROOT_ID)
        button = self.notice(ui).locator('button')
        button.focus()
        ui.page.keyboard.press('Enter')
        expect(ui.page.locator('#self-link-dialog')).to_be_visible()
        ui.page.keyboard.type('Piotr')
        ui.page.keyboard.press('ArrowDown')
        self.assertEqual(ui.page.evaluate('document.activeElement.dataset.personId'), SIBLING)
        ui.page.keyboard.press('ArrowUp')
        self.assertEqual(ui.page.evaluate('document.activeElement.id'), 'self-link-query')
        ui.page.keyboard.press('Enter')  # the first result
        expect(ui.page.locator('#self-link-dialog [data-part="confirm"]')).to_be_visible()
        self.assertEqual(ui.page.evaluate('document.activeElement.dataset.part'), 'question')
        ui.page.keyboard.press('Tab')
        ui.page.keyboard.press('Tab')
        self.assertEqual(ui.page.evaluate('document.activeElement.dataset.part'), 'save')
        ui.page.keyboard.press('Enter')
        self.wait_account(ui, SIBLING)
        self.assertEqual(len(self.posts(ui)), 1)

    def test_TC_STORY_031_04_card_of_another_account_errors_and_a_repeat_after_a_lost_answer(self):
        ui = self.unlinked()
        ui.allowed = ['409', '503']
        links = dict(ui.mock.links)
        # 4: the card of Y (MOTHER) — refused with the message, nothing changes, another card can be chosen
        dialog = self.open_choice(ui)
        self.choose(ui, 'Anna', MOTHER)
        dialog.locator('[data-part="save"]').click()
        expect(dialog.locator('.self-link-error')).to_have_text(TAKEN)
        expect(dialog.locator('.self-link-error')).to_have_attribute('role', 'alert')
        expect(dialog.locator('[data-part="search"]')).to_be_visible()
        self.assertEqual(ui.page.evaluate('document.activeElement.id'), 'self-link-query')
        self.assertEqual(ui.mock.links, links)
        self.assertIsNone(self.account(ui)['personId'])
        expect(self.notice(ui)).to_be_attached()
        # the server fails (503), then the network is gone: the message, the same card can be tried again
        ui.mock.api_fault = lambda path: (503, {'error': 'unavailable'}) if path.endswith('/me/link') else None
        self.choose(ui, 'Piotr', SIBLING)
        dialog.locator('[data-part="save"]').click()
        expect(dialog.locator('.self-link-error')).to_have_text('Nie udało się zapisać powiązania. Spróbuj ponownie.')
        expect(dialog.locator('[data-part="save"]')).to_have_text('Spróbuj ponownie')
        ui.mock.api_fault = None
        hold = ui.mock.hold('api', '/me/link')
        dialog.locator('[data-part="save"]').click()
        expect(dialog.locator('[data-part="save"]')).to_be_disabled()
        ui.page.keyboard.press('Escape')  # while the server answers the dialog stays: the answer decides
        expect(dialog).to_be_visible()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS && document.querySelector("#self-link-dialog")')
        for _ in range(50):
            if hold['routes']:
                break
            ui.page.wait_for_timeout(50)
        ui.mock.release(hold, abort=True)
        expect(dialog.locator('.self-link-error')).to_have_text('Brak sieci — powiązanie nie zostało zapisane.')
        self.assertIsNone(self.account(ui)['personId'])
        dialog.locator('[data-part="save"]').click()  # the repeat succeeds
        expect(ui.page.locator('#self-link-dialog')).to_have_count(0)
        self.wait_account(ui, SIBLING)
        self.assertEqual(ui.mock.links['u-member2'], SIBLING)
        self.assertEqual(len(self.posts(ui)), 4)

    def test_TC_STORY_031_04_an_account_linked_meanwhile_is_asked_again(self):
        ui = self.unlinked()
        ui.allowed = ['409']
        dialog = self.open_choice(ui)
        self.choose(ui, 'Piotr', SIBLING)
        ui.mock.links['u-member2'] = AUNT  # the admin linked the account meanwhile (STORY-030)
        dialog.locator('[data-part="save"]').click()
        expect(ui.page.locator('#self-link-dialog')).to_have_count(0)
        self.wait_account(ui, AUNT)
        self.assertEqual(len(self.gets_of_me(ui)), 2)
        ui.page.wait_for_timeout(200)
        self.assertEqual(ui.page.locator('.self-link-notice').count(), 0)

    def test_TC_STORY_031_04_card_gone_and_too_many_attempts(self):
        ui = self.unlinked()
        ui.allowed = ['404', '429']
        dialog = self.open_choice(ui)
        # the card left the tree (or the self-link was switched off): no retry of the same card, /me is asked again
        ui.mock.api_fault = lambda path: (404, {'error': 'person_not_found'}) if path.endswith('/me/link') else None
        self.choose(ui, 'Piotr', SIBLING)
        dialog.locator('[data-part="save"]').click()
        expect(dialog.locator('.self-link-error')).to_have_text(GONE)
        expect(dialog.locator('[data-part="search"]')).to_be_visible()
        expect(dialog.locator('[data-part="confirm"]')).to_be_hidden()
        self.assertEqual(ui.page.evaluate('document.activeElement.id'), 'self-link-query')
        for _ in range(50):
            if len(self.gets_of_me(ui)) == 2:
                break
            ui.page.wait_for_timeout(50)
        self.assertEqual(len(self.gets_of_me(ui)), 2)
        self.assertIsNone(self.account(ui)['personId'])
        # too many attempts (429): the own message, the same card can be tried again later
        ui.mock.api_fault = lambda path: (429, {'error': 'rate_limited'}) if path.endswith('/me/link') else None
        self.choose(ui, 'Piotr', SIBLING)
        dialog.locator('[data-part="save"]').click()
        expect(dialog.locator('.self-link-error')).to_have_text(RATE)
        expect(dialog.locator('[data-part="save"]')).to_have_text('Spróbuj ponownie')
        ui.mock.api_fault = None
        dialog.locator('[data-part="save"]').click()
        self.wait_account(ui, SIBLING)
        self.assertEqual(len(self.posts(ui)), 3)

    def test_TC_STORY_031_02_line_in_the_name_focus_after_redraw_and_a_long_list(self):
        ui = self.unlinked()
        dialog = self.open_choice(ui)
        # the line is read, not only seen as a colour
        lines = {'mother': 'Linia matki', 'father': 'Linia ojca', 'root': 'Osoba główna'}
        branches = ui.page.evaluate('window.GENEALOGY.branches')
        for person in (ROOT_ID, MOTHER, FATHER):
            name = ui.page.evaluate(f'window.GENEALOGY.data.people.find(p => p.id === "{person}").firstName')
            dialog.locator('#self-link-query').fill(name)
            option = dialog.locator(f'.self-link-results .mini-card[data-person-id="{person}"]')
            expect(option).to_be_visible()
            line = lines[branches[person]]
            self.assertIn(line, option.get_attribute('aria-label'))
            expect(option.locator('.mini-card-detail')).to_contain_text(line)
        # Details are drawn again under the open dialog (the language): the focus comes back to the new button
        ui.page.evaluate('document.querySelector(".self-link-open").dataset.before = "1"')
        ui.page.evaluate("""(() => { const select = document.querySelector('#person-language-select'); select.value = 'en';
            select.dispatchEvent(new Event('change', {bubbles: true})); })()""")
        ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "en" && !document.querySelector(".self-link-open[data-before]")')
        dialog.locator('#self-link-query').focus()
        ui.page.keyboard.press('Escape')
        expect(ui.page.locator('#self-link-dialog')).to_have_count(0)
        self.assertEqual(self.focused(ui), 'self-link-open')
        self.assertTrue(ui.page.evaluate('document.activeElement.isConnected'))
        # more than 30 found: the first 30 and the hint to search more precisely (the component with a page of many people)
        ui.page.evaluate("""(() => {
            const view = id => ({personId: id, name: 'Osoba ' + id, years: '1900', initials: 'O', band: null, portraitUrl: null});
            const ids = Array.from({length: 35}, (_, i) => 'person_' + String(1000 + i));
            GenealogySelfLink.bind({find: () => ids.map(id => ({view: view(id), detail: ''})), view, link: async () => null, focusAfter() {}});
        })()""")
        self.notice(ui).locator('button').click()
        dialog = ui.page.locator('#self-link-dialog')
        dialog.locator('#self-link-query').fill('Osoba')
        expect(dialog.locator('.self-link-results .mini-card')).to_have_count(30)
        expect(dialog.locator('.self-link-results .self-link-more')).to_have_text(locale_text('en', MORE))
        dialog.locator('#self-link-query').fill('')

    def test_TC_STORY_031_05_every_text_in_every_language(self):
        ui = self.unlinked()
        ui.allowed = ['409']
        ui.open_details(ROOT_ID)
        for lang in ('ru', 'en', 'uk', 'pl'):
            with self.subTest(lang=lang):
                ui.page.select_option('#person-language-select', lang)
                ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')
                ui.page.wait_for_timeout(250)
                notice = self.notice(ui)
                expect(notice.locator('p')).to_have_text(locale_text(lang, NOTICE))
                expect(notice.locator('button')).to_have_text(locale_text(lang, LINK_BUTTON))
                notice.locator('button').click()
                dialog = ui.page.locator('#self-link-dialog')
                expect(dialog.locator('#self-link-title')).to_have_text(locale_text(lang, 'Wybierz swoją kartę'))
                expect(dialog.locator('[data-part="close"]')).to_have_attribute('aria-label', locale_text(lang, 'Zamknij wybór karty'))
                expect(dialog.locator('label')).to_have_text(locale_text(lang, 'Znajdź siebie w drzewie'))
                expect(dialog.locator('.self-link-results')).to_have_attribute('aria-label', locale_text(lang, 'Wyniki wyszukiwania'))
                name = ui.page.evaluate(f'window.GENEALOGY.data.people.find(p => p.id === "{MOTHER}").firstName')
                dialog.locator('#self-link-query').fill(name)
                option = dialog.locator(f'.self-link-results .mini-card[data-person-id="{MOTHER}"]')
                expect(option).to_have_attribute('aria-label', re.compile('^' + re.escape(locale_text(lang, 'Wybierz: {value}').split('{value}')[0])))
                option.click()
                expect(dialog.locator('[data-part="question"]')).to_have_text(locale_text(lang, 'Czy to Ty?'))
                expect(dialog.locator('[data-part="save"]')).to_have_text(locale_text(lang, 'Tak, to ja'))
                expect(dialog.locator('[data-part="cancel"]')).to_have_text(locale_text(lang, 'Anuluj'))
                dialog.locator('[data-part="save"]').click()
                expect(dialog.locator('.self-link-error')).to_have_text(locale_text(lang, TAKEN))
                if lang == 'ru':
                    expect(dialog.locator('.self-link-error')).to_have_text('Эта карточка уже связана с другим аккаунтом — обратитесь к владельцу дерева')
                    expect(notice.locator('p')).to_have_text('Ваш аккаунт пока не связан с карточкой в дереве. Укажите себя, чтобы писать истории, комментировать и ставить лайки.')
                    expect(notice.locator('button')).to_have_text('Это я — выбрать карточку')
                text = dialog.inner_text() + notice.inner_text()
                if lang != 'pl':
                    for key in LINK_KEYS:
                        self.assertNotIn(key, text)  # no Polish key left
                ui.page.keyboard.press('Escape')
                expect(dialog).to_have_count(0)

    def test_TC_STORY_031_05_sizes_no_horizontal_scroll_and_large_enough_targets(self):
        for size in ({'width': 320, 'height': 700}, {'width': 390, 'height': 844}, {'width': 430, 'height': 932}, {'width': 844, 'height': 390}, DESKTOP):
            with self.subTest(size=size):
                ui = self.unlinked(viewport=size, mobile=size['width'] < 768)
                ui.allowed = ['409']
                ui.open_details(ROOT_ID)
                notice = self.notice(ui)
                notice.scroll_into_view_if_needed()
                metrics = ui.page.evaluate("""() => { const panel = document.getElementById('person-dialog'), b = document.querySelector('.self-link-open').getBoundingClientRect(),
                    n = document.querySelector('.self-link-notice').getBoundingClientRect(), area = panel.getBoundingClientRect();
                    return {page: document.documentElement.scrollWidth - document.documentElement.clientWidth, panel: panel.scrollWidth - panel.clientWidth,
                      w: b.width, h: b.height, inside: n.left >= area.left - 1 && n.right <= area.right + 1}; }""")
                self.assertLessEqual(metrics['page'], 0)
                self.assertLessEqual(metrics['panel'], 0)
                self.assertGreaterEqual(metrics['w'], 44)
                self.assertGreaterEqual(metrics['h'], 44)
                self.assertTrue(metrics['inside'])
                notice.locator('button').click()
                dialog = ui.page.locator('#self-link-dialog')
                dialog.locator('#self-link-query').fill('Test')
                sizes = ui.page.evaluate("""() => { const d = document.getElementById('self-link-dialog'), r = d.getBoundingClientRect();
                    return {overflow: d.scrollWidth - d.clientWidth, page: document.documentElement.scrollWidth - document.documentElement.clientWidth,
                      fits: r.left >= -1 && r.right <= innerWidth + 1, font: parseFloat(getComputedStyle(document.getElementById('self-link-query')).fontSize),
                      targets: [...d.querySelectorAll('button')].filter(e => e.offsetParent).map(e => { const b = e.getBoundingClientRect(); return [b.width, b.height]; })}; }""")
                self.assertLessEqual(sizes['overflow'], 0)
                self.assertLessEqual(sizes['page'], 0)
                self.assertTrue(sizes['fits'])
                self.assertGreaterEqual(sizes['font'], 16)
                self.assertGreater(len(sizes['targets']), 2)
                for w, h in sizes['targets']:
                    self.assertGreaterEqual(w, 44)
                    self.assertGreaterEqual(h, 44)
                self.choose(ui, 'Anna', MOTHER)
                dialog.locator('[data-part="save"]').click()
                expect(dialog.locator('.self-link-error')).to_be_visible()
                self.choose(ui, 'Anna', MOTHER)
                confirm = ui.page.evaluate("""() => { const d = document.getElementById('self-link-dialog');
                    return {overflow: d.scrollWidth - d.clientWidth, targets: [...d.querySelectorAll('[data-part="confirm"] button')].map(e => { const b = e.getBoundingClientRect(); return [b.width, b.height]; })}; }""")
                self.assertLessEqual(confirm['overflow'], 0)
                for w, h in confirm['targets']:
                    self.assertGreaterEqual(w, 44)
                    self.assertGreaterEqual(h, 44)
                self.tearDown()

    def test_TC_STORY_031_06_guest_sees_nothing_and_asks_nothing(self):
        ui = self.family(base=URL_FAMILY_V3).open()
        ui.mock.stories_enabled = True
        ui.open_details(ROOT_ID)
        ui.page.wait_for_timeout(200)
        self.assertEqual(ui.page.locator('.self-link-notice, #self-link-dialog, .stories-write-slot').count(), 0)
        self.assertNotIn(LINK_BUTTON, ui.page.evaluate('document.documentElement.outerHTML'))
        self.assertEqual(ui.mock.log, [])
        self.assertEqual(ui.foreign(), [])

    def test_TC_STORY_031_06_sign_out_and_another_account_leave_nothing_of_the_choice(self):
        ui = self.unlinked()
        self.open_choice(ui)
        self.choose(ui, 'Ewa', TWIN_OF)  # X is in the middle of the choice
        hold = ui.mock.hold('api', '/me/link')
        ui.page.locator('#self-link-dialog [data-part="save"]').click()
        for _ in range(50):
            if hold['routes']:
                break
            ui.page.wait_for_timeout(50)
        ui.page.evaluate('document.getElementById("family-sign-out").click()')  # the session ends (as from another tab)
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0')
        # at once, while X's write is still unanswered: nothing of the choice is left in the page
        self.assertEqual(ui.page.locator('.self-link-notice, #self-link-dialog, .stories-write-slot, dialog[open]').count(), 0)
        self.assertNotIn('Czy to Ty?', ui.page.evaluate('document.documentElement.outerHTML'))
        self.assertFalse(ui.page.evaluate('GenealogySelfLink.isOpen'))
        ui.mock.release(hold)  # the late answer of X's link
        ui.page.wait_for_timeout(400)
        html = ui.page.evaluate('document.documentElement.outerHTML')
        self.assertEqual(ui.page.locator('.self-link-notice, #self-link-dialog, .stories-write-slot').count(), 0)
        for marker in (LINK_BUTTON, 'Czy to Ty?', 'self-link-query', 'member2@example.test'):
            self.assertNotIn(marker, html)
        self.assertIsNone(self.account(ui))
        self.assertEqual(ui.storage_state(), {'local': [], 'session': [], 'indexed': 0, 'caches': []})
        ui.sign_in('member')  # Y
        ui.wait_family()
        self.wait_account(ui, LINKED)
        ui.open_details(ROOT_ID)
        ui.page.wait_for_timeout(200)
        self.assertEqual(ui.page.locator('.self-link-notice, #self-link-dialog').count(), 0)
        self.assertEqual(self.account(ui)['personId'], LINKED)
        found = self.assert_no_account_in_globals(ui, 'u-member2', 'member2@example.test', TWIN_OF)
        self.assertNotIn('self-link-query', found['all'])


# ---- STORY-032: reading the stories in Details and the full story ---------------------------------------------------
# Synthetic stories: tests/fixtures/stories/e2e.json, answered by tests/family_mock.py (GET /stories). P5 (MOTHER, the
# card of `member`) has 5 stories, P3 (GRANDMOTHER_DEAD) 3, P1 (GRANDMOTHER_FATHER_SIDE) 1 — the story S shared with P3 —,
# P0 nobody's. Authors: member (linked with P5), admin (ROOT_ID), member2 (not linked), u-gone (card no longer in the tree).
P5, P3, P1, P0 = 'person_0003', 'person_0005', 'person_0007', 'person_0011'
XSS_OF, LONG_OF, RU_OF = 'person_0009', 'person_0010', 'person_0008'
STORY = {story['title']: story for story in family_mock.STORIES}
SHARED, MENTIONS, XSS_TITLE = 'Wspólne święta', 'Wakacje z wnuczką', '<script>window.__xss=1</script> Tytuł'
MENTION_BLUE, ADD_STORY = 'rgb(43, 94, 167)', '+ Dodaj historię'
LOCALES = {lang: json.loads((ROOT_DIR / f'locales/{lang}.json').read_text(encoding='utf-8')) for lang in ('pl', 'ru', 'en', 'uk')}
STORY_TITLES = [story['title'] for story in family_mock.STORIES if story['title'] not in LOCALES['pl']]  # not «Rodzina»: a text of the page too
STORY_KEYS = ['Historie', '+ Dodaj historię', 'Wszystkie historie ({value}) →', 'Autor', 'dodano {value}', 'Uczestnicy ({value})',
              'Wczytuję historie…', 'Nie udało się wczytać historii. Spróbuj ponownie.', 'HISTORIA', 'Członek rodziny',
              '{value}: nie ma jeszcze historii. Opowiedz pierwszą — pojawi się u wszystkich jej uczestników.']


class FamilyStories(FamilyCase):
    me_requests, wait_me, account = FamilyAccount.me_requests, FamilyAccount.wait_me, FamilyAccount.account
    PAGE_GLOBALS = FamilyAccount.PAGE_GLOBALS

    def reader(self, account='member', stories=True, sign_in=False, **kwargs):
        """The family mode of `account` with the stories API on (or off)."""
        ui = self.family(**kwargs)
        ui.mock.stories_enabled = stories
        if sign_in:
            ui.open()
            ui.sign_in(account)
        else:
            ui.seed(account)
            ui.open()
        ui.wait_family()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        return ui

    def section(self, ui):
        return ui.page.locator('#person-details [data-stories-section]')

    def muted(self, ui):
        """The colour of --muted on this page (the branch colours redefine it)."""
        return ui.page.evaluate("() => { const e = document.createElement('span'); e.style.color = 'var(--muted)'; document.body.append(e); const c = getComputedStyle(e).color; e.remove(); return c; }")

    def card_name(self, ui, person):
        """The name of a person as on the card, in the language of the page."""
        return ui.page.evaluate('id => (p => [p.firstName, p.lastName].filter(Boolean).join(" "))(window.GENEALOGY.data.people.find(p => p.id === id))', person)

    def tap(self, ui, person):
        """Open a person without waiting for the panel (an answer may end the family mode at once)."""
        ui.fit()
        if person not in ui.lineage():
            ui.tap_card(person)
        ui.tap_card(person)

    def open_person(self, ui, person):
        """Details of `person` with the stories answered (or failed)."""
        if ui.dialog_open():
            ui.page.click('#close-person')
        ui.open_details(person)
        ui.page.wait_for_function('() => { const s = document.querySelector("#person-details [data-stories-section]"); return s && !s.hasAttribute("aria-busy"); }')
        return self.section(ui)

    def titles(self, ui):
        return ui.page.eval_on_selector_all('#person-details .story-row .story-row-title', 'els => els.map(e => e.textContent)')

    def newest(self, person):
        stories = sorted((s for s in family_mock.STORIES if person in s['personIds']), key=lambda s: (s['createdAt'], s['id']), reverse=True)
        return [s['title'] for s in stories]

    def open_story(self, ui, title):
        ui.page.locator('#person-details .story-row', has=ui.page.locator('.story-row-title', has_text=title)).first.click()
        expect(ui.page.locator('#story-title')).to_have_text(title)
        return ui.page.locator('#person-details .story-full')

    def stories_requests(self, ui):
        return [item for item in ui.mock.requests('api', PREFIX + '/stories') if '/comments' not in item['url'] and not item['url'].split('?')[0].endswith(('/likes', '/like'))]  # the comments (STORY-037) and the likes (STORY-038) of a story are asked on their own

    def page_text(self, ui):
        """Everything of the page, the browser storage and the page globals where a story could be left."""
        return ui.page.evaluate("""async () => document.documentElement.outerHTML + JSON.stringify(window.GENEALOGY) + JSON.stringify({...localStorage})
            + JSON.stringify({...sessionStorage}) + JSON.stringify((await caches.keys()))""") + ui.page.evaluate(self.PAGE_GLOBALS)['all']

    def assert_no_stories_left(self, ui):
        text = self.page_text(ui)
        for title in STORY_TITLES:
            self.assertNotIn(title, text)
        for marker in ('Latem ', 'Najstarsza historia Anny', 'familyTree/story@1', 'story-row', 'story-back'):
            self.assertNotIn(marker, text)
        self.assertEqual(ui.storage_state()['indexed'], 0)
        self.assertEqual(ui.storage_state()['caches'], [])
        self.assertEqual(ui.page.locator('[data-stories-section], .story-full, .stories-list, #story-back').count(), 0)

    # TC-STORY-032-01 (criteria 1, 2, 4)
    def test_TC_STORY_032_01_the_section_between_family_and_life_with_the_three_newest(self):
        ui = self.reader()
        section = self.open_person(ui, P5)
        order = ui.page.eval_on_selector_all('#person-details > section', 'els => els.map(e => e.className)')
        family, stories, life = (next(i for i, name in enumerate(order) if key in name) for key in ('family-section', 'stories-section', 'life-section'))
        self.assertEqual((stories, life), (family + 1, family + 2))  # «Rodzina», «Historie», «Życie»
        expect(section.locator('.stories-head h3')).to_have_text('Historie')
        expect(section.locator('.stories-head .story-add')).to_have_text(ADD_STORY)
        self.assertEqual(self.titles(ui), self.newest(P5)[:3])
        self.assertEqual(len(self.newest(P5)), 5)
        expect(section.locator('.stories-all')).to_have_text('Wszystkie historie (5) →')
        first = section.locator('.story-row').first
        expect(first.locator('.story-row-meta')).to_have_text('Anna Testowa · 5 listopada 2026')
        expect(first.locator('.story-row-excerpt')).to_have_text(
            'Latem wnuczka Zosia pojechała z ApiOjciec Testowy i z Henryk Dawny nad jezioro.\nWieczorem stary Henryk opowiadał bajki.')
        self.assertEqual(section.locator('.story-row a, .story-row button, .story-row .mention').count(), 0)  # mentions are plain text here
        for title in ('Anna: czwarta historia', 'Anna: trzecia historia'):  # u-gone (card removed) and member2 (no link)
            caption = section.locator('.story-row', has=ui.page.locator('.story-row-title', has_text=title)).locator('.mini-member')
            expect(caption).to_have_text('Członek rodziny')
            self.assertEqual(caption.evaluate('e => getComputedStyle(e).color'), self.muted(ui))
        lines = section.locator('.story-row-excerpt').evaluate_all('els => els.map(e => [e.getBoundingClientRect().height, parseFloat(getComputedStyle(e).lineHeight), e.scrollHeight > e.clientHeight + 1])')
        for height, line, _ in lines:
            self.assertLessEqual(height, line * 2 + 1)  # at most 2 lines
        self.assertTrue(lines[2][2])  # the long text of the third story is cut
        section = self.open_person(ui, P3)
        self.assertEqual(self.titles(ui), self.newest(P3))
        self.assertEqual(section.locator('.stories-all').count(), 0)
        self.open_person(ui, P1)
        self.assertEqual(self.titles(ui), [SHARED])
        section = self.open_person(ui, P0)
        self.assertEqual(section.locator('.story-row').count(), 0)
        expect(section.locator('.stories-empty p')).to_have_text('Michał Obcy: nie ma jeszcze historii. Opowiedz pierwszą — pojawi się u wszystkich jej uczestników.')
        expect(section.locator('.stories-empty .story-add')).to_have_text(ADD_STORY)
        for request in self.stories_requests(ui):
            self.assertEqual(request['headers']['authorization'], 'Bearer token-u-member')
            self.assertRegex(request['url'], r'/stories\?people=person_\d{4}&limit=100$')

    def test_the_stories_off_or_an_unknown_account_give_no_section_and_no_request(self):
        """Owner decision 08.12.2026 (STORY-032): stories:false, /me 404 or failing — no section, no request to /stories."""
        for case in ('off', 'missing', 'failing'):
            with self.subTest(case=case):
                ui = self.family()
                ui.mock.stories_enabled = case != 'off'
                if case == 'missing':
                    ui.mock.me_missing = True
                if case == 'failing':
                    ui.allowed = ['503']
                    ui.mock.api_fault = lambda path: (503, {'error': 'unavailable'}) if path.startswith(PREFIX + '/me') else None
                ui.seed()
                ui.open()
                ui.wait_family()
                self.wait_me(ui)
                ui.open_details(P5)
                ui.page.wait_for_timeout(400)
                self.assertEqual(ui.page.locator('[data-stories-section], .story-add, .stories-write-slot').count(), 0)
                self.assertEqual(self.stories_requests(ui), [])
                order = ui.page.eval_on_selector_all('#person-details > section', 'els => els.map(e => e.className)')
                self.assertLess(next(i for i, n in enumerate(order) if 'family-section' in n), next(i for i, n in enumerate(order) if 'life-section' in n))
                ui.close()
                self.ui = None

    def test_the_guest_keeps_life_before_family(self):
        ui = self.family(base=URL_FAMILY_V3).open()
        ui.open_details(P5)
        order = ui.page.eval_on_selector_all('#person-details > section', 'els => els.map(e => e.className)')
        self.assertLess(next(i for i, n in enumerate(order) if 'life-section' in n), next(i for i, n in enumerate(order) if 'family-section' in n))

    # TC-STORY-032-02 (criterion 3) with STORY-036 (owner decision 08.12.2026): «Wszystkie historie (N) →» opens the tab with the filter of the person
    def test_TC_STORY_032_02_all_stories_open_the_tab_with_the_person_filter_and_back(self):
        ui = self.reader()
        section = self.open_person(ui, P5)
        section.locator('.stories-all').click()
        tab = ui.page.locator('#stories-tab')
        expect(tab).to_be_visible()
        self.assertFalse(ui.dialog_open())  # the panel is closed, the tab is a view of the page (not a new dialog)
        expect(ui.page.locator('#stories-tab-title')).to_be_focused()
        self.assertEqual(ui.page.evaluate('location.hash'), f'#stories?people={P5}')
        expect(tab.locator('.filter-chip')).to_have_count(1)
        expect(tab.locator('.filter-chip-name')).to_have_text('Anna Testowa')
        expect(tab.locator('.story-card')).to_have_count(5)
        self.assertEqual(tab.locator('.story-card .story-row-title').evaluate_all('els => els.map(e => e.textContent)'), self.newest(P5))
        # a story of the card: the full story in the panel, the way back is the tab (owner decision 08.12.2026: the list is the tab now)
        tab.locator('.story-card', has=ui.page.locator('.story-row-title', has_text='Anna: pierwsza historia')).locator('.story-card-open').click()
        expect(ui.page.locator('#story-title')).to_have_text('Anna: pierwsza historia')
        back = ui.page.locator('#story-back')
        expect(back).to_have_text('‹Rodzinne historie')
        self.assertEqual(back.get_attribute('aria-label'), 'Wróć do: Rodzinne historie')
        back.click()
        self.assertFalse(ui.dialog_open())
        self.assertEqual(ui.page.evaluate('document.activeElement.closest(".story-card")?.dataset.storyId'), STORY['Anna: pierwsza historia']['id'])
        self.assertEqual(len(self.stories_requests(ui)), 2)  # the list of the person and the stories of the tab; the way back needs none

    # TC-STORY-032-03 (criterion 5)
    def test_TC_STORY_032_03_one_story_of_two_people_changes_and_goes_for_both(self):
        ui = self.reader()
        story = STORY[SHARED]
        for person in (P1, P3):
            self.open_person(ui, person)
            self.assertIn(SHARED, self.titles(ui))
        ui.mock.stories[story['id']]['title'] = 'Wspólne święta — poprawione'
        for person in (P1, P3):
            self.open_person(ui, person)
            self.assertIn('Wspólne święta — poprawione', self.titles(ui))
            self.assertNotIn(SHARED, self.titles(ui))
        del ui.mock.stories[story['id']]  # deleted: the API reads no tombstone
        self.open_person(ui, P1)
        self.assertEqual(self.titles(ui), [])
        expect(self.section(ui).locator('.stories-empty')).to_be_visible()
        self.open_person(ui, P3)
        self.assertEqual(len(self.titles(ui)), 2)
        self.assertNotIn('Wspólne święta — poprawione', self.titles(ui))

    # TC-STORY-032-04 (criteria 6, 7, 8)
    def test_TC_STORY_032_04_the_full_story_in_the_panel_mentions_people_and_back(self):
        ui = self.reader(viewport={'width': 1280, 'height': 600})
        section = self.open_person(ui, P5)
        row = section.locator('.story-row').first
        ui.page.wait_for_function('document.querySelector("#person-details .details-hero img")?.complete')  # the portrait changes the height above
        ui.page.wait_for_timeout(300)
        row.evaluate('e => e.scrollIntoView({block: "end"})')
        scrolled = ui.page.evaluate('document.getElementById("person-dialog").scrollTop')
        self.assertGreater(scrolled, 0)
        view = ui.transform()
        story = self.open_story(ui, MENTIONS)
        self.assertEqual(ui.page.evaluate('document.querySelectorAll("dialog[open]").length'), 1)
        self.assertEqual(ui.transform(), view)
        self.assertEqual(story.evaluate('e => [...e.children].filter(c => !c.hidden).map(c => c.className)'),
                         ['story-title', 'story-write-slot story-manage-slot', 'story-byline', 'story-people', 'story-text', 'story-reactions'])  # the author of the story: «Edytuj»/«Usuń» under the title (STORY-033)
        self.assertEqual(story.evaluate('e => [...e.children].map(c => c.className)')[5], 'story-gallery')  # the place of the photos, before the likes
        self.assertEqual(ui.page.get_attribute('#person-dialog', 'aria-labelledby'), 'story-title')
        expect(ui.page.locator('.person-heading > span')).to_have_text('HISTORIA')
        expect(story.locator('.story-byline .mini-card')).to_have_attribute('data-person-id', P5)  # the author as a person of the tree
        expect(story.locator('.story-date')).to_have_text('dodano 5 listopada 2026')
        expect(story.locator('.story-people .story-label')).to_have_text('Uczestnicy (5)')
        chips = story.locator('.story-chips > *').evaluate_all('els => els.map(e => e.dataset.personId || "gone:" + e.textContent)')
        self.assertEqual(chips, [ROOT_ID, FATHER, 'gone:Henryk Dawny', P5, SIBLING])
        mentions = story.locator('.story-text .mention')
        self.assertEqual(mentions.evaluate_all('els => els.map(e => e.textContent)'), ['wnuczka Zosia', family_mock.DIFFERENT_NAME + ' Testowy'])
        for style in mentions.evaluate_all('els => els.map(e => { const s = getComputedStyle(e); return [s.color, s.textDecorationLine, s.cursor]; })'):
            self.assertEqual(style, [MENTION_BLUE, 'underline', 'pointer'])
        gone = story.locator('.story-text .mention-gone')
        self.assertEqual(gone.evaluate_all('els => els.map(e => e.textContent)'), ['Henryk Dawny', 'stary Henryk'])
        for style in gone.evaluate_all('els => els.map(e => { const s = getComputedStyle(e); return [s.color, s.textDecorationLine, s.cursor, e.tagName]; })'):
            self.assertEqual(style, [self.muted(ui), 'none', 'auto', 'SPAN'])
        chip_gone = story.locator('.story-chip-gone')
        self.assertEqual(chip_gone.evaluate('e => [getComputedStyle(e).color, e.tagName]'), [self.muted(ui), 'SPAN'])
        ui.page.click('#story-back')
        expect(section.locator('.story-row').first).to_be_visible()
        self.assertEqual(ui.page.evaluate('document.getElementById("person-dialog").scrollTop'), scrolled)
        self.assertEqual(ui.page.evaluate('document.activeElement.dataset.storyId'), STORY[MENTIONS]['id'])
        self.assertEqual(ui.transform(), view)
        self.assertEqual(ui.page.get_attribute('#person-dialog', 'aria-labelledby'), 'person-name')
        # a mention opens that person in the tree, as a relative does
        self.open_story(ui, MENTIONS)
        ui.page.locator('.story-text .mention', has_text='wnuczka Zosia').click()
        expect(ui.page.locator('#person-name')).to_have_text('Zofia Testowa')
        self.assertEqual(ui.selected(), [ROOT_ID])
        self.assertEqual(ui.page.locator('#story-back').count(), 0)
        # and so does a chip of a participant
        ui.page.wait_for_function('() => { const s = document.querySelector("#person-details [data-stories-section]"); return s && !s.hasAttribute("aria-busy"); }')
        self.open_story(ui, MENTIONS)
        ui.page.locator(f'.story-chips .mini-card[data-person-id="{FATHER}"]').click()
        expect(ui.page.locator('#person-name')).to_have_text(family_mock.DIFFERENT_NAME + ' Testowy')
        self.assertEqual(ui.selected(), [FATHER])

    # TC-STORY-032-05 (criterion 9)
    def test_TC_STORY_032_05_the_text_is_only_text_and_wraps(self):
        dialogs = []
        for viewport in ({'width': 320, 'height': 700}, DESKTOP):
            with self.subTest(viewport=viewport['width']):
                ui = self.reader(viewport=viewport, mobile=viewport['width'] < 768)
                ui.page.on('dialog', lambda dialog: (dialogs.append(dialog.message), dialog.dismiss()))
                self.open_person(ui, XSS_OF)
                self.assertEqual(self.titles(ui), [XSS_TITLE])
                story = self.open_story(ui, XSS_TITLE)
                expect(story.locator('.story-text')).to_contain_text('Tekst <img src=x onerror="window.__xss=2"> i <b>pogrubienie</b> oraz javascript:window.__xss=3 <img src=y onerror="window.__xss=4"> koniec.')
                self.assertEqual(ui.page.locator('#person-details script, .story-title *, .story-text img, .story-text b, .story-text a').count(), 0)
                self.assertIsNone(ui.page.evaluate('window.__xss'))
                self.open_person(ui, LONG_OF)
                story = self.open_story(ui, 'Długie słowo')
                self.assertEqual(story.locator('.story-text').evaluate('e => getComputedStyle(e).whiteSpace'), 'pre-wrap')
                self.assertIn('\nDruga linia\ntrzecia linia', story.locator('.story-text').evaluate('e => e.textContent'))
                lines = story.locator('.story-text').evaluate('e => e.getClientRects().length && Math.round(e.getBoundingClientRect().height / parseFloat(getComputedStyle(e).lineHeight))')
                self.assertGreaterEqual(lines, 5)  # the line breaks are kept
                widths = ui.page.evaluate("""() => { const d = document.getElementById('person-dialog'), t = document.querySelector('.story-text');
                    return [d.scrollWidth - d.clientWidth, document.documentElement.scrollWidth - document.documentElement.clientWidth, t.scrollWidth - t.clientWidth]; }""")
                self.assertEqual([max(0, w) for w in widths], [0, 0, 0])
                ui.page.click('#story-back')
                expect(self.section(ui)).to_be_visible()
                self.assertLessEqual(ui.page.evaluate('document.getElementById("person-dialog").scrollWidth - document.getElementById("person-dialog").clientWidth'), 0)
                ui.close()
                self.ui = None
        self.assertEqual(dialogs, [])

    # TC-STORY-032-06 (criterion 10)
    def test_TC_STORY_032_06_languages_change_captions_never_the_text(self):
        ui = self.reader()
        self.open_person(ui, RU_OF)
        story_text = 'Это история на русском языке. Её текст не переводится.'
        for lang in ('ru', 'en', 'uk', 'pl'):
            ui.page.select_option('#person-language-select', lang)
            ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}" && document.documentElement.lang === "{lang}"')
            ui.page.wait_for_timeout(200)
            section = self.section(ui)
            expect(section.locator('.stories-head h3')).to_have_text(LOCALES[lang]['Historie'])
            expect(section.locator('.story-add')).to_have_text(LOCALES[lang]['+ Dodaj historię'])
            self.assertEqual(self.titles(ui), ['Рассказ деда'])
            expect(section.locator('.story-row-excerpt')).to_have_text(story_text)
            date = ui.page.evaluate(f'new Intl.DateTimeFormat("{lang}", {{day: "numeric", month: "long", year: "numeric"}}).format(new Date("2026-11-11T10:00:00.000Z"))')
            expect(section.locator('.story-row-date')).to_have_text(' · ' + date)
            self.assert_no_keys(ui, lang)
        self.open_story(ui, 'Рассказ деда')
        for lang in ('ru', 'en', 'uk', 'pl'):
            ui.page.select_option('#person-language-select', lang)
            ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}" && document.documentElement.lang === "{lang}"')
            ui.page.wait_for_timeout(200)
            story = ui.page.locator('#person-details .story-full')
            expect(story.locator('.story-text')).to_have_text(story_text)
            expect(ui.page.locator('#story-title')).to_have_text('Рассказ деда')
            expect(story.locator('.story-byline .story-label')).to_have_text(LOCALES[lang]['Autor'])
            expect(ui.page.locator('.person-heading > span')).to_have_text(LOCALES[lang]['HISTORIA'])
            name = self.card_name(ui, RU_OF)
            self.assertEqual(ui.page.get_attribute('#story-back', 'aria-label'), LOCALES[lang]['Wróć do karty: {value}'].replace('{value}', name))
            self.assertEqual(ui.selected(), [RU_OF])
            self.assert_no_keys(ui, lang)
        ui.page.click('#story-back')
        # the empty state and the error in every language
        ui.allowed = ['503']
        ui.page.click('#close-person')
        for lang in ('ru', 'en', 'uk', 'pl'):
            ui.page.select_option('#language-select', lang)
            ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}" && document.documentElement.lang === "{lang}"')
            section = self.open_person(ui, P0)
            name = ui.page.text_content('#person-name')
            expect(section.locator('.stories-empty p')).to_have_text(LOCALES[lang]['{value}: nie ma jeszcze historii. Opowiedz pierwszą — pojawi się u wszystkich jej uczestników.'].replace('{value}', name))
            ui.mock.api_fault = lambda path: (503, {'error': 'unavailable'}) if path.startswith(PREFIX + '/stories') else None
            section = self.open_person(ui, P5)
            expect(section.locator('.stories-error p')).to_have_text(LOCALES[lang]['Nie udało się wczytać historii. Spróbuj ponownie.'])
            expect(section.locator('.stories-retry')).to_have_text(LOCALES[lang]['Spróbuj ponownie'])
            self.assert_no_keys(ui, lang)
            ui.mock.api_fault = None
            ui.page.click('#close-person')

    def test_TC_STORY_032_06_a_text_equal_to_an_interface_text_is_not_translated(self):
        ui = self.reader()
        ui.page.select_option('#language-select', 'ru')
        ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "ru"')
        section = self.open_person(ui, UNKNOWN_NAME)
        self.assertEqual(self.titles(ui), ['Rodzina'])  # «Rodzina» and «Historia i uwagi» are texts of the interface too
        expect(section.locator('.story-row-excerpt')).to_have_text('Historia i uwagi')
        story = self.open_story(ui, 'Rodzina')
        expect(story.locator('.story-text')).to_have_text('Historia i uwagi')
        ui.page.select_option('#person-language-select', 'en')
        ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "en"')
        ui.page.wait_for_timeout(200)
        expect(ui.page.locator('#story-title')).to_have_text('Rodzina')
        expect(story.locator('.story-text')).to_have_text('Historia i uwagi')

    def assert_no_keys(self, ui, lang):
        if lang == 'pl':
            return
        text = ui.page.evaluate("""() => { const d = document.getElementById('person-dialog');
            return d.innerText + ' ' + [...d.querySelectorAll('[aria-label]')].map(e => e.getAttribute('aria-label')).join(' '); }""")
        for key in STORY_KEYS:
            if LOCALES[lang][key] != key:
                part = max(key.split('{value}'), key=len).strip()  # the longest literal part of the key
                self.assertNotIn(part, text, (lang, key))

    # TC-STORY-032-07 (criterion 11)
    def test_TC_STORY_032_07_skeletons_then_an_error_with_retry_in_the_section(self):
        ui = self.reader()
        ui.page.emulate_media(reduced_motion='reduce')
        ui.allowed = ['500']
        hold = ui.mock.hold('api', '/stories')
        ui.open_details(P5)
        section = self.section(ui)
        expect(section.locator('.story-skeleton')).to_have_count(3)
        self.assertEqual(section.get_attribute('aria-busy'), 'true')
        self.assertEqual(set(section.locator('.skeleton-line').evaluate_all('els => els.map(e => getComputedStyle(e).animationName)')), {'none'})
        size = section.locator('.story-skeleton').first.bounding_box()
        self.assertGreaterEqual(size['height'], 60)  # the size of a row of a story
        ui.page.wait_for_timeout(2000)  # a slow answer: the skeletons stay
        expect(section.locator('.story-skeleton')).to_have_count(3)
        ui.mock.release(hold, fail=500)
        expect(section.locator('.stories-error')).to_be_visible()
        expect(section.locator('.stories-error p')).to_have_text('Nie udało się wczytać historii. Spróbuj ponownie.')
        expect(ui.page.locator('#family-panel')).to_be_hidden()  # the rest of Details works
        expect(ui.page.locator('#person-details .life-section')).to_be_visible()
        ui.page.locator('#person-details .family-section .relative-link').first.click()
        expect(ui.page.locator('#person-name')).not_to_have_text('Anna Testowa')
        ui.page.click('#close-person')
        hold = ui.mock.hold('api', '/stories')
        ui.open_details(P5)
        ui.mock.release(hold, fail=500)
        expect(section.locator('.stories-retry')).to_be_visible()
        section.locator('.stories-retry').click()  # the mock answers again
        expect(section.locator('.story-row')).to_have_count(3)
        state = ui.storage_state()
        self.assertEqual(state, {'local': ['fake-auth-session', 'familyTree.signedIn'], 'session': [], 'indexed': 0, 'caches': []})
        stored = ui.page.evaluate('JSON.stringify({...localStorage}) + JSON.stringify({...sessionStorage})')
        for title in STORY_TITLES:
            self.assertNotIn(title, stored)
        ui.page.emulate_media(reduced_motion='no-preference')
        hold = ui.mock.hold('api', '/stories')
        ui.page.click('#close-person')
        ui.open_details(P3)
        self.assertNotEqual(set(self.section(ui).locator('.skeleton-line').evaluate_all('els => els.map(e => getComputedStyle(e).animationName)')), {'none'})
        ui.mock.release(hold)

    # TC-STORY-032-08 (criteria 12, 13)
    def test_TC_STORY_032_08_the_guest_sees_nothing_and_asks_nothing(self):
        ui = self.family(base=URL_FAMILY_V3)
        ui.mock.stories_enabled = True
        ui.open()
        for person in (P5, ROOT_ID):
            ui.open_details(person)
            self.assertEqual(ui.page.locator('[data-stories-section], .story-add, .story-row, .stories-write-slot, .story-row-counts').count(), 0)
            ui.page.click('#close-person')
        self.assertEqual(ui.mock.log, [])
        self.assertEqual(ui.foreign(), [])
        html = ui.page.evaluate('document.documentElement.outerHTML')
        for title in STORY_TITLES:
            self.assertNotIn(title, html)

    def test_TC_STORY_032_08_sign_out_leaves_no_story(self):
        ui = self.reader()
        self.open_person(ui, P5)
        self.open_story(ui, MENTIONS)
        ui.page.evaluate('document.getElementById("family-sign-out").click()')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0')
        self.assert_no_stories_left(ui)
        self.assertEqual(ui.storage_state()['local'], [])
        expect(ui.page.locator('.person-heading > span')).to_have_text('KARTA OSOBY')

    def test_TC_STORY_032_08_revoked_access_ends_the_stories(self):
        for status in (401, 403):
            with self.subTest(status=status):
                ui = self.reader()
                ui.allowed = [str(status)]
                self.open_person(ui, P5)
                self.open_story(ui, MENTIONS)
                if status == 401:
                    ui.mock.expired.add('u-member')
                else:
                    ui.mock.access['u-member'] = None
                ui.page.click('#close-person')
                asked = len(self.stories_requests(ui))
                self.tap(ui, P5)  # Details of P5 are kept by the session: only the stories are asked, and refused
                ui.page.wait_for_function('!document.body.classList.contains("family-mode")')
                self.assertGreater(len(self.stories_requests(ui)), asked)
                expect(ui.page.locator('#family-panel-text')).to_have_text('Sesja wygasła lub dostęp został cofnięty. Wylogowano.')
                ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0')
                self.assert_no_stories_left(ui)
                ui.close()
                self.ui = None

    def test_TC_STORY_032_08_another_account_does_not_see_the_stories_of_the_first(self):
        ui = self.reader()
        self.open_person(ui, P5)
        self.open_story(ui, MENTIONS)
        other = ui.context.new_page()
        other.goto(ui.base + 'locales/pl.json')
        other.evaluate('account => localStorage.setItem("fake-auth-session", JSON.stringify(account))', family_mock.ACCOUNTS['member2'])
        expect(ui.page.locator('#family-panel-text')).to_have_text('Konto zostało zmienione. Pokazano wersję dla gości.')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0')
        self.assert_no_stories_left(ui)
        other.close()
        ui.page.click('#family-panel-ok')
        mocked = len(ui.mock.log)
        ui.sign_in('member2')  # B
        ui.wait_family()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        self.open_person(ui, P1)
        for item in ui.mock.log[mocked:]:
            if item['kind'] == 'api':
                self.assertEqual(item['headers']['authorization'], 'Bearer token-u-member2')
        self.assertEqual(self.titles(ui), [SHARED])

    # TC-STORY-032-09 (criterion 14)
    def test_TC_STORY_032_09_sizes_without_horizontal_scroll(self):
        sizes = [({'width': 320, 'height': 700}, True), ({'width': 390, 'height': 844}, True), ({'width': 430, 'height': 932}, True),
                 ({'width': 844, 'height': 390}, True), (DESKTOP, False)]
        for viewport, mobile in sizes:
            with self.subTest(viewport=f"{viewport['width']}x{viewport['height']}"):
                ui = self.reader(viewport=viewport, mobile=mobile)
                for level in ('details', 'story'):
                    if level == 'details':
                        self.open_person(ui, P5)
                    else:
                        self.open_story(ui, MENTIONS)
                    ui.page.wait_for_timeout(150)
                    overflow = ui.page.evaluate("""() => { const d = document.getElementById('person-dialog'), h = document.documentElement;
                        return [d.scrollWidth - d.clientWidth, h.scrollWidth - h.clientWidth]; }""")
                    self.assertEqual([max(0, v) for v in overflow], [0, 0], level)
                    small = ui.page.evaluate("""() => [...document.querySelectorAll('#person-dialog .story-row, #person-dialog .stories-all, #person-dialog .story-add, #story-back, #person-dialog .stories-retry, #person-dialog .story-chips > *, #person-dialog .story-byline .mini-card')]
                        .filter(e => e.getClientRects().length).map(e => e.getBoundingClientRect()).filter(r => r.width < 44 || r.height < 44).length""")
                    self.assertEqual(small, 0, level)
                if mobile:
                    self.assertTrue(ui.page.evaluate('document.getElementById("person-dialog").classList.contains("sheet-expanded")'))
                ui.close()
                self.ui = None

    def test_TC_STORY_032_09_keyboard_enter_escape_and_the_focus_back(self):
        ui = self.reader()
        section = self.open_person(ui, P5)
        section.locator('.story-row').first.focus()
        ui.page.keyboard.press('Tab')  # the second row, reached with the keyboard
        self.assertEqual(ui.page.evaluate('document.activeElement.dataset.storyId'), self.newest_ids(P5)[1])
        self.assertEqual(ui.page.evaluate('getComputedStyle(document.activeElement).outlineStyle'), 'solid')  # visible focus
        ui.page.keyboard.press('Enter')
        expect(ui.page.locator('#story-title')).to_be_focused()
        ui.page.keyboard.press('Tab')
        self.assertTrue(ui.page.evaluate('!!document.activeElement.closest("#person-dialog")'))
        ui.page.keyboard.press('Escape')  # one level back, the panel stays
        self.assertTrue(ui.dialog_open())
        self.assertEqual(ui.page.evaluate('document.activeElement.dataset.storyId'), self.newest_ids(P5)[1])
        section.locator('.stories-all').focus()
        ui.page.keyboard.press('Enter')  # the tab of the stories with the filter of the person (STORY-036), the panel closes
        self.assertFalse(ui.dialog_open())
        expect(ui.page.locator('#stories-tab-title')).to_be_focused()
        ui.page.keyboard.press('Escape')  # nothing is open: the tab stays
        expect(ui.page.locator('#stories-tab')).to_be_visible()

    def test_TC_STORY_032_09_escape_goes_back_once_even_if_the_browser_also_sends_cancel(self):
        """Review of 08.12.2026: a handled Escape followed by «cancel» (Safari/Firefox) must not close the panel as well."""
        ui = self.reader()
        section = self.open_person(ui, P5)
        section.locator('.story-row').first.click()
        expect(ui.page.locator('#story-title')).to_be_visible()
        ui.page.evaluate("""() => { const d = document.getElementById('person-dialog');
            d.dispatchEvent(new KeyboardEvent('keydown', {key: 'Escape', bubbles: true, cancelable: true}));
            window.__cancelPrevented = !d.dispatchEvent(new Event('cancel', {cancelable: true})); }""")  # not prevented would mean: the browser closes the panel
        self.assertTrue(ui.page.evaluate('window.__cancelPrevented'))
        self.assertTrue(ui.dialog_open())
        expect(ui.page.locator('#person-name')).to_be_visible()  # one level back (the story → Details), not two
        self.assertTrue(ui.page.evaluate("!document.getElementById('person-dialog').dispatchEvent(new Event('cancel', {cancelable: true}))"))
        self.assertTrue(ui.dialog_open())  # a «cancel» right after the handled Escape is swallowed
        ui.page.wait_for_timeout(200)
        ui.page.keyboard.press('Escape')  # a later Escape in Details closes as before
        self.assertFalse(ui.dialog_open())

    def test_TC_STORY_032_07_stories_404_while_the_flag_is_on_removes_the_section_and_keeps_the_focus(self):
        ui = self.reader()
        ui.allowed = ['404']
        ui.mock.api_fault = lambda path: (404, {'error': 'not_found'}) if path.startswith(PREFIX + '/stories') else None
        ui.open_details(P5)
        ui.page.wait_for_function('document.querySelectorAll("#person-details [data-stories-section]").length === 0')
        self.assertEqual(ui.page.locator('#person-details .story-add, #person-details .stories-error').count(), 0)
        expect(ui.page.locator('#person-details .life-section')).to_be_visible()
        # the answer of a section that had the focus (the retry button): the 404 comes after the error
        ui.page.click('#close-person')
        ui.mock.api_fault = lambda path: (503, {'error': 'unavailable'}) if path.startswith(PREFIX + '/stories') else None
        ui.allowed = ['404', '503']
        ui.open_details(P5)
        retry = self.section(ui).locator('.stories-retry')
        expect(retry).to_be_visible()
        retry.focus()
        ui.mock.api_fault = lambda path: (404, {'error': 'not_found'}) if path.startswith(PREFIX + '/stories') else None
        retry.click()
        ui.page.wait_for_function('document.querySelectorAll("#person-details [data-stories-section]").length === 0')
        self.assertTrue(ui.page.evaluate('!!document.activeElement.closest("#person-dialog")'))  # not lost to the page body
        expect(ui.page.locator('#person-name')).to_be_focused()

    def test_TC_STORY_032_07_a_corrupt_answer_is_an_error_with_retry_and_not_a_story(self):
        ui = self.reader()
        bad = [{'stories': 'x', 'nextCursor': None}, {'stories': [{'id': 'story_x', 'title': 'Zepsuta'}], 'nextCursor': None}, {'nextCursor': None}]
        for answer in bad:
            with self.subTest(answer=str(answer)[:40]):
                if ui.dialog_open():
                    ui.page.click('#close-person')
                ui.mock.api_fault = lambda path, answer=answer: (200, answer) if path.startswith(PREFIX + '/stories') else None
                ui.open_details(P5)
                section = self.section(ui)
                expect(section.locator('.stories-error')).to_be_visible()
                expect(section.locator('.stories-error p')).to_have_text('Nie udało się wczytać historii. Spróbuj ponownie.')
                self.assertEqual(section.locator('.story-row').count(), 0)
                ui.mock.api_fault = None
                section.locator('.stories-retry').click()
                expect(section.locator('.story-row')).to_have_count(3)

    def test_TC_STORY_032_07_a_participant_without_a_saved_name_is_not_corrupt(self):
        ui = self.reader()
        for story in ui.mock.stories.values():
            for participant in story['participants']:
                participant.pop('savedName', None)
        section = self.open_person(ui, P5)
        expect(section.locator('.story-row')).to_have_count(3)
        self.assertEqual(section.locator('.stories-error').count(), 0)
        section.locator('.stories-all').click()
        expect(ui.page.locator('#stories-tab .story-card')).to_have_count(5)
        self.assertEqual(ui.page.locator('#stories-tab .stories-error').count(), 0)

    def test_TC_STORY_032_07_a_faulty_cursor_does_not_repeat_a_story(self):
        ui = self.reader()
        every = sorted(ui.mock.stories.values(), key=lambda story: (story['createdAt'], story['id']), reverse=True)
        mine = [story for story in every if P5 in story['personIds']]
        page = {'stories': [ui.mock.story_view('u-member', story) for story in mine[:4]], 'nextCursor': mine[3]['id']}
        ui.mock.api_fault = lambda path: (200, page) if path.startswith(PREFIX + '/stories?') else None  # every page is the same
        section = self.open_person(ui, P5)
        section.locator('.stories-all').click()
        expect(ui.page.locator('#stories-tab .story-card')).to_have_count(4)
        self.assertEqual(len(set(ui.page.eval_on_selector_all('#stories-tab .story-card', 'els => els.map(e => e.dataset.storyId)'))), 4)

    def test_TC_STORY_032_08_a_late_answer_of_the_previous_person_or_after_sign_out_is_not_shown(self):
        ui = self.reader()
        hold = ui.mock.hold('api', f'people={P5}')
        ui.open_details(P5)
        expect(self.section(ui).locator('.story-skeleton')).to_have_count(3)
        ui.page.click('#close-person')
        section = self.open_person(ui, P3)  # another person while the first answer is late
        expect(section.locator('.story-row').first).to_be_visible()
        before = self.titles(ui)
        self.assertEqual(before, self.newest(P3))
        ui.mock.release(hold)
        ui.page.wait_for_timeout(400)
        self.assertEqual(self.titles(ui), before)  # the late answer of P5 changes nothing
        self.assertEqual(ui.page.locator('#person-details [data-stories-section]').count(), 1)
        for title in set(self.newest(P5)) - set(before):
            self.assertNotIn(title, ui.page.locator('#person-details').inner_text())
        # after the sign-out
        ui.page.click('#close-person')
        hold = ui.mock.hold('api', f'people={P5}')
        ui.open_details(P5)
        expect(self.section(ui).locator('.story-skeleton')).to_have_count(3)
        ui.page.evaluate("document.getElementById('family-sign-out').click()")  # the open panel covers the header
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0')
        ui.mock.release(hold)
        ui.page.wait_for_timeout(400)
        self.assertEqual(ui.page.locator('[data-stories-section], .story-row').count(), 0)
        self.assert_no_stories_left(ui)

    def test_TC_STORY_032_07_the_account_that_arrives_after_details_were_opened_adds_the_section(self):
        ui = self.family()
        ui.mock.stories_enabled = True
        hold = ui.mock.hold('api', PREFIX + '/me')
        ui.seed()
        ui.open()
        ui.wait_family()
        ui.open_details(P5)
        ui.page.wait_for_timeout(400)
        self.assertEqual(ui.page.locator('[data-stories-section]').count(), 0)  # /me is not known: no section, no request
        self.assertEqual(self.stories_requests(ui), [])
        ui.mock.release(hold)
        expect(self.section(ui)).to_be_visible()
        expect(self.section(ui).locator('.story-row')).to_have_count(3)
        self.assertEqual(self.titles(ui), self.newest(P5)[:3])
        self.assertEqual(len(self.stories_requests(ui)), 1)
        order = ui.page.eval_on_selector_all('#person-details > section', 'els => els.map(e => e.className)')
        self.assertLess(next(i for i, n in enumerate(order) if 'family-section' in n), next(i for i, n in enumerate(order) if 'stories-section' in n))
        self.assertLess(next(i for i, n in enumerate(order) if 'stories-section' in n), next(i for i, n in enumerate(order) if 'life-section' in n))

    def test_TC_STORY_032_09_a_long_name_in_the_back_button_wraps_at_every_width(self):
        for size in ({'width': 320, 'height': 700}, {'width': 390, 'height': 844}, {'width': 844, 'height': 390}, DESKTOP):
            with self.subTest(size=size):
                ui = self.family(viewport=size, mobile=size['width'] < 768)
                ui.mock.stories_enabled = True
                ui.mock.set_name(P5, 'Bartłomiej-Konstanty', 'Przybyszewski-Wierzbicki-Szczepańczyk')
                ui.seed()
                ui.open()
                ui.wait_family()
                ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
                section = self.open_person(ui, P5)
                for level in ('story',):
                    if level == 'story':
                        ui.page.locator('#person-details .story-row').first.click()
                        expect(ui.page.locator('#story-title')).to_be_visible()
                    metrics = ui.page.evaluate("""() => { const b = document.getElementById('story-back'), r = b.getBoundingClientRect(),
                        d = document.getElementById('person-dialog'), a = d.getBoundingClientRect(), css = getComputedStyle(b), name = b.querySelector('.story-back-name').getBoundingClientRect();
                        return {w: r.width, h: r.height, left: r.left - a.left, right: a.right - r.right, panel: d.scrollWidth - d.clientWidth,
                          page: document.documentElement.scrollWidth - document.documentElement.clientWidth, font: css.fontSize, padding: css.paddingLeft + ' ' + css.paddingTop,
                          lines: Math.round(name.height / parseFloat(css.lineHeight === 'normal' ? css.fontSize : css.lineHeight)), text: b.textContent}; }""")
                    self.assertGreaterEqual(metrics['w'], 44, level)
                    self.assertGreaterEqual(metrics['h'], 44, level)
                    self.assertGreaterEqual(metrics['left'], 0, level)
                    self.assertGreaterEqual(metrics['right'], 0, level)
                    self.assertLessEqual(metrics['panel'], 0, level)
                    self.assertLessEqual(metrics['page'], 0, level)
                    self.assertIn('Przybyszewski-Wierzbicki-Szczepańczyk', metrics['text'])
                    self.assertNotEqual(metrics['font'], '12px', level)  # the rule of the phone heading buttons does not shrink it
                    self.assertEqual(metrics['padding'], '4px 6px', level)
                    if size['width'] <= 390:
                        self.assertGreater(metrics['lines'], 1, level)  # the long name wraps
                ui.close()
                self.ui = None

    def newest_ids(self, person):
        return [STORY[title]['id'] for title in self.newest(person)]

    # Regression of STORY-030 (owner decision 08.12.2026): TC-STORY-030-04 step 2, 05, 06, 07 on the screens of the stories
    def test_TC_STORY_030_04_step_2_and_TC_STORY_031_01_step_2_unlinked_reads_and_sees_the_notice(self):
        ui = self.reader('member2', sign_in=True)
        self.assertEqual(ui.page.locator('dialog[open], .self-link-notice').count(), 0)  # no invitation after the sign-in
        section = self.open_person(ui, P5)
        self.assertEqual(self.titles(ui), self.newest(P5)[:3])
        notice = section.locator('.stories-write-slot .self-link-notice')
        expect(notice).to_have_count(1)
        expect(notice.locator('p')).to_have_text('Twoje konto nie jest jeszcze powiązane z kartą w drzewie. Wskaż siebie, aby pisać historie, komentować i dawać polubienia.')
        expect(notice.locator('button')).to_have_text('To ja — wybierz kartę')
        self.assertEqual(ui.page.locator('.story-add').count(), 0)
        story = self.open_story(ui, MENTIONS)
        expect(story.locator('.story-text')).to_contain_text('pojechała z')
        notice = story.locator('.story-reactions .self-link-notice')  # in the place of the like button and the comment form
        expect(notice).to_have_count(1)
        expect(notice.locator('button')).to_have_text('To ja — wybierz kartę')
        self.assertEqual(ui.page.locator('.self-link-notice').count(), 1)
        ui.page.click('#story-back')
        self.open_person(ui, P0)
        self.assertEqual(ui.page.locator('.self-link-notice').count(), 1)  # the empty state has no second notice
        self.assertEqual(ui.page.locator('.story-add').count(), 0)

    def test_TC_STORY_031_01_the_link_from_the_section_shows_the_add_button_at_once(self):
        ui = self.reader('member2')
        section = self.open_person(ui, P0)
        section.locator('.self-link-notice button').click()
        dialog = ui.page.locator('#self-link-dialog')
        dialog.locator('#self-link-query').fill('Michał')
        dialog.locator(f'.self-link-results .mini-card[data-person-id="{P0}"]').click()
        dialog.locator('[data-part="save"]').click()
        expect(dialog).to_have_count(0)
        expect(section.locator('.stories-head .story-add')).to_have_text(ADD_STORY)
        expect(section.locator('.stories-empty .story-add')).to_have_text(ADD_STORY)
        self.assertEqual(ui.page.locator('.self-link-notice').count(), 0)

    def test_TC_STORY_031_03_step_3_no_action_changes_or_removes_the_own_link(self):
        ui = self.reader()  # Y, linked with P5
        self.open_person(ui, P5)
        text = ui.page.inner_text('#person-dialog')
        story = self.open_story(ui, MENTIONS)
        text += ui.page.inner_text('#person-dialog')
        self.assertEqual(ui.page.locator('.self-link-notice, .self-link-open, #self-link-dialog').count(), 0)
        for word in ('To ja', 'powiązan', 'Odłącz', 'Zmień kartę'):
            self.assertNotIn(word, text)
        self.assertEqual(story.locator('.story-reactions button:not(.story-comments button):not(.story-like):not(.likers-btn)').count(), 0)  # no link action (the comments of STORY-037 and the likes of STORY-038 have their own buttons)

    def test_TC_STORY_030_05_the_author_mini_card_in_the_full_story(self):
        ui = self.reader(sign_in=True)
        ui.allowed = []
        self.open_person(ui, P5)
        story = self.open_story(ui, MENTIONS)
        card = story.locator('.story-byline .mini-card')
        expect(card.locator('.mini-card-name')).to_have_text('Anna Testowa')
        expect(card.locator('.mini-card-avatar img')).to_have_count(1)  # the portrait of Cloud Storage
        storage = [item for item in ui.mock.requests('storage') if '/o/' in item['url']]
        self.assertTrue(storage)
        self.assertTrue(all(item['headers']['authorization'].startswith('Firebase token-u-member') for item in storage))
        self.assertTrue(card.evaluate('e => getComputedStyle(e).getPropertyValue("--mini-band") !== ""'))
        html = ui.page.evaluate('document.getElementById("person-dialog").outerHTML')
        for secret in ('u-member', 'member@example.test'):
            self.assertNotIn(secret, html)
        for lang in ('ru', 'en', 'uk', 'pl'):
            ui.page.select_option('#person-language-select', lang)
            ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')
            ui.page.wait_for_timeout(200)
            expect(story.locator('.story-byline .mini-card-name')).to_have_text(self.card_name(ui, P5))
            self.assertEqual(story.locator('.story-byline .mini-card').get_attribute('aria-label'),
                             LOCALES[lang]['Otwórz: {value}'].replace('{value}', self.card_name(ui, P5) + ', ' + story.locator('.mini-card-years').first.text_content()))
        story.locator('.story-byline .mini-card').click()
        expect(ui.page.locator('#person-name')).to_have_text('Anna Testowa')
        self.assertEqual(ui.selected(), [P5])

    def test_TC_STORY_030_06_the_author_follows_the_current_link(self):
        ui = self.reader()
        self.open_person(ui, P3)
        story = self.open_story(ui, 'Maria: przepis')
        expect(story.locator('.story-byline .mini-card')).to_have_attribute('data-person-id', P5)
        ui.mock.links['u-member'] = SIBLING  # the admin moves the link X → P2
        ui.page.click('#close-person')
        self.open_person(ui, P3)
        expect(self.section(ui).locator('.story-row', has=ui.page.locator('.story-row-title', has_text='Maria: przepis')).locator('.story-row-author')).to_have_text('Piotr Testowy')
        story = self.open_story(ui, 'Maria: przepis')
        expect(story.locator('.story-byline .mini-card')).to_have_attribute('data-person-id', SIBLING)
        self.assertEqual(ui.page.locator(f'.story-byline .mini-card[data-person-id="{P5}"]').count(), 0)

    def test_TC_STORY_030_07_an_author_without_a_card_is_a_family_member_in_every_language(self):
        ui = self.reader()
        self.open_person(ui, P5)
        for title in ('Anna: czwarta historia', 'Anna: trzecia historia'):  # u-gone: the card left the tree; member2: no link
            for lang in ('ru', 'en', 'uk', 'pl'):
                ui.page.select_option('#person-language-select', lang)
                ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')
                ui.page.wait_for_timeout(150)
                if not ui.page.locator('.story-full').count():
                    self.open_story(ui, title)
                byline = ui.page.locator('.story-full .story-byline')
                expect(byline.locator('.mini-member')).to_have_text(LOCALES[lang]['Członek rodziny'])
                self.assertEqual(byline.locator('.mini-card, img, a, button').count(), 0)
                self.assertEqual(byline.locator('.mini-member').evaluate('e => getComputedStyle(e).color'), self.muted(ui))
                expect(byline.locator('.story-date')).to_be_visible()
            ui.page.click('#story-back')
        ui.mock.links.pop('u-member')  # the admin removes the link of X: the stories of X stay, signed «Członek rodziny»
        self.open_person(ui, P5)
        story = self.open_story(ui, MENTIONS)
        expect(story.locator('.story-byline .mini-member')).to_have_text('Członek rodziny')
        expect(story.locator('.story-text')).to_contain_text('nad jezioro')


class LanguageInAddress(FamilyCase):
    """STORY-043: ?lang= of the address (web/language-url.js). The guest view of the reduced snapshot (STORY-040) is the guest;
    the older guest page (classic) has the header selects. Synthetic data only. Real devices and Safari: not performed."""
    LANGS = ('pl', 'ru', 'en', 'uk')
    ROOT_FIRST = {'pl': 'Zofia', 'ru': 'Софья', 'en': 'Sophie', 'uk': 'Софія'}
    VIEWPORTS = ((DESKTOP, False), (PHONE, True))

    def make(self, saved=None, classic=False, viewport=DESKTOP, mobile=False, base=None, init=None):
        ui = self.family(classic=classic, viewport=viewport, mobile=mobile, **({'base': base} if base else {}))
        if saved:  # a choice saved before: seeded once, so a reload keeps what the page saved meanwhile
            ui.context.add_init_script(f'if (localStorage.getItem("genealogy-language") === null) localStorage.setItem("genealogy-language", "{saved}")')
        if init:
            ui.context.add_init_script(init)
        return ui

    def goto(self, ui, query='', classic=False):
        """Open the page at `query` (a string appended to the site address) and wait until the cards are drawn."""
        ui.page.goto(ui.base + query)
        if classic:
            ui.page.wait_for_selector('.person-node')
        else:
            ui.page.wait_for_selector('.guest-card')
            ui.page.wait_for_function('document.querySelectorAll(".gc-skeleton").length === 0')
        ui.page.wait_for_function('window.GENEALOGY?.cardsLanguage')
        ui.page.wait_for_timeout(250)
        return ui

    def state(self, ui):
        return ui.page.evaluate("""() => ({lang: document.documentElement.lang, title: document.title, cards: window.GENEALOGY.cardsLanguage,
            i18n: window.GenealogyI18n.language, search: location.search, hash: location.hash, saved: localStorage.getItem('genealogy-language'),
            keys: Object.keys(localStorage), selects: ['guest-language', 'language-select', 'person-language-select'].map(id => document.getElementById(id)?.value),
            label: document.querySelector('.guest-card .gc-first, .person-node .node-name')?.textContent})""")

    def cards_requests(self, ui):
        return [re.search(r'people\.(\w+)\.json', url).group(1) for url in ui.requests if re.search(r'data/view/people\.\w+\.json', url)]

    def shown(self, ui, lang, search=None):
        s = self.state(ui)
        self.assertEqual((s['lang'], s['cards'], s['i18n'], s['selects'][0], s['selects'][1], s['selects'][2]), (lang,) * 6, s)
        self.assertTrue(s['title'].startswith(LOCALES[lang]['Moje drzewo genealogiczne']), s['title'])
        self.assertEqual(s['search'], search or f'?lang={lang}')
        return s

    def mobile_select(self, ui, mobile, lang):
        if mobile:
            ui.page.click('#open-mobile-menu')
        ui.page.select_option('#language-select', lang)
        if mobile:
            ui.page.click('#close-mobile-menu')
        ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')

    def test_TC_STORY_043_01_the_language_of_the_address_is_shown_and_the_first_cards_are_in_it(self):
        for viewport, mobile in self.VIEWPORTS:
            for lang in self.LANGS:
                other = self.LANGS[(self.LANGS.index(lang) + 1) % 4]
                for saved in (None, other):
                    with self.subTest(width=viewport['width'], lang=lang, saved=saved):
                        ui = self.goto(self.make(saved, viewport=viewport, mobile=mobile), f'?lang={lang}')
                        s = self.shown(ui, lang)
                        self.assertEqual(s['saved'], lang)  # a valid ?lang= is saved as the new choice
                        self.assertEqual(self.cards_requests(ui)[:1], [lang])  # the first request is already the language of the address
                        self.assertEqual(set(self.cards_requests(ui)), {lang})  # no Polish cards first
                        self.goto(ui, '')  # step 5: reload without the parameter keeps it
                        self.shown(ui, lang)
                        ui.close()
                        self.ui = None
        for viewport, mobile in self.VIEWPORTS:
            with self.subTest(width=viewport['width'], case='nothing saved'):
                ui = self.goto(self.make(viewport=viewport, mobile=mobile), '')
                s = self.shown(ui, 'pl')
                self.assertEqual(s['keys'], [])  # the default is not saved
                ui.close()
                self.ui = None
            with self.subTest(width=viewport['width'], case='saved ru'):
                ui = self.goto(self.make('ru', viewport=viewport, mobile=mobile), '')
                s = self.shown(ui, 'ru')
                self.assertEqual(s['saved'], 'ru')
                self.assertEqual(self.cards_requests(ui), ['ru'])
                ui.close()
                self.ui = None

    def test_TC_STORY_043_01_the_names_follow_the_address(self):
        for lang in self.LANGS:
            ui = self.goto(self.make(), f'?lang={lang}')
            self.assertEqual(ui.page.locator(f'.guest-card[data-person="{ROOT_ID}"] .gc-first').text_content(), self.ROOT_FIRST[lang])
            ui.close()
            self.ui = None
            ui = self.goto(self.make(classic=True), f'?lang={lang}', classic=True)
            self.assertEqual(ui.card(ROOT_ID).locator('.node-name').first.text_content(), self.ROOT_FIRST[lang])
            ui.open_details(GRANDFATHER_NO_DATES)
            self.assertEqual(ui.page.input_value('#person-language-select'), lang)
            self.assertEqual(ui.page.input_value('#language-select'), lang)
            self.assertEqual(ui.page.locator('#fit-tree').text_content(), LOCALES[lang]['Całe drzewo'])
            ui.close()
            self.ui = None

    def test_TC_STORY_043_02_anything_but_the_four_values_falls_back_and_the_address_is_clean(self):
        long_value = 'x' * 300
        cases = [('EN', ''), ('en-GB', ''), ('en%20', ''), ('', ''), ('en&lang=ru', ''), ('en&lang=en', ''),
                 ('%3Cscript%3Ealert(1)%3C%2Fscript%3E', ''), ('../x', ''), ('%00', ''), ('%22onerror%3D', ''), (long_value, ''), ('xx', '')]
        markers = ['alert(1)', 'onerror', '../x', long_value, 'en-GB', '%00']
        for viewport, mobile in self.VIEWPORTS:
            for saved in ('ru', None):
                for value, _ in cases:
                    with self.subTest(width=viewport['width'], saved=saved, value=value[:20]):
                        ui = self.goto(self.make(saved, viewport=viewport, mobile=mobile), f'?lang={value}')
                        shown = saved or 'pl'
                        s = self.shown(ui, shown)
                        self.assertEqual(s['saved'], saved)  # a fallback is not saved
                        html = ui.page.evaluate('document.documentElement.outerHTML')
                        for marker in markers:
                            self.assertNotIn(marker, html)
                        self.assertEqual(ui.page.evaluate('window.__xss === undefined'), True)
                        self.assertTrue(all(marker not in url for url in ui.requests[1:] for marker in markers), ui.requests)
                        self.assertEqual(self.cards_requests(ui), [shown])
                        ui.close()
                        self.ui = None
        # the other parameters and the hash are kept; lang[] is another name
        for query, expected in (('?lang=xx&a=1#stories?people=ID1', ('?lang=pl&a=1', '#stories?people=ID1')),
                                ('?lang[]=en', ('?lang[]=en&lang=pl', '')), ('?lang=en&lang=ru', ('?lang=pl', '')),
                                ('?lang=en&lang=en', ('?lang=pl', '')), ('?a=b%20c&lang=pl&z=1', ('?a=b%20c&lang=pl&z=1', ''))):
            with self.subTest(query=query):
                ui = self.goto(self.make(), query)
                s = self.state(ui)
                self.assertEqual((s['search'], s['hash']), expected)
                self.assertEqual(s['lang'], 'pl')
                ui.close()
                self.ui = None

    def test_TC_STORY_043_03_a_change_rewrites_the_address_without_a_reload_a_new_entry_or_a_request(self):
        start = '?lang=pl&x=1#stories?people=person_0001,person_0002'
        for viewport, mobile in self.VIEWPORTS:
            for how in ('guest-language', 'language-select', 'person-language-select'):
                with self.subTest(width=viewport['width'], select=how):
                    classic = how != 'guest-language'
                    ui = self.make(classic=classic, viewport=viewport, mobile=mobile, base=URL_FAMILY_V3 if classic else None)
                    self.goto(ui, start, classic=classic)
                    if how == 'person-language-select':
                        ui.open_details(GRANDFATHER_NO_DATES)
                    ui.page.evaluate('window.__marker = 42')
                    before = {'length': ui.page.evaluate('history.length'), 'head': ui.page.evaluate('[...document.head.children].map(e => e.outerHTML)'),
                              'requests': len(ui.requests)}
                    for lang in ('en', 'uk', 'pl'):
                        if how == 'language-select' and mobile:
                            ui.page.click('#open-mobile-menu')
                        ui.page.select_option(f'#{how}', lang)
                        if how == 'language-select' and mobile:
                            ui.page.click('#close-mobile-menu')
                        ui.page.wait_for_function(f'window.GenealogyI18n.language === "{lang}" && window.GENEALOGY.cardsLanguage === "{lang}"')
                        s = self.state(ui)
                        self.assertEqual((s['search'], s['hash']), (f'?lang={lang}&x=1', '#stories?people=person_0001,person_0002'))
                        self.assertEqual((s['lang'], s['cards']), (lang, lang))
                        self.assertEqual(s['saved'], lang)
                        self.assertEqual(ui.page.evaluate('history.length'), before['length'])
                        self.assertEqual(ui.page.evaluate('window.__marker'), 42)  # no reload
                        self.assertEqual(ui.page.evaluate('[...document.head.children].map(e => e.outerHTML)').__len__(), len(before['head']))
                        self.assertEqual(ui.page.locator('link[hreflang], link[rel=canonical], meta[name=description]').count(), 0)
                        if how != 'person-language-select':
                            self.assertTrue(s['title'].startswith(LOCALES[lang]['Moje drzewo genealogiczne']), s['title'])
                    new = [url for url in ui.requests[before['requests']:]]
                    self.assertTrue(all(re.search(r'data/view/(people\.\w+\.json|details/\w+/\w+\.json)$', url) for url in new), new)
                    self.assertEqual(ui.foreign(), [])
                    self.assertEqual(ui.mock.log, [])
                    ui.close()
                    self.ui = None

    def test_TC_STORY_043_03_the_stories_tab_and_its_filter_work_after_a_change_and_a_reload(self):
        ui = self.family()
        ui.mock.stories_enabled = True
        ui.seed()
        ui.page.goto(ui.base + f'?lang=pl#stories?people={P5}')
        ui.wait_family()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        tab = ui.page.locator('#stories-tab')
        expect(tab).to_be_visible()
        expect(tab.locator('.filter-chip')).to_have_count(1)
        ui.page.evaluate('window.__marker = 7')
        self.assertEqual(ui.page.evaluate('[location.search, location.hash]'), [f'?lang=pl', f'#stories?people={P5}'])
        ui.page.select_option('#language-select', 'en')
        ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "en"')
        self.assertEqual(ui.page.evaluate('[location.search, location.hash, window.__marker]'), ['?lang=en', f'#stories?people={P5}', 7])
        expect(tab).to_be_visible()
        expect(tab.locator('.filter-chip')).to_have_count(1)
        expect(tab.locator('.story-card')).to_have_count(5)
        ui.page.reload()
        ui.wait_family()
        expect(ui.page.locator('#stories-tab')).to_be_visible()
        expect(ui.page.locator('#stories-tab .filter-chip')).to_have_count(1)
        self.assertEqual(ui.page.evaluate('[location.search, location.hash, GenealogyI18n.language]'), ['?lang=en', f'#stories?people={P5}', 'en'])

    def test_TC_STORY_043_04_back_and_forward_after_a_language_change_keep_the_address_and_the_language_in_step(self):
        for viewport, mobile in self.VIEWPORTS:
            with self.subTest(width=viewport['width']):
                ui = self.family(viewport=viewport, mobile=mobile)
                ui.mock.stories_enabled = True
                ui.seed()
                ui.page.goto(ui.base + '?lang=pl')
                ui.wait_family()
                ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
                entries = ui.page.evaluate('history.length')
                if mobile:  # the tree, then the tab (the app pushes `?lang=pl#stories`), then the language is changed
                    ui.page.click('#open-mobile-menu')
                    ui.page.click('#menu-view-switch [data-view="stories"]')
                else:
                    ui.page.click('#view-switch [data-view="stories"]')
                expect(ui.page.locator('#stories-tab')).to_be_visible()
                self.assertEqual(ui.page.evaluate('[location.search, location.hash, history.length]'), ['?lang=pl', '#stories', entries + 1])
                self.mobile_select(ui, mobile, 'en')
                self.assertEqual(ui.page.evaluate('[location.search, location.hash, history.length]'), ['?lang=en', '#stories', entries + 1])
                ui.page.go_back()
                ui.page.wait_for_function('!document.body.classList.contains("view-stories")')
                self.assertEqual(ui.page.evaluate('[location.search, location.hash, GenealogyI18n.language, document.documentElement.lang]'), ['?lang=en', '', 'en', 'en'])
                ui.page.go_forward()
                expect(ui.page.locator('#stories-tab')).to_be_visible()
                self.assertEqual(ui.page.evaluate('[location.search, location.hash, GenealogyI18n.language, history.length]'), ['?lang=en', '#stories', 'en', entries + 1])
                ui.page.reload()  # the copied address and the reload agree with the page
                ui.wait_family()
                self.assertEqual(ui.page.evaluate('[location.search, GenealogyI18n.language, localStorage.getItem("genealogy-language")]'), ['?lang=en', 'en', 'en'])
                ui.close()
                self.ui = None

    def test_TC_STORY_043_04_a_copied_address_opens_in_the_same_language_in_a_clean_profile(self):
        for viewport, mobile in self.VIEWPORTS:
            with self.subTest(width=viewport['width']):
                a = self.goto(self.make('ru', viewport=viewport, mobile=mobile), '?lang=pl')
                a.page.select_option('#guest-language', 'en')
                a.page.wait_for_function('window.GENEALOGY.cardsLanguage === "en"')
                href = a.page.evaluate('location.href')
                self.assertTrue(href.endswith('?lang=en'), href)
                a.close()
                self.ui = None
                b = self.make(viewport=viewport, mobile=mobile)
                b.page.goto(href)
                b.page.wait_for_selector('.guest-card')
                b.page.wait_for_function('window.GENEALOGY?.cardsLanguage')
                s = self.shown(b, 'en')
                self.assertEqual(s['saved'], 'en')
                entries = b.page.evaluate('history.length')  # the language logic adds none
                b.page.reload()
                b.page.wait_for_selector('.guest-card')
                b.page.wait_for_function('window.GENEALOGY?.cardsLanguage')
                self.shown(b, 'en')
                for step in ('location.hash = "#stories"', 'history.back()', 'history.forward()', 'history.back()'):
                    b.page.evaluate(step)
                    b.page.wait_for_timeout(250)
                    s = self.state(b)
                    self.assertEqual((s['search'], s['lang'], s['i18n']), ('?lang=en', 'en', 'en'), step)
                self.assertEqual(b.page.evaluate('history.length'), entries + 1)  # only the one entry of the hash step
                b.close()
                self.ui = None

    def test_TC_STORY_043_05_a_guest_makes_no_request_because_of_the_address_and_a_blocked_history_is_harmless(self):
        for viewport, mobile in self.VIEWPORTS:
            for blocked in (False, True):
                with self.subTest(width=viewport['width'], blocked=blocked):
                    init = 'history.replaceState = function () { throw new Error("blocked"); };' if blocked else None
                    ui = self.make(viewport=viewport, mobile=mobile, init=init)
                    for lang in ('en', 'ru'):
                        ui.requests.clear()
                        self.goto(ui, f'?lang={lang}')
                        ui.page.wait_for_timeout(3000)
                        self.assertEqual(ui.foreign(), [])
                        self.assertEqual(ui.mock.log, [])
                        self.assertFalse([url for url in ui.requests if PRELOAD.search(url)], ui.requests)
                        self.assertEqual(set(self.cards_requests(ui)), {lang})
                        self.shown(ui, lang)
                    ui.page.select_option('#guest-language', 'uk')
                    ui.page.wait_for_function('window.GenealogyI18n.language === "uk" && window.GENEALOGY.cardsLanguage === "uk"')
                    self.assertEqual(ui.page.input_value('#guest-language'), 'uk')
                    self.assertEqual(ui.page.evaluate('document.documentElement.lang'), 'uk')
                    self.assertEqual(ui.foreign(), [])
                    self.assertEqual(ui.mock.log, [])
                    self.assertFalse([url for url in ui.requests if PRELOAD.search(url)], ui.requests)
                    self.goto(ui, '?lang=uk')
                    self.shown(ui, 'uk')
                    ui.close()
                    self.ui = None

    def test_TC_STORY_043_05_blocked_history_without_a_query_still_keeps_the_choice(self):
        ui = self.make(init='history.replaceState = function () { throw new Error("blocked"); };')
        self.goto(ui, '')
        self.assertEqual(self.state(ui)['search'], '')
        ui.page.select_option('#guest-language', 'ru')
        ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "ru"')
        self.assertEqual(ui.page.evaluate('[document.documentElement.lang, localStorage.getItem("genealogy-language")]'), ['ru', 'ru'])

    def test_TC_STORY_043_05_the_sign_in_starts_only_after_the_intent_and_the_click(self):
        ui = self.goto(self.make(), '?lang=en')
        ui.page.wait_for_timeout(1500)
        self.assertFalse([url for url in ui.requests if PRELOAD.search(url)], ui.requests)
        ui.sign_in('member', '#guest-sign-in')
        ui.wait_family()
        self.assertTrue([url for url in ui.requests if PRELOAD.search(url)])

    def test_TC_STORY_043_06_the_family_mode_keeps_the_language_through_sign_in_change_reload_and_sign_out(self):
        for viewport, mobile in self.VIEWPORTS:
            with self.subTest(width=viewport['width']):
                ui = self.make(viewport=viewport, mobile=mobile)
                self.goto(ui, '?lang=ru')
                ui.sign_in('member', '#guest-sign-in')
                ui.wait_family()
                s = self.shown(ui, 'ru')
                self.assertEqual(ui.page.evaluate('GenealogyI18n.language'), 'ru')
                self.mobile_select(ui, mobile, 'en')
                self.assertEqual(ui.page.evaluate('location.search'), '?lang=en')
                ui.page.reload()
                ui.wait_family()
                self.shown(ui, 'en')
                if mobile:
                    ui.page.click('#open-mobile-menu')
                ui.page.click('#family-sign-out')
                ui.page.wait_for_selector('.guest-card')
                ui.page.wait_for_function('!document.body.classList.contains("family-mode") && window.GENEALOGY?.cardsLanguage === "en"')
                self.shown(ui, 'en')
                self.assertEqual(ui.page.evaluate('document.documentElement.lang'), 'en')
                ui.close()
                self.ui = None
                # step 5: an invalid value falls back to the saved choice and the address stays so after the sign-in
                ui = self.make('en', viewport=viewport, mobile=mobile)
                self.goto(ui, '?lang=xx')
                self.shown(ui, 'en')
                ui.sign_in('member', '#guest-sign-in')
                ui.wait_family()
                self.shown(ui, 'en')
                ui.close()
                self.ui = None

    def test_TC_STORY_043_06_the_address_causes_no_extra_api_call(self):
        logs = []
        for query, saved in (('?lang=ru', None), ('?x=1', 'ru')):
            ui = self.make(saved)
            self.goto(ui, query)
            ui.sign_in('member', '#guest-sign-in')
            ui.wait_family()
            ui.page.wait_for_timeout(500)
            logs.append([(item['method'], item['url']) for item in ui.mock.log if item['kind'] != 'sdk'])
            ui.close()
            self.ui = None
        self.assertEqual(logs[0], logs[1])
        self.assertTrue(logs[0])


class OlderSnapshotFormat(unittest.TestCase):
    """STORY-021 (criterion 8): a site without data/view (format v2) still opens, with its portraits at once."""

    def test_site_without_guest_snapshot_uses_the_legacy_files(self):
        ui = Page(base=URL_LEGACY)
        try:
            requests = []
            ui.page.on('request', lambda request: requests.append(request.url))
            ui.open()
            self.assertEqual(ui.page.locator('.person-node').count(), 12)
            expect(ui.card(ROOT_ID).locator('img.node-photo')).to_have_count(1)
            self.assertEqual(ui.page.locator('.node-skeleton').count(), 0)
            self.assertTrue(any(url.endswith('data/tree.json') for url in requests))
            self.assertFalse(ui.page.evaluate('!!window.GENEALOGY.viewData'))
            ui.open_details(ROOT_ID)
            expect(ui.page.locator('#person-details .notes')).to_be_visible()
            self.assertEqual(ui.errors, [])
        finally:
            ui.close()


if __name__ == '__main__':
    unittest.main(verbosity=2)
