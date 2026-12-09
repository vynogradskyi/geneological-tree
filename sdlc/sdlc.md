# Разработка и статус проекта

Актуализировано: 27.11.2026. Правила — [rules.md](rules.md), эксплуатация и публикация — [deploy.md](deploy.md).

## STORY-037 — comments on family stories — 09.12.2026

In review (not committed, not released to production): platform part done separately (API `GET/POST /stories/{id}/comments`, `DELETE .../comments/{commentId}`, `commentCount` in every story view); this repository is the site part. New `web/story-comments.js`: under the full story "Komentarze (N)", a flat list oldest first (mini card of the author or "Członek rodziny" in `--muted`, date, text through `textContent` with `pre-wrap`, "ty" on one's own, "Usuń" only where the server says `canDelete`, with the confirmation inside the comment), the form (label, counter near 2000 code points, "Wyślij", message at the field, a failure keeps the text and offers "Spróbuj ponownie" with the same comment id), skeletons, an error and an empty state. An unlinked account reads the comments and sees the self-link notice in the place of the form; the form appears at once after the link. The rows of Details and the cards of the tab show the number of comments (0 too, plural accessible name) and follow it after adding and deleting. The list and the unsent text live only in the memory of the open story (`reset()` on leaving, sign-out, another account, a lost right). Limits (server): 2000 code points, 200 comments per story, 30 writes per minute per account. Also: `scripts/editor_validation.py` understands `propertyNames` (the export schema of platform), the panel of a phone on its side follows the visible part above the keyboard (`min-height:0`, the sticky bar gives way while the comment field has the focus), `tests/test_family_source.cjs` no longer stops silently at the block of story writes (two stand-in requests ignored the abort of the time limit). The stories flag in production stays OFF. Not performed: M-STORY-037-01 (real phones). Tests: `tests/test_story_comments_e2e.py` (TC-STORY-037-01..03, 05..08), `tests/test_story_comments.cjs`, `tests/test_family_source.cjs`, `tests/test_data_source.cjs`; TC-STORY-037-04 and the export are in platform. Fixture: `comments` of `tests/fixtures/stories/e2e.json`.

## STORY-036 — tab "Rodzinne historie" with the filter by people — 08.12.2026

In progress (not committed, not released to production): site only; platform is not changed (`GET /v1/family-tree/stories` without `people` already lists every story, newest first, up to 100 per page with `nextCursor`; the site reads all pages once per opening of the tab, at most 20, and filters on the client: a story stays when every chosen person is among its participants). A member whose `/me` says the stories are on gets the switch "Drzewo | Rodzinne historie" (toolbar; first item of the menu on a phone) and the tab (`web/stories-tab.js`, built on the first opening, destroyed with the family page): cards of 30 at a time with "Pokaż więcej", the filter field with chips and the search of "Znajdź osobę", the count with plural forms and "Wyczyść filtr", the texts of the empty family and of an empty filter, skeletons and an error with "Spróbuj ponownie", "+ Dodaj historię" under the heading (a floating button on a phone). The address is `#stories` or `#stories?people=ID1,ID2` (people of the tree, unique, at most 10; Back/Forward read it again). "Wszystkie historie (N) →" in Details opens the tab with the person filter (the temporary list of STORY-032 is gone); a story opened from a card has no person (the way back closes the panel); the editor gets the filter people as participants with "+" (an existing draft wins). The tree is hidden with `display:none` and never redrawn (the observer of its size ignores a hidden tree). A guest, a flag-off account and the `file://` package see no switch, make no request and keep the address. The stories flag in production stays OFF. Not performed: M-STORY-036-01 (iOS Safari), M-STORY-036-02 (keyboard, visual). Tests: `tests/test_stories_tab_e2e.py` (TC-STORY-036-01..08), `tests/test_stories_tab.cjs`, `tests/test_family_source.cjs`; the fixture is `tests/fixtures/stories/tab.json`.

## STORY-035 — marks "@" in the text of a family story — 08.12.2026

In progress (not committed, not released to production): site only; platform is not changed (STORY-029 already validates `{type:'mention', personId, text|null}`, `via` "mention" exactly for the marked people, and computes the saved names). The text of the editor is now a `contenteditable` field (`web/story-mentions.js`): the author's text and marks as atomic `contenteditable=false` objects (blue text on `#e9f0fa`), the model read from the DOM after every change, plain-text paste, Enter as a line break, Backspace/Delete next to a mark erase it whole. "@" and a letter open a `listbox` of the same search as "Znajdź osobę" (portrait or initials, branch band, name, years, kinship hint, line); the button "@ Oznacz w tekście" inserts "@" at the cursor and asks for a name; pressing a mark sets its own text (up to 100 code points) or changes the person. Participants show "@N" for the marks (no cross) or "+"; erasing the last mark removes the person even if added by "+", with a notice and "Przywróć" (mark at the same place, person at the same position). A person whose mark was changed to another person stays only if the button added them. `web/story-write.js` now works with the body as segments, so editing the text of a story with marks keeps the marks (the STORY-033 flattening is gone); the draft is `v 2` (`body`, `plus`; `v 1` is still read). The stories flag in production stays OFF; real-phone keyboards and VoiceOver are not performed (M-STORY-035-01, M-STORY-035-02). Tests: `tests/test_story_mentions_e2e.py`, `tests/test_story_write.cjs`, section 22 of [test-cases.md](test-cases.md).

## STORY-034 — photos of family stories in Cloud Storage — 08.12.2026

In progress (not committed, not released to production): platform (branch `story-034`, worktree) and site. A member who may write stories adds up to 3 photos (JPEG, PNG, WebP, HEIC; 10 485 760 bytes) in the editor: the file goes to the create-only prefix `apps/familyTree/storyIncoming/{uid}/{fileId}` with a progress bar, and the story write (`photos: [{fileId}]`) makes the server check the bytes, strip GPS without touching the pixels, convert HEIC, make a 480 px preview and store both under `apps/familyTree/storyPhotos/{storyId}/{fileId}/`. The site reads them only under the ID token as `blob:` URLs (released at sign-out): a thumbnail with "+N" in the rows of Details and the list, a gallery after the text of the full story that opens the existing photo viewer. A draft keeps only how many photos there were. Removing a photo or deleting a story deletes its objects; abandoned uploads go within 2 days at most (lifecycle rule). Backup and restore take the photos with `--photos-dir`. The stories flag in production stays OFF; the real-phone check (camera, gallery, HEIC) is not performed. Release: [deploy.md](deploy.md), "Story photos (STORY-034)".

## STORY-033 — create, edit and delete a family story — 08.12.2026

In progress (not committed, not released to production): site only. `web/story-write.js` (limits, trimming, request body, failure kinds, per-account draft store) and `web/story-editor.js` (the editor in the Details panel: title, participants added with "+ Dodaj uczestnika", text; sticky action bar on desktop, full-screen with Save at the top on a phone). New stories are written only after the server confirms (`POST /stories`, `PUT /stories/{id}` with `baseVersion`, `DELETE /stories/{id}?baseVersion=`); the story id is generated by the client and reused on a retry. A draft of a new story lives in `localStorage` under `familyTree.storyDraft.<uid>` (title, text, participant ids only; one per account; deleted on sign-out, account change, revoked access, in other tabs and on a guest page). The author edits and deletes own stories and an admin any story (buttons come from the server's `canEdit`); an edit writes no draft and asks "Odrzucić zmiany?" when changed. Errors (network, 5xx, timeout, 403, 409, limits) are shown as text with retry and never end the session by themselves: a 403 makes the page ask `/me` and only a refused `/me` ends the family mode. Platform is not changed. The stories flag in production stays OFF until the owner decides. Details of the read side: STORY-032 (history line).

## STORY-031 — самопривязка аккаунта к карточке — 08.12.2026

В работе (не закоммичено, в production не выпущено): в platform (ветка `story-031`, worktree) — `POST /v1/family-tree/me/link` (только при флаге историй; только свой UID, только без действующей связи, карточка не связана с другим аккаунтом — `409 card_taken`; транзакция с замком карточки `memberLocks/{personId}`; аудит `op: self-link`), команда `npm run family:member -- audit`; на сайте — `web/self-link.js`: в месте раздела «Истории» в Details (слот STORY-032) у аккаунта без связи при `stories:true` пояснение и кнопка «To ja — wybierz kartę», диалог выбора карточки с поиском и мини-карточкой, связь действует без перезагрузки. Места лайка и формы комментария, полная история — с экранами STORY-032/033/037/038.

## STORY-030 — связь аккаунта с человеком дерева — 08.12.2026

В работе (не закоммичено, в production не выпущено): в platform (ветка `story-030`, worktree) — команда владельца `npm run family:member -- link|unlink|show` (связь `apps/familyTree/members/{uid}` только при действующем доступе к дереву, закрытый аудит `apps/familyTree/memberAudit`), эндпоинт `GET /v1/family-tree/me` (`familyTree/me@1`: `personId|null`, `linkSource`, `isAdmin`, `canEditTree`, `stories`; работает независимо от флага историй); на сайте — запрос `/me` при входе (ответ только в памяти вкладки) и общий компонент мини-карточки `web/mini-card.js` с подписью «Член семьи». Экраны, где мини-карточка появится, — STORY-032/037/038; кнопка «Это я» — STORY-031.

## STORY-029 — модель и хранение семейных историй — 07.12.2026

Реализовано (не закоммичено, в production не выпущено): контракт `familyTree/story@1` и выгрузки `familyTree/stories-export@1` — `Data/Information/family-tree-story.schema.json`, синтетика `tests/fixtures/stories/`, тесты `tests/test_story_model.py`, `tests/test_story_privacy.py`; в platform — API `/v1/family-tree/stories` за флагом `FAMILY_TREE_STORIES_ENABLED` (права, связь `apps/familyTree/members/{uid}`, версии, аудит `storyAudit`, каскадное удаление), запрещающие Rules, индекс, команда `npm run family:stories`. Проверено локально: дерево `sh tests/run_all.sh`; platform `check`, `test:rules`, `api:test`, `test:family-stories`, `test:family-tree-api` (кроме одного теста STORY-024, падающего и на чистом HEAD platform). Интерфейс сайта не менялся; назначение связей — STORY-030. Выпуск — [deploy.md](deploy.md), «Семейные истории».

## Новая постановка по процессу ai — 27.11.2026

Подготовлен черновик STORY-018 — дополнить фамилию существующего человека по подписанному скриншоту. Координатор выполнил роли product-manager (дубликаты, привязка записи, четыре критерия) и qa-tester (четыре тест-кейса: три автоматизируемых на синтетических данных и один ручной) по `ai/skills/create-backlog-item/SKILL.md`. Существующая запись найдена read-only в трёх языковых файлах; персональные сведения не перенесены в рабочие Markdown, в задаче дан путь к предоставленному оригиналу. Статус — «Черновик», приоритет не определён; ожидается утверждение постановки владельцем. Вопросов по самому уточнению нет. Код, `Data/`, исходник фото, production и PDF в этом чате не менялись, реализационные тесты не запускались.

## Ревью кода и перенос данных в Data/ — 27.11.2026

По поручению владельца проведено ревью всего репозитория (переход от proof of concept), ветка `refactor/cleanup-and-data-folder`:

- Удалены клиентский вход «Jestem z rodziny» (`web/family-auth.js`, `web/family-users.json` с хешами паролей, `scripts/manage_family_accounts.py`) и связанный браузерный редактор сайта: черновики в IndexedDB по аккаунтам, ZIP-экспорт, JSZip. Сайт — только просмотр; правки — локальным редактором.
- Удалена ручная расстановка карточек (`web/card-layout.js`, меню «Układ kart», Undo/Redo, личные раскладки в localStorage). Перетаскивание над карточкой двигает дерево.
- Мёртвый код: `web/viewer-storage.js`, `scripts/card_metrics.py`, поддержка манифеста v1 в `build_hosted.py`, 54 неиспользуемые строки локалей, неиспользуемые CSS-правила; `responsive.css` переформатирован без изменения правил.
- Данные перенесены в `Data/`: `Information` (family-tree.pl/ru/en.json + схема), `Photos`, `Project` (review, presentation), `Sources`, `Backups`. RU/EN — полные копии, отличаются только текстом; связь с польским источником перевода хранится в блоке `translation`. Модуль — `scripts/family_store.py`, тесты — `tests/test_family_store.py`. Формат опубликованных `data/tree*.json` и фото на Hosting не изменился, CI-сборка совместима с live-снимком.
- Перенос проверен: переводы после конвертации совпадают байт-в-байт по содержанию, снимок дерева на реальных данных совпадает с результатом кода до изменений. Старые файлы, `tmp/`, `output/`, `backups/` и файл паролей прототипа перенесены в `_to_delete/` для ручного удаления.

## Регрессионный набор тестов — 27.11.2026

По поручению владельца qa-tester зафиксировал текущее поведение сайта как эталон, чтобы будущая разработка и ревью его не ломали. Эталоном выбрана рабочая копия на 27.11 (светлая карточка подсвечивает линию, тёмная открывает сведения; эти правки ещё не опубликованы). Добавлены: [test-cases.md](test-cases.md) — 51 регрессионный кейс с ID (автотесты) и 8 ручных проверок, правила поддержки; `tests/test_e2e.py` — 44 браузерных сценария (Playwright/Chrome) на синтетическом дереве `tests/fixtures/e2e/` для десктопа, узкого окна 700×900, 390×844, 320×640 и 844×390, PL/RU/EN, гостя и семейного входа; Node-тесты `test_dates`, `test_contracts` (файлы публикации, id элементов, полнота переводов, `locale-bundle.js`) и `test_layout_golden` с эталоном `tests/golden/e2e-layout.json`; общий запуск `tests/run_all.sh`. В GitHub Actions перед деплоем добавлен шаг с тестами редактора и браузерными тестами: при падении публикации нет.

Проверено в облачной Linux-среде (Chrome, Python 3.13, Node 22): все Node-тесты, 7 тестов сборки, 5 тестов редактора и 44 браузерных теста пройдены. Мутационная проверка: намеренные поломки (даты, клик по карточке, публикация файла, поиск по «ł», экранирование, перевод, отступы карт, пароль, поля смерти у живых, мобильный режим) ловятся тестами. Не проверено: запуск на Mac владельца (нужен `pip install playwright` в `.venv`) и первый прогон в GitHub Actions — он произойдёт при следующем push. Ручные кейсы раздела «Только вручную» в этом шаге не выполнялись; код сайта, семейные данные и production не менялись.

## Новые требования к выбору и раскладке — 27.11.2026

BUG-007 дополнен случаем родителя у края широкой группы детей и удалённого сына: пользователь указал перенос обоих влево, чтобы уменьшить плотный длинный пучок линий. В `sources/backlog/BUG-007/` сохранены ещё два оригинальных снимка (теперь четыре), SHA-256, точные ID, текущие дети/потомки и прежняя версия постановки. В критерии и дизайн-правила добавлено, что перемещаться может и родительский блок, а не только дети к его прежней координате. Статус задачи сохраняется «Готово к реализации»; проверка в приложении и исправление геометрии здесь не выполнялись.

Добавлены STORY-017 — подсветка прямых предков/потомков выбранного ID и родительских линий — и BUG-007 — устранить уплотнение детей разных семей к основной персоне, размещать их под собственными родителями. Обе постановки готовы к реализации, приоритет не определён; уточнены соответствующие разделы `design-rules.md`. Десять человек из примера пользователя сопоставлены с постоянными ID и входят в текущую восходящую линию; пример и снимок наблюдения хранятся вне Git в `sources/backlog/STORY-017/example.json`. Два референса BUG-007 и SHA-256 сохранены в `sources/backlog/BUG-007/`. Это подготовка документации: подсветка не реализована, причина дефекта в коде не исследовалась, код, геометрия, данные, фото и production в этом чате не менялись. Задачи не зависят от общего backend и не возобновляют отложенную STORY-011.

## Общая platform и границы интеграции — 27.11.2026

По прямому запросу пользователя закреплены два контекста: публичный Hosting дерева `familytree-9505c` на Spark и отдельный общий backend `vynogradskyi-platform` на Blaze в репозитории [platform](https://github.com/vynogradskyi/platform). Google-вход, Firestore `(default)` в `europe-west1`, общий TypeScript-клиент и ACL по UID реализованы в platform. 26.11 выпущены только Firestore Rules с резервной копией и проверкой SHA-256; 27.11 первый Google-аккаунт владельца получил `enabled: true`, `globalRole: admin`, значения прочитаны обратно. Исправлена CLI-авторизация Firestore через OAuth2Client. 18 unit-тестов и 17 эмуляторных сценариев прошли [CI 45976265806](https://github.com/vynogradskyi/platform/actions/runs/45976265806). Локальная страница — `http://localhost:5173`; она не является опубликованным хабом.

В platform поддерживаются `familyTree` и `todo`, роли `viewer/editor`, глобальный `admin`; неизвестные инструменты/коллекции закрыты. У сайта своя сессия Google-входа. CV, PDF и публичное дерево не требуют аккаунта. Другие реальные семейные назначения не выполнены; примеры ролей жены/мамы/ребёнка не являются выданным доступом. Email и UID владельца в документы/Git не включаются.

**Состояние дерева:** текущий production по-прежнему использует клиентский прототип и статический семейный снимок. Общий Google-вход в дерево не внедрён, приватные контакты/истории/фото не перенесены. Наличие платформы не закрывает STORY-010, STORY-011 или EPIC-001/EPIC-002. Последняя проверка platform не обнаружила Storage bucket; актуальность проверять перед следующей задачей, не создавать его повторно по старому отчёту.

**Следующий возможный этап:** отдельная интеграция дерева с общим Google-клиентом и `familyTree`-правом, сохранение IndexedDB/ZIP-черновиков и ясное разделение локального/общего сохранения. Перед задачей сверить статус и получить соответствующее поручение: STORY-011 с каталогом/фото отложена пользователем 27.11 и не возобновляется этой записью. Доменные коллекции, конфликты, миграция и публикация выполняются по своей постановке.

Карта владения кодом, источник истины и порядок следующих этапов находятся в [firebase-backend-plan.md](firebase-backend-plan.md); общие правила разработки platform — в её [sdlc.md](https://github.com/vynogradskyi/platform/blob/codex/platform-foundation/sdlc.md), её выпуск — в [docs/deploy.md](https://github.com/vynogradskyi/platform/blob/codex/platform-foundation/docs/deploy.md). Исторические записи ниже описывают дату своей проверки, а не текущее отсутствие backend.

## Новые постановки — 27.11.2026

Добавлена STORY-016 — новая боковая ветвь по двум фотографиям схемы и пяти подписанным портретам. В исключённой из Git папке `sources/backlog/STORY-016/` сохранены семь оригиналов, SHA-256, первичные выписки, шесть локальных кандидатов, опорные ID, вопросы, четыре прямых ответа и история прежней гипотезы. Подтверждены цепочка к основной персоне, два года рождения, сестринство вместо материнства, разделение фамилий молодой родственницы и идентичность уже существующей опорной женщины. Статус — «Готово к реализации» в подтверждённом объёме; полная расшифровка схем и проверка неуверенных чтений остаются работой исполнителя. Это подготовка, не импорт: основные данные/review, связи, фото, production и PDF здесь не менялись.

Добавлена STORY-015 — исправление полной даты рождения и первого имени, снятие ошибочного отцовства с сохранением матери, первая супруга и мать двух существующих записей, новые портретные источники и прямая замена фото ребёнка. В исключённой из Git папке `sources/backlog/STORY-015/` сохранены девять оригиналов, SHA-256, карта ID/прежних значений, один новый кандидат, действия и прямые ответы. Q01/Q02 разрешены: полная дата подтверждена, прежние отчество и девичья фамилия переименовываемой записи сохраняются, не подтверждая неизвестного отца. Статус — «Готово к реализации». История прежних STORY-007/BUG-006 остаётся историей; новое уточнение выполняется отдельно. Основные семейные данные/review, фото, код, production и PDF здесь не менялись.

## Новые постановки — 26.11.2026

Добавлена STORY-014 — супруга существующего родственника, дата рождения и индивидуальное фото из подписанного источника. Точные сведения, соответствие постоянному ID мужа, два исходника и SHA-256 сохранены вне Git в `sources/backlog/STORY-014/`. Собственная фамилия женщины и родительство не выводятся из брака; одноимённые люди с другими датами не объединяются. Статус — «Готово к реализации». Основные семейные данные/review, отношения, фото, production и PDF в этом чате не менялись.

Добавлена STORY-013 — новая запись подтверждённой матери существующей родственницы, дата/место рождения и индивидуальное фото. Точные сведения, ID дочери, прямое уточнение материнства и три исходных файла с SHA-256 сохранены вне Git в `sources/backlog/STORY-013/`. У дочери в текущей базе мать не указана; отец сохраняется, брак не выводится из родительства. Статус — «Готово к реализации». В этом чате основная база/review, связи, фото, production и PDF не менялись.

Добавлена и дополнена STORY-012 — пять полных дат рождения из прямых уточнений пользователя. Подтверждение, точные ID, прежние значения и исходная цитата сохранены в исключённом из Git `sources/backlog/STORY-012/birth-dates-confirmation-20261126.json`. Все годы совпадают с прежними, требуется дополнить день и месяц. Статус — «Готово к реализации», повторное подтверждение не требуется. Это постановка для исполнителя: основные семейные данные/review, фото, приложение, production и PDF здесь не менялись.

Добавлена STORY-011 — серверная часть, база и перенос существующих фотографий в облачное хранилище по Firebase-плану. Постановка готова к подготовке и тестовой реализации; параметры production-ресурсов и доступа выбираются перед соответствующими действиями. Включены каталог дерева/метаданные в базе, карта и проверка файлов по SHA-256, сохранение публичного просмотра и защищённых семейных данных, восстановление и совместимость деплоя. Задача обеспечивает основу STORY-010 и EPIC-001/EPIC-002, не декомпозируя и не закрывая эпики. Уточнение объёма внесено в `firebase-backend-plan.md`. Только документация: сервер, база, Auth/Storage и billing не настраивались, фото не переносились, production и PDF не менялись.

В беклог добавлены STORY-008 (скрытие отдельных полей даты/места смерти у подтверждённо живых), STORY-009 (источники через ⓘ с наведением, клавиатурой и нажатием) и STORY-010 (Facebook, Instagram, телефон, WhatsApp, Telegram в секции контактов). Все постановки готовы к реализации; STORY-010 зависит от защищённого серверного доступа и семейного членства. Пользователь прямо выбрал видимость контактов только семье; публичная временная копия недопустима. В `design-rules.md` закреплены требования, два референса сохранены вне Git в `sources/backlog/STORY-008/` и `STORY-009/`. Подготовлена только документация: интерфейс, данные, backend, production и PDF не менялись; предыдущие результаты задач сохраняются.

## Инструкция перехода к Firebase backend от 26.11.2026

По запросу пользователя подготовлена [инструкция перехода](firebase-backend-plan.md) к Authentication, Cloud Firestore и Cloud Storage для настоящего семейного входа, общих историй, фотоархива и связей материалов с постоянными ID людей. Описаны действия владельца в Console, задачи разработчика, сохранение браузерных черновиков, проверка прав, резервирование и выпуск с сохранением текущего Hosting-процесса. Параметры видимости и ролей отмечены как предложения до выбора владельцем. Общее редактирование самого дерева выделено отдельно; EPIC-001 и EPIC-002 не декомпозировались и сохраняют прежний статус.

Подготовлена документация; настройки Firebase, billing, код, семейные материалы и production не менялись. Актуальные требования сверены с официальной документацией Firebase; фактическое состояние Console в этом шаге не проверялось. Выполнены проверка локальных ссылок и `git diff --check` для добавленной документации.

## BUG-006 — исправление родства и поколения, 25.11.2026

По последующему прямому уточнению пользователя исправлены пять семейных записей: ошибочное братство заменено отцовством, добавлена подтверждённая отцовская связь для второго человека и снято ошибочное материнство для двух детей. Неизвестные матери остаются неизвестными; прежние ответы сохранены в истории с отметкой о замене. Персональные подробности и ответы находятся только в локальном пакете источников.

Ветка переместилась на одно поколение вниз за счёт исправления данных. Указанные пользователем ровесницы стоят на одном уровне; код раскладки, даты и назначения фото не менялись. Сохранены 76 человек, 67 портретов, семь поколений и шесть брачных отношений. Перед применением созданы резервная копия и проверенный live-снимок; более новые production-правки не обнаружены.

Пройдены проверки схемы, ссылок, циклов, возрастов, геометрии, отсутствия наложений карточек и сохранности всех фото/PDF. Локально и на production в браузере проверены горизонтали поколений, сведения и загрузка фото. После явной публикации Firebase все 72 файла основного HTTPS-домена совпали с кандидатом по SHA-256. PDF не пересоздавался, семейные материалы в Git не включались.

## STORY-007 — публикация подтверждённых дополнений, 25.11.2026

По прямому поручению пользователя STORY-007 выполнена и опубликована: добавлены 14 записей без дублей, всего 76 человек, 67 портретов и семь поколений. Назначены 11 портретов из индивидуальных источников и три групповых обрезки после явного подтверждения позиций, показа превью и одобрения пользователем. Все назначения завершены. Ответы, контрольные суммы кадров, постоянные ID и подробный результат хранятся только в локальном пакете источников.

До применения создана резервная копия и сверены актуальные production-факты, переводы, настройки отображения и фотографии. Подтверждённые связи имеют приоритет над отвергнутыми гипотезами; неизвестные сведения не заполнены догадками. Сохранены все 19 оригиналов, 53 прежних портрета, прежние записи и шесть брачных отношений. PDF не пересоздавался, семейные материалы не добавлялись в Git.

Проверены схема, уникальность ID, ссылки, взаимное братство, отсутствие циклов, связность, поколения, возраст и отсутствие дублей. Пройдены `node tests/test_card_layout.cjs` и семь проверок `tests/test_hosted_build.py`. В браузере проверены новые карточки, поиск и ключевые связи на PL/RU/EN; production проверен на десктопе и при 390×844, все три одобренных групповых портрета загружены. Все 72 файла итогового production-манифеста совпали с проверенным кандидатом по SHA-256. Публикации выполнены локально через Firebase после завершения Actions; автодеплой кода сохраняет этот снимок.

## Подготовка беклога — 25.11.2026

Добавлены две отдельные эпики по идее пользователя: `EPIC-001` — семейные истории с привязкой к нескольким людям и показом в Details каждого участника; `EPIC-002` — общий фотоархив с ручными отметками людей и показом снимка в их Details. По прямому уточнению пользователя на стори не разбивались. Статус обеих — «Черновик», приоритет не определён. Зафиксированы цели, сценарии, границы и открытые решения о видимости и правах; общее хранение и проверяемый семейный доступ относятся к будущей фазе, текущий браузерный прототип их не обеспечивает. Целевое поведение отражено в `design-rules.md`. Подготовлена только документация; реализация, семейные материалы и production не менялись.

Добавлена и дополнена `STORY-007` — пакет семейных сведений и портретов. В исключённой из Git папке `sources/backlog/STORY-007/` 19 оригиналов и 14 локальных кандидатов с подписанными либо прямо подтверждёнными именами и источниками фото; есть SHA-256, выписки, ответы, вопросы и история. Последними ответами пользователь подтвердил точную существующую запись для братства и личность детского фото; правый участник группового снимка исключён из объёма дерева. Q12/Q14 разрешены, Q13 закрыт. Прежнее чтение сыновства опорной матери снято, её дата рождения сохраняется. Пять статусов жизни подтверждены. Статус — «Готово к реализации» в подтверждённом объёме; неизвестные сведения не заполняются догадками, групповые обрезки назначаются после одобрения. Постоянные ID не выделялись, основные семейные данные/review, фото, раскладка, production и PDF в этом чате не менялись.

Добавлены три постановки: `BUG-004` — перенести указанную боковую ветку вправо, сохранив выравнивание и устранив пересечения с соседней семьёй; `BUG-005` — поменять двух сестёр местами для соседства жены с мужем; `STORY-006` — убрать три постоянных служебных блока с основного экрана, сохранив действия в настройках и сообщения о браузерном сохранении в редакторе. Все готовы к реализации, приоритет не определён. Точные ID и исходные снимки находятся в исключённых из Git `sources/backlog/BUG-004/`, `BUG-005/`, `STORY-006/`. Общие правила уточнены в `design-rules.md`. В этом чате перестановки и удаление блоков не выполнялись, код, семейные данные, фото и публикация не менялись.

Добавлена `STORY-005` — сблизить карточки указанных пользователем родителей общих детей и выделить внешнего родителя отдельным цветом от соседней родовой семьи. Точное уточнение, постоянные ID и исходный скриншот сохранены в исключённой из Git папке `sources/backlog/STORY-005/`. В `design-rules.md` уточнены соседство семейного блока и отдельная цветовая метка боковой линии без выдуманных предков или брака. Постановка готова к реализации, приоритет не определён; раскладка, цвета, код, семейные данные и публикация здесь не менялись. Закрытые BUG-001 и STORY-001 сохраняют статус; новое требование проверяется отдельно.

Добавлена `STORY-004` — мягкие цветовые области за карточками с постепенным смешением к основной персоне. Это дополнение к уже опубликованной STORY-001; её закрытый статус сохранён. В `design-rules.md` добавлен раздел «Цветовые области за карточками», в чате подготовлено отдельное превью. Постановка готова к реализации, приоритет не определён. Код сайта, семейные данные/фото, production, PDF и печатный комплект на этом шаге не менялись; поведение и производительность реализации не проверялись.

Добавлены `BUG-003` — после выбора русского карточки остаются на польском (сообщено пользователем, в этом чате не воспроизводилось), и `STORY-003` — шкала поколений слева. Обе постановки готовы к реализации, приоритет не определён. В `design-rules.md` уточнено применение языка к карточкам и открытым сведениям и добавлены требования к шкале. Эти задачи здесь не реализовывались; код, переводы, семейные данные и публикация этим этапом не менялись.

По решению пользователя этот чат используется для стори, багов и обновления правил дизайна и разработки; реализацию выполняет другой агент. Единый реестр, статусы и шаблоны — в [backlog.md](backlog.md). Подготовлены `BUG-001` (выравнивание ребёнка под родителем или парой) и `BUG-002` (подтверждённо живые люди: `...` вместо `?`), `BUG-001` готова к реализации, `BUG-002` исправлена и опубликована; приоритет не определён. Изменение документации не меняет проверенный статус приложения от 24.11.2026 и не запускает реализацию или публикацию.

Для `BUG-001` в `design-rules.md` добавлено решение пользователя от 25.11.2026 о вертикальном выравнивании; пять примеров проблемы и целевой шестой снимок сохранены в `sources/ui/child-alignment-20261125/`. Для `BUG-002` четыре снимка и прямое подтверждение пользователя для 14 постоянных ID сохранены в `sources/backlog/BUG-002/`; сверка локальной базы показала 11 неизвестных статусов и три уже подтверждённых, дат смерти у них нет. При подготовке постановки семейные записи не менялись; последующее исправление `BUG-002` описано ниже. Все материалы с персональными сведениями остаются вне Git. Новое правило выравнивания ещё не реализовано; историческая запись о соответствии правилам от 24.11.2026 его не покрывает.

Перед реализацией исполнитель читает задачу, обязательные документы проекта и связанные задачи. После работы вносит фактический результат и проверки в задачу, существенные изменения статуса — в этот файл. Статус «Готово к реализации» означает полноту постановки; начало работы определяется поручением исполнителю. Публикация учитывается отдельно по `deploy.md`.

25.11.2026 добавлена `STORY-002`: присланный пользователем портрет для конкретной карточки без фото. Точный ID, подписанное имя, подтверждение принадлежности и три исходных вложения сохранены в исключённой из Git папке `sources/backlog/STORY-002/`. Задача готова к подготовке обычной обрезки без ИИ; назначение допустимо после показа и одобрения конкретного варианта согласно `rules.md`. В этом чате обрезка и назначение не выполнялись, семейные данные и печатные материалы не менялись.

## Текущая фаза

Отдельное прямое поручение пользователя от 25.11.2026: подготовить печатные карточки для школьной аппликации на A3 или больше. Сначала согласовать дизайн щита из колючих ветвей плюща с чёрно-белым фото и подписью; после утверждения подготовить PDF с карточкой каждого человека и отдельную схему размещения для ручного соединения. Это поручение относится к печатным материалам и не меняет объём сайта или порядок его публикации.

Первый макет создан встроенным imagegen и сохранён в исключённой из Git папке `output/print-cards/design-v1/` вместе с промптом и двумя визуальными референсами. Пользователь одобрил базовое направление и четыре декоративных варианта: ворон, роза, кольцо и свисающие часы на цепочке. Четыре отдельных PNG с промптами сохранены в `output/print-cards/variants-v1/`; чистые рамки для печати - в `output/print-cards/frames-v1/`. Реальные портреты генератору не передавались.

По прямому запросу пользователя создан печатный комплект для всех 62 человек. Уточнение пользователя: длинная сторона карточки не больше примерно половины игральной карты; в текущем экспорте выбраны 30 x 42 мм, 36 мест на A4 (6 x 6), всего два листа. Четыре типа случайно перемешаны с сохранённым назначением: 16 воронов, 16 роз, 15 колец, 15 часов. Мотивы не обозначают семейные сведения. Использованы 52 назначенных фото в чёрно-белом виде без новой обрезки, для десяти записей без фото - нейтральные заглушки. Польские имена, девичьи фамилии, годы, неизвестные даты и подтверждённый статус жизни сохранены; полные даты и уточнения вынесены в инструкцию.

Результат находится в исключённой из Git папке `output/pdf/family-cards-v1/`: `cards-30x42mm-A4.pdf` (2 страницы A4), `assembly-instructions.pdf` (6 страниц A4, русский текст, схема, номера, координаты и таблица родителей), `placement-plan-A1-100percent.pdf` (один лист A1, 841 x 594 мм, план в натуральную величину). Для всей аппликации выбрана горизонтальная основа A1; карточки печатать на A4 в масштабе 100%, контрольный отрезок 50 мм. Машиночитаемый индекс, назначения рамок, снимок источника и генератор хранятся локально рядом с материалами, не в публичных данных.

Проверены полнота и уникальность всех 62 карточек, 52 фото, 65 родительских связей, шесть брачных записей и четыре дополнительных связи родства без общего записанного родителя. В печатной расстановке нет пересечений карточек, стороны родителей и разделение ветвей сохранены; одиночный ребёнок выровнен под родителем или серединой пары. PDF отрендерены Poppler и просмотрены; минимальный кегль на мини-карточке 4,4 pt, подписи и номера разведены с ветвями. Физическая пробная печать не выполнялась. Канонический JSON и оригиналы фото не изменялись, прежний PDF не перезаписывался; приложение и публикация не затронуты.

Сайт — публичный просмотр только для чтения (клиентский вход и браузерные черновики удалены 27.11.2026). Правки и фото — локальным редактором в `Data/`; публикация семейных обновлений выполняется отдельно.

24.11.2026 пользователь разрешил сверить реализацию со всеми новыми правилами, исправить несоответствия без дополнительных подтверждений и после завершения выполнить push. Требования из `design-rules.md` реализованы и опубликованы; результат проверен отдельно от коммитов, см. итог публикации ниже.

## Краткий статус

| Область | Проверенный результат |
|---|---|
| Семейные сведения | Локально и в production: 62 человека, 7 поколений, 6 брачных записей; семейное обновление опубликовано 25.11.2026 |
| Фото | Локально и в production: 52 назначенных фото; прежние оригиналы и 44 фото предыдущего live-релиза сохранены |
| Просмотрщик | Поиск, карточки, переходы по родственникам, увеличение фото, панорамирование и масштаб |
| Расположение карточек | Только автоматическая раскладка `web/family-layout.js` и настройки `Data/Project/family-presentation.json`; ручная расстановка удалена 27.11.2026 |
| PDF | Скачивание рендера из браузера кнопкой Pobierz PDF; автоматическая генерация после каждого обновления отключена |
| Локальный редактор | Изменение сведений и фото на PL/RU/EN, проверки, резервные копии в `Data/Backups`; сохранение в `Data/` |
| Новая версия | Сайт только для чтения; клиентский вход и браузерные черновики удалены 27.11.2026 |
| Репозиторий | Только код, схема, синтетические примеры и документация; реальные записи и фото исключены |
| Firebase | Статический сайт опубликован на <https://familytree-9505c.web.app> |
| CI/CD | Push в main и workflow_dispatch; [проверенный запуск 45492032718](https://github.com/vynogradskyi/geneological-tree/actions/runs/45492032718) завершён успешно |
| Контрольная точка кода | `055722e` — семейный прототип, PL/RU/EN, портретные карточки, мобильный интерфейс и рекурсивная раскладка; данные/фото сохранены |
| Домен с дефисом | `family-tree.vynogradskyi.com`: повторная проверка HTTPS 24.11.2026 вернула HTTP 200 с обычной проверкой TLS |

Это снимок статуса на указанную дату. Завершённость HTTPS пользовательского домена и будущих деплоев проверять повторно. Открытые вопросы по родственникам хранятся в локальном `family-tree-review.json`; не копировать личные сведения в публичную документацию.

## Карта проекта

| Файлы | Назначение |
|---|---|
| `index.html`, `web/app.js`, `web/styles.css`, `web/dates.js` | Основной интерфейс и отображение дат |
| `web/card-metrics.js`, `web/card-view.js` | Общие размеры карточек и оформление |
| `web/editor.js`, `web/editor-storage.js` | Форма правки и доступ к данным: запись только через локальный сервер, иначе read-only |
| `web/data-loader.js`, `web/example-data.js`, `examples/` | Локальная загрузка и синтетический пример для чистого checkout |
| `web/family-layout.js`, `web/line-routing.js`, `scripts/layout_runner.cjs`, `scripts/genealogy_layout.py` | Единая раскладка семейных областей и линий в браузере и сборке |
| `web/responsive.js`, `web/responsive.css` | Мобильное меню, поиск, нижняя панель и перенос существующих контролов |
| `scripts/family_store.py` | Хранилище `Data/`: три языковых JSON, пути фото, атомарная запись |
| `scripts/build_html.py` | Снимок для просмотрщика и миниатюры |
| `scripts/editor_server.py`, `scripts/editor_validation.py` | Локальный сервер редактирования и проверки |
| `scripts/readonly_assets.py`, `scripts/build_readonly.py` | Код-only состав просмотрщика и локальный пакет с настоящими данными |
| `scripts/build_hosted.py` | CI-сборка с сохранением уже опубликованных данных/фото |
| `scripts/publish_family.py` | Явная публикация локальных семейных обновлений |
| `Data/Information/family-tree.schema.json` | Структура записей всех трёх языковых файлов |
| `.github/workflows/firebase-hosting.yml`, `firebase.json`, `.firebaserc` | Автодеплой и Hosting |
| `web/vendor/` | Локально поставляемые браузерные библиотеки и лицензии |

## Порядок работы

1. Прочитать `rules.md`, текущий статус и нужный раздел `deploy.md`; проверить `git status`. Сохранять чужие незакоммиченные изменения.
2. Определить тип задачи: изменение кода, уточнение семейных данных, работа с фото или публикация. Не смешивать публикацию сведений с обычным push кода.
3. Вносить ограниченное изменение. При неоднозначном родстве, написании имени, дате или принадлежности фото запросить уточнение у пользователя; неизвестное оставить неизвестным.
4. Для семейных обновлений сохранить источники, постоянные ID и согласованность ссылок; обновить локальный HTML-снимок при необходимости. PDF строить по явному запросу либо кнопкой пользователя.
5. Выполнить проверки, подходящие к изменению, и кратко записать результат. Не запускать полную сборку или публикацию ради правки документации.
6. Перед коммитом проверить, что в него входят только разрешённые файлы. Push в `main` запускает production-деплой даже для документационных коммитов: учитывать этот эффект при отправке.
7. После публикации дождаться успешного результата, проверить сайт и сохранность сведений. Обновить статус, если он существенно изменился.

Новые ветки по умолчанию называются `codex/<описание>`. Git использует SSH-агент 1Password; приватный SSH-ключ не экспортировать. Идентификаторы проекта и имя секрета — конфигурация; значение секрета — только в защищённом хранилище.

## Проверки по области изменения

| Изменение | Проверка |
|---|---|
| Просмотрщик / read-only | `node tests/check_viewer.cjs`; в браузере проверить карточку, фото, отсутствие Edit и входа |
| Хранилище `Data/` | `python3 tests/test_family_store.py` |
| Сборка / сохранность размещённых материалов | `python3 tests/test_hosted_build.py` |
| Редактор / валидация / сохранение | `python3 tests/test_editor.py` с установленными Python-зависимостями |
| Любые изменённые исходники и Markdown | `git diff --check`, просмотр diff и состава коммита |

Тесты используют синтетические данные. Не добавлять настоящие фото или семейные записи как fixtures.

Последняя проверенная база: 6 тестов hosted-сборки, 5 тестов редактора/публикации, 468 случаев расстановки/границ и проверки PBKDF2, локализации, семейной раскладки, архива и геометрии; успешная CI-сборка и публикация. В production проверены гостевая карточка, полноразмерное фото, семейный вход и PL/RU/EN. Первый CI-run также сообщил предупреждение о Node.js 20 внутри checkout/setup-node actions: runner выполнил их на Node.js 24, деплой прошёл. Node.js для приложения/CLI в workflow задан как 22; предупреждение относится к runtime самих actions.

## План следующей фазы — запрос 24.11.2026

Статус: все три задачи реализованы отдельными коммитами: `f2ef74a` — семейный вход, `e1ff2e0` — JSON и языки, `6cbc765` — портретные карточки. После проверки новых дизайн-правил внесены дополнительные исправления и выполнена публикация. Подробные записи этапов ниже сохраняют историю локальных проверок; актуальный результат — в разделе «Итог публикации».

### Задача 1. Прототип семейного входа и браузерное редактирование

Ожидаемое поведение:

- Любой посетитель может просматривать дерево без входа.
- Вверху есть кнопка «Я из семьи», открывающая форму логина и пароля.
- Используются несколько заранее созданных аккаунтов без публичной регистрации; у аккаунта есть логин, имя и фамилия.
- После входа справа вверху показано «Привет, Имя Фамилия» и доступен выход.
- Член семьи может редактировать карточки, дополнять сведения и загружать фотографии. В выбранном прототипе правки и новые фото сохраняются в этом браузере и доступны для ZIP-экспорта. Общее сохранение для других посетителей и устройств относится к будущей серверной версии.

Порядок выполнения:

1. **Способ входа выбран: клиентский прототип из JSON.** Публичный JSON в составе сайта содержит логины, отображаемые имена и стойкие хеши паролей с индивидуальной солью. Проверка выполняется в браузере. Она даёт условный доступ к интерфейсу редактора и может быть обойдена. Серверная аутентификация и общее хранилище в этот этап не входят.
2. **Подготовить аккаунты и вход.** Согласовать список логинов и отображаемые имена; исходные пароли не помещать в Git или документацию. Реализовать форму, ошибки входа, состояние сессии, приветствие и выход. Не добавлять публичную регистрацию.
3. **Подключить редактор карточек.** Использовать существующие поля, проверки родства и дат и браузерное хранилище локального редактора. Гостю показывать просмотр; после входа открывать редактирование. Выход скрывает редактор; сохранённые черновики не должны пропадать. Этот режим не должен обращаться к API серверной записи.
4. **Подключить загрузку фото и сохранение.** Проверять формат и размер, сохранять оригиналы в браузерном хранилище и дать ZIP-экспорт сведений и новых фото. Групповые портреты назначать по существующему правилу после одобрения обрезки. Явно подписать, что изменения сохранены в этом браузере и не опубликованы. Сохранить существующую обработку устаревших браузерных черновиков после обновления исходного снимка.
5. **Проверить и подготовить публикацию.** Проверить гостя, неверный и верный пароль, приветствие, выход, перезагрузку, локальное сохранение, загрузку фото и ZIP-экспорт. Проверить, что браузерные черновики не изменяют общий снимок сайта и не исчезают при выходе. Публикация остаётся отдельным шагом; сервер и платные сервисы не подключаются.

Критерий готовности выбранного прототипа: кнопка входа, заранее созданные аккаунты, приветствие и выход работают; редактор доступен через интерфейс после входа; локальные сведения и фото переживают перезагрузку и экспортируются в ZIP; общий сайт автоматически не меняется. Для будущего общего редактирования отдельно потребуется серверная проверка прав, защита от конфликтов, резервное копирование и сохранность правок при деплое.

Статус задачи 1 на 24.11.2026: реализована локально в рабочей ветке. Добавлены три заданных пользователем аккаунта, PBKDF2-SHA256 (600 000 итераций, индивидуальная соль), форма входа, приветствие, выход и сессия вкладки. Тестовый demo удалён из исходников. Браузерные черновики отделены по логину; гость всегда читает исходный снимок, выход не удаляет черновик. Hosted-пакет включает клиентский редактор и ZIP-экспорт, но не включает сервер или API записи. Локальный редактор проекта сохраняет прежний режим работы.

Проверено на синтетических данных: неверный/верный пароль, редактирование, сохранение после перезагрузки и повторного входа, возврат гостя к исходным данным, загрузка PNG и ZIP с JSON/фото. Пройдены 5 тестов hosted-сборки, 468 проверок расстановки и проверка совместимости PBKDF2 с Web Crypto. Реальные семейные сведения и фотографии не изменялись; PDF не создавался.

### Задача 2. JSON и языки PL / RU / EN

Ожидаемое поведение: переключатель польского, русского и английского меняет интерфейс и текстовые сведения дерева без потери текущего просмотра. Выбранный язык сохраняется в браузере. JSON загружаются вместе с ресурсами сайта, реальные семейные сведения остаются вне Git.

Порядок выполнения:

1. **Согласовать структуру JSON.** Предлагается единый `data/tree.json` со стабильными ID, родством, датами и путями фото; `data/tree.pl.json`, `data/tree.ru.json`, `data/tree.en.json` для языковых текстов; `locales/pl.json`, `locales/ru.json`, `locales/en.json` для интерфейса. Это проект структуры, окончательная схема будет определена после задачи 1. Не дублировать независимо редактируемые связи и даты в трёх языковых копиях.
2. **Перевести загрузку со снимка JS на JSON.** Сейчас просмотрщик использует `web/family-data.js`; обновить загрузчик, схему, сборку, контрольные суммы, резервное копирование и CI с сохранением существующих данных и фото. Отдельно учесть локальное открытие через `file://`: загрузка JSON должна иметь поддерживаемый локальный сценарий.
3. **Подготовить переводы.** Перевести кнопки, формы, ошибки, карточки, подписи родства, места и примечания. Сохранить утверждённые варианты имён; неоднозначные написания уточнять. Если перевода нет, показывать польский текст и не придумывать сведения. Источники и цитаты сохранять с исходным текстом.
4. **Добавить переключение и языковые правки.** Переключение обновляет карточки, поиск, приветствие и редактор. Определить, как редактируется языковое поле и помечается устаревший перевод после изменения исходного текста. Польский — исходный язык и значение по умолчанию, если пользователь не выберет другое.
5. **Проверить все три языка.** Проверить одинаковые ID, связи и даты, полноту ключей, запасной польский текст, поиск, сохранение выбора и работу редактора. PDF не пересоздавать автоматически; при явном экспорте предусмотреть выбранный язык.

Критерий готовности: три языка работают для интерфейса и сведений, смена языка не меняет родство или данные, сохранение не создаёт расходящихся копий дерева, сборка и деплой сохраняют все JSON и фото.

Статус задачи 2 на 24.11.2026: реализована локально. HTTP-страница загружает `data/tree.json` и `data/tree.pl.json`, `data/tree.ru.json`, `data/tree.en.json`; интерфейс использует `locales/pl.json`, `locales/ru.json`, `locales/en.json`. Для `file://` сохранён JS-снимок и автоматически собранный из JSON словарь интерфейса. Переключение языка сохраняется в браузере; имена и исходные цитаты не переводятся автоматически. Текстовые переводы проверяются по исходному значению каждого поля; устаревший перевод заменяется польским текстом с сообщением.

Редактор сохраняет перевод отдельно от канонических польских записей; даты, фото и связи остаются общими. ZIP включает канонические записи, `family-translations.json`, языковые JSON и офлайн-снимок. Локальный сервер также сохраняет переводы с резервной копией и проверкой конфликта. Манифест Hosting версии 2 проверяет все JSON и фото; CI поддерживает безопасное преобразование старого JS-снимка и сохраняет новый комплект без изменения байтов. Переводы 57 человек и 14 открытых вопросов подготовлены в локальном `family-translations.json`, исключённом из Git. Для их публикации потребуется явная публикация семейных данных; code-only CI не получает локальные переводы.

Проверено: PL/RU/EN в браузере, независимое сохранение русского текста, неизменность английского и польского вариантов, синтаксис JS, 6 проверок hosted-сборки, 2 интеграционных теста локального редактора, тесты локализации/PBKDF2 и 468 случаев расстановки. Локальный пакет собран с 57 людьми и 44 фото; публикация и PDF не выполнялись. Семейный вход и выбор языка на мобильной ширине помещены в меню; отдельная мобильная переработка остаётся в backlog.

### Задача 3. Переформатировать карточки по скриншоту

Добавлена пользователем 24.11.2026. Референс сохранён локально в `sources/ui/card-layout-reference-20261124.png`; файл содержит семейные фото и сведения, исключён из Git. Скриншот используется как образец оформления, а не как источник новых сведений о родственниках.

Ожидаемое оформление:

- Узкие вертикальные белые карточки одинакового размера, скруглённые углы, тонкая светлая рамка и деликатная тень.
- В верхней части — крупная область фотографии с едиными отступами. Снимок помещается с сохранением пропорций; при отсутствии фото — спокойный светлый фон, инициалы и локализованная подпись «нет фото».
- Под фото — имя и фамилия по центру, жирным шрифтом, с переносом по строкам; ниже — девичья/предыдущая фамилия и краткие дополнительные сведения менее заметным текстом.
- Даты рождения и смерти — в нижней части карточки, выровнены между карточками. Сохранить существующие обозначения неизвестных дат и подтверждённого статуса жизни.
- Цветная полоса сверху и рамки выделения соответствуют образцу и существующей логике приложения; не выводить из цвета новые семейные сведения.
- Сохранить читаемые промежутки между поколениями, плавные линии родства и отдельные пунктирные связи с подписями, как на образце.

Порядок выполнения:

1. Обновить шаблон карточки, размеры, типографику и область фото по референсу, согласовав их с расчётом размещения и точками присоединения линий.
2. Проверить длинные имена, дополнительные фамилии, отсутствие фото, неполные даты и все три языка; текст не должен выходить за границы или перекрывать даты.
3. Проверить масштабирование, открытие карточки и фото, перетаскивание, Undo/Redo и привязку линий после изменения размеров.
4. Сравнить результат со скриншотом в браузере на большом и небольшом экране. PDF автоматически не пересоздавать.

Критерий готовности: карточки визуально соответствуют образцу, одинаково выровнены и читаемы; фотографии не искажены, подписи не обрезаны, связи и существующие действия работают.

Статус задачи 3 на 24.11.2026: реализована локально. Карточки 200×312 с областью фото 174×174, именем/фамилией по центру, второстепенными сведениями и датами внизу. Фото помещается без искажения и новой обрезки. Заглушки и даты локализованы. Размеры определены в `web/card-metrics.js`; Python-сборка и браузерная перестройка используют тот же источник. Старый опубликованный граф масштабируется в просмотрщике без изменения семейных записей; сохранённые ручные позиции переносятся пропорционально, если состав людей, поколения и связи прежние.

Проверено: все 57 карточек на PL/RU/EN без обрезки и наложения текста; перетаскивание, Undo/Redo и линии; браузерные ширины 320, 390, 430, десктоп 1440 и низкое альбомное окно 844×390. Исправлен горизонтальный выход элементов управления на 320 px. Использовалась эмуляция размеров во встроенном браузере, отдельные мобильные Safari/Chrome не проверялись. Полная мобильная композиция и новый алгоритм разделения ветвей остаются отдельными задачами; текущая проверка не означает их реализации. Снимки проверки сохранены в `tmp/` вне Git.

Экспорт по кнопке PDF использует новое оформление и выбранный язык; проверены перенос геометрии, коллизии новых размеров и пропорции фото без генерации PDF. Существующий PDF не пересоздавался. Проверки hosted-сборки, локального редактора и расстановки пройдены; production не менялся.

Исходная база плана была статическим просмотрщиком без редактора. Новая сборка включает клиентский семейный прототип, который принудительно использует браузерное хранилище. Локальные `/api/state` и `/api/person` остаются только для localhost; в Hosting сервер не добавляется.

Источники для выбора архитектуры: [Firebase Hosting](https://firebase.google.com/docs/hosting), [OWASP: проверка прав на сервере](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Cheat_Sheet.html), [OWASP: хранение паролей](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html).

## Мобильный интерфейс — исходное предложение от 24.11.2026

- Пользователь запросил обзор опубликованного сайта и предложение более удобного мобильного дизайна: уменьшить шапку, спрятать второстепенный поиск. Реализация и публикация этим запросом не утверждены.
- При осмотре `https://family-tree.vynogradskyi.com/` в браузере с viewport 390×844 дерево начинается примерно на y=463 px. Верх занимают заголовок, статус read-only, поиск, управление масштабом и настройка расстановки карточек. Мобильная версия показывает подсказки для мыши; карточка человека открывается на весь экран.
- Предложение для обсуждения: шапка 56 px, дерево на оставшейся площади, поиск/PDF/легенда/расстановка в меню, плавающие кнопки возврата к основной персоне и обзора дерева, сведения о человеке в нижней панели. На сенсорном экране расстановку карточек включать отдельным действием; обычный жест использовать для перемещения дерева.
- Интерактивный макет подготовлен в чате отдельно от кода приложения. До выбора пользователем это предложение, а не утверждённое решение. Production и PDF не изменялись.
- 24.11.2026 по запросу пользователя добавлен [design-rules.md](design-rules.md): обязательные правила работы агентов над дизайном и целевые требования мобильной backlog story. Ссылки для обязательного чтения добавлены в `AGENTS.md` и `rules.md`. Это изменение документации; реализация мобильной переработки и публикация не выполнялись.

## Разделение семейных ветвей — решение от 24.11.2026

- Пользователь задал обязательное направление раскладки: материнская ветка слева, отцовская справа с рекурсивным разделением на всех поколениях; прямые предки составляют основной каркас. Читаемость ветвей имеет приоритет над компактностью, даже при увеличении пустого пространства.
- Приоритет соседства на одной горизонтали: действующие супруги рядом, затем родные братья/сёстры вокруг семейного блока, затем бывшие супруги, в том числе являющиеся родителями общего ребёнка. Сами родительские связи и поколения сохраняются.
- Полные правила и критерии проверки внесены в [design-rules.md](design-rules.md). Исходный скриншот проблемы сохранён без изменений в исключённой из Git папке `sources/ui/`; конкретные семейные сведения в документацию не копировались.
- На момент добавления раздела менялась только документация. По последующей команде пользователя реализованы и проверены новая раскладка и мобильная композиция; см. текущую проверку соответствия ниже. PDF не пересоздавался.

## Локальный пакет семейных дополнений — 24.11.2026

- Подготовлен переносимый кандидат обновления с JSON, исходными изображениями, выписками, правилами merge/upsert, журналом изменений и контрольными суммами. Пакет хранится в исключённых из Git `sources/family-update-2026-11-24/` и `output/handoff/`; персональные подробности остаются внутри него.
- Найдены прежние семейные архивы и актуальная локальная база. Кандидат содержит 62 человека и 47 назначенных фото; основной рабочий JSON на 57 человек и 44 фото не заменён. В локальном `family-tree-review.json` зарегистрирован ожидающий импорт, новые вопросы и резерв ID. Последнее прямое уточнение пользователя о родительстве учтено в кандидате.
- Ограничение полноты: из заявленных 11 новых изображений через связанный чат доступны 10. Все доступные оригиналы сохранены; две рукописные схемы взяты из прежних архивов и помечены историческими. Недоступный одиннадцатый файл не считается обработанным.
- Проверены схема, ссылки, отсутствие циклов, сохранность выбранных дат, прежних данных и фото. Неопознанные лица и групповой снимок оставлены без новых назначений. Подробный результат проверки и оставшиеся вопросы — в локальном пакете. Публикация, коммит и генерация PDF не выполнялись.

### Применение пакета — 25.11.2026

- По запросу пользователя пакет применён к локальной рабочей базе по постоянным ID и правилам merge/upsert. Перед переносом база совпадала с baseline, конфликтов не было. Проверены контрольные суммы 93 файлов пакета и исходного ZIP. Добавлены пять записей, дополнены девять прежних; итог — 62 человека, семь поколений и шесть неизменённых брачных записей.
- Скопированы шесть новых фотофайлов; три подписанных индивидуальных портрета назначены по источникам. Всего 47 назначений. Прежние фото и переводы сохранены побайтно, групповое и неопознанное фото не назначены. Неясные сведения оставлены неопределёнными; персональные подробности и открытые вопросы остаются в исключённых из Git JSON.
- Проверены схема, ссылки, уникальность ID, отсутствие циклов и дублей новых записей, поколения, связь с основной персоной и читаемость всех назначенных фото. Повторное применение не меняет результат. Журнал импорта отмечен как применённый, прежние решения и вопросы сохранены, использованные ID сняты с резерва.
- Резервная копия: `backups/family-import-20261125/`. Локальные changelog и отчёт находятся в `sources/family-update-2026-11-24/`. Исходный ZIP не изменялся. Полнота новых вложений остаётся 10 из 11; недостающий файл неизвестен.
- HTML/JSON-снимки и PDF не пересобирались; их отставание отмечено в журнале. Публикация и push не выполнялись, семейные материалы в Git не добавлялись. Опубликованное состояние описано отдельно ниже и этим импортом не меняется. Параллельные изменения документов о беклоге сохранены.

### Последующая идентификация группового снимка — 25.11.2026

- Пользователь явно подписал восемь людей на новом вложении. Подписи сопоставлены с существующими ID без новых записей, самостоятельного распознавания лиц или новых предположений о родстве. Источник сохранён в локальных JSON; вопрос об идентификации группы закрыт.
- Для пяти записей подготовлены обычные прямоугольные обрезки без ИИ, ожидающие одобрения. Назначения фото не менялись: локально остаются 62 человека и 47 назначенных портретов. Исходник, подписи, координаты, контрольные суммы и лист для одобрения сохранены в `sources/family-group-identification-2026-11-25/`, вне Git.
- Неизвестные сведения и оставшиеся вопросы сохранены. Резервная копия JSON — `backups/group-identification-20261125/`. HTML/PDF не пересобирались, публикация и push не выполнялись.

### Одобрение портретов и публикация семейного обновления — 25.11.2026

- После просмотра пяти обрезок пользователь поручил внести их в базу и опубликовать. Все пять кадров назначены соответствующим постоянным ID; прежние назначения, семейные связи, выбранные даты и неизвестные сведения сохранены. Локально и в production теперь 62 человека и 52 фото.
- Перед публикацией live-база совпадала с baseline импорта; языковые тексты совпадали с локальными переводами. Более новых live-правок не обнаружено. Деплой выполнен локальным Firebase CLI после завершения Actions, из проверенного пакета `publish_family.py --build-only`.
- После деплоя основной HTTPS-домен вернул HTTP 200. Проверены SHA-256 всех 57 файлов манифеста: снимки, языковые JSON и 52 фото. Канонические сведения совпадают с рабочей базой; все 44 прежних production-фото сохранены побайтно. В браузере проверены 62 карточки, загрузка пяти новых портретов, поиск и связи новой семьи.
- Локальные HTML/JSON-снимки обновлены без PDF. Тексты новых и изменённых полей, для которых нет актуального перевода, используют предусмотренный польский fallback; прежние переводы не объявлялись актуальными искусственно. Гостевой просмотр остаётся read-only; браузерный семейный редактор не получил серверной записи.
- Отчёт и происхождение обрезок — в `sources/family-group-identification-2026-11-25/`, резервная копия до назначения — `backups/group-portraits-approved-20261125/`. Семейные материалы в Git не добавлялись; push и пересоздание PDF не выполнялись. Параллельные изменения беклога и дизайн-правил сохранены.

### Исправление данных BUG-002 — 25.11.2026

- Выполнено прямое поручение пользователя исправить данные из беклога. Обработаны исходные 14 ID, затем пять дополнительных ID по новому скриншоту и прямому подтверждению при выполнении. Всего 19 подтверждённых записей: 16 неизвестных статусов изменены на `true`, три прежних подтверждения сохранены. У каждого указан источник и дата; устаревшие фразы о неизвестном статусе исправлены.
- Остальные люди, имена, даты, связи и 52 фотографии сохранены. Код форматирования не менялся: существующая логика корректно выводит `...` для `isLiving: true`. Локальные HTML/JSON обновлены; PDF не создавался. Локальные переводы сохранены, для изменённых примечаний действует польский fallback до проверки переводов.
- Исправление опубликовано отдельно через Firebase CLI после сравнения актуального live с базой до правки и проверки отсутствия параллельных Actions. В production проверены карточки и сведения всех 19 людей на PL/RU/EN — 57 сочетаний. Контрольные суммы 57 файлов манифеста совпали; каноническая база соответствует локальной, фото сохранены. Браузерные личные черновики не переписывались.
- `BUG-002` закрыта в беклоге. `BUG-001` и цветовая story не входили в исправление данных. Источники и отчёт — `sources/backlog/BUG-002/`, резервные копии — `backups/BUG-002-20261125/` и `backups/BUG-002-additional-20261125/`. Семейные материалы в Git не добавлялись; push не выполнялся.

### STORY-001 — цветовое объединение ветвей, 25.11.2026

- По поручению пользователя реализована палитра «Сад и небо»: четыре стабильных региона, смешение в OKLab по подтверждённым родительским связям, двухцветные полосы, тонировка 8% и градиентные родительские линии. Правила для большей глубины, неизвестного родителя, общих предков и боковой семьи закреплены в разделе «Цветовое объединение ветвей» design-rules.md.
- Цвета вынесены в `web/branch-colors.js` и `web/branch-colors.css`. Расчёт не использует экранные координаты, имена или язык и не меняет данные/раскладку. Брак сам по себе не добавляет вклад в цвет предков; неотнесённые записи нейтральны. Легенда дополнена на PL/RU/EN. SVG и Canvas используют общую палитру и переходы; PDF не создавался.
- Пройдены тесты цвета и контраста, существующие проверки раскладки/архива, 468 случаев перемещения и шесть тестов hosted-сборки. Проверены неравномерные ветви, один родитель, общие предки, боковая семья и бывший супруг. Контраст имён/дат не ниже 7:1, вторичного текста — 4.5:1, выделения — 3:1 на проверенных тонированных поверхностях.
- Во встроенном браузере проверены 320×844, 390×844, 430×932, 844×390 и десктоп, PL/RU/EN, гостевой и семейный режимы, перемещение/Undo/Redo, поиск, открытие сведений и новая легенда. На мобильных размерах шапка 56 px, внешнего скролла нет; 52 фото загружаются. В монохромном виде подписи и пунктирные брачные связи сохраняются. Физические Safari/Chrome и отдельные симуляции протанопии/дейтеранопии не проверялись.
- Исходные семейные JSON, переводы и фотографии совпали с контрольными суммами до работы. BUG-001 и печатные карточки не изменялись. Локальные доказательства — `tmp/story-001/`. STORY-001 закрыта после успешного [Actions 45601428350](https://github.com/vynogradskyi/geneological-tree/actions/runs/45601428350), коммит `2716f86`. В production проверены новые ассеты, цвета, поиск и 52 фото; live-манифест данных/фото не изменился. Параллельные правки других задач сохранены вне этого коммита.

## Проверка соответствия новым правилам — 24.11.2026

- Удалены ручные исключения для конкретных родственников и две расходящиеся реализации Graphviz. `web/family-layout.js` используется и браузером, и Python-сборкой через Node. Материнские/отцовские области разделены рекурсивно, боковые семьи занимают отдельные полосы; более широкая раскладка предпочтительнее смешения ветвей.
- Проверено на всех 57 записях: каждый известный родитель на правильной стороне, поколения сохранены, карточки не пересекаются. На синтетических сценариях проверены неравномерная глубина ветвей, боковой родственник с ребёнком, действующая пара, родная сестра и бывший супруг. Неизвестные статусы браков не объявляются действующими.
- Перемещение ограничено семейными областями и порядком блоков; подтверждённые действующие супруги перемещаются вместе. Несовместимая прежняя раскладка архивируется и доступна для экспорта; при ошибке архивации исходная запись не перезаписывается. Undo/Redo/сброс проверены.
- Реализован мобильный экран с шапкой 56 px и деревом на оставшейся площади. Поиск, PDF, аккаунт, язык, легенда и раскладка перенесены в меню. Расстановка выключена по умолчанию, включается явно и имеет отдельное действие выхода. Быстрые кнопки остаются снизу над safe area.
- Реализованы поиск с пустым состоянием и переходом, нижняя панель человека с разворачиванием, полноэкранная панель в низком альбомном окне, фото и возврат к прежнему контексту. Несохранённая форма защищена и от действия «Показать в дереве». При смене размеров сохраняются выбор и положение.
- Браузерное сохранение выполняет проверку версии и запись в одной IndexedDB-транзакции. Проверено двумя вкладками: чужая правка не затирается, поля устаревшей формы остаются на месте. После изменения исходного снимка прежний черновик сохраняется в архиве и доступен после нового сохранения и перезагрузки; содержимое ZIP проверено на синтетических данных через тестовый приёмник, без изменения production.
- Сохраняются только изменённые поля перевода. Изменение даты или другого перевода не делает старый текст актуальным. Локальный сервер валидирует структуру перевода, замечает внешние обновления переводов и откатывает все пять транспортных файлов при ошибке записи.
- Проверены PL/RU/EN, 57 карточек без обрезки текста, размеры 320×844, 390×844, 430×932, 844×390 и десктоп 1440×1000. На мобильных размерах высота шапки 56 px, внешнего и горизонтального скролла нет. Это эмуляция во встроенном браузере; физические Safari/Chrome и экранная клавиатура на устройстве отдельно не проверялись.
- Пройдены проверки PBKDF2, локализации, семейной раскладки, архива личной раскладки, 468 проверок перемещения, геометрии карточек; 6 тестов сохранности hosted-сборки и 5 тестов редактора, отката и публикации переводов. PDF не создавался. Канонический `family-tree.json`, локальные переводы и исходные фото совпадают с контрольными суммами начала проверки. Параллельное изменение локального файла вопросов `family-tree-review.json` сохранено; он не добавляется в Git.
- Для отдельной публикации переводов добавлен `publish_family.py --translations-only`: основой служат проверенные live-факты и фото, применяются только переводы с совпадающим источником. Устаревшие тексты пропускаются, канонические данные не заменяются локальной копией.
- SSH-подпись 1Password оказалась недоступна. Проверена существующая GitHub CLI авторизация владельца с правом push; для отправки используется прямой HTTPS Git с credential helper `gh`, без вывода/сохранения токена и без изменения remote или экспорта SSH-ключа.

## Цветовая схема ветвей — предложение от 25.11.2026

- Пользователь запросил цветовое выделение ветвей с постепенным смешением к основной персоне. Общий принцип внесён в `design-rules.md`; палитра «Сад и небо» и критерии будущей реализации записаны как черновик `STORY-001` в [backlog.md](backlog.md).
- Предложены шалфей/нефрит для материнской области, синий/приглушённая сирень для отцовской и общий дымчатый бирюзовый тон. Конкретные оттенки и назначение цветов для большей глубины дерева ещё не утверждены.
- Отдельный цветовой макет подготовлен для обсуждения в чате. Проверен статический JavaScript; браузерные взаимодействия и контраст в этом шаге не проверялись. Код приложения, семейные данные и фото, production и PDF не менялись.

## Незавершённые шаги

- HTTPS пользовательского домена подтверждён: HTTP 200 без отключения проверки сертификата. Внутренний статус сертификата Firebase отдельно не запрашивался.
- По мере получения сведений закрывать вопросы в локальном `family-tree-review.json`, без догадок и автоматической публикации.
- Задачи 1–3 и проверка соответствия выполнены и опубликованы. Оставшаяся отдельная проверка — физические мобильные браузеры и экранная клавиатура; проверка встроенным браузером выполнена.

### GitHub Actions и авторизация отправки

Первый HTTPS push отклонён GitHub из-за отсутствия OAuth scope `workflow`; удалённый main этим не изменён. Workflow возвращён к исходному содержимому, а новые проверки подключены через уже существующий тестовый entry point `tests/test_card_layout.cjs` и `tests/check_viewer.cjs`. Права токена не расширялись, проверки не отключались.

## Итог публикации — 24.11.2026

- Все три исходные задачи и исправления соответствия отправлены в `main`. Код до `055722e` успешно опубликован через [Actions 45492032718](https://github.com/vynogradskyi/geneological-tree/actions/runs/45492032718).
- После окончания Actions отдельно опубликованы переводы через `publish_family.py --translations-only`: 1510 полей/вопросов, 0 пропущенных. Проверены live-файлы: 57 канонических записей и контрольные суммы всех 44 фото сохранены; PL/RU/EN совпадают с кандидатом. Локальный пакет дополнений на 62 человека в эту публикацию не включался.
- На `https://family-tree.vynogradskyi.com/` проверены мобильный экран 390×844, вход и приветствие заданного аккаунта, выход и отсутствие редактора у гостя, переключение языков, переведённое место рождения, раскрытие панели и фото. Для проверки production семейные сведения не редактировались. PDF не создавался.
- Статус публикации оформлен отдельным документационным коммитом; его push запускает стандартную CI-сборку с сохранением размещённых данных, фотографий и переводов.


## BUG-001 — выравнивание ребёнка, 25.11.2026

- Исправлена общая геометрия: единственный ребёнок под осью одного родителя либо серединой двух. Ограничения решаются совместно для поколений; соседние семейные блоки раздвигаются. Сохраняются порядок материнской/отцовской родни, действующие пары и отдельные места нескольких детей. Семейных исключений по именам/ID нет.
- Одна реализация используется браузером и Python-сборкой. Политика раскладки — версия 3; несовместимая личная расстановка архивируется предусмотренным механизмом. Перемещение, Undo/Redo и сброс проверены.
- На широком семейном фрагменте мобильный возврат показывает основную карточку при масштабе 75%, если вписывание родителей требует менее 50%. Родители могут оказаться за экраном; переходы доступны в сведениях и через панорамирование. Это ограничение начального вида при сохранении обязательного разделения ветвей и точного центрирования.
- Пройдены JavaScript-регрессии, включая 468 случаев ограничений перемещения, новые проверки осей/цепочек/супругов/нескольких детей и миграции версии; 6 тестов hosted-сборки. В актуальной базе проверены все 19 фрагментов с одним ребёнком и 6 референсов; ошибка оси в DOM — 0 px.
- В in-app браузере проверены PL/RU/EN, гостевой/семейный режим, 320/390/430 px, 844×390 и десктоп, поиск, масштаб/панорамирование, просмотр фото и Undo/Redo/сброс. Физические мобильные Safari/Chrome не проверялись. Доказательства вне Git: `tmp/bug-001/`.
- BUG-001 не меняет семейные записи и фото. Отдельно одобренный портрет относится к STORY-002. PDF не создавался. Публикация проверена 25.11.2026 в Firebase: совпали код и манифест выпуска; в production проверены выравнивание и фото. Коммит BUG-001 — `c7fbeef`. Отправка коммитов и последующий Actions контролируются отдельно.


## STORY-002 — одобренный портрет, 25.11.2026

- После явного ответа пользователя «Да, назначить и опубликовать» назначен один показанный обычный кадр без ИИ и ретуши. Оригинальные вложения, координаты обрезки, контрольные суммы и одобрение сохранены локально; прежнее неопознанное фото сопоставлено по подтверждению пользователя, соответствующий вопрос закрыт.
- Перед применением каноническая база сверена с проверенным live-снимком. Изменены только назначение фото и источник одной записи; сведения, связи, статус жизни и прежние фотографии сохранены. После обновления — 62 человека, 53 фото. Локальная резервная копия: `backups/STORY-002-20261125/`.
- Портрет проверен в карточке дерева, сведениях и увеличенном просмотре; production-код и все файлы выпуска сверены по SHA-256. Публикация в Firebase выполнена 25.11.2026 совместно с проверенным BUG-001; результат в `sources/backlog/STORY-002/application-result.json`, снимок — `tmp/bug-001/production-alignment-and-photo.png`.
- Реальные JSON, фото, подтверждения, исходники, снимки и сборки остаются вне Git. В коммите STORY-002 только запись результата; PDF и печатный комплект не пересоздавались.


## STORY-003 — шкала поколений, 25.11.2026

- Добавлена закреплённая слева шкала: старшее поколение — 1, следующие номера следуют существующим рангам раскладки. Метки привязаны к центрам рядов, синхронны с панорамированием и масштабом; исчезновение рядов за экраном не меняет номера. Не используются даты или возраст.
- Под шкалу зарезервированы 48 px на десктопе и 40 px на мобильном. Карточки обрезаются по границе области дерева, не заходя под подписи; центрирование, поиск, обзор и изменение размеров учитывают эту полосу. Жесты проходят через декоративную шкалу, нижние действия остаются доступны. Языки — PL/RU/EN, включая доступные названия.
- Обзор поддерживает уменьшение до 1% вместо прежнего порога 8%, чтобы широкое дерево помещалось на 320 px. Редкие метки при тесных рядах сохраняют глобальные номера; при прокрутке к краю остаётся хотя бы одна отметка видимого ряда. Начальный читаемый вид основной персоны сохранён.
- Пройдены JavaScript-регрессии с новой проверкой одного/нескольких поколений, неполной глубины, нумерации, панорамирования, масштаба и прореживания; 6 тестов сохранности hosted-сборки. В in-app браузере проверены 320/390/430 px, 844×390 и 1440×900, PL/RU/EN, гостевой/семейный просмотр, поиск, переход к родственнику, Undo/Redo/сброс. Максимальное измеренное расхождение отметок с рядами — менее 0,01 CSS px. Физические Safari/Chrome и жест двумя пальцами на устройстве не проверялись; проверены кнопки масштаба и панорамирование.
- Канонические JSON, review, переводы и фото сохранены по SHA-256; раскладка, родство и права доступа не меняются. PDF/печатный комплект не пересоздавались. Снимки и результаты вне Git: `tmp/story-003/`.
- Публикация выполняется существующим code-only workflow с сохранением live-данных/фото. Итог запуска и проверка манифеста после CI фиксируются в `backlog.md` и `tmp/story-003/verification.json`.


## Единое обновление BUG-004/005 и STORY-004–006 — 25.11.2026

- По команде пользователя выполнены пять задач одним обновлением; BUG-003 исключена. Общая раскладка версии 4 поддерживает подтверждённые настройки соседства родителей, порядка сестёр и внешней боковой цепочки. Сохранены все 19 осей единственного ребёнка, реальные ссылки и брачные статусы; отдельные настройки не создают брак.
- Приватная `family-presentation.json` содержит выбранные ID/порядок и отдельный цвет внешней линии; файл исключён из Git. JSON/офлайн-снимок передают `presentation`, Python и браузер используют одинаковый расчёт. Новые семейные сведения в браузерном черновике имеют приоритет перед устаревшим пожеланием соседства. Черновики и загруженные фото при обновлении отображения не сбрасываются.
- Под карточками/линиями добавлены мягкие поля из существующей палитры. Общая непрозрачность ограничена, растровый слой не более 1 млн пикселей; панорамирование/масштаб двигают готовый слой, перестановка обновляет геометрию. Цвет внешней линии переходит только к её подтверждённым потомкам; исходные фото не изменены.
- Три служебных блока и их пустые контейнеры убраны с основного экрана; расстановка, архивы и ZIP доступны в меню. Активное перемещение имеет компактный выход. Предупреждение о локальном сохранении остаётся в редакторе/подтверждении/экспорте, ошибки видимы. Последовательные архивы сохраняют старые копии и скачиваются пакетом.
- Исправлена обнаруженная при проверке внутренняя прокрутка после поиска: область дерева использует `overflow: clip`, положение задаётся панорамированием; нижние действия остаются у нижнего края.
- Пройдены JavaScript-регрессии, включая 468 случаев перемещения, новые настройки отображения/цвета/поля и сохранность черновика/архивов; 7 тестов hosted/настроек и 5 тестов редактора. В браузере проверены 320/390/430 px, низкое альбомное окно, 1280×720 и 1440×900, PL/RU/EN, гость/семья, поиск, перенос/Undo/Redo/сброс, ZIP, скачивание архива, видимая ошибка/успешное локальное сохранение на синтетической записи и монохром. Физические мобильные Safari/Chrome и жест двумя пальцами на устройстве не проверялись.
- Ранее автоматическая проверка доступа блокировала локальный браузер; после явного разрешения пользователя визуальная проверка выполнена. Канонические JSON/review/переводы, 53 фото и существующие PDF сохранены по SHA-256; PDF/печатный комплект не пересоздавались. Доказательства вне Git: `tmp/batch-20261125/`.
- Релиз требует одной явной семейной публикации новых настроек после проверки live-снимка; последующий push сохраняет этот снимок через CI. Итог публикации/Actions и проверки контрольных сумм фиксируются в задаче и `tmp/batch-20261125/verification.json`.

## Последовательные production-обновления — 26.11.2026

- **BUG-003**: Исправлены локализованный поиск и подпись девичьей фамилии; в модальной панели доступен язык, сохраняются камера и выбранный человек. Добавлены только подтверждённые RU-варианты из сохранённого источника; остальные Latin-варианты отдельно учтены, массовая транслитерация не выполнялась. Пройдены синтетические PL/RU/EN, перезагрузка, 320/390/430 px, схема сохранности снимка, 468 случаев раскладки и 7 hosted-тестов. Опубликовано на основном HTTPS-домене 26.11.2026; проверены карточка и новый переключатель, SHA-256 всех 72 файлов данных/фото и код. PDF сохранён.
- **STORY-008**: У живых скрыты строки смерти в Details и поля даты, года, уточнения и места в редакторе. Значения при переключении статуса сохраняются, конфликтная дата отклоняется. Проверены все три статуса на PL/RU/EN, семейный прототип, мобильная панель и 5 тестов редактора; краткие даты дерева сохранены. Опубликовано и проверено на HTTPS-домене 26.11.2026; 72 файла данных/фото совпадают с прежним манифестом. PDF не изменён.
- **STORY-009**: Источники перенесены в доступную кнопку ⓘ у имени: наведение, фокус, нажатие, Escape и закрытие вне окна; пустые источники не показываются. Полный список и ссылки сохранены. Проверены 42 синтетических источника, смена человека, 320/390/430 px, альбомное окно и PL/RU/EN; 7 hosted-тестов и общая JS-регрессия прошли. Отдельно опубликовано и проверено на HTTPS-домене 26.11.2026; 72 файла данных/фото сохранены, новый модуль проверен. PDF не изменён.
- **STORY-012**: Внесены пять полных дат рождения по существующим ID из прямого подтверждения. Годы, имена, связи, жизненный статус, переводы, раскладка и все фото сохранены; схема и точный diff проверены, карточки и Details — на PL/RU/EN. Отдельное семейное обновление опубликовано; 27.11.2026 проверены пять дат в production, код и SHA-256 всех 72 файлов снимка. Статус импорта обновлён. PDF не пересоздавался.
- **STORY-013**: Добавлена одна подтверждённая мать с новым ID, полной датой, местом рождения и точной копией индивидуального JPEG. У дочери сохранён отец; устранена устаревшая пометка о неизвестной матери. Брак и неизвестные сведения не выведены. Проверены источники SHA-256, схема, отсутствие дублей/циклов/наложений, возраст родителей, переходы мать↔дочь и фото на PL/RU/EN. 27.11.2026 отдельно опубликовано и проверено: 77 человек, 68 портретов, все 73 файла снимка по SHA-256. Прежние фото и PDF сохранены, статусы импорта/review обновлены.
- **STORY-014**: Добавлена одна новая супруга с новым ID, полной датой, отчеством и точной копией индивидуального JPEG; создана связь с правильным мужем. Существующая одноимённая дочь и все прежние записи сохранены. Фамилия, материнство, статус жизни и даты/текущий статус брака не выведены. Проверены SHA-256 источников, схема, дубли, поколения/возрасты, отсутствие наложений, переходы супругов и фото на PL/RU/EN и мобильном экране. 27.11.2026 отдельно опубликовано и проверено: 78 человек, 69 портретов и все 74 файла снимка по SHA-256. Предыдущие фото и PDF сохранены; import/review и локальный HTML обновлены.

- **STORY-009, дополнительная проверка 27.11.2026**: исправлена потеря привязки уже открытых источников при смене ширины/ориентации; высота ограничивается доступным экраном, пересчёт учитывает перестройку мобильной панели. В браузере подтверждены 1280 px, 320/390/430 px и 844×390 без выхода списка за экран. Данные и фото не изменены; выпуск через штатный code-only CI, отчёт вне Git в `sources/backlog/STORY-009/rotation-verification.json`. Релиз a88391b и Actions 45975717701 проверены в production; 78 записей/69 фото сохранены до последующего семейного обновления.

- **STORY-011, подготовка 27.11.2026**: локальная инвентаризация 78 людей, 7 отношений и 69 назначенных портретов, проверенная копия канонических JSON/переводов/настроек/фото, SHA-256 исходных изображений; приватные источники не становятся публичными. Отчёт вне Git: `sources/backlog/STORY-011/inventory-20261127/`. 27.11.2026 пользователь явно отложил STORY-011 («стори 11 пропускаем пока что»); дальнейшие работы по ней приостановлены. Облачные ресурсы и доступы не создавались, миграция не выполнена; STORY-010 продолжает зависеть от STORY-011.
- **STORY-011, реализация 30.11.2026 (этапы A/B, без коммита и выпуска)**: модель трёх уровней и экспорт пакета документов Firestore в этом репозитории, флаг источника истины с блокировкой редактора (423); Rules `apps/familyTree/trees/**` и команда `npm run family:sync` на ветке platform `feat/family-tree-store`. Проверено только тестами и эмулятором на синтетике. Контрактный пакет `tests/fixtures/firestore/expected-bundle.json` строится из `tests/fixtures/e2e`: после изменения модели или e2e-фикстуры перегенерировать `UPDATE_GOLDEN=1 python3 tests/test_firestore_model.py` и скопировать файл в platform `tests/fixtures/family-tree/expected-bundle.json` (юнит-тест platform сравнивает копию с соседним checkout дерева и падает при расхождении; без соседа пропускается); тестовый проект (этап C) и production-перенос с переключением (этап D) не выполнялись — их запускает владелец вручную.
- **STORY-022, реализация 01.12.2026 (без коммита и выпуска)**: API чтения дерева, карточек и Details для семьи в `platform-api` (ветка platform `feat/family-tree-read-api`, флаг `FAMILY_TREE_API_ENABLED`), контракт `familyTree/view@1` в этом репозитории (`scripts/view_model.py`, `Data/Information/family-tree-view.schema.json`, `tests/fixtures/firestore/expected-view.json` — после изменения модели или e2e-фикстуры перегенерировать `UPDATE_GOLDEN=1 python3 tests/test_view_model.py` и скопировать в platform). Проверено юнит-тестами и эмуляторами Auth/Firestore на синтетике; замер задержки на `trees/staging` и выпуск Cloud Run не выполнялись.
- **STORY-024, состояние 01.12.2026 (этап D)**:
  - Код закоммичен: этап A — `c5bcd73`, этап C — `2851f63`, оба в main и опубликованы, сайт для читателей не изменился. Этап B — platform `854d39c` на `codex/platform-foundation`, не запушен.
  - Этап D: аудит `changedFields` больше не считает дополнение отсутствующих полей значением `null` правкой; общий случай записан в `write-cases.json`. Это изменение пока без коммита.
  - Runbook владельца — [deploy.md, «Выпуск записи и переключение источника истины»](deploy.md#выпуск-записи-и-переключение-источника-истины-epic-004-выполняет-владелец). Он охватывает push platform, Rules, Cloud Run с флагами, STORY-011 этапы C/D, вход редактора, ручную проверку, задачи по данным и откат.
  - Ещё не выполнено (владелец, вручную): push platform, выпуск Rules и `platform-api`, перенос и `--switch`. До `--switch` источник истины — `Data/`.
- **STORY-023, production-перенос 04.12.2026**: 87 назначенных портретов (174 объекта: оригиналы и миниатюры 360×480) лежат в default bucket `vynogradskyi-platform.firebasestorage.app` (europe-west1, Public Access Prevention enforced, Uniform access), ссылки — документы `apps/familyTree/photos/{personId}` (87, `verify` без расхождений); Firestore и Storage Rules выпущены. Сайт и `trees/main` не менялись (601 документ), публичные портреты по-прежнему на Hosting; `Data/Photos` побайтно не изменён. API выдачи фото семье и клиентский показ из Storage — отдельная мини-стори. Код закоммитить/запушить: дерево `4e70298`, platform `9342a82` (ветка `feat/family-photos`) — без push.
- **STORY-011 и STORY-024, выпуск 02.12.2026 (закрыты)**: platform запушен, Rules и `platform-api` выпущены (чтение и запись включены, SA с `roles/datastore.user`); 541 документ перенесён в `apps/familyTree/trees/main`, `family:sync --verify` без расхождений, снимки сверены по данным; резервные копии — `Data/Backups/epic004-release-20261201-1749/`, GCS `gs://vynogradskyi-platform-backups/pre-epic004-20261202-1110`. Источник истины — Firestore с 2026-12-02T10:13:46Z. Редактор входит через Google и сохраняет через API (проверены сохранение, конфликт, выход); старт редактора переиспользует серверную раскладку (`b5491fd`). Сайт опубликован из выгрузки базы (`f381bfc1ef09`), 122/122 файла совпадают, данные для читателей не изменились. Тестовый проект пропущен решением владельца. Не выполнено: проверка 403 посторонним аккаунтом и замер STORY-022 на staging; публичный сайт по-прежнему считает раскладку в браузере (~4 с).
- **STORY-025, выпуск 03.12.2026 (закрыта)**: пакетные правки данных выполняются `scripts/apply_family_changes.py` внутри задачи по данным (checkout → пакет → `--restore` → `family:sync --apply` → импорт). Раскладка `web/family-layout.js` переписана на точную проверку допустимости и согласованную затравку (`a27a6ec`, `6e9a805`), геометрия принята владельцем. Сайт опубликован из выгрузки `72f7db375fbe`, 149 человек; затем дубль удалён операцией `removePerson` (`6146e93`, `--allow-delete`), сайт из `52d741cf9962` — 148 человек. Отдельный `family:sync --verify` для restore-пакета после `--apply` отказывает `version_conflict` (проверка базы во всех режимах) — достаточна верификация внутри `--apply` и импорт новой выгрузки без `--checkout`.
- **STORY-016, подготовка исполнителем 27.11.2026**: предварительный черновик и реестр сохранены историей. Все новые уточнения и одобрение пяти кадров получены; последующее применение и проверенная публикация отражены в итоговой записи STORY-016 ниже.
- **STORY-015**: Применены подтверждённые исправления даты рождения, имени и родства по прежним ID; добавлена первая супруга с годовой точностью смерти, две материнские связи и прямое обновление индивидуального портрета ребёнка. Отчество/девичья фамилия и общая мать сестры/брата сохранены при неизвестном отце. Старые фото и ответы сохранены, противоречащие утверждения отмечены последующими уточнениями. Проверены 9 SHA-256 источников, схема, поколения/возрасты, отсутствие дублей/наложений, все прочие факты и портреты; PL/RU/EN, связи и фото в браузере. 27.11.2026 отдельно опубликовано и проверено: 79 человек, 70 портретов и все 75 файлов снимка по SHA-256. Основной прежний портрет родственника сохранён; дополнительный идентифицированный оригинал — локальный источник. PDF не пересоздавался.
- **STORY-016**: Полностью прочитаны две схемы; добавлены 35 записей с постоянными ID и пять конкретных одобренных портретов. Подтверждённый год и чтения имён применены, существующая опорная запись использована без дубля. Прежние фамилии/фото/восемь брачных записей сохранены; у опорной записи добавлен отец. Сестринство сохранено, неизвестные сведения не выведены, зачёркнутые/неясные узлы и исходные варианты отражены отдельно. Пройдены схема, дубли, циклы, связность, возраста, поколения, оси ребёнка, отсутствие наложений, 15 проверок фото PL/RU/EN, родственные переходы и целевые размеры браузера. 27.11.2026 отдельно опубликовано и проверено на HTTPS-домене: 114 человек, 75 портретов, все 80 файлов снимка по SHA-256; прежние файлы и PDF сохранены, PDF не пересоздавался.

## Замена индивидуального портрета — 27.11.2026

По прямому запросу пользователя основной портрет заменён точной копией предоставленного индивидуального оригинала без ретуши и кадрирования. Прежнее фото сохранено локально; остальные сведения, связи, переводы, раскладка и 74 портрета не изменены. После публикации проверены карточка, увеличенный просмотр и SHA-256 всех 80 файлов данных/фото: 114 человек, 75 портретов. Исходники, результат и доказательства остаются вне Git; локальный review обновлён, PDF не пересоздавался.

## BUG-007 — области детей под своими родителями, 27.11.2026

Автоматическая раскладка совместно размещает родителей и собственные группы детей, минимизируя смещение центра семьи и длину подходов вместо уплотнения всех рядов к общему центру. Точные оси единственного ребёнка, стороны ветвей, порядок и целостность пар остаются ограничениями. Используется общая браузерная/сборочная реализация; версия политики 5 архивирует прежние личные позиции штатным механизмом. Проверены независимые семьи, широкий блок с подвижным родителем и цепочками потомков, повторяемость сброса, коллизии, Undo/Redo и существующие регрессии; семь hosted-тестов прошли. В локальном браузере проверен полный семейный фрагмент; данные, фото и PDF сохранены. Публикация контролируется отдельно после push. Доказательства вне Git: `tmp/bug007-story017/`.

## STORY-017 — подсветка прямой линии, 27.11.2026

Выбор карточки, поиска или родственника выделяет человека, всех известных прямых предков и потомков и только пройденные части родительских линий. Восходящий и нисходящий обходы независимы, с защитой от циклов; брак, братья/сёстры и боковые ветви не расширяют набор. Цвета происхождения и фотографии сохранены; выбранная карточка отличается усиленной рамкой, остальные прямые родственники — внутренней рамкой, линии — толщиной. Добавлены локализованные снятие подсветки, Escape и легенда; клавиатурный фокус остаётся различимым.

Пройдены синтетические общие предки/циклы/полусиблинги/смена родителей, существующие регрессии и семь hosted-тестов. В браузере проверены десять ID примера по актуальным данным, независимая полная линия другого человека, PL/RU/EN, гость/семья, клавиатура, фото и родственные переходы, перемещение без случайного выбора, Undo/Redo/сброс, 320/390/430 px, 844×390 и десктоп. Геометрия не меняется от выбора, языка и размеров. Физические мобильные Safari/Chrome не проверялись. Канонические файлы, переводы, фото и PDF совпадают с исходными SHA-256. Доказательства вне Git: `tmp/bug007-story017/`; публикация контролируется после отдельного push.

BUG-007 опубликован коммитом `93ab039`, [Actions 45996432483](https://github.com/vynogradskyi/geneological-tree/actions/runs/45996432483) завершён успешно. На HTTPS-домене проверены 80 файлов данных/фото и 33 файла кода, а также новая геометрия всех карточек; локальные семейные сведения сохранены.

Итог STORY-017: опубликовано коммитом `933416d`, [Actions 45997426129](https://github.com/vynogradskyi/geneological-tree/actions/runs/45997426129) завершён успешно. На HTTPS-домене проверены выбор основной и другой персоны, подсветка/сброс и неизменность геометрии, SHA-256 всех 80 файлов снимка и 34 файлов кода. BUG-007 и STORY-017 закрыты в локальном беклоге; 114 человек, 75 фото и исходные PDF сохранены.

## STORY-017 — усиление контраста цепочки, 27.11.2026

По уточнению пользователя вся прямая линия получила тёмные градиентные карточки со светлым текстом, а выбранная персона — золотую рамку. Фотографии остаются без фильтров, полосы происхождения сохранены. Поверх только соответствующих родительских сегментов добавлен яркий градиент с тёмной обводкой; ширина компенсирует масштаб CSS, с пределом на крайне мелком мобильном обзоре. Смена выбора/сброс удаляет прежние наложения и градиенты.

Проверены отдельные родители/потомки, оба направления, отсутствие лишних связей, реальное обновление координат обводки, замена/очистка наложений, неизменность геометрии и фото. Пройдены JavaScript-регрессии и семь hosted-тестов. В браузере проверены обзор около 13%, крупный масштаб 125%, все карточки двух цепочек, сброс, PL/RU/EN, 320/390/430 px и 844×390. Текст на тёмных поверхностях соответствует контрасту не менее 4,5:1. Физические мобильные браузеры не проверялись. Семейные файлы и PDF сохранены по SHA-256. Доказательства вне Git: `tmp/story017-contrast/`; production-выпуск контролируется после push.

Итог усиления STORY-017: коммит `42ee3af`, [Actions 46004113451](https://github.com/vynogradskyi/geneological-tree/actions/runs/46004113451) успешен. На основном HTTPS-домене проверены тёмные карточки всей выбранной цепочки, градиенты в обзоре, исходная геометрия, все 80 файлов данных/фото и 34 файла кода по SHA-256. Статус дополнения закрыт, 114 записей/75 портретов сохранены.
