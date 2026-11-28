#### Liqva — target system architecture v2

27.11.2026 · Accepted delegated technical design; реалізований baseline наведено в [audit](../08-Pivot-20261127/AUDIT.md). Target не є описом уже працюючих модулів.

#### Компоненти

PR05 implementation slice: `liqva.dataset_pins`, [receipt](../07-Implementation/piv-03-pr05/README.md). Caller-owned app writer/heavy до synchronous native close; offline CLI бере actual owner lock та existing v2 writer lock. Immutable dataset pin публікується одним SQLite commit поверх already-published PR03 bytes. HTTP/UI/worker framework не додаються; metadata readers бачать committed old/new state. PR04 independent PASS/F01 closed, PR7 merged `63f1088`; production/resource/scheduler gates відкриті.

Зберегти local modular monolith: Python 3.13 / FastAPI, React + TypeScript + Vite, SQLite control plane, immutable Parquet + DuckDB. Поточні pins Python3.13.17 / DuckDB1.4.5 / Node24.22.3 не змінено. Benchmark1.5.6 та ізольований Nautilus не є дозволом оновити product lockfiles. Використання бібліотеки з Rust core не означає Rust rewrite Liqva.

```mermaid
flowchart TD
  UI["React: data, research, results"] --> API["FastAPI application services"]
  API --> META["SQLite jobs, manifests, versions"]
  API --> QUERY["DuckDB and Python SDK"]
  QUERY --> FILES["Immutable Parquet and run artifacts"]
  INGEST["Historical sync / ingest worker"] --> META
  INGEST --> FILES
  RUN["Trusted strategy / simulation worker"] --> QUERY
  RUN --> API
  RUN --> FILES
```

Data Hub owns source adapters, ingest, quality, catalog and versions. Market analytics/SDK owns reusable exact/causal features. Research service owns immutable Event Study/run manifests and outputs. Strategy Library owns code/environment snapshots. Backtesting service uses an engine adapter and versioned execution profiles. Analytics reads saved results; Journal owns independently versioned real trades. Modules are Python packages/services in one repository, не microservices.

#### Process та resource contract

PR04 candidate реалізує scheduler owner policy через `liqva.historical_sync`: app lifespan holds writer, background worker takes **actual Store.heavy**, headless takes **same OS owner-root writer.lock**. V2 root окремий і progress binding відхиляє інший owner root. App без sync-config не виконує sync; headless при busy повертає owned-by-app-or-headless. Worker cancel/join перед release app owner; no IPC/новий endpoint. [Receipt](../07-Implementation/piv-02-pr04/README.md) фіксує scope/tests/limits. Persisted archive integrity не підвищує executions coverage вище unknown.

Один backend serving loopback і metadata. Спочатку один shared heavy slot: ingest, heavy DuckDB reads та research/backtest взаємно виключаються. Легка навігація/jobs/cancel залишаються доступними. Для довгих research/strategy runs — окремий child process із власними DuckDB connections і output staging; Python strategy не виконується у HTTP worker. Це fault/cancellation boundary, **не sandbox**. Trusted local code має права користувача Windows.

Scheduler викликає той самий headless application command і той самий writer lock, без UI login, browser cookie чи нового відкритого HTTP endpoint. Якщо app працює — одна контрольована черга/owner; другий process не обходить lock. Протокол IPC/вибір owner кваліфікується PIV-02: simplest policy wait/retry on busy, а не два writers. Не додавати службу/Redis/Celery. Sync due tasks persisted; missed-run catch-up обчислюється з coverage, а не лише часу останнього запуску.

Поточні 768 MiB DuckDB / 4 GiB spill / 20 GiB app cap / 2 GiB floor лишаються v1 defaults. Target budgets задаються explicit configuration, admission враховує всі outputs/scratch та filesystem free reserve. Збільшення limits без measurement не є оптимізацією. Resource tests фіксують process RSS, wall/CPU, temp high-water, cancellation і холодні/теплі запити. Результати денного SQL benchmark не характеризують strategy worker.

#### Межі та залежності

Domain/SDK не імпортує FastAPI/React; engine adapters не визначають product strategy ABI. UI не перераховує authoritative indicators/PnL. SQL фільтрує/агрегує exact facts, Python Decimal фіналізує ризикові ratios/accounting. Довгі jobs повертають opaque ID та persisted state, не великий response у HTTP timeout. Браузер отримує bounded pages/summaries; багаторічне дослідження не є збільшенням 2000-bar chart endpoint.

Storage adapter owns stage/validate/fsync/rename + SQLite atomic pointer/job publication. Dataset/run pins захищають shared immutable artifacts. Cancellation звільняє heavy slot лише після exit/close; publication non-cancellable section завершує старий або новий consistent state. Restart позначає незавершені jobs interrupted; активний committed snapshot не втрачається. Commit failure tests не доводять power-loss durability.

Backtesting hybrid boundary Accepted: Liqva data/causality/reproducibility та мінімальний engine adapter. **Конкретна production engine dependency Pending evidence** після funding/liquidation gap у Nautilus1.x PoC. Runners не зберігають дубль усієї canonical history. Відсутність engine рішення не блокує PIV-01…05.

#### Видалені напрями target

Live capture, WebSocket recovery, SSE market invalidation, Session Companion, terminal replay та hosted radar вилучені з roadmap. Не видаляти історичні captures/докази. Існуючий Data/Lab переосмислюється як Data Hub + optional bounded market inspector. Soft palette/tokens, exact details, quality states й keyboard controls перевикористовуються.

Докладні contracts: [data](DATA_MODEL.md), [SDK](../03-PRD/MARKET_ANALYTICS_AND_SDK.md), [execution](BACKTESTING_AND_EXECUTION.md), [operations/security](DEPLOYMENT_AND_OPERATIONS.md), [API](API_SPECIFICATION.md).

Scheduler owner policy: app process також перевіряє due-sync tasks і ставить їх у власну чергу. Headless Task Scheduler запускається лише коли root не має app owner; якщо lock зайнятий — повертає owned-by-app, а не відкриває другий writer. Обидва використовують один planner/config і persisted coverage; IPC server чи окремий orchestrator не потрібні. Race між стартами вирішує process lock; owner перевіряє due tasks після набуття lock.

#### Parent / child publication ownership

Єдиний owner process утримує root writer lock, SQLite write connection і shared heavy reservation. Research child отримує тільки immutable refs/config і власний staging directory, відкриває приватні DuckDB read connections; SQLite active pointers/jobs він не публікує. Progress/result manifest передаються parent через bounded local pipe/stdout protocol без HTTP service. Parent перевіряє outputs і виконує atomic publication/SQLite commit після child close/exit. Cancellation утримує reservation до фактичного exit; process-local threading.Lock не копіюється як нібито міжпроцесний lock. Windows spawn/subprocess не передає DB connections. Trusted-код boundary не гарантує захисту від свідомо шкідливого доступу до диска, тому стратегії лише operator-approved.
