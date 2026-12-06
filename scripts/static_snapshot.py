"""Guest snapshot v3 (STORY-021): the read views of the family tree as static files of the site.

The files are the views of scripts/view_model.py (contract familyTree/view@1) serialised the way the family API
sends them (compact JSON, no trailing newline), so the static source and the API source of the client return the
same bytes for the same data. All files lie under data/view/ except the portraits (a separate file per portrait,
named by the hash of its content):

    data/view/meta.json                      {schema, treeVersion, documentsVersion, updatedOn, isExample, family,
                                              presentation, credits, portraits}
    data/view/tree.json                      tree view: links, marriages, portrait flags, no texts about people
    data/view/people.{lang}.json             card fields of everybody in one language
    data/view/details/{lang}/{id}.json       Details of one person in one language (open questions inside)
    photos/thumb/<sha12>.jpg                 portrait thumbnail (scripts/photo_thumbs.py), sha12 = first 12 hex digits
                                             of its sha256
    photos/<file>                            original portraits (shared with the offline snapshot, not copied here)

meta.portraits maps a person ID to {thumb, original, width, height}; width and height are those of the thumbnail.
Open questions without a person (details/_tree_{lang}) are not part of the snapshot: the site shows questions only
inside the Details of a person, and the family API does not serve them either.
An optional data/view/config.json is the public web configuration of the family mode (STORY-027): the Firebase Web
app (apiKey, authDomain, projectId, appId, storageBucket: public identifiers, no secrets) and the address of the API.
The family publication makes it from Data/Project/platform-web.json (outside Git); its presence is announced by
meta.family.signIn, so a guest's browser asks for it only on a site that has the sign-in at all.
"""
import base64
import hashlib
from io import BytesIO
import json
from pathlib import Path

import family_store
import firestore_model
import view_model
from family_store import LANGUAGES

SNAPSHOT_SCHEMA = 'familyTree/guest-snapshot@1'
CONFIG_SCHEMA = 'familyTree/web-config@1'
VIEW_DIR = 'data/view'
THUMB_DIR = 'photos/thumb'
META = f'{VIEW_DIR}/meta.json'
CONFIG = f'{VIEW_DIR}/config.json'  # optional, written by the family publication (outside Git)
MAX_FILES = 5000
REPOSITORY = Path(__file__).resolve().parents[1]


def dumps(value):
    """The bytes of the family API: JSON.stringify of the view (no spaces, no escaping of non-ASCII text)."""
    return json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode()


def view_path(api_path):
    """API path of a view -> file of the snapshot."""
    prefix = view_model.API_PREFIX
    if api_path == f'{prefix}/tree':
        return f'{VIEW_DIR}/tree.json'
    if api_path.startswith(f'{prefix}/people?lang='):
        return f'{VIEW_DIR}/people.{api_path.rsplit("=", 1)[1]}.json'
    person, lang = api_path[len(prefix) + len('/people/'):].split('/details?lang=')
    return f'{VIEW_DIR}/details/{lang}/{person}.json'


def details_files(person_ids):
    return [f'{VIEW_DIR}/details/{lang}/{pid}.json' for lang in LANGUAGES for pid in person_ids]


def view_file_names(person_ids):
    return {f'{VIEW_DIR}/tree.json', *(f'{VIEW_DIR}/people.{lang}.json' for lang in LANGUAGES),
            *details_files(person_ids)}


def thumb_name(content):
    return f'{THUMB_DIR}/{hashlib.sha256(content).hexdigest()[:12]}.jpg'


def thumbnails(payload):
    """{person id: thumbnail bytes} of the offline payload: the same bytes as the portraits of the offline snapshot."""
    result = {}
    for pid, uri in payload['thumbnails'].items():
        prefix = 'data:image/jpeg;base64,'
        if not uri.startswith(prefix):
            raise ValueError('Miniatura portretu nie jest obrazem JPEG.')
        result[pid] = base64.b64decode(uri[len(prefix):])
    return result


def build(documents, payload, validate=True, schema=None, config=None):
    """(files {name: bytes}, originals {person id: 'photos/<file>'}) of the guest snapshot v3.

    documents: Firestore documents of the tree (to_documents or a checked export); payload: build_html.build_payload
    of the same records; config: the public web configuration (web_config) or None. The originals are not in `files`: build_readonly copies them to photos/ as before."""
    views = view_model.all_views(documents)
    if validate:
        schema = schema or globals()['schema'](REPOSITORY)
        for api_path, view in views.items():
            view_model.validate_view(view, schema)
    files = {view_path(api_path): dumps(view) for api_path, view in views.items()}
    tree = views[f'{view_model.API_PREFIX}/tree']
    portraits, originals = {}, {}
    from PIL import Image
    for pid, content in thumbnails(payload).items():
        original = next(p['photo'] for p in payload['data']['people'] if p['id'] == pid)
        name = thumb_name(content)
        with Image.open(BytesIO(content)) as image:
            width, height = image.size
        files[name] = content
        originals[pid] = original
        portraits[pid] = {'thumb': name, 'original': original, 'width': width, 'height': height}
    portraits = {pid: portraits[pid] for pid in tree['personOrder'] if pid in portraits}
    if set(portraits) != {pid for pid, person in tree['people'].items() if person['hasPortrait']}:
        raise ValueError('Portrety w miniaturach nie zgadzają się z drzewem.')
    meta = {'schema': SNAPSHOT_SCHEMA, 'treeVersion': tree['version'],
            'documentsVersion': firestore_model.documents_version(documents),
            'updatedOn': payload['updatedOn'], 'isExample': bool(payload['isExample']),
            'family': {'treeId': tree['treeId'], 'rootPersonId': tree['rootPersonId'],
                       'languages': list(tree['languages']), 'people': len(tree['personOrder']),
                       **({'signIn': True} if config else {})},
            'presentation': payload['presentation'], 'credits': payload['credits'], 'portraits': portraits}
    files[META] = dumps(meta)
    if config:
        files[CONFIG] = dumps(config)
    if len(files) > MAX_FILES:
        raise ValueError('Za dużo plików migawki.')
    return files, originals


def write(site, files):
    """Write the files under `site` (a new release folder, nothing exists there yet)."""
    site = Path(site)
    for name, content in files.items():
        path = site / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)


WEB_CONFIG = 'Data/Project/platform-web.json'
WEB_CONFIG_KEYS = ('apiKey', 'authDomain', 'projectId', 'appId')


def web_config(root):
    """Public web configuration of the family mode from Data/Project/platform-web.json, or None without the file.

    Only public identifiers are taken over (never an emulator address or anything else of the file): the config is
    published with the site. {schema, firebase: {...}, api: {baseUrl}}."""
    path = Path(root) / WEB_CONFIG
    if not path.is_file():
        return None
    source = json.loads(path.read_text())
    values = {key: source.get(key) for key in WEB_CONFIG_KEYS}
    if not all(isinstance(value, str) and value for value in values.values()):
        raise ValueError('Plik Data/Project/platform-web.json jest niepełny (apiKey, authDomain, projectId, appId).')
    base = source.get('apiBase')
    if not isinstance(base, str) or not base.startswith('https://') or base.count('/') != 2:
        raise ValueError('apiBase w Data/Project/platform-web.json musi być adresem https://<host> bez ścieżki.')
    bucket = source.get('storageBucket') or f"{values['projectId']}.firebasestorage.app"
    return {'schema': CONFIG_SCHEMA, 'firebase': {**values, 'storageBucket': bucket}, 'api': {'baseUrl': base}}


def schema(root):
    """The view schema is a code asset: a build root without its own copy (tests) uses the repository's."""
    path = view_model.schema_path(root)
    return family_store.read_json(path if path.is_file() else view_model.schema_path(REPOSITORY))
