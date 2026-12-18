/* The switch of the editing of person Details on the site (STORY-045). false: nothing of the editing exists on the page - no "Edytuj"
   button, no request for the editing code, no write request. The code (web/details-write.js, web/details-edit.js, web/details-edit.css) is
   requested only in the family mode, for an account that the server says may edit the tree, with the switch on and on one of `hosts`.
   `hosts` are the two addresses of the site that the platform API accepts a PUT from (the CORS list of platform-api); any other address,
   a local copy included, never gets the editing, even with the switch on.
   Turned on by the owner on 18.12.2026 as the LAST step of the release, after the platform got the details write on (sdlc/deploy.md, "Details editing on
   the site (STORY-045)"). Rollback: set it back to false and publish. */
window.GenealogyDetailsEditFlag = {enabled: true, hosts: ['family-tree.vynogradskyi.com', 'familytree-9505c.web.app']};
