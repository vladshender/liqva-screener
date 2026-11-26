#### Data Model v1 — 25.11.2026

Статус: technical decision у межах делегованого дизайну. Це схема для реалізації, не створена БД. Джерело математичних правил — `../03-PRD/INDICATOR_SPECIFICATIONS_PROPOSED.md`; новий PO record має пріоритет над старими Proposed/approval gates. BTCUSDT означає BTC/USDT, не USD. Inverse contracts не підтримуються.

#### Ідентичність

Revision scope v1: `dataset_revision_id` (API `revision_id`) — незмінний **series snapshot manifest по всіх імпортованих датах**, не одна date partition. Manifest maps UTC date → partition_revision_id + explicit committed file hashes. Import replacement однієї дати створює нову partition revision і новий series snapshot, успадковуючи незмінені date partitions без копіювання. Readers pin snapshot; across-date CVD/E1 prefix шукається тільки у його date map, відсутня дата = unknown. `partition_revision_id` у trade rows є creation provenance файла; його не порівнювати з query snapshot ID, який може посилатися на успадкований файл. Bars/derived datasets/config masks мають snapshot ID, що використовувався для обчислення; cache/pagination/journal pin саме snapshot. Старе загальне слово revision у partition path нижче означає partition_revision_id.

`instrument_id`: UUID; venue=binance, market=spot|usd_m_perpetual, symbol=BTCUSDT, base=BTC, quote=USDT, contract_kind=spot|linear. Metadata snapshot містить observed_at_us, tick_size, step_size, price/qty scales, payload hash. Зміна precision/metadata створює нову version; дата завантаження exchangeInfo не доводить historical tickSize. Якщо historical metadata немає, precision з CSV допустима для сум, а bin_ticks потребує явного versioned research-grid з позначкою assumed_grid; не видавати його за historical exchange rule.

`series_id`: opaque UUID для (instrument, feed_kind=raw|agg, source_profile, source_time_semantics=trade_time, normalizer_version, metadata_version). `source_profile` розділяє `vision_archive`, `live_session` та `synthetic_fixture`. WS і REST можуть наповнювати одну live series лише за підтвердженої сумісності профілю, точності T та ID/payload. Додавання дати з тим самим metadata/normalizer profile зберігає series. `dataset_revision_id` фіксує конкретний незмінний snapshot, source hashes, exclusions і coverage. Дані двох ринків і двох feeds фізично ізольовані partition keys; query без series_id заборонено.

#### Raw source envelope

ZIP/CSV/WS capture зберігаються незмінними. Для archive: source_file_id UUID, provider URL (без секретів), relative managed path, SHA256, byte size, CSV schema id, market/feed, date, checksum evidence, ingestion attempt і timestamp. Не зберігати мільйони повторених provenance JSON у кожному рядку. ZIP member перевіряти як дані: CSV stream, заборонити extraction поза staging, абсолютні/`..` members, symlinks, надмірну decompressed size/ratio. A: один daily ZIP з одним regular CSV member. Ліміти 2 GiB ZIP, 20 GiB actual decompressed bytes, ratio 200, 64 KiB на рядок, плюс disk admission. Потокове читання без extraction, actual bytes і CRC до EOF; reject absolute/nested/link/reparse/ADS/encrypted members. Read-only open; перевірити final handle path, containment та hash саме відкритого файла, зміна SHA-256 → source_changed.

B WS envelope: source identity, received_wall_us, received_monotonic_ns, socket_session_id, raw JSON bytes + file offset, exchange E і T окремо. E не є часом агрегації. Receive-clock latency — estimate із clock uncertainty; не one-way guarantee.

#### Canonical normalized trades — Parquet schema

| Поле | Тип storage | Обов'язковість / правило |
|---|---|---|
| series_id, partition_revision_id, source_file_id | UTF8 UUID | Обов'язкові; immutable file creation provenance, не query snapshot identity |
| source_event_id | DECIMAL(38,0) | Nonnegative numeric ID; API decimal string; не lexical sorting |
| trade_time_us | INT64 | Unix µs UTC; ms множиться на 1000 точно; ніколи не визначати precision за кількістю цифр без schema |
| original_timestamp, original_precision | INT64, enum ms/us | Збереження вихідного значення; schema_version задає інтерпретацію |
| exchange_event_us, received_wall_us | INT64 nullable | Archive зазвичай null, не штучний zero |
| price | DECIMAL(38,8) | >0, finite, не округлювати при cast |
| qty_base | DECIMAL(38,8) | >0, BTC; точна scale≤8, overflow/remainder → reject |
| buyer_is_maker | BOOL | true→Sell aggressor, false→Buy; unknown → reject |
| first_trade_id,last_trade_id | DECIMAL(38,0) nullable | Тільки agg, f≤l; це не доказ contiguous executions |
| record_ordinal | INT64 | Позиція в джерелі для audit, не trade order |

Price/qty storage scale 8. Plain ASCII decimal без exponent/NaN; зайві значущі дробові цифри reject, кінцеві нулі можна прибрати без зміни числа перед cast. Numeric precision 38 дає 30 integer digits. При p*q quote DECIMAL(38,16) дає 22 integer digits: множити Python Decimal context precision=100 з traps на Inexact/Rounded для exact операцій, перевірити точне представлення до запису. Суми так само перевіряти на overflow. DuckDB multiplication/AVG/division не повинні неявно змінити precision: Delta%/ratio рахувати окремим Python Decimal context100 без Inexact/Rounded traps, fixed result scale=12 з ROUND_HALF_EVEN лише для response. E1 порівнює раціональні чисельники: для парного N median=(a+b)/2, перевіряти 2*V≥k*(a+b), із exact decimal k; жодного float division. Будь-який out-of-domain запис → quarantine і failed import; не silent coercion/NaN/float.

Dedup key `(series_id,source_event_id)`. Same key+same semantic payload (T,p,q,m,f/l для agg) → no-op. Same key+different payload → conflict, import не публікується. Different source_file_id не робить повтор новою угодою. Duplicate identity в активному revision визначається по всьому manifest, а не лише в chunk. Для A один import job створює повний date partition; overlapping imports звіряються з already-committed source identity/hash або формують replacement revision, без append double count.

Порядок для open/close і replay `(trade_time_us, source_event_id)` numeric. Timestamp ties дозволені. Кожен T у declared UTC date. Сортування й dedup staging через bounded disk-backed DuckDB під spill quota, без Python set на день. Для cross-date ID conflicts відбирати committed partitions за exact min/max ID та звіряти intersection. Replacement дня також звіряє active partition: той самий ID з іншим payload або регрес verified coverage → reject звичайного імпорту до окремо верифікованої корекції. ID gap лише anomaly flag; не прирівнювати до missing execution, особливо Perpetual raw.

#### Аналітичні partition та derived records

`data/normalized/{series_id}/{UTC-date}/{revision_id}/part-N.parquet`, sorted trade_time/id, target row-group 100k (benchmark-adjustable). Немає partition на кожен price/хвилину. SQLite зберігає активні commits і manifest; DuckDB читає explicit committed file list, не glob staging. Read queries мають bounded worker slots і memory/spill config.

`Bar`: series_id, dataset_revision_id, tf_seconds∈{60,300,900}, start_us inclusive,end_us exclusive; price OHLC decimal nullable, buy_base,sell_base,volume_base,delta_base decimal(38,8), quote_volume decimal(38,16); execution_count nullable raw-only, aggregate_event_count nullable agg-only; quality і segment_id. Для raw message_count=execution_count на цій схемі, для agg не підставляти execution_count=f/l range. Delta%=100*delta/volume, null reason zero_volume. QuoteVolume = Σ exact p×q; `quote_qty` лишається provenance/reconciliation. У 5m/15m open/close з першого/останнього nonempty child, high/low з non-null children; усі covered-empty → OHLC null, sums/counts 0. Any unknown/excluded child → OHLC/sums/counts null; excluded має пріоритет, diagnostics зберігає обидві причини.

`Cluster`: Bar identity + bin_ticks positive integer + grid_version, lower_price,upper_price exclusive, Buy/Sell/V/Delta. Tick grid origin=0, h=bin_ticks*tick_size. Exact integer-grid floor, не float; price на upper boundary → next row. A таблиця повертає occupied bins у тому самому exact interval, із його totals. Bar-summary equality перевіряється тільки для ідентичних half-open windows і coverage. UI отримує максимум 2000 bins; перевищення просить збільшити h, не мовчазний top-N.

`Profile` (future optional): series/revision + [from,to),grid,h,alpha,algorithm_version, row totals; POC tie→lowest row, contiguous one-neighbor VA expansion with lower tie; VAL lower boundary, VAH upper exclusive boundary; metadata completeness обов'язкова. OHLCV не джерело executed VP.

`CVD`: Bar identity, cvd_base, segment_id, anchor_us, partial_start. Reset UTC midnight/session/manual; перший valid bar після gap/excluded починає новий segment. Null bar не вносить 0 і не з'єднує сегменти. За midnight reset first value=first Delta, not zero. UI range не reset anchor: API обчислює prefix від segment anchor, навіть якщо viewport починається пізніше. Anchor без передісторії → перша eligible послідовність `partial_start=true`, CVD від локального початку. Explicit gap створює новий segment_id і reset reason; covered zero успадковує CVD, OHLC null. Manual anchor UTC вирівняний під TF, ≤from_us, prefix ≤31 день; session reset належить B. Segment ID залежить від revision/config/mask та segment start, незалежно від pagination.

`E1`: logical key(series,TF,bar_start,config_hash,mask_version); immutable occurrence додає dataset_revision, current_volume, median_prev_N, threshold, ratio nullable, floor, availability_us, status=active|retracted; N60/k2/F0 configurable baseline. Усі N consecutive completed valid bars; ≥ обидві умови; zero median→unavailable. Revision може retract. Config hash включає zero-baseline policy, mask, equality comparator. Event time = [start,end); historical theoretical available_at_us=end_us для replay, observed_at_us = фактичний імпорт/підтвердження. У B available_at_us ≥ end_us і фактичного finalization/arrival залежних inputs; corrections мають власний час публікації.

#### Quality — ортогональні поля

| Axis | Values | Наслідок |
|---|---|---|
| coverage | complete,recovered,unknown,excluded | Complete означає named validation criterion, не абсолютну істину |
| lifecycle | provisional,final,revised | Після correction новий revision, старий immutable |
| integrity | ok,conflict,malformed | Conflict/malformed блокують publication залежного revision |
| baseline | ready,insufficient,zero_baseline,gap_dependency | Не готовий → E1 null, не false |
| freshness (B only) | fresh,stale,disconnected,recovering | Не змішувати inactive market із доведеним gap |

`QualityInterval`: series/revision,start_us,end_us,reason,provenance,validation_method,notes. A coverage бере локальний qualification manifest з source SHA-256, schema, ринком/feed/датою, UTC spans, method та masks; synthetic fixtures мають coverage oracle. CSV parse, ZIP CRC/хеш і ID continuity самі не підтверджують повноту. Без qualified span coverage=unknown навіть за наявності trades. Covered zero лише всередині verified span. 15–17.11 використовують підтверджені spans конкретного feed. Код DEV-03 починає з 17.11 raw control (обидва ринки) і tiny fixture; canonical record має source_sha256, schema_id, mode, market/feed/date, complete_spans[], excluded_spans[], validation_method, evidence_ref. Outside declared spans unknown. Archive CRC/checksum перевіряються окремо. Маніфест не створюється клієнтським import request. Perpetual 16.11.2026 `[14:50,15:13)` UTC excluded. Spot mask застосовується лише в paired query; standalone Spot не змінюється. Батьківський TF і його baseline invalid, якщо зачіпає хоч частину excluded/unknown. Час не стискається. Підтверджене no-trade coverage може мати V=0; unknown не заповнюється zero/forward fill.

#### SQLite control schema

DEV-04 уточнення реалізації (26.11.2026): migration v1 матеріалізує `series`, `import_jobs`, `dataset_revisions`. Immutable canonical JSON у `dataset_revisions` містить повну map date→partition, hashes файлів, qualification і provenance джерела; SHA256 покриває саме цей JSON. Це authoritative представлення запланованих нижче `partition_revisions`/`snapshot_partitions`/`revision_files`. Окремі relational projections відкладаються до конкретної потреби query/retention; per-event SQLite ledger немає. Active pointer і succeeded job записуються в одній FULL SQLite transaction. Research originals ніколи не є cleanup targets.

Migration-versioned SQLite; WAL, foreign_keys ON, busy_timeout=5000, один writer. UUID primary IDs. Таблиці: instruments/metadata_versions, series, source_files, import_jobs, dataset_revisions, revision_files, quality_intervals, indicator_configs, zones, observations, observation_snapshots, audit_events; B додає sessions/checkpoints/recovery_attempts. Dates INT64 epoch_us; money/price/config numeric decimal strings у canonical JSON, не SQLite REAL.

Додаткові таблиці `partition_revisions` та `snapshot_partitions(dataset_revision_id,date,partition_revision_id)` задають згадану series-snapshot map. Unique(snapshot,date). Revision_files належать partition_revision; dataset_revisions зберігає canonical map/hash і active pointer одного series. Snapshot зі старими part files лишається відтворюваним; retention обчислює reference closure по snapshot→parts→files.

`ImportJob`: queued/running/validating/committing/succeeded/failed/cancelled/interrupted; progress rows, heartbeat, error code, staging path known server-side. Enqueue резерває Idempotency-Key + canonical body hash і створює job в одній SQLite transaction після capacity check; restart/retry same key повертає цей job. Інший body з тим самим ключем →409. Запуск повторної спроби failed/interrupted job потребує нового explicit request key; same content/hash дедупиться окремо. Після committing cancellation не скасовує active snapshot. Restart running job→interrupted, staging перевіряється/відновлюється з chunk manifest або повторюється job; old active revision untouched. Cancel обслуговується між batches; вже committed job не rollback.

`Zone`: instrument/series, lower≤upper, created_at/known_at, method=manual_retrospective|manual_prospective; retrospective не causal, simulated prospective посилається на immutable preregistration/cutoff. Tick grid validation посилається на grid_version. `Observation`: interval, series IDs, dataset revisions, rule config hashes, conclusion=confirms|contradicts|uncertain, note plaintext≤10000; immutable evidence snapshot JSON + checksum. Edit note creates version, не змінює минулі цифри. Gap/conflict зі snapshot зберігається навіть після recovery. Не використовувати journal data для outcome-based оптимізації правил без окремого research protocol.

#### Atomic commit, retention і відтворюваність

1. Job stream-reads validated source; batches→own staging dir. Не копіювати originals для кожної спроби.
2. Validate row counts/sums/schema/dedup/coverage; write manifest hashes, flush/fsync files; close writers.
3. Rename staging у new immutable revision directory на тому самому volume; Windows handles мають бути закриті. SQLite WAL synchronous=FULL; одна transaction пише linkage, pointer, final result for existing idempotency reservation та succeeded job. Retry post-commit знаходить той самий job. Fault injection включає Windows rename failure, process kill та missing file; process kill не доводить power-loss durability.
4. Crash до pointer commit залишає orphan, не visible data. Crash після commit: referenced files must validate on startup, failure→unavailable, не fallback silently. Orphan cleanup лише own staging/revision path з resolved containment; raw originals не видаляються.

Cache key включає series/revision/TF/range/config/mask/grid/algorithm version; revision без hash не cache hit. Pairs pins дві revisions/configs; union mask invalidates slot if either input unknown/excluded; explicit Perp mask поширюється на Spot лише тут. Paired CVD/E1 recompute до viewport; standalone не змінюється. B initial 2s operational delay лише за healthy reconciled coverage. Late event/coverage correction → new revision, affected TF slots, CVD від earliest changed boundary до next unchanged reset, E1 affected slots і наступні N baselines, dependent bins/profile. SSE emits revision_invalidated; UI refetches rather than patching stale values by guessing.

A retention: без auto-delete raw research originals; managed imported normalized data explicit delete only after journal pin check. Initial app-owned workspace cap=20GiB з warning 80%, stop new writes 95%/disk free<2GiB; фактичні native raw CSV transient extra потребують preflight job estimate. B rolling normalized/session WAL target7 days; journal snapshots independent pinned, raw capture retention set per rights policy, no launch until rights and recovery gates. Не видаляти залежний revision під активним query/observation без explicit export policy.

Reproducibility manifest: source sha256+schema/normalizer version; metadata/grid version; exact numeric/time rules; mask; rule config; app/git version; output hashes; timezone UTC. ZIP CRC+provided checksum доводять відповідність наданим байтам, не абсолютну автентичність. Semantic hash використовує canonical sorted records/exact values; generated UUID/times та фізичні Parquet hashes окремі provenance. Restore bundle містить SQLite online backup, all referenced committed files/config/snapshots і manifest. Restore у новий порожній root, hashes+schema validation, потім explicit activation; без overwrite working store.

#### Архівні adapter profiles

DEV-03 уточнення за bounded read існуючого Spot raw 17.11: `vision_archive` Spot має exact literals `True`/`False` у flags (у fixture `true`/`false`). Для цього конкретного профілю adapter приймає обидві названі пари, без casefold/truthiness; Perp і synthetic лишаються strict lowercase. Це уточнює попередню загальну фразу «тільки literal true/false». SHA/row-range evidence: `../07-Implementation/dev-03-real-parser.json`. Raw originals не змінюються.

| Profile | Column order | T |
|---|---|---|
| Spot raw, headerless | id, price, qty, quoteQty, time, isBuyerMaker, isBestMatch | µs |
| Spot agg, headerless | a, p, q, f, l, T, m, M | µs |
| USD-M raw | id,price,qty,quote_qty,time,is_buyer_maker | ms |
| USD-M agg | agg_trade_id,price,quantity,first_trade_id,last_trade_id,transact_time,is_buyer_maker | ms |

A v1 Spot підтримує post-2025 µs schema. Невідомий header/layout → reject; date/market/feed прив'язані до registry, а filename є підказкою. CSV flags тільки literal true/false шаблону. Perp @aggTrade використовує q; nq optional provenance; st, коли присутнє, має позначати USD-M. T кладе весь aggregate в один bar; E і receive clocks окремі. Підтриманий UTC calendar range: 2025-01-01 inclusive до 2100-01-01 exclusive; верхня межа доступна як to_us. Перевіряти після parsing і до Python/JS conversions.

#### M1 review — збереження facts, missing mask та numeric domain

Same-date replacement перед publication виконує disk-backed semantic anti-join для кожного старого verified complete interval. Кожен попередній source_event_id/time/price/qty/side/first-last ID мусить бути присутній; provenance та record ordinal не є semantic equality. Втрата → failed facts_regression. Coverage regression та same/cross-date payload conflicts перевіряються незалежно; pointer/job commit atomic, pinned files незмінні. Correction/deletion workflow не додається.

Відома Perpetual mask накладається й на missing date query placeholders усіх TF; excluded пріоритетний, diagnostics зберігає unknown та excluded одночасно. Метрики/CVD null, paired union переносить mask на Spot; standalone Spot незалежний.

CVD output — signed DECIMAL(38,8), 30 integer digits; exact context100 не змінює цю межу. Перед publication перевіряються trades/products і materialized bar sums для всіх TF. Cumulative values залежать від query anchor та shared mask й перевіряються під час read, включно з prefix перед viewport. Overflow → typed numeric_out_of_domain (HTTP422) усього запиту, без підміни quality або partial data. Pair рахує CVD тільки після union mask; current /pairs anchor UTC-day, standalone service також підтримує bounded manual anchor. Import із валідними окремими bars може успішно публікуватись, навіть якщо певний cumulative read поза доменом.
