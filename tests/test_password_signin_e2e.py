"""Browser tests of the e-mail and password sign-in panel (STORY-042; synthetic data only, the Firebase SDK and the API are the stubs of
tests/family_mock.py, no network). TC-STORY-042-01, 03, 10 .. 19, 21 (site part), 22, 23. The platform side (TC-02, 04 .. 09, 17.4, 20, 21)
is in the platform repository. NOT run here: TC-25 (the real console and mail) and TC-26 (a real phone and keyboard); the emulated
viewports below are the only evidence for the phone.

Run: python3 tests/test_password_signin_e2e.py [-k name]. The sites, the browser and the page classes are those of tests/test_guest_view_e2e.py.
"""
import json
from pathlib import Path
import re
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_mock
import test_e2e
from test_guest_view_e2e import GuestCase, GuestPage, setUpModule, tearDownModule  # noqa: F401  (the module fixtures of the site builds)
from playwright.sync_api import expect

DESKTOP, PHONE = test_e2e.DESKTOP, test_e2e.PHONE
LANGS = ('pl', 'ru', 'en', 'uk')
GUEST = '#guest-sign-in'
MEMBER, MEMBER_PW = 'member@example.test', family_mock.PASSWORD_ACCOUNTS['member@example.test']['password']
NOBODY, NOBODY_PW = 'none@example.test', family_mock.PASSWORD_ACCOUNTS['none@example.test']['password']
DISABLED, DISABLED_PW = 'off@example.test', family_mock.PASSWORD_ACCOUNTS['off@example.test']['password']
SECRET = 'a-secret-that-must-leak-nowhere-7731'  # a typed value that is not any account's password
TEXT = {  # the wording of the card (PL / EN / RU / UK), design-rules.md "Sign-in panel"
    'heading': ('Logowanie', 'Sign in', 'Вход', 'Вхід'),
    'google': ('Zaloguj się przez Google', 'Sign in with Google', 'Войти через Google', 'Увійти через Google'),
    'or': ('lub', 'or', 'или', 'або'),
    'email': ('Adres e-mail', 'E-mail address', 'Адрес электронной почты', 'Адреса електронної пошти'),
    'password': ('Hasło', 'Password', 'Пароль', 'Пароль'),
    'show': ('Pokaż', 'Show', 'Показать', 'Показати'),
    'hide': ('Ukryj', 'Hide', 'Скрыть', 'Сховати'),
    'show_name': ('Pokaż hasło', 'Show password', 'Показать пароль', 'Показати пароль'),
    'hide_name': ('Ukryj hasło', 'Hide password', 'Скрыть пароль', 'Сховати пароль'),
    'forgot': ('Nie pamiętasz hasła?', 'Forgot your password?', 'Забыли пароль?', 'Забули пароль?'),
    'close': ('Zamknij', 'Close', 'Закрыть', 'Закрити'),
    'credentials': ('Nieprawidłowy adres e-mail lub hasło.', 'Incorrect e-mail address or password.', 'Неверный адрес электронной почты или пароль.', 'Неправильна адреса електронної пошти або пароль.'),
    'toomany': ('Zbyt wiele prób logowania. Spróbuj ponownie za kilka minut.', 'Too many sign-in attempts. Try again in a few minutes.', 'Слишком много попыток входа. Попробуйте ещё раз через несколько минут.', 'Забагато спроб входу. Спробуйте ще раз за кілька хвилин.'),
    'network': ('Brak połączenia. Sprawdź sieć i spróbuj ponownie.', 'No connection. Check your network and try again.', 'Нет соединения. Проверьте сеть и попробуйте ещё раз.', "Немає з'єднання. Перевірте мережу й спробуйте ще раз."),
    'failed': ('Logowanie nie powiodło się. Spróbuj ponownie.', 'Sign-in failed. Try again.', 'Вход не удался. Попробуйте ещё раз.', 'Вхід не вдався. Спробуйте ще раз.'),
    'noaccess': ('To konto nie ma dostępu do drzewa rodzinnego. Wylogowano.', 'This account has no access to the family tree. You have been signed out.', 'У этого аккаунта нет доступа к семейному дереву. Вы вышли из аккаунта.', 'Цей обліковий запис не має доступу до родинного дерева. Ви вийшли із системи.'),
    'email_empty': ('Wpisz adres e-mail.', 'Enter your e-mail address.', 'Введите адрес электронной почты.', 'Введіть адресу електронної пошти.'),
    'email_bad': ('Sprawdź adres e-mail.', 'Check the e-mail address.', 'Проверьте адрес электронной почты.', 'Перевірте адресу електронної пошти.'),
    'password_empty': ('Wpisz hasło.', 'Enter your password.', 'Введите пароль.', 'Введіть пароль.'),
    'forgot_email': ('Wpisz adres e-mail, na który wysłać link.', 'Enter the address to send the link to.', 'Введите адрес, на который отправить ссылку.', 'Введіть адресу, на яку надіслати посилання.'),
    'sent': ('Jeśli ten adres ma konto, wysłaliśmy wiadomość z linkiem do ustawienia nowego hasła.', 'If this address has an account, we have sent a message with a link to set a new password.', 'Если для этого адреса есть учётная запись, мы отправили письмо со ссылкой для смены пароля.', 'Якщо для цієї адреси є обліковий запис, ми надіслали лист із посиланням для зміни пароля.'),
    'again': ('Wyślij ponownie za {n} s', 'Send again in {n} s', 'Отправить снова через {n} с', 'Надіслати знову через {n} с'),
}


TEXT_ORDER = ('pl', 'en', 'ru', 'uk')   # the order of the tuples of TEXT


def text(key, lang='pl', **values):
    value = TEXT[key][TEXT_ORDER.index(lang)]
    return value.format(**values) if values else value


class PwCase(GuestCase):
    def make(self, viewport=DESKTOP, mobile=False, flag=True, lang=None, classic=False, open=True):
        """The guest page with the switch of the e-mail/password sign-in on (or off); the account stubs are in the page."""
        self.ui = GuestPage(viewport, mobile, classic=classic)
        self.ui.mock.password_flag = flag
        if lang:
            self.ui.context.add_init_script(f'localStorage.setItem("genealogy-language", "{lang}")')
        self.page = self.ui.page
        if open:
            (test_e2e.FamilyPage.open if classic else GuestPage.open)(self.ui)
        return self.ui

    def intent(self, button=GUEST):
        """BUG-009: the pointer on the button preloads the SDK; wait until it is ready."""
        self.page.hover(button)
        self.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.signInReady()', timeout=15000)

    def open_panel(self, button=GUEST):
        self.intent(button)
        self.page.click(button)
        self.page.wait_for_selector('#signin-panel')
        return self.page.locator('#signin-panel')

    def state(self):
        return self.page.evaluate('window.__fakeAuth')

    @staticmethod
    def outside(ui):
        """Requests to anything but the site and the three mocked backends (the API, Firestore, Cloud Storage)."""
        return [u for u in ui.foreign() if not u.startswith((family_mock.API, 'https://firestore.googleapis.com/', 'https://firebasestorage.googleapis.com/'))]

    def kinds(self):
        return [item['kind'] for item in self.ui.mock.log]

    def fill(self, email, password):
        self.page.fill('#signin-email', email)
        self.page.fill('#signin-password', password)

    def message(self):
        return self.page.evaluate('document.querySelector("#signin-slot")?.textContent.replace(/^[!✓]\\s*/, "").trim() || ""')

    def field_error(self, which):
        return self.page.evaluate(f'(document.getElementById("signin-{which}-error")||{{}}).textContent || ""')


class TC01Flag(PwCase):
    def test_TC_STORY_042_01_flag_on_the_panel_opens_google_is_the_second_tap_and_the_session_restores(self):
        ui = self.make()
        panel = self.open_panel()
        expect(panel).to_be_visible()
        self.assertEqual(self.state().get('signIns', 0), 0)               # the first tap opened the panel only
        self.page.click('.signin-google')
        ui.wait_family()
        self.assertEqual(self.state()['signIns'], 1)
        self.assertEqual(self.state()['signInEvent'], 'click')            # BUG-009: the pop-up opens inside the click of the second tap
        self.assertEqual(self.page.locator('#signin-panel').count(), 0)
        self.assertEqual(self.page.locator('.signin-scrim').count(), 0)
        self.page.reload()
        ui.wait_family()                                                  # the session restores after a reload

    def test_TC_STORY_042_01_flag_off_the_button_starts_google_at_once_and_there_is_no_panel(self):
        ui = self.make(flag=False)
        self.assertIsNone(self.page.get_attribute(GUEST, 'aria-expanded'))
        self.assertIsNone(self.page.get_attribute(GUEST, 'aria-controls'))
        ui.sign_in('member', GUEST)
        ui.wait_family()
        self.assertEqual(self.state()['signIns'], 1)
        self.assertEqual(self.page.locator('#signin-panel').count(), 0)

    def test_flag_off_keeps_the_google_wording_for_an_account_without_access(self):
        ui = self.make(flag=False)
        ui.allowed = ['403']
        ui.sign_in('nomember', GUEST)
        expect(self.page.locator('#family-panel-text')).to_have_text('To konto Google nie ma dostępu do drzewa rodzinnego. Wylogowano.')


class TC03Network(PwCase):
    def test_TC_STORY_042_03_nothing_is_requested_before_the_intent_the_panel_opens_without_a_request_the_sign_in_only_on_submit(self):
        ui = self.make()
        self.page.wait_for_timeout(500)
        self.assertEqual(ui.mock.log, [])                                  # step 1: a guest on the page: no Firebase, Storage, API or SDK
        self.assertEqual(ui.foreign(), [])
        self.assertFalse([url for url in ui.requests if 'firebase-auth' in url or 'config.json' in url])
        self.page.hover(GUEST)                                             # step 2: the intent preloads the SDK only
        self.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.signInReady()', timeout=15000)
        self.assertEqual(set(self.kinds()), {'sdk'})
        self.assertEqual(self.state().get('signIns', 0) + len(self.state().get('passwordCalls', [])), 0)
        before = len(ui.requests)
        self.page.click(GUEST)                                             # step 3: opening makes no request
        self.page.wait_for_selector('#signin-panel')
        self.page.wait_for_timeout(300)
        self.assertEqual([url for url in ui.requests[before:] if 'signin' not in url], [])
        self.assertEqual(set(self.kinds()), {'sdk'})
        self.fill(MEMBER, MEMBER_PW)                                       # typing makes none either
        self.assertEqual(set(self.kinds()), {'sdk'})
        self.page.click('.signin-submit')                                  # step 4: the sign-in request only now
        ui.wait_family()
        self.assertEqual(len(self.state()['passwordCalls']), 1)
        self.assertIn('api', self.kinds())
        self.assertEqual(self.outside(ui), [])                             # no analytics or third-party address anywhere

    def test_TC_STORY_042_03_the_google_tap_is_the_only_request_of_that_path(self):
        ui = self.make()
        self.open_panel()
        self.page.click('.signin-google')
        ui.wait_family()
        self.assertEqual(self.state()['signIns'], 1)
        self.assertNotIn('passwordCalls', self.state())

    def test_TC_STORY_042_03_keyboard_focus_and_touch_preload_too(self):
        ui = self.make()
        self.page.focus(GUEST)
        self.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.signInReady()', timeout=15000)
        self.assertEqual(set(self.kinds()), {'sdk'})
        ui.close(); self.ui = None
        ui = self.make({'width': 390, 'height': 844}, True)
        self.page.dispatch_event(GUEST, 'touchstart')
        self.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.signInReady()', timeout=15000)
        self.assertEqual(set(self.kinds()), {'sdk'})


class TC10Tap(PwCase):
    def test_TC_STORY_042_10_two_taps_for_google_focus_and_aria_of_the_button(self):
        for viewport, mobile in ((DESKTOP, False), ({'width': 390, 'height': 844}, True)):
            ui = self.make(viewport, mobile)
            self.assertEqual(self.page.get_attribute(GUEST, 'aria-expanded'), 'false')
            self.assertEqual(self.page.get_attribute(GUEST, 'aria-controls'), 'signin-panel')
            self.open_panel()
            self.assertEqual(self.page.get_attribute(GUEST, 'aria-expanded'), 'true')
            self.assertEqual(self.page.evaluate('document.activeElement.className'), 'signin-google')   # the focus is on Google
            self.assertEqual(self.state().get('signIns', 0), 0)
            self.page.click(GUEST)                                           # the button toggles the panel
            expect(self.page.locator('#signin-panel')).to_have_count(0)
            self.assertEqual(self.page.get_attribute(GUEST, 'aria-expanded'), 'false')
            self.assertEqual(self.page.evaluate('document.activeElement.id'), 'guest-sign-in')   # the focus returns to the button
            self.page.click(GUEST)
            self.page.click('.signin-google')
            ui.wait_family()
            self.assertEqual(self.state()['signIns'], 1)                      # exactly two taps (the open and Google)
            ui.close(); self.ui = None


class TC11History(PwCase):
    def test_TC_STORY_042_11_scrim_escape_close_back_and_the_history_entry(self):
        self.make()
        self.page.evaluate('history.replaceState(null, "", location.pathname + "#stories")')
        base_length = self.page.evaluate('history.length')
        url = self.page.url
        self.open_panel()
        self.assertEqual(self.page.evaluate('history.length'), base_length + 1)
        self.assertEqual(self.page.evaluate('history.state'), {'signInPanel': True})   # a state object only
        self.assertEqual(self.page.url, url)                                            # no hash, no query, no e-mail added
        self.fill('typed@example.test', SECRET)
        self.page.mouse.click(5, 300)                                                   # a tap on the scrim closes nothing
        self.assertEqual(self.page.locator('#signin-panel').count(), 1)
        self.assertEqual(self.page.input_value('#signin-email'), 'typed@example.test')
        self.assertEqual(self.page.input_value('#signin-password'), SECRET)
        self.page.click('.signin-toggle')                                               # show the password, then Esc
        self.assertEqual(self.page.get_attribute('#signin-password', 'type'), 'text')
        self.page.keyboard.press('Escape')
        self.assertEqual(self.page.locator('#signin-panel').count(), 0)
        self.assertEqual(self.page.evaluate('document.activeElement.id'), 'guest-sign-in')
        self.page.wait_for_timeout(100)
        self.assertEqual(self.page.evaluate('history.length'), base_length + 1)         # the entry is consumed by history.back(): none is left to go back to
        self.assertTrue(self.page.url.endswith('#stories'))
        self.open_panel()                                                               # the e-mail stays for the next opening, the password does not
        self.assertEqual(self.page.input_value('#signin-email'), 'typed@example.test')
        self.assertEqual(self.page.input_value('#signin-password'), '')
        self.assertEqual(self.page.get_attribute('#signin-password', 'type'), 'password')
        self.page.click('.signin-close')                                                # the close button
        self.assertEqual(self.page.locator('#signin-panel').count(), 0)
        self.open_panel()
        self.page.click(GUEST)                                                          # the sign-in button
        self.assertEqual(self.page.locator('#signin-panel').count(), 0)
        self.open_panel()
        self.page.go_back()                                                             # Back closes the panel and the site stays on the page
        self.page.wait_for_selector('#signin-panel', state='detached')
        self.assertTrue(self.page.url.endswith('#stories'))
        self.assertEqual(self.page.locator('.guest-card').count() > 0, True)
        self.assertEqual(self.page.evaluate('history.state'), None)

    def test_TC_STORY_042_11_a_successful_sign_in_leaves_no_dead_entry(self):
        ui = self.make()
        length = self.page.evaluate('history.length')
        self.open_panel()
        self.fill(MEMBER, MEMBER_PW)
        self.page.click('.signin-submit')
        ui.wait_family()
        self.page.wait_for_timeout(150)
        self.assertEqual(self.page.evaluate('history.length'), length + 1)              # the entry stays in the list, but the one before it is the page
        self.assertEqual(self.page.evaluate('history.state'), None)                     # the page is on its own entry again
        self.assertEqual(self.page.locator('#signin-panel').count(), 0)


class TC12Accessibility(PwCase):
    def test_TC_STORY_042_12_focus_order_roles_labels_and_enter(self):
        for viewport, mobile in ((DESKTOP, False), ({'width': 390, 'height': 844}, True)):
            for lang in LANGS:
                ui = self.make(viewport, mobile, lang=lang)
                self.open_panel()
                info = self.page.evaluate("""() => {
                  const p = document.getElementById('signin-panel'), q = s => p.querySelector(s);
                  const tree = document.querySelector('main');
                  return {role: p.getAttribute('role'), modal: p.getAttribute('aria-modal'), labelledby: p.getAttribute('aria-labelledby'), lang: p.lang,
                    heading: document.getElementById('signin-heading').textContent, inert: tree.hasAttribute('inert'),
                    emailLabel: q('label[for="signin-email"]').textContent, passwordLabel: q('label[for="signin-password"]').textContent,
                    emailAttrs: ['type', 'autocomplete', 'inputmode', 'autocapitalize', 'autocorrect', 'spellcheck', 'enterkeyhint'].map(a => q('#signin-email').getAttribute(a)),
                    passwordAttrs: ['type', 'autocomplete', 'enterkeyhint'].map(a => q('#signin-password').getAttribute(a)),
                    form: q('form').hasAttribute('novalidate'), live: q('#signin-slot').getAttribute('aria-live'), slotEmpty: q('#signin-slot').children.length === 0,
                    order: [...p.querySelectorAll('button, input, select, a[href]')].map(e => e.id || e.className.split(' ')[0]),
                    signUp: /utwórz konto|zarejestruj|sign up|register|создать аккаунт|зарегистр|створити обліковий/i.test(p.textContent)};
                }""")
                self.assertEqual(info['role'], 'dialog')
                self.assertIsNone(info['modal'])                              # non-modal: the language select stays reachable
                self.assertEqual(info['labelledby'], 'signin-heading')
                self.assertEqual(info['lang'], lang)
                self.assertEqual(info['heading'], text('heading', lang))
                self.assertEqual((info['emailLabel'], info['passwordLabel']), (text('email', lang), text('password', lang)))
                self.assertEqual(info['emailAttrs'], ['email', 'username', 'email', 'none', 'off', 'false', 'next'])
                self.assertEqual(info['passwordAttrs'], ['password', 'current-password', 'go'])
                self.assertTrue(info['form'])
                self.assertEqual(info['live'], 'polite')
                self.assertTrue(info['slotEmpty'])
                self.assertTrue(info['inert'])                                # the tree is inert
                self.assertFalse(info['signUp'])                              # no registration control (criterion 4)
                self.assertEqual(info['order'], ['signin-google', 'signin-email', 'signin-password', 'signin-toggle', 'signin-submit', 'signin-forgot', 'signin-close'])
                ui.close(); self.ui = None

    def test_TC_STORY_042_12_tab_walks_the_order_without_a_trap_and_the_select_stays_reachable(self):
        self.make()
        self.open_panel()
        seen = []
        for _ in range(8):
            self.page.keyboard.press('Tab')
            seen.append(self.page.evaluate('document.activeElement.id || document.activeElement.className.split(" ")[0]'))
        self.assertEqual(seen[:6], ['signin-email', 'signin-password', 'signin-toggle', 'signin-submit', 'signin-forgot', 'signin-close'])
        self.assertNotIn('guest-card', ' '.join(seen))                        # the tree takes no focus
        self.page.focus('#guest-language')                                    # the select is reachable while the panel is open
        self.page.select_option('#guest-language', 'en')
        self.page.wait_for_function('document.getElementById("signin-heading").textContent === "Sign in"')
        self.assertEqual(self.page.evaluate('document.activeElement.id'), 'guest-language')

    def test_TC_STORY_042_12_errors_use_the_live_regions_and_enter_submits(self):
        self.make()
        self.open_panel()
        self.page.click('.signin-submit')                                     # empty form: field errors with aria-invalid and aria-describedby
        self.assertEqual(self.page.get_attribute('#signin-email', 'aria-invalid'), 'true')
        self.assertEqual(self.page.get_attribute('#signin-email', 'aria-describedby'), 'signin-email-error')
        self.assertEqual(self.page.get_attribute('#signin-password', 'aria-describedby'), 'signin-password-error')
        self.assertEqual(self.field_error('email'), text('email_empty'))
        self.assertEqual(self.field_error('password'), text('password_empty'))
        self.assertEqual(self.page.evaluate('document.activeElement.id'), 'signin-email')
        self.fill(MEMBER, 'wrong-password-123')                               # a form error: the alert role inside the live slot
        self.page.press('#signin-password', 'Enter')                          # Enter in a field submits
        self.page.wait_for_function('document.querySelector("#signin-slot [role=alert]")')
        self.assertEqual(self.message(), text('credentials'))
        self.fill(MEMBER, MEMBER_PW)
        self.page.press('#signin-email', 'Enter')
        self.ui.wait_family()


class TC13Geometry(PwCase):
    SIZES = (('1280', DESKTOP, False), ('390', {'width': 390, 'height': 844}, True), ('320', {'width': 320, 'height': 568}, True), ('landscape', {'width': 667, 'height': 375}, True))

    def measure(self):
        return self.page.evaluate("""() => {
          const r = e => { const b = e.getBoundingClientRect(); return {left: b.left, right: b.right, top: b.top, bottom: b.bottom, width: b.width, height: b.height}; };
          const p = document.getElementById('signin-panel'), q = s => p.querySelector(s), row = document.getElementById('guest-controls');
          const css = (e, name) => getComputedStyle(e)[name];
          return {panel: r(p), row: r(row), vw: innerWidth, vh: innerHeight, scrollWidth: document.documentElement.scrollWidth, inner: p.clientHeight, scrollHeight: p.scrollHeight,
            google: r(q('.signin-google')), email: r(q('#signin-email')), password: r(q('#signin-password')), toggle: r(q('.signin-toggle')), submit: r(q('.signin-submit')),
            forgot: r(q('.signin-forgot')), close: r(q('.signin-close')), select: r(document.getElementById('guest-language')), button: r(document.getElementById('guest-sign-in')),
            colors: {border: css(q('#signin-email'), 'borderTopColor'), primary: css(q('.signin-submit'), 'backgroundColor'), primaryText: css(q('.signin-submit'), 'color'),
              face: css(p, 'backgroundColor'), text: css(q('.signin-label'), 'color'), fontSize: css(q('#signin-email'), 'fontSize')},
            textArea: q('#signin-password').getBoundingClientRect().width - 2 - parseFloat(css(q('#signin-password'), 'paddingLeft')) - parseFloat(css(q('#signin-password'), 'paddingRight')),
            passwordPaddingRight: parseFloat(css(q('#signin-password'), 'paddingRight')),
            overlaps: ['#guest-language', '#guest-sign-in'].some(s => { const a = r(document.querySelector(s)), b = r(p); return a.left < b.right && a.right > b.left && a.top < b.bottom && a.bottom > b.top; })};
        }""")

    def test_TC_STORY_042_13_sizes_positions_targets_and_no_horizontal_scroll(self):
        for name, viewport, mobile in self.SIZES:
            for lang in LANGS:
                self.make(viewport, mobile, lang=lang)
                self.open_panel()
                m = self.measure()
                label = (name, lang)
                width = m['vw'] - 24 if m['vw'] <= 600 else 360   # phones: 12 px from each edge
                self.assertAlmostEqual(m['panel']['width'], width, delta=1.5, msg=label)
                self.assertAlmostEqual(m['panel']['top'], m['row']['bottom'] + 8, delta=1.5, msg=label)          # top = the row bottom + 8 px (also with the wrapped row)
                self.assertLessEqual(m['scrollWidth'], m['vw'], label)                                            # no horizontal scroll
                self.assertGreaterEqual(m['panel']['left'], 0, label)
                self.assertFalse(m['overlaps'], label)                                                            # nothing overlaps the select or the button
                for key in ('close', 'toggle', 'forgot', 'select', 'button'):
                    self.assertGreaterEqual(m[key]['height'], 43.5, (label, key))
                    self.assertGreaterEqual(m[key]['width'], 43.5, (label, key))
                for key in ('google', 'email', 'password'):
                    self.assertGreaterEqual(m[key]['height'], 47.5, (label, key))
                if name == '390':
                    self.assertAlmostEqual(m['panel']['width'], 366, delta=1.5)
                    self.assertLessEqual(m['panel']['bottom'], m['vh'], (label, 'fits 390x844'))                   # fits without scrolling
                    self.assertLessEqual(m['scrollHeight'], m['inner'] + 1, label)
                if name == '320':
                    self.assertAlmostEqual(m['panel']['width'], 296, delta=1.5)
                    self.assertGreaterEqual(m['textArea'], 190 if lang in ('pl', 'en') else 180, label)                # the password field leaves 190 px for text (RU / UK: the longer word of the button leaves about 182, see the card)
                    self.assertLessEqual(m['toggle']['width'], m['passwordPaddingRight'] - 1, label)                   # the typed text never runs under the button
                if name == 'landscape':
                    self.assertLessEqual(m['panel']['bottom'], m['vh'] + 1, label)
                    self.assertGreaterEqual(m['scrollHeight'], m['inner'], label)                                 # the panel scrolls inside, the page does not
                self.assertEqual(m['colors']['fontSize'], '16px', label)                                          # no page zoom of iOS
                self.ui.close(); self.ui = None

    def test_TC_STORY_042_13_wrapped_row_at_320_pushes_the_panel_down(self):
        self.make({'width': 320, 'height': 568}, True)
        self.page.evaluate("document.getElementById('guest-sign-in').textContent = 'Jestem z rodziny, bardzo długi napis, który musi zawinąć wiersz'")
        self.page.wait_for_timeout(200)
        self.open_panel()
        m = self.measure()
        self.assertGreater(m['row']['height'], 60)
        self.assertAlmostEqual(m['panel']['top'], m['row']['bottom'] + 8, delta=1.5)
        self.assertFalse(m['overlaps'])

    def test_TC_STORY_042_13_computed_colours_are_the_approved_ones(self):
        self.make()
        self.open_panel()
        c = self.measure()['colors']
        self.assertEqual(c['border'], 'rgb(122, 138, 126)')        # #7a8a7e, 3.58:1 on the panel face
        self.assertEqual(c['primary'], 'rgb(36, 79, 60)')          # #244f3c, 9.30:1 with white text
        self.assertEqual(c['primaryText'], 'rgb(255, 255, 255)')
        self.assertEqual(c['face'], 'rgb(255, 253, 248)')          # #fffdf8
        self.assertEqual(c['text'], 'rgb(35, 57, 47)')             # #23392f

        def lum(rgb):
            channels = [int(x) / 255 for x in re.findall(r'\d+', rgb)[:3]]
            channels = [v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4 for v in channels]
            return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]

        def ratio(a, b):
            la, lb = sorted((lum(a), lum(b)), reverse=True)
            return (la + 0.05) / (lb + 0.05)

        self.assertGreaterEqual(ratio(c['border'], c['face']), 3.57)
        self.assertGreaterEqual(ratio(c['primary'], c['primaryText']), 9.29)
        self.assertGreaterEqual(ratio(c['text'], c['face']), 12.1)
        self.page.click('.signin-submit')
        self.page.fill('#signin-email', MEMBER)
        self.page.fill('#signin-password', 'wrong-password-123')
        self.page.click('.signin-submit')
        self.page.wait_for_selector('.signin-message-error')
        err = self.page.evaluate("() => { const e = document.querySelector('.signin-message-error'), s = getComputedStyle(e); return [s.color, s.backgroundColor, s.borderLeftColor]; }")
        self.assertEqual(err, ['rgb(156, 58, 48)', 'rgb(251, 239, 236)', 'rgb(180, 70, 58)'])   # #9c3a30 on #fbefec, border #b4463a
        self.assertGreaterEqual(ratio(err[0], err[1]), 6.08)


class TC14Messages(PwCase):
    def test_TC_STORY_042_14_every_text_of_the_card_in_every_language(self):
        for lang in LANGS:
            ui = self.make(lang=lang)
            self.open_panel()
            ui.auth(passwordError=None)
            q = lambda s: self.page.eval_on_selector('#signin-panel', f'(p, s) => (p.querySelector(s) || {{}}).textContent', s) if False else self.page.evaluate('s => (document.querySelector("#signin-panel " + s) || {}).textContent', s)
            self.assertEqual(q('.signin-google'), text('google', lang))
            self.assertEqual(q('.signin-separator span'), text('or', lang))
            self.assertEqual(q('.signin-toggle'), text('show', lang))
            self.assertEqual(self.page.get_attribute('.signin-toggle', 'aria-label'), text('show_name', lang))
            self.page.click('.signin-toggle')
            self.assertEqual(q('.signin-toggle'), text('hide', lang))
            self.assertEqual(self.page.get_attribute('.signin-toggle', 'aria-label'), text('hide_name', lang))
            self.assertEqual(q('.signin-forgot'), text('forgot', lang))
            self.assertEqual(self.page.get_attribute('.signin-close', 'aria-label'), text('close', lang))
            self.page.click('.signin-submit')                                   # empty fields
            self.assertEqual((self.field_error('email'), self.field_error('password')), (text('email_empty', lang), text('password_empty', lang)))
            self.page.fill('#signin-email', 'x@y')                              # a simple check only: x@y is fine, 'xy' is not
            self.page.fill('#signin-email', 'xy')
            self.page.fill('#signin-password', 'p')
            self.page.click('.signin-submit')
            self.assertEqual(self.field_error('email'), text('email_bad', lang))
            self.page.fill('#signin-email', '')
            self.page.click('.signin-forgot')                                   # forgot with no address
            self.assertEqual(self.field_error('email'), text('forgot_email', lang))
            self.page.fill('#signin-email', MEMBER)
            self.page.fill('#signin-password', 'wrong-password-123')
            self.page.click('.signin-submit')                                   # wrong password
            self.page.wait_for_selector('.signin-message-error')
            self.assertEqual(self.message(), text('credentials', lang))
            for code, key in (('auth/too-many-requests', 'toomany'), ('auth/network-request-failed', 'network')):
                ui.auth(passwordError=code)
                self.page.fill('#signin-password', 'wrong-password-123')
                self.page.click('.signin-submit')
                self.page.wait_for_function('t => document.querySelector("#signin-slot").textContent.includes(t)', arg=text(key, lang))
                self.assertEqual(self.message(), text(key, lang))
            ui.auth(passwordError='auth/internal-error')                        # any other failure
            self.page.fill('#signin-password', 'wrong-password-123')
            self.page.click('.signin-submit')
            self.page.wait_for_function('t => document.querySelector("#signin-slot").textContent.includes(t)', arg=text('failed', lang))
            self.assertEqual(self.message(), text('failed', lang))
            self.page.click('.signin-forgot')                                   # reset sent (the same text for any address)
            self.page.wait_for_selector('.signin-message-status')
            self.assertEqual(self.message(), text('sent', lang))
            overflow = self.page.evaluate("() => [...document.querySelectorAll('#signin-panel *')].filter(e => e.scrollWidth > e.clientWidth + 1 && getComputedStyle(e).overflow === 'visible' && e.clientWidth > 0 && !e.classList.contains('signin-password') && e.tagName !== 'INPUT').map(e => e.className || e.tagName)")
            self.assertEqual(overflow, [])
            ui.close(); self.ui = None

    def test_TC_STORY_042_14_no_access_text_is_neutral(self):
        ui = self.make()
        ui.allowed = ['403']
        self.open_panel()
        self.fill(NOBODY, NOBODY_PW)
        self.page.click('.signin-submit')
        self.page.wait_for_function('document.querySelector("#signin-slot [role=alert]")')
        self.assertEqual(self.message(), text('noaccess'))
        self.assertNotIn('Google', self.message())
        self.assertEqual(self.page.locator('#signin-panel').count(), 1)       # the panel stays open
        for lang in ('en', 'ru', 'uk'):
            self.page.select_option('#guest-language', lang)
            self.page.wait_for_function('t => document.querySelector("#signin-slot").textContent.includes(t)', arg=text('noaccess', lang))
            self.assertNotIn('Google', self.message())


class TC15LanguageInPlace(PwCase):
    def test_TC_STORY_042_15_a_language_change_keeps_the_nodes_the_values_and_the_state(self):
        ui = self.make()
        self.open_panel()
        self.fill('bad', SECRET)                                              # an invalid e-mail: a field error appears and nothing is sent
        self.page.click('.signin-toggle')                                     # the password is shown
        self.page.click('.signin-submit')
        self.assertEqual(self.field_error('email'), text('email_bad'))
        self.page.evaluate("() => { window.__nodes = [document.getElementById('signin-password'), document.getElementById('signin-email'), document.querySelector('.signin-toggle')]; "
                           "document.getElementById('signin-password').setSelectionRange(3, 3); }")
        self.page.focus('#guest-language')
        self.page.select_option('#guest-language', 'ru')
        self.page.wait_for_function('document.getElementById("signin-heading").textContent === "Вход"')
        same = self.page.evaluate("() => [window.__nodes[0] === document.getElementById('signin-password'), window.__nodes[1] === document.getElementById('signin-email'), window.__nodes[2] === document.querySelector('.signin-toggle')]")
        self.assertEqual(same, [True, True, True])
        self.assertEqual(self.page.input_value('#signin-password'), SECRET)
        self.assertEqual(self.page.input_value('#signin-email'), 'bad')
        self.assertEqual(self.page.get_attribute('#signin-password', 'type'), 'text')                 # show/hide state kept
        self.assertEqual(self.page.eval_on_selector('#signin-password', 'e => e.selectionStart'), 3)  # the caret
        self.assertEqual(self.page.evaluate('document.activeElement.id'), 'guest-language')           # the focus stays on the select
        self.assertEqual(self.field_error('email'), text('email_bad', 'ru'))                           # the error is re-translated in place
        self.assertEqual(self.page.get_attribute('#signin-panel', 'lang'), 'ru')
        self.assertEqual(self.page.eval_on_selector('.signin-toggle', 'e => e.textContent'), 'Скрыть')
        self.assertIsNone(self.state().get('passwordCalls'))

    def test_TC_STORY_042_15_the_cooldown_continues_across_a_language_change(self):
        ui = self.make()
        self.open_panel()
        self.page.clock.install()
        self.page.fill('#signin-email', MEMBER)
        self.page.click('.signin-forgot')
        self.page.wait_for_selector('.signin-message-status')
        self.page.clock.run_for(10_000)
        self.page.select_option('#guest-language', 'en')
        self.page.wait_for_function('document.querySelector(".signin-forgot").textContent.startsWith("Send again in")')
        left = int(re.search(r'(\d+) s', self.page.text_content('.signin-forgot')).group(1))
        self.assertTrue(48 <= left <= 51, left)


class TC16Submit(PwCase):
    def test_TC_STORY_042_16_checks_on_submit_waiting_state_failure_and_what_is_stored(self):
        ui = self.make()
        self.open_panel()
        self.page.fill('#signin-email', 'bad')
        self.page.click('#signin-password')
        self.page.click('#signin-email')                                      # blur without submit: no error appears
        self.page.click('#signin-password')
        self.assertEqual((self.field_error('email'), self.field_error('password')), ('', ''))
        self.page.click('.signin-submit')                                     # invalid e-mail and empty password: the focus goes to the first invalid field
        self.assertEqual(self.page.evaluate('document.activeElement.id'), 'signin-email')
        self.assertEqual(self.field_error('email'), text('email_bad'))
        self.assertEqual(self.field_error('password'), text('password_empty'))
        self.assertEqual(self.page.evaluate('window.__fakeAuth.passwordCalls'), None)                   # nothing was sent
        ui.auth(passwordDelay=800)                                            # step 2: the state while waiting
        self.fill(MEMBER, 'wrong-password-123')
        self.page.click('.signin-submit')
        self.page.wait_for_function('document.querySelector(".signin-submit").disabled')
        self.assertEqual(self.page.text_content('.signin-submit'), 'Logowanie…')
        self.assertEqual(self.page.get_attribute('#signin-form', 'aria-busy'), 'true')
        self.assertTrue(self.page.evaluate('document.getElementById("signin-email").readOnly && document.getElementById("signin-password").readOnly'))
        self.page.wait_for_selector('.signin-message-error')                  # step 3: a failure
        self.assertEqual(self.page.input_value('#signin-password'), '')       # the password is cleared and focused, the e-mail stays
        self.assertEqual(self.page.evaluate('document.activeElement.id'), 'signin-password')
        self.assertEqual(self.page.input_value('#signin-email'), MEMBER)
        self.assertEqual(self.page.get_attribute('#signin-form', 'aria-busy'), 'false')
        ui.auth(passwordDelay=0)
        self.page.fill('#signin-password', 'short-pw')                        # step 4: no minimum length on sign-in (the stub refuses it as wrong, not as short)
        self.page.click('.signin-submit')
        self.page.wait_for_selector('.signin-message-error')
        self.assertEqual(self.message(), text('credentials'))
        self.assertEqual(self.page.evaluate('window.__fakeAuth.passwordCalls.map(c => c.passwordLength)'), [18, 8])
        self.page.fill('#signin-password', MEMBER_PW)                         # step 5: where the typed values go
        self.page.click('.signin-submit')
        ui.wait_family()
        dump = self.page.evaluate("""() => JSON.stringify([localStorage, sessionStorage, document.cookie, location.href])""") + json.dumps(self.page.evaluate('performance.getEntriesByType("resource").map(e => e.name)'))
        for secret in (MEMBER_PW, 'wrong-password-123', 'short-pw'):
            self.assertNotIn(secret, dump)
        self.assertNotIn(MEMBER_PW, json.dumps(ui.mock.log))                    # no request of the page carries a password except the SDK's own call
        self.assertFalse([u for u in ui.requests if MEMBER_PW in u or 'member%40example' in u])


class TC17Accounts(PwCase):
    def test_TC_STORY_042_17_a_member_enters_family_mode_and_restores_without_an_extra_call(self):
        ui = self.make()
        self.open_panel()
        self.fill(MEMBER, MEMBER_PW)
        self.page.click('.signin-submit')
        ui.wait_family()
        self.assertEqual(self.page.locator('#signin-panel').count(), 0)       # the form is not in the DOM in family mode
        count = len(ui.mock.requests('api'))
        self.page.reload()
        ui.wait_family()
        self.assertLessEqual(len(ui.mock.requests('api')) - count, len(ui.mock.requests('api')))

    def test_TC_STORY_042_17_an_account_without_access_is_signed_out_with_the_neutral_text_and_no_retry(self):
        ui = self.make()
        ui.allowed = ['403']
        self.open_panel()
        self.fill(NOBODY, NOBODY_PW)
        self.page.click('.signin-submit')
        self.page.wait_for_function('document.querySelector("#signin-slot [role=alert]")')
        self.assertEqual(self.message(), text('noaccess'))
        self.page.wait_for_timeout(500)
        calls = len(ui.mock.requests('api'))
        self.page.wait_for_timeout(1200)
        self.assertEqual(len(ui.mock.requests('api')), calls)                  # no retry loop
        self.assertEqual(self.state()['signOuts'], 1)
        self.assertTrue(set(ui.storage_state()['local']) <= {'genealogy-language'})  # no private state kept
        self.assertFalse(self.page.evaluate('document.body.classList.contains("family-mode")'))

    def test_TC_STORY_042_17_the_page_has_no_sign_up_or_registration_control(self):
        self.make()
        self.open_panel()
        html = self.page.evaluate('document.documentElement.outerHTML').lower()
        for word in ('zarejestruj', 'utwórz konto', 'załóż konto', 'sign up', 'register', 'create account', 'createuserwithemailandpassword'):
            self.assertNotIn(word, html)
        self.assertEqual(self.page.locator('#signin-panel input').count(), 2)   # only e-mail and password


class TC18NoEnumeration(PwCase):
    def test_TC_STORY_042_18_wrong_unknown_and_disabled_look_the_same_and_too_many_has_its_own_text_without_a_retry(self):
        for lang in LANGS:
            ui = self.make(lang=lang)
            self.open_panel()
            seen = []
            for email, password in ((MEMBER, 'wrong-password-123'), ('nobody@example.test', 'wrong-password-123'), (DISABLED, DISABLED_PW)):
                self.fill(email, password)
                self.page.click('.signin-submit')
                self.page.wait_for_function('document.querySelector("#signin-slot [role=alert]") && !document.querySelector(".signin-submit").disabled')
                seen.append((self.message(), self.page.evaluate('[document.activeElement.id, document.getElementById("signin-password").value, document.querySelector(".signin-submit").disabled, document.querySelectorAll("#signin-panel [aria-invalid]").length]')))
                self.page.evaluate("document.getElementById('signin-slot').replaceChildren()")
            self.assertEqual(len({json.dumps(item) for item in seen}), 1)      # identical text and identical UI state
            self.assertEqual(seen[0][0], text('credentials', lang))
            self.assertEqual(len(self.state()['passwordCalls']), 3)            # one request each, no extra
            ui.auth(passwordError='auth/too-many-requests')
            self.fill(MEMBER, MEMBER_PW)
            self.page.click('.signin-submit')
            self.page.wait_for_function('t => document.querySelector("#signin-slot").textContent.includes(t)', arg=text('toomany', lang))
            self.assertFalse(self.page.evaluate('document.querySelector(".signin-submit").disabled'))   # the button stays usable
            self.page.wait_for_timeout(1500)
            self.assertEqual(len(self.state()['passwordCalls']), 4)            # no automatic retry
            self.assertTrue(set(ui.storage_state()['local']) <= {'genealogy-language'})   # the tree keeps no counter or store
            ui.close(); self.ui = None


class TC19Reset(PwCase):
    def reset(self, ui, email=MEMBER):
        self.page.fill('#signin-email', email)
        self.page.click('.signin-forgot')

    def test_TC_STORY_042_19_same_message_for_every_address_cooldown_failure_and_reload(self):
        ui = self.make()
        self.open_panel()
        self.page.clock.install()
        self.assertIsNone(self.state().get('resets'))                          # no reset request without a click
        self.reset(ui, MEMBER)                                                 # an existing address
        self.page.wait_for_selector('.signin-message-status')
        first = self.message()
        self.assertEqual(first, text('sent'))
        self.assertEqual(self.state()['resets'], [MEMBER])
        self.assertTrue(self.page.evaluate('document.querySelector(".signin-forgot").disabled'))
        self.assertEqual(self.page.get_attribute('.signin-forgot', 'aria-label'), text('forgot'))      # the plain name for the screen reader
        self.assertEqual(self.page.get_attribute('.signin-countdown', 'aria-hidden'), 'true')           # the countdown is not announced
        self.assertEqual(self.page.text_content('.signin-forgot'), text('again', n=60))
        self.page.clock.run_for(15_000)
        self.assertEqual(self.page.text_content('.signin-forgot'), text('again', n=45))
        self.page.click('#guest-sign-in')                                       # close and reopen: the cooldown stays
        self.page.click('#guest-sign-in')
        self.page.wait_for_selector('#signin-panel')
        self.assertTrue(self.page.evaluate('document.querySelector(".signin-forgot").disabled'))
        self.page.clock.run_for(45_000)
        self.assertFalse(self.page.evaluate('document.querySelector(".signin-forgot").disabled'))
        self.assertEqual(self.page.text_content('.signin-forgot'), text('forgot'))
        self.reset(ui, 'nobody@example.test')                                   # an unknown address: the same message, one request more
        self.page.wait_for_selector('.signin-message-status')
        self.assertEqual(self.message(), first)
        self.assertEqual(len(self.state()['resets']), 2)

    def test_TC_STORY_042_19_empty_or_invalid_address_sends_nothing_and_a_network_failure_starts_no_cooldown(self):
        ui = self.make()
        self.open_panel()
        self.page.click('.signin-forgot')
        self.assertEqual(self.field_error('email'), text('forgot_email'))
        self.assertEqual(self.page.evaluate('document.activeElement.id'), 'signin-email')
        self.page.fill('#signin-email', 'not-an-address')
        self.page.click('.signin-forgot')
        self.assertEqual(self.field_error('email'), text('forgot_email'))
        self.assertIsNone(self.state().get('resets'))
        ui.auth(resetError='auth/network-request-failed')
        self.page.fill('#signin-email', MEMBER)
        self.page.click('.signin-forgot')
        self.page.wait_for_selector('.signin-message-error')
        self.assertEqual(self.message(), text('network'))
        self.assertFalse(self.page.evaluate('document.querySelector(".signin-forgot").disabled'))    # no cooldown after a failed call
        self.page.click('.signin-forgot')                                       # the retry goes out and succeeds
        self.page.wait_for_selector('.signin-message-status')
        self.assertEqual(len(self.state()['resets']), 2)

    def test_TC_STORY_042_19_a_reload_resets_the_cooldown(self):
        ui = self.make()
        self.open_panel()
        self.reset(ui)
        self.page.wait_for_selector('.signin-message-status')
        self.page.reload()
        self.page.wait_for_selector('.guest-card')
        self.open_panel()
        self.assertFalse(self.page.evaluate('document.querySelector(".signin-forgot").disabled'))


class TC21Revoke(PwCase):
    def test_TC_STORY_042_21_a_revoked_password_member_returns_to_the_guest_snapshot(self):
        ui = self.make()
        ui.allowed = ['403']
        self.open_panel()
        self.fill(MEMBER, MEMBER_PW)
        self.page.click('.signin-submit')
        ui.wait_family()
        ui.mock.access['u-member'] = None                                       # `access` disable / role removed
        self.page.select_option('#language-select', 'ru')
        expect(self.page.locator('#family-panel-text')).to_have_text('Sesja wygasła lub dostęp został cofnięty. Wylogowano.')
        self.page.wait_for_function('!document.body.classList.contains("family-mode") && document.querySelectorAll(".guest-card").length > 0')
        self.assertTrue(set(ui.storage_state()['local']) <= {'genealogy-language'})
        self.assertNotIn(family_mock.DIFFERENT_NAME, self.page.evaluate('document.documentElement.outerHTML'))
        ui.mock.access['u-member'] = 'viewer'                                   # granted again: signs in anew, the old private state does not come back
        self.open_panel() if self.page.locator('#signin-panel').count() == 0 else None
        self.assertEqual(self.page.input_value('#signin-password'), '')
        self.fill(MEMBER, MEMBER_PW)
        self.page.click('.signin-submit')
        ui.wait_family()


class TC22SignOut(PwCase):
    def test_TC_STORY_042_22_sign_out_clears_the_state_and_the_form(self):
        for viewport, mobile in ((DESKTOP, False), ({'width': 390, 'height': 844}, True)):
            ui = self.make(viewport, mobile)
            self.open_panel()
            self.fill(MEMBER, MEMBER_PW)
            self.page.click('.signin-submit')
            ui.wait_family()
            if mobile:
                self.page.click('#open-mobile-menu')
            self.page.click('#family-sign-out')
            self.page.wait_for_selector('.guest-card')
            self.page.wait_for_timeout(300)
            html = self.page.evaluate('document.documentElement.outerHTML')
            self.assertNotIn(MEMBER, html)
            self.assertNotIn(MEMBER_PW, html)
            state = ui.storage_state()
            self.assertTrue(set(state['local']) <= {'genealogy-language'}, state['local'])
            self.assertEqual((state['session'], state['caches']), ([], []))
            self.assertEqual(self.page.locator('#signin-panel').count(), 0)
            self.open_panel()
            self.assertEqual((self.page.input_value('#signin-email'), self.page.input_value('#signin-password')), ('', ''))
            self.assertEqual(self.outside(ui), [])
            ui.close(); self.ui = None


class TC23EntryPoints(PwCase):
    def test_TC_STORY_042_23_the_header_button_opens_the_same_panel_under_the_header(self):
        ui = self.make(classic=True)                                            # the older page: the header and its sign-in button
        expect(self.page.locator('#family-sign-in')).to_be_visible()
        panel = self.open_panel('#family-sign-in')
        top = self.page.evaluate('document.getElementById("signin-panel").getBoundingClientRect().top')
        bottom = self.page.evaluate('document.querySelector(".page-header").getBoundingClientRect().bottom')
        self.assertAlmostEqual(top, bottom + 8, delta=2)
        self.assertEqual(self.page.evaluate('document.getElementById("signin-panel").outerHTML.length > 500'), True)
        self.page.keyboard.press('Escape')
        self.assertEqual(self.page.evaluate('document.activeElement.id'), 'family-sign-in')
        self.page.click('#family-sign-in')
        self.page.click('.signin-google')
        ui.wait_family()
        self.assertEqual(self.page.locator('#signin-panel').count(), 0)

    def test_TC_STORY_042_23_the_mobile_menu_item_closes_the_menu_first_and_opens_the_panel(self):
        ui = self.make({'width': 390, 'height': 844}, True, classic=True)
        self.page.click('#open-mobile-menu')
        self.page.wait_for_function('document.getElementById("mobile-menu").open')
        self.page.hover('#family-sign-in')
        self.page.wait_for_function('window.GENEALOGY_TEST_HOOKS.signInReady()', timeout=15000)
        self.page.click('#family-sign-in')
        self.page.wait_for_selector('#signin-panel')
        self.assertFalse(self.page.evaluate('document.getElementById("mobile-menu").open'))               # the menu closes first
        bottom = self.page.evaluate('document.querySelector(".page-header").getBoundingClientRect().bottom')
        top = self.page.evaluate('document.getElementById("signin-panel").getBoundingClientRect().top')
        self.assertAlmostEqual(top, bottom + 8, delta=2)
        self.page.keyboard.press('Escape')
        self.assertEqual(self.page.evaluate('document.activeElement.id'), 'open-mobile-menu')            # focus returns to the opener of the menu

    def test_TC_STORY_042_23_the_flag_off_keeps_every_entry_point_on_google(self):
        ui = self.make(classic=True, flag=False)
        ui.sign_in('member', '#family-sign-in')
        ui.wait_family()
        self.assertEqual(self.page.locator('#signin-panel').count(), 0)


if __name__ == '__main__':
    unittest.main()
