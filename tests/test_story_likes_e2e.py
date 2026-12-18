"""Browser tests of the likes on family stories (STORY-038): the heart and its states, the errors, quick presses, one like per PERSON (two accounts of one
card), the line of the likers and their list, the counters of Details and the tab, the account without a link, the guest, sign-out, four languages, the
widths of the phone and the desktop and the keyboard path (synthetic data only).

Run: python3 tests/test_story_likes_e2e.py [-k name]. The page, the mock API and the accounts are those of tests/test_e2e.py (FamilyCase, FamilyPage,
tests/family_mock.py); the stories are tests/fixtures/stories/e2e.json, the likes are put on the mock by each test (`mock.likes`). The server's own
checks (TC-STORY-038-02 steps 2 and 5, 038-05: export, restore, cascade) are made in platform; here A and A2 (two accounts of one card) are checked at
the level of the interface against the mock that keeps the same rule.
Manual (not run here, the owner cannot run it): M-STORY-038-01 the focus ring and the heart on real phones (iOS Safari, Android Chrome).
"""
import json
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
ME, ADMIN, WITHOUT_CARD = 'person_0003', 'person_0001', 'person_0011'  # the card of `member`, of `admin`, and one nobody has
VACATION, VACATION_ID = 'Wakacje z wnuczką', 'e2eStory000000000005'
STORY_IDS = [f'e2eStory00000000000{n}' for n in range(1, 6)]
FANS = ['person_0001', 'person_0002', 'person_0004', 'person_0005', 'person_0006', 'person_0007', 'person_0008', 'person_0009', 'person_0010']  # nine other cards
SIZES = [({'width': 320, 'height': 700}, True), ({'width': 390, 'height': 844}, True), ({'width': 430, 'height': 932}, True),
         ({'width': 844, 'height': 390}, True), (test_e2e.DESKTOP, False)]
SECTION = '#person-details .story-likes'
BUTTON = f'{SECTION} .story-like'
LINE = f'{SECTION} .likers-btn'
ALLOWED = ['HTTP 500', 'HTTP 403', 'HTTP 429', 'HTTP 404', 'HTTP 503', 'HTTP 409']
FAULT_TEXT = {
    'network': 'Brak sieci — polubienie nie zostało zmienione.',
    'server': 'Serwer nie odpowiada — polubienie nie zostało zmienione.',
    'forbidden': 'Nie udało się zmienić polubienia — brak uprawnień.',
    'rate': 'Zbyt wiele zapisów. Spróbuj ponownie za chwilę.',
    'not_linked': 'Twoje konto nie jest powiązane z kartą w drzewie — polubienie nie zostało zmienione.',
}
RED, TEXT, GROUND = 'rgb(180, 70, 58)', 'rgb(156, 58, 48)', 'rgb(251, 239, 236)'  # #b4463a, #9c3a30, the light red ground


def setUpModule():
    test_e2e.setUpModule()


def tearDownModule():
    test_e2e.tearDownModule()


def plural(lang, count):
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
    return f"{count} {LOCALES[lang][f'like.{plural(lang, count)}']}"


class Likes(test_e2e.FamilyCase):
    PAGE_GLOBALS = test_e2e.FamilyAccount.PAGE_GLOBALS

    def reader(self, account='member', enabled=True, sign_in=False, lang=None, viewport=test_e2e.DESKTOP, mobile=False, prepare=None, **kwargs):
        """The family mode of `account` with the stories API on (or off); `prepare(mock)` puts likes and links on the server before the page opens."""
        ui = self.family(viewport=viewport, mobile=mobile, **kwargs)
        ui.allowed = list(ALLOWED)
        ui.mock.stories_enabled = enabled
        if prepare:
            prepare(ui.mock)
        if sign_in:
            ui.open()
            ui.sign_in(account)
        else:
            ui.seed(account)
            if lang:
                ui.page.evaluate('lang => localStorage.setItem("genealogy-language", lang)', lang)
            ui.open()
        ui.wait_family()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        return ui

    @staticmethod
    def put_likes(mock, story_id, persons, linked=True):
        """The server holds the likes of these cards (old first); each card gets an account unless `linked` is False."""
        mock.likes[story_id] = {}
        for index, person in enumerate(persons):
            mock.likes[story_id][person] = {'personId': person, 'createdAt': f'2026-11-{10 + index:02d}T10:00:00.000Z'}
            if linked:
                mock.links.setdefault(f'u-fan-{person}', person)

    def open_person(self, ui, person=ME):
        if ui.dialog_open():
            ui.page.click('#close-person')
        ui.open_details(person)
        ui.page.wait_for_function('() => { const s = document.querySelector("#person-details [data-stories-section]"); return s && !s.hasAttribute("aria-busy"); }')

    def open_story(self, ui, title=VACATION, person=ME):
        """The full story and its likes, answered."""
        self.open_person(ui, person)
        ui.page.locator('#person-details .story-row', has=ui.page.locator('.story-row-title', has_text=title)).first.click()
        expect(ui.page.locator('#story-title')).to_have_text(title)
        ui.page.wait_for_function('() => { const s = document.querySelector("#person-details .story-likes"); return s && s.getAttribute("aria-busy") === "false"; }')
        return ui.page.locator(SECTION)

    def open_card(self, ui, story_id):
        """A story from its card in the tab «Rodzinne historie» (no limit of three rows)."""
        if ui.dialog_open():
            ui.page.click('#close-person')
        if not ui.page.locator('#stories-tab').count():
            ui.page.click('#view-switch button[data-view="stories"]')
        ui.page.locator(f'#stories-tab .story-card[data-story-id="{story_id}"] .story-card-open').click()
        ui.page.wait_for_function('() => { const s = document.querySelector("#person-details .story-likes"); return s && s.getAttribute("aria-busy") === "false"; }')
        return ui.page.locator(SECTION)

    def state(self, ui):
        ui.page.mouse.move(0, 0)
        ui.page.wait_for_timeout(250)  # the ground of a button fades (transition of 120 ms)
        return ui.page.evaluate("""() => { const b = document.querySelector('#person-details .story-like'); if (!b) return null; const p = b.querySelector('path'), s = getComputedStyle(b);
            return {pressed: b.getAttribute('aria-pressed'), count: b.dataset.count, label: b.getAttribute('aria-label'), text: b.textContent, fill: getComputedStyle(p).fill,
                    color: s.color, ground: s.backgroundColor, on: b.classList.contains('on')}; }""")

    def server_likes(self, ui, story_id=VACATION_ID):
        return sorted(ui.mock.likes.get(story_id, {}))

    def name(self, ui, person):
        return ui.mock.card_name(person, 'pl')

    def overflow(self, ui):
        return ui.page.evaluate("""() => { const d = document.getElementById('person-dialog'), h = document.documentElement;
            return [Math.max(0, d.scrollWidth - d.clientWidth), Math.max(0, h.scrollWidth - h.clientWidth), Math.max(0, document.body.scrollWidth - document.body.clientWidth)]; }""")

    def api(self, ui, method, path, uid='u-member'):
        return ui.page.evaluate("""async ([method, path, uid]) => { const response = await fetch('https://api.family.test/v1/family-tree' + path,
            {method, headers: {Authorization: 'Bearer token-' + uid}, cache: 'no-store'}); let data = null; try { data = await response.json(); } catch {} return {status: response.status, data}; }""", [method, path, uid])

    def page_text(self, ui):
        return ui.page.evaluate("""async () => document.documentElement.outerHTML + JSON.stringify(window.GENEALOGY) + JSON.stringify({...localStorage})
            + JSON.stringify({...sessionStorage}) + JSON.stringify(await caches.keys())""") + ui.page.evaluate(self.PAGE_GLOBALS)['all']

    def row(self, ui, story_id=VACATION_ID, scope='#person-details'):
        box = ui.page.locator(f'{scope} .story-row[data-story-id="{story_id}"] .story-count-likes')
        return int(box.get_attribute('data-count')), box.get_attribute('data-liked'), box.locator('.sr-only').text_content()

    # ---- TC-STORY-038-01 (criteria 1, 2) -----------------------------------------------------------------------------------
    def test_TC_STORY_038_01_the_heart_is_pressed_and_released_with_the_colours_of_the_design(self):
        ui = self.reader()
        self.open_story(ui)
        button = ui.page.locator(BUTTON)
        expect(button).to_have_count(1)
        before = self.state(ui)
        self.assertEqual((before['pressed'], before['count'], before['fill'], before['on']), ('false', '0', 'none', False))
        self.assertEqual(before['label'], 'Lubię to: 0 polubień')
        button.click()
        expect(button).to_have_attribute('aria-pressed', 'true')
        after = self.state(ui)
        self.assertEqual((after['count'], after['fill'], after['color'], after['ground']), ('1', RED, TEXT, GROUND))
        self.assertEqual(after['label'], 'Lubię to: 1 polubienie')
        self.assertIn('Lubię to · 1', after['text'])
        self.assertEqual(self.server_likes(ui), [ME])
        button.click()
        expect(button).to_have_attribute('aria-pressed', 'false')
        again = self.state(ui)
        self.assertEqual((again['count'], again['fill'], again['on']), ('0', 'none', False))
        self.assertEqual(self.server_likes(ui), [])
        self.assertEqual([item['method'] for item in ui.mock.like_writes()], ['PUT', 'DELETE'])
        self.assertTrue(all(item['url'].endswith(f'/stories/{VACATION_ID}/like') for item in ui.mock.like_writes()))
        self.assertTrue(all(not item.get('body') for item in ui.mock.like_writes()))  # no request body: the liker is the account of the token

    def test_TC_STORY_038_01_every_failure_takes_the_heart_and_the_number_back_with_a_message(self):
        ui = self.reader(prepare=lambda mock: self.put_likes(mock, VACATION_ID, FANS[:2]))
        self.open_story(ui)
        button = ui.page.locator(BUTTON)
        message = ui.page.locator(f'{SECTION} .likes-error')
        self.assertEqual((self.state(ui)['pressed'], self.state(ui)['count']), ('false', '2'))
        cases = [('abort', 'network'), ((500, {'error': 'internal'}), 'server'), ((403, {'error': 'forbidden'}), 'forbidden'), ((429, {'error': 'rate_limited'}), 'rate')]
        for fault, kind in cases:
            with self.subTest(kind=kind):
                ui.mock.write_faults.append(fault)
                hold = ui.mock.hold('api', '/like', method='PUT')
                button.click()
                expect(button).to_have_attribute('aria-pressed', 'true')  # at once: the guess
                self.assertEqual(self.state(ui)['count'], '3')
                ui.mock.release(hold)
                expect(message).to_have_text(FAULT_TEXT[kind])
                expect(button).to_have_attribute('aria-pressed', 'false')  # back to what the server said
                self.assertEqual(self.state(ui)['count'], '2')
                self.assertEqual((self.state(ui)['fill'], len(ui.mock.likes[VACATION_ID])), ('none', 2))
        ui.mock.offline = True  # the whole network is gone
        button.click()
        expect(message).to_have_text(FAULT_TEXT['network'])
        expect(button).to_have_attribute('aria-pressed', 'false')
        ui.mock.offline = False
        button.click()  # the next try works and clears the message
        expect(button).to_have_attribute('aria-pressed', 'true')
        expect(message).to_have_text('')
        self.assertEqual(self.state(ui)['count'], '3')
        # a failure of the release goes back to the pressed heart
        ui.mock.write_faults.append((503, {'error': 'unavailable'}))
        button.click()
        expect(message).to_have_text(FAULT_TEXT['server'])
        expect(button).to_have_attribute('aria-pressed', 'true')
        self.assertEqual((self.state(ui)['count'], self.state(ui)['fill']), ('3', RED))

    def test_TC_STORY_038_01_a_link_lost_meanwhile_gives_the_notice_in_the_place_of_the_heart(self):
        ui = self.reader()
        self.open_story(ui)
        ui.mock.links.pop('u-member')
        ui.page.locator(BUTTON).click()
        expect(ui.page.locator(f'{SECTION} .likes-error')).to_have_text(FAULT_TEXT['not_linked'])
        expect(ui.page.locator(f'{SECTION} .self-link-notice')).to_have_count(1)  # the account is asked again: no heart, the notice
        self.assertEqual(ui.page.locator(BUTTON).count(), 0)
        self.assertEqual(ui.mock.likes.get(VACATION_ID, {}), {})

    # ---- TC-STORY-038-02 (criterion 3, at the level of the interface) ------------------------------------------------------
    def test_TC_STORY_038_02_quick_presses_end_in_the_last_press_with_one_like(self):
        ui = self.reader()
        self.open_story(ui)
        hold = ui.mock.hold('api', '/like', method='PUT')
        ui.page.evaluate("() => { const b = document.querySelector('#person-details .story-like'); for (let i = 0; i < 5; i++) b.click(); }")
        ui.page.wait_for_timeout(100)
        self.assertEqual(len(hold['routes']), 1)  # one request in flight, the other presses only change what is wanted
        self.assertEqual((self.state(ui)['pressed'], self.state(ui)['count']), ('true', '1'))
        ui.mock.release(hold)
        expect(ui.page.locator(BUTTON)).to_have_attribute('aria-pressed', 'true')
        ui.page.wait_for_timeout(200)
        self.assertEqual(self.server_likes(ui), [ME])
        self.assertEqual([item['method'] for item in ui.mock.like_writes()], ['PUT'])
        self.assertEqual(self.state(ui)['count'], '1')
        # an even number of quick presses: the heart is released after the like has been made
        hold = ui.mock.hold('api', '/like', method='DELETE')
        ui.page.evaluate("() => { const b = document.querySelector('#person-details .story-like'); for (let i = 0; i < 4; i++) b.click(); }")
        ui.page.wait_for_timeout(100)
        ui.mock.release(hold)
        ui.page.wait_for_timeout(300)
        expect(ui.page.locator(BUTTON)).to_have_attribute('aria-pressed', 'true')  # 4 presses: the same state as before
        self.assertEqual(self.server_likes(ui), [ME])
        self.assertEqual(len(ui.mock.like_writes()), 3)  # PUT, DELETE (first press of the four), PUT (the last)

    def test_TC_STORY_038_02_two_accounts_of_one_card_are_one_liker(self):
        def prepare(mock):
            mock.links['u-member2'] = ME  # A2 is linked to the card of A by an admin
            self.put_likes(mock, VACATION_ID, [ME, FANS[1]])
        ui = self.reader('member2', prepare=prepare)
        self.open_story(ui)
        ui.page.wait_for_function('() => document.querySelector("#person-details .story-like")')
        pressed = self.state(ui)
        self.assertEqual((pressed['pressed'], pressed['count']), ('true', '2'))  # step 3: A2 sees the heart of A as set, the same number
        expect(ui.page.locator(LINE)).to_contain_text(self.name(ui, ME))
        ui.page.locator(BUTTON).click()  # step 4: the same like is taken off
        expect(ui.page.locator(BUTTON)).to_have_attribute('aria-pressed', 'false')
        self.assertEqual(self.state(ui)['count'], '1')
        self.assertEqual(self.server_likes(ui), [FANS[1]])
        read = self.api(ui, 'GET', f'/stories/{VACATION_ID}/likes', 'u-member')  # A reads it again: no like of the card, one less
        self.assertEqual((read['data']['likeCount'], read['data']['likedByMe']), (1, False))
        ui.page.locator(BUTTON).click()  # step 5: A2 likes again and A is the same card: one like of the card
        expect(ui.page.locator(BUTTON)).to_have_attribute('aria-pressed', 'true')
        self.assertEqual(self.server_likes(ui), sorted([ME, FANS[1]]))
        again = self.api(ui, 'PUT', f'/stories/{VACATION_ID}/like', 'u-member')
        self.assertEqual((again['status'], again['data']), (200, {'likeCount': 2, 'likedByMe': True}))
        self.assertEqual(len(ui.mock.likes[VACATION_ID]), 2)

    # ---- TC-STORY-038-03 (criterion 4) -------------------------------------------------------------------------------------
    def test_TC_STORY_038_03_the_line_of_the_likers_for_0_1_2_3_and_9_and_a_family_member_without_a_card(self):
        def prepare(mock):
            self.put_likes(mock, STORY_IDS[1], FANS[:1])
            self.put_likes(mock, STORY_IDS[2], FANS[:2])
            self.put_likes(mock, STORY_IDS[3], FANS[:3])
            self.put_likes(mock, STORY_IDS[4], FANS[:9])
            self.put_likes(mock, STORY_IDS[0], [FANS[0], 'person_0012'], linked=False)  # nobody has these cards: both are unnamed
            mock.links['u-fan-person_0001'] = 'person_0001'
        ui = self.reader(prepare=prepare)
        names = [self.name(ui, person) for person in FANS]
        ui.page.click('#view-switch button[data-view="stories"]')
        expect(ui.page.locator('#stories-tab .story-card')).not_to_have_count(0)
        expected = {1: names[0], 2: f'{names[0]} i {names[1]}', 3: f'{names[0]}, {names[1]} i jeszcze 1', 4: f'{names[0]}, {names[1]} i jeszcze 7'}
        for story_id, key in zip(STORY_IDS[1:], (1, 2, 3, 4)):
            with self.subTest(story=story_id):
                self.open_card(ui, story_id)
                expect(ui.page.locator(LINE)).to_have_text(expected[key])
                ui.page.click('#close-person')
        # 0: no line at all
        ui.mock.likes.pop(STORY_IDS[1])
        self.open_card(ui, STORY_IDS[1])
        expect(ui.page.locator(LINE)).to_be_hidden()
        self.assertEqual(ui.page.locator(f'{SECTION} .likers').count(), 1)
        expect(ui.page.locator(f'{SECTION} .likers')).to_be_hidden()
        ui.page.click('#close-person')
        # two cards the tree does not know: «Członek rodziny», counted but never named; the one named is first
        self.open_card(ui, STORY_IDS[0])
        self.assertEqual(ui.page.locator(LINE).text_content(), f'{self.name(ui, ADMIN)} i jeszcze 1' if ADMIN == FANS[0] else self.fail('the first fan is the admin card'))
        ui.page.click('#close-person')

    def test_TC_STORY_038_03_the_list_opens_by_a_press_and_closes_by_escape_or_a_press_outside_with_the_focus_back(self):
        ui = self.reader(prepare=lambda mock: (self.put_likes(mock, VACATION_ID, FANS[:4]), mock.likes[VACATION_ID].update({'person_0012': {'personId': 'person_0012', 'createdAt': '2026-12-01T10:00:00.000Z'}})))
        self.open_story(ui)
        line, box = ui.page.locator(LINE), ui.page.locator(f'{SECTION} .likers')
        expect(line).to_have_attribute('aria-expanded', 'false')
        expect(box).to_be_hidden()
        line.click()
        expect(box).to_be_visible()
        expect(line).to_have_attribute('aria-expanded', 'true')
        self.assertEqual(box.locator('li').count(), 5)
        self.assertEqual(box.locator('li .mini-card').count(), 4)  # the people of the tree are mini cards
        self.assertEqual(box.locator('li .mini-member').text_content(), 'Członek rodziny')  # the fifth card is nobody's: a caption, no card, no portrait, no link
        self.assertEqual(box.locator('li .mini-member').evaluate('e => getComputedStyle(e).color'), ui.page.evaluate("() => { const e = document.createElement('span'); e.style.color = 'var(--muted)'; document.body.append(e); const c = getComputedStyle(e).color; e.remove(); return c; }"))
        self.assertEqual(box.locator('li:last-child a, li:last-child img, li:last-child .mini-card').count(), 0)
        ui.page.keyboard.press('Escape')  # closes the list only: in the full story Escape would go back
        expect(box).to_be_hidden()
        expect(ui.page.locator('#story-title')).to_have_text(VACATION)
        self.assertTrue(ui.page.evaluate('document.activeElement.classList.contains("likers-btn")'))
        expect(line).to_have_attribute('aria-expanded', 'false')
        line.click()
        expect(box).to_be_visible()
        ui.page.locator('#story-title').click()  # a press outside
        expect(box).to_be_hidden()
        ui.page.wait_for_function('document.activeElement.classList.contains("likers-btn")')  # the focus is back on the line
        line.click()
        line.click()  # the line closes it too
        expect(box).to_be_hidden()
        line.click()
        box.locator('.likers-close').click()
        expect(box).to_be_hidden()
        self.assertTrue(ui.page.evaluate('document.activeElement.classList.contains("likers-btn")'))
        ui.page.keyboard.press('Escape')  # the list is closed: Escape goes back from the full story, as before
        expect(ui.page.locator('#story-title')).to_have_count(0)

    def test_TC_STORY_038_03_a_press_outside_the_list_keeps_the_focus_of_what_was_pressed(self):
        ui = self.reader(prepare=lambda mock: self.put_likes(mock, VACATION_ID, FANS[:3]))
        self.open_story(ui)
        line, box = ui.page.locator(LINE), ui.page.locator(f'{SECTION} .likers')
        for target, check in ((f'#person-details .comment-input', 'comment-input'), (BUTTON, 'story-like')):
            line.click()
            expect(box).to_be_visible()
            ui.page.locator(target).click()
            expect(box).to_be_hidden()
            ui.page.wait_for_timeout(150)
            self.assertTrue(ui.page.evaluate(f'document.activeElement.classList.contains("{check}")'), check)  # the pressed control keeps its focus
            expect(ui.page.locator(f'{SECTION} .likers-btn')).not_to_be_focused()
        line.click()
        ui.page.locator('#story-title').click()  # a plain area: the focus goes back to the line
        ui.page.wait_for_function('document.activeElement.classList.contains("likers-btn")')

    def test_TC_STORY_038_01_the_message_is_a_live_region_that_stays_rendered(self):
        ui = self.reader()
        self.open_story(ui)
        message = ui.page.locator(f'{SECTION} .likes-error')
        self.assertEqual((message.count(), message.get_attribute('role'), message.text_content(), message.get_attribute('hidden')), (1, 'alert', '', None))
        ui.mock.write_faults.append((500, {'error': 'x'}))
        ui.page.locator(BUTTON).click()
        expect(message).to_have_text(FAULT_TEXT['server'])
        ui.page.locator(BUTTON).click()
        expect(message).to_have_text('')

    def test_TC_STORY_038_01_the_retry_of_the_list_refreshes_the_state(self):
        ui = self.reader(prepare=lambda mock: self.put_likes(mock, VACATION_ID, FANS[:2]))
        self.open_person(ui)
        ui.mock.api_fault = lambda path: (503, {'error': 'unavailable'}) if path.endswith('/likes') else None
        ui.page.locator(f'#person-details .story-row[data-story-id="{VACATION_ID}"]').click()
        expect(ui.page.locator(f'{SECTION} .likes-error .likes-retry')).to_be_visible()
        ui.page.locator(BUTTON).click()  # a press while the list is not known
        expect(ui.page.locator(BUTTON)).to_have_attribute('aria-pressed', 'true')
        ui.page.wait_for_timeout(300)
        ui.mock.api_fault = None
        ui.mock.likes[VACATION_ID].pop(ME)  # somebody took the like off at the server meanwhile
        ui.mock.likes[VACATION_ID][FANS[4]] = {'personId': FANS[4], 'createdAt': '2026-12-01T10:00:00.000Z'}
        ui.page.locator(f'{SECTION} .likes-retry').click()
        ui.page.wait_for_function('() => document.querySelector("#person-details .story-likes")?.getAttribute("aria-busy") === "false"')
        self.assertEqual((self.state(ui)['pressed'], self.state(ui)['count']), ('false', '3'))  # the state of the server, not the old one

    def test_TC_STORY_038_03_a_press_on_a_person_of_the_list_opens_that_person_in_the_tree(self):
        ui = self.reader(prepare=lambda mock: self.put_likes(mock, VACATION_ID, FANS[1:3]))
        self.open_story(ui)
        ui.page.locator(LINE).click()
        ui.page.locator(f'{SECTION} .likers .mini-card[data-person-id="{FANS[1]}"]').click()
        expect(ui.page.locator('#person-name')).to_contain_text(self.name(ui, FANS[1]).split()[0])

    # ---- TC-STORY-038-04 (criteria 6, 7) -----------------------------------------------------------------------------------
    def test_TC_STORY_038_04_details_and_the_tab_show_only_the_heart_and_the_number_the_same_as_the_full_story(self):
        ui = self.reader(prepare=lambda mock: (self.put_likes(mock, VACATION_ID, [ME, FANS[1], FANS[2]]), self.put_likes(mock, STORY_IDS[1], FANS[:2])))
        self.open_person(ui)
        others = [item for item in ui.page.eval_on_selector_all('#person-details .story-row', 'els => els.map(e => e.dataset.storyId)') if item != VACATION_ID]
        other, empty = others[0], others[1]  # Details shows the three newest stories of the person
        ui.mock.likes[other] = {person: {'personId': person, 'createdAt': f'2026-11-1{index}T10:00:00.000Z'} for index, person in enumerate(FANS[:2])}
        ui.page.click('#close-person')
        self.open_person(ui)
        self.assertEqual(self.row(ui), (3, 'true', '3 polubienia, Twoje polubienie'))
        self.assertEqual(self.row(ui, other), (2, 'false', '2 polubienia'))
        self.assertEqual(self.row(ui, empty), (0, 'false', '0 polubień'))  # 0 is shown too
        heart = ui.page.locator(f'#person-details .story-row[data-story-id="{VACATION_ID}"] .story-count-likes path')
        self.assertEqual(heart.evaluate('e => getComputedStyle(e).fill'), RED)  # filled red: I have liked it
        self.assertEqual(ui.page.locator(f'#person-details .story-row[data-story-id="{other}"] .story-count-likes path').evaluate('e => getComputedStyle(e).fill'), 'none')
        self.assertEqual(ui.page.locator('#person-details .story-row .story-like, #person-details .story-row .likers-btn, #person-details .story-row .likers').count(), 0)
        order = ui.page.eval_on_selector(f'#person-details .story-row[data-story-id="{VACATION_ID}"] .story-row-counts', 'e => [...e.children].map(c => c.className.includes("likes") ? "likes" : "comments")')
        self.assertEqual(order, ['likes', 'comments'])  # the likes before the comments
        ui.page.click('#close-person')
        ui.page.click('#view-switch button[data-view="stories"]')
        card = ui.page.locator(f'#stories-tab .story-card[data-story-id="{VACATION_ID}"] .story-count-likes')
        expect(card).to_have_attribute('data-count', '3')
        expect(card).to_have_attribute('data-liked', 'true')
        self.assertEqual(ui.page.locator('#stories-tab .story-like, #stories-tab .likers-btn').count(), 0)
        ui.page.locator(f'#stories-tab .story-card[data-story-id="{VACATION_ID}"] .story-card-open').click()
        ui.page.wait_for_function('() => document.querySelector("#person-details .story-likes")?.getAttribute("aria-busy") === "false"')
        self.assertEqual((self.state(ui)['count'], self.state(ui)['pressed']), ('3', 'true'))  # the same in the full story
        ui.page.locator(BUTTON).click()  # taken off in the full story: the card follows
        expect(ui.page.locator(BUTTON)).to_have_attribute('aria-pressed', 'false')
        ui.page.click('#close-person')
        card = ui.page.locator(f'#stories-tab .story-card[data-story-id="{VACATION_ID}"] .story-count-likes')
        expect(card).to_have_attribute('data-count', '2')
        expect(card).to_have_attribute('data-liked', 'false')
        # reopened from Details: the rows are read again and say the same
        ui.page.click('#view-switch button[data-view="tree"]')
        self.open_person(ui)
        self.assertEqual(self.row(ui), (2, 'false', '2 polubienia'))
        ui.page.locator(f'#person-details .story-row[data-story-id="{VACATION_ID}"]').click()
        ui.page.wait_for_function('() => document.querySelector("#person-details .story-likes")?.getAttribute("aria-busy") === "false"')
        self.assertEqual(self.state(ui)['count'], '2')
        ui.page.locator(BUTTON).click()
        expect(ui.page.locator(BUTTON)).to_have_attribute('aria-pressed', 'true')
        ui.page.click('#story-back')  # back to Details: the row follows without asking the list again
        self.assertEqual(self.row(ui), (3, 'true', '3 polubienia, Twoje polubienie'))

    def test_TC_STORY_038_04_an_account_without_a_link_sees_the_number_and_the_likers_and_one_notice_instead_of_the_heart(self):
        ui = self.reader('member2', sign_in=True, prepare=lambda mock: self.put_likes(mock, VACATION_ID, FANS[:3]))
        self.open_story(ui)
        self.assertEqual(ui.page.locator(BUTTON).count(), 0)  # no heart
        fixed = ui.page.locator(f'{SECTION} .like-static')
        expect(fixed).to_be_visible()
        self.assertEqual(fixed.get_attribute('data-count'), '3')
        self.assertEqual(fixed.locator('.sr-only').text_content(), '3 polubienia')
        names = [self.name(ui, person) for person in FANS[:2]]
        expect(ui.page.locator(LINE)).to_have_text(f'{names[0]}, {names[1]} i jeszcze 1')
        ui.page.locator(LINE).click()
        expect(ui.page.locator(f'{SECTION} .likers li')).to_have_count(3)
        ui.page.keyboard.press('Escape')
        notice = ui.page.locator(f'{SECTION} .self-link-notice')
        expect(notice).to_have_count(1)
        expect(notice.locator('p')).to_have_text(test_e2e.NOTICE)
        expect(notice.locator('button')).to_have_text(test_e2e.LINK_BUTTON)
        self.assertEqual(ui.page.locator('.self-link-notice').count(), 1)  # one notice on the screen: the comments have none of their own
        self.assertEqual(ui.page.locator('#person-details .comment-form').count(), 0)
        self.assertTrue(notice.locator('button').evaluate('e => e.getBoundingClientRect().height >= 44'))
        self.assertEqual(ui.mock.like_writes(), [])
        # TC-STORY-031-04 step 1: after the link the heart comes at once, no reload, and it works
        before = len(ui.mock.requests('api', '/tree')) + len(ui.mock.requests('api', '/people'))
        notice.locator('button').click()
        dialog = ui.page.locator('#self-link-dialog')
        dialog.locator('#self-link-query').fill('Michał')
        dialog.locator(f'.self-link-results .mini-card[data-person-id="{WITHOUT_CARD}"]').click()
        dialog.locator('[data-part="save"]').click()
        expect(dialog).to_have_count(0)
        expect(ui.page.locator(BUTTON)).to_have_count(1)
        self.assertEqual(ui.page.locator('.self-link-notice').count(), 0)
        self.assertEqual(ui.page.locator(f'{SECTION} .like-static').is_visible(), False)  # the heart shows the number now
        self.assertEqual(len(ui.mock.requests('api', '/tree')) + len(ui.mock.requests('api', '/people')), before)
        ui.page.locator(BUTTON).click()
        expect(ui.page.locator(BUTTON)).to_have_attribute('aria-pressed', 'true')
        self.assertEqual(self.state(ui)['count'], '4')
        self.assertIn(WITHOUT_CARD, ui.mock.likes[VACATION_ID])

    # ---- TC-STORY-038-06 (criterion 10) ------------------------------------------------------------------------------------
    def test_TC_STORY_038_06_a_guest_and_a_switched_off_flag_make_no_request_and_show_nothing(self):
        ui = self.family(base=test_e2e.URL_FAMILY_V3).open()  # the older guest page opens Details from the site (snapshot v3 of before STORY-040)
        ui.open_details(ME)
        self.assertEqual(ui.mock.log, [])
        self.assertEqual(ui.page.locator('.story-likes, .story-like, .likers-btn, .story-count-likes').count(), 0)
        self.assertNotIn('/like', ' '.join(url for url in ui.requests if 'api.family.test' in url))
        ui2 = self.reader(enabled=False)
        ui2.open_details(ME)
        self.assertEqual(ui2.mock.requests('api', '/like'), [])
        self.assertEqual(ui2.page.locator('.story-likes, .story-count-likes').count(), 0)

    def test_TC_STORY_038_06_a_sign_out_and_another_account_leave_nothing_of_the_likes(self):
        ui = self.reader(prepare=lambda mock: self.put_likes(mock, VACATION_ID, [ME, FANS[1], FANS[2]]))
        self.open_story(ui)
        line_text = ui.page.locator(LINE).text_content()
        self.assertIn(self.name(ui, FANS[1]), line_text)
        ui.page.locator(LINE).click()
        self.assertIn('class="likers', self.page_text(ui))  # the check below can see what it looks for
        ui.page.evaluate("document.getElementById('family-sign-out').click()")  # the open panel covers the header
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0')
        text = self.page_text(ui)
        for marker in ('class="story-likes', 'class="story-like', 'class="likers', 'like-static', 'story-count-likes', 'likeCount', 'likedByMe', 'familyTree/story-like@1', line_text):
            self.assertNotIn(marker, text, marker)
        state = ui.storage_state()
        self.assertEqual((state['session'], state['indexed'], state['caches']), ([], 0, []))
        self.assertEqual([key for key in state['local'] if 'like' in key.lower()], [])
        # another account signs in: nothing of the first one is on its screen
        ui.sign_in('admin')
        ui.wait_family()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        self.assertNotIn(line_text, self.page_text(ui))
        self.open_story(ui)
        self.assertEqual((self.state(ui)['pressed'], self.state(ui)['count']), ('false', '3'))  # the admin has not liked it; the number is the server's
        self.assertEqual(self.server_likes(ui), sorted([ME, FANS[1], FANS[2]]))

    def test_TC_STORY_038_06_leaving_the_story_leaves_no_like_in_the_page(self):
        ui = self.reader(prepare=lambda mock: self.put_likes(mock, VACATION_ID, FANS[:3]))
        self.open_story(ui)
        ui.page.locator(LINE).click()
        ui.page.click('#story-back')
        text = self.page_text(ui)
        for marker in ('class="story-likes', 'class="likers', 'like-static'):
            self.assertNotIn(marker, text, marker)
        # a story deleted at the server leaves its likes with it
        self.assertIn(VACATION_ID, ui.mock.likes)
        ui.mock.stories.pop(VACATION_ID)
        ui.mock.likes.pop(VACATION_ID, None)
        self.assertEqual(self.api(ui, 'GET', f'/stories/{VACATION_ID}/likes')['status'], 404)

    # ---- TC-STORY-038-07 (criterion 11) ------------------------------------------------------------------------------------
    @retry_once
    def test_TC_STORY_038_07_four_languages_names_the_line_the_list_and_the_messages(self):
        for lang in ('ru', 'en', 'uk', 'pl'):
            with self.subTest(lang=lang):
                L = LOCALES[lang]
                ui = self.reader(lang=lang, prepare=lambda mock: self.put_likes(mock, VACATION_ID, FANS[:3]))
                self.open_story(ui)
                button = ui.page.locator(BUTTON)
                expect(button).to_have_attribute('aria-label', f"{L['Lubię to']}: {count_text(lang, 3)}")
                expect(button).to_have_attribute('aria-pressed', 'false')
                expect(button).to_contain_text(f"{L['Lubię to']} · 3")
                names = [ui.mock.card_name(person, lang) for person in FANS[:2]]
                expect(ui.page.locator(LINE)).to_have_text(L['{a}, {b} i jeszcze {n}'].replace('{a}', names[0]).replace('{b}', names[1]).replace('{n}', '1'))
                self.assertIn(L['Pokaż, kto polubił'], ui.page.locator(LINE).get_attribute('aria-label'))
                ui.page.locator(LINE).click()
                expect(ui.page.locator(f'{SECTION} .likers')).to_have_attribute('aria-label', L['Polubienia ({value})'].replace('{value}', '3'))
                expect(ui.page.locator(f'{SECTION} .likers-close')).to_have_attribute('aria-label', L['Zamknij'])
                ui.page.keyboard.press('Escape')
                ui.mock.write_faults.append('abort')
                button.click()
                expect(ui.page.locator(f'{SECTION} .likes-error')).to_have_text(L[FAULT_TEXT['network']])
                ui.mock.write_faults.append((500, {'error': 'x'}))
                button.click()
                expect(ui.page.locator(f'{SECTION} .likes-error')).to_have_text(L[FAULT_TEXT['server']])
                button.click()
                expect(button).to_have_attribute('aria-pressed', 'true')
                expect(button).to_have_attribute('aria-label', f"{L['Lubię to']}: {count_text(lang, 4)}")
                ui.page.click('#story-back')
                self.assertEqual(self.row(ui)[2], f"{count_text(lang, 4)}, {L['Twoje polubienie']}")
                ui.close()
                self.ui = None

    @retry_once
    def test_TC_STORY_038_07_widths_the_touch_targets_and_no_horizontal_scroll(self):
        for size, mobile in SIZES:
            with self.subTest(size=size):
                ui = self.reader(viewport=size, mobile=mobile, prepare=lambda mock: self.put_likes(mock, VACATION_ID, FANS[:9]))
                self.open_story(ui)
                ui.page.locator(LINE).click()
                self.assertEqual(self.overflow(ui), [0, 0, 0])
                small = ui.page.evaluate("""() => [...document.querySelectorAll('#person-details .story-like, #person-details .likers-btn, #person-details .likers-close, #person-details .likers .mini-card')]
                    .map(e => { const r = e.getBoundingClientRect(); return [e.className, Math.round(r.width), Math.round(r.height)]; }).filter(([, w, h]) => w < 44 || h < 44)""")
                self.assertEqual(small, [])
                inside = ui.page.evaluate("""() => { const r = document.querySelector('#person-details .likers').getBoundingClientRect(), d = document.getElementById('person-dialog').getBoundingClientRect();
                    return r.left >= d.left - 0.5 && r.right <= d.right + 0.5; }""")
                self.assertTrue(inside)
                ui.page.keyboard.press('Escape')
                ui.page.locator(BUTTON).click()
                expect(ui.page.locator(BUTTON)).to_have_attribute('aria-pressed', 'true')
                self.assertEqual(self.overflow(ui), [0, 0, 0])
                ui.close()
                self.ui = None

    @retry_once
    def test_TC_STORY_038_07_the_keyboard_path_tab_space_and_enter_with_a_visible_focus(self):
        ui = self.reader(prepare=lambda mock: self.put_likes(mock, VACATION_ID, FANS[:3]))
        self.open_story(ui)
        ui.page.locator(BUTTON).focus()
        ring = ui.page.evaluate("() => { const s = getComputedStyle(document.activeElement); return [s.outlineStyle, s.outlineWidth]; }")
        ui.page.keyboard.press('Shift+Tab')
        ui.page.keyboard.press('Tab')  # a keyboard focus (focus-visible)
        ring = ui.page.evaluate("() => { const s = getComputedStyle(document.activeElement); return [document.activeElement.className, s.outlineStyle, s.outlineWidth]; }")
        self.assertEqual(ring[0], 'story-like')
        self.assertEqual(ring[1:], ['solid', '3px'])
        ui.page.keyboard.press('Space')
        expect(ui.page.locator(BUTTON)).to_have_attribute('aria-pressed', 'true')
        ui.page.keyboard.press('Enter')
        expect(ui.page.locator(BUTTON)).to_have_attribute('aria-pressed', 'false')
        self.assertTrue(ui.page.evaluate('document.activeElement.classList.contains("story-like")'))  # the focus stays on the heart
        ui.page.keyboard.press('Tab')
        self.assertTrue(ui.page.evaluate('document.activeElement.classList.contains("likers-btn")'))
        ui.page.keyboard.press('Enter')
        expect(ui.page.locator(f'{SECTION} .likers')).to_be_visible()
        self.assertTrue(ui.page.evaluate('document.activeElement.classList.contains("likers-close")'))  # the list takes the focus
        ui.page.keyboard.press('Escape')
        self.assertTrue(ui.page.evaluate('document.activeElement.classList.contains("likers-btn")'))
        ui.page.wait_for_timeout(300)
        self.assertEqual([item['method'] for item in ui.mock.like_writes()], ['PUT', 'DELETE'])


if __name__ == '__main__':
    unittest.main()
