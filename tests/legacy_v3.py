"""The guest snapshot v3 as the site published it before STORY-040 (tests only).

The production builder (scripts/static_snapshot.py) writes the reduced snapshot v4 now. The CI of the hosted site still has to
accept a live manifest of version 3 (code ships before the data, TC-STORY-040-12), so the tests keep a writer of the old
format: the views of the family API (contract familyTree/view@1) as they are, Details of every person and the original
portraits included. It is a copy of the old build() and is never used by a publication.
"""
from io import BytesIO
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import firestore_model
import static_snapshot as snapshot
import view_model

SNAPSHOT_SCHEMA = 'familyTree/guest-snapshot@1'


def view_path(api_path):
    prefix = view_model.API_PREFIX
    if api_path == f'{prefix}/tree':
        return f'{snapshot.VIEW_DIR}/tree.json'
    if api_path.startswith(f'{prefix}/people?lang='):
        return f'{snapshot.VIEW_DIR}/people.{api_path.rsplit("=", 1)[1]}.json'
    person, lang = api_path[len(prefix) + len('/people/'):].split('/details?lang=')
    return f'{snapshot.VIEW_DIR}/details/{lang}/{person}.json'


def build(documents, payload, schema=None, config=None):
    """(files {name: bytes}, originals {person id: 'photos/<file>'}) of the guest snapshot v3."""
    from PIL import Image
    views = view_model.all_views(documents)
    schema = schema or snapshot.schema(ROOT)
    for view in views.values():
        view_model.validate_view(view, schema)
    files = {view_path(api_path): snapshot.dumps(view) for api_path, view in views.items()}
    tree = views[f'{view_model.API_PREFIX}/tree']
    portraits, originals = {}, {}
    for pid, content in snapshot.thumbnails(payload).items():
        original = next(p['photo'] for p in payload['data']['people'] if p['id'] == pid)
        name = snapshot.thumb_name(content)
        with Image.open(BytesIO(content)) as image:
            width, height = image.size
        files[name] = content
        originals[pid] = original
        portraits[pid] = {'thumb': name, 'original': original, 'width': width, 'height': height}
    portraits = {pid: portraits[pid] for pid in tree['personOrder'] if pid in portraits}
    meta = {'schema': SNAPSHOT_SCHEMA, 'treeVersion': tree['version'],
            'documentsVersion': firestore_model.documents_version(documents),
            'updatedOn': payload['updatedOn'], 'isExample': bool(payload['isExample']),
            'family': {'treeId': tree['treeId'], 'rootPersonId': tree['rootPersonId'],
                       'languages': list(tree['languages']), 'people': len(tree['personOrder']),
                       **({'signIn': True} if config else {})},
            'presentation': payload['presentation'], 'credits': payload['credits'], 'portraits': portraits}
    files[snapshot.META] = snapshot.dumps(meta)
    if config:
        files[snapshot.CONFIG] = snapshot.dumps(config)
    return files, originals
