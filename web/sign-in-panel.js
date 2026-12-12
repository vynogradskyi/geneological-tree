/* The sign-in panel (STORY-042; design: sdlc/design-rules.md, "Sign-in panel"). One panel for every place that starts a sign-in:
   Google first, then the e-mail and password form with "forgot password". It exists in the DOM only while it is open, makes no
   request by itself (the page gives it the actions), keeps nothing in the browser storage (typed e-mail and the reset cooldown
   live in this module's memory only; the password lives in the field only) and has no sign-up control.

   const panel = GenealogySignInPanel.create({
     t,                          text(PL key, values) in the language of the page
     language: () => 'pl',       language of the page (set as `lang` of the panel)
     anchorBottom: () => px,     bottom edge of the control row (guest) or of the header the panel opens under
     inertTargets: () => [els],  the tree: made inert while the panel is open
     onGoogle(),                 called inside the click of the Google button (the pop-up must open in that task, BUG-009)
     onPassword(email, password) -> {ok:true} | {error: 'credentials'|'toomany'|'network'|'config'|'noaccess'|'failed'}
     onReset(email)              -> resolves, or rejects with {type: 'toomany'|'network'|'config'|'failed'}
     onIntent()                  the user shows intent to sign in inside the panel (pointer, focus, touch): preload the SDK
     onToggle(open, opener)      the opener's aria-expanded and similar
   });
   panel.toggle(opener) / open(opener) / close() / closeSilently()   open, close with focus back, close after a successful sign-in
   panel.relabel()             the language changed: texts are set again in place (no element is recreated, values and caret stay)
   panel.show(key, kind)       message of the slot: key is a PL text of the dictionary; kind 'error' | 'status'
   panel.setBusy(bool)         a sign-in of the page is running (Google pop-up): Google and the form wait
   panel.clear()               sign-out: typed e-mail and password are dropped, the panel is closed
   panel.isOpen */
window.GenealogySignInPanel = (() => {
  const COOLDOWN_SECONDS = 60;
  const MESSAGES = {  // message key -> [PL text, kind]; stored as the key, so a language change translates it in place
    credentials: ['Nieprawidłowy adres e-mail lub hasło.', 'error'],
    toomany: ['Zbyt wiele prób logowania. Spróbuj ponownie za kilka minut.', 'error'],
    network: ['Brak połączenia. Sprawdź sieć i spróbuj ponownie.', 'error'],
    noaccess: ['To konto nie ma dostępu do drzewa rodzinnego. Wylogowano.', 'error'],
    failed: ['Logowanie nie powiodło się. Spróbuj ponownie.', 'error'],
    config: ['Logowanie jest niedostępne.', 'error'],
    sent: ['Jeśli ten adres ma konto, wysłaliśmy wiadomość z linkiem do ustawienia nowego hasła.', 'status']
  };
  const FIELD_ERRORS = {emailEmpty: 'Wpisz adres e-mail.', emailBad: 'Sprawdź adres e-mail.', passwordEmpty: 'Wpisz hasło.', forgotEmail: 'Wpisz adres e-mail, na który wysłać link.'};
  const looksLikeAddress = value => /^[^\s@]+@[^\s@]+$/.test(value);

  function create(options) {
    const {t} = options, doc = options.doc || document, now = options.now || (() => Date.now());
    let open = false, opener = null, focusBack = null, scrim = null, root = null, dom = null, entry = false, guard = false, busy = false, pageBusy = false;
    let email = '', cooldownUntil = 0, ticker = null, resetting = false;
    let message = null;       // {text: PL text of the dictionary, kind}
    let emailError = null, passwordError = null;  // keys of FIELD_ERRORS
    let resizeWatch = null;

    const el = (tag, className, attributes = {}) => {
      const node = doc.createElement(tag);
      if (className) node.className = className;
      for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
      return node;
    };

    function build() {
      scrim = el('div', 'signin-scrim', {'aria-hidden': 'true'});
      root = el('div', 'signin-panel', {id: 'signin-panel', role: 'dialog', 'aria-labelledby': 'signin-heading', 'data-i18n-ignore': ''});
      const heading = el('h2', 'signin-heading', {id: 'signin-heading'});
      const google = el('button', 'signin-google', {type: 'button'});
      const separator = el('div', 'signin-separator', {role: 'separator'});
      const separatorWord = el('span');
      separator.append(separatorWord);
      const form = el('form', 'signin-form', {novalidate: '', id: 'signin-form'});
      const emailLabel = el('label', 'signin-label', {for: 'signin-email'});
      const emailInput = el('input', 'signin-input', {id: 'signin-email', name: 'username', type: 'email', autocomplete: 'username', inputmode: 'email',
        autocapitalize: 'none', autocorrect: 'off', spellcheck: 'false', enterkeyhint: 'next'});
      const emailMessage = el('div', 'signin-field-error', {id: 'signin-email-error'});
      const passwordLabel = el('label', 'signin-label', {for: 'signin-password'});
      const passwordBox = el('div', 'signin-password');
      const passwordInput = el('input', 'signin-input', {id: 'signin-password', name: 'password', type: 'password', autocomplete: 'current-password', enterkeyhint: 'go',
        autocapitalize: 'none', autocorrect: 'off', spellcheck: 'false'});
      const toggle = el('button', 'signin-toggle', {type: 'button'});
      passwordBox.append(passwordInput, toggle);
      const passwordMessage = el('div', 'signin-field-error', {id: 'signin-password-error'});
      const slot = el('div', 'signin-slot', {id: 'signin-slot', 'aria-live': 'polite', 'aria-atomic': 'true'});
      const submit = el('button', 'signin-submit', {type: 'submit'});
      const forgot = el('button', 'signin-forgot', {type: 'button'});
      form.append(emailLabel, emailInput, emailMessage, passwordLabel, passwordBox, passwordMessage, slot, submit, forgot);
      const close = el('button', 'signin-close', {type: 'button'});
      root.append(heading, google, separator, form, close);  // the close button is last in the DOM (focus order) and top right by CSS
      dom = {heading, google, separatorWord, form, emailLabel, emailInput, emailMessage, passwordLabel, passwordInput, toggle, passwordMessage, slot, submit, forgot, close};

      scrim.addEventListener('click', event => { event.preventDefault(); event.stopPropagation(); });  // a tap on the scrim never closes the panel (nothing typed is lost)
      google.addEventListener('click', () => { if (!busy && !pageBusy) options.onGoogle(); });
      close.addEventListener('click', () => api.close());
      toggle.addEventListener('click', () => { passwordInput.type = passwordInput.type === 'password' ? 'text' : 'password'; paintToggle(); });
      emailInput.addEventListener('input', () => { email = emailInput.value; });
      form.addEventListener('submit', event => { event.preventDefault(); submitForm(); });
      forgot.addEventListener('click', () => sendReset());
      for (const target of [google, emailInput, passwordInput, submit]) for (const type of ['pointerenter', 'focus', 'touchstart']) target.addEventListener(type, () => options.onIntent?.(), {passive: true});
    }

    function paintToggle() {
      const shown = dom.passwordInput.type === 'text';
      dom.toggle.textContent = t(shown ? 'Ukryj' : 'Pokaż');
      dom.toggle.setAttribute('aria-label', t(shown ? 'Ukryj hasło' : 'Pokaż hasło'));
    }
    function paintField(input, box, key, errorId) {
      box.textContent = key ? t(FIELD_ERRORS[key]) : '';
      box.hidden = !key;
      if (key) { input.setAttribute('aria-invalid', 'true'); input.setAttribute('aria-describedby', errorId); }
      else { input.removeAttribute('aria-invalid'); input.removeAttribute('aria-describedby'); }
    }
    function paintMessage() {
      dom.slot.replaceChildren();
      if (!message) return;
      const p = el('p', `signin-message signin-message-${message.kind}`, {role: message.kind === 'error' ? 'alert' : 'status'});
      const icon = el('span', 'signin-icon', {'aria-hidden': 'true'});
      icon.textContent = message.kind === 'error' ? '!' : '✓';
      p.append(icon, doc.createTextNode(' ' + t(message.text)));
      dom.slot.append(p);
    }
    function remaining() { return Math.max(0, Math.ceil((cooldownUntil - now()) / 1000)); }
    function paintForgot() {
      const seconds = remaining(), label = t('Nie pamiętasz hasła?');
      dom.forgot.replaceChildren();
      if (seconds > 0) {  // the countdown is for the eyes: the accessible name stays the plain label, the status is read once through the slot
        const span = el('span', 'signin-countdown', {'aria-hidden': 'true'});
        span.textContent = t('Wyślij ponownie za {n} s', {n: seconds});
        dom.forgot.append(span);
        dom.forgot.setAttribute('aria-label', label);
      } else { dom.forgot.textContent = label; dom.forgot.removeAttribute('aria-label'); }
      dom.forgot.disabled = seconds > 0 || busy || resetting || pageBusy;
    }
    function paintBusy() {
      dom.form.setAttribute('aria-busy', busy || resetting ? 'true' : 'false');
      dom.submit.textContent = t(busy ? 'Logowanie…' : 'Zaloguj się');
      dom.submit.disabled = busy || resetting || pageBusy;
      dom.google.disabled = busy || resetting || pageBusy;
      dom.emailInput.readOnly = busy || resetting; dom.passwordInput.readOnly = busy || resetting;
      paintForgot();
    }
    function paint() {
      if (!open) return;
      root.lang = options.language();
      dom.heading.textContent = t('Logowanie');
      dom.google.textContent = t('Zaloguj się przez Google');
      dom.separatorWord.textContent = t('lub');
      dom.emailLabel.textContent = t('Adres e-mail');
      dom.passwordLabel.textContent = t('Hasło');
      dom.close.textContent = '×'; dom.close.setAttribute('aria-label', t('Zamknij'));
      paintToggle();
      paintField(dom.emailInput, dom.emailMessage, emailError, 'signin-email-error');
      paintField(dom.passwordInput, dom.passwordMessage, passwordError, 'signin-password-error');
      paintMessage();
      paintBusy();
    }

    function place() {
      if (!open) return;
      const top = Math.round(options.anchorBottom() + 8);
      root.style.setProperty('--signin-top', top + 'px');
      root.style.top = top + 'px';
    }
    function tick() {
      if (!open) return;
      paintForgot();
      if (remaining() === 0 && ticker) { clearInterval(ticker); ticker = null; }
    }
    function startTicker() { if (!ticker && remaining() > 0) ticker = setInterval(tick, 1000); }

    function setMessage(key) { message = key ? {text: MESSAGES[key][0], kind: MESSAGES[key][1], key} : null; paintMessage(); }
    function firstInvalid(fields) { for (const [key, input] of fields) if (key) { input.focus(); input.scrollIntoView?.({block: 'center'}); return true; } return false; }

    let epoch = 0;
    async function submitForm() {
      if (busy || resetting || pageBusy) return;
      const address = dom.emailInput.value.trim(), password = dom.passwordInput.value;
      emailError = !address ? 'emailEmpty' : !looksLikeAddress(address) ? 'emailBad' : null;   // only on submit, never on blur
      passwordError = !password ? 'passwordEmpty' : null;
      setMessage(null);
      paintField(dom.emailInput, dom.emailMessage, emailError, 'signin-email-error');
      paintField(dom.passwordInput, dom.passwordMessage, passwordError, 'signin-password-error');
      if (firstInvalid([[emailError, dom.emailInput], [passwordError, dom.passwordInput]])) return;
      busy = true; dom.passwordInput.type = 'password'; paintToggle(); paintBusy();
      const mine = epoch;
      let result;
      try { result = await options.onPassword(address, password); } catch { result = {error: 'failed'}; }
      busy = false;
      if (!open) return;
      if (mine !== epoch) { paintBusy(); return; }   // closed and reopened while waiting: this answer belongs to the earlier panel; the app already handled a success
      if (result?.ok) { api.closeSilently(); return; }
      dom.passwordInput.value = '';  // after any failed attempt: the password is gone, the e-mail stays
      setMessage(MESSAGES[result?.error] ? result.error : 'failed');
      paintBusy();
      dom.passwordInput.focus();
    }

    async function sendReset() {
      if (busy || resetting || pageBusy || remaining() > 0) return;
      const address = dom.emailInput.value.trim();
      passwordError = null; paintField(dom.passwordInput, dom.passwordMessage, null, '');
      if (!address || !looksLikeAddress(address)) {  // nothing is sent
        emailError = 'forgotEmail'; setMessage(null);
        paintField(dom.emailInput, dom.emailMessage, emailError, 'signin-email-error');
        dom.emailInput.focus();
        return;
      }
      emailError = null; paintField(dom.emailInput, dom.emailMessage, null, '');
      resetting = true; paintBusy();
      try {
        await options.onReset(address);
        cooldownUntil = now() + COOLDOWN_SECONDS * 1000;   // only a sent request starts the cooldown; a failed network call does not
        resetting = false;
        if (open) { setMessage('sent'); paintBusy(); startTicker(); }
      } catch (error) {
        resetting = false;
        if (open) { setMessage(error?.type === 'toomany' ? 'toomany' : error?.type === 'network' ? 'network' : error?.type === 'config' ? 'config' : 'failed'); paintBusy(); }
      }
    }

    function teardown() {
      if (dom) email = dom.emailInput.value;  // kept in memory for the next opening of this page (never in storage)
      open = false; resetting = false; epoch++;   // busy stays until the pending request answers: no second request while one is in flight
      if (ticker) { clearInterval(ticker); ticker = null; }
      resizeWatch?.disconnect(); resizeWatch = null;
      for (const node of options.inertTargets()) node.removeAttribute('inert');
      root?.remove(); scrim?.remove(); root = scrim = dom = null;
      message = null; emailError = passwordError = null;
      options.onToggle?.(false, opener);
    }
    function finish({returnFocus, viaPop}) {
      if (!open) return;
      const target = focusBack || opener;
      teardown();
      if (entry && !viaPop) { entry = false; guard = true; try { history.back(); } catch { guard = false; } }   // the opened entry is consumed: Back never meets a dead one
      if (viaPop) entry = false;
      if (returnFocus) target?.focus?.();
    }

    const api = {
      get isOpen() { return open; },
      open(from, returnTo) {
        if (open) return;
        opener = from || opener; focusBack = returnTo || opener;   // an opener inside the closed menu is not focusable: the focus goes to the menu button
        build(); open = true;
        doc.body.append(scrim, root);
        for (const node of options.inertTargets()) node.setAttribute('inert', '');
        dom.emailInput.value = email;
        place(); paint(); startTicker();
        if (typeof ResizeObserver === 'function' && options.anchorElement) { resizeWatch = new ResizeObserver(place); const anchor = options.anchorElement(); if (anchor) resizeWatch.observe(anchor); }
        try { history.pushState({signInPanel: true}, ''); entry = true; } catch { entry = false; }   // a state object only: no hash, no query, no address
        options.onToggle?.(true, opener);
        dom.google.focus();
      },
      close() { finish({returnFocus: true, viaPop: false}); },
      closeSilently() { finish({returnFocus: false, viaPop: false}); },
      toggle(from, returnTo) { if (open) api.close(); else api.open(from, returnTo); },
      relabel() { if (open) paint(); },
      show(key, kind) {
        if (!open) return;
        message = {text: MESSAGES[key] ? MESSAGES[key][0] : key, kind: kind || (MESSAGES[key] ? MESSAGES[key][1] : 'error')};
        paintMessage();
      },
      setBusy(value) { pageBusy = !!value; if (open) paintBusy(); },
      place,
      clear() {
        const was = open;
        if (was) finish({returnFocus: false, viaPop: false});
        email = ''; message = null;
      },
      /* Esc inside the panel: closes it, clears the password, hides it again, returns the focus (the e-mail stays for the next opening in this page). */
      escape() { if (!open) return false; dom.passwordInput.value = ''; dom.passwordInput.type = 'password'; api.close(); return true; }
    };
    doc.addEventListener('keydown', event => {
      if (event.key !== 'Escape' || !open || event.defaultPrevented) return;
      if (event.target instanceof Element && event.target.closest('select')) return;   // Esc of the language list closes the list only
      event.preventDefault(); api.escape();
    });
    window.addEventListener('popstate', () => {
      if (guard) { guard = false; return; }
      if (open) finish({returnFocus: true, viaPop: true});
    });
    window.addEventListener('resize', () => place());
    return api;
  }
  return {create, COOLDOWN_SECONDS};
})();
