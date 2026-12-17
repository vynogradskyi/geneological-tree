"""Code-only assets of the read-only site, shared by local builds and Firebase CI (stdlib only)."""
import hashlib
import json
from pathlib import Path
from tree_json import JSON_FILES
import shutil

ASSETS = (
    'web/styles.css', 'web/responsive.css', 'web/viewer-shell.css', 'web/branch-colors.css', 'web/branch-colors.js', 'web/family-fields.js', 'web/source-info.js', 'web/lineage.js', 'web/app.js', 'web/dates.js', 'web/data-loader.js', 'web/language-url.js', 'web/data-source.js', 'web/family-model.js',
    'web/responsive.js', 'web/generation-scale.js', 'web/generation-scale.css', 'web/i18n.js', 'web/locale-bundle.js', 'locales/pl.json', 'locales/ru.json', 'locales/en.json', 'locales/uk.json',
    'web/line-routing.js', 'web/family-layout.js', 'web/card-metrics.js', 'web/card-view.js', 'web/editor-storage.js', 'web/editor.js',
    'web/vendor/pdf-lib.min.js', 'web/vendor/pdf-lib-LICENSE.md', 'web/vendor/firebase-auth.js', 'web/vendor/firebase-README.md',
    # Guest view (STORY-039): code, the painting and shield images, the self-hosted card font (no third-party host)
    'web/guest-early.js', 'web/guest-logic.js', 'web/guest-view.js', 'web/guest-view.css',
    # E-mail/password sign-in panel and its switch (STORY-042)
    'web/sign-in-flag.js', 'web/sign-in-panel.js', 'web/sign-in-panel.css',
    # Editing the Details of a person (STORY-045): the switch (off) and the code that is requested only in the family mode, by an editor, with the switch on
    'web/details-edit-flag.js', 'web/details-write.js', 'web/details-edit.js', 'web/details-edit.css',
    'web/guest/painting.jpg', 'web/guest/paper.jpg', 'web/guest/face-light.png', 'web/guest/face-dark.png',
    'web/guest/frame-raven.png', 'web/guest/frame-rose.png', 'web/guest/frame-ring.png', 'web/guest/frame-watch.png',
    'web/fonts/eb-garamond-latin-ext-cyrillic-500-600.woff2', 'web/fonts/eb-garamond-italic-latin-ext-cyrillic-500.woff2', 'web/fonts/OFL.txt',
    'web/family-session.js', 'web/family-source.js', 'web/mini-card.js', 'web/self-link.js', 'web/family-stories.js', 'web/story-comments.js', 'web/story-likes.js', 'web/stories-tab.js', 'web/story-write.js', 'web/story-photos.js', 'web/story-mentions.js', 'web/story-editor.js',
)
DATA_FILE = 'web/family-data.js'
MANIFEST = 'hosting-data.json'


def prepare_viewer(root, site):
    root, site = Path(root), Path(site)
    (site / 'web').mkdir(parents=True, exist_ok=True)
    shutil.copyfile(root / 'index.html', site / 'index.html')
    for asset in ASSETS:
        destination = site / asset
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(root / asset, destination)


def write_manifest(site, photos, view_files=(), version=None):
    """Manifest of the data and media of the site. Version 4 (STORY-040, contract familyTree/guest-snapshot@2): only the
    files of the reduced guest snapshot (scripts/static_snapshot.py: web/family-data.js, data/view/*, photos/thumb/*).
    Versions 2 (offline snapshot, data/tree*.json, originals) and 3 (version 2 plus the guest snapshot v3 with Details)
    are the formats the live site had before; only tests write them now."""
    site = Path(site)
    version = version or (3 if view_files else 2)
    names = {DATA_FILE, *view_files} if version == 4 else {DATA_FILE, *JSON_FILES, *photos, *view_files}
    manifest = {'version': version, 'files': {name: hashlib.sha256((site / name).read_bytes()).hexdigest() for name in sorted(names)}}
    (site / MANIFEST).write_text(json.dumps(manifest, indent=2) + '\n')
