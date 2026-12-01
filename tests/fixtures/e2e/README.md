# Синтетическое дерево для браузерных тестов

Вымышленные люди (12 человек, 3 поколения), не связанные с реальной семьёй. Используются `tests/e2e_site.py`, `tests/test_e2e.py` и `tests/test_layout_golden.cjs`. Структура повторяет настоящую папку `Data/`: `Data/Information/family-tree.{pl,ru,en}.json` и `Data/Project/family-tree-review.json`.

Что намеренно покрыто данными:

| ID | Зачем |
|---|---|
| person_0001 | Основная персона: полная дата, место, фото (генерируется при сборке), ссылка в источниках, HTML в заметке (проверка экранирования), переводы RU/EN/UK; RU — перевод места рождения (поле-объект); EN — устаревший перевод заметки |
| person_0002 | Отец: RU — устаревший перевод профессии (показывается по-польски) |
| person_0003 | Мать: девичья фамилия с диакритикой, статус жизни неизвестен (`?`), развод с person_0012 |
| person_0005 | Умершая: полная дата и место смерти; RU — перевод места смерти (Details) |
| person_0006 | Без дат, есть открытый вопрос (`Do wyjaśnienia`): RU и UK — актуальный перевод, EN — устаревший |
| person_0008 | Умерший, год смерти с примечанием «около»; RU — перевод примечания (Details) |
| person_0009–0011 | Боковая ветвь: тётя, её муж (строчная «ł» для поиска) и двоюродный брат |
| person_0012 | Имя неизвестно, бывший супруг |

При изменении фикстуры обновите эталон: `UPDATE_GOLDEN=1 node tests/test_layout_golden.cjs`.
Эталон пакета Firestore (STORY-011) строится из этой же фикстуры: `UPDATE_GOLDEN=1 python3 tests/test_firestore_model.py`, затем скопировать `tests/fixtures/firestore/expected-bundle.json` в platform `tests/fixtures/family-tree/expected-bundle.json`.
Эталон ответов API семьи (STORY-022, `familyTree/view@1`): `UPDATE_GOLDEN=1 python3 tests/test_view_model.py`, затем скопировать `tests/fixtures/firestore/expected-view.json` в platform `tests/fixtures/family-tree/expected-view.json`.
