"""Import a Firestore export into Data/Information (STORY-024): the four family-tree.{lang}.json become a copy of the base.

After the source-of-truth switch Firestore holds the family records and Data/Information is only an export for
backups and reading. The export itself is made in the platform repository (`npm run family:export`, Admin SDK) as a
bundle familyTree/firestore-bundle@1 with source.kind = firestore; this command checks it (sha256 of every
document, store schema, the person schema of every language) and writes the four files together:

    python3 scripts/import_firestore_bundle.py <bundle> [--root .] [--checkout] [--allow-emulator]

* Only while the source-of-truth flag says Firestore (before the switch Data/ is the source and is never replaced),
  and only an export of the flag's project (read_bundle(expected_project=...), shared with the site build).
* This is the only command that writes Data/Information past the lock; without --checkout the editor and
  family_store stay locked afterwards.
* The previous files go to Data/Backups/export/<time>/; the record of the import goes to
  Data/Project/firestore-export.json (bundle time, project, version and sha256 of every document, file sha256).
* --checkout opens a local change (data tasks, owner decision Q6): the record gets checkout: true, and while it
  names the flag's project family_store.local_writes_lock() is lifted — the local editor and family_store write
  Data/ again (the API is not involved). The change goes back with `export_firestore_bundle.py --restore` (the
  bundle carries the base versions) and `npm run family:sync`, which refuses it when the base changed meanwhile.
  The next import without --checkout closes the change and locks again. It refuses while a part of the local
  change (firestore_model.document_parts: one person's links, card, card overlay or Details, one marriage, open
  questions — whose sha256 from the current Data/ differs from the checked-out export, partsSha256 of the record)
  has another version in the new export, i.e. the change has not reached the base; edits of other people made
  meanwhile through the API do not matter, even in the shared tree and cards documents. An older record without
  partsSha256 falls back to whole documents (said in the refusal). A damaged import record also stops it.
  --discard-local drops local changes explicitly.
* There is no lock between processes: stop the local editor before an import.
The family review journal (Data/Project/family-tree-review.json) and photos are not touched.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_store
import firestore_model
from editor_validation import validate_document, validate_schema

ROOT = Path(__file__).resolve().parents[1]
RECORD_SCHEMA = 'familyTree/firestore-export@1'


def read_bundle(path, allow_emulator=False, expected_project=None, schema_root=ROOT):
    """A checked Firestore export. expected_project: the project of the source-of-truth flag, when switched.
    Raises SystemExit with the reason otherwise."""
    try:
        bundle = json.loads(Path(path).read_text())
    except (OSError, ValueError) as error:
        raise SystemExit(f'Nie można odczytać pakietu {path}: {error.__class__.__name__}.') from None
    store_schema = family_store.read_json(firestore_model.store_schema_path(schema_root))
    try:
        validate_schema(bundle, store_schema)
        firestore_model.validate_documents(bundle['documents'], store_schema)
    except ValueError as error:
        raise SystemExit(f'Pakiet nie przeszedł kontroli: {error}') from None
    source = bundle.get('source') or {}
    if source.get('kind') != 'firestore':
        raise SystemExit('To nie jest eksport bazy (source.kind = firestore, npm run family:export).')
    if source.get('emulator') is not False and not allow_emulator:
        raise SystemExit('Pakiet pochodzi z emulatora; do Data/ i na stronę trafia tylko eksport projektu w chmurze.')
    if expected_project is not None and source.get('project') != expected_project:
        raise SystemExit(f"Pakiet pochodzi z projektu {source.get('project')}, a źródłem prawdy jest {expected_project}.")
    return bundle


def source_project(root):
    """The project of the source-of-truth flag after the switch; None before it. SystemExit for a damaged flag."""
    if not family_store.firestore_is_source(root):
        return None
    try:
        flag = family_store.read_json(family_store.source_of_truth_path(root))
    except (OSError, ValueError):
        raise SystemExit('Flaga source-of-truth jest uszkodzona; sprawdź scripts/source_of_truth.py --status.') from None
    if not isinstance(flag, dict) or flag.get('source') != 'firestore' or not flag.get('project'):
        raise SystemExit('Flaga source-of-truth nie wskazuje projektu Firestore.')
    return flag['project']


def file_sha256(root, files):
    return {path.relative_to(root).as_posix(): hashlib.sha256(text.encode()).hexdigest() for path, text in files.items()}


def open_checkout(root):
    """The import record of an open local change, or None. A record that exists but cannot be read stops the
    import (it may hide an open change) unless the owner discards local changes explicitly."""
    path = family_store.firestore_export_path(root)
    if not path.exists():
        return None
    try:
        record = family_store.read_json(path)
    except (OSError, ValueError):
        record = None
    if not isinstance(record, dict) or not isinstance(record.get('documentsSha256', {}), dict):
        raise SystemExit(f'Zapis ostatniego importu {path} jest uszkodzony: nie wiadomo, czy lokalna zmiana wróciła '
                         'do bazy. Sprawdź Data/ lub świadomie odrzuć lokalne zmiany opcją --discard-local.')
    return record if record.get('checkout') is True else None


def local_change(root, record):
    """(granularity, {part or document: local sha256, None if absent locally}) of the open local change: what the
    current Data/ gives differently from the export it was checked out from. Empty when nothing was changed.

    granularity 'parts': the record holds partsSha256 (firestore_model.document_parts: one person's links, card,
    card overlay, Details, one marriage, open questions), so edits of other people in the shared tree and cards
    documents are told apart. 'documents': an older record without parts — whole documents are compared, which
    may refuse when somebody else in the same shared document was edited."""
    if not record:
        return 'parts', {}  # the open questions come from the review journal (Q8), so Data/Information is not enough
    import export_firestore_bundle
    try:
        local = export_firestore_bundle.build_bundle(root)[0]['documents']
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise SystemExit(f'Lokalna zmiana w Data/ nie daje poprawnych dokumentów ({error.__class__.__name__}: {error}); '
                         'popraw ją albo odrzuć opcją --discard-local.') from None
    if isinstance(record.get('partsSha256'), dict):
        granularity, base, mine = 'parts', record['partsSha256'], firestore_model.document_parts(local)
    else:
        granularity, base = 'documents', record.get('documentsSha256') or {}
        mine = {path: document['sha256'] for path, document in local.items()}
    change = {key: sha for key, sha in mine.items() if base.get(key) != sha}
    change.update({key: None for key in base if key not in mine})
    return granularity, change


def unreturned_change(root, documents):
    """Parts (or documents) of the open local change that the new export holds in another version."""
    granularity, change = local_change(root, open_checkout(root))
    if granularity == 'parts':
        current = firestore_model.document_parts(documents)
    else:
        current = {path: document['sha256'] for path, document in documents.items()}
    return granularity, sorted(key for key, sha in change.items() if current.get(key) != sha)


def information_files(root, documents, schema):
    """{path: text} of the four language files, checked to read back to the same records."""
    try:
        information = firestore_model.from_documents(documents)
        data, translations = firestore_model.records(documents)
    except (ValueError, KeyError, TypeError) as error:
        raise SystemExit(f'Pakiet nie odtwarza plików Data/Information: {error}') from None
    for lang, document in information.items():
        try:
            validate_document(document, schema)
        except ValueError as error:
            raise SystemExit(f'family-tree.{lang}.json z pakietu nie przechodzi schematu: {error}') from None
    if any(family_store.overlay_from_document(data, information[lang], lang) != translations[lang]
           for lang in family_store.TRANSLATED):  # what family_store will read back from the files
        raise SystemExit('Pakiet nie odtwarza plików Data/Information bez strat.')
    return {family_store.information_path(root, lang): family_store.dumps(document) for lang, document in information.items()}


def import_bundle(root, bundle_path, checkout=False, allow_emulator=False, discard_local=False, now=None):
    root = Path(root)
    project = source_project(root)
    if project is None:
        raise SystemExit('Źródłem prawdy jest Data/ (brak flagi source-of-truth): import nadpisałby dane źródłowe. '
                         'Import działa dopiero po przełączeniu na Firestore (scripts/source_of_truth.py).')
    bundle = read_bundle(bundle_path, allow_emulator, expected_project=project)
    documents = bundle['documents']
    files = information_files(root, documents, family_store.read_json(family_store.schema_path(root)))
    if not discard_local:
        granularity, unreturned = unreturned_change(root, documents)
        if unreturned:
            older = ('' if granularity == 'parts' else
                     ' Zapis importu jest starszy i nie ma wersji części (osób, małżeństw): porównano całe dokumenty, '
                     'więc odmowa może wynikać z cudzej zmiany w tym samym dokumencie.')
            raise SystemExit(f'Otwarta lokalna zmiana (--checkout) nie wróciła do bazy: {len(unreturned)} '
                             f'{"część" if granularity == "parts" else "dokument"}(ów) tej zmiany ma w eksporcie inną '
                             'wersję, import by ją nadpisał. Najpierw export_firestore_bundle.py --restore i '
                             'npm run family:sync, potem nowy eksport; albo świadomie odrzuć zmianę opcją '
                             f'--discard-local.{older}')
    now = now or datetime.now(timezone.utc)
    record = {
        'schema': RECORD_SCHEMA, 'importedAt': now.isoformat(timespec='seconds'), 'generatedAt': bundle['generatedAt'],
        'project': project, 'emulator': bundle['source'].get('emulator'), 'root': bundle['root'],
        'documentsVersion': firestore_model.documents_version(documents),
        'documentsSha256': {path: document['sha256'] for path, document in sorted(documents.items())},
        'informationSha256': file_sha256(root, files),
        'checkout': bool(checkout)}
    if checkout:
        record['partsSha256'] = firestore_model.document_parts(documents)
    files[family_store.firestore_export_path(root)] = family_store.dumps(record)
    backup = root / family_store.BACKUPS / 'export' / now.strftime('%Y%m%d-%H%M%S-%f')
    backup.mkdir(parents=True)
    for path in files:
        if path.exists():
            shutil.copy2(path, backup / path.name)
    family_store.atomic_write(files)  # all files or none
    return record, backup


def main(argv=None):
    parser = argparse.ArgumentParser(description='Import eksportu Firestore do Data/Information (po przełączeniu źródła prawdy).')
    parser.add_argument('bundle', type=Path)
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--checkout', action='store_true', help='otwórz lokalną zmianę danych (zadanie z danymi, Q6)')
    parser.add_argument('--allow-emulator', action='store_true', help='tylko testy: pakiet z emulatora')
    parser.add_argument('--discard-local', action='store_true',
                        help='odrzuć niezwróconą lokalną zmianę otwartą przez --checkout')
    args = parser.parse_args(argv)
    record, backup = import_bundle(args.root.resolve(), args.bundle, args.checkout, args.allow_emulator, args.discard_local)
    print(f"Zaimportowano eksport {record['generatedAt']} ({record['project']}), dokumentów: {len(record['documentsSha256'])}, "
          f"wersja {record['documentsVersion'][:12]}. Poprzednie pliki: {backup}")
    if record['checkout']:
        print('Lokalna zmiana otwarta: Data/ można edytować. Powrót: export_firestore_bundle.py --restore, '
              'npm run family:sync, potem nowy eksport i import bez --checkout.')
    else:
        print('Data/Information to kopia bazy; edycja tylko przez API (lokalny edytor po zalogowaniu).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
