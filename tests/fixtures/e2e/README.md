# Синтетическое дерево для браузерных тестов

Вымышленные люди (12 человек, 3 поколения), не связанные с реальной семьёй. Используются `tests/e2e_site.py`, `tests/test_e2e.py` и `tests/test_layout_golden.cjs`. Структура повторяет настоящую папку `Data/`: `Data/Information/family-tree.{pl,ru,en}.json` и `Data/Project/family-tree-review.json`.

Что намеренно покрыто данными:

| ID | Зачем |
|---|---|
| person_0001 | Основная персона: полная дата, место, фото (генерируется при сборке), ссылка в источниках, HTML в заметке (проверка экранирования), переводы RU/EN |
| person_0003 | Мать: девичья фамилия с диакритикой, статус жизни неизвестен (`?`), развод с person_0012 |
| person_0005 | Умершая: полная дата и место смерти |
| person_0006 | Без дат, есть открытый вопрос (`Do wyjaśnienia`) |
| person_0008 | Умерший, год смерти с примечанием «около» |
| person_0009–0011 | Боковая ветвь: тётя, её муж (строчная «ł» для поиска) и двоюродный брат |
| person_0012 | Имя неизвестно, бывший супруг |

При изменении фикстуры обновите эталон: `UPDATE_GOLDEN=1 node tests/test_layout_golden.cjs`.
Эталон пакета Firestore (STORY-011) строится из этой же фикстуры: `UPDATE_GOLDEN=1 python3 tests/test_firestore_model.py`, затем скопировать `tests/fixtures/firestore/expected-bundle.json` в platform `tests/fixtures/family-tree/expected-bundle.json`.
