# Transition to shared storage in Firebase

Prepared: 26.11.2026; updated: 01.12.2026. The shared platform already has Google sign-in, Firestore, verified Rules and the first admin; the tree integration, family data and photos have not been moved yet. STORY-011 was resumed on 30.11.2026 and is in progress as part of EPIC-004 (see the STORY-011 section below). The steps below are the order of separately assigned work.

The goal is real family sign-in, saving stories for all permitted users, photo upload and linking one item to several people. The public site stays on the existing Spark Hosting `familytree-9505c`; private operations use the separate Blaze backend `vynogradskyi-platform`. For these scenarios, managed Authentication, Cloud Firestore and Cloud Storage with permission checks on the Firebase side are enough.

This guide is tied to [EPIC-001 and EPIC-002](backlog.md). It does not split the epics into stories. Permanent constraints are in [rules.md](rules.md), the interface in [design-rules.md](design-rules.md), the current publication in [deploy.md](deploy.md).

## Agreed decisions and implementation ownership

| Area | Where to implement | Confirmed state / next step |
|---|---|---|
| Shared Auth, ACL, roles, Rules and indexes | [platform](https://github.com/vynogradskyi/platform), branch `codex/platform-foundation` | Google provider, Firestore `(default)` in `europe-west1`, Firestore Rules released; the owner got admin |
| Shared client and administrative operations | `platform/src/client.ts`, `api/src/shared/policy.ts` (shared by client and API since STORY-022), `scripts/access.ts` | TypeScript/Node.js; separate sign-in for each site. The browser does not manage users; future trusted Functions/API live here too |
| Tree interface and its cloud adapter | This repository, `web/` and the build | Not connected yet; keep the guest, languages and IndexedDB/ZIP. Existing Python utilities stay Python, the localhost server is not published |
| Family schema, facts, portraits, source of truth | This repository; agreed backend schemas/checks — platform | Permanent IDs and confirmation of facts are kept. The Firestore model and bundle export of STORY-011 are here (`scripts/firestore_model.py`); the source of truth since 2026-12-02 is Firestore (`apps/familyTree/trees/main`), `Data/` is an export |
| Public snapshot | `scripts/publish_family.py`, Hosting `familytree-9505c` | Self-contained HTML/CSS/JS/JSON and permitted photos on Spark; no public requests to the paid database/Storage |
| Hub `vynogradskyi.com` | platform sources, separate Spark Hosting | For now local `http://localhost:5173`; the public target and DNS are not configured yet |
| To-do and CV | Future separate interfaces/repositories | Shared permissions in platform; public CV/PDF without sign-in. Domain logic is not created yet |

The current ACL is `access/{uid}` with `enabled`, `globalRole: user|admin`, `email` and an `apps` map; known IDs are `familyTree`, `todo`, roles are `viewer/editor`. Unknown IDs are closed even to the global admin. An active Google account with a verified email is checked; the permission is assigned by a trusted command by UID. An automatic email whitelist and an admin panel are not implemented. The examples of access for a wife/child/mother are not actual assignments; do not store account data in Git.

Each subdomain has a separate sign-in session, shared SSO is not needed. The Firebase token belongs to the backend project, so the Rules check the resource and the permission for the tool; the subdomain name, CORS and hidden links do not replace this. Do not create a duplicate Auth/ACL in the tree and do not release shared Rules from its CI. With a neighboring checkout, the local instructions are in `../platform/sdlc.md` and `../platform/docs/deploy.md`. The exact shared process is [platform/sdlc.md](https://github.com/vynogradskyi/platform/blob/codex/platform-foundation/sdlc.md), the release is [platform/docs/deploy.md](https://github.com/vynogradskyi/platform/blob/codex/platform-foundation/docs/deploy.md).

## STORY-011 as part of EPIC-004 — the tree in Firestore

On 26.11.2026 the user requested a story for the server side, the database and the photo transfer; on 30.11.2026 it was reformulated as the first story of [EPIC-004](backlog.md): the "tree / cards / Details" model and an idempotent transfer of the four-language data to Firestore with reconciliation. Photos and their transfer to Cloud Storage are STORY-023, the read API for the family is STORY-022, the write path and building the snapshot from the database is STORY-024, staged loading in the client is STORY-021. STORY-011 also provides the basis of protected storage for STORY-010 (contacts for the family only), but does not transfer the contacts.

The single source of truth is Firestore (switch done 2026-12-02, edits go through the STORY-024 write API); two independently edited copies are not created. The transfer is repeatable and resumable, local files are not deleted; before the production switch a backup of `Data/`, a database export, a run on a test project and a reconciliation with no discrepancies are required.

On 27.11.2026 STORY-011 was postponed; on 30.11.2026 the owner resumed it as the first story of EPIC-004 (photos moved to STORY-023, API to STORY-022). State as of 01.12.2026: the code of stages A/B is committed (tree `feb648e`, platform `c3f34e0`), verified on the emulator. There have been no cloud writes yet. Stages C (test project) and D (production transfer and `--switch`) are performed by the owner manually — steps 4–5 of the runbook in [deploy.md](deploy.md#write-release-and-source-of-truth-switch-epic-004-performed-by-the-owner).

**Owner decisions on STORY-011 (30.11.2026):**
- Firestore paths in `vynogradskyi-platform`: `apps/familyTree/trees/main` — the tree document (relations, marriages, portrait flag, no texts about people); `…/cards/{lang}` — cards, one document per language (pl — fields, ru/en/uk — translation `{values, source}`); `…/details/{personId}_{lang}` — the Details of each person in each language, even empty ones, with the open questions "Do wyjaśnienia"; `…/details/_tree_{lang}` — open questions without a person, and in translations also translations of closed or unattached questions: they are stored only for reversible restoration of `Data/Information` (the basis of STORY-024), and are not meant for display by the site or the API. `photoCredits` are not transferred; the log and `family-presentation.json` stay in `Data/Project`.
- The document version is the sha256 of its canonical JSON; a repeated transfer writes only the changed documents.
- Division: the model, JSON Schema (`Data/Information/family-tree-store.schema.json`) and bundle export are in this repository in Python (`scripts/export_firestore_bundle.py`, the bundle outside Git in `Data/Project/firestore-sync/`); Rules (`apps/familyTree/trees/**`: read for the family by `familyTree`, any client write forbidden) and the `npm run family:sync` command (plan / `--verify` / `--apply`, Admin SDK) are in platform, branch `feat/family-tree-store`.
- A separate test project (Spark) is stage C; the production transfer, backup and switch of the source of truth are stage D, done 2026-12-02 (the test project was skipped by the owner's decision); the source of truth is Firestore.
- The switch is recorded by the flag `Data/Project/source-of-truth.json` (outside Git, created only manually: `python3 scripts/source_of_truth.py --switch --project … --report …`). With the flag, the local editor and `family_store.save_information` do not write to `Data/` (HTTP 423, a banner in the editor) until STORY-024.

Actual releases are recorded in `deploy.md`.

## STORY-022 — read API for the family

Implementation 01.12.2026 (no commit and no release): endpoints `GET /v1/family-tree/tree`, `GET /v1/family-tree/people?lang=pl|ru|en|uk`, `GET /v1/family-tree/people/{personId}/details?lang=…` in the existing `platform-api` (Cloud Run, `europe-west1`, platform branch `feat/family-tree-read-api`). The response contract `familyTree/view@1` belongs to this repository: schema `Data/Information/family-tree-view.schema.json`, reference implementation `scripts/view_model.py`, fixture `tests/fixtures/firestore/expected-view.json` (a copy in platform `tests/fixtures/family-tree/`, checked against the neighboring checkout). Translations are applied by the server following the rules of `web/i18n.js`, but the translation source is compared as canonical JSON (sorted keys; Firestore returns map keys in its own order, unlike `JSON.stringify` on the site): each person and question in ru/en/uk has `translation {pl, stale, missing}`; Details only for IDs from the tree's `personOrder`; the responses have no `photo` — until STORY-023 portraits come from the public snapshot; the service `details/_tree_{lang}` are not returned.

The server checks the Firebase ID token (`checkRevoked=false`), a Google account with a verified email and `access/{uid}` through the shared `policy.ts` (`familyTree` viewer/editor or admin, as in the Rules; ACL cache 30 s — revoking `enabled:false` takes effect within 30 s at most). A weak `ETag` from the implementation version (`VIEW_IMPLEMENTATION`, kept in sync in Python and TS) and the sha256 of the documents, the sha256 of the documents is rechecked when building the response (a mismatch gives `503`), `304` only after authorization, `Cache-Control: private, no-cache`, response cache 60 s. CORS and the `Origin` check — only the three site domains; in-memory limits per instance 300/min per IP and 120/min per user (`429`); the IP is taken from `X-Forwarded-For` taking `TRUSTED_PROXY_HOPS` into account (0 for a direct `*.run.app`; with a Hosting rewrite or a load balancer in front of the API — their number, a checklist item of the domain itself). Enabling is by env `FAMILY_TREE_API_ENABLED=true`, the tree path is `FAMILY_TREE_ID` (default `main`; on the production service `platform-api` another value disables the API without an explicit `FAMILY_TREE_ALLOW_NON_MAIN=true`). The TC-05/06 measurement on a temporary synthetic `trees/staging` is done manually by the owner/devops on a separate temporary service `platform-api-staging` with the platform command `npm run family:staging` (upload, measurement, deletion of data and service); the production service is not changed for the measurement.

## STORY-024 — write through the API and building the snapshot from the database

Owner decisions 01.12.2026 (the plan was approved "as recommended"):
- While photos are not moved to Cloud Storage (STORY-023), portraits do not change in Firestore mode. New portraits are added by a data task.
- On save, `review.json` is not written. The edit history is the audit `apps/familyTree/audit` (outside the tree rule, closed to clients), with a "before" snapshot.
- The local editor is not added to CORS: the local server proxies requests to the API with the owner's token. Config — the Web app of the project `vynogradskyi-platform`, file `Data/Project/platform-web.json` outside Git. Sign-in only on `localhost`.
- After the switch, data tasks go the "export → edit → return" way.
- The "Do wyjaśnienia" questions are stored in `review.json`.
- Release in stages A→B→C→D, with a separate commit and an owner checkpoint at each.

**Stage B (platform, commit `854d39c` on `codex/platform-foundation`, not pushed and not released).** `FAMILY_TREE_WRITE_ENABLED=true` enables GET `/v1/family-tree/source` and PUT `/v1/family-tree/people/{personId}` for editor/admin only. The ACL is re-read inside the transaction; a conflict of base fields gives 409. Audit: metadata/versions in `apps/familyTree/audit/{id}`, full old documents in its closed subcollection `before`, atomically with the edit. With the writer, the read cache is disabled for consistency of instances. `family:export` produces a consistent Firestore bundle; `family:sync --apply` for restore checks the full base in a transaction (even with no changes), limit 400 operations/4 MB — exceeding it refuses without writing. The ordinary initial migration keeps the bundle mode. The local editor (stage C) is not connected yet.

**Stage C (tree, local editor; commit `2851f63` in main, site released, nothing changes on the site).**
- **When it turns on.** Only with the `source-of-truth.json` flag with `source: firestore` and without an open checkout. Without the flag or with a checkout the editor still writes to `Data/` (the behavior did not change, covered by tests).
- **Config.** `Data/Project/platform-web.json` outside Git, sample — `examples/platform-web.example.json`: `apiKey`, `authDomain`, `projectId`, `appId` of the project's Web app and `apiBase` (the address of `platform-api`). `projectId` must match the project of the flag. `apiBase` is `https` only, local `http` is allowed for the emulator/mock. The optional `authEmulator` is allowed only together with a local `apiBase`. If the file is missing or wrong, the editor stays read-only with the previous lock and a clear hint in the menu and the console.
- **Sign-in.** The Firebase Web SDK (`firebase-app`/`firebase-auth` 10.12.2 from `www.gstatic.com`) is loaded only by the local editor in this mode, never on the site. Google sign-in (`signInWithPopup`) is only on `http://localhost:<port>`: in Firestore mode the server opens this address at once, and on `127.0.0.1` the menu has an "Otwórz na localhost" button. The buttons "Zaloguj się przez Google" / "Wyloguj" are in the menu, the status shows the account address. Accepted risk: the SDK is imported dynamically from gstatic without an integrity check (there is no SRI for `import()`) and runs in the origin of the local editor. Moving the SDK to `web/vendor` is the owner's decision.
- **Proxy.** The browser sends the ID token only to the local server (`X-Editor-Token` + `Authorization`, `Host` must be `localhost`). `scripts/platform_proxy.py` forwards `GET /v1/family-tree/source` and `PUT /v1/family-tree/people/{id}` without `Origin`. The token is not stored and not written to the log, and the API address is not passed to the browser. Redirects are rejected so the token does not go to another address (including over http). There are no roles or ACL in the tree: permissions are checked only by the API (`access/{uid}`). The API CORS did not change.
- **Reading.** After sign-in the tree is redrawn from `/source`. Open questions come from `review.json` (Q8), portraits from the local `Data/Photos`: a missing file is skipped (`build_payload(missing_photos=True)`). The files of `Data/` and `web/family-data.js` are not written. The server does not compute the layout for this state (`build_payload(layout=False)`): the browser computes it anyway with the same `web/family-layout.js`, while a Node run took about 8 s on 133 people. The browser recomputes the layout after sign-in (about 1.7 s of the main thread on 133 people) only when its inputs differ: the order and `id` of people, `Mommy`/`Daddy`/`siblings`, `rootPersonId`, marriages (`id`, `personIds`, `status`, `previousRelationshipId`) and `family-presentation` regardless of key order. Names, dates, texts and photos always come from the database response. If the layout fails on the database data, the shown tree stays as before, and the status shows "Nie udało się ułożyć drzewa z danych bazy…"; editing is closed meanwhile. Records are loaded once per account: a repeated sign-in event of the same user is ignored, the response of a stale attempt is discarded, during loading the status shows "Wczytywanie danych z bazy Firestore…". When the local editor is opened (both modes) and after saving to `Data/` the browser does not recompute the layout but takes it from the server response: it is computed by the same `web/family-layout.js` through `layout_runner.cjs`, the `layoutPolicy` version is checked, every person must have a node. The editor response also carries `layoutCode` — the sha256 of the files `card-metrics.js`, `line-routing.js`, `family-layout.js` with which the server computed. The field is filled only if these files match those the server serves to the browser; otherwise it is `null`, and the browser computes the layout itself. The server rebuilds the cache if the layout code changed while it was running. Site snapshots do not get `layoutCode`. Previously this cost about 1.7 s in Chrome and 4+ s in WebKit on 133 people; in Safari with an open Web Inspector — up to tens of seconds. The public site still computes the layout itself: its data snapshot may be older than the code. The regression on a synthetic set of 151 people is `EditorFirestoreLarge` in `tests/test_e2e.py`: one `/source`, zero extra layouts, one redraw, zoom and clicks without redraws. The same place checks recomputation with another parent, no recomputation with another name, and the rollback on a layout error. Load failures (401/403/404/503/network) are shown by separate "nie wczytano danych" messages, without "Nic nie zapisano".
- **Saving.** The body is `person`/`basePerson`/`baseMarriages`/`marriages` (+ `translation`/`baseTranslation`). Before the PUT the server checks the request shape as the API does (`write_model.check_request`: without `basePerson`/`baseMarriages`/`marriages` — `request_invalid`), checks the schema of the records from `/source` (a violation is a source error, 503) and runs the same reference `person_change.apply_change(photos=False)`, so validation errors are shown with the former Polish messages with a code and do not reach the API. A 409 (local or from the API) gives the message "data changed in the database… the fields stay in the form", and the form does not close. API responses 401/403/404/413/429/503 and a network failure are translated into clear messages; an unknown 400 code is shown as "Serwer odrzucił zmianę (kod: …)". If the PUT succeeded but re-reading `/source` failed, the response is "Zapisano w bazie… odśwież stronę", and the "Zapisz" button is blocked so a repeat does not give a false 409. If the connection broke after the PUT was sent (timeout, disconnect) or the 2xx body is not JSON or is truncated (`IncompleteRead`), "nie wiadomo, czy została zapisana — odśwież stronę" is shown, not "nic nie zapisano". `review.json`, backups and `Data/` are not written (Q2). The photo fields in the form are disabled, a request with a photo is rejected with `photo_unsupported` (Q1, until STORY-023).
- **Tests.** `tests/test_editor_platform.py` (14, API mock `tests/platform_mock.py` on the `write_model` reference): TC-01/02/03/06, refusal without sign-in and for viewer, byte-for-byte immutability of `Data/`, missing and wrong config, `Data/` mode without the flag, success without refresh, unknown PUT outcome, refusal of a redirect, request shape and source failure. In `tests/test_e2e.py` the class `EditorFirestore` (2) checks sign-in with a substituted SDK, saving, a conflict with the typed input preserved and sign-in only on localhost. `EditorFirestoreLarge` (3) checks sign-in on 151 people. Everything is wired into `run_all.sh` and CI.

**Stage A (tree, reference; without platform).**
- **Editing one person.** `scripts/person_change.py` is a pure function, and the local editor uses it too. The locking works like this:
  - a conflict is determined per person: `basePerson`/`baseMarriages`/`baseTranslation` give `version_conflict`. The hash of the shared document `cards/{lang}` does not serve as a lock;
  - an edit in RU/EN/UK changes only the translation, the Polish texts must stay unchanged.
- **Applying to model documents.** `scripts/write_model.py`: new documents are sealed with sha256, open questions in Details do not change. In Firestore mode any photo changes give `photo_unsupported`.
- **Error codes.** `editor_validation.ValidationError.code`; the Polish messages are kept. The codes and the order of checks are part of the contract.
- **Shared contract.** `tests/fixtures/firestore/write-cases.json` (`familyTree/write-cases@1`): 55 cases on the synthetic `expected-bundle.json`, for each the sha256 of the changed documents (and sorted `changedFields`) or an error code. The TS port of the API at stage B runs it too. Three files are copied to platform `tests/fixtures/family-tree/`: `write-cases.json`, `expected-bundle.json` and `family-tree.schema.json`; the match of the copies is checked byte by byte.
  - `base*` are compared canonically: objects regardless of key order, arrays with order.
  - The API requires `basePerson`, `baseMarriages`, `marriages` (and `baseTranslation` for a translation), otherwise `request_invalid`. Damaged database documents are a separate server error, not `request_invalid`.
  - The write metadata (`updatedAt`/`updatedBy`) is not part of the sealed documents — it is stored in the audit, so versions depend only on the data.
- **Exporting the database to `Data/Information`.** `scripts/import_firestore_bundle.py <family:export export>`:
  - works only after the switch and only for `source.kind = firestore` from the project named in the flag;
  - checks sha256 and schemas, writes 4 files atomically;
  - saves a backup in `Data/Backups/export/` and a record in `Data/Project/firestore-export.json`;
  - `--checkout` opens a local edit of the same project: the lock is lifted until the next import without `--checkout`.
  - The import refuses only if at least one part of the local edit has a different version in the new export, that is, the edit did not reach the database. The parts come from `firestore_model.document_parts`: the person's relations in the tree, their card or card translation, Details, a single marriage, open questions; with `--checkout` their sha256 are saved in `partsSha256` of the import record. So edits of other people through the API do not cause a refusal, even in the shared tree and `cards/{lang}` documents.
  - An import record without `partsSha256` (made before this fix) is compared by whole documents — the refusal message says so directly.
  - `--restore` warns if the bundle changes open questions: they come from `review.json` (Q8), and a discrepancy with the database may have arisen unintentionally.
  - A damaged import record also stops the import. A local edit can only be discarded explicitly — `--discard-local`.
  - There is no inter-process lock: the local editor must be stopped before the import.
  - Records from the export get the canonical key order, as `Data/` writes it: person fields — `PERSON_ORDER`, places — `city, country, region`, marriages — schema order, translations — `FIELDS`, questions — by id. So the import and the snapshot's `sourceSha256` do not depend on the order in which the database returns maps. The key order in already existing `Data/` files will be aligned by the first import; the data does not change.
  - In the current `Data/` files many people have fields in a non-canonical order, for example `firstName` before `id`. So before the first import the `sourceSha256` of a snapshot from the export and of a snapshot from `Data/` may differ, and they must be compared by data (parsed JSON), not by sha. After the import they match.
  - `--restore` works only with an open checkout of the project from the flag; the emulator flag is taken from the import record.
- **Returning an edit to the database.** `export_firestore_bundle.py` refuses after the switch. With `--restore` it takes the edit opened through checkout and puts `source.restore` and `base` — the versions of the export documents — into the bundle. `family:sync` must refuse if the database changed.
- **Site snapshot.**
  - After the switch the snapshot is built only from the export: `publish_family.py --bundle` / `build_readonly(bundle=…)`. Building from `Data/` and `--translations-only` are forbidden.
  - Only an export of the project from the flag is accepted, so an export of a test project will not reach the site. The check is shared with the import (`read_bundle(expected_project=…)`).
  - Before the switch `--bundle` is allowed only with `--build-only`.
  - Photos before STORY-023 come from `Data/Photos`.
  - Deploy is only by an explicit command without `--build-only`. After it the document version is written to `Data/Project/published-snapshot.json` — the basis of the "snapshot is stale" flag.

**Stage D (documentation and release; code — 01.12.2026, no commit).**
- **Audit.** `changedFields` in the audit record of `PUT /people/{id}` (platform `api/src/familyTree/writeModel.ts`) treats a missing key as `null`, like `person_change.changed_fields` in the reference. The editor form sends all optional fields (`title`, `occupation`, `*DateNote`, `deathCircumstances`). If the person did not have these keys in the database and now they are `null`, they no longer get into `changedFields`. The document itself still gets the keys with the value `null`, its version changes — as before.
- **Saving without substantive edits.** If a person is saved without substantive edits, but the form sent for the first time previously absent keys with the value `null`, the document still changes. Then an audit record with an empty `changedFields` appears, and the document version grows. This is expected, not an error. The code does not suppress it: the version must reflect the actual content of the document.
- **Contract.** A new shared case `pl-absent-fields-sent-as-null` in `write-cases.json` (the copy in platform matches byte by byte) and an emulator audit test in platform `api/tests/familyWrite.emulator.test.ts`.
- **Key removal.** A key that is absent from the request but was in the database does not get into `changedFields` in either Python or TS. The behavior is symmetric and did not change.
- **Release.** A single owner runbook — [deploy.md, "Write release and source-of-truth switch"](deploy.md#write-release-and-source-of-truth-switch-epic-004-performed-by-the-owner). In it, in order, with a check and a rollback at each step:
  - push platform;
  - Rules;
  - `platform-api` with `FAMILY_TREE_API_ENABLED` and the STORY-022 measurement on `platform-api-staging`;
  - STORY-011 stages C and D (reconciliation of snapshots by data, then `--switch`);
  - `FAMILY_TREE_WRITE_ENABLED`;
  - Web app, Authorized domains and `Data/Project/platform-web.json`;
  - manual check of the editor;
  - publication from the export;
  - data tasks (Q6);
  - general rollback.
- **Open owner decisions** — proposals, not part of STORY-024:
  - The Firebase Web SDK is currently loaded from `www.gstatic.com` without SRI (accepted risk of stage C). The alternative is to move `firebase-app`/`firebase-auth` to `web/vendor`.
  - A "re-read into the open form" button on a 409 conflict. Now the form keeps the typed input but the fresh database values are not substituted into it: the form has to be closed and opened again.

## What the first stage will deliver

| Area | Target state |
|---|---|
| Site | The existing Hosting and domain are kept |
| Sign-in | Firebase Authentication instead of a password check in public JSON |
| Family access | Membership and roles are checked by Firestore and Storage Security Rules |
| Stories | One record per story, permanent participant IDs, access from another device |
| Photo archive | Originals and reduced versions in Storage, description and people tags in Firestore |
| Tree | The current published snapshot, permanent IDs and the local process of clarifying data are kept |
| Guest | The existing tree and permitted public materials are available read-only |

Shared editing of names, dates, kinship and main portraits of the tree is a separate extension. At the first stage the cloud stories and photo archive do not change this data automatically. Adding an archive photo does not make it the main portrait.

## Step 1 Choose the family access rules

The shared identity and ACL are already chosen. Before the domain implementation only the remaining decisions are clarified; the proposals in the table must not be considered completed settings.

| Decision | Accepted state or proposal |
|---|---|
| Sign-in method | Google is accepted, the provider is already enabled in the shared backend. The old prototype passwords are not transferred |
| Admission to the family | After the first Google sign-in the owner checks the UID and assigns the ACL through Console/CLI; sign-in alone does not give family permissions |
| Visibility of new stories and archive photos | Family members only; the current public tree materials keep their mode |
| Changing materials | The author changes their own records, the administrator manages all |
| Moderation | New records are visible to the family at once; public publication is a separate future action |
| Location | Firestore is already `europe-west1`; agree the future bucket in the same region. At the 26.11 check the bucket was absent; check again |
| Costs | $5–10/month is a guideline, not a hard cap. Notification thresholds and abuse protection need separate setup/checking |

The first owner already got admin with a server-side write check on 27.11.2026. For the other members concrete accounts and an access matrix are still needed. Keep the personal list in local materials excluded from Git. The sign-in account and a person in the tree are different entities: a user does not have to correspond to a separate card.

## Step 2 Save the current state

The developer before the changes:

1. Reads the mandatory project documents, checks `git status` and preserves existing uncommitted changes.
2. Makes a local backup of the family JSON, translations, photos and the published Hosting manifest with checksums. Uses the current live snapshot, not old numeric summaries of the documentation.
3. Asks members to save a ZIP from every browser that has important drafts. The IndexedDB data of another device will not appear in Firebase by itself.
4. Records which files remain the source of the tree and which materials will be stored in the cloud. At the first stage the tree stays in the existing publication process.
5. Prepares the development on synthetic data in local emulators. For checking real Auth and cross-service permissions uses a separate test Firebase project with the same settings, without real family materials.

Result: there is a verifiable original copy and a way back to a working tree view. A PDF is not created at this step.

## Step 3 Configure the Firebase Console

Actions of the owner or of a performer to whom the cloud setup is assigned separately:

1. Check both projects: leave the public `familytree-9505c` on Spark; the [shared backend](https://console.firebase.google.com/project/vynogradskyi-platform/overview) `vynogradskyi-platform` is already on Blaze. Do not connect billing to the tree for the shared database, do not recreate existing resources.
2. In the backend check billing, budget and notifications. Notifications do not stop spending and may lag; $10 is not a guaranteed limit. [Cost control](https://firebase.google.com/docs/projects/billing/avoid-surprise-bills).
3. Use the already registered Web app `family-tree-web` and the shared platform client. The SDK config belongs to the backend, the Hosting target to Spark. Private Admin SDK credentials never go to the browser/Git/logs.
4. The Google provider is already enabled. Before a release check Authentication → Settings → Authorized domains for the sites actually used, localhost and test addresses. **Owner decision 12.12.2026 (STORY-042) lifts the old "do not enable e-mail/password":** the e-mail/password provider (not e-mail link) is enabled by the owner in the console as the LAST release step, after the platform policy (Rules, Storage Rules, API), the local account script and the site code with the flag off are live. Accounts are created only by the owner's local script `npm run family:account` in the platform repository (verified e-mail, role viewer or editor only, never admin, never a `todo` role); there is no self-sign-up and no automatic invitation. Before enabling check and record: enumeration protection on, one account per e-mail, password policy, e-mail quota and price, reset-link lifetime and template language. Rollback: set `web/sign-in-flag.js` to `emailPassword:false` and turn the provider off. The public CV needs no Auth.
5. Firestore `(default)`, Standard edition / Native mode, `europe-west1` is already created. The released default-closed rules belong to platform; agree extensions with all tools. Do not change the database location by creating a second copy.
6. If the photo stage is assigned separately, first check the bucket; create only a missing resource in the agreed region. Initial rules are closed, without public access. Check CORS, Storage→Firestore permissions, retention periods of deleted objects/versions and the privacy of download URLs. The Storage Rules have so far been verified in the emulator, the production release is not done.
7. For a new member after Google sign-in check the provider/email/UID, keep the previous ACL and assign the needed `apps`/role with a trusted platform command with `--apply` or through the Console. Read the result back. The platform admin role is not an IAM role and does not let the browser write the ACL.

For a European bucket do not count on the free Storage quota of separate US regions. The starting guideline of $5–10 a month depends primarily on the volume of photo delivery; backups and the test project are also part of the costs. [Firebase pricing](https://firebase.google.com/pricing), [Storage pricing](https://cloud.google.com/storage/pricing).

## Step 4 Implement the data and the permission checks

The paths of family stories were approved and implemented in STORY-029 (07.12.2026; not released to production): the former sketch `families/{familyId}/…` is replaced by the actual paths under `apps/familyTree/…`. Roles are taken only from the shared ACL `access/{uid}`; a second membership system is not created.

| Firestore path | Content |
|---|---|
| `access/{uid}` | The current shared platform ACL |
| `apps/familyTree/members/{uid}` | The link of an account to a card: `personId`, `linkedBy`, `linkedAt`, `source` (assignment — the command `npm run family:member`, STORY-030; self-linking — STORY-031); the client learns its own link through `GET /v1/family-tree/me` |
| `apps/familyTree/memberAudit/{id}` | Closed audit of link changes (who, to whom, when, previous link), STORY-030/031 |
| `apps/familyTree/stories/{storyId}` | A story `familyTree/story@1`: title, text in segments (text and tags `personId` + own text + `savedName`), participants with `via`, `personIds`, `language`, `authorUid`, dates, `version`, `photos` |
| `apps/familyTree/stories/{storyId}/comments`, `/likes` | Comments and likes (STORY-037/038) |
| `apps/familyTree/storyAudit/{id}` | Closed audit of creation, edit and deletion: on an edit a "before" snapshot; after a story is deleted — metadata only, without text |

Writing and reading stories is only through `platform-api` (`/v1/family-tree/stories`): in one transaction the ACL, the link to a card, authorship, the existence of people in the tree, tags ⊂ participants, limits and version are checked, and the audit is written. The Firestore Rules forbid clients these paths entirely; the Firestore SDK is not added to the site. Stories of one person are an `array-contains` query by `personIds` with an index on `createdAt`; a filter by several people is finished on the server. The contract is `Data/Information/family-tree-story.schema.json`, the export is `npm run family:stories` (outside Git), the release is [deploy.md](deploy.md), "Family stories". Story photos (Storage) are STORY-034.

The developer extends the existing `platform/firestore.rules`, `storage.rules`, `firestore.indexes.json` and tests; does not add a shared backend deploy to `firebase.json` or the tree's CI. Before the domain release checks the following:

- Access is closed by default. Any cloud write is forbidden to a guest. Family reads are allowed only to an active member of the named family.
- A user cannot create membership for themselves, change a role or make themselves an administrator. In the first release memberships are managed by the owner through a trusted administrative tool.
- Authorship at creation matches `request.auth.uid`; the author and the creation time are protected from spoofing on update. Allowed fields, types, text length and the size of the participant list are limited.
- Changing or deleting someone else's record matches the chosen permission matrix. With concurrent editing the version is checked by a transaction; a stale save does not silently overwrite a new record.
- Queries match the access rules. Security Rules do not filter out forbidden documents from an arbitrary query. The necessary indexes are created for the per-person list and sorting by creation time. [Query rules](https://firebase.google.com/docs/firestore/security/rules-query).
- Storage checks active membership and the permitted actions with a file. If the rules read Firestore, cross-service permissions are configured; such reads count toward quotas and cost. [Storage rule conditions](https://firebase.google.com/docs/storage/security/rules-conditions).

The IDs of story participants are checked by the `platform-api` server handler against the tree's `personOrder` in the same transaction (STORY-029); a shape check in the client does not replace it.

## Step 5 Connect sign-in, stories and photos to the site

Developer work:

1. Connect a supported Firebase Web SDK and a cloud storage adapter. Separate the test and production settings. Do not expose the existing localhost server to the internet.
2. When separately assigned, replace the production sign-in through `web/family-auth.js` and `web/family-users.json` with the shared Google client of platform. Old passwords are not migrated, prototype sessions give no cloud permissions. Do not rewrite the editor and its way of saving just because of a sign-in change.
3. Keep access to the previous local drafts and the ZIP export. The match of the former login to the new UID is confirmed by the owner. Do not upload all old edits to the shared database automatically.
4. Implement creating, listing, changing and deleting stories according to the chosen permissions, selecting several participants and showing one story in the Details of each participant per EPIC-001. Author text must not be executed as HTML or automatically change tree facts.
5. Implement photo upload and people tags per EPIC-002. Proposed limits of the first release: JPEG, PNG, WebP, up to 10 MiB per original; check their suitability for family source files. Size and MIME limits are checked by both the client and Storage Rules. For HEIC choose in advance a conversion or a clear refusal with the original kept by the user.
6. Store the original without retouching separately from the reduced copy for viewing. The prepared platform Rules allow `apps/{appId}/uploads/{uploaderUid}/{fileId}`; the original and the preview need different IDs. Agree and check in the Rules any other domain path scheme first, rather than using an unsupported path from the client. Reduction without cropping is allowed; assigning portraits from group photos follows the previous approval procedure.
7. Uploading to Storage and writing to Firestore are not a shared transaction. Provide upload states and a retry of the operation with the same ID so a network break does not create duplicates or a record with a missing file. Do not delete originals automatically when a person's tag or the link to a story is removed.
8. For family photos use an authorized file download through the SDK. Do not treat a permanent download URL with a token as a way to restrict access by current membership. Private originals and URLs are not included in the public Hosting package.
9. Show "Saved for the family" only after server confirmation. Show separately a local draft, an unfinished upload, no network and an access denial. On sign-out clear family data from the visible state and release temporary photo references; the local cache policy must not reveal materials to the next guest.
10. The existing editor of the tree itself keeps an explicit indication of browser saving until shared editing of the tree is implemented separately. Cloud sign-in must not create the impression that all old actions are now saved for the family.

New forms and states are checked against `design-rules.md`: the account menu, Details, widths 320/390/430, a short landscape window, desktop, PL/RU/EN, keyboard and accessibility. The current data, layout and PDF viewing are kept.

Closed archive photos are served to authorized users from Storage after a permission check. Permitted public portraits are copied into the self-contained Spark snapshot, with no direct guest requests to the paid Storage. Publishing the snapshot is a trusted separate operation, not a trigger of each save/open. A separate Google Cloud CDN is not planned for now; public Storage caching does not replace family access rights. [Storage caching](https://docs.cloud.google.com/storage/docs/caching).

Decisions of STORY-034 for items 5, 6, 7 and 8 (09.12.2026 release preparation; they replace the open choices above for the photos of family stories only, the photo archive of EPIC-002 is not decided here):

- The path scheme is not `uploads/{uid}/{fileId}`: two story-specific prefixes with their own rules, `apps/familyTree/storyIncoming/{uid}/{fileId}` (create-only upload of the member, no read, owner may delete) and `apps/familyTree/storyPhotos/{storyId}/{fileId}/{original.<ext>|thumb.webp}` (written only by the server, read by `familyTree` viewer and above). The site never writes a final object and Firestore SDK is not added: the story write goes through `platform-api` (`photos: [{fileId}]`), which checks and processes the file, so the upload and the write are two steps with a retry by the same `fileId` and no duplicate.
- Type, number and size are checked by the client early and by the rules (size, image type) and the server (first bytes, count, size) for real. HEIC is converted by the server (no client-side library on the site), metadata (GPS) is removed by the server without touching the pixels of JPEG/PNG/WebP, and a 480 px WebP preview is stored next to the original. Photos are read as `blob:` URLs under the ID token and released at sign-out; no download tokens.
- Cleanup: the site deletes an unused upload at once, the server deletes consumed uploads and the objects of removed photos and deleted stories, a bucket lifecycle rule removes what is left within 2 days at most, `family:stories --cleanup` does it on demand. Backup: `family:stories --export/--restore --photos-dir`.

## Step 6 Check access and safety of data

Before production the developer runs automated rule checks in the Emulator Suite and checks the integration on a separate test project. Synthetic materials are used. [Testing rules](https://firebase.google.com/docs/rules/unit-tests).

| Scenario | Readiness criterion |
|---|---|
| Guest | Sees the permitted tree; direct requests to write and to read family materials are rejected |
| Outside Auth user | Sign-in without membership gives no family permissions |
| Member | Creates a story, links two people and sees it from another family account and device |
| Member of another family | Cannot read or change the materials of the first family |
| Request spoofing | Cannot give oneself a role, change the author, bypass the file size or the rights to someone else's record |
| Two tabs | A stale version does not destroy a newer edit |
| Network break | No false successful save, no duplicates and no published broken photos |
| Sign-out and membership revocation | The family material disappears from the interface; new direct requests are forbidden; the local cache is checked |
| Code deploy | Already created stories and photos are kept; the current tree and its public resources are not lost |
| Restore | A backup returns records, files and links to a separate test environment |

Connect App Check first with metrics monitoring, then turn on enforcement after checking the permitted browsers and domains. It complements Auth and Security Rules. Take into account the quotas of the chosen provider and the debug settings for local development. [App Check for Web](https://firebase.google.com/docs/app-check/web/recaptcha-enterprise-provider).

## Step 7 Set up backups and publication

1. Choose the frequency and retention of copies. Proposal for a small family: a daily Firestore copy and 30-day retention; for Storage — a separate copy of originals and metadata with an agreed versioning policy. Include the implementation of the schedule and its cost in the backend assignment.
2. Set up a trusted Firestore export and separate Storage copying. A database export does not contain photo files and does not replace backing up Auth. Define the restoration of accounts/memberships with UID preserved; an Auth export, if used, is kept as secret material. Check the restore on a test project. [Firestore export](https://firebase.google.com/docs/firestore/manage-data/export-import).
3. Keep the current code-only CI: it continues to transfer the approved public Hosting snapshot. Private cloud materials, a database import and the upload of test data are not added to the build. An ordinary deploy does not clear Firestore and Storage.
4. Separate the Hosting publication from the release of rules/indexes. The current CI needs only the former Hosting permissions; for the backend use a separate process with the needed permissions, without giving Owner/Editor to the existing deploy account. Prepare compatible indexes and rules before the new client is turned on.
5. Release to a test address, pass the checks of step 6, prepare a backup and a rollback plan, then perform the separately assigned production publication per `deploy.md`. Do not combine a manual publication with Actions. A push to `main` already triggers production.
6. First check the owner and a second member, then open access to the others. Check the real permissions, visibility, photo upload and costs after the first days of use.
7. Record the actual resources, the access matrix, the verified environments and the release/restore commands in `deploy.md`, the result in `sdlc.md` and the epics. Change outdated prototype constraints only after the corresponding transition is implemented and verified.

A Hosting rollback does not roll back the database or Storage. On a problem, disable new cloud writes and return a compatible client, keeping the materials already created. Do not use the former browser prototype to bypass the new server rules. Data restoration from a copy is done separately, after comparison with the current records.

## Order of handing over to the performer

First check the current statuses and the assignment: STORY-011 is in progress as part of EPIC-004 (stages C/D — manually by the owner). The already completed shared backend is reused; the remaining domain parameters of step 1 are clarified before the corresponding work. Then the performer saves the original state, implements and checks the scenarios in emulators and the test project. Connecting production billing and resources, moving real materials and publication are done within the explicitly assigned scope. Configuring one console without changing the application does not provide shared saving.

The finished first release: a permitted family member signs in, saves a story and photos, tags several people, and another member sees the same materials from another device. The guest keeps reading the permitted tree, a direct bypass of permissions does not work, a deploy does not erase data, restoration from a copy is verified.
