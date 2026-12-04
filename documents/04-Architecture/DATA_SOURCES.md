#### Liqva — historical data sources та qualification

#### Follow-up FX / Perpetual · 29.11.2026

S3-first — порядок дослідження Dukascopy channel, не підтверджений доступ: права, account, ціна та content inventory відкриті. HistData — окремий candidate feed із fixed UTC−05 без DST, не interchangeable fallback. Funding rate, settlement mark, schedule і exposure потребують окремої evidence; каталог або metadata не є CONTENT_QUALIFIED. [OD-02…06](../02-Decisions/OPEN_DECISIONS.md), [FX benchmark follow-up](../08-Pivot-20261127/FOREX_BENCHMARK_INTEGRATION.md).

27.11.2026. Evidence hierarchy: supplied raw receipts → independent recomputation → bounded live probe → official documentation → assumption. `METADATA_ONLY`, `SAMPLE_VALIDATED`, `CONTENT_QUALIFIED` і `ASSUMED` не синоніми. [Research evidence](../08-Pivot-20261127/RESEARCH.md) містить URLs і локальні receipts.

#### Coverage / capability matrix

| Dataset | Формат / семантика | Фактично підтверджено | Межі / gate |
|---|---|---|---|
| Binance Spot aggTrades BTC/ETH | Daily/monthly ZIP CSV, executed aggregate events | Daily filenames 2017-08-17…2026-11-26; sample benchmark | Не весь content, не raw execution count |
| Binance Spot SOL | Те саме | 2020-08-11…2026-11-26 | Не доведена безперервність фактичних trades |
| Binance USD-M BTC/ETH aggTrades | Executed aggregates окремих derivatives | Daily filenames 2019-12-31…2026-11-26 | Не вся історія інструмента з дати listing |
| Binance USD-M SOL aggTrades | Те саме | 2020-09-14…2026-11-26 | Нестандартний unsort ZIP не кваліфікований |
| Funding archives BTC/ETH/SOL | Monthly fundingRate ZIP | First listing page: BTC/ETH2020-01, SOL2020-09, checksum names | Не повний coverage inventory, payload ще не перевірений |
| Funding REST | rate/time, optional associated mark | Реальний BTC query від2019-09 повернув перший event2019-09-10 08:00 UTC, rate0.00010000, **markPrice порожній** | Наявність rate не гарантує mark; повна історія/interval changes ще не звірені |
| Mark / index 1m archives | Окремі OHLC reference prices | First pages BTC/ETH2020-01, SOL2020-09 | Не tick mark path; intrabar ordering невідомий; earliest content не доведено |
| Instrument specs / fees / brackets | Current exchangeInfo, USER_DATA brackets/commission | Документовані поточні routes, не історичні versions | Historical fee/tick/lot/MMR schedules Pending evidence; не використовувати current як historical verified |
| Historical BBO / order book | Потребує quotes/depth | Повної багаторічної безкоштовної стрічки в наданому пакеті не підтверджено | Queue/impact/partial fills не відновлюються з aggTrades |
| Dukascopy FX majors | Bid/Ask quotes; hourly BI5 benchmark / Parquet | 56daily/1344hourly receipt entries звірені;2,887,377received quotes;ZSTD19,196,139B; лише2daily statusOK,53days incomplete | Acquisition583ERROR/3EMPTY,96crossedquotes; raw BI5/decoder/daily variant/product-runtime не independently qualified;10–20+years/rights OPEN; [qualification card](../08-Pivot-20261127/FOREX_BENCHMARK_INTEGRATION.md) |
| FX swaps / conversion / contract | Broker/account-specific | Не надано historical dataset | Intraday pilot може забороняти overnight; багатоденні runs потребують swaps або явного assumed scenario |

Перераховано всі objects.csv:33 850 keys,693 selected standard ZIP,205 923 935 973 B. Monthly плюс daily лише за місяці без monthly. Filename calendars без gaps; це не доказ executions completeness. `summary.json INCOMPLETE` спричинений двома нестандартними ZIP; corrected offline inventory не підмінює цей original receipt. Source hashes, усі суми та exception keys — у verification JSON. Межі дат описують listing, не перший/останній trade.

#### Crypto source contracts

NQ-S01 exact BTCUSDT Spot daily2018-07-21/no-header/ms object independently accepted:
[portable qualification summary](../08-Pivot-20261127/NQ-S01_SOURCE_QUALIFICATION.md).
NQ-02B uses an exact-bound effective source-only quality layer; raw pending literal is
preserved. Other variants/objects/years and market/PIT/rights/resource gates below remain
unqualified. No new download/all-raw retention/production pilot is authorized by this card.


PR04 candidate acquisition: paired official Binance Vision ZIP/CHECKSUM, exact allowlisted HTTPS paths, bounded manual redirects/timeouts/byte limits. Monthly preferred для full completed UTC month; fallback daily лише після archive404, checksum404 окремо перевіряє archive HEAD. Network/429/timeout не доводять absence. Temporary ZIP/checksum проходять existing PR03 profile/parser/publication; coverage залишається unknown. [PR04 receipt](../07-Implementation/piv-02-pr04/README.md) описує effective config, persisted selection/retry/refresh і qualification limits; real market downloads під час delivery не виконано.

PR03 profile `binance-agg-archive-v1`: BTCUSDT/ETHUSDT/SOLUSDT × Spot/USD-M Perpetual, daily `YYYY-MM-DD` або monthly `YYYY-MM`, explicit `header`/`no-header`. Spot supported header — exact `a,p,q,f,l,T,m,M` (8columns), Perpetual — `agg_trade_id,price,quantity,first_trade_id,last_trade_id,transact_time,is_buyer_maker` (7columns). Інші headers/variants reject, не auto-detect. Spot приймає exact lower/title-case bool за existing validator; Perp тільки lowercase. Spot до2025ms/від2025µs, незалежний Perp ms profile; period+timestamps checked, units не вгадуються за digit count. Aggregates не перетворюються на raw executions.

[PR03 receipt/qualification matrix](../07-Implementation/piv-02-pr03/README.md): усі6identities/daily-monthly/time/variant paths перевірено tiny synthetic fixtures. R3 daily report — зовнішнє sample evidence (18Spot no-header,12Perp з/безheader), без raw CSV/ZIP у цьому qualification запуску; його Python3.12/DuckDB1.5.6 не product3.13/1.4.5. Spot short header, monthly variants та real-source content/completeness для всіх6 — qualification pending. CLI expected SHA256 перевіряє локальні bytes, не підтверджує самостійно походження operator-supplied checksum чи rights/full-history coverage. Source integrity не підвищує coverage вище unknown.

Використовувати explicit source-profile schemas із header/no-header variants і timestamp transition. Agg event прив'язаний до transact time; grouped underlying executions не розгортаються на вигадані timestamps. Всі qty належать визначеному venue/feed; qualification не прирівнює raw і agg. Funding event sign/amount, rates interval та cutoff — [execution](BACKTESTING_AND_EXECUTION.md). Rate/time dedup, pagination ascending із inclusive boundaries, overlap+semantic dedup; не hardcode3 payments/day, historical intervals змінювалися. Збереження current fundingInfo не реконструює минулі interval changes.

Mark Price ≠ Index Price ≠ traded price. Порожній associated mark — missing, не zero. Для cashflow потрібна кваліфікована mark reference у цей settlement time або explicit assumed mapping із reference OHLC та warning. Strict точний tick-liquidation режим недоступний за самих1m OHLC. Наявність maker flag не дає bid/ask spread або order queue.

#### Forex BI5 / календар / виконання

##### PR08A local quote contract v1

`liqva.fx` приймає тільки operator-provisioned contained regular file, explicit frozen
`BI5Profile(version=bi5-local-v1, instrument, time_profile, price_scale, compression=lzma-alone)`.
Hourly/day offset profiles не infer із filename; UTC origin aligned до відповідної години/дня.
Scale — decimal exponent, majors5/USDJPY3 у synthetic fixtures, не real-history qualification.
Wire20bytes big-endian unsigned offset/ask/bid + original IEEE754 binary32 size bits.
Ціни integer/Decimal; sizes exact binary32-as-Decimal, не executed volume.

Single LZMA-alone container; raw/XZ/concatenated/trailing/remainder/truncated/corrupt reject.
Streaming max compressed/decompressed/records/batch/decoder-memory/duplicate-index bounds
validated before open. Two bounded passes over one opened handle: SHA256 then decode;
second-pass hash must match. Yielded immutable records provisional until exhausted success;
failure/early close explicitly failed/incomplete. Source hash+ordinal identifies every record,
including quarantined zero-price/crossed/invalid-size/out-of-range/backward-offset records.
Duplicates/equal timestamps retained in source order; no sort/swap/clamp/drop. Duplicate
index has a hard cap; exhaustion fails rather than silently losing detection. Integrity scan
success (including zero-record compressed container) never implies complete market coverage.
Empty bytes/missing/error independent of calendar; coverage always unknown.

`liqva.fx_calendar` uses packaged tzdata2025.2/IANA2025b directly on both OSes,
ignoring system zone lookup; this is a reproducibility pin, not latest-rule qualification.
London/New_York only, naive wall-time conversion rejects nonexistent time and requires
explicit fold0/1 for ambiguity. UTC half-open intervals; NY17:00 is a declared convention.
Only supplied versioned evidence-backed explicit UTC closure intervals are declared_closed;
all other spans unknown. Synthetic weekend/holiday rules never qualify production source
schedule. No inferred recurring holiday/weekend calendar, swap/value-date model or downloader.

Офіційний daily layout: zero-based month; LZMA-compressed20-byte big-endian records `offset_ms,ask_int,bid_int,ask_size_f32,bid_size_f32`. Legacy hourly має відлік від години, daily — від UTC дня. Decoder повинен мати explicit timebase/compression profile та header/decompressed-size/record-remainder checks; не довіряти назві alone. Ціновий scaling для перелічених majors очікується100000, для USDJPY1000, але підтверджується instrument metadata + known reference prices. Compression raw/container variants кваліфікуються фактичним benchmark; непідтриманий variant відхиляється. Quote sizes не централізований Forex trade volume.

Зберігати bid≤ask, invalid/crossed quote quarantine, duplicate source records, незвичні staleness і gap spans. Weekend/holiday closures визначає source/broker calendar із версією; HTTP404 не є самостійним доказом закритого ринку. UTC storage; London/New York sessions та rollover мають IANA timezone/DST policy. NY17:00 як broker/session convention не є універсальною властивістю всіх source candles. DST transitions, short holidays, triple-swap/value dates і point scaling входять у qualification.

Long entry ask / exit bid; Short entry bid / exit ask. Slippage/commission додаткові, spread уже в ціні. Conversion у account currency — causal, side-aware FX cross rate; відсутній conversion path блокує run. Bid/ask sizes дозволяють лише заявлену quote-size approximation, не queue reconstruction. PO Forex benchmark інтегрується без повтору audit: нові hashes/format/coverage/metrics → source qualification card → OD-02 і PIV-10 gate.

#### Rights / costs

Binance Vision dataset terms v1.0 (26.08.2026) описують CC BY-NC-SA4.0 та персональний non-production historical backtesting; це **не MIT ліцензія market data**, не дозвіл live execution/distribution. Зберігати source/channel/date/terms hash і attribution у exports. Тлумачення нового або іншого використання потребує окремого rights review; local deployment не створює прав.

Dukascopy free web export і офіційний S3 Requester Pays — різні канали. Website terms містять обмеження automated access/database reuse; не вважати наявність downloader на GitHub дозволом. Потрібне channel-specific confirmation дозволеного автоматизованого локального використання. Bulk S3 потребує AWS requests/egress budget і погодження PO до платних запитів; числову ціну не вигадувати. Нічого платного або credentialed тут не запускалося. Локальні lawful samples і synthetic CI можуть використовуватися для parser/engine qualification незалежно від online gate.

Public Binance archive access не має заявленої тут плати за bytes; реальні витрати — диск, трафік ISP, backup і час. На початковому етапі не купувати data/сервіси. Full ZIP/instrument coverage, багаторічний performance, monthly compression, історичні specs і FX rights/costs залишаються named gates у [Open decisions](../02-Decisions/OPEN_DECISIONS.md).

Forex bulk cost estimate після benchmark: downloaded GB × чинна regional/tier data-transfer ставка + GET/LIST request counts × чинна ставка requests + застосовні taxes/ISP/local storage. Hourly та daily layout мають різну кількість запитів. [AWS Requester Pays](https://docs.aws.amazon.com/AmazonS3/latest/userguide/RequesterPaysBuckets.html) покладає request/download charges на authenticated requester, storage — на owner. Ставки/регіон/byte counts фіксуються перед дозволом за [official pricing](https://aws.amazon.com/s3/pricing/); без обсягу Forex та вибраного каналу числовий total не встановлено. Цей аудит не створював AWS account/task і не приймав paid charges.

#### Forex benchmark integration — 27.11.2026

Новий [FX qualification card](../08-Pivot-20261127/FOREX_BENCHMARK_INTEGRATION.md) містить independent JSON/CSV value reconciliation, observed error/quality/storage metrics, FX-Q1…Q5 research checkpoints та retention-aware disk scenarios. OD-02 лише частково закритий: sample conversion evidence не означає production ingestion або coverage PASS. Online route OD-03 лишається gated; market network diagnostics/full backfill у цій інтеграції не запускалися. Hourly receipt не доводить daily BI5 format.


##### PR08B1 local object persistence

PR08A accepted+merged PR #22 (independent PASSe0c74c9). Operator-provisioned local objects only, expected SHA256 verified before decode and before commit; no network/sample search. `fx_store` retains every decoder record and separate raw/profile/semantic hashes, source empty state and unknown coverage/calendar. Replacement/overlap rejected, even byte-different container with same facts; no correction/dedup engine. [Storage contract](DATA_MODEL.md#pr08b1-immutable-local-fx-store-v1). Real source scaling/format/channel/rights/cost/coverage and FX-Q4/05 not qualified by synthetic storage. No new online authority.
