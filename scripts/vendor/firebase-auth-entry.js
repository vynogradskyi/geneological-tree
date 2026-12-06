/* Entry of the Firebase Web SDK copy of the site (STORY-027): only what the family sign-in needs
   (app + Google sign-in through a popup + ID token). Built into web/vendor/firebase-auth.js by
   scripts/build_vendor_firebase.sh. The page talks to it only through window.GenealogyFirebase. */
import {initializeApp} from 'firebase/app';
import {getAuth, GoogleAuthProvider, signInWithPopup, signOut, onAuthStateChanged} from 'firebase/auth';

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
      signOut: () => signOut(auth),
      /* ID token of the current user; force: ask the server for a fresh one. */
      token: force => auth.currentUser ? auth.currentUser.getIdToken(!!force) : Promise.resolve(null)
    };
  }
};
