#### Testing & statistical validation v2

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

CI: existing Windows full + Linux portable tiny offline fixtures зберегти. New dependencies pinned/locked/licence notices і tested wheel matrix. Не робити CI залежним від external historical archives або research sibling. Real samples/benchmark — окрема controlled qualification із hashes і legal/channel scope. Не переносити golden expected з нового engine output без незалежного oracle. Зелений CI не є доказом trading utility або повноти historical data.

#### PR03 qualification evidence

PR03 actual synthetic qualification: [receipt](../07-Implementation/piv-02-pr03/README.md), `tests/integration/test_crypto_ingest.py`. Independent literal IDs/time/Decimal conservation oracle, all6identity daily/monthly/order/batch equivalence; physical DECIMAL/int64/ZSTD read-back; no-op/overlap/conflict/otherdates/oldrevisions; failure/cancel checkpoints і actual child exit before/after rename/insideSQLitetransaction; CRC/line/row/path/disk/root-refusal та corrupt artifact/no-fallback checks. Source checksum перевірений проти supplied operator value, completeness не inferred. These tests не є real-source, real-month volume, full-history capacity, research pins/restore або scheduler qualification. Required Windows full/Linux portable CI зберігаються без зміни workflow.

#### Statistical protocol для кожного research family

До перегляду outcome зафіксувати hypothesis/version, universe, періоди, event definition/availability, eligible mask, target horizons, primary statistic, контрольну вибірку, costs та split policy. Зберігати всі ручні parameter trials, а не лише переможця. Fixed BTC/ETH/SOL universe має explicit survivorship/selection caveat; не узагальнювати на всі Crypto.

Chronological Train/Validation/Test: параметри/definitions обираються лише на train/validation, test sealed. Конкретні дати задає study до запуску, а не глобальний70/15/15 після перегляду результатів. Walk-forward: fit/tune only prior window; boundaries/purge не допускають overlap forward labels/positions до test. Warm-up дозволяє минулі дані, не outcomes майбутніх test. Будь-яке повторне налаштування після test створює новий experiment і робить цей test exploratory, а не pristine OOS.

Event Study: detector відділений від forward outcomes; label horizon стартує після available_at, не retrospective pivot anchor. Returns не включають missing endpoints і не отримують0; censored/eligible/excluded counts видимі. Overlapping events залежні: primary MVP — declared non-overlap policy або блоки часу/сесії з clustered evaluation. Controls sampled з того самого eligible universe/time/regime без відбору за future outcome; matched matching variables тільки causal. Regime labels за future returns не використовуються у prospective claims.

Forward-price outcome policy фіксує basis і sampling: початкова точка — перше eligible спостереження не раніше event.available_at; кінцева — перше eligible спостереження не раніше start+horizon у межах declared max_delay. `return_h=P_end/P_start−1`; неповний horizon/gap/перевищений delay — censored, не перенос на довільно пізнішу ціну. За completed-bar policy endpoints — явні closes і їх available_at. Це descriptive price return, не симульований trade PnL: spread/fees/fills рахуються лише execution model. Controls використовують той самий sampling policy.

Мінімум для statistical report: events/trades N, незалежні блоки N, coverage/censoring, mean/median/quantiles, uncertainty method/seed і all-trials count. Універсального «N≥30 доводить edge» немає. Недостатньо незалежних блоків або невизначений denominator → insufficient_evidence, descriptive-only; threshold/precision target задаються до test. Для послідовно залежних returns — block/session bootstrap або обґрунтований HAC/інший estimator; iid resampling усіх trades не default. Paired ablation resamples однакові blocks baseline/variant. CI95% не дає95% імовірності майбутнього прибутку.

Multiple testing: MVP тримає trial registry і primary-vs-exploratory label; sealed OOS, robustness over years/regimes і cost stress обов'язкові для claim. Holm/FDR/PBO/Deflated Sharpe — later якщо потрібні, не декоративний обов'язковий engine. Paper Bailey et al.2015 обґрунтовує ризик selection після багатьох backtests; [sources](../08-Pivot-20261127/RESEARCH.md). Сам hold-out після необмеженого ручного перебору не створює гарантії.

#### Визначення метрик

Equity includes cash, holdings/open positions valuation та всі fees/funding/swaps/conversion за profile. Return series — регулярні marked-to-market account returns з explicit bar/calendar; missing valuations не нулі. Drawdown=(equity−running_peak)/running_peak при peak>0, maxDD як magnitude; при nonpositive equity percentage return statistics unavailable. Закриті trade PnL і equity PnL звіряються з open exposures/cashflows.

Win rate=wins/closed eligible trades; breakeven окремо, definition threshold declared. Expectancy=mean net trade PnL або mean R, unit explicit. Profit factor=sum positive net trade PnL / abs(sum negative); denominator0 → undefined з поясненням, не misleading infinity. R=net PnL/initial declared risk; risk≤0/відсутній → R unavailable, не post-hoc stop-based risk.

Sharpe=mean(period excess returns)/sample_std(ddof=1)×sqrt(periods_per_year) тільки за declared regular sampling і annualization assumptions; annual risk-free перетворюється на той самий period. Default daily calendar252 дляFX/365 дляCrypto — profiles, не взаємозамінна константа; змішаному portfolio задається один account valuation calendar. Serial dependence disclosure і sensitivity потрібні; sqrt scaling не обіцяється універсально коректним. Sortino: target return/MAR того ж period; downside deviation=sqrt(mean(min(r−MAR,0)^2)) над **усіма** eligible returns; zero downside → undefined. Report formula/version/ddof/calendar.

Monte Carlo/shuffled trade order оцінює заявлений conditional scenario, не ймовірність реального future path. Block bootstrap зберігає dependence настільки, наскільки дозволяє block policy; не є market simulator. Transaction costs stress і зіставний baseline обов'язкові; gross-only переможець не приймається як перевірена стратегія.

Numeric boundary: prices/qty/fees/accounting лишаються exact Decimal або integer ticks/lots. Для statistical moments, volatility, confidence intervals та ірраціональних оцінок дозволений окремий versioned float64 profile з finite checks, algorithm/ddof/seed/thread settings і declared comparison tolerance. Він не повертає rounded statistical values у money ledger. API серіалізує estimates як strings із `numeric_profile`; точні фінансові invariants порівнюються без tolerance, statistical replay — за явно вказаним profile (bitwise або numerical equivalence). Output hashes завжди фіксують фактичні bytes, навіть якщо два statistical outputs еквівалентні в межах profile.
