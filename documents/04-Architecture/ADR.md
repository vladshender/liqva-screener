#### Architecture Decision Records — 25.11.2026

Status **Accepted (delegated technical decision)** means chosen under explicit PO autonomy for design. It is not measured product readiness, legal clearance or permission to implement product code in Work. Source comparisons/licences and benchmark limits: TECHNOLOGY_RESEARCH (локальне джерело поза Git: `TECHNOLOGY_RESEARCH.md`). Defaults configurable; no paid service.

#### ADR-001 — Modular monolith and local-first

Context: one user,two BTC feeds, historical A before session B, $0 new services and future infrastructure orientation<= $20/month. Alternatives: distributed services/queue, browser-only app, monolith. Decision: one Python backend process with bounded import/query workers and local browser UI, external adapters behind interfaces. No message broker, Kubernetes, Redis or microservices. Why: deterministic local persistence and trivial failure boundary support actual scope; browser-only cannot safely ingest/store large archives or provide durable journal. Costs: local power/disk/process failures; server concurrency not designed. Revisit: measured workload cannot meet bounds after profiling or real multi-user requirement. Windows initial and future Linux supported through pathlib/config, not a current server commitment.

#### ADR-002 — Python FastAPI and pure numeric domain

Alternatives: Go backend, TypeScript/Node backend, Python. Chosen Python3.13+FastAPI/Pydantic; pure domain exact Decimal context100/traps, rational E1 comparator, no frontend/SQL float authoritative metrics. Why: existing research/reference ecosystem, strong data tooling and ability to independently validate exact math; FastAPI typed boundaries/OpenAPI. Go offers lower runtime footprint/concurrency but more custom decimal/analytics work; Node shares TS but exact big-number/columnar integration adds work without proved benefit. Costs: GIL/row parser throughput, memory/dependency wheel risks. Mitigation: batch chunking, background import, embedded analytical queries; pin supported versions after first Windows compatibility spike. Revisit: measured import/stream backlog fails targets after profiling; no rewrite from benchmark popularity.

#### ADR-003 — Immutable Parquet analytics and SQLite control

Alternatives: SQLite all trades; PostgreSQL/Timescale; ClickHouse; DuckDB/Parquet+SQLite. Decision: Parquet normalized/derived immutable revisions with DuckDB embedded readonly query; SQLite WAL metadata/jobs/journal, one writer. Why: price/time filtering and columnar aggregates over millions of trades, portable analytical files, cheap bounded local deployment. SQLite-only remains fallback spike alternative but row-by-row trade storage/index maintenance increases copy/size cost; Postgres/ClickHouse add service/operations without need. Costs: two stores need commit protocol, DuckDB wheel qualification, Decimal128 operations expensive; this combination is not benchmarked locally yet. Commit explicit closed-file manifest/rename then SQLite active pointer; orphan recovery never exposes staging. DuckDB division of decimal returns float: banned for indicator ratios, Python exact domain owns semantics. Revisit: dependency/roundtrip spike fails or measured added complexity exceeds analytical benefit; record ADR amendment before fallback.

#### ADR-004 — React/Vite time-series UI with bounded custom footprint

Alternatives: full commercial chart SDK, canvas-all custom terminal, Plotly/ECharts-only, Lightweight Charts with React. Decision: React+TS+Vite, Lightweight Charts for candles/Volume/Delta/CVD, HTML/virtualized price-bin table A; custom Canvas multi-bar footprint later only on proven need. Why: narrow interactions with shared cursor/quality details, familiar chart zoom and lightweight bundle without premium SDK. Chart library alone does not provide exchange-quality Footprint; adapter boundary makes this explicit. Preserve required notices/attribution/TradingView link under current licence, do not imply endorsement. Costs: custom renderer work and exact string↔display coordinate mapping, not turnkey Footprint. Revisit: measured readability/performance fails or licence changes conflict with deployment; no paid dependency without PO.

#### ADR-005 — REST snapshots A, SSE invalidation B, explicit feed identity

Alternatives: websocket from browser directly to exchange; backend WebSocket bidirectional API; REST+SSE. Chosen REST bounded snapshots/jobs polling for A, SSE invalidation for B, backend-only exchange WS/REST adapters. Why: no client market-ledger duplication, one numeric authority, simpler query/revision contract. Raw archive Spot+Perp default A; live Perp native agg is distinct series, not silent replacement. Costs: SSE reconnect buffer is not durable ledger; UI must refetch after invalidation/reset. Revisit: interaction truly needs client bidirectional streaming or measured SSE connection limits; no need for broker. Release gates actual pagination/recovery/durability/source semantics remain before B.

#### ADR-006 — Versioned exact facts and research-only release boundary

Alternatives: mutable latest-only bars, synthetic gap fill and one undifferentiated quality flag; versioned datasets with orthogonal flags. Decision: immutable revisions/source hashes/config hashes, UTC microseconds, exact decimal strings on wire, gap-invalid baselines/CVD segmentation, separate market/raw/agg, snapshot journal. Why: discrepancies near boundaries are observed, and missing vszero changes E1. Costs: extra manifest/cache keys, bounded history and revision UI complexity. Revisit: domain expands beyond representable precision/time or upstream schema changes; no automatic floating/rounding fallback. Rights unresolved for future live/trading support is release blocker, not excuse to mark synthetic correctness as usefulness. Default research mode and no orders/private credentials enforce product boundary; do not treat local/private deployment as blanket licence permission.

#### Audit amendments — 25.11.2026

Склад основного стеку збережено. ADR-003: DuckDB є primary Parquet writer/reader; PyArrow — запасний варіант після evidence/ADR. Один shared heavy DuckDB slot + aggregate disk/spill admission, bounded disk-backed sort/dedup, cross-date candidate ID checks, durable job/pointer transaction. SQLite — лише control metadata, no per-event index. Diversion to another engine requires an exact numeric/throughput/platform comparison.

ADR-004: A uses semantic HTML for selected interval price bins; Lightweight Charts only the synchronized time series. Optional full Footprint uses a bounded series primitive after gated visual/performance spike. Keep the comparative formats accessible in HTML + authoritative tooltips.

ADR-005/006: transport profile is part of series identity; paired masks and historical theoretical/real availability are versioned independently. Archive/live remain separate snapshots even if one interval reconciles. A coverage comes from signed-off local qualification descriptions plus matching hash, not from file integrity alone.

#### Cross-record acceptance and review conditions

DEV-03 adapter amendment: bounded existing Spot raw archive спростував literal lowercase-only boolean claim. Дозволено exact `True`/`False` лише для Spot `vision_archive` разом із already specified lowercase; unknown strings не coerce. Perp і synthetic lower-only. DATA_MODEL уточнено в тій самій issue; це не зміна side semantics або coverage qualification.

Dependency qualification includes exact Parquet roundtrip, Decimal overflow/ratio tests, installed licence notices, Windows launch and migration, bounded query/import measurement. Future container/server adds TLS/auth/source-rights/backup capacity ADR amendment. Feature expansion must preserve normalized fact identity and repro manifests. Product implementation permission in VS Code is governed by root handoff; these ADRs do not authorize Work product coding.
