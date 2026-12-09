# Регрессионные тест-кейсы сайта

Актуализировано: 27.11.2026, qa-tester. Эталон — поведение рабочей копии на эту дату (решение владельца: свет­лая карточка подсвечивает линию родства, тёмная открывает сведения).

Цель набора — чтобы будущая разработка и код-ревью не сломали то, что сейчас работает так, как хочет владелец. Каждый кейс имеет ID; автотесты называются по тем же ID (`test_TC_…`).

## Как пользоваться

| Когда | Что запустить |
|---|---|
| Перед коммитом и на код-ревью любой задачи | `sh tests/run_all.sh` — все автотесты (≈1–2 мин) |
| Перед выпуском и после деплоя | ручные кейсы раздела «Только вручную» по затронутой области + смоук production (M-PROD) |
| Автоматически | GitHub Actions перед каждым деплоем: при любом упавшем тесте публикации нет |

Подготовка один раз на Mac: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt playwright`. Браузерные тесты используют установленный Google Chrome; если его нет — `.venv/bin/python -m playwright install chromium`. Окно браузера можно увидеть: `E2E_HEADED=1 .venv/bin/python tests/test_e2e.py`. Синтетический сайт для ручной проверки: `.venv/bin/python tests/e2e_site.py` → <http://127.0.0.1:8765>.

Все тесты работают только на синтетических данных (`tests/fixtures/e2e/`, `examples/`). Настоящие семейные данные, фото и аккаунты в тесты не попадают.

### Правила поддержки
1. Задача, меняющая поведение, в том же изменении обновляет затронутые кейсы здесь и соответствующие тесты. Ревьюер проверяет, что тест изменён осознанно, а не ослаблен ради зелёного прогона.
2. Удалять или ослаблять тест без поручения владельца нельзя. Упавший тест = регрессия, пока не доказано обратное.
3. Эталон раскладки `tests/golden/e2e-layout.json` обновляется только при согласованном изменении геометрии: `UPDATE_GOLDEN=1 node tests/test_layout_golden.cjs`, разница показывается в задаче.
4. Новый дефект → сначала тест, воспроизводящий его, потом исправление.
5. Ручные проверки фиксируются в задаче и в `sdlc.md` со средой, шириной, языком и режимом; непроверенное указывается явно.

Обозначения: **E2E** — `tests/test_e2e.py` (Chrome), **U** — Node/Python-тест, **M** — вручную. Среды по умолчанию: десктоп 1280×800, гость, польский.

## 1. Загрузка и дерево

| ID | Сценарий и шаги | Ожидаемый результат | Авто |
|---|---|---|---|
| TC-LOAD-01 | Открыть сайт гостем | Заголовок вкладки «Moje drzewo genealogiczne · ‹основная персона›»; строка «N osób · M pokolenia»; автор; статус «Wersja tylko do odczytu»; видны «Jestem z rodziny», «Pobierz PDF», кнопка с именем основной персоны; нет ошибок JS и ответов HTTP ≥ 400 | E2E |
| TC-TREE-01 | Сравнить карточки с записями | У каждого человека ровно одна карточка; карточки не перекрываются; мать левее отца; ребёнок ниже родителей | E2E, U `test_family_layout` |
| TC-TREE-02 | Даты на карточках | Полная дата `ДД.ММ.ГГГГ`; живой — `…`; статус неизвестен — `?`; умерший без дат — `? – ?`; примечание к дате в скобках | E2E, U `test_dates` |
| TC-TREE-03 | Имена, фото, подписи | Нет имени — «Imię nieznane»; без фото — инициалы и «brak zdjęcia»; с фото — изображение; девичья фамилия «z domu …», профессия под именем; класс ветви root/mother/father | E2E |
| TC-TREE-04 | Шкала поколений | Слева отметки поколений с глобальной нумерацией, без пропусков и наложений при масштабе | E2E, U `test_generation_scale` |
| TC-TREE-05 | Линии | Линии родительства (градиент цветов ветвей), брака и братства нарисованы | E2E, U `test_line_routing`, `test_branch_colors` |
| TC-TREE-06 | Эталон автоматической раскладки | Позиции, поколения, ветви, цвета, порядок рядов и линии родства синтетического дерева совпадают с эталоном | U `test_layout_golden` |
| TC-TREE-07 | Правила раскладки на крайних случаях | Ребёнок по оси родителей; боковые ветви в своей области; независимые семьи не стягиваются к основной персоне; бывшие супруги не объединяются; при неудаче порядка после проекции используется исходный порядок семейных областей с теми же ограничениями; детерминированность | U `test_family_layout`, `test_display_preferences` |

Для STORY-019 исходный отказ на 133 узлах воспроизведён локально до исправления на исключённых из Git данных. Независимый публичный синтетический пример проверяет использование дополнительного порядка, геометрию и детерминизм; прежний алгоритм может находить для него решение после перестановок. Точное воспроизведение исходного отказа остаётся локальной проверкой, реальные семейные сведения в fixtures не переносятся.

## 2. Подсветка линии родства

| ID | Сценарий и шаги | Ожидаемый результат | Авто |
|---|---|---|---|
| TC-LIN-01 | Клик по светлой карточке | Карточка сведений **не** открывается; выбранная карточка с золотой рамкой (`aria-current`); тёмными становятся все прямые предки и потомки, без боковых родственников; появляются линии подсветки и кнопка «Wyczyść podświetlenie»; объявление для скринридера | E2E, U `test_lineage` |
| TC-LIN-02 | Клик по тёмной карточке | Открывается карточка сведений этого человека; он становится выбранным | E2E |
| TC-LIN-03 | Сброс | «Wyczyść podświetlenie» и Escape снимают подсветку, кнопка скрывается | E2E |
| TC-LIN-04 | Клавиатура | Enter на светлой карточке подсвечивает, повторный Enter открывает сведения | E2E |

## 3. Карточка человека

| ID | Сценарий и шаги | Ожидаемый результат | Авто |
|---|---|---|---|
| TC-DET-01 | Открыть мать (статус неизвестен) | Факты: дата/место рождения, «nieustalony», дата смерти `?`, место «nieznane»; «z domu»; родство: мать, отец, все супруги, дети, братья/сёстры; строка о разводе | E2E |
| TC-DET-02 | Живой и умерший | У живого нет полей смерти; у умершего «osoba zmarła», дата и место смерти | E2E |
| TC-DET-03 | Клик по родственнику | Открывается карточка родственника, диалог остаётся открытым | E2E |
| TC-DET-04 | Атрибуция фото ⓘ | Значок есть только у фото с лицензией; клик открывает атрибуцию; ссылки открываются в новой вкладке с `rel="noopener noreferrer"`; Escape закрывает только источники | E2E |
| TC-DET-05 | Фото | «Powiększ zdjęcie» открывает фото крупно, × закрывает | E2E |
| TC-DET-06 | Безопасность текста | HTML в заметках/именах показывается как текст и не выполняется | E2E |
| TC-DET-07 | Открытый вопрос | Раздел «Do wyjaśnienia» с текстом вопроса; даты `? – ?` | E2E |
| TC-DET-08 | Закрытие | × и Escape закрывают; фокус возвращается на карточку в дереве | E2E |
| TC-DET-09 | Гость | Кнопки Edit и «Pobierz zmiany» скрыты | E2E |

## 4. Поиск

| ID | Сценарий и шаги | Ожидаемый результат | Авто |
|---|---|---|---|
| TC-SRCH-01 | Ввести «lodzk» | Находятся все Łódzka/Łódzki, включая девичью фамилию, без учёта диакритики; в результате даты и «z domu» | E2E |
| TC-SRCH-02 | Выбрать результат | Человек подсвечен (сведения не открываются), карточка в центре экрана и в фокусе, поле очищено, список закрыт | E2E |
| TC-SRCH-03 | Нет совпадений / клавиши | «Nie znaleziono osoby.»; Escape закрывает список; Enter выбирает первый результат | E2E |
| TC-SRCH-04 | Поиск по году рождения | Находит человека по году | E2E |

## 5. Языки PL / RU / EN

| ID | Сценарий и шаги | Ожидаемый результат | Авто |
|---|---|---|---|
| TC-I18N-01 | Переключить язык в шапке | Интерфейс и переведённые имена на выбранном языке; выбор сохраняется после перезагрузки; возврат на PL восстанавливает польский | E2E |
| TC-I18N-02 | Язык в карточке человека | Сведения и вопросы на выбранном языке; селектор в карточке и в шапке синхронны; карточка не закрывается | E2E |
| TC-I18N-03 | Без перевода | Непереведённые поля остаются польскими; даты, ID и связи не меняются | E2E, U `test_i18n` |
| TC-I18N-04 | Полнота словарей | Все тексты страницы и все `t('…')` есть в RU и EN; ключи трёх словарей совпадают; плейсхолдеры `{value}` сохранены; `locale-bundle.js` соответствует JSON | U `test_contracts` |

## 6. Навигация по дереву

| ID | Сценарий и шаги | Ожидаемый результат | Авто |
|---|---|---|---|
| TC-VIEW-01 | + / − | Масштаб меняется шагом 25%/20%, подпись процента; максимум 250% | E2E |
| TC-VIEW-02 | «Całe drzewo» | Все карточки помещаются в область дерева | E2E |
| TC-VIEW-03 | Кнопка основной персоны | Масштаб 100%, основная персона в области видимости | E2E |
| TC-VIEW-04 | Перетаскивание фона | Дерево сдвигается; ничего не выбирается и не открывается | E2E |
| TC-VIEW-05 | Колесо / Ctrl+колесо | Колесо сдвигает, Ctrl/⌘+колесо масштабирует | E2E |

## 7. Карточки не перемещаются

| ID | Сценарий и шаги | Ожидаемый результат | Авто |
|---|---|---|---|
| TC-LAY-01 | Перетащить карточку мышью | Двигается дерево, карточка остаётся на месте; сведения не открываются. Ручной расстановки карточек нет (удалена 27.11.2026) | E2E |

## 8. PDF

| ID | Сценарий и шаги | Ожидаемый результат | Авто |
|---|---|---|---|
| TC-PDF-01 | «Pobierz PDF» | Скачивается `moje-drzewo-genealogiczne.pdf` (валидный PDF); кнопка снова активна | E2E |
| TC-PDF-02 | Содержимое PDF | Все карточки, фото с верными пропорциями, линии, легенда `?`/`…`; текст на выбранном языке | M, частично U `test_card_view` |

## 9. Сайт только для чтения

| ID | Сценарий и шаги | Ожидаемый результат | Авто |
|---|---|---|---|
| TC-RO-01 | Открыть сайт, открыть карточку, меню | Нет входа, кнопки Edit, расстановки карточек и ZIP-экспорта; в меню «Wersja tylko do odczytu» | E2E (TC-LOAD-01, TC-DET-09), U `test_hosted_build` |
| TC-STORE-01 | Языковые JSON в `Data/Information` | RU/EN-копии полные и совпадают с PL по фактам; ручная правка текста в копии становится переводом; изменённый факт в копии отклоняется; правка PL вручную помечает старые переводы устаревшими | U `test_family_store` |
| TC-STORE-02 | Сохранение в локальном редакторе | Обновляются все три файла `Data/Information`, журнал `Data/Project`, офлайн-снимок; резервная копия в `Data/Backups/editor`; при ошибке не меняется ничего | U `test_editor` |

## 10. Мобильная версия

| ID | Сценарий и шаги | Ожидаемый результат | Авто |
|---|---|---|---|
| TC-MOB-01 | 390×844, сенсор | Нет горизонтальной прокрутки страницы; быстрые кнопки внизу; основная персона видна; «Menu» содержит язык, PDF, поиск | E2E |
| TC-MOB-02 | Поиск из меню | Отдельное окно поиска; выбор результата закрывает окно и подсвечивает человека | E2E |
| TC-MOB-03 | Касания карточек | Первое касание подсвечивает, второе открывает нижний лист; «Rozwiń» разворачивает; «Pokaż w drzewie» закрывает | E2E |
| TC-MOB-04 | 320×640 | Нет горизонтальной прокрутки; основная персона и «Menu» видны | E2E |
| TC-MOB-05 | Низкое альбомное 844×390 | Мобильный режим, масштаб 75%, основная персона видна | E2E |
| TC-MOB-06 | Узкое окно с мышью 700×900; обычный десктоп 1280×800 | Узкое окно — мобильная раскладка без горизонтальной прокрутки; десктоп — не мобильная | E2E |

## 11. Сборка и публикация

| ID | Сценарий | Ожидаемый результат | Авто |
|---|---|---|---|
| TC-BLD-01 | Каждый подключённый в `index.html` файл | Существует и входит в `ASSETS` публикации; каждый `web/*.js` подключён; id, используемые скриптами, существуют и уникальны | U `test_contracts` |
| TC-BLD-02 | CI-сборка с данными с Hosting | Данные и фото переносятся без изменений по SHA-256; подмена/лишние файлы/обход пути останавливают деплой; пример не может заменить реальный сайт | U `test_hosted_build` |
| TC-BLD-03 | Локальный редактор | Атомарное сохранение, конфликты, резервные копии, проверки данных | U `test_editor` |

## 12. Пакеты изменений данных (`scripts/apply_family_changes.py`)

Синтетика: `tests/fixtures/family-changes/`.

| ID | Сценарий | Ожидаемый результат | Авто |
|---|---|---|---|
| TC-STORY-025-02 | Применить пакет дважды; конфликт `before`, цикл, противоречащие поколения, дубль, зарезервированный ID; блокировка источника истины | Старые ID и порядок сохранены, сиблинги и браки как множества, бэкап до записи. Повтор — NO-OP без записи файлов. Включённая позже операция применяется одна. Любой отказ ничего не пишет. Без checkout запись запрещена, `--dry-run` только читает | U `test_apply_family_changes` |
| TC-STORY-025-03 | Одноимённые сёстры с разными отчествами; точная, вычисленная, приблизительная дата, вариант, предание, погребение | Сёстры — разные записи, отчество не копируется. Приблизительное и вариант — только в `*DateNote`, вычисленная дата — с примечанием. Погребение не становится местом смерти, `isLiving: true` пакет не ставит, поля вне пакета не меняются | U `test_apply_family_changes` |
| TC-STORY-025-04 | Четыре языка и журнал review | Документы PL/RU/EN/UK проходят схему, факты совпадают. EN хранит польскую латиницу имён; в RU нет украинских букв и наоборот; устаревший перевод изменённого поля снимается. В `updates` есть before/after, источник, ID и бэкап; в `renderStatus.pendingPersonIds` — затронутые ID; у вопросов есть переводы | U `test_apply_family_changes` |

## 13. Портреты в Cloud Storage (STORY-023)

Синтетика: `tests/test_photo_inventory.py` (дерево), `tests/fixtures/family-photos/`, `tests/family-photos*.test.ts` и `tests/rules.test.ts` (репозиторий platform, эмуляторы Firestore/Storage). Реальные фото в автотестах не используются.

| ID | Сценарий | Ожидаемый результат | Авто |
|---|---|---|---|
| TC-STORY-023-01 | Инвентаризация и перенос синтетических портретов в эмулятор; скачать объекты, сверить SHA-256 | Оригиналы совпадают по SHA-256, миниатюры есть, документы `apps/familyTree/photos/{personId}` ссылаются на объекты | U `test_photo_inventory`; E `family-photos.emulator.test.ts` (platform) |
| TC-STORY-023-02 | Повторный запуск; обрыв и продолжение; подмена файла или объекта | Без дублей; итог полный; подмена останавливает перенос (код 1) с отчётом, документы не пишутся | E `family-photos.emulator.test.ts`, U `family-photos.test.ts` (platform) |
| TC-STORY-023-03 | Rules: гость, посторонний, отключённый, член семьи; запись клиентом | Гость и посторонний — отказ; семья читает объекты и документы; запись клиентом, токены и публичные ссылки невозможны | E `tests/rules.test.ts` (platform, `npm run test:rules`) |
| TC-STORY-023-04 | Снимок сайта и гостевая страница в Chrome | Портреты с Hosting (`photos/…`); в снимке и в сетевых запросах нет `storage.googleapis.com`, `firebasestorage`, `appspot.com` | U `test_hosted_build`; B `test_e2e` |

## 14. Скелетная загрузка и гостевой снимок v3 (STORY-021)

Синтетика: `tests/test_e2e.py` (классы `SkeletonLoading`, `StagedLoading`, `ReviewFixes`, `OlderSnapshotFormat`), `tests/test_data_source.cjs`, `tests/test_hosted_build.py`, `tests/test_snapshot_source.py`. Замеры на реальных данных и HTTPS — вручную.

| ID | Сценарий | Ожидаемый результат | Авто |
|---|---|---|---|
| TC-STORY-021-01…02 | Открыть сайт при задержанных портретах; отпустить их | Дерево и скелеты карточек сразу, без картинок; портреты заменяют скелеты, ничего не сдвигается | E2E `SkeletonLoading` |
| TC-STORY-021-03…04 | Портрет с ошибкой; работа при незагруженных портретах | Инициалы без битой картинки; поиск, язык, Details, масштаб работают | E2E `SkeletonLoading` |
| TC-STORY-021-05…06 | Порядок догрузки; PDF при незагруженных портретах | Видимые карточки первыми, параллелизм 6; PDF ждёт все портреты, один раз; сбои повторяются один раз и сообщаются | E2E `SkeletonLoading`, `ReviewFixes` |
| TC-STORY-021-09 | Скелет и `prefers-reduced-motion` | Скелет виден и неподвижен | E2E `SkeletonLoading` |
| TC-STORY-021-11…14 | Старт, Details, быстрая смена языка, поиск и PDF | Старт — только дерево, карточки языка и миниатюры; Details при открытии, один запрос на человека, ошибка с повтором; последний выбранный язык побеждает; поиск и PDF не грузят Details | E2E `StagedLoading` |
| TC-STORY-021-15 | Адаптер с источником «семья» (мок) | Тот же формат и три этапа; сбой источника — ошибка вызывающему, без подмены гостевым | U `test_data_source.cjs` |
| TC-STORY-021-08 | Сборка: обязательные файлы v3, лимит 5000, имя миниатюры, размеры, версии, `config.json` | Нарушение — отказ сборки | U `test_hosted_build` |
| — | Сайт старого формата без `data/view` | Работает по `data/tree*.json` | E2E `OlderSnapshotFormat` |
| M-STORY-021-10 | Реальный HTTPS, профиль 9 Мбит/с, ручной просмотр PDF | Время до дерева и объём не хуже замеров этапа A | M |

## 15. Вход и режим «семья» (STORY-027)

Синтетика: `tests/family_mock.py` (мок API, Firestore REST, Storage REST, заглушка SDK), `tests/test_e2e.py` (классы `Family*`), `tests/test_family_source.cjs`, `tests/test_hosted_build.py`. Реальный Google, Rules и bucket — вручную.

| ID | Сценарий | Ожидаемый результат | Авто |
|---|---|---|---|
| TC-STORY-027-01 | Гость: открыть, Details, полный просмотр, языки, поиск | Ни одного запроса к Firebase/Google/API/Storage, SDK и `config.json` не запрашиваются, портреты с Hosting; есть кнопка «Zaloguj się»; сайт без конфигурации — без кнопки | E2E `FamilyGuest` |
| TC-STORY-027-02 | «Войти»; копия SDK; поиск секретов | SDK грузится только после нажатия, первым идёт запрос `tree`; нет `gstatic`; SHA-256 файла согласован с `firebase-README.md` (согласованность, не подлинность); секретов нет | E2E `FamilySignIn` |
| TC-STORY-027-03…04 | Член семьи: этапы загрузки, имя из API, языки, поиск, линия, Details, PDF | `tree` → `people` → `details` с Bearer; страница не перезагружается; повторное Details из памяти; PDF со всеми портретами | E2E `FamilySignIn`, `FamilyModeBehaviour` |
| TC-STORY-027-05 | Аккаунты без права (PL/RU/EN/UK) | Сообщение и автовыход, гостевой снимок, нет запросов `people`/фото, флага нет | E2E `FamilyModeBehaviour` |
| TC-STORY-027-06 | Отказ API (503, сеть, 429) при входе, восстановлении, в сессии, в Details | Только сообщение с «Повторить»/«Wyloguj się», нет дерева, имён и индикатора; повтор открывает режим «семья» | E2E `FamilyModeBehaviour` |
| TC-STORY-027-07…08 | Портреты из Storage; отказы; токены | Миниатюры и оригинал из Storage с `Authorization: Firebase`, без `token=`; нет документа/404/403/битый файл — инициалы; в сайте нет адресов объектов | E2E `FamilyPortraits` |
| TC-STORY-027-10…11 | Выход; выход в другой вкладке | DOM, blob, хранилища, кэш очищены, нет запросов, флаг удалён; вторая вкладка возвращается к снимку | E2E `FamilySession` |
| TC-STORY-027-12…13 | Отзыв доступа, 401, смена аккаунта | Один повтор со свежим токеном, затем возврат к снимку с сообщением; данные прежнего аккаунта не видны | E2E `FamilySession` |
| TC-STORY-027-14…16 | Хранилища; вернувшийся член семьи; сессии нет; нет права | Только флаг и сессия SDK; ожидание вместо снимка, без окна Google; без сессии — гость, флаг удалён; без права — сообщение и выход | E2E `FamilySession` |
| TC-STORY-027-17 | Файлы гостя с `config.json` и без | Байт в байт, кроме `meta.json` (`signIn`) | U `test_hosted_build` |
| TC-STORY-027-18…19 | Языки, клавиатура, ширины 320/390/430/844×390; раскладка | Тексты локализованы, шапка не выше прежней, нет горизонтальной прокрутки; геометрия карточек та же, что у гостя | E2E `FamilyInterface`, `FamilyPortraits` |
| TC-STORY-027-20 | Число запросов; 429 | По одному `tree`, `people` на язык, `details` на человека; 429 — сообщение, не снимок | E2E `FamilySession` |
| DEF-QA-1 | Телефон 390×844: «Войти» из меню при 503, отказе, успехе | Меню закрыто, панель сообщения видна сверху | E2E `FamilyPhoneMenu` |
| — | Гонки и поздние ответы после выхода, отказ токена, язык во время входа, смена аккаунта, сбой `meta.json` | Состояние не меняется; сообщения и повторы корректны | E2E `FamilyReviewFixes`, U `test_family_source.cjs` |
| — | Настоящая копия SDK, сессии нет | Загружается, флаг удалён, гость | E2E `FamilyRealSdk` |

## 16. Модель и хранение семейных историй (STORY-029)

Синтетика: схема `Data/Information/family-tree-story.schema.json`, `tests/fixtures/stories/` (копии в platform `tests/fixtures/family-stories/`), дерево `tests/fixtures/firestore/expected-bundle.json`. Эмуляторы Auth/Firestore platform (`demo-platform`, нужна Java 21); production не используется. **P** — тест в репозитории platform: `api/tests/stories.emulator.test.ts` (`npm run test:family-stories`), `api/tests/stories.test.ts` (`npm run api:test`), `tests/family-stories{.test,.emulator.test}.ts` (`npm run check` / `test:family-stories`), `tests/rules.test.ts` (`npm run test:rules`).

| ID | Сценарий | Ожидаемый результат | Авто |
|---|---|---|---|
| TC-STORY-029-01 | Контракт: валидные и нарушающие примеры; локально — сверка фикстур с `Data/Information` | Валидные проходят, нарушающие отклоняются с указанием поля или отрезка; копии контракта в platform совпадают; совпадений с реальными людьми 0 (выводится только число) | U `tests/test_story_model.py`; P `api/tests/stories.test.ts`, `tests/family-stories.test.ts` |
| TC-STORY-029-02 | viewer A со связью создаёт историю (подложен `authorUid` B); B читает | То же содержимое, `savedName` отметки, `via` участников; автор = UID токена; даты и версия от сервера; повтор POST без дубля | P `stories.emulator` TC-02 |
| TC-STORY-029-03 | Создание без токена, без `access`, `enabled:false`, без `familyTree`, без связи, с неизвестным человеком, с отметкой вне участников, длина лимит+1; длина = лимит | 401/403/400, база не изменилась; длина = лимит принимается; все общие write-cases | P `stories.emulator` TC-03, `stories.test.ts` |
| TC-STORY-029-04 | Список: все, по человеку, «все выбранные» на 2 и 3 людях, страницы; без права | Новые сверху; частичные совпадения не возвращаются; последняя страница без `nextCursor`; без права — отказ без данных | P `stories.emulator` TC-04 |
| TC-STORY-029-05 | Правка и удаление: чужой viewer, editor, без связи; автор; admin (в т.ч. без связи); две параллельные правки | Отказ без изменений; автор и admin — успех; admin без связи правит и удаляет, но не создаёт; 409 `version_conflict` без перезаписи | P `stories.emulator` TC-05, «admin without a link» |
| TC-STORY-029-06 | `removePerson` участника; удаление истории с подчинёнными | История не меняется, новая с удалённым человеком — `unknown_person`; удалённая и подчинённые не читаются через API и прямым запросом, не выгружаются; остаётся надгробие `familyTree/story-tombstone@1` — только метаданные без текста (`id`, `treeId`, `authorUid`, `deletedAt`; `authorUid` нужен для права дочистки повторным DELETE автором или admin), ID нельзя создать заново (409); сбой дочистки — 503 и дочистка повтором; восстановления нет | P `stories.emulator` TC-06, тесты дочистки; `family-stories.emulator` (`--cleanup`) |
| TC-STORY-029-07 | Разметка в заголовке и тексте (`<script>`, `<img onerror>`, `javascript:`, сущности, переносы) | Возвращается побайтно | P `stories.emulator` TC-07; U `test_story_model.py` |
| TC-STORY-029-08 | Выгрузка → восстановление в пустую базу → выгрузка; аудит создания, правки, удаления | Выгрузка проходит схему, повторная совпадает (кроме времени), разделы комментариев и лайков есть; аудит: кто, когда, операция, ID; при правке — полный срез «до», при удалении — метаданные без текста, тексты прежних правок стёрты (`textRemoved`); клиенты аудит не читают | P `family-stories.emulator` TC-08, `stories.emulator` TC-08, `tests/rules.test.ts` |
| TC-STORY-029-09 | Гость; снимок, манифест, `file://`-пакет, вход PDF, Git | Гость без запросов к Firebase/API/Storage (TC-STORY-027-01); историй и их путей в снимке, пакете, входе PDF и `git ls-files` нет (кроме схемы и синтетики) | U `tests/test_story_privacy.py`; E2E `FamilyGuest` |

## 17. Связь аккаунта с человеком дерева и мини-карточка (STORY-030)

Синтетика: эмуляторы Auth/Firestore platform (`demo-platform`, Java 21), дерево `tests/fixtures/firestore/expected-bundle.json` (копия в platform `tests/fixtures/family-tree/`), контракт `$defs/member`, `memberAudit`, `meView` схемы `family-tree-story.schema.json`; сайт «семья» на моке `tests/family_mock.py` (`LINKS`, `/me`, аккаунт `admin`). **P** — тест в platform: `tests/family-members{.test,.emulator.test}.ts` и `api/tests/me.emulator.test.ts` (`npm run test:family-members`), `api/tests/me.test.ts` (`npm run api:test`), `tests/rules.test.ts` (`npm run test:rules`). Экраны историй, комментариев и лайков (STORY-031/032/037/038) ещё не сделаны: мини-карточка проверяется как компонент `GenealogyMiniCard`, вставленный тестом в Details; встраивание в экраны и пояснение «не связан» добавляются в кейсы этих задач.

| ID | Сценарий | Ожидаемый результат | Авто |
|---|---|---|---|
| TC-STORY-030-01 | Команда `family:member`: связать X и W с P1, X → P2, снять X, несуществующий `personId`; без `--apply`; повтор; аккаунт без права/отключённый/не Google; `--by`; неверный `--tree`; self-link → `confirm` | X и W оба на P1; у X одна связь P2, W не изменён; снятие; ошибка без изменений; `access/{uid}` не меняется; аудит `memberAudit` link/relink/confirm/unlink; без права — отказ, снятие — всегда; вывод без email и имён | P `tests/family-members.emulator.test.ts`, `tests/family-members.test.ts` |
| TC-STORY-030-02 | viewer со связью и без, editor, без членства, чужой, admin, отключённый, гость: прямой записью создать/сменить/снять свою и чужую связь, читать и писать `memberAudit`; через API — POST/PUT/PATCH/DELETE на `/me`, `/members` | Все попытки отклонены, снимок `members` и `memberAudit` до и после равен; API — 404/405, хранилище связей не вызывается | P `tests/rules.test.ts`, `api/tests/me.test.ts` |
| TC-STORY-030-03 | Аккаунт с именем и email «как у человека» без назначения: `/me`, создание истории | `personId:null`; история — 403 `not_linked`; связей не появилось | P `api/tests/me.emulator.test.ts` |
| TC-STORY-030-04 | Вход со связью: `/me`; хранилища; `/me` 404/503 → повтор; `/me` 403 | Один `/me` с Bearer после `tree`; `personId`, `isAdmin` только в памяти (нет в DOM, `window.GENEALOGY`, `localStorage`/`sessionStorage`/IndexedDB/Cache Storage); 404/503 — режим «семья» работает, повтор лениво; 403 — выход на снимок. Ответ API: поля `meView`, `no-store`, `Vary: Authorization`, без ETag, UID, email | E2E `FamilyAccount`; U `tests/test_family_source.cjs`; P `api/tests/me.test.ts` |
| TC-STORY-030-05 | Мини-карточка: автор с портретом, без портрета, длинное имя; PL/RU/EN/UK; нажатие | Портрет из Storage с `Authorization: Firebase` или инициалы, полоса ветви, имя и годы как на карточке на языке страницы; `aria-label` локализован; email/UID нет; нажатие открывает Details и выделяет человека | E2E `FamilyAccount` |
| TC-STORY-030-06 | Смена связи X → P2 после создания истории | `authorPersonId` истории — P2 в карточке и списке; в документе истории автор не скопирован | P `api/tests/me.emulator.test.ts` (истории; комментарии и лайки — STORY-037/038) |
| TC-STORY-030-07 | Снятая связь X; `removePerson` P3; языки | История сохранена, `authorPersonId:null`, `/me` P3 — `null`, запись отклонена; подпись «Członek rodziny / Член семьи / Family member / Член родини» цветом `--muted`, без кнопки, портрета и ссылки, следует за языком | P `api/tests/me.emulator.test.ts`; E2E `FamilyAccount` |
| TC-STORY-030-08 | Гость; снимок, манифест, `file://`, вход PDF, Git; вход A → выход → вход B (и из восстановленной сессии); поздний `/me` A | Гость без запросов (TC-STORY-027-01); маркеров связи, аудита и `/me` нет в данных снимка, манифесте, `file://`-пакете и входе PDF; `Data/` в Git — только схемы; после выхода нет мини-карточек, ответа A, `GENEALOGY_READY` только `{static, family}`; поздний ответ A не применяется к B; тестовый хук сайтом не создаётся | U `tests/test_story_privacy.py`, `tests/test_hosted_build.py`; E2E `FamilyAccount`, `FamilyGuest` |
| TC-STORY-030-10 | Мини-карточка на 320/390/430, 844×390, 1280×800 | Нет горизонтальной прокрутки страницы и панели, длинное имя переносится, область нажатия ≥ 44×44 | E2E `FamilyAccount` |

## 18. Самопривязка аккаунта к карточке (STORY-031)

Синтетика: эмуляторы Auth/Firestore platform (`demo-platform`, Java 21), дерево `tests/fixtures/firestore/expected-bundle.json`, контракт `$defs/selfLinkRequest` и `memberAudit.op: self-link` схемы `family-tree-story.schema.json`; сайт «семья» на моке `tests/family_mock.py` (`stories_enabled`, `LINKS`, `link_sources`, `same_name` — два одноимённых человека; аккаунты `member2` без связи, `member` со связью на `person_0003`, `admin`). **P** — тест в platform: `api/tests/selfLink.emulator.test.ts` и `api/tests/selfLink.test.ts` (`npm run api:test`), `tests/family-members.emulator.test.ts` (`npm run test:family-members`, команда `audit`), `tests/rules.test.ts` (`npm run test:rules`). Решения владельца 08.12.2026: самопривязка есть только при флаге историй (`FAMILY_TREE_STORIES_ENABLED`, иначе 404; на сайте блок — только при `stories:true` из `/me`); связь на удалённого из дерева человека = нет связи. Экраны историй, комментариев и лайков (STORY-032/033/037/038) ещё не сделаны: пояснение проверяется в слоте раздела «Истории» в Details (`.stories-write-slot[data-write-slot]`); места лайка, формы комментария, полной истории и вкладки добавляются в кейсы этих задач.

| ID | Сценарий | Ожидаемый результат | Авто |
|---|---|---|---|
| TC-STORY-031-01 | Аккаунт без связи (`stories:true`) входит, открывает Details; связанный аккаунт, admin, флаг историй выключен | После входа нет диалога, баннера, пояснения; в Details одно пояснение «Twoje konto nie jest jeszcze powiązane…» (`role="note"`) и кнопка «To ja — wybierz kartę»; у связанного, admin и при `stories:false` — ничего, слот скрыт | E2E `SelfLink` TC-01 |
| TC-STORY-031-02 | «To ja…» → поиск (два одноимённых, год, пусто, > 30 найденных) → выбор → «Anuluj» / × / Esc (из поиска и из подтверждения) / фон → подтверждение; только клавиатура (Tab, Enter, Space, стрелки, Esc) | Результаты — мини-карточки с именем, годами, полосой и линией словами (в тексте и доступном названии «Wybierz: …»); одноимённые различимы; подсказка об усечении; отмена любым способом — 0 POST, фокус на кнопке «To ja…»; подтверждение — ровно один POST с Bearer; во время записи кнопки заблокированы, Esc не закрывает; после — пояснение исчезает без перезагрузки, фокус на заголовке Details, объявление «Konto powiązane z kartą: …» | E2E `SelfLink` TC-02 |
| TC-STORY-031-03 | Сервер: X с `uid` Y в теле, лишнее поле, несуществующий/неверный `personId`, гость, без членства, `enabled:false`, отзыв права при кэше ACL; Y (связь admin или self) — POST другой карточки, PUT/PATCH/DELETE `/me/link` и `/me`, прямая запись `members`/`memberLocks`, чтение `memberAudit` | Все отклонены (400/401/403/404/405/409 `already_linked`), база не меняется; X к свободной карточке — 200 `familyTree/me@1` с `linkSource:"self"`, `no-store`; повтор той же карточки — 200 без записи; в интерфейсе нет действий смены или снятия своей связи | P `selfLink.emulator`, `selfLink.test`, `rules.test`; E2E `SelfLink` TC-01 |
| TC-STORY-031-04 | X → P1, затем `POST /stories` без нового входа; `family:member -- audit --op self-link`; Z → P1 и → карточка, назначенная admin; гонка трёх аккаунтов; admin `link` X → P2; связь X на удалённого человека; на сайте: 409 `card_taken`, 409 `already_linked`, 404, 429, 503, обрыв сети | История создаётся (201); аудит: время, `self-link`, `uid`, `personId`, прежняя карточка, без email и имён; Z — `409 card_taken`, база не изменилась; гонка — ровно одна связь; admin — `relink` с `previousSource:self`; связь на удалённого — самопривязка разрешена, прежняя карточка в аудите. Сайт: «Ta karta jest już powiązana z innym kontem — skontaktuj się z właścicielem drzewa» (`role="alert"`) и возврат к поиску; `already_linked` — диалог закрыт, `/me` заново; 404 — текст «Tej karty nie można teraz wybrać…» без повтора; 429/503/сеть — свой текст и «Spróbuj ponownie» | P `selfLink.emulator`, `family-members.emulator` (`audit`); E2E `SelfLink` TC-04 |
| TC-STORY-031-05 | PL/RU/EN/UK: пояснение, кнопка, диалог, ошибки, доступные названия; 320/390/430, 844×390, 1280×800 | Без польских остатков и ключей, RU совпадает с текстами критериев; нет горизонтальной прокрутки страницы, панели и диалога; области нажатия ≥ 44×44; поле поиска 16 px; на телефоне диалог на весь экран, «Tak, to ja»/«Anuluj» в видимой области | E2E `SelfLink` TC-05; M-STORY-031-01 |
| TC-STORY-031-06 | Гость (TC-STORY-027-01) при включённом флаге; X открыл выбор, POST ждёт ответа, выход; вход Y | Гость: нет слота, пояснения, диалога, запросов к Firebase/API; после выхода диалога и пояснения нет в DOM, хранилища пусты, поздний ответ X не применяется; у Y нет следов X в DOM и глобальных объектах | E2E `SelfLink` TC-06, `FamilyGuest` |

## 19. Чтение историй в Details и полная история (STORY-032)

Синтетика: мок `tests/family_mock.py` (`stories_enabled`, `stories` из `tests/fixtures/stories/e2e.json`: у `person_0003` 5 историй, у `person_0005` 3, у `person_0007` 1 — общая с `person_0005`, у `person_0011` нет; отметки со своим текстом и без, удалённый `person_0099`, XSS-строки, слово из 80 символов, история на русском; авторы со связью, без связи и с удалённой карточкой). Авто — класс `FamilyStories` в `tests/test_e2e.py`, транспорт и тексты — `tests/test_family_source.cjs`, фикстура — `tests/test_story_model.py`, приватность — `tests/test_story_privacy.py`.

| ID | Сценарий | Ожидаемый результат | Авто |
|---|---|---|---|
| TC-STORY-032-01 | Член семьи открывает Details P0/P1/P3/P5; флаг выключен, `/me` 404 или 503; гость | Порядок «Семья → Истории → Жизнь» (у гостя и без секции — прежний), «+ Добавить историю» в заголовке; у P5 3 новые сверху, строка «название / автор · дата / 2 строки», отметки — текст; «Członek rodziny» серым; у P0 пустое состояние с именем; без флага или `/me` — ни секции, ни запросов `/stories` | Да |
| TC-STORY-032-02 | "Все истории (5) →" in Details of P5, a story of the tab, "‹ Rodzinne historie" (changed 08.12.2026 with STORY-036: the link opens the tab with the person filter, the temporary list in the panel is gone) | The panel closes; the tab "Rodzinne historie" opens with the filter P5 (`#stories?people=person_0003`), 5 cards newest first, the focus on the tab heading; a card opens the full story in the panel, "‹ Rodzinne historie" (and Esc) closes the panel and the focus is on the card; the tab asks `/stories` once; the way back needs no request | Yes (`FamilyStories`, `test_TC_STORY_032_02_all_stories_open_the_tab_with_the_person_filter_and_back`; the whole tab: section 23) |
| TC-STORY-032-03 | S у P1 и P3; правка заголовка и удаление в моке; повторное открытие | Новый заголовок у обоих; после удаления S нет ни у кого | Да |
| TC-STORY-032-04 | Полная история с отметками, удалённым человеком; Details прокручен | Порядок блоков, `transform` дерева не меняется, `#2b5ea7` + подчёркивание + pointer, имя по текущей карточке; удалённый — `--muted`, `span`; `scrollTop` и фокус восстановлены; отметка и чип открывают Details человека | Да |
| TC-STORY-032-05 | XSS-история и длинное слово, 320 и 1280 | Нет `dialog`, `script`/`img`/`b`/`a` из текста, `window.__xss` нет; `pre-wrap`, переносы строк, нет горизонтальной прокрутки | Да |
| TC-STORY-032-06 | Русская история; PL→RU→EN→UK в Details и в истории; пустое состояние и ошибка | Текст не меняется; подписи, даты, `aria-label` переведены, польских ключей нет; выбор сохраняется | Да |
| TC-STORY-032-07 | Задержка ответа, 500, «Повторить», `prefers-reduced-motion` | 3 скелетона без анимации (с анимацией без reduce); ошибка в секции, остальной Details работает; повтор загружает; хранилища без историй | Да |
| TC-STORY-032-08 | Гость с флагом; выход; 401 и 403 на `/stories`; другой аккаунт | Гость — ничего и ни одного запроса; после выхода/отзыва/смены — нет секции, истории, заголовков и текстов в DOM, хранилищах и глобальных объектах; `file://` и данные PDF — `test_story_privacy` | Да |
| TC-STORY-032-09 | 320/390/430, 844×390, 1280: Details, список, история; клавиатура | Нет горизонтальной прокрутки, области ≥ 44×44 (кроме строчных отметок в тексте), на телефоне история раскрывает лист; Tab/Enter/Esc, видимый фокус, возврат фокуса | Да (+ M-STORY-032-01) |
| Регрессия STORY-030/031 | 030-04 шаг 2, 030-05, 030-06, 030-07, 031-01 шаг 2, 031-03 шаг 3 на экранах историй | Пояснение «не связан» и «To ja» в секции и в полной истории (одно на экран), после привязки — кнопка добавления; мини-карточка автора (портрет из Storage, языки, переход); автор по текущей связи; «Członek rodziny» на 4 языках; нет действий смены связи | Да |


## 20. Create, edit and delete a family story (STORY-033)

Synthetic data: the mock `tests/family_mock.py` has an in-memory server for `POST/PUT/DELETE/GET /stories` with the platform rules (links, versions, `story_exists`, tombstones, rights of the author and the admin), a fault queue (`write_faults`), holds per method and state shared between browser contexts (a second device). Accounts: `member` (linked to `person_0003`), `member2` (not linked; linked in some cases), `admin`, a guest. Auto: `tests/test_story_editor_e2e.py` (browser), `tests/test_story_write.cjs`, `tests/test_family_source.cjs`, `tests/test_data_source.cjs` (Node).

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-STORY-033-01 | Empty, whitespace-only, too long form; add the same person twice; remove; direct bad requests | Field errors as text with `aria-describedby`/`aria-invalid`, focus on the first error, no request; a person is added once; remove button >= 44x44; the server answers 400 with the right code; text never runs as HTML | Yes (`Creation`) |
| TC-STORY-033-02 | Double click on Save with a held answer; second account reads | One request, button disabled and fields read-only while it runs, no "saved" before the answer, draft deleted after 2xx, story opens with focus on its title; another account sees it; author, language, participants are stored | Yes (`Saving`) |
| TC-STORY-033-03 | Offline, 500/503, timeout, 429, 400 limit, 403, 409 (`story_exists`, `version_conflict`) each followed by a retry | Localized text says nothing was saved and where the text stayed; retry saves; the same id is reused after a network failure and replaced after `story_exists`; a 403 of the operation does not sign out; a conflict offers "my version" / "load the latest" | Yes (`Failures`) |
| TC-STORY-033-04 | Typing, reload, browser restart (persistent profile), another person's "+ Dodaj historię", delete the draft, cancel, damaged record, person who left the tree | Key `familyTree.storyDraft.<uid>` holds only title, text and person ids; restored every time; delete asks first; a damaged record is deleted; a missing person is dropped with a notice | Yes (`Drafts`) |
| TC-STORY-033-05 | Sign-out, sign-out in another tab, account switch, foreign draft in the browser, revoked access (403 then `/me` 403), expired session (401), guest | The draft and the editor disappear; no key of another account survives; the draft of A never opens for B; a guest loads no SDK, makes no request and deletes found drafts | Yes (`Isolation`) |
| TC-STORY-033-06 | Edit and delete as author, as admin, as someone else; unchanged or changed edit left by Cancel, Esc, back; delete confirm; failed delete; story deleted elsewhere | Buttons only where the server's `canEdit` is true; edit writes nothing to `localStorage`; "Odrzucić zmiany?" only when changed; delete asks, removes everywhere, retries after an error; an admin keeps the author | Yes (`Managing`) |
| TC-STORY-033-07 | Keyboard and focus | Focus on the editor heading, back on the opener button after Cancel/Esc; Esc closes the search first, then the editor; Enter in the title goes to the text; every control has a name | Yes (`FocusAndKeyboard`) |
| TC-STORY-033-08 | 1280x800, 320, 390, 430, 844x390 | No horizontal scroll, Save and Cancel inside the screen and >= 44x44, inputs >= 16px on phones, sticky bar at the bottom on desktop, at the top on a phone with Cancel left and Save right | Yes (`Geometry`); real keyboard: M-STORY-033-01 |
| TC-STORY-033-09 | PL/RU/EN/UK with typed text | Every caption is translated, typed text and people stay, a story keeps the language it was written in | Yes (`Languages`) |

## 21. Photos of a family story (STORY-034)

Synthetic data only: the browser tests generate their images (JPEG with GPS and `Orientation=6`, PNG, WebP, 10 485 760 and 10 485 761 byte files, a text file named `.jpg`) in a temporary folder; the only committed picture is the 96x64 synthetic HEIC `tests/fixtures/stories/photos/synthetic-gps.heic`. The mock `tests/family_mock.py` emulates the rules of the incoming prefix of Cloud Storage and the checks of the server (bytes, size, number, whose upload it is); GPS stripping, HEIC conversion, deletion of objects, backup and restore are verified in platform (`api/tests/images.test.ts`, `photos.test.ts`, `storyPhotos.emulator.test.ts`, `tests/family-story-photos*.test.ts`, `npm run api:test`, `test:family-stories`, `test:rules`). Auto: `tests/test_story_photos_e2e.py` (browser), `tests/test_story_photos.cjs` (unit), `tests/test_story_privacy.py` (Git, snapshot, manifest, package).

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-STORY-034-01 | Field and hint; JPEG, PNG, WebP; HEIC in another story; a fourth photo; 10 485 760 and 10 485 761 bytes and a renamed text file; bypassing the client: 4 photos, 10 485 761 bytes, `text/plain`, text declared as JPEG, another account's folder, overwrite | The hint names the limits, GPS removal, no cropping, no portrait; four formats accepted, HEIC shown without any action; no fourth; the exact limit passes, the others say "Zdjęcie N nie zostało dodane (…)" and the story is saved without them; the server refuses the bypass (rules 403, API 400 `photos_invalid`, `photo_type`, `photo_missing`) | Yes (`Field`; server side also platform) |
| TC-STORY-034-02 | Held upload; cut upload then Retry; double click on Retry; answer lost after the file arrived; × on an uploaded photo; Cancel with an uploaded photo; closed tab then the lifecycle rule | Progress bar and percent on the tile; Save waits for uploads; retry uses the same file id and makes one photo; × and Cancel delete the upload at once; what a closed tab leaves is removed by the lifecycle rule (within 2 days at most): objects equal the photos of the saved stories | Yes (`Upload`; the lifecycle rule and the cleanup command: platform) |
| TC-STORY-034-03 | JPEG with GPS and Orientation 6, PNG, WebP, HEIC with GPS | No GPS tag in the stored file; pixels of JPEG/PNG/WebP identical to the source; HEIC same size, PSNR >= 40 dB; on screen the orientation of the source | Yes (`Pixels` on screen; bytes: platform `images.test.ts`) |
| TC-STORY-034-04 | Direct read of a photo: no token, wrong scheme, account without right, member; `token=`; an upload; DOM; snapshot, manifest, package, PDF input, Git | Member 200 with `Authorization: Firebase`; others 401/403; no download token or public link anywhere; nothing in `data/*`, manifest, `file://` package, PDF input; one tiny synthetic file in Git | Yes (`Privacy`, `test_story_privacy.py`) |
| TC-STORY-034-05 | Story with wide, tall, square photo: Details row, full story, viewer; look for "make portrait" | Thumbnail of the first photo with "+2"; gallery after the text, `object-fit: contain` on the neutral ground; the viewer of the page opens; no portrait action; tree cards unchanged | Yes (`Gallery`) |
| TC-STORY-034-06 | Remove a photo of S1, delete S2; export, restore | Objects of the removed photo and of S2 are gone; export holds the rest and the restore matches the checksums; nothing in Git | Yes (`Cascade` in the browser; export/restore: platform emulator) |
| TC-STORY-034-07 | Draft with photos, reload; open a photo, sign out, sign in as another account; guest | The draft keeps only how many photos there were and says "choose them again"; after sign-out the `blob:` addresses fail, no photo in the DOM, Cache Storage, IndexedDB or any storage; the guest makes no request | Yes (`Privacy`) |
| TC-STORY-034-08 | PL/RU/EN/UK; 320, 390, 430, 844x390, 1280x800; camera and gallery of iOS Safari (HEIC) and Android Chrome | Captions and messages translated; no horizontal scroll, controls >= 44x44; the camera and the gallery of a real phone work | Yes (`Languages`) + manual M-STORY-034-01 (NOT performed: the owner has no phone check) |

## 22. Marks "@" in the text of a family story (STORY-035)

Synthetic data only: the browser tests of `tests/test_story_mentions_e2e.py` use the editor of STORY-033 on the mock API; the API answers rename person_0008 to "Anna Testowa", so person_0003 (1982) and person_0008 (1952) are namesakes that differ by years, relatives and line. A paste is simulated with a `ClipboardEvent` carrying plain and HTML text; real keyboards, autocorrect and screen readers are manual (M-STORY-035-01, M-STORY-035-02). Unit checks of the body, the request and the v 2 draft: `tests/test_story_write.cjs`.

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-STORY-035-01 | "@" and letters; arrows, Enter, Esc, mouse; a name typed without "@" or a choice; a pasted "@name"; "@" inside an address; no match; the search of another language | The list shows portrait or initials with the branch band, name, years, kinship hint and line, so namesakes differ; Enter or a click makes a mark and a participant with "@1"; Esc keeps the typed text and does not close the editor; a name without a choice and a pasted "@name" (plain text, HTML dropped) make no mark and no participant | Yes (`Suggestions`) |
| TC-STORY-035-02 | The button "@ Oznacz w tekście" at the cursor, in the middle of a text and without focus; a letter; Backspace and Delete next to a mark; select all | "@" is inserted at the cursor and the prompt "Zacznij wpisywać imię" shows no list until the first letter; the mark is blue (#2b5ea7) on #e9f0fa and is one object; Backspace, Delete and a selection erase it whole | Yes (`Button`) |
| TC-STORY-035-03 | Press a mark: own text, change the person, "Użyj imienia z karty"; keyboard; 120 emoji; HTML as own text; language switch | The own text shows; changing the person moves the mark and the participant (a person added by the button stays as "+", one only marked leaves without a notice); without own text the name is the one of the card in the current language; Esc closes the settings and returns to the mark; own text is limited to 100 code points and is never HTML | Yes (`Editing`) |
| TC-STORY-035-04 | "+" person marked twice; erase one mark, then the last; "Przywróć"; erase two marks at once; request of a story with marks | Badge "@2", then "@1"; no cross at "@N"; legend under the list; after the last mark the person leaves the list even if added by "+" and the notice reads as in design-rules; "Przywróć" puts the mark at the same place and the person back at the same position; the request has `via` "mention" exactly for the marked people and no saved names | Yes (`Participants`) |
| TC-STORY-035-05 | Draft with marks and an own text, reload; a mark of a person who left the tree; save; second device in the editor and in the full story; edit the text of a saved story | The draft is v 2 (ids and own texts, no names) and the marks come back as objects; the saved story has "text + personId" and the server's saved names; the second device shows the same marks, own text and participants, and the full story has links; typing in a saved story keeps its marks | Yes (`Persistence`) |
| TC-STORY-035-06 | 320, 390, 430 and 844x390 (emulation): open the suggestions | Rows are at least 44 px; the list is pinned to the bottom of the visible screen (fixed) and takes at most half of it; the line being written is above it; no horizontal scroll; field font at least 16 px | Yes (`Phones`); real keyboards: M-STORY-035-01 |
| TC-STORY-035-07 | Roles and names; four languages | Field `textbox` with `aria-expanded`, `aria-controls`, `aria-activedescendant`; `listbox` of `option` rows with `aria-selected`; the live region says "Wybrano: ..., N z M"; marks are buttons with a name; captions, notice, legend and names exist in PL/RU/EN/UK | Yes (`Accessibility`); VoiceOver: M-STORY-035-02 |

## 23. Tab "Rodzinne historie" with the filter by people (STORY-036)

Synthetic data only: the browser tests of `tests/test_stories_tab_e2e.py` use the page and the mock API of `tests/test_e2e.py` (`FamilyPage`, `family_mock.py`) with `tests/fixtures/stories/tab.json`: 32 stories whose participants overlap (P1..P5 = person_0001..person_0005, patterns of 1 to 5 people, so some stories have only part of any set; one story has a person who left the tree), loaded as 0, 1, 5, 22 or 32 stories. Default: a family member (`member`, linked with person_0003), PL, 1280x800, the stories flag on in the mock. The iOS Safari floating button and the visual keyboard check are manual (M-STORY-036-01, M-STORY-036-02: NOT performed, the owner has no phone check). The pure address and filter rules are in `tests/test_stories_tab.cjs`; the all-stories request is in `tests/test_family_source.cjs`.

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-STORY-036-01 | 1280x800 and 390x844, 32 stories: move and zoom the tree, select a person, switch to "Rodzinne historie" (on 390 through the menu), come back; resize the window on the tab | Desktop: the switch "Drzewo / Rodzinne historie" is in the toolbar, the selected item has a white ground, bold text and a border; search, zoom and the tree are hidden; phone: the switch is the first item of the menu, the second header line is "Rodzinne historie", the header height is the same (56 px); the `transform`, the scale and the selected person are unchanged after coming back, also after a resize on the tab | Yes (`Switch`) |
| TC-STORY-036-02 | 32 stories: open the tab, press "Pokaż więcej", open a card, go back, press a person of the full story and a chip of a card | Newest first, 30 at a time and one request; the column is at most 780 px, one card per row; a card has the title, the author and the date, at most 3 lines of text, the chips of the participants (a person who left the tree is plain text); a mark @ is plain text; a card opens the full story, Esc or "‹" closes the panel with the focus on the card; a chip or a person of the story shows the person in the tree (the tab closes) | Yes (`Cards`) |
| TC-STORY-036-03 | 32 stories: add P1, P2, P3, remove P3 with the cross, add a person who is in no story, reset; a family of 0 stories in PL/RU/EN/UK; a family of 1 story | Only the stories with every chosen person (10 for P1+P2, 4 with P3), the count above the list is right, the matching chips are highlighted (bold, border and an accessible "w filtrze"); nothing found: the text with the chips and one "Wyczyść filtr"; reset brings all 32 back with no new request; an empty family: the text (RU exactly "Семейных историй пока нет. Расскажите первую — её увидит вся семья.") and the button "+ Dodaj historię" in every language, no filter | Yes (`Filter`) |
| TC-STORY-036-04 | P1, P2 filter and the address; Back and Forward; the address in a new context; `#stories?people=P1,UNKNOWN,person_0099,...`; more than 10 people; Details of person_0003 "Wszystkie historie (N) →" | The address is `#stories?people=person_0001,person_0002`; Back/Forward walk the filters, the tab and the tree without a new request for the filter; a new context shows the same tab; unknown, removed and repeated ids are dropped, the address is cleaned and the console has no error; at most 10 people (the field is disabled with a hint); from Details the tab opens with the filter of that person and Back returns to the tree with the person | Yes (`Address`) |
| TC-STORY-036-05 | Filter P1, P2: "+ Dodaj historię" on 1280x800 and 390x844; remove P2; close; reset the filter; open again; save without a participant; save a story from the tab and delete it | Desktop: the button is under the heading and above the filter; phone: a floating button 12 px + the safe area above the bottom, the last card is not covered; the editor opens with P1, P2 as participants with "+", P2 can be removed; the draft of the account wins over the filter when it exists (delete it, and a blank form has no participants); "Zapisz" without a participant sends nothing and shows the error at "Uczestnicy"; a saved story is at the top of the list without a new read, the way back is the tab, a deleted one leaves the list; an account without a card sees the notice, not the button | Yes (`Add`) + manual M-STORY-036-01 (iOS Safari, NOT performed) |
| TC-STORY-036-06 | A guest with `#stories?people=person_0003` and `#stories`; the same with the stories flag off; the `file://` package; a member signs out on the tab; the API answers 401 on the tab; signing in on an address with a filter | The ordinary tree, no switch, no menu item, no tab; no request to Firebase, the API or Storage; the address is left as it is; the file package asks nothing but its files; after a sign-out or a 401 the guest tree, the address without `#stories`, and no story, filter or draft in the DOM, `localStorage`, `sessionStorage`, IndexedDB or the caches; signing in on the address opens the tab with the filter | Yes (`GuestAndSessions`) |
| TC-STORY-036-07 | The mock holds the answer 2 s, then 500; "Spróbuj ponownie"; a second failure; the tree afterwards; the API turns the stories off while the tab is open | Skeletons (3, the size of a card) while it loads, still there after 2 s; then the message and "Spróbuj ponownie" (`role=alert`), no card; a retry loads 30 cards; the tree keeps its `transform` and selected person; when the API answers 404 the tab closes quietly and the switch goes | Yes (`Loading`) |
| TC-STORY-036-08 | PL/RU/EN/UK with 1, 2, 5, 22 results (also while the tab is open and the language changes); 320, 390, 430, 844x390, 1280x800; the keyboard | Captions, accessible names and the count are translated, the plural form is right (PL "1 historia, 2 historie, 5 historii, 22 historie", RU "1 история, 2 истории, 5 историй, 22 истории", EN "1 story, 22 stories", UK "1 історія, 2 історії, 5 історій, 22 історії"); no horizontal scroll, long names and titles wrap, targets are at least 44 px and the field text is 16 px on a phone; the switch, the filter field, the suggestions, the cross and the cards work with the keyboard; Esc closes the suggestions and the focus is in the field (the tab stays); Esc in the story returns to the card | Yes (`Languages`, `Keyboard`) + manual M-STORY-036-02 (visual keyboard check, NOT performed) |

## 24. Comments on family stories (STORY-037)

Synthetic data only: the browser tests of `tests/test_story_comments_e2e.py` use the page and the mock API of `tests/test_e2e.py` (`FamilyPage`, `family_mock.py`, which answers the comment endpoints with the semantics of platform-api: author = the account of the token, body exactly `{id, language, body}`, text 1..2000 code points, 200 comments per story, a repeat of the same comment is 200, `comment_exists`, `comments_limit`, `not_linked`, 404 for a story that is gone, `commentCount` in every story view, deleting a story removes its comments) with `tests/fixtures/stories/e2e.json`: the story "Wakacje z wnuczką" has 3 comments (admin, `member` and `u-gone` whose card left the tree), "Anna: trzecia historia" has one of the unlinked `member2` with markup, line breaks and a word of 80 characters. Default: a family member (`member`, linked with person_0003), PL, 1280x800, the stories flag on in the mock. TC-STORY-037-04 (the rights of the server, the emulator) and the export and the restore of TC-STORY-037-06 are checked in platform (`api/tests/comments.test.ts`, `api/tests/comments.emulator.test.ts`, `tests/family-stories.emulator.test.ts`); the mock here follows the same contract. The pure rules (limit in code points, the request, the failure kinds, the plural names, the captions in four languages, no storage) are in `tests/test_story_comments.cjs`; the three requests and the validation of every answer are in `tests/test_family_source.cjs` and `tests/test_data_source.cjs`. Real phones: M-STORY-037-01 (NOT performed).

| ID | Scenario | Expected result | Auto |
|---|---|---|---|
| TC-STORY-037-01 | The author A opens the full story with 3 comments of different authors; looks for "Edytuj" and "Odpowiedz"; sends a change of a comment (PUT, PATCH) and a reply (POST to a comment) around the interface | "Komentarze (3)", the oldest first; every comment has the mini card of its author, the date and the text; only A's own is marked "ty" and has "Usuń"; an author without a card is "Członek rodziny" in `--muted`; no edit and no reply action; the server answers 404 and the stored text is unchanged | Yes (`test_TC_STORY_037_01_...`) |
| TC-STORY-037-02 | A sends: blank, spaces, 2001 characters; exactly 2000 code points (emoji); a normal one with CRLF; the same text again; each of offline, 500, 403, 429 then "Spróbuj ponownie"; the text changed after a failure; a double press and Control+Enter while sending; the story deleted meanwhile | No request for blank and over the limit, the message at the field (`aria-invalid`, the counter "Znaków: 2001 z 2000" near the limit); 2000 code points is accepted; the comment appears at the bottom only after the answer, the number grows, the field is empty and keeps the focus, the text is trimmed with LF; the same text is a new comment (new id); every failure has its localized message and "Spróbuj ponownie" (focus on it), the text stays in the field, the retry uses the same id and adds exactly one comment; another text is another id; while sending the button is disabled and the field read-only, one request only; the story that is gone closes the story with "Historia została usunięta." | Yes (`test_TC_STORY_037_02_...`, 4 tests) |
| TC-STORY-037-03 | A deletes an own comment: "Usuń", cancel, Escape, confirm; A has no "Usuń" at the comments of others (and a request to delete another's is refused); an admin deletes any comment, once with a failing 500 and "Spróbuj ponownie"; a comment already deleted by somebody | The confirmation is inside the comment: "Usunąć komentarz? Nie będzie można go przywrócić.", a dark red button (`#9b3b2b`) and "Anuluj" with the focus; cancel and Escape keep the comment (the panel stays), the focus returns to "Usuń"; after the confirm the comment is gone from the list and the server, "Komentarze (N-1)"; the admin has "Usuń" on every comment; a failed delete says so and can be repeated; a comment that is gone already is removed without an error | Yes (`test_TC_STORY_037_03_...`, 3 tests) |
| TC-STORY-037-04 | The rights of the server (emulator): a forged author, an account without a link, a story that is gone or a tombstone, a guest, no membership, `enabled:false`, deleting another's comment | Author = the token; every other attempt is refused and the database is unchanged | Platform (done there); the mock here follows the same contract |
| TC-STORY-037-05 | Comment with `<img onerror>`, `<script>`, line breaks and a word of 80 characters, written in Ukrainian, page in Polish; 320 and 1280; the language of the page changed | No new `img`, `script`, `iframe`, `a`, no new `dialog`, `window.__xss` unset, the markup is visible as characters; `white-space: pre-wrap`, the line breaks are kept and the long word wraps; no horizontal scroll; `lang="uk"`; the text is not translated | Yes (`test_TC_STORY_037_05_...`) |
| TC-STORY-037-06 | A story with 3 comments: open Details (rows) and the tab; add one, go back, reopen; delete one; add from a card of the tab; delete the story | The counters of the row and of the card equal the number of comments after adding and after deleting, and after a reopening (a new read); 0 is shown too ("0 komentarzy"); accessible name by plural; deleting the story removes its comments from the server; the export and the restore: platform | Yes (`test_TC_STORY_037_06_...`, 2 tests) |
| TC-STORY-037-07 | `member2` (no link) opens the story, then links with "To ja"; a guest; the flag off; A types, signs out, B signs in; the admin removes the link of an author | An unlinked account reads the comments, has no form, one notice with "To ja — wybierz kartę" (44 px); after the link the form appears with no reload and the first comment is signed with the new card and "ty"; a refused comment (link removed) shows the notice and keeps the text; a guest or the flag off: no comment, no request; after a sign-out and another account no comment text (also the unsent one) is in the DOM, `localStorage`, `sessionStorage`, IndexedDB, the Cache Storage or the globals of the page; an author whose link was removed or who left the tree stays as "Członek rodziny" (`--muted`, no card, portrait or link), the comment and the number stay | Yes (`test_TC_STORY_037_07_...`, 5 tests; also `tests/test_story_privacy.py`) |
| TC-STORY-037-08 | PL/RU/EN/UK; 320, 390, 430, 844x390, 1280x800; the states loading, error, empty; the keyboard path; the phone keyboard (the viewport shrinks) | Captions, the date, the messages, the delete question and the accessible names are translated, the counter name has the right plural form (PL "1 komentarz, 2 komentarze, 5 komentarzy", RU "1 комментарий, 2 комментария, 5 комментариев", UK "1 коментар, 2 коментарі, 5 коментарів", EN "1 comment, 2 comments"); skeletons while loading, an error with "Spróbuj ponownie" (the send button is off until the list is known), "Nie ma jeszcze komentarzy."; no horizontal scroll, targets at least 44 px, the field text 16 px; write with the keyboard, Tab to "Wyślij", Enter sends, Control+Enter in the field sends, "Usuń" opens the confirmation on the safe button, Escape returns to "Usuń"; with the viewport shrunk to the part above the keyboard (390x844 and 844x390) the field and "Wyślij" are inside the visible part of the panel (the sticky bar gives way while the field has the focus on a phone on its side) | Yes (`test_TC_STORY_037_08_...`, 6 tests) + manual M-STORY-037-01 (NOT performed) |

Эти проверки не автоматизированы (визуальное качество, реальные устройства и production). Выполнять по затронутой области перед выпуском.

| ID | Проверка | Ожидаемый результат |
|---|---|---|
| M-PROD | Смоук production после деплоя: <https://familytree-9505c.web.app> | Сайт открывается без ошибок; число людей/поколений и фото совпадают с ожидаемым; карточка, поиск, языки, PDF работают |
| M-VIS-01 | Визуальное соответствие `design-rules.md` | Цветовые области за карточками, градиенты линий, тёмные карточки линии родства читаемы; ничего не обрезано на 320/390/430/десктопе |
| M-VIS-02 | Реальное дерево | Правила раскладки на настоящих данных: материнская ветвь слева, отцовская справа, боковые ветви не пересекают соседние, дети под своими родителями |
| M-DEV-01 | iPhone Safari и Android Chrome | Касания, щипок для масштаба, нижний лист, окно поиска, клавиатура не перекрывает поле |
| M-A11Y-01 | Только клавиатура и VoiceOver | Tab по кнопкам в логичном порядке, видимый фокус, объявления подсветки и открытия карточки |
| M-PDF-01 | Открыть скачанный PDF | См. TC-PDF-02 |
| M-EDIT-01 | Локальный редактор (`Uruchom edytor.command`) | Правка на PL/RU/EN, загрузка фото; изменения видны в `Data/Information/family-tree.{pl,ru,en}.json` и `Data/Photos` |
| M-OFF-01 | Офлайн-снимок `file://` | Открывается без сервера, данные и языки работают |
| M-STORY-023-05 | Перенос реальных 87 портретов: сначала тестовый проект, затем production, после резервной копии (только по «да» владельца; шаги — `sdlc/deploy.md`) | `plan` и `--verify` без расхождений, bucket закрыт (PAP, UBLA), хеш `Data/Photos` до и после совпадает, отчёт лежит вне Git. Автоматизируемая часть: `photo_inventory.py --check` (счётчики) и хеш каталога |
| M-STORY-027-09 | Rules и bucket на эмуляторе и production: прямой GET без токена, гостем, чужим аккаунтом, viewer+ | Отказ без права, чтение у viewer+; документы фото — только viewer+ |
| M-STORY-030-01 | Мини-карточка на синтетическом сайте «семья» (мок), 390×844 и 1280×800, PL/RU/EN/UK | Портрет или инициалы под полосой ветви, имя переносится, годы приглушены, «Член семьи» приглушён и не похож на ссылку; ничего не обрезано. После экранов STORY-032/037/038 — в полной истории, комментариях и списке лайков |
| M-STORY-031-01 | Самопривязка на синтетическом сайте «семья» (мок, `stories_enabled`), 390×844 и 1280×800, PL/RU/EN/UK; реальный iPhone Safari и Android Chrome (касание, экранная клавиатура, VoiceOver) | Пояснение и кнопка читаемы, диалог выбора не обрезан, клавиатура не перекрывает поле и кнопки подтверждения, фокус видим и возвращается на «To ja…»; iOS Safari — только на реальном устройстве (эмуляция Chromium не заменяет) |
| M-STORY-032-01 | Истории на синтетическом сайте «семья» (мок, `stories_enabled`), 390×844 и 1280×800, PL/RU/EN/UK; реальный iPhone Safari и Android Chrome (касание, VoiceOver, кнопка «назад» системы) | Секция и полная история читаемы, отметки отличимы не только цветом, фокус виден, лист раскрывается, дерево не двигается |
| M-STORY-033-01 | Editor on a real iPhone Safari and Android Chrome (on-screen keyboard, VoiceOver/TalkBack, system back button, text of 60 lines, landscape) | The focused field and the Save button stay reachable above the keyboard; nothing zooms; draft survives switching apps |
| M-STORY-034-01 | Photos of a story on a real iPhone Safari (camera, gallery, HEIC) and Android Chrome (camera, gallery), 390x844 and landscape, with the flag on (staging or owner's test only) | Choosing from the camera and the gallery works, HEIC from the iPhone is converted and shown, progress and retry are readable, nothing zooms; NOT performed on 08.12.2026 (no real-phone check available) |
| M-STORY-035-01 | Marks "@" on a real iPhone Safari and Android Chrome (on-screen keyboard, autocorrect, suggestions pinned to the keyboard, text scrolling above them, landscape) | Autocorrect and the keyboard never break a mark; suggestions stay above the keyboard and the line being written stays visible; NOT performed (no real-phone check available) |
| M-STORY-035-02 | Marks "@" with VoiceOver (macOS or iOS) and TalkBack: the suggestions, the chosen row, the notice "usunięty z uczestników", the settings of a mark | The chosen row and the notice are announced, marks are reachable and named; NOT performed |
| M-STORY-036-01 | The floating button "+ Dodaj historię" of the tab "Rodzinne historie" on a real iPhone Safari (safe area, the home bar, the last card, landscape) with the flag on (staging or owner's test only) | The button is above the home bar and does not cover the last card | NOT performed (the owner has no phone check) |
| M-STORY-036-02 | The keyboard path of the tab (the switch, the filter and its suggestions, the cards) on desktop browsers: the focus rings and the order of Tab, visually | The focus is always visible and follows the visual order | NOT performed |
| M-STORY-037-01 | Comments on a real iPhone Safari and Android Chrome (390x844 and landscape) with the flag on (staging or owner's test only): focus in the field, the on-screen keyboard, "Wyślij", delete with the confirmation | The keyboard never covers the field or "Wyślij", nothing zooms, the text typed stays | NOT performed (the owner has no phone check) |
| M-STORY-030-02 | После выпуска platform: `family:member link/show/unlink` на production тестовым аккаунтом владельца, `/me` в режиме «семья» | Связь видна в `show`, `/me` отдаёт `personId`; `access/{uid}` не изменён; выполняет владелец |
| M-STORY-027-21 | Реальный Google на трёх доменах и телефоне: вход, возврат без окна, выход, аккаунт без права, отзыв (≤30 с), вид шапки | Работает на каждом домене (Authorized domains, CORS bucket); выполняет владелец |
