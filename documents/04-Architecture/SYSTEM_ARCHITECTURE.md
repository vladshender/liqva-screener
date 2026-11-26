#### Liqva System Architecture — v1, 25.11.2026

Status: selected technical design під делегованою автономією PO; продуктова реалізація тут не виконується. A Historical Trade Lab перший delivery, B-S Session Companion наступний; B-24/L2/автоторгівля поза scope. Права на data-use не створюються технічним дизайном; A research-only, B release gated.

#### System context і стек

Один користувач працює у локальному браузері поруч із TradingView. TradingView інтеграції/API немає: ручні zone bounds/час/нотатка. Binance archive ZIP — вхід A, публічні WS/REST — майбутній B. ПК користувача містить усі market/journal дані, немає зовнішнього сервісу, SaaS чи telemetry.

Обрано Python3.13, FastAPI/Pydantic, один Uvicorn worker/process; React+TypeScript+Vite, Lightweight Charts для time series, вузька price-bin таблиця для A, custom Canvas повний footprint лише later. Immutable Parquet+DuckDB embedded analytical queries, SQLite metadata/jobs/journal. Exact math Python Decimal context100, bounded scale storage. Рішення та альтернативи: [ADR](ADR.md), Technology Research (локальне джерело поза Git: `../../../research/documents/04-Architecture/TECHNOLOGY_RESEARCH.md`). Залежності спершу кваліфікуються на Windows і pin у lockfiles; наявність документації не доказ локальної сумісності.

#### Компоненти та межі

```mermaid
flowchart TD
  UI["React UI"] --> API["FastAPI boundary"]
  API --> SVC["Application services"]
  SVC --> DOMAIN["Pure indicator domain"]
  SVC --> SQL["SQLite control store"]
  SVC --> QUERY["DuckDB read queries"]
  QUERY --> PARQ["Committed Parquet revisions"]
  JOB["Bounded import worker"] --> DOMAIN
  JOB --> PARQ
  JOB --> SQL
```

Pure domain не імпортує HTTP/DB/React. Ingest adapters перевіряють schema та нормалізують дані; storage adapters реалізують atomic publication; services координують jobs/query/journal. FastAPI валідовує contract, не дублює математичні формули. Frontend не обчислює authoritative Delta/CVD/E1; formatting/cursor/rendering є клієнтськими.

Фактичний repository layout після DEV-08 та workspace separation: root `app/`, `backend/liqva/{api,domain,ingest,storage,services}`, `tests/{unit,integration,golden/v1}`, `frontend/src/{features,api}`, browser tests `frontend/e2e`, `scripts`, `data` gitignored. Historical research/evidence/scripts у sibling `../research`, не входять у standard app tests/build і не стають продуктом копіюванням без review/tests.

#### Ingestion A та publication

```mermaid
flowchart TD
  SRC["Registered immutable source"] --> CHECK["Schema and domain validation"]
  CHECK --> STAGE["Bounded normalized staging"]
  CHECK --> FAIL["Quarantine and failed job"]
  STAGE --> VERIFY["Dedup and quality checks"]
  VERIFY --> FAIL
  VERIFY --> FILES["Closed files and manifest"]
  FILES --> COMMIT["Atomic revision publication"]
  COMMIT --> VIEW["API reads committed revision"]
```

Default A Spot raw + Perpetual raw archive, agg series окремо для reference. Existing raw inputs незмінні. Job registers source hash, parses chunk100k, normalizes exactly, dedups staging та candidate overlaps у межах series snapshot, stages Parquet. Не називати partial parsed source complete. Schema/precision/side/conflict error fails publication; evidence diagnostics зберігаються без exposure arbitrary paths.

Є одна import queue і один active writer, max4 pending; CPU/file work не в asyncio event-loop. Dedicated executor max1 import thread/process adapter під bounded interface; на старті thread із GIL implications benchmark, process option лише за доведеної потреби. Один heavy DuckDB slot для jobs і reads; під час import liveness/session/jobs metadata доступні, heavy read у конфлікті → 429 Retry-After. DuckDB memory_limit=768MiB, threads=2, aggregate spill quota 4GiB. Buffer limit не RSS. Targets peak process ≤2GiB import, ≤3GiB mixed workload. Cancellation викликає DuckDB interrupt; звільнення слота і temp лише після фактичного виходу worker. Import cancel/stop checkpoints між batches. Якщо framework task model не дає crash durability, SQLite jobs+explicit startup reconciliation є істина; FastAPI BackgroundTasks не durable queue.

Validated revision manifests rename атомарно на тому ж volume, потім SQLite commit active pointer; readers бачать old або new committed revision. Concurrent query pin revision; retention не видаляє in-use/pinned data. Старі journal snapshots не rewrite. Точні правила в [Data Model](DATA_MODEL.md).

#### Batch aggregation та cache

Raw Parquet з точними decimals — source of calculation; базові1m bars materialize з provenance,5m/15m через child bars із shared invalidation. Clusters/profile потребують price distribution, не реконструюються з OHLCV. Interval bins запитуються по відфільтрованих raw records. Python domain фіналізує percentages, CVD segments та causal E1; DuckDB використовується для exact sums/grouping/filtering, не floating-point indicator decisions. DEV-01 primary Parquet writer/reader — один DuckDB wheel, explicit schema та exact-value oracle. PyArrow лише за доказом потреби й ADR amendment.

Cache: спершу committed derived Parquet і in-process LRU256MiB тільки bounded API summaries. Cache identity includes dataset revision, config/rule/mask/grid/algorithm version. Немає Redis, distributed invalidation або окремого cache сервісу. Новий immutable config/hash; E1 обчислюється on demand з preaggregated pinned bars і bounded prefix. Старі outputs не змінюються. Dedicated recalculation job у A не потрібний. E1 viewport запит включає N попередніх UTC slots (включно з unknown/excluded placeholders) у computation, CVD prefix від anchor; тільки requested rows повертаються. Backend не вираховує indicators виключно по видимому frontend viewport.

#### B-S live pipeline та recovery

Native Spot @trade і Perpetual @aggTrade розділені live series. Spot request µs explicitly in WS/REST; no millisecond coercion for same-ID comparison. B profiles pin host/route/schema and quantity semantics; historic captures serve regression evidence. REST/archive agg→native live agg parity перевіряється на однаковому інтервалі до відповідних claims. Archive raw history не склеюється у live agg.

```mermaid
stateDiagram-v2
  [*] --> Connecting
  Connecting --> Observing: connected
  Observing --> Recovering: disconnect or gap suspect
  Recovering --> Reconciling: bounded REST pages
  Reconciling --> Observing: matched criteria
  Recovering --> Unavailable: horizon or access failure
  Reconciling --> Unavailable: conflict or unknown coverage
  Unavailable --> Recovering: explicit retry
  Observing --> Stopped: user stop
  Stopped --> [*]
```

Backend buffers live during recovery with bounded memory100k events/100MiB; spill journal or mark unavailable on cap, not drop silently. Pagination from checkpoint ID, inclusive overlap dedup, advance by last ID +1 only for endpoint semantics validated; stop when target first-reconnected ID/time covered, not after one page. Short/empty page before target→unreconciled. ID gap alone only suspicion. Respect Retry-After and documented weights, exponential1..30s jitter, concurrency1 recovery/feed;403/451 blocked route stops rather than bypass network/location restriction. HistoricalTrades route/auth reachability revalidate; не вимагати private key або обходити403.

Persist source cursor та WAL offset після durable flush; restart validates offset/hash і replay durable suffix з dedup. Reconciliation звіряє обидві overlap boundaries, coverage proof і buffered live. 2s delay враховує reconciled coverage та observed availability; stale/disconnected interval не фіналізується за таймером. Late events створюють revision/retraction. SSE conveys invalidation, not market ledger. Unrecovered gap splits CVD, invalidates dependent E1 windows; coverage cannot become complete from reconnect alone.

Відкриті gates до B release: actual multi-page recovery, transport failure, process restart/durability,2h lifecycle+rotation if applicable, archive/live feed-matched validation, clock uncertainty/freshness, user utility, source rights. Existing offline fault injection не зараховується як ці live gates.

B endpoint contract sources: [Spot market-only hosts](https://github.com/binance/binance-spot-api-docs/blob/master/faqs/market_data_only.md), [Spot streams](https://github.com/binance/binance-spot-api-docs/blob/master/web-socket-streams.md), [Spot REST Market](https://developers.binance.com/en/docs/catalog/core-trading-spot-trading/api/rest-api/market), [USD-M streams Market](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/ws-streams/market), [USD-M REST Market Data](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data). Vision Spot REST host registry не включає historicalTrades; controlled sample had 404 there and one HTTP 200 keyless via main host. USD-M native agg uses /market/ws, q includes RPI, nq excludes it, st distinguishes UM/CM; recovery /fapi/v1/aggTrades limit≤1000 and rolling 48h documented, time windows <1h where both time params used. DEV-14 verifies weights/current contract and operational reachability before capture. If Spot exact raw recovery unavailable, mark unreconciled; do not replace raw with agg.

#### Replay

A historical review — static bars/interval detail, не full tick playback. Для тестів deterministic ordered prefix replay `(trade_time_us,event_id)`, configurable cutoff; finalized information cannot depend on future input. Zone known_at/confirmed swing lag audited. Later UI playback uses virtual exchange-time clock and snapshots but no calendar promise; separate issue required before scope expansion.

#### API та frontend

[API Specification](API_SPECIFICATION.md) визначає full endpoints/encoding. REST for A queries/jobs, B adds SSE invalidation; browser не напряму Binance. Local frontend bundle served FastAPI same origin. Feature slices: data catalog/import, historical lab, indicator settings, interval/price-bin details, journal, B session/status. Shared source/revision/config state; URL view params identify range/TF/series, не секрети. Decimal authority strings зберігаються до tooltip/export; Number тільки bounded plotting coordinates. Web worker/custom Canvas додаються лише коли render benchmark покаже потребу.

#### Безпека, конфігурація та operations

Loopback127.0.0.1:8765, exact Host/Origin allowlist, bootstrap local session+HttpOnly SameSite cookie і CSRF на mutations; без wildcard CORS. Arbitrary paths/URLs із API заборонені. Registered source files лише configured root; ZIP bomb/path traversal checks; no secrets/private API/order endpoints. Journal plaintext escaped, CSV free-text injection neutralized. New external calls лише approved public data hosts, secrets redacted. Dependencies pin/lock/licence attribution; public hosting не дозволяється localhost assumptions.

Config `liqva.toml` у app workspace (не git secrets): mode=research,bind/port,data_root,source_roots,cap20GiB,free_floor2GiB,batch100k,one heavy query/import slot, DuckDB buffer768MiB/temp4GiB aggregate,timezone displayEurope/Kyiv. Versioned indicator configs у DB, не environment hidden defaults. Unknown config fails startup. Environment overrides limited to paths/logging, effective config shown sanitized. Initial readonly research originals roots не writer workspace.

Structured JSON logs: timestamp UTC,level,event,request/job/series/revision IDs,duration,rows,error_code; no token, cookie,notes або raw payload. Rotating10MB×5, local only; counters jobs/invalid rows/dedup/conflicts/query latency/cache bytes/disk free. /health lightweight, /diagnostics authenticated bounded summary; no Prometheus/Grafana service for A. B needs event lag/last trade/connection/recovery counters; clock uncertainty explicit.

Backup: quiesce import publication; SQLite online backup API consistent with WAL, manifest committed file set, copy immutable referenced files and checksums. Never simple copy .sqlite without WAL consistency. Restore into new root, verify hashes+schema, test known observation then explicit switch. Backup on same disk not disaster protection; user-selected second disk optional no paid service. Research originals not auto-pruned. Deployment docs and testing specify acceptance; no backup configured merely by writing design.

Local build: locked Python env + production frontend dist, one launcher and one backend process, no Docker prerequisite. Dev Vite proxy limited loopback. Future server single Linux host/container possible under $20/month orientation after capacity/rights and TLS/auth review; not current purchase or unattended24/7 guarantee. No microservices, Kafka, Kubernetes, ClickHouse or Redis without observed bottleneck and new ADR.

#### Architecture acceptance

First implementation spike must prove supported pinned dependencies/windows wheels, decimal Parquet roundtrip with overflow traps, query boundedness, atomic publication/restart and current chart licence attribution. Failure chooses simpler qualified fallback under ADR, not silent float/storage downgrade. First vertical slice fixed golden CSV→one source revision→bars API→one functional numeric UI panel; second market panel can remain empty/independent; journal/snapshot export belongs to M2; two-market completion and advanced charts follow, never start by building infrastructure without a working slice.
