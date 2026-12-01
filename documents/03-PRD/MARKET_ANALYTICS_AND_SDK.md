#### Market analytics & shared Python SDK

01.12.2026 · PR07A додає public `liqva.sdk` reader v1 у чинний Python package; candidate до independent focused R2 review. Нижчі Strategy/ResearchContext/features contracts лишаються target design. Legacy exact formulas збережені, trading-methodology plugins Pending R4.

#### PR07A — реалізований reader ABI v1

`open_reader(native_root, store=existing_store)` резервує existing `Store.heavy` nonblocking і crypto-v2 writer lock під уже owned app. Offline альтернатива `open_reader(native_root, owner_root=separate_owner_root)` бере existing OS owner, потім crypto writer lock; другий process-local lock/Store не створюється. Existing marked native root/metadata/writer.lock обов'язкові. App lifecycle утримує Store до виходу reader context; reader не запускає HTTP/worker і не володіє shutdown усього app.

У context: `reader.dataset_ref(pin_id=existing_pin)` або explicit `series_id=..., revision_id=...`; active/latest resolver відсутній. Frozen `DatasetRef` містить instrument/series/revision/manifest SHA256, immutable canonical `identity_json` із actual profile/spec versions, `provenance_json` із native writer/schema/source/observed_at/quality provenance та optional pin ID. Missing calendar/available_at evidence позначені `missing`, historical spec evidence `unqualified`, native quality не має вигаданої version. Профільні defaults в identity не є historical specification evidence. Label завжди `latest-final-not-point-in-time`.

`stream = reader.iter_batches(ref, TimeRange(start_us,end_us), columns, batch_rows=...)` — один synchronous stream на context. Час UTC µs, `[1970-01-01,2100-01-01)`, upper endpoint лише range end. Allowlist columns — actual native `crypto-agg-zstd-v1` schema: IDs/price/qty повертаються Decimal, timestamp/ordinal — int, maker — bool, source hash/original precision — str; float/DataFrame не використовуються. Tuple batches/rows immutable; columns зберігають requested order. Порядок facts `(trade_time_us,source_event_id)` однаковий для batch sizes1/2/4096. Для JSON consumer серіалізує exact numbers strings, як у [offline synthetic example](../../scripts/sdk_example.py).

`stream.summary` після selected validation містить requested range, observed/unobserved UTC days, actual partition coverage/reasons у canonical `quality_json`; coverage лишається `unknown`, unobserved ≠ zero. `integrity_scope=selected-artifacts-only`: whole pin/history integrity не заявлена. `stream.status`: pending → streaming → complete лише після exhaustion; exception → failed; ранній context exit/close → incomplete. Complete означає завершення скану, не complete market coverage. Після виданих batches помилка не перетворюється на successful range; consumer зобов'язаний перевірити exhaustion/status перед publication.

Resource policy: batch_rows1…4096; delivered batch canonical string representation ≤4MiB, selected physical artifact ≤2GiB; DuckDB128MiB/one thread/no disk spill. Native memory setting не є hard RSS limit процесу. Python утримує лише поточний/transient next batch, verification chunk4096 rows та bounded manifest/day metadata; consumer відповідає за власні retained batches. Total history rows не обмежені штучним eager row cap; кожний day query/verification має вміститися у native envelope або явно fail. Whole selected daily artifacts hash/schema/codec/semantic-verify перед першою batch; tiny intra-day range тому читає цілий selected day для integrity, але не інші Parquet days. Fact scan проектує requested columns і range; ordering keys читаються native для sort. Full manifest/declared origin metadata перевіряються, physical origin manifests — для selected shared refs. Missing/corrupt/unsafe/cross-series refs не мають fallback.

Context exit/cancel/error закриває iterator/native connection під Control lifetime lock до release crypto lock/heavy/offline owner. Немає persistent cache, pin creation, file copy чи publication у reader. [Receipt/перевірки/обмеження](../07-Implementation/PIV-04-PR07A.md). PR07B bars/features, PR08 FX/calendar та public Strategy/EventStudy implementations не реалізовані.

#### Мінімальний публічний ABI

`DatasetRef` = immutable instrument/series/snapshot + coverage/quality/spec/calendar versions. `ResearchContext` дає bounded `iter_batches(ref,range,columns)`, completed `bars(ref,timeframe,basis,as_of)`, causal feature lookup, deterministic clock/seed, cancellation та output sink. Source paths/SQL не приходять із браузера. Стратегія декларує signal refs і execution instrument окремо.

`StrategySpec` = ID/version/code hash, parameter schema і canonical params hash, required feeds/features/timeframes, warmup/time semantics, account/execution profile requirements. Інтерфейс `initialize(context)`, `on_event(event,context)` → `OrderIntent[]`; contexts не дають майбутні записи. Intent містить instrument, side/type/qty, decision_at, earliest_execution_at, price/stop constraints та source feature references. Concrete engine classes не проникають у strategy ABI. `EventStudySpec` повертає Event records, не orders: event_time, available_at, condition/version, input refs, eligibility/reason. Forward outcome calculator відокремлений від detector.

`FeatureResult` = value exact/typed, event_time, available_at, input_refs, parameters/version, quality/reasons, confirmation lag. Ineligible — null із reason, не false/0. Trading hypotheses не є доведеними закономірностями. Назви SDK conceptual: API compatibility оформлюється PIV-04 golden contracts, а не генерацією skeleton усіх plugins.

#### Базові формули та інваріанти

Crypto: агресивний buy при buyer_is_maker=false; B=Σqty_buy, S=Σqty_sell, V=B+S, Δ=B−S, Δ%=100Δ/V при V>0, інакше null. |Δ|≤V. Quote notional=Σ(price×qty), не price×total_qty. Agg count — кількість source messages, raw count — executions лише за відповідного feed. OHLC за deterministic ordered eligible executions, `[start,end)`. Covered empty bar: V=Δ=0, OHLC null; unknown/excluded — metrics null.

CVD — сума eligible Δ від explicit anchor усередині segment. Gap/mask/reset створює новий segment, не лінію через пропуск. Anchor/TF/quality profile входять у identity. Paired comparison перераховує під union mask, не змінює standalone. Не віднімати абсолютні Spot/Perp CVD як універсальний spread і не переносити price одного ринку у виконання іншого.

Вищі TF агрегуються лише з completed eligible children; missing child робить feature unavailable. FX має bid/ask/mid price basis; mid OHLC не execution price. Quote activity не називати V/Delta/CVD. Window policies мають явний calendar/wall-clock/trading-bar basis; unknown slots не стискаються.

Selective Footprint: price grid h>0, origin/version, bin=floor((p−origin)/h), ΣbinB/S=totalB/S; agg resolution за source transact timestamp. VP: executed volume by price на `[start,end)`; POC=max binV, ties lowest bin. Value Area fraction α∈(0,1], expand contiguous from POC by larger adjacent V, ties lower, until target reached. VAL=lower edge, VAH=upper edge; empty V→null. Algorithm/grid/α/tie rules зберігаються, не є універсальним стандартом платформ. Ці contracts збережені для post-MVP qualification.

#### Каталог концепцій

| Концепція | Inputs / параметри | Causality / статус |
|---|---|---|
| Swing high/low, HH/HL/LH/LL | OHLC basis, left/right, strict/tie, structural/local filter | Confirmed лише після right bars; configurable research baseline, не PO methodology |
| BOS / SMS / market structure | Confirmed swings, wick/close break, tolerance, invalidation | `known_at` після confirmation; R4 definitions pending |
| Premium/Discount / OTE | Causally selected range, anchors, retracement bounds | Не вибирати future range ex-post для signal; R4 pending |
| FVG | 3 completed bars, wick/body, min size, mitigation policy | Available після третього close; формалізація configurable |
| Liquidity sweep | Prior level provenance, breach/reclaim, time/tolerance | Sweep confirmation після reclaim, не на минулому anchor |
| Sessions | Instrument calendar, IANA zone, boundaries/holidays | DST version і partial session rules pinned |
| Volume Profile / POC / VAH / VAL | Trades, grid, range, α/ties | Developing profile as-of, no future trades; post-MVP |
| Delta / CVD | Aggressor trades, eligibility, anchor/units | Existing exact reuse, gaps split; не FX quotes |
| Absorption / imbalance | Price-time aggressive volume, price response, optional BBO/depth | Trade-only observable proxy окремо від hidden liquidity/queue claims; R4 pending |
| Volatility / quantitative features | Returns/ATR/range estimator, lookback, ddof | Only past eligible windows, estimator/version explicit |
| MTF / cross-market | Completed bars/features різних refs | Backward as-of join by available_at, max_age і shared eligibility; no nearest/future join |
| E1 volume anomaly | Previous N contiguous volumes, median, k/F | Optional plugin: current bar не baseline, median0 unavailable; більше не default MVP feature |

Питання PO для R4: що є structural/local swing; BOS wick чи close; SMS vs BOS; правила range anchors/OTE/FVG mitigation; sweep/reclaim timeout; що саме підтверджує absorption; сесії/ризик/вхід-вихід конкретної стратегії. Це питання методології plugins, **не блокери data/SDK contracts**. Не прошити одну торгову школу у core.

#### Тести

Independent hand fixtures, conservation, alignment/edges, gap/empty/zero, exact precision, cross-instrument IDs. Prefix-invariance на кожному cutoff; future suffix perturbation не змінює вже available results. MTF barsavailable at close, swing known_at lag, cross-market max_age, batch-boundary carry state. Replay через інші batch sizes дає semantic identical output. Порівнювати implementations лише за однакових profile/grid/quality/cost versions; numerical regression не доводить edge.
