"""Browser tests of editing the Details of a person on the site (STORY-045): the entry, the form, the marks, the unsaved-changes box, the 409,
the states, the geometry, the keyboard and the privacy of the page (synthetic data only; the typed text of a test is a synthetic marker).

Run: python3 tests/test_details_edit_e2e.py [-k name]. The page, the mock API and the accounts are those of tests/test_e2e.py (FamilyCase); the
Details API is the in-memory server of tests/family_mock.py (contract tests/fixtures/details-edit/contract.json: the real server is tested in
the platform repository, TC-STORY-045-02, 04, 07 to 09, 12, 17 to 19, 25). A test of this file proves the behaviour of the site only.
Case IDs: sdlc/test-cases.md, "TC-STORY-045-NN".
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

PREFIX = family_mock.PREFIX
LIMITS = family_mock.DETAILS_LIMITS
DEAD, LIVING, OTHER = 'person_0005', 'person_0001', 'person_0004'  # Maria (died, a place of death), Zofia (living, a note), Piotr
MARK = 'ZZmarkerZZ'  # the synthetic text of a test; a failure message never prints a typed text beyond it
MODULE_FILES = ('details-edit.js', 'details-write.js', 'details-edit.css')
WIDTHS = ((320, 700), (390, 844), (430, 900), (844, 390), (1280, 800))


def setUpModule():
    test_e2e.setUpModule()


def tearDownModule():
    test_e2e.tearDownModule()


class Edit(test_e2e.FamilyCase):
    """Helpers: the family mode with the switch on, the editor, its fields."""

    def editor_page(self, account='editor', flag=True, sign_in=False, stories=False, **kwargs):
        ui = self.family(**kwargs)
        ui.mock.stories_enabled = stories
        ui.mock.details_flag = flag
        if sign_in:
            ui.open()
            ui.sign_in(account)
        else:
            ui.seed(account)
            ui.open()
        ui.wait_family()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        return ui

    def other(self, ui, account='editor2', **kwargs):
        """Another device (a second browser context) of the same server."""
        other = test_e2e.FamilyPage(**kwargs).seed(account)
        other.mock.share_state(ui.mock)
        other.open()
        other.wait_family()
        other.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        self.addCleanup(other.close)
        return other

    def open_person(self, ui, person=DEAD):
        if ui.dialog_open():
            ui.page.click('#close-person')
        ui.open_details(person)
        ui.page.wait_for_function('() => !document.querySelector("#person-details .details-wait")')

    def edit(self, ui, person=DEAD):
        """Opens the person and the form; waits for the state of the server."""
        self.open_person(ui, person)
        ui.page.click('#edit-details')
        self.ready(ui)
        return ui.page.locator('#details-edit-host')

    def ready(self, ui):
        ui.page.wait_for_function('() => { const f = document.querySelector("#details-edit-host"); return f && f.getAttribute("aria-busy") === "false" && f.querySelector("input"); }')

    def field(self, ui, name):
        return ui.page.locator({'patronymic': '#details-edit-host input[data-field="patronymic"]', 'notes': '#details-edit-host textarea[data-field="notes"]',
                                'city': '#details-edit-host input[data-field="city"]', 'region': '#details-edit-host input[data-field="region"]',
                                'country': '#details-edit-host input[data-field="country"]'}[name])

    def block(self, ui, name):
        return ui.page.locator(f'#details-edit-host [data-field-block="{name}"]')

    def save(self, ui):
        ui.page.click('#details-edit-host .de-save')

    def writes(self, ui):
        return ui.mock.details_writes()

    def sent(self, ui, index=-1):
        return json.loads(self.writes(ui)[index]['body'])

    def status(self, ui):
        return ui.page.locator('#person-status')

    def shown(self, ui):
        """The text of the Details panel (not of the form)."""
        return ui.page.locator('#person-details').inner_text()

    def stored(self, ui, person=DEAD, lang='pl'):
        return ui.mock.details_edit_view(person, lang)['fields']

    def requested(self, ui, names=MODULE_FILES):
        return [url for url in ui.requests if any(url.endswith('/web/' + name) for name in names)]


class Entry(Edit):
    # TC-STORY-045-03: who sees the entry; the DOM and the accessibility tree, not CSS
    def entry_count(self, ui):
        return ui.page.locator('#edit-details').count() + ui.page.get_by_role('button', name=re.compile('^Edytuj szczegóły')).count()

    def test_TC_STORY_045_03_only_editor_and_admin_have_the_entry(self):
        for account, allowed in (('editor', True), ('admin', True), ('member', False)):
            with self.subTest(account=account):
                ui = self.editor_page(account)
                self.open_person(ui)
                self.assertEqual(self.entry_count(ui) > 0, allowed)
                self.assertEqual(ui.page.locator('#edit-person').count(), 0)  # the ghost of the local editor stays removed
                if allowed:
                    expect(ui.page.locator('#edit-details')).to_have_text('Edytuj')
                    self.assertEqual(ui.page.locator('#edit-details:disabled').count(), 0)
                    self.assertEqual(ui.page.locator('#edit-details').count(), 1)  # exactly one entry
                else:
                    self.assertEqual(ui.page.evaluate('typeof window.GenealogyDetailsEdit'), 'undefined')  # no code for a viewer: nothing to call from the console
                    self.assertEqual(self.requested(ui), [])
                    self.assertEqual(self.writes(ui), [])
                ui.close()
                self.ui = None

    def test_TC_STORY_045_03_guest_and_refused_accounts_have_no_entry(self):
        ui = self.family(base=test_e2e.URL_FAMILY_V3)  # the older guest page opens Details from the site: the one place a guest could meet the entry
        ui.mock.details_flag = True
        ui.open()
        ui.open_details(DEAD)
        self.assertEqual(self.entry_count(ui), 0)
        self.assertEqual(self.requested(ui), [])
        self.assertEqual(ui.mock.log, [])
        ui.page.click('#close-person')
        for account in ('nomember', 'disabled', 'otherapp'):  # no membership, a revoked or a todo-only account: the sign-in is refused, the page stays the guest page
            ui.sign_in(account)
            ui.page.wait_for_timeout(600)
            self.assertFalse(ui.page.evaluate('document.body.classList.contains("family-mode")'), account)
            self.assertEqual(self.entry_count(ui), 0)
            ui.page.keyboard.press('Escape')
        self.assertEqual(self.requested(ui), [])
        self.assertEqual(self.writes(ui), [])
        ui.allowed += ['403']

    def test_TC_STORY_045_16_nothing_of_the_editor_is_requested_before_the_button(self):
        ui = self.editor_page('editor')
        self.open_person(ui)
        self.assertEqual(self.requested(ui), [])  # the flag file only: no code, no style
        self.assertEqual(self.writes(ui), [])
        self.assertEqual(ui.mock.details_reads(), [])
        ui.page.click('#edit-details')
        self.ready(ui)
        self.assertEqual(len(self.requested(ui)), 3)
        self.assertEqual(len(ui.mock.details_reads()), 1)
        self.assertEqual(self.writes(ui), [])


    def test_TC_STORY_045_03_the_entry_is_one_and_not_a_ghost_of_the_local_editor(self):
        ui = self.editor_page('admin')
        self.open_person(ui, LIVING)
        self.assertEqual(ui.page.locator('#edit-details').count(), 1)
        self.assertEqual(ui.page.locator('#edit-person').count(), 0)
        self.assertEqual(ui.page.locator('dialog[open]').count(), 1)
        ui.page.click('#edit-details')
        self.ready(ui)
        self.assertEqual(ui.page.locator('dialog[open]').count(), 1)  # no extra modal level: the form is in the same panel
        self.assertEqual(ui.page.locator('#edit-details').count(), 0)  # the entry gives way to the form
        self.assertEqual(ui.page.locator('#person-dialog #details-edit-host').count(), 1)


class Saving(Edit):
    # TC-STORY-045-01: one request, only the changed fields, the stored version; the new value after a reload
    def test_TC_STORY_045_01_saves_one_changed_field_and_shows_it_after_a_reload(self):
        ui = self.editor_page('editor')
        self.edit(ui)
        version = ui.mock.details_edit_view(DEAD, 'pl')['version']
        self.field(ui, 'notes').fill(MARK)
        self.save(ui)
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(len(self.writes(ui)), 1)
        body = self.sent(ui)
        self.assertEqual(body, {'schema': 'familyTree/details-write@1', 'language': 'pl', 'baseVersion': version, 'fields': {'notes': MARK}, 'confirm': []})
        self.assertEqual(self.writes(ui)[0]['headers']['authorization'], 'Bearer token-u-editor')
        expect(self.status(ui)).to_contain_text('Zapisano')
        ui.page.wait_for_function(f'document.querySelector("#person-details").innerText.includes("{MARK}")')
        expect(ui.page.locator('#edit-details')).to_be_focused()  # the focus is back at the entry
        self.assertEqual(self.stored(ui)['notes']['value'], MARK)
        self.assertEqual(len(ui.mock.details_audit), 1)
        self.assertEqual(ui.mock.details_audit[0]['uid'], 'u-editor')
        # a fresh browser session of the same account reads it from the server
        ui.page.reload()
        ui.wait_family()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        self.open_person(ui)
        ui.page.wait_for_function(f'document.querySelector("#person-details").innerText.includes("{MARK}")')

    def test_TC_STORY_045_01_death_place_is_sent_as_the_three_parts_and_only_when_changed(self):
        ui = self.editor_page('editor')
        self.edit(ui)
        expect(self.field(ui, 'city')).to_have_value('Kraków')
        expect(self.field(ui, 'country')).to_have_value('Polska')
        self.field(ui, 'region').fill('Małopolska')
        self.save(ui)
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(self.sent(ui)['fields'], {'deathPlace': {'city': 'Kraków', 'region': 'Małopolska', 'country': 'Polska'}})
        self.assertEqual(self.stored(ui)['deathPlace']['value'], {'city': 'Kraków', 'region': 'Małopolska', 'country': 'Polska'})

    def test_TC_STORY_045_01_nothing_changed_sends_nothing(self):
        ui = self.editor_page('editor')
        self.edit(ui)
        self.field(ui, 'notes').fill('   ')  # spaces only on a field that has no value: no change
        self.save(ui)
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(self.writes(ui), [])
        expect(self.status(ui)).to_contain_text('Nic nie zmieniono')

    def test_TC_STORY_045_25_the_site_writes_nothing_to_data_and_only_the_api(self):
        ui = self.editor_page('editor')
        self.edit(ui)
        self.field(ui, 'patronymic').fill(MARK)
        self.save(ui)
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(len(self.writes(ui)), 1)
        self.assertTrue(self.writes(ui)[0]['url'].startswith(family_mock.API + PREFIX + '/people/'))
        own = [url for url in ui.requests if url.startswith(ui.base)]
        self.assertEqual([url for url in own if '/api/' in url or url.endswith('.json') and 'Data' in url], [])  # no write path of the local editor is touched
        self.assertEqual({item['method'] for item in ui.mock.log if item['kind'] != 'api' and item['method'] != 'GET'}, set())
        self.assertEqual(ui.storage_state()['local'], ['fake-auth-session', 'familyTree.signedIn'])


class Languages(Edit):
    def seeded(self):
        ui = self.editor_page('editor')
        ui.mock.set_polish(DEAD, 'patronymic', 'Syntetyczny').set_polish(DEAD, 'notes', 'Polska notatka testowa')
        ui.mock.seed_details(DEAD, 'ru', 'notes', 'Старая заметка', stale=True)
        ui.mock.seed_details(DEAD, 'en', 'notes', 'English synthetic note')
        return ui

    def switch(self, ui, lang):
        ui.page.select_option('#person-language-select', lang)
        ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')

    def open_in(self, ui, lang, person=DEAD):
        self.open_person(ui, person)
        self.switch(ui, lang)
        ui.page.wait_for_function('() => !document.querySelector("#person-details .details-wait")')
        ui.page.click('#edit-details')
        self.ready(ui)

    # TC-STORY-045-29: the marks, the chips and the Polish source; nothing is filled in
    def test_TC_STORY_045_29_marks_chips_and_the_polish_source_in_a_translation(self):
        ui = self.seeded()
        self.open_in(ui, 'ru')
        expect(ui.page.locator('#details-edit-host .de-line')).to_have_text('Вы правите русский перевод. Польский текст не меняется.')
        marks = ui.page.eval_on_selector_all('#details-edit-host .de-mark', 'els => els.map(e => [e.closest("[data-field-block]").dataset.fieldBlock, e.textContent, e.getAttribute("aria-label"), e.getAttribute("role")])')
        self.assertEqual(marks, [['patronymic', '○', 'Пусто', 'img'], ['deathPlace', '✓', 'Актуально', 'img'], ['notes', '!', 'Устарело', 'img']])
        expect(self.block(ui, 'notes').locator('.de-chip')).to_have_text('Устарело')
        expect(self.block(ui, 'patronymic').locator('.de-chip')).to_have_text('Пусто: показан польский текст')
        self.assertTrue(self.block(ui, 'deathPlace').locator('.de-chip').is_hidden())
        expect(self.block(ui, 'notes').locator('.de-polish-text')).to_have_text('Polska notatka testowa')  # the stale text is prefilled; the Polish source is beside it
        expect(self.field(ui, 'notes')).to_have_value('Старая заметка')
        expect(self.block(ui, 'patronymic').locator('.de-polish-text')).to_have_text('Syntetyczny')
        expect(self.field(ui, 'patronymic')).to_have_value('')  # nothing is filled in
        self.assertTrue(self.block(ui, 'deathPlace').locator('.de-polish').is_hidden())  # current: no source box
        box = self.block(ui, 'notes').locator('.de-polish-text')
        self.assertEqual(box.evaluate('e => [e.tagName, e.isContentEditable, e.querySelectorAll("input,textarea,button").length]'), ['P', False, 0])  # plain text, not editable
        self.assertEqual(ui.page.locator('#details-edit-host button', has_text=re.compile('Kopiuj|kopiuj|Copy|Копиров|Скопіюв|Użyj polskiego')).count(), 0)  # no «copy Polish»
        self.assertEqual(self.writes(ui), [])

    def test_TC_STORY_045_29_unchanged_fields_are_never_sent_and_a_stale_one_stays_stale_until_changed(self):
        ui = self.seeded()
        self.open_in(ui, 'ru')
        self.field(ui, 'patronymic').fill('Иванович')  # only this one is changed
        self.save(ui)
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(self.sent(ui)['fields'], {'patronymic': 'Иванович'})
        self.assertEqual(self.stored(ui, DEAD, 'ru')['notes']['state'], 'stale')  # untouched: still outdated on the server
        self.open_in(ui, 'ru')
        expect(self.block(ui, 'notes').locator('.de-mark')).to_have_text('!')
        expect(self.block(ui, 'patronymic').locator('.de-mark')).to_have_text('✓')
        self.field(ui, 'notes').fill('Новая заметка')
        self.save(ui)
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(self.sent(ui)['fields'], {'notes': 'Новая заметка'})
        self.assertEqual(self.stored(ui, DEAD, 'ru')['notes']['state'], 'current')
        self.assertEqual(self.stored(ui, DEAD, 'pl')['notes']['value'], 'Polska notatka testowa')  # the Polish text is untouched

    def test_TC_STORY_045_29_emptying_a_field_says_so_and_removes_the_value(self):
        ui = self.seeded()
        self.open_in(ui, 'en')
        help_line = self.block(ui, 'notes').locator('.de-help')
        self.assertTrue(help_line.is_hidden())
        self.field(ui, 'notes').fill('')
        expect(help_line).to_have_text('An empty field removes the value: History and notes')
        self.save(ui)
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(self.sent(ui)['fields'], {'notes': None})
        self.assertEqual(self.stored(ui, DEAD, 'en')['notes']['state'], 'empty')

    def test_TC_STORY_045_29_polish_has_no_marks_chips_or_source_box_and_the_line_names_the_version(self):
        ui = self.seeded()
        self.open_in(ui, 'pl')
        expect(ui.page.locator('#details-edit-host .de-line')).to_have_text('Edytujesz polską wersję (źródłową)')
        self.assertEqual([ui.page.locator(f'#details-edit-host {sel}:visible').count() for sel in ('.de-mark', '.de-chip', '.de-polish', '.de-keep')], [0, 0, 0, 0])
        lines = {}
        for lang in ('en', 'uk', 'ru'):
            self.switch(ui, lang)
            ui.page.wait_for_function(f'document.querySelector("#details-edit-host .de-lang[aria-pressed=true]").dataset.lang === "{lang}"')
            lines[lang] = ui.page.locator('#details-edit-host .de-line').inner_text()
        self.assertEqual(lines, {'en': 'You are editing the English translation. The Polish text does not change.', 'uk': 'Ви редагуєте український переклад. Польський текст не змінюється.',
                                 'ru': 'Вы правите русский перевод. Польский текст не меняется.'})

    # TC-STORY-045-07 (tree part): a Polish edit makes the others stale; the status names them and says the public site is unchanged
    def test_TC_STORY_045_07_a_polish_edit_names_the_stale_languages_and_the_public_site(self):
        ui = self.seeded()
        self.edit(ui)
        self.field(ui, 'notes').fill('Nowa polska notatka')
        self.save(ui)
        expect(self.status(ui)).to_contain_text('Zapisano zmiany w szczegółach.')
        expect(self.status(ui)).to_contain_text('Nieaktualne tłumaczenia: RU, EN.')
        expect(self.status(ui)).to_contain_text('Publiczna strona nie zmieni się do czasu publikacji.')
        self.assertEqual(self.stored(ui, DEAD, 'ru')['notes']['value'], 'Старая заметка')  # no translation was made or touched
        self.assertEqual(self.stored(ui, DEAD, 'en')['notes']['state'], 'stale')
        ui.page.wait_for_function('document.querySelector("#person-details").innerText.includes("Nowa polska notatka")')
        self.switch(ui, 'en')  # the site shows the Polish text until the translation is edited
        ui.page.wait_for_function('() => document.querySelector("#person-details").innerText.includes("Nowa polska notatka")')
        expect(ui.page.locator('#person-details .translation-notice')).to_be_visible()

    # TC-STORY-045-08 (tree part): a RU edit changes only that translation; any editor fills an empty language
    def test_TC_STORY_045_08_a_translation_edit_leaves_the_polish_record_and_fills_an_empty_language(self):
        ui = self.seeded()
        self.open_in(ui, 'uk')
        self.assertEqual(self.stored(ui, DEAD, 'uk')['notes']['state'], 'empty')
        self.field(ui, 'notes').fill('Українська нотатка')
        self.save(ui)
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(self.sent(ui)['language'], 'uk')
        self.assertEqual(self.stored(ui, DEAD, 'uk')['notes'], {**self.stored(ui, DEAD, 'uk')['notes'], 'state': 'current', 'value': 'Українська нотатка'})
        self.assertEqual(self.stored(ui, DEAD, 'pl')['notes']['value'], 'Polska notatka testowa')
        self.assertEqual(ui.mock.details_audit[0]['staleLanguages'], ['ru'])

    # TC-STORY-045-31: "Potwierdź bez zmian" marks a stale translation current with the same text
    def test_TC_STORY_045_31_confirm_without_changes_sends_only_that_field(self):
        ui = self.seeded()
        self.open_in(ui, 'ru')
        keep = self.block(ui, 'notes').locator('.de-keep')
        expect(keep).to_have_text('Подтвердить без изменений')
        box = keep.bounding_box()
        self.assertGreaterEqual(box['height'], 44)
        self.assertGreaterEqual(box['width'], 44)
        self.assertTrue(self.block(ui, 'patronymic').locator('.de-keep').is_hidden())  # only a stale field has it
        self.field(ui, 'patronymic').fill('Иванович')  # typed text of another field is not sent by this button
        keep.click()
        expect(self.block(ui, 'notes').locator('.de-mark')).to_have_text('✓')
        self.assertEqual(len(self.writes(ui)), 1)
        self.assertEqual(self.sent(ui)['fields'], {})
        self.assertEqual(self.sent(ui)['confirm'], ['notes'])
        self.assertTrue(self.block(ui, 'notes').locator('.de-chip').is_hidden())
        self.assertTrue(keep.is_hidden())
        expect(self.field(ui, 'patronymic')).to_have_value('Иванович')  # still there, still unsaved
        self.assertEqual(self.stored(ui, DEAD, 'ru')['notes'], {**self.stored(ui, DEAD, 'ru')['notes'], 'state': 'current', 'value': 'Старая заметка'})  # the same text
        self.assertEqual(self.stored(ui, DEAD, 'pl')['notes']['value'], 'Polska notatka testowa')
        self.assertEqual(self.stored(ui, DEAD, 'en')['notes']['state'], 'current')  # another language untouched
        self.assertEqual(len(ui.mock.details_audit), 1)
        self.assertEqual(ui.mock.details_audit[0]['confirmedFields'], ['notes'])
        self.assertEqual(ui.mock.details_audit[0]['changedFields'], [])
        self.assertEqual(self.stored(ui, DEAD, 'ru')['patronymic']['state'], 'empty')

    def test_TC_STORY_045_31_nothing_is_confirmed_unless_the_button_is_pressed(self):
        ui = self.seeded()
        self.open_in(ui, 'ru')
        self.field(ui, 'patronymic').fill('Иванович')
        self.save(ui)
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(self.sent(ui)['confirm'], [])
        self.assertEqual(self.stored(ui, DEAD, 'ru')['notes']['state'], 'stale')


class Safety(Edit):
    # TC-STORY-045-10 (tree part): the limits are mirrored; nothing is sent over them
    def test_TC_STORY_045_10_boundaries_are_mirrored_before_any_request(self):
        ui = self.editor_page('editor')
        self.edit(ui)
        self.field(ui, 'patronymic').fill('a' * (LIMITS['patronymic'] + 1))
        self.save(ui)
        expect(self.block(ui, 'patronymic').locator('.de-error')).to_contain_text('maksymalnie 80 znaków')
        expect(self.field(ui, 'patronymic')).to_have_attribute('aria-invalid', 'true')
        expect(self.field(ui, 'patronymic')).to_be_focused()
        self.assertEqual(self.writes(ui), [])
        self.field(ui, 'patronymic').fill('a' * LIMITS['patronymic'])
        expect(self.block(ui, 'patronymic').locator('.de-error')).to_be_hidden()
        self.field(ui, 'notes').fill('b' * (LIMITS['notes'] + 1))
        expect(self.block(ui, 'notes').locator('.de-counter')).to_have_text(f"{LIMITS['notes'] + 1} / {LIMITS['notes']}")
        self.save(ui)
        expect(self.block(ui, 'notes').locator('.de-error')).to_contain_text('maksymalnie 5000 znaków')
        self.assertEqual(self.writes(ui), [])
        self.field(ui, 'city').fill('c' * (LIMITS['deathPlacePart'] + 1))
        self.save(ui)
        expect(self.block(ui, 'deathPlace').locator('.de-error')).to_contain_text('maksymalnie 120 znaków')
        self.assertEqual(self.writes(ui), [])
        self.field(ui, 'city').fill('c' * LIMITS['deathPlacePart'])
        self.field(ui, 'notes').fill('b' * LIMITS['notes'])  # exactly the limits are fine
        self.save(ui)
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(len(self.writes(ui)), 1)
        self.assertEqual(len(self.sent(ui)['fields']['notes']), LIMITS['notes'])

    def test_TC_STORY_045_10_the_counter_appears_near_the_limit_only(self):
        ui = self.editor_page('editor')
        self.edit(ui)
        counter = self.block(ui, 'notes').locator('.de-counter')
        self.field(ui, 'notes').fill('x' * 4499)
        expect(counter).to_be_hidden()
        self.field(ui, 'notes').fill('x' * 4500)
        expect(counter).to_have_text('4500 / 5000')

    def test_TC_STORY_045_10_cyrillic_in_polish_and_invalid_characters_are_refused_here_too(self):
        ui = self.editor_page('editor')
        self.edit(ui)
        self.field(ui, 'patronymic').fill('Иванович')
        self.save(ui)
        expect(self.block(ui, 'patronymic').locator('.de-error')).to_contain_text('cyrylicy')
        self.field(ui, 'patronymic').fill('Jan')
        self.field(ui, 'notes').evaluate('e => { e.value = "a\\u0007b"; e.dispatchEvent(new Event("input", {bubbles: true})); }')
        self.save(ui)
        expect(self.block(ui, 'notes').locator('.de-error')).to_contain_text('niedozwolone znaki')
        self.assertEqual(self.writes(ui), [])

    def test_TC_STORY_045_10_empty_removes_the_value_and_line_breaks_are_kept(self):
        ui = self.editor_page('editor')
        self.edit(ui, LIVING)
        expect(self.field(ui, 'notes')).not_to_have_value('')
        self.field(ui, 'notes').fill('')
        self.save(ui)
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(self.sent(ui)['fields'], {'notes': None})  # null, not an empty string
        self.assertIsNone(self.stored(ui, LIVING)['notes']['value'])
        ui.page.wait_for_function('() => !document.querySelector("#person-details .details-wait")')
        self.assertNotIn('Historia i uwagi', self.shown(ui))
        self.assertNotRegex(self.shown(ui).lower(), 'nieznan.*notatk|unknown')  # no word «unknown» in its place
        self.edit(ui, LIVING)
        self.field(ui, 'notes').fill('pierwszy wiersz\n\ndrugi wiersz\n?\n...')
        self.save(ui)
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(self.sent(ui)['fields']['notes'], 'pierwszy wiersz\n\ndrugi wiersz\n?\n...')
        self.assertEqual(self.stored(ui, LIVING)['notes']['value'], 'pierwszy wiersz\n\ndrugi wiersz\n?\n...')

    # TC-STORY-045-11: the text is only text
    def test_TC_STORY_045_11_payloads_are_shown_as_literal_text_everywhere(self):
        payloads = ['<script>window.__x=1</script>', '<img src=x onerror="window.__x=1">', '"><svg onload="window.__x=1">', 'javascript:window.__x=1', 'https://example.test/path?q=1']
        ui = self.editor_page('editor')
        for index, payload in enumerate(payloads):
            self.edit(ui, LIVING)
            self.field(ui, 'notes').fill(payload)
            self.field(ui, 'patronymic').fill(payload[:80])
            self.save(ui)
            expect(ui.page.locator('#details-edit-host')).to_have_count(0)
            ui.page.wait_for_function('payload => document.querySelector("#person-details .notes")?.textContent === payload', arg=payload)
            self.assertIsNone(ui.page.evaluate('window.__x'))
            self.assertEqual(ui.page.locator('#person-details .notes').inner_text(), payload)
            self.assertEqual(ui.page.locator('#person-details .notes a, #person-details .notes img, #person-details .notes svg, #person-details .notes script').count(), 0)  # no auto-link, no element
            self.assertEqual(ui.page.locator('#person-details script, #person-details svg[onload], #person-details img[onerror]').count(), 0)
            self.assertNotIn(payload, ui.page.title())
            self.assertNotIn(payload, ui.page.locator('#announcer').inner_text())
            self.assertNotIn(payload, self.status(ui).inner_text())
            self.edit(ui, LIVING)  # the form shows it as the value of the field, not as markup
            expect(self.field(ui, 'notes')).to_have_value(payload)
            self.assertEqual(ui.page.locator('#details-edit-host script, #details-edit-host svg, #details-edit-host img, #details-edit-host a').count(), 0)
            ui.page.click('#details-edit-host .de-cancel')
            self.assertIsNone(ui.page.evaluate('window.__x'))
        self.assertEqual(ui.storage_state()['local'], ['fake-auth-session', 'familyTree.signedIn'])

    def test_TC_STORY_045_11_payloads_through_the_death_place_parts_from_search_and_a_relative_link(self):
        payload = '<img src=x onerror="window.__x=1">'
        parts = {'city': payload, 'region': '"><svg onload="window.__x=1">', 'country': 'javascript:window.__x=1'}
        ui = self.editor_page('editor')
        self.edit(ui, DEAD)
        for name, text in parts.items():
            self.field(ui, name).fill(text)
        self.save(ui)
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(self.sent(ui)['fields']['deathPlace'], parts)  # the three parts, as typed
        self.assertEqual(self.stored(ui)['deathPlace']['value'], parts)

        def literal(where):
            ui.page.wait_for_function('() => !document.querySelector("#person-details .details-wait")')
            facts = ui.page.locator('#person-details .life-section').inner_text()
            for text in parts.values():
                self.assertIn(text, facts, where)
            self.assertIsNone(ui.page.evaluate('window.__x'), where)
            self.assertEqual(ui.page.locator('#person-details .life-section img, #person-details .life-section svg, #person-details script, #person-details a[href^="javascript"]').count(), 0, where)
            self.assertNotIn(payload, ui.page.title())

        literal('after the save')
        ui.page.click('#close-person')
        ui.page.fill('#person-search', 'Maria')  # from the search
        ui.page.locator(f'#search-results [data-result="{DEAD}"]').click()
        if not ui.dialog_open():
            ui.open_details(DEAD)
        literal('from the search')
        ui.page.click('#close-person')
        ui.open_details(DEAD)  # from a relative link: go to a relative of hers, then back to her through his or her link
        ui.page.locator('#person-details .family-section .relative-link').first.click()
        expect(ui.page.locator('#person-name')).not_to_contain_text('Maria')
        ui.page.wait_for_function('() => !document.querySelector("#person-details .details-wait")')
        ui.page.locator('#person-details .family-section .relative-link').filter(has_text='Maria').first.click()
        expect(ui.page.locator('#person-name')).to_contain_text('Maria')
        literal('from a relative link')
        self.assertIsNone(ui.page.evaluate('window.__x'))


class Unsaved(Edit):
    # TC-STORY-045-27: leaving with text typed asks first; a clean form leaves at once; nothing is kept anywhere
    def typed(self, ui, person=DEAD):
        self.edit(ui, person)
        self.field(ui, 'notes').fill(MARK)
        return ui.page.locator('#details-edit-host .de-leave')

    def keep(self, ui):
        box = ui.page.locator('#details-edit-host .de-leave')
        expect(box).to_be_visible()
        box.locator('[data-act="keep"]').click()
        expect(box).to_be_hidden()
        expect(self.field(ui, 'notes')).to_have_value(MARK)

    def test_TC_STORY_045_27_each_exit_shows_the_box_and_does_nothing_else_yet(self):
        ui = self.editor_page('editor')
        box = self.typed(ui)
        language = ui.page.locator('#person-language-select')
        exits = [('strip', lambda: ui.page.click('#details-edit-host .de-lang[data-lang="ru"]')),
                 ('select', lambda: language.select_option('ru')),
                 ('close', lambda: ui.page.click('#close-person')),
                 ('person', lambda: ui.page.evaluate(f'window.GENEALOGY_TEST_HOOKS.openPerson("{OTHER}")')),
                 ('cancel', lambda: ui.page.click('#details-edit-host .de-cancel')),
                 ('back', lambda: ui.page.go_back())]
        for name, leave in exits:
            with self.subTest(exit=name):
                leave()
                expect(box).to_be_visible()
                self.assertEqual(box.get_attribute('role'), 'alertdialog')
                self.assertIn('story-confirm', box.get_attribute('class'))
                expect(box.locator('[data-act="keep"]')).to_be_focused()  # the default is to keep editing
                self.assertEqual(ui.page.locator('dialog[open]').count(), 1)  # not a new modal level
                self.assertEqual(ui.page.evaluate('window.GENEALOGY.cardsLanguage'), 'pl')  # nothing happened yet
                expect(ui.page.locator('#person-name')).to_have_count(1)
                self.assertEqual(ui.page.locator('#details-edit-host').count(), 1)
                self.assertEqual(box.locator('[data-act="save-switch"]').count(), 1 if name in ('strip', 'select') else 0)  # «Zapisz i przełącz» is for the language only
                self.keep(ui)
        self.assertEqual(self.writes(ui), [])

    def test_TC_STORY_045_27_escape_means_keep_editing_and_a_clean_form_closes_at_once(self):
        ui = self.editor_page('editor')
        box = self.typed(ui)
        ui.page.keyboard.press('Escape')
        expect(box).to_be_visible()  # text typed: the box
        ui.page.keyboard.press('Escape')
        expect(box).to_be_hidden()  # in the box: keep editing
        expect(self.field(ui, 'notes')).to_have_value(MARK)
        self.assertEqual(ui.page.locator('#details-edit-host').count(), 1)
        self.field(ui, 'notes').fill('')
        ui.page.keyboard.press('Escape')  # clean form: like «Anuluj», no question
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        expect(ui.page.locator('#edit-details')).to_be_focused()
        self.assertTrue(ui.dialog_open())  # the panel itself stays

    def test_TC_STORY_045_27_a_clean_form_leaves_without_a_box(self):
        ui = self.editor_page('editor')
        self.edit(ui)
        ui.page.click('#details-edit-host .de-lang[data-lang="ru"]')  # clean: the language switches at once
        ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "ru"')
        self.assertEqual(ui.page.locator('#details-edit-host .de-leave:visible').count(), 0)
        ui.page.wait_for_function('document.querySelector("#details-edit-host .de-lang[aria-pressed=true]").dataset.lang === "ru"')
        self.ready(ui)
        ui.page.go_back()  # Back from a clean form closes the form only
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertTrue(ui.dialog_open())

    def test_TC_STORY_045_27_discard_drops_the_text_and_does_the_action(self):
        ui = self.editor_page('editor')
        box = self.typed(ui)
        ui.page.click('#details-edit-host .de-lang[data-lang="en"]')
        box.locator('[data-act="discard"]').click()
        ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "en"')
        self.ready(ui)
        expect(self.field(ui, 'notes')).to_have_value('')  # the text was dropped; the form is the server's state in English
        self.assertEqual(self.writes(ui), [])
        self.field(ui, 'notes').fill(MARK)
        ui.page.click('#close-person')
        box.locator('[data-act="discard"]').click()
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertFalse(ui.dialog_open())
        self.open_person(ui, DEAD)
        self.assertNotIn(MARK, ui.page.locator('body').inner_text())
        self.edit(ui, DEAD)
        self.field(ui, 'notes').fill(MARK)
        ui.page.evaluate(f'window.GENEALOGY_TEST_HOOKS.openPerson("{OTHER}")')
        ui.page.locator('#details-edit-host .de-leave [data-act="discard"]').click()
        ui.page.wait_for_function(f'document.getElementById("person-details").dataset.person === "{OTHER}" || document.querySelector("#person-name")?.textContent.includes("Piotr")')
        self.assertEqual(ui.page.locator('#details-edit-host').count(), 0)

    def test_TC_STORY_045_27_save_and_switch_saves_then_switches_and_stays_on_failure(self):
        ui = self.editor_page('editor')
        ui.allowed.append('HTTP 500')  # the failure is provoked
        box = self.typed(ui)
        ui.page.click('#details-edit-host .de-lang[data-lang="ru"]')
        ui.mock.write_faults.append((500, {'error': 'unavailable'}))  # a failure: the language does not switch, the text stays
        box.locator('[data-act="save-switch"]').click()
        expect(ui.page.locator('#details-edit-host .de-banner')).to_be_visible()
        self.assertEqual(ui.page.evaluate('window.GENEALOGY.cardsLanguage'), 'pl')
        expect(self.field(ui, 'notes')).to_have_value(MARK)
        self.assertEqual(len(self.writes(ui)), 1)
        ui.page.click('#details-edit-host .de-lang[data-lang="ru"]')
        box.locator('[data-act="save-switch"]').click()  # now it works: one request with the changed field of the current language, then the switch
        ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "ru"')
        self.assertEqual(len(self.writes(ui)), 2)
        self.assertEqual(self.sent(ui)['language'], 'pl')
        self.assertEqual(self.sent(ui)['fields'], {'notes': MARK})
        self.assertEqual(self.stored(ui)['notes']['value'], MARK)
        self.ready(ui)
        self.assertEqual(ui.page.locator('#details-edit-host').count(), 1)  # the editor stays open, now in Russian
        expect(ui.page.locator('#details-edit-host .de-line')).to_contain_text('русский')

    def test_TC_STORY_045_27_back_restores_its_entry_so_that_back_asks_again(self):
        ui = self.editor_page('editor')
        before = ui.page.evaluate('history.length')
        box = self.typed(ui)
        self.assertEqual(ui.page.evaluate('history.length'), before + 1)  # exactly one entry on open
        for _ in range(2):  # Back asks, «Wróć do edycji» keeps the text, and Back asks again
            ui.page.go_back()
            expect(box).to_be_visible()
            self.keep(ui)
            self.assertEqual(ui.page.locator('#details-edit-host').count(), 1)
        ui.page.go_back()
        box.locator('[data-act="discard"]').click()
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertTrue(ui.dialog_open())  # Back leaves the form, not the panel
        self.assertNotIn(MARK, ui.page.locator('body').inner_text())

    def test_TC_STORY_045_27_nothing_typed_is_kept_in_storage_the_address_or_the_history(self):
        ui = self.editor_page('editor')
        self.typed(ui)
        ui.page.wait_for_timeout(500)
        self.assertEqual(ui.storage_state(), {'local': ['fake-auth-session', 'familyTree.signedIn'], 'session': [], 'indexed': 0, 'caches': []})
        dump = ui.page.evaluate('() => JSON.stringify([Object.entries(localStorage), Object.entries(sessionStorage), location.href, history.state, document.title])')
        self.assertNotIn(MARK, dump)
        self.assertNotIn(MARK, ui.page.locator('#announcer, #person-status, #export-message').all_inner_texts().__str__())

    def test_TC_STORY_045_27_reload_with_text_typed_asks_natively_and_loses_it_when_accepted(self):
        ui = self.editor_page('editor')
        self.typed(ui)
        seen = []
        ui.page.on('dialog', lambda dialog: (seen.append(dialog.type), dialog.accept()))
        ui.page.evaluate('() => { document.body.click(); }')
        ui.page.locator('#details-edit-host textarea').click()  # a user gesture: the browser may show the prompt
        ui.page.reload()
        ui.wait_family()
        self.assertEqual(seen, ['beforeunload'])  # the native prompt, no text of ours
        self.assertEqual(ui.page.locator('#details-edit-host').count(), 0)
        self.open_person(ui)
        self.assertNotIn(MARK, ui.page.locator('body').inner_text())


class Conflict(Edit):
    # TC-STORY-045-28 (and the UI of 09): per field «Twoja wersja» / «Aktualna wersja»; never a silent overwrite
    def two(self):
        ui = self.editor_page('editor')
        a = self.other(ui, 'editor2')
        self.edit(ui)
        self.edit(a)
        return ui, a

    def a_saves(self, a, **fields):
        for name, text in fields.items():
            self.field(a, name).fill(text)
        self.save(a)
        expect(a.page.locator('#details-edit-host')).to_have_count(0)

    def test_TC_STORY_045_28_the_same_field_shows_both_versions_and_overwrites_nothing(self):
        ui, a = self.two()
        self.a_saves(a, notes='Wersja A')
        self.field(ui, 'notes').fill('Wersja B')
        ui.allowed.append('409')
        self.save(ui)
        banner = ui.page.locator('#details-edit-host .de-banner')
        expect(banner).to_contain_text('Ktoś zmienił tę osobę. Nic nie zostało nadpisane.')
        self.assertEqual(banner.get_attribute('role'), 'alert')  # announced
        expect(banner).to_contain_text('Różnią się: Historia i uwagi')
        expect(ui.page.locator('#details-edit-host .de-clash-current:visible').first).to_be_focused()  # the first clash is where the eye goes
        expect(self.field(ui, 'notes')).to_have_value('Wersja B')  # the typed text stays
        clash = self.block(ui, 'notes').locator('.de-clash')
        expect(clash.locator('.de-clash-label').nth(0)).to_have_text('Twoja wersja')
        expect(clash.locator('.de-clash-label').nth(1)).to_have_text('Aktualna wersja')
        expect(clash.locator('.de-clash-text').nth(0)).to_have_text('Wersja B')
        expect(clash.locator('.de-clash-text').nth(1)).to_have_text('Wersja A')
        self.assertGreaterEqual(clash.locator('[data-act="use"]').bounding_box()['height'], 44)
        self.assertEqual(self.stored(ui)['notes']['value'], 'Wersja A')  # nothing was overwritten
        self.assertEqual(len(ui.mock.details_audit), 1)  # only A's record
        self.assertEqual(ui.page.locator('#details-edit-host .de-clash:visible').count(), 1)  # only the field that clashes
        clash.locator('[data-act="use"]').click()  # «Użyj aktualnej»
        expect(self.field(ui, 'notes')).to_have_value('Wersja A')
        expect(clash).to_be_hidden()
        self.save(ui)  # nothing of mine is left: nothing is sent
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(len(self.writes(ui)), 1)

    def test_TC_STORY_045_09_a_second_save_is_an_informed_choice_with_the_new_version(self):
        ui, a = self.two()
        self.a_saves(a, notes='Wersja A')
        self.field(ui, 'notes').fill('Wersja B')
        ui.allowed.append('409')
        self.save(ui)
        expect(ui.page.locator('#details-edit-host .de-banner')).to_contain_text('Nic nie zostało nadpisane')
        current = ui.mock.details_edit_view(DEAD, 'pl')['version']
        self.save(ui)  # not silent: the request carries the version the page has just seen
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(self.sent(ui)['baseVersion'], current)
        self.assertEqual(self.stored(ui)['notes']['value'], 'Wersja B')
        self.assertEqual(len(ui.mock.details_audit), 2)  # A, then B: one record each

    def test_TC_STORY_045_28_another_field_changed_says_there_is_no_clash(self):
        ui, a = self.two()
        self.a_saves(a, notes='Wersja A')
        self.field(ui, 'patronymic').fill('Beta')
        ui.allowed.append('409')
        self.save(ui)
        banner = ui.page.locator('#details-edit-host .de-banner')
        expect(banner).to_contain_text('Nic nie zostało nadpisane')
        expect(banner).to_contain_text('Twoje pola nie kolidują')
        self.assertEqual(ui.page.locator('#details-edit-host .de-clash:visible').count(), 0)
        self.assertEqual(banner.locator('[data-act="load"]').count(), 0)
        expect(self.field(ui, 'patronymic')).to_have_value('Beta')
        expect(self.field(ui, 'notes')).to_have_value('Wersja A')  # what I did not touch follows the server
        self.save(ui)
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(self.sent(ui)['fields'], {'patronymic': 'Beta'})
        self.assertEqual(self.stored(ui)['notes']['value'], 'Wersja A')
        self.assertEqual(self.stored(ui)['patronymic']['value'], 'Beta')

    def test_TC_STORY_045_28_two_fields_differ_and_load_keeps_only_what_did_not_differ(self):
        ui, a = self.two()
        self.a_saves(a, patronymic='Alfa')
        self.edit(a)
        self.a_saves(a, notes='Wersja A')
        self.field(ui, 'patronymic').fill('Beta')
        self.field(ui, 'notes').fill('Wersja B')
        self.field(ui, 'city').fill('Gdańsk')  # not changed by A
        ui.allowed.append('409')
        self.save(ui)
        expect(ui.page.locator('#details-edit-host .de-banner')).to_contain_text('Ktoś zmienił tę osobę')
        self.assertEqual(ui.page.locator('#details-edit-host .de-clash:visible').count(), 2)
        self.assertEqual(ui.page.locator('#details-edit-host .de-clash:visible [data-act="use"]').count(), 2)
        ui.page.click('#details-edit-host .de-banner [data-act="load"]')  # «Wczytaj aktualną wersję»
        expect(self.field(ui, 'patronymic')).to_have_value('Alfa')
        expect(self.field(ui, 'notes')).to_have_value('Wersja A')
        expect(self.field(ui, 'city')).to_have_value('Gdańsk')  # kept: the field did not differ
        self.assertEqual(ui.page.locator('#details-edit-host .de-clash:visible').count(), 0)
        self.assertEqual(ui.page.locator('#details-edit-host .de-banner:visible').count(), 0)
        self.save(ui)
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(self.sent(ui)['fields'], {'deathPlace': {'city': 'Gdańsk', 'region': None, 'country': 'Polska'}})
        self.assertEqual(self.stored(ui)['notes']['value'], 'Wersja A')


class States(Edit):
    FAULTS = (('abort', 'Brak połączenia'), ((500, {'error': 'unavailable'}), 'Nie udało się zapisać'), ((503, {'error': 'unavailable'}), 'Nie udało się zapisać'),
              ((429, {'error': 'rate_limited'}), 'Zbyt wiele zapisów'), ((503, {'error': 'editing_off'}), 'Edycja jest teraz wyłączona'),
              ((413, {'error': 'request_too_large'}), 'za duży do zapisania'), ((404, {'error': 'person_not_found'}), 'nie ma już w drzewie'))

    def typed(self, ui, person=DEAD):
        self.edit(ui, person)
        self.field(ui, 'notes').fill(MARK)

    # TC-STORY-045-20: no false «saved», the text stays, one request, one record
    def test_TC_STORY_045_20_every_fault_is_a_message_the_text_stays_and_a_retry_saves_once(self):
        ui = self.editor_page('editor')
        ui.allowed += ['HTTP 500', 'HTTP 503', 'HTTP 429', 'HTTP 413', 'HTTP 404']
        self.typed(ui)
        for fault, text in self.FAULTS:
            with self.subTest(fault=str(fault)[:12]):
                ui.mock.write_faults.append(fault)
                before = len(self.writes(ui))
                self.save(ui)
                banner = ui.page.locator('#details-edit-host .de-banner')
                expect(banner).to_contain_text(text)
                self.assertEqual(banner.get_attribute('role'), 'alert')
                self.assertEqual(len(self.writes(ui)), before + 1)
                expect(ui.page.locator('#details-edit-host')).to_have_count(1)  # the form stays open
                expect(self.field(ui, 'notes')).to_have_value(MARK)
                expect(ui.page.locator('#details-edit-host .de-save')).to_have_text('Zapisz')
                expect(ui.page.locator('#details-edit-host .de-save')).to_be_enabled()
                self.assertNotIn('Zapisano', self.status(ui).inner_text() if self.status(ui).is_visible() else '')
                self.assertEqual(ui.mock.details_audit, [])  # nothing is stored, no record
        self.assertEqual(self.stored(ui)['notes']['state'], 'empty')
        self.save(ui)  # the faults are over: the retry saves once
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(len(ui.mock.details_audit), 1)
        self.assertEqual(self.stored(ui)['notes']['value'], MARK)

    def test_TC_STORY_045_20_the_retry_button_of_a_message_saves_and_offline_is_said(self):
        ui = self.editor_page('editor')
        self.typed(ui)
        ui.mock.offline = True
        ui.allowed.append('ERR_INTERNET_DISCONNECTED')
        self.save(ui)
        banner = ui.page.locator('#details-edit-host .de-banner')
        expect(banner).to_contain_text('Brak połączenia')
        expect(banner).to_contain_text('Nic nie zostało zapisane')
        retry = banner.locator('[data-act="retry"]')
        self.assertGreaterEqual(retry.bounding_box()['height'], 44)
        ui.mock.offline = False
        retry.click()
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(len(ui.mock.details_audit), 1)
        self.assertEqual(self.stored(ui)['notes']['value'], MARK)

    def test_TC_STORY_045_20_a_double_click_sends_one_request_and_saving_blocks_the_fields(self):
        ui = self.editor_page('editor')
        self.typed(ui)
        hold = ui.mock.hold('api', '/details', method='PUT')
        ui.page.dblclick('#details-edit-host .de-save')
        ui.page.wait_for_function('document.querySelector("#details-edit-host .de-save").disabled')
        save = ui.page.locator('#details-edit-host .de-save')
        expect(save).to_have_text('Zapisuję…')
        expect(ui.page.locator('#details-edit-host')).to_have_attribute('aria-busy', 'true')
        expect(self.field(ui, 'notes')).to_have_attribute('readonly', '')
        ui.page.wait_for_timeout(300)
        self.assertEqual(len(self.writes(ui)), 1)
        ui.page.keyboard.press('Enter')  # not a second save
        self.assertEqual(len(self.writes(ui)), 1)
        ui.mock.release(hold)
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(len(self.writes(ui)), 1)
        self.assertEqual(len(ui.mock.details_audit), 1)

    def test_TC_STORY_045_20_a_slow_answer_that_never_comes_is_a_message_not_a_success(self):
        ui = self.editor_page('editor')
        self.typed(ui)
        ui.page.evaluate('window.GENEALOGY_TEST_HOOKS.requestTimeout(400)')
        hold = ui.mock.hold('api', '/details', method='PUT')
        ui.allowed.append('ERR')
        self.save(ui)
        expect(ui.page.locator('#details-edit-host .de-banner')).to_contain_text('Brak połączenia')
        expect(self.field(ui, 'notes')).to_have_value(MARK)
        self.assertNotIn('Zapisano', self.status(ui).inner_text() if self.status(ui).is_visible() else '')
        ui.mock.release(hold, abort=True)

    # TC-STORY-045-15: the switches
    def test_TC_STORY_045_15_site_flag_off_has_no_entry_no_module_no_write(self):
        ui = self.editor_page('editor', flag=False)  # the switch off (fixed by the mock, not the production file)
        self.open_person(ui)
        self.assertEqual(ui.page.locator('#edit-details').count(), 0)
        self.assertEqual(ui.page.get_by_role('button', name=re.compile('Edytuj')).count(), 0)
        self.assertEqual(self.requested(ui), [])
        self.assertEqual(ui.mock.details_reads(), [])
        self.assertEqual(self.writes(ui), [])
        self.assertTrue(ui.page.locator('#person-details .life-section').count() > 0)  # the read of Details works as before
        self.assertEqual(ui.page.evaluate('window.GenealogyDetailsEditFlag.enabled'), False)

    def test_TC_STORY_045_15_the_switch_on_but_another_host_gives_no_entry(self):
        ui = self.editor_page('editor', flag='other-host')
        self.open_person(ui)
        self.assertEqual(ui.page.locator('#edit-details').count(), 0)
        self.assertEqual(self.requested(ui), [])

    def test_TC_STORY_045_15_the_switch_on_gives_the_entry_to_the_editor_only(self):
        ui = self.editor_page('editor')
        self.open_person(ui)
        self.assertEqual(ui.page.locator('#edit-details').count(), 1)

    def test_TC_STORY_045_15_platform_write_off_says_editing_is_off_and_stores_nothing(self):
        ui = self.editor_page('editor')
        ui.mock.details_write_enabled = False
        ui.allowed.append('HTTP 503')
        self.typed(ui)  # the read of the state still works
        self.save(ui)
        banner = ui.page.locator('#details-edit-host .de-banner')
        expect(banner).to_contain_text('Edycja jest teraz wyłączona')
        expect(banner).to_contain_text('Twój tekst został w polu')
        expect(self.field(ui, 'notes')).to_have_value(MARK)
        self.assertEqual(ui.mock.details_audit, [])
        self.assertEqual(self.stored(ui)['notes']['state'], 'empty')

    # TC-STORY-045-30: a session that ends and a right that goes, in the middle of an edit
    def test_TC_STORY_045_30_401_says_the_session_ended_and_a_sign_in_keeps_the_text(self):
        ui = self.editor_page('editor')
        ui.allowed += ['401']
        self.typed(ui)
        ui.mock.expired.add('u-editor')
        self.save(ui)
        banner = ui.page.locator('#details-edit-host .de-banner')
        expect(banner).to_contain_text('Sesja wygasła')
        self.assertEqual(banner.get_attribute('role'), 'alert')
        expect(self.field(ui, 'notes')).to_have_value(MARK)  # the typed text stays on the page
        self.assertNotIn('Zapisano', self.status(ui).inner_text() if self.status(ui).is_visible() else '')
        self.assertTrue(ui.page.evaluate('document.body.classList.contains("family-mode")'))  # not signed out of the page: the text would be gone
        self.assertEqual(ui.mock.details_audit, [])
        ui.mock.expired.discard('u-editor')
        ui.auth(next='editor')
        banner.locator('[data-act="signin"]').click()  # a sign-in again without a reload
        expect(ui.page.locator('#details-edit-host .de-banner')).to_contain_text('Zalogowano')
        expect(self.field(ui, 'notes')).to_have_value(MARK)
        self.save(ui)
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(self.stored(ui)['notes']['value'], MARK)
        self.assertEqual(len(ui.mock.details_audit), 1)

    def test_TC_STORY_045_30_403_says_the_right_is_gone_keeps_the_text_and_then_no_entry(self):
        ui = self.editor_page('editor')
        ui.allowed += ['403']
        self.typed(ui)
        ui.mock.access['u-editor'] = 'viewer'  # the right is removed: the write is refused and /me says canEditTree false
        self.save(ui)
        banner = ui.page.locator('#details-edit-host .de-banner')
        expect(banner).to_contain_text('Nie masz już prawa edycji')
        self.assertEqual(banner.get_attribute('role'), 'alert')
        expect(self.field(ui, 'notes')).to_have_value(MARK)  # visible until the panel is closed
        expect(ui.page.locator('#details-edit-host .de-save')).to_be_disabled()
        self.assertNotIn('Zapisano', self.status(ui).inner_text() if self.status(ui).is_visible() else '')
        self.assertEqual(len(self.writes(ui)), 1)
        self.assertEqual(ui.mock.details_audit, [])
        self.assertFalse(ui.page.evaluate('window.GENEALOGY_TEST_HOOKS.account().canEditTree'))
        ui.page.click('#details-edit-host .de-cancel')
        ui.page.locator('#details-edit-host .de-leave [data-act="discard"]').click()
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(ui.page.locator('#edit-details').count(), 0)  # the control is gone
        ui.page.click('#close-person')
        self.open_person(ui)
        self.assertEqual(ui.page.locator('#edit-details').count(), 0)

    def test_TC_STORY_045_05_a_403_that_is_not_the_end_of_the_right_is_an_error_not_a_loss(self):
        ui = self.editor_page('editor')
        ui.allowed += ['403']
        self.typed(ui)
        ui.mock.write_faults.append((403, {'error': 'origin_not_allowed'}))
        self.save(ui)
        expect(ui.page.locator('#details-edit-host .de-banner')).to_contain_text('Nie udało się zapisać')
        expect(ui.page.locator('#details-edit-host .de-save')).to_be_enabled()
        self.assertTrue(ui.page.evaluate('window.GENEALOGY_TEST_HOOKS.account().canEditTree'))

    # TC-STORY-045-06: sign-out and another account
    def test_TC_STORY_045_06_sign_out_leaves_no_form_no_text_no_entry(self):
        ui = self.editor_page('editor')
        self.typed(ui)
        ui.page.evaluate('document.getElementById("family-sign-out").click()')  # the header is behind the modal panel: the sign-out of another tab or a script
        ui.page.wait_for_function('!document.body.classList.contains("family-mode")')
        self.assertEqual(ui.page.locator('#details-edit-host, #edit-details').count(), 0)
        self.assertNotIn(MARK, ui.page.locator('html').inner_html())
        self.assertNotIn(MARK, ui.page.evaluate('() => JSON.stringify([Object.entries(localStorage), Object.entries(sessionStorage), history.state])'))
        self.assertEqual(ui.page.locator('dialog[open]').count(), 0)
        # a viewer signs in on this page: no control
        ui.sign_in('member')
        ui.wait_family()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        self.open_person(ui)
        self.assertEqual(ui.page.locator('#edit-details').count(), 0)
        self.assertEqual(self.writes(ui), [])

    def test_TC_STORY_045_06_another_editor_sees_a_fresh_form(self):
        ui = self.editor_page('editor')
        self.typed(ui)
        ui.page.evaluate('document.getElementById("family-sign-out").click()')  # the header is behind the modal panel: the sign-out of another tab or a script
        ui.page.wait_for_function('!document.body.classList.contains("family-mode")')
        ui.sign_in('editor2')
        ui.wait_family()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        self.edit(ui)
        expect(self.field(ui, 'notes')).to_have_value('')
        self.assertNotIn(MARK, ui.page.locator('body').inner_text())


class Structure(Edit):
    # TC-STORY-045-23: one entry, one form, the groups, the fields, the request
    def test_TC_STORY_045_23_a_deceased_person_has_the_group_and_all_fields(self):
        ui = self.editor_page('editor')
        form = self.edit(ui, DEAD)
        self.assertEqual(ui.page.locator('#edit-details').count(), 0)
        expect(form.locator('legend').first).to_have_text('Szczegóły')
        labels = form.locator('label, legend.de-label').all_inner_texts()
        self.assertEqual(labels, ['Imię odojcowskie', 'Miejsce śmierci', 'Miasto', 'Region', 'Kraj', 'Historia i uwagi'])
        self.assertEqual([ui.page.locator(f'#details-edit-host {sel}').count() for sel in ('input[data-field="patronymic"]', 'input[data-field="city"]', 'input[data-field="region"]', 'input[data-field="country"]', 'textarea[data-field="notes"]')], [1] * 5)
        self.assertEqual(form.locator('legend.de-label').inner_text(), 'Miejsce śmierci')
        self.assertTrue(form.locator('legend', has_text='Kontakty').count() == 0)  # contacts come with STORY-010
        self.assertEqual(form.locator('a').count(), 0)  # no auto-links
        self.field(ui, 'notes').fill('a\nb')
        self.field(ui, 'patronymic').fill('Jan')
        self.field(ui, 'patronymic').fill('')  # typed and put back: not a change
        self.save(ui)
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(len(self.writes(ui)), 1)
        self.assertEqual(self.sent(ui)['fields'], {'notes': 'a\nb'})  # only the changed field, line breaks kept

    def test_TC_STORY_045_23_a_living_person_has_no_death_place(self):
        ui = self.editor_page('editor')
        form = self.edit(ui, LIVING)
        self.assertEqual(form.locator('[data-field-block="deathPlace"]:visible').count(), 0)
        self.assertEqual(ui.page.locator('#details-edit-host input[data-field="city"]:visible').count(), 0)
        self.assertEqual(form.locator('input:visible, textarea:visible').count(), 2)

    def test_TC_STORY_045_23_the_counter_appears_near_the_limit_in_the_form(self):
        ui = self.editor_page('editor')
        self.edit(ui)
        self.field(ui, 'notes').fill('x' * 4500)
        expect(self.block(ui, 'notes').locator('.de-counter')).to_have_text('4500 / 5000')

    def test_TC_STORY_045_23_admin_has_the_same_entry_and_a_viewer_none(self):
        for account, count in (('admin', 1), ('member', 0)):
            ui = self.editor_page(account)
            self.open_person(ui)
            self.assertEqual(ui.page.locator('#edit-details').count(), count, account)
            ui.close()
            self.ui = None


class Keyboard(Edit):
    # TC-STORY-045-22: the focus order, the labels, the attributes
    def stops(self, ui):
        return ui.page.evaluate("""() => [...document.querySelectorAll('#details-edit-host button, #details-edit-host input, #details-edit-host textarea')]
            .filter(e => e.offsetParent !== null && !e.closest('[hidden]'))
            .map(e => e.tagName === 'BUTTON' ? (e.dataset.act ? e.dataset.act + (e.dataset.lang ? ':' + e.dataset.lang : '') : 'save') : e.dataset.field)""")

    def test_TC_STORY_045_22_enter_opens_with_the_first_field_and_the_order_is_the_documented_one(self):
        ui = self.editor_page('editor')
        self.open_person(ui)
        ui.page.focus('#edit-details')
        ui.page.keyboard.press('Enter')
        self.ready(ui)
        expect(self.field(ui, 'patronymic')).to_be_focused()
        order = ['cancel', 'save', 'language:pl', 'language:ru', 'language:en', 'language:uk', 'patronymic', 'city', 'region', 'country', 'notes']
        self.assertEqual(self.stops(ui), order)
        ui.page.focus('#details-edit-host .de-cancel')
        seen = []
        for _ in range(len(order) - 1):
            ui.page.keyboard.press('Tab')
            seen.append(ui.page.evaluate('() => { const e = document.activeElement; return e.tagName === "BUTTON" ? (e.dataset.act ? e.dataset.act + (e.dataset.lang ? ":" + e.dataset.lang : "") : "save") : e.dataset.field; }'))
        self.assertEqual(seen, order[1:])
        ui.page.keyboard.press('Tab')  # no trap: the next stop is outside the form
        self.assertFalse(ui.page.evaluate('document.getElementById("details-edit-host").contains(document.activeElement)'))
        ui.page.focus('#details-edit-host .de-cancel')
        ui.page.keyboard.press('Shift+Tab')
        self.assertFalse(ui.page.evaluate('document.getElementById("details-edit-host").contains(document.activeElement)'))

    def test_TC_STORY_045_22_the_optional_buttons_come_after_the_fields(self):
        ui = self.editor_page('editor')
        ui.mock.set_polish(DEAD, 'notes', 'Polska notatka')
        ui.mock.seed_details(DEAD, 'ru', 'notes', 'Старая', stale=True)
        self.open_person(ui)
        ui.page.select_option('#person-language-select', 'ru')
        ui.page.wait_for_function('window.GENEALOGY.cardsLanguage === "ru"')
        ui.page.click('#edit-details')
        self.ready(ui)
        self.assertEqual(self.stops(ui)[-2:], ['notes', 'confirm'])

    def test_TC_STORY_045_22_enter_in_the_notes_adds_a_line_and_does_not_save(self):
        ui = self.editor_page('editor')
        self.edit(ui)
        notes = self.field(ui, 'notes')
        notes.focus()
        ui.page.keyboard.type('a')
        ui.page.keyboard.press('Enter')
        ui.page.keyboard.type('b')
        expect(notes).to_have_value('a\nb')
        self.assertEqual(self.writes(ui), [])
        self.field(ui, 'patronymic').focus()
        ui.page.keyboard.type('Jan')
        ui.page.keyboard.press('Enter')  # in a line: on to the next field, not a save
        expect(self.field(ui, 'city')).to_be_focused()
        self.assertEqual(self.writes(ui), [])

    def test_TC_STORY_045_22_labels_focus_rings_and_live_regions(self):
        ui = self.editor_page('editor')
        self.edit(ui)
        for name in ('patronymic', 'city', 'region', 'country', 'notes'):
            self.assertGreaterEqual(self.field(ui, name).evaluate('e => e.labels.length'), 1, name)
        form = ui.page.locator('#details-edit-host')
        self.assertEqual(form.get_attribute('aria-labelledby'), form.locator('h2').get_attribute('id'))
        self.assertEqual(ui.page.locator('#person-status').get_attribute('role'), 'status')
        self.assertEqual(form.locator('.de-banner').get_attribute('role'), 'alert')
        self.assertEqual(form.locator('.de-summary').get_attribute('role'), 'alert')
        for selector in ('.de-cancel', '.de-save', '.de-lang[data-lang="ru"]', 'input[data-field="patronymic"]', 'textarea[data-field="notes"]'):
            ui.page.focus('#details-edit-host ' + selector)
            ui.page.keyboard.press('Shift+Tab')
            ui.page.keyboard.press('Tab')  # keyboard focus: the ring is shown
            outline = ui.page.evaluate('() => { const s = getComputedStyle(document.activeElement); return [s.outlineStyle, parseFloat(s.outlineWidth)]; }')
            self.assertNotEqual(outline[0], 'none', selector)
            self.assertGreaterEqual(outline[1], 2, selector)

    def test_TC_STORY_045_22_a_mistake_is_at_the_field_with_aria_and_the_first_one_has_the_focus(self):
        ui = self.editor_page('editor')
        self.edit(ui)
        self.field(ui, 'city').fill('c' * 121)
        self.field(ui, 'notes').fill('n' * 5001)
        ui.page.focus('#details-edit-host .de-save')
        ui.page.keyboard.press('Enter')
        expect(self.field(ui, 'city')).to_be_focused()
        for name in ('city', 'notes'):
            self.assertEqual(self.field(ui, name).get_attribute('aria-invalid'), 'true')
            ids = self.field(ui, name).get_attribute('aria-describedby').split()
            error = [i for i in ids if i.endswith('-error')][0]
            self.assertTrue(ui.page.locator(f'#{error}').is_visible(), name)
            self.assertIn('!', ui.page.locator(f'#{error}').inner_text())  # the mark is a character too, not the border colour only
        expect(ui.page.locator('#details-edit-host .de-summary')).to_have_text('Nie zapisano. Popraw zaznaczone pola.')
        self.assertEqual(self.field(ui, 'patronymic').get_attribute('aria-invalid'), 'false')

    def test_TC_STORY_045_22_cancel_with_no_change_closes_and_returns_the_focus_to_the_entry(self):
        ui = self.editor_page('editor')
        self.edit(ui)
        ui.page.focus('#details-edit-host .de-cancel')
        ui.page.keyboard.press('Enter')
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        expect(ui.page.locator('#edit-details')).to_be_focused()
        self.assertEqual(self.writes(ui), [])


class Layout(Edit):
    # TC-STORY-045-21: geometry at the five sizes, in the four languages, in every state (the visual review and a real phone are manual)
    TARGETS = '#edit-details, #details-edit-host .de-cancel, #details-edit-host .de-save, #details-edit-host .de-lang, #details-edit-host .de-keep, #details-edit-host .de-clash button, #details-edit-host .de-banner button, #details-edit-host .de-leave button'

    def measure(self, ui, where):
        """Problems of the page now: horizontal scroll, small targets, small or small-text fields, clipped or hidden bars."""
        found = ui.page.evaluate("""(targets) => {
            const out = [], wide = (e, name) => { if (e && e.scrollWidth > e.clientWidth + 1) out.push('scroll ' + name + ' ' + e.scrollWidth + '>' + e.clientWidth); };
            wide(document.documentElement, 'page'); wide(document.getElementById('person-dialog'), 'dialog'); wide(document.getElementById('details-edit-host'), 'form');
            wide(document.querySelector('.dialog-actions'), 'actions');
            for (const e of document.querySelectorAll(targets)) {
                if (e.offsetParent === null || e.closest('[hidden]')) continue;
                const r = e.getBoundingClientRect();
                if (r.width < 43.5 || r.height < 43.5) out.push('target ' + (e.id || e.className) + ' ' + Math.round(r.width) + 'x' + Math.round(r.height));
            }
            for (const e of document.querySelectorAll('#details-edit-host .de-input')) {
                if (e.offsetParent === null) continue;
                const r = e.getBoundingClientRect(), s = getComputedStyle(e);
                if (r.height < 47.5) out.push('field height ' + e.dataset.field + ' ' + Math.round(r.height));
                if (parseFloat(s.fontSize) < 16) out.push('field font ' + e.dataset.field + ' ' + s.fontSize);
                if (r.right > innerWidth + 0.5 || r.left < -0.5) out.push('field outside ' + e.dataset.field);
            }
            for (const e of document.querySelectorAll('#details-edit-host .de-banner, #details-edit-host .de-clash-box, #details-edit-host .de-polish, #details-edit-host .de-leave, #details-edit-host .de-line')) {
                if (e.offsetParent === null) continue;
                const r = e.getBoundingClientRect();
                if (r.right > innerWidth + 0.5 || r.left < -0.5) out.push('outside ' + e.className);
                if (e.scrollWidth > e.clientWidth + 1) out.push('clipped ' + e.className);
            }
            return out;
        }""", self.TARGETS)
        self.assertEqual(found, [], where)

    def bars(self, ui, phone, where):
        info = ui.page.evaluate("""() => {
            const rect = s => { const e = document.querySelector(s); if (!e || e.offsetParent === null && getComputedStyle(e).position !== 'fixed') return null; const r = e.getBoundingClientRect(); return [Math.round(r.top), Math.round(r.bottom), Math.round(r.left), Math.round(r.right)]; };
            return {barPanel: getComputedStyle(document.querySelector('.dialog-bar')).display, save: rect('#details-edit-host .de-save'), cancel: rect('#details-edit-host .de-cancel'),
                    title: getComputedStyle(document.querySelector('#details-edit-host .de-bar-title')).display, innerHeight, innerWidth};
        }""")
        if phone:
            self.assertEqual(info['barPanel'], 'none', where)  # the full-screen editor has its own bar
            self.assertEqual(info['title'], 'block' if info['innerWidth'] >= 360 else 'none', where)  # under 360 px the heading shows the title
            self.assertLess(info['save'][0], 70, where)  # at the top
            self.assertLess(info['cancel'][0], 70, where)
        else:
            self.assertNotEqual(info['barPanel'], 'none', where)
            self.assertEqual(info['title'], 'none', where)
        self.assertGreaterEqual(info['save'][0], 0, where)  # reachable: inside the window without scrolling
        self.assertLessEqual(info['save'][1], info['innerHeight'], where)
        self.assertLessEqual(info['save'][3], info['innerWidth'], where)

    def test_TC_STORY_045_21_every_size_and_state_has_no_scroll_small_targets_or_clipped_text(self):
        ui = self.editor_page('editor')
        ui.allowed += ['HTTP 503', 'HTTP 409', '409', 'ERR']
        long_note = ('Długa notatka testowa ' * 160)[:3200]
        for width, height in WIDTHS:
            phone = width < 800 or height < 500
            where = f'{width}x{height}'
            with self.subTest(size=where):
                ui.page.set_viewport_size({'width': width, 'height': height})
                ui.page.wait_for_timeout(250)
                self.open_person(ui)
                self.measure(ui, where + ' view')
                ui.page.click('#edit-details')
                self.ready(ui)
                self.field(ui, 'patronymic').fill('W' * 80)
                self.field(ui, 'city').fill('C' * 120)
                self.field(ui, 'region').fill('R' * 120)
                self.field(ui, 'notes').fill(long_note + 'U' * 300)
                self.measure(ui, where + ' edit')
                self.bars(ui, phone, where + ' bars')
                dirty = ui.page.locator('#details-edit-host .de-dirty')
                (self.assertTrue if not phone else self.assertFalse)(dirty.is_visible(), where + ' dirty line')
                if not phone:
                    expect(dirty).to_have_text('Niezapisane zmiany')
                self.field(ui, 'notes').fill('n' * 5001)
                self.save(ui)
                self.measure(ui, where + ' validation')
                expect(ui.page.locator('#details-edit-host .de-summary')).to_be_visible()
                self.field(ui, 'notes').fill(long_note)
                ui.page.click('#details-edit-host .de-lang[data-lang="ru"]')
                expect(ui.page.locator('#details-edit-host .de-leave')).to_be_visible()
                self.measure(ui, where + ' unsaved box')
                ui.page.click('#details-edit-host .de-leave [data-act="keep"]')
                ui.mock.write_faults.append('abort')
                self.save(ui)
                expect(ui.page.locator('#details-edit-host .de-banner')).to_contain_text('Brak połączenia')
                self.measure(ui, where + ' offline')
                ui.mock.write_faults.append((503, {'error': 'editing_off'}))
                ui.page.click('#details-edit-host .de-banner [data-act="retry"]')
                expect(ui.page.locator('#details-edit-host .de-banner')).to_contain_text('wyłączona')
                self.measure(ui, where + ' editing off')
                hold = ui.mock.hold('api', '/details', method='PUT')
                ui.page.click('#details-edit-host .de-banner [data-act="retry"]')
                ui.page.wait_for_function('document.querySelector("#details-edit-host .de-save").disabled')
                self.measure(ui, where + ' saving')
                ui.mock.release(hold, abort=True)
                expect(ui.page.locator('#details-edit-host .de-banner')).to_contain_text('Brak połączenia')
                ui.mock.set_polish(DEAD, 'notes', 'Ktoś inny napisał to wcześniej ' + 'x' * 400)  # another editor: the 409
                ui.page.click('#details-edit-host .de-banner [data-act="retry"]')
                expect(ui.page.locator('#details-edit-host .de-banner')).to_contain_text('Ktoś zmienił tę osobę')
                self.measure(ui, where + ' conflict')
                ui.page.click('#details-edit-host .de-cancel')
                ui.page.click('#details-edit-host .de-leave [data-act="discard"]')
                expect(ui.page.locator('#details-edit-host')).to_have_count(0)
                ui.mock.set_polish(DEAD, 'notes', None)
                ui.mock.details_audit.clear()
                ui.mock.details_rate.clear()
                ui.page.click('#close-person')

    def test_TC_STORY_045_21_four_languages_at_the_phone_widths_and_the_desktop(self):
        ui = self.editor_page('editor')
        ui.mock.set_polish(DEAD, 'patronymic', 'Syntetyczny').set_polish(DEAD, 'notes', 'Polska notatka testowa')
        ui.mock.seed_details(DEAD, 'ru', 'notes', 'Старая заметка', stale=True)
        long_note = ('Długa notatka testowa ' * 160)[:3200]
        for width, height in ((320, 700), (390, 844), (1280, 800)):
            for lang in ('pl', 'ru', 'en', 'uk'):
                with self.subTest(size=f'{width}x{height}', language=lang):
                    ui.page.set_viewport_size({'width': width, 'height': height})
                    ui.page.wait_for_timeout(200)
                    self.open_person(ui)
                    ui.page.select_option('#person-language-select', lang)
                    ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')
                    ui.page.wait_for_function('() => !document.querySelector("#person-details .details-wait")')
                    self.measure(ui, f'{width} {lang} view')
                    ui.page.click('#edit-details')
                    self.ready(ui)
                    self.field(ui, 'patronymic').fill('W' * 80)
                    self.field(ui, 'notes').fill(long_note)
                    self.measure(ui, f'{width} {lang} edit')
                    self.field(ui, 'notes').fill('')
                    self.field(ui, 'patronymic').fill('')
                    ui.page.click('#details-edit-host .de-cancel')
                    ui.page.evaluate('() => { const d = document.getElementById("person-dialog"); if (d && d.open) d.close(); }')
        ui.page.set_viewport_size({'width': 320, 'height': 700})
        self.open_person(ui)
        label = ui.page.locator('#toggle-person-size')
        info = ui.page.evaluate("() => { const e = document.getElementById('toggle-person-size'); const r = e.getBoundingClientRect(); return [e.textContent, Math.round(r.width), Math.round(r.height), e.scrollWidth <= e.clientWidth + 1]; }")
        self.assertTrue(info[3], info)  # at 320 the label of the button does not spill: it fits or it is an icon
        self.assertEqual(label.get_attribute('aria-expanded') in ('true', 'false'), True)


class Review(Edit):
    # Findings of the independent review of STORY-045: history state, a 409 without a state, a failed language load, the view switch by the address
    def test_TC_STORY_045_27_the_history_entry_of_the_form_carries_a_flag_and_no_person(self):
        ui = self.editor_page('editor')
        self.edit(ui)
        state = ui.page.evaluate('() => history.state')
        self.assertEqual(state, {'detailsEdit': True})
        self.assertNotIn(DEAD, json.dumps(state))
        self.assertNotIn(DEAD, ui.page.evaluate('() => location.href'))

    def test_TC_STORY_045_28_a_409_without_a_state_offers_a_reload_never_a_retry_with_the_old_version(self):
        ui = self.editor_page('editor')
        self.edit(ui)
        self.field(ui, 'notes').fill(MARK)
        ui.allowed += ['409', 'HTTP 409']
        ui.mock.write_faults.append((409, {'error': 'version_conflict'}))  # no valid `edit` in the body
        self.save(ui)
        banner = ui.page.locator('#details-edit-host .de-banner')
        expect(banner).to_contain_text('Ktoś zmienił tę osobę')
        self.assertEqual(banner.locator('[data-act="retry"]').count(), 0)
        reads = len(ui.mock.details_reads())
        banner.locator('[data-act="refresh"]').click()
        expect(banner).to_contain_text('Wczytano aktualną wersję. Sprawdź tekst')  # nothing of anybody else differs: a neutral note
        self.assertEqual(len(ui.mock.details_reads()), reads + 1)
        expect(self.field(ui, 'notes')).to_have_value(MARK)  # the typed text stays
        current = ui.mock.details_edit_view(DEAD, 'pl')['version']
        self.save(ui)
        expect(ui.page.locator('#details-edit-host')).to_have_count(0)
        self.assertEqual(self.sent(ui)['baseVersion'], current)

    def test_TC_STORY_045_28_after_a_lost_answer_the_same_text_is_a_neutral_note_not_another_field(self):
        ui, a = Conflict.two(self)
        self.field(a, 'notes').fill(MARK)  # the first save went through; its answer is "lost": the same text is stored
        self.save(a)
        expect(a.page.locator('#details-edit-host')).to_have_count(0)
        self.field(ui, 'notes').fill(MARK)
        ui.allowed += ['409', 'HTTP 409']
        self.save(ui)
        banner = ui.page.locator('#details-edit-host .de-banner')
        expect(banner).to_contain_text('Wczytano aktualną wersję. Sprawdź tekst')
        self.assertNotIn('inne pole', banner.inner_text())
        self.assertEqual(ui.page.locator('#details-edit-host .de-clash:visible').count(), 0)

    def test_TC_STORY_045_29_a_failed_language_load_hides_the_old_text_and_offers_a_retry(self):
        ui = self.editor_page('editor')
        ui.mock.seed_details(DEAD, 'ru', 'notes', 'Tekst rosyjski ' + MARK)
        self.edit(ui)
        ui.allowed += ['ERR', 'Failed to load resource', 'net::']
        ui.page.route('**/details/edit*', lambda route: route.abort())
        ui.page.select_option('#person-language-select', 'ru')
        banner = ui.page.locator('#details-edit-host .de-banner')
        expect(banner.locator('[data-act="reload"]')).to_be_visible()  # the page is Russian now: the text is not asserted
        expect(ui.page.locator('#details-edit-host fieldset').first).to_be_hidden()  # no polish text shown as if it were Russian
        expect(ui.page.locator('#details-edit-host .de-save')).to_be_disabled()
        ui.page.unroute('**/details/edit*')
        banner.locator('[data-act="reload"]').click()
        expect(ui.page.locator('#details-edit-host fieldset').first).to_be_visible()
        expect(self.field(ui, 'notes')).to_have_value('Tekst rosyjski ' + MARK)

    def test_TC_STORY_045_21_the_bar_of_a_viewer_is_not_changed_at_320(self):
        ui = self.editor_page('member')
        ui.page.set_viewport_size({'width': 320, 'height': 700})
        ui.page.wait_for_timeout(250)
        self.open_person(ui)
        self.assertEqual(ui.page.locator('#edit-details').count(), 0)
        wraps = ui.page.evaluate('() => [getComputedStyle(document.querySelector(".dialog-bar")).flexWrap, getComputedStyle(document.querySelector(".dialog-actions")).flexWrap]')
        self.assertEqual(wraps, ['nowrap', 'nowrap'])

    def inside(self, ui, selector, where):
        box = ui.page.locator(selector).first.bounding_box()
        size = ui.page.viewport_size
        self.assertIsNotNone(box, where)
        self.assertGreaterEqual(box['y'], 0, where)
        self.assertLessEqual(box['y'] + box['height'], size['height'] + 0.5, where)
        self.assertGreaterEqual(box['x'], 0, where)
        self.assertLessEqual(box['x'] + box['width'], size['width'] + 0.5, where)

    def test_TC_STORY_045_21_after_a_save_the_status_is_in_view_and_not_repeated_by_a_toast(self):
        ui = self.editor_page('editor')
        for width, height in ((1280, 800), (844, 390), (390, 844)):
            with self.subTest(size=f'{width}x{height}'):
                ui.page.set_viewport_size({'width': width, 'height': height})
                ui.page.wait_for_timeout(250)
                self.edit(ui)
                self.field(ui, 'notes').fill(('Długa notatka testowa ' * 60) + str(width))
                self.field(ui, 'notes').evaluate('e => { e.scrollTop = e.scrollHeight; }')
                ui.page.evaluate('() => { document.getElementById("person-dialog").scrollTop = 99999; }')  # the panel is scrolled down, as when Save was pressed
                self.save(ui)
                expect(ui.page.locator('#details-edit-host')).to_have_count(0)
                expect(ui.page.locator('#person-status')).to_contain_text('Zapisano')
                self.inside(ui, '#person-status', f'{width}x{height} status')
                self.assertTrue(ui.page.locator('#export-message').is_hidden())  # one message, in the panel
                self.assertLessEqual(ui.page.evaluate('() => document.getElementById("person-dialog").scrollTop'), 2)
                clear = ui.page.evaluate('() => { const b = document.querySelector(".dialog-bar").getBoundingClientRect(), s = document.getElementById("person-status").getBoundingClientRect(); return s.top - b.bottom; }')
                self.assertGreaterEqual(clear, -1, f'{width}x{height}: the status is under the sticky bar')
                expect(ui.page.locator('#edit-details')).to_be_focused()
                ui.page.click('#close-person')

    def test_TC_STORY_045_21_the_bar_title_never_breaks_inside_a_word(self):
        ui = self.editor_page('editor')
        for lang in ('ru', 'uk', 'en', 'pl'):
            for width in (320, 360, 390):
                with self.subTest(language=lang, width=width):
                    ui.page.set_viewport_size({'width': width, 'height': 700})
                    ui.page.wait_for_timeout(200)
                    self.open_person(ui)
                    ui.page.select_option('#person-language-select', lang)
                    ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')
                    ui.page.click('#edit-details')
                    self.ready(ui)
                    info = ui.page.evaluate("""() => {
                        const t = document.querySelector('#details-edit-host .de-bar-title'), h = document.querySelector('#details-edit-host .de-heading');
                        const box = e => { const r = e.getBoundingClientRect(); return [Math.round(r.width), Math.round(r.height)]; };
                        const lines = e => Math.round(e.getBoundingClientRect().height / parseFloat(getComputedStyle(e).lineHeight === 'normal' ? parseFloat(getComputedStyle(e).fontSize) * 1.2 : getComputedStyle(e).lineHeight));
                        return {title: getComputedStyle(t).display, titleFits: t.scrollWidth <= t.clientWidth, titleLines: t.offsetParent ? lines(t) : 0, titleBreak: getComputedStyle(t).overflowWrap,
                                heading: box(h), headingLines: h.getBoundingClientRect().height > 2 ? lines(h) : 0, headingHidden: h.getBoundingClientRect().width <= 1};
                    }""")
                    if width < 360:  # no title in the bar: the heading shows it, on one line (a long word is not cut)
                        self.assertEqual(info['title'], 'none', info)
                        self.assertFalse(info['headingHidden'], info)
                        self.assertEqual(info['headingLines'], 1, info)
                    else:
                        self.assertEqual(info['title'], 'block', info)
                        self.assertTrue(info['titleFits'], info)
                        self.assertEqual(info['titleLines'], 1, info)
                        self.assertNotEqual(info['titleBreak'], 'anywhere', info)
                        self.assertTrue(info['headingHidden'], info)  # not said twice on the screen
                    ui.page.click('#details-edit-host .de-cancel')

    def test_TC_STORY_045_28_at_320_the_first_clash_is_in_view_after_a_409(self):
        ui, a = Conflict.two(self)
        ui.page.set_viewport_size({'width': 320, 'height': 700})
        ui.page.wait_for_timeout(250)
        Conflict.a_saves(self, a, notes='Wersja A')
        self.field(ui, 'patronymic').fill('Beta')
        self.field(ui, 'notes').fill('Wersja B ' + 'x ' * 400)
        ui.allowed += ['409', 'HTTP 409']
        self.save(ui)
        box = ui.page.locator('#details-edit-host .de-clash-current:visible').first
        expect(box).to_be_focused()
        self.inside(ui, '#details-edit-host .de-clash-current:visible', '320 clash')
        expect(ui.page.locator('#details-edit-host .de-banner')).to_contain_text('Różnią się: Historia i uwagi')

    def test_TC_STORY_045_27_a_view_switch_by_the_address_with_text_typed_asks_first(self):
        ui = self.editor_page('editor', stories=True)
        self.edit(ui)
        self.field(ui, 'notes').fill(MARK)
        ui.page.evaluate('() => { location.hash = "#stories"; }')
        box = ui.page.locator('#details-edit-host .de-leave')
        expect(box).to_be_visible()
        self.assertEqual(ui.page.evaluate('() => location.hash'), '')  # the address went back: nothing has changed yet
        box.locator('[data-act="keep"]').click()
        expect(self.field(ui, 'notes')).to_have_value(MARK)
        self.assertEqual(self.writes(ui), [])


if __name__ == '__main__':
    unittest.main(verbosity=1)
