#!/bin/sh
# Полный регрессионный прогон перед коммитом/ревью. Те же проверки выполняет CI перед деплоем.
set -e
cd "$(dirname "$0")/.."
PY="${PYTHON:-.venv/bin/python}"; [ -x "$PY" ] || PY=python3
mkdir -p tmp
echo "== Node: логика просмотрщика, раскладка, языки, контракты, эталон дерева"; node tests/check_viewer.cjs
echo "== Хранилище Data/Information"; "$PY" tests/test_family_store.py
echo "== Модель Firestore, пакет переноса и блокировка записи (STORY-011)"; "$PY" tests/test_firestore_model.py
echo "== Контракт чтения API семьи familyTree/view@1 (STORY-022)"; "$PY" tests/test_view_model.py
echo "== Эталон записи и общий контракт write-cases (STORY-024)"; "$PY" tests/test_write_model.py
echo "== Сборка для Firebase"; "$PY" tests/test_hosted_build.py
echo "== Снимок сайта из выгрузки Firestore = из Data/ (STORY-024)"; "$PY" tests/test_snapshot_source.py
echo "== Reduced guest snapshot: allow-list, markers of removed fields, exact file set, notes with a date, portraits, hosted CI v4 (STORY-040)"; "$PY" tests/test_guest_snapshot_reduced.py
echo "== Контракт семейных историй (STORY-029)"; "$PY" tests/test_story_model.py
echo "== Истории не попадают в снимок, file://-пакет и Git (STORY-029)"; "$PY" tests/test_story_privacy.py
echo "== Import of the story drafts: plan, dry run, stop on mismatch, repeat (STORY-028)"; "$PY" tests/test_story_import.py
echo "== Пакеты изменений данных (STORY-025)"; "$PY" tests/test_apply_family_changes.py
echo "== Инвентаризация портретов и пакет для Cloud Storage (STORY-023)"; "$PY" tests/test_photo_inventory.py
echo "== Локальный редактор"; "$PY" tests/test_editor.py
echo "== Редактор через API платформы (STORY-024, этап C)"; "$PY" tests/test_editor_platform.py
echo "== Браузерные тесты (синтетические данные)"; "$PY" tests/test_e2e.py
echo "== Запись семейной истории: создание, черновик, правка, удаление (STORY-033)"; "$PY" tests/test_story_editor_e2e.py
echo "== Photos of a family story: upload, limits, gallery, clean-up, sign-out (STORY-034)"; "$PY" tests/test_story_photos_e2e.py
echo "== Marks @ in the text of a family story: suggestions, button, objects, participants, draft, phones (STORY-035)"; "$PY" tests/test_story_mentions_e2e.py
echo "== Tab «Family stories» with the people filter: switch, cards, filter, address, add, guest, sign-out, errors, languages, keyboard (STORY-036)"; "$PY" tests/test_stories_tab_e2e.py
echo "== Comments on a family story: list, form, errors and retry, delete, text only, counters, no link, guest, sign-out, languages, widths, keyboard (STORY-037)"; "$PY" tests/test_story_comments_e2e.py
echo "== Likes on a family story: heart, errors, quick presses, one like per person, line and list of the likers, counters, no link, guest, sign-out, languages, widths, keyboard (STORY-038)"; "$PY" tests/test_story_likes_e2e.py
echo "== Reduced guest snapshot in the browser: same view as the full one, years rules, request log, family mode, file:// package (STORY-040)"; "$PY" tests/test_guest_reduced_e2e.py
echo "== Guest view: shield cards, painted paper, vines, zoom, keyboard, tooltip, fonts, contrast (STORY-039), calmer background and paper panel (STORY-044)"; "$PY" tests/test_guest_view_e2e.py
echo "== E-mail and password sign-in panel: flag, panel, history, focus, geometry, texts, language in place, submit, accounts, enumeration, reset, revoke, sign-out, entry points (STORY-042)"; "$PY" tests/test_password_signin_e2e.py
echo "== Details editing on the site: entry, save, languages, marks, unsaved text, conflict, failures, keyboard, widths (STORY-045)"; "$PY" tests/test_details_edit_e2e.py
echo "== Details editing: contract copy, privacy of the snapshot and the package, documents (STORY-045)"; "$PY" tests/test_details_edit_contract.py; "$PY" tests/test_details_edit_privacy.py; "$PY" tests/test_details_edit_docs.py
echo "== Phase-1 closure: retry marker of the flaky tests, site hygiene (noindex, robots.txt), documents, guest left edge (STORY-046)"; "$PY" tests/test_flaky_retry.py; "$PY" tests/test_closure_046_site.py; "$PY" tests/test_closure_046_docs.py; "$PY" tests/test_closure_046_geometry_e2e.py
echo "== Research worklist generator: eligibility, order, shortage, read-only, counts-only console (STORY-047)"; "$PY" tests/test_research_worklist.py
git diff --check
echo "Все проверки пройдены."
