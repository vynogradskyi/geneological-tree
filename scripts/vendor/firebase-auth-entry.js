/* Entry of the Firebase Web SDK copy of the site (STORY-027): only what the family sign-in needs
   (app + Google sign-in through a popup + e-mail/password sign-in and the reset e-mail (STORY-042) + ID token). Built into web/vendor/firebase-auth.js by
   scripts/build_vendor_firebase.sh. The page talks to it only through window.GenealogyFirebase. */
import {initializeApp} from 'firebase/app';
import {getAuth, GoogleAuthProvider, signInWithPopup, signInWithEmailAndPassword, sendPasswordResetEmail, signOut, onAuthStateChanged} from 'firebase/auth';

const account = user => user ? {uid: user.uid, email: user.email || null, name: user.displayName || null} : null;

window.GenealogyFirebase = {
  connect(config) {
    const auth = getAuth(initializeApp(config));
    return {
      /* callback(account | null): once with the restored session (or none), then at every change. */
      onChange: callback => onAuthStateChanged(auth, user => callback(account(user))),
      async signIn() {
        const provider = new GoogleAuthProvider();
        provider.setCustomParameters({prompt: 'select_account'});
        try { return account((await signInWithPopup(auth, provider)).user); }
        catch (error) { throw Object.assign(new Error(error.message), {code: error.code}); }
      },
      /* STORY-042: no gesture is needed (no popup). Only the error code leaves this file, never the message (it may name the address). */
      async signInWithPassword(email, password) {
        try { return account((await signInWithEmailAndPassword(auth, email, password)).user); }
        catch (error) { throw Object.assign(new Error(error.code), {code: error.code}); }
      },
      async sendPasswordReset(email) {
        try { await sendPasswordResetEmail(auth, email); }
        catch (error) { throw Object.assign(new Error(error.code), {code: error.code}); }
      },
      signOut: () => signOut(auth),
      /* ID token of the current user; force: ask the server for a fresh one. */
      token: force => auth.currentUser ? auth.currentUser.getIdToken(!!force) : Promise.resolve(null)
    };
  }
};
