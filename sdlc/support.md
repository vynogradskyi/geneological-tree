# Support runbook

Updated 18.12.2026 (STORY-046). Support mode: [rules.md](rules.md). Commands run in `vynogradskyi/platform` (a separate worktree, never its main checkout) unless they name `scripts/`. **Owner only** = changes production; ask first. Details: [deploy.md](deploy.md). Setup: `npm install` once in the `platform` worktree; for `scripts/` run `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt playwright` once in the tree repository. `USER_UID` is in the Firebase console (Authentication, Users).

## Add a family member
- New e-mail/password account: `npm run family:account -- --project vynogradskyi-platform --email <address> --role viewer|editor [--person person_XXXX]` (plan), then again with `--apply`. **Owner only.** The password is typed at a hidden prompt, or `--generate` shows one once; never in arguments or files.
- Existing Google account (it must exist with a verified e-mail; the file format is in `docs/access.md` of `platform`): `npm run access -- grant --project vynogradskyi-platform --uid USER_UID --file private/member.local.json`, then with `--apply`. **Owner only.**
- Link the account to a card: `npm run family:member -- link --project vynogradskyi-platform --uid USER_UID --person person_XXXX --apply`. **Owner only.**

## Remove a member
- `npm run family:member -- unlink --project vynogradskyi-platform --uid USER_UID --apply`; revoke all access: `npm run access -- disable --project vynogradskyi-platform --uid USER_UID --apply`. **Owner only.** The last active admin cannot be disabled.

## Reset a password
- The member uses the reset link of the sign-in panel on the site (e-mail from Firebase). If that fails, the owner sends a reset e-mail from the Firebase console (Authentication, Users). The reset e-mail was not yet checked end to end (TC-STORY-046-28, owner, pending).

## Publish a data change
- Edit data by the data task of [project.md](project.md) and [deploy.md](deploy.md) "Data tasks after the switch" (export, `--checkout`, edit, `family:sync` plan, `--apply`, `--verify`, close); release is [deploy.md](deploy.md) "Step 9" (`<export>` = a fresh `family:export` bundle). Build without releasing: `.venv/bin/python scripts/publish_family.py --bundle <export> --build-only`; release: the same without `--build-only` (**owner only**, never while GitHub Actions of the tree run). A code push to `main` deploys the code and keeps the published data.

## Back up and restore
- Back up (owner's computer, outside Git): `npm run family:export -- --project vynogradskyi-platform --output <file>`; stories: `npm run family:stories -- --export --project vynogradskyi-platform --output <file> --photos-dir <dir>`; also keep `Data/` (a monthly check).
- Restore only into a COPY or a test project, never over production (**owner only**): `npm run family:sync -- --input <bundle> --project <test> --allow-project <test>` (plan; then `--apply`, then `--verify`); stories, into an EMPTY test target: `npm run family:stories -- --restore --input <file> --project <test> --allow-project <test>` (plan; then `--apply`). Creating the test project is a console task of the owner; restoring from PITR or a schedule: not yet documented (item 5).
- Status 18.12.2026 (read-only check of `vynogradskyi-platform`): Firestore point-in-time recovery OFF (1 hour of history), no backup schedule, bucket soft delete 7 days (accepted, decision 7). Off-laptop copy of `Data/` and a restore drill: NOT performed (item 5, needs the owner).
- Ready to apply (**owner only**; flags checked with `--help` on 18.12.2026, commands not run; cost estimate under USD 1 a month, limit USD 5): `gcloud firestore databases update --database='(default)' --project=vynogradskyi-platform --enable-pitr`, or `gcloud firestore backups schedules create --database='(default)' --project=vynogradskyi-platform --recurrence=weekly --day-of-week=SUN --retention=8w`.

## Alerts (item 6, NOT performed)
- 18.12.2026: no uptime check, alert policy or notification channel exists in `vynogradskyi-platform`; the site and the API `/health` answer HTTP 200.
- Planned: an uptime check for the site and for `/health`, one Cloud Run error alert for `platform-api`, e-mail to the owner (**owner only**).
- Mute: `gcloud monitoring snoozes create --project=vynogradskyi-platform --display-name=<name> --criteria-policies=<POLICY_ID> --start-time=<ISO> --end-time=<ISO>`. Turn one off: `gcloud monitoring policies update <POLICY_ID> --no-enabled --project=vynogradskyi-platform`. **Owner only.**

## Where secrets live (names and places only)
- 1Password: the GitHub account `vynogradskyi` login, the admin passwords, the emergency kit (not yet made). GitHub Actions secret `FIREBASE_SERVICE_ACCOUNT_FAMILYTREE_9505C` (tree deploy). Firebase CLI login on the owner's computer. `private/*.local.json` in `platform` (outside Git). `Data/Project/platform-web.json` holds public identifiers only. No secret value is written in any document.

## Who to call
- The owner. Second admin: a trusted adult relative, **to be named by the owner** (pending); recovery of the owner's access: 1Password emergency kit, **pending**.

## Account security (known risk)
- Read-only check of the project settings, 18.12.2026: e-mail/password sign-in on; enumeration protection on; Firebase password policy not set (the 12-character minimum is enforced only by `family:account`); multi-factor authentication off (known risk, decision 10: admins use a strong password in 1Password).

## Consent and exposure (fact; decision 3: keep as is)
- The public snapshot shows first name, last name, birth and death year, `isLiving` and the birth city of every person in it (148 on 18.12.2026), including living relatives and children. No consent of the relatives shown was asked or recorded. Hiding anyone is a new story. `noindex` and `robots.txt` reduce indexing by honest crawlers only; they do not hide the data from a person who has the address.

## Checks of `platform` (decision 8)
- GitHub Actions of `vynogradskyi/platform` cannot start (billing); run the checks locally in the worktree before every merge: `npm test`, plus the `test:*` scripts of `package.json` for the area changed.

## Domain
- `family-tree.vynogradskyi.com`: registrar, auto-renew and expiry date **to be recorded by the owner** (pending; no login shared).
