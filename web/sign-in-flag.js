/* The switch of the e-mail/password sign-in (STORY-042). false: the sign-in buttons start the Google pop-up at once, as before, and no panel
   exists. true: they open the sign-in panel (web/sign-in-panel.js). Turned on by the owner as the LAST step of the release, after the e-mail/password
   provider is enabled in the Firebase console (sdlc/deploy.md, "E-mail and password sign-in"). Rollback: set it back to false and publish. */
window.GenealogySignInFlag = {emailPassword: false};
