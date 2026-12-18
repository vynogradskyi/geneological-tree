# Site regression test cases

Updated: 27.11.2026, qa-tester. The reference is the behavior of the working copy on this date (owner decision: a light card highlights the lineage, a dark card opens the details).

The purpose of the set is that future development and code review do not break what now works the way the owner wants. Every case has an ID; the automated tests are named by the same IDs (`test_TC_…`).

## How to use

| When | What to run |
|---|---|
| Before a commit and in the code review of any task | `sh tests/run_all.sh` — all automated tests (≈1–2 min) |
| Before a release and after a deploy | the manual cases of the manual-checks table at the end for the affected area + the production smoke (M-PROD) |
| Automatically | GitHub Actions before every deploy: if any test fails, nothing is published |

One-time setup on a Mac: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt playwright`. The browser tests use the installed Google Chrome; if it is missing — `.venv/bin/python -m playwright install chromium`. The browser window can be shown: `E2E_HEADED=1 .venv/bin/python tests/test_e2e.py`. A synthetic site for manual checking: `.venv/bin/python tests/e2e_site.py` → <http://127.0.0.1:8765>.

All tests work only on synthetic data (`tests/fixtures/e2e/`, `examples/`). Real family data, photos and accounts do not get into the tests.

### Maintenance rules
1. A task that changes behavior updates the affected cases here and the corresponding tests in the same change. The reviewer checks that a test was changed deliberately and not weakened to get a green run.
2. Deleting or weakening a test without the owner's instruction is not allowed. A failing test = a regression until proven otherwise.
3. The layout reference `tests/golden/e2e-layout.json` is updated only on an agreed change of geometry: `UPDATE_GOLDEN=1 node tests/test_layout_golden.cjs`, the difference is shown in the task.
4. A new defect → first a test that reproduces it, then the fix.
5. Manual checks are recorded in the task and in `sdlc.md` with the environment, width, language and mode; what was not checked is stated explicitly.

Legend: **E2E** — `tests/test_e2e.py` (Chrome), **U** — a Node/Python test, **M** — manual. Default environments: desktop 1280×800, guest, Polish.

## 1. Loading and the tree

| ID | Scenario and steps | Expected result | Auto |
|---|---|---|---|
| TC-LOAD-01 | Open the site as a guest | Tab title "Moje drzewo genealogiczne · ‹main person›"; the line "N osób · M pokolenia"; the author; the status "Wersja tylko do odczytu"; "Jestem z rodziny", "Pobierz PDF" and the button with the main person's name are visible; no JS errors and no HTTP responses ≥ 400 | E2E |
| TC-TREE-01 | Compare the cards with the records | Each person has exactly one card; cards do not overlap; the mother is to the left of the father; a child is below the parents | E2E, U `test_family_layout` |
| TC-TREE-02 | Dates on cards | Full date `DD.MM.YYYY`; living — `…`; status unknown — `?`; deceased without dates — `? – ?`; the date note in parentheses | E2E, U `test_dates` |
| TC-TREE-03 | Names, photos, captions | No name — "Imię nieznane"; without a photo — initials and "brak zdjęcia"; with a photo — the image; maiden name "z domu …", occupation under the name; branch class root/mother/father | E2E |
| TC-TREE-04 | Generation scale | Generation marks on the left with global numbering, with no gaps and no overlaps when zooming | E2E, U `test_generation_scale` |
| TC-TREE-05 | Lines | Parenthood lines (a gradient of branch colors), marriage lines and sibling lines are drawn | E2E, U `test_line_routing`, `test_branch_colors` |
| TC-TREE-06 | Reference of the automatic layout | Positions, generations, branches, colors, the order of rows and the lineage lines of the synthetic tree match the reference | U `test_layout_golden` |
| TC-TREE-07 | Layout rules in extreme cases | A child on the axis of the parents; side branches in their own area; independent families are not pulled toward the main person; former spouses are not merged; when the order fails after projection, the original order of the family areas is used with the same constraints; determinism | U `test_family_layout`, `test_display_preferences` |

For STORY-019 the original failure on 133 nodes was reproduced locally before the fix, on data excluded from Git. An independent public synthetic example checks the use of the additional order, the geometry and determinism; the former algorithm may find a solution for it after permutations. The exact reproduction of the original failure remains a local check; real family facts are not moved into fixtures.

## 2. Lineage highlight

| ID | Scenario and steps | Expected result | Auto |
|---|---|---|---|
| TC-LIN-01 | Click a light card | The details card does **not** open; the selected card gets a gold frame (`aria-current`); all direct ancestors and descendants turn dark, without side relatives; highlight lines and the button "Wyczyść podświetlenie" appear; an announcement for the screen reader | E2E, U `test_lineage` |
| TC-LIN-02 | Click a dark card | The details card of that person opens; the person becomes selected | E2E |
| TC-LIN-03 | Reset | "Wyczyść podświetlenie" and Escape remove the highlight, the button hides | E2E |
| TC-LIN-04 | Keyboard | Enter on a light card highlights, a second Enter opens the details | E2E |

## 3. Person card

| ID | Scenario and steps | Expected result | Auto |
|---|---|---|---|
| TC-DET-01 | Open the mother (status unknown) | Facts: date/place of birth, "nieustalony", date of death `?`, place "nieznane"; "z domu"; relations: mother, father, all spouses, children, brothers/sisters; a line about the divorce | E2E |
| TC-DET-02 | Living and deceased | A living person has no death fields; a deceased one has "osoba zmarła", the date and place of death | E2E |
| TC-DET-03 | Click a relative | The relative's card opens, the dialog stays open | E2E |
| TC-DET-04 | Photo attribution ⓘ | The icon is only on photos with a license; a click opens the attribution; links open in a new tab with `rel="noopener noreferrer"`; Escape closes only the sources | E2E |
| TC-DET-05 | Photo | "Powiększ zdjęcie" opens the photo large, × closes it | E2E |
| TC-DET-06 | Text safety | HTML in notes/names is shown as text and is not executed | E2E |
| TC-DET-07 | Open question | The section "Do wyjaśnienia" with the text of the question; dates `? – ?` | E2E |
| TC-DET-08 | Closing | × and Escape close; the focus returns to the card in the tree | E2E |
| TC-DET-09 | Guest | The buttons Edit and "Pobierz zmiany" are hidden | E2E |

## 4. Search

| ID | Scenario and steps | Expected result | Auto |
|---|---|---|---|
| TC-SRCH-01 | Type "lodzk" | All Łódzka/Łódzki are found, including by maiden name, ignoring diacritics; the result shows dates and "z domu" | E2E |
| TC-SRCH-02 | Select a result | The person is highlighted (the details do not open), the card is in the center of the screen and in focus, the field is cleared, the list is closed | E2E |
| TC-SRCH-03 | No matches / keys | "Nie znaleziono osoby."; Escape closes the list; Enter selects the first result | E2E |
| TC-SRCH-04 | Search by year of birth | Finds the person by the year | E2E |

## 5. Languages PL / RU / EN

| ID | Scenario and steps | Expected result | Auto |
|---|---|---|---|
| TC-I18N-01 | Switch the language in the header | The interface and the translated names are in the chosen language; the choice is kept after a reload; going back to PL restores Polish | E2E |
| TC-I18N-02 | Language in the person card | The facts and questions are in the chosen language; the selector in the card and in the header are in sync; the card does not close | E2E |
| TC-I18N-03 | No translation | Untranslated fields stay Polish; dates, IDs and relations do not change | E2E, U `test_i18n` |
| TC-I18N-04 | Completeness of dictionaries | All page texts and all `t('…')` exist in RU and EN; the keys of the three dictionaries match; the `{value}` placeholders are kept; `locale-bundle.js` corresponds to the JSON | U `test_contracts` |
| TC-I18N-05 | `?lang=` in the address (STORY-043) | Only exact lower-case `pl`/`ru`/`en`/`uk` is accepted; a valid value beats the saved choice, which beats `pl`, and is saved (a fallback or the default is not); the address always holds one `lang=<shown>` (other parameters and the hash kept), written with `replaceState` at start and after a change; a copied address opens in the same language; no request is added; `file://` and the local editor work | E2E `LanguageInAddress` (TC-STORY-043-01…07), U `test_language_url` |

## 6. Tree navigation

| ID | Scenario and steps | Expected result | Auto |
|---|---|---|---|
| TC-VIEW-01 | + / − | The scale changes in steps of 25%/20%, with a percent caption; maximum 250% | E2E |
| TC-VIEW-02 | "Całe drzewo" | All cards fit into the tree area | E2E |
| TC-VIEW-03 | Main person button | Scale 100%, the main person is in the visible area | E2E |
| TC-VIEW-04 | Dragging the background | The tree moves; nothing is selected and nothing opens | E2E |
| TC-VIEW-05 | Wheel / Ctrl+wheel | The wheel scrolls, Ctrl/⌘+wheel zooms | E2E |

## 7. Cards do not move

| ID | Scenario and steps | Expected result | Auto |
|---|---|---|---|
| TC-LAY-01 | Drag a card with the mouse | The tree moves, the card stays in place; the details do not open. There is no manual placement of cards (removed 27.11.2026) | E2E |

## 8. PDF

| ID | Scenario and steps | Expected result | Auto |
|---|---|---|---|
| TC-PDF-01 | "Pobierz PDF" | `moje-drzewo-genealogiczne.pdf` is downloaded (a valid PDF); the button is active again | E2E |
| TC-PDF-02 | Content of the PDF | All cards, photos with the right proportions, lines, the legend `?`/`…`; the text in the chosen language | M, partly U `test_card_view` |

## 9. Read-only site

| ID | Scenario and steps | Expected result | Auto |
|---|---|---|---|
| TC-RO-01 | Open the site, open a card, the menu | No sign-in, no Edit button, no card placement and no ZIP export; the menu has "Wersja tylko do odczytu" | E2E (TC-LOAD-01, TC-DET-09), U `test_hosted_build` |
| TC-STORE-01 | Language JSONs in `Data/Information` | The RU/EN copies are complete and match PL in facts; a manual edit of a text in a copy becomes a translation; a changed fact in a copy is rejected; a manual edit of PL marks the old translations as outdated | U `test_family_store` |
| TC-STORE-02 | Saving in the local editor | All three files of `Data/Information`, the journal in `Data/Project` and the offline snapshot are updated; a backup in `Data/Backups/editor`; on an error nothing changes | U `test_editor` |

## 10. Mobile version

| ID | Scenario and steps | Expected result | Auto |
|---|---|---|---|
| TC-MOB-01 | 390×844, touch | No horizontal page scroll; quick buttons at the bottom; the main person is visible; "Menu" contains the language, PDF, search | E2E |
| TC-MOB-02 | Search from the menu | A separate search window; choosing a result closes the window and highlights the person | E2E |
| TC-MOB-03 | Touches on cards | The first touch highlights, the second opens the bottom sheet; "Rozwiń" expands; "Pokaż w drzewie" closes | E2E |
| TC-MOB-04 | 320×640 | No horizontal scroll; the main person and "Menu" are visible | E2E |
| TC-MOB-05 | Low landscape 844×390 | Mobile mode, scale 75%, the main person is visible | E2E |
| TC-MOB-06 | Narrow window with a mouse 700×900; ordinary desktop 1280×800 | The narrow window — the mobile layout without horizontal scroll; the desktop — not mobile | E2E |

## 11. Build and publishing

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-BLD-01 | Every file connected in `index.html` | It exists and is in the publishing `ASSETS`; every `web/*.js` is connected; the ids used by scripts exist and are unique | U `test_contracts` |
| TC-BLD-02 | CI build with data from Hosting | Data and photos are carried over unchanged by SHA-256; a substitution/extra files/path traversal stops the deploy; the example cannot replace the real site | U `test_hosted_build` |
| TC-BLD-03 | Local editor | Atomic saving, conflicts, backups, data checks | U `test_editor` |

## 12. Data change packages (`scripts/apply_family_changes.py`)

Synthetic data: `tests/fixtures/family-changes/`.

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-STORY-025-02 | Apply a package twice; a `before` conflict, a cycle, contradicting generations, a duplicate, a reserved ID; a source-of-truth lock | Old IDs and order are kept, siblings and marriages as sets, a backup before writing. A repeat is a NO-OP with no file writes. An operation enabled later is applied alone. Any refusal writes nothing. Without checkout writing is forbidden, `--dry-run` only reads | U `test_apply_family_changes` |
| TC-STORY-025-03 | Same-named sisters with different patronymics; an exact, a computed, an approximate date, a variant, a tradition, a burial | The sisters are different records, the patronymic is not copied. An approximate date and a variant go only to `*DateNote`, a computed date comes with a note. A burial does not become the place of death, the package does not set `isLiving: true`, fields outside the package do not change | U `test_apply_family_changes` |
| TC-STORY-025-04 | Four languages and the review journal | The PL/RU/EN/UK documents pass the schema, the facts match. EN keeps the Polish Latin spelling of names; RU has no Ukrainian letters and vice versa; an outdated translation of a changed field is removed. `updates` has before/after, the source, the ID and the backup; `renderStatus.pendingPersonIds` has the affected IDs; the questions have translations | U `test_apply_family_changes` |

## 13. Portraits in Cloud Storage (STORY-023)

Synthetic data: `tests/test_photo_inventory.py` (the tree), `tests/fixtures/family-photos/`, `tests/family-photos*.test.ts` and `tests/rules.test.ts` (the platform repository, Firestore/Storage emulators). Real photos are not used in the automated tests.

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-STORY-023-01 | Inventory and transfer of synthetic portraits to the emulator; download the objects, compare SHA-256 | The originals match by SHA-256, thumbnails exist, the documents `apps/familyTree/photos/{personId}` refer to the objects | U `test_photo_inventory`; E `family-photos.emulator.test.ts` (platform) |
| TC-STORY-023-02 | A repeated run; an interruption and a resume; a substituted file or object | No duplicates; the result is complete; a substitution stops the transfer (code 1) with a report, the documents are not written | E `family-photos.emulator.test.ts`, U `family-photos.test.ts` (platform) |
| TC-STORY-023-03 | Rules: guest, outsider, disabled, family member; write by a client | A guest and an outsider are refused; the family reads objects and documents; writing by a client, tokens and public links are impossible | E `tests/rules.test.ts` (platform, `npm run test:rules`) |
| TC-STORY-023-04 | The site snapshot and the guest page in Chrome | Portraits from Hosting (`photos/…`); the snapshot and the network requests contain no `storage.googleapis.com`, `firebasestorage`, `appspot.com` | U `test_hosted_build`; B `test_e2e` |

## 14. Skeleton loading and the guest snapshot v3 (STORY-021)

Synthetic data: `tests/test_e2e.py` (classes `SkeletonLoading`, `StagedLoading`, `ReviewFixes`, `OlderSnapshotFormat`), `tests/test_data_source.cjs`, `tests/test_hosted_build.py`, `tests/test_snapshot_source.py`. Measurements on real data and over HTTPS are manual.

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-STORY-021-01…02 | Open the site with the portraits delayed; release them | The tree and the card skeletons at once, without images; portraits replace the skeletons, nothing shifts | E2E `SkeletonLoading` |
| TC-STORY-021-03…04 | A portrait with an error; working while portraits are not loaded | Initials without a broken image; search, language, Details, zoom work | E2E `SkeletonLoading` |
| TC-STORY-021-05…06 | The order of loading the rest; PDF with portraits not loaded | Visible cards first, parallelism 6; the PDF waits for all portraits, once; failures are retried once and reported | E2E `SkeletonLoading`, `ReviewFixes` |
| TC-STORY-021-09 | Skeleton and `prefers-reduced-motion` | The skeleton is visible and still | E2E `SkeletonLoading` |
| TC-STORY-021-11…14 | Start, Details, a quick language change, search and PDF | The start — only the tree, the language cards and thumbnails; Details on opening, one request per person, an error with a retry; the last chosen language wins; search and PDF do not load Details | E2E `StagedLoading` |
| TC-STORY-021-15 | The adapter with the "family" source (mock) | The same format and three stages; a source failure is an error to the caller, with no substitution by the guest | U `test_data_source.cjs` |
| TC-STORY-021-08 | Build: required v3 files, the limit of 5000, the thumbnail name, sizes, versions, `config.json` | A violation — the build is refused | U `test_hosted_build` |
| — | A site of the old format without `data/view` | Works from `data/tree*.json` | E2E `OlderSnapshotFormat` |
| M-STORY-021-10 | Real HTTPS, a 9 Mbit/s profile, a manual look at the PDF | The time to the tree and the volume are not worse than the stage A measurements | M |

## 15. Sign-in and the "family" mode (STORY-027)

Synthetic data: `tests/family_mock.py` (mock of the API, Firestore REST, Storage REST, an SDK stub), `tests/test_e2e.py` (classes `Family*`), `tests/test_family_source.cjs`, `tests/test_hosted_build.py`. Real Google, Rules and the bucket are manual.

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-STORY-027-01 | Guest: open, Details, full view, languages, search | Not a single request to Firebase/Google/API/Storage, the SDK and `config.json` are not requested, portraits come from Hosting; the button "Zaloguj się" is there; a site without configuration — no button | E2E `FamilyGuest` |
| TC-STORY-027-02 | "Sign in"; the SDK copy; a search for secrets | The SDK is loaded only after the press, the first request is `tree`; no `gstatic`; the SHA-256 of the file is consistent with `firebase-README.md` (consistency, not authenticity); no secrets | E2E `FamilySignIn` |
| TC-STORY-027-03…04 | A family member: loading stages, name from the API, languages, search, line, Details, PDF | `tree` → `people` → `details` with Bearer; the page does not reload; a repeated Details from memory; the PDF with all portraits | E2E `FamilySignIn`, `FamilyModeBehaviour` |
| TC-STORY-027-05 | Accounts without the right (PL/RU/EN/UK) | A message and an automatic sign-out, the guest snapshot, no `people`/photo requests, no flag | E2E `FamilyModeBehaviour` |
| TC-STORY-027-06 | An API failure (503, network, 429) at sign-in, at restore, in the session, in Details | Only a message with "Retry"/"Wyloguj się", no tree, no names and no indicator; a retry opens the "family" mode | E2E `FamilyModeBehaviour` |
| TC-STORY-027-07…08 | Portraits from Storage; failures; tokens | Thumbnails and the original from Storage with `Authorization: Firebase`, without `token=`; no document/404/403/a broken file — initials; the site holds no object addresses | E2E `FamilyPortraits` |
| TC-STORY-027-10…11 | Sign-out; sign-out in another tab | The DOM, blobs, storages and the cache are cleared, no requests, the flag is removed; the second tab returns to the snapshot | E2E `FamilySession` |
| TC-STORY-027-12…13 | Revoked access, 401, account switch | One retry with a fresh token, then a return to the snapshot with a message; the data of the previous account is not visible | E2E `FamilySession` |
| TC-STORY-027-14…16 | Storages; a returning family member; no session; no right | Only the flag and the SDK session; waiting instead of the snapshot, with no Google window; without a session — a guest, the flag removed; without the right — a message and a sign-out | E2E `FamilySession` |
| TC-STORY-027-17 | Guest files with `config.json` and without | Byte for byte, except `meta.json` (`signIn`) | U `test_hosted_build` |
| TC-STORY-027-18…19 | Languages, keyboard, widths 320/390/430/844×390; layout | The texts are localized, the header is not taller than before, no horizontal scroll; the geometry of the cards is the same as for a guest | E2E `FamilyInterface`, `FamilyPortraits` |
| TC-STORY-027-20 | The number of requests; 429 | One `tree`, `people` per language, `details` per person; 429 — a message, not the snapshot | E2E `FamilySession` |
| TC-BUG-009-01 | Guest: language, selection, scroll, zoom, phone menu; both buttons; 1280×800 and 390×844 | No request to `config.json`, the SDK, Firebase, Storage or the API before the intent; focus does not move to a sign-in button | E2E `FamilyIntentSignIn` |
| TC-BUG-009-02 | Pointer, focus, pointer again on a sign-in button | One `config.json` and one SDK load; the button and the layout unchanged | E2E |
| TC-BUG-009-03 | A click, Enter or Space at least 1 s after the pointer entered, preload finished | The SDK sign-in is called inside the click (`window.event.type === 'click'`), family mode opens | E2E |
| TC-BUG-009-04 | A click while the preload is in flight (PL/EN/RU/UK); a failed preload | No pop-up; after the preload "Ready, tap sign-in again" in the language; the next tap opens the pop-up; a failure shows the existing network message and the next intent retries | E2E |
| TC-BUG-009-05 | Touch (touchstart then click) and keyboard (Tab/focus), both buttons, phone menu | The preload starts on the touch or the focus; the pop-up opens in the click | E2E |
| TC-BUG-009-06 | `cancelled` and `blocked` after a preload; the rest of family mode | Their existing messages; all STORY-021/027/029…040 suites unchanged | E2E, all suites |
| TC-BUG-009-07, -08 | Real Safari on macOS, iPhone/iPad Safari | The pop-up opens on the first tap after the preload; "Ready" message on an early tap | Manual, **not performed** (no real Safari environment; the owner cannot test a real phone) |
| DEF-QA-1 | Phone 390×844: "Sign in" from the menu on 503, a refusal, success | The menu is closed, the message panel is visible at the top | E2E `FamilyPhoneMenu` |
| — | Races and late answers after sign-out, a token refusal, the language during sign-in, an account switch, a `meta.json` failure | The state does not change; messages and retries are correct | E2E `FamilyReviewFixes`, U `test_family_source.cjs` |
| — | The real SDK copy, no session | It loads, the flag is removed, a guest | E2E `FamilyRealSdk` |

## 16. Model and storage of family stories (STORY-029)

Synthetic data: the schema `Data/Information/family-tree-story.schema.json`, `tests/fixtures/stories/` (copies in platform `tests/fixtures/family-stories/`), the tree `tests/fixtures/firestore/expected-bundle.json`. The Auth/Firestore emulators of platform (`demo-platform`, Java 21 is needed); production is not used. **P** — a test in the platform repository: `api/tests/stories.emulator.test.ts` (`npm run test:family-stories`), `api/tests/stories.test.ts` (`npm run api:test`), `tests/family-stories{.test,.emulator.test}.ts` (`npm run check` / `test:family-stories`), `tests/rules.test.ts` (`npm run test:rules`).

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-STORY-029-01 | The contract: valid and violating examples; locally — a comparison of the fixtures with `Data/Information` | The valid ones pass, the violating ones are rejected with the field or the segment named; the contract copies in platform match; matches with real people 0 (only the number is printed) | U `tests/test_story_model.py`; P `api/tests/stories.test.ts`, `tests/family-stories.test.ts` |
| TC-STORY-029-02 | viewer A with a link creates a story (`authorUid` of B is planted); B reads | The same content, the `savedName` of the marks, the `via` of the participants; the author = the UID of the token; dates and version from the server; a repeated POST without a duplicate | P `stories.emulator` TC-02 |
| TC-STORY-029-03 | Creating without a token, without `access`, `enabled:false`, without `familyTree`, without a link, with an unknown person, with a mark outside the participants, length limit+1; length = limit | 401/403/400, the database is unchanged; length = limit is accepted; all common write-cases | P `stories.emulator` TC-03, `stories.test.ts` |
| TC-STORY-029-04 | The list: all, by person, "all chosen" on 2 and 3 people, pages; without the right | Newest first; partial matches are not returned; the last page without `nextCursor`; without the right — a refusal with no data | P `stories.emulator` TC-04 |
| TC-STORY-029-05 | Edit and delete: another's viewer, editor, without a link; the author; admin (including without a link); two parallel edits | A refusal with no changes; the author and admin — success; an admin without a link edits and deletes but does not create; 409 `version_conflict` with no overwrite | P `stories.emulator` TC-05, "admin without a link" |
| TC-STORY-029-06 | `removePerson` of a participant; deleting a story with subordinate documents | The story does not change, a new one with the removed person — `unknown_person`; the deleted one and the subordinates are not readable through the API or by a direct request, and are not exported; a tombstone `familyTree/story-tombstone@1` stays — metadata only, with no text (`id`, `treeId`, `authorUid`, `deletedAt`; `authorUid` is needed for the right to finish the cleanup by a repeated DELETE by the author or an admin), the ID cannot be created again (409); a cleanup failure — 503 and the cleanup by a retry; there is no restoring | P `stories.emulator` TC-06, the cleanup tests; `family-stories.emulator` (`--cleanup`) |
| TC-STORY-029-07 | Markup in the title and the text (`<script>`, `<img onerror>`, `javascript:`, entities, line breaks) | Returned byte for byte | P `stories.emulator` TC-07; U `test_story_model.py` |
| TC-STORY-029-08 | Export → restore into an empty database → export; the audit of create, edit, delete | The export passes the schema, the repeated one matches (except time), the comment and like sections exist; the audit: who, when, the operation, the ID; on an edit — the full "before" slice, on a delete — metadata without text, the texts of earlier edits are erased (`textRemoved`); clients do not read the audit | P `family-stories.emulator` TC-08, `stories.emulator` TC-08, `tests/rules.test.ts` |
| TC-STORY-029-09 | Guest; the snapshot, the manifest, the `file://` package, the PDF input, Git | A guest without requests to Firebase/API/Storage (TC-STORY-027-01); there are no stories or their paths in the snapshot, the package, the PDF input and `git ls-files` (except the schema and synthetic data) | U `tests/test_story_privacy.py`; E2E `FamilyGuest` |

## 17. Link of an account to a person of the tree and the mini card (STORY-030)

Synthetic data: the Auth/Firestore emulators of platform (`demo-platform`, Java 21), the tree `tests/fixtures/firestore/expected-bundle.json` (a copy in platform `tests/fixtures/family-tree/`), the contract `$defs/member`, `memberAudit`, `meView` of the schema `family-tree-story.schema.json`; the "family" site on the mock `tests/family_mock.py` (`LINKS`, `/me`, the account `admin`). **P** — a test in platform: `tests/family-members{.test,.emulator.test}.ts` and `api/tests/me.emulator.test.ts` (`npm run test:family-members`), `api/tests/me.test.ts` (`npm run api:test`), `tests/rules.test.ts` (`npm run test:rules`). The screens of stories, comments and likes (STORY-031/032/037/038) are not made yet: the mini card is checked as the component `GenealogyMiniCard` inserted by the test into Details; embedding in the screens and the "not linked" explanation are added to the cases of those tasks.

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-STORY-030-01 | The command `family:member`: link X and W to P1, X → P2, unlink X, a non-existent `personId`; without `--apply`; a repeat; an account without the right/disabled/not Google; `--by`; a wrong `--tree`; self-link → `confirm` | X and W are both on P1; X has one link P2, W is unchanged; the unlinking; an error with no changes; `access/{uid}` does not change; the audit `memberAudit` link/relink/confirm/unlink; without the right — a refusal, unlinking — always; the output has no email and no names | P `tests/family-members.emulator.test.ts`, `tests/family-members.test.ts` |
| TC-STORY-030-02 | viewer with a link and without, editor, no membership, a stranger, admin, disabled, a guest: by direct write create/change/remove their own and another's link, read and write `memberAudit`; through the API — POST/PUT/PATCH/DELETE on `/me`, `/members` | All attempts are rejected, the snapshot of `members` and `memberAudit` before and after is equal; the API — 404/405, the link storage is not called | P `tests/rules.test.ts`, `api/tests/me.test.ts` |
| TC-STORY-030-03 | An account with a name and an email "like a person" without an assignment: `/me`, creating a story | `personId:null`; the story — 403 `not_linked`; no links appeared | P `api/tests/me.emulator.test.ts` |
| TC-STORY-030-04 | Sign-in with a link: `/me`; storages; `/me` 404/503 → a retry; `/me` 403 | One `/me` with Bearer after `tree`; `personId`, `isAdmin` only in memory (not in the DOM, `window.GENEALOGY`, `localStorage`/`sessionStorage`/IndexedDB/Cache Storage); 404/503 — the "family" mode works, a lazy retry; 403 — a sign-out to the snapshot. The API answer: the `meView` fields, `no-store`, `Vary: Authorization`, no ETag, UID, email | E2E `FamilyAccount`; U `tests/test_family_source.cjs`; P `api/tests/me.test.ts` |
| TC-STORY-030-05 | The mini card: an author with a portrait, without a portrait, a long name; PL/RU/EN/UK; a press | A portrait from Storage with `Authorization: Firebase` or initials, the branch band, the name and years as on the card in the page language; the `aria-label` is localized; no email/UID; a press opens Details and selects the person | E2E `FamilyAccount` |
| TC-STORY-030-06 | Change of the link X → P2 after creating a story | The `authorPersonId` of the story is P2 in the card and in the list; the author is not copied into the story document | P `api/tests/me.emulator.test.ts` (stories; comments and likes — STORY-037/038) |
| TC-STORY-030-07 | X's link removed; `removePerson` P3; languages | The story is kept, `authorPersonId:null`, `/me` of P3 — `null`, writing is rejected; the signature "Członek rodziny / Член семьи / Family member / Член родини" in `--muted`, without a button, portrait and link, follows the language | P `api/tests/me.emulator.test.ts`; E2E `FamilyAccount` |
| TC-STORY-030-08 | A guest; the snapshot, the manifest, `file://`, the PDF input, Git; sign-in of A → sign-out → sign-in of B (and from a restored session); a late `/me` of A | A guest without requests (TC-STORY-027-01); no markers of a link, the audit and `/me` in the snapshot data, the manifest, the `file://` package and the PDF input; `Data/` in Git — only schemas; after sign-out there are no mini cards, no answer of A, `GENEALOGY_READY` is only `{static, family}`; the late answer of A is not applied to B; the site does not create the test hook | U `tests/test_story_privacy.py`, `tests/test_hosted_build.py`; E2E `FamilyAccount`, `FamilyGuest` |
| TC-STORY-030-10 | The mini card at 320/390/430, 844×390, 1280×800 | No horizontal scroll of the page and the panel, a long name wraps, the touch area ≥ 44×44 | E2E `FamilyAccount` |

## 18. Self-link of an account to a card (STORY-031)

Synthetic data: the Auth/Firestore emulators of platform (`demo-platform`, Java 21), the tree `tests/fixtures/firestore/expected-bundle.json`, the contract `$defs/selfLinkRequest` and `memberAudit.op: self-link` of the schema `family-tree-story.schema.json`; the "family" site on the mock `tests/family_mock.py` (`stories_enabled`, `LINKS`, `link_sources`, `same_name` — two people with the same name; accounts `member2` without a link, `member` linked to `person_0003`, `admin`). **P** — a test in platform: `api/tests/selfLink.emulator.test.ts` and `api/tests/selfLink.test.ts` (`npm run api:test`), `tests/family-members.emulator.test.ts` (`npm run test:family-members`, the command `audit`), `tests/rules.test.ts` (`npm run test:rules`). Owner decisions 08.12.2026: self-link exists only with the stories flag (`FAMILY_TREE_STORIES_ENABLED`, otherwise 404; on the site the block is only with `stories:true` from `/me`); a link to a person removed from the tree = no link. The screens of stories, comments and likes (STORY-032/033/037/038) are not made yet: the explanation is checked in the slot of the "Stories" section in Details (`.stories-write-slot[data-write-slot]`); the places of the like, the comment form, the full story and the tab are added to the cases of those tasks.

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-STORY-031-01 | An account without a link (`stories:true`) signs in, opens Details; a linked account, admin, the stories flag off | After sign-in there is no dialog, banner or explanation; in Details one explanation "Twoje konto nie jest jeszcze powiązane…" (`role="note"`) and the button "To ja — wybierz kartę"; for a linked one, admin and with `stories:false` — nothing, the slot is hidden | E2E `SelfLink` TC-01 |
| TC-STORY-031-02 | "To ja…" → search (two with the same name, a year, empty, > 30 found) → choice → "Anuluj" / × / Esc (from the search and from the confirmation) / background → confirmation; keyboard only (Tab, Enter, Space, arrows, Esc) | The results are mini cards with the name, years, the band and the line in words (in the text and in the accessible name "Wybierz: …"); namesakes are distinguishable; a hint about truncation; cancelling in any way — 0 POST, the focus on the "To ja…" button; the confirmation — exactly one POST with Bearer; while writing the buttons are blocked, Esc does not close; afterwards the explanation disappears with no reload, the focus on the Details heading, the announcement "Konto powiązane z kartą: …" | E2E `SelfLink` TC-02 |
| TC-STORY-031-03 | Server: X with the `uid` of Y in the body, an extra field, a non-existent/wrong `personId`, a guest, no membership, `enabled:false`, revoking the right with a cached ACL; Y (an admin or self link) — POST of another card, PUT/PATCH/DELETE `/me/link` and `/me`, a direct write to `members`/`memberLocks`, reading `memberAudit` | All are rejected (400/401/403/404/405/409 `already_linked`), the database does not change; X to a free card — 200 `familyTree/me@1` with `linkSource:"self"`, `no-store`; a repeat of the same card — 200 with no write; the interface has no actions to change or remove one's own link | P `selfLink.emulator`, `selfLink.test`, `rules.test`; E2E `SelfLink` TC-01 |
| TC-STORY-031-04 | X → P1, then `POST /stories` without a new sign-in; `family:member -- audit --op self-link`; Z → P1 and → a card assigned by an admin; a race of three accounts; admin `link` X → P2; X's link to a removed person; on the site: 409 `card_taken`, 409 `already_linked`, 404, 429, 503, a network break | The story is created (201); the audit: time, `self-link`, `uid`, `personId`, the previous card, no email and no names; Z — `409 card_taken`, the database did not change; the race — exactly one link; admin — `relink` with `previousSource:self`; a link to a removed person — self-link is allowed, the previous card is in the audit. The site: "Ta karta jest już powiązana z innym kontem — skontaktuj się z właścicielem drzewa" (`role="alert"`) and a return to the search; `already_linked` — the dialog is closed, `/me` again; 404 — the text "Tej karty nie można teraz wybrać…" with no retry; 429/503/network — their own text and "Spróbuj ponownie" | P `selfLink.emulator`, `family-members.emulator` (`audit`); E2E `SelfLink` TC-04 |
| TC-STORY-031-05 | PL/RU/EN/UK: the explanation, the button, the dialog, the errors, the accessible names; 320/390/430, 844×390, 1280×800 | No Polish leftovers and no keys, RU matches the texts of the criteria; no horizontal scroll of the page, the panel and the dialog; touch areas ≥ 44×44; the search field 16 px; on a phone the dialog is full screen, "Tak, to ja"/"Anuluj" in the visible area | E2E `SelfLink` TC-05; M-STORY-031-01 |
| TC-STORY-031-06 | A guest (TC-STORY-027-01) with the flag on; X opened the choice, the POST waits for the answer, sign-out; sign-in of Y | A guest: no slot, explanation, dialog, requests to Firebase/API; after sign-out the dialog and the explanation are not in the DOM, the storages are empty, the late answer of X is not applied; Y has no traces of X in the DOM and in global objects | E2E `SelfLink` TC-06, `FamilyGuest` |

## 19. Reading stories in Details and the full story (STORY-032)

Synthetic data: the mock `tests/family_mock.py` (`stories_enabled`, `stories` from `tests/fixtures/stories/e2e.json`: `person_0003` has 5 stories, `person_0005` 3, `person_0007` 1 — shared with `person_0005`, `person_0011` has none; marks with their own text and without, a removed `person_0099`, XSS strings, a word of 80 characters, a story in Russian; authors with a link, without a link and with a removed card). Auto — the class `FamilyStories` in `tests/test_e2e.py`, transport and texts — `tests/test_family_source.cjs`, the fixture — `tests/test_story_model.py`, privacy — `tests/test_story_privacy.py`.

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-STORY-032-01 | A family member opens Details of P0/P1/P3/P5; the flag off, `/me` 404 or 503; a guest | The order "Family → Stories → Life" (for a guest and without the section — as before), "+ Add a story" in the heading; P5 has 3, newest first, a row "title / author · date / 2 lines", marks as text; "Członek rodziny" in grey; P0 has an empty state with the name; without the flag or `/me` — no section and no `/stories` requests | Yes |
| TC-STORY-032-02 | "Все истории (5) →" in Details of P5, a story of the tab, "‹ Rodzinne historie" (changed 08.12.2026 with STORY-036: the link opens the tab with the person filter, the temporary list in the panel is gone) | The panel closes; the tab "Rodzinne historie" opens with the filter P5 (`#stories?people=person_0003`), 5 cards newest first, the focus on the tab heading; a card opens the full story in the panel, "‹ Rodzinne historie" (and Esc) closes the panel and the focus is on the card; the tab asks `/stories` once; the way back needs no request | Yes (`FamilyStories`, `test_TC_STORY_032_02_all_stories_open_the_tab_with_the_person_filter_and_back`; the whole tab: section 23) |
| TC-STORY-032-03 | S at P1 and P3; editing the title and deleting in the mock; reopening | The new title at both; after the deletion S is at nobody | Yes |
| TC-STORY-032-04 | A full story with marks, a removed person; Details scrolled | The order of blocks, the `transform` of the tree does not change, `#2b5ea7` + underline + pointer, the name by the current card; the removed one — `--muted`, `span`; `scrollTop` and the focus are restored; a mark and a chip open the person's Details | Yes |
| TC-STORY-032-05 | An XSS story and a long word, 320 and 1280 | No `dialog`, no `script`/`img`/`b`/`a` from the text, no `window.__xss`; `pre-wrap`, line breaks, no horizontal scroll | Yes |
| TC-STORY-032-06 | A Russian story; PL→RU→EN→UK in Details and in the story; an empty state and an error | The text does not change; captions, dates, `aria-label` are translated, no Polish keys; the choice is kept | Yes |
| TC-STORY-032-07 | A delayed answer, 500, "Retry", `prefers-reduced-motion` | 3 skeletons without animation (with animation without reduce); an error in the section, the rest of Details works; a retry loads; storages have no stories | Yes |
| TC-STORY-032-08 | A guest with the flag; sign-out; 401 and 403 on `/stories`; another account | A guest — nothing and not a single request; after sign-out/revoke/switch — no section, story, titles and texts in the DOM, storages and global objects; `file://` and the PDF data — `test_story_privacy` | Yes |
| TC-STORY-032-09 | 320/390/430, 844×390, 1280: Details, the list, the story; keyboard | No horizontal scroll, areas ≥ 44×44 (except inline marks in the text), on a phone the story expands the sheet; Tab/Enter/Esc, a visible focus, the focus returns | Yes (+ M-STORY-032-01) |
| Regression STORY-030/031 | 030-04 step 2, 030-05, 030-06, 030-07, 031-01 step 2, 031-03 step 3 on the story screens | The "not linked" explanation and "To ja" in the section and in the full story (one per screen), after linking — the add button; the author's mini card (a portrait from Storage, languages, navigation); the author by the current link; "Członek rodziny" in 4 languages; no actions to change the link | Yes |


## 20. Create, edit and delete a family story (STORY-033)

Synthetic data: the mock `tests/family_mock.py` has an in-memory server for `POST/PUT/DELETE/GET /stories` with the platform rules (links, versions, `story_exists`, tombstones, rights of the author and the admin), a fault queue (`write_faults`), holds per method and state shared between browser contexts (a second device). Accounts: `member` (linked to `person_0003`), `member2` (not linked; linked in some cases), `admin`, a guest. Auto: `tests/test_story_editor_e2e.py` (browser), `tests/test_story_write.cjs`, `tests/test_family_source.cjs`, `tests/test_data_source.cjs` (Node).

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-STORY-033-01 | Empty, whitespace-only, too long form; add the same person twice; remove; direct bad requests | Field errors as text with `aria-describedby`/`aria-invalid`, focus on the first error, no request; a person is added once; remove button >= 44x44; the server answers 400 with the right code; text never runs as HTML | Yes (`Creation`) |
| TC-STORY-033-02 | Double click on Save with a held answer; second account reads | One request, button disabled and fields read-only while it runs, no "saved" before the answer, draft deleted after 2xx, story opens with focus on its title; another account sees it; author, language, participants are stored | Yes (`Saving`) |
| TC-STORY-033-03 | Offline, 500/503, timeout, 429, 400 limit, 403, 409 (`story_exists`, `version_conflict`) each followed by a retry | Localized text says nothing was saved and where the text stayed; retry saves; the same id is reused after a network failure and replaced after `story_exists`; a 403 of the operation does not sign out; a conflict offers "my version" / "load the latest" | Yes (`Failures`) |
| TC-STORY-033-04 | Typing, reload, browser restart (persistent profile), another person's "+ Dodaj historię", delete the draft, cancel, damaged record, person who left the tree | Key `familyTree.storyDraft.<uid>` holds only title, text and person ids; restored every time; delete asks first; a damaged record is deleted; a missing person is dropped with a notice | Yes (`Drafts`) |
| TC-STORY-033-05 | Sign-out, sign-out in another tab, account switch, foreign draft in the browser, revoked access (403 then `/me` 403), expired session (401), guest | The draft and the editor disappear; no key of another account survives; the draft of A never opens for B; a guest loads no SDK, makes no request and deletes found drafts | Yes (`Isolation`) |
| TC-STORY-033-06 | Edit and delete as author, as admin, as someone else; unchanged or changed edit left by Cancel, Esc, back; delete confirm; failed delete; story deleted elsewhere | Buttons only where the server's `canEdit` is true; edit writes nothing to `localStorage`; "Odrzucić zmiany?" only when changed; delete asks, removes everywhere, retries after an error; an admin keeps the author | Yes (`Managing`) |
| TC-STORY-033-07 | Keyboard and focus | Focus on the editor heading, back on the opener button after Cancel/Esc; Esc closes the search first, then the editor; Enter in the title goes to the text; every control has a name | Yes (`FocusAndKeyboard`) |
| TC-STORY-033-08 | 1280x800, 320, 390, 430, 844x390 | No horizontal scroll, Save and Cancel inside the screen and >= 44x44, inputs >= 16px on phones, sticky bar at the bottom on desktop, at the top on a phone with Cancel left and Save right | Yes (`Geometry`); real keyboard: M-STORY-033-01 |
| TC-STORY-033-09 | PL/RU/EN/UK with typed text | Every caption is translated, typed text and people stay, a story keeps the language it was written in | Yes (`Languages`) |

## 21. Photos of a family story (STORY-034)

Synthetic data only: the browser tests generate their images (JPEG with GPS and `Orientation=6`, PNG, WebP, 10 485 760 and 10 485 761 byte files, a text file named `.jpg`) in a temporary folder; the only committed picture is the 96x64 synthetic HEIC `tests/fixtures/stories/photos/synthetic-gps.heic`. The mock `tests/family_mock.py` emulates the rules of the incoming prefix of Cloud Storage and the checks of the server (bytes, size, number, whose upload it is); GPS stripping, HEIC conversion, deletion of objects, backup and restore are verified in platform (`api/tests/images.test.ts`, `photos.test.ts`, `storyPhotos.emulator.test.ts`, `tests/family-story-photos*.test.ts`, `npm run api:test`, `test:family-stories`, `test:rules`). Auto: `tests/test_story_photos_e2e.py` (browser), `tests/test_story_photos.cjs` (unit), `tests/test_story_privacy.py` (Git, snapshot, manifest, package).

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-STORY-034-01 | Field and hint; JPEG, PNG, WebP; HEIC in another story; a fourth photo; 10 485 760 and 10 485 761 bytes and a renamed text file; bypassing the client: 4 photos, 10 485 761 bytes, `text/plain`, text declared as JPEG, another account's folder, overwrite | The hint names the limits, GPS removal, no cropping, no portrait; four formats accepted, HEIC shown without any action; no fourth; the exact limit passes, the others say "Zdjęcie N nie zostało dodane (…)" and the story is saved without them; the server refuses the bypass (rules 403, API 400 `photos_invalid`, `photo_type`, `photo_missing`) | Yes (`Field`; server side also platform) |
| TC-STORY-034-02 | Held upload; cut upload then Retry; double click on Retry; answer lost after the file arrived; × on an uploaded photo; Cancel with an uploaded photo; closed tab then the lifecycle rule | Progress bar and percent on the tile; Save waits for uploads; retry uses the same file id and makes one photo; × and Cancel delete the upload at once; what a closed tab leaves is removed by the lifecycle rule (within 2 days at most): objects equal the photos of the saved stories | Yes (`Upload`; the lifecycle rule and the cleanup command: platform) |
| TC-STORY-034-03 | JPEG with GPS and Orientation 6, PNG, WebP, HEIC with GPS | No GPS tag in the stored file; pixels of JPEG/PNG/WebP identical to the source; HEIC same size, PSNR >= 40 dB; on screen the orientation of the source | Yes (`Pixels` on screen; bytes: platform `images.test.ts`) |
| TC-STORY-034-04 | Direct read of a photo: no token, wrong scheme, account without right, member; `token=`; an upload; DOM; snapshot, manifest, package, PDF input, Git | Member 200 with `Authorization: Firebase`; others 401/403; no download token or public link anywhere; nothing in `data/*`, manifest, `file://` package, PDF input; one tiny synthetic file in Git | Yes (`Privacy`, `test_story_privacy.py`) |
| TC-STORY-034-05 | Story with wide, tall, square photo: Details row, full story, viewer; look for "make portrait" | Thumbnail of the first photo with "+2"; gallery after the text, `object-fit: contain` on the neutral ground; the viewer of the page opens; no portrait action; tree cards unchanged | Yes (`Gallery`) |
| TC-STORY-034-06 | Remove a photo of S1, delete S2; export, restore | Objects of the removed photo and of S2 are gone; export holds the rest and the restore matches the checksums; nothing in Git | Yes (`Cascade` in the browser; export/restore: platform emulator) |
| TC-STORY-034-07 | Draft with photos, reload; open a photo, sign out, sign in as another account; guest | The draft keeps only how many photos there were and says "choose them again"; after sign-out the `blob:` addresses fail, no photo in the DOM, Cache Storage, IndexedDB or any storage; the guest makes no request | Yes (`Privacy`) |
| TC-STORY-034-08 | PL/RU/EN/UK; 320, 390, 430, 844x390, 1280x800; camera and gallery of iOS Safari (HEIC) and Android Chrome | Captions and messages translated; no horizontal scroll, controls >= 44x44; the camera and the gallery of a real phone work | Yes (`Languages`) + manual M-STORY-034-01 (NOT performed: the owner has no phone check) |

## 22. Marks "@" in the text of a family story (STORY-035)

Synthetic data only: the browser tests of `tests/test_story_mentions_e2e.py` use the editor of STORY-033 on the mock API; the API answers rename person_0008 to "Anna Testowa", so person_0003 (1982) and person_0008 (1952) are namesakes that differ by years, relatives and line. A paste is simulated with a `ClipboardEvent` carrying plain and HTML text; real keyboards, autocorrect and screen readers are manual (M-STORY-035-01, M-STORY-035-02). Unit checks of the body, the request and the v 2 draft: `tests/test_story_write.cjs`.

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-STORY-035-01 | "@" and letters; arrows, Enter, Esc, mouse; a name typed without "@" or a choice; a pasted "@name"; "@" inside an address; no match; the search of another language | The list shows portrait or initials with the branch band, name, years, kinship hint and line, so namesakes differ; Enter or a click makes a mark and a participant with "@1"; Esc keeps the typed text and does not close the editor; a name without a choice and a pasted "@name" (plain text, HTML dropped) make no mark and no participant | Yes (`Suggestions`) |
| TC-STORY-035-02 | The button "@ Oznacz w tekście" at the cursor, in the middle of a text and without focus; a letter; Backspace and Delete next to a mark; select all | "@" is inserted at the cursor and the prompt "Zacznij wpisywać imię" shows no list until the first letter; the mark is blue (#2b5ea7) on #e9f0fa and is one object; Backspace, Delete and a selection erase it whole | Yes (`Button`) |
| TC-STORY-035-03 | Press a mark: own text, change the person, "Użyj imienia z karty"; keyboard; 120 emoji; HTML as own text; language switch | The own text shows; changing the person moves the mark and the participant (a person added by the button stays as "+", one only marked leaves without a notice); without own text the name is the one of the card in the current language; Esc closes the settings and returns to the mark; own text is limited to 100 code points and is never HTML | Yes (`Editing`) |
| TC-STORY-035-04 | "+" person marked twice; erase one mark, then the last; "Przywróć"; erase two marks at once; request of a story with marks | Badge "@2", then "@1"; no cross at "@N"; legend under the list; after the last mark the person leaves the list even if added by "+" and the notice reads as in design-rules; "Przywróć" puts the mark at the same place and the person back at the same position; the request has `via` "mention" exactly for the marked people and no saved names | Yes (`Participants`) |
| TC-STORY-035-05 | Draft with marks and an own text, reload; a mark of a person who left the tree; save; second device in the editor and in the full story; edit the text of a saved story | The draft is v 2 (ids and own texts, no names) and the marks come back as objects; the saved story has "text + personId" and the server's saved names; the second device shows the same marks, own text and participants, and the full story has links; typing in a saved story keeps its marks | Yes (`Persistence`) |
| TC-STORY-035-06 | 320, 390, 430 and 844x390 (emulation): open the suggestions | Rows are at least 44 px; the list is pinned to the bottom of the visible screen (fixed) and takes at most half of it; the line being written is above it; no horizontal scroll; field font at least 16 px | Yes (`Phones`); real keyboards: M-STORY-035-01 |
| TC-STORY-035-07 | Roles and names; four languages | Field `textbox` with `aria-expanded`, `aria-controls`, `aria-activedescendant`; `listbox` of `option` rows with `aria-selected`; the live region says "Wybrano: ..., N z M"; marks are buttons with a name; captions, notice, legend and names exist in PL/RU/EN/UK | Yes (`Accessibility`); VoiceOver: M-STORY-035-02 |

## 23. Tab "Rodzinne historie" with the filter by people (STORY-036)

Synthetic data only: the browser tests of `tests/test_stories_tab_e2e.py` use the page and the mock API of `tests/test_e2e.py` (`FamilyPage`, `family_mock.py`) with `tests/fixtures/stories/tab.json`: 32 stories whose participants overlap (P1..P5 = person_0001..person_0005, patterns of 1 to 5 people, so some stories have only part of any set; one story has a person who left the tree), loaded as 0, 1, 5, 22 or 32 stories. Default: a family member (`member`, linked with person_0003), PL, 1280x800, the stories flag on in the mock. The iOS Safari floating button and the visual keyboard check are manual (M-STORY-036-01, M-STORY-036-02: NOT performed, the owner has no phone check). The pure address and filter rules are in `tests/test_stories_tab.cjs`; the all-stories request is in `tests/test_family_source.cjs`.

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-STORY-036-01 | 1280x800 and 390x844, 32 stories: move and zoom the tree, select a person, switch to "Rodzinne historie" (on 390 through the menu), come back; resize the window on the tab | Desktop: the switch "Drzewo / Rodzinne historie" is in the toolbar, the selected item has a white ground, bold text and a border; search, zoom and the tree are hidden; phone: the switch is the first item of the menu, the second header line is "Rodzinne historie", the header height is the same (56 px); the `transform`, the scale and the selected person are unchanged after coming back, also after a resize on the tab | Yes (`Switch`) |
| TC-STORY-036-02 | 32 stories: open the tab, press "Pokaż więcej", open a card, go back, press a person of the full story and a chip of a card | Newest first, 30 at a time and one request; the column is at most 780 px, one card per row; a card has the title, the author and the date, at most 3 lines of text, the chips of the participants (a person who left the tree is plain text); a mark @ is plain text; a card opens the full story, Esc or "‹" closes the panel with the focus on the card; a chip or a person of the story shows the person in the tree (the tab closes) | Yes (`Cards`) |
| TC-STORY-036-03 | 32 stories: add P1, P2, P3, remove P3 with the cross, add a person who is in no story, reset; a family of 0 stories in PL/RU/EN/UK; a family of 1 story | Only the stories with every chosen person (10 for P1+P2, 4 with P3), the count above the list is right, the matching chips are highlighted (bold, border and an accessible "w filtrze"); nothing found: the text with the chips and one "Wyczyść filtr"; reset brings all 32 back with no new request; an empty family: the text (RU exactly "Семейных историй пока нет. Расскажите первую — её увидит вся семья.") and the button "+ Dodaj historię" in every language, no filter | Yes (`Filter`) |
| TC-STORY-036-04 | P1, P2 filter and the address; Back and Forward; the address in a new context; `#stories?people=P1,UNKNOWN,person_0099,...`; more than 10 people; Details of person_0003 "Wszystkie historie (N) →" | The address is `#stories?people=person_0001,person_0002`; Back/Forward walk the filters, the tab and the tree without a new request for the filter; a new context shows the same tab; unknown, removed and repeated ids are dropped, the address is cleaned and the console has no error; at most 10 people (the field is disabled with a hint); from Details the tab opens with the filter of that person and Back returns to the tree with the person | Yes (`Address`) |
| TC-STORY-036-05 | Filter P1, P2: "+ Dodaj historię" on 1280x800 and 390x844; remove P2; close; reset the filter; open again; save without a participant; save a story from the tab and delete it | Desktop: the button is under the heading and above the filter; phone: a floating button 12 px + the safe area above the bottom, the last card is not covered; the editor opens with P1, P2 as participants with "+", P2 can be removed; the draft of the account wins over the filter when it exists (delete it, and a blank form has no participants); "Zapisz" without a participant sends nothing and shows the error at "Uczestnicy"; a saved story is at the top of the list without a new read, the way back is the tab, a deleted one leaves the list; an account without a card sees the notice, not the button | Yes (`Add`) + manual M-STORY-036-01 (iOS Safari, NOT performed) |
| TC-STORY-036-06 | A guest with `#stories?people=person_0003` and `#stories`; the same with the stories flag off; the `file://` package; a member signs out on the tab; the API answers 401 on the tab; signing in on an address with a filter | The ordinary tree, no switch, no menu item, no tab; no request to Firebase, the API or Storage; the address is left as it is; the file package asks nothing but its files; after a sign-out or a 401 the guest tree, the address without `#stories`, and no story, filter or draft in the DOM, `localStorage`, `sessionStorage`, IndexedDB or the caches; signing in on the address opens the tab with the filter | Yes (`GuestAndSessions`) |
| TC-STORY-036-07 | The mock holds the answer 2 s, then 500; "Spróbuj ponownie"; a second failure; the tree afterwards; the API turns the stories off while the tab is open | Skeletons (3, the size of a card) while it loads, still there after 2 s; then the message and "Spróbuj ponownie" (`role=alert`), no card; a retry loads 30 cards; the tree keeps its `transform` and selected person; when the API answers 404 the tab closes quietly and the switch goes | Yes (`Loading`) |
| TC-STORY-036-08 | PL/RU/EN/UK with 1, 2, 5, 22 results (also while the tab is open and the language changes); 320, 390, 430, 844x390, 1280x800; the keyboard | Captions, accessible names and the count are translated, the plural form is right (PL "1 historia, 2 historie, 5 historii, 22 historie", RU "1 история, 2 истории, 5 историй, 22 истории", EN "1 story, 22 stories", UK "1 історія, 2 історії, 5 історій, 22 історії"); no horizontal scroll, long names and titles wrap, targets are at least 44 px and the field text is 16 px on a phone; the switch, the filter field, the suggestions, the cross and the cards work with the keyboard; Esc closes the suggestions and the focus is in the field (the tab stays); Esc in the story returns to the card | Yes (`Languages`, `Keyboard`) + manual M-STORY-036-02 (visual keyboard check, NOT performed) |

## 24. Comments on family stories (STORY-037)

Synthetic data only: the browser tests of `tests/test_story_comments_e2e.py` use the page and the mock API of `tests/test_e2e.py` (`FamilyPage`, `family_mock.py`, which answers the comment endpoints with the semantics of platform-api: author = the account of the token, body exactly `{id, language, body}`, text 1..2000 code points, 200 comments per story, a repeat of the same comment is 200, `comment_exists`, `comments_limit`, `not_linked`, 404 for a story that is gone, `commentCount` in every story view, deleting a story removes its comments) with `tests/fixtures/stories/e2e.json`: the story "Wakacje z wnuczką" has 3 comments (admin, `member` and `u-gone` whose card left the tree), "Anna: trzecia historia" has one of the unlinked `member2` with markup, line breaks and a word of 80 characters. Default: a family member (`member`, linked with person_0003), PL, 1280x800, the stories flag on in the mock. TC-STORY-037-04 (the rights of the server, the emulator) and the export and the restore of TC-STORY-037-06 are checked in platform (`api/tests/comments.test.ts`, `api/tests/comments.emulator.test.ts`, `tests/family-stories.emulator.test.ts`); the mock here follows the same contract. The pure rules (limit in code points, the request, the failure kinds, the plural names, the captions in four languages, no storage) are in `tests/test_story_comments.cjs`; the three requests and the validation of every answer are in `tests/test_family_source.cjs` and `tests/test_data_source.cjs`. Real phones: M-STORY-037-01 (NOT performed).

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-STORY-037-01 | The author A opens the full story with 3 comments of different authors; looks for "Edytuj" and "Odpowiedz"; sends a change of a comment (PUT, PATCH) and a reply (POST to a comment) around the interface | "Komentarze (3)", the oldest first; every comment has the mini card of its author, the date and the text; only A's own is marked "ty" and has "Usuń"; an author without a card is "Członek rodziny" in `--muted`; no edit and no reply action; the server answers 404 and the stored text is unchanged | Yes (`test_TC_STORY_037_01_...`) |
| TC-STORY-037-02 | A sends: blank, spaces, 2001 characters; exactly 2000 code points (emoji); a normal one with CRLF; the same text again; each of offline, 500, 403, 429 then "Spróbuj ponownie"; the text changed after a failure; a double press and Control+Enter while sending; the story deleted meanwhile | No request for blank and over the limit, the message at the field (`aria-invalid`, the counter "Znaków: 2001 z 2000" near the limit); 2000 code points is accepted; the comment appears at the bottom only after the answer, the number grows, the field is empty and keeps the focus, the text is trimmed with LF; the same text is a new comment (new id); every failure has its localized message and "Spróbuj ponownie" (focus on it), the text stays in the field, the retry uses the same id and adds exactly one comment; another text is another id; while sending the button is disabled and the field read-only, one request only; the story that is gone closes the story with "Historia została usunięta." | Yes (`test_TC_STORY_037_02_...`, 4 tests) |
| TC-STORY-037-03 | A deletes an own comment: "Usuń", cancel, Escape, confirm; A has no "Usuń" at the comments of others (and a request to delete another's is refused); an admin deletes any comment, once with a failing 500 and "Spróbuj ponownie"; a comment already deleted by somebody | The confirmation is inside the comment: "Usunąć komentarz? Nie będzie można go przywrócić.", a dark red button (`#9b3b2b`) and "Anuluj" with the focus; cancel and Escape keep the comment (the panel stays), the focus returns to "Usuń"; after the confirm the comment is gone from the list and the server, "Komentarze (N-1)"; the admin has "Usuń" on every comment; a failed delete says so and can be repeated; a comment that is gone already is removed without an error | Yes (`test_TC_STORY_037_03_...`, 3 tests) |
| TC-STORY-037-04 | The rights of the server (emulator): a forged author, an account without a link, a story that is gone or a tombstone, a guest, no membership, `enabled:false`, deleting another's comment | Author = the token; every other attempt is refused and the database is unchanged | Platform (done there); the mock here follows the same contract |
| TC-STORY-037-05 | Comment with `<img onerror>`, `<script>`, line breaks and a word of 80 characters, written in Ukrainian, page in Polish; 320 and 1280; the language of the page changed | No new `img`, `script`, `iframe`, `a`, no new `dialog`, `window.__xss` unset, the markup is visible as characters; `white-space: pre-wrap`, the line breaks are kept and the long word wraps; no horizontal scroll; `lang="uk"`; the text is not translated | Yes (`test_TC_STORY_037_05_...`) |
| TC-STORY-037-06 | A story with 3 comments: open Details (rows) and the tab; add one, go back, reopen; delete one; add from a card of the tab; delete the story | The counters of the row and of the card equal the number of comments after adding and after deleting, and after a reopening (a new read); 0 is shown too ("0 komentarzy"); accessible name by plural; deleting the story removes its comments from the server; the export and the restore: platform | Yes (`test_TC_STORY_037_06_...`, 2 tests) |
| TC-STORY-037-07 | `member2` (no link) opens the story, then links with "To ja"; a guest; the flag off; A types, signs out, B signs in; the admin removes the link of an author | An unlinked account reads the comments, has no form, one notice with "To ja — wybierz kartę" (44 px); after the link the form appears with no reload and the first comment is signed with the new card and "ty"; a refused comment (link removed) shows the notice and keeps the text; a guest or the flag off: no comment, no request; after a sign-out and another account no comment text (also the unsent one) is in the DOM, `localStorage`, `sessionStorage`, IndexedDB, the Cache Storage or the globals of the page; an author whose link was removed or who left the tree stays as "Członek rodziny" (`--muted`, no card, portrait or link), the comment and the number stay | Yes (`test_TC_STORY_037_07_...`, 5 tests; also `tests/test_story_privacy.py`) |
| TC-STORY-037-08 | PL/RU/EN/UK; 320, 390, 430, 844x390, 1280x800; the states loading, error, empty; the keyboard path; the phone keyboard (the viewport shrinks) | Captions, the date, the messages, the delete question and the accessible names are translated, the counter name has the right plural form (PL "1 komentarz, 2 komentarze, 5 komentarzy", RU "1 комментарий, 2 комментария, 5 комментариев", UK "1 коментар, 2 коментарі, 5 коментарів", EN "1 comment, 2 comments"); skeletons while loading, an error with "Spróbuj ponownie" (the send button is off until the list is known), "Nie ma jeszcze komentarzy."; no horizontal scroll, targets at least 44 px, the field text 16 px; write with the keyboard, Tab to "Wyślij", Enter sends, Control+Enter in the field sends, "Usuń" opens the confirmation on the safe button, Escape returns to "Usuń"; with the viewport shrunk to the part above the keyboard (390x844 and 844x390) the field and "Wyślij" are inside the visible part of the panel (the sticky bar gives way while the field has the focus on a phone on its side) | Yes (`test_TC_STORY_037_08_...`, 6 tests) + manual M-STORY-037-01 (NOT performed) |

## 25. Likes on family stories (STORY-038)

Synthetic data only: the browser tests of `tests/test_story_likes_e2e.py` use the page and the mock API of `tests/test_e2e.py` (`FamilyPage`, `family_mock.py`, which answers the like endpoints with the semantics of platform-api: one like per PERSON (the card of the link of the token's account, so two accounts of one card are one liker), `GET /likes` for every family member, `PUT` and `DELETE /like` without a body and repeatable, `not_linked`, 404 for a story that is gone, `likeCount` and `likedByMe` in every story view, a liker without an account on the card is `personId: null`, deleting a story removes its likes) with `tests/fixtures/stories/e2e.json`; each test puts its likes on the mock (`mock.likes`). Default: a family member (`member`, linked with person_0003; A), PL, 1280x800, the stories flag on in the mock; A2 is `member2` linked to the same card, N is `member2` without a link. TC-STORY-038-02 steps 2 and 5 (the rights and the race on the server) and TC-STORY-038-05 (export, restore, cascade) are checked in platform; the mock follows the same contract. The pure rules (plural names of the counter, captions in four languages, no storage and no HTML) are in `tests/test_story_likes.cjs`; the three requests and the validation of every answer are in `tests/test_family_source.cjs` and `tests/test_data_source.cjs`. Real phones: M-STORY-038-01 (NOT performed).

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-STORY-038-01 | A presses the heart and again; each of offline, 500, 403, 429 on a press; a 503 on the release; the link removed meanwhile | Pressed: `aria-pressed="true"`, the heart filled `#b4463a`, the text `#9c3a30` on `#fbefec`, the number +1 at once, one PUT without a body; pressed again: an outline heart, -1, one DELETE; on every failure the state and the number go back to the confirmed ones and the localized line is shown, the next try clears it; a lost link gives the notice in the place of the heart | Yes (`test_TC_STORY_038_01_...`, 3 tests) |
| TC-STORY-038-02 | Five and four quick presses (one request held); A2 (same card as A) opens a story A liked and presses; A2 likes again and A sends the same request | One request in flight, the end is the state of the last press, one like of the card; A2 sees the heart set with the same number (`aria-pressed="true"`), a press takes off the same like (the number -1, A sees it too), a new like is one like of the card, not two; the rights (another account or person, N, guest, no membership, a story that is gone) and the simultaneous request of A and A2: platform | Yes (interface level: `test_TC_STORY_038_02_...`, 2 tests); server: platform |
| TC-STORY-038-03 | Stories with 0, 1, 2, 3 and 9 likers and one with two cards nobody has; press the line, Escape, press again, press outside, the cross; a person of the list | 0: no line; 1: "[Name]"; 2: "[Name] i [Name]"; 3: "[Name], [Name] i jeszcze 1"; 9: "... i jeszcze 7"; two nameless cards: "[Name] i jeszcze 1" (counted, never named); the list is mini cards, "Członek rodziny" in `--muted` without a card, portrait or link; Escape and a press outside close the list only (the full story stays), the focus returns to the line; with the list closed Escape goes back; a person of the list opens in the tree | Yes (`test_TC_STORY_038_03_...`, 3 tests) |
| TC-STORY-038-04 | A sees Details and the tab, then the full story, likes and unlikes there; N (no link) opens the full story and links with "To ja" | Rows and cards show only the heart and the number (filled red at A's own like; 0 too; before the comment counter), no button, no list; the numbers equal the full story after reopening and follow a like or an unlike; N sees the number and the list of likers, one notice with "To ja — wybierz kartę" (44 px) instead of the heart, no second notice and no comment form; after the link the heart appears with no reload and a like is made by the new card | Yes (`test_TC_STORY_038_04_...`, 2 tests) |
| TC-STORY-038-05 | Export and restore, unlinking a liker, `removePerson`, deleting a story | The likes come back; the number stays, the label follows STORY-030 criterion 8; a deleted story leaves no like | Platform (done there) |
| TC-STORY-038-06 | A guest and the flag off; A opens a story with likes and the list, signs out, B signs in; leaving the story | No request, no heart, no counter; no like, no liker name, no marker of the screen in the DOM, `localStorage`, `sessionStorage`, IndexedDB, the Cache Storage or the globals of the page; B sees its own state (not pressed) and the server number | Yes (`test_TC_STORY_038_06_...`, 3 tests) |
| TC-STORY-038-07 | PL/RU/EN/UK; 320, 390, 430, 844x390, 1280x800; Tab, Space, Enter | The accessible name ("Lubię to: 3 polubienia" and the other languages with the plural form), the visible label, the line, the title and the cross of the list, the messages and the row name are translated; no horizontal scroll; the heart, the line, the cross and the mini cards are at least 44x44; the list stays inside the panel; the heart works with Space and Enter and keeps the focus, the focus ring is a 3 px solid outline, Tab goes to the line, Enter opens the list and moves the focus into it | Yes (`test_TC_STORY_038_07_...`, 3 tests) + manual (the look of the focus on real devices: M-STORY-038-01) |

These checks are not automated (visual quality, real devices and production). Run them by the affected area before a release.

| ID | Check | Expected result |
|---|---|---|
| M-PROD | Production smoke after a deploy: <https://familytree-9505c.web.app> | The site opens without errors; the number of people/generations and the photos match the expected; the card, search, languages, PDF work |
| M-VIS-01 | Visual conformance with `design-rules.md` | The color areas behind the cards, the line gradients, the dark lineage cards are readable; nothing is cut off at 320/390/430/desktop |
| M-VIS-02 | The real tree | The layout rules on real data: the maternal branch on the left, the paternal on the right, side branches do not cross neighboring ones, children under their own parents |
| M-DEV-01 | iPhone Safari and Android Chrome | Touches, pinch zoom, the bottom sheet, the search window, the keyboard does not cover the field |
| M-A11Y-01 | Keyboard only and VoiceOver | Tab through the buttons in a logical order, a visible focus, announcements of the highlight and of opening a card |
| M-PDF-01 | Open the downloaded PDF | See TC-PDF-02 |
| M-EDIT-01 | The local editor (`Uruchom edytor.command`) | Editing in PL/RU/EN, photo upload; the changes are visible in `Data/Information/family-tree.{pl,ru,en}.json` and `Data/Photos` |
| M-OFF-01 | The `file://` offline snapshot | Opens without a server, data and languages work |
| M-STORY-023-05 | Transfer of the real 87 portraits: first a test project, then production, after a backup (only on the owner's "yes"; steps — `sdlc/deploy.md`) | `plan` and `--verify` with no discrepancies, the bucket is closed (PAP, UBLA), the hash of `Data/Photos` before and after matches, the report lies outside Git. The automatable part: `photo_inventory.py --check` (counters) and the hash of the directory |
| M-STORY-027-09 | Rules and the bucket on the emulator and production: a direct GET without a token, as a guest, as another account, viewer+ | A refusal without the right, reading for viewer+; the photo documents — only viewer+ |
| M-STORY-030-01 | The mini card on the synthetic "family" site (mock), 390×844 and 1280×800, PL/RU/EN/UK | A portrait or initials under the branch band, the name wraps, the years are muted, "Член семьи" is muted and does not look like a link; nothing is cut off. After the screens of STORY-032/037/038 — in the full story, the comments and the list of likes |
| M-STORY-031-01 | Self-link on the synthetic "family" site (mock, `stories_enabled`), 390×844 and 1280×800, PL/RU/EN/UK; a real iPhone Safari and Android Chrome (touch, on-screen keyboard, VoiceOver) | The explanation and the button are readable, the choice dialog is not cut off, the keyboard does not cover the field and the confirmation buttons, the focus is visible and returns to "To ja…"; iOS Safari — only on a real device (Chromium emulation is no substitute) |
| M-STORY-032-01 | Stories on the synthetic "family" site (mock, `stories_enabled`), 390×844 and 1280×800, PL/RU/EN/UK; a real iPhone Safari and Android Chrome (touch, VoiceOver, the system "back" button) | The section and the full story are readable, marks are distinguishable not only by color, the focus is visible, the sheet expands, the tree does not move |
| M-STORY-033-01 | Editor on a real iPhone Safari and Android Chrome (on-screen keyboard, VoiceOver/TalkBack, system back button, text of 60 lines, landscape) | The focused field and the Save button stay reachable above the keyboard; nothing zooms; draft survives switching apps |
| M-STORY-034-01 | Photos of a story on a real iPhone Safari (camera, gallery, HEIC) and Android Chrome (camera, gallery), 390x844 and landscape, with the flag on (staging or owner's test only) | Choosing from the camera and the gallery works, HEIC from the iPhone is converted and shown, progress and retry are readable, nothing zooms; NOT performed on 08.12.2026 (no real-phone check available) |
| M-STORY-035-01 | Marks "@" on a real iPhone Safari and Android Chrome (on-screen keyboard, autocorrect, suggestions pinned to the keyboard, text scrolling above them, landscape) | Autocorrect and the keyboard never break a mark; suggestions stay above the keyboard and the line being written stays visible; NOT performed (no real-phone check available) |
| M-STORY-035-02 | Marks "@" with VoiceOver (macOS or iOS) and TalkBack: the suggestions, the chosen row, the notice "usunięty z uczestników", the settings of a mark | The chosen row and the notice are announced, marks are reachable and named; NOT performed |
| M-STORY-036-01 | The floating button "+ Dodaj historię" of the tab "Rodzinne historie" on a real iPhone Safari (safe area, the home bar, the last card, landscape) with the flag on (staging or owner's test only) | The button is above the home bar and does not cover the last card | NOT performed (the owner has no phone check) |
| M-STORY-036-02 | The keyboard path of the tab (the switch, the filter and its suggestions, the cards) on desktop browsers: the focus rings and the order of Tab, visually | The focus is always visible and follows the visual order | NOT performed |
| M-STORY-037-01 | Comments on a real iPhone Safari and Android Chrome (390x844 and landscape) with the flag on (staging or owner's test only): focus in the field, the on-screen keyboard, "Wyślij", delete with the confirmation | The keyboard never covers the field or "Wyślij", nothing zooms, the text typed stays | NOT performed (the owner has no phone check) |
| M-STORY-038-01 | The heart, the line of the likers and their list on a real iPhone Safari and Android Chrome (390x844 and landscape) with the flag on (staging or owner's test only), the focus ring on desktop | The heart and the line are readable, the list stays inside the panel, a press is not missed (44x44), the focus is visible | NOT performed (the owner has no phone check) |
| M-STORY-030-02 | After the platform release: `family:member link/show/unlink` on production with the owner's test account, `/me` in the "family" mode | The link is visible in `show`, `/me` returns `personId`; `access/{uid}` is unchanged; done by the owner |
| M-STORY-027-21 | Real Google on three domains and a phone: sign-in, a return without a window, sign-out, an account without the right, revoking (≤30 s), the look of the header | Works on every domain (Authorized domains, CORS of the bucket); done by the owner |

## 26. Guest view: the public tree (STORY-039)

Synthetic data only. Pure rules (frames, card text from the full and from the reduced snapshot shape, guest layout, highlight sets, fit and zoom, tap snapping, tooltip placement, colour pairs, CSS constants): `tests/test_guest_view.cjs`, guest golden `tests/golden/e2e-layout-guest.json` (the family golden is unchanged). Browser tests: `tests/test_guest_view_e2e.py` (the page of `tests/test_e2e.py` without the classic-guest flag; the older guest tests set `window.GENEALOGY_CLASSIC_GUEST = true`, defined only by tests). Assets in the built site: `tests/test_hosted_build.py` (TC-STORY-039-09). Automatic coverage in `test_guest_view_e2e.py`: 01 (structure, focusables, no Firebase request), 02 and 03 (geometry, four lines, years only, accessible name, long and diacritic texts, the same card from the reduced snapshot = 14), 04, 05, 06 (halo and core per vine), 07 (wheel and pinch limits, drag on a card, fixed background), 08 (skip link, keys, ring, no trap), 09, 10 (widths 320/390/430, 844x390, desktop, select font 16 px), 11 (sign in and out), 12 (double click, reduced motion), 13 (tooltip hover, Escape), 15 (self-hosted fonts, no foreign host, EB Garamond used for Ж/Ї/ę), 16 (pixel contrast on the painting AND the paper panel since STORY-044: only the cards, the vine layer and #guest-ui are hidden, 20 px patches in the tree band, vine core against halo on rendered pixels), 17 (rows follow the guest layout). Controls row probe (320, 390, 600, 601 px; PL/RU/EN/UK) was a one-off measurement: one row, 44 px high, top 12, gap 8, no horizontal scroll. Manual: M-STORY-039-01 (real phones, iOS Safari and Android Chrome) - NOT performed.

| ID | Check | Expected | Automatic |
|---|---|---|---|
| TC-STORY-039-01..17 | See the card STORY-039 in `backlog.md` | See the card | Yes (see above; partial depth for 05, 07, 12, 13: the touch-snapping distances and the long press are covered by the pure rules in `test_guest_view.cjs`) |
| M-STORY-039-01 | Real phones | NOT performed | No |

## 27. Reduced guest snapshot (STORY-040)

Synthetic data only: one bundle where every field of every person and marriage holds a unique marker, in PL/RU/EN/UK. Python: `tests/test_guest_snapshot_reduced.py` (markers in the site, manifest, ZIP and offline file; the allow-list refuses every kind of leak; exact file set with the sign-in on and off; notes with a date trimmed to the year in PL/RU/EN/UK, dropped notes, the log without text; portraits; the hosted CI with manifest versions 3, 4 and 5), `tests/test_snapshot_source.py`, `tests/test_hosted_build.py` (version 3 kept alive by `tests/legacy_v3.py`). Browser: `tests/test_guest_reduced_e2e.py` (the same view from the full and the reduced snapshot, the years line, the request log, the family mode on the reduced site, the `file://` package from the unpacked ZIP). The family suites of STORY-027..038 run on the reduced site; the mock of the API serves the snapshot v3 of the same tree (`SITE_API`), and the few tests that open Details as an older guest use `SITE_FAMILY_V3`.

| ID | Check | Expected | Automatic |
|---|---|---|---|
| TC-STORY-040-01..12 | See the card STORY-040 in `backlog.md` | See the card | Yes (10 and 11 at 1280x800 and 390x844; the 320 px look of the package is manual and NOT performed) |
| TC-STORY-040-13 | Control address after the publication: removed paths, the live manifest version, one reload after the old site, family mode | See the card | NOT performed (the data is not published yet) |
| TC-STORY-040-14 | Release checklist on the owner's computer (order, build-only output, no PDF regenerated) | See the card | Partly: see the card |
| M-STORY-040-01 | The package from a disk and the site on real phones | NOT performed | No |

## 28. Calmer guest background and the paper panel (STORY-044)

Synthetic data only: the 12-card tree of `tests/test_guest_view_e2e.py` and a 5-card tree cut by a route handler (`five_cards_handler`, the technique of `approximate_handler`). Pixel measurements use two screenshots (whole page, and cards, vine layer and `#guest-ui` hidden with the panel and the painting left) and drop every 20 px grid patch where they differ. The real 62-card tree is private: TC-STORY-044-11 is manual. Browser tests: `tests/test_guest_view_e2e.py` (`TC44Background`, `EditorPanel`, the updated TC-STORY-039-16), `tests/test_guest_reduced_e2e.py` (the package); pure rules and the selector scope: `tests/test_guest_view.cjs`. The veil is .65, not the .5 of the card (see `design-rules.md`).

| ID | Check | Expected | Automatic |
|---|---|---|---|
| TC-STORY-044-01 | Luminance spread of the grid patches in the card box, 1280x800, 12 cards | At most 1.6:1 at 1280x800 (old 2.41:1 by this method, new 1.53:1) and at 2560x1080 (1.46:1); 390x844 (1.57:1, 39 patches) is not asserted; at least 20 patches | Yes (`test_TC_STORY_044_01_...`) |
| TC-STORY-044-02 | Contrasts on the new background (= TC-STORY-039-16): parts of the card, vine core against halo on pixels | Text 4.5:1, rings and edges 3:1, vine/halo: at 5 or more points at 4:1 and a median of 4:1 over all points (the minimum is printed) | Yes (`test_16_text_and_edges_on_the_painting`) |
| TC-STORY-044-03 | Option C computed values; the panel box = card box + max(40 px, 12 % of the smaller side), 2 px; edge alpha 0; under vines and cards; pointer-transparent; a tap clears the selection; 390 touch, 1280, 2560x1080, 5 and 12 cards | As written | Yes |
| TC-STORY-044-04 | Wheel, drag, double click, +, -, arrows, 0; pinch and double tap on 390 | The panel follows within 2 px; the painting layer is unchanged | Yes |
| TC-STORY-044-05 | Family mode, the older mode, print emulation, the local editor, sign-out back to guest, the package | No panel and the old background values outside the guest view; the package is the guest view and equals the site | Yes (`TC44Background`, `EditorPanel`, `test_guest_reduced_e2e.py`) |
| TC-STORY-044-06 | Network log of load, four languages, a selection; files named by the style sheet | No new request or file; the same ten files, each of the baseline byte size; no foreign host | Yes |
| TC-STORY-044-07 | Widths 390, 1280, 2560x1080 with 5 and 12 cards; resizes and rotation; smoke 320, 430, 844x390 | Panel sized by the formula, no page scroll, controls above the panel, margin recalculated | Yes |
| TC-STORY-044-08 | No backdrop-filter; the panel is a child of `#world`; no mutation of body or `::before` during a drag; reduced motion | As written | Yes |
| TC-STORY-044-09 | Every added or changed selector starts with `body.guest-view`; no print rules; guest print equals screen | As written | Yes (`test_guest_view.cjs` and `test_TC_STORY_044_09_...`) |
| TC-STORY-044-10 | Full `sh tests/run_all.sh` | Green | Yes |
| TC-STORY-044-11 | Real 62-card tree: spread, vine/halo, performance trace, the designer's look | Per the card | NOT performed (manual) |

## 29. Editing Details on the site (STORY-045)

Synthetic data only: the 12-person mock of `tests/family_mock.py` with the accounts `editor`, `editor2` and a viewer. The platform side (cases 02, 04, 07, 08, 09, 12, 17, 18, 19, 25) is tested in the platform repository; the byte comparison of the contract copy is TC-STORY-045-31. Tests: `tests/test_details_edit_e2e.py`, `tests/test_details_write.cjs`, `tests/test_details_edit_contract.py`, `tests/test_details_edit_privacy.py`, `tests/test_details_edit_docs.py`.

| ID | Check | Expected | Automatic |
|---|---|---|---|
| TC-STORY-045-01 | An editor saves a field; the request equals the contract; only changed fields; removal; no cache after a write | One PUT with `baseVersion`, the changed fields and `confirm`; Details show the new text | Yes (`test_TC_STORY_045_01_...` in e2e and cjs) |
| TC-STORY-045-03 | Entry: the button, its accessible name, only family mode, editor and flag; guest and viewer | Button only for an editor in the family mode with the flag on | Yes |
| TC-STORY-045-05 | The server says 403 (rights withdrawn) | The account is rechecked; no button after that; typed text stays on screen | Yes |
| TC-STORY-045-06 | Sign-out or expired session during editing | The form closes without a request; "Sesja wygasła" with a sign-in button on 401; text stays | Yes |
| TC-STORY-045-07, 08, 09 | Server refusals 404, 413, 422 with codes | Matching text per code and field; no loss of text | Yes (UI part; the server part is platform's) |
| TC-STORY-045-10 | Limits at the boundary, normalisation, no Cyrillic in Polish, control characters | Refused before the request where the site can know; the server answer is shown otherwise | Yes |
| TC-STORY-045-11 | Payloads: no markup interpreted, no field outside the contract, no forged author | Plain text only; the request has no author | Yes |
| TC-STORY-045-13 | Privacy: guest snapshot, manifest, ZIP, package and PDF input have no Details; `Data/` unchanged; Git has only code, tests and synthetic fixtures | As written | Yes (`test_details_edit_privacy.py`) |
| TC-STORY-045-15 | The site flag: default off, hosts, off means no button and no editor request | As written | Yes |
| TC-STORY-045-16 | A guest makes no request and loads no editor module before "Войти" | Empty request log | Yes |
| TC-STORY-045-20 | Each failure kind has its own text and retry: offline, rate, too large, off, server error | Typed text is kept | Yes |
| TC-STORY-045-21 | Geometry at 320x700, 390x844, 430x900, 844x390, 1280x800 in PL/RU/EN/UK, long text, every state | No horizontal scroll, targets 44 px, fields 48 px with 16 px text, Save reachable | Yes (a look on real phones: manual, NOT performed) |
| TC-STORY-045-22 | Keyboard: order of focus, Esc, Enter in a field, focus return, labels | As written | Yes (a screen reader: manual, NOT performed) |
| TC-STORY-045-23 | Structure: group, labels, marks, counter, death place hidden for the living | As written | Yes |
| TC-STORY-045-25 | Site step: an edit is in the export of the database and the import helpers read it back | `test_details_edit_privacy.py` (the real Firestore write and export are the platform emulator's test) | Yes (site step only) |
| TC-STORY-045-27 | Unsaved text: language, person, close, Esc, Back, reload prompt | The inline box with three answers; Back keeps one history entry | Yes |
| TC-STORY-045-28 | Conflict 409: untouched fields follow the server, typed stay, a clash shows both | As written | Yes |
| TC-STORY-045-29, 31 | Four languages, marks as characters, stale confirmation; the contract mirror | As written | Yes |
| TC-STORY-045-30 | Whole-person token, lost-update and repeated save | Second save uses the new `baseVersion` | Yes |
| TC-STORY-045-32 | Documents: rules, AGENTS.md, project profile, design rules, deploy, cases, status, history | As written; no limit numbers in `rules.md` | Yes (`test_details_edit_docs.py`) |
| TC-STORY-045-14 | Dropped by the owner | - | - |
| TC-STORY-045-26 | Real phones, Safari and a screen reader | NOT performed (the owner's manual check) | No |

## 30. Phase-1 closure (STORY-046)

Synthetic data only. Tests: `tests/test_closure_046_geometry_e2e.py` (01-03), `tests/test_closure_046_site.py` (04-06), `tests/test_flaky_retry.py` (09-10), `tests/test_closure_046_docs.py` (11-16). 07 and 08 are the existing PDF, guest-network and snapshot tests. 17-19 and 20 are manual; 21-27 (backups, alerts) need the platform console and the owner; 28-33 are the owner's own checks (NOT performed). The card: `sdlc/backlog.md`.

| ID | Check | Expected | Automatic |
|---|---|---|---|
| TC-STORY-046-01 | Guest: `.tree-canvas` has no clip-path; the pixel at the first card's left edge is the card, also after the tree is dragged into the old 48 px strip; 1280x800 and 390x844 | `none`; card visible | Yes |
| TC-STORY-046-02 | Family mode: the gutter clip (48 px, 40 px on the phone) and the first card position equal the values recorded before the change | Equal within 0.5 px | Yes |
| TC-STORY-046-03 | The viewer with the scale (local viewer/editor page): the same values | Equal | Yes |
| TC-STORY-046-04 | The hosted build: every HTML page has exactly one `<meta name="robots" content="noindex, nofollow">` | One per page | Yes |
| TC-STORY-046-05 | The hosted build: `robots.txt` is `User-agent: *` / `Disallow: /`; no `X-Robots-Tag` header | Exact bytes | Yes |
| TC-STORY-046-06 | The ZIP / `file://` package: the same files as before, `index.html` with the meta tag, no `robots.txt` | As written | Yes (the `file://` behaviour: `test_guest_reduced_e2e.py`) |
| TC-STORY-046-07, 08 | The PDF tests, the guest-network and snapshot tests | Pass unchanged | Yes |
| TC-STORY-046-09 | A test with the retry marker that always fails still fails the run (one retry, no more) | Run fails | Yes |
| TC-STORY-046-10 | A flake is retried once and reported as `FLAKY-RETRY`; exactly the known flaky tests carry the marker; no assertion changed | As written | Yes (+ diff review) |
| TC-STORY-046-11 .. 16 | `support.md` sections, size, no secrets, commands exist, owner-only marks; history labels in `deploy.md`; no contacts-button promise; minors rule and support mode; exposure fact | As written | Yes |
| TC-STORY-046-17 | After the deploy: `robots.txt` (200, `text/plain`) and the meta tag on both hosts | As written | No (manual curl) |
| TC-STORY-046-18 | Before/after screenshots of guest, family and viewer at both widths | Family and viewer unchanged, guest edge visible | No (manual, designer) |
| TC-STORY-046-19, 20 | A fresh reader follows `support.md`; new rule texts do not contradict old ones | Gaps listed | No (manual) |
| TC-STORY-046-21 .. 33 | Backups, alerts, owner checks | NOT performed (devops/owner), see the card | No |
