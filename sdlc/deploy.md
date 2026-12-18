# Deploy

Updated: 18.12.2026 (STORY-046: stale parts below are labelled as history, nothing was deleted). Current state: [sdlc.md](sdlc.md); support routine: [support.md](support.md).

**History — not current (18.12.2026).** Header of 01.12.2026, kept as it was written: "The tree site is a public read-only view; the shared platform backend exists separately." Since then the platform transfer and the write release were performed (source of truth: Firestore since 02.12.2026), and the site has the family mode, stories, comments, likes and Details editing for editors.
The client sign-in «Jestem z rodziny», the browser editor, drafts in IndexedDB, ZIP export and manual card placement were removed on 27.11.2026 by the owner's decision. Edits are made only with the local editor (`Uruchom edytor.command`), which writes to `Data/`. The new mobile version, the family branch layout and PL/RU/EN are available on both site addresses.

A short status is in [sdlc.md](sdlc.md), permanent restrictions are in [rules.md](rules.md).

The current [platform integration guide](firebase-backend-plan.md) accounts for the shared Google sign-in, the ACL, the already released Firestore Rules and the first admin. This is not a report on the tree integration: its data, the current Spark Hosting and CI keep the existing process until a separate switch.

**History — not current (18.12.2026).** Text of 01.12.2026: moving the tree data to Firestore (STORY-011) and writing through the API (STORY-024) belong to EPIC-004; photos are moved to STORY-023. The code of both stories is committed, but neither the transfer nor the backend release has been performed yet. The owner does everything below manually, in order. Until step 5 the source of truth is `Data/`, and publishing and the editor work as before.

## Write release and source-of-truth switch (EPIC-004, performed by the owner)

A single order for STORY-022, STORY-011 (stages C/D) and STORY-024 (stage D). Each step starts only after the previous one has been verified successfully. Rolling back a step returns the system to the state before it. Platform commands run in `../platform` (Node 24; for emulators, Java 21: `PATH=/opt/homebrew/opt/openjdk@21/bin:$PATH`), tree commands run in the root of this repository.

Where the materials are:
- Family bundles, exports and reports are kept only outside Git: `Data/Project/firestore-sync/`, `Data/Backups/`, `output/`, `../platform/backups/`. Do not print or copy values from them into documents.
- `<api>` is the address of the `platform-api` service (`https://platform-api-….run.app`).
- `<id-token>` is the ID token of a Google account with the required role. It is never saved anywhere.
- Building the snapshot and publishing (`publish_family.py`) run through `.venv/bin/python`: Pillow is needed for thumbnails. The other tree scripts also work with the system `python3`.
- The reconciliation scope of `Data/` (the same one `--switch` checks) is five source files of the bundle: `Data/Information/family-tree.{pl,ru,en,uk}.json` and the question log `Data/Project/family-tree-review.json`. Their SHA-256 is printed by the command:
  ```sh
  python3 -c "import sys, json; sys.path.insert(0, 'scripts'); import export_firestore_bundle as e; print(json.dumps(e.source_sha256('.'), indent=1))"
  ```
  The rest of `Data/Project/` (for example, the bundles in `firestore-sync/`) is not part of this scope and changes during steps 4–5.

### Step 0. Preparation

1. Stop the local editor.
2. Make a full backup of `Data/` (outside Git) and save the SHA-256 of the reconciliation scope (the command above).
3. Save the export of the `vynogradskyi-platform` database: `gcloud firestore export gs://<bucket> --project vynogradskyi-platform`.
4. Save the live Hosting manifest (as in the section "Verification and rollback").
5. Do not edit the reconciliation scope files before step 5: `--switch` accepts only a reconciliation report for the current files.

Check: the copies are readable, the sums are recorded.

### Step 1. Push platform

1. The stage D audit fix is committed to `codex/family-tree-write-api` and carried by fast-forward into `codex/platform-foundation`, as in the previous stages. The commit is `fix: audit changedFields treats absent as null (STORY-024 stage D)`. The owner commits their own uncommitted files separately, at their own discretion.
2. Check that the branch contains all EPIC-004 commits: STORY-022 (`fadc0d8`), STORY-024 stage B (`854d39c`) and stage D:
   ```sh
   git checkout codex/platform-foundation
   git branch --contains <stage D commit>          # must be codex/platform-foundation
   git log --oneline origin/codex/platform-foundation..codex/platform-foundation   # what will go into the push
   ```
3. Run the checks:
   ```sh
   npm run check && npm run api:build && npm run api:test
   npm run test:rules && npm run test:family-sync && npm run test:family-tree-api
   ```
4. Push the branch: `git push origin codex/platform-foundation`.

Check: `git log origin/codex/platform-foundation..codex/platform-foundation` is empty; the platform checks workflow in GitHub Actions is green. Platform CI releases nothing.

Rollback: not needed, this is code only. A wrong commit is fixed by a new commit (`git revert`).

### Step 2. Platform Firestore Rules

1. Save the current ruleset: Console → Firestore → Rules → history, ID and text go to `../platform/backups/`.
2. Release: `npx firebase deploy --only firestore:rules --project vynogradskyi-platform`. Details are in `platform/docs/deploy.md`.

Check:
- in the Console the new ruleset is active with the rule `apps/familyTree/trees/{treeId}/{document=**}`: read for `familyTree` viewer/editor and admin, any client write is denied;
- there is no rule for `apps/familyTree/audit`, that is, access is closed;
- the previous paths (`access`, `apps/*/documents`) have not changed.

Rules do not apply to the Admin SDK, through which the API and the CLI work.

Rollback: release the saved ruleset again.

### Step 3. Cloud Run `platform-api`: read access for the family (STORY-022)

**3a. Measuring TC-STORY-022-05/06 on a temporary service.** The production service is not touched during the measurement. The order comes from the header of `../platform/scripts/family-tree-staging.ts`:
1. `npm run family:staging -- --load --project vynogradskyi-platform` — synthetic data into `trees/staging`.
2. `gcloud run deploy platform-api-staging --source api --region europe-west1 --allow-unauthenticated --service-account <runtime SA platform-api> --set-env-vars FAMILY_TREE_API_ENABLED=true,FAMILY_TREE_ID=staging`.
3. `FAMILY_TREE_ID_TOKEN=<id-token> npm run family:staging -- --measure --url <staging address> --report-dir backups`.
4. `gcloud run services delete platform-api-staging --region europe-west1` and `npm run family:staging -- --delete --project vynogradskyi-platform`.

Check of the measurement:
- in the report the TC-05/06 thresholds are met;
- `gcloud run services list --region europe-west1` does not show `platform-api-staging`;
- `trees/staging` is deleted;
- the `platform-api` variables have not changed.

**3b. New `platform-api` revision.** Deploy only pushed code. You must be on `codex/platform-foundation` with empty `git status --short api/` and `git log origin/codex/platform-foundation..HEAD`: `--source api` uploads the working copy of the directory, not a commit. Deploy from `api/` per `platform/docs/deploy.md`, adding `FAMILY_TREE_API_ENABLED=true`, for example `gcloud run deploy platform-api --source api --region europe-west1 --update-env-vars FAMILY_TREE_API_ENABLED=true`. Without `FAMILY_TREE_ID` (default `main`) and without `FAMILY_TREE_WRITE_ENABLED`.

Check:
- `GET <api>/health` returns `ok` and the new revision;
- `GET <api>/v1/family-tree/tree` without a token (with the site `Origin`) returns 401;
- an account without access gets 403;
- `GET <api>/v1/family-tree/source` with an editor token returns 404, because writing is off;
- while `trees/main` is empty (before step 5), reading with a family token does not return 200. This is expected; repeat the full read check after step 5;
- the previous endpoints (`/health`, POC) work as before.

Rollback: `gcloud run services update-traffic platform-api --region europe-west1 --to-revisions <previous revision>=100` or `--update-env-vars FAMILY_TREE_API_ENABLED=false`. Then the tree API answers 404.

### Step 4. STORY-011 stage C — test project

A separate Spark test project is needed; the owner chooses its ID. Only synthetic data or a copy that is allowed to be put there; production is not touched.

1. Build the bundle in the tree: `python3 scripts/export_firestore_bundle.py`. The bundle goes to `Data/Project/firestore-sync/`, `Data/Information` does not change.
2. In platform: `npm run family:sync -- --input <bundle> --project <test> --allow-project <test>` (plan), then the same with `--apply`, then with `--verify --report-dir <outside Git>`.
3. Repeat the plan — it must show 0 changes (idempotency).
4. Export the database: `npm run family:export -- --project <test> --allow-project <test> --output <outside Git>`.
5. Compare the snapshots by data (see "Comparing snapshots by data" below).

Check: verify is clean, the repeated plan is empty, the snapshots match by data, the SHA-256 of the reconciliation scope has not changed (the bundle in `Data/Project/firestore-sync/` is not part of it). `--switch` with the test project report refuses — this is by design.

Rollback: delete the `apps/familyTree` data in the test project or the whole project. `Data/` does not change.

### Step 5. STORY-011 stage D — production transfer and `--switch`

1. Make sure the editor is stopped and the SHA-256 of the reconciliation scope matches the values recorded at step 0.
2. Build the bundle: `python3 scripts/export_firestore_bundle.py`.
3. In platform run the plan: `npm run family:sync -- --input <bundle> --project vynogradskyi-platform`. Only creations of `apps/familyTree/trees/main/**` documents are expected. There must be no deletions: do not use `--allow-delete` without review. Deletions are allowed only in a data task with `removePerson` (the section "Data tasks after the switch", step 7).
4. Write: the same command with `--apply`. If interrupted, repeat the same command. Each batch is atomic, the whole transfer is not. Write order: cards and Details → tree → deletions.
5. Repeat the plan without flags: it must show 0 changes.
6. Verify: the same command with `--verify --report-dir <outside Git>`. The report must be clean.
7. Compare the snapshots by data: `npm run family:export -- --project vynogradskyi-platform --output <outside Git>`, then "Comparing snapshots by data" below. Do not compare SHA-256: in the current `Data/` the keys of many people are in a non-canonical order, so the snapshot `sourceSha256` from `Data/` and from the export before the first import differ for identical data.
8. Switch: `python3 scripts/source_of_truth.py --switch --project vynogradskyi-platform --report <verify report>`.
9. Check the flag: `python3 scripts/source_of_truth.py --status`.

Check:
- `--status` shows Firestore, the SHA-256 of the reconciliation scope is still equal to step 0;
- the editor without `platform-web.json` opens read-only, with a lock banner;
- the step 3b API read with a family token now returns 200;
- the site has not changed.

Rollback before step 6 (no writes through the API yet): delete `Data/Project/source-of-truth.json` (save a copy first). `Data/` is equal to the database anyway. The data in Firestore can be left: a repeated transfer will write only the differences.

### Step 6. Writing through the API (STORY-024)

0. Grant the `platform-api` service account the right to write to Firestore. Without it the `PUT` transaction fails with 503 (`family-tree write unavailable`), and emulator tests do not catch this because there is no IAM there:
   ```sh
   gcloud projects add-iam-policy-binding vynogradskyi-platform --member=serviceAccount:platform-api@vynogradskyi-platform.iam.gserviceaccount.com --role=roles/datastore.user --condition=None
   ```
   The `roles/datastore.viewer` role granted for reading can be removed afterwards. The write right applies to the whole Firestore of the project; who writes what is limited by the API ACL and Rules (client writes are closed). Rollback: `remove-iam-policy-binding` with the same role and restore `roles/datastore.viewer`.

`gcloud run services update platform-api --region europe-west1 --update-env-vars FAMILY_TREE_WRITE_ENABLED=true`.

Check:
- `/health` shows the new revision;
- `GET <api>/v1/family-tree/source` with an editor/admin token returns 200, with a viewer token — 403, without a token — 401;
- reading (`/tree`, `/people`) works. The response cache is disabled while writing is on — this is by design.

Rollback: `--update-env-vars FAMILY_TREE_WRITE_ENABLED=false`. `/source` and `PUT` answer 404, reading stays.

### Step 7. Web app and editor config

1. Firebase Console of the `vynogradskyi-platform` project → Project settings → Your apps: take the Web app config. It can be the already registered `family-tree-web` or a separate one for the editor.
2. Authentication → Settings → Authorized domains: `localhost` must be there. Do not add `127.0.0.1`: sign-in works only on `localhost`.
3. Copy `examples/platform-web.example.json` to `Data/Project/platform-web.json` (outside Git). Fill in:
   - `apiKey`, `appId`;
   - `authDomain` — `vynogradskyi-platform.firebaseapp.com`;
   - `projectId` — `vynogradskyi-platform`, must match the flag;
   - `apiBase` — `<api>`, `https` only.

   Do not set `authEmulator`.

Check: on start the editor opens `http://localhost:<port>`, the menu has «Zaloguj się przez Google», and there is no config error hint in the console.

Rollback: delete `Data/Project/platform-web.json`. The editor returns to read-only mode.

### Step 8. Manual editor check

Edits are made on real data. Choose a harmless edit, for example refine a note that needs fixing anyway, and revert it with a second save if necessary. Each save creates an audit record.

1. **Sign-in.** Sign in with the owner's account (admin or editor of `familyTree`). The account address appears in the status, and the tree is redrawn from `/source`.
2. **Saving.**
   - Note the SHA-256 of the `Data/Information` files, change a person's field, save.
   - A success message must appear. `GET /v1/family-tree/people/{id}/details` shows the new value.
   - The SHA-256 of the `Data/` files has not changed.
   - A record appeared in Console → Firestore → `apps/familyTree/audit`: `changedFields` contains only the changed fields, the `before` subcollection holds the previous documents.
   - Not an error: the first save of a person who had no optional keys in the database (`title`, `occupation`, `*DateNote`, `deathCircumstances`) may produce an audit record with an empty `changedFields` and a new document version. The form sends these keys with the value `null`, the document gets them, and there are no semantic changes.
3. **Conflict.**
   - Open the same person in two tabs, save in the first, then in the second.
   - The second gets «dane zmieniły się w bazie…», the entered fields stay in the form.
   - The edit from the first tab was saved.
4. **Viewer refusal.**
   - Sign in with an account with `familyTree: viewer` or without access.
   - Loading the source is rejected with the clear message «nie wczytano danych», saving is impossible.
   - No audit records were added.
5. **Sign-out.** «Wyloguj» returns the editor to read-only mode.

The site does not change from saves. Publishing is an explicit command (step 9).

### Step 9. Publishing the snapshot after the switch

1. Export the database: `npm run family:export -- --project vynogradskyi-platform --output <outside Git>`.
2. Build and check without releasing: `.venv/bin/python scripts/publish_family.py --bundle <export> --build-only`.
3. Make sure there is no deploy running in the tree's GitHub Actions, and do not push to `main` until publishing is finished: manual publishing cannot be combined with Actions.
4. Release: `.venv/bin/python scripts/publish_family.py --bundle <export>`.

Building from `Data/` and `--translations-only` are forbidden after the switch. After the deploy the document version is written to `Data/Project/published-snapshot.json`. Hosting verification and rollback are as in the section "Verification and rollback". Rolling back Hosting does not roll back the database.

### Data tasks after the switch (Q6)

These are edits that the editor does not make through the API, for example new people in a batch or portraits before STORY-023.

1. For the duration of the task do not save edits through the editor and the API: `family:sync` will refuse if the database changed after the export.
2. Stop the editor.
3. Export the database: `npm run family:export -- --project vynogradskyi-platform --output <outside Git>`.
4. Open a local edit: `python3 scripts/import_firestore_bundle.py <export> --checkout`. A backup is made in `Data/Backups/export/`, the `Data/` lock is lifted.
5. Edit `Data/`: with the editor in `Data/` mode or with a data task. A batch edit is `python3 scripts/apply_family_changes.py <bundle> --dry-run`, then without `--dry-run`. A `familyTree/changes@1` bundle (id `STORY-NNN`, `BUG-NNN` or `DATA-<short-name>` for a task that is not a story) with explicit IDs and before/after lives outside Git, for example `Data/Project/changes/<ID>.json`. The script writes only while an edit is open: it makes a backup in `Data/Backups/changes/` and records the diff in the `updates` of the question log. A repeated run changes nothing.
6. Build the return bundle: `python3 scripts/export_firestore_bundle.py --restore`. In the bundle `source.restore` and `base` are the versions of the export.
7. In platform: `npm run family:sync -- --input <bundle> --project vynogradskyi-platform`, then `--apply`, then `--verify`. If the database changed after the export, the command refuses without writing. The limit is 400 operations or 4 MB.
   - Deletions. If the changes bundle does not contain `removePerson`, the `family:sync` plan must contain no deletions. If there are deletions, stop and investigate.
   - If the bundle deletes people, the plan must contain exactly the expected deletions: four documents `details/<id>_{pl,ru,en,uk}` per deleted person and nothing else. Check the list against the bundle's `removedPersonIds` record in the `updates` of the question log. Only then apply with `--apply --allow-delete`.
   - A deleted ID is no longer used: `apply_family_changes.py` will refuse if a bundle adds it again.
8. Close the edit: a new `family:export`, then `python3 scripts/import_firestore_bundle.py <new export>` without `--checkout`. The import refuses if the edit did not reach the database. It can be discarded only explicitly: `--discard-local`.
9. Publishing is step 9.

### Comparing snapshots by data

Build both snapshots and compare them in one chain. Any failure stops it:

```sh
rm -rf output/compare-data output/compare-bundle \
&& .venv/bin/python scripts/publish_family.py --build-only \
&& mv output/firebase/site output/compare-data \
&& .venv/bin/python scripts/publish_family.py --build-only --bundle <export> \
&& mv output/firebase/site output/compare-bundle \
&& .venv/bin/python - output/compare-data output/compare-bundle <<'EOF'
import sys; from pathlib import Path; sys.path[:0] = ['tests', 'scripts']
from test_snapshot_source import SnapshotFromFirestoreTest as T
for p in sys.argv[1:3]:
    if not Path(p).is_dir() or not any(Path(p).rglob('*')): sys.exit(f'ERROR: {p} is missing or empty')
def strip(v):  # sourceSha256 depends on the key order of Data/ before the first import
    if isinstance(v, dict): return {k: strip(x) for k, x in v.items() if k != 'sourceSha256'}
    return [strip(x) for x in v] if isinstance(v, list) else v
a, b = (strip(T.content(p)) for p in sys.argv[1:3])
if not a or not b: sys.exit('ERROR: nothing to compare')
diff = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
sys.exit('DIFF: ' + ', '.join(diff)) if diff else print(f'OK: snapshots match as data ({len(a)} files)')
EOF
```

How the comparison works:
- JSON is compared as data (key order does not matter), other files by SHA-256;
- `updatedOn` and `sourceSha256` are ignored;
- a missing or empty directory is an error, not OK;
- on a mismatch the exit code is non-zero;
- only file names are printed, no family data is printed.

After the check: `rm -rf output/compare-data output/compare-bundle`.

### Rollback after the switch

1. **Stop the local editor.**
2. **Stop writing and reading.** `FAMILY_TREE_WRITE_ENABLED=false` (step 6), then `FAMILY_TREE_API_ENABLED=false` or traffic to the previous revision (step 3b). Disabling reading is mandatory: after the return, edits go to `Data/`, Firestore stops being updated, and the API would give the family outdated information. Reading can be kept only as an explicit owner decision — understanding that the database lags until the next transfer.
3. **Return the source of truth to `Data/`.** Writing must already be off.
   - Export the database: `npm run family:export -- --project vynogradskyi-platform --output <outside Git>`.
   - Import it: `python3 scripts/import_firestore_bundle.py <export>` without `--checkout`. `Data/Information` gets all the edits made through the API. The previous files are kept in `Data/Backups/export/`.
   - Save a copy of `Data/Project/source-of-truth.json` and delete the flag.
   - Check: `source_of_truth.py --status` shows `Data/`, the editor writes to `Data/`.
   - What remains is `Data/Project/firestore-export.json` with `checkout: false` — the record of the last import. It is harmless: without the flag it is not used. At the next switch a new import will overwrite it.
4. **Sign-in config.** `Data/Project/platform-web.json` can be left: without the flag it is not used.
5. **Data in Firestore.** Do not delete it. A repeated switch will require a new transfer and a clean `--verify` against the current `Data/`.
6. **Rules.** Rolling back Rules is step 2.
7. **Hosting.** Rolling back Hosting does not touch the database.
8. **Restoring from a copy.** Restoring the database (`gcloud firestore import`) or `Data/` from the step 0 copy is a separate decision, only after comparing with the current records.

## Moving portraits to Cloud Storage (STORY-023, performed by the owner or devops)

Only the 87 assigned portraits (access class `public-portrait`) are moved; group sources stay in `Data/Photos`. The site does not change: the guest still gets portraits from Hosting and does not touch Storage. Objects are read only by a family member (Storage Rules) through the SDK or the future STORY-022 API. Everything below only after a separate "yes" from the owner and only after a backup (step 0 of the section above). The platform repository: branch `feat/family-photos`, command `npm run family:photos`.

**Contents.** Objects: `apps/familyTree/photos/{sha256 of the original}/original.<ext>` and `thumb-fit360x480-q87.jpg` (the thumbnail is fitted into 360×480 without cropping, JPEG q87 — the same function `scripts/photo_thumbs.py` that builds the site thumbnails). References: documents `apps/familyTree/photos/{personId}` of format `familyTree/photo@1` (schema `Data/Information/family-tree-photo.schema.json`); `trees/main`, cards and `details` do not change. There are no permanent download tokens, existing objects are neither overwritten nor deleted.

**Preparation (devops).**
1. Bucket: region `europe-west1`, class Standard, budget alert $10; agree on the name (the `--bucket` field). Creating the bucket and enabling Storage in the project is a separate explicit step, not part of the command. **Mandatory bucket settings: Public Access Prevention = enforced and Uniform bucket-level access = enabled** (`gcloud storage buckets update gs://<bucket> --public-access-prevention --uniform-bucket-level-access`; check: `gcloud storage buckets describe gs://<bucket> --format="value(iamConfiguration)"`). Storage Rules do not protect against public IAM or object ACLs, so the `npm run family:photos` command reads these settings in plan, `--apply` and `--verify` modes and, if either is missing, stops with exit code 1 before reading or writing objects (the check is impossible on the emulator: the report has `bucketAccess: skipped`). Do not grant the `allUsers` and `allAuthenticatedUsers` roles on the bucket. Storage Rules are released only to the project's default bucket (`<project>.firebasestorage.app` or `<project>.appspot.com`), so another bucket will not get these rules; the command accepts `--bucket` only with these two names, otherwise an explicit `--allow-bucket <the same name>` is needed.
**How it was performed on 04.12.2026 (corrections to the steps above).**
- There was no default bucket in the project. It was created through the Firebase Storage API: `gcloud services enable firebasestorage.googleapis.com`, then `POST https://firebasestorage.googleapis.com/v1alpha/projects/<project>/defaultBucket` with the body `{"location":"europe-west1"}` (token `gcloud auth print-access-token`, header `X-Goog-User-Project`). The result was `vynogradskyi-platform.firebasestorage.app`, Standard; then `gcloud storage buckets update gs://<bucket> --public-access-prevention --uniform-bucket-level-access`. Soft delete stayed at the default 7 days.
- Firestore Rules: `firebase deploy --only firestore --project vynogradskyi-platform` (CLI 11.2.0 does not accept the `firestore:rules` filter).
- Storage Rules: `firebase deploy --only storage` fails on this CLI version (it looks for the bucket through App Engine, which the project does not have). Released directly through the Firebase Rules API: `POST /v1/projects/<project>/rulesets` with `storage.rules`, then `POST /v1/projects/<project>/releases` named `projects/<project>/releases/firebase.storage/<bucket>`. A newer firebase-tools version may do this in the standard way.
- Cross-service permission: the Storage service agent `service-<project number>@gcp-sa-firebasestorage.iam.gserviceaccount.com` was granted the role `roles/firebaserules.firestoreServiceAgent` (without it `firestore.get` in Storage Rules does not work).
- The operator (the owner's account) was granted the role `roles/storage.objectAdmin` on the bucket with the condition `resource.name.startsWith('projects/_/buckets/<bucket>/objects/apps/familyTree/photos/')`. Without it `--apply` uploads objects but cannot read them back (`legacyBucketOwner` does not contain `storage.objects.get`) and stops before writing documents; after the role is granted, a repeated `--apply` writes the documents.
- The project budget already existed (30 PLN) and is stricter than $10, so a new one was not created (the `billingbudgets.googleapis.com` API is enabled).
- Transfer: plan (upload 174, documents 87, `bucketAccess: closed`) → `--apply` → `--verify` without discrepancies; a repeated `--apply` writes 0. A guest gets 403 both through `firebasestorage.googleapis.com` and directly from `storage.googleapis.com`.

2. Release Rules from platform: `firestore.rules` (read of `apps/familyTree/photos` for familyTree viewer+, client write denied) and `storage.rules` (block `/apps/familyTree/photos/{hash}/{file}`: read — a Google user with access to familyTree, write denied). Rolling back Rules is step 2 of the section above.

**Transfer.**
1. In the tree build the bundle (reads `Data/Photos` read-only, writes outside Git): `.venv/bin/python scripts/photo_inventory.py` → `Data/Project/photo-sync/` (`photo-manifest.json`, `thumbs/`). Only counters are printed to the screen. Any missing, out-of-directory or corrupted file stops the build.
2. First on the test project (TC-STORY-023-05, step 1): in platform `npm run family:photos -- --input <tree>/Data/Project/photo-sync --photos <tree>/Data/Photos --project <test> --bucket <bucket> --allow-project <test> --report-dir <outside Git>` — plan mode, writes nothing. Then `--apply`, then `--verify`: no discrepancies.
3. Production: the same commands with `--project vynogradskyi-platform`. The plan (`plan`) is mandatory before `--apply`. `--apply` checks the SHA-256 of local files before uploading, uploads the missing objects (without overwriting), reads each object back and checks its SHA-256, and only then writes the documents. A discrepancy (a replaced object, a changed local file) stops the transfer without writes, exit code 1, the reason is in the report's `report.json`.
4. Continue an interrupted upload with the same command: finished objects are not uploaded again.
5. Keep the report (with the object map) locally outside Git. Without `--report-dir` the command prints only counters to stdout (the object map, hashes, people IDs and paths are printed only in `report.json`). The command does not change `Data/Photos`; if needed, compare the directory hashes before and after.

**Thumbnail and Pillow version (`thumb-codec-drift`).** The bytes of a JPEG thumbnail depend on the Pillow/libjpeg version, while the object name is bound to the SHA-256 of the original and the `spec`, not to the SHA-256 of the thumbnail. Therefore: the original is always compared byte by byte (replacing the original stops the transfer), while a thumbnail already in the bucket under that name, if it is a JPEG fitted into the spec frame (no more than 360×480) and differing from the size in the bundle by no more than 1 px, is considered suitable even if its SHA-256 is different. This is the `thumb-codec-drift` warning in plan/`--apply`/`--verify` (not a stop, the exit code does not change), the object is not overwritten, and the SHA-256, size and dimensions of the actual thumbnail from the bucket are written to the `apps/familyTree/photos/{personId}` document. A repeated run after a Pillow update changes nothing. A thumbnail that is not a JPEG, has another size or is larger than the frame stops the transfer as a discrepancy. If the thumbnails need to be updated for a new codec, that is a separate owner decision: change `THUMB_SPEC` (a new object name) and upload again; old objects are not deleted.

**Object metadata.** An object is created with `contentType`, `cacheControl: private, max-age=3600` and a single custom field `sha256` (without file names and people IDs: the object is shared by people with the same original, and a file name can reveal personal information; the "person, file, object" mapping is kept in the documents and the local report). For an already existing object `contentType`, `cacheControl` and the absence of `firebaseStorageDownloadTokens` are checked; a discrepancy stops the transfer (`object-metadata`).

**New portraits after the transfer.** Assign a portrait in the editor → `photo_inventory.py` again → `npm run family:photos` (plan, then `--apply`). Only new and changed portraits are uploaded. Extra objects and documents (for example, after a portrait change) are not deleted by the command but shown in the plan and the report; the owner decides on deletion separately.

**Rollback.** Site data and local files are untouched. Rollback is returning Rules (step 2). The `apps/familyTree/photos` documents and objects can be left: they do not affect the site or `trees/main`.

## Site sign-in and "family" mode (STORY-027, stage B; performed by the owner or devops)

**History — not current (18.12.2026).** The section below was written when the stage B code was not yet released; it has been released since (STORY-027, 06.12.2026), the steps are kept as a record of the setup. Text of that time: the stage B code (sign-in, API source, portraits from Storage) has not been released to production. The guest does not change: the «Zaloguj się» button and two small scripts (`web/family-session.js`, `web/family-source.js`, about 14 KB, 5.4 KB gzip); the Firebase SDK (`web/vendor/firebase-auth.js`, 112.7 KB, firebase 12.19.0, SHA-256 in `web/vendor/firebase-README.md`) and `data/view/config.json` are requested only after «Войти» or in a browser with the `familyTree.signedIn` flag. Rebuilding the SDK copy: `sh scripts/build_vendor_firebase.sh` (needs the npm packages of `../platform`); `sh scripts/build_vendor_firebase.sh --check` checks that the copy is reproducible from firebase 12.19.0 and that the SHA-256 in the README is correct. The SHA-256 of the copy is recorded only in the README (not in the Hosting manifest, which describes data); an automated test checks consistency of the file and the README, and the authenticity and integrity of the copy is checked by review at every SDK update.

**What must be done before the first publication with this code (order matters).**
1. Authorized domains (Firebase Console → Authentication → Settings, project `vynogradskyi-platform`): add `family-tree.vynogradskyi.com`, `familytree-9505c.web.app`, `familytree-9505c.firebaseapp.com` (`localhost` and the project's own domain are already there). Without this the Google window on the site answers `auth/unauthorized-domain`.
2. CORS of the bucket `vynogradskyi-platform.firebasestorage.app` (otherwise the browser blocks portraits and only initials remain in "family" mode): file `cors.json`
   `[{"origin":["https://family-tree.vynogradskyi.com","https://familytree-9505c.web.app","https://familytree-9505c.firebaseapp.com"],"method":["GET"],"responseHeader":["Authorization","Content-Type"],"maxAgeSeconds":3600}]`
   and the command `gcloud storage buckets update gs://vynogradskyi-platform.firebasestorage.app --cors-file=cors.json`. The same origins list is already in the `platform-api` CORS (`FAMILY_TREE_ORIGINS`); Firestore REST CORS is set by Google.
3. Web-config: `Data/Project/platform-web.json` (the same file as the editor's: `apiKey`, `authDomain`, `projectId`, `appId`, `apiBase`; optional `storageBucket`, default `<projectId>.firebasestorage.app`). If the API key has HTTP referrer restrictions, add the three site origins. Only public identifiers get from the file into the site (`data/view/config.json`, schema `familyTree/web-config@1`), `authEmulator` and the rest are not copied; without the file the site is built as before, without a sign-in button.
4. Publishing by a family run `publish_family.py --bundle <export>` (an explicit owner action); `build_hosted.py` checks `config.json` and consistency with `meta.family.signIn`. After publishing — manual checks TC-STORY-027-09 and 021 (real Google on three domains and a phone, bucket closedness).

Sign-in is a Google popup (`signInWithPopup`) on a button press; the SDK, at sign-in and when restoring the session of a returning user (the flag), itself loads service scripts and authorization frames from Google domains (`apis.google.com`, reCAPTCHA, the project's authorization address) and calls Firebase Auth services: the statement "SDK without external addresses" refers only to the copy file, not to its operation; a guest without the flag does not load this. Rollback — publish the previous release; users keep only the `familyTree.signedIn` flag, which the new page without sign-in removes.

## Family stories: storage in platform (STORY-029; release performed by the owner or devops)

The STORY-029 code (model, permissions, audit, stories export) is in platform. Released on 08.12.2026 with the flag off (owner's decision): platform `2293d2d`, Firestore ruleset `1343c56d-c745-4659-b095-fb8edb3175f3` (previous `1c7e70b1-2374-47bb-a6f4-4e3c3c2ee9db`), index `stories` READY, revision `platform-api-00007-vbj` with `FAMILY_TREE_STORIES_ENABLED=false` (previous `platform-api-00006-f94`); rollback copies are in `../platform/backups/story-029-20261208/` (outside Git). Turning the flag on is a separate owner decision; API rollback is `gcloud run services update-traffic platform-api --region europe-west1 --to-revisions platform-api-00006-f94=100`, Rules rollback is re-releasing the saved ruleset. The tree site does not change (the stories interface is STORY-032/033). The contract is `Data/Information/family-tree-story.schema.json` (a copy in platform `tests/fixtures/family-stories/`, checked by a test).

- Paths: `apps/familyTree/stories/{storyId}` (+ `comments/`, `likes/` — STORY-037/038), closed audit `apps/familyTree/storyAudit/{auto}`, account-to-card link `apps/familyTree/members/{uid}` (assignment — STORY-030/031). All outside `trees/main`: the tree's `family:sync` and `family:export` neither see nor touch stories. Rules deny these paths to clients completely; writing and reading go only through `platform-api` `/v1/family-tree/stories` (description — platform `docs/integration.md`, permissions — `docs/access.md`).
- Production release order (with a separate owner permission): 1) save the current Rules and indexes; 2) `npx firebase deploy --only firestore:rules --project vynogradskyi-platform`; 3) `npx firebase deploy --only firestore:indexes --project vynogradskyi-platform`, wait for the index `stories (personIds CONTAINS, createdAt DESC, __name__ DESC)` to be READY; 4) a new Cloud Run revision of `platform-api` with `FAMILY_TREE_STORIES_ENABLED` (released with `false` on 08.12.2026; `true` only by a separate owner decision; without the flag the endpoints answer 404; while there are no `members/{uid}` links, any write gets `403 not_linked`); 5) a check with the owner's test account without personal data in logs. Rollback — a revision without the flag; story data stays.
- Export (a backup, only outside Git, recommended `Data/Backups/stories/stories-<YYYYMMDD>.json`; file mode 0600, no overwriting): from `../platform` — `npm run family:stories -- --export --project vynogradskyi-platform --output "../генеологическое дерево/Data/Backups/stories/stories-<date>.json"`. Format `familyTree/stories-export@1`: stories, the `comments` and `likes` sections, `summary`; the audit is not exported. Subordinate documents without a story (an interrupted deletion) are not included in the export, the command reports their number.
- Deletion erases the story text everywhere: the tombstone keeps only the ID, the tree, the author and the time; the deletion audit is metadata without text; the text is removed from earlier edit records of this story (owner's decision 07.12.2026).
- Cleanup after an interrupted deletion (the story is already replaced by a tombstone, comments/likes or edit audit records with text remain; the export reports the number of subordinates): `npm run family:stories -- --cleanup --project vynogradskyi-platform` (report: subordinates and audit records with text), then the same with `--apply`; a repeated DELETE of the story by its author or admin does the same for a single story.
- Restoring is only into an empty stories collection (otherwise refused): `npm run family:stories -- --restore --input <export> --project <id>` (check and plan), then the same with `--apply`. A single deleted story cannot be restored: deletion is complete (owner's decision 07.12.2026).

## One-time import of the story drafts (STORY-028; the write is run only by the owner's decision)

- What it is: the five drafts of `Data/stories` (01, 02, 03, 05, 06; draft 04 is deferred) become stories in the production database. The tree repository builds a private plan, the platform command writes it through the story store (the stories flag stays off; the API is not involved). Nothing goes through Git: the plan holds the story texts.
- Before the write: (1) the owner's account must be the platform admin AND linked to a tree card (`npm run family:member` in platform, STORY-030; which card is the owner's decision; as of 09.12.2026 it is not linked, `--who` shows it); (2) back up the stories: `npm run family:stories -- --export ...` (see above); (3) take checksums of `Data/stories` and `Data/Sources/2026-12-02_memoirs/`.
- Plan and dry run (reads only the local drafts): `python3 scripts/story_drafts.py --skip 04-galya-visits.md` (the listing); with `--output Data/Project/stories-import/plan-<YYYYMMDD>.json` the plan is written (mode 0600, never over an existing file, only under `Data/`, `tmp/`, `output/`).
- Dry run against production (reads only): from `../platform`, `npm run family:stories-import -- --who --project vynogradskyi-platform` (admin accounts and their cards; UIDs only), then `npm run family:stories-import -- --plan <plan> --author-uid <uid> --project vynogradskyi-platform`. It prints the state of every story (new / unchanged / different / deleted / unknown_person) and refuses when the author is not an admin linked to a card.
- Write, only after the owner has seen the dry run and confirmed it in the task: the same command with `--apply`. Repeating it changes nothing. A story edited in the base after the import, or deleted, stops the whole run before the first write (never overwritten, never recreated); the story ID comes from the draft file name, so do not rename a draft after the import.
- Rollback: delete the five stories as the author or admin through the API/site (a full delete leaves only a tombstone, the ID cannot be created again), or restore the base from the export made before. A story is shown to the family only when the stories flag is switched on (a separate owner decision).

## Account-to-card link and "who am I" (STORY-030; release performed by the owner or devops)

- The code is in platform (branch `story-030` from `codex/platform-foundation`): `GET /v1/family-tree/me` (contract `familyTree/me@1`, `$defs/meView` of the stories schema; `no-store`, without ETag, without UID and email; works with `FAMILY_TREE_API_ENABLED=true` regardless of `FAMILY_TREE_STORIES_ENABLED`) and the owner's command `npm run family:member`.
- Release order (with a separate owner permission): 1) save the current Rules; 2) `npx firebase deploy --only firestore:rules --project vynogradskyi-platform` — only an explicit deny line for `apps/familyTree/memberAudit` was added (the deny already applied in effect); indexes do not change; 3) a new Cloud Run revision of `platform-api` with the same variables; 4) check: `/health`, `/me` without a token — 401, with the owner's test token — `personId:null`, `stories:false`; tree reading and CORS as before; 5) then the site (push to `main`): the client requests `/me` at sign-in, on a 404 from the old API it works as before, so the order is not critical.
- Assigning a link — after `npm run access -- grant` (without `--apply` — only a check and a plan):
  `npm run family:member -- link --project vynogradskyi-platform --uid USER_UID --person person_0001 [--by ADMIN_UID] --apply`;
  changing — the same `link` with another `--person`; removing — `unlink --uid USER_UID --apply`; viewing — `show --uid USER_UID`. Only an account with a valid `familyTree` right (or admin) can be linked, and only to a person from `personOrder`; unlinking is always possible. Each change is written to the closed `apps/familyTree/memberAudit`; the command does not change `access/{uid}`. The output is only `personId`.
- Released on 08.12.2026 (owner's decision "Yes, push and release", devops): platform `fa9bd40`; Firestore ruleset `a8050270-622a-49f7-bb54-42cc05e4920f` (previous `1343c56d-c745-4659-b095-fb8edb3175f3`); revision `platform-api-00008-cwb` (previous `platform-api-00007-vbj`), variables unchanged, `FAMILY_TREE_STORIES_ENABLED=false`; rollback copies are in `../platform/backups/story-030-20261208/` (outside Git). Then the site — push to `main`.
- Rollback: `gcloud run services update-traffic platform-api --region europe-west1 --project vynogradskyi-platform --to-revisions platform-api-00007-vbj=100` (`/me` → 404, the site works as before STORY-030); the assigned links stay and are used by the stories API. There is no need to roll back Rules (only an explicit deny was added).
- The Firebase Rules REST API with user ADC requires the header `x-goog-user-project: vynogradskyi-platform`, otherwise 403 `SERVICE_DISABLED`.

## Self-linking an account to a card (STORY-031; release performed by the owner or devops)

- The code is in platform (branch `story-031` from `codex/platform-foundation`, worktree `../platform-worktrees/STORY-031`): `POST /v1/family-tree/me/link` (body `{"personId"}`, response `familyTree/me@1`; codes 400/401/403/404/409 `card_taken`|`already_linked`/429/503; description — platform `docs/integration.md`, permissions — `docs/access.md`), service locks `apps/familyTree/memberLocks/{personId}`, audit `op: self-link` in `apps/familyTree/memberAudit`, command `npm run family:member -- audit`. The endpoint exists only with `FAMILY_TREE_STORIES_ENABLED=true` (owner's decision 08.12.2026); with the flag off it is 404, and the site does not show the "not linked" block («не связан») (`/me` → `stories:false`).
- Release order (with a separate owner permission): 1) save the current Rules; 2) `npx firebase deploy --only firestore:rules --project vynogradskyi-platform` — only an explicit deny line for `apps/familyTree/memberLocks` was added (the deny already applied through the general line); indexes do not change (the query `members where personId ==` uses an automatic single-field index); 3) a new Cloud Run revision of `platform-api` with the same variables (`FAMILY_TREE_STORIES_ENABLED=false`); 4) check: `/health`; `POST /me/link` with the owner's test token — 404 (flag off), `OPTIONS` with the site Origin — `POST,OPTIONS`; `/me` as before; 5) then the site — push to `main` (no visible changes while the stories flag is off).
- After the release run `family:member` only from the updated platform code (with STORY-031): only the new version of `link` overwrites the card lock `memberLocks/{personId}`; the previous version might not see it during a simultaneous self-link of the same card. The card is held by any saved link, including that of an account with revoked access; it is freed by the admin's `unlink`.
- Viewing self-links as admin: `npm run family:member -- audit --project vynogradskyi-platform --op self-link [--uid UID] [--since 2026-12-01] [--limit 50]` (output: time, op, `uid`, `personId`, previous card; without email and names); correction — `link`/`unlink` of STORY-030.
- Released on 08.12.2026 (owner's decision "Yes, push and release", devops): platform `6f5906c`; Firestore ruleset `da003ad9-1ff2-44a0-98e3-a9b7edb0ad6c` (previous `a8050270-622a-49f7-bb54-42cc05e4920f`); revision `platform-api-00009-fx2` (previous `platform-api-00008-cwb`), variables unchanged, `FAMILY_TREE_STORIES_ENABLED=false`; rollback copies are in `../platform/backups/story-031-20261208/` (outside Git). Then the site — push to `main`.
- Rollback: the previous revision — `gcloud run services update-traffic platform-api --region europe-west1 --project vynogradskyi-platform --to-revisions platform-api-00008-cwb=100` (`/me/link` → 404); links created by self-linking stay and work as ordinary ones (`source: self`), corrected with the STORY-030 command. There is no need to roll back Rules (only an explicit deny was added; if necessary — re-release `firestore-before.rules` from the copy).

## Reading stories on the site (STORY-032)

- Site only (push to `main`); platform, Rules, indexes and Cloud Run variables do not change: the existing `GET /v1/family-tree/stories?people=<id>&limit=100[&cursor=]` (STORY-029) is used. The site requests stories only from a signed-in family member whose `/me` answered `stories:true`; with `FAMILY_TREE_STORIES_ENABLED=false` (production on 08.12.2026) there is no «Истории» section and no requests to `/stories` — no visible story changes. In "family" mode the order of the Details sections became «Семья → Истории → Жизнь» (guest unchanged).
- **The stories flag in production is switched on only by the owner's decision** (08.12.2026). With STORY-033 the button "+ Dodaj historię" opens the editor (see below).
- Check after release (flag off): guest — no requests to the API; family member — Details open, no «Истории» section, no `/stories` in the network log. Rollback — `git revert` of the site commit and push.

## Writing stories on the site (STORY-033)

- Site only (push to `main`); platform, Rules, indexes and Cloud Run variables are not changed: the site uses the existing `POST /v1/family-tree/stories`, `PUT/DELETE /stories/{id}` and `GET /stories/{id}` (STORY-029). With `FAMILY_TREE_STORIES_ENABLED=false` (production on 08.12.2026) `/me` answers `stories:false`, so there is no section, no button and no call to `/stories`: nothing visible changes. New files `web/story-write.js` and `web/story-editor.js` are published with the site (listed in `scripts/readonly_assets.py`).
- Limits (the mirror of platform-api; the server decides): title 1..200 and text 1..20 000 Unicode code points, 1..50 participants; a title or text of whitespace only is empty. The client request timeout is the transport default.
- Check after release (flag off): guest - no request to the API and no draft key in `localStorage`; family member - Details open, no "Historie" section, no `/stories` in the network log. Check with the flag on (staging or owner's test only, never in production before the decision): create, retry after offline, edit, delete, sign out with a draft (the key disappears).
- Released 08.12.2026 (owner pre-approval): site commit `98d9156`, Actions run 48117841912 `success` (~6 min); production `https://family-tree.vynogradskyi.com` and `https://familytree-9505c.web.app` serve `story-editor.js` and `story-write.js` (hashes match); guest page has no Firebase references; data unchanged; platform not changed; `FAMILY_TREE_STORIES_ENABLED` stays `false`. Not checked: real family-member session with the flag on (owner/staging), M-STORY-033-01 (real phone keyboards).
- Rollback: `git revert` of the site commit and push; stories already written stay on the server and are read by STORY-032 code. Drafts left in browsers are harmless (one small key per account) and can be removed by hand (`familyTree.storyDraft.*`).

## Story photos (STORY-034)

Two parts that are released one after the other, platform first. The stories flag `FAMILY_TREE_STORIES_ENABLED` stays `false` in production the whole time: with it off, `/me` answers `stories:false`, so the site has no field, no request to Storage and no call to `/stories`, and nothing visible changes. Design, limits and the cleanup table are in platform `docs/family-story-photos.md`; the commands below are in platform `docs/deploy.md`.

- **What changes.** Platform: Storage Rules for two new prefixes (`apps/familyTree/storyIncoming/{uid}/{fileId}`: a create-only upload of the signed-in, linked family member, owner can delete; `apps/familyTree/storyPhotos/{storyId}/{fileId}/*`: read for `familyTree` viewer and above with Google sign-in, no client write), the API (`photos: [{fileId}]` in `POST`/`PUT /stories`, server-side checks, HEIC conversion, metadata strip, preview, cascade delete), `npm run family:storage` (bucket lifecycle and CORS), `npm run family:stories` with `--photos-dir`. Site: `web/story-photos.js` (new, listed in `scripts/readonly_assets.py`), the photos field in `web/story-editor.js`, the gallery and the thumbnails in `web/family-stories.js`, the upload and the photo reads in `web/family-source.js` and `web/data-source.js`.
- **Release order (each step by the owner's decision).**
  1. Platform, Storage Rules: save the active ruleset into the ignored `backups/`, diff it against `storage.rules` (only the two new `match` blocks may differ), then `npx firebase deploy --only storage --project vynogradskyi-platform`. Confirm the cross-service permission Storage to Firestore (the new incoming rule reads `access/{uid}` and `members/{uid}`) with a test account before the flag is ever turned on.
  2. Bucket: `npm run family:storage -- --project vynogradskyi-platform` (dry run), then with `--apply`: adds one lifecycle rule (delete objects under `apps/familyTree/storyIncoming/` older than 1 day) and one CORS entry for the family sites (GET, HEAD, POST, DELETE), keeps the foreign ones. Not verified against the real bucket until it is run. Soft delete is a bucket-wide owner decision (see platform doc).
  3. platform-api: build and deploy the new image the way STORY-029 was released, keep all variables, the service account and `maxScale`, add `--memory 1Gi` (HEIC decoding) and `STORY_PHOTOS_BUCKET=vynogradskyi-platform.firebasestorage.app`, flag `FAMILY_TREE_STORIES_ENABLED=false`. Check the service account may read, write and delete objects of the bucket. Verify: `/health`, no errors in the logs, `GET /v1/family-tree/stories` still 404.
  4. Site: push to `main` after the green checks of the tree; guest page unchanged.
- **Deviation from criterion 8 (owner to decide).** The bucket has soft delete on (7 days by default), so a deleted photo (removed by the author, by deleting the story, or by cleanup) stays recoverable on the server side for up to 7 days; clients cannot read it. The application deletes everything at once, but "fully removed" holds only after the retention ends. Bucket-wide soft delete is NOT changed by this story (`npm run todo:storage` sets it to 0 for the whole bucket and would also remove recovery of the tree portraits): the owner decides.
- **Orphan final objects.** If the API crashes between writing the final objects and the Firestore transaction, objects of no story remain under `storyPhotos/`. Neither the lifecycle rule (it covers `storyIncoming/` only) nor the site removes them: only `family:stories --cleanup --apply` does (final objects of no story older than 1 hour). Run it after any incident and from time to time.
- **Memory.** One HEIC decode needs memory of the order of the pixels times 8 bytes; the server reads the declared size from the container header first and refuses over 100 000 000 pixels, and processes at most 2 photos at a time (HEIC one at a time), so `--memory 1Gi` holds.
- **HEIC residual risk.** The server trusts the `ispe` size only after bounding the walk (2 000 header boxes) and refuses over 100 000 000 pixels before decoding. The bundled decoder (heic-decode 2.1.0, libheif-js 1.23.7) has its own security limits, but a grid, overlay or codec (SPS) size that differs from `ispe` is caught only by libheif's checks and by the pixel check after the decode; the decode runs one at a time under `--memory 1Gi`, so the worst case is one failed request, not a crash of others. Not tested with a real hostile file.
- **Size limits.** The 10 MiB limit is the size of the uploaded file. A stored original may weigh up to 25 MiB (a HEIC of 10 MiB becomes a larger JPEG, 4:4:4 q95); the schema, the export and the restore use this cap.
- **Cleanup deadline.** An upload is deleted at once by the site on x or Cancel and by the server when the story is saved; what a closed tab leaves is removed by the lifecycle rule within 2 days at most; `family:stories --cleanup --apply` does it on demand (uploads older than 1 hour).
- **Not part of this release.** Switching the flag on; a real iPhone/Android check (M-STORY-034-01); the first real upload (then check that the object has no `firebaseStorageDownloadTokens`). Nothing here regenerates the PDF or publishes family data.
- **Released 2026-12-08 (owner pre-approval, devops).** Platform: Storage ruleset `d8e23a7c-0a35-43df-abbd-5453e74a2c40` (previous `2a686c01-4b7f-4a5b-bf72-23ca46c996bf`) is the live rules plus only the two story-photo blocks, because the platform base branch also contains unreleased todo Storage rules: do not deploy the base `storage.rules` whole until todo is released; bucket lifecycle (1 day on `storyIncoming/`) and CORS (GET, HEAD, POST, DELETE) applied; Cloud Run `platform-api-00010-bfm` (previous `platform-api-00009-fx2`) built from `release/story-034` (deployed code of 00009 + this story), 1Gi, `STORY_PHOTOS_BUCKET`, flag `false`; platform PR #15 merged (`d1f141b`). Site `c8e157e`, Actions run 48147598843 `success`; production files match the build; guest page has no Firebase references. Backups of the previous rules/bucket/service state: platform worktrees `story-034-backups/` (outside Git). **Before the flag is switched on (owner decision):** grant the `platform-api` service account `roles/storage.objectAdmin` on the bucket (command in platform `docs/deploy.md`; without it photo writes fail); decide on the 7-day soft delete; run a first real upload and check the object has no `firebaseStorageDownloadTokens`. Not checked: real-account upload, Storage-to-Firestore permission, M-STORY-034-01 (real phones, not performed).
- **Rollback.** Site: `git revert` of the site commit and push (photos already stored stay and are read by nothing). Platform API: `gcloud run services update-traffic platform-api --region europe-west1 --to-revisions <previous revision>=100`. Rules: publish the saved ruleset again. Bucket: remove the one lifecycle rule and the one CORS entry that `family:storage` added.
- **Backup.** Stories and their photos are exported together: `npm run family:stories -- --export --project vynogradskyi-platform --output <file outside Git> --photos-dir <private folder outside Git>`; restore into an empty target with the same two options (checksums verified). Both stay out of Git.

## E-mail and password sign-in (STORY-042)

Two parts released one after the other, platform first, and a last owner step. With the flag off and the provider off nothing visible changes: Google, the todo app and family mode work as before.

- **What changes.** Platform: one policy `identityAllowed` in `api/src/shared/policy.ts` (family: verified e-mail and provider `google.com` or `password`; todo stays Google-only), mirrored in `firestore.rules` and `storage.rules`; the local script `npm run family:account` (plan, then `--apply`); closed collections `apps/familyTree/accountAudit` and `accountProvisioning` (no client access). Tree: `web/sign-in-panel.js/.css`, `web/sign-in-flag.js`, the Firebase SDK rebuilt with `signInWithPassword` and `sendPasswordResetEmail`.
- **Release order.**
  1. Platform: back up the live Firestore ruleset, the live Storage ruleset and the current `platform-api` revision (into the ignored `backups/`), diff the live rules against the files (only the `familyUser()` changes and the two closed matches may differ; the base `storage.rules` also holds unreleased todo rules, so deploy only the family changes on top of the live ones, as in STORY-034), deploy Firestore Rules, then Storage Rules, then `platform-api`. After each: Google sign-in, the todo app and family mode are checked unchanged.
  2. Site: push to `main` with the flag `false`.
  3. Owner, LAST: Firebase console → Authentication → Sign-in method → enable Email/Password (the "Email link (passwordless sign-in)" option must stay OFF: the policy cannot tell it from a password). Check and record enumeration protection (on), one account per e-mail (on), password policy, e-mail quota and price, reset-link lifetime and template language. Then, on the owner's computer in the platform repository: `npm run family:account -- --project vynogradskyi-platform --email <address> --role viewer|editor [--person person_XXXX]` as a plan, then again with `--apply`. Try sign-in and the reset e-mail with a test account, then set `web/sign-in-flag.js` to `emailPassword:true`, push to `main` and verify.
- **Rollback.** Flag `false` and push (the form disappears at once); provider off in the console; platform: `gcloud run services update-traffic platform-api --region europe-west1 --to-revisions <previous revision>=100`, republish the saved rulesets. Accounts created by the script stay in Auth; disable or delete them in the console if needed.
- **Not part of the automatic release.** Enabling the provider and creating a real user (TC-STORY-042-25), the real device and reset e-mail check (TC-STORY-042-26).

## Family stories tab (STORY-036)

- Site only (push to `main`); platform, Rules, indexes and Cloud Run variables are not changed: the tab uses the existing `GET /v1/family-tree/stories` without `people` (every story, newest first, `limit` up to 100, `nextCursor`) and the stories flag `FAMILY_TREE_STORIES_ENABLED`, which **stays `false` in production**; with it off `/me` answers `stories:false`, so there is no switch, no tab and no `/stories` request.
- New file of the site: `web/stories-tab.js` (in `index.html`, `scripts/readonly_assets.py` and the `CODE` set of `tests/test_story_privacy.py`); it ships with the site and the `file://` package like the rest of `web/` and holds no story.
- Check after release (flag off): guest - no switch, no menu item, `#stories` in the address changes nothing and no request goes to Firebase, the API or Storage; family member - Details open, no section "Historie", no `/stories` in the network log, no switch. Check with the flag on (staging or owner's test only, never in production before the decision): the switch, the tab, the filter, the address `#stories?people=...`, sign-out on the tab.
- Rollback: `git revert` of the site commit and push; nothing is stored by the tab.

## Comments on the site (STORY-037)

Two parts, released one after the other, **platform first**. The stories flag `FAMILY_TREE_STORIES_ENABLED` **stays `false` in production**: with it off `/me` answers `stories:false`, so a family member sees no stories at all, no comment and no counter, and no request goes to `/stories` or `/comments`; nothing changes for a guest.

- **Platform (API revision).** Adds `GET` and `POST /v1/family-tree/stories/{id}/comments`, `DELETE /v1/family-tree/stories/{id}/comments/{commentId}` and `commentCount` in every story view; comments are stored in `apps/familyTree/stories/{storyId}/comments/{commentId}`, deleting a story deletes them, the export `familyTree/stories-export@1` carries them. Limits (server): 2000 code points per comment, 200 comments per story, 30 comment writes per minute per account, body 16 KB. The details, the Rules and the release steps of that part are in the platform repository (STORY-037); the site needs only the API revision.
- **Site (push to `main`).** New file `web/story-comments.js` (in `index.html`, `scripts/readonly_assets.py` and the `CODE` set of `tests/test_story_privacy.py`); it ships with the site and the `file://` package like the rest of `web/` and holds no comment. The site works with a platform that has no comments yet (a story without `commentCount` counts 0; an answer 404 to the comments is an error with "Spróbuj ponownie"), but the order stays platform first.
- **Check after release (flag off).** Guest: no switch, no section "Historie", no request to Firebase, the API or Storage; family member: no section "Historie", no `/stories` and no `/comments` in the network log. **With the flag on** (staging or the owner's test only, never in production before the owner decides): a story shows "Komentarze (N)", the form of a linked account (the notice "To ja — wybierz kartę" for an unlinked one), the counters in the rows of Details and the cards of the tab; a comment appears after the answer and the counters follow; "Usuń" asks inside the comment; after a sign-out nothing of a comment is left in the page or the browser storage; nothing is written to `localStorage`, `sessionStorage`, IndexedDB or the Cache Storage.
- **Rollback.** Site: `git revert` of the site commit and push (the comments stay stored in platform and are read by nothing). Platform API: `gcloud run services update-traffic platform-api --region europe-west1 --to-revisions <previous revision>=100` (the stories keep working without comments; an older API has no `commentCount`, the site reads it as 0).
- **Backup.** Comments are exported with the stories: `npm run family:stories -- --export --project vynogradskyi-platform --output <file outside Git> [--photos-dir <private folder outside Git>]`; restore into an empty target with the same options as for the stories (the export is validated strictly: ids, authors, dates, the text unchanged, at most 200 per story). The export stays out of Git; no audit or log keeps the text of a comment.
- **Not performed.** M-STORY-037-01 (the keyboard of a real iPhone Safari and Android Chrome does not cover the field and "Wyślij"): the owner has no phone check.
- **Released 2026-12-09.** Platform: `platform-api-00011-dds` (built from `release/story-037`; previous `platform-api-00010-bfm` is the rollback target), flag off. Site: `e0a93ff`.


## Likes on the site (STORY-038)

Two parts, released one after the other, **platform first** (the API revision, then the site). The stories flag `FAMILY_TREE_STORIES_ENABLED` **stays `false` in production**: with it off `/me` answers `stories:false`, a family member sees no stories, no heart and no counter, and no request goes to `/stories`, `/likes` or `/like`; nothing changes for a guest.

- **Platform (API revision).** Adds `GET /v1/family-tree/stories/{id}/likes`, `PUT` and `DELETE /v1/family-tree/stories/{id}/like` (no body, repeatable) and `likeCount` and `likedByMe` in every story view; a like is stored in `apps/familyTree/stories/{storyId}/likes/{personId}` (one per person of the tree, whatever the number of accounts linked to the card), deleting a story deletes them, the export `familyTree/stories-export@1` carries them. The details, the Rules and the release steps of that part are in the platform repository (STORY-038); the site needs only the API revision.
- **Site (push to `main`).** New file `web/story-likes.js` (in `index.html`, `scripts/readonly_assets.py` and the `CODE` set of `tests/test_story_privacy.py`); it ships with the site and the `file://` package like the rest of `web/` and holds no like. The site works with a platform that has no likes yet (no `likeCount` counts 0, `likedByMe` false; an answer 404 to `/likes` is an error with "Spróbuj ponownie"), but the order stays platform first. The unlinked account's notice moved from the comment-form slot to the place of the heart.
- **Check after release (flag off).** Guest: no switch, no section "Historie", no request to Firebase, the API or Storage; family member: no section "Historie", no `/stories`, `/likes` or `/like` in the network log. **With the flag on** (staging or the owner's test only, never in production before the owner decides): a story shows the heart with the number and the line of the likers, the rows of Details and the cards of the tab show the heart and the number; a press changes the heart at once and the server holds one like of the card; after a sign-out nothing of a like is left in the page or the browser storage; nothing is written to `localStorage`, `sessionStorage`, IndexedDB or the Cache Storage.
- **Released 09.12.2026 (flag off).** Platform first: Cloud Run `platform-api-00014-vf6` at 100% (built from platform `d92f49d` = the code of the previous production revision `platform-api-00012-yah` plus the STORY-038 commit; the todo P-9 code of that revision stays in; no Rules, index, Storage or environment change; `/health` reports the new revision, `/stories/{id}/likes` and `/like` without a token answer 401, no new warnings in the logs; the `candidate` tag of the other work stays on `00012-yah`). Then the site by push to `main`. Not checked: a real like round trip (needs the flag on and a real sign-in). Rollback of the API: `--to-revisions platform-api-00012-yah=100`.
- **Rollback.** Site: `git revert` of the site commit and push (the likes stay stored in platform and are read by nothing). Platform API: `gcloud run services update-traffic platform-api --region europe-west1 --to-revisions <previous revision>=100` (the stories keep working without likes; an older API has no `likeCount`, the site reads it as 0).
- **Backup.** Likes are exported with the stories (`npm run family:stories -- --export ...`, restore into an empty target as for comments); the export stays out of Git.
- **Not performed.** M-STORY-038-01 (the heart, the line and the list on a real iPhone Safari and Android Chrome, the focus ring): the owner has no phone check.

## Reduced guest snapshot (STORY-040; code by push to `main`, data by the owner's `publish_family.py --bundle`)

What the public site carries after the data is published (contract `familyTree/guest-snapshot@2`, `hosting-data.json` version **4**): per person only `id`, `firstName`, `lastName`, `birthYear`, `deathYear`, `isLiving`, `birthDateNote`, `deathDateNote`, `birthPlace.city` (`data/view/people.{lang}.json`); `Mommy`, `Daddy`, `siblings`, `hasPortrait` (`data/view/tree.json`); per marriage `id`, `type`, `personIds`, `status`, `previousRelationshipId`; `data/view/meta.json` (presentation, credits, portraits `{thumb, width, height}`); `data/view/config.json` only when the sign-in is on; `photos/thumb/<sha12>.jpg`; and `web/family-data.js`, the same views in one script for the `file://` package (`window.GENEALOGY_GUEST`). **Not published any more:** Details (`data/view/details/**`), `data/tree.json`, `data/tree.{lang}.json`, the original portraits `photos/<file>`, full birth and death dates, patronymic, notes, death place, maiden and previous names, title, occupation, circumstances of death, region and country of the birth place, marriage years, open questions. One reduced payload serves the site, the ZIP and the `file://` package (owner decision D5, 10.12.2026); the owner's complete private copy is the Firestore export and `Data/`.

- **Allow-list, not block-list.** `scripts/static_snapshot.py` cuts the API views to the lists above and `verify_files()` refuses every key, file or value type that is not on them (also the exact file set and the offline file against the views). The build runs it in memory before any folder is made, so a failure writes nothing; the CI of the hosted site (`scripts/build_hosted.py`) runs it again on the live files. The API views of `familyTree/view@1` and the family mode are untouched.
- **Notes with a date are trimmed in the public copy (owner decision 10.12.2026; the build never fails on it).** A `birthDateNote` / `deathDateNote` (any language, also the Polish hint of a translation) that holds a day, a month or a full date (`12.03.1920`, `1920-03-12`, `3/1920`, `12 marca 1920`, `12 марта`, `March 12, 1920`, `15.VI.1920`, ...) is cut to the year it names (`12 marca 1920` becomes `1920`, `ok. 12.03.1920` becomes `ok. 1920`). If it cannot be reduced safely to a year (`12 marca` with no year, `3-4`, `akt nr 12`), the public copy gets the "circa" word of the language (`około`, `около`, `circa`, `близько`), so the card keeps its approximate mark. Plain notes (`circa`, `ok. 1909`, `przed 1917`, `19th century`) are kept as they are. The build log prints person IDs and counts only, never a note. The database, the Firestore export and the family mode (API) keep the full dates and notes; nobody edits the database for this. The rule is applied at build time only (`sanitize_note` in `scripts/static_snapshot.py`); the CI checks the allow-list and the hashes of what was built.
- **Status 10.12.2026.** Code in production (PR #2), note trimming in production (PR #4), real data published with manifest version 4 (148 people, 87 thumbnails, 95 data files) from the export of the database (documents version `f80aeea23558`). Before the release the live manifest (version 3, 779 entries, 842 files) and the previous Hosting version `c64061a5a28ba437` were saved outside Git (`output/rollback/`). Rollback of the data publication: `firebase hosting:clone familytree-9505c:c64061a5a28ba437 familytree-9505c:live`, or the previous release in the Console.
- **Order.** STORY-039 (guests no longer open Details) must be in production first: it was, on 10.12.2026 (`6ddc7ca`). The new code reads both the current live data (manifest 2 or 3) and the new one (4), so **push the code first**; the CI then still builds with the live data of version 3. Publish the data afterwards, only from the owner's computer and on the owner's request: `npm run family:export -- --project vynogradskyi-platform --output <outside Git>` (platform), `.venv/bin/python scripts/publish_family.py --bundle <export> --build-only`, inspect `output/firebase/site` (manifest version 4, the file set above, no `details/`, no `data/tree*.json`, no `photos/<file>`), then without `--build-only` (step 9, not while Actions run). Run it in the checkout that holds `Data/` (photos, `Data/Project/platform-web.json`, `source-of-truth.json`) **after** the merged code is pulled there: the site code is copied from the checkout that runs the script. The PDF is not regenerated.
- **Old clients.** There is no service worker and no web manifest; everything except the content-hash thumbnails is `no-cache`, so a browser that loaded the old site opens the new one with one plain reload. A browser of before STORY-039 asks for Details of the new data and gets 404 (it is not used any more).
- **Check after publishing (control address `https://familytree-9505c.web.app`, then production).** `hosting-data.json` has version 4; `data/view/details/pl/<id>.json`, `data/tree.ru.json`, `photos/<an original>` answer 404; the guest page shows the tree; a signed-in family member sees full dates and Details (from the API) and portraits (from Cloud Storage); the next push to `main` passes the CI (it downloads version 4).
- **Rollback.** Before publishing save the live manifest (`curl -s https://familytree-9505c.web.app/hosting-data.json > <outside Git>`) and the version of the live Hosting release (Firebase Console → Hosting → release history). To return to the data of before: Console → Hosting → the previous release → Rollback (it returns code and data together); the next auto-deploy takes the data from the live release, whichever it is. Support for manifest versions 2 and 3 in `build_hosted.py` can be removed once version 4 has been live for a while. Rolling back Hosting does not touch the database.

## Details editing on the site (STORY-045)

- **What changes.** The site gets a form for the Details fields of a person (patronymic, death place, notes) for an `editor` or `admin` in the family mode: `GET /v1/family-tree/people/{id}/details/edit?lang=` and `PUT /v1/family-tree/people/{id}/details` of platform-api (contract `familyTree/details-contract@1`, copy in `tests/fixtures/details-edit/`, kept byte-identical to the platform one). New site files: `web/details-edit-flag.js` (loaded with the page), `web/details-write.js`, `web/details-edit.js`, `web/details-edit.css` (loaded only after the "Edytuj" press). The guest snapshot, the ZIP and the `file://` package still never contain Details; `Data/` is not written by the site.
- **Release order: platform first, then the site.** The platform needs both Cloud Run variables: `FAMILY_TREE_WRITE_ENABLED` (already `true` in production, it also serves the contact editing of STORY-010) and the new `FAMILY_TREE_DETAILS_WRITE_ENABLED` (off by default; with it off the PUT answers 503 `editing_off`). The site flag is `enabled` in `web/details-edit-flag.js` (`false` in the repository); the editor opens only when the flag is on, the host is one of `family-tree.vynogradskyi.com` and `familytree-9505c.web.app`, the mode is "family" and the account may edit.
- **Order of switching on.** (1) Release the platform code with `FAMILY_TREE_DETAILS_WRITE_ENABLED=false`. (2) Push the site (the flag stays `false`; nothing visible changes). (3) Take the backup below. (4) Turn on the platform variable, then set the site flag to `true` in a separate commit and push. The owner decides (3) and (4); nothing is turned on by the implementation.
- **Backup before the first real write.** Export the tree from Firestore as for data tasks (`npm run family:sync` export in platform, section "Data tasks after the switch" below) and keep it outside Git. Every write is also recorded in the closed audit of platform (author, person, language, field names and counts, never the text).
- **Limits (chosen by the developer, pending the owner's agreement; the server decides).** Patronymic 80, each part of the death place 120, notes 5000 Unicode code points after CRLF becomes LF and the text is trimmed; the body of a request 32768 bytes; 20 writes a minute per account; the counter on the page from 90 % of a limit. They are in the contract, the design rules and the tests, not in `rules.md`.
- **Check after release (flag off).** A family member sees no "Edytuj"; no module of the editor is requested; a guest makes no request at all. With the flags on (staging or the owner's own test, never in production before the decision): open, save one field, see it in the Details after reload, confirm a stale translation, try a second editor at the same time (the conflict banner), sign out with typed text (the text is gone from the page).
- **Rollback.** Fast: set the site flag back to `false` and push (the button disappears, saved Details stay); or turn `FAMILY_TREE_DETAILS_WRITE_ENABLED` off on Cloud Run (a form that is already open shows "edycja wyłączona" and keeps the text). Full: `git revert` of the site commit and push; the platform revision can be returned with `gcloud run services update-traffic platform-api --region europe-west1 --to-revisions <previous revision>=100`. Saved Details are not rolled back by either; restore them from the backup only on the owner's decision.
- **Known limits.** Typed text is kept only in the page; a sign-in that ends the family mode (the e-mail/password path) loses an unsaved form; a view switch by the address with a clean form closes the form at once (a dirty one asks first); real phones and screen readers are a manual check of the owner.

## Split of delivery between platform and the tree

| Change | Where to implement and release |
|---|---|
| Google sign-in, the `access/{uid}` schema, roles and tool IDs | `vynogradskyi/platform`: shared client and backend rules |
| Firestore/Storage Rules, indexes, future Functions and administrative commands | `platform` only, with the explicit target `vynogradskyi-platform` |
| Tree interface, shared client adapter, family facts schema, public build | This repository `geneological-tree` |
| Public HTML/CSS/JS, allowed photos, PDF | Hosting `familytree-9505c`, Spark; the current commands below |
| Future to-do and CV | Their interface repositories; the shared access contract is platform; the public CV without sign-in |

In `platform` the working branch is `codex/platform-foundation`; CI runs checks, not deploys. In the tree a push to `main` already publishes production. Therefore an update of the shared rules is not sent from the tree CI, and the local copy of family data is not uploaded from the platform CI. Do not create a second user directory or weaken the rules for the sake of the old sign-in. The backend release guide is [platform/docs/deploy.md](https://github.com/vynogradskyi/platform/blob/codex/platform-foundation/docs/deploy.md).

The public snapshot must be self-contained: local JSON and copies of allowed photos, with no public page requests to a paid database, Storage URLs of private files or serverless functions. Cloud saving does not rebuild the public version automatically. A trusted publication produces a new verified snapshot; the public view endpoint does not start a build. Until the integration the current local process remains; after it, the source and snapshot reconciliation are described explicitly. Rolling back Hosting does not roll back Firestore/Storage.

The shared backend gives no guaranteed Blaze spending limit. A public attack on the self-contained Spark snapshot consumes its quota; this is not protection of closed APIs from direct requests. Auth, App Check, rules and operation limits are introduced per task and are not declared a financial hard cap.

## Addresses and configuration

| Parameter | Value |
|---|---|
| Repository | [vynogradskyi/geneological-tree](https://github.com/vynogradskyi/geneological-tree) |
| Git remote | `https://github.com/vynogradskyi/geneological-tree.git` (History — not current, 18.12.2026: the row said `git@github.com:vynogradskyi/geneological-tree.git`; Current rule: HTTPS remotes only, see [rules.md](rules.md#essentials-github-account-ssh-and-worktree-owner-decision-08122026) (Essentials, "Git transport").) |
| Publishing branch | `main` |
| Firebase project ID | `familytree-9505c` |
| Firebase Hosting site ID | `familytree-9505c` |
| Working address | <https://familytree-9505c.web.app> |
| Custom domain | `family-tree.vynogradskyi.com` — with a hyphen |
| Registrar and DNS | GoDaddy |
| Firebase Console | <https://console.firebase.google.com/project/familytree-9505c/hosting> |
| Workflow | [.github/workflows/firebase-hosting.yml](../.github/workflows/firebase-hosting.yml) |
| Publishing folder | `output/firebase/site` |

**Firebase Hosting** is used, not App Hosting. The current static site uses Spark; it is kept per the chosen architecture. Blaze belongs to the separate backend project `vynogradskyi-platform`. Do not move the backend billing to the public tree project.

`.firebaserc` selects the Firebase project, `firebase.json` sets the site, the publishing folder and HTTP headers. These files contain configuration, no secrets. For files `Cache-Control: no-cache`, `X-Content-Type-Options: nosniff` and `Referrer-Policy: strict-origin-when-cross-origin` are set. For the thumbnails `photos/thumb/**` (the file name contains a content hash) there is a separate rule `Cache-Control: public, max-age=31536000, immutable` (owner's decision 06.12.2026; check the header after publishing).

## Where the code, data and photos are

| Place | Contents |
|---|---|
| GitHub | Code, data schema, synthetic examples, tests, documentation, workflow |
| `Data/Information/family-tree.pl.json` | Main family records (Polish, the source of facts) |
| `Data/Information/family-tree.ru.json`, `.en.json`, `.uk.json` | Full copies of the same records in Russian, English and Ukrainian; they differ only in text |
| `Data/Information/family-tree.schema.json` | The schema of all three files (the only `Data/` file in Git) |
| `Data/Photos/` | Saved photographs; in the records — `photos/<file>` |
| `Data/Project/` | `family-tree-review.json` (questions, log), `family-presentation.json` (display settings) |
| `Data/Sources/`, `Data/Backups/` | Received originals and owner confirmations in `<date>_<ID>` folders; editor backups |
| Local `web/family-data.js` | Prepared tree snapshot for `file://` with card placement and thumbnails |
| Firebase Hosting | Published data snapshot (`data/tree*.json`, `web/family-data.js`), assigned photos (`photos/`) and the viewer code |
| `output/`, `tmp/`, `_to_delete/` | Builds, temporary work and files waiting for manual deletion; excluded from Git |

Photos and family data are **not added to the repository**. Of `Data/`, only the schema is tracked in Git. Also excluded are `task.md`, `.firebase/`, `.env*` with the stated exception of `.env.example`, and Firebase logs. Check `.gitignore` and the commit contents before every push.

## Auto-deploy of code changes

After a push to `main` or a manual workflow run through GitHub Actions:

1. The runner gets the repository code and runs the checks of JavaScript, card placement and preservation of the placed data.
2. `scripts/build_hosted.py` downloads `hosting-data.json` from the **fixed working address** `https://familytree-9505c.web.app`.
3. `web/family-data.js` and the assigned photographs are downloaded from Firebase. The SHA-256 of each file is checked against the manifest; additionally the allowed paths, the correspondence of photographs to records and of cards to people are checked.
4. `scripts/readonly_assets.py` assembles the current viewer code from the repository. The downloaded data and photos are included without changing their contents.
5. The Firebase action publishes `output/firebase/site` to the `live` channel.

Thus a code push preserves the family information already published. Local changes to records are not transferred by CI themselves. Photos are temporarily on the runner but are not included in Git, Actions artifacts or the build cache.

The build stops on a missing snapshot, a download error, a wrong checksum, an inconsistent photo set or a synthetic example. If the build fails, the publishing step is not performed. Preservation is checked by tests in `tests/test_hosted_build.py`.

The workflow does not run a deploy for pull requests. It uses Node.js 22, Firebase CLI 15.37.0 and actions pinned by full SHA. Actions publications run sequentially: `concurrency.group: firebase-hosting-live`, `cancel-in-progress: false`. The job timeout is 15 minutes.

## CI access

| Parameter | Value |
|---|---|
| Service account | `github-familytree-deploy@familytree-9505c.iam.gserviceaccount.com` |
| Allowed roles | `roles/firebasehosting.admin`, `roles/serviceusage.apiKeysViewer` |
| GitHub Actions secret | `FIREBASE_SERVICE_ACCOUNT_FAMILYTREE_9505C` |
| GitHub workflow permissions | `contents: read` |

The user separately approved creating this account, granting the listed roles and passing its JSON key directly into an encrypted secret of this repository. The key was not saved to local files, Git or command output. Do not extend these rights and do not create new keys without need and appropriate authorization.

`firebase login` authorizes local publishing. This sign-in does not authorize GitHub Actions. (History — not current, 18.12.2026, SSH wording; Current rule: HTTPS remotes only, see [rules.md](rules.md#essentials-github-account-ssh-and-worktree-owner-decision-08122026) (Essentials, "Git transport"). Auth is already configured by the git credential helpers: just `git push` / `git pull`.) The GitHub SSH key provided by the 1Password agent allows Git operations but does not replace `gh` API authorization for managing secrets and Actions. The `gh` CLI needs an account with the appropriate rights to the repository. Use only the personal account `vynogradskyi` (`GH_TOKEN="$(gh auth token -u vynogradskyi)" gh …`), even if another one is active in `gh`; see [rules.md](rules.md).

To replace the CI key, update the named GitHub secret and, after verifying a new deploy, revoke the previous key in Google Cloud IAM. Do not include key values in documentation or logs.

## First publication and data/photo changes

Perform this on a computer that has the main family JSON and the original photographs. A clean checkout from Git is not enough: it contains only a synthetic example.

The local build needs Python 3.10+, Pillow, Node.js and Firebase CLI. If necessary, create a separate environment:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
firebase login
```

Prepare a version without sending:

```sh
.venv/bin/python scripts/publish_family.py --build-only
```

Check the prepared data, photos, guest view and saving of family edits in the browser only, then, on a publishing request:

```sh
.venv/bin/python scripts/publish_family.py
```

If the chosen `python3` already has the dependencies, the commands can be run through it. On the current computer the `Uruchom edytor.command` launcher can also pick a ready Python from the Codex environment; portable instructions must not depend on this local path.

`publish_family.py` creates a fresh static view package from `Data/` through `build_readonly.py`, copies the site to `output/firebase/site` and runs `firebase deploy --only hosting --project familytree-9505c`. `--build-only` performs only the preparation. The source family JSON and photos are not changed.

Do not run manual publishing at the same time as GitHub Actions: the local Firebase CLI does not take part in the Actions queue. Wait for the current workflow to finish and do not start a new push until manual publishing is complete.

For a separate portable package use `python3 scripts/build_readonly.py`: the site folder and ZIP appear in `output/hosting/familytree-…/`. This step publishes nothing by itself. `build_html.py` updates the local HTML snapshot, does not publish the site and does not generate a PDF.

## JSON and language files in the new working version

- The browser's main transport over HTTP is `data/tree.json`. Fields with translations are stored in `data/tree.pl.json`, `data/tree.ru.json`, `data/tree.en.json`; these files are generated when the site is built (they are not in the project, the local editor serves them from memory) and do not contain independently editable kinship links. The format of the published files did not change when the data was moved to `Data/`.
- The local source of translations is `Data/Information/family-tree.ru.json`, `.en.json` and `.uk.json`. The `translation` block in them stores the Polish text from which each translation was made. When the source Polish field changes, its previous translation stops being applied until updated. If the Polish file was not changed manually, the editor will accept a text edit made directly in the RU/EN file as a new translation.
- `build_html.py` and `publish_family.py --build-only` prepare JSON and offline JS without a PDF. Translation changes are published by the same explicit family deploy as the information/photos; a regular push does not send the local translation source.
- `hosting-data.json` version 2 includes checksums of the four JSON files, the offline snapshot and the photos. `build_hosted.py` accepts only version 2 (support for version 1 was removed on 27.11.2026: the live site is already on version 2). All hosted JSON and photos are preserved without changing bytes; a mismatch between JSON and the offline snapshot stops the build.
- (History; since STORY-040 the published format is v4, see the section "Reduced guest snapshot".) The guest snapshot of format v3 (STORY-021, stage A): `hosting-data.json` version 3 contains everything from version 2 and `data/view/*` (meta, tree, people.{lang}, details/{lang}/{id}) and `photos/thumb/<sha12>.jpg`; the view files are the same bytes the API returns (`scripts/static_snapshot.py`, contract `familyTree/view@1`). `build_hosted.py` accepts versions 2 and 3 (up to 5000 files), for 3 it checks each view against the schema, `personOrder` and portraits relative to the offline snapshot and the exact manifest composition, then the SHA-256. The old site (version 2) after the new code is released opens the previous way (`data/tree.json`; a request for `data/view/meta.json` gives 404). `publish_family.py --translations-only` stops when the live version is 3: publish the whole snapshot from an export (`--bundle`). `data/view/config.json` (the public web configuration of the family mode, STORY-027) is not created in stage A.
- The interface takes texts from `locales/{pl,ru,en}.json`. After changing the dictionaries run `python3 scripts/build_locales.py`: this updates only the public `web/locale-bundle.js`, needed to open through `file://`. The JSON requested by a hosted page is mandatory: an error does not substitute the sample for the real tree.

## Custom domain

`family-tree.vynogradskyi.com` was added in Firebase Hosting. The DNS record in GoDaddy:

| Type | Name | Value |
|---|---|---|
| CNAME | `family-tree` | `familytree-9505c.web.app` |

These are the confirmed values of **this project**, not a universal template for another site. With new Firebase requirements follow the records of its connection wizard. Confirming TXT records, if required, keep as per the Firebase instructions. Do not change the records of the root domain, mail or other subdomains for the sake of this connection.

The initial check on 24.11.2026 confirmed the CNAME and the Firebase states `HOST_ACTIVE`, `OWNERSHIP_ACTIVE`, but the certificate was still `CERT_VALIDATING`. The repeated check in this session: `curl` got HTTP 200 for `https://family-tree.vynogradskyi.com/` with normal certificate verification, without `--insecure`. HTTPS is available; the internal Firebase certificate status was not requested again. The earlier Safari errors and the missing name in the certificate belong to the connection stage.

For diagnostics:

```sh
dig +short family-tree.vynogradskyi.com CNAME
dig @1.1.1.1 +short family-tree.vynogradskyi.com A
curl --head https://family-tree.vynogradskyi.com/
```

Certificate issuance can take up to 24 hours after DNS is set up. Do not bypass certificate verification and do not change a correct record just because of waiting. [Connecting a domain in Firebase](https://firebase.google.com/docs/hosting/custom-domain).

Binding the domain requires no change to the application or workflow. The data source for CI stays on `web.app`, so that connecting the custom domain does not affect the build.

## Verification and rollback

- Check the successful run in [GitHub Actions](https://github.com/vynogradskyi/geneological-tree/actions), viewing without Edit and without sign-in, a card and a photo. Check the menu on a phone and the availability of the PDF; there must be no write API on Hosting.
- Check the integrity of `hosting-data.json` and the correspondence of the snapshot to the data before publishing. Do not treat a single successful push as proof of a successful deploy.
- To roll back Hosting, choose the previous release in Firebase Console → Hosting. The rollback returns both the code and the data/photo snapshot of that release. The next auto-deploy will take the data from the current live release, including a rolled-back one.
- If the live data is lost, an automatic deploy from the code-only repository will not restore it. Restore the local JSON/photos from a backup and perform an explicit publication through `publish_family.py`.

The first verified automatic publication: commit `fa979a3`, [successful run 45400507768](https://github.com/vynogradskyi/geneological-tree/actions/runs/45400507768).

## Layout and mobile version after the conformance check

The build and the browser use `web/family-layout.js`; the old hosted snapshot gets the new layout when viewed, without changing family records. Snapshots of new explicit family publications already contain consistent geometry. Old personal positions incompatible with family areas are saved as a downloadable copy. Search and opening a card do not rebuild the tree around another person.

On mobile width the header is 56 px with the safe area, a menu and a bottom bar; on desktop the control panels are kept. The new styles are moved to `web/responsive.css`. The server editor is not included in Hosting.

**History — not current (18.12.2026): this paragraph describes the SSH/1Password agent workaround; Current rule: HTTPS remotes only, see [rules.md](rules.md#essentials-github-account-ssh-and-worktree-owner-decision-08122026) (Essentials, "Git transport"). If a push or pull fails on authentication, stop and report the exact error; do not try other transports or credentials.** If the 1Password SSH agent temporarily does not sign requests, the permitted push can be done through the owner's existing `gh` authorization (only the `vynogradskyi` account): first check the account and `permissions.push`, then use the direct HTTPS URL of the repository and the credential helper `gh auth git-credential` only in the parameters of this Git command. Do not change the remote, do not print the token and do not export the SSH key.

### Publishing translations only

After Actions finishes, the prepared language texts can be published explicitly, keeping the facts and photographs of the current live release:

```sh
.venv/bin/python scripts/publish_family.py --translations-only --build-only
.venv/bin/python scripts/publish_family.py --translations-only
```

The command downloads and verifies the live snapshot/photos against the manifest, overlays only local translations with a matching Polish source, skips outdated fields and creates new checksums. The canonical records and the source photos of the live release are not replaced by local ones. If there are no suitable translations, publishing stops. **After the guest snapshot v3 (STORY-021) is released, `--translations-only` is unavailable**: the command stops on a version 3 live manifest, translations are published only as a whole from an export (`--bundle`). Check the result and the candidate composition before sending; do not run at the same time as Actions.

Node checks are run with one command `node tests/check_viewer.cjs`: the syntax of all `web/*.js`, languages, family areas, geometry, page contracts and the layout reference. The `Data/Information` store is checked by `tests/test_family_store.py`. Changing the workflow requires the OAuth scope `workflow` on a push over HTTPS.

### Family update of 25.11.2026

At the user's direct request a separate publication of family data and approved portraits was performed: 62 people, 52 photos, seven generations, six earlier marriage records. Preparation — `publish_family.py --build-only`, then Firebase CLI with a repeated check that no Actions were active and that the live manifest had not changed. Newer live edits and translations were not replaced: before the build they were reconciled with the working baseline and local translations.

On the main HTTPS domain HTTP 200 was verified, the canonical database matches the local one, and the SHA-256 of all 57 manifest files, including 52 photographs. All 44 photos of the previous production version kept their original SHA-256. In the browser the search of the new record, kinship links and loading of five approved portraits from the group were checked. No PDF was created. The detailed report contains family information and is stored only in the Git-excluded sources folder. A subsequent code-only deploy must preserve this updated live snapshot.

### Verified publication of 24.11.2026

Code up to `055722e` was pushed to `main`; [Actions 45492032718](https://github.com/vynogradskyi/geneological-tree/actions/runs/45492032718) successfully ran the checks, the build and the deploy. After it finished, `publish_family.py --translations-only` was run: 1510 translatable fields/questions published, no outdated records skipped. The canonical 57 records and the SHA-256 of all 44 published photos match the live snapshot before publishing. The PL/RU/EN language JSON match the verified candidate.

On the custom HTTPS domain in the built-in browser were checked: sign-in and the greeting of the given account, sign-out to guest mode without editing, three languages, translated information, the bottom bar, photo enlargement and the mobile screen 390×844. No test edits were created in production; no PDF was generated. The final documentation push also triggers the regular check and deploy that keeps the already published translations.


## Local display settings of family blocks

`Data/Project/family-presentation.json` is the private source of explicitly confirmed display preferences; it is excluded from Git. A synthetic example of the shape is `examples/family-presentation.example.json`; its placeholder IDs must be replaced with identifiers of the target database. Version 1 contains `layout.adjacentParents`, `layout.before`, `layout.rightBranches` and separate `colors`. Kinship and marriage statuses are not derived from this file.

`build_html.py` checks the settings and passes them to the shared Python/browser JS calculation as `presentation` inside the snapshot. The code CI build preserves the published snapshot/manifest; the local settings file is not sent by a regular push. The first publication of new settings requires a verified explicit family build per the procedure above, with reconciliation of current live facts and preservation of photos. Do not publish old local facts for the sake of a single presentation change.
