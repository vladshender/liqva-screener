#### Liqva Screener — продуктовий repository

Windows x64 · Python3.13 · Node24 LTS · offline historical research. Git root — цей `app/`; sibling `../research` зберігає історичні дослідження, datasets, imports/backups і Work. **Єдина чинна документація — `app/documents`.** Після DEV-08 та workspace migration STOP для незалежного Technical Review і окремого UI Design у Penpot.

Працює managed import → immutable Parquet/SQLite snapshot → exact1m/5m/15m bars API → Data/Lab з незалежними Spot/Perpetual, segmented CVD, paired masks та tri-state comparison. DEV-08 `2152fc5`, checkpoint `6bad9aa`; [актуальний статус](documents/00-Project/PROJECT_STATUS.md), [CHECKPOINT](documents/00-Project/CHECKPOINT.md), [migration report](documents/REPOSITORY_MIGRATION_REPORT.md).

#### Структура

```text
liqva screener/
├── app/                        # цей існуючий Git repository, history збережено
│   ├── .git/                   # перенесено, не створено заново
│   ├── backend/liqva/          # api/domain/ingest/storage/services
│   ├── frontend/               # React/TS/Vite, API DTO, Data/Lab, Playwright
│   ├── tests/                  # unit/integration та tiny synthetic golden/v1
│   ├── scripts/                # checks/smoke/provision/notices/hygiene
│   ├── documents/              # current PRD/contracts/control/receipts
│   ├── data/                   # app-owned runtime/inbox, ignored
│   ├── .venv/                  # заново відтворене за lock, ignored
│   ├── .cache/                 # portable browser cache, ignored
│   ├── .codex/                 # local config, ignored, no additional roots
│   └── tmp/                    # нові local check receipts, ignored
└── research/                   # frozen history/evidence/Work, поза app Git
    ├── documents/              # повний початковий documents snapshot
    ├── imports/                # обидва ZIP збережені
    ├── backups/legacy/         # початкові backups без змін
    ├── backups/workspace-separation-20261126/
    ├── scratch/                # старий tmp
    └── toolchains/old-root/     # старі venvs як історія
```

App збирається і стандартно тестується без research. Докази й посилання на архів: [Archive Traceability](documents/ARCHIVE_TRACEABILITY.md). Current documentation index: [Project control](documents/00-Project/README.md). Research files, archives, local configs/secrets не stage; тільки explicit `git add --dry-run -- <allowlist>`. Git history не переписувати; remote/push/merge/deploy потребують прямого дозволу PO.

#### Locked install

У terminal з CWD `app`:

```powershell
python -m venv .venv
.venv/Scripts/python -m pip install --only-binary=:all: -r requirements.lock
npm.cmd ci --prefix frontend
Set-Location frontend
$env:PLAYWRIGHT_BROWSERS_PATH = Join-Path (Split-Path $PWD -Parent) '.cache/ms-playwright'
npx.cmd playwright install chromium
Set-Location ..
```

Потрібен саме Python3.13 x64. Після перенесення використовувати відтворене `app/.venv`, не старі activation scripts з archive. Lockfiles: `requirements.lock`, `frontend/package-lock.json`; точні direct pins у manifests. [Licences/attribution](NOTICE.md). Повний DEV-08 checks збережений як історія; нові checks його не переписують.

#### Локальний запуск synthetic demo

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

Launcher відкриває одноразове `http://127.0.0.1:8765/bootstrap#token=…`; UI прибирає fragment перед fetch і створює HttpOnly cookie. Без `--open` URL показується лише інтерактивному оператору; не копіювати token у logs/docs. Дані → імпортувати Spot raw → Lab → UTC17.11.2026 [00:00,00:05), TF1m; потім Perpetual raw для paired comparison.00:01 covered zero,00:02 unknown,00:03 новий CVD segment. Це synthetic correctness demo, не ринкове свідчення.

Port8765 має бути вільним. Зупинка Ctrl+C. Restart з тими самими paths зберігає та перевіряє committed artifacts; cleared/expired cookie потребує нового launcher bootstrap. Exact Host/Origin127.0.0.1:8765, не `localhost`. Health — liveness процесу, не qualification даних. Private keys/orders/live adapters відсутні.

#### Недоступна revision

`410 revision_unavailable` після hash reconciliation означає, що pinned/current artifacts недоступні. Повторний імпорт у цей самий store зараз також завершується `revision_unavailable` і не відновлює dataset. Зупиніть launcher (Ctrl+C), збережіть старий store без змін та використайте окремий **новий порожній** root:

```powershell
$taskRecoveryRoot = Join-Path $PWD 'data/recovery-m1-new'
if (Test-Path -LiteralPath $taskRecoveryRoot) {
    throw 'Оберіть інший новий порожній root; старі stores не видаляйте.'
}
$env:PYTHONPATH = 'backend'
# LIQVA_INBOX має вказувати на перевірене справне managed source + qualification.
$env:LIQVA_DATA_ROOT = $taskRecoveryRoot
.venv/Scripts/python -m liqva --open
```

Імпортуйте справне джерело через Дані, перевірте статус succeeded та exact bars у Lab. Synthetic regression перевіряє corruption → restart →410 → failed reimport у старому store → import/read у новому, зі збереженням старих artifact bytes. Це новий dataset: старі revision IDs, jobs та історія не переносяться; відсутні справні джерела не відновлюються. Не редагуйте artifacts/SQLite на місці. Повний rebuild/backup restore залишається DEV-13.

#### Development startup

Підтримуваний M1 development використовує `npm.cmd --prefix frontend run build` і той самий launcher на `http://127.0.0.1:8765`, як synthetic demo вище. Після зміни frontend повторіть build і reload; backend changes потребують зупинки та нового запуску launcher. Vite dev server/HMR/proxy workflow не налаштований. `--dev` лише додає backend Origin5173 до allowlist, не налаштовує proxy; для наведеного workflow він не потрібний. Host/Origin/session/CSRF/CSP не послаблюються.

#### Перевірки

```powershell
.venv/Scripts/python scripts/check.py
.venv/Scripts/python scripts/repository_hygiene.py --check
```

Check runner: pip check, Ruff lint/format, strict mypy, pytest, frontend tsc/Vite, Vitest і actual loopback Playwright. За замовчуванням receipt `tmp/checks.json`; browser evidence `frontend/test-results/evidence`, без mutation DEV receipts. Для нового окремого receipt є `--receipt`; `LIQVA_E2E_EVIDENCE` може задати окремий evidence directory. Harness має isolated synthetic inbox/store, token передається в пам’яті/stdin, owned child завершується/reaps у finally. Research не потрібен. Optional real parser tool приймає explicit `--research-root`, не входить у standard checks і не запускається автоматично.

#### VS Code та Work

VS Code: File → Open Folder → `D:\projects\liqva screener\app`, потім нова Codex session; [start instructions](documents/CODEX_START_PROMPT.md). Work: відкрити `D:\projects\liqva screener\research` окремо. Container parent не використовувати як постійний product workspace. Local `.codex` не додає writable roots; global config, trust settings і Windows permissions не змінювались. Нові session CWD/permissions перевірити після reopen; налаштування поточної container-сесії не змінюються заднім числом.

E1/config, zones/bins, journal/export, backup/restore/retention і live — наступні задачі, не авторизовані migration. Full-day performance/reconciliation, restore/utility та release gates відкриті. Міграція не змінює продуктову мету, формули або технологічний стек.
