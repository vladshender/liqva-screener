#### Стартовий промпт Codex VS Code

Працюй у `D:\projects\liqva screener`. Я авторизую початок продуктової реалізації Liqva Screener — **DEV-01**. Прочитай root `AGENTS.md`, `documents/DEVELOPMENT_HANDOFF.md`, `documents/00-Project/CHECKPOINT.md` і тільки контракти DEV-01 з таблиці handoff. Чинний статус audit READY WITH LIMITATIONS описує готовність почати qualification, а її результат треба виміряти.

Виконай DEV-01 acceptance criteria. Перевір Windows x64 Python 3.13/Node 24 LTS, pin dependencies, exact DuckDB Parquet roundtrip, minimal local health/UI build, tests і notices. Створи local Git bootstrap, якщо ще немає, після ignore правил та curated staging. Перевір `git add --dry-run`. Research datasets, backups, imports, runtime й secrets лиши поза staging. Не створюй remote й не merge. Використовуй local branch і commits; PR лише якщо вже є authorized remote. Без market API requests, приватних ключів, платних сервісів чи продуктового deployment.

У разі невдачі dependency/precision spike запиши команди й реальну причину, спробуй дозволений compatible pin або документований ADR fallback. Залежні ingest/domain issues чекають exact PASS. Не повторюй research або архівний імпорт через локальну проблему tooling.

Після DEV-01 запиши PASS/FAIL, versions/lockfiles, evidence, next ready issue і status/task checkpoint. Якщо DEV-01 пройшов, послідовно виконуй перший historical vertical slice DEV-02→03→04→05→07→08 за їхніми dependencies й AC. Фіксуй Issue → Branch → Code → Tests → Self-review → Review; робочий slice демонструє tiny fixture→commit→bars API→UI. Наступний milestone, B-S/live та optional features мають власні залежності й gates.
