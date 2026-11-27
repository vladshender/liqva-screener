#### Liqva — architecture decision records v2

27.11.2026. Accepted = делеговане технічне рішення, не implementation або безумовний READY. Старі ADR001…006 зберігаються у [pre-pivot archive](../90-History/README.md); immutable історичні outcomes лишаються чинними для своїх snapshots. Pivot prompt має пріоритет над старим A→B-S scope.

#### ADR-P01 — reuse modular monolith, historical-only

**Accepted.** Один local Python/FastAPI application, React/TS UI, pure analytics/SDK, SQLite metadata + Parquet/DuckDB. Відхилено повний rewrite, microservices, broker/Redis/Kafka/Kubernetes: немає виміряного bottleneck, який їх потребує. Existing exactness/security/publication перевикористовуються; target7modules є межами коду, не сервісами. Live/WS/SSE/Session Companion вилучено з delivery. Revisit лише за measured workload або новим PO scope. Product runtime/lockfiles цим ADR не оновлюються.

#### ADR-P02 — instrument-aware schemas та immutable sharing

**Accepted.** Schema v2 має venue/market/instrument/event-kind/feed/profile/effective-spec identity, explicit precision/timebase й dataset/run pins. v1 BTC-only rows не переінтерпретовувати. New root/read adapter + verified migration, а не in-place destructive conversion. Day logical partitions і shared immutable artifacts; new revision посилається на незмінені дати. Copy-whole-database-per-run відхилено за диском і відсутністю користі. Кількість manifest records і file hashing оптимізувати лише зі збереженням integrity tests.

#### ADR-P03 — Parquet ZSTD та staged sync

**Accepted target, qualification details pending.** R3 sample ZSTD521.97 MB vs ZIP828.53 MB/Snappy1386.30 MB, CSV/JSON primary receipts перевірені. Python+DuckDB+Parquet збережено, ZSTD explicit new writer profile. Codec level, exact schema, month splitting/compaction і full-history throughput вимірюються PIV-02 на product-supported runtime; daily1.5.6 benchmark не зараховано product1.4.5. One shared heavy slot і same-volume atomic publication лишаються. Full history download і будь-яке автоматичне видалення originals не авторизовані.

PR03 implementation evidence для ADR-P03: [receipt](../07-Implementation/piv-02-pr03/README.md). Qualified synthetic writer profile ZSTD3/row group122880, exact v2 schema, daily split та atomic set publication на product DuckDB1.4.5 без dependency changes. R3 raw samples/monthly production volume/full-history throughput лишаються pending; durable research pins/restore не входять у PR03.

#### ADR-P04 — backtesting hybrid boundary, engine choice deferred

**Accepted architecture; engine dependency Pending evidence.** Порівняно NautilusTrader, LEAN, vectorbt, Backtesting.py, HftBacktest, Freqtrade і власний мінімальний engine — [research comparison](../08-Pivot-20261127/RESEARCH.md). Nautilus1.231.0 — preferred experimental adapter candidate: Windows wheel реально встановлено, FX/cross-market/repeat tiny cases працюють. Funding native probe не зійшовся з oracle; liquidation API з latest2.x відсутній у installed1.x signature. Не приймати latest docs як evidence цього wheel.

Фінальний вибір production version/extension відкладено до PIV-07: native2.x або вузький1.x module чи LEAN fallback порівнюються за однаковими six scenarios, margin/liquidation та stream memory. Prerelease не додається до product без окремої reproducible qualification; не будувати два production engines одразу. Власний Decimal oracle — тестовий, не готовий backtester. Повний custom exchange engine відхилено зараз через accounting/margin/corner-case burden. Vectorbt може бути later research accelerator, не authoritative Perp/FX simulator. Gate не блокує data/SDK/Event Study milestones.

ADR-P04 follow-up27.11.2026: [funding investigation](../08-Pivot-20261127/FUNDING_INVESTIGATION.md) встановила причину native0 у Cython1.231.0 path: rate delivery/cache без cash-settlement handler.24native/extension experiment runs підтвердили Long/Short signs, before/after settlement і duplicate guards; штатний SimulationModule+adjust_account дозволяє cashflow без fork. Native closed-position realized_pnl при цьому не змінюється, тож ledger/reporting/margin qualification ще потрібна. Висновок звужено: native setup не проводить payment, але custom extension feasible. Production engine choice лишається Pending; proof не переносити в product code.

#### ADR-P05 — explicit fidelity, causal SDK і immutable runs

**Accepted.** Feature available_at, confirmation lag, completed-bar semantics, signal/execution refs окремо. `strict` validates declared data/model requirements, не обіцяє historical market truth. Funding/specs/fees/margin/quote/model assumptions є versioned inputs. Native broker defaults без перевірки не authoritative. Latest-final/corrected datasets відрізняються від PIT. Saved run closure містить data/code/env/output artifacts; hidden latest dependency заборонена.

#### ADR-P06 — trusted local Python worker

**Accepted.** Стратегії пишуться у VS Code, code snapshot/hash реєструється, один child process під shared heavy scheduler. Це crash/cancel isolation, не security sandbox. No server-side arbitrary code upload, untrusted package execution, реальні orders/keys. Docker/VM sandbox не required MVP для власного trusted коду; вимога запускати untrusted scripts потребуватиме нового ADR і real OS isolation.

#### ADR-P07 — reuse chart foundation, results-first UX

**Accepted.** Reuse UI-1 tokens/components, Data/Lab inspector і exact/quality/accessibility. Research/Backtest results — performance charts + tables + provenance, без chart-per-trade/replay/terminal expansion. Analytics вбудована в result views, а не дубль navigation. Trading Journal real trades відділений від simulation ledger. Future screens реалізовуються після API/contracts, без skeleton of all modules.

#### ADR-P08 — MVP validation proportionate to claims

**Accepted.** Sealed chronological OOS, trial registry, dependence-aware uncertainty, comparable execution/cost/data conditions, no arbitrary universal N threshold. Advanced optimizer/PBO/ML infrastructure deferred. Engineering tests, source qualification і trading usefulness — три різні claims; release потребує всіх релевантних gates.

Numeric extension для нового quantitative scope: statistics/volatility/CI можуть використовувати qualified float64 profile із явною precision/replay tolerance. Exact market facts, execution prices і money ledger зберігають Decimal/integer contract. Старе «float тільки chart boundary» не переноситься на ірраціональні statistical estimators; нова межа не дозволяє float у authoritative financial calculations.
