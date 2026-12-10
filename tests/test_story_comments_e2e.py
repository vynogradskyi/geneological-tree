"""Browser tests of the comments on family stories (STORY-037): the list and the form of the full story, sending with every kind of failure and
the retry, deleting with the inline confirmation, text only, the counters of the rows and cards, the account without a link, the guest, sign-out,
four languages, the widths of the phone and the desktop, the phone keyboard and the keyboard path (synthetic data only).

Run: python3 tests/test_story_comments_e2e.py [-k name]. The page, the mock API and the accounts are those of tests/test_e2e.py (FamilyCase,
FamilyPage, tests/family_mock.py); the stories and comments are tests/fixtures/stories/e2e.json: the story «Wakacje z wnuczką» has three comments
(admin, member, and u-gone whose card left the tree), «Anna: trzecia historia» one of the unlinked member2 with markup, line breaks and a word of
80 characters. TC-STORY-037-04 (the rights of the server) and the export and the restore of TC-STORY-037-06 are checked in platform.
Manual (not run here, the owner cannot run it): M-STORY-037-01 the keyboard of a real phone (iOS Safari, Android Chrome) does not cover the field
and «Wyślij».
"""
import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_mock
import test_e2e
from playwright.sync_api import expect

ROOT = Path(__file__).resolve().parents[1]
PREFIX = family_mock.PREFIX
LOCALES = {lang: json.loads((ROOT / 'locales' / f'{lang}.json').read_text(encoding='utf-8')) for lang in ('pl', 'ru', 'en', 'uk')}
ME, ADMIN, WITHOUT_CARD = 'person_0003', 'person_0001', 'person_0011'  # the card of `member`, of `admin`, and one nobody has (Michał)
VACATION, THIRD, FIRST = 'Wakacje z wnuczką', 'Anna: trzecia historia', 'Anna: pierwsza historia'
VACATION_ID, THIRD_ID = 'e2eStory000000000005', 'e2eStory000000000003'
COMMENTS = {item['id']: item for item in family_mock.COMMENTS}
SIZES = [({'width': 320, 'height': 700}, True), ({'width': 390, 'height': 844}, True), ({'width': 430, 'height': 932}, True),
         ({'width': 844, 'height': 390}, True), (test_e2e.DESKTOP, False)]
SECTION = '#person-details .story-comments'
FAULT_TEXT = {
    'network': 'Brak sieci — komentarz nie został wysłany. Tekst został w polu.',
    'server': 'Serwer nie odpowiada — komentarz nie został wysłany. Tekst został w polu.',
    'forbidden': 'Nie udało się wysłać komentarza — brak uprawnień. Tekst został w polu.',
    'rate': 'Zbyt wiele zapisów. Spróbuj ponownie za chwilę.',
}
ALLOWED = ['HTTP 500', 'HTTP 403', 'HTTP 429', 'HTTP 404', 'HTTP 503', 'HTTP 409']


def setUpModule():
    test_e2e.setUpModule()


def tearDownModule():
    test_e2e.tearDownModule()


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
    return f"{count} {LOCALES[lang][f'comment.{plural(lang, count)}']}"


class Comments(test_e2e.FamilyCase):
    PAGE_GLOBALS = test_e2e.FamilyAccount.PAGE_GLOBALS

    def reader(self, account='member', enabled=True, sign_in=False, lang=None, viewport=test_e2e.DESKTOP, mobile=False, **kwargs):
        """The family mode of `account` with the stories API on (or off)."""
        ui = self.family(viewport=viewport, mobile=mobile, **kwargs)
        ui.allowed = list(ALLOWED)
        ui.mock.stories_enabled = enabled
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

    def open_person(self, ui, person=ME):
        if ui.dialog_open():
            ui.page.click('#close-person')
        ui.open_details(person)
        ui.page.wait_for_function('() => { const s = document.querySelector("#person-details [data-stories-section]"); return s && !s.hasAttribute("aria-busy"); }')
        return ui.page.locator('#person-details [data-stories-section]')

    def open_story(self, ui, title=VACATION, person=ME):
        """The full story and its comments, answered."""
        self.open_person(ui, person)
        ui.page.locator('#person-details .story-row', has=ui.page.locator('.story-row-title', has_text=title)).first.click()
        expect(ui.page.locator('#story-title')).to_have_text(title)
        ui.page.wait_for_function('() => { const s = document.querySelector("#person-details .story-comments"); return s && s.getAttribute("aria-busy") === "false"; }')
        return ui.page.locator(SECTION)

    def ids(self, ui):
        return ui.page.eval_on_selector_all(f'{SECTION} .comment', 'els => els.map(e => e.dataset.commentId)')

    def texts(self, ui):
        return ui.page.eval_on_selector_all(f'{SECTION} .comment-text', 'els => els.map(e => e.textContent)')

    def posts(self, ui):
        return [json.loads(item['body']) for item in ui.mock.comment_writes() if item['method'] == 'POST']

    def deletes(self, ui):
        return [item['url'].rsplit('/', 1)[1] for item in ui.mock.comment_writes() if item['method'] == 'DELETE']

    def type(self, ui, text):
        field = ui.page.locator(f'{SECTION} .comment-input')
        field.fill(text)
        return field

    def send(self, ui):
        ui.page.locator(f'{SECTION} .comment-send').click()

    def muted(self, ui):
        return ui.page.evaluate("() => { const e = document.createElement('span'); e.style.color = 'var(--muted)'; document.body.append(e); const c = getComputedStyle(e).color; e.remove(); return c; }")

    def overflow(self, ui):
        return ui.page.evaluate("""() => { const d = document.getElementById('person-dialog'), h = document.documentElement;
            return [Math.max(0, d.scrollWidth - d.clientWidth), Math.max(0, h.scrollWidth - h.clientWidth), Math.max(0, document.body.scrollWidth - document.body.clientWidth)]; }""")

    def api(self, ui, method, path, uid='u-member', body=None):
        """A request of the page to the API with the token of `uid` (what a script of the family could send around the interface)."""
        return ui.page.evaluate("""async ([method, path, uid, body]) => { const response = await fetch('https://api.family.test/v1/family-tree' + path,
            {method, headers: {Authorization: 'Bearer token-' + uid, ...(body ? {'Content-Type': 'application/json'} : {})}, body: body ? JSON.stringify(body) : undefined, cache: 'no-store'});
            let data = null; try { data = await response.json(); } catch {} return {status: response.status, data}; }""", [method, path, uid, body])

    def page_text(self, ui):
        """Everything of the page, the browser storage and the page globals where a comment could be left."""
        return ui.page.evaluate("""async () => document.documentElement.outerHTML + JSON.stringify(window.GENEALOGY) + JSON.stringify({...localStorage})
            + JSON.stringify({...sessionStorage}) + JSON.stringify(await caches.keys())""") + ui.page.evaluate(self.PAGE_GLOBALS)['all']

    # ---- TC-STORY-037-01 (criteria 1, 4) -----------------------------------------------------------------------------------
    def test_TC_STORY_037_01_the_list_the_oldest_first_with_authors_and_no_edit_or_reply(self):
        ui = self.reader()
        section = self.open_story(ui)
        expect(section.locator('.comments-title')).to_have_text('Komentarze (3)')
        self.assertEqual(self.ids(ui), ['e2eComment0000000001', 'e2eComment0000000002', 'e2eComment0000000003'])  # the oldest first
        rows = section.locator('.comment')
        expect(rows.nth(0).locator('.mini-card')).to_have_attribute('data-person-id', ADMIN)  # the card of the author, as in the story
        expect(rows.nth(1).locator('.mini-card')).to_have_attribute('data-person-id', ME)
        for index, text in enumerate(('Pamiętam ten wyjazd nad morze.\nByło pięknie.', 'Dziękuję! Zdjęcia znajdę w pudle.', 'Це було чудове літо.')):
            self.assertEqual(rows.nth(index).locator('.comment-text').text_content(), text)
        expect(rows.nth(0).locator('.comment-date')).to_have_text('5 listopada 2026')
        # only the own comment is marked «ty» and has «Usuń»; an author whose card left the tree is «Członek rodziny» in --muted, no card, no link
        self.assertEqual(section.locator('.comment-you').count(), 1)
        expect(rows.nth(1).locator('.comment-you')).to_have_text('ty')
        self.assertEqual(section.locator('.comment-delete').count(), 1)
        expect(rows.nth(1).locator('.comment-delete')).to_have_text('Usuń')
        gone = rows.nth(2).locator('.mini-member')
        expect(gone).to_have_text('Członek rodziny')
        self.assertEqual(gone.evaluate('e => getComputedStyle(e).color'), self.muted(ui))
        self.assertEqual(rows.nth(2).locator('.mini-card, img, a, .mini-card-avatar').count(), 0)
        # no edit, no reply: nothing of the kind in the interface
        labels = ' '.join(section.locator('button').evaluate_all('els => els.map(e => e.textContent + " " + (e.getAttribute("aria-label") || ""))'))
        for word in ('Edytuj', 'Odpowiedz', 'Odpowiedź', 'Zmień', 'Polub'):
            self.assertNotIn(word, labels)
        self.assertEqual(section.locator('[contenteditable], .comment [role="textbox"], .comment textarea').count(), 0)
        # ...and none for the server: a change of a comment around the interface is refused (no route), the text is as it was
        before = json.loads(json.dumps(ui.mock.comments))
        mine = f'/stories/{VACATION_ID}/comments/e2eComment0000000002'
        for method in ('PUT', 'PATCH'):
            result = self.api(ui, method, mine, 'u-member', {'body': 'Podmienione'})
            self.assertEqual(result['status'], 404, method)
        self.assertEqual(ui.mock.comments, before)
        self.assertEqual(self.api(ui, 'POST', mine, 'u-member', {'id': 'AbCdEfGhIjKlMnOpQrSt', 'language': 'pl', 'body': 'x'})['status'], 404)  # no reply to a comment

    # ---- TC-STORY-037-02 (criteria 2, 3) -----------------------------------------------------------------------------------
    def test_TC_STORY_037_02_blank_and_too_long_send_nothing_a_good_one_appears_after_the_answer(self):
        ui = self.reader()
        section = self.open_story(ui)
        field = section.locator('.comment-input')
        expect(section.locator('.comment-label')).to_have_text('Komentarz')
        expect(field).to_have_attribute('placeholder', 'Napisz komentarz…')
        for blank in ('', '   ', '\n\t  \n'):
            self.type(ui, blank)
            self.send(ui)
            expect(section.locator('.comment-field-error')).to_have_text('Napisz komentarz, zanim go wyślesz.')
            expect(field).to_have_attribute('aria-invalid', 'true')
        self.type(ui, 'x' * 2001)
        expect(section.locator('.comment-counter')).to_have_text('Znaków: 2001 z 2000')
        self.send(ui)
        expect(section.locator('.comment-field-error')).to_have_text('Komentarz jest za długi: najwyżej 2000 znaków.')
        self.assertEqual(ui.mock.comment_writes(), [])  # nothing was sent
        self.assertEqual(self.ids(ui)[-1], 'e2eComment0000000003')
        field.fill('😀' * 2000)  # exactly the limit in code points (4000 UTF-16 units)
        expect(section.locator('.comment-field-error')).to_be_hidden()
        self.send(ui)
        expect(section.locator('.comment')).to_have_count(4)
        self.assertEqual(len(ui.mock.comment_writes()), 1)
        # a normal one: at the bottom after the answer, «ty», the number grows, the field is empty and keeps the focus
        self.type(ui, '  Dziękuję wszystkim!\r\nDo zobaczenia.  ')
        self.send(ui)
        expect(section.locator('.comment')).to_have_count(5)
        expect(section.locator('.comments-title')).to_have_text('Komentarze (5)')
        last = section.locator('.comment').last
        self.assertEqual(last.locator('.comment-text').text_content(), 'Dziękuję wszystkim!\nDo zobaczenia.')  # trimmed, LF
        expect(last.locator('.comment-you')).to_have_text('ty')
        expect(last.locator('.mini-card')).to_have_attribute('data-person-id', ME)
        expect(last.locator('.comment-delete')).to_be_visible()
        expect(field).to_have_value('')
        self.assertTrue(field.evaluate('e => e === document.activeElement'))
        self.assertEqual(self.posts(ui)[-1]['language'], 'pl')
        self.assertEqual(sorted(self.posts(ui)[-1]), ['body', 'id', 'language'])  # no author in the request
        self.assertEqual(len(ui.mock.comments[VACATION_ID]), 5)
        # a repeat of the same text is another comment (a new id)
        self.type(ui, 'Dziękuję wszystkim!\nDo zobaczenia.')
        self.send(ui)
        expect(section.locator('.comment')).to_have_count(6)
        self.assertNotEqual(self.posts(ui)[-1]['id'], self.posts(ui)[-2]['id'])

    def test_TC_STORY_037_02_every_failure_keeps_the_text_says_what_happened_and_retry_succeeds(self):
        ui = self.reader()
        section = self.open_story(ui)
        field = section.locator('.comment-input')
        cases = [('network', 'abort'), ('server', (500, {'error': 'unavailable'})), ('forbidden', (403, {'error': 'forbidden'})), ('rate', (429, {'error': 'rate_limited'}))]
        for number, (kind, fault) in enumerate(cases, start=1):
            with self.subTest(kind=kind):
                text = f'Komentarz po błędzie: {kind}\nDruga linia'
                ui.mock.write_faults.append(fault)
                self.type(ui, text)
                self.send(ui)
                failure = section.locator('.comment-failure')
                expect(failure).to_contain_text(FAULT_TEXT[kind])
                expect(failure.locator('button')).to_have_text('Spróbuj ponownie')
                expect(field).to_have_value(text)  # the text stays in the field
                self.assertEqual(section.locator('.comment').count(), 3 + number - 1)  # nothing was added
                self.assertTrue(failure.locator('button').evaluate('e => e === document.activeElement'))
                failure.locator('button').click()
                expect(section.locator('.comment')).to_have_count(3 + number)
                expect(section.locator('.comments-title')).to_have_text(f'Komentarze ({3 + number})')
                expect(field).to_have_value('')
                expect(failure).to_be_hidden()
                first, second = [item for item in self.posts(ui)][-2:]
                self.assertEqual(first['id'], second['id'], 'the retry is the same comment (the same id)')
                self.assertEqual([c['body'] for c in ui.mock.comments[VACATION_ID].values()].count(text), 1)  # no duplicate
        # the text changed after a failure: a new comment (a new id), the old attempt is forgotten
        ui.mock.write_faults.append((500, {'error': 'unavailable'}))
        self.type(ui, 'Pierwsza wersja')
        self.send(ui)
        expect(section.locator('.comment-failure')).to_be_visible()
        self.type(ui, 'Druga wersja')
        self.send(ui)
        expect(section.locator('.comment')).to_have_count(8)
        first, second = self.posts(ui)[-2:]
        self.assertNotEqual(first['id'], second['id'])
        self.assertEqual((first['body'], second['body']), ('Pierwsza wersja', 'Druga wersja'))

    def test_TC_STORY_037_02_the_send_button_is_off_while_sending_and_a_double_press_sends_once(self):
        ui = self.reader()
        section = self.open_story(ui)
        hold = ui.mock.hold('api', '/comments', method='POST')
        self.type(ui, 'Jeden komentarz')
        send = section.locator('.comment-send')
        send.click()
        expect(send).to_be_disabled()
        expect(send).to_have_text('Wysyłam…')
        expect(section.locator('.comment-input')).to_have_attribute('readonly', '')
        ui.page.keyboard.press('Control+Enter')  # the keyboard shortcut during sending sends nothing more
        ui.page.wait_for_timeout(200)
        self.assertEqual(len(hold['routes']), 1)
        ui.mock.release(hold)
        expect(section.locator('.comment')).to_have_count(4)
        expect(send).to_have_text('Wyślij')
        self.assertEqual(len(self.posts(ui)), 1)

    def test_TC_STORY_037_02_a_story_deleted_meanwhile_leaves_the_panel_and_says_so(self):
        ui = self.reader()
        section = self.open_story(ui)
        self.type(ui, 'Za późno')
        ui.mock.stories.pop(VACATION_ID)
        ui.mock.tombstones[VACATION_ID] = 'u-member'
        self.send(ui)
        expect(ui.page.locator('#export-message')).to_have_text('Historia została usunięta.')
        expect(ui.page.locator('#person-details .story-full')).to_have_count(0)
        expect(ui.page.locator('#person-details [data-stories-section]')).to_be_visible()
        self.assertEqual(ui.page.locator('.story-comments').count(), 0)

    # ---- TC-STORY-037-03 (criterion 5) -------------------------------------------------------------------------------------
    def test_TC_STORY_037_03_the_author_deletes_with_the_confirmation_in_the_comment_and_only_his_own(self):
        ui = self.reader()
        section = self.open_story(ui)
        own = section.locator('.comment[data-comment-id="e2eComment0000000002"]')
        self.assertEqual(section.locator('.comment-delete').count(), 1)  # not at the comments of the others
        expect(own.locator('.comment-confirm')).to_be_hidden()
        own.locator('.comment-delete').click()
        confirm = own.locator('.comment-confirm')
        expect(confirm).to_be_visible()
        expect(confirm.locator('p')).to_have_text('Usunąć komentarz? Nie będzie można go przywrócić.')
        self.assertEqual(confirm.get_attribute('role'), 'alertdialog')
        danger = confirm.locator('.comment-confirm-danger')
        expect(danger).to_have_text('Usuń komentarz')
        self.assertEqual(danger.evaluate('e => getComputedStyle(e).backgroundColor'), 'rgb(155, 59, 43)')  # dark red
        self.assertEqual(danger.evaluate('e => getComputedStyle(e).color'), 'rgb(255, 255, 255)')
        self.assertTrue(confirm.locator('.comment-confirm-safe').evaluate('e => e === document.activeElement'))  # the safe choice has the focus
        # cancel: nothing is deleted, the focus returns to «Usuń»
        confirm.locator('.comment-confirm-safe').click()
        expect(confirm).to_be_hidden()
        self.assertTrue(own.locator('.comment-delete').evaluate('e => e === document.activeElement'))
        self.assertEqual(self.deletes(ui), [])
        # Escape closes the confirmation only: the panel stays at the story
        own.locator('.comment-delete').click()
        ui.page.keyboard.press('Escape')
        expect(confirm).to_be_hidden()
        expect(ui.page.locator('#story-title')).to_be_visible()
        self.assertTrue(own.locator('.comment-delete').evaluate('e => e === document.activeElement'))
        # confirm: gone from the list, the number follows, the server holds no such comment
        own.locator('.comment-delete').click()
        confirm.locator('.comment-confirm-danger').click()
        expect(section.locator('.comment')).to_have_count(2)
        expect(section.locator('.comments-title')).to_have_text('Komentarze (2)')
        self.assertEqual(self.deletes(ui), ['e2eComment0000000002'])
        self.assertNotIn('e2eComment0000000002', ui.mock.comments[VACATION_ID])
        self.assertEqual(self.api(ui, 'GET', f'/stories/{VACATION_ID}/comments', 'u-admin')['data']['comments'].__len__(), 2)
        self.assertEqual(self.api(ui, 'DELETE', f'/stories/{VACATION_ID}/comments/e2eComment0000000002', 'u-member')['status'], 404)  # a repeat
        # another member's comment cannot be deleted around the interface either
        result = self.api(ui, 'DELETE', f'/stories/{VACATION_ID}/comments/e2eComment0000000001', 'u-member')
        self.assertEqual((result['status'], result['data']['error']), (403, 'forbidden'))
        self.assertIn('e2eComment0000000001', ui.mock.comments[VACATION_ID])

    def test_TC_STORY_037_03_an_admin_deletes_any_comment_and_a_failed_delete_can_be_repeated(self):
        ui = self.reader('admin')
        section = self.open_story(ui)
        self.assertEqual(section.locator('.comment-delete').count(), 3)
        for index in range(3):
            self.assertEqual(section.locator('.comment').nth(index).locator('.comment-delete').count(), 1)
        other = section.locator('.comment[data-comment-id="e2eComment0000000003"]')
        ui.mock.write_faults.append((500, {'error': 'unavailable'}))
        other.locator('.comment-delete').click()
        other.locator('.comment-confirm-danger').click()
        error = other.locator('.comment-delete-error')
        expect(error).to_contain_text('Serwer nie odpowiada — komentarz nie został usunięty.')
        expect(section.locator('.comment')).to_have_count(3)
        error.locator('button').click()  # «Spróbuj ponownie»
        expect(section.locator('.comment')).to_have_count(2)
        expect(section.locator('.comments-title')).to_have_text('Komentarze (2)')
        self.assertNotIn('e2eComment0000000003', ui.mock.comments[VACATION_ID])
        self.assertEqual(self.deletes(ui), ['e2eComment0000000003'] * 2)

    def test_TC_STORY_037_03_a_comment_already_deleted_by_somebody_else_is_gone_without_an_error(self):
        ui = self.reader()
        section = self.open_story(ui)
        own = section.locator('.comment[data-comment-id="e2eComment0000000002"]')
        ui.mock.comments[VACATION_ID].pop('e2eComment0000000002')  # an admin deleted it meanwhile
        own.locator('.comment-delete').click()
        own.locator('.comment-confirm-danger').click()
        expect(section.locator('.comment')).to_have_count(2)
        expect(section.locator('.comments-title')).to_have_text('Komentarze (2)')

    # ---- TC-STORY-037-05 (criterion 7) -------------------------------------------------------------------------------------
    def test_TC_STORY_037_05_text_only_line_breaks_kept_long_words_wrap_and_nothing_is_translated(self):
        for size, mobile in ((SIZES[0]), (test_e2e.DESKTOP, False)):
            with self.subTest(width=size['width']):
                ui = self.reader(viewport=size, mobile=mobile)
                section = self.open_story(ui, THIRD)
                text = section.locator('.comment-text')
                expect(text).to_have_count(1)
                body = COMMENTS['e2eComment0000000004']['body']
                self.assertEqual(text.text_content(), body)  # markup is characters
                self.assertIn('<img src=x onerror="window.__xss=1"><script>window.__xss=1</script>', ui.page.inner_text(f'{SECTION} .comment-text'))
                self.assertEqual(section.locator('img, script, iframe, a, [onerror]').count(), 0)
                self.assertEqual(ui.page.locator('dialog[open]').count(), 1)  # no new dialog
                self.assertIsNone(ui.page.evaluate('window.__xss'))
                self.assertEqual(ui.page.evaluate('getComputedStyle(document.querySelector("#person-details .comment-text")).whiteSpace'), 'pre-wrap')
                lines = text.evaluate('e => Math.round(e.getBoundingClientRect().height / parseFloat(getComputedStyle(e).lineHeight))')
                self.assertGreaterEqual(lines, 4)  # three lines of the text and the long word wrapped over more
                self.assertEqual(self.overflow(ui), [0, 0, 0])
                expect(text).to_have_attribute('lang', 'uk')  # written in Ukrainian, the page is Polish
                for lang in ('en', 'ru'):
                    ui.page.select_option('#person-language-select', lang)
                    ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')
                    expect(text).to_have_text(body)  # not translated
                    expect(section.locator('.comments-title')).to_have_text(LOCALES[lang]['Komentarze ({value})'].replace('{value}', '1'))
                ui.close()
                self.ui = None

    # ---- TC-STORY-037-06 (criterion 8, 10) ---------------------------------------------------------------------------------
    def row_count(self, ui, story_id=VACATION_ID, scope='#person-details'):
        box = ui.page.locator(f'{scope} .story-row[data-story-id="{story_id}"] .story-count-comments')
        return int(box.get_attribute('data-count')), box.locator('.sr-only').text_content()

    def test_TC_STORY_037_06_the_counters_equal_the_number_of_comments_after_adding_and_deleting(self):
        ui = self.reader()
        self.open_person(ui)
        self.assertEqual(self.row_count(ui), (3, '3 komentarze'))
        self.assertEqual(self.row_count(ui, THIRD_ID), (1, '1 komentarz'))
        self.assertEqual(self.row_count(ui, 'e2eStory000000000004'), (0, '0 komentarzy'))  # 0 is shown too
        self.assertEqual(ui.page.locator('#person-details .story-row[data-story-id="e2eStory000000000004"] .story-count-comments .story-count-number').text_content(), '0')
        ui.page.locator(f'#person-details .story-row[data-story-id="{VACATION_ID}"]').click()
        section = ui.page.locator(SECTION)
        expect(section.locator('.comment')).to_have_count(3)
        self.type(ui, 'Czwarty')
        self.send(ui)
        expect(section.locator('.comment')).to_have_count(4)
        ui.page.click('#story-back')  # back to Details: the row follows without asking the list again
        self.assertEqual(self.row_count(ui), (4, '4 komentarze'))
        ui.page.click('#close-person')
        self.open_person(ui)  # reopened: the list is read again from the server
        self.assertEqual(self.row_count(ui), (4, '4 komentarze'))
        ui.page.locator(f'#person-details .story-row[data-story-id="{VACATION_ID}"]').click()
        expect(section.locator('.comment')).to_have_count(4)
        for comment in section.locator('.comment-delete').all()[:1]:
            comment.click()
        section.locator('.comment-confirm-danger').click()
        expect(section.locator('.comment')).to_have_count(3)
        ui.page.click('#story-back')
        self.assertEqual(self.row_count(ui), (3, '3 komentarze'))
        ui.page.click('#close-person')
        self.open_person(ui)
        self.assertEqual(self.row_count(ui), (3, '3 komentarze'))
        # the tab «Rodzinne historie» (STORY-036): the same number on the card, after adding there too
        ui.page.click('#close-person')
        ui.page.click('#view-switch button[data-view="stories"]')
        card = ui.page.locator(f'#stories-tab .story-card[data-story-id="{VACATION_ID}"]')
        expect(card).to_be_visible()
        expect(card.locator('.story-count-comments')).to_have_attribute('data-count', '3')
        card.locator('.story-card-open').click()
        expect(ui.page.locator(f'{SECTION} .comment')).to_have_count(3)
        self.type(ui, 'Z karty zakładki')
        self.send(ui)
        expect(ui.page.locator(f'{SECTION} .comment')).to_have_count(4)
        ui.page.click('#story-back')
        expect(card.locator('.story-count-comments')).to_have_attribute('data-count', '4')
        expect(card.locator('.story-count-comments .sr-only')).to_have_text('4 komentarze')

    def test_TC_STORY_037_06_deleting_the_story_removes_its_comments(self):
        ui = self.reader('admin')
        self.open_story(ui)
        story = ui.mock.stories[VACATION_ID]
        self.assertEqual(len(ui.mock.comments[VACATION_ID]), 3)
        result = self.api(ui, 'DELETE', f'/stories/{VACATION_ID}?baseVersion={story["version"]}', 'u-admin')
        self.assertEqual(result['status'], 204)
        self.assertNotIn(VACATION_ID, ui.mock.comments)  # no comment of the story is left in the server
        self.assertEqual(self.api(ui, 'GET', f'/stories/{VACATION_ID}/comments', 'u-admin')['status'], 404)

    # ---- TC-STORY-037-07 (criteria 9, 12) ----------------------------------------------------------------------------------
    def test_TC_STORY_037_07_an_unlinked_account_reads_gets_the_notice_and_the_form_after_the_link_without_a_reload(self):
        ui = self.reader('member2', sign_in=True)
        section = self.open_story(ui)
        expect(section.locator('.comments-title')).to_have_text('Komentarze (3)')  # reads without a link
        self.assertEqual(section.locator('.comment').count(), 3)
        self.assertEqual(section.locator('.comment-form, .comment-input, .comment-send').count(), 0)  # no form
        notice = ui.page.locator('#person-details .story-likes .self-link-notice')  # STORY-038: the one notice is in the place of the heart, it covers the comments too
        expect(notice).to_have_count(1)
        expect(notice.locator('p')).to_have_text(test_e2e.NOTICE)
        expect(notice.locator('button')).to_have_text(test_e2e.LINK_BUTTON)
        self.assertEqual(ui.page.locator('.self-link-notice').count(), 1)  # one notice on the screen
        self.assertTrue(notice.locator('button').evaluate('e => e.getBoundingClientRect().height >= 44'))
        self.assertEqual(section.locator('.comment-delete').count(), 0)
        gone = section.locator('.comment[data-comment-id="e2eComment0000000003"] .mini-member')
        expect(gone).to_have_text('Członek rodziny')
        before = len(ui.mock.requests('api', '/tree')) + len(ui.mock.requests('api', '/people'))
        notice.locator('button').click()
        dialog = ui.page.locator('#self-link-dialog')
        dialog.locator('#self-link-query').fill('Michał')
        dialog.locator(f'.self-link-results .mini-card[data-person-id="{WITHOUT_CARD}"]').click()
        dialog.locator('[data-part="save"]').click()
        expect(dialog).to_have_count(0)
        expect(section.locator('.comment-form')).to_have_count(1)  # at once, no reload
        self.assertEqual(ui.page.locator('.self-link-notice').count(), 0)
        self.assertEqual(len(ui.mock.requests('api', '/tree')) + len(ui.mock.requests('api', '/people')), before)
        self.type(ui, 'Pierwszy po powiązaniu')
        self.send(ui)
        expect(section.locator('.comment')).to_have_count(4)
        mine = section.locator('.comment').last
        expect(mine.locator('.mini-card')).to_have_attribute('data-person-id', WITHOUT_CARD)
        expect(mine.locator('.comment-you')).to_have_text('ty')

    def test_TC_STORY_037_07_a_comment_refused_for_a_lost_link_shows_the_notice_and_keeps_the_text(self):
        ui = self.reader()
        section = self.open_story(ui)
        self.type(ui, 'Tekst zostaje')
        ui.mock.links.pop('u-member')  # the admin removed the link meanwhile
        self.send(ui)
        expect(ui.page.locator('#person-details .story-likes .self-link-notice')).to_have_count(1)  # the account is asked again: no form, the notice
        self.assertEqual(section.locator('.comment-form').count(), 0)
        self.assertEqual(len(ui.mock.comments[VACATION_ID]), 3)
        ui.mock.links['u-member'] = ME  # linked again: the form comes back with the text typed
        ui.page.evaluate('window.GENEALOGY_TEST_HOOKS.accountReady()')

    def test_TC_STORY_037_07_a_guest_has_no_comments_and_makes_no_request(self):
        ui = self.family(base=test_e2e.URL_FAMILY_V3).open()  # the older guest page opens Details from the site (snapshot v3 of before STORY-040)
        ui.open_details(ME)
        self.assertEqual(ui.page.locator('.story-comments, [data-stories-section]').count(), 0)
        ui.page.select_option('#person-language-select', 'en')
        self.assertEqual(ui.mock.requests('api'), [])
        self.assertEqual(ui.mock.log, [])
        self.assertNotIn('story-comments', ' '.join(url for url in ui.requests if 'api.family.test' in url))
        # the stories flag is off for a member: the same, nothing of comments is asked
        ui2 = self.reader(enabled=False)
        ui2.open_details(ME)
        self.assertEqual(ui2.mock.requests('api', '/comments'), [])
        self.assertEqual(ui2.page.locator('.story-comments').count(), 0)

    def test_TC_STORY_037_07_a_sign_out_and_another_account_leave_no_comment_text_anywhere(self):
        ui = self.reader()
        section = self.open_story(ui)
        draft = 'Niedokończony szkic konta A'
        self.type(ui, draft)
        own = 'Dziękuję! Zdjęcia znajdę w pudle.'
        self.assertIn(own, self.page_text(ui))  # the check below can see what it looks for
        ui.page.evaluate("document.getElementById('family-sign-out').click()")  # the open panel covers the header
        ui.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".person-node .node-name").length > 0')
        everything = [item['body'] for item in family_mock.COMMENTS] + [draft, 'Pamiętam ten wyjazd']
        text = self.page_text(ui)
        for piece in everything:
            self.assertNotIn(piece, text, piece)
        for marker in ('class="story-comments"', 'comment-input', 'familyTree/story-comment@1', 'commentCount'):
            self.assertNotIn(marker, text, marker)
        state = ui.storage_state()
        self.assertEqual((state['session'], state['indexed'], state['caches']), ([], 0, []))
        self.assertEqual(ui.page.locator('.story-comments, .comment-form').count(), 0)
        # another account signs in: its screen holds nothing of the first one
        ui.sign_in('admin')
        ui.wait_family()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        text = self.page_text(ui)
        for piece in (draft, own):
            self.assertNotIn(piece, text, piece)
        section = self.open_story(ui)
        expect(section.locator('.comment-input')).to_have_value('')
        self.assertNotIn(draft, self.page_text(ui))
        self.assertEqual(self.ids(ui)[0], 'e2eComment0000000001')

    def test_TC_STORY_037_07_a_comment_of_an_author_whose_link_was_removed_stays_as_a_family_member(self):
        ui = self.reader('admin')
        section = self.open_story(ui)
        rows = section.locator('.comment')
        expect(rows.nth(1).locator('.mini-card')).to_have_attribute('data-person-id', ME)
        ui.mock.links.pop('u-member')  # the admin removed the link of the author of the second comment
        ui.page.click('#story-back')
        ui.page.click('#close-person')
        section = self.open_story(ui)
        rows = section.locator('.comment')
        expect(section.locator('.comments-title')).to_have_text('Komentarze (3)')  # the number is as before
        self.assertEqual(rows.nth(1).locator('.comment-text').text_content(), 'Dziękuję! Zdjęcia znajdę w pudle.')  # the comment stays
        caption = rows.nth(1).locator('.mini-member')
        expect(caption).to_have_text('Członek rodziny')
        self.assertEqual(caption.evaluate('e => getComputedStyle(e).color'), self.muted(ui))
        self.assertEqual(rows.nth(1).locator('.mini-card, img, a').count(), 0)
        for index in (1, 2):  # the author who left the tree (u-gone) is the same
            expect(rows.nth(index).locator('.mini-member')).to_have_text('Członek rodziny')
        # the admin may delete both; the card of the author came back with a link
        self.assertEqual(section.locator('.comment-delete').count(), 3)

    # ---- TC-STORY-037-08 (criterion 13) ------------------------------------------------------------------------------------
    def test_TC_STORY_037_08_four_languages_captions_dates_messages_and_accessible_names(self):
        for lang in ('ru', 'en', 'uk', 'pl'):
            with self.subTest(lang=lang):
                L = LOCALES[lang]
                ui = self.reader(lang=lang)
                section = self.open_story(ui)
                expect(section.locator('.comments-title')).to_have_text(L['Komentarze ({value})'].replace('{value}', '3'))
                expect(section.locator('.comment-label')).to_have_text(L['Komentarz'])
                expect(section.locator('.comment-input')).to_have_attribute('placeholder', L['Napisz komentarz…'])
                expect(section.locator('.comment-send')).to_have_text(L['Wyślij'])
                expect(section.locator('.comment-hint')).to_have_text(L['Zobaczą go wszyscy członkowie rodziny. Po wysłaniu nie można go zmienić.'])
                expect(section.locator('.comment-you')).to_have_text(L['ty'])
                delete = section.locator('.comment-delete')
                expect(delete).to_have_text(L['Usuń'])
                self.assertIn(L['Usuń komentarz: {value}'].split('{value}')[0], delete.get_attribute('aria-label'))
                date = ui.page.evaluate('lang => new Intl.DateTimeFormat(lang, {day: "numeric", month: "long", year: "numeric"}).format(new Date("2026-11-05T10:00:00.000Z"))', lang)
                expect(section.locator('.comment').first.locator('.comment-date')).to_have_text(date)
                expect(section.locator('.comment').nth(2).locator('.mini-member')).to_have_text(L['Członek rodziny'])
                self.send(ui)  # blank
                expect(section.locator('.comment-field-error')).to_have_text(L['Napisz komentarz, zanim go wyślesz.'])
                self.type(ui, 'x' * 2001)
                self.send(ui)
                expect(section.locator('.comment-field-error')).to_have_text(L['Komentarz jest za długi: najwyżej {value} znaków.'].replace('{value}', '2000'))
                expect(section.locator('.comment-counter')).to_have_text(L['Znaków: {value} z {max}'].replace('{value}', '2001').replace('{max}', '2000'))
                ui.mock.write_faults.append('abort')
                self.type(ui, 'Tekst')
                self.send(ui)
                expect(section.locator('.comment-failure')).to_contain_text(L[FAULT_TEXT['network']])
                expect(section.locator('.comment-failure button')).to_have_text(L['Spróbuj ponownie'])
                section.locator('.comment-failure button').click()
                expect(section.locator('.comment')).to_have_count(4)
                expect(ui.page.locator('#announcer, .comments-live').first).to_be_attached()
                own = section.locator('.comment').last
                own.locator('.comment-delete').click()
                expect(own.locator('.comment-confirm p')).to_have_text(L['Usunąć komentarz? Nie będzie można go przywrócić.'])
                expect(own.locator('.comment-confirm-danger')).to_have_text(L['Usuń komentarz'])
                expect(own.locator('.comment-confirm-safe')).to_have_text(L['Anuluj'])
                own.locator('.comment-confirm-safe').click()
                # the number of the row: the plural form of the language
                ui.page.click('#story-back')
                box = ui.page.locator(f'#person-details .story-row[data-story-id="{VACATION_ID}"] .story-count-comments .sr-only')
                self.assertEqual(box.text_content(), count_text(lang, 4))
                # the text of a comment is the author's, in the language of the comment, whatever the page's
                ui.page.locator(f'#person-details .story-row[data-story-id="{VACATION_ID}"]').click()
                expect(ui.page.locator(f'{SECTION} .comment').nth(2).locator('.comment-text')).to_have_text('Це було чудове літо.')
                ui.close()
                self.ui = None

    def test_TC_STORY_037_08_the_loading_the_error_and_the_empty_states(self):
        ui = self.reader()
        self.open_person(ui)
        hold = ui.mock.hold('api', '/comments')
        ui.page.locator(f'#person-details .story-row[data-story-id="e2eStory000000000004"]').click()
        section = ui.page.locator(SECTION)
        expect(section.locator('.comment-skeleton')).to_have_count(3)  # loading: skeletons, not "no comments"
        expect(section).to_have_attribute('aria-busy', 'true')
        self.assertEqual(section.locator('.comments-empty').count(), 0)
        ui.mock.release(hold)
        expect(section.locator('.comments-empty')).to_have_text('Nie ma jeszcze komentarzy.')
        expect(section.locator('.comments-title')).to_have_text('Komentarze (0)')
        expect(section.locator('.comment-form')).to_have_count(1)  # an empty story takes the first comment
        # error: the message and «Spróbuj ponownie»; the story itself is still shown
        ui.page.click('#story-back')
        ui.mock.api_fault = lambda path: (503, {'error': 'unavailable'}) if '/comments' in path else None
        ui.page.locator(f'#person-details .story-row[data-story-id="e2eStory000000000004"]').click()
        failure = ui.page.locator(f'{SECTION} .comments-error')
        expect(failure).to_contain_text('Nie udało się wczytać komentarzy. Spróbuj ponownie.')
        expect(ui.page.locator('#story-title')).to_be_visible()
        self.assertTrue(ui.page.locator(f'{SECTION} .comment-send').evaluate('e => e.disabled'))  # nothing can be sent before the list is known
        ui.mock.api_fault = None
        failure.locator('button').click()
        expect(ui.page.locator(f'{SECTION} .comments-empty')).to_be_visible()
        expect(ui.page.locator(f'{SECTION} .comment-send')).to_be_enabled()
        # offline: the network message
        ui.page.click('#story-back')
        ui.mock.offline = True
        ui.page.locator(f'#person-details .story-row[data-story-id="e2eStory000000000004"]').click()
        expect(ui.page.locator(f'{SECTION} .comments-error')).to_contain_text('Brak sieci — komentarze nie zostały wczytane.')

    def test_TC_STORY_037_08_widths_the_touch_targets_and_no_horizontal_scroll(self):
        for size, mobile in SIZES:
            with self.subTest(size=size):
                ui = self.reader(viewport=size, mobile=mobile)
                section = self.open_story(ui)
                self.assertEqual(self.overflow(ui), [0, 0, 0])
                small = ui.page.evaluate("""() => [...document.querySelectorAll('#person-details .story-comments button, #person-details .story-comments textarea')]
                    .map(e => { const r = e.getBoundingClientRect(); return [e.className, Math.round(r.width), Math.round(r.height)]; }).filter(([, w, h]) => w < 44 || h < 44)""")
                self.assertEqual(small, [])
                self.assertGreaterEqual(float(section.locator('.comment-input').evaluate('e => parseFloat(getComputedStyle(e).fontSize)')), 16)  # no zoom on a phone
                self.type(ui, 'Szerokość ' + size['width'].__str__())
                self.send(ui)
                expect(section.locator('.comment')).to_have_count(4)
                section.locator('.comment').last.locator('.comment-delete').click()
                self.assertEqual(self.overflow(ui), [0, 0, 0])
                box = section.locator('.comment-confirm').last
                inside = box.evaluate("e => { const r = e.getBoundingClientRect(), d = document.getElementById('person-dialog').getBoundingClientRect(); return r.left >= d.left && r.right <= d.right; }")
                self.assertTrue(inside)
                ui.close()
                self.ui = None

    def test_TC_STORY_037_08_the_phone_keyboard_does_not_cover_the_field_and_the_send_button(self):
        for size in (SIZES[1][0], SIZES[3][0]):  # a portrait phone and 844x390
            with self.subTest(size=size):
                ui = self.reader(viewport=size, mobile=True)
                section = self.open_story(ui)
                field = section.locator('.comment-input')
                field.focus()
                keyboard = 300 if size['height'] > 500 else 180  # the height the keyboard takes of the screen
                ui.page.set_viewport_size({'width': size['width'], 'height': size['height'] - keyboard + (0 if size['height'] > 500 else 0)})
                ui.page.wait_for_timeout(700)
                rects = ui.page.evaluate("""() => { const box = e => { const r = document.querySelector(e).getBoundingClientRect(); return {top: r.top, bottom: r.bottom, left: r.left, right: r.right}; };
                    const d = document.getElementById('person-dialog').getBoundingClientRect(), bar = document.querySelector('#person-dialog .dialog-bar'), sticky = getComputedStyle(bar).position === 'sticky';
                    return {field: box('#person-details .comment-input'), send: box('#person-details .comment-send'), height: innerHeight, width: innerWidth, dialog: {top: d.top, bottom: d.bottom}, bar: sticky ? bar.getBoundingClientRect().bottom : Math.max(0, d.top),  // the bar stays at the top only where it does not take the room of the field
                      active: document.activeElement.className}; }""")
                self.assertEqual(rects['active'], 'comment-input')
                for name in ('field', 'send'):
                    self.assertGreaterEqual(rects[name]['top'], rects['bar'] - 1, name)  # not under the bar of the panel
                    self.assertLessEqual(rects[name]['bottom'], rects['height'] + 0.5, name)  # above the keyboard
                    self.assertLessEqual(rects[name]['bottom'], rects['dialog']['bottom'] + 0.5, name)
                    self.assertLessEqual(rects[name]['right'], rects['width'], name)
                ui.close()
                self.ui = None

    def test_TC_STORY_037_08_the_keyboard_path_write_send_delete(self):
        ui = self.reader()
        section = self.open_story(ui)
        field = section.locator('.comment-input')
        field.focus()
        ui.page.keyboard.type('Z klawiatury')
        ui.page.keyboard.press('Tab')
        self.assertEqual(ui.page.evaluate('document.activeElement.className'), 'comment-send primary')
        ui.page.keyboard.press('Enter')
        expect(section.locator('.comment')).to_have_count(4)
        # the new comment has «Usuń» in the tab order: Enter opens the confirmation, the focus is on the safe choice, Escape returns to «Usuń»
        own = section.locator('.comment').last
        own.locator('.comment-delete').focus()
        ui.page.keyboard.press('Enter')
        self.assertEqual(ui.page.evaluate('document.activeElement.className'), 'comment-confirm-safe')
        ui.page.keyboard.press('Escape')
        self.assertEqual(ui.page.evaluate('document.activeElement.className'), 'comment-delete')
        ui.page.keyboard.press('Space')  # «Usuń» opens it again (the safe choice has the focus); the dark red button is before it in the order
        ui.page.keyboard.press('Shift+Tab')
        self.assertEqual(ui.page.evaluate('document.activeElement.className'), 'comment-confirm-danger')
        ui.page.keyboard.press('Enter')
        expect(section.locator('.comment')).to_have_count(3)
        self.assertEqual(len(self.deletes(ui)), 1)
        # Control+Enter in the field sends too
        field.focus()
        ui.page.keyboard.type('Skrót')
        ui.page.keyboard.press('Control+Enter')
        expect(section.locator('.comment')).to_have_count(4)

    # ---- review fixes: screen reader noise, the delete confirmation, Escape, 409, stale answers, no ETag ---------------------
    def watch(self, ui, selector):
        """Counts the changes of the children of `selector` (an alert that is rebuilt is read again)."""
        ui.page.evaluate("""selector => { const node = document.querySelector(selector); window.__changes = 0; node.__same = true;
            new MutationObserver(list => { window.__changes += list.length; }).observe(node, {childList: true, characterData: true, subtree: true, attributes: true}); }""", selector)

    def test_TC_STORY_037_08_typing_after_a_failure_does_not_rebuild_the_alert(self):
        ui = self.reader()
        section = self.open_story(ui)
        ui.mock.write_faults.append((500, {'error': 'unavailable'}))
        self.type(ui, 'Pierwszy')
        self.send(ui)
        expect(section.locator('.comment-failure button')).to_have_text('Spróbuj ponownie')
        self.watch(ui, f'{SECTION} .comment-failure')
        section.locator('.comment-input').focus()
        ui.page.keyboard.type(' i dalej piszę po błędzie')
        self.assertEqual(ui.page.evaluate('window.__changes'), 0, 'the alert is not touched by a keystroke')
        self.assertTrue(ui.page.evaluate(f'document.querySelector("{SECTION} .comment-failure").__same === true'))
        expect(section.locator('.comment-failure')).to_be_visible()  # it is still there, until the next send

    def test_TC_STORY_037_08_the_counter_is_spoken_only_at_the_thresholds_but_shown_on_every_key(self):
        ui = self.reader()
        section = self.open_story(ui)
        self.assertEqual(section.locator('.comment-counter').get_attribute('aria-live'), None)
        live = section.locator('.comment-limit-live')
        self.assertEqual(live.get_attribute('role'), 'status')
        self.type(ui, 'a' * 1799)
        expect(section.locator('.comment-counter')).to_be_hidden()
        ui.page.keyboard.type('b')  # 1800: the first threshold
        expect(section.locator('.comment-counter')).to_have_text('Znaków: 1800 z 2000')
        expect(live).to_have_text('Znaków: 1800 z 2000')
        self.watch(ui, f'{SECTION} .comment-limit-live')
        ui.page.keyboard.type('c' * 50)  # 1850: shown at once, not spoken
        expect(section.locator('.comment-counter')).to_have_text('Znaków: 1850 z 2000')
        self.assertEqual(ui.page.evaluate('window.__changes'), 0)
        ui.page.keyboard.type('d' * 50)  # 1900: the second threshold
        expect(live).to_have_text('Znaków: 1900 z 2000')
        ui.page.keyboard.type('e' * 100)  # 2000
        expect(live).to_have_text('Znaków: 2000 z 2000')
        ui.page.keyboard.type('f')  # over the limit
        expect(live).to_have_text('Znaków: 2001 z 2000')
        ui.page.keyboard.press('Backspace')
        for _ in range(250):
            ui.page.keyboard.press('Backspace')
        expect(section.locator('.comment-counter')).to_be_hidden()
        expect(live).to_have_text('')

    def test_TC_STORY_037_03_an_open_confirmation_survives_a_repaint_and_a_failed_delete_is_shown_on_the_row(self):
        ui = self.reader('admin')
        section = self.open_story(ui)
        other = section.locator('.comment[data-comment-id="e2eComment0000000003"]')
        other.locator('.comment-delete').click()
        expect(other.locator('.comment-confirm')).to_be_visible()
        self.type(ui, 'Dodany, gdy pytanie jest otwarte')
        self.send(ui)
        expect(section.locator('.comment')).to_have_count(4)  # the list was drawn again
        expect(other.locator('.comment-confirm')).to_be_visible()  # the question is still there
        hold = ui.mock.hold('api', '/comments/', method='DELETE')
        other.locator('.comment-confirm-danger').click()
        expect(other.locator('.comment-confirm-danger')).to_be_disabled()
        self.type(ui, 'Drugi, gdy trwa usuwanie')
        self.send(ui)
        expect(section.locator('.comment')).to_have_count(5)  # a repaint during the delete
        ui.mock.release(hold, fail=500)
        expect(other.locator('.comment-delete-error')).to_contain_text('Serwer nie odpowiada — komentarz nie został usunięty.')
        expect(section.locator('.comment')).to_have_count(5)

    def test_TC_STORY_037_03_escape_while_the_delete_is_busy_does_not_close_the_story(self):
        ui = self.reader()
        section = self.open_story(ui)
        own = section.locator('.comment[data-comment-id="e2eComment0000000002"]')
        own.locator('.comment-delete').click()
        hold = ui.mock.hold('api', '/comments/', method='DELETE')
        own.locator('.comment-confirm-danger').click()
        expect(own.locator('.comment-confirm-danger')).to_be_disabled()
        ui.page.keyboard.press('Escape')
        ui.page.keyboard.press('Escape')
        ui.page.wait_for_timeout(250)
        expect(ui.page.locator('#story-title')).to_have_text(VACATION)  # still the story
        self.assertEqual(ui.page.evaluate('document.getElementById("person-dialog").open'), True)
        ui.mock.release(hold)
        expect(section.locator('.comment')).to_have_count(2)
        ui.page.keyboard.press('Escape')  # idle again: Escape goes back as usual
        expect(ui.page.locator('#person-details .story-full')).to_have_count(0)

    def test_TC_STORY_037_03_a_rate_limit_on_delete_says_so_and_keeps_the_comment(self):
        ui = self.reader()
        section = self.open_story(ui)
        own = section.locator('.comment[data-comment-id="e2eComment0000000002"]')
        ui.mock.write_faults.append((429, {'error': 'rate_limited'}))
        own.locator('.comment-delete').click()
        own.locator('.comment-confirm-danger').click()
        expect(own.locator('.comment-delete-error')).to_contain_text('Zbyt wiele zapisów. Spróbuj ponownie za chwilę.')
        expect(section.locator('.comment')).to_have_count(3)
        own.locator('.comment-delete-error button').click()
        expect(section.locator('.comment')).to_have_count(2)

    def test_TC_STORY_037_02_a_taken_id_gets_its_own_message_and_the_next_try_is_a_new_comment(self):
        ui = self.reader()
        section = self.open_story(ui)
        ui.mock.write_faults.append((409, {'error': 'comment_exists'}))
        self.type(ui, 'Zajęty identyfikator')
        self.send(ui)
        failure = section.locator('.comment-failure')
        expect(failure).to_contain_text('Nie udało się zapisać komentarza. Spróbuj wysłać go jeszcze raz.')
        self.assertNotIn('Serwer nie odpowiada', failure.text_content())
        failure.locator('button').click()
        expect(section.locator('.comment')).to_have_count(4)
        first, second = self.posts(ui)[-2:]
        self.assertNotEqual(first['id'], second['id'])

    def test_TC_STORY_037_02_an_answer_that_arrives_after_another_story_was_opened_changes_nothing_there(self):
        ui = self.reader()
        self.open_person(ui)
        # a list answered late
        hold = ui.mock.hold('api', f'{VACATION_ID}/comments', method='GET')
        ui.page.locator(f'#person-details .story-row[data-story-id="{VACATION_ID}"]').click()
        expect(ui.page.locator(f'{SECTION} .comment-skeleton')).to_have_count(3)
        ui.page.click('#story-back')
        ui.page.locator(f'#person-details .story-row[data-story-id="{THIRD_ID}"]').click()
        expect(ui.page.locator('#story-title')).to_have_text(THIRD)
        ui.page.wait_for_function('() => document.querySelector("#person-details .story-comments")?.getAttribute("aria-busy") === "false"')
        before = self.ids(ui)
        ui.mock.release(hold)
        ui.page.wait_for_timeout(300)
        self.assertEqual(self.ids(ui), before)
        expect(ui.page.locator(f'{SECTION} .comments-title')).to_have_text('Komentarze (1)')
        # a comment sent and answered late
        ui.page.click('#story-back')
        ui.page.locator(f'#person-details .story-row[data-story-id="{VACATION_ID}"]').click()
        ui.page.wait_for_function('() => document.querySelector("#person-details .story-comments")?.getAttribute("aria-busy") === "false"')
        hold = ui.mock.hold('api', f'{VACATION_ID}/comments', method='POST')
        self.type(ui, 'Odpowiedź przyjdzie za późno')
        self.send(ui)
        ui.page.click('#story-back')
        ui.page.locator(f'#person-details .story-row[data-story-id="{THIRD_ID}"]').click()
        ui.page.wait_for_function('() => document.querySelector("#person-details .story-comments")?.getAttribute("aria-busy") === "false"')
        before = self.ids(ui)
        ui.mock.release(hold)
        ui.page.wait_for_timeout(300)
        self.assertEqual(self.ids(ui), before)
        expect(ui.page.locator(f'{SECTION} .comments-title')).to_have_text('Komentarze (1)')
        self.assertEqual(ui.page.locator(f'{SECTION} .comment-input').input_value(), '')

    def test_TC_STORY_037_06_the_story_list_is_never_asked_with_an_etag_so_a_reopened_list_has_the_new_count(self):
        ui = self.reader()
        self.open_story(ui)
        self.type(ui, 'Licznik po komentarzu')
        self.send(ui)
        expect(ui.page.locator(f'{SECTION} .comment')).to_have_count(4)
        ui.page.click('#story-back')
        ui.page.click('#close-person')
        self.open_person(ui)
        self.assertEqual(self.row_count(ui), (4, '4 komentarze'))
        gets = [item for item in ui.mock.requests('api', '/stories') if item['method'] == 'GET']
        self.assertGreaterEqual(len(gets), 2)
        for item in gets:
            self.assertNotIn('if-none-match', item['headers'], 'a list of stories or comments is never conditional: its counts change without a new story version')

    # ---- second review: a redraw keeps the state of the form, a reset lets Escape go ----------------------------------------
    def switch(self, ui, lang):
        ui.page.select_option('#person-language-select', lang)
        ui.page.wait_for_function('lang => document.documentElement.lang === lang', arg=lang)

    def test_TC_STORY_037_08_a_redraw_keeps_the_failure_the_field_error_the_counter_and_the_sending_state(self):
        L = LOCALES['ru']
        ui = self.reader()
        section = self.open_story(ui)
        # a failure with «Spróbuj ponownie»
        ui.mock.write_faults.append((500, {'error': 'unavailable'}))
        self.type(ui, 'Tekst po błędzie')
        self.send(ui)
        expect(section.locator('.comment-failure button')).to_have_text('Spróbuj ponownie')
        self.switch(ui, 'ru')
        expect(section.locator('.comment-failure')).to_contain_text(L['Serwer nie odpowiada — komentarz nie został wysłany. Tekst został w polu.'])
        expect(section.locator('.comment-failure button')).to_have_text(L['Spróbuj ponownie'])
        expect(section.locator('.comment-input')).to_have_value('Tekst po błędzie')
        # a field error and the counter
        self.type(ui, 'x' * 2001)
        self.send(ui)
        expect(section.locator('.comment-field-error')).to_be_visible()
        self.switch(ui, 'en')
        expect(section.locator('.comment-field-error')).to_have_text(LOCALES['en']['Komentarz jest za długi: najwyżej {value} znaków.'].replace('{value}', '2000'))
        expect(section.locator('.comment-counter')).to_have_text(LOCALES['en']['Znaków: {value} z {max}'].replace('{value}', '2001').replace('{max}', '2000'))
        self.assertEqual(section.locator('.comment-input').get_attribute('aria-invalid'), 'true')
        # the sending state
        hold = ui.mock.hold('api', '/comments', method='POST')
        self.type(ui, 'Wysyłany')
        self.send(ui)
        expect(section.locator('.comment-send')).to_be_disabled()
        self.switch(ui, 'uk')
        expect(section.locator('.comment-send')).to_be_disabled()
        expect(section.locator('.comment-send')).to_have_text(LOCALES['uk']['Wysyłam…'])
        expect(section.locator('.comment-input')).to_have_attribute('readonly', '')
        ui.mock.release(hold)
        expect(section.locator('.comment')).to_have_count(4)
        expect(section.locator('.comment-send')).to_be_enabled()

    def test_TC_STORY_037_03_a_delete_in_flight_survives_a_redraw_of_the_language(self):
        ui = self.reader()
        section = self.open_story(ui)
        own = section.locator('.comment[data-comment-id="e2eComment0000000002"]')
        own.locator('.comment-delete').click()
        hold = ui.mock.hold('api', '/comments/', method='DELETE')
        own.locator('.comment-confirm-danger').click()
        expect(own.locator('.comment-confirm-danger')).to_be_disabled()
        self.switch(ui, 'en')
        expect(own.locator('.comment-confirm-danger')).to_be_disabled()  # still locked: no second delete can start
        ui.mock.release(hold)
        expect(section.locator('.comment')).to_have_count(2)
        self.assertEqual(len(self.deletes(ui)), 1)

    def test_TC_STORY_037_03_leaving_during_a_busy_delete_gives_escape_back_to_the_page(self):
        ui = self.reader()
        section = self.open_story(ui)
        own = section.locator('.comment[data-comment-id="e2eComment0000000002"]')
        own.locator('.comment-delete').click()
        hold = ui.mock.hold('api', '/comments/', method='DELETE')
        own.locator('.comment-confirm-danger').click()
        expect(own.locator('.comment-confirm-danger')).to_be_disabled()
        ui.page.click('#close-person')  # the panel is closed under the delete
        self.assertFalse(ui.page.evaluate('document.getElementById("person-dialog").open'))
        ui.page.wait_for_timeout(100)
        ui.page.evaluate('() => { window.__esc = null; window.addEventListener("keydown", e => { if (e.key === "Escape") window.__esc = true; }); }')
        ui.page.keyboard.press('Escape')
        self.assertIs(ui.page.evaluate('window.__esc'), True, 'Escape still reaches the page after the story was left (it is not swallowed)')
        ui.mock.release(hold)


if __name__ == '__main__':
    unittest.main()
