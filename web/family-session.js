/* Sign-in of the family mode (STORY-027). The guest never reaches this module's network code: the Firebase Web SDK
   (a copy in web/vendor, decision Q9) and the web configuration (data/view/config.json) are requested only after
   the explicit "Sign in" or, for a browser where somebody has signed in before (decision Q3), at the start of the
   page. The only thing kept in the browser by this module is the non-secret flag `familyTree.signedIn`; the session
   itself belongs to the Firebase Auth storage of the SDK and is cleared by its signOut.

   session.flagged()      the flag is set (this browser has signed in and has not signed out)
   session.config()       the public web configuration {schema, firebase, api}
   session.restore()      load the SDK, wait for the stored session: account {uid, email, name} or null
   session.prepare()      load the configuration and the SDK and wait for the stored session (BUG-009): called on the intent of a
                          click (pointer, focus, touch), never on the page load; one load, a failure is retried by the next call
   session.ready          true when prepare() has finished: the SDK is there and can open the popup at once
   session.signInNow()    Google sign-in in a popup, to be called synchronously inside the click (Safari drops the user gesture
                          after any await or timer): account; throws SessionError ('notready' when prepare() has not finished)
   session.signIn()       prepare(), then signInNow(): for callers without a gesture (tests); never from a click handler
   session.signInWithPassword(email, password)  e-mail/password sign-in (STORY-042): needs no gesture, so it prepares by itself;
                          account; throws SessionError 'credentials' (wrong password, unknown, disabled or malformed: one type, so the page
                          cannot tell them apart), 'toomany', 'network', 'config', 'failed'. Neither value is kept here.
   session.sendReset(email)  the Firebase reset e-mail (STORY-042): resolves for an address with and without an account alike
                          ('credentials' codes are swallowed); throws 'toomany', 'network', 'config', 'failed'
   session.markSignedIn() the server has confirmed the right: set the flag, watch for sign-outs elsewhere
   session.signOut()      sign out of the SDK, remove the flag (the caller clears the page)
   session.token(force)   ID token of the current account (force: a fresh one) or null
   session.on(callback)   callback('signedout' | 'changed') when the sign-out happens in another tab or the account changes
   SessionError.type: cancelled | blocked | network | config | failed | notready | credentials | toomany */
window.GenealogyFamilySession = (() => {
  const FLAG = 'familyTree.signedIn';
  class SessionError extends Error {
    constructor(type, message, extra = {}) { super(message || type); this.name = 'SessionError'; this.type = type; Object.assign(this, extra); }
  }
  const CODES = {'auth/popup-closed-by-user': 'cancelled', 'auth/cancelled-popup-request': 'cancelled', 'auth/user-cancelled': 'cancelled',
    'auth/popup-blocked': 'blocked', 'auth/network-request-failed': 'network'};
  // STORY-042: every reason a password sign-in can be refused for an account (or the lack of one) is ONE type, as the page shows one text for all.
  const PASSWORD_CODES = {'auth/invalid-credential': 'credentials', 'auth/wrong-password': 'credentials', 'auth/user-not-found': 'credentials',
    'auth/invalid-email': 'credentials', 'auth/user-disabled': 'credentials', 'auth/missing-password': 'credentials', 'auth/invalid-login-credentials': 'credentials',
    'auth/too-many-requests': 'toomany', 'auth/network-request-failed': 'network'};
  const loadScript = url => new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = url; script.onload = resolve; script.onerror = () => reject(new SessionError('network', `Cannot load ${url}`));
    document.head.append(script);
  });
  const text = value => typeof value === 'string' && value.length > 0;

  function create(options = {}) {
    const storage = options.storage ?? window.localStorage, sdkUrl = options.sdkUrl || 'web/vendor/firebase-auth.js';
    const configUrl = options.configUrl || 'data/view/config.json', load = options.loadScript || loadScript;
    const fetchImpl = options.fetchImpl || ((...args) => window.fetch(...args)), sdk = options.sdk || (() => window.GenealogyFirebase);
    const listeners = new Set();
    let configPromise = null, clientPromise = null, client = null, user = null, active = false, first = null, ready = false;
    const flagged = () => { try { return storage.getItem(FLAG) === '1'; } catch { return false; } };
    const setFlag = on => { try { on ? storage.setItem(FLAG, '1') : storage.removeItem(FLAG); } catch {} };
    const emit = event => { if (event === 'signedout' || event === 'changed') active = false; for (const callback of listeners) callback(event); };

    function config() {
      configPromise ||= (async () => {
        let value;
        try {
          const response = await fetchImpl(configUrl);
          if (!response.ok) throw new SessionError('config', `HTTP ${response.status}`);
          value = await response.json();
        } catch (error) { throw error instanceof SessionError ? error : new SessionError('network', error.message); }
        const f = value?.firebase;
        let base = null;
        try { base = new URL(value?.api?.baseUrl); } catch {}
        if (!base || base.protocol !== 'https:' || base.pathname !== '/' || base.search || base.hash || base.username || base.origin !== value.api.baseUrl.replace(/\/$/, '')) throw new SessionError('config', 'The API address must be an https origin');
        if (!f || !['apiKey', 'authDomain', 'projectId', 'appId', 'storageBucket'].every(key => text(f[key])) || !text(value.api?.baseUrl)) throw new SessionError('config', 'Invalid web configuration');
        return value;
      })();
      configPromise.catch(() => { configPromise = null; });
      return configPromise;
    }

    function connect() {
      clientPromise ||= (async () => {
        const settings = await config();
        if (!sdk()) await load(sdkUrl);
        if (!sdk()) throw new SessionError('failed', 'The SDK did not start');
        client = sdk().connect(settings.firebase);
        first = new Promise(resolve => {
          let started = false;
          client.onChange(account => {
            const previous = user; user = account;
            if (!started) { started = true; ready = true; resolve(account); return; }
            if (active && !account) emit('signedout');
            else if (active && previous && account && previous.uid !== account.uid) emit('changed');
          });
        });
        return client;
      })();
      clientPromise.catch(() => { clientPromise = null; });
      return clientPromise;
    }

    window.addEventListener?.('storage', event => { if (event.key === FLAG && event.newValue === null && active) emit('signedout'); });

    return {
      flagged, config, on: callback => { listeners.add(callback); return () => listeners.delete(callback); },
      get user() { return user; },
      /* `first` only waits for the SDK to report the stored session once; the answer is the account of now, so after a
         sign-out or another sign-in an earlier account is never given again. */
      async restore() {
        await connect();
        await first;
        const account = user;
        if (!account) setFlag(false);
        return account;
      },
      get ready() { return ready; },
      async prepare() {
        await connect();
        await first;
      },
      /* The popup has to be opened in the task of the click: client.signIn() is called before the first await. */
      async signInNow() {
        if (!ready) throw new SessionError('notready', 'The sign-in is not prepared yet');
        try { user = await client.signIn(); }
        catch (error) { throw new SessionError(CODES[error.code] || 'failed', error.message, {code: error.code}); }
        return user;
      },
      async signIn() {
        await this.prepare();
        return this.signInNow();
      },
      async signInWithPassword(email, password) {
        if (!ready) await this.prepare();
        try { user = await client.signInWithPassword(email, password); }
        catch (error) { throw new SessionError(PASSWORD_CODES[error.code] || 'failed', error.code || 'failed', {code: error.code}); }
        return user;
      },
      async sendReset(email) {
        if (!ready) await this.prepare();
        try { await client.sendPasswordReset(email); }
        catch (error) {
          const type = PASSWORD_CODES[error.code] || 'failed';
          if (type !== 'credentials') throw new SessionError(type, error.code || 'failed', {code: error.code});  // an unknown or malformed address looks like a sent one
        }
      },
      markSignedIn() { setFlag(true); active = true; },
      async signOut() {
        const had = !!user;
        active = false; setFlag(false); user = null;
        if (client && had) { try { await client.signOut(); } catch {} }
      },
      async token(force) { return client ? client.token(!!force) : null; }
    };
  }
  return {create, FLAG, SessionError};
})();
