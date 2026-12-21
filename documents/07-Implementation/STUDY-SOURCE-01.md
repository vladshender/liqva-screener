#### STUDY-SOURCE-01 · версія збереженого коду Study · 21.12.2026

Гілка `feat/study-source-01`, база `origin/main` `385dc9c` (PR #53).
На базі native closure займав 511 813 байтів. `source.json` містить
канонічний JSON із UTF-8 текстом файлів коду та lock. Перелік native closure
вже усуває повтори шляхів при формуванні snapshot.

##### Реалізація

- Нові записи отримують `completed-study-history-v2` або
  `completed-streamed-study-history-v2`. Перевірений за SHA-256 маніфест
  визначає межу `source.json` для читання. v1 приймає до 524 288 байтів,
  v2 — до 1 048 576 байтів включно.
- Обидві версії використовують чинні каталоги та рядки SQLite. Старі
  маніфести й артефакти читаються на місці. Структуру `source.json`, копіювання,
  контрольні суми та правила атомарної публікації збережено. Дедуплікацію
  між runs і стиснення не додано.
- Backup A використовує нову фізичну верхню межу й перевіряє версію
  з маніфесту кожного запису. Legacy API-декодер читає обидві версії.

##### Перевірки

- `ruff check backend scripts tests`, `ruff format --check backend scripts tests`,
  `mypy backend` — PASS, 137 форматованих і 62 типізовані файли.
- `npm test -- --run src/api/research.test.ts` — 55 passed.
- Збережені базовим кодом v1 записи з обох layout прочитано кандидатом.
  Перевірено всі 8 незмінних файлів. `output.json` і codec файли наявних
  synthetic fixtures збігаються побайтно між v1 та v2.
- Backup A відновив обидва типи записів із `source.json` рівно 1 MiB.
  Відновлені source-файли побайтно збіглися з оригіналами.
- Цільовий pytest охопив `test_study_history`, `test_streamed_study_history`,
  `test_research_streamed_api` і `test_event_source`. Перший запуск дав
  92 passed, 1 skipped, 1 failure через зміну файла коду під час тесту,
  що порівнює його SHA-256 зі знімком. На фінальному коді тест Backup A
  і 2 тести межі разом пройшли.
- `scripts/check.py --windows-pr --receipt tmp/study-source-windows-pr.json`
  — PASS. Транспорт Study — 43 passed. Windows PR pytest — 540 passed,
  10 skipped. Збірка й smoke пройшли, Playwright — 12 браузерних
  і 1 offline sync сценарій. `pip check` — PASS.
- `scripts/repository_hygiene.py --check` — PASS, 741 tracked files,
  895 переносних посилань і 21 ignore probe.

##### Передача на review

Незалежний R2 від Claude. Перевірити межу за версією маніфесту, читання
змішаної історії та Backup A. Допуск FX-серій у Study і policy покриття
належать FX-M1-01b. Публікація гілки потребує рішення PO.
