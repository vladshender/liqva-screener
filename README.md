#### Liqva Screener — локальна розробка

Windows x64: Python 3.13 і Node 24 LTS. Лише offline historical research; не live, не trading advice. Runtime і research originals не входять у Git.

DEV-01–05/07/08 реалізовані локально. Є managed import → immutable snapshot → exact bars API → функціональний Data/Lab UI, незалежні Spot/Perpetual та paired mask/CVD. [Поточний CHECKPOINT](documents/00-Project/CHECKPOINT.md). Після DEV-08 роботу зупинено для незалежного Technical Review. E1, zones, journal/export, backup/restore і live ще не входять у цей slice; release gates відкриті.

#### Локальний запуск demo

У корені проєкту, у вже підготовленому environment (install нижче):

```powershell
if (-not (Test-Path data/demo-inbox/sources.json)) {
    .venv/Scripts/python scripts/provision_fixture.py data/demo-inbox
}
npm.cmd --prefix frontend run build
$env:PYTHONPATH = 'backend'
$env:LIQVA_INBOX = Join-Path $PWD 'data/demo-inbox'
$env:LIQVA_DATA_ROOT = Join-Path $PWD 'data/research-runtime'
.venv/Scripts/python -m liqva --open
```

Launcher відкриває `http://127.0.0.1:8765/bootstrap#token=…`, UI одразу прибирає fragment і створює локальну session cookie. У terminal без `--open` одноразове посилання показується лише інтерактивному оператору. Не копіювати його в logs/документи. Дані → Імпортувати Spot raw → Lab; потім імпортувати Perpetual raw для paired comparison. Спочатку обрати UTC interval 17.11.2026 00:00–00:05, TF1m. У fixture 00:01 — covered zero, 00:02 — unknown, від 00:03 — новий CVD segment. Це synthetic correctness demo, не ринкове свідчення.

Зупинка Ctrl+C; повторний запуск з тими самими paths зберігає committed snapshots і перевіряє їхні hashes. Після очищення cookie/закінчення session потрібен новий запуск launcher. Host/Origin лише `127.0.0.1:8765`; не змішувати з `localhost`. Перезапуск не змінює старі snapshots; unfinished jobs стають interrupted. `data/research-runtime` — app-owned metadata/artifacts, не research originals.

Operator fixture setup: `.venv/Scripts/python scripts/provision_fixture.py` створює tiny synthetic ZIPs та qualification у `data/inbox`. Catalogue CLI: `$env:PYTHONPATH='backend'; .venv/Scripts/python -m liqva.ingest data/inbox`. Старий `-m liqva.catalogue` лишається сумісним із DEV-03 receipts. Для startup catalogue встановити `$env:LIQVA_INBOX="$PWD/data/inbox"`. Existing research trees автоматично не скануються. `sources.json` та qualification створюються оператором до browser import; schema прикладу — generated synthetic config. Real coverage вимагає окремого matching hash/method/evidence, а не successful CSV parse.

#### Фактична структура після DEV-08

```text
liqva screener/
├── backend/liqva/
│   ├── api/                    # FastAPI app, local boundary, static build
│   ├── domain/                 # exact canonical types, без HTTP/storage
│   ├── ingest/                 # bounded parser, catalogue, operator CLI
│   ├── storage/                # SQLite control, immutable snapshot manifests
│   ├── services/               # bounded jobs, exact bars, shared-mask pairs
│   └── catalogue.py            # сумісний CLI entry point DEV-03
├── frontend/
│   ├── src/api/                # strict runtime DTO/client та tests
│   ├── src/features/           # import/Data та markets/Lab/chart
│   ├── src/main.tsx            # local session bootstrap і navigation
│   ├── e2e/                   # Playwright поруч із npm toolchain
│   ├── dist/                  # generated build, ignored
│   └── node_modules/          # installed packages, ignored
├── tests/
│   ├── unit/                  # pure domain та independent oracle review
│   ├── integration/           # route, precision, parser, containment
│   └── golden/v1/             # лише tiny synthetic input/expected/hash manifest
├── scripts/                   # checks, smoke, notices, fixture provisioning, hygiene
├── documents/
│   ├── 00-Project/            # Git: CHECKPOINT/TASK_QUEUE; решта локальна історія
│   ├── 01-Research/           # первинні дослідження, ignored
│   ├── 02-Decisions/          # Git: чинна technical authorization
│   ├── 03-PRD/                # Git: scope, UX, indicator contracts
│   ├── 04-Architecture/       # Git: поточні implementation contracts
│   ├── 05-Roadmap-Backlog/     # Git: DEVELOPMENT_BACKLOG
│   ├── 06-Data-Evidence/      # originals/processed research, ignored
│   └── 07-Implementation/     # safe receipts, screenshot, license inventory/notices
├── data/inbox/                # provisioned synthetic runtime ZIP/config, ignored
├── backups/                   # збережені оригінальні резервні копії, ignored
├── imports/                   # збережені первинні import packages, ignored
├── .codex/                    # локальні agent settings, ignored
├── .cache/ms-playwright/      # browser runtime, ignored
├── .venv/                     # development toolchain, ignored
├── .venv-fresh/               # qualification environment, ignored
├── .mypy_cache/               # ignored
├── .pytest_cache/             # ignored
├── .ruff_cache/               # ignored
├── tmp/                       # тимчасові audit/export inputs, ignored
├── .github/workflows/         # підготовлений offline CI, remote відсутній
└── .git/                      # лише локальна історія
```

Нові features додаються тільки у відповідних issues. Browser tests навмисно поруч із frontend package/lock. `data/` — окремий application-owned root, не research. У Git входять лише продукт, tooling, вибрані поточні контракти, synthetic fixtures та safe evidence/notices. Локальні research-посилання в контрактах позначені простими paths «поза Git»; вони не є залежністю fresh checkout checks. Documents/imports/backups/.codex не переміщувались.

#### Git hygiene

`.venv/Scripts/python scripts/repository_hygiene.py` перевіряє фактичний index, усю локальну історію, заборонені paths/file types, великі blobs, high-confidence secret patterns, portable Markdown links і golden/license manifests; пише `documents/07-Implementation/repository-hygiene.json`. Перед commit використовувати explicit allowlist і `git add --dry-run -- <paths>`. Не використовувати `git add .`. Первинні research/import/backups не переміщувати й не видаляти. Два історичні installer logs лишаються в старому DEV-01 commit і локально, але прибрані з поточного index; історія не переписується.

Для перевірки без зміни receipt: `.venv/Scripts/python scripts/repository_hygiene.py --check`. LF checkout policy у `.gitattributes` зберігає golden fixture hashes між Windows/Linux. `frontend/test-results/` — ignored browser output. Фактична inventory каталогів і висновок review: [repository review](documents/07-Implementation/REPOSITORY_STRUCTURE_AND_GIT_HYGIENE.md).

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install --only-binary=:all: -r requirements.lock
npm.cmd ci --prefix frontend
Set-Location frontend
$env:PLAYWRIGHT_BROWSERS_PATH = "$PWD/../.cache/ms-playwright"
npx.cmd playwright install chromium
Set-Location ..
.venv/Scripts/python scripts/check.py
```

Для роботи з UI використовувати session launcher вище. Порт має бути вільний. Health означає працездатність процесу, не кваліфікацію даних. Backend не має market network adapters. `.venv/Scripts/python scripts/check.py --receipt documents/07-Implementation/dev-08-checks.json` запускає перевірки; browser harness має власні isolated store/inbox, передає token у пам’яті й завершує/reaps тільки свій child. 1440-row/market synthetic chart fixture не є full-day market benchmark.

Lockfiles: `requirements.lock` (всі Python transitive versions), `frontend/package-lock.json` (npm versions/integrity). `requirements.in` та `pyproject.toml` фіксують прямі залежності. `scripts/check.py` пише receipt команд/stdout; `scripts/notices.py` збирає встановлені notices. Див. [NOTICE](NOTICE.md).
