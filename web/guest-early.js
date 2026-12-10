/* Guest view, early decision (STORY-039): runs as the first script of the body, before the first paint, so a guest of the static
   snapshot does not see the page of the other modes first. It only sets the class that web/guest-view.css needs; web/app.js
   confirms it (guestView.enter) or removes it (guestView.leave) for the family mode, the local editor and the older page.
   If the page code fails or never answers, the class is removed again, so the page is never left half-styled. */
(function () {
  var body = document.body, remove = function () { body.classList.remove('guest-view'); };
  var signedBefore = false;
  try { signedBefore = localStorage.getItem('familyTree.signedIn') === '1'; } catch (error) { /* storage blocked: a guest */ }
  if (signedBefore) return;  // the offline package (file://) is a guest view too since STORY-040
  body.classList.add('guest-view');
  window.addEventListener('error', function (event) {
    if (/\/web\/[^/]+\.js/.test(event.filename || '')) remove();
  });
  window.addEventListener('load', function () {
    setTimeout(function () { if (!window.GenealogyGuestBooted) remove(); }, 8000);
  });
}());
