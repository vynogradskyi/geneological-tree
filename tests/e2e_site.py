"""Build and serve the published viewer with synthetic data only.

The site is assembled exactly like the Firebase build (scripts/readonly_assets.prepare_viewer)
but its data comes from tests/fixtures/e2e/Data. Real family records and photos are never read.

    python3 tests/e2e_site.py            # build into a temp folder and serve on http://127.0.0.1:8765
"""
import contextlib
import functools
import http.server
import os
from pathlib import Path
import shutil
import socketserver
import sys
import tempfile
import threading

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / 'tests/fixtures/e2e'
sys.path.insert(0, str(ROOT / 'scripts'))
sys.path.insert(0, str(ROOT / 'tests'))


def build_site(target, view=True, all_portraits=False, config=None, edit=None, legacy_v3=False):
    """Create a published-like site in `target` from the synthetic fixture. By default the production format (STORY-040): the
    reduced guest snapshot v4 (data/view/*, photos/thumb/*, web/family-data.js) and nothing else. view=False: the older site of
    format v2 (offline snapshot and data/tree*.json only); legacy_v3=True: the snapshot v3 of before STORY-040 (tests/legacy_v3.py).
    all_portraits: every person has a portrait (skeleton tests); config: the public web configuration of the family mode
    (data/view/config.json); edit: a function that changes the synthetic records in the temporary copy (data_root) before the site is built."""
    from PIL import Image
    import family_store
    from readonly_assets import prepare_viewer
    from build_html import build_payload, write_payload
    import firestore_model
    import static_snapshot
    target = Path(target)
    with tempfile.TemporaryDirectory(prefix='e2e-data-') as temp:
        data_root = Path(temp)
        shutil.copytree(FIXTURE / family_store.DATA, data_root / family_store.DATA)
        shutil.copyfile(family_store.schema_path(ROOT), family_store.schema_path(data_root))
        if edit:
            edit(data_root)
        if all_portraits:
            pl = family_store.read_json(family_store.information_path(data_root, 'pl'))
            for person in pl['people']:
                person['photo'] = f"photos/{person['id']}.png"
            family_store.information_path(data_root, 'pl').write_text(family_store.dumps(pl))
        data = family_store.load_data(data_root)
        (data_root / family_store.PHOTOS).mkdir()
        for number, person in enumerate(p for p in data['people'] if p['photo']):
            if person['photo']:
                # Two-tone synthetic portrait (3:4), generated on the fly; every portrait differs (its own thumbnail file).
                image = Image.new('RGB', (300, 400), '#6e8a74')
                image.paste('#d9c9a3', (60 + number, 60, 240, 300))
                image.save(family_store.photo_file(data_root, person['photo']))
        payload = build_payload(root=data_root)
        prepare_viewer(ROOT, target)
        documents = firestore_model.to_documents(payload['data'], payload['translations'],
                                                 family_store.load_review(data_root)) if view else None
        if view and not legacy_v3:
            # The production format (STORY-040): only the reduced guest files; no data/tree*.json, no originals.
            static_snapshot.write(target, static_snapshot.build(documents, payload, config=config))
        else:
            write_payload(target, payload)
            if view:
                import legacy_v3 as legacy
                static_snapshot.write(target, legacy.build(documents, payload, config=config)[0])
            shutil.copytree(data_root / family_store.PHOTOS, target / 'photos', dirs_exist_ok=True)
    return data


class _Quiet(http.server.SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@contextlib.contextmanager
def serve(directory, port=0):
    handler = functools.partial(_Quiet, directory=str(directory))
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.ThreadingTCPServer(('127.0.0.1', port), handler) as server:
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f'http://127.0.0.1:{server.server_address[1]}/'
        finally:
            server.shutdown()


if __name__ == '__main__':
    with tempfile.TemporaryDirectory(prefix='e2e-site-') as site:
        build_site(site)
        with serve(site, int(os.environ.get('PORT', 8765))) as url:
            print(f'Синтетический сайт: {url}. Ctrl+C — остановить.')
            try:
                threading.Event().wait()
            except KeyboardInterrupt:
                pass
