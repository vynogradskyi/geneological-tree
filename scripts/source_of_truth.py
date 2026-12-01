"""Source-of-truth flag of the local records (STORY-011). Never switched automatically.

After a verified Firestore migration the owner records the switch; from then on the local editor and
family_store.save_information refuse to write Data/Information; the editor saves through the platform API after a Google
sign-in (STORY-024), or Data/ is edited through import_firestore_bundle.py --checkout.

    python3 scripts/source_of_truth.py --status
    python3 scripts/source_of_truth.py --switch --project vynogradskyi-platform --report <verify report>

The flag is Data/Project/source-of-truth.json (outside Git). Deleting it returns writes to Data/.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
import export_firestore_bundle
import family_store
import firestore_model

ROOT = Path(__file__).resolve().parents[1]
PRODUCTION_PROJECT = 'vynogradskyi-platform'  # the switch is a production decision; test projects never switch


def check_report(root, project, report):
    """The switch needs a successful `npm run family:sync -- --verify` of the same project and the current Data/."""
    if project != PRODUCTION_PROJECT:
        raise SystemExit(f'Переключение источника истины — только для production-проекта {PRODUCTION_PROJECT}.')
    if not report.is_file():
        raise SystemExit(f'Нет отчёта сверки: {report}. Сначала выполните npm run family:sync -- --verify.')
    try:
        result = json.loads(report.read_text())
    except ValueError:
        raise SystemExit(f'Отчёт сверки повреждён: {report}.') from None
    if not isinstance(result, dict) or result.get('mode') != 'verify':
        raise SystemExit('Нужен отчёт режима --verify (не plan и не apply).')
    verification = result.get('verification')
    if not isinstance(verification, dict) or result.get('ok') is not True or any(verification.get(key) for key in ('missing', 'extra', 'fields')) \
            or not isinstance(verification.get('fields'), list):
        raise SystemExit('Сверка в отчёте не пройдена: есть расхождения или нет результата.')
    if result.get('emulator') is not False:
        raise SystemExit('Отчёт сделан на эмуляторе; переключение — только по облачному проекту.')
    if result.get('project') != project:
        raise SystemExit(f"Отчёт относится к проекту {result.get('project')}, а не к {project}.")
    if result.get('root') != firestore_model.ROOT_PATH:
        raise SystemExit(f'Отчёт относится к другому пути, ожидается {firestore_model.ROOT_PATH}.')
    if result.get('sourceSha256') != export_firestore_bundle.source_sha256(root):
        raise SystemExit('Отчёт устарел: Data/Information или журнал вопросов изменились после экспорта пакета. '
                         'Экспортируйте пакет заново, выполните --apply и --verify.')


def switch(root, project, report, now=None):
    path = family_store.source_of_truth_path(root)
    if path.exists():
        raise SystemExit(f'Флаг уже существует: {path}. Проверьте --status; повторно не переключаю.')
    report = Path(report)
    check_report(root, project, report)
    flag = {'source': 'firestore', 'project': project, 'path': firestore_model.ROOT_PATH,
            'switchedAt': now or datetime.now(timezone.utc).isoformat(timespec='seconds'),
            'report': str(report.resolve())}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(family_store.dumps(flag))
    return flag


def main(argv=None):
    parser = argparse.ArgumentParser(description='Флаг источника истины семейных сведений (Data/ или Firestore).')
    parser.add_argument('--root', type=Path, default=ROOT)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--status', action='store_true')
    mode.add_argument('--switch', action='store_true', help='записать флаг «источник истины — Firestore»')
    parser.add_argument('--project', help='Firebase-проект, в который выполнен перенос')
    parser.add_argument('--report', type=Path, help='JSON-отчёт успешной сверки (--verify)')
    args = parser.parse_args(argv)
    path = family_store.source_of_truth_path(args.root)
    if args.switch:
        if not args.project or not args.report:
            parser.error('--switch требует --project и --report.')
        flag = switch(args.root, args.project, args.report)
        print(f"Источник истины: Firestore ({flag['project']}, {flag['path']}). Редактор сохраняет "
              f'правки только через API после входа (Data/Project/platform-web.json, FAMILY_TREE_WRITE_ENABLED). Флаг: {path}')
        return 0
    lock = family_store.local_writes_lock(args.root)
    checkout = family_store.firestore_checkout(args.root) if family_store.firestore_is_source(args.root) else None
    if checkout and not lock:
        print(f"Источник истины: Firestore ({checkout['project']}); открыта локальная правка с выгрузки "
              f"{checkout['generatedAt']} (import_firestore_bundle.py --checkout). Data/ можно править; вернуть — "
              'export_firestore_bundle.py --restore и npm run family:sync, затем импорт свежей выгрузки без --checkout.')
    elif not lock:
        print('Источник истины: Data/ (локальные файлы). Редактор сохраняет правки.')
    else:
        print(f"Источник истины: {lock.get('source')} ({lock.get('project')}, {lock.get('path')}), с {lock.get('switchedAt')}. "
              f'Data/ только для чтения; редактор сохраняет через API после входа (без конфига или при выключенной записи — только чтение). '
              f'Флаг: {path} (удаление флага вернёт запись в Data/).')
    return 0


if __name__ == '__main__':
    sys.exit(main())
