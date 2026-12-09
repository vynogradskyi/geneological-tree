# Деплой

Актуализировано: 01.12.2026. Сайт дерева — публичный просмотр только для чтения; общий backend platform существует отдельно.
Клиентский вход «Jestem z rodziny», браузерный редактор, черновики в IndexedDB, ZIP-экспорт и ручная расстановка карточек удалены 27.11.2026 по решению владельца. Правки делаются только локальным редактором (`Uruchom edytor.command`), который пишет в `Data/`. Новая мобильная версия, раскладка семейных ветвей и PL/RU/EN доступны на обоих адресах сайта.

Краткий статус — в [sdlc.md](sdlc.md), постоянные ограничения — в [rules.md](rules.md).

Актуальная [инструкция интеграции с platform](firebase-backend-plan.md) учитывает общий Google-вход, ACL, уже выпущенные Firestore Rules и первого admin. Это не отчёт об интеграции дерева: его данные, текущий Spark Hosting и CI сохраняют существующий процесс до отдельного переключения.

Перенос сведений дерева в Firestore (STORY-011) и запись через API (STORY-024) входят в EPIC-004; фото вынесены в STORY-023. Код обеих стори закоммичен, но ни перенос, ни выпуск backend ещё не выполнялись. Всё ниже владелец делает вручную по порядку. До шага 5 источник истины — `Data/`, публикация и редактор работают как прежде.

## Выпуск записи и переключение источника истины (EPIC-004, выполняет владелец)

Единый порядок для STORY-022, STORY-011 (этапы C/D) и STORY-024 (этап D). Каждый шаг начинается только после успешной проверки предыдущего. Откат шага возвращает систему в состояние до него. Команды platform выполняются в `../platform` (Node 24; для эмуляторов — Java 21: `PATH=/opt/homebrew/opt/openjdk@21/bin:$PATH`), команды дерева — в корне этого репозитория.

Где лежат материалы:
- Семейные пакеты, выгрузки и отчёты — только вне Git: `Data/Project/firestore-sync/`, `Data/Backups/`, `output/`, `../platform/backups/`. Значения из них не печатать и не копировать в документы.
- `<api>` — адрес сервиса `platform-api` (`https://platform-api-….run.app`).
- `<id-token>` — ID-токен Google-аккаунта с нужной ролью. Нигде не сохраняется.
- Сборка снимка и публикация (`publish_family.py`) запускаются через `.venv/bin/python`: нужен Pillow для миниатюр. Остальные скрипты дерева работают и с системным `python3`.
- Область сверки `Data/` (её же проверяет `--switch`) — пять исходных файлов пакета: `Data/Information/family-tree.{pl,ru,en,uk}.json` и журнал вопросов `Data/Project/family-tree-review.json`. Их SHA-256 печатает команда:
  ```sh
  python3 -c "import sys, json; sys.path.insert(0, 'scripts'); import export_firestore_bundle as e; print(json.dumps(e.source_sha256('.'), indent=1))"
  ```
  Остальное в `Data/Project/` (например, пакеты в `firestore-sync/`) в эту область не входит и при шагах 4–5 меняется.

### Шаг 0. Подготовка

1. Остановить локальный редактор.
2. Сделать резервную копию `Data/` целиком (вне Git) и сохранить SHA-256 области сверки (команда выше).
3. Сохранить экспорт базы `vynogradskyi-platform`: `gcloud firestore export gs://<bucket> --project vynogradskyi-platform`.
4. Сохранить live-манифест Hosting (как в разделе «Проверка результата и откат»).
5. До шага 5 файлы области сверки не править: `--switch` принимает только отчёт сверки по текущим файлам.

Проверка: копии читаются, суммы записаны.

### Шаг 1. Push platform

1. Правка аудита этапа D коммитится на `codex/family-tree-write-api` и переносится fast-forward в `codex/platform-foundation`, как в прошлых этапах. Коммит — `fix: audit changedFields treats absent as null (STORY-024 stage D)`. Свои незакоммиченные файлы владелец коммитит отдельно, по своему решению.
2. Проверить, что ветка содержит все коммиты EPIC-004 — STORY-022 (`fadc0d8`), STORY-024 этап B (`854d39c`) и этап D:
   ```sh
   git checkout codex/platform-foundation
   git branch --contains <коммит этапа D>          # должна быть codex/platform-foundation
   git log --oneline origin/codex/platform-foundation..codex/platform-foundation   # что уйдёт в push
   ```
3. Прогнать проверки:
   ```sh
   npm run check && npm run api:build && npm run api:test
   npm run test:rules && npm run test:family-sync && npm run test:family-tree-api
   ```
4. Отправить ветку: `git push origin codex/platform-foundation`.

Проверка: `git log origin/codex/platform-foundation..codex/platform-foundation` пуст; в GitHub Actions platform workflow проверок зелёный. CI platform ничего не выпускает.

Откат: не нужен, это только код. Ошибочный коммит исправляется новым коммитом (`git revert`).

### Шаг 2. Firestore Rules platform

1. Сохранить текущий ruleset: Console → Firestore → Rules → история, ID и текст — в `../platform/backups/`.
2. Выпустить: `npx firebase deploy --only firestore:rules --project vynogradskyi-platform`. Подробности — в `platform/docs/deploy.md`.

Проверка:
- в Console активен новый ruleset с правилом `apps/familyTree/trees/{treeId}/{document=**}`: чтение для `familyTree` viewer/editor и admin, любая клиентская запись запрещена;
- для `apps/familyTree/audit` правила нет, то есть доступ закрыт;
- прежние пути (`access`, `apps/*/documents`) не изменились.

Rules не действуют на Admin SDK, через который работают API и CLI.

Откат: снова выпустить сохранённый ruleset.

### Шаг 3. Cloud Run `platform-api`: чтение для семьи (STORY-022)

**3a. Замер TC-STORY-022-05/06 на временном сервисе.** Production-сервис при замере не трогается. Порядок — из шапки `../platform/scripts/family-tree-staging.ts`:
1. `npm run family:staging -- --load --project vynogradskyi-platform` — синтетика в `trees/staging`.
2. `gcloud run deploy platform-api-staging --source api --region europe-west1 --allow-unauthenticated --service-account <runtime SA platform-api> --set-env-vars FAMILY_TREE_API_ENABLED=true,FAMILY_TREE_ID=staging`.
3. `FAMILY_TREE_ID_TOKEN=<id-token> npm run family:staging -- --measure --url <адрес staging> --report-dir backups`.
4. `gcloud run services delete platform-api-staging --region europe-west1` и `npm run family:staging -- --delete --project vynogradskyi-platform`.

Проверка замера:
- в отчёте пороги TC-05/06 выполнены;
- `gcloud run services list --region europe-west1` не показывает `platform-api-staging`;
- `trees/staging` удалён;
- переменные `platform-api` не изменились.

**3b. Новая ревизия `platform-api`.** Деплоить только запушенный код. Нужно стоять на `codex/platform-foundation` с пустыми `git status --short api/` и `git log origin/codex/platform-foundation..HEAD`: `--source api` загружает рабочую копию каталога, а не коммит. Деплой из `api/` по `platform/docs/deploy.md` с добавлением `FAMILY_TREE_API_ENABLED=true`, например `gcloud run deploy platform-api --source api --region europe-west1 --update-env-vars FAMILY_TREE_API_ENABLED=true`. Без `FAMILY_TREE_ID` (по умолчанию `main`) и без `FAMILY_TREE_WRITE_ENABLED`.

Проверка:
- `GET <api>/health` отдаёт `ok` и новую ревизию;
- `GET <api>/v1/family-tree/tree` без токена (с `Origin` сайта) отдаёт 401;
- аккаунт без доступа получает 403;
- `GET <api>/v1/family-tree/source` с токеном editor отдаёт 404, потому что запись выключена;
- пока `trees/main` пуст (до шага 5), чтение с токеном семьи не даёт 200. Это ожидаемо, полную проверку чтения повторить после шага 5;
- прежние эндпоинты (`/health`, POC) работают как раньше.

Откат: `gcloud run services update-traffic platform-api --region europe-west1 --to-revisions <прежняя ревизия>=100` или `--update-env-vars FAMILY_TREE_API_ENABLED=false`. Тогда API дерева отвечает 404.

### Шаг 4. STORY-011 этап C — тестовый проект

Нужен отдельный тестовый проект Spark, его ID выбирает владелец. Только синтетика или копия, которую разрешено туда положить; production не трогается.

1. Собрать пакет в дереве: `python3 scripts/export_firestore_bundle.py`. Пакет попадает в `Data/Project/firestore-sync/`, `Data/Information` не меняется.
2. В platform: `npm run family:sync -- --input <пакет> --project <test> --allow-project <test>` (план), затем то же с `--apply`, затем с `--verify --report-dir <вне Git>`.
3. Повторить план — он должен показать 0 изменений (идемпотентность).
4. Выгрузить базу: `npm run family:export -- --project <test> --allow-project <test> --output <вне Git>`.
5. Сравнить снимки по данным (см. «Сверка снимков» ниже).

Проверка: verify чистый, повторный план пустой, снимки совпадают по данным, SHA-256 области сверки не изменились (пакет в `Data/Project/firestore-sync/` к ней не относится). `--switch` по отчёту тестового проекта отказывает — так и задумано.

Откат: удалить данные `apps/familyTree` в тестовом проекте или весь проект. `Data/` не меняется.

### Шаг 5. STORY-011 этап D — production-перенос и `--switch`

1. Убедиться, что редактор остановлен и SHA-256 области сверки совпадают с записанными на шаге 0.
2. Собрать пакет: `python3 scripts/export_firestore_bundle.py`.
3. В platform выполнить план: `npm run family:sync -- --input <пакет> --project vynogradskyi-platform`. Ожидаются только создания документов `apps/familyTree/trees/main/**`. Удалений быть не должно: `--allow-delete` не использовать без разбора. Удаления допустимы только в задаче по данным с `removePerson` (раздел «Задачи по данным после переключения», шаг 7).
4. Записать: та же команда с `--apply`. При обрыве повторить ту же команду. Каждая пачка атомарна, весь перенос — нет. Порядок записи: карточки и Details → дерево → удаления.
5. Повторить план без флагов: он должен показать 0 изменений.
6. Сверить: та же команда с `--verify --report-dir <вне Git>`. Отчёт должен быть чистым.
7. Сверить снимки по данным: `npm run family:export -- --project vynogradskyi-platform --output <вне Git>`, затем «Сверка снимков» ниже. SHA-256 не сравнивать: в текущих `Data/` у многих людей ключи стоят в неканоническом порядке, поэтому `sourceSha256` снимка из `Data/` и из выгрузки до первого импорта различаются при одинаковых данных.
8. Переключить: `python3 scripts/source_of_truth.py --switch --project vynogradskyi-platform --report <отчёт verify>`.
9. Проверить флаг: `python3 scripts/source_of_truth.py --status`.

Проверка:
- `--status` показывает Firestore, SHA-256 области сверки по-прежнему равны шагу 0;
- редактор без `platform-web.json` открывается только для чтения, с баннером блокировки;
- чтение API шага 3b с токеном семьи теперь отдаёт 200;
- сайт не изменился.

Откат до шага 6 (записи через API ещё не было): удалить `Data/Project/source-of-truth.json` (сначала сохранить копию). `Data/` и так равен базе. Данные в Firestore можно оставить: повторный перенос допишет только отличия.

### Шаг 6. Запись через API (STORY-024)

0. Выдать сервисному аккаунту `platform-api` право записи в Firestore. Без него транзакция `PUT` падает с 503 (`family-tree write unavailable`), а эмуляторные тесты этого не ловят, потому что IAM там нет:
   ```sh
   gcloud projects add-iam-policy-binding vynogradskyi-platform --member=serviceAccount:platform-api@vynogradskyi-platform.iam.gserviceaccount.com --role=roles/datastore.user --condition=None
   ```
   Роль `roles/datastore.viewer`, выданную для чтения, после этого можно снять. Право на запись действует на весь Firestore проекта; кто и что пишет, ограничивают ACL API и Rules (клиентская запись закрыта). Откат: `remove-iam-policy-binding` с той же ролью и возврат `roles/datastore.viewer`.

`gcloud run services update platform-api --region europe-west1 --update-env-vars FAMILY_TREE_WRITE_ENABLED=true`.

Проверка:
- `/health` показывает новую ревизию;
- `GET <api>/v1/family-tree/source` с токеном editor/admin отдаёт 200, с токеном viewer — 403, без токена — 401;
- чтение (`/tree`, `/people`) работает. Кэш ответов при включённой записи отключён — так задумано.

Откат: `--update-env-vars FAMILY_TREE_WRITE_ENABLED=false`. `/source` и `PUT` отвечают 404, чтение остаётся.

### Шаг 7. Web app и конфиг редактора

1. Firebase Console проекта `vynogradskyi-platform` → Project settings → Your apps: взять конфиг Web app. Можно уже зарегистрированное `family-tree-web` или отдельное для редактора.
2. Authentication → Settings → Authorized domains: должен быть `localhost`. `127.0.0.1` не добавлять: вход только на `localhost`.
3. Скопировать `examples/platform-web.example.json` в `Data/Project/platform-web.json` (вне Git). Заполнить:
   - `apiKey`, `appId`;
   - `authDomain` — `vynogradskyi-platform.firebaseapp.com`;
   - `projectId` — `vynogradskyi-platform`, должен совпадать с флагом;
   - `apiBase` — `<api>`, только `https`.

   `authEmulator` не указывать.

Проверка: редактор при запуске открывает `http://localhost:<порт>`, в меню есть «Zaloguj się przez Google», в консоли нет подсказки об ошибке конфига.

Откат: удалить `Data/Project/platform-web.json`. Редактор вернётся в режим только чтения.

### Шаг 8. Ручная проверка редактора

Правки делаются на настоящих данных. Выбрать безвредную правку, например уточнить заметку, которую всё равно нужно поправить, и вернуть её при необходимости вторым сохранением. Каждое сохранение создаёт запись аудита.

1. **Вход.** Войти аккаунтом владельца (admin или editor `familyTree`). В статусе появляется адрес аккаунта, дерево перерисовано из `/source`.
2. **Сохранение.**
   - Запомнить SHA-256 файлов `Data/Information`, изменить поле человека, сохранить.
   - Должно появиться сообщение об успехе. `GET /v1/family-tree/people/{id}/details` показывает новое значение.
   - SHA-256 файлов `Data/` не изменились.
   - В Console → Firestore → `apps/familyTree/audit` появилась запись: `changedFields` содержит только изменённые поля, в подколлекции `before` — прежние документы.
   - Не ошибка: первое сохранение человека, у которого в базе не было необязательных ключей (`title`, `occupation`, `*DateNote`, `deathCircumstances`), может дать запись аудита с пустым `changedFields` и новой версией документов. Форма присылает эти ключи со значением `null`, документ их получает, а смысловых изменений нет.
3. **Конфликт.**
   - Открыть того же человека в двух вкладках, сохранить в первой, затем во второй.
   - Вторая получает «dane zmieniły się w bazie…», введённые поля остаются в форме.
   - Правка первой вкладки сохранилась.
4. **Отказ viewer.**
   - Войти аккаунтом с `familyTree: viewer` или без доступа.
   - Загрузка источника отклоняется понятным сообщением «nie wczytano danych», сохранение невозможно.
   - Записей аудита не прибавилось.
5. **Выход.** «Wyloguj» возвращает редактор в режим только чтения.

Сайт от сохранений не меняется. Публикация — явная команда (шаг 9).

### Шаг 9. Публикация снимка после переключения

1. Выгрузить базу: `npm run family:export -- --project vynogradskyi-platform --output <вне Git>`.
2. Собрать и проверить без выпуска: `.venv/bin/python scripts/publish_family.py --bundle <выгрузка> --build-only`.
3. Убедиться, что в GitHub Actions дерева нет идущего деплоя, и не пушить в `main` до конца публикации: ручная публикация не совмещается с Actions.
4. Выпустить: `.venv/bin/python scripts/publish_family.py --bundle <выгрузка>`.

Сборка из `Data/` и `--translations-only` после переключения запрещены. После деплоя версия документов записывается в `Data/Project/published-snapshot.json`. Проверка и откат Hosting — как в разделе «Проверка результата и откат». Откат Hosting не откатывает базу.

### Задачи по данным после переключения (Q6)

Это правки, которые редактор через API не делает, например новые люди пачкой или портреты до STORY-023.

1. На время задачи не сохранять правки через редактор и API: `family:sync` откажет, если база изменилась после выгрузки.
2. Остановить редактор.
3. Выгрузить базу: `npm run family:export -- --project vynogradskyi-platform --output <вне Git>`.
4. Открыть локальную правку: `python3 scripts/import_firestore_bundle.py <выгрузка> --checkout`. Делается резервная копия в `Data/Backups/export/`, блокировка `Data/` снимается.
5. Править `Data/`: редактором в режиме `Data/` или задачей по данным. Пакетная правка — `python3 scripts/apply_family_changes.py <пакет> --dry-run`, затем без `--dry-run`. Пакет `familyTree/changes@1` с явными ID и before/after лежит вне Git, например `Data/Project/changes/<ID>.json`. Скрипт пишет только при открытой правке: делает бэкап в `Data/Backups/changes/` и записывает diff в `updates` журнала вопросов. Повторный запуск ничего не меняет.
6. Собрать пакет возврата: `python3 scripts/export_firestore_bundle.py --restore`. В пакете `source.restore` и `base` — версии выгрузки.
7. В platform: `npm run family:sync -- --input <пакет> --project vynogradskyi-platform`, затем `--apply`, затем `--verify`. Если база изменилась после выгрузки, команда отказывает без записи. Лимит — 400 операций или 4 MB.
   - Удаления. Если пакет изменений не содержит `removePerson`, в плане `family:sync` удалений быть не должно. Если удаления есть, остановиться и разобраться.
   - Если пакет удаляет людей, план должен содержать ровно ожидаемые удаления: четыре документа `details/<id>_{pl,ru,en,uk}` на каждого удалённого человека и ничего больше. Сверить список с `removedPersonIds` записи пакета в `updates` журнала вопросов. Только тогда применять `--apply --allow-delete`.
   - Удалённый ID больше не используется: `apply_family_changes.py` откажет, если пакет снова добавит его.
8. Закрыть правку: новая `family:export`, затем `python3 scripts/import_firestore_bundle.py <новая выгрузка>` без `--checkout`. Импорт откажет, если правка не дошла до базы. Отбросить её можно только явно: `--discard-local`.
9. Публикация — шаг 9.

### Сверка снимков по данным

Собрать оба снимка и сравнить одной цепочкой. Любой сбой останавливает её:

```sh
rm -rf output/compare-data output/compare-bundle \
&& .venv/bin/python scripts/publish_family.py --build-only \
&& mv output/firebase/site output/compare-data \
&& .venv/bin/python scripts/publish_family.py --build-only --bundle <выгрузка> \
&& mv output/firebase/site output/compare-bundle \
&& .venv/bin/python - output/compare-data output/compare-bundle <<'EOF'
import sys; from pathlib import Path; sys.path[:0] = ['tests', 'scripts']
from test_snapshot_source import SnapshotFromFirestoreTest as T
for p in sys.argv[1:3]:
    if not Path(p).is_dir() or not any(Path(p).rglob('*')): sys.exit(f'ERROR: {p} is missing or empty')
def strip(v):  # sourceSha256 depends on the key order of Data/ before the first import
    if isinstance(v, dict): return {k: strip(x) for k, x in v.items() if k != 'sourceSha256'}
    return [strip(x) for x in v] if isinstance(v, list) else v
a, b = (strip(T.content(p)) for p in sys.argv[1:3])
if not a or not b: sys.exit('ERROR: nothing to compare')
diff = sorted(k for k in a.keys() | b.keys() if a.get(k) != b.get(k))
sys.exit('DIFF: ' + ', '.join(diff)) if diff else print(f'OK: snapshots match as data ({len(a)} files)')
EOF
```

Как работает сравнение:
- JSON сравнивается как данные (порядок ключей не важен), остальные файлы — по SHA-256;
- игнорируются `updatedOn` и `sourceSha256`;
- отсутствующий или пустой каталог — ошибка, а не OK;
- при расхождении код выхода ненулевой;
- выводятся только имена файлов, семейные данные не печатаются.

После проверки: `rm -rf output/compare-data output/compare-bundle`.

### Откат после переключения

1. **Остановить локальный редактор.**
2. **Остановить запись и чтение.** `FAMILY_TREE_WRITE_ENABLED=false` (шаг 6), затем `FAMILY_TREE_API_ENABLED=false` или трафик на прежнюю ревизию (шаг 3b). Отключать чтение обязательно: после возврата правки идут в `Data/`, Firestore перестаёт обновляться, и API отдавал бы семье устаревшие сведения. Оставить чтение можно только как явное решение владельца — с пониманием, что база отстаёт до следующего переноса.
3. **Вернуть источник истины в `Data/`.** Запись должна быть уже выключена.
   - Выгрузить базу: `npm run family:export -- --project vynogradskyi-platform --output <вне Git>`.
   - Импортировать её: `python3 scripts/import_firestore_bundle.py <выгрузка>` без `--checkout`. `Data/Information` получит все правки, сделанные через API. Прежние файлы сохраняются в `Data/Backups/export/`.
   - Сохранить копию `Data/Project/source-of-truth.json` и удалить флаг.
   - Проверка: `source_of_truth.py --status` показывает `Data/`, редактор пишет в `Data/`.
   - Остаётся `Data/Project/firestore-export.json` с `checkout: false` — запись последнего импорта. Она безвредна: без флага не используется. При следующем переключении её перезапишет новый импорт.
4. **Конфиг входа.** `Data/Project/platform-web.json` можно оставить: без флага он не используется.
5. **Данные в Firestore.** Их не удалять. Повторное переключение потребует нового переноса и чистого `--verify` по текущим `Data/`.
6. **Rules.** Откат Rules — шаг 2.
7. **Hosting.** Откат Hosting не трогает базу.
8. **Восстановление из копии.** Восстановление базы (`gcloud firestore import`) или `Data/` из копии шага 0 — отдельное решение, только после сравнения с текущими записями.

## Перенос портретов в Cloud Storage (STORY-023, выполняет владелец или devops)

Переносятся только 87 назначенных портретов (класс доступа `public-portrait`); групповые исходники остаются в `Data/Photos`. Сайт не меняется: гость по-прежнему получает портреты с Hosting, к Storage он не обращается. Объекты читает только член семьи (Storage Rules) через SDK или будущий API STORY-022. Всё ниже — только после отдельного «да» владельца и только после резервной копии (шаг 0 раздела выше). Репозиторий platform: ветка `feat/family-photos`, команда `npm run family:photos`.

**Состав.** Объекты: `apps/familyTree/photos/{sha256 оригинала}/original.<ext>` и `thumb-fit360x480-q87.jpg` (миниатюра вписана в 360×480 без обрезки, JPEG q87 — та же функция `scripts/photo_thumbs.py`, что строит миниатюры сайта). Ссылки: документы `apps/familyTree/photos/{personId}` формата `familyTree/photo@1` (схема `Data/Information/family-tree-photo.schema.json`); `trees/main`, карточки и `details` не меняются. Постоянных download-токенов нет, существующие объекты не перезаписываются и не удаляются.

**Подготовка (devops).**
1. Bucket: регион `europe-west1`, класс Standard, бюджет-алерт $10; имя согласовать (поле `--bucket`). Создание bucket и включение Storage в проекте — отдельный явный шаг, не часть команды. **Обязательные настройки bucket: Public Access Prevention = enforced и Uniform bucket-level access = включён** (`gcloud storage buckets update gs://<bucket> --public-access-prevention --uniform-bucket-level-access`; проверка: `gcloud storage buckets describe gs://<bucket> --format="value(iamConfiguration)"`). Storage Rules не защищают от публичного IAM или ACL объектов, поэтому команда `npm run family:photos` читает эти настройки в режимах plan, `--apply` и `--verify` и при отсутствии любой из них останавливается с кодом 1 до чтения и записи объектов (на эмуляторе проверка невозможна: в отчёте `bucketAccess: skipped`). Не выдавать роли `allUsers` и `allAuthenticatedUsers` на bucket. Storage Rules выпускаются только на bucket по умолчанию проекта (`<project>.firebasestorage.app` или `<project>.appspot.com`), поэтому другой bucket не получит эти правила; команда принимает `--bucket` только этих двух имён, иначе нужен явный `--allow-bucket <то же имя>`.
**Как это было выполнено 04.12.2026 (поправки к шагам выше).**
- Default bucket в проекте не было. Создан через Firebase Storage API: `gcloud services enable firebasestorage.googleapis.com`, затем `POST https://firebasestorage.googleapis.com/v1alpha/projects/<project>/defaultBucket` с телом `{"location":"europe-west1"}` (токен `gcloud auth print-access-token`, заголовок `X-Goog-User-Project`). Получился `vynogradskyi-platform.firebasestorage.app`, Standard; затем `gcloud storage buckets update gs://<bucket> --public-access-prevention --uniform-bucket-level-access`. Soft delete остался 7 суток по умолчанию.
- Firestore Rules: `firebase deploy --only firestore --project vynogradskyi-platform` (фильтр `firestore:rules` CLI 11.2.0 не принимает).
- Storage Rules: `firebase deploy --only storage` на этой версии CLI падает (ищет bucket через App Engine, которого в проекте нет). Выпущено напрямую через Firebase Rules API: `POST /v1/projects/<project>/rulesets` с `storage.rules`, затем `POST /v1/projects/<project>/releases` с именем `projects/<project>/releases/firebase.storage/<bucket>`. Новая версия firebase-tools может сделать это штатно.
- Межсервисное разрешение: сервисному агенту Storage `service-<номер проекта>@gcp-sa-firebasestorage.iam.gserviceaccount.com` выдана роль `roles/firebaserules.firestoreServiceAgent` (без неё `firestore.get` в Storage Rules не работает).
- Оператору (аккаунту владельца) выдана на bucket роль `roles/storage.objectAdmin` с условием `resource.name.startsWith('projects/_/buckets/<bucket>/objects/apps/familyTree/photos/')`. Без неё `--apply` загружает объекты, но не может прочитать их обратно (`legacyBucketOwner` не содержит `storage.objects.get`) и останавливается до записи документов; после выдачи роли повторный `--apply` дописывает документы.
- Бюджет проекта уже существовал (30 PLN) и строже $10, новый не создавался (API `billingbudgets.googleapis.com` включён).
- Перенос: plan (загрузить 174, документов 87, `bucketAccess: closed`) → `--apply` → `--verify` без расхождений; повторный `--apply` пишет 0. Гость получает 403 и через `firebasestorage.googleapis.com`, и напрямую из `storage.googleapis.com`.

2. Выпустить Rules из platform: `firestore.rules` (чтение `apps/familyTree/photos` для familyTree viewer+, запись клиентом запрещена) и `storage.rules` (блок `/apps/familyTree/photos/{hash}/{file}`: чтение — Google-пользователь с доступом к familyTree, запись запрещена). Откат Rules — шаг 2 раздела выше.

**Перенос.**
1. В дереве собрать пакет (читает `Data/Photos` только на чтение, пишет вне Git): `.venv/bin/python scripts/photo_inventory.py` → `Data/Project/photo-sync/` (`photo-manifest.json`, `thumbs/`). На экран выводятся только счётчики. Любой отсутствующий, выходящий за каталог или повреждённый файл останавливает сборку.
2. Сначала на тестовом проекте (TC-STORY-023-05, шаг 1): в platform `npm run family:photos -- --input <дерево>/Data/Project/photo-sync --photos <дерево>/Data/Photos --project <тест> --bucket <bucket> --allow-project <тест> --report-dir <вне Git>` — режим plan, ничего не пишет. Затем `--apply`, затем `--verify`: без расхождений.
3. Production: те же команды с `--project vynogradskyi-platform`. План (`plan`) — обязательно перед `--apply`. `--apply` проверяет SHA-256 локальных файлов до загрузки, загружает недостающие объекты (без перезаписи), читает каждый объект назад и сверяет SHA-256, и только затем пишет документы. Расхождение (подменённый объект, изменённый локальный файл) останавливает перенос без записей, код выхода 1, причина — в `report.json` отчёта.
4. Оборванную загрузку продолжить той же командой: готовые объекты не загружаются повторно.
5. Отчёт (с картой объектов) хранить локально вне Git. Без `--report-dir` команда печатает в stdout только счётчики (карта объектов, хеши, ID людей и пути печатаются только в `report.json`). `Data/Photos` команда не изменяет; при необходимости сравнить хеши каталога до и после.

**Миниатюра и версия Pillow (`thumb-codec-drift`).** Байты JPEG-миниатюры зависят от версии Pillow/libjpeg, а имя объекта привязано к SHA-256 оригинала и `spec`, а не к SHA-256 миниатюры. Поэтому: оригинал сверяется всегда побайтно (подмена оригинала останавливает перенос), а уже лежащая в bucket миниатюра с таким именем, если это JPEG, вписанный в рамку spec (не больше 360×480) и отличающийся от размера в пакете не более чем на 1 px, считается подходящей, даже если её SHA-256 другой. Это предупреждение `thumb-codec-drift` в plan/`--apply`/`--verify` (не остановка, код выхода не меняется), объект не перезаписывается, а в документе `apps/familyTree/photos/{personId}` записываются SHA-256, размер и размеры фактической миниатюры из bucket. Повторный запуск после обновления Pillow ничего не меняет. Миниатюра не JPEG, другого размера или больше рамки останавливает перенос как расхождение. Если нужно обновить миниатюры под новый кодек, это отдельное решение владельца: сменить `THUMB_SPEC` (новое имя объекта) и загрузить заново; старые объекты не удаляются.

**Метаданные объектов.** Объект создаётся с `contentType`, `cacheControl: private, max-age=3600` и единственным пользовательским полем `sha256` (без имён файлов и ID людей: объект общий для людей с одним оригиналом, а имя файла может выдавать личные сведения; соответствие «человек, файл, объект» хранится в документах и локальном отчёте). У уже существующего объекта сверяются `contentType`, `cacheControl` и отсутствие `firebaseStorageDownloadTokens`; расхождение останавливает перенос (`object-metadata`).

**Новые портреты после переноса.** Назначить портрет в редакторе → снова `photo_inventory.py` → `npm run family:photos` (plan, затем `--apply`). Загружаются только новые и изменённые портреты. Лишние объекты и документы (например, после смены портрета) команда не удаляет, а показывает в плане и отчёте; решение об удалении принимает владелец отдельно.

**Откат.** Данные сайта и локальные файлы не затронуты. Откат — вернуть Rules (шаг 2). Документы `apps/familyTree/photos` и объекты можно оставить: на сайт и на `trees/main` они не влияют.

## Вход на сайте и режим «семья» (STORY-027, этап B; выполняет владелец или devops)

Код этапа B (вход, API-источник, портреты из Storage) в production не выпускался. Гость не меняется: кнопка «Zaloguj się» и два небольших скрипта (`web/family-session.js`, `web/family-source.js`, около 14 КБ, 5,4 КБ gzip); Firebase SDK (`web/vendor/firebase-auth.js`, 112,7 КБ, firebase 12.19.0, SHA-256 в `web/vendor/firebase-README.md`) и `data/view/config.json` запрашиваются только после «Войти» или у браузера с флагом `familyTree.signedIn`. Пересборка копии SDK: `sh scripts/build_vendor_firebase.sh` (нужны npm-пакеты `../platform`); `sh scripts/build_vendor_firebase.sh --check` проверяет, что копия воспроизводится из firebase 12.19.0 и что SHA-256 в README верен. SHA-256 копии записан только в README (не в манифест Hosting, он описывает данные); автотест проверяет согласованность файла и README, а подлинность и целостность копии проверяет ревью при каждом обновлении SDK.

**Что нужно сделать до первой публикации с этим кодом (порядок важен).**
1. Authorized domains (Firebase Console → Authentication → Settings, проект `vynogradskyi-platform`): добавить `family-tree.vynogradskyi.com`, `familytree-9505c.web.app`, `familytree-9505c.firebaseapp.com` (уже есть `localhost` и домен самого проекта). Без этого окно Google на сайте отвечает `auth/unauthorized-domain`.
2. CORS bucket `vynogradskyi-platform.firebasestorage.app` (иначе браузер блокирует портреты и в режиме «семья» остаются инициалы): файл `cors.json`
   `[{"origin":["https://family-tree.vynogradskyi.com","https://familytree-9505c.web.app","https://familytree-9505c.firebaseapp.com"],"method":["GET"],"responseHeader":["Authorization","Content-Type"],"maxAgeSeconds":3600}]`
   и команда `gcloud storage buckets update gs://vynogradskyi-platform.firebasestorage.app --cors-file=cors.json`. Тот же список origins уже стоит в CORS `platform-api` (`FAMILY_TREE_ORIGINS`); Firestore REST CORS задаёт Google.
3. Web-config: `Data/Project/platform-web.json` (тот же файл, что у редактора: `apiKey`, `authDomain`, `projectId`, `appId`, `apiBase`; необязательное `storageBucket`, по умолчанию `<projectId>.firebasestorage.app`). Если у API-ключа стоят ограничения по HTTP-реферрерам, добавить три origins сайта. Из файла в сайт попадают только публичные идентификаторы (`data/view/config.json`, схема `familyTree/web-config@1`), `authEmulator` и прочее не копируются; без файла сайт собирается как раньше, без кнопки входа.
4. Публикация семейным запуском `publish_family.py --bundle <экспорт>` (явное действие владельца); `build_hosted.py` проверяет `config.json` и согласованность с `meta.family.signIn`. После публикации — ручные проверки TC-STORY-027-09 и 021 (реальный Google на трёх доменах и телефоне, закрытость bucket).

Вход — всплывающее окно Google (`signInWithPopup`) по нажатию кнопки; SDK при входе и при восстановлении сессии у вернувшегося (флаг) сам подгружает с доменов Google служебные скрипты и фреймы авторизации (`apis.google.com`, reCAPTCHA, адрес авторизации проекта) и обращается к сервисам Firebase Auth: утверждение «SDK без внешних адресов» относится только к файлу копии, не к его работе; гость без флага этого не загружает. Откат — опубликовать предыдущий выпуск; у пользователей остаётся только флаг `familyTree.signedIn`, который новая страница без входа удаляет.

## Семейные истории: хранение в platform (STORY-029; выпуск выполняет владелец или devops)

Код STORY-029 (модель, права, аудит, выгрузка историй) — в platform. Выпущен 08.12.2026 с выключенным флагом (решение владельца): platform `2293d2d`, Firestore ruleset `1343c56d-c745-4659-b095-fb8edb3175f3` (прежний `1c7e70b1-2374-47bb-a6f4-4e3c3c2ee9db`), индекс `stories` READY, ревизия `platform-api-00007-vbj` с `FAMILY_TREE_STORIES_ENABLED=false` (прежняя `platform-api-00006-f94`); копии для отката — `../platform/backups/story-029-20261208/` (вне Git). Включение флага — отдельное решение владельца; откат API — `gcloud run services update-traffic platform-api --region europe-west1 --to-revisions platform-api-00006-f94=100`, Rules — повторный выпуск сохранённого ruleset. Сайт дерева не меняется (интерфейс историй — STORY-032/033). Контракт — `Data/Information/family-tree-story.schema.json` (копия в platform `tests/fixtures/family-stories/`, сверяется тестом).

- Пути: `apps/familyTree/stories/{storyId}` (+ `comments/`, `likes/` — STORY-037/038), закрытый аудит `apps/familyTree/storyAudit/{auto}`, связь аккаунта с карточкой `apps/familyTree/members/{uid}` (назначение — STORY-030/031). Всё вне `trees/main`: `family:sync` и `family:export` дерева истории не видят и не трогают. Клиентам Rules запрещают эти пути полностью; запись и чтение — только `platform-api` `/v1/family-tree/stories` (описание — platform `docs/integration.md`, права — `docs/access.md`).
- Порядок выпуска в production (по отдельному разрешению владельца): 1) сохранить текущие Rules и индексы; 2) `npx firebase deploy --only firestore:rules --project vynogradskyi-platform`; 3) `npx firebase deploy --only firestore:indexes --project vynogradskyi-platform`, дождаться READY индекса `stories (personIds CONTAINS, createdAt DESC, __name__ DESC)`; 4) новая ревизия Cloud Run `platform-api` с `FAMILY_TREE_STORIES_ENABLED` (08.12.2026 выпущено с `false`; `true` — отдельным решением владельца; без флага эндпоинты отвечают 404; пока связей `members/{uid}` нет, любая запись получает `403 not_linked`); 5) проверка тестовым аккаунтом владельца без личных данных в журналах. Откат — ревизия без флага; данные историй остаются.
- Выгрузка (резервная копия, только вне Git, рекомендовано `Data/Backups/stories/stories-<ГГГГММДД>.json`; права файла 0600, без перезаписи): из `../platform` — `npm run family:stories -- --export --project vynogradskyi-platform --output "../генеологическое дерево/Data/Backups/stories/stories-<дата>.json"`. Формат `familyTree/stories-export@1`: истории, разделы `comments` и `likes`, `summary`; аудит не выгружается. Подчинённые документы без истории (прерванное удаление) в выгрузку не входят, команда сообщает их число.
- Удаление стирает текст истории отовсюду: надгробие хранит только ID, дерево, автора и время; аудит удаления — метаданные без текста; из прежних записей правки этой истории текст удаляется (решение владельца 07.12.2026).
- Дочистка после прерванного удаления (история уже заменена надгробием, остались комментарии/лайки или записи аудита правки с текстом; выгрузка сообщает число подчинённых): `npm run family:stories -- --cleanup --project vynogradskyi-platform` (отчёт: подчинённых и записей аудита с текстом), затем то же с `--apply`; повторный DELETE истории её автором или admin делает то же для одной истории.
- Восстановление — только в пустую коллекцию историй (иначе отказ): `npm run family:stories -- --restore --input <выгрузка> --project <id>` (проверка и план), затем то же с `--apply`. Восстановить отдельную удалённую историю нельзя: удаление полное (решение владельца 07.12.2026).

## Связь аккаунта с карточкой и «кто я» (STORY-030; выпуск выполняет владелец или devops)

- Код — в platform (ветка `story-030` от `codex/platform-foundation`): `GET /v1/family-tree/me` (контракт `familyTree/me@1`, `$defs/meView` схемы историй; `no-store`, без ETag, без UID и email; работает при `FAMILY_TREE_API_ENABLED=true` независимо от `FAMILY_TREE_STORIES_ENABLED`) и команда владельца `npm run family:member`.
- Порядок выпуска (по отдельному разрешению владельца): 1) сохранить текущие Rules; 2) `npx firebase deploy --only firestore:rules --project vynogradskyi-platform` — добавлена только явная строка-запрет `apps/familyTree/memberAudit` (по смыслу запрет уже действовал); индексы не меняются; 3) новая ревизия Cloud Run `platform-api` с прежними переменными; 4) проверка: `/health`, `/me` без токена — 401, с тестовым токеном владельца — `personId:null`, `stories:false`; чтение дерева и CORS прежние; 5) затем сайт (push в `main`): клиент запрашивает `/me` при входе, при 404 старого API работает как раньше, поэтому порядок некритичен.
- Назначение связи — после `npm run access -- grant` (без `--apply` — только проверка и план):
  `npm run family:member -- link --project vynogradskyi-platform --uid USER_UID --person person_0001 [--by ADMIN_UID] --apply`;
  смена — тот же `link` с другим `--person`; снятие — `unlink --uid USER_UID --apply`; просмотр — `show --uid USER_UID`. Связать можно только аккаунт с действующим правом `familyTree` (или admin) и только с человеком из `personOrder`; снять — всегда. Каждое изменение пишется в закрытый `apps/familyTree/memberAudit`; `access/{uid}` команда не меняет. Вывод — только `personId`.
- Выпущено 08.12.2026 (решение владельца «Да, пуш и выпуск», devops): platform `fa9bd40`; Firestore ruleset `a8050270-622a-49f7-bb54-42cc05e4920f` (прежний `1343c56d-c745-4659-b095-fb8edb3175f3`); ревизия `platform-api-00008-cwb` (прежняя `platform-api-00007-vbj`), переменные прежние, `FAMILY_TREE_STORIES_ENABLED=false`; копии для отката — `../platform/backups/story-030-20261208/` (вне Git). Затем сайт — push `main`.
- Откат: `gcloud run services update-traffic platform-api --region europe-west1 --project vynogradskyi-platform --to-revisions platform-api-00007-vbj=100` (`/me` → 404, сайт работает как до STORY-030); назначенные связи остаются и используются API историй. Rules откатывать незачем (добавлен только явный запрет).
- Firebase Rules REST API с пользовательскими ADC требует заголовок `x-goog-user-project: vynogradskyi-platform`, иначе 403 `SERVICE_DISABLED`.

## Самопривязка аккаунта к карточке (STORY-031; выпуск выполняет владелец или devops)

- Код — в platform (ветка `story-031` от `codex/platform-foundation`, worktree `../platform-worktrees/STORY-031`): `POST /v1/family-tree/me/link` (тело `{"personId"}`, ответ `familyTree/me@1`; коды 400/401/403/404/409 `card_taken`|`already_linked`/429/503; описание — platform `docs/integration.md`, права — `docs/access.md`), служебные замки `apps/familyTree/memberLocks/{personId}`, аудит `op: self-link` в `apps/familyTree/memberAudit`, команда `npm run family:member -- audit`. Эндпоинт есть только при `FAMILY_TREE_STORIES_ENABLED=true` (решение владельца 08.12.2026); при выключенном флаге — 404, сайт блок «не связан» не показывает (`/me` → `stories:false`).
- Порядок выпуска (по отдельному разрешению владельца): 1) сохранить текущие Rules; 2) `npx firebase deploy --only firestore:rules --project vynogradskyi-platform` — добавлена только явная строка-запрет `apps/familyTree/memberLocks` (по смыслу запрет уже действовал через общую строку); индексы не меняются (запрос `members where personId ==` — автоматический индекс одного поля); 3) новая ревизия Cloud Run `platform-api` с прежними переменными (`FAMILY_TREE_STORIES_ENABLED=false`); 4) проверка: `/health`; `POST /me/link` с тестовым токеном владельца — 404 (флаг выключен), `OPTIONS` с Origin сайта — `POST,OPTIONS`; `/me` как прежде; 5) затем сайт — push `main` (видимых изменений нет, пока флаг историй выключен).
- После выпуска `family:member` запускать только из обновлённого кода platform (с STORY-031): только новая версия `link` перезаписывает замок карточки `memberLocks/{personId}`; прежняя версия при одновременной самопривязке той же карточки могла бы её не увидеть. Карточку держит любая сохранённая связь, в том числе аккаунта с отозванным доступом; освобождает её `unlink` admin'а.
- Просмотр самопривязок admin'ом: `npm run family:member -- audit --project vynogradskyi-platform --op self-link [--uid UID] [--since 2026-12-01] [--limit 50]` (вывод: время, op, `uid`, `personId`, прежняя карточка; без email и имён); исправление — `link`/`unlink` STORY-030.
- Выпущено 08.12.2026 (решение владельца «Да, пуш и выпуск», devops): platform `6f5906c`; Firestore ruleset `da003ad9-1ff2-44a0-98e3-a9b7edb0ad6c` (прежний `a8050270-622a-49f7-bb54-42cc05e4920f`); ревизия `platform-api-00009-fx2` (прежняя `platform-api-00008-cwb`), переменные прежние, `FAMILY_TREE_STORIES_ENABLED=false`; копии для отката — `../platform/backups/story-031-20261208/` (вне Git). Затем сайт — push `main`.
- Откат: прежняя ревизия — `gcloud run services update-traffic platform-api --region europe-west1 --project vynogradskyi-platform --to-revisions platform-api-00008-cwb=100` (`/me/link` → 404); созданные самопривязкой связи остаются и действуют как обычные (`source: self`), исправляются командой STORY-030. Rules откатывать незачем (добавлен только явный запрет; при необходимости — повторный выпуск `firestore-before.rules` из копии).

## Чтение историй на сайте (STORY-032)

- Только сайт дерева (push в `main`); platform, Rules, индексы и переменные Cloud Run не меняются: используется существующий `GET /v1/family-tree/stories?people=<id>&limit=100[&cursor=]` (STORY-029). Сайт запрашивает истории только у вошедшего члена семьи, у которого `/me` ответил `stories:true`; при `FAMILY_TREE_STORIES_ENABLED=false` (production на 08.12.2026) секции «Истории» нет и запросов к `/stories` нет — видимых изменений историй нет. В режиме «семья» порядок секций Details стал «Семья → Истории → Жизнь» (гость без изменений).
- **The stories flag in production is switched on only by the owner's decision** (08.12.2026). With STORY-033 the button "+ Dodaj historię" opens the editor (see below).
- Проверка после выпуска (флаг выключен): гость — без запросов к API; член семьи — Details открываются, секции «Истории» нет, в журнале сети нет `/stories`. Откат — `git revert` коммита сайта и push.

## Writing stories on the site (STORY-033)

- Site only (push to `main`); platform, Rules, indexes and Cloud Run variables are not changed: the site uses the existing `POST /v1/family-tree/stories`, `PUT/DELETE /stories/{id}` and `GET /stories/{id}` (STORY-029). With `FAMILY_TREE_STORIES_ENABLED=false` (production on 08.12.2026) `/me` answers `stories:false`, so there is no section, no button and no call to `/stories`: nothing visible changes. New files `web/story-write.js` and `web/story-editor.js` are published with the site (listed in `scripts/readonly_assets.py`).
- Limits (the mirror of platform-api; the server decides): title 1..200 and text 1..20 000 Unicode code points, 1..50 participants; a title or text of whitespace only is empty. The client request timeout is the transport default.
- Check after release (flag off): guest - no request to the API and no draft key in `localStorage`; family member - Details open, no "Historie" section, no `/stories` in the network log. Check with the flag on (staging or owner's test only, never in production before the decision): create, retry after offline, edit, delete, sign out with a draft (the key disappears).
- Released 08.12.2026 (owner pre-approval): site commit `98d9156`, Actions run 48117841912 `success` (~6 min); production `https://family-tree.vynogradskyi.com` and `https://familytree-9505c.web.app` serve `story-editor.js` and `story-write.js` (hashes match); guest page has no Firebase references; data unchanged; platform not changed; `FAMILY_TREE_STORIES_ENABLED` stays `false`. Not checked: real family-member session with the flag on (owner/staging), M-STORY-033-01 (real phone keyboards).
- Rollback: `git revert` of the site commit and push; stories already written stay on the server and are read by STORY-032 code. Drafts left in browsers are harmless (one small key per account) and can be removed by hand (`familyTree.storyDraft.*`).

## Story photos (STORY-034)

Two parts that are released one after the other, platform first. The stories flag `FAMILY_TREE_STORIES_ENABLED` stays `false` in production the whole time: with it off, `/me` answers `stories:false`, so the site has no field, no request to Storage and no call to `/stories`, and nothing visible changes. Design, limits and the cleanup table are in platform `docs/family-story-photos.md`; the commands below are in platform `docs/deploy.md`.

- **What changes.** Platform: Storage Rules for two new prefixes (`apps/familyTree/storyIncoming/{uid}/{fileId}`: a create-only upload of the signed-in, linked family member, owner can delete; `apps/familyTree/storyPhotos/{storyId}/{fileId}/*`: read for `familyTree` viewer and above with Google sign-in, no client write), the API (`photos: [{fileId}]` in `POST`/`PUT /stories`, server-side checks, HEIC conversion, metadata strip, preview, cascade delete), `npm run family:storage` (bucket lifecycle and CORS), `npm run family:stories` with `--photos-dir`. Site: `web/story-photos.js` (new, listed in `scripts/readonly_assets.py`), the photos field in `web/story-editor.js`, the gallery and the thumbnails in `web/family-stories.js`, the upload and the photo reads in `web/family-source.js` and `web/data-source.js`.
- **Release order (each step by the owner's decision).**
  1. Platform, Storage Rules: save the active ruleset into the ignored `backups/`, diff it against `storage.rules` (only the two new `match` blocks may differ), then `npx firebase deploy --only storage --project vynogradskyi-platform`. Confirm the cross-service permission Storage to Firestore (the new incoming rule reads `access/{uid}` and `members/{uid}`) with a test account before the flag is ever turned on.
  2. Bucket: `npm run family:storage -- --project vynogradskyi-platform` (dry run), then with `--apply`: adds one lifecycle rule (delete objects under `apps/familyTree/storyIncoming/` older than 1 day) and one CORS entry for the family sites (GET, HEAD, POST, DELETE), keeps the foreign ones. Not verified against the real bucket until it is run. Soft delete is a bucket-wide owner decision (see platform doc).
  3. platform-api: build and deploy the new image the way STORY-029 was released, keep all variables, the service account and `maxScale`, add `--memory 1Gi` (HEIC decoding) and `STORY_PHOTOS_BUCKET=vynogradskyi-platform.firebasestorage.app`, flag `FAMILY_TREE_STORIES_ENABLED=false`. Check the service account may read, write and delete objects of the bucket. Verify: `/health`, no errors in the logs, `GET /v1/family-tree/stories` still 404.
  4. Site: push to `main` after the green checks of the tree; guest page unchanged.
- **Deviation from criterion 8 (owner to decide).** The bucket has soft delete on (7 days by default), so a deleted photo (removed by the author, by deleting the story, or by cleanup) stays recoverable on the server side for up to 7 days; clients cannot read it. The application deletes everything at once, but "fully removed" holds only after the retention ends. Bucket-wide soft delete is NOT changed by this story (`npm run todo:storage` sets it to 0 for the whole bucket and would also remove recovery of the tree portraits): the owner decides.
- **Orphan final objects.** If the API crashes between writing the final objects and the Firestore transaction, objects of no story remain under `storyPhotos/`. Neither the lifecycle rule (it covers `storyIncoming/` only) nor the site removes them: only `family:stories --cleanup --apply` does (final objects of no story older than 1 hour). Run it after any incident and from time to time.
- **Memory.** One HEIC decode needs memory of the order of the pixels times 8 bytes; the server reads the declared size from the container header first and refuses over 100 000 000 pixels, and processes at most 2 photos at a time (HEIC one at a time), so `--memory 1Gi` holds.
- **HEIC residual risk.** The server trusts the `ispe` size only after bounding the walk (2 000 header boxes) and refuses over 100 000 000 pixels before decoding. The bundled decoder (heic-decode 2.1.0, libheif-js 1.23.7) has its own security limits, but a grid, overlay or codec (SPS) size that differs from `ispe` is caught only by libheif's checks and by the pixel check after the decode; the decode runs one at a time under `--memory 1Gi`, so the worst case is one failed request, not a crash of others. Not tested with a real hostile file.
- **Size limits.** The 10 MiB limit is the size of the uploaded file. A stored original may weigh up to 25 MiB (a HEIC of 10 MiB becomes a larger JPEG, 4:4:4 q95); the schema, the export and the restore use this cap.
- **Cleanup deadline.** An upload is deleted at once by the site on x or Cancel and by the server when the story is saved; what a closed tab leaves is removed by the lifecycle rule within 2 days at most; `family:stories --cleanup --apply` does it on demand (uploads older than 1 hour).
- **Not part of this release.** Switching the flag on; a real iPhone/Android check (M-STORY-034-01); the first real upload (then check that the object has no `firebaseStorageDownloadTokens`). Nothing here regenerates the PDF or publishes family data.
- **Released 2026-12-08 (owner pre-approval, devops).** Platform: Storage ruleset `d8e23a7c-0a35-43df-abbd-5453e74a2c40` (previous `2a686c01-4b7f-4a5b-bf72-23ca46c996bf`) is the live rules plus only the two story-photo blocks, because the platform base branch also contains unreleased todo Storage rules: do not deploy the base `storage.rules` whole until todo is released; bucket lifecycle (1 day on `storyIncoming/`) and CORS (GET, HEAD, POST, DELETE) applied; Cloud Run `platform-api-00010-bfm` (previous `platform-api-00009-fx2`) built from `release/story-034` (deployed code of 00009 + this story), 1Gi, `STORY_PHOTOS_BUCKET`, flag `false`; platform PR #15 merged (`d1f141b`). Site `c8e157e`, Actions run 48147598843 `success`; production files match the build; guest page has no Firebase references. Backups of the previous rules/bucket/service state: platform worktrees `story-034-backups/` (outside Git). **Before the flag is switched on (owner decision):** grant the `platform-api` service account `roles/storage.objectAdmin` on the bucket (command in platform `docs/deploy.md`; without it photo writes fail); decide on the 7-day soft delete; run a first real upload and check the object has no `firebaseStorageDownloadTokens`. Not checked: real-account upload, Storage-to-Firestore permission, M-STORY-034-01 (real phones, not performed).
- **Rollback.** Site: `git revert` of the site commit and push (photos already stored stay and are read by nothing). Platform API: `gcloud run services update-traffic platform-api --region europe-west1 --to-revisions <previous revision>=100`. Rules: publish the saved ruleset again. Bucket: remove the one lifecycle rule and the one CORS entry that `family:storage` added.
- **Backup.** Stories and their photos are exported together: `npm run family:stories -- --export --project vynogradskyi-platform --output <file outside Git> --photos-dir <private folder outside Git>`; restore into an empty target with the same two options (checksums verified). Both stay out of Git.

## Family stories tab (STORY-036)

- Site only (push to `main`); platform, Rules, indexes and Cloud Run variables are not changed: the tab uses the existing `GET /v1/family-tree/stories` without `people` (every story, newest first, `limit` up to 100, `nextCursor`) and the stories flag `FAMILY_TREE_STORIES_ENABLED`, which **stays `false` in production**; with it off `/me` answers `stories:false`, so there is no switch, no tab and no `/stories` request.
- New file of the site: `web/stories-tab.js` (in `index.html`, `scripts/readonly_assets.py` and the `CODE` set of `tests/test_story_privacy.py`); it ships with the site and the `file://` package like the rest of `web/` and holds no story.
- Check after release (flag off): guest - no switch, no menu item, `#stories` in the address changes nothing and no request goes to Firebase, the API or Storage; family member - Details open, no section "Historie", no `/stories` in the network log, no switch. Check with the flag on (staging or owner's test only, never in production before the decision): the switch, the tab, the filter, the address `#stories?people=...`, sign-out on the tab.
- Rollback: `git revert` of the site commit and push; nothing is stored by the tab.

## Comments on the site (STORY-037)

Two parts, released one after the other, **platform first**. The stories flag `FAMILY_TREE_STORIES_ENABLED` **stays `false` in production**: with it off `/me` answers `stories:false`, so a family member sees no stories at all, no comment and no counter, and no request goes to `/stories` or `/comments`; nothing changes for a guest.

- **Platform (API revision).** Adds `GET` and `POST /v1/family-tree/stories/{id}/comments`, `DELETE /v1/family-tree/stories/{id}/comments/{commentId}` and `commentCount` in every story view; comments are stored in `apps/familyTree/stories/{storyId}/comments/{commentId}`, deleting a story deletes them, the export `familyTree/stories-export@1` carries them. Limits (server): 2000 code points per comment, 200 comments per story, 30 comment writes per minute per account, body 16 KB. The details, the Rules and the release steps of that part are in the platform repository (STORY-037); the site needs only the API revision.
- **Site (push to `main`).** New file `web/story-comments.js` (in `index.html`, `scripts/readonly_assets.py` and the `CODE` set of `tests/test_story_privacy.py`); it ships with the site and the `file://` package like the rest of `web/` and holds no comment. The site works with a platform that has no comments yet (a story without `commentCount` counts 0; an answer 404 to the comments is an error with "Spróbuj ponownie"), but the order stays platform first.
- **Check after release (flag off).** Guest: no switch, no section "Historie", no request to Firebase, the API or Storage; family member: no section "Historie", no `/stories` and no `/comments` in the network log. **With the flag on** (staging or the owner's test only, never in production before the owner decides): a story shows "Komentarze (N)", the form of a linked account (the notice "To ja — wybierz kartę" for an unlinked one), the counters in the rows of Details and the cards of the tab; a comment appears after the answer and the counters follow; "Usuń" asks inside the comment; after a sign-out nothing of a comment is left in the page or the browser storage; nothing is written to `localStorage`, `sessionStorage`, IndexedDB or the Cache Storage.
- **Rollback.** Site: `git revert` of the site commit and push (the comments stay stored in platform and are read by nothing). Platform API: `gcloud run services update-traffic platform-api --region europe-west1 --to-revisions <previous revision>=100` (the stories keep working without comments; an older API has no `commentCount`, the site reads it as 0).
- **Backup.** Comments are exported with the stories: `npm run family:stories -- --export --project vynogradskyi-platform --output <file outside Git> [--photos-dir <private folder outside Git>]`; restore into an empty target with the same options as for the stories (the export is validated strictly: ids, authors, dates, the text unchanged, at most 200 per story). The export stays out of Git; no audit or log keeps the text of a comment.
- **Not performed.** M-STORY-037-01 (the keyboard of a real iPhone Safari and Android Chrome does not cover the field and "Wyślij"): the owner has no phone check.
- **Released 2026-12-09.** Platform: `platform-api-00011-dds` (built from `release/story-037`; previous `platform-api-00010-bfm` is the rollback target), flag off. Site: `e0a93ff`.

## Разделение доставки platform и дерева

| Изменение | Где реализовать и выпускать |
|---|---|
| Google-вход, схема `access/{uid}`, роли и ID инструментов | `vynogradskyi/platform`: общий клиент и backend rules |
| Firestore/Storage Rules, индексы, будущие Functions и административные команды | Только `platform`, с явным target `vynogradskyi-platform` |
| Интерфейс дерева, адаптер общего клиента, схема семейных фактов, публичная сборка | Этот репозиторий `geneological-tree` |
| Публичные HTML/CSS/JS, разрешённые фото, PDF | Hosting `familytree-9505c`, Spark; текущие команды ниже |
| Будущие to-do и CV | Их репозитории интерфейсов; общий контракт доступа — platform; публичное CV без входа |

В `platform` рабочая ветка — `codex/platform-foundation`; CI выполняет проверки, не деплой. В дереве push в `main` уже публикует production. Поэтому обновление общих rules не отправляется из CI дерева, а локальная копия семейных данных не загружается из CI platform. Не создавать второй каталог пользователей или ослаблять правила ради старого входа. Инструкция backend-выпуска — [platform/docs/deploy.md](https://github.com/vynogradskyi/platform/blob/codex/platform-foundation/docs/deploy.md).

Публичный снимок должен быть самостоятельным: локальные JSON и копии разрешённых фото, без обращений публичных страниц к платной базе, Storage URL приватных файлов и serverless-функциям. Облачное сохранение не пересобирает публичную версию автоматически. Доверенная публикация формирует новый проверенный снимок; endpoint публичного просмотра не запускает сборку. До интеграции остаётся текущий локальный процесс, после неё источник и согласование снимка описываются явно. Откат Hosting не откатывает Firestore/Storage.

Общий backend не даёт гарантированного денежного лимита Blaze. Публичная атака на самостоятельный Spark-снимок расходует его квоту; это не защита закрытых API от прямых запросов. Auth, App Check, правила и ограничения операций внедряются по задаче, не объявляются финансовым hard cap.

## Адреса и конфигурация

| Параметр | Значение |
|---|---|
| Репозиторий | [vynogradskyi/geneological-tree](https://github.com/vynogradskyi/geneological-tree) |
| Git remote | `git@github.com:vynogradskyi/geneological-tree.git` |
| Ветка публикации | `main` |
| Firebase project ID | `familytree-9505c` |
| Firebase Hosting site ID | `familytree-9505c` |
| Рабочий адрес | <https://familytree-9505c.web.app> |
| Пользовательский домен | `family-tree.vynogradskyi.com` — с дефисом |
| Регистратор и DNS | GoDaddy |
| Firebase Console | <https://console.firebase.google.com/project/familytree-9505c/hosting> |
| Workflow | [.github/workflows/firebase-hosting.yml](../.github/workflows/firebase-hosting.yml) |
| Папка публикации | `output/firebase/site` |

Используется **Firebase Hosting**, а не App Hosting. Для текущего статического сайта используется Spark; он сохраняется по выбранной архитектуре. Blaze относится к отдельному backend-проекту `vynogradskyi-platform`. Не переносить billing backend на проект публичного дерева.

`.firebaserc` выбирает Firebase-проект, `firebase.json` задаёт сайт, папку публикации и HTTP-заголовки. Эти файлы содержат конфигурацию, без секретов. Для файлов настроены `Cache-Control: no-cache`, `X-Content-Type-Options: nosniff` и `Referrer-Policy: strict-origin-when-cross-origin`. Для миниатюр `photos/thumb/**` (имя файла содержит хеш содержимого) отдельное правило `Cache-Control: public, max-age=31536000, immutable` (решение владельца 06.12.2026; проверить заголовок после публикации).

## Где находятся код, данные и фото

| Место | Содержимое |
|---|---|
| GitHub | Код, схема данных, синтетические примеры, тесты, документация, workflow |
| `Data/Information/family-tree.pl.json` | Основные семейные записи (польский, источник фактов) |
| `Data/Information/family-tree.ru.json`, `.en.json`, `.uk.json` | Полные копии тех же записей на русском, английском и украинском; отличаются только текстом |
| `Data/Information/family-tree.schema.json` | Схема всех трёх файлов (единственный файл `Data/` в Git) |
| `Data/Photos/` | Сохранённые фотографии; в записях — `photos/<файл>` |
| `Data/Project/` | `family-tree-review.json` (вопросы, журнал), `family-presentation.json` (настройки отображения) |
| `Data/Sources/`, `Data/Backups/` | Присланные оригиналы и подтверждения владельца по папкам `<дата>_<ID>`; резервные копии редактора |
| Локальная `web/family-data.js` | Подготовленный снимок дерева для `file://` с расположением карточек и миниатюрами |
| Firebase Hosting | Опубликованный снимок данных (`data/tree*.json`, `web/family-data.js`), назначенные фото (`photos/`) и код просмотрщика |
| `output/`, `tmp/`, `_to_delete/` | Сборки, временная работа и файлы, ожидающие ручного удаления; исключены из Git |

Фото и семейные данные **не добавляются в репозиторий**. Из `Data/` в Git отслеживается только схема. Также исключены `task.md`, `.firebase/`, `.env*` с оговорённым исключением для `.env.example`, и логи Firebase. Проверять `.gitignore` и состав коммита перед каждой отправкой.

## Автодеплой изменений кода

После push в `main` либо ручного запуска workflow через GitHub Actions:

1. Runner получает код репозитория и запускает проверки JavaScript, размещения карточек и сохранности размещённых данных.
2. `scripts/build_hosted.py` скачивает `hosting-data.json` с **фиксированного рабочего адреса** `https://familytree-9505c.web.app`.
3. Из Firebase скачиваются `web/family-data.js` и назначенные фотографии. SHA-256 каждого файла сверяется с манифестом; дополнительно проверяются допустимые пути, соответствие фотографий записям и соответствие карточек людям.
4. `scripts/readonly_assets.py` собирает актуальный код просмотрщика из репозитория. Скачанные данные и фото включаются без изменения содержимого.
5. Firebase action публикует `output/firebase/site` в канал `live`.

Таким образом, push кода сохраняет уже опубликованные семейные сведения. Локальные изменения записей сами в CI не передаются. Фото временно находятся на runner, но не включаются в Git, Actions artifacts или кэш сборки.

Сборка останавливается при отсутствующем снимке, ошибке скачивания, неверной контрольной сумме, несогласованном наборе фото или синтетическом примере. При неуспешной сборке шаг публикации не выполняется. Сохранность проверяется тестами в `tests/test_hosted_build.py`.

Workflow не запускает деплой для pull request. Он использует Node.js 22, Firebase CLI 15.37.0 и actions, закреплённые полными SHA. Публикации Actions выполняются последовательно: `concurrency.group: firebase-hosting-live`, `cancel-in-progress: false`. Таймаут задания — 15 минут.

## Доступ для CI

| Параметр | Значение |
|---|---|
| Сервисный аккаунт | `github-familytree-deploy@familytree-9505c.iam.gserviceaccount.com` |
| Разрешённые роли | `roles/firebasehosting.admin`, `roles/serviceusage.apiKeysViewer` |
| GitHub Actions secret | `FIREBASE_SERVICE_ACCOUNT_FAMILYTREE_9505C` |
| GitHub workflow permissions | `contents: read` |

Пользователь отдельно одобрил создание этого аккаунта, выдачу указанных ролей и передачу его JSON-ключа непосредственно в зашифрованный секрет данного репозитория. Ключ не сохранялся в локальные файлы, Git или вывод команд. Не расширять эти права и не создавать новые ключи без необходимости и соответствующей авторизации.

`firebase login` авторизует локальную публикацию. Этот вход не авторизует GitHub Actions. SSH-ключ GitHub, предоставляемый агентом 1Password, позволяет выполнять Git-операции, но не заменяет API-авторизацию `gh` для управления секретами и Actions. Для CLI `gh` нужен аккаунт с соответствующими правами на репозиторий. Использовать только личную учётку `vynogradskyi` (`GH_TOKEN="$(gh auth token -u vynogradskyi)" gh …`), даже если активной в `gh` указана другая; см. [rules.md](rules.md).

Для замены CI-ключа обновить указанный GitHub secret и после проверки нового деплоя отозвать прежний ключ в Google Cloud IAM. Значения ключей не включать в документацию и логи.

## Первая публикация и изменения данных/фото

Выполнять на компьютере с основными семейными JSON и оригиналами фотографий. Чистого checkout из Git недостаточно: он содержит только синтетический пример.

Локальной сборке нужны Python 3.10+, Pillow, Node.js и Firebase CLI. При необходимости создать отдельное окружение:

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
firebase login
```

Подготовить версию без отправки:

```sh
.venv/bin/python scripts/publish_family.py --build-only
```

Проверить подготовленные данные, фото, гостевой просмотр и сохранение семейных правок только в браузере, затем при запросе на публикацию:

```sh
.venv/bin/python scripts/publish_family.py
```

Если выбранный `python3` уже содержит зависимости, команды можно запускать через него. На текущем компьютере launcher `Uruchom edytor.command` также умеет выбирать готовый Python из окружения Codex; переносимые инструкции не должны зависеть от этого локального пути.

`publish_family.py` создаёт свежий статический пакет просмотра из `Data/` через `build_readonly.py`, копирует сайт в `output/firebase/site` и выполняет `firebase deploy --only hosting --project familytree-9505c`. `--build-only` выполняет только подготовку. Исходные семейные JSON и фото не изменяются.

Не выполнять ручную публикацию одновременно с GitHub Actions: локальный Firebase CLI не участвует в очереди Actions. Дождаться окончания текущего workflow и не запускать новый push до завершения ручной публикации.

Для отдельного переносимого пакета использовать `python3 scripts/build_readonly.py`: папка сайта и ZIP появятся в `output/hosting/familytree-…/`. Сам по себе этот шаг ничего не публикует. `build_html.py` обновляет локальный HTML-снимок, не публикует сайт и не генерирует PDF.

## JSON и языковые файлы в новой рабочей версии

- Основной транспорт браузера по HTTP — `data/tree.json`. Поля с переводами хранятся в `data/tree.pl.json`, `data/tree.ru.json`, `data/tree.en.json`; эти файлы генерируются при сборке сайта (в проекте их нет, локальный редактор отдаёт их из памяти) и не содержат независимо редактируемых родственных связей. Формат опубликованных файлов не изменился при переносе данных в `Data/`.
- Локальный источник переводов — `Data/Information/family-tree.ru.json`, `.en.json` и `.uk.json`. Блок `translation` в них хранит польский текст, с которого сделан каждый перевод. При изменении исходного польского поля его прежний перевод перестаёт применяться до обновления. Если польский файл не менялся вручную, правку текста прямо в RU/EN-файле редактор примет как новый перевод.
- `build_html.py` и `publish_family.py --build-only` готовят JSON и офлайн JS без PDF. Изменения переводов публикуются тем же явным семейным деплоем, что и сведения/фото; обычный push не отправляет локальный источник переводов.
- `hosting-data.json` версии 2 включает контрольные суммы четырёх JSON, офлайн-снимка и фото. `build_hosted.py` принимает только версию 2 (поддержка версии 1 удалена 27.11.2026: live-сайт уже на версии 2). Все размещённые JSON и фото сохраняются без изменения байтов; несовпадение JSON и офлайн-снимка останавливает сборку.
- Гостевой снимок формата v3 (STORY-021, этап A; в production не публиковался): `hosting-data.json` версии 3 содержит всё из версии 2 и `data/view/*` (meta, tree, people.{lang}, details/{lang}/{id}) и `photos/thumb/<sha12>.jpg`; файлы views — те же байты, что отдаёт API (`scripts/static_snapshot.py`, контракт `familyTree/view@1`). `build_hosted.py` принимает версии 2 и 3 (до 5000 файлов), для 3 проверяет по схеме каждый view, `personOrder` и портреты относительно офлайн-снимка и точный состав манифеста, затем SHA-256. Старый сайт (версия 2) после выхода нового кода открывается прежним путём (`data/tree.json`; запрос `data/view/meta.json` даёт 404). `publish_family.py --translations-only` при live-версии 3 останавливается: публикуйте снимок целиком из экспорта (`--bundle`). `data/view/config.json` (публичная web-конфигурация семейного режима, STORY-027) в этапе A не создаётся.
- Интерфейс берёт тексты из `locales/{pl,ru,en}.json`. После изменения словарей выполнить `python3 scripts/build_locales.py`: это обновляет только публичный `web/locale-bundle.js`, необходимый для открытия через `file://`. JSON, запрошенные hosted-страницей, обязательны: ошибка не подменяет реальное дерево примером.

## Пользовательский домен

В Firebase Hosting добавлен `family-tree.vynogradskyi.com`. DNS-запись в GoDaddy:

| Type | Name | Value |
|---|---|---|
| CNAME | `family-tree` | `familytree-9505c.web.app` |

Это подтверждённые значения **этого проекта**, а не универсальный шаблон для другого сайта. При новых требованиях Firebase ориентироваться на записи его мастера подключения. Подтверждающие TXT-записи, если они требуются, сохранять согласно инструкции Firebase. Не менять записи корневого домена, почты или других поддоменов ради этого подключения.

Первоначальная проверка 24.11.2026 подтверждала CNAME и состояния Firebase `HOST_ACTIVE`, `OWNERSHIP_ACTIVE`, но сертификат ещё был `CERT_VALIDATING`. Повторная проверка в этой сессии: `curl` получил HTTP 200 по `https://family-tree.vynogradskyi.com/` с обычной проверкой сертификата, без `--insecure`. HTTPS доступен; внутренний статус сертификата Firebase повторно не запрашивался. Прежние ошибки Safari и отсутствие имени в сертификате относятся к этапу подключения.

Для диагностики:

```sh
dig +short family-tree.vynogradskyi.com CNAME
dig @1.1.1.1 +short family-tree.vynogradskyi.com A
curl --head https://family-tree.vynogradskyi.com/
```

Выпуск сертификата может занять до 24 часов после настройки DNS. Не обходить проверку сертификата и не менять корректную запись только из-за ожидания. [Подключение домена в Firebase](https://firebase.google.com/docs/hosting/custom-domain).

Привязка домена не требует изменения приложения или workflow. Источник данных для CI остаётся на `web.app`, чтобы подключение пользовательского домена не влияло на сборку.

## Проверка результата и откат

- Проверить успешный запуск в [GitHub Actions](https://github.com/vynogradskyi/geneological-tree/actions), просмотр без Edit и без входа, карточку и фото. Проверить меню на телефоне и доступность PDF; API записи на Hosting быть не должно.
- Проверить сохранность `hosting-data.json` и соответствие снимка данным до публикации. Не считать один успешный push доказательством успешного деплоя.
- Для отката Hosting выбрать предыдущий релиз в Firebase Console → Hosting. Откат возвращает и код, и снимок данных/фото этого релиза. Следующий автодеплой возьмёт данные из текущего, в том числе откаченного, live-релиза.
- Если live-данные потеряны, автоматический деплой из code-only репозитория их не восстановит. Восстановить локальные JSON/фото из резервной копии и выполнить явную публикацию через `publish_family.py`.

Первая проверенная автоматическая публикация: коммит `fa979a3`, [успешный запуск 45400507768](https://github.com/vynogradskyi/geneological-tree/actions/runs/45400507768).

## Раскладка и мобильная версия после проверки соответствия

Сборка и браузер используют `web/family-layout.js`; старый размещённый снимок получает новую раскладку при просмотре без изменения семейных записей. Снимки новых явных семейных публикаций уже содержат согласованную геометрию. Старые личные позиции, несовместимые с семейными областями, сохраняются как скачиваемая копия. Поиск и открытие карточки не перестраивают дерево вокруг другого человека.

На мобильной ширине шапка 56 px с safe area, меню и нижняя панель; на десктопе сохраняются панели управления. Новые стили вынесены в `web/responsive.css`. Серверный редактор в Hosting не включается.

Если 1Password SSH-agent временно не подписывает запросы, разрешённую отправку можно выполнить через существующую авторизацию владельца в `gh` (только учётка `vynogradskyi`): сначала проверить аккаунт и `permissions.push`, затем использовать прямой HTTPS URL репозитория и credential helper `gh auth git-credential` только в параметрах этой Git-команды. Не менять remote, не печатать токен и не экспортировать SSH-ключ.

### Публикация только переводов

После окончания Actions можно явно опубликовать подготовленные языковые тексты, сохранив факты и фотографии текущего live-релиза:

```sh
.venv/bin/python scripts/publish_family.py --translations-only --build-only
.venv/bin/python scripts/publish_family.py --translations-only
```

Команда скачивает и проверяет live-снимок/фото по манифесту, накладывает только локальные переводы с совпадающим польским источником, пропускает устаревшие поля и создаёт новые контрольные суммы. Канонические записи и исходные фото live-релиза не заменяются локальными. Если подходящих переводов нет, публикация останавливается. **После выпуска гостевого снимка v3 (STORY-021) `--translations-only` недоступен**: команда останавливается при live-манифесте версии 3, переводы публикуются только целиком из экспорта (`--bundle`). Результат и состав кандидата проверить до отправки; не запускать одновременно с Actions.

Node-проверки запускаются одной командой `node tests/check_viewer.cjs`: синтаксис всех `web/*.js`, языки, семейные области, геометрия, контракты страницы и эталон раскладки. Хранилище `Data/Information` проверяет `tests/test_family_store.py`. Изменение workflow требует OAuth scope `workflow` при push по HTTPS.

### Семейное обновление 25.11.2026

По прямому запросу пользователя выполнена отдельная публикация семейных данных и одобренных портретов: 62 человека, 52 фото, семь поколений, шесть прежних брачных записей. Подготовка — `publish_family.py --build-only`, затем Firebase CLI с повторной проверкой отсутствия активных Actions и изменений live-манифеста. Более новые live-правки и переводы не заменялись: перед сборкой они сверены с рабочим baseline и локальными переводами.

На основном HTTPS-домене проверены HTTP 200, совпадение канонической базы с локальной и SHA-256 всех 57 файлов манифеста, включая 52 фотографии. Все 44 фото предыдущей production-версии сохранили исходные SHA-256. В браузере проверены поиск новой записи, родственные связи и загрузка пяти одобренных портретов из группы. PDF не создавался. Подробный отчёт содержит семейные сведения и хранится только в исключённой из Git папке источников. Последующий code-only деплой должен сохранять этот обновлённый live-снимок.

### Проверенная публикация 24.11.2026

Код до `055722e` отправлен в `main`; [Actions 45492032718](https://github.com/vynogradskyi/geneological-tree/actions/runs/45492032718) успешно выполнил проверки, сборку и деплой. После его завершения выполнен `publish_family.py --translations-only`: опубликовано 1510 переводимых полей/вопросов, пропущенных устаревших записей нет. Канонические 57 записей и SHA-256 всех 44 опубликованных фото совпадают с live-снимком до публикации. Языковые JSON PL/RU/EN совпадают с проверенным кандидатом.

На пользовательском HTTPS-домене во встроенном браузере проверены вход и приветствие заданного аккаунта, выход в гостевой режим без редактирования, три языка, переведённые сведения, нижняя панель, увеличение фото и мобильный экран 390×844. Тестовые правки в production не создавались; PDF не генерировался. Заключительный документационный push также запускает обычную проверку и деплой с сохранением уже опубликованных переводов.


## Локальные настройки отображения семейных блоков

`Data/Project/family-presentation.json` — приватный источник явно подтверждённых предпочтений отображения; он исключён из Git. Синтетический пример формы — `examples/family-presentation.example.json`; его условные ID нужно заменить идентификаторами нужной базы. Версия 1 содержит `layout.adjacentParents`, `layout.before`, `layout.rightBranches` и отдельные `colors`. Родство и брачные статусы из этого файла не выводятся.

`build_html.py` проверяет настройки и передаёт их в общий JS-расчёт Python/браузера как `presentation` внутри снимка. Кодовая CI-сборка сохраняет опубликованный снимок/манифест; локальный файл настроек обычным push не отправляется. Первичная публикация новых настроек требует проверенной явной семейной сборки по процедуре выше, с сопоставлением актуальных live-фактов и сохранностью фото. Не публиковать старые локальные факты ради одного изменения оформления.
