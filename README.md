# Family tree

A public, read-only view of the tree, with no sign-in. The facts and photos are edited with the local editor on the owner's computer; they reach the site through a separate publication.

The project documentation is in the `sdlc/` folder (the roles and processes of the AI assistants are in [ai/](ai/README.md)):

- [sdlc/rules.md](sdlc/rules.md) — agreements on data, photos, access and Git.
- [sdlc/design-rules.md](sdlc/design-rules.md) — mandatory interface rules and the placement of branches.
- [sdlc/sdlc.md](sdlc/sdlc.md) — implementation status, history of decisions and checks.
- [sdlc/deploy.md](sdlc/deploy.md) — Firebase, CI, publication, access and rollback.
- [AGENTS.md](AGENTS.md) — instructions for working sessions.

## Data: the `Data/` folder

```
Data/
  Information/
    family-tree.pl.json       the main file: all relatives, Polish text
    family-tree.ru.json       the same people and fields, text in Russian
    family-tree.uk.json       the same people and fields, text in Ukrainian
    family-tree.en.json       the same people and fields, text in English
    family-tree.schema.json   the schema of all the language files (the only file of Data/ in Git)
  Photos/                     photographs; the records hold "photos/<file>"
  Project/                    family-tree-review.json (questions, journal), family-presentation.json (layout settings)
  Sources/                    originals and confirmations received: <date>_<ID>/
  Backups/                    backups that the editor makes before every save
```

Each language file is a full table of people and marriages and can be opened and read on its own. IDs, dates, links and photos are the same in all the files; the source of the facts is the Polish file. RU/UK/EN differ only in the text fields (names, places, notes and so on); the `translation` block at the end of the file keeps the Polish text each translation was made from. If a Polish field changes later, the site shows the Polish text with a note instead of an outdated translation. Approved names and the original quotations are not translated automatically.

The editor updates all four files itself. If the Polish file was not edited by hand, a text can be corrected directly in the RU/UK/EN file — the editor accepts it as a translation; facts changed in a copy are rejected with a clear error. Everything in `Data/` except the schema stays outside Git.

The public site carries only what a guest sees on a card (STORY-040): first name, last name, birth and death years, the birth city, the links of the tree, the portrait thumbnails. The build writes it as `data/view/*` (`meta.json`, `tree.json`, `people.{pl,ru,en,uk}.json`, `config.json` when the sign-in is on), `photos/thumb/*` and `web/family-data.js`; none of these files is in the project. `web/family-data.js` holds the same views in one script for opening through `file://` (the unpacked ZIP of the build); in the owner's working copy the editor writes its own complete `web/family-data.js`, which is never published. Details, full dates and the original photos are not on the site: a signed-in family member gets them from the platform API. A clean checkout opens the synthetic example. The interface uses `locales/{pl,ru,en,uk}.json`; after changing the dictionaries run `python3 scripts/build_locales.py` (it updates `web/locale-bundle.js`, which holds no family facts).

## Viewing and layout

- Open the details by pressing a card; enlarge a photo by pressing the portrait. The links to relatives use confirmed relations.
- The maternal branch is on the left, the paternal one on the right; the rule repeats by generation. Side families take separate areas. Confirmed current spouses form a pair; an unknown marriage status is not treated as current.
- The automatic build and the browser use one algorithm, `web/family-layout.js`, with no exceptions for particular relatives. Card sizes are defined in `web/card-metrics.js`.
- Cards are not moved by hand: dragging with the mouse or a finger moves the whole tree.
- On a mobile screen the header takes 56 CSS px plus the safe area; the rest of the area is given to the tree. Search, language, PDF and the legend are in the menu. Quick actions are available over the tree at the bottom.
- On a touch screen the ordinary gesture moves the tree; two fingers change the scale.
- The details open in a bottom panel that can be expanded. In a low landscape window the panel takes the screen at once. Closing the photo and the panel keeps the viewing context.

`?` means an unknown date. `...` for death is used only for a confirmed `isLiving: true`. The lack of a death date does not confirm that the person is alive.

## The owner's local editor

Python 3.10+, Node.js and Pillow are needed. The browser libraries are shipped in `web/vendor`; no npm install is needed.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Double-click `Uruchom edytor.command` or run:

```sh
.venv/bin/python scripts/editor_server.py
```

The server listens only on `127.0.0.1`. Do not expose it to the internet. The launcher uses `.venv`, a suitable ready Codex environment or `python3`.

"Save" updates `Data/Information` (all four languages), the journal in `Data/Project`, the offline snapshot and, when needed, adds photos to `Data/Photos`. A backup is made in `Data/Backups/editor/` before writing. An error while preparing or writing leaves all the files as they were. An edit in Russian, Ukrainian or English changes only the translation; the facts are shared. The original photos are not retouched and are not deleted when an assignment is removed.

Outside the local editor (the site, `file://`) the page only shows the tree. An unsaved form is not closed by Escape, the close button or the "Show in the tree" action without saving or cancelling.

After a manual change of the files in `Data/` only the offline snapshot can be refreshed:

```sh
.venv/bin/python scripts/build_html.py
```

## Publication and PDF

Preparing the package to be placed (a build from a Firestore export; see [sdlc/deploy.md](sdlc/deploy.md), step 9):

```sh
.venv/bin/python scripts/publish_family.py --bundle <export> --build-only
```

The site folder and its ZIP without publishing: `scripts/build_readonly.py` (the result is in `output/hosting/`). These commands do not create a PDF. A year note that holds a day, a month or a full date is trimmed to the year in the public copy (the database keeps it); the log names person IDs and counts only.

A push to `main` starts GitHub Actions and the production deploy to Firebase. The CI checks the checksums and keeps the data, the language JSON and the photos that are already published. A missing or inconsistent snapshot stops the publication; a synthetic example is never sent in place of the family. Local changes of the family facts or translations are not passed on by an ordinary push. Such updates are published explicitly and separately with `scripts/publish_family.py` after the Actions have finished. Details and rollback — in [sdlc/deploy.md](sdlc/deploy.md).

The site: <https://family-tree.vynogradskyi.com>. The control Hosting address: <https://familytree-9505c.web.app>.

A PDF is created only by the explicit "Download PDF" button, from the current language and layout of the cards. The format is A0, landscape. A previous PDF must not be recreated automatically after edits.

## Checks

```sh
sh tests/run_all.sh   # everything at once: Node tests, the Data/ store, the build, the editor, the browser tests, git diff --check
```

Separately:

```sh
node tests/check_viewer.cjs            # syntax of web/*.js, layout, languages, colours, page contracts, the layout reference
python3 tests/test_family_store.py     # the language JSON files in Data/Information
python3 tests/test_hosted_build.py
python3 tests/test_guest_snapshot_reduced.py   # the reduced public snapshot (STORY-040)
.venv/bin/python tests/test_editor.py
.venv/bin/python tests/test_e2e.py     # browser scenarios in Chrome; needs pip install playwright
git diff --check
```

The regression test cases and the rules for keeping them up to date are in [sdlc/test-cases.md](sdlc/test-cases.md). The same automatic tests run in GitHub Actions before the deploy: if they fail, nothing is published. The tests use synthetic data. For checking the interface — the mobile widths 320, 390 and 430 CSS px, a low landscape window and the desktop; record the environments actually checked in `sdlc/sdlc.md`.
