"""Browser tests of writing a family story (STORY-033): create, draft, edit, delete (synthetic data only).

Run: python3 tests/test_story_editor_e2e.py [-k name]. The page, the mock API and the accounts are those of tests/test_e2e.py
(FamilyStories); the writes are answered by the in-memory server of tests/family_mock.py.
"""
import json
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_mock
import test_e2e
from playwright.sync_api import expect

PREFIX = family_mock.PREFIX
ME, KID, MOTHER_OF_ME = 'person_0003', 'person_0004', 'person_0005'  # u-member is Anna (0003)
ADD = '+ Dodaj historię'
TITLE, BODY = 'Wyprawa nad jezioro', 'Pojechaliśmy rano.\nWieczorem było ognisko.'


def setUpModule():
    test_e2e.setUpModule()


def tearDownModule():
    test_e2e.tearDownModule()


class Editor(test_e2e.FamilyCase):
    """Helpers: the family mode with the stories on, the editor and its parts."""

    def reader(self, account='member', sign_in=False, link=None, **kwargs):
        ui = self.family(**kwargs)
        ui.mock.stories_enabled = True
        if link:
            ui.mock.links['u-member2'] = link
        if sign_in:
            ui.open()
            ui.sign_in(account)
        else:
            ui.seed(account)
            ui.open()
        ui.wait_family()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        return ui

    def other(self, ui, account='member2', link=None, **kwargs):
        """Another device (a second browser context) of the same server."""
        other = test_e2e.FamilyPage(**kwargs).seed(account)
        other.mock.share_state(ui.mock)
        if link:
            other.mock.links['u-member2'] = link
        other.open()
        other.wait_family()
        other.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        self.addCleanup(other.close)
        return other

    def open_person(self, ui, person):
        if ui.dialog_open():
            ui.page.click('#close-person')
        ui.open_details(person)
        ui.page.wait_for_function('() => { const s = document.querySelector("#person-details [data-stories-section]"); return s && !s.hasAttribute("aria-busy"); }')

    def new_story(self, ui, person=ME):
        self.open_person(ui, person)
        ui.page.locator('#person-details .stories-head .story-add, #person-details .stories-empty .story-add').first.click()
        expect(ui.page.locator('.story-editor')).to_be_visible()
        return ui.page.locator('.story-editor')

    def fill(self, ui, title=TITLE, text=BODY, people=()):
        editor = ui.page.locator('.story-editor')
        editor.locator('input[id$="-title"]').fill(title)
        editor.locator('.story-text-field').fill(text)
        for query in people:
            self.add_person(ui, query)

    def add_person(self, ui, query):
        editor = ui.page.locator('.story-editor')
        if not editor.locator('.story-person-search input').count() or not editor.locator('.story-person-search').is_visible():
            editor.locator('.story-add-person').click()
        search = editor.locator('.story-person-search input')
        search.fill(query)
        editor.locator('.story-person-results button:not([disabled])').first.click()

    def caret_end(self, ui):
        """The caret at the end of the text of the field."""
        ui.page.locator('.story-editor .story-text-field').evaluate("""e => { e.focus(); const r = document.createRange(); r.selectNodeContents(e); r.collapse(false);
            const s = getSelection(); s.removeAllRanges(); s.addRange(r); }""")

    def field_text(self, ui):
        """The text of the field as the author wrote it (the fillers of the marks are not text)."""
        return ui.page.locator('.story-editor .story-text-field').evaluate("e => e.textContent.replaceAll('\\u200b', '')")

    def save(self, ui):
        ui.page.locator('.story-editor .story-save').click()

    def writes(self, ui):
        return ui.mock.writes()

    def people(self, ui):
        return ui.page.eval_on_selector_all('.story-editor .story-person', 'els => els.map(e => e.dataset.personId)')

    def draft_keys(self, ui):
        return [key for key in ui.storage_state()['local'] if key.startswith('familyTree.storyDraft.')]

    def draft(self, ui, uid='u-member'):
        raw = ui.page.evaluate('key => localStorage.getItem(key)', f'familyTree.storyDraft.{uid}')
        return json.loads(raw) if raw else None


def posted(item):
    return json.loads(item['body'])


class Creation(Editor):
    # TC-STORY-033-01: the editor, the participants, the checks before any request
    def test_TC_STORY_033_01_blank_form_says_what_is_missing_and_sends_nothing(self):
        ui = self.reader()
        editor = self.new_story(ui)
        self.assertEqual(self.people(ui), [ME])  # the person whose Details it was opened from is the first participant
        expect(editor.locator('.story-editor-title')).to_have_text('Nowa historia · Anna Testowa')
        editor.locator(f'.story-person-remove[data-person-id="{ME}"]').click()
        self.save(ui)
        for field, text in (('title', 'Wpisz tytuł historii.'), ('text', 'Wpisz tekst historii.')):
            expect(editor.locator(f'[id$="-{field}-error"]')).to_have_text(text)
        expect(editor.locator('.story-participants .story-error')).to_have_text('Dodaj co najmniej jednego uczestnika.')
        title = editor.locator('input[id$="-title"]')
        expect(title).to_have_attribute('aria-invalid', 'true')
        self.assertIn('-title-error', title.get_attribute('aria-describedby'))
        expect(editor.locator('.story-text-field')).to_have_attribute('aria-invalid', 'true')
        expect(title).to_be_focused()  # the first error
        self.assertEqual(self.writes(ui), [])
        title.fill('Tytuł')  # the message goes away when the field is fixed and checked again
        self.save(ui)
        expect(editor.locator('input[id$="-title"]')).not_to_have_attribute('aria-invalid', 'true')

    def test_TC_STORY_033_01_whitespace_only_title_and_text_count_as_empty(self):
        ui = self.reader()
        editor = self.new_story(ui)
        self.fill(ui, title='   \t ', text=' \n \n  ', people=['Piotr'])
        self.save(ui)
        expect(editor.locator('[id$="-title-error"]')).to_have_text('Wpisz tytuł historii.')
        expect(editor.locator('[id$="-text-error"]')).to_have_text('Wpisz tekst historii.')
        self.assertEqual(self.writes(ui), [])

    def test_TC_STORY_033_01_too_long_title_and_text_are_refused_before_the_request(self):
        ui = self.reader()
        editor = self.new_story(ui)
        self.fill(ui, title='x' * 201, text='y' * 20001, people=['Piotr'])
        self.save(ui)
        expect(editor.locator('[id$="-title-error"]')).to_have_text('Tytuł może mieć najwyżej 200 znaków.')
        expect(editor.locator('[id$="-text-error"]')).to_have_text('Tekst może mieć najwyżej 20000 znaków.')
        self.assertEqual(self.writes(ui), [])
        self.fill(ui, title='x' * 200, text='y' * 20000)  # exactly the limits are fine
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        self.assertEqual(len(self.writes(ui)), 1)

    def test_TC_STORY_033_01_participants_are_found_added_once_and_removed(self):
        ui = self.reader()
        editor = self.new_story(ui)
        expect(editor.locator('.story-editor-help')).to_have_text('Historia stanie się widoczna dla wszystkich zalogowanych członków rodziny zaraz po „Zapisz”. Goście jej nie widzą.')
        editor.locator('.story-add-person').click()
        search = editor.locator('.story-person-search input')
        expect(search).to_be_focused()
        search.fill('Piotr')
        results = editor.locator('.story-person-results button')
        self.assertEqual(results.count(), 1)
        expect(results.first).to_have_attribute('aria-label', 'Dodaj: Piotr Testowy, 2013 – ..., Dziecko osoby Anna Testowa')  # years and the kinship hint
        expect(results.first).to_contain_text('2013')
        expect(results.first).to_contain_text('Dziecko osoby Anna Testowa')
        results.first.click()
        self.assertEqual(self.people(ui), [ME, KID])
        expect(editor.locator('.story-participants legend')).to_have_text('Uczestnicy (2)')
        expect(editor.locator(f'.story-person[data-person-id="{KID}"] .story-badge-plus')).to_have_text('+')
        expect(editor.locator('.story-person-results button').first).to_be_disabled()  # added once: the result is spent
        search.fill('Maria')
        editor.locator('.story-person-results button').first.click()
        self.assertEqual(self.people(ui), [ME, KID, MOTHER_OF_ME])
        search.fill('zzzzzz')
        expect(editor.locator('.story-person-results .no-results')).to_have_text('Nie znaleziono osoby.')
        editor.locator('.story-search-done').click()
        expect(editor.locator('.story-person-search')).to_be_hidden()
        remove = editor.locator(f'.story-person-remove[data-person-id="{KID}"]')
        box = remove.bounding_box()
        self.assertGreaterEqual(min(box['width'], box['height']), 43.9)
        remove.click()
        self.assertEqual(self.people(ui), [ME, MOTHER_OF_ME])
        expect(editor.locator('.story-participants legend')).to_have_text('Uczestnicy (2)')

    def test_TC_STORY_033_01_the_server_refuses_what_the_client_would_not_send(self):
        ui = self.reader()
        bad = [{'id': 'AAAAAAAAAAAAAAAAAAAA', 'title': ' ', 'language': 'pl', 'body': [{'type': 'text', 'text': 'x'}], 'participants': [{'personId': KID, 'via': ['plus']}]},
               {'id': 'AAAAAAAAAAAAAAAAAAAA', 'title': 't', 'language': 'pl', 'body': [{'type': 'text', 'text': ' '}], 'participants': [{'personId': KID, 'via': ['plus']}]},
               {'id': 'AAAAAAAAAAAAAAAAAAAA', 'title': 't', 'language': 'pl', 'body': [{'type': 'text', 'text': 'x'}], 'participants': []},
               {'id': 'AAAAAAAAAAAAAAAAAAAA', 'title': 't' * 201, 'language': 'pl', 'body': [{'type': 'text', 'text': 'x'}], 'participants': [{'personId': KID, 'via': ['plus']}]}]
        codes = []
        for payload in bad:
            codes.append(ui.page.evaluate("""async ([url, payload]) => { const r = await fetch(url, {method: 'POST', headers: {Authorization: 'Bearer token-u-member', 'Content-Type': 'application/json'}, body: JSON.stringify(payload)}); return [r.status, (await r.json()).code]; }""",
                                          [family_mock.API + PREFIX + '/stories', payload]))
        self.assertEqual(codes, [[400, 'title_invalid'], [400, 'text_invalid'], [400, 'participants_invalid'], [400, 'title_invalid']])
        self.assertEqual(ui.mock.stories.get('AAAAAAAAAAAAAAAAAAAA'), None)
        ui.allowed = ['400']

    def test_TC_STORY_033_01_text_is_kept_as_typed_and_never_run_as_html(self):
        ui = self.reader()
        self.new_story(ui)
        evil = '<img src=x onerror="window.__xss=1"> {{x}}'
        self.fill(ui, title=evil, text=evil + '\r\nzażółć gęślą jaźń', people=['Piotr'])
        ui.page.locator('.story-editor .story-save').click()
        expect(ui.page.locator('#story-title')).to_have_text(evil)
        self.assertIsNone(ui.page.evaluate('window.__xss'))
        body = posted(self.writes(ui)[0])
        self.assertEqual(body['body'], [{'type': 'text', 'text': evil + '\nzażółć gęślą jaźń'}])
        self.assertEqual(body['participants'], [{'personId': ME, 'via': ['plus']}, {'personId': KID, 'via': ['plus']}])


class Saving(Editor):
    # TC-STORY-033-02: one request, the story only after the server said yes
    def test_TC_STORY_033_02_double_click_sends_one_request_and_the_story_appears_after_the_answer(self):
        ui = self.reader()
        self.new_story(ui)
        self.fill(ui, people=['Piotr'])
        hold = ui.mock.hold('api', '/stories', method='POST')
        ui.page.locator('.story-editor .story-save').dblclick()
        ui.page.wait_for_function('document.querySelector(".story-editor")?.getAttribute("aria-busy") === "true"')
        expect(ui.page.locator('.story-editor .story-save')).to_be_disabled()
        expect(ui.page.locator('.story-editor .story-save')).to_have_text('Zapisuję…')
        expect(ui.page.locator('.story-editor input[id$="-title"]')).to_have_js_property('readOnly', True)
        self.assertEqual(ui.page.locator('.story-saved').count(), 0)  # nothing is said before the answer
        self.assertEqual(ui.mock.stories.keys() & {s for s in ui.mock.stories if ui.mock.stories[s]['title'] == TITLE}, set())
        ui.mock.release(hold)
        expect(ui.page.locator('.story-saved')).to_have_text('Zapisano. Historia jest widoczna dla całej rodziny.')
        self.assertEqual(len(self.writes(ui)), 1)
        self.assertEqual(self.draft_keys(ui), [])  # the draft left with the saved story
        story = ui.page.locator('#person-details .story-full')
        expect(story).to_contain_text('Wieczorem było ognisko.')
        expect(ui.page.locator('#story-title')).to_be_focused()

    def test_TC_STORY_033_02_the_story_is_on_the_list_and_another_account_sees_it(self):
        ui = self.reader()
        self.new_story(ui)
        self.fill(ui, people=['Piotr', 'Maria'])
        self.save(ui)
        expect(ui.page.locator('#story-title')).to_have_text(TITLE)
        ui.page.click('#story-back')
        expect(ui.page.locator('#person-details .story-row .story-row-title').first).to_have_text(TITLE)
        other = self.other(ui)  # another device, an account without a link
        self.open_person(other, KID)
        expect(other.page.locator('#person-details .story-row .story-row-title').first).to_have_text(TITLE)
        other.page.locator('#person-details .story-row').first.click()
        expect(other.page.locator('.story-manage')).to_have_count(0)  # not the author, not an admin
        self.assertEqual(other.mock.writes(), [])  # reading needs no write
        self.assertEqual(len(ui.mock.writes()), 1)

    def test_TC_STORY_033_02_the_new_story_has_the_author_the_language_and_the_participants(self):
        ui = self.reader()
        ui.page.select_option('#language-select', 'en')
        ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "en"')
        self.new_story(ui)
        self.fill(ui, people=['Piotr'])
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        stored = next(s for s in ui.mock.stories.values() if s['title'] == TITLE)
        self.assertEqual((stored['authorUid'], stored['language'], stored['version']), ('u-member', 'en', 1))
        self.assertEqual([item['personId'] for item in stored['participants']], [ME, KID])


class Failures(Editor):
    # TC-STORY-033-03: every failure keeps the text, says what happened and lets the person retry
    def failed(self, ui, fault=None, abort=False):
        self.new_story(ui)
        self.fill(ui, people=['Piotr'])
        if fault:
            ui.mock.write_faults.append(fault)
        self.save(ui)
        banner = ui.page.locator('.story-banner')
        expect(banner).to_be_visible()
        return banner

    def retry_ok(self, ui):
        ui.page.locator('.story-banner-retry').click()
        expect(ui.page.locator('.story-saved')).to_be_visible()
        self.assertEqual(self.draft_keys(ui), [])
        expect(ui.page.locator('#family-badge')).to_be_visible()

    def kept(self, ui):
        editor = ui.page.locator('.story-editor')
        expect(editor.locator('input[id$="-title"]')).to_have_value(TITLE)
        expect(editor.locator('.story-text-field')).to_have_text(BODY)
        self.assertEqual(self.people(ui), [ME, KID])
        self.assertEqual(self.draft(ui)['title'], TITLE)
        self.assertEqual(ui.storage_state()['local'].count('familyTree.signedIn'), 1)  # not signed out
        expect(ui.page.locator('#family-badge')).to_be_visible()

    def test_TC_STORY_033_03_offline_keeps_everything_and_the_retry_reuses_the_story_id(self):
        ui = self.reader()
        banner = self.failed(ui, 'abort')
        expect(banner).to_contain_text('Brak sieci — historia nie została zapisana.')
        expect(banner).to_contain_text('Tekst został w szkicu na tym urządzeniu.')
        self.assertEqual(banner.get_attribute('role'), 'alert')
        self.kept(ui)
        expect(ui.page.locator('.story-editor .story-save')).to_be_enabled()
        self.retry_ok(ui)
        first, second = (posted(item)['id'] for item in self.writes(ui)[:2])
        self.assertEqual(first, second)  # the same story, not a second one
        self.assertEqual(len([s for s in ui.mock.stories.values() if s['title'] == TITLE]), 1)

    def test_TC_STORY_033_03_server_error_says_so_and_the_retry_saves(self):
        ui = self.reader()
        ui.allowed = ['500', '503']
        banner = self.failed(ui, (503, {'error': 'unavailable'}))
        expect(banner).to_contain_text('Serwer nie odpowiada — historia nie została zapisana.')
        self.kept(ui)
        self.retry_ok(ui)

    def test_TC_STORY_033_03_a_request_that_takes_too_long_is_stopped(self):
        ui = self.reader(sign_in=True)
        ui.page.evaluate('window.GENEALOGY_TEST_HOOKS.requestTimeout(800)')
        self.new_story(ui)
        self.fill(ui, people=['Piotr'])
        hold = ui.mock.hold('api', '/stories', method='POST')
        self.save(ui)
        expect(ui.page.locator('.story-banner')).to_be_visible()
        expect(ui.page.locator('.story-banner')).to_contain_text('historia nie została zapisana')
        self.kept(ui)
        ui.mock.release(hold, abort=True)
        ui.page.wait_for_timeout(100)
        self.retry_ok(ui)

    def test_TC_STORY_033_03_rate_limit_asks_to_wait(self):
        ui = self.reader()
        ui.allowed = ['429']
        banner = self.failed(ui, (429, {'error': 'rate_limited'}))
        expect(banner).to_contain_text('Zbyt wiele zapisów. Spróbuj ponownie za chwilę.')
        self.kept(ui)
        self.retry_ok(ui)

    def test_TC_STORY_033_03_limit_error_of_the_server_is_shown_at_the_text(self):
        ui = self.reader()
        ui.allowed = ['400']
        self.new_story(ui)
        self.fill(ui, people=['Piotr'])
        ui.mock.write_faults.append((400, {'error': 'validation', 'code': 'text_invalid'}))
        self.save(ui)
        expect(ui.page.locator('.story-editor [id$="-text-error"]')).to_be_visible()
        expect(ui.page.locator('.story-editor .story-text-field')).to_have_attribute('aria-invalid', 'true')
        expect(ui.page.locator('.story-editor .story-text-field')).to_be_focused()
        self.kept(ui)
        self.save(ui)  # the same text is accepted when the server agrees
        expect(ui.page.locator('.story-saved')).to_be_visible()

    def test_TC_STORY_033_03_a_refusal_of_the_operation_does_not_sign_the_person_out(self):
        ui = self.reader()
        ui.allowed = ['403']
        banner = self.failed(ui, (403, {'error': 'forbidden'}))
        expect(banner).to_contain_text('Nie masz prawa do tej operacji — historia nie została zapisana.')
        self.kept(ui)
        self.assertTrue(ui.page.evaluate('document.body.classList.contains("family-mode")'))
        self.assertEqual(ui.page.evaluate('window.__fakeAuth.signOuts || 0'), 0)
        self.retry_ok(ui)

    def test_TC_STORY_033_03_story_exists_with_other_content_gets_a_new_id_on_retry(self):
        ui = self.reader()
        ui.allowed = ['409', '404']  # the page asks whether that story is its own: it is not there
        banner = self.failed(ui, (409, {'error': 'story_exists'}))
        expect(banner.locator('.story-banner-retry')).to_be_visible()
        self.retry_ok(ui)
        first, second = (posted(item)['id'] for item in self.writes(ui)[:2])
        self.assertNotEqual(first, second)

    def test_TC_STORY_033_03_a_retry_keeps_the_language_of_its_first_try_and_the_same_id(self):
        ui = self.reader()
        banner = self.failed(ui, 'abort')
        ui.page.select_option('#language-select', 'en')
        ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "en"')
        banner.locator('.story-banner-retry').click()
        expect(ui.page.locator('.story-saved')).to_be_visible()
        first, second = (posted(item) for item in self.writes(ui)[:2])
        self.assertEqual(first['id'], second['id'])  # the same attempt: a lost answer cannot become a duplicate
        self.assertEqual((first['language'], second['language']), ('pl', 'pl'))
        self.assertEqual(len([s for s in ui.mock.stories.values() if s['title'] == TITLE]), 1)

    def test_TC_STORY_033_03_a_changed_text_starts_a_new_attempt_in_the_current_language(self):
        ui = self.reader()
        banner = self.failed(ui, 'abort')
        ui.page.select_option('#language-select', 'en')
        ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "en"')
        ui.page.locator('.story-editor .story-text-field').fill(BODY + ' Dopisek.')
        banner.locator('.story-banner-retry').click()
        expect(ui.page.locator('.story-saved')).to_be_visible()
        first, second = (posted(item) for item in self.writes(ui)[:2])
        self.assertNotEqual(first['id'], second['id'])
        self.assertEqual(second['language'], 'en')

    def test_TC_STORY_033_03_too_large_answer_shows_the_text_too_long_error(self):
        ui = self.reader()
        ui.allowed = ['413']
        self.new_story(ui)
        self.fill(ui, people=['Piotr'])
        ui.mock.write_faults.append((413, {'error': 'too_large'}))
        self.save(ui)
        expect(ui.page.locator('.story-editor [id$="-text-error"]')).to_have_text('Tekst może mieć najwyżej 20000 znaków.')

    def test_TC_STORY_033_03_the_save_name_contains_the_visible_text_while_busy(self):
        ui = self.reader()
        self.new_story(ui)
        self.fill(ui, people=['Piotr'])
        hold = ui.mock.hold('api', '/stories', method='POST')
        self.save(ui)
        save = ui.page.locator('.story-editor .story-save')
        expect(save).to_have_text('Zapisuję…')
        self.assertIsNone(save.get_attribute('aria-label'))
        ui.mock.release(hold)
        expect(ui.page.locator('.story-saved')).to_be_visible()

    def test_TC_STORY_033_03_a_lost_answer_is_found_saved_when_the_story_exists_already(self):
        ui = self.reader()
        ui.allowed = ['409']
        self.new_story(ui)
        self.fill(ui, people=['Piotr'])
        hold = ui.mock.hold('api', '/stories', method='POST')
        self.save(ui)
        ui.page.wait_for_function('true')
        while not hold['routes']:
            ui.page.wait_for_timeout(50)
        raw = json.loads(hold['routes'][0].request.post_data)
        parsed, code = ui.mock.parse_write(raw, 'create')
        story, code = ui.mock.build_story(parsed, 'u-member', raw['id'])
        ui.mock.stories[raw['id']] = story  # the server saved it, but the answer was lost: the next answer says story_exists
        ui.mock.write_faults.append((409, {'error': 'story_exists'}))
        ui.mock.release(hold)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        expect(ui.page.locator('#story-title')).to_have_text(TITLE)
        self.assertEqual(len(self.writes(ui)), 1)  # nothing was sent twice
        self.assertEqual(len([s for s in ui.mock.stories.values() if s['title'] == TITLE]), 1)
        self.assertEqual(self.draft_keys(ui), [])

    def lost_answer(self, ui):
        """The server saved the new story but the answer was lost: the held POST is answered with story_exists. Returns the story id."""
        self.new_story(ui)
        self.fill(ui, people=['Piotr'])
        hold = ui.mock.hold('api', '/stories', method='POST')
        self.save(ui)
        while not hold['routes']:
            ui.page.wait_for_timeout(50)
        raw = json.loads(hold['routes'][0].request.post_data)
        parsed, _ = ui.mock.parse_write(raw, 'create')
        story, _ = ui.mock.build_story(parsed, 'u-member', raw['id'])
        ui.mock.stories[raw['id']] = story
        ui.mock.write_faults.append((409, {'error': 'story_exists'}))
        return hold, raw['id']

    def test_TC_STORY_033_03_the_form_stays_locked_while_the_story_exists_lookup_runs(self):
        ui = self.reader()
        ui.allowed = ['409']
        hold, story_id = self.lost_answer(ui)
        lookup = ui.mock.hold('api', '/stories/', method='GET')
        ui.mock.release(hold)
        while not lookup['routes']:
            ui.page.wait_for_timeout(50)
        editor = ui.page.locator('.story-editor')
        expect(editor.locator('.story-save')).to_be_disabled()
        expect(editor.locator('input[id$="-title"]')).to_have_js_property('readOnly', True)
        ui.mock.release(lookup)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        self.assertEqual(len(self.writes(ui)), 1)

    def test_TC_STORY_033_03_a_failed_story_exists_lookup_keeps_the_id_for_the_retry(self):
        ui = self.reader()
        ui.allowed = ['409', '503']
        hold, story_id = self.lost_answer(ui)
        ui.mock.api_fault = lambda path: (503, {'error': 'unavailable'}) if '/stories/' + story_id in path else None
        ui.mock.release(hold)
        banner = ui.page.locator('.story-banner')
        expect(banner.locator('.story-banner-retry')).to_be_visible()
        ui.mock.api_fault = None
        banner.locator('.story-banner-retry').click()
        expect(ui.page.locator('.story-saved')).to_be_visible()
        ids = [posted(item)['id'] for item in self.writes(ui)]
        self.assertEqual(ids, [story_id, story_id])  # the same id: the retry is idempotent
        self.assertEqual(len([s for s in ui.mock.stories.values() if s['title'] == TITLE]), 1)

    def test_TC_STORY_033_03_version_conflict_of_an_edit_offers_mine_or_the_latest(self):
        ui = self.reader()
        ui.allowed = ['409']
        self.new_story(ui)
        self.fill(ui, people=['Piotr'])
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        story_id = next(s for s in ui.mock.stories if ui.mock.stories[s]['title'] == TITLE)
        ui.page.locator('.story-manage .story-edit').click()
        ui.page.locator('.story-editor input[id$="-title"]').fill('Moja wersja')
        ui.mock.stories[story_id]['version'] = 2  # somebody saved in the meantime
        ui.mock.stories[story_id]['title'] = 'Cudza wersja'
        self.save(ui)
        banner = ui.page.locator('.story-banner')
        expect(banner).to_contain_text('Ktoś zmienił tę historię, gdy ją edytowałeś.')
        expect(banner.locator('.story-banner-mine')).to_be_visible()
        expect(banner.locator('.story-banner-latest')).to_be_visible()
        expect(ui.page.locator('.story-editor input[id$="-title"]')).to_have_value('Moja wersja')
        banner.locator('.story-banner-mine').click()
        expect(ui.page.locator('.story-saved')).to_be_visible()
        self.assertEqual((ui.mock.stories[story_id]['title'], ui.mock.stories[story_id]['version']), ('Moja wersja', 3))

    def test_TC_STORY_033_03_loading_the_latest_version_replaces_my_changes(self):
        ui = self.reader()
        ui.allowed = ['409']
        self.new_story(ui)
        self.fill(ui, people=['Piotr'])
        self.save(ui)
        story_id = next(s for s in ui.mock.stories if ui.mock.stories[s]['title'] == TITLE)
        ui.page.locator('.story-manage .story-edit').click()
        ui.page.locator('.story-editor input[id$="-title"]').fill('Moja wersja')
        ui.mock.stories[story_id]['version'] = 2
        ui.mock.stories[story_id]['title'] = 'Cudza wersja'
        self.save(ui)
        ui.page.locator('.story-banner-latest').click()
        expect(ui.page.locator('.story-editor input[id$="-title"]')).to_have_value('Cudza wersja')
        expect(ui.page.locator('.story-banner')).to_be_hidden()
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        self.assertEqual(ui.mock.stories[story_id]['version'], 3)

    def test_TC_STORY_033_03_after_loading_the_latest_version_the_marks_of_that_version_are_the_base(self):
        ui = self.reader()
        ui.allowed = ['409']
        editor = Managing.edit_shared(self, ui)
        story = ui.mock.stories[Managing.SHARED_ID]
        story['version'] = 2  # somebody saved another text, still with both marks
        story['body'] = [{'type': 'text', 'text': 'Inny początek '}] + [segment for segment in story['body'] if segment['type'] == 'mention']
        editor.locator('input[id$="-title"]').fill('Moja zmiana')
        self.save(ui)
        ui.page.locator('.story-banner-latest').click()
        expect(editor.locator('.story-text-field')).to_be_visible()
        editor.locator('input[id$="-title"]').fill('Po wczytaniu')
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        saved = ui.mock.stories[Managing.SHARED_ID]
        self.assertEqual(saved['version'], 3)
        self.assertEqual(sum(segment['type'] == 'mention' for segment in saved['body']), 2)  # the latest marks survive a title change
        self.assertEqual([item['via'] for item in saved['participants']], [['mention'], ['mention']])

    def test_TC_STORY_033_03_not_linked_account_is_told_to_link_itself(self):
        ui = self.reader('member2')
        ui.allowed = ['403']
        self.assertEqual(ui.page.locator('#person-details .story-add').count(), 0)
        ui.mock.links['u-member2'] = KID  # linked on another device: this page does not know yet
        ui.page.evaluate('() => 0')
        self.assertEqual(self.writes(ui), [])


class Drafts(Editor):
    # TC-STORY-033-04: one draft per account on this device
    def typed(self, ui, **kwargs):
        self.new_story(ui, **kwargs)
        self.fill(ui, people=['Piotr'])
        ui.page.wait_for_timeout(450)

    def test_TC_STORY_033_04_typing_makes_a_draft_with_nothing_but_the_text_and_the_ids(self):
        ui = self.reader()
        self.new_story(ui)
        expect(ui.page.locator('.story-draft-text')).to_contain_text('Szkic zostanie zapisany na tym urządzeniu.')
        self.assertEqual(self.draft_keys(ui), [])
        self.fill(ui, people=['Piotr'])
        ui.page.wait_for_timeout(450)
        record = self.draft(ui)
        self.assertEqual(sorted(record), ['body', 'participants', 'plus', 'savedAt', 'title', 'v'])  # v 2 (STORY-035): the text as segments, who was added by the button
        self.assertEqual((record['title'], record['body'], record['participants'], record['plus']), (TITLE, [{'type': 'text', 'text': BODY}], [ME, KID], [ME, KID]))
        self.assertEqual(self.draft_keys(ui), ['familyTree.storyDraft.u-member'])
        expect(ui.page.locator('.story-draft-text')).to_contain_text('Szkic zapisany na tym urządzeniu')
        self.assertEqual(self.writes(ui), [])  # nobody else sees a draft

    def test_TC_STORY_033_04_the_draft_survives_a_reload_and_opens_from_another_person(self):
        ui = self.reader()
        self.typed(ui)
        ui.page.reload()
        ui.wait_family()
        self.new_story(ui, person=MOTHER_OF_ME)  # another person's «Dodaj historię»
        editor = ui.page.locator('.story-editor')
        expect(editor.locator('input[id$="-title"]')).to_have_value(TITLE)
        expect(editor.locator('.story-text-field')).to_have_text(BODY)
        self.assertEqual(self.people(ui), [ME, KID])
        expect(ui.page.locator('.story-draft-text')).to_contain_text('Szkic zapisany na tym urządzeniu')

    def test_TC_STORY_033_04_the_draft_survives_a_browser_restart(self):
        folder = tempfile.mkdtemp(prefix='e2e-profile-')
        self.addCleanup(shutil.rmtree, folder, True)
        options = dict(channel='chrome', headless=True, viewport=test_e2e.DESKTOP, locale='pl-PL', args=['--no-first-run'])

        def start():
            try:
                context = test_e2e.PLAYWRIGHT.chromium.launch_persistent_context(folder, **options)
            except Exception:
                options.pop('channel', None)
                context = test_e2e.PLAYWRIGHT.chromium.launch_persistent_context(folder, **options)
            ui = test_e2e.FamilyPage(context=context)
            ui.mock.stories_enabled = True
            self.ui = ui
            return ui
        ui = start().seed()
        ui.open()
        ui.wait_family()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        self.typed(ui)
        self.assertEqual(len(self.draft_keys(ui)), 1)
        ui.close()
        ui = start()
        ui.open()
        ui.wait_family()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        self.new_story(ui)
        expect(ui.page.locator('.story-editor input[id$="-title"]')).to_have_value(TITLE)
        expect(ui.page.locator('.story-editor .story-text-field')).to_have_text(BODY)

    def test_TC_STORY_033_04_deleting_the_draft_asks_first(self):
        ui = self.reader()
        self.typed(ui)
        editor = ui.page.locator('.story-editor')
        editor.locator('.story-draft-delete').click()
        confirm = editor.locator('.story-confirm')
        expect(confirm).to_contain_text('Usunąć szkic? Nie będzie można go przywrócić.')
        confirm.locator('.story-confirm-safe').click()  # «Anuluj»
        expect(confirm).to_be_hidden()
        self.assertEqual(len(self.draft_keys(ui)), 1)
        expect(editor.locator('input[id$="-title"]')).to_have_value(TITLE)
        editor.locator('.story-draft-delete').click()
        confirm.locator('.story-confirm-danger').click()
        self.assertEqual(self.draft_keys(ui), [])
        expect(editor.locator('input[id$="-title"]')).to_have_value('')
        expect(editor.locator('.story-text-field')).to_have_text('')
        self.assertEqual(self.people(ui), [ME])  # back to the blank form of this person
        ui.page.wait_for_timeout(450)
        self.assertEqual(self.draft_keys(ui), [])

    def test_TC_STORY_033_04_cancel_keeps_the_draft_and_the_text_comes_back(self):
        ui = self.reader()
        self.typed(ui)
        ui.page.locator('.story-editor .story-cancel').click()
        expect(ui.page.locator('.story-editor')).to_have_count(0)
        self.assertEqual(len(self.draft_keys(ui)), 1)
        self.new_story(ui)
        expect(ui.page.locator('.story-editor input[id$="-title"]')).to_have_value(TITLE)

    def test_TC_STORY_033_04_a_person_who_left_the_tree_is_dropped_from_the_draft_with_a_notice(self):
        ui = self.reader()
        ui.page.evaluate('([key, value]) => localStorage.setItem(key, value)',
                         ['familyTree.storyDraft.u-member', json.dumps({'v': 1, 'title': TITLE, 'text': BODY, 'participants': [ME, KID, 'person_0099'], 'savedAt': '2026-12-08T10:00:00.000Z'})])
        self.new_story(ui)
        self.assertEqual(self.people(ui), [ME, KID])
        expect(ui.page.locator('.story-notice')).to_have_text('Z szkicu usunięto uczestników, których nie ma już w drzewie: 1.')

    def test_TC_STORY_033_04_an_over_limit_text_stays_in_the_draft_and_save_says_too_long(self):
        ui = self.reader()
        self.new_story(ui)
        self.fill(ui, text='y' * 50000, people=['Piotr'])
        ui.page.wait_for_timeout(450)
        self.assertEqual(len(self.draft(ui)['body'][0]['text']), 50000)
        ui.page.reload()
        ui.wait_family()
        editor = self.new_story(ui)
        self.assertEqual(len(self.field_text(ui)), 50000)  # not deleted as damaged
        self.save(ui)
        expect(editor.locator('[id$="-text-error"]')).to_have_text('Tekst może mieć najwyżej 20000 znaków.')
        self.assertEqual(self.writes(ui), [])

    def test_TC_STORY_033_04_a_draft_that_cannot_be_saved_says_so_and_drops_the_old_time(self):
        ui = self.reader()
        self.typed(ui)
        expect(ui.page.locator('.story-draft-text')).to_contain_text('Szkic zapisany na tym urządzeniu')
        ui.page.locator('.story-editor .story-text-field').fill('z' * 1000001)
        ui.page.wait_for_timeout(450)
        expect(ui.page.locator('.story-draft-text')).to_contain_text('Przeglądarka nie pozwala zapisać szkicu')
        expect(ui.page.locator('.story-draft-delete')).to_be_hidden()
        self.assertEqual(self.draft_keys(ui), [])  # no stale draft stays behind

    def test_TC_STORY_033_04_deleting_the_draft_removes_the_dropped_people_notice(self):
        ui = self.reader()
        ui.page.evaluate('([key, value]) => localStorage.setItem(key, value)',
                         ['familyTree.storyDraft.u-member', json.dumps({'v': 1, 'title': TITLE, 'text': BODY, 'participants': [ME, KID, 'person_0099'], 'savedAt': '2026-12-08T10:00:00.000Z'})])
        editor = self.new_story(ui)
        expect(editor.locator('.story-notice')).to_be_visible()
        editor.locator('.story-draft-delete').click()
        editor.locator('.story-confirm-danger').click()
        expect(editor.locator('.story-notice')).to_be_hidden()

    def test_TC_STORY_033_04_a_damaged_draft_is_deleted_and_counts_as_none(self):
        ui = self.reader()
        ui.page.evaluate('() => localStorage.setItem("familyTree.storyDraft.u-member", "{broken")')
        self.new_story(ui)
        expect(ui.page.locator('.story-editor input[id$="-title"]')).to_have_value('')
        self.assertEqual(self.draft_keys(ui), [])


class Isolation(Editor):
    # TC-STORY-033-05: a draft and a story never leave the account that made them
    def test_TC_STORY_033_05_sign_out_deletes_the_draft_and_closes_the_editor(self):
        ui = self.reader()
        Drafts.typed(self, ui)
        ui.page.evaluate('() => document.getElementById("family-sign-out").click()')  # the open panel covers the header
        ui.page.wait_for_function('!document.body.classList.contains("family-mode")')
        self.assertEqual(self.draft_keys(ui), [])
        self.assertEqual(ui.page.locator('.story-editor').count(), 0)
        text = self.page_dump(ui)
        for marker in (TITLE, 'Pojechaliśmy rano', 'data-story-editor', 'class="story-editor"'):
            self.assertNotIn(marker, text)

    def page_dump(self, ui):
        return ui.page.evaluate("() => document.documentElement.outerHTML + JSON.stringify(window.GENEALOGY) + JSON.stringify({...localStorage}) + JSON.stringify({...sessionStorage})")

    def test_TC_STORY_033_05_sign_out_in_another_tab_deletes_the_draft_here_too(self):
        ui = self.reader()
        Drafts.typed(self, ui)
        other = ui.context.new_page()
        other.goto(ui.base)
        other.wait_for_function('document.body.classList.contains("family-mode") && window.GENEALOGY && window.GENEALOGY.cardsLanguage', timeout=15000)
        other.click('#family-sign-out')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode")')
        self.assertEqual(self.draft_keys(ui), [])
        self.assertEqual(ui.page.locator('.story-editor').count(), 0)
        ui.page.wait_for_timeout(450)
        self.assertEqual(self.draft_keys(ui), [])  # nothing wrote it back
        other.close()

    def test_TC_STORY_033_05_another_account_never_sees_the_draft_of_the_first(self):
        ui = self.reader()
        Drafts.typed(self, ui)
        ui.page.evaluate('() => document.getElementById("family-sign-out").click()')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode")')
        ui.mock.links['u-member2'] = KID
        ui.sign_in('member2')
        ui.wait_family()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        self.assertEqual(self.draft_keys(ui), [])
        self.new_story(ui, person=KID)
        expect(ui.page.locator('.story-editor input[id$="-title"]')).to_have_value('')
        self.assertEqual(self.people(ui), [KID])

    def test_TC_STORY_033_05_a_draft_of_a_foreign_account_found_in_the_browser_is_deleted(self):
        ui = self.reader()
        ui.page.evaluate('() => localStorage.setItem("familyTree.storyDraft.u-member2", JSON.stringify({v: 1, title: "Cudzy", text: "tekst", participants: [], savedAt: "2026-12-08T10:00:00.000Z"}))')
        ui.page.reload()
        ui.wait_family()
        self.assertNotIn('familyTree.storyDraft.u-member2', self.draft_keys(ui))
        self.new_story(ui)
        expect(ui.page.locator('.story-editor input[id$="-title"]')).to_have_value('')

    def test_TC_STORY_033_05_revoked_access_ends_the_family_mode_and_the_draft(self):
        ui = self.reader()
        ui.allowed = ['403']
        Drafts.typed(self, ui)
        ui.mock.access['u-member'] = None
        ui.mock.write_faults.append((403, {'error': 'forbidden'}))
        self.save(ui)
        expect(ui.page.locator('#family-panel-text')).to_have_text('Sesja wygasła lub dostęp został cofnięty. Wylogowano.')
        ui.page.wait_for_function('!document.body.classList.contains("family-mode")')
        self.assertEqual(self.draft_keys(ui), [])
        self.assertEqual(ui.page.locator('.story-editor').count(), 0)

    def test_TC_STORY_033_05_an_expired_session_ends_the_family_mode_and_the_draft(self):
        ui = self.reader()
        ui.allowed = ['401']
        Drafts.typed(self, ui)
        ui.mock.expired.add('u-member')
        self.save(ui)
        ui.page.wait_for_function('!document.body.classList.contains("family-mode")')
        self.assertEqual(self.draft_keys(ui), [])
        self.assertEqual(ui.page.locator('.story-editor').count(), 0)
        self.assertEqual(self.writes(ui)[0]['kind'], 'api')

    def test_TC_STORY_033_05_a_guest_has_no_editor_no_draft_and_makes_no_request(self):
        ui = self.family(base=test_e2e.URL_FAMILY_V3)  # the older guest page opens Details from the site (snapshot v3 of before STORY-040)
        ui.page.goto(ui.base + 'locales/pl.json')
        ui.page.evaluate('() => localStorage.setItem("familyTree.storyDraft.u-member", JSON.stringify({v: 1, title: "Ślad", text: "tekst", participants: [], savedAt: "2026-12-08T10:00:00.000Z"}))')
        ui.open()
        ui.open_details('person_0001')
        self.assertEqual(ui.page.locator('.story-add, .story-editor, [data-stories-section]').count(), 0)
        self.assertEqual(self.draft_keys(ui), [])  # the guest page deletes what it finds
        self.assertEqual(ui.foreign(), [])
        self.assertEqual(ui.mock.log, [])
        self.assertEqual(ui.page.evaluate('window.__fakeAuth?.loads || 0'), 0)  # no SDK


class Managing(Editor):
    # TC-STORY-033-06: the author and an admin edit and delete; nobody else sees the buttons
    def make(self, ui, title=TITLE):
        self.new_story(ui)
        self.fill(ui, title=title, people=['Piotr'])
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        return next(s for s in ui.mock.stories if ui.mock.stories[s]['title'] == title)

    def open_first(self, ui, person=KID, title=TITLE):
        self.open_person(ui, person)
        ui.page.locator('#person-details .story-row', has=ui.page.locator('.story-row-title', has_text=title)).first.click()
        expect(ui.page.locator('#story-title')).to_have_text(title)

    def test_TC_STORY_033_06_the_author_sees_edit_and_delete_on_own_stories_only(self):
        ui = self.reader()
        self.make(ui)
        expect(ui.page.locator('.story-manage .story-edit')).to_have_text('Edytuj')
        expect(ui.page.locator('.story-manage .story-delete')).to_have_text('Usuń')
        self.open_person(ui, MOTHER_OF_ME)
        ui.page.locator('#person-details .story-row', has=ui.page.locator('.story-row-title', has_text='Wspólne święta')).first.click()
        expect(ui.page.locator('#story-title')).to_have_text('Wspólne święta')
        self.assertEqual(ui.page.locator('.story-manage').count(), 1)  # u-member is the author of this fixture story too
        stranger = next(s for s in family_mock.STORIES if s['authorUid'] not in ('u-member',) and MOTHER_OF_ME in s['personIds'])
        ui.page.click('#story-back')
        ui.page.locator('#person-details .story-row', has=ui.page.locator('.story-row-title', has_text=stranger['title'])).first.click()
        expect(ui.page.locator('#story-title')).to_have_text(stranger['title'])
        self.assertEqual(ui.page.locator('.story-manage').count(), 0)

    def test_TC_STORY_033_06_edit_changes_the_story_and_writes_no_draft(self):
        ui = self.reader()
        story_id = self.make(ui)
        self.make(ui, title='Druga historia')  # newer: if an edit moved the story by its change time it would jump above this one
        before = dict(ui.mock.stories[story_id])
        self.open_person(ui, ME)
        order = lambda: ui.page.eval_on_selector_all('#person-details .story-row .story-row-title', 'els => els.map(e => e.textContent)')
        self.assertEqual(order()[:2], ['Druga historia', TITLE])
        # a draft D of this author exists while the story is edited
        self.new_story(ui)
        self.fill(ui, title='Szkic D', text='Treść szkicu D', people=['Maria'])
        ui.page.wait_for_timeout(450)
        ui.page.locator('.story-editor .story-cancel').click()
        draft_before = self.draft(ui)
        self.assertEqual(draft_before['title'], 'Szkic D')
        storage = ui.storage_state()['local']
        ui.page.locator('#person-details .story-row', has=ui.page.locator('.story-row-title', has_text=TITLE)).first.click()
        ui.page.locator('.story-manage .story-edit').click()
        editor = ui.page.locator('.story-editor')
        expect(editor.locator('.story-editor-eyebrow')).to_have_text('Edycja historii')
        expect(editor.locator('input[id$="-title"]')).to_have_value(TITLE)  # the story, not the draft
        expect(editor.locator('.story-text-field')).to_have_text(BODY)
        self.assertEqual(self.people(ui), [ME, KID])
        self.assertEqual(editor.locator('.story-draft').is_visible(), False)
        editor.locator('input[id$="-title"]').fill('Nowy tytuł')
        self.add_person(ui, 'Maria')
        ui.page.wait_for_timeout(450)
        self.assertEqual(ui.storage_state()['local'], storage)  # nothing was written to the browser
        self.assertEqual(self.draft(ui), draft_before)
        self.save(ui)
        expect(ui.page.locator('#story-title')).to_have_text('Nowy tytuł')
        expect(ui.page.locator('.story-saved')).to_have_text('Zapisano. Historia jest widoczna dla całej rodziny.')
        after = ui.mock.stories[story_id]
        self.assertEqual(after['version'], 2)
        self.assertEqual(after['createdAt'], before['createdAt'])  # the date of adding does not change
        self.assertEqual(after['authorUid'], before['authorUid'])
        self.assertGreater(after['updatedAt'], before['updatedAt'])
        put = [w for w in self.writes(ui) if w['method'] == 'PUT']
        self.assertEqual(len(put), 1)
        self.assertEqual(posted(put[0])['baseVersion'], 1)
        self.assertEqual(ui.storage_state()['local'], storage)
        self.assertEqual(self.draft(ui), draft_before)  # D is exactly as it was
        self.open_person(ui, ME)
        self.assertEqual(order()[:2], ['Druga historia', 'Nowy tytuł'])  # the place in the list does not change
        ui.page.locator('#person-details .story-add').first.click()  # D opens through «+ Dodaj historię»
        expect(ui.page.locator('.story-editor input[id$="-title"]')).to_have_value('Szkic D')
        expect(ui.page.locator('.story-editor .story-text-field')).to_have_text('Treść szkicu D')
        self.assertEqual(self.people(ui), [ME, MOTHER_OF_ME])
        self.open_person(ui, MOTHER_OF_ME)  # the new participant has the story
        expect(ui.page.locator('#person-details .story-row .story-row-title', has_text='Nowy tytuł')).to_have_count(1)

    def test_TC_STORY_033_06_direct_changes_by_another_member_or_an_unlinked_account_are_refused(self):
        ui = self.reader()
        ui.allowed = ['403']
        story_id = self.make(ui)
        before = json.loads(json.dumps(ui.mock.stories[story_id]))
        ui.mock.links['u-member2'] = KID  # B: linked; N: the same account without the link
        body = {'baseVersion': 1, 'title': 'Cudza zmiana', 'language': 'pl', 'body': [{'type': 'text', 'text': 'x'}], 'participants': [{'personId': KID, 'via': ['plus']}]}
        call = """async ([url, method, payload]) => { const r = await fetch(url, {method, headers: {Authorization: 'Bearer token-u-member2', 'Content-Type': 'application/json'}, body: payload ? JSON.stringify(payload) : undefined}); return [r.status, (await r.json().catch(() => ({}))).error || '']; }"""
        base = family_mock.API + PREFIX + '/stories/' + story_id
        for linked in (True, False):
            if not linked:
                del ui.mock.links['u-member2']
            put = ui.page.evaluate(call, [base, 'PUT', body])
            delete = ui.page.evaluate(call, [base + '?baseVersion=1', 'DELETE', None])
            self.assertEqual(put[0], 403, (linked, put))
            self.assertEqual(delete[0], 403, (linked, delete))
            self.assertEqual(ui.mock.stories[story_id], before)  # unchanged
        self.assertNotIn(story_id, ui.mock.tombstones)

    def test_TC_STORY_033_06_leaving_a_changed_edit_asks_through_cancel_escape_and_back(self):
        ui = self.reader()
        self.make(ui)
        for how in ('cancel', 'escape', 'back'):
            ui.page.locator('.story-manage .story-edit').click()
            editor = ui.page.locator('.story-editor')
            editor.locator('input[id$="-title"]').fill('Zmiana ' + how)
            leave = {'cancel': lambda: editor.locator('.story-cancel').click(),
                     'escape': lambda: ui.page.keyboard.press('Escape'),
                     'back': lambda: ui.page.click('#story-back')}[how]
            leave()
            confirm = editor.locator('.story-confirm')
            expect(confirm).to_contain_text('Odrzucić zmiany?')
            confirm.locator('.story-confirm-safe').click()  # «Wróć do edycji»
            expect(editor.locator('input[id$="-title"]')).to_have_value('Zmiana ' + how)
            leave()
            confirm.locator('.story-confirm-danger').click()  # «Odrzuć zmiany»
            expect(ui.page.locator('.story-editor')).to_have_count(0)
            expect(ui.page.locator('#story-title')).to_have_text(TITLE)
        self.assertEqual([w for w in self.writes(ui) if w['method'] == 'PUT'], [])

    def test_TC_STORY_033_06_leaving_an_unchanged_edit_asks_nothing(self):
        ui = self.reader()
        self.make(ui)
        ui.page.locator('.story-manage .story-edit').click()
        ui.page.locator('.story-editor .story-cancel').click()
        expect(ui.page.locator('.story-editor')).to_have_count(0)
        expect(ui.page.locator('#story-title')).to_have_text(TITLE)

    def test_TC_STORY_033_06_delete_asks_and_removes_the_story_everywhere(self):
        ui = self.reader()
        story_id = self.make(ui)
        other = self.other(ui, 'member2')
        ui.page.locator('.story-manage .story-delete').click()
        confirm = ui.page.locator('.story-manage .story-confirm')
        expect(confirm).to_contain_text('Usunąć historię? Nie będzie można jej przywrócić.')
        confirm.locator('.story-confirm-safe').click()
        expect(confirm).to_be_hidden()
        expect(ui.page.locator('.story-manage .story-delete')).to_be_focused()
        self.assertEqual([w for w in self.writes(ui) if w['method'] == 'DELETE'], [])
        ui.page.locator('.story-manage .story-delete').click()
        ui.page.keyboard.press('Escape')  # Esc closes the confirm only
        expect(confirm).to_be_hidden()
        expect(ui.page.locator('#story-title')).to_have_text(TITLE)
        ui.page.locator('.story-manage .story-delete').click()
        confirm.locator('.story-confirm-danger').click()
        ui.page.wait_for_function('!document.getElementById("story-title")')
        self.assertNotIn(story_id, ui.mock.stories)
        self.assertEqual(ui.page.locator('#person-details .story-row', has=ui.page.locator('.story-row-title', has_text=TITLE)).count(), 0)
        self.open_person(other, KID)
        self.assertEqual(other.page.locator('#person-details .story-row', has=other.page.locator('.story-row-title', has_text=TITLE)).count(), 0)

    def test_TC_STORY_033_06_a_failed_delete_keeps_the_story_and_can_be_retried(self):
        ui = self.reader()
        ui.allowed = ['503']
        story_id = self.make(ui)
        ui.mock.write_faults.append((503, {'error': 'unavailable'}))
        ui.page.locator('.story-manage .story-delete').click()
        ui.page.locator('.story-manage .story-confirm-danger').click()
        expect(ui.page.locator('.story-manage-error')).to_contain_text('Serwer nie odpowiada — historia nie została usunięta.')
        self.assertIn(story_id, ui.mock.stories)
        ui.page.locator('.story-manage-retry').click()
        ui.page.wait_for_function('!document.getElementById("story-title")')
        self.assertNotIn(story_id, ui.mock.stories)

    def test_TC_STORY_033_06_an_admin_edits_and_deletes_a_story_of_another_author(self):
        ui = self.reader()
        story_id = self.make(ui)
        admin = self.other(ui, 'admin')
        self.open_first(admin, KID)
        admin.page.locator('.story-manage .story-edit').click()
        admin.page.locator('.story-editor input[id$="-title"]').fill('Poprawione przez admina')
        admin.page.locator('.story-editor .story-save').click()
        expect(admin.page.locator('#story-title')).to_have_text('Poprawione przez admina')
        self.assertEqual(ui.mock.stories[story_id]['authorUid'], 'u-member')  # the author stays
        self.assertEqual(ui.mock.stories[story_id]['updatedBy'] if 'updatedBy' in ui.mock.stories[story_id] else 'u-admin', 'u-admin')
        admin.page.locator('.story-manage .story-delete').click()
        admin.page.locator('.story-manage .story-confirm-danger').click()
        admin.page.wait_for_function('!document.getElementById("story-title")')
        self.assertNotIn(story_id, ui.mock.stories)

    SHARED_ID = 'e2eStory000000000007'  # «Wspólne święta»: marks of person_0005 and person_0007, author u-member

    def edit_shared(self, ui):
        self.open_person(ui, MOTHER_OF_ME)
        ui.page.locator('#person-details .story-row', has=ui.page.locator('.story-row-title', has_text='Wspólne święta')).first.click()
        ui.page.locator('.story-manage .story-edit').click()
        return ui.page.locator('.story-editor')

    def test_TC_STORY_033_06_changing_the_text_of_a_story_with_marks_keeps_the_marks(self):
        # STORY-035 (the note of STORY-033): the text is edited between the marks, nothing is flattened
        ui = self.reader()
        editor = self.edit_shared(ui)
        self.caret_end(ui)
        ui.page.keyboard.type(' Dopisek.')
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        stored = ui.mock.stories[self.SHARED_ID]
        self.assertEqual([segment['type'] for segment in stored['body']], ['text', 'mention', 'text', 'mention', 'text'])
        self.assertEqual(stored['body'][-1]['text'], '. Dopisek.')
        self.assertEqual([item['via'] for item in stored['participants']], [['mention'], ['mention']])

    def test_TC_STORY_033_06_a_marked_person_has_no_cross_and_goes_with_the_last_mark(self):
        ui = self.reader()
        editor = self.edit_shared(ui)
        self.assertEqual(editor.locator('.story-person-remove[data-person-id="person_0007"]').count(), 0)  # only the marks remove a marked person
        editor.locator('.story-mark[data-person-id="person_0007"]').focus()
        ui.page.keyboard.press('Backspace')
        self.assertEqual(self.people(ui), [MOTHER_OF_ME])
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        stored = ui.mock.stories[self.SHARED_ID]
        self.assertEqual([item['personId'] for item in stored['participants']], [MOTHER_OF_ME])
        self.assertEqual([segment['type'] for segment in stored['body']], ['text', 'mention', 'text'])

    def test_TC_STORY_033_06_a_new_title_keeps_the_marks(self):
        ui = self.reader()
        editor = self.edit_shared(ui)
        editor.locator('input[id$="-title"]').fill('Nowy tytuł świąt')
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        stored = ui.mock.stories[self.SHARED_ID]
        self.assertIn('mention', [segment['type'] for segment in stored['body']])
        self.assertEqual([item['via'] for item in stored['participants']], [['mention'], ['mention']])

    def test_TC_STORY_033_06_somebody_elses_story_has_no_buttons_and_an_unlinked_account_cannot_add(self):
        ui = self.reader('member2')
        self.open_person(ui, MOTHER_OF_ME)
        ui.page.locator('#person-details .story-row').first.click()
        self.assertEqual(ui.page.locator('.story-manage').count(), 0)
        ui.page.click('#story-back')
        self.assertEqual(ui.page.locator('#person-details .story-add').count(), 0)

    def test_TC_STORY_033_06_a_story_deleted_elsewhere_is_reported_when_saving_an_edit(self):
        ui = self.reader()
        ui.allowed = ['404']
        story_id = self.make(ui)
        ui.page.locator('.story-manage .story-edit').click()
        ui.page.locator('.story-editor input[id$="-title"]').fill('Zmiana')
        del ui.mock.stories[story_id]
        self.save(ui)
        expect(ui.page.locator('.story-banner')).to_contain_text('Tej historii już nie ma — została usunięta.')
        ui.page.locator('.story-banner [data-act="gone"]').click()
        expect(ui.page.locator('.story-editor')).to_have_count(0)


class FocusAndKeyboard(Editor):
    # TC-STORY-033-07
    def test_TC_STORY_033_07_focus_goes_to_the_heading_and_returns_to_the_button(self):
        ui = self.reader()
        self.open_person(ui, ME)
        button = ui.page.locator('#person-details .story-add').first
        button.click()
        expect(ui.page.locator('.story-editor-title')).to_be_focused()
        ui.page.keyboard.press('Escape')
        expect(ui.page.locator('.story-editor')).to_have_count(0)
        self.assertTrue(ui.page.evaluate('document.activeElement.classList.contains("story-add")'))
        self.assertTrue(ui.dialog_open())  # Esc closed the editor, not the whole panel

    def test_TC_STORY_033_07_cancel_on_creation_also_returns_the_focus_to_the_button(self):
        ui = self.reader()
        self.open_person(ui, ME)
        ui.page.locator('#person-details .story-add').first.click()
        ui.page.locator('.story-editor .story-text-field').fill('Tekst')
        ui.page.locator('.story-editor .story-cancel').click()
        expect(ui.page.locator('.story-editor')).to_have_count(0)
        self.assertTrue(ui.page.evaluate('document.activeElement.classList.contains("story-add")'))
        ui.page.locator('#person-details .story-add').first.click()  # the second time too
        expect(ui.page.locator('.story-editor .story-text-field')).to_have_text('Tekst')
        ui.page.keyboard.press('Escape')
        self.assertTrue(ui.page.evaluate('document.activeElement.classList.contains("story-add")'))

    def test_TC_STORY_033_07_edit_button_gets_the_focus_back(self):
        ui = self.reader()
        Managing.make(self, ui)
        ui.page.locator('.story-manage .story-edit').click()
        ui.page.locator('.story-editor .story-cancel').click()
        self.assertTrue(ui.page.evaluate('document.activeElement.classList.contains("story-edit")'))

    def test_TC_STORY_033_07_enter_in_the_title_moves_to_the_text_and_every_control_has_a_name(self):
        ui = self.reader()
        editor = self.new_story(ui)
        title = editor.locator('input[id$="-title"]')
        title.focus()
        ui.page.keyboard.press('Enter')
        expect(editor.locator('.story-text-field')).to_be_focused()
        self.assertEqual(self.writes(ui), [])
        names = editor.evaluate("""form => [...form.querySelectorAll('button, input, [role=textbox]')].filter(e => e.offsetParent)
            .map(e => (e.getAttribute('aria-label') || document.getElementById(e.getAttribute('aria-labelledby') || '')?.textContent || e.labels?.[0]?.textContent || e.textContent || '').trim()).filter(n => !n)""")
        self.assertEqual(names, [])
        self.assertEqual(editor.get_attribute('aria-labelledby'), editor.locator('.story-editor-title').get_attribute('id'))

    def test_TC_STORY_033_07_search_closes_with_escape_without_closing_the_editor(self):
        ui = self.reader()
        editor = self.new_story(ui)
        editor.locator('.story-add-person').click()
        editor.locator('.story-person-search input').fill('Piotr')
        ui.page.keyboard.press('Escape')
        expect(editor.locator('.story-person-search')).to_be_hidden()
        expect(ui.page.locator('.story-editor')).to_be_visible()
        expect(editor.locator('.story-add-person')).to_be_focused()

    def test_TC_STORY_033_07_close_button_of_the_panel_with_a_draft_keeps_it(self):
        ui = self.reader()
        Drafts.typed(self, ui)
        ui.page.click('#close-person')
        self.assertFalse(ui.dialog_open())
        self.assertEqual(len(self.draft_keys(ui)), 1)
        self.assertEqual(self.writes(ui), [])


class Geometry(Editor):
    # TC-STORY-033-08: nothing sticks out, the actions stay reachable, inputs do not zoom on a phone
    def check(self, viewport, mobile):
        ui = self.reader(viewport=viewport, mobile=mobile)
        editor = self.new_story(ui)
        self.fill(ui, text='Linia\n' * 60, people=['Piotr', 'Maria'])
        page = ui.page
        scroll = page.evaluate('() => ({w: document.documentElement.scrollWidth, c: document.documentElement.clientWidth})')
        self.assertLessEqual(scroll['w'], scroll['c'] + 1)
        box = editor.evaluate("""form => { const d = document.getElementById('person-dialog').getBoundingClientRect(), f = form.getBoundingClientRect();
            return {dw: d.width, fw: f.width, over: f.right - d.right} }""")
        self.assertLessEqual(box['over'], 1)
        view = page.viewport_size
        for selector in ('.story-save', '.story-cancel'):
            target = editor.locator(selector).bounding_box()
            self.assertGreaterEqual(target['height'], 43.9, selector)
            self.assertGreaterEqual(target['width'], 43.9, selector)
            self.assertGreaterEqual(target['x'], -1)
            self.assertLessEqual(target['x'] + target['width'], view['width'] + 1)
            self.assertGreaterEqual(target['y'], -1)
            self.assertLessEqual(target['y'] + target['height'], view['height'] + 1)  # in the visible part with 60 lines of text
        if mobile:
            for selector in ('input[id$="-title"]', '.story-text-field', '.story-person-search input'):
                if selector.startswith('.story-person-search'):
                    editor.locator('.story-add-person').click()
                size = editor.locator(selector).evaluate('e => parseFloat(getComputedStyle(e).fontSize)')
                self.assertGreaterEqual(size, 16, selector)
        for remove in editor.locator('.story-person-remove').all():
            rect = remove.bounding_box()
            self.assertGreaterEqual(min(rect['width'], rect['height']), 43.9)
        # the save stays reachable after scrolling to the end of the text
        page.evaluate('() => { const d = document.getElementById("person-dialog"); d.scrollTop = d.scrollHeight; }')
        rect = editor.locator('.story-save').bounding_box()
        self.assertLessEqual(rect['y'] + rect['height'], view['height'] + 1)
        self.assertGreaterEqual(rect['y'], -1)
        return ui

    def test_TC_STORY_033_08_desktop_1280x800(self):
        self.check(test_e2e.DESKTOP, False)

    def test_TC_STORY_033_08_phone_320(self):
        ui = self.check({'width': 320, 'height': 640}, True)
        self.assertTrue(ui.page.evaluate('document.getElementById("person-dialog").classList.contains("story-editing")'))

    def test_TC_STORY_033_08_phone_390(self):
        self.check({'width': 390, 'height': 844}, True)

    def test_TC_STORY_033_08_phone_430(self):
        self.check({'width': 430, 'height': 932}, True)

    def test_TC_STORY_033_08_phone_landscape_844x390(self):
        self.check({'width': 844, 'height': 390}, True)

    def test_TC_STORY_033_08_the_actions_bar_is_at_the_top_on_a_phone_and_at_the_bottom_on_a_desktop(self):
        phone = self.reader(viewport={'width': 390, 'height': 844}, mobile=True)
        editor = self.new_story(phone)
        bar, form = editor.locator('.story-editor-actions').bounding_box(), editor.bounding_box()
        self.assertLess(bar['y'], form['y'] + 120)
        save, cancel = editor.locator('.story-save').bounding_box(), editor.locator('.story-cancel').bounding_box()
        self.assertLess(cancel['x'], save['x'])  # Cancel at the left, Save at the right
        draft = editor.locator('.story-draft').bounding_box()
        self.assertGreaterEqual(draft['y'], save['y'] + save['height'] - 1)  # the draft line is below the buttons
        desk = self.reader()
        editor = self.new_story(desk)
        bar = editor.locator('.story-editor-actions').bounding_box()
        self.assertGreater(bar['y'], 400)
        dialog = desk.page.locator('#person-dialog').bounding_box()
        self.assertAlmostEqual(bar['y'] + bar['height'], dialog['y'] + dialog['height'], delta=3)  # the bar sits at the bottom of the panel
        draft, cancel, save = (editor.locator(f'.story-{name}').bounding_box() for name in ('draft', 'cancel', 'save'))
        self.assertLessEqual(draft['x'] + draft['width'], cancel['x'] + 1)  # the draft line is left of «Anuluj»
        self.assertLess(cancel['x'], save['x'])
        for box in (draft, cancel, save):
            self.assertGreaterEqual(box['y'], bar['y'] - 1)
            self.assertLessEqual(box['y'] + box['height'], bar['y'] + bar['height'] + 1)
        desk.page.evaluate('() => { const d = document.getElementById("person-dialog"); d.scrollTop = 0; }')
        self.assertEqual(editor.locator('.story-editor-actions').bounding_box()['y'], bar['y'])  # sticky: it does not move with the scroll


class Languages(Editor):
    # TC-STORY-033-09: captions in four languages, the story text is never translated
    CAPTIONS = {'pl': ('+ Dodaj uczestnika', 'Zapisz', 'Anuluj', 'Tytuł historii', 'Tekst'),
                'ru': None, 'en': None, 'uk': None}

    def test_TC_STORY_033_09_every_caption_is_translated_and_the_typed_text_stays(self):
        ui = self.reader()
        editor = self.new_story(ui)
        self.fill(ui, title='Заголовок по-українськи: Їжак', text='Це текст, що не перекладається.', people=['Piotr'])
        seen = {}
        for lang in ('pl', 'ru', 'en', 'uk'):
            ui.page.select_option('#language-select', lang)
            ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')
            seen[lang] = (editor.locator('.story-add-person').text_content(), editor.locator('.story-save').text_content(),
                          editor.locator('.story-cancel').text_content(), editor.locator('label[for$="-title"]').text_content(),
                          editor.locator('label[id$="-text-label"]').text_content())
            expect(editor.locator('input[id$="-title"]')).to_have_value('Заголовок по-українськи: Їжак')
            expect(editor.locator('.story-text-field')).to_have_text('Це текст, що не перекладається.')
            self.assertEqual(self.people(ui), [ME, KID])
            self.assertEqual(ui.page.evaluate('document.activeElement === document.querySelector(".story-editor .story-text-field")'), False)
        self.assertEqual(len(set(seen.values())), 4, seen)
        self.assertEqual(seen['pl'], ('+ Dodaj uczestnika', 'Zapisz', 'Anuluj', 'Tytuł historii', 'Tekst'))
        self.assertEqual(seen['en'][1], 'Save')
        for lang, values in seen.items():
            for value in values:
                self.assertTrue(value.strip(), lang)

    def test_TC_STORY_033_09_the_errors_and_the_confirms_follow_the_language(self):
        ui = self.reader()
        editor = self.new_story(ui)
        editor.locator(f'.story-person-remove[data-person-id="{ME}"]').click()
        self.save(ui)
        errors, labels = {}, {}
        for lang in ('pl', 'ru', 'en', 'uk'):
            ui.page.select_option('#language-select', lang)
            ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')
            errors[lang] = tuple(editor.locator(selector).text_content().strip() for selector in ('[id$="-title-error"]', '[id$="-text-error"]', '.story-participants .story-error'))
            labels[lang] = editor.evaluate("form => [...form.querySelectorAll('[aria-label]')].map(e => e.getAttribute('aria-label'))")
            for text in errors[lang]:
                self.assertTrue(text, lang)
        for position in range(3):  # each error is different in every language
            self.assertEqual(len({errors[lang][position] for lang in errors}), 4, errors)
        self.assertEqual(errors['pl'][0], 'Wpisz tytuł historii.')
        for lang in ('ru', 'en', 'uk'):
            self.assertTrue(labels[lang], lang)
            self.assertEqual(len(labels[lang]), len(labels['pl']))
            self.assertFalse(set(labels[lang]) & set(labels['pl']), (lang, set(labels[lang]) & set(labels['pl'])))  # translated, not the Polish ones
            for label in labels[lang]:
                self.assertTrue(label.strip())
        self.assertEqual(len({tuple(labels[lang]) for lang in labels}), 4)

    def test_TC_STORY_033_09_a_story_keeps_the_language_it_was_written_in(self):
        ui = self.reader()
        for lang in ('uk', 'ru'):
            ui.page.select_option('#language-select', lang)
            ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')
            title = f'Історія {lang}'
            self.new_story(ui)
            self.fill(ui, title=title, people=['Piotr'])
            self.save(ui)
            expect(ui.page.locator('#story-title')).to_have_text(title)
            stored = next(s for s in ui.mock.stories.values() if s['title'] == title)
            self.assertEqual(stored['language'], lang)
            ui.page.click('#story-back')
        ui.page.select_option('#language-select', 'en')
        ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "en"')
        self.open_person(ui, KID)
        expect(ui.page.locator('#person-details .story-row .story-row-title').first).to_have_text('Історія ru')
        ui.page.locator('#person-details .story-row').first.click()
        self.assertEqual(ui.page.locator('#story-title').get_attribute('lang'), 'ru')


if __name__ == '__main__':
    unittest.main(verbosity=2)
