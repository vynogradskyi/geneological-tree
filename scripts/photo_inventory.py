"""Inventory and transfer package of the assigned portraits for Cloud Storage (STORY-023).

    python3 scripts/photo_inventory.py [--root .] [--output Data/Project/photo-sync] [--check]

Reads Data/Information and Data/Photos (read only), verifies every assigned portrait and writes, outside Git:
    <output>/photo-manifest.json   familyTree/photo-manifest@1: for every person the original and thumbnail
                                   objects, SHA-256, sizes, content type, access class
    <output>/thumbs/<sha>-<spec>.jpg   the thumbnails (identical to those of the published site, scripts/photo_thumbs.py)
The platform repository command `npm run family:photos` uploads the objects and writes apps/familyTree/photos/{personId}.
Stops at the first missing, escaping or damaged file; prints counters only. --check builds the package in memory.
After a new portrait is assigned, run this again and then `npm run family:photos` (nothing is uploaded twice).
"""
import argparse
from datetime import datetime, timezone
from io import BytesIO
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from PIL import Image
import family_store
from editor_validation import validate_schema
from photo_thumbs import THUMB_SPEC, pillow_version, thumbnail_bytes

ROOT = Path(__file__).resolve().parents[1]
MANIFEST_SCHEMA = 'familyTree/photo-manifest@1'
DOCUMENT_SCHEMA = 'familyTree/photo@1'
ACCESS_CLASS = 'public-portrait'
OBJECT_ROOT = 'apps/familyTree/photos'
SCHEMA_NAME = 'family-tree-photo.schema.json'
PILLOW_FORMATS = {'image/png': 'PNG', 'image/jpeg': 'JPEG', 'image/webp': 'WEBP', 'image/gif': 'GIF'}
CONTENT_TYPES = {'.png': 'image/png', '.jpg': 'image/jpeg', '.jpeg': 'image/jpeg', '.webp': 'image/webp', '.gif': 'image/gif'}
DEFAULT_OUTPUT = Path(family_store.PROJECT) / 'photo-sync'


class InventoryError(ValueError):
    pass


def schema_path(root):
    return Path(root) / family_store.INFORMATION / SCHEMA_NAME


def sha256_bytes(content):
    return hashlib.sha256(content).hexdigest()


def source_version(item):
    """Deterministic version of the content of one portrait: changes only when the original or the thumbnail does."""
    canonical = json.dumps({'sourcePath': item['sourcePath'], 'original': item['original']['sha256'],
                            'thumb': item['thumb']['sha256'], 'spec': item['thumb']['spec']}, sort_keys=True)
    return sha256_bytes(canonical.encode())


def read_photo(root, person):
    """Bytes of the assigned portrait; only a regular file directly inside Data/Photos is accepted."""
    try:
        path = family_store.photo_file(root, person['photo'])
    except ValueError as error:
        raise InventoryError(f"{person['id']}: недопустимый путь к фото.") from error
    photos = (Path(root) / family_store.PHOTOS).resolve()
    if path.is_symlink() or not path.is_file() or path.resolve().parent != photos:
        raise InventoryError(f"{person['id']}: файл фото не существует или находится вне Data/Photos.")
    content_type = CONTENT_TYPES.get(path.suffix.lower())
    if not content_type:
        raise InventoryError(f"{person['id']}: неподдерживаемое расширение фото.")
    return path, path.read_bytes(), content_type


def build_inventory(root):
    """Return (manifest, {thumb file: bytes}). Raises InventoryError at the first problem; nothing is written."""
    root = Path(root)
    data = family_store.load_data(root)
    items, thumbs = [], {}
    originals, original_bytes = {}, 0
    for person in data['people']:
        if not person.get('photo'):
            continue
        path, content, content_type = read_photo(root, person)
        if not content:
            raise InventoryError(f"{person['id']}: пустой файл фото.")
        try:
            actual_format = Image.open(BytesIO(content)).format
        except Exception as error:
            raise InventoryError(f"{person['id']}: повреждённый файл фото ({type(error).__name__}).") from None
        if actual_format != PILLOW_FORMATS[content_type]:  # the object is stored with the type of the extension: they must agree
            raise InventoryError(f"{person['id']}: содержимое файла ({actual_format}) не соответствует расширению {path.suffix.lower()} ({content_type}).")
        try:
            jpeg, width, height = thumbnail_bytes(BytesIO(content))  # the same bytes that are hashed, no second read of the file
        except Exception as error:
            raise InventoryError(f"{person['id']}: повреждённый файл фото ({type(error).__name__}).") from None
        digest, thumb_digest = sha256_bytes(content), sha256_bytes(jpeg)
        base = f'{OBJECT_ROOT}/{digest}'
        thumb_file = f'thumbs/{digest}-{THUMB_SPEC}.jpg'
        item = {
            'personId': person['id'], 'photoId': path.stem, 'sourcePath': person['photo'],
            'original': {'object': f'{base}/original{path.suffix.lower()}', 'sha256': digest,
                         'size': len(content), 'contentType': content_type},
            'thumb': {'object': f'{base}/thumb-{THUMB_SPEC}.jpg', 'sha256': thumb_digest, 'size': len(jpeg),
                      'width': width, 'height': height, 'spec': THUMB_SPEC, 'file': thumb_file},
            'accessClass': ACCESS_CLASS}
        item['sourceVersion'] = source_version(item)
        items.append(item)
        if item['original']['object'] not in originals:   # by object name: the same bytes under two extensions are two objects
            originals[item['original']['object']] = True
            original_bytes += len(content)
        thumbs[thumb_file] = jpeg
    manifest = {
        'schema': MANIFEST_SCHEMA, 'generatedAt': datetime.now(timezone.utc).isoformat(timespec='seconds'), 'pillow': pillow_version(), 'thumbSpec': THUMB_SPEC,
        'summary': {'people': len(items), 'uniqueOriginals': len(originals), 'originalBytes': original_bytes,
                    'thumbBytes': sum(len(b) for b in thumbs.values())},
        'photos': items}
    validate_manifest(manifest)
    return manifest, thumbs


def validate_manifest(manifest):
    schema = family_store.read_json(schema_path(ROOT))
    validate_schema(manifest, schema, {'$ref': '#/$defs/manifest'}, 'manifest')
    ids = [item['personId'] for item in manifest['photos']]
    if len(set(ids)) != len(ids):
        raise InventoryError('Повторяющийся personId в манифесте.')
    for item in manifest['photos']:
        if item['original']['object'].split('/')[3] != item['original']['sha256']:
            raise InventoryError(f"{item['personId']}: объект оригинала не соответствует SHA-256.")
        if item['thumb']['object'].split('/')[3] != item['original']['sha256']:
            raise InventoryError(f"{item['personId']}: объект миниатюры не соответствует SHA-256 оригинала.")


def write_package(manifest, thumbs, output):
    """Write the thumbnails, then the manifest atomically; the package outside Git is the only thing created."""
    output = Path(output)
    for name, content in thumbs.items():
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)
    output.mkdir(parents=True, exist_ok=True)
    handle, temp = tempfile.mkstemp(dir=output, prefix='.manifest-')
    with os.fdopen(handle, 'w') as stream:
        stream.write(family_store.dumps(manifest))
    os.replace(temp, output / 'photo-manifest.json')


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--root', default=str(ROOT), help='Project root with Data/ (default: this repository).')
    parser.add_argument('--output', help=f'Package folder (default: <root>/{DEFAULT_OUTPUT}); keep it outside Git.')
    parser.add_argument('--check', action='store_true', help='Build and verify only, write nothing.')
    args = parser.parse_args(argv)
    root = Path(args.root)
    try:
        manifest, thumbs = build_inventory(root)
        if not args.check:
            write_package(manifest, thumbs, Path(args.output) if args.output else root / DEFAULT_OUTPUT)
    except (InventoryError, OSError, ValueError) as error:
        print(f'Stop: {error}', file=sys.stderr)
        return 1
    s = manifest['summary']
    print(f"photos: {s['people']}, unique originals: {s['uniqueOriginals']}, originals {s['originalBytes']} B, "
          f"thumbnails {s['thumbBytes']} B, spec {manifest['thumbSpec']}, Pillow {manifest['pillow']}"
          + (' (check only, nothing written)' if args.check else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
