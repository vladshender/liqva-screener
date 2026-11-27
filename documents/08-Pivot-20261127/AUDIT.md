#### Product pivot — architecture audit & impact matrix

27.11.2026 · Scope: фактичний app/source/docs/CI baseline + supplied R2/R3 + new research/PoC. Це audit відповідності **новому** продукту; gap не автоматично regression старого M1. Ніякого product rewrite/implementation тут не виконано.

#### Executive assessment

Existing code — якісний bounded BTC historical inspector: atomic immutable store, exact trade/bar arithmetic, masks/CVD segmentation, secure loopback API, Data/Lab UI, independent markets/pairs, lifecycle/cancellation/idempotency. Він не є strategy/backtesting/research-history platform. Новий продукт потребує generalization і нових modules; фундамент доцільно перевикористати.

Readiness: **READY WITH CONDITIONS для PIV-01 після незалежного Final Audit**. Повний MVP/engine integration не ready: funding/liquidation, FX qualification/rights і full-history storage/performance gates відкриті. Вони не блокують neutral instrument schema/SDK/Event Study. Старий READY/CI PASS не переноситься на нові функції.

#### Фактичний baseline та інвентаризація

Root `D:/projects/liqva screener`; repo/product `app`, research/archive `research`. Local branch feat/ui-01-penpot-m1, HEAD f0192f110bccb271c60a41c789213d4e2344f6b2, clean на початку; PR2 merged підтверджено GitHub connector. Executable code last fix53d3d49; f0192f1 документаційний. Із main/refs нічого не робилося.251 tracked docs/evidence artifacts,68 protected source/test/runtime/workflow files hashed; input verification receipt містить повний inventory.

Backend `backend/liqva/{domain,ingest,storage,services,api}`: Python3.13, DuckDB1.4.5, FastAPI0.165.0, Uvicorn0.34.2. Frontend React19.3.1/TS7/Vite8.3.8, LightweightCharts5.3.0; existing lockfiles/notices. Domain і ingestion прочитані; publication/job/locks, Bars/Pairs, API DTO/security/bounds, frontend UI-1/retry, tests/golden і CI відстежені. Docs inventory включає current PRD/scope/formulas/data/API/architecture/ADR/backlog/operations/testing і frozen research links; старі receipts перевикористано, не проголошено новими test runs.

#### Findings P0–P3

| ID / severity | Доказ / наслідок | Рішення / milestone |
|---|---|---|
| A01 P1 | `domain.Identity` не має instrument/symbol; `storage.series_key` хешує лише ці поля. Наївне додавання ETH/SOL змішає namespaces | v2 instrument/series identity + v1 mapping, PIV-01; legacy BTC не оголошується corrupt |
| A02 P1 | `domain.MIN_TIME_US=2025-01-01`, `ingest.parse_row` Spot→us unconditional; frontend bounds ті самі | Effective source time profiles і range extension з tests before old history, PIV-01/02 |
| A03 P1 | `domain.indicators.aggregate_minutes`/`Bars._read` застосовують `PERP_EXCLUSION` за market alone | Instrument/feed-scoped quality mask; BTC qualification не переносити на ETH/SOL, PIV-01 |
| A04 P1 | `api/contracts.SeriesResponse` BTCUSDT/BTC/USDT literals; UI units/navigation/range також BTC | New instrument-aware API/client; old v1 not silently repurposed, PIV-01/04 |
| A05 P1 | R3 report сам не engine benchmark; встановлений Nautilus1.231.0 не списав expected funding у test configuration, latest docs2 інші | ADR-P04 deferred version; PIV-07 actual funding/margin/liquidation gate, no blanket ready |
| A06 P1 | Old plan A→B-S/live/DEV14–16 суперечить historical-only PO; R2/R3 вхідні reports ще називають reconciliation майбутнім | Canonical docs фактично rewritten, старі scope archived; current prompt overrides earlier defer-to-R7 |
| A07 P1 for full-history action | Inventory205.924 GB ZIP, raw forecast130.244 GB; Dfree≈207.9 GB, v1cap20 GiB | Bounded backfill/admission/retention/backup budget OD-01, no full download |
| A08 P1 release gate | Durable run/code/strategy pins і full restore не реалізовані; current recovery new-store не відновлює стару history | PIV-03 before immutable research-history promise |
| A09 P1 FX online gate | Website automation/database restrictions vs documented free export/RequesterPays channel; rights/cost не finalized | Channel-specific clearance OD-03; offline/synthetic parser work independent |
| A10 P2 | `Store.reconcile` hashes every referenced file across all revisions at startup; shared files reread; `Store.admit` recursively scans all files | Measured verify-index/scrub/reference graph, PIV-03/12; не прибирати integrity checks без replacement |
| A11 P2 | `Jobs.run` writes intermediate CSV, parses per Trade; materialize→Python Decimal aggregation per event; default COPY codec not explicit ZSTD | Profile on product runtime; bounded native aggregation only if exact oracle passes, PIV-02/12 |
| A12 P2 | `catalogue` cap100sources, max ZIP2 GiB/expanded20 GiB, date-bound parser; not a monthly full history pipeline | Historical source planner/month splitting/streaming + admission tests; caps remain until measured change |
| A13 P2 | Current charts cap2000slots/query31days/30s; analyst strategies need years, not larger HTTP payload | Persisted research jobs + bounded SDK batches/output pages, PIV-04/05 |
| A14 P2 | Source DTO lacks original precision/full manifest; naive FX reuse would fabricate trade volume | v2 provenance/capability fields, quote event model, PIV-01/04 |
| A15 P2 debt | PR2 receipt notes Windows capacity_busy reload race on first doc-head CI, rerun succeeded | OD-10 targeted trace/quiescence; reruns not proof flake fixed |
| A16 P2 | New Python code execution/Journal raster imports expand trust/privacy surface, not current M1 vulnerability | Trusted-worker boundary, attachment caps/escape, PIV-06/11 |
| A17 P3 | PROPOSED/current scope filename layering and duplicate chronological status introduce ambiguous authority | Single index/current files + archived snapshot + redirects; no historical evidence deletion |

P0 не встановлено в межах перевірки. Це не exhaustive penetration/security audit чи перевірка всіх можливих dependency CVE; dependency pin/licence inventory/actual CI переглянуті, full vulnerability scan не заявляється. Поточні guarantees не втрачаються через новий data volume.

#### Product pivot impact matrix

| Component | Рішення | Чому / залежності / вплив |
|---|---|---|
| Python/FastAPI modular structure, React/TS/Vite | KEEP | Знайомий локальний стек; не потребує rewrite; modules розширюються у своїх slices |
| Exact Decimal/string wire, UTC half-open semantics | KEEP | Числова коректність; scales/time ranges UPDATE per profile |
| Single writer/shared heavy slot/native cancellation | KEEP | Data integrity; research worker інтегрується, не обходить lock |
| Immutable Parquet/SQLite publication/conflict checks | KEEP | Atomics і other-date preservation; pins/schema evolution додаються |
| Identity/time/spec/quality/catalog | UPDATE | Crypto 6/FX/old history; PIV-01 dependency майже всіх modules |
| Daily-only registered ZIP ingest | UPDATE | Monthly/sync/backfill, ZSTD, safe corrections; PIV-02 |
| Eager reconcile/disk accounting | UPDATE | Startup/IO scalability; integrity replacement tests PIV-03 |
| Derived OHLC/Delta/CVD/paired union masks | UPDATE | Reuse exact algorithms, generalize inputs/causality/anchors/TF, PIV-04 |
| Data/Lab UI and tokens/components/charts/exact details | KEEP / UPDATE | Reuse в Data Hub/inspector; results-first navigation поступово |
| BTC-only API/client literals | REPLACE | New v2 contracts з compatibility; не rewrite всього HTTP/security |
| Loopback/session/CSRF/containment/ZIP checks | KEEP | New download/strategy/attachment boundaries UPDATE |
| Golden/unit/integration/Playwright/CI/notices | KEEP / UPDATE | Legacy regressions+new contracts; offline tiny fixtures, harness debt tracked |
| E1 defaults / mandatory event explorer | DEFER | Optional anomaly plugin, не обов'язковий MVP через старе scope |
| Live B-S/WS capture/SSE recovery/live freshness | REMOVE | Вилучити з активного plan; продуктового live module ще нема, raw evidence не видаляти |
| Replay / terminal chart-per-trade | REMOVE | Explicit non-goal; diagnostic event replay для tests лишається |
| Old observation journal design | REPLACE | Real Trading Journal з fills/costs/risk/screenshots і edit versions, PIV-11 |
| Research Lab/run history/control/outcomes/statistics | NEW | PIV-05; залежить від pins/SDK і статистичного protocol |
| Strategy versions/trusted worker/Python SDK | NEW | PIV-04/06; no arbitrary code service |
| Simulation adapter/accounting/execution profiles | NEW | PIV-07…10; engine choice і data prerequisites gated |
| Full Footprint/VP / subjective advanced plugins | DEFER | SDK-compatible contracts; qualification/R4/use case before implementation |
| Backup/restore/reference-aware retention | NEW / UPDATE | Existing manifest reuse; full restore не був implemented, PIV-03 |

#### Межі повторного використання

Benchmark supplied30daily archives/60.98mrows перевірено за receipts, не повторним source download. Старі independent reviews/tests і code fixes не повторювались без конкретного claim. Нова dataset/engine/FX validation не зараховується зі старих goldenBTC. Technical debt fix — future VS Code work; audit не редагує product source. Current files canonical, historical snapshot recoverable; [change report](RECONCILIATION.md) і [roadmap](../05-Roadmap-Backlog/DEVELOPMENT_BACKLOG.md) конкретизують migration.
