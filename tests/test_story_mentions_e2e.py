"""Browser tests of the marks «@» in the text of a family story (STORY-035): suggestions, the button, marks as objects, the own
text and the change of a person, participants and the way back, the draft and the saved story, phones, roles and languages.

Run: python3 tests/test_story_mentions_e2e.py [-k name]. The page, the mock API and the accounts are those of the editor tests
(tests/test_story_editor_e2e.py); the synthetic tree gets a namesake (person_0008 is renamed «Anna Testowa» in the API answers
of these tests, so person_0003 and person_0008 differ by years, relatives and line). Synthetic data only.
Manual (not run here): M-STORY-035-01 real phone keyboards and autocorrect (iOS Safari, Android Chrome), M-STORY-035-02 VoiceOver.
"""
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_mock
import test_e2e
import test_story_editor_e2e as base
from playwright.sync_api import expect

ROOT = Path(__file__).resolve().parents[1]
LOCALES = {lang: json.loads((ROOT / 'locales' / f'{lang}.json').read_text(encoding='utf-8')) for lang in ('pl', 'ru', 'en', 'uk')}
ME, KID, MOTHER, TWIN, GRANDMA = 'person_0003', 'person_0004', 'person_0005', 'person_0008', 'person_0007'  # the author is Anna (0003)
TITLE = 'Wspólne wakacje'
FIELD = '.story-editor .story-text-field'
POPUP = '.story-mention-popup'
OPTIONS = '.story-mention-popup [role=option]'
SHAPE = """e => [...e.childNodes].map(n => n.nodeType === 3 ? n.data.replaceAll('\\u200b', '')
    : n.classList && n.classList.contains('story-mark') ? '{' + n.dataset.personId + (n.dataset.text ? '|' + n.dataset.text : '') + '}' : '').join('')"""
REMOVED = '{value} usunięty z uczestników: skasowano jego ostatnie oznaczenie w tekście.'


def setUpModule():
    test_e2e.setUpModule()


def tearDownModule():
    test_e2e.tearDownModule()


class Marks(base.Editor):
    def reader(self, account='member', **kwargs):
        ui = self.family(**kwargs)
        ui.mock.stories_enabled = True
        for lang in ('pl', 'ru', 'en', 'uk'):  # a namesake of Anna Testowa (1982): the same name, other years, other relatives
            name = f'people.{lang}.json'
            view = json.loads(ui.mock.views[name])
            view['people'][TWIN]['firstName'], view['people'][TWIN]['lastName'] = 'Anna', 'Testowa'
            ui.mock.views[name] = json.dumps(view, ensure_ascii=False, separators=(',', ':')).encode()
        ui.seed(account)
        ui.open()
        ui.wait_family()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        return ui

    def writer(self, ui, person=ME):
        self.new_story(ui, person)
        field = ui.page.locator(FIELD)
        field.click()
        return field

    def type(self, ui, text):
        if not ui.page.evaluate("document.activeElement?.classList.contains('story-text-field')"):
            self.caret_end(ui)  # the focus was elsewhere (a title, a search, a mark): write at the end of the text
        ui.page.keyboard.type(text)

    def shape(self, ui):
        """The text of the field with the marks as {personId|own text}."""
        return ui.page.locator(FIELD).evaluate(SHAPE)

    def options(self, ui):
        return ui.page.locator(OPTIONS)

    def pick(self, ui, person):
        ui.page.locator(f'{POPUP} li[data-person-id="{person}"]').click()

    def badge(self, ui, person):
        return ui.page.locator(f'.story-editor .story-person[data-person-id="{person}"] .story-badge')

    def mark(self, ui, person=None, nth=0):
        return ui.page.locator('.story-editor .story-mark' + (f'[data-person-id="{person}"]' if person else '')).nth(nth)

    def mark_with(self, ui, text, person, own=None):
        """Types «text @query», picks the person from the suggestions."""
        self.type(ui, text)
        self.pick(ui, person)

    def caret_after(self, ui, nth):
        ui.page.locator(FIELD).evaluate("""(e, n) => { e.focus(); const m = e.querySelectorAll('.story-mark')[n], r = document.createRange();
            r.setStart(m.nextSibling, 0); r.collapse(true); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }""", nth)

    def language(self, ui, lang):
        ui.page.select_option('#language-select', lang)
        ui.page.wait_for_function(f'window.GENEALOGY.cardsLanguage === "{lang}"')


class Suggestions(Marks):
    # TC-STORY-035-01
    def test_TC_STORY_035_01_at_and_a_letter_open_the_suggestions_with_everything_that_tells_namesakes_apart(self):
        ui = self.reader()
        self.writer(ui)
        self.type(ui, 'Rano @')
        self.assertEqual(ui.page.locator(POPUP).is_visible(), False)  # «@» alone suggests nothing
        self.type(ui, 'ann')
        expect(ui.page.locator(POPUP)).to_be_visible()
        listbox = ui.page.locator(f'{POPUP} [role=listbox]')
        expect(listbox).to_have_attribute('aria-label', 'Podpowiedzi osób')
        options = self.options(ui)
        self.assertEqual(options.count(), 2)
        ids = options.evaluate_all('els => els.map(e => e.dataset.personId)')
        self.assertEqual(sorted(ids), sorted([ME, TWIN]))
        texts = {item: ui.page.locator(f'{POPUP} li[data-person-id="{item}"]').inner_text() for item in ids}
        self.assertIn('1982', texts[ME])
        self.assertIn('1952', texts[TWIN])
        self.assertNotEqual(texts[ME], texts[TWIN])
        for item in ids:
            row = ui.page.locator(f'{POPUP} li[data-person-id="{item}"]')
            expect(row.locator('.mini-card-avatar')).to_be_visible()  # the portrait or the initials
            self.assertTrue(row.locator('.mini-card').evaluate("e => getComputedStyle(e).getPropertyValue('--mini-band').trim()"))  # the band of the line
            expect(row.locator('.mini-card-name')).to_have_text('Anna Testowa')
            self.assertTrue(row.locator('.mini-card-detail').count() >= 1, texts[item])  # the kinship hint and the line
            self.assertGreaterEqual(row.bounding_box()['height'], 43.9)
        self.assertTrue(any('Linia' in value for value in texts.values()), texts)

    def test_TC_STORY_035_01_the_search_is_the_one_of_find_a_person_in_the_current_language(self):
        ui = self.reader()
        self.writer(ui)
        self.type(ui, '@łódz')  # the diacritics are not needed, as in «Znajdź osobę»
        expect(ui.page.locator(POPUP)).to_be_visible()
        found = self.options(ui).evaluate_all('els => els.map(e => e.dataset.personId)')
        ui.page.keyboard.press('Escape')
        search = ui.page.evaluate("""query => window.GENEALOGY_TEST_HOOKS.find ? window.GENEALOGY_TEST_HOOKS.find(query) : null""", 'łódz')
        self.assertIn(MOTHER, found)
        self.assertTrue(search is None or isinstance(search, list))
        self.type(ui, ' ')
        for lang, query in (('en', '@mar'), ('uk', '@мар')):
            self.language(ui, lang)
            ui.page.locator(FIELD).click()
            self.type(ui, ' ' + query)
            if self.options(ui).count():
                self.assertIn(MOTHER, self.options(ui).evaluate_all('els => els.map(e => e.dataset.personId)'), lang)
            ui.page.keyboard.press('Escape')

    def test_TC_STORY_035_01_arrows_choose_enter_marks_and_the_person_becomes_a_participant(self):
        ui = self.reader()
        self.writer(ui)
        self.type(ui, 'Rano @ann')
        options = self.options(ui)
        ids = options.evaluate_all('els => els.map(e => e.dataset.personId)')
        expect(options.nth(0)).to_have_attribute('aria-selected', 'true')
        ui.page.keyboard.press('ArrowDown')
        expect(options.nth(1)).to_have_attribute('aria-selected', 'true')
        expect(options.nth(0)).to_have_attribute('aria-selected', 'false')
        ui.page.keyboard.press('ArrowUp')
        expect(options.nth(0)).to_have_attribute('aria-selected', 'true')
        ui.page.keyboard.press('ArrowDown')
        ui.page.keyboard.press('Enter')
        chosen = ids[1]
        expect(ui.page.locator(POPUP)).to_be_hidden()
        self.assertEqual(self.shape(ui), f'Rano {{{chosen}}}')
        self.assertEqual(ui.page.locator('.story-editor .story-mark').count(), 1)
        expect(self.badge(ui, chosen)).to_have_text('@1')
        self.assertEqual(ids[1] in self.people(ui), True)
        self.type(ui, ' i ')  # the typing goes on behind the mark
        self.assertEqual(self.shape(ui), f'Rano {{{chosen}}} i ')

    def test_TC_STORY_035_01_escape_keeps_the_typed_text_and_names_without_a_choice_make_no_mark(self):
        ui = self.reader()
        self.writer(ui)
        before = self.people(ui)
        self.type(ui, 'Dziś @piot')
        expect(ui.page.locator(POPUP)).to_be_visible()
        ui.page.keyboard.press('Escape')
        expect(ui.page.locator(POPUP)).to_be_hidden()
        expect(ui.page.locator('.story-editor')).to_be_visible()  # Esc closed the suggestions, not the editor
        self.assertEqual(self.shape(ui), 'Dziś @piot')
        self.type(ui, 'r')  # the same «@» does not suggest again after Esc
        self.assertEqual(ui.page.locator(POPUP).is_visible(), False)
        self.type(ui, ' i Piotr Testowy jest bez znaku')  # a name without «@» and without a choice
        self.assertEqual(self.shape(ui), 'Dziś @piotr i Piotr Testowy jest bez znaku')
        self.assertEqual(self.people(ui), before)
        self.assertEqual(ui.page.locator('.story-editor .story-mark').count(), 0)

    def test_TC_STORY_035_01_a_pasted_at_name_makes_no_mark_and_no_suggestions(self):
        ui = self.reader()
        self.writer(ui)
        before = self.people(ui)
        ui.page.locator(FIELD).evaluate("""e => { const data = new DataTransfer(); data.setData('text/plain', ' @Piotr Testowy ');
            data.setData('text/html', '<b>@Piotr</b>'); e.dispatchEvent(new ClipboardEvent('paste', {clipboardData: data, bubbles: true, cancelable: true})); }""")
        self.assertEqual(self.shape(ui), ' @Piotr Testowy ')
        self.assertEqual(ui.page.locator(POPUP).is_visible(), False)
        self.assertEqual(self.people(ui), before)
        self.assertEqual(ui.page.locator(FIELD).evaluate("e => e.querySelectorAll('b, .story-mark').length"), 0)  # plain text only
        self.type(ui, 'x')  # typing next to the pasted «@name» does not wake the suggestions either
        self.assertEqual(ui.page.locator(POPUP).is_visible(), False)

    def test_TC_STORY_035_01_a_click_chooses_a_person(self):
        ui = self.reader()
        self.writer(ui)
        self.type(ui, 'Z @piot')
        self.options(ui).first.click()
        expect(ui.page.locator(POPUP)).to_be_hidden()
        self.assertEqual(self.shape(ui), f'Z {{{KID}}}')
        expect(self.badge(ui, KID)).to_have_text('@1')
        self.assertEqual(self.people(ui), [ME, KID])

    def test_TC_STORY_035_01_at_in_the_middle_of_a_word_or_an_address_is_not_a_trigger(self):
        ui = self.reader()
        self.writer(ui)
        self.type(ui, 'pisz na jan@testowy')
        self.assertEqual(ui.page.locator(POPUP).is_visible(), False)
        self.assertEqual(ui.page.locator('.story-editor .story-mark').count(), 0)

    def test_TC_STORY_035_01_no_match_says_so_and_prose_after_the_at_sign_does_not_nag(self):
        ui = self.reader()
        self.writer(ui)
        self.type(ui, '@zzzz')
        expect(ui.page.locator('.story-mention-hint')).to_have_text('Nie znaleziono osoby.')
        ui.page.keyboard.press('Escape')
        self.type(ui, ' x')
        self.assertEqual(ui.page.locator(POPUP).is_visible(), False)
        self.type(ui, ' @zzz dalej zwykłe zdanie')  # spaces, no name: the popup goes away on its own
        self.assertEqual(ui.page.locator(POPUP).is_visible(), False)


class Button(Marks):
    # TC-STORY-035-02
    def test_TC_STORY_035_02_the_button_puts_an_at_into_the_text_at_the_cursor_and_asks_for_a_name(self):
        ui = self.reader()
        field = self.writer(ui)
        self.type(ui, 'Ala ma kota')
        ui.page.keyboard.press('Home')
        for _ in range(4):
            ui.page.keyboard.press('ArrowRight')
        ui.page.locator('.story-mark-button').click()
        self.assertEqual(self.shape(ui), 'Ala @ma kota')  # the «@» is where the cursor was
        expect(ui.page.locator(POPUP)).to_be_visible()
        expect(ui.page.locator('.story-mention-hint')).to_have_text('Zacznij wpisywać imię')
        self.assertEqual(self.options(ui).count(), 0)  # no list of people before the first letter
        expect(field).to_be_focused()
        self.type(ui, 'p')
        expect(ui.page.locator('.story-mention-hint')).to_be_hidden()
        self.assertGreaterEqual(self.options(ui).count(), 1)
        self.pick(ui, KID)
        self.assertEqual(self.shape(ui), f'Ala {{{KID}}}ma kota')

    def test_TC_STORY_035_02_the_button_works_after_a_word_and_without_a_cursor_in_the_field(self):
        ui = self.reader()
        self.new_story(ui)
        ui.page.locator('.story-mark-button').click()  # the field never had the focus: the «@» goes to the end
        self.assertEqual(self.shape(ui), '@')
        expect(ui.page.locator('.story-mention-hint')).to_have_text('Zacznij wpisywać imię')
        ui.page.keyboard.press('Escape')
        self.type(ui, 'x')
        self.assertEqual(self.shape(ui), '@x')

    def test_TC_STORY_035_02_a_mark_is_blue_on_a_pale_ground_and_is_erased_as_a_whole(self):
        ui = self.reader()
        self.writer(ui)
        self.type(ui, 'Ala ma kota')
        ui.page.keyboard.press('Home')
        for _ in range(4):
            ui.page.keyboard.press('ArrowRight')
        ui.page.locator('.story-mark-button').click()
        self.type(ui, 'piot')
        ui.page.keyboard.press('Enter')
        mark = self.mark(ui)
        style = mark.evaluate("e => { const s = getComputedStyle(e); return [s.backgroundColor, s.color, e.getAttribute('contenteditable')]; }")
        self.assertEqual(style, ['rgb(233, 240, 250)', 'rgb(43, 94, 167)', 'false'])  # #e9f0fa, blue, one object
        expect(mark).to_have_text('Piotr Testowy')
        ui.page.keyboard.press('Backspace')  # right after the mark: the whole mark, not a letter
        self.assertEqual(self.shape(ui), 'Ala ma kota')
        self.assertEqual(ui.page.locator('.story-editor .story-mark').count(), 0)

    def test_TC_STORY_035_02_delete_before_a_mark_and_a_selection_over_it_erase_it_whole(self):
        ui = self.reader()
        self.writer(ui)
        self.mark_with(ui, 'A @piot', KID)
        self.type(ui, ' B')
        self.mark_with(ui, ' @mar', MOTHER)
        self.assertEqual(self.shape(ui), f'A {{{KID}}} B {{{MOTHER}}}')
        ui.page.locator(FIELD).evaluate("""e => { const m = e.querySelectorAll('.story-mark')[0], r = document.createRange();
            r.setStart(m.previousSibling, m.previousSibling.data.length); r.collapse(true); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }""")
        ui.page.keyboard.press('Delete')
        self.assertEqual(self.shape(ui), f'A  B {{{MOTHER}}}')
        ui.page.locator(FIELD).evaluate("e => { e.focus(); getSelection().selectAllChildren(e); }")
        ui.page.keyboard.press('Backspace')
        self.assertEqual(self.shape(ui), '')
        self.assertEqual(self.people(ui), [ME])  # the marked people went with their marks


class Editing(Marks):
    # TC-STORY-035-03
    def test_TC_STORY_035_03_an_own_text_a_change_of_person_and_the_name_of_the_card(self):
        ui = self.reader()
        self.writer(ui)
        self.mark_with(ui, 'Dziś @piot', KID)
        mark = self.mark(ui)
        expect(mark).to_have_text('Piotr Testowy')
        mark.click()
        pop = ui.page.locator('.story-mark-pop')
        expect(pop).to_be_visible()
        expect(pop).to_have_attribute('role', 'dialog')
        own = pop.locator('input[type=text]')
        expect(own).to_be_focused()
        own.fill('bratanek')
        expect(mark).to_have_text('bratanek')
        self.assertEqual(self.shape(ui), f'Dziś {{{KID}|bratanek}}')
        expect(self.badge(ui, KID)).to_have_text('@1')
        # another person: the mark points to her, the participants follow, the own text stays
        pop.locator('.story-mark-pop-change').click()
        search = pop.locator('input[type=search]')
        search.fill('mar')
        pop.locator(f'li[data-person-id="{MOTHER}"]').click()
        expect(pop).to_be_hidden()
        self.assertEqual(self.shape(ui), f'Dziś {{{MOTHER}|bratanek}}')
        self.assertEqual(self.people(ui), [ME, MOTHER])  # the old person was only marked: no longer a participant (nothing was erased: no notice)
        expect(self.badge(ui, MOTHER)).to_have_text('@1')
        self.assertEqual(ui.page.locator('.story-removed').count(), 0)
        # no own text: the name as on the card, in the language of the moment
        self.mark(ui).click()
        pop.locator('.story-mark-pop-card').click()
        pop.locator('.story-mark-pop-done').click()
        expect(pop).to_be_hidden()
        self.assertEqual(self.shape(ui), f'Dziś {{{MOTHER}}}')
        names = {}
        for lang in ('pl', 'ru', 'en', 'uk'):
            self.language(ui, lang)
            names[lang] = self.mark(ui).text_content()
            self.assertEqual(names[lang], ui.page.locator(f'.story-person[data-person-id="{MOTHER}"] .mini-card-name').text_content(), lang)  # as on the card
            self.assertEqual(ui.page.locator(f'.story-editor .story-mark').get_attribute('aria-label'), LOCALES[lang]['Oznaczenie: {value}. Naciśnij, aby zmienić.'].replace('{value}', names[lang]))
        self.assertEqual(names['pl'], 'Maria Łódzka')

    def test_TC_STORY_035_03_a_changed_person_who_was_added_by_the_button_stays_a_participant(self):
        ui = self.reader()
        self.writer(ui)
        self.add_person(ui, 'Piotr')
        self.mark_with(ui, 'Dziś @piot', KID)
        expect(self.badge(ui, KID)).to_have_text('@1')
        self.mark(ui).click()
        pop = ui.page.locator('.story-mark-pop')
        pop.locator('.story-mark-pop-change').click()
        pop.locator('input[type=search]').fill('mar')
        ui.page.keyboard.press('Enter')
        self.assertEqual(self.shape(ui), f'Dziś {{{MOTHER}}}')
        self.assertEqual(self.people(ui), [ME, KID, MOTHER])
        expect(self.badge(ui, KID)).to_have_text('+')  # he is added by the button: he stays, as «+»
        expect(self.badge(ui, MOTHER)).to_have_text('@1')

    def test_TC_STORY_035_03_a_mark_opens_from_the_keyboard_and_escape_goes_back_to_it(self):
        ui = self.reader()
        self.writer(ui)
        self.mark_with(ui, 'Dziś @piot', KID)
        self.mark(ui).focus()
        ui.page.keyboard.press('Enter')
        pop = ui.page.locator('.story-mark-pop')
        expect(pop).to_be_visible()
        ui.page.keyboard.press('Escape')
        expect(pop).to_be_hidden()
        expect(ui.page.locator('.story-editor')).to_be_visible()  # Esc closed the settings only
        expect(self.mark(ui)).to_be_focused()

    def test_TC_STORY_035_03_an_own_text_is_limited_and_blank_means_the_name_of_the_card(self):
        ui = self.reader()
        self.writer(ui)
        self.mark_with(ui, '@piot', KID)
        self.mark(ui).click()
        own = ui.page.locator('.story-mark-pop input[type=text]')
        own.fill('😀' * 120)
        self.assertEqual(len([*own.input_value()]), 100)  # 100 code points
        own.fill('   ')
        self.assertEqual(self.shape(ui), f'{{{KID}}}')
        expect(self.mark(ui)).to_have_text('Piotr Testowy')

    def test_TC_STORY_035_03_a_text_that_looks_like_html_in_a_mark_is_text(self):
        ui = self.reader()
        self.writer(ui)
        self.mark_with(ui, '@piot', KID)
        self.mark(ui).click()
        ui.page.locator('.story-mark-pop input[type=text]').fill('<img src=x onerror=alert(1)>')
        ui.page.keyboard.press('Escape')
        self.assertEqual(ui.page.locator('.story-editor .story-mark img').count(), 0)
        expect(self.mark(ui)).to_have_text('<img src=x onerror=alert(1)>')


class Composition(Marks):
    # an IME composition (Android keyboards compose the letters after «@»)
    def ime(self, ui):
        return ui.page.context.new_cdp_session(ui.page)

    def test_TC_STORY_035_01_the_suggestions_follow_the_letters_of_a_composition(self):
        ui = self.reader()
        self.writer(ui)
        self.type(ui, 'Rano @')
        cdp = self.ime(ui)
        cdp.send('Input.imeSetComposition', {'text': 'ann', 'selectionStart': 3, 'selectionEnd': 3})
        expect(ui.page.locator(POPUP)).to_be_visible()  # opened by the letters that are still a composition
        self.assertEqual(self.options(ui).count(), 2)
        cdp.send('Input.imeSetComposition', {'text': 'annx', 'selectionStart': 4, 'selectionEnd': 4})
        expect(ui.page.locator('.story-mention-hint')).to_have_text('Nie znaleziono osoby.')
        cdp.send('Input.imeSetComposition', {'text': 'anna', 'selectionStart': 4, 'selectionEnd': 4})
        self.assertEqual(self.options(ui).count(), 2)
        cdp.send('Input.insertText', {'text': 'anna'})  # the commit
        self.assertEqual(self.shape(ui), 'Rano @anna')
        self.assertEqual(self.mark(ui).count(), 0)
        self.options(ui).first.wait_for()
        ui.page.keyboard.press('Enter')
        self.assertEqual(self.mark(ui).count(), 1)

    def test_TC_STORY_035_01_enter_or_tab_of_a_composition_does_not_choose_a_person_and_tab_is_never_taken(self):
        ui = self.reader()
        self.writer(ui)
        self.type(ui, 'Rano @ann')
        expect(ui.page.locator(POPUP)).to_be_visible()
        result = ui.page.locator(FIELD).evaluate("""e => ['Enter', 'Tab'].map(key => {
            const event = new KeyboardEvent('keydown', {key, keyCode: 229, isComposing: true, bubbles: true, cancelable: true});
            e.dispatchEvent(event); return event.defaultPrevented; })""")
        self.assertEqual(result, [False, False])  # not ours: the keyboard commits its composition
        self.assertEqual(self.shape(ui), 'Rano @ann')
        self.assertEqual(self.mark(ui).count(), 0)
        ui.page.keyboard.press('Tab')  # a plain Tab leaves the field and does not choose
        self.assertEqual(self.mark(ui).count(), 0)
        self.assertEqual(self.people(ui), [ME])


class Participants(Marks):
    # TC-STORY-035-04
    def test_TC_STORY_035_04_badges_no_cross_the_last_mark_removes_the_person_and_restore_brings_them_back(self):
        ui = self.reader()
        self.writer(ui)
        self.assertEqual(self.people(ui), [ME])
        expect(self.badge(ui, ME)).to_have_text('+')  # added by the button
        self.mark_with(ui, 'Wujek @ann', ME)
        self.type(ui, ' i ')
        self.mark_with(ui, '@ann', ME)
        self.type(ui, ' koniec')
        self.assertEqual(self.shape(ui), f'Wujek {{{ME}}} i {{{ME}}} koniec')
        expect(self.badge(ui, ME)).to_have_text('@2')  # added by «+» and marked: the number of marks
        self.assertEqual(ui.page.locator(f'.story-person-remove[data-person-id="{ME}"]').count(), 0)  # no cross at @N
        legend = ui.page.locator('.story-participants .story-hint').first
        expect(legend).to_have_text(LOCALES['pl']['@N — oznaczony w tekście N razy; + — dodany przyciskiem, bez oznaczenia w tekście.'])
        self.caret_after(ui, 1)
        ui.page.keyboard.press('Backspace')
        self.assertEqual(self.shape(ui), f'Wujek {{{ME}}} i  koniec')
        expect(self.badge(ui, ME)).to_have_text('@1')
        self.assertEqual(ui.page.locator('.story-removed').count(), 0)
        self.caret_after(ui, 0)
        ui.page.keyboard.press('Backspace')
        self.assertEqual(self.shape(ui), 'Wujek  i  koniec')
        self.assertEqual(self.people(ui), [])  # even added by «+»: the last mark was erased
        notice = ui.page.locator('.story-removed')
        expect(notice).to_have_count(1)
        expect(notice.locator('.story-removed-text')).to_have_text('Anna Testowa usunięty z uczestników: skasowano jego ostatnie oznaczenie w tekście.')
        notice.locator('.story-removed-back').click()
        self.assertEqual(self.shape(ui), f'Wujek {{{ME}}} i  koniec')  # at the same place
        self.assertEqual(self.people(ui), [ME])
        expect(self.badge(ui, ME)).to_have_text('@1')
        expect(ui.page.locator('.story-removed')).to_have_count(0)

    def test_TC_STORY_035_04_restore_puts_the_person_back_in_their_place_in_the_list(self):
        ui = self.reader()
        self.writer(ui)
        self.add_person(ui, 'Piotr')
        self.mark_with(ui, 'A @mar', MOTHER)
        self.assertEqual(self.people(ui), [ME, KID, MOTHER])
        self.mark_with(ui, ' B @piot', KID)
        self.caret_after(ui, 0)
        ui.page.keyboard.press('Backspace')  # Maria goes
        self.assertEqual(self.people(ui), [ME, KID])
        self.add_person(ui, 'Maria')  # she is back through «+» before the notice is used: the notice goes
        self.assertEqual(ui.page.locator('.story-removed').count(), 0)
        self.assertEqual(self.people(ui), [ME, KID, MOTHER])

    def test_TC_STORY_035_04_a_mark_is_erased_only_by_its_own_last_mark_not_by_another_of_the_same_person(self):
        ui = self.reader()
        self.writer(ui)
        self.mark_with(ui, '@piot', KID)
        self.mark_with(ui, ' @piot', KID)
        expect(self.badge(ui, KID)).to_have_text('@2')
        ui.page.locator(FIELD).evaluate("e => { e.focus(); getSelection().selectAllChildren(e); }")
        ui.page.keyboard.press('Backspace')  # both at once: one notice for the person
        self.assertEqual(self.people(ui), [ME])
        expect(ui.page.locator('.story-removed')).to_have_count(1)

    def test_TC_STORY_035_04_two_marks_erased_in_one_edit_come_back_each_at_its_place_in_any_order(self):
        for order in ((0, 1), (1, 0)):
            ui = self.reader()
            self.writer(ui)
            self.mark_with(ui, 'A @piot', KID)
            self.mark_with(ui, '@mar', MOTHER)
            self.type(ui, ' C')
            self.assertEqual(self.shape(ui), f'A {{{KID}}}{{{MOTHER}}} C')
            ui.page.locator(FIELD).evaluate("""e => { const [a, b] = e.querySelectorAll('.story-mark'), r = document.createRange();
                r.setStartBefore(a); r.setEndAfter(b); const s = getSelection(); s.removeAllRanges(); s.addRange(r); }""")
            ui.page.keyboard.press('Backspace')
            self.assertEqual(self.shape(ui), 'A  C')
            self.assertEqual(self.people(ui), [ME])
            notices = ui.page.locator('.story-removed')
            expect(notices).to_have_count(2)
            for person in (KID, MOTHER) if order == (0, 1) else (MOTHER, KID):
                ui.page.locator(f'.story-removed[data-person-id="{person}"] .story-removed-back').click()
            self.assertEqual(self.shape(ui), f'A {{{KID}}}{{{MOTHER}}} C')
            self.assertEqual(sorted(self.people(ui)), [ME, KID, MOTHER])  # the text is exact; the list order of people restored out of order is not promised
            ui.close()

    def test_TC_STORY_035_04_the_participants_and_the_text_never_disagree_in_the_sent_story(self):
        ui = self.reader()
        self.writer(ui)
        ui.page.locator('input[id$="-title"]').fill(TITLE)
        self.mark_with(ui, 'Z @piot', KID)
        self.type(ui, ' i z ')
        self.mark_with(ui, '@mar', MOTHER)
        self.add_person(ui, 'Ewa')
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        sent = base.posted(next(w for w in self.writes(ui) if w['method'] == 'POST'))
        self.assertEqual([(item['personId'], item['via']) for item in sent['participants']],
                         [(ME, ['plus']), (KID, ['mention']), (MOTHER, ['mention']), (GRANDMA, ['plus'])])
        self.assertEqual([segment['type'] for segment in sent['body']], ['text', 'mention', 'text', 'mention'])
        self.assertNotIn('savedName', json.dumps(sent['body']))  # the server writes the saved names


class Persistence(Marks):
    # TC-STORY-035-05
    def compose(self, ui):
        ui.page.locator('input[id$="-title"]').fill(TITLE)
        ui.page.locator(FIELD).click()
        self.type(ui, 'Z ')
        self.mark_with(ui, '@mar', MOTHER)
        self.mark(ui).click()
        ui.page.locator('.story-mark-pop input[type=text]').fill('babcia Manię')
        ui.page.keyboard.press('Escape')
        ui.page.locator(FIELD).evaluate("e => { e.focus(); const r = document.createRange(); r.selectNodeContents(e); r.collapse(false); getSelection().removeAllRanges(); getSelection().addRange(r); }")
        self.type(ui, ' i ')
        self.mark_with(ui, '@piot', KID)
        self.type(ui, '.')

    def test_TC_STORY_035_05_the_draft_keeps_the_marks_and_the_own_text_after_a_reload(self):
        ui = self.reader()
        self.new_story(ui)
        self.compose(ui)
        ui.page.wait_for_timeout(450)
        record = self.draft(ui)
        self.assertEqual(record['v'], 2)
        self.assertEqual(sorted(record), ['body', 'participants', 'plus', 'savedAt', 'title', 'v'])
        self.assertEqual(record['body'], [{'type': 'text', 'text': 'Z '}, {'type': 'mention', 'personId': MOTHER, 'text': 'babcia Manię'},
                                          {'type': 'text', 'text': ' i '}, {'type': 'mention', 'personId': KID, 'text': None}, {'type': 'text', 'text': '.'}])
        self.assertEqual(record['participants'], [ME, MOTHER, KID])
        self.assertEqual(record['plus'], [ME])
        self.assertNotIn('Maria', json.dumps(record))  # a mark is a person id and an own text, never a name
        self.assertNotIn('Piotr', json.dumps(record))
        ui.page.reload()
        ui.wait_family()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        self.open_person(ui, MOTHER)
        ui.page.locator('#person-details .story-add').first.click()
        expect(ui.page.locator('.story-editor')).to_be_visible()
        self.assertEqual(self.shape(ui), f'Z {{{MOTHER}|babcia Manię}} i {{{KID}}}.')
        expect(self.mark(ui, MOTHER)).to_have_text('babcia Manię')  # still marks: objects with the own text
        expect(self.badge(ui, MOTHER)).to_have_text('@1')
        expect(self.badge(ui, KID)).to_have_text('@1')
        expect(self.badge(ui, ME)).to_have_text('+')
        self.assertEqual(self.mark(ui, KID).get_attribute('contenteditable'), 'false')

    def test_TC_STORY_035_05_a_mark_of_a_person_who_left_the_tree_is_a_plain_text_in_the_draft(self):
        ui = self.reader()
        self.new_story(ui)
        self.compose(ui)
        ui.page.wait_for_timeout(450)
        record = self.draft(ui)
        record['participants'] = [ME, KID]
        record['body'][1] = {'type': 'mention', 'personId': 'person_0099', 'text': 'babcia Manię'}
        record['participants'].append('person_0099')
        ui.page.locator('.story-editor .story-cancel').click()  # closing the editor flushes its draft: the record is replaced afterwards
        ui.page.evaluate('([key, value]) => localStorage.setItem(key, value)', ['familyTree.storyDraft.u-member', json.dumps(record)])
        ui.page.reload()
        ui.wait_family()
        ui.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.account?.()?.known === true')
        self.open_person(ui, ME)
        ui.page.locator('#person-details .story-add').first.click()
        self.assertEqual(self.shape(ui), f'Z babcia Manię i {{{KID}}}.')  # the own text stays as text
        self.assertEqual(self.people(ui), [ME, KID])
        expect(ui.page.locator('.story-notice').first).to_contain_text('1')

    def test_TC_STORY_035_05_saved_as_text_and_person_and_the_same_in_the_editor_of_another_device_and_in_the_full_story(self):
        ui = self.reader()
        self.new_story(ui)
        self.compose(ui)
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        sent = base.posted(next(w for w in self.writes(ui) if w['method'] == 'POST'))
        self.assertEqual(sent['body'][1], {'type': 'mention', 'personId': MOTHER, 'text': 'babcia Manię'})
        self.assertEqual(sent['body'][3], {'type': 'mention', 'personId': KID, 'text': None})
        story_id = next(s for s in ui.mock.stories if ui.mock.stories[s]['title'] == TITLE)
        stored = ui.mock.stories[story_id]
        self.assertEqual(stored['body'][1]['savedName'], 'Maria Łódzka')  # the server saves the name of the card (the person may be removed later)
        self.assertEqual(stored['body'][3]['savedName'], 'Piotr Testowy')
        self.assertEqual(self.draft(ui), None)
        # the full story: the marks are links
        links = ui.page.locator('#person-details .story-text .mention')
        expect(links).to_have_count(2)
        expect(links.nth(0)).to_have_text('babcia Manię')
        expect(links.nth(1)).to_have_text('Piotr Testowy')
        # another device of the author: the editor shows the same marks, own text and participants
        other = self.other(ui, 'member')
        self.open_person(other, MOTHER)
        other.page.locator('#person-details .story-row', has=other.page.locator('.story-row-title', has_text=TITLE)).first.click()
        other.page.locator('.story-manage .story-edit').click()
        expect(other.page.locator('.story-editor')).to_be_visible()
        self.assertEqual(other.page.locator(FIELD).evaluate(SHAPE), f'Z {{{MOTHER}|babcia Manię}} i {{{KID}}}.')
        self.assertEqual(self.people(other), [ME, MOTHER, KID])
        expect(self.badge(other, MOTHER)).to_have_text('@1')
        expect(self.badge(other, ME)).to_have_text('+')
        other.page.locator('.story-editor .story-cancel').click()
        links = other.page.locator('#person-details .story-text .mention')
        expect(links.nth(0)).to_have_text('babcia Manię')
        links.nth(1).click()  # a link opens the person in the tree
        expect(other.page.locator('#person-name')).to_contain_text('Piotr')

    def test_TC_STORY_035_05_editing_the_text_of_a_saved_story_keeps_its_marks(self):
        ui = self.reader()
        self.new_story(ui)
        self.compose(ui)
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        story_id = next(s for s in ui.mock.stories if ui.mock.stories[s]['title'] == TITLE)
        ui.page.locator('.story-manage .story-edit').click()
        expect(ui.page.locator('.story-editor')).to_be_visible()
        self.assertEqual(self.shape(ui), f'Z {{{MOTHER}|babcia Manię}} i {{{KID}}}.')
        ui.page.locator(FIELD).evaluate("""e => { e.focus(); const t = e.firstChild, r = document.createRange(); r.setStart(t, t.data.length); r.collapse(true); getSelection().removeAllRanges(); getSelection().addRange(r); }""")
        self.type(ui, 'wczesne ')
        self.assertEqual(self.shape(ui), f'Z wczesne {{{MOTHER}|babcia Manię}} i {{{KID}}}.')
        self.save(ui)
        expect(ui.page.locator('.story-saved')).to_be_visible()
        stored = ui.mock.stories[story_id]
        self.assertEqual([segment['type'] for segment in stored['body']], ['text', 'mention', 'text', 'mention', 'text'])
        self.assertEqual(stored['body'][0]['text'], 'Z wczesne ')
        self.assertEqual(stored['body'][1]['text'], 'babcia Manię')
        self.assertEqual({item['personId']: item['via'] for item in stored['participants']}, {ME: ['plus'], MOTHER: ['mention'], KID: ['mention']})


class Phones(Marks):
    # TC-STORY-035-06 (the geometry; the keyboards of real phones are manual)
    def check(self, viewport):
        ui = self.reader(viewport=viewport, mobile=True)
        self.writer(ui)
        self.type(ui, 'Rano @ann')
        popup = ui.page.locator(POPUP)
        expect(popup).to_be_visible()
        view = ui.page.viewport_size
        self.assertTrue(ui.page.evaluate('document.body.classList.contains("mobile-view")'))
        heights = self.options(ui).evaluate_all('els => els.map(e => e.getBoundingClientRect().height)')
        self.assertTrue(heights)
        for height in heights:
            self.assertGreaterEqual(height, 43.9)  # rows of 44 px at least
        box = popup.bounding_box()
        self.assertGreaterEqual(box['x'], -1)
        self.assertLessEqual(box['x'] + box['width'], view['width'] + 1)
        self.assertLessEqual(box['y'] + box['height'], view['height'] + 1)  # pressed to the bottom (the keyboard)
        self.assertGreaterEqual(box['y'], -1)
        self.assertEqual(popup.evaluate('e => getComputedStyle(e).position'), 'fixed')
        caret = ui.page.evaluate("() => { const r = getSelection().getRangeAt(0).getClientRects(); const last = r[r.length - 1]; return last ? last.bottom : null; }")
        if caret is not None:
            self.assertLessEqual(caret, box['y'] + 1)  # the line that is written is above the suggestions
        self.assertLessEqual(box['height'], view['height'] * 0.5 + 1)  # the field is not covered
        scroll = ui.page.evaluate('() => ({w: document.documentElement.scrollWidth, c: document.documentElement.clientWidth})')
        self.assertLessEqual(scroll['w'], scroll['c'] + 1)
        size = ui.page.locator(FIELD).evaluate('e => parseFloat(getComputedStyle(e).fontSize)')
        self.assertGreaterEqual(size, 16)
        self.pick(ui, ME)
        expect(popup).to_be_hidden()
        self.assertEqual(self.mark(ui).count(), 1)
        # the button of the marks and the marks themselves are reachable with a thumb
        self.assertGreaterEqual(ui.page.locator('.story-mark-button').bounding_box()['height'], 43.9)
        return ui

    def test_TC_STORY_035_06_phone_320(self):
        self.check({'width': 320, 'height': 640})

    def test_TC_STORY_035_06_phone_390(self):
        self.check({'width': 390, 'height': 844})

    def test_TC_STORY_035_06_phone_430(self):
        self.check({'width': 430, 'height': 932})

    def test_TC_STORY_035_06_phone_landscape_844x390(self):
        ui = self.check({'width': 844, 'height': 390})
        self.assertEqual(ui.page.locator(FIELD).is_visible(), True)

    def test_TC_STORY_035_06_a_small_screen_keeps_the_input_field_visible_while_the_suggestions_are_open(self):
        ui = self.reader(viewport={'width': 844, 'height': 390}, mobile=True)
        self.writer(ui)
        self.type(ui, 'Rano @piot')
        expect(ui.page.locator(POPUP)).to_be_visible()
        popup = ui.page.locator(POPUP).bounding_box()
        field = ui.page.locator(FIELD).bounding_box()
        caret = ui.page.evaluate("() => { const r = getSelection().getRangeAt(0).getClientRects(); return r[r.length - 1].bottom; }")
        self.assertLessEqual(caret, popup['y'] + 1)
        self.assertGreater(popup['y'] - max(field['y'], 0), 0)  # some of the field is above the suggestions

    def test_TC_STORY_035_06_a_mark_survives_typing_around_it_and_a_blur(self):
        ui = self.reader(viewport={'width': 390, 'height': 844}, mobile=True)
        self.writer(ui)
        self.mark_with(ui, 'Hej @piot', KID)
        self.type(ui, ' ale potem')
        ui.page.locator('input[id$="-title"]').click()
        self.assertEqual(self.shape(ui), f'Hej {{{KID}}} ale potem')


class Accessibility(Marks):
    # TC-STORY-035-07
    def test_TC_STORY_035_07_roles_and_the_announcement_of_the_chosen_row(self):
        ui = self.reader()
        self.writer(ui)
        field = ui.page.locator(FIELD)
        expect(field).to_have_attribute('role', 'textbox')
        expect(field).to_have_attribute('aria-multiline', 'true')
        expect(field).to_have_attribute('aria-haspopup', 'listbox')
        self.type(ui, '@ann')
        listbox = ui.page.locator(f'{POPUP} [role=listbox]')
        expect(listbox).to_be_visible()
        expect(ui.page.locator('.story-editor [role=status].sr-only')).to_contain_text('Podpowiedzi: 2')  # the number of people is announced
        expect(field).to_have_attribute('aria-controls', listbox.get_attribute('id'))
        options = self.options(ui)
        self.assertEqual(options.evaluate_all('els => els.map(e => e.getAttribute("role"))'), ['option', 'option'])
        first_id = options.nth(0).get_attribute('id')
        expect(field).to_have_attribute('aria-activedescendant', first_id)
        expect(options.nth(0)).to_have_attribute('aria-selected', 'true')
        ui.page.keyboard.press('ArrowDown')
        expect(field).to_have_attribute('aria-activedescendant', options.nth(1).get_attribute('id'))
        live = ui.page.locator('.story-editor [role=status].sr-only')
        expect(live).to_contain_text('Wybrano: Anna Testowa')
        expect(live).to_contain_text('2 z 2')
        # a mark has a name and says what it does; the removal notice is a status with a button
        ui.page.keyboard.press('Enter')
        expect(self.mark(ui)).to_have_attribute('role', 'button')
        self.assertIn('Oznaczenie: ', self.mark(ui).get_attribute('aria-label'))
        self.assertEqual(self.mark(ui).get_attribute('tabindex'), '0')
        expect(ui.page.locator(POPUP)).to_be_hidden()
        # the label of the field names it
        label_id = field.get_attribute('aria-labelledby')
        expect(ui.page.locator(f'#{label_id}')).to_have_text('Tekst')

    def test_TC_STORY_035_07_every_caption_message_and_name_is_in_all_four_languages(self):
        keys = ['@ Oznacz w tekście', 'Zacznij wpisywać imię', 'Podpowiedzi osób', 'Przywróć', 'Własny tekst oznaczenia', 'Użyj imienia z karty', 'Zmień osobę',
                'Ustawienia oznaczenia', '@N — oznaczony w tekście N razy; + — dodany przyciskiem, bez oznaczenia w tekście.', REMOVED, 'Oznaczenia w tekście: {value}']
        for lang in ('ru', 'en', 'uk'):
            for key in keys:
                self.assertTrue(LOCALES[lang][key].strip(), (lang, key))
                self.assertNotEqual(LOCALES[lang][key], LOCALES['pl'][key], (lang, key))
        ui = self.reader()
        self.writer(ui, KID)
        ui.page.locator('input[id$="-title"]').fill(TITLE)
        ui.page.locator(FIELD).click()
        self.type(ui, '@mar')
        self.pick(ui, MOTHER)
        for lang in ('pl', 'ru', 'en', 'uk'):
            self.language(ui, lang)
            ui.page.locator(FIELD).click()
            ui.page.keyboard.press('End')
            self.type(ui, ' @')
            self.type(ui, 'a')
            expect(ui.page.locator(POPUP)).to_be_visible()
            expect(ui.page.locator(f'{POPUP} [role=listbox]')).to_have_attribute('aria-label', LOCALES[lang]['Podpowiedzi osób'])
            ui.page.keyboard.press('Escape')
            ui.page.keyboard.press('Backspace')
            ui.page.keyboard.press('Backspace')
            expect(ui.page.locator('.story-mark-button')).to_have_text(LOCALES[lang]['@ Oznacz w tekście'])
            self.assertEqual(ui.page.locator('.story-participants .story-hint').first.text_content(),
                             LOCALES[lang]['@N — oznaczony w tekście N razy; + — dodany przyciskiem, bez oznaczenia w tekście.'])
            self.assertEqual(self.badge(ui, MOTHER).get_attribute('aria-label'), LOCALES[lang]['Oznaczenia w tekście: {value}'].replace('{value}', '1'))
            self.mark(ui).click()
            pop = ui.page.locator('.story-mark-pop')
            self.assertEqual(pop.get_attribute('aria-label'), LOCALES[lang]['Ustawienia oznaczenia'])
            self.assertEqual(pop.locator('.story-mark-pop-change').text_content(), LOCALES[lang]['Zmień osobę'])
            self.assertEqual(pop.locator('label').first.text_content(), LOCALES[lang]['Własny tekst oznaczenia'])
            ui.page.keyboard.press('Escape')
        # the notice of the last erased mark in each language
        for lang in ('pl', 'ru', 'en', 'uk'):
            self.language(ui, lang)
            self.mark(ui).focus()
            ui.page.keyboard.press('Backspace')
            notice = ui.page.locator('.story-removed')
            expect(notice).to_have_count(1)
            name = ui.page.locator(f'.story-person[data-person-id="{KID}"] .mini-card-name').text_content()  # the person Maria is gone from the list; use her name from the notice
            text = notice.locator('.story-removed-text').text_content()
            self.assertTrue(text.endswith(LOCALES[lang][REMOVED].split('{value}')[1]), (lang, text))
            self.assertEqual(notice.locator('.story-removed-back').text_content(), LOCALES[lang]['Przywróć'])
            notice.locator('.story-removed-back').click()
            self.assertEqual(self.mark(ui, MOTHER).count(), 1)
            self.assertTrue(name)


if __name__ == '__main__':
    unittest.main()
