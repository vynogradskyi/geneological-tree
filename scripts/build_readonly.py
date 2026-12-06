"""Build the read-only site into output/hosting (plus a ZIP of it). Nothing enters Git.

Source of the records: Data/ while it is the source of truth; after the switch to Firestore (STORY-024) only a
Firestore export bundle (`npm run family:export` in platform), passed as `bundle`. Photos come from Data/Photos
until they move to Cloud Storage (STORY-023); the review journal (open questions, photo credits) from Data/Project.
"""
from datetime import datetime
from pathlib import Path, PurePosixPath
import shutil
import tempfile
import zipfile

import family_store
import firestore_model
from build_html import build_payload, write_payload
import static_snapshot
from readonly_assets import prepare_viewer, write_manifest

ROOT = Path(__file__).resolve().parents[1]


def snapshot_records(root, bundle, allow_emulator=False):
    """(Polish records, language overlays, documents version, documents) of a checked Firestore export bundle. After
    the switch only an export of the source-of-truth project is accepted (a test project never reaches the site)."""
    from import_firestore_bundle import read_bundle, source_project
    documents = read_bundle(bundle, allow_emulator, expected_project=source_project(root))['documents']
    data, translations = firestore_model.records(documents)
    return data, translations, firestore_model.documents_version(documents), documents


def build_readonly(root=ROOT, bundle=None, allow_emulator=False):
    """Return (site, archive, payload). bundle: build from a Firestore export instead of Data/Information."""
    return build_snapshot(root, bundle, allow_emulator)[:3]


def build_snapshot(root=ROOT, bundle=None, allow_emulator=False):
    """Return (site, archive, payload, documents version or None for a build from Data/)."""
    root = Path(root)
    version = documents = None
    if bundle is None:
        if family_store.firestore_is_source(root):
            raise SystemExit('Źródłem prawdy jest Firestore: zbuduj stronę z eksportu bazy (--bundle <pakiet>, '
                             'npm run family:export w platform), a nie z kopii w Data/.')
        payload = build_payload(root)
    else:
        data, translations, version, documents = snapshot_records(root, bundle, allow_emulator)
        payload = build_payload(root, data, translations=translations)
    output = root / 'output/hosting'
    output.mkdir(parents=True, exist_ok=True)
    release = Path(tempfile.mkdtemp(
        prefix=datetime.now().strftime('familytree-%Y%m%d-%H%M%S-'), dir=output))
    site = release / 'site'
    prepare_viewer(root, site)
    write_payload(site, payload)
    if documents is None:  # the same documents Firestore would hold for these records
        documents = firestore_model.to_documents(payload['data'], payload['translations'], family_store.load_review(root))
    view_files, originals = static_snapshot.build(documents, payload, schema=static_snapshot.schema(root),
                                                      config=static_snapshot.web_config(root))
    static_snapshot.write(site, view_files)
    photos = {p['photo'] for p in payload['data']['people'] if p['photo']}
    for photo in sorted(photos):
        source = family_store.photo_file(root, photo).resolve()
        if not source.is_relative_to((root / family_store.PHOTOS).resolve()):
            raise ValueError('Photo points outside Data/Photos')
        destination = site / PurePosixPath(photo)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    write_manifest(site, photos, view_files)
    archive = release / 'familytree-readonly.zip'
    with zipfile.ZipFile(archive, 'w', zipfile.ZIP_DEFLATED) as zipped:
        for path in sorted(site.rglob('*')):
            if path.is_file():
                zipped.write(path, path.relative_to(site))
    return site, archive, payload, version


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--bundle', type=Path, help='eksport Firestore (po przełączeniu źródła prawdy)')
    args = parser.parse_args()
    site, archive, payload = build_readonly(bundle=args.bundle)
    print(f'Read-only upload: {site}')
    print(f'ZIP: {archive}')
    print(f"{len(payload['data']['people'])} people; {len(payload['thumbnails'])} portraits. "
          'Read-only viewer; no backend, source documents or Git metadata.')
