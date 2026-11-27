#### Research evidence — pivot 27.11.2026

Status: input reconciliation COMPLETE; bounded source/engine research COMPLETE within stated scope; R3 full coverage/Forex/performance OPEN. Цей файл — evidence, не паралельна архітектура. Technical decisions у ADR, current requirements у PRD.

#### Primary input reconciliation

[Verification script](verify_inputs.py) прочитав усі33 850 rows objects.csv, усі30 JSON/CSV benchmark rows та звірив кожне поле (Decimal quantities як exact strings, float serialization tolerance1e-12), sample key/size vs inventory, names/monthly overlap/checksum-name presence, input hashes. [Receipt](baseline-and-input-verification.json) включає251 tracked docs і68 protected file hashes.

693selected ZIP=205 923 935 973B; дві anomalies417 496 454B і76 383 247B excluded, не видалені. Перераховано rows60 977 664, ZIP828 531 925B, CSV4 529 032 795B, Snappy1 386 299 706B, ZSTD521 966 423B, minuteV/Delta607 652B, clusters135 255 982B/14 715 396rows. Sampled peaks527 147 008RSS і1 741 572 642working bytes. ZSTD writes50.93s, median/max1m query21.78/257.83ms. Per-feed ratio extrapolation raw130.243766 GB; supplied report130.244 узгоджено. Sensitivity124.31–145.80 GB — min/max ratio scenario, не confidence interval. Samples purposefully peak/boundary-selected, не random.

Benchmark environment Python3.12.10/DuckDB1.5.6 threads4/memory8 GB ≠ product3.13.17/1.4.5. Raw ZIP/package/script/manifest не передані; claimed checksum/semantic validation скриптом не переінспектовано. Manifest hash у JSON є значенням receipt, не перевіреним тут manifest content. 1440minute rows не доказ відсутності source gaps. Minute cache лише V/Delta, не full OHLCV/CVD/execution. Source input SHA matches reported benchmark/inventory hashes; originals unchanged. Packet claims «raw source verified independently» тут не зроблено.

#### New bounded source probes

[Script](probe_sources.py), [receipt](source-probes.json):9public S3 first-page GETs fundingRate/markPriceKlines/indexPriceKlines дляBTC/ETH/SOL і1public funding REST request; no credentials/paid bulk/archive payload downloads. First standard listed months BTC/ETH2020-01, SOL2020-09 у всіх трьох aux types. Pages truncated, тому це **не full inventory** або proof content validity. BTC REST earliest returned event1568102400000ms ізrate0.00010000 і empty markPrice. Funding і mark histories must be joined/qualified independently.

PyPI primary metadata: Nautilus1.231.0 supportsPython≥3.12,<3.15 andwin-cp313wheel112 708 191B (SHA2565fc8e08e98b6a47a5f0104c12ac6d8d3cefa0fd9dd2bb0d211c1b14517ff9aaf), vectorbt1.2.1, Backtesting.py0.6.6, HftBacktest2.4.4, Freqtrade2026.10. Wheels metadata alone не runtime qualification; лише Nautilus actually installed. Source URLs і response hashes уreceipt. Current docs pages можуть описувати інші API versions; installed wheel/API зафіксовані.

#### Engine comparison

Legend: D=documented/design fit, T=tiny native tested, C=custom integration needed, N=poor match/unconfirmed; це не performance score.

| Engine | Spot / Perp / FX; tick/quote; multi-market / MTF | Funding / margin / liquidation | Роль / рішення |
|---|---|---|---|
| NautilusTrader1.231.0 | D all asset classes; T FXBid/Ask і SpotTrade→Perp; C causal MTF/data adapters | Native funding test failed expected cashflow;1.x signature lacks latest2 liquidation flag; custom models not qualified | Preferred experiment, engine dependency deferred |
| LEAN | D Spot/CryptoFutures/FX, tick/quote, Python, multiasset/consolidators/custom data | Extensible fill/fee/buying-power models; exact Binancefunding/MMR behavior not locally tested | Strong fallback; CLR/C#/Python runtime + data/model integration heavier |
| vectorbt1.2.1 | Array/NumPy/Numba quantitative/multi-column research, custom logic; event-level venue semantics C | Detailed venue funding/margin/liquidation not qualified | Optional later research accelerator, not authoritative simulator |
| Backtesting.py0.6.6 | Lightweight Python candle strategy baseline; tick/BBO/multi-market orchestration C | Simple margin/spread/commission does not establish historical Perp account fidelity | Diagnostic baseline; insufficient primary multi-market engine |
| HftBacktest2.4.4 | D multiasset tick/book, latency/queue replay | Needs appropriateL2/L3/trade data; funding/FXaccount requirements C | Wrong primary scope/data fit; no book history and no HFT terminal goal |
| Freqtrade2026.10 | D crypto candle strategy/short/futures workflow, custom data; Forex/cross-market research C | Futures costs/models need qualification; candle path assumptions | Bot-centric integration adds unused live/exchange machinery; not primary |
| Own minimal engine | Any requested interface by custom code; Decimaloracle tiny T only | Все order/account/margin/FX edgecases треба реалізувати/validate | Test oracle useful; full production custom engine rejected now |
| Hybrid | Liqva canonical/causal SDK+run ledger adapter to one qualified engine | Explicit requirements/assumptions незалежно від library defaults | Architecture selected; конкретна engine version gated PIV-07 |

| Option | Performance / reproducibility | Windows / licensing / maintenance |
|---|---|---|
| Nautilus | Native event core, full-history streaming memory unmeasured; deterministic tiny repeat T | cp313Windows actually installed; LGPL-3.0-or-later; substantial deps/Cython/API2transition risk |
| LEAN | Event engine, custom data/clock/model versions must pin; no local benchmark | Official Windows support; Apache2.0; additional .NET/runtime/adapter burden, no Docker requirement assumed |
| vectorbt | Fast array batch research documented, array memory/ordering must qualify; no local benchmark | Python deps not installed here; current official license Apache2.0 **with Commons Clause**, not blanket permissiveApache |
| Backtesting.py | Small candle framework; no local throughput benchmark; fill conventions materially affect results | AGPL3.0, local dependency compatibility untested; simpler API but gaps need custom code |
| HftBacktest | Queue/latency replay purpose; performance not comparable on agg-only input | Windows cp313wheel listed, not runtime tested; MIT; feed conversion/book requirement raises complexity |
| Freqtrade | Candle backtest conventions, lookahead checks available; no local benchmark | GPLv3; Windows/environment not qualified; many bot/exchange assumptions unnecessary for Liqva |
| Own / hybrid | Own determinism/accounting proof burden high; hybrid preserves exact app inputs and independent checks | Own minimal tooling easy initially, cost shifts to correctness; hybrid narrows adapter/licence surface |

Немає підстав назвати будь-який engine найшвидшим за цим desk comparison. Published capability ≠ built-in historical Binance fidelity, особливо fees/MM tiers/order queue. Source code licenses не ліцензують market datasets. Особисте використання не означає готовність до distribution; versions/notices reviewed before dependency integration.

#### Executed PoC

[Source](backtest_poc.py), [JSON](backtest-poc.json). Ізольований env у `research/change_concept/review-20261127/engine-env`, Python3.13.17 Windows, pinned Nautilus1.231.0; exact installed dependency list у receipt. Не product dependency. Six reference contracts: SpotSignal→Perp next eligible event; FX Long/Short oracle+0.8USDgross;601prefix cutoffs completed5m onlyat300; signed funding; immutable manifest identity; missing/stale required data guards. Isolated-margin Decimal threshold illustrative only, not nativehistoricalvenue test.

Actual native trials: FXLong entry1.10020/exit1.10100; Short1.10000/1.09920,1000units, two commissions0.02 USD, final100000.76 USD. Cross-market SpotTrade CVD signal executes onlyBTCUSDT-PERP, later execution quote; identical repeat fills/fees/balance. СинтетичнийPerp BBO перевіряє routing/clock, **не доводить наявність historical PerpBBO**. Funding probe compare same position with/withoutFundingRateUpdate: difference0 USDT vs expected−0.50. Native smoke PASS, **full engine qualification FAIL/PENDING**. Margin/liquidation, nativeMTF/missing-data wrappers, real trade-only path та multi-year streaming ще не qualified. Native account MARGIN не доводить isolated/cross Binance semantics.

Trial elapsed≈1.52s (final run; initial ≈1.42s) є тривалістю tiny experiment, не storage/backtest performance. pandas deprecation warnings не змінюють результатів, але показують необхідність version-lock upgrade tests. Prod locks/DB/code/ports untouched. Forex benchmark не повторювався.

#### Primary sources, перевірені 27.11.2026

- S01 [Binance public archive docs](https://github.com/binance/binance-public-data): schemas/publication/checksums; [dataset terms](https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md) v1.0,26.08.2026.
- S02 [USD-M market data](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/market-data): funding/mark/index/exchangeInfo; [account](https://developers.binance.com/en/docs/catalog/core-trading-derivatives-trading-usd-s-m-futures/api/rest-api/account): brackets/commission USER_DATA, не archivehistory.
- S03 [Funding mechanics](https://www.binance.com/en/support/faq/detail/360033525031), [maintenance/liquidation](https://www.binance.com/es/support/faq/detail/b3c689c1f50a44cabb3a84e663b81d93): source model concepts, не historical tier dataset.
- S04 [Dukascopy export](https://www.dukascopy.com/swiss/english/marketwatch/historical/), [official BI5/S3 guide](https://wiki.dukascopy.com/en/development/data-export/), [website terms](https://www.dukascopy.com/swiss/english/legal-pages/terms-of-use/). Terms retrieved by primary search; direct webopen timed out; channel-specific confirmation remains pending. Official guide suggestions missingfile=no-data не override Liqva quality contract.
- S05 [Nautilus installation](https://nautilustrader.io/docs/latest/getting_started/installation/), [backtesting](https://nautilustrader.io/docs/latest/concepts/backtesting/), [accounts/funding](https://nautilustrader.io/docs/latest/concepts/backtesting/accounts-and-margin/), [upstream](https://github.com/nautechsystems/nautilus_trader), [PyPI metadata](https://pypi.org/pypi/nautilus_trader/json). Latestdocs2.x/pre release APIs відрізняються від installed1.231.0; runtime evidence primary для цього test.
- S06 [LEAN engine](https://www.quantconnect.com/docs/v2/lean-engine/getting-started), [reality models](https://www.quantconnect.com/docs/v2/writing-algorithms/reality-modeling/key-concepts), [fill model](https://www.quantconnect.com/docs/v2/writing-algorithms/reality-modeling/trade-fills/supported-models/latest-price-model), [license](https://github.com/QuantConnect/Lean/blob/master/LICENSE).
- S07 [vectorbt](https://vectorbt.dev/), [license](https://vectorbt.dev/terms/license/); [Backtesting.py](https://kernc.github.io/backtesting.py/), [AGPL](https://github.com/kernc/backtesting.py/blob/master/LICENSE.md).
- S08 [HftBacktest](https://hftbacktest.readthedocs.io/en/latest/), [MIT](https://github.com/nkaz001/hftbacktest/blob/master/LICENSE); [Freqtrade backtesting](https://www.freqtrade.io/en/stable/backtesting/), [GPL](https://github.com/freqtrade/freqtrade/blob/develop/LICENSE).
- S09 [Bailey et al.2015: probability of backtest overfitting](https://www.davidhbailey.com/dhbpapers/backtest-prob.pdf), [SciPybootstrap](https://docs.scipy.org/doc/scipy/reference/generated/scipy.stats.bootstrap.html). Selected MVP methodology у Testing, не вимога впровадити всі paper algorithms.
- S10 [AWS Requester Pays](https://docs.aws.amazon.com/AmazonS3/latest/userguide/RequesterPaysBuckets.html), [S3 pricing](https://aws.amazon.com/s3/pricing/): download/request charges відрізняються від storage owner; числовий Forex total pending actual benchmark/channel/region, paid requests не виконані.

Sources динамічні; observed date не гарантує незмінності URL. Exact inputs/probe payload hashes/environment pins збережено. Платних data calls, full-history download, source overwrite чи product implementation не було.

#### Funding follow-up — 27.11.2026

[Focused investigation](FUNDING_INVESTIGATION.md), [24-run receipt](funding-investigation.json): installed Cython BacktestEngine1.231.0 delivers/caches funding rates but does not settle payments in the tested native setup. Research-only SimulationModule wallet extension matches all8 synthetic cashflow scenarios. Closed-position realized_pnl remains unchanged; ledger/report reconciliation, schedules and margin/liquidation remain unqualified. ADR-P04/PIV-07 engine choice stays Pending. Original PoC retained unchanged.
