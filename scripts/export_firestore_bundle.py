"""Export Data/ as a bundle of Firestore documents for `npm run family:sync` in the platform repository (STORY-011).

Reads Data/Information (four languages) and the open questions of Data/Project/family-tree-review.json through
family_store; never writes to Data/Information. The bundle goes outside Git (default
Data/Project/firestore-sync/bundle-<time>.json):
    {schema, generatedAt, root, sourceSha256: {file: sha256}, documents: {path: document}}

    python3 scripts/export_firestore_bundle.py [--root .] [--output Data/Project/firestore-sync/bundle.json]
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import re
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import family_store
import firestore_model
from editor_validation import validate_schema

ROOT = Path(__file__).resolve().parents[1]
SYNC_DIR = family_store.PROJECT / 'firestore-sync'


def source_files(root):
    files = [family_store.information_path(root, lang) for lang in family_store.LANGUAGES]
    return [path for path in [*files, family_store.review_path(root)] if path.exists()]


def source_sha256(root):
    """SHA-256 of the files a bundle is made from; a sync report is current only while they are unchanged."""
    root = Path(root)
    return {path.relative_to(root).as_posix(): hashlib.sha256(path.read_bytes()).hexdigest() for path in source_files(root)}


def build_bundle(root, generated_at=None, checkout=None):
    """Return (bundle, summary). Raises ValueError if the data do not fit the model or the store schema.

    checkout: the import record of a local change (import_firestore_bundle.py --checkout); the bundle then returns
    that change to Firestore (source.restore) and carries the base versions family:sync compares with the base."""
    root = Path(root)
    data = family_store.load_data(root)
    translations = family_store.load_translations(root, data)
    review = family_store.load_review(root) if family_store.review_path(root).exists() else {'issues': []}
    documents = firestore_model.to_documents(data, translations, review)
    schema = family_store.read_json(firestore_model.store_schema_path(ROOT))
    firestore_model.validate_documents(documents, schema)
    if firestore_model.from_documents(documents) != family_store.information_documents(data, translations):
        raise ValueError('Model Firestore nie odtwarza plików Data/Information.')
    bundle = {
        'schema': firestore_model.BUNDLE_SCHEMA,
        'generatedAt': generated_at or datetime.now(timezone.utc).isoformat(timespec='seconds'),
        'root': firestore_model.ROOT_PATH,
        'sourceSha256': source_sha256(root),
        'summary': firestore_model.summary(data, translations, review, documents),
        'documents': documents}
    if checkout:
        bundle['source'] = {'kind': 'data', 'project': checkout['project'], 'emulator': checkout.get('emulator') is not False,
                            'restore': True}
        bundle['base'] = {key: checkout[key] for key in ('project', 'generatedAt', 'documentsVersion', 'documentsSha256')}
    validate_schema(bundle, schema)
    return bundle, bundle['summary']


def changed_questions(checkout, documents):
    """Details documents whose open questions differ from the checked-out export (they come from the local review
    journal, Q8, so a restore carries them along). Empty for an older record without parts."""
    base = checkout.get('partsSha256')
    if not isinstance(base, dict):
        return []
    parts = firestore_model.document_parts(documents)
    return sorted(key for key, value in parts.items() if key.endswith('#issues') and base.get(key) != value)


def tracked_location(output):
    """Why `output` may end up in Git, or None. The bundle holds family data: it may go only to a path that
    no Git working tree tracks — outside any repository, or a path the repository ignores (Data/...)."""
    folder = Path(output).parent
    while not folder.exists():
        folder = folder.parent
    try:
        top = subprocess.run(['git', '-C', str(folder), 'rev-parse', '--show-toplevel'], capture_output=True, text=True)
    except FileNotFoundError:
        return 'Nie znaleziono git: nie można sprawdzić, czy ścieżka pakietu jest poza repozytorium.'
    if top.returncode != 0:
        return None  # not inside a Git working tree
    ignored = subprocess.run(['git', '-C', top.stdout.strip(), 'check-ignore', '-q', str(output)],
                             capture_output=True)
    if ignored.returncode == 0:
        return None
    return (f'Ścieżka {output} leży w repozytorium Git {top.stdout.strip()} i nie jest ignorowana. '
            'Pakiet z danymi rodziny zapisuj w Data/Project/firestore-sync/ albo poza repozytorium.')


def write_bundle(path, bundle):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(path.suffix + '.tmp')
    temp.write_text(json.dumps(bundle, ensure_ascii=False, indent=1, sort_keys=True) + '\n')
    temp.replace(path)


def print_summary(stats, output):
    docs = stats['documents']
    print(f'Пакет Firestore: {output}')
    print(f"Людей: {stats['people']}; браков: {stats['marriages']}; связей с родителями: {stats['parentLinks']}; "
          f"пар братьев/сестёр: {stats['siblingPairs']}; портретов: {stats['portraits']}")
    print('Заполненных полей: ' + ', '.join(f'{lang} {n}' for lang, n in stats['fieldsByLanguage'].items()))
    print('Переводов полей (устаревших): ' + ', '.join(
        f"{lang} {n} ({stats['staleTranslations'][lang]})" for lang, n in stats['translations'].items()))
    print(f"Открытых вопросов: {stats['openIssues']}; переводов вопросов: "
          + ', '.join(f'{lang} {n}' for lang, n in stats['issueTranslations'].items()))
    print(f"Документов: {docs['total']} (дерево {docs['tree']}; карточки "
          + ', '.join(f'{k} {v}' for k, v in docs['cards'].items()) + '; Details '
          + ', '.join(f'{k} {v}' for k, v in docs['details'].items()) + ')')
    print('Data/Information не изменён. Дальше: npm run family:sync -- --input <пакет> … (репозиторий platform).')


def main(argv=None):
    parser = argparse.ArgumentParser(description='Eksport Data/ do pakietu dokumentów Firestore (bez zapisu do Data/Information).')
    parser.add_argument('--root', type=Path, default=ROOT)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--restore', action='store_true',
                        help='po przełączeniu na Firestore: zwróć do bazy lokalną zmianę otwartą przez import --checkout')
    args = parser.parse_args(argv)
    root = args.root.resolve()
    switched = family_store.firestore_is_source(root)
    # An open local change of the flag's project (it lifts the lock only for that project, family_store).
    checkout = family_store.firestore_checkout(root) if switched and family_store.local_writes_lock(root) is None else None
    if switched and not args.restore:
        parser.error('Źródłem prawdy jest Firestore: pakiet z Data/ nadpisałby zmiany zapisane przez API. Aby zwrócić '
                     'lokalną zmianę (import_firestore_bundle.py --checkout), użyj --restore.')
    if args.restore and not checkout:
        parser.error('--restore wymaga przełączenia na Firestore i otwartej lokalnej zmiany (import_firestore_bundle.py --checkout).')
    sha = re.compile('^[0-9a-f]{64}$')
    if checkout and (not isinstance(checkout.get('documentsSha256'), dict)
                     or not all(isinstance(checkout.get(key), str) and checkout[key]
                                for key in ('project', 'generatedAt', 'documentsVersion'))
                     or not sha.match(checkout['documentsVersion'])
                     or not all(isinstance(k, str) and isinstance(v, str) and sha.match(v)
                                for k, v in checkout['documentsSha256'].items())):
        parser.error('Zapis lokalnej zmiany (Data/Project/firestore-export.json) jest niekompletny; '
                     'zaimportuj eksport ponownie z --checkout.')
    output = (args.output or root / SYNC_DIR / f"bundle-{datetime.now().strftime('%Y%m%d-%H%M%S')}.json").resolve()
    if (root / family_store.INFORMATION).resolve() in output.parents:
        parser.error('Pakiet nie może trafić do Data/Information.')
    problem = tracked_location(output)
    if problem:
        parser.error(problem)
    bundle, stats = build_bundle(root, checkout=checkout)
    issues = changed_questions(checkout, bundle['documents']) if checkout else []
    write_bundle(output, bundle)
    if issues:
        print(f'UWAGA: pakiet zmienia też otwarte pytania „Do wyjaśnienia” w {len(issues)} dokument(ach) Details: '
              'pytania pochodzą z Data/Project/family-tree-review.json (Q8), który różni się od bazy. Jeśli to nie jest '
              'zamierzona część zmiany, popraw dziennik przed npm run family:sync.')
    print_summary(stats, output)
    if checkout:
        print(f"Zwrot lokalnej zmiany do {checkout['project']}; baza z eksportu {checkout['generatedAt']} "
              f"(wersja {checkout['documentsVersion'][:12]}). family:sync odmówi, jeśli baza zmieniła się od tego czasu.")
    return 0


if __name__ == '__main__':
    sys.exit(main())
