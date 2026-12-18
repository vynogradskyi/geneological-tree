# Профиль проекта: семейное дерево

Читают все агенты кита (`.kit/ai/agents`) и процессы (`.kit/ai/skills`). Здесь — только то, чем проект отличается от общих правил `.kit/rules/common.md` и `.kit/rules/platform.md`. Согласованные решения с датами — в [rules.md](rules.md); при расхождении приоритет у `rules.md`.

## Проект

- «Генеалогическое дерево»: школьная работа «Moje drzewo genealogiczne» + публичный сайт.
- Modes: guest — a read-only static snapshot; a signed-in family member with the `familyTree` viewer right — the "family" mode (tree, people, Details from the API, portraits from Cloud Storage); editor — additionally the form for the Details fields of a card (patronymic, notes, death place; STORY-045, through the platform API; switched on by the owner on 18.12.2026). Contacts and their Edit button (STORY-010) are DEFERRED by the owner since 18.12.2026 (STORY-046): nothing of the kind exists. All other editing is in the local editor.
- Адреса: production <https://family-tree.vynogradskyi.com>, контрольный <https://familytree-9505c.web.app>.
- Репозиторий `vynogradskyi/geneological-tree` (публичный — никаких имён и семейных подробностей в Git); Firebase Hosting `familytree-9505c` (Spark); appId в platform — `familyTree`.
- Языки: PL (канонический для фактов), RU, EN, UK.

## Support mode and the minors rule (owner decisions of 18.12.2026, STORY-046)

Full wording and dates: [rules.md](rules.md) ("Minors rule", "Support mode", "Public snapshot exposure"); the routine: [support.md](support.md).

- **Support mode** (starts 18.12.2026): bug fixes (P0 and P1 first); data corrections through the documented data task; granting and revoking access; security and dependency updates (yearly: `build_vendor_firebase.sh --check`, `npm audit` in `platform`, the Cloud Run base image); a monthly backup check. A NEW story and an owner decision are needed for: new features, new roles or data models, any change to what the public snapshot shows, any change to the privacy rules.
- **Minors rule** (18.12.2026): no story, comment or photo of a child (under 18) without a parent's or guardian's agreement; no account for a child unless a parent is present and agrees; a parent may ask at any time to remove a child's story, comment or photo, and the owner or an admin does it. The public tree already shows only first name, last name, years, `isLiving` and birth city; the rule does not change that.

## Стек и устройство

- Клиент: ванильный JS без сборщика, библиотеки в `web/vendor` (npm не нужен). Раскладка — единый алгоритм `web/family-layout.js` для браузера и сборки, без исключений для конкретных родственников; размеры карточек — `web/card-metrics.js`.
- Словари интерфейса — `locales/*.json`; после изменения: `python3 scripts/build_locales.py`.
- Python 3.10+ скрипты в `scripts/`: локальный редактор на 127.0.0.1 (не выставлять в интернет), сборка снимков, публикация, модель Firestore.

## Команды

| Что | Команда |
|---|---|
| Полный прогон (его же гоняет CI) | `sh tests/run_all.sh` — Node-тесты, сборка, редактор, браузер, `git diff --check` |
| Подготовка один раз | `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt playwright` |
| Синтетический сайт для ручной проверки | `.venv/bin/python tests/e2e_site.py` → <http://127.0.0.1:8765> |
| Эталон раскладки (только при согласованной смене геометрии) | `UPDATE_GOLDEN=1 node tests/test_layout_golden.cjs` |
| Сборка данных без деплоя | `scripts/publish_family.py --bundle <выгрузка> --build-only` |

## Данные

- Приватные данные — `Data/` (вне Git, кроме схем `Data/Information/*.schema.json`): `Information` (JSON PL/RU/EN/UK — выгрузка), `Photos`, `Project` (`family-tree-review.json`, `family-presentation.json`, `source-of-truth.json`), `Sources`, `Backups`. Также вне Git: `output/`, `tmp/`, `_to_delete/`, PDF, ZIP, `sdlc/backlog.md`, `sdlc/task.md`.
- Источник истины семейных сведений с 2026-12-02 — Firestore platform `apps/familyTree/trees/main` (подробно — `rules.md`, «Git и публикация»).
- Исходники от владельца: `Data/Sources/<ГГГГ-ММ-ДД>_<ID>/` — только присланные оригиналы и дословные подтверждения, без отчётов.
- Синтетические фикстуры: `examples/`, `tests/fixtures/` (в т.ч. `tests/fixtures/e2e/`).
- Фото: без ретуши и ИИ; групповые — обычная обрезка после одобрения владельца; личность по фото не определять.
- Не придумывать имена, даты, связи; `?` — неизвестная дата смерти, `...` — только при подтверждённом `isLiving: true`.

### Изменение данных

1. Присланные оригиналы и дословные подтверждения — в `Data/Sources/<ГГГГ-ММ-ДД>_<ID>/`.
2. Перед правкой — копия `Data/Information` и `Data/Project/family-tree-review.json` в `Data/Backups/<ГГГГ-ММ-ДД>-before-<ID>/`.
3. Правки сведений — локальным редактором через platform API; то, что API не делает, — по `deploy.md`, «Задачи по данным после переключения» (`--checkout` и `family:sync`). Факты меняются в польской записи; RU/EN/UK синхронизируются (`scripts/family_store.py` или редактор); имена: EN = PL, RU — русская кириллица, UK — украинская.
4. В `family-tree-review.json` — запись в `updates` (id, date, status, updatedPersonIds, source, changes с before/after) и отметка устаревшего рендера.

## Матрица проверки

- Ширины 320, 390, 430 CSS px, низкий альбомный (844×390), десктоп 1280×800.
- Языки PL/RU/EN/UK.
- Режимы: гость / вошедший член семьи / вход без членства / отозванный доступ; сайт / `file://` / локальный редактор.
- Правила раскладки: материнская ветвь слева, отцовская справа; ребёнок под родителями; боковые ветви не пересекают соседние; подтверждённая пара рядом.

## Выпуск

- Push в `main` → `.github/workflows/firebase-hosting.yml`: тесты → `scripts/build_hosted.py` (данные и фото берёт с live-Hosting) → Hosting `familytree-9505c`. Кит (`.kit`) в CI не загружается.
- Публикация семейных данных — только явно с локального компьютера: `publish_family.py --bundle` (сначала `--build-only`), по просьбе владельца. Порядок: если новый код не читает текущие опубликованные данные — сначала push кода, потом публикация; если код ждёт новых файлов данных — сначала публикация, потом push. После публикации — обновить запись в `updates` (`status`, `publishedOn`, `productionPublished`).
- PDF не пересоздаётся при каждом обновлении — только по явной просьбе.
- После деплоя проверить Actions и оба адреса (просмотр, карточка, фото, меню на телефоне, PDF).

## Что проверяет ревьюер

- Семейные данные, фото, имена, секреты не попали в код и Git.
- Единый алгоритм раскладки без исключений для конкретных людей.
- Гость не загружает Firebase SDK и не обращается к Firebase/Storage/API до «Войти»; выход очищает семейное состояние.
- Правила `?`/`...` для дат; переводы во всех четырёх языках.
- Если менялись данные — сравнение JSON с бэкапом из `Data/Backups/` и исходником из `Data/Sources/`.

## Отложенные задачи

См. реестр `backlog.md` и `rules.md`; задачи «Отложено пользователем» не начинать без снятия паузы.

## Роли: специфика

### product-manager
Указывать в задачах устройства, языки PL/RU/EN/UK и режим (сайт / локальный редактор). Реальные семейные подробности — обезличенно, с путём к локальному материалу.

### developer
Не генерировать PDF и не публиковать семейные данные (`scripts/publish_family.py`) без явного запроса. Входа, кроме согласованного Google-входа platform, и браузерной записи, кроме согласованных исключений из `rules.md`, не добавлять.

### devops
Не переводить `familytree-9505c` на Blaze. Сервисный аккаунт CI `github-familytree-deploy@…`, secret `FIREBASE_SERVICE_ACCOUNT_FAMILYTREE_9505C` (подробности — `deploy.md`). Контакты и приватные материалы не попадают в публичный Hosting, снимки и офлайн-пакеты.

### qa-tester
Тесты: `tests/*.cjs` (Node, без npm) — раскладка, языки, цвета, шкала поколений, подсветка; `tests/*.py` — сборка, редактор; `tests/test_e2e.py` (Playwright, Chrome) на `tests/fixtures/e2e/`, эталон `tests/golden/e2e-layout.json`. Проверять `?`/`...` и правила раскладки из «Матрицы проверки».

### designer
Зона: карточки и линии родства, цвета семейных ветвей и их смешение к основной персоне, цветовые области, шкала поколений, подсветка прямой линии, нижняя панель и просмотр фото, печатные карточки и PDF (A0 горизонтально; школьное требование — не менее A3). Мобильная шапка 56 CSS px + safe area. Правила раскладки не нарушать ради эстетики.
