#### Старт Codex VS Code після workspace separation

Відкрий продуктовий folder `D:\projects\liqva screener\app` окремим workspace. Прочитай `AGENTS.md`, `documents/DEVELOPMENT_HANDOFF.md`, `documents/00-Project/PROJECT_STATUS.md`, `documents/00-Project/CHECKPOINT.md` та `documents/REPOSITORY_MIGRATION_REPORT.md`.

DEV-01/02/03/04/05/07/08 уже завершені локально. Не повторюй bootstrap, research або архівний import. Поточна точка — **незалежний Technical Review після DEV-08 і repository migration**, потім окремий UI Design у Penpot. Цей файл не авторизує DEV-06, DEV-09, інші features, public release, remote/push/merge чи market API calls.

Продуктовий Git root — `app`; чинні вимоги лише `app/documents`. Sibling `../research` містить frozen archive та originals. Стандартні `.venv/Scripts/python scripts/check.py` працюють без research; optional real-source parser qualification вимагає явного `--research-root` та окремого доручення. Не stage runtime, datasets, `.codex`, imports/backups. Original archive посилання й provenance — `documents/ARCHIVE_TRACEABILITY.md`.

Після відкриття перевір actual CWD та active session permissions, read/write/mkdir у власному workspace. Локальний `.codex/config.toml` має нуль additional writable roots; глобальний config, trust settings та Windows permissions агент не змінює. Якщо потрібна довіра project settings, PO підтверджує trusted folder у UI. Existing session із container CWD не вважається автоматично переналаштованою після переміщення.

Наступне product issue починати лише за новим прямим PO launch prompt і чинними AC з backlog. Review findings спочатку конкретизувати та прив'язати до тесту/контракту; нові функції чи математичні припущення не додавати для «виправлення міграції».
