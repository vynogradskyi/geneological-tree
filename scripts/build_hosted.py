"""Combine repository code with verified data/media already on Firebase Hosting.

CI never needs family records in Git, secrets, or Actions artifacts. A missing or
inconsistent hosted snapshot fails the build before a new release is deployed.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
from urllib.parse import quote, urlsplit
from urllib.request import Request, urlopen

from concurrent.futures import ThreadPoolExecutor

import family_store
import static_snapshot
import view_model
from readonly_assets import DATA_FILE, MANIFEST, prepare_viewer
from tree_json import JSON_FILES, read_json_payload

ROOT = Path(__file__).resolve().parents[1]
PHOTO_PATH = re.compile(r'photos/[A-Za-z0-9_.-]+\.(?:png|jpg|jpeg|webp|gif)', re.I)
THUMB_PATH = re.compile(r'photos/thumb/[0-9a-f]{12}\.jpg')
VIEW_PATH = re.compile(r'data/view/(?:meta|tree|config|people\.(?:pl|ru|en|uk))\.json'
                       r'|data/view/details/(?:pl|ru|en|uk)/person_[0-9]{4,}\.json')
GUEST_PATH = re.compile(r'data/view/(?:meta|tree|config|people\.(?:pl|ru|en|uk))\.json')  # version 4: no Details, no tree*.json
MAX_FILES = {2: 2000, 3: static_snapshot.MAX_FILES, 4: static_snapshot.MAX_FILES}
# 2: offline snapshot and data/tree*.json; 3: the same plus the guest snapshot v3 data/view with Details (what the live site
# had before STORY-040: the new code must build with it, so code can ship before the data); 4: the reduced guest snapshot
# (contract familyTree/guest-snapshot@2): web/family-data.js, data/view/{meta,tree,people.*,config}.json, photos/thumb/*.
SUPPORTED = (2, 3, 4)
ROBOTS_TXT = 'User-agent: *\nDisallow: /\n'  # STORY-046: honest crawlers only; this is not a privacy lock


def download(url):
    with urlopen(Request(url, headers={'Cache-Control': 'no-cache'}), timeout=60) as response:
        if urlsplit(response.url).netloc != urlsplit(url).netloc:
            raise ValueError('Unexpected redirect from Hosting')
        content = response.read(30 * 1024 * 1024 + 1)
        if len(content) > 30 * 1024 * 1024:
            raise ValueError('Hosted file exceeds 30 MB')
        return content


def build_hosted(source, output, root=ROOT, fetch=download):
    root, output = Path(root).resolve(), Path(output).resolve()
    if not output.is_relative_to(root / 'output') or output == root / 'output':
        raise ValueError('Build output must be a subdirectory of output/')
    origin = urlsplit(source)
    if origin.scheme != 'https' or origin.username or origin.password or origin.query or origin.fragment or origin.path not in ('', '/'):
        raise ValueError('Source must be an HTTPS site origin')
    source = source.rstrip('/')
    manifest_bytes = fetch(source + '/' + MANIFEST)
    manifest = json.loads(manifest_bytes)
    files = manifest.get('files', {})
    version = manifest.get('version')
    if version not in SUPPORTED or not isinstance(files, dict) or DATA_FILE not in files:
        raise ValueError('No supported hosted family snapshot. Bootstrap from local data first.')
    if len(files) > MAX_FILES[version]:
        raise ValueError('Too many hosted files')
    for name, digest in files.items():
        if version == 4:
            if name != DATA_FILE and not GUEST_PATH.fullmatch(name) and not THUMB_PATH.fullmatch(name):
                raise ValueError('Unexpected path in hosted data manifest')
        else:
            allowed = (PHOTO_PATH.fullmatch(name) or version == 3 and (VIEW_PATH.fullmatch(name) or THUMB_PATH.fullmatch(name)))
            if name != DATA_FILE and name not in JSON_FILES and not allowed:
                raise ValueError('Unexpected path in hosted data manifest')
        if not isinstance(digest, str) or not re.fullmatch('[0-9a-f]{64}', digest):
            raise ValueError('Invalid hosted SHA-256')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='.viewer-', dir=output.parent) as temp:
        site = Path(temp) / 'site'
        prepare_viewer(root, site)
        (site / 'robots.txt').write_text(ROBOTS_TXT)  # STORY-046: the hosted site only; the ZIP / file:// package gets just the meta tag of index.html
        def get(item):
            name, digest = item
            content = fetch(source + '/' + quote(name) + '?sha256=' + digest)
            if hashlib.sha256(content).hexdigest() != digest:
                raise ValueError('Hosted file checksum mismatch; deployment stopped')
            return name, content

        with ThreadPoolExecutor(max_workers=8) as pool:
            for name, content in pool.map(get, files.items()):
                destination = site / name
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(content)
        if version == 4:
            people, thumbs = verify_guest_snapshot(site, files)
            (site / MANIFEST).write_bytes(manifest_bytes)
            if output.exists():
                if output.is_symlink():
                    raise ValueError('Output must not be a symlink')
                shutil.rmtree(output)
            shutil.move(str(site), output)
            return people, thumbs
        snapshot = (site / DATA_FILE).read_text()
        prefix, suffix = 'window.GENEALOGY = ', ';\n'
        if not snapshot.startswith(prefix) or not snapshot.endswith(suffix):
            raise ValueError('Invalid hosted snapshot format')
        payload = json.loads(snapshot[len(prefix):-len(suffix)])
        if payload.get('isExample') or not payload['data']['people']:
            raise ValueError('Refusing to replace the real site with an example')
        photos = {p['photo'] for p in payload['data']['people'] if p.get('photo')}
        expected = {DATA_FILE, *JSON_FILES, *photos}
        if version == 3:
            expected |= verify_view_snapshot(site, root, payload, photos, files)
        if set(files) != expected:
            raise ValueError('Hosted manifest does not match the family snapshot')
        if set(payload['nodes']) != {p['id'] for p in payload['data']['people']}:
            raise ValueError('Hosted layout does not match people')
        json_payload = read_json_payload(site)
        if json_payload['data'] != payload['data'] or json_payload['nodes'] != payload['nodes']:
            raise ValueError('JSON snapshot does not match offline snapshot')
        for lang, localized in json_payload['translations'].items():
            if localized.get('language') != lang:
                raise ValueError('Wrong translation language')
        (site / MANIFEST).write_bytes(manifest_bytes)
        if output.exists():
            if output.is_symlink():
                raise ValueError('Output must not be a symlink')
            shutil.rmtree(output)
        shutil.move(str(site), output)
    return len(payload['data']['people']), len(photos)


def jpeg_size(content):
    """(width, height) of a baseline or progressive JPEG, read from its header (no imaging library in CI)."""
    if content[:2] != b'\xff\xd8':
        raise ValueError('Guest snapshot thumbnail is not a JPEG')
    i = 2
    while i + 9 < len(content):
        if content[i] != 0xFF:
            i += 1
            continue
        marker = content[i + 1]
        if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7 or marker == 0xFF:
            i += 1 if marker == 0xFF else 2
            continue
        length = int.from_bytes(content[i + 2:i + 4], 'big')
        if 0xC0 <= marker <= 0xCF and marker not in (0xC4, 0xC8, 0xCC):
            return int.from_bytes(content[i + 7:i + 9], 'big'), int.from_bytes(content[i + 5:i + 7], 'big')
        i += 2 + length
    raise ValueError('Guest snapshot thumbnail has no size')


HEX64 = re.compile('[0-9a-f]{64}')
LEGACY_SNAPSHOT_SCHEMA = 'familyTree/guest-snapshot@1'  # version 3 manifests


def verify_guest_snapshot(site, files):
    """The reduced guest snapshot v4 of a downloaded site: the allow-list of every file (scripts/static_snapshot.py), the exact
    file set of the manifest, the offline file equal to the views, the people, the portraits and the versions agreeing.
    Returns (number of people, number of portraits). Raises ValueError (GuestSnapshotError is one)."""
    data = {name: (site / name).read_bytes() for name in files}
    meta = static_snapshot.verify_files(data)  # also: the file set equals the manifest, the config, one name per thumbnail
    tree = json.loads(data[f'{static_snapshot.VIEW_DIR}/tree.json'])
    people = tree['personOrder']
    if not people or len(set(people)) != len(people) or set(tree['people']) != set(people) or tree['rootPersonId'] not in people:
        raise ValueError('Guest snapshot tree does not list its people consistently')
    if meta['isExample']:
        raise ValueError('Refusing to replace the real site with an example')
    if meta['treeVersion'] != tree['version'] or meta['family']['people'] != len(people) or meta['family']['languages'] != tree['languages'] \
            or (meta['family']['treeId'], meta['family']['rootPersonId']) != (tree['treeId'], tree['rootPersonId']):
        raise ValueError('Guest snapshot meta does not match the tree')
    versions = [meta['treeVersion'], meta['documentsVersion']]
    for lang in family_store.LANGUAGES:
        cards = json.loads(data[f'{static_snapshot.VIEW_DIR}/people.{lang}.json'])
        if cards['language'] != lang or set(cards['people']) != set(people) or cards['treeId'] != tree['treeId']:
            raise ValueError('Guest snapshot cards do not match the people')
        versions.append(cards['version'])
    if not all(isinstance(v, str) and HEX64.fullmatch(v) for v in versions):
        raise ValueError('Guest snapshot versions are inconsistent')
    portraits = meta['portraits']
    if set(portraits) != {pid for pid, person in tree['people'].items() if person['hasPortrait']}:
        raise ValueError('Guest snapshot portraits do not match the people')
    for portrait in portraits.values():
        content = data[portrait['thumb']]
        if portrait['thumb'] != static_snapshot.thumb_name(content):
            raise ValueError('Guest snapshot thumbnail name does not match its content')
        if (portrait['width'], portrait['height']) != jpeg_size(content):
            raise ValueError('Guest snapshot thumbnail size does not match meta')
    return len(people), len(portraits)


def legacy_view_names(person_ids):
    """The data/view files of a guest snapshot v3: tree, cards and Details of every person in every language."""
    view = static_snapshot.VIEW_DIR
    return {f'{view}/tree.json', *(f'{view}/people.{lang}.json' for lang in family_store.LANGUAGES),
            *(f'{view}/details/{lang}/{pid}.json' for lang in family_store.LANGUAGES for pid in person_ids)}


def verify_view_snapshot(site, root, payload, photos, files):
    """The guest snapshot v3 (data/view) of a downloaded site against the offline snapshot of the same manifest.
    Returns the names of its files. Raises ValueError when something does not fit together."""
    schema = static_snapshot.schema(root)
    if static_snapshot.META not in files or f'{static_snapshot.VIEW_DIR}/tree.json' not in files:
        raise ValueError('Guest snapshot file is missing from the manifest')
    meta = json.loads((site / static_snapshot.META).read_text())
    if meta.get('schema') != LEGACY_SNAPSHOT_SCHEMA:
        raise ValueError('Unsupported guest snapshot')
    view = lambda name: json.loads((site / name).read_text())
    tree = view(f'{static_snapshot.VIEW_DIR}/tree.json')
    people = [p['id'] for p in payload['data']['people']]
    if tree.get('kind') != 'tree' or tree['personOrder'] != people or tree['rootPersonId'] != payload['data']['rootPersonId']:
        raise ValueError('Guest snapshot does not match the offline snapshot (people)')
    if meta['treeVersion'] != tree['version'] or meta['isExample'] or meta['family']['people'] != len(people):
        raise ValueError('Guest snapshot meta does not match the tree')
    names = legacy_view_names(people)
    names |= {static_snapshot.META}
    if static_snapshot.CONFIG in files:
        names.add(static_snapshot.CONFIG)
    portraits = meta['portraits']
    if set(portraits) != {p['id'] for p in payload['data']['people'] if p.get('photo')} \
            or {pid for pid, person in tree['people'].items() if person['hasPortrait']} != set(portraits):
        raise ValueError('Guest snapshot portraits do not match the people')
    for pid, portrait in portraits.items():
        person = next(p for p in payload['data']['people'] if p['id'] == pid)
        if portrait['original'] != person['photo'] or not THUMB_PATH.fullmatch(portrait['thumb']):
            raise ValueError('Guest snapshot portrait does not match the person')
        if portrait['thumb'] not in files or portrait['original'] not in photos:
            raise ValueError('Guest snapshot portrait is missing from the manifest')
        content = (site / portrait['thumb']).read_bytes()
        if portrait['thumb'] != static_snapshot.thumb_name(content):
            raise ValueError('Guest snapshot thumbnail name does not match its content')
        if (portrait.get('width'), portrait.get('height')) != jpeg_size(content):
            raise ValueError('Guest snapshot thumbnail size does not match meta')
        names.add(portrait['thumb'])
    for name in sorted(names - {static_snapshot.META, static_snapshot.CONFIG}):
        if name not in files:
            raise ValueError('Guest snapshot file is missing from the manifest')
        if name.startswith(static_snapshot.VIEW_DIR):
            view_model.validate_view(view(name), schema)
    versions = [meta['treeVersion'], meta['documentsVersion']]
    for lang in family_store.LANGUAGES:
        cards = view(f'{static_snapshot.VIEW_DIR}/people.{lang}.json')
        if cards['language'] != lang or set(cards['people']) != set(people) or len(cards['people']) != len(people) or cards['treeId'] != tree['treeId']:
            raise ValueError('Guest snapshot cards do not match the people')
        versions.append(cards['version'])
        for pid in people:
            details = view(f'{static_snapshot.VIEW_DIR}/details/{lang}/{pid}.json')
            if (details['personId'], details['language'], details['treeId']) != (pid, lang, tree['treeId']):
                raise ValueError('Guest snapshot Details do not match their file')
            versions.append(details['version'])
    if not all(isinstance(v, str) and HEX64.fullmatch(v) for v in versions) or meta['family']['languages'] != tree['languages']:
        raise ValueError('Guest snapshot versions are inconsistent')
    if static_snapshot.CONFIG in files:
        config = view(static_snapshot.CONFIG)
        if not isinstance(config, dict) or len((site / static_snapshot.CONFIG).read_bytes()) > 20_000:
            raise ValueError('Guest snapshot config.json must be a small JSON object')
        firebase, api = config.get('firebase'), config.get('api')
        if (config.get('schema') != static_snapshot.CONFIG_SCHEMA or set(config) != {'schema', 'firebase', 'api'}
                or not isinstance(firebase, dict) or set(firebase) != {'apiKey', 'authDomain', 'projectId', 'appId', 'storageBucket'}
                or not all(isinstance(value, str) and value for value in firebase.values())
                or not isinstance(api, dict) or set(api) != {'baseUrl'}
                or not isinstance(api['baseUrl'], str) or not api['baseUrl'].startswith('https://') or api['baseUrl'].count('/') != 2):
            raise ValueError('Guest snapshot config.json is not the public web configuration (familyTree/web-config@1)')
    if bool(meta['family'].get('signIn')) != (static_snapshot.CONFIG in files):
        raise ValueError('meta.family.signIn and config.json do not agree')
    return names


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True)
    parser.add_argument('--output', default=str(ROOT / 'output/firebase/site'))
    args = parser.parse_args()
    people, photos = build_hosted(args.source, args.output)
    print(f'Read-only build verified: {people} people, {photos} photos. No family data added to Git.')
