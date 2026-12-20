#### Testing & statistical validation v2

#### PR09C — jobs/child/API qualification · 03.12.2026

`tests/integration/test_study_jobs.py`: literal synthetic bars через actual spawned kernel
і secured TestClient; exact retained results/restart, same-key concurrent/uncertain retry,
changed-body conflict, unknown/stale/foreign refs без child, shared import/sync/analytics/SDK
contention. Events/barriers перевіряють prepare/child/commit cancel, delayed native close,
noncooperative child terminate/reap, ledger read/write failure та shutdown cleanup.
Child crash/deadline/invalid hash/protocol/oversize не дають result. Pre/post atomic commit
faults включають actual parent process exit/restart без duplicates. Lifespan cleanup error
та cancelled initialization не звільняють owner до worker completion. Actual app-schema
A backup/new-root restore з hidden originals зберігає completed history й перетворює active
jobs на interrupted, без market bytes. Negative HTTP guards охоплюють session/CSRF/Host/
Origin/extra fields/path/code/strict numeric bounds. Accepted PR09A math oracle не змінено.
[Один receipt/commands/source/limits](../07-Implementation/PIV-05-PR09C.md).
Fixture execution не native coverage/source/PIT/resource qualification; R2 review pending.

F-01 delta: `test_study_parent_death.py` — actual parent kill/os._exit під час live
native GIL-held kernel barrier і до OS registration; exact OS process handle/pidfd доводить
termination перед admission, або owner явно blocked. App і offline owner перевірені.
Popen PID відповідає actual interpreter; усі test-created processes мають bounded cleanup.
Legacy/unversioned recovery fail closed без mutations, spawn-handoff failure reap/lease
cleanup, pre-F01 committed source compatibility. Native Windows local proof; Linux runtime
proof — required CI, не platform skip. F-01 independently CLOSED на73b5e22; overall delivery NEEDS FIX через Windows test synchronization.

#### PR09B — completed-study persistence · 03.12.2026

[Контракт](BACKTESTING_AND_EXECUTION.md#pr09b--completed-study-history-v1--03122026),
[один receipt/commands/limits](../07-Implementation/PIV-05-PR09B.md).
`tests/integration/test_study_history.py`: exact restart у separate CLI process без kernel
recompute, duplicate semantic result/parent lineage, immutable SQL triggers, corruption,
strict schema/version/provenance/path/link/size/page/count admission, real OS owner contention
та shared heavy. Faults до/після publication/commit, actual process exits і transactional
first-schema rollback; crash orphan не result і рахується у cap, чужий stage не cleanup target.
Backup A restore у new roots після приховування original owner/market: exact output/lineage/
hashes/source-lock snapshot збережені, market bytes excluded, required artifact loss блокує
нову копію й не пошкоджує попередню. Existing scoped backup tests — old snapshot compatibility.
Це synthetic persistence proof; native eligibility, historical PIT, rerun environment,
production-volume/power-loss qualification не встановлені. Independent focused R2 pending.

#### STUDY-SCALE-02A · immutable streaming history і Backup A

`tests/integration/test_streamed_study_history.py` звіряє exact summary, source
identity та SHA-256 послідовних JSONL pages після окремого процесу і після
restore без market bytes. Regressions охоплюють фактичний v1 job FK після
rollback та upgrade, v1 HTTP DTO, OS owner/heavy, граничний admission,
process exits на межах stage/rename/commit і пошкоджені required backup files.
Виміри стосуються малого синтетичного run. Статус R2 та CI наведено в delivery.
[Перевірки й вимірювання](../07-Implementation/STUDY-SCALE-02A.md)

#### FX / Perpetual follow-up · 29.11.2026

До відповідних qualification slices додати незалежні fixtures: dated schedule/tier chronology з невизначеним часом переходу; settlement mark coverage і intrabar-position ambiguity; Friday/NZD calendar; HistData fixed UTC−05 та порядок events. Expected values задаються незалежним oracle, не engine output. [Sources](DATA_SOURCES.md), [open decisions](../02-Decisions/OPEN_DECISIONS.md).

PR06 candidate actual qualification: [receipt](../07-Implementation/piv-03-pr06/README.md), `tests/integration/test_scoped_backup.py`. Focused50PASS/1physical-symlinkSKIP; full local368pytest/5physical-symlinkSKIP,41Vitest,8Playwright/static/build/pip/owned-child cleanup PASS. Tiny synthetic A/B new-root restores, six identities literal old/new pins/shared origins after source unavailable, no-market-open A, WAL pair/sync, required-vs-external corruption, process crash/cancel/locks/admission/path guards and preview/no-deletion. Exact final SHA/required Windows+Linux CI in PR delivery; local PASS is not independent acceptance or physical-symlink qualification. No user data/market requests/full-run/power-loss claim.

PR06 acceptance override28.11.2026: [PO-P09](../02-Decisions/2026-11-28_Backup_Policy.md). Перевірити A restore actual user-owned artifacts/metadata/pins/results у new root без market files: backup valid у declared scope, data/rerun explicitly unavailable. Missing required app artifact invalid, excluded external market refs не invalid. B restore old/new pin literal exact facts/IDs/shared-origin closure; second snapshot transfers only new/changed bytes, corruption/failed transfer не замінює valid snapshot. WAL-consistent DB copies, busy owner/native cleanup, disk-full/cancel/crash, safe retention та source GC preview. No fake future modules/User Store/full-run/power-loss claim. Link-capability failures відрізняти від product guard failures; physical cases require CI evidence.

PR05 synthetic qualification: `tests/integration/test_dataset_pins.py`, [receipt](../07-Implementation/piv-03-pr05/README.md). Literal exact facts/IDs/time oracle; explicit revisions/shared bytes, actual CLI restart/process-crash before/after commit та additive extension DDL, missing/corrupt manifests/artifacts, cross-series/revision/unsafe links/unknown versions, failure/cancel/concurrent readers. PR03/PR04 ownership/SIGINT/fair retry regressions включені у required Windows full/Linux portable checks. Append-new-date та source conflict evidence не є correction/compaction/restore qualification; metadata/local integrity/full run reproducibility лишаються різними claims. PR04 independent PASS на d5895df/F01 closed; candidate text нижче historical.

PR04 synthetic candidate: `tests/integration/test_historical_sync.py`, [receipt](../07-Implementation/piv-02-pr04/README.md). Tiny generated archives/mock HTTPS, actual PR03 publication, all6identities/variants, monthly/daily UTC/lag, missed/catch-up/no-op, persisted retry/429, correction/CRC/schema failure, actual child crash/SIGINT/restart, app/headless OS writer та actual shared heavy lifetime, scheduler preview/mock apply. OS Task Scheduler registration/execution, real sources/full history/performance/rights не qualified. Required existing Windows full + Linux portable CI unchanged; жодна fixture не використовує User Store.

27.11.2026. Мінімальні гарантії MVP — deterministic accounting, causal access, pinned evidence і чесні statistical denominators. Складні оптимізатори/наукова платформа не потрібні.

#### Що вже перевірено

Baseline UI-1:69 pytest /20 Vitest /7 Playwright у попередньому delivery/CI на53d3d49. Цей pivot не запускав повний product pipeline повторно й не змінив source/tests. Нові фактичні перевірки — offline input audit, bounded public probes і isolated PoC у [research report](../08-Pivot-20261127/RESEARCH.md). Native PoC smoke PASS не означає funding/liquidation gate PASS. PR2 receipt повідомляє capacity_busy E2E flake на doc-head першій CI спробі та успішний rerun; це окремий P2 reliability debt, не приховувати повторним PASS.

#### Обов'язкові engineering tests

| Група | Незалежні очікування / acceptance |
|---|---|
| Identity / migration | Однакові event IDs BTC/ETH/SOL не конфліктують; v1 pins/revisions збережені; FX quote не проходить як trade |
| Precision / time | До/після2025, ms/us, BI5 hourly/day/JPY, UTC end-exclusive, checked ns conversion, overflow typed |
| Storage / ingest | No-op identical import, overlap monthly/daily, conflict/quarantine, other dates unchanged, atomic crash checkpoints, cancellation exit, corrupt file/restore |
| Features / causality | Hand fixtures + conservation; all-cutoff prefix invariance; future perturbation; MTF available_at; gaps/calendar; batch-size independence |
| Engine / ledger | Six-scenario gate та margin/funding/fees/conversion oracle із [execution](BACKTESTING_AND_EXECUTION.md); native vs adapter evidence окремо |
| FX intraday exit | Planned actual-adapter fixtures за [execution contract](BACKTESTING_AND_EXECUTION.md): однаковий prefix через виконаний exit / різний suffix → exit незмінний; no eligible quote до cutoff → policy breach/run failure; stale/cached quote не fill; exact arrival/cutoff виключені; Long Bid / Short Ask, latency, DST/holiday/calendar versions; невиконана позиція/order/error лишаються в history/counts без outcome selection; valuation не fill |
| Research history | Repeat semantic hash, code/env/spec/quality pins, output files atomic, missing retained artifact prevents false reproducibility |
| Security / UI | Host/Origin/session/CSRF, no arbitrary URL/path/SQL, trusted code boundary, attachment traversal/oversize, CSV formula injection, keyboard/table fallback |
| Resource / daily sync | Cold/warm measured RSS/temp/time, long streaming across batches, schedule missed/offline/429/correction, bounded cleanup, no database of user as test target |
| FX source / acquisition | [FX-Q2…Q5](../08-Pivot-20261127/FOREX_BENCHMARK_INTEGRATION.md): hourly/day compression/scaling separately, crossed bid/ask quarantine+coverage flags, repeated timestamps retain ordinal; HTTP503/timeout/empty vs calendar closure distinct; persisted retry/resume/circuit-breaker offline fixtures; permitted-channel bounded network evidence та product-runtime full-session measurements окремі від tiny CI |

FX exit fixtures мають незалежно задані decision/arrival/cutoff та очікувані fills або failure, pinned buffer/latency/freshness/calendar/tzdb/DST. Перевірити quote до decision, на arrival, між arrival/cutoff, рівно на cutoff та після нього; missing/stale-only window не дозволяє backdating, overnight fallback або приховування exposure. Зміна suffix після вже виконаного exit не змінює exit; quote після cutoff не змінює зафіксований breach. Це вимоги майбутньої adapter qualification у PIV-10 (і PIV-07, якщо profile використовується там), а не виконані production FX tests. Analytical witness F-01 доводить суперечність попереднього формулювання, не реалізовану регресію чи FX benchmark PASS.

CI використовує tiny offline fixtures. [Політика CI-OPT-01](../00-Project/DEVELOPMENT_OPERATING_POLICY.md#повний-windows-regression--ci-opt-01) визначає required Windows PR-профіль, повний Ubuntu pytest і gate повного Windows regression. New dependencies pinned/locked/licence notices і tested wheel matrix. Не робити CI залежним від external historical archives або research sibling. Real samples/benchmark — окрема controlled qualification із hashes і legal/channel scope. Не переносити golden expected з нового engine output без незалежного oracle. Зелений CI не є доказом trading utility або повноти historical data.

#### PR03 qualification evidence

PR07C candidate: [receipt/AC/commands/limits](../07-Implementation/PIV-04-PR07C.md), tests/unit/test_features.py і tests/integration/test_sdk_features.py. Literal high/low prices/indices, strict plateau, left/right, exact lag, warmup/tail/null-vs-False, unknown/excluded/empty/missing slot, midnight/batch carry; each cutoff±1 on1/5/15m and both sides, full-vs-prefix as-of equivalence, future suffix perturbation. Backward future-nearest trap, equal availability ties, inclusive cutoff/max_age, no skip available null, missing-slot no-fill, ref/config/TF mismatch, cross-market eligibility та feature/bar join. Native6identities/old pin after active update/batch1/2/3/4096/immutable bytes+metadata; failure/incomplete/bar-incomplete, delayed native close/cancel/early/consumer error, one-stream/caps/large missing lazy range. **211 targeted PASS**, static/example PASS; required Windows full/Linux portable CI → STOP independent focused R2 review. Hand math evidence не native coverage/PIT/full-catalog/production qualification.

PR07B accepted: independent PASS82a2237, PR #19 merged9c55a1f. [Receipt/commands/oracles/limits](../07-Implementation/PIV-04-PR07B.md), `tests/unit/test_completed_bars.py` та `tests/integration/test_sdk_bars.py`. Literal OHLC/volume/Delta/notional/counts/CVD і незалежний Fraction oracle, batch1/2/uneven/4096, TF1/5/15, same-time large IDs, whole boundaries/as_of/lag, all-cutoff prefix та altered future suffix; anchor/warmup/gaps/excluded/resets і midnight carry. Explicit hand quality evidence для математичних eligible/empty bars; native6identity integration зберігає unknown/unavailable, quality override rejects, old pins/immutable files/logical metadata unchanged. Failed/incomplete input після provisional output та delayed native close/owner/heavy/cancel/early exit перевірені. Required Windows/Linux CI та independent focused R2 review потрібні; це не native complete-coverage, PIT, HTTP/UI switch, causal feature framework або production-volume qualification.

PR07A candidate: [SDK receipt/actual commands/limits](../07-Implementation/PIV-04-PR07A.md), `tests/integration/test_sdk.py`. Independent tiny6identity exact IDs/time/precision/order oracle, batches1/2/4096, old pins after active update, native file-access pruning, unknown/observed-empty ranges, missing/corrupt/unsafe/foreign refs, byte enforcement та delayed native close/app-heavy/offline-owner checks. Native fetch failure після yielded rows не може означати complete scan; complete scan не означає complete coverage. Immutable files/logical metadata before/after незмінні. Це synthetic reader qualification, не bars/causal features/FX adapter або production-volume/full-history performance PASS. Required Windows full/Linux portable CI і independent focused R2 review лишаються delivery gates.

PR03 actual synthetic qualification: [receipt](../07-Implementation/piv-02-pr03/README.md), `tests/integration/test_crypto_ingest.py`. Independent literal IDs/time/Decimal conservation oracle, all6identity daily/monthly/order/batch equivalence; physical DECIMAL/int64/ZSTD read-back; no-op/overlap/conflict/otherdates/oldrevisions; failure/cancel checkpoints і actual child exit before/after rename/insideSQLitetransaction; CRC/line/row/path/disk/root-refusal та corrupt artifact/no-fallback checks. Source checksum перевірений проти supplied operator value, completeness не inferred. These tests не є real-source, real-month volume, full-history capacity, research pins/restore або scheduler qualification. Required Windows full/Linux portable CI зберігаються без зміни workflow.

#### Statistical protocol для кожного research family

До перегляду outcome зафіксувати hypothesis/version, universe, періоди, event definition/availability, eligible mask, target horizons, primary statistic, контрольну вибірку, costs та split policy. Зберігати всі ручні parameter trials, а не лише переможця. Fixed BTC/ETH/SOL universe має explicit survivorship/selection caveat; не узагальнювати на всі Crypto.

Chronological Train/Validation/Test: параметри/definitions обираються лише на train/validation, test sealed. Конкретні дати задає study до запуску, а не глобальний70/15/15 після перегляду результатів. Walk-forward: fit/tune only prior window; boundaries/purge не допускають overlap forward labels/positions до test. Warm-up дозволяє минулі дані, не outcomes майбутніх test. Будь-яке повторне налаштування після test створює новий experiment і робить цей test exploratory, а не pristine OOS.

Event Study: detector відділений від forward outcomes; label horizon стартує після available_at, не retrospective pivot anchor. Returns не включають missing endpoints і не отримують0; censored/eligible/excluded counts видимі. Overlapping events залежні: primary MVP — declared non-overlap policy або блоки часу/сесії з clustered evaluation. Controls sampled з того самого eligible universe/time/regime без відбору за future outcome; matched matching variables тільки causal. Regime labels за future returns не використовуються у prospective claims.

##### STUDY-ANALYTICS-01 · Описовий розподіл збережених outcomes

Знак і розподіл обчислюються з канонічних rounded return ratios оцінених
рядків для кожної пари `cohort × horizon`. Частка знаку дорівнює
`sign_count / eligible`. P25, медіана та P75 беруть індекс `(n−1)·p`
в точному відсортованому ряді й лінійно інтерполюють між сусідніми
значеннями. Мінімум і максимум — кінцева зміна на відповідному горизонті.
Округлення одне, Decimal precision 100, half-even, scale 12 для ratios і
часток. Округлені частки можуть давати суму, відмінну від 1. Середнє
збігається з канонічним summary, а різниця середніх використовує саме
два канонічні середні. Цей профіль описує історичну вибірку.

Ручний exact oracle покриває порожню, одиничну, парну й непарну вибірки,
обидва знаки, нуль і half-even ties. API-тест зіставляє всі рядки,
включно з рядками після першої сторінки, та перевіряє відмову після
пошкодження і за невідповідності завершеного job.

Forward-price outcome policy фіксує basis і sampling: початкова точка — перше eligible спостереження не раніше event.available_at; кінцева — перше eligible спостереження не раніше start+horizon у межах declared max_delay. `return_h=P_end/P_start−1`; неповний horizon/gap/перевищений delay — censored, не перенос на довільно пізнішу ціну. За completed-bar policy endpoints — явні closes і їх available_at. Це descriptive price return, не симульований trade PnL: spread/fees/fills рахуються лише execution model. Controls використовують той самий sampling policy.

PR09A candidate: [frozen kernel contract](../03-PRD/MARKET_ANALYTICS_AND_SDK.md),
`tests/unit/test_event_study.py` та `tests/integration/test_event_study_example.py`.
Літеральні fixtures перед implementation: pivot/confirmation/lag, actual-start horizons,
inclusive delay і exclusive range end, positive/negative/zero/empty, unknown/excluded/gaps,
controls/overlap/ties, batch/prefix/future perturbation, HALF_EVEN ties та ambient context,
refs/limits/input failure. Явні fixed controls без random/matched claims; counts/mean з
denominator — descriptive-only kernel, не повний statistical report за наступним абзацом.
Native unknown не підвищується; джерело example synthetic. [Receipt](../07-Implementation/PIV-05-PR09A.md)
містить фактичні checks і limits; required Windows/Linux CI та independent focused R2
availability/sampling/censoring/controls/precision/bounds лишаються pre-merge.

Мінімум для statistical report: events/trades N, незалежні блоки N, coverage/censoring, mean/median/quantiles, uncertainty method/seed і all-trials count. Універсального «N≥30 доводить edge» немає. Недостатньо незалежних блоків або невизначений denominator → insufficient_evidence, descriptive-only; threshold/precision target задаються до test. Для послідовно залежних returns — block/session bootstrap або обґрунтований HAC/інший estimator; iid resampling усіх trades не default. Paired ablation resamples однакові blocks baseline/variant. CI95% не дає95% імовірності майбутнього прибутку.

Multiple testing: MVP тримає trial registry і primary-vs-exploratory label; sealed OOS, robustness over years/regimes і cost stress обов'язкові для claim. Holm/FDR/PBO/Deflated Sharpe — later якщо потрібні, не декоративний обов'язковий engine. Paper Bailey et al.2015 обґрунтовує ризик selection після багатьох backtests; [sources](../08-Pivot-20261127/RESEARCH.md). Сам hold-out після необмеженого ручного перебору не створює гарантії.

#### Визначення метрик

Equity includes cash, holdings/open positions valuation та всі fees/funding/swaps/conversion за profile. Return series — регулярні marked-to-market account returns з explicit bar/calendar; missing valuations не нулі. Drawdown=(equity−running_peak)/running_peak при peak>0, maxDD як magnitude; при nonpositive equity percentage return statistics unavailable. Закриті trade PnL і equity PnL звіряються з open exposures/cashflows.

Win rate=wins/closed eligible trades; breakeven окремо, definition threshold declared. Expectancy=mean net trade PnL або mean R, unit explicit. Profit factor=sum positive net trade PnL / abs(sum negative); denominator0 → undefined з поясненням, не misleading infinity. R=net PnL/initial declared risk; risk≤0/відсутній → R unavailable, не post-hoc stop-based risk.

Sharpe=mean(period excess returns)/sample_std(ddof=1)×sqrt(periods_per_year) тільки за declared regular sampling і annualization assumptions; annual risk-free перетворюється на той самий period. Default daily calendar252 дляFX/365 дляCrypto — profiles, не взаємозамінна константа; змішаному portfolio задається один account valuation calendar. Serial dependence disclosure і sensitivity потрібні; sqrt scaling не обіцяється універсально коректним. Sortino: target return/MAR того ж period; downside deviation=sqrt(mean(min(r−MAR,0)^2)) над **усіма** eligible returns; zero downside → undefined. Report formula/version/ddof/calendar.

Monte Carlo/shuffled trade order оцінює заявлений conditional scenario, не ймовірність реального future path. Block bootstrap зберігає dependence настільки, наскільки дозволяє block policy; не є market simulator. Transaction costs stress і зіставний baseline обов'язкові; gross-only переможець не приймається як перевірена стратегія.

Numeric boundary: prices/qty/fees/accounting лишаються exact Decimal або integer ticks/lots. Для statistical moments, volatility, confidence intervals та ірраціональних оцінок дозволений окремий versioned float64 profile з finite checks, algorithm/ddof/seed/thread settings і declared comparison tolerance. Він не повертає rounded statistical values у money ledger. API серіалізує estimates як strings із `numeric_profile`; точні фінансові invariants порівнюються без tolerance, statistical replay — за явно вказаним profile (bitwise або numerical equivalence). Output hashes завжди фіксують фактичні bytes, навіть якщо два statistical outputs еквівалентні в межах profile.


##### PR08A local synthetic qualification

Hand-packed big-endian EURUSD/GBPUSD/USDJPY exact prices/original size bits; hour/day offsets, early/recent origins, literal UTC boundaries, batch1/2/uneven/4096, source hash+ordinal/order/duplicate/crossed/nonfinite/zero/empty. Truncation after provisional batches, corrupt/XZ/trailing/concat/remainder/bombs, configured caps/exact cap edges/mutable-source hash mismatch/contained input. Literal London/NY DST UTC expectations, mismatched DST weeks, ambiguity explicit fold/nonexistent reject, versioned synthetic closure intervals vs unknown. Tiny local resource bounds не production RSS/throughput qualification. FX-Q4 real-source/FX-Q5resource and OD-02/03 remain open. [Receipt](../07-Implementation/PIV-04-PR08A.md).


##### PR08B1 storage qualification

Tiny hand-packed EURUSD/USDJPY × hour/day × batch1/2/5 fixtures, exact source-order/price integers/bits/time/reasons/classification, raw/profile/semantic hash separation. Append/no-op/restart/old immutable references, changed encoding/same semantics and overlaps reject, empty vs missing/error/unknown. Failure/cancel at batch/validation/rename/pre-commit; actual child os._exit around stage/rename/SQL transaction; source/artifact/manifest mutation; schema/codec/facts/profile/count/quality/path verification. Shared app heavy/offline OS owner/process contention; Event-based delayed native close keeps all reservations until actual close. Existing crypto/pins/backup/SDK regressions included. Local targeted506PASS/3physical-symlinkSKIP на99c7cc4; final admission fix9f71ca9 —70storage PASS (including artifact+manifest+SQLite journal reserve). Required final-head hosted Windows/Linux results у PR description. [Receipt](../07-Implementation/PIV-04-PR08B1.md). No real-feed/resource/FX restore qualification.
