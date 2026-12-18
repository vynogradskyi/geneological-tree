"""Browser tests of the tab «Rodzinne historie» with the filter by people (STORY-036): the switch, the cards, the filter, the address,
adding a story from the tab, the guest, sign-out and a lost right, loading and errors, languages, sizes and the keyboard (synthetic data only).

Run: python3 tests/test_stories_tab_e2e.py [-k name]. The page, the mock API and the accounts are those of tests/test_e2e.py (FamilyCase,
FamilyPage); the stories are tests/fixtures/stories/tab.json (32 stories, P1..P5 = person_0001..person_0005, patterns of 1 to 5 people).
Manual (not run here): M-STORY-036-01 the floating button on iOS Safari (safe area, the last card), M-STORY-036-02 the keyboard visually
(focus rings, the order of Tab) on desktop browsers.
"""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_mock
import test_e2e
from flaky_retry import retry_once
from playwright.sync_api import expect

ROOT = Path(__file__).resolve().parents[1]
PREFIX = family_mock.PREFIX
LOCALES = {lang: json.loads((ROOT / 'locales' / f'{lang}.json').read_text(encoding='utf-8')) for lang in ('pl', 'ru', 'en', 'uk')}
STORIES = family_mock.TAB_STORIES
P1, P2, P3, P4, P5 = 'person_0001', 'person_0002', 'person_0003', 'person_0004', 'person_0005'
NAMES = {P1: 'Zofia', P2: 'ApiOjciec', P3: 'Anna', P4: 'Piotr', P5: 'Maria'}  # the first names (a unique query each; the API calls person_0002 «ApiOjciec Testowy»)
GONE, OUTSIDE = 'person_0099', 'person_0006'  # a person who left the tree (in one story); a person in no story (Stanisław Łódzki)
ME = P3  # the card of the account `member`
SIZES = [({'width': 320, 'height': 700}, True), ({'width': 390, 'height': 844}, True), ({'width': 430, 'height': 932}, True),
         ({'width': 844, 'height': 390}, True), (test_e2e.DESKTOP, False)]
EMPTY_RU = 'Семейных историй пока нет. Расскажите первую — её увидит вся семья.'
CARDS = '#stories-tab .story-card'


def setUpModule():
    test_e2e.setUpModule()


def tearDownModule():
    test_e2e.tearDownModule()


def newest(stories, *people):
    """The titles of the stories that have every one of `people`, newest first (as the tab shows them)."""
    found = [story for story in stories if all(person in story['personIds'] for person in people)]
    return [story['title'] for story in sorted(found, key=lambda story: (story['createdAt'], story['id']), reverse=True)]


def plural(lang, count):
    """The plural category of Intl.PluralRules for whole numbers."""
    if lang == 'en':
        return 'one' if count == 1 else 'other'
    if lang == 'pl':
        if count == 1:
            return 'one'
        return 'few' if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14) else 'many'
    if count % 10 == 1 and count % 100 != 11:
        return 'one'
    return 'few' if count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14) else 'many'


def count_text(lang, count):
    return f"{count} {LOCALES[lang][f'story.{plural(lang, count)}']}"


class Tab(test_e2e.FamilyCase):
    """Helpers: the family mode with the stories on, the switch, the filter and the cards of the tab."""

    def reader(self, stories=32, account='member', lang=None, path='', enabled=True, viewport=test_e2e.DESKTOP, mobile=False, **kwargs):
        ui = self.family(viewport=viewport, mobile=mobile, **kwargs)
        ui.mock.stories_enabled = enabled
        ui.mock.load_stories(STORIES[:stories])
        ui.seed(account)
        if lang:
            ui.page.evaluate('lang => localStorage.setItem("genealogy-language", lang)', lang)
        if path:
            ui.page.goto(ui.base + path)  # the tree is hidden when the address opens the tab: no card to wait for
        else:
            ui.open()
        ui.wait_family()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        return ui

    def phone(self, ui):
        return ui.page.evaluate('document.body.classList.contains("mobile-view")')

    def go(self, ui, view='stories'):
        """The switch of the toolbar (desktop) or of the menu (phone)."""
        if self.phone(ui):
            ui.page.click('#open-mobile-menu')
            ui.page.click(f'#menu-view-switch button[data-view="{view}"]')
            expect(ui.page.locator('#mobile-menu')).not_to_be_visible()
        else:
            ui.page.click(f'#view-switch button[data-view="{view}"]')
        if view == 'stories':
            expect(ui.page.locator('#stories-tab')).to_be_visible()
            ui.page.wait_for_function('!document.querySelector("#stories-tab .stories-tab-body").hasAttribute("aria-busy")')
        else:
            expect(ui.page.locator('#viewport')).to_be_visible()

    def tab_state(self, ui):
        return ui.page.evaluate('({transform: document.getElementById("world").style.transform, selected: [...document.querySelectorAll(".person-node.selected")].map(e => e.dataset.person), '
                                'zoom: document.getElementById("zoom-label").textContent})')

    def titles(self, ui):
        return ui.page.eval_on_selector_all(f'{CARDS} .story-row-title', 'els => els.map(e => e.textContent)')

    def chips(self, ui):
        return ui.page.eval_on_selector_all('#stories-tab .filter-chip', 'els => els.map(e => e.dataset.personId)')

    def pick(self, ui, person, query=None):
        field = ui.page.locator('#stories-tab .stories-filter-input')
        field.fill(query or NAMES[person])
        option = ui.page.locator(f'#stories-tab .stories-suggestion .mini-card[data-person-id="{person}"]')
        expect(option).to_be_visible()
        option.click()
        expect(ui.page.locator(f'#stories-tab .filter-chip[data-person-id="{person}"]')).to_have_count(1)

    def count(self, ui):
        return ui.page.locator('#stories-tab .stories-count').text_content()

    def hash(self, ui):
        return ui.page.evaluate('location.hash')

    def requests(self, ui):
        return [item for item in ui.mock.requests('api', PREFIX + '/stories') if item['method'] == 'GET' and '/comments' not in item['url'] and not item['url'].split('?')[0].endswith(('/likes', '/like'))]

    def no_overflow(self, ui):
        return ui.page.evaluate("""() => { const s = document.querySelector('#stories-tab .stories-scroll'), h = document.documentElement;
            return [Math.max(0, h.scrollWidth - h.clientWidth), s ? Math.max(0, s.scrollWidth - s.clientWidth) : 0, Math.max(0, document.body.scrollWidth - document.body.clientWidth)]; }""")

    def assert_nothing_of_stories_left(self, ui):
        text = ui.page.evaluate("""async () => document.documentElement.outerHTML + JSON.stringify(window.GENEALOGY) + JSON.stringify({...localStorage})
            + JSON.stringify({...sessionStorage}) + JSON.stringify(await caches.keys())""")
        for marker in ('Opowieść ', 'tabStory', 'story-card', 'id="stories-tab"', 'familyTree/story@1', 'story-chip', 'filter-chip', 'stories-filter'):
            self.assertNotIn(marker, text, marker)
        state = ui.storage_state()
        self.assertEqual([key for key in state['local'] if key.startswith('familyTree.storyDraft')], [])
        self.assertEqual((state['session'], state['indexed'], state['caches']), ([], 0, []))
        self.assertEqual(ui.page.locator('#view-switch, #menu-view-switch, #stories-tab, .story-card, .view-stories').count(), 0)
        self.assertFalse(ui.page.evaluate('document.body.classList.contains("view-stories")'))
        expect(ui.page.locator('#mobile-tab-title')).to_be_hidden()


class Switch(Tab):
    # TC-STORY-036-01 (criteria 1, 2)
    def test_TC_STORY_036_01_desktop_switch_in_the_toolbar_hides_search_and_zoom_and_keeps_the_tree(self):
        ui = self.reader()
        ui.fit()
        ui.tap_card(ME)
        ui.page.click('#zoom-in')
        ui.page.mouse.move(640, 420)
        ui.page.mouse.wheel(90, 60)
        ui.page.wait_for_timeout(150)
        before = self.tab_state(ui)
        self.assertEqual(before['selected'], [ME])
        header = ui.page.evaluate('document.querySelector(".page-header").getBoundingClientRect().height')
        switch = ui.page.locator('.toolbar #view-switch')
        expect(switch).to_be_visible()
        expect(switch.locator('button')).to_have_text(['Drzewo', 'Rodzinne historie'])
        expect(switch.locator('[aria-current]')).to_have_text('Drzewo')
        expect(ui.page.locator('#person-search')).to_be_visible()
        expect(ui.page.locator('#stories-tab')).to_have_count(0)
        self.go(ui)
        selected = switch.locator('[aria-current]')
        expect(selected).to_have_text('Rodzinne historie')
        ui.page.wait_for_timeout(300)  # the buttons fade their ground
        style = selected.evaluate("e => { const s = getComputedStyle(e); return [s.backgroundColor, s.fontWeight, s.borderTopWidth, s.borderTopStyle, s.borderTopColor]; }")
        self.assertEqual(style[0], 'rgb(255, 255, 255)')  # the white ground
        self.assertGreaterEqual(int(style[1]), 700)  # bold
        self.assertEqual(style[2:4], ['1px', 'solid'])  # a border
        self.assertNotEqual(style[4], 'rgba(0, 0, 0, 0)')
        other = switch.locator('button:not([aria-current])').evaluate("e => [getComputedStyle(e).backgroundColor, getComputedStyle(e).fontWeight]")
        self.assertNotEqual(other[0], 'rgb(255, 255, 255)')
        self.assertLess(int(other[1]), 700)
        for hidden in ('#person-search', '#zoom-in', '#zoom-out', '#fit-tree', '#go-root', '#viewport'):
            expect(ui.page.locator(hidden)).to_be_hidden()
        self.assertEqual(ui.page.evaluate('document.querySelector(".page-header").getBoundingClientRect().height'), header)
        ui.page.mouse.wheel(0, 300)  # the wheel over the tab scrolls the tab, never the tree
        self.assertEqual(self.tab_state(ui), before)
        self.go(ui, 'tree')
        self.assertEqual(self.tab_state(ui), before)  # the transform, the scale and the selected person are as they were
        expect(ui.page.locator('#stories-tab')).to_have_count(0)
        expect(ui.page.locator('#person-search')).to_be_visible()
        self.assertEqual(ui.page.locator('.person-node.selected').count(), 1)

    def test_TC_STORY_036_01_phone_menu_item_first_second_header_line_and_the_same_height(self):
        ui = self.reader(viewport=test_e2e.PHONE, mobile=True)
        ui.fit()
        ui.tap_card(ME)
        before = self.tab_state(ui)
        header = ui.page.evaluate('document.querySelector(".page-header").getBoundingClientRect().height')
        self.assertEqual(header, 56)  # 56 px and no safe area in the test browser
        root_line = ui.page.locator('#mobile-root-name').text_content()
        ui.page.click('#open-mobile-menu')
        first = ui.page.evaluate('document.querySelector("#mobile-menu .mobile-menu-body").firstElementChild.id')
        self.assertEqual(first, 'menu-view-switch')  # the first item of the menu
        expect(ui.page.locator('#menu-view-switch button')).to_have_text(['Drzewo', 'Rodzinne historie'])
        expect(ui.page.locator('#menu-view-switch [aria-current]')).to_have_text('Drzewo')
        ui.page.click('#menu-view-switch button[data-view="stories"]')
        expect(ui.page.locator('#stories-tab')).to_be_visible()
        expect(ui.page.locator('#mobile-tab-title')).to_have_text('Rodzinne historie')  # the second line of the header
        expect(ui.page.locator('#mobile-root-name')).to_be_hidden()
        self.assertEqual(ui.page.evaluate('document.querySelector(".page-header").getBoundingClientRect().height'), header)
        expect(ui.page.locator('#viewport')).to_be_hidden()  # the zoom buttons live in the tree
        expect(ui.page.locator('#zoom-in')).to_be_hidden()
        ui.page.click('#open-mobile-menu')
        expect(ui.page.locator('#open-mobile-search')).to_be_hidden()  # no search of the tree on the tab
        expect(ui.page.locator('#menu-view-switch [aria-current]')).to_have_text('Rodzinne historie')
        ui.page.click('#menu-view-switch button[data-view="tree"]')
        expect(ui.page.locator('#viewport')).to_be_visible()
        expect(ui.page.locator('#mobile-tab-title')).to_be_hidden()
        self.assertEqual(ui.page.locator('#mobile-root-name').text_content(), root_line)
        self.assertEqual(ui.page.evaluate('document.querySelector(".page-header").getBoundingClientRect().height'), header)
        self.assertEqual(self.tab_state(ui), before)
        ui.page.click('#open-mobile-menu')
        expect(ui.page.locator('#open-mobile-search')).to_be_visible()

    def test_TC_STORY_036_01_a_window_resized_while_the_tab_is_open_does_not_move_the_tree(self):
        """The tree is hidden, never re-fitted: a window that changes size while the tab is open does not move the tree."""
        ui = self.reader()
        ui.fit()
        before = self.tab_state(ui)
        self.go(ui)
        ui.page.set_viewport_size({'width': 1100, 'height': 700})
        ui.page.wait_for_timeout(200)
        ui.page.set_viewport_size(test_e2e.DESKTOP)
        ui.page.wait_for_timeout(200)
        self.go(ui, 'tree')
        self.assertEqual(self.tab_state(ui), before)


class Cards(Tab):
    # TC-STORY-036-02 (criterion 3)
    def test_TC_STORY_036_02_newest_first_one_column_the_card_and_its_parts(self):
        ui = self.reader()
        self.go(ui)
        expected = newest(STORIES)
        self.assertEqual(self.titles(ui), expected[:30])  # 30 at a time
        self.assertEqual(expected[0], 'Opowieść 32')
        expect(ui.page.locator('#stories-tab .stories-more')).to_have_text('Pokaż więcej (2)')
        self.assertEqual(self.count(ui), '32 historie')
        ui.page.click('#stories-tab .stories-more')
        self.assertEqual(self.titles(ui), expected)
        self.assertEqual(ui.page.locator('#stories-tab .stories-more').count(), 0)
        self.assertEqual(len(self.requests(ui)), 1)  # every page once per opening: one request for 32 stories
        self.assertNotIn('people=', self.requests(ui)[0]['url'])
        column = ui.page.evaluate("""() => { const c = document.querySelector('#stories-tab .stories-column').getBoundingClientRect();
            const cards = [...document.querySelectorAll('#stories-tab .story-card')].map(e => e.getBoundingClientRect());
            return {column: c.width, left: new Set(cards.map(r => Math.round(r.left))).size, width: Math.max(...cards.map(r => r.width))}; }""")
        self.assertLessEqual(column['column'], 780)
        self.assertEqual(column['left'], 1)  # one column
        self.assertLessEqual(column['width'], 780)
        card = ui.page.locator(CARDS).first
        expect(card.locator('.story-row-title')).to_have_text('Opowieść 32')
        expect(card.locator('.story-row-author')).to_have_text('Anna Testowa')  # the author as on the card (u-member is linked with Anna)
        self.assertRegex(card.locator('.story-row-date').text_content(), r'^ · \d{1,2} \w+ 2026$')
        lines = card.locator('.story-row-excerpt').evaluate("""e => { const s = getComputedStyle(e), line = parseFloat(s.lineHeight);
            return {lines: Math.round(e.getBoundingClientRect().height / line), clamped: e.scrollHeight > e.clientHeight + 1, clamp: s.webkitLineClamp}; }""")
        self.assertEqual((lines['lines'], lines['clamped'], lines['clamp']), (3, True, '3'))  # no more than 3 lines
        participants = [item for item in STORIES if item['title'] == 'Opowieść 32'][0]['personIds']
        self.assertEqual(card.locator('.story-chip').evaluate_all('els => els.map(e => e.dataset.personId)'), participants)
        # a mark @ in the text of a card is plain text: no link, no style of a mark
        marked = ui.page.locator(CARDS, has=ui.page.locator('.story-row-title', has_text='Opowieść 06'))
        expect(marked.locator('.story-row-excerpt')).to_contain_text('Opowieść numer 6: tego dnia był z nami Maria Łódzka.')
        self.assertEqual(marked.locator('.story-row-excerpt *, .mention, a').count(), 0)
        gone = ui.page.locator(CARDS, has=ui.page.locator('.story-row-title', has_text='Opowieść 07'))
        expect(gone.locator('.story-chip-gone')).to_have_text('Henryk Dawny')  # a person who left the tree: the saved name, no link
        self.assertEqual(gone.locator(f'.story-chip[data-person-id="{GONE}"]').count(), 0)

    def test_TC_STORY_036_02_the_card_opens_the_full_story_and_the_chip_the_person_in_the_tree(self):
        ui = self.reader()
        self.go(ui)
        ui.page.locator(CARDS, has=ui.page.locator('.story-row-title', has_text='Opowieść 06')).locator('.story-card-open').click()
        expect(ui.page.locator('#story-title')).to_have_text('Opowieść 06')
        self.assertTrue(ui.dialog_open())
        expect(ui.page.locator('#story-back')).to_have_text('‹Rodzinne historie')
        expect(ui.page.locator('#person-details .story-text')).to_contain_text('Opowieść numer 6')
        ui.page.keyboard.press('Escape')  # the way back is the tab: the panel closes, the focus is on the card
        self.assertFalse(ui.dialog_open())
        self.assertEqual(ui.page.evaluate('document.activeElement.closest(".story-card").querySelector(".story-row-title").textContent'), 'Opowieść 06')
        expect(ui.page.locator('#stories-tab')).to_be_visible()
        # a person of the full story: the dialog closes and the tree shows them
        ui.page.locator(CARDS, has=ui.page.locator('.story-row-title', has_text='Opowieść 06')).locator('.story-card-open').click()
        ui.page.locator('#person-details .story-chips .mini-card').first.click()
        self.assertFalse(ui.dialog_open())
        expect(ui.page.locator('#viewport')).to_be_visible()
        self.assertEqual(ui.selected(), [P5])
        self.assertEqual(ui.page.locator('#stories-tab').count(), 0)
        self.assertEqual(self.hash(ui), '')
        # a chip of a card: the same
        self.go(ui)
        ui.page.locator(CARDS).first.locator('.story-chip').first.click()
        expect(ui.page.locator('#viewport')).to_be_visible()
        self.assertEqual(ui.selected(), [STORIES[-1]['personIds'][0]])
        self.assertEqual(ui.page.locator('#stories-tab').count(), 0)


class Filter(Tab):
    def matched(self, ui, filter_ids):
        """Every chip of a participant of the filter is marked, no other one."""
        cards = ui.page.locator(CARDS)
        for index in range(cards.count()):
            card = cards.nth(index)
            on = card.locator('.story-chip.on').evaluate_all('els => els.map(e => e.dataset.personId)')
            all_chips = card.locator('.story-chip').evaluate_all('els => els.map(e => e.dataset.personId)')
            self.assertEqual(sorted(on), sorted(item for item in all_chips if item in filter_ids))
            self.assertEqual(len(on), len(filter_ids))  # every person of the filter is in every shown story
            for chip in card.locator('.story-chip.on').all():
                self.assertEqual(chip.evaluate('e => getComputedStyle(e).fontWeight'), '700')
                self.assertIn('w filtrze', chip.get_attribute('aria-label'))  # not by colour alone

    # TC-STORY-036-03 (criteria 4, 5)
    def test_TC_STORY_036_03_only_the_stories_with_every_chosen_person_count_and_highlight(self):
        ui = self.reader()
        self.go(ui)
        self.pick(ui, P1)
        self.assertEqual(self.titles(ui), newest(STORIES, P1)[:30])
        self.assertEqual(self.count(ui), count_text('pl', len(newest(STORIES, P1))))
        self.pick(ui, P2)
        expected = newest(STORIES, P1, P2)
        self.assertEqual((self.titles(ui), self.count(ui)), (expected, count_text('pl', len(expected))))
        self.assertEqual(len(expected), 10)
        self.matched(ui, {P1, P2})
        self.pick(ui, P3)
        expected3 = newest(STORIES, P1, P2, P3)
        self.assertEqual((self.titles(ui), self.count(ui)), (expected3, count_text('pl', len(expected3))))
        self.assertLess(len(expected3), len(expected))
        self.assertEqual(self.chips(ui), [P1, P2, P3])
        self.matched(ui, {P1, P2, P3})
        # the cross removes a person
        ui.page.click(f'#stories-tab .filter-chip[data-person-id="{P3}"] button')
        self.assertEqual((self.titles(ui), self.count(ui), self.chips(ui)), (expected, count_text('pl', 10), [P1, P2]))
        self.assertEqual(ui.page.locator('#stories-tab .filter-chip-remove').first.get_attribute('aria-label'), 'Usuń z filtra: Zofia Testowa')
        # a combination without a result: the text with the chips and the reset
        self.pick(ui, OUTSIDE, 'Stanisław')
        none = ui.page.locator('#stories-tab .stories-none')
        expect(none).to_be_visible()
        expect(none.locator('.stories-none-text')).to_have_text('Brak historii, w których są wszystkie wybrane osoby: Zofia Testowa ApiOjciec Testowy Stanisław Łódzki Usuń kogoś z filtra.')
        self.assertEqual(self.titles(ui), [])
        self.assertEqual(ui.page.locator('#stories-tab .stories-reset').count(), 1)  # one reset at a time
        # the reset brings every story back
        ui.page.click('#stories-tab .stories-reset')
        self.assertEqual(self.chips(ui), [])
        self.assertEqual((self.titles(ui), self.count(ui)), (newest(STORIES)[:30], '32 historie'))
        self.assertEqual(ui.page.locator('#stories-tab .stories-reset').count(), 0)
        self.assertEqual(self.hash(ui), '#stories')
        self.assertEqual(len(self.requests(ui)), 1)  # the filter works on the stories read once

    def test_TC_STORY_036_03_a_family_without_stories_in_every_language_the_text_and_the_add_button(self):
        for lang in ('pl', 'ru', 'en', 'uk'):
            with self.subTest(lang=lang):
                ui = self.reader(stories=0, lang=lang)
                self.go(ui)
                text = LOCALES[lang]['Nie ma jeszcze rodzinnych historii. Opowiedz pierwszą — zobaczy ją cała rodzina.']
                expect(ui.page.locator('#stories-tab .stories-empty p')).to_have_text(text)
                if lang == 'ru':
                    self.assertEqual(text, EMPTY_RU)
                button = ui.page.locator('#stories-tab .stories-empty .story-add')
                expect(button).to_have_text(LOCALES[lang]['+ Dodaj historię'])
                self.assertEqual(ui.page.locator('#stories-tab .stories-add-wrap .story-add').count(), 1)
                expect(ui.page.locator('#stories-tab .stories-add-wrap')).to_be_hidden()  # one button, not two
                expect(ui.page.locator('#stories-tab .stories-filter')).to_be_hidden()  # no filter without stories
                self.assertEqual(ui.page.locator(CARDS).count(), 0)
                self.assertEqual(ui.page.locator('#stories-tab .stories-none').count(), 0)  # not the state «nothing found»
                if lang == 'pl':
                    button.click()
                    expect(ui.page.locator('.story-editor')).to_be_visible()
                    self.assertEqual(ui.page.eval_on_selector_all('.story-editor .story-person', 'els => els.length'), 0)
                self.tearDown()

    def test_TC_STORY_036_03_one_story_is_a_story_count_of_one(self):
        ui = self.reader(stories=1)
        self.go(ui)
        self.assertEqual(self.count(ui), '1 historia')
        self.pick(ui, STORIES[0]['personIds'][0])
        self.assertEqual(self.count(ui), '1 historia')


class Address(Tab):
    # TC-STORY-036-04 (criteria 6, 8)
    def test_TC_STORY_036_04_the_address_follows_the_filter_and_back_and_forward_walk_the_states(self):
        ui = self.reader()
        self.assertEqual(self.hash(ui), '')
        self.go(ui)
        self.assertEqual(self.hash(ui), '#stories')
        self.pick(ui, P1)
        self.assertEqual(self.hash(ui), f'#stories?people={P1}')
        self.pick(ui, P2)
        self.assertEqual(self.hash(ui), f'#stories?people={P1},{P2}')
        # Back and Forward: filter, filter, the tab, the tree
        ui.page.evaluate('history.back()')
        ui.page.wait_for_function(f'location.hash === "#stories?people={P1}"')
        self.assertEqual((self.chips(ui), self.titles(ui)), ([P1], newest(STORIES, P1)[:30]))
        ui.page.evaluate('history.back()')
        ui.page.wait_for_function('location.hash === "#stories"')
        self.assertEqual((self.chips(ui), self.count(ui)), ([], '32 historie'))
        ui.page.evaluate('history.back()')
        expect(ui.page.locator('#viewport')).to_be_visible()
        self.assertEqual(self.hash(ui), '')
        self.assertEqual(ui.page.locator('#stories-tab').count(), 0)
        ui.page.evaluate('history.forward()')
        expect(ui.page.locator('#stories-tab')).to_be_visible()
        ui.page.evaluate('history.forward()')
        ui.page.evaluate('history.forward()')
        ui.page.wait_for_function(f'location.hash === "#stories?people={P1},{P2}"')
        self.assertEqual((self.chips(ui), self.titles(ui)), ([P1, P2], newest(STORIES, P1, P2)))
        # a removal and the reset push a state too
        ui.page.click(f'#stories-tab .filter-chip[data-person-id="{P2}"] button')
        self.assertEqual(self.hash(ui), f'#stories?people={P1}')
        ui.page.click('#stories-tab .stories-reset')
        self.assertEqual(self.hash(ui), '#stories')
        ui.page.evaluate('history.back()')
        ui.page.wait_for_function(f'location.hash === "#stories?people={P1}"')
        self.assertEqual(self.chips(ui), [P1])

    def test_TC_STORY_036_04_the_address_in_a_new_context_opens_the_tab_with_the_same_filter(self):
        ui = self.reader(path=f'#stories?people={P1},{P2}')
        expect(ui.page.locator('#stories-tab')).to_be_visible()
        ui.page.wait_for_function('!document.querySelector("#stories-tab .stories-tab-body").hasAttribute("aria-busy")')
        self.assertEqual((self.chips(ui), self.titles(ui)), ([P1, P2], newest(STORIES, P1, P2)))
        self.assertEqual(self.count(ui), '10 historii')
        expect(ui.page.locator('#view-switch [aria-current]')).to_have_text('Rodzinne historie')
        self.assertEqual(self.hash(ui), f'#stories?people={P1},{P2}')
        # the same address in another context (a new browser context, as «another device»)
        other = test_e2e.FamilyPage().seed('member')
        self.addCleanup(other.close)
        other.mock.stories_enabled = True
        other.mock.load_stories(STORIES)
        other.page.goto(other.base + f'#stories?people={P1},{P2}')
        other.wait_family()
        expect(other.page.locator('#stories-tab .story-card')).to_have_count(10)
        self.assertEqual(self.chips(other), [P1, P2])

    def test_TC_STORY_036_04_unknown_and_removed_people_are_ignored_without_an_error_and_the_address_is_cleaned(self):
        ui = self.reader(path=f'#stories?people={P1},UNKNOWN,{GONE},{P1},person_9999,{P2}')
        expect(ui.page.locator('#stories-tab')).to_be_visible()
        ui.page.wait_for_function('!document.querySelector("#stories-tab .stories-tab-body").hasAttribute("aria-busy")')
        self.assertEqual(self.chips(ui), [P1, P2])
        self.assertEqual(self.hash(ui), f'#stories?people={P1},{P2}')  # the unknown ones are gone from the address
        self.assertEqual(ui.errors, [])  # no error in the console
        ui.page.evaluate('location.hash = "#stories?people=person_0098"')
        ui.page.wait_for_function('location.hash === "#stories"')
        self.assertEqual(self.chips(ui), [])
        ui.page.evaluate('location.hash = ""')
        expect(ui.page.locator('#viewport')).to_be_visible()
        # more than ten people: the first ten that are in the tree
        ids = [f'person_{number:04d}' for number in range(1, 13)]
        ui.page.evaluate('hash => { location.hash = hash; }', '#stories?people=' + ','.join(ids))
        ui.page.wait_for_function('document.querySelectorAll("#stories-tab .filter-chip").length === 10')
        self.assertEqual(self.chips(ui), ids[:10])
        expect(ui.page.locator('#stories-tab .stories-filter-hint')).to_have_text('W filtrze może być najwyżej 10 osób.')
        expect(ui.page.locator('#stories-tab .stories-filter-input')).to_be_disabled()

    def test_TC_STORY_036_04_all_stories_of_a_person_in_details_opens_the_tab_with_that_filter(self):
        ui = self.reader()
        ui.open_details(ME)
        ui.page.wait_for_function('() => { const s = document.querySelector("#person-details [data-stories-section]"); return s && !s.hasAttribute("aria-busy"); }')
        link = ui.page.locator('#person-details .stories-all')
        total = len(newest(STORIES, ME))
        expect(link).to_have_text(f'Wszystkie historie ({total}) →')
        self.assertGreater(total, 3)
        link.click()
        expect(ui.page.locator('#stories-tab')).to_be_visible()
        self.assertFalse(ui.dialog_open())
        self.assertEqual(self.chips(ui), [ME])
        ui.page.wait_for_function('!document.querySelector("#stories-tab .stories-tab-body").hasAttribute("aria-busy")')
        self.assertEqual((self.titles(ui), self.count(ui)), (newest(STORIES, ME), count_text('pl', total)))
        self.assertEqual(self.hash(ui), f'#stories?people={ME}')
        ui.page.evaluate('history.back()')  # the tree with the person as it was
        expect(ui.page.locator('#viewport')).to_be_visible()
        self.assertEqual(ui.selected(), [ME])


class Add(Tab):
    # TC-STORY-036-05 (criterion 7)
    def test_TC_STORY_036_05_desktop_button_under_the_heading_filter_people_become_participants(self):
        ui = self.reader()
        self.go(ui)
        self.pick(ui, P1)
        self.pick(ui, P2)
        button = ui.page.locator('#stories-tab .stories-add-wrap .story-add')
        expect(button).to_have_text('+ Dodaj historię')
        boxes = ui.page.evaluate("""() => { const h = document.querySelector('#stories-tab-title').getBoundingClientRect(), b = document.querySelector('#stories-tab .stories-add-wrap .story-add').getBoundingClientRect(),
            f = document.querySelector('#stories-tab .stories-filter').getBoundingClientRect(); return {heading: h.bottom, button: [b.top, b.bottom], filter: f.top}; }""")
        self.assertGreaterEqual(boxes['button'][0], boxes['heading'])  # under the heading
        self.assertLessEqual(boxes['button'][1], boxes['filter'] + 1)  # above the filter
        self.assertEqual(ui.page.evaluate('getComputedStyle(document.querySelector("#stories-tab .stories-add-wrap")).position'), 'static')
        button.click()
        editor = ui.page.locator('.story-editor')
        expect(editor).to_be_visible()
        expect(editor.locator('.story-editor-title')).to_have_text('Nowa historia')
        self.assertEqual(ui.page.eval_on_selector_all('.story-editor .story-person', 'els => els.map(e => e.dataset.personId)'), [P1, P2])
        self.assertEqual(ui.page.eval_on_selector_all('.story-editor .story-person .story-badge', 'els => els.map(e => e.textContent)'), ['+', '+'])  # added by a button
        editor.locator(f'.story-person-remove[data-person-id="{P2}"]').click()
        self.assertEqual(ui.page.eval_on_selector_all('.story-editor .story-person', 'els => els.map(e => e.dataset.personId)'), [P1])
        # close it (the draft stays on the device), reset the filter and press again: the draft of the account wins over the filter
        editor.locator('.story-cancel').click()
        self.assertFalse(ui.dialog_open())
        self.assertEqual(ui.page.evaluate('document.activeElement.className'), 'story-add')  # the focus is back on the button
        self.assertEqual(self.chips(ui), [P1, P2])
        ui.page.click('#stories-tab .stories-reset')
        ui.page.click('#stories-tab .stories-add-wrap .story-add')
        self.assertEqual(ui.page.eval_on_selector_all('.story-editor .story-person', 'els => els.map(e => e.dataset.personId)'), [P1])  # the draft
        editor.locator('.story-draft-delete').click()
        editor.locator('.story-confirm [data-act="confirm"]').click()
        self.assertEqual(ui.page.eval_on_selector_all('.story-editor .story-person', 'els => els.length'), 0)  # no filter, no draft: no participants
        editor.locator('input[id$="-title"]').fill('Historia z zakładki')
        editor.locator('.story-text-field').fill('Tekst historii z zakładki.')
        editor.locator('.story-save').click()
        expect(editor.locator('.story-participants .story-error')).to_have_text('Dodaj co najmniej jednego uczestnika.')
        self.assertEqual(ui.mock.writes(), [])  # nothing is sent

    def test_TC_STORY_036_05_a_story_saved_from_the_tab_is_in_the_list_on_top(self):
        ui = self.reader()
        self.go(ui)
        self.pick(ui, P1)
        ui.page.click('#stories-tab .stories-add-wrap .story-add')
        editor = ui.page.locator('.story-editor')
        editor.locator('input[id$="-title"]').fill('Z zakładki')
        editor.locator('.story-text-field').fill('Pierwsza historia dodana z zakładki.')
        editor.locator('.story-save').click()
        expect(ui.page.locator('#story-title')).to_have_text('Z zakładki')
        expect(ui.page.locator('#story-back')).to_have_text('‹Rodzinne historie')
        self.assertEqual(len(ui.mock.writes()), 1)
        body = json.loads(ui.mock.writes()[0]['body'])
        self.assertEqual([item['personId'] for item in body['participants']], [P1])
        ui.page.click('#story-back')
        self.assertFalse(ui.dialog_open())
        self.assertEqual(self.titles(ui)[0], 'Z zakładki')  # the list follows the saved story
        self.assertEqual(self.count(ui), count_text('pl', len(newest(STORIES, P1)) + 1))
        self.assertEqual(len(self.requests(ui)), 1)  # without a new read of the list
        # deleting it from the tab: the card goes
        ui.page.locator(CARDS).first.locator('.story-card-open').click()
        ui.page.click('#person-details .story-delete')
        ui.page.click('#person-details .story-confirm-danger')
        ui.page.wait_for_function('!document.getElementById("person-dialog").open')
        self.assertEqual(self.count(ui), count_text('pl', len(newest(STORIES, P1))))
        self.assertNotIn('Z zakładki', self.titles(ui))

    def test_TC_STORY_036_05_phone_floating_button_with_safe_area_and_the_last_card_stays_free(self):
        ui = self.reader(viewport=test_e2e.PHONE, mobile=True)
        self.go(ui)
        self.pick(ui, P1)
        self.pick(ui, P2)
        button = ui.page.locator('#stories-tab .stories-add-wrap .story-add')
        expect(button).to_be_visible()
        wrap = ui.page.evaluate("""() => { const w = document.querySelector('#stories-tab .stories-add-wrap'), s = getComputedStyle(w), t = document.querySelector('#stories-tab').getBoundingClientRect(), r = w.getBoundingClientRect();
            return {position: s.position, bottom: t.bottom - r.bottom, left: r.left, right: window.innerWidth - r.right}; }""")
        self.assertEqual(wrap['position'], 'absolute')  # floats over the list
        self.assertEqual(wrap['bottom'], 12)  # 12 px + the safe area (0 here)
        styles = (ROOT / 'web/styles.css').read_text(encoding='utf-8')
        self.assertRegex(styles, r'\.mobile-view \.stories-add-wrap\{[^}]*bottom:calc\(12px \+ env\(safe-area-inset-bottom\)\)')  # the safe area of the notch/home bar
        self.assertRegex(styles, r'\.mobile-view \.stories-column\{[^}]*calc\(92px \+ env\(safe-area-inset-bottom\)\)')  # room under the last card
        ui.page.evaluate('document.querySelector("#stories-tab .stories-scroll").scrollTop = 1e6')
        ui.page.wait_for_timeout(150)
        free = ui.page.evaluate("""() => { const last = [...document.querySelector('#stories-tab .stories-tab-body').children].at(-1).getBoundingClientRect(),
            b = document.querySelector('#stories-tab .stories-add-wrap .story-add').getBoundingClientRect(); return {last: last.bottom, button: b.top, height: b.height, bottomOfButton: b.bottom, innerHeight: window.innerHeight}; }""")
        self.assertLessEqual(free['last'], free['button'])  # the last card is not covered
        self.assertGreaterEqual(free['height'], 44)
        self.assertLessEqual(free['bottomOfButton'], free['innerHeight'] - 12)
        button.click()
        expect(ui.page.locator('.story-editor')).to_be_visible()
        self.assertEqual(ui.page.eval_on_selector_all('.story-editor .story-person', 'els => els.map(e => e.dataset.personId)'), [P1, P2])

    def test_TC_STORY_036_05_an_account_without_a_card_sees_the_notice_and_no_add_button(self):
        ui = self.reader(account='member2')
        self.go(ui)
        expect(ui.page.locator('#stories-tab .self-link-notice')).to_have_count(1)
        self.assertEqual(ui.page.locator('#stories-tab .story-add').count(), 0)
        self.assertEqual(ui.page.locator(CARDS).count(), 30)  # it can read


class GuestAndSessions(Tab):
    # TC-STORY-036-06 (criteria 9, 10)
    def test_TC_STORY_036_06_a_guest_with_the_address_sees_the_ordinary_tree_and_asks_nothing(self):
        for hash_ in ('#stories?people=person_0003', '#stories'):
            with self.subTest(hash=hash_):
                ui = self.family(base=test_e2e.URL_FAMILY_V3)  # the older guest page opens Details from the site (snapshot v3 of before STORY-040)
                ui.open(hash_)
                self.assertEqual(ui.page.locator('#view-switch, #menu-view-switch, #stories-tab, [data-stories-section], .view-switch').count(), 0)
                self.assertFalse(ui.page.evaluate('document.body.classList.contains("view-stories")'))
                expect(ui.page.locator('#viewport')).to_be_visible()
                expect(ui.page.locator('#mobile-tab-title')).to_be_hidden()
                self.assertEqual(self.hash(ui), hash_)  # the address is left as it is
                self.assertEqual(ui.foreign(), [])
                self.assertEqual(ui.mock.log, [])  # no Firebase, no API, no Storage
                ui.open_details(ME)  # even Details ask nothing for stories
                self.assertEqual(ui.page.locator('[data-stories-section]').count(), 0)
                self.assertEqual(ui.mock.log, [])
                self.tearDown()
        ui = self.family(viewport=test_e2e.PHONE, mobile=True)
        ui.open('#stories')
        ui.page.click('#open-mobile-menu')
        self.assertEqual(ui.page.locator('#menu-view-switch').count(), 0)
        self.assertEqual(ui.mock.log, [])

    def test_TC_STORY_036_06_the_stories_flag_off_changes_nothing_and_leaves_the_address(self):
        ui = self.reader(enabled=False, path='#stories?people=person_0003')
        self.assertEqual(ui.page.locator('#view-switch, #menu-view-switch, #stories-tab, .view-switch').count(), 0)
        self.assertEqual(self.hash(ui), '#stories?people=person_0003')
        expect(ui.page.locator('#viewport')).to_be_visible()
        self.assertEqual(self.requests(ui), [])  # no request for stories
        ui.page.evaluate('location.hash = "#stories"')
        ui.page.wait_for_timeout(200)
        self.assertEqual(ui.page.locator('#stories-tab').count(), 0)

    def test_TC_STORY_036_06_the_file_package_opens_the_ordinary_tree_without_requests(self):
        ui = test_e2e.Page(base=f'file://{test_e2e.SITE.name}/')
        self.ui = ui
        requests = []
        ui.page.on('request', lambda request: requests.append(request.url))
        ui.open('index.html#stories?people=person_0003')
        self.assertEqual(ui.page.locator('#view-switch, #menu-view-switch, #stories-tab, .view-switch').count(), 0)
        expect(ui.page.locator('#viewport')).to_be_visible()
        self.assertEqual(ui.page.evaluate('location.hash'), '#stories?people=person_0003')
        self.assertEqual([url for url in requests if not url.startswith(('file://', 'data:', 'blob:'))], [])  # nothing but the files of the package

    def test_TC_STORY_036_06_sign_out_on_the_tab_returns_the_guest_tree_with_nothing_of_the_stories(self):
        ui = self.reader()
        ui.page.evaluate('window.__sentinel = 1')
        self.go(ui)
        self.pick(ui, P1)
        self.assertEqual(self.hash(ui), f'#stories?people={P1}')
        ui.page.click('#family-sign-out')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode")')
        expect(ui.page.locator('#viewport')).to_be_visible()
        expect(ui.page.locator('#family-sign-in')).to_be_visible()
        self.assertEqual(self.hash(ui), '')  # the address of the tab is gone
        self.assert_nothing_of_stories_left(ui)
        # and the history of the browser leads nowhere in the guest page
        ui.page.evaluate('history.back()')
        ui.page.wait_for_timeout(300)
        self.assert_nothing_of_stories_left(ui)

    def test_TC_STORY_036_06_a_lost_right_401_closes_the_tab_and_returns_the_guest_tree(self):
        ui = self.reader()
        ui.allowed = ['401']
        ui.mock.expired.add('u-member')  # the API refuses the token, a fresh one too
        ui.page.click('#view-switch button[data-view="stories"]')
        expect(ui.page.locator('#family-panel')).to_be_visible()
        expect(ui.page.locator('#family-panel-text')).to_have_text('Sesja wygasła lub dostęp został cofnięty. Wylogowano.')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode")')
        expect(ui.page.locator('#viewport')).to_be_visible()
        self.assertEqual(self.hash(ui), '')
        self.assert_nothing_of_stories_left(ui)

    def test_TC_STORY_036_06_signing_in_on_an_address_with_a_filter_opens_the_tab(self):
        ui = self.family()
        ui.mock.stories_enabled = True
        ui.mock.load_stories(STORIES)
        ui.open(f'#stories?people={P1},{P2}')
        self.assertEqual(ui.page.locator('#view-switch').count(), 0)  # a guest
        ui.sign_in('member')
        ui.wait_family()
        expect(ui.page.locator('#stories-tab')).to_be_visible()
        ui.page.wait_for_function('!document.querySelector("#stories-tab .stories-tab-body").hasAttribute("aria-busy")')
        self.assertEqual((self.chips(ui), self.titles(ui)), ([P1, P2], newest(STORIES, P1, P2)))


class Loading(Tab):
    # TC-STORY-036-07 (criterion 11)
    def test_TC_STORY_036_07_phone_floating_button_hidden_while_loading_and_one_button_when_empty(self):
        ui = self.reader(viewport=test_e2e.PHONE, mobile=True, stories=0)
        ui.fit()
        hold = ui.mock.hold('api', PREFIX + '/stories')
        ui.page.click('#open-mobile-menu')
        ui.page.click('#menu-view-switch button[data-view="stories"]')
        expect(ui.page.locator('#stories-tab .story-skeleton')).to_have_count(3)
        expect(ui.page.locator('#stories-tab .stories-add-wrap')).to_be_hidden()  # nothing to add to while loading
        expect(ui.page.locator('#stories-tab .story-add:visible')).to_have_count(0)
        ui.mock.release(hold)
        expect(ui.page.locator('#stories-tab .stories-empty')).to_be_visible()
        expect(ui.page.locator('#stories-tab .story-add:visible')).to_have_count(1)  # only the button of the empty state
        expect(ui.page.locator('#stories-tab .stories-add-wrap')).to_be_hidden()

    def test_TC_STORY_036_07_skeletons_then_an_error_with_retry_and_the_tree_is_kept(self):
        ui = self.reader()
        ui.allowed = ['500']
        ui.fit()
        ui.tap_card(ME)
        before = self.tab_state(ui)
        hold = ui.mock.hold('api', PREFIX + '/stories')  # the mock answers after 2 s
        ui.page.click('#view-switch button[data-view="stories"]')
        expect(ui.page.locator('#stories-tab .story-skeleton')).to_have_count(3)
        self.assertEqual(ui.page.locator('#stories-tab .stories-tab-body').get_attribute('aria-busy'), 'true')
        sizes = ui.page.evaluate("""() => [...document.querySelectorAll('#stories-tab .story-skeleton')].map(e => e.getBoundingClientRect().height)""")
        self.assertTrue(all(height > 60 for height in sizes), sizes)
        ui.page.wait_for_timeout(2000)
        expect(ui.page.locator('#stories-tab .story-skeleton')).to_have_count(3)  # still loading
        ui.mock.release(hold, fail=500)
        error = ui.page.locator('#stories-tab .stories-error')
        expect(error).to_be_visible()
        expect(error.locator('p')).to_have_text('Nie udało się wczytać historii. Spróbuj ponownie.')
        self.assertEqual(error.get_attribute('role'), 'alert')
        expect(error.locator('.stories-retry')).to_have_text('Spróbuj ponownie')
        self.assertEqual(ui.page.locator('#stories-tab .story-skeleton, ' + CARDS).count(), 0)
        self.assertEqual(self.tab_state(ui) | {'zoom': before['zoom']}, before)  # the tree is only hidden
        error.locator('.stories-retry').click()
        expect(ui.page.locator(CARDS)).to_have_count(30)
        self.assertEqual(ui.page.locator('#stories-tab .stories-error').count(), 0)
        self.assertEqual(len(self.requests(ui)), 2)
        self.go(ui, 'tree')
        self.assertEqual(self.tab_state(ui), before)  # the position, the scale and the selected person
        self.assertEqual(ui.page.locator('#viewport .person-node').count(), 12)

    def test_TC_STORY_036_07_a_server_error_without_the_tree_being_touched_and_a_second_failure(self):
        ui = self.reader()
        ui.allowed = ['503', 'net::']
        ui.mock.api_fault = lambda path: (503, {'error': 'unavailable'}) if path.startswith(PREFIX + '/stories') else None
        ui.page.click('#view-switch button[data-view="stories"]')
        expect(ui.page.locator('#stories-tab .stories-error')).to_be_visible()
        ui.page.click('#stories-tab .stories-retry')  # fails again
        expect(ui.page.locator('#stories-tab .stories-error')).to_be_visible()
        ui.mock.api_fault = None
        ui.page.click('#stories-tab .stories-retry')
        expect(ui.page.locator(CARDS)).to_have_count(30)

    def test_TC_STORY_036_07_the_stories_turned_off_while_the_tab_is_open_close_it_quietly(self):
        ui = self.reader()
        ui.allowed = ['404']
        ui.mock.stories_enabled = False  # the API answers 404 now
        ui.page.click('#view-switch button[data-view="stories"]')
        ui.page.wait_for_function('!document.querySelector("#stories-tab")')
        expect(ui.page.locator('#viewport')).to_be_visible()
        self.assertEqual(ui.page.locator('#view-switch, .view-switch').count(), 0)
        self.assertEqual(self.hash(ui), '')


class Languages(Tab):
    # TC-STORY-036-08 (criterion 12)
    @retry_once
    def test_TC_STORY_036_08_captions_names_and_the_count_in_every_language_and_form(self):
        ui = self.reader(stories=22)
        self.go(ui)
        self.pick(ui, P1)
        for lang in ('ru', 'en', 'uk', 'pl'):
            with self.subTest(lang=lang):
                ui.page.select_option('#language-select', lang)
                ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}" && document.documentElement.lang === "{lang}"')
                dictionary = LOCALES[lang]
                expect(ui.page.locator('#view-switch button')).to_have_text([dictionary['Drzewo'], dictionary['Rodzinne historie']])
                self.assertEqual(ui.page.get_attribute('#view-switch', 'aria-label'), dictionary['Sekcja'])
                expect(ui.page.locator('#stories-tab-title')).to_have_text(dictionary['Rodzinne historie'])
                expect(ui.page.locator('#stories-tab .stories-tab-sub')).to_have_text(dictionary['Najnowsze na górze. Filtr pokazuje historie, w których są wszystkie wybrane osoby.'])
                expect(ui.page.locator('#stories-tab .stories-filter-label')).to_have_text(dictionary['Osoby w filtrze'])
                self.assertEqual(ui.page.get_attribute('#stories-tab .stories-filter-input', 'aria-label'), dictionary['Dodaj osobę do filtra'])
                self.assertEqual(ui.page.get_attribute('#stories-tab .stories-filter-input', 'placeholder'), dictionary['Dodaj osobę…'])
                expect(ui.page.locator('#stories-tab .stories-reset')).to_have_text(dictionary['Wyczyść filtr'])
                expect(ui.page.locator('#stories-tab .story-add')).to_have_text(dictionary['+ Dodaj historię'])
                name = ui.page.locator('#stories-tab .filter-chip-name').text_content()
                self.assertEqual(ui.page.get_attribute('#stories-tab .filter-chip-remove', 'aria-label'), dictionary['Usuń z filtra: {value}'].replace('{value}', name))
                total = len(newest(STORIES[:22], P1))
                self.assertEqual(self.count(ui), count_text(lang, total))
                chip = ui.page.locator(f'{CARDS} .story-chip.on').first
                self.assertIn(dictionary['w filtrze'], chip.get_attribute('aria-label'))
                self.assertEqual(ui.page.locator('#stories-tab').get_attribute('lang'), None)
                self.assertEqual(self.chips(ui), [P1])  # the language does not touch the filter or the address
                self.assertEqual(self.hash(ui), f'#stories?people={P1}')
                self.assertEqual(len(self.requests(ui)), 1)

    @retry_once
    def test_TC_STORY_036_08_the_plural_forms_of_1_2_5_22_results_in_every_language(self):
        for lang in ('pl', 'ru', 'en', 'uk'):
            with self.subTest(lang=lang):
                ui = self.reader(lang=lang)
                for number in (1, 2, 5, 22):
                    ui.mock.load_stories(STORIES[:number])
                    self.go(ui)
                    self.assertEqual(self.count(ui), count_text(lang, number), (lang, number))
                    self.go(ui, 'tree')
                forms = {'pl': ['1 historia', '2 historie', '5 historii', '22 historie'], 'ru': ['1 история', '2 истории', '5 историй', '22 истории'],
                         'en': ['1 story', '2 stories', '5 stories', '22 stories'], 'uk': ['1 історія', '2 історії', '5 історій', '22 історії']}[lang]
                self.assertEqual([count_text(lang, number) for number in (1, 2, 5, 22)], forms)  # the plural rules of the test are those of the language
                self.tearDown()

    @retry_once
    def test_TC_STORY_036_08_all_five_people_in_the_filter_and_the_count_of_the_few_that_remain(self):
        ui = self.reader()
        self.go(ui)
        self.pick(ui, P1)
        self.pick(ui, P2)
        self.pick(ui, P3)
        self.pick(ui, P4)
        self.pick(ui, P5)
        self.assertEqual(self.count(ui), count_text('pl', len(newest(STORIES, P1, P2, P3, P4, P5))))

    @retry_once
    def test_TC_STORY_036_08_sizes_without_horizontal_scroll_and_with_big_enough_targets(self):
        for viewport, mobile in SIZES:
            with self.subTest(viewport=f"{viewport['width']}x{viewport['height']}"):
                ui = self.reader(viewport=viewport, mobile=mobile)
                self.go(ui)
                self.assertEqual(self.no_overflow(ui), [0, 0, 0])
                self.pick(ui, P1)
                self.pick(ui, P2)
                self.pick(ui, P3)
                ui.page.fill('#stories-tab .stories-filter-input', 'a')  # the suggestions open
                expect(ui.page.locator('#stories-tab .stories-suggestions')).to_be_visible()
                self.assertEqual(self.no_overflow(ui), [0, 0, 0])
                ui.page.keyboard.press('Escape')
                ui.page.click('#stories-tab .stories-more') if ui.page.locator('#stories-tab .stories-more').count() else None
                self.assertEqual(self.no_overflow(ui), [0, 0, 0])
                small = ui.page.evaluate("""() => [...document.querySelectorAll('#stories-tab button, #stories-tab input, #view-switch button')]
                    .filter(e => e.getClientRects().length).map(e => [e.className || e.tagName, e.getBoundingClientRect()]).filter(([, r]) => r.width < 43.9 || r.height < 43.9).map(([name, r]) => [name, r.width, r.height])""")
                self.assertEqual(small, [])
                if mobile:
                    self.assertEqual(ui.page.evaluate('getComputedStyle(document.querySelector("#stories-tab .stories-filter-input")).fontSize'), '16px')
                self.assertLessEqual(ui.page.evaluate('document.querySelector("#stories-tab .stories-column").getBoundingClientRect().width'), 780)
                self.go(ui, 'tree')
                self.assertEqual(self.no_overflow(ui)[0], 0)
                ui.close()
                self.ui = None

    @retry_once
    def test_TC_STORY_036_08_long_names_and_titles_wrap_at_every_width(self):
        for viewport, mobile in SIZES[:2] + SIZES[3:]:
            with self.subTest(viewport=f"{viewport['width']}x{viewport['height']}"):
                ui = self.family(viewport=viewport, mobile=mobile)
                ui.mock.stories_enabled = True
                ui.mock.set_name(P1, 'Bartłomiej-Konstanty', 'Przybyszewski-Wierzbicki-Szczepańczyk')
                stories = json.loads(json.dumps(STORIES[:3]))
                stories[2]['title'] = 'Niezwykle' + 'długie' * 30 + 'słowo'
                ui.mock.load_stories(stories)
                ui.seed()
                ui.open()
                ui.wait_family()
                ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
                self.go(ui)
                self.pick(ui, P1, 'Bartłomiej')
                self.assertEqual(self.no_overflow(ui), [0, 0, 0])
                self.go(ui, 'tree')
                self.go(ui)
                self.assertEqual(self.no_overflow(ui), [0, 0, 0])
                ui.close()
                self.ui = None


class Keyboard(Tab):
    # TC-STORY-036-08 (criterion 12): the switch, the filter and the cards with the keyboard
    @retry_once
    def test_TC_STORY_036_08_switch_filter_suggestions_and_cards_with_the_keyboard_escape_closes_the_suggestions(self):
        ui = self.reader()
        key = ui.page.keyboard
        ui.page.focus('#view-switch button[data-view="stories"]')
        key.press('Enter')
        expect(ui.page.locator('#stories-tab')).to_be_visible()
        ui.page.wait_for_function('!document.querySelector("#stories-tab .stories-tab-body").hasAttribute("aria-busy")')
        self.assertEqual(ui.page.evaluate('document.activeElement.dataset.view'), 'stories')  # the focus stays on the switch
        self.assertEqual(ui.page.evaluate('getComputedStyle(document.activeElement).outlineStyle'), 'solid')  # a visible ring
        field = ui.page.locator('#stories-tab .stories-filter-input')
        for _ in range(6):
            key.press('Tab')
            if ui.page.evaluate('document.activeElement.classList.contains("stories-filter-input")'):
                break
        expect(field).to_be_focused()
        key.type('Zofi')
        expect(ui.page.locator('#stories-tab .stories-suggestions')).to_be_visible()
        self.assertEqual(field.get_attribute('aria-expanded'), 'true')
        key.press('ArrowDown')  # into the suggestions
        self.assertTrue(ui.page.evaluate('!!document.activeElement.closest(".stories-suggestions")'))
        key.press('Escape')  # Esc closes the suggestions and the focus is in the field
        expect(ui.page.locator('#stories-tab .stories-suggestions')).to_be_hidden()
        expect(field).to_be_focused()
        self.assertEqual(field.get_attribute('aria-expanded'), 'false')
        self.assertEqual(self.chips(ui), [])
        self.assertTrue(ui.page.locator('#stories-tab').is_visible())  # the tab stays: Esc only closed the suggestions
        key.type('ApiOj')
        expect(ui.page.locator('#stories-tab .stories-suggestions')).to_be_visible()
        key.press('Escape')  # from the field itself too
        expect(ui.page.locator('#stories-tab .stories-suggestions')).to_be_hidden()
        expect(field).to_be_focused()
        key.type('ApiOj')
        key.press('Enter')  # the first suggestion
        self.assertEqual(self.chips(ui), [P2])
        expect(field).to_be_focused()
        key.type('Zofia')
        key.press('ArrowDown')
        key.press('ArrowDown') if ui.page.locator('#stories-tab .stories-suggestion').count() > 1 else None
        key.press('Enter')
        self.assertEqual(self.chips(ui), [P2, P1])
        # the cross with the keyboard
        ui.page.focus(f'#stories-tab .filter-chip[data-person-id="{P2}"] button')
        key.press('Enter')
        self.assertEqual(self.chips(ui), [P1])
        expect(field).to_be_focused()
        # a card with the keyboard: Enter opens the story, Esc goes back to the card
        ui.page.focus(f'{CARDS} .story-card-open')
        title = ui.page.evaluate('document.activeElement.querySelector(".story-row-title").textContent')
        self.assertEqual(ui.page.evaluate('getComputedStyle(document.activeElement).outlineStyle'), 'solid')
        key.press('Enter')
        expect(ui.page.locator('#story-title')).to_have_text(title)
        expect(ui.page.locator('#story-title')).to_be_focused()
        key.press('Escape')
        self.assertFalse(ui.dialog_open())
        self.assertEqual(ui.page.evaluate('document.activeElement.querySelector(".story-row-title")?.textContent'), title)
        # a chip of the card with the keyboard goes to the tree
        ui.page.focus(f'{CARDS} .story-chip')
        person = ui.page.evaluate('document.activeElement.dataset.personId')
        key.press('Enter')
        expect(ui.page.locator('#viewport')).to_be_visible()
        self.assertEqual(ui.selected(), [person])

    @retry_once
    def test_TC_STORY_036_08_the_phone_menu_switch_is_reachable_with_the_keyboard_and_focus_lands_on_the_tab(self):
        ui = self.reader(viewport=test_e2e.PHONE, mobile=True)
        key = ui.page.keyboard
        ui.page.focus('#open-mobile-menu')
        key.press('Enter')
        expect(ui.page.locator('#mobile-menu')).to_be_visible()
        ui.page.focus('#menu-view-switch button[data-view="stories"]')
        key.press('Enter')
        expect(ui.page.locator('#stories-tab')).to_be_visible()
        expect(ui.page.locator('#stories-tab-title')).to_be_focused()


if __name__ == '__main__':
    unittest.main()
