#### Market analytics & shared Python SDK

#### PR09A — pure crypto Event Study v1

`domain.event_study.study(bar_batches, feature_results, protocol)` — bounded synchronous
label stage. Ілюстративний confirmed swing adapter використовує existing `FeatureResult`/
`iter_swings`, без нового Strategy ABI або PO trading methodology. Результат повертається
лише після успішного exhaustion обох streams; caller володіє/закриває inputs.
Database/worker/publication/UI не входять у цей контракт.

Frozen `StudyProtocol`: exact `FeatureSeriesRef` (dataset/revision/manifest/provenance,
TF/lag/config/quality і swing spec), UTCµs `[start,end)`, basis `completed-close`, sorted
unique positive wall-clock horizons, inclusive `max_delay_us`, fixed sorted unique control
availability anchors та `allow`/`reject` overlap policy. Native unknown залишається unavailable;
offline example використовує лише явно declared synthetic evidence. Historical PIT/source
coverage цим не qualified. Input ref mismatch/order/limits завершують увесь call помилкою.

Лише confirmed Decimal swing values стають events; False/unavailable features — detector
diagnostics. Event time — pivot; availability — confirmation з bar lag. Controls зафіксовані
у protocol до labels. Кожна cohort незалежно впорядковує anchors за `(available_at,event_time)`;
duplicate event keys reject. Non-overlap rejection використовує наперед задані half-open
windows `[available_at, available_at+max(horizons)+2*max_delay)`; touching windows проходять.
Rejected anchors лишаються в results/counts кожного horizon. Reservation не залежить від
future outcomes і не скорочується після censoring.

Start — перша scheduled completed-close availability >= anchor; end — перша >=
**actual start availability+horizon**, кожний delay <= max_delay. Усі intermediate slots
мають існувати й бути complete з nonempty OHLC. Unknown/excluded/empty одразу censor;
пізніша eligible ціна їх не обходить. Missing first scheduled slot = missing_prefix;
наступний missing slot = gap. Endpoint на range end, unconfirmed bar, pivot price та
forward fill заборонені. Unavailable start/end/delay/out-of-range horizon має explicit reason
і null return; valid zero return лишається eligible. Endpoint payload зберігає exact close
та bar/availability times. Out-of-range feature availabilities validated, але не selected;
warmup може передувати study range. Успішний exhaustion без events дає empty event cohort.

`P_end/P_start-1`: positive DECIMAL(38,8) prices (representation ≤38digits, scale≤8), local
Decimal context100 HALF_EVEN; ratio/mean quantized scale12 HALF_EVEN незалежно від ambient
Decimal settings. Mean — за stored rounded eligible returns, explicit denominator для кожної
cohort/horizon; немає eligible values => null. Significance/median/bootstrap/random/matched
controls/trade/PnL claims відсутні. Output order `(cohort,event availability,event time,horizon)`;
stable protocol/algorithm/input-ref/full-result identities не включають batch boundaries
або runtime metadata. Event input refs збережені, спільну series задає protocol.

Hard bounds: 8 horizons, 256 total event/control anchors, 128 pending horizon labels,
2048 results, tuple batches≤4096rows, ≤100000batches/observations/feature diagnostics на call.
Streams утримують одну current batch, один feature lookahead і bounded pending/results;
limits fail closed без partial success. Це невеликі research limits, не production resource
qualification. PR09B persistence/history та PR10 UI потребують окремих launches;
PIV-04 In Progress, native eligibility/FX bases/Inspector/source/rights/resources gates open.

##### STUDY-SCALE-01A · внутрішній streaming-контракт

`study_stream(bar_batches, feature_results, protocol, on_outcome=...)` синхронно передає
ті самі typed outcomes через callback і повертає `tuple[Summary, ...]` після успішного
вичерпання обох входів та всіх callback-викликів. Caller володіє входами й ресурсами.
Помилка читання, валідації, ліміту або скасування через виняток із входу чи callback
перериває виклик. Caller має відкинути весь попередній provisional output.

Порядок видачі детермінований і однаковий для різних batch boundaries. На кожному барі
спочатку додаються доступні anchors за availability, з events перед controls за рівного
часу та зі зростанням event time серед events. Негайні відмови видаються під час додавання
anchor за зростанням horizon. Далі активні labels розв'язуються в порядку додавання.
Після вичерпання bars ядро дочитує features і цензурує решту labels у тому ж порядку.
Цей порядок може відрізнятися від канонічного сортування v1.

Для кожної пари cohort/horizon зберігаються лічильники причин і одна точна сума
округлених scale12 returns. Decimal100 вміщує навіть суму всіх максимальних за
допустимими цінами returns. Mean ділить цю суму лише на eligible count, округлює
HALF_EVEN до scale12 і дає null за порожнього знаменника. Порядок підсумків
залишається `event`, потім `control`, із горизонтом за зростанням.

На виклик допускаються до 1024 anchors і до 4096 outcomes. Зберігаються межі
8 horizons, 256 fixed controls, 128 активних pending labels, 4096 rows/batch та
окремо 100 000 batches, bars і feature records. Ядро тримає один поточний batch,
один lookahead anchor, bounded pending state і до 16 summary cells. Виданий outcome
ядро не зберігає. Стан детектора й буфери sink належать відповідним callers.

Чинний `study(...)` збирає outcomes того самого ядра у своєму envelope і повертає
канонічний v1 payload із чинними identities. Streaming API не має persisted формату
чи result ID. Майбутня публікація потребує окремого контракту для bounded staging,
артефактів і pagination. Parent має валідувати повний staged output після actual
worker exit, завершити файлову публікацію та зафіксувати active pointer і succeeded
однією SQLite-транзакцією. Native source admission залишається умовою будь-якого
реального запуску. [Перевірки й обмеження](../07-Implementation/STUDY-SCALE-01A.md)

##### STUDY-SCALE-01B · staged artifact і порційне читання

`liqva.study_artifact.write_artifact(stage, bar_batches, feature_results, protocol)`
ексклюзивно створює новий ізольований каталог під наявним caller-owned parent.
Є три фіксовані імена. `outcomes.jsonl` отримує canonical UTF-8 рядки з `Outcome.payload()`
і одним LF після кожного рядка в порядку видачі `study_stream`. `manifest.json`
містить canonical UTF-8 JSON без кінцевого LF. Порожній файл `complete` створюється
ексклюзивно після вичерпання обох входів, flush/fsync/close обох файлів і повної
перевірки. Caller володіє входами, каталогом і прибиранням власного неповного stage.
Вхід зберігає чинні ліміти 1024 anchors, 4096 outcomes, 128 pending і 100 000
batches/bars/features. Межі формату становлять 64 KiB на рядок включно з LF,
32 MiB на JSONL і 1 MiB на manifest.

Manifest фіксує `format=streamed-study-artifact-v1`, `algorithm`, `numeric_profile`,
`availability`, frozen `protocol`, `protocol_id`, `input_ref_id`, exact `summaries`,
`row_count`, `byte_count`, `content_sha256` і `artifact_id`. Лічильники рядків і
байтів — JSON integers. Timestamps, ціни, returns і means зберігають прийняті
exact strings. Content hash охоплює весь JSONL включно з LF. `artifact_id`
складається з префікса `streamed-study-artifact-v1_` і SHA-256 canonical manifest
без самого `artifact_id`. Він стабільний за batch boundaries та місцем stage.
Канонічний v1 `result_id`, майбутні run UUID і snapshots коду/середовища мають
власні контракти.

`verify_artifact(stage)` перевіряє повний артефакт окремим читанням. Перевірка охоплює
фіксований набір файлів, containment, regular single-link files і незмінність
відкритих файлів, schema, canonical bytes, version, count, size, hashes, exact
endpoint returns та всі summary cells. Для eligible return frozen quality policy
має підтвердити повний інтервал від початку start bar до кінця end bar включно
з усіма проміжними слотами. Один запис на anchor тримає horizon mask, digest
спільних start/refs та узгоджений overlap status. Reader відтворює half-open
резервування окремо для кожної cohort за availability і event time. Censoring
зберігає резервування. Цілісність артефакту підтверджує його структуру й арифметику.
Походження ринкових даних, довіра до producer і відтворюваність replay
підтверджуються окремими контрактами. Stage залишається під контролем caller.

`read_page(stage, limit=100, cursor=None)` верифікує весь артефакт при кожному
виклику і повертає contiguous canonical JSONL rows у його порядку. Сторінка
обмежена 100 rows і 256 KiB включно з LF. Cursor містить `artifact_id` і zero-based
`offset`. Для `offset == row_count` повертається порожній кінець, порожній
артефакт має `row_count == 0`, а чужий cursor чи більший offset завершується
помилкою. Вартість сторінки — один послідовний прохід по рядках та їх refs.
Для `overlap=reject` reader сортує лише наявні ключі anchors. У пам'яті до
1024 ключів, до 16 summary cells і одна сторінка.
[Перевірки й вимірювання](../07-Implementation/STUDY-SCALE-01B.md)

##### STUDY-SCALE-02A · внутрішня історія streamed Study

`prepare_streamed_fixture` створює завершений 01B artifact фіксованим синтетичним
producer. Він прив'язує artifact ID до знімка коду producer, codec, kernel та lock
на час генерації. `StudyHistory.save_streamed_fixture` приймає цей typed handoff
і перевіряє frozen protocol та dataset ref синтетичного fixture. Цей шлях
кваліфікований для ізольованої синтетичної перевірки. Native source admission,
point-in-time qualification та виконання jobs через цей формат потребують
окремого приймання.

`list_streamed` повертає committed metadata з UUID keyset до 100 записів за запит.
`show_streamed`, `verify_streamed` і `page_streamed` за run UUID перевіряють run
manifest, retained source/lock і весь артефакт. Page використовує cursor та
ліміти 01B. На сторінку виконується один повний scan артефакту. Історія v1 зберігає
власні list/show DTO і пагінацію. Public streamed history і його UX потребують
нового launch.

[Контракт зберігання](../04-Architecture/BACKTESTING_AND_EXECUTION.md#study-scale-02a--історія-streamed-study)

#### PR08B2 — explicit FX revision reader v1

`liqva.sdk_fx.open_fx_reader(root, store=existing_store)` або `owner_root=existing_bound_owner`
відкриває лише наявні FX root/marker/SQLite/schema/locks. Existing app owner + heavy або
offline OS owner, потім FX writer ownership; iterator/native/SQLite close перед release.
SQLite mode=ro, без initialization/publication/pins. OS locks/reader sidecars/logs можливі.

`reader.dataset_ref(revision_id=explicit_uuid, profile=BI5Profile(...))` повертає frozen
`FXDatasetRef(root,profile,revision_id,manifest_sha256)`: один instrument + explicit
scale/timebase/container/version. Crypto DatasetRef/SeriesIdentity не виражає цей local
quote profile без вигаданого spec evidence; crypto ABI незмінний. Foreign root/profile/
hash/revision rejects; active/latest fallback і named pin lookup відсутні. Frozen ref
не persisted named FX pin, не гарантія future GC/restore. Coverage/calendar unknown,
latest-final-not-point-in-time; source historical available_at/spec evidence не додано.

`reader.iter_batches(ref, TimeRange(start_us,end_us), columns=..., batch_rows=256,
batch_bytes=4MiB, null_time_policy="include-diagnostics")` повертає immutable tuple rows.
Columns allowlisted: B1 schema + object_id; reasons decoded як tuple, exact unsigned
price/size bits лишаються int, profile/scale у ref. Invalid records не стають FXQuote.
Обов'язкова explicit null-time policy включає null-time diagnostics selected objects
поза timestamp predicate; timestamped rows, включно invalid, лише `[start,end)` UTCµs.
Summary містить selected object quality/counts/reasons, null-time та returned counts;
null-time diagnostics не events у requested time range. Порожній selection/відсутність
rows завершує empty scan, без zeros/coverage inference; zero-width TimeRange invalid.

Object selection за exact profile та declared interval overlap; order — `(origin_us,id)`,
далі source_ordinal, без chronological guarantee/sort/dedup/swap/drop. All selected
objects проходять B1 schema/codec/hash/semantic validation до першої batch. Unselected
Parquet не відкривається. Бatches provisional до exhaustion: final selected hashes/ref
повторно перевіряються, changed/missing/corrupt selected fragment → failed, не partial
success. Summary integrity_scope=selected-objects-only, не whole-history qualification.

One stream/session: pending→streaming→complete лише exhausted integrity success;
error/cancel→failed, early close/context exit→incomplete. Closed/failed stream не restart.
Consumer публікує результат лише після complete, retained batches — його memory.
Limits: selected objects≤256/artifacts≤256/physical bytes≤128MiB; configurable lower
`FXReadLimits`, batch rows1…4096/payload≤4MiB, oversize row fails. DuckDB64MiB/one thread/
no spill (не hard RSS cap); B1 verification≤65536 records/object, bounded duplicate set,
manifest≤1MiB/root≤256MiB/4096entries. No history DataFrame/list. Quotes support тільки
bid/ask/quote_size/quote_activity через `ref.require`. FX-свічки доступні окремим
методом `reader.iter_bars` нижче. Котирування не мають executed Volume/Delta/CVD/Footprint.
Real-source/rights/cost/resources/full history/pins/restore/engine gates OPEN; PIV-04 In Progress.

##### PIV-04 · Завершені свічки FX v1

`reader.iter_bars(ref, FXBarRequest(range, timeframe_s, basis, as_of_us, lag_us=0), calendar=...)`
використовує один read-only FX-сеанс із точною ревізією та manifest SHA-256.
Слоти 60/300/900/3600/14400/86400 с вирівняні до UTC epoch, повністю містяться у запитаному
`[start,end)` і завершуються до `as_of_us - lag_us` включно. Час
`available_at_us=end_us+lag_us` — момент готовності алгоритму. Історичний
час надходження даних лишається відсутнім.

Basis `bid` і `ask` зберігають масштаб профілю. Для `mid` спочатку
обчислюється точна середина кожної пари, потім OHLC. Результат має один
додатковий десятковий розряд і серіалізується десятковим рядком. При рівних
часових мітках open/close визначає порядок читача за `source_ordinal`.
Кількість котирувань рахує валідні записи, які надав читач. Зворотний час
серед валідних записів у слоті або повернення у вже оброблений слот
завершує агрегацію помилкою.

Публічний pinned reader фіксує нативне покриття як `unknown` і повертає
`null` для OHLC та кількості котирувань. Ізольовані тести передають
`QualityPolicy` безпосередньо в спільне ядро агрегації для синтетичних
котирувань. Таймований карантин, прогалина всередині заявленого покриття та
declared closure мають окремі стани. Рядки без UTC-міток лишаються в
діагностиці читача. Повне закриття потребує календарного доказу на весь
слот. Часткове закриття позначається окремо, а запис усередині цілком
закритого слота є конфліктом. Звичайний часовий пояс або відсутність рядків
не дає доказу закриття.

Потік зберігає provenance ревізії, basis, календарний version/evidence,
числову й часову політики. Стан `complete` настає після вичерпання
вхідного й вихідного потоків. Дострокове закриття лишає `incomplete`,
помилка або скасування дає `failed`. Агрегація тримає один поточний слот,
одне наступне котирування і bounded пакети. [Офлайн-приклад](../../scripts/sdk_fx_example.py).

02.12.2026 · PR07A accepted/PR #18 merged e308616; PR07B accepted: independent R2 PASS82a2237, PR #19 merged9c55a1f. PR07C typed feature/as-of/strict swing baseline candidate64c1156 → required CI/independent focused R2 review. Native coverage лишається unknown/unavailable. Strategy/ResearchContext/remaining feature catalog — target design; trading-methodology plugins Pending R4.

#### PR07A — реалізований reader ABI v1

`open_reader(native_root, store=existing_store)` резервує existing `Store.heavy` nonblocking і crypto-v2 writer lock під уже owned app. Offline альтернатива `open_reader(native_root, owner_root=separate_owner_root)` бере existing OS owner, потім crypto writer lock; другий process-local lock/Store не створюється. Existing marked native root/metadata/writer.lock обов'язкові. App lifecycle утримує Store до виходу reader context; reader не запускає HTTP/worker і не володіє shutdown усього app.

У context: `reader.dataset_ref(pin_id=existing_pin)` або explicit `series_id=..., revision_id=...`; active/latest resolver відсутній. Frozen `DatasetRef` містить instrument/series/revision/manifest SHA256, immutable canonical `identity_json` із actual profile/spec versions, `provenance_json` із native writer/schema/source/observed_at/quality provenance та optional pin ID. Missing calendar/available_at evidence позначені `missing`, historical spec evidence `unqualified`, native quality не має вигаданої version. Профільні defaults в identity не є historical specification evidence. Label завжди `latest-final-not-point-in-time`.

`stream = reader.iter_batches(ref, TimeRange(start_us,end_us), columns, batch_rows=...)` — один synchronous stream на context. Час UTC µs, `[1970-01-01,2100-01-01)`, upper endpoint лише range end. Allowlist columns — actual native `crypto-agg-zstd-v1` schema: IDs/price/qty повертаються Decimal, timestamp/ordinal — int, maker — bool, source hash/original precision — str; float/DataFrame не використовуються. Tuple batches/rows immutable; columns зберігають requested order. Порядок facts `(trade_time_us,source_event_id)` однаковий для batch sizes1/2/4096. Для JSON consumer серіалізує exact numbers strings, як у [offline synthetic example](../../scripts/sdk_example.py).

`stream.summary` після selected validation містить requested range, observed/unobserved UTC days, actual partition coverage/reasons у canonical `quality_json`; coverage лишається `unknown`, unobserved ≠ zero. `integrity_scope=selected-artifacts-only`: whole pin/history integrity не заявлена. `stream.status`: pending → streaming → complete лише після exhaustion; exception → failed; ранній context exit/close → incomplete. Complete означає завершення скану, не complete market coverage. Після виданих batches помилка не перетворюється на successful range; consumer зобов'язаний перевірити exhaustion/status перед publication.

Resource policy: batch_rows1…4096; delivered batch canonical string representation ≤4MiB, selected physical artifact ≤2GiB; DuckDB128MiB/one thread/no disk spill. Native memory setting не є hard RSS limit процесу. Python утримує лише поточний/transient next batch, verification chunk4096 rows та bounded manifest/day metadata; consumer відповідає за власні retained batches. Total history rows не обмежені штучним eager row cap; кожний day query/verification має вміститися у native envelope або явно fail. Whole selected daily artifacts hash/schema/codec/semantic-verify перед першою batch; tiny intra-day range тому читає цілий selected day для integrity, але не інші Parquet days. Fact scan проектує requested columns і range; ordering keys читаються native для sort. Full manifest/declared origin metadata перевіряються, physical origin manifests — для selected shared refs. Missing/corrupt/unsafe/cross-series refs не мають fallback.

Context exit/cancel/error закриває iterator/native connection під Control lifetime lock до release crypto lock/heavy/offline owner. Немає persistent cache, pin creation, file copy чи publication у reader. [Receipt/перевірки/обмеження](../07-Implementation/PIV-04-PR07A.md). PR07B current contract нижче; PR07C causal helpers candidate нижче, PR08 FX/calendar та public Strategy/EventStudy implementations pending.

#### NQ-02B — effective published-source quality

F01 clarification: effective dataset identity містить лише stable card/scope/record SHA;
query bounds/admission hash належать окремому SDK stream provenance `source_admission`.
Cutoff/end extension за однакових dataset/quality/anchor/TF не змінює BarSeriesRef/CVD
або confirmed feature refs; foreign series досі відхиляються. Frozen request body/hash
і exact range перевіряються окремо при Study admission/prepare; protocol range та
stable proof/quality лишаються immutable. Legacy saved result provenance читається без
перезапису; no schema migration. F01 closure потребує independent focused re-review.

Accepted object-only source qualification is now consumed by the internal app-shipped
resolver. [Portable acceptance](../08-Pivot-20261127/NQ-S01_SOURCE_QUALIFICATION.md),
[implementation/limits](../07-Implementation/NQ-02B.md). Exact identity/revision/manifest/
source/artifacts and half-open scan span must match a content-anchored accepted card;
selected bytes must pass existing integrity/caps. No browser/path/complete override.

Raw DatasetRef/manifests/pins stay immutable and unknown. Bars/features derive an
explicit `published-source-complete-v1` policy and effective ref retaining full proof.
This means exhaustively reconciled published provider records only, not market/PIT
completeness. Scoped unknown/excluded wins; empty zero is valid only inside proof.
Warmup/input bounds cannot escape the span. Other sources retain native unknown.

Selected preflight returns quality scope/hash. The client freezes `quality_sha256` in
its immutable body/key; start, prepare, stream exhaustion and post-prepare admission
revalidate the same bound proof. Missing/drift/mismatch fails unavailable before child
spawn. Older absent-field body serialization/key lookup remains unchanged. No hidden
schema migration. Protocol/result provenance retains effective proof; executor source
closure retains resolver/card bytes, backup A preserves metadata/history. Missing market
bytes block rerun. Both previous executor closure sets remain readable.

#### NQ-02 — evidence sufficiency gate / STOP before enabling

Historical step1 gate: superseded for the one independently accepted NQ-S01 object by
NQ-02B above; it remains applicable to other unqualified inputs.

04.12.2026 · **Підкрок1: predicate/gap зафіксовано; native enabling НЕ виконано.**
Це contract для independent focused R2 review, не accepted certificate/resolver.
NQ-01 accepted/merged PR #33 (`a2225bf`), reviewed `d2a5bf7`, CI47299522412
Windows/Linux SUCCESS; diagnostics лишається checklist, не source coverage proof.

Для descriptive latest-final Event Study можливий лише явно названий scope
**published-source-complete**: повний вибраний набір опублікованих provider records
для exact object periods/intervals. Це не market-complete: provider omissions/corrections,
raw executions поза agg feed та historical publication availability цим не доводяться.
Цей scope ще не вводиться у native QualityPolicy; `complete` mathematical hand fixture
не стає native source qualification. Старі refs/manifests/results не переписуються.

Sufficient predicate для майбутнього accepted resolver — одночасно всі умови:

1. **Binding:** full instrument/series/feed/source/time/numeric/spec/schema identity,
   explicit revision+manifest SHA256, half-open UTCµs requested range і evidence spans,
   versioned rule та content identity proof. Requested input включає потрібні warmup,
   confirmation/forward windows; clip не розширює proof, gap не зникає при clipping.
2. **Primary source authority:** accepted qualification для exact profile/variant і scope,
   provenance ідентифікованих provider ZIP/CHECKSUM objects/periods та доступні primary
   witness bytes або accepted independently verifiable source proof. Не лише довільний
   operator JSON/checksum, filename listing, source hash у manifest чи report NQ-01.
   Synthetic witness має synthetic scope; не дає production provider qualification.
3. **Exhaustive source→artifact reconciliation:** bounded full decode qualified source
   objects до CRC/EOF; перевірені schema/time/identity/period і exact rows/semantic values;
   кожен source record accounted, включно deterministic duplicate/overlap disposition
   та conflict rejection. Exact selected artifact hashes/rows/schema/codec підтверджені
   existing helpers. Самі read-back/hash/min-max/ID continuity цю умову не доводять.
   Кожен touched interval покритий source proof; непідтверджений день — unknown.
4. **Quality scope:** declared unknown/excluded мають пріоритет у своїй exact identity.
   Empty interval допустимий лише коли qualified object/period semantics і exhaustive
   reconciliation доводять відсутність records у ньому; absent day/404/failed parse не zero.
   Source-only completeness і market coverage позначаються окремо в quality identity та
   result provenance; descriptive protocol має явно приймати цей source-only scope.
5. **Durable revalidation:** proof backing/reference closure immutable та доступна при
   preflight і actual preparation під existing ownership/caps. Один resolver повторно
   перевіряє той самий revision/range/proof content identity, frozen job intent і pins;
   replacement/stale/lost witness не обирає latest. Metadata/proof retention та A restore
   мають зберігати binding; відсутні market bytes після restore блокують rerun.

**NQ-02-G01 — predicate наразі не fulfilled accepted product evidence.**
[Source contract](../04-Architecture/DATA_SOURCES.md#crypto-source-contracts) і
[PR03 qualification matrix](../07-Implementation/piv-02-pr03/README.md#profiles-та-exact-facts)
мають synthetic-tested/real-source-pending status, external R3 samples без raw bytes
у тому qualification run; це не current full object qualification.
`ArchiveSource.payload()` зберігає hash/profile/period/range та саме цей pending status,
не independently verifiable primary authority/exhaustive source witness.
`historical_sync` перевіряє official ZIP/CHECKSUM у temporary directory і зберігає operational
state/hash/revision, а не immutable research proof із primary witness closure.
Не робимо висновку, що зовнішніх bytes ніде немає: PO dataset тут не відкривався.
Вирішальна прогалина — primary qualification/source witness, а не відсутність нового
resolver чи таблиці. Durable job/pin integration — майбутня робота підкроку2 після
розв'язання source predicate; її відсутність сама по собі не є підставою зупинки.

Тому підкрок2 (resolver→SDK bars/features→preflight/prepare→strict client positive journey)
**не розпочато за stop-condition launch**. Немає generic registry, schema migration,
arbitrary upload-as-proof або test injection як production qualification. Native coverage
unknown, preflight unavailable/no child spawn. Наступна умова продовження — accepted
bounded source qualification/witness і reviewed source-only rule з durable proof closure;
це не дозвіл на acquisition/pilot. Source rights/resources gates збережені. PIT/execution/
funding/fees/FX evidence не додається як зайвий blocker descriptive scope.
[Один receipt/перевірки/незроблене](../07-Implementation/NQ-02.md).

#### NQ-01 — bounded offline native crypto diagnostics

`python scripts/native_quality.py --root <crypto-v2> --owner-root <existing-app-owner>
--series-id <s2-id> --revision-id <uuid> --manifest-sha256 <sha256>
--start-us <UTCµs> --end-us <UTCµs>` повертає один JSON у stdout. Усі identity/range
arguments обов'язкові; active/latest fallback відсутній. Root має бути existing native root,
owner — той самий app owner, а не новий альтернативний root. App/Store mode доступний
Python caller через `native_quality.diagnose(..., store=...)`; offline CLI бере OS owner.

Report rule `native-crypto-diagnostics-v1`: exact requested series/revision/manifest SHA256
та half-open UTCµs `[start,end)`, resolved full instrument/feed/profile/spec identity і
DatasetRef provenance. `checks` окремо фіксує identity/manifest binding, resource admission,
selected integrity та returned range/order. Shared native helpers перевіряють contained
single-link files, SHA256, schema/ZSTD і semantic hash/rows. Claim лише selected artifacts;
unselected history не сканується. Report повертається після actual native close й release.

`scan_status` complete/failed/cancelled незалежний від integrity та coverage. `facts`
містить лише observed row count, min/max UTCµs, selected/unobserved days і selected bytes;
failed/cancelled/early-close → facts=null. Coverage лишається **unknown**, навіть після
hash/scan PASS, nonempty source, adjacent IDs або empty query. Per-day intervals clipped
до exact range, partial-day flags, missing-day reasons і partition hash references видимі.
Zero observations — не zero market volume та не підтверджений empty interval.

Declared unknown/excluded/unsupported coverage і reasons збережені під **повною identity
цього manifest**. Unsupported declaration (включно excluded/complete у нинішньому SDK)
блокує scan, effective state=unknown із reason; exclusion не стає eligible. Відсутні reasons
також unknown/failure. Legacy BTC USD-M mask не переноситься на native agg feed, Spot,
ETH/SOL чи нові profiles. Нового registry або зовнішнього quality input немає.

`research_eligibility=unavailable`: report перелічує missing/unqualified range coverage,
versioned scoped quality, historical spec/available_at, source rights, representative
resource qualification та protocol-specific evidence. Це diagnostic checklist, не новий
preflight policy; PIT evidence не вигадується. Production SDK/StudyJobs/DTO/UI незмінні.
Evidence integration потребує окремого launch.

Fixed admission caps: ≤31 touched UTC days, ≤64MiB selected compressed artifacts,
≤250000 declared selected artifact rows та returned rows, batches≤4096/4MiB; existing
metadata≤1MiB, DuckDB128MiB/1thread/no-spill. Report≤1MiB. Declared row admission не
є proof actual row count: shared semantic verification ще має завершитися. Це bounds
input/native memory, не hard process RSS/CPU deadline qualification. Failure report не
містить provisional facts; raw OS/native errors sanitized. Exit0 означає завершений scan
(eligibility усе ще unavailable), exit1 — failed/cancelled report; invalid arguments exit2.
Market/metadata/pins/pointers/history read-only; існуючі ownership lock/lease files можуть
створюватися shared admission helpers. Output тільки stdout, без report writes у Store.
[Receipt та acceptance](../07-Implementation/NQ-01.md).

#### PR07B — completed bars, Delta та segmented CVD

У existing `open_reader` context: `reader.iter_bars(ref, BarRequest(range, timeframe_s, as_of_us, anchor_us, warmup, lag_us=0, resets_us=()), quality_policy=NATIVE_QUALITY, batch_rows=256, input_batch_rows=4096)`. `BarRequest`/`NATIVE_QUALITY` доступні з `liqva.sdk`. Frozen request: TF60/300/900/3600/14400/86400seconds (старші — LQA-05, лише native crypto); UTC epoch alignment; `anchor_us` та кожний explicit reset aligned до TF; `warmup` обов'язково `none` або `from-anchor`. Arbitrary resampling/calendars не додано.

Output містить лише whole bars усередині requested `[start,end)`: first start=`ceil(start/TF)*TF`, final end=`floor(min(end,as_of−lag)/TF)*TF`. Partial first/last bars не виходять як completed; exact-end event належить наступній bar. `algorithm_available_at_us=end_us+lag_us≤as_of`. Це algorithm completion time, не historical source known_at. Future rows не входять у fact scan; selected-day integrity validation з PR07A все ще читає цілий selected day. Label `latest-final-not-point-in-time` та missing historical available_at збережені, observed_at ingestion не підставляється.

Native adapter приймає тільки explicit `native-manifest-unknown-v1`; complete/observed-only/hand-quality overrides відхиляються. Existing native coverage **unknown** → всі metrics, OHLC, counts і CVD **null**, навіть якщо у bar є observations або query empty. Немає diagnostic aggregate bypass. Передача verified coverage у native SDK потребує майбутньої окремої quality qualification/contract, не implicit migration у PR07B.

Окреме pure mathematical ядро `domain.completed_bars.iter_completed_bars(facts,request,quality,input_scope=...)` приймає explicit immutable `QualityPolicy`/`QualitySpan` із evidence IDs. Це declared mathematical evidence hand fixtures, не proof provider coverage і не native override. Whole interval має бути covered complete spans; explicit unknown/excluded overlap робить всю bar unavailable, так само missing child interval для5m/15m. Covered-empty має V/B/S/Delta/notional0, agg count0, nullOHLC і nullDelta%; unknown/excluded не має fabricated zeros. Native eligibility не підвищується цими fixtures.

Pure exact kernels reused: `Bar`, `exact_sum`, `exact_product`, `percent`; legacy eager `aggregate_minutes`, `resample`, `with_cvd` не використовуються через whole-day materialization/implicit BTC mask/default day anchor. Новий iterator має один accumulator і one-event lookahead, переносить state через input batches/day boundary. B=Σqty maker=false, S=Σqty maker=true, V=B+S, Delta=B−S, notional=Σprice×qty. Context100/checked DECIMAL(38,8) sums, scale16 notional; overflow/inexact fail, не rounding/float. Delta%=100Delta/V, null при0; existing declared HALF_EVEN scale12 reporting profile. Agg count — source messages, `execution_count=null`; raw executions не виводяться з first/last IDs.

CVD від explicit anchor: `from-anchor` сканує prefix від anchor для carry і повертає лише requested whole bars; `none` починає з first whole bar, і якщо anchor prefix не прочитано — CVD unavailable (`anchor_prefix_not_scanned`). Before-anchor bars можуть мати eligible metrics, але CVD null. Anchor/explicit reset починає accumulation0. Unknown/excluded розриває сегмент; наступна eligible bar починає **новий local segment**, не відновлює global anchor baseline. `segment_start_us`, `partial_start` і deterministic `segment_id` розрізняють reset/known anchor/local post-gap segment; covered-empty не розриває CVD. Scope identity включає pinned input, algorithm, TF/anchor/lag/resets та quality evidence; as_of/output range не змінюють already-defined segment. Spot/Perp/інструменти незалежні; BTC legacy mask не застосовується до native ETH/SOL.

`CompletedBarStream` повертає tuple batches immutable `CompletedBar` із `payload()` exact JSON strings. `provenance_json` один на stream з повним DatasetRef/pin/manifest/profile/spec/source provenance, algorithm `completed-agg-bars-v1`, request/quality/numeric/availability policies. Original source precision/time profile і bytes лишаються у pinned inputs, aggregate не вигадує нової source precision. `stream.input.summary` зберігає actual selected input quality/integrity summary; у no-completed-bars range `input=None`, facts не потрібні.

Обидва batch row limits1…4096; output default256, canonical output batch≤4MiB. Native input caps PR07A збережені. Python не тримає whole-history bars/facts: один accumulator/lookahead/input batch/output batch плюс bounded metadata, quality spans≤4096 і explicit resets≤1024. Long missing ranges виходять lazily, без list усіх slots; native memory128MiB/one-thread/no-spill не hard process RSS guarantee. Consumer retained batches — його власна пам'ять. One raw/derived stream на reader context; same owner/heavy/Control до actual native close, без cache/files/DB writes/pin creation.

Outputs provisional до `status=complete` після exhaustion input/output. Input failed/incomplete, cancel/error → derived failed; early close/context exit → incomplete. No-completed-bars request завершує empty scan після exact-ref validation, без invented input facts. Consumer не публікує successful result із provisional batches. [Receipt/oracles/limits](../07-Implementation/PIV-04-PR07B.md), [offline example](../../scripts/sdk_example.py). Native HTTP/Inspector switch, frontend, FX/calendar, swings/BOS/FVG/ATR/MTF-as-of helpers, EventStudy/engine та persistent caches не входять у PR07B; PR07C current contract нижче; PR08 FX/calendar pending.

HTTP для Market Inspector використовує цей самий completed-bar SDK
з локальним CVD-якорем першого повного слота в запитаному вікні, без warmup.
[Контракт NATIVE-INSPECTOR-01A](../04-Architecture/API_SPECIFICATION.md#native-inspector-01a--нативні-завершені-свічки-crypto).

#### PR07C — typed causal features, backward as-of та strict swing baseline v1

Public `liqva.sdk.DatasetRef` imports/fields unchanged; frozen class винесена у pure `domain.dataset_ref`, без native/HTTP dependency у kernels. `BarSeriesRef.from_request(dataset,request,quality)` зберігає exact DatasetRef/pin/manifest/provenance, bar algorithm, timeframe, lag, config ID та quality. Range/as_of — query bounds, не нова identity на кожному prefix; anchor/warmup/resets входять до config. `BarRecord`/`BarRef` перевіряють timeframe/alignment/close+lag та coverage проти declared quality. `FeatureSeriesRef` додає typed `SwingSpec`; foreign series/revision/pin/config/TF/quality rejects до window/lookup.

Frozen `FeatureResult` містить series/spec/config identity, exact Decimal pivot price **або `False` (eligible no-event)**, `None` із reason для unavailable; pivot `event_time_us`, algorithm `available_at_us`/actual confirmation lag та bounded typed input bar refs/coverage/reasons. Payload prices/times exact strings; DatasetRef provenance проходить наскрізь. Successful value потребує full contiguous eligible window. Algorithm completion не є source historical knowledge: latest-final-not-point-in-time/missing historical available_at не підвищуються до PIT.

`SwingSpec(timeframe_s,left,right,side)` підтримує1m/5m/15m/1h/4h/1d, left/right1…128, side high/low, тільки basis=high-low, tie_policy=strict, algorithm=strict-window-swing-v1. Candidate high строго більший за **кожен** high left/right вікна, low строго менший; equality → eligible False. Pivot time=start pivot bar; confirmation=end останньої required right bar+bar lag, actual lag від pivot end=right×TF+bar lag. Left warmup → null/reason після required right closes. Unconfirmed terminal tail → null/insufficient_right_history, **available_at=null і lag=null**: відсутнє підтвердження не отримує invented timestamp. Tail diagnostics з'являються лише після успішного input exhaustion. Unknown/excluded/empty OHLC або noncontiguous slots роблять confirmed window unavailable; gaps не стискаються. State переноситься через batches/day boundaries; future suffix після confirmation не змінює emitted result. Це research baseline, не structural/local/HH/HL/BOS/SMS/PO SMC qualification.

`AsOfCursor(records,expected_series,max_age_us=...)` / `lookup(cutoff_us)` використовує policy backward-inclusive-last-event-no-fill-v1: тільки available_at≤cutoff, age=cutoff−available_at≤max_age (**обидві межі inclusive**). max_age checked integer0…supported UTC range; cutoffs monotone. Input keys строго increasing (available_at,event_time): equal availability обирає greatest event_time, duplicate/backward key rejects. Event time не заміняє availability. Latest available-but-unknown/excluded/empty/other-unavailable → null/reason, **не fallback до старого eligible**; age>max_age → stale. Якщо наступний scheduled TF slot уже due (age≥TF), а candidate не оновлено, missing_slot, без forward fill навіть за larger max_age. Unconfirmed null-availability tails не candidates: only bounded terminal suffix≤right, порядок перевіряється, available record після tail rejects. Це зберігає prefix as-of invariance і не пропускає available unavailable records.

`iter_asof_join(cutoffs,tuple_of_cursors)` підтримує1…16distinct declared refs. matches зберігають independent standalone reasons; eligible true лише коли всі refs eligible; records повертає all-null за будь-якого unavailable peer. Standalone Spot/Perp refs/quality не змінюються. Explicit max_age для кожного TF/market, без implicit legacy mask.

Native `reader.iter_swings(ref,bar_request,spec,quality_policy=NATIVE_QUALITY,batch_rows=256,input_batch_rows=4096)` компонує accepted iter_bars і той самий owner/heavy/Control/native lifetime, без другого resolver/lock/cache/pin. Complete/observed-only/hand overrides forbidden, native unknown залишається null. Stream provenance містить bar algorithm/request і feature algorithm/spec/config. One stream per reader; provisional outputs, complete лише після input/output exhaustion. Failed/incomplete input → failed, early close/context exit → incomplete; cancel checks у кожному window/output/native batch. Reader closes feature→bar→raw generators, actual native close перед reservation release.

Bounds: left+right+1≤257 retained bars, refs≤257/result, one native/bar input batch; output1…4096rows і≤4MiB canonical payload (byte-aware early flush, oversized single record rejects). AsOfCursor retains one candidate/one lookahead, join≤16sources. Tail suffix≤128, no history list/DataFrame; native128MiB/one thread/no spill/selected artifact caps unchanged. Consumer retention — caller responsibility. Pure streams мають caller-owned input completion/close; native adapter забезпечує lifecycle. [Receipt/AC/oracles/limits](../07-Implementation/PIV-04-PR07C.md), [example](../../scripts/sdk_example.py). PR08FX/calendar, HTTP/Inspector, full catalog/Strategy/ResearchContext/EventStudy/engine та source-quality/PIT/production qualification pending.

#### E1-A — формування FVG за трьома свічками v1

`FvgSpec(timeframe_s, direction)` фіксує `strict-three-candle-fvg-v1` і один
напрям `bullish` або `bearish`. `FvgSeriesRef` прив’язує цей spec до точного
`BarSeriesRef` з ревізією, pin, параметрами свічок і профілем якості.
`fvg-config2` має власний простір ідентичності. Підтримуються 1m/5m/15m/1h/4h/1d.

- C1, C2 і C3 мають бути завершені, придатні за профілем якості та суміжні
  (`C1.end = C2.start`, `C2.end = C3.start`). Кожна має дійсні OHLC у
  підтримуваному додатному `Decimal(38,8)` діапазоні.
- Bullish виникає, коли `C3.low > C1.high`, із зоною `[C1.high, C3.low]`.
  Bearish виникає, коли `C3.high < C1.low`, із зоною `[C3.high, C1.low]`.
  Межі беруться з тіней свічок, ширина `upper − lower` обчислюється точно
  з precision 100. Дотик і перекриття на придатному вікні дають `False`.
  Тіла, мінімальна ширина, напрям C2 і ретест не входять у правило.
- Маркер події — `C2.start`. Результат може бути відомий від найбільшого
  `available_at` трьох входів (`C3.end + lag`). `confirmation_lag_us`
  відлічується від `C2.end`. Власник входу обмежує завершені свічки за
  `as_of`. Якість і час характеризують latest-final дані з фіксованої
  ревізії, історичний point-in-time час джерела залишається відсутнім.
- Пропущений слот, непідтверджена якість, порожні чи непідтримувані OHLC
  дають `None` із причиною. Початкова діагностика очікує наступну свічку.
  Кінцева `insufficient_right_history` має `available_at = None` і
  `confirmation_lag_us = None` та з’являється після успішного вичерпання
  входу. Помилки, незавершений скан і скасування мають переривати вхід.
  До успішного вичерпання вихід попередній. Детектор зберігає три свічки
  і відхиляє чужу серію, дублікати та зворотний порядок.

У домені `FvgResult` містить точну зону та три посилання для підтвердженої
формації. Native streamed Event Study у E1-B включає версію правила і напрям
в ідентичність протоколу, frozen job та підготовлений вхід воркера.
Стартовий close визначає чинний протокол доходностей у момент підтвердження
або пізніше. Ширина описує цінову зону. Bearish вимірює звичайну зміну ціни.
Чинний артефакт містить три посилання й результати. Межі зони потребують
доступної кваліфікованої ревізії. Контракт запиту та історії зафіксовано в
[API Specification](../04-Architecture/API_SPECIFICATION.md#e1-b--fvg-formation-у-native-streamed-event-study).
[Перевірки та checkpoint](../07-Implementation/E1-PRICE-ACTION.md).

#### Мінімальний публічний ABI — remaining target design

`DatasetRef` = immutable instrument/series/snapshot + coverage/quality/spec/calendar versions. `ResearchContext` дає bounded `iter_batches(ref,range,columns)`, completed `bars(ref,timeframe,basis,as_of)`, causal feature lookup, deterministic clock/seed, cancellation та output sink. Source paths/SQL не приходять із браузера. Стратегія декларує signal refs і execution instrument окремо.

`StrategySpec` = ID/version/code hash, parameter schema і canonical params hash, required feeds/features/timeframes, warmup/time semantics, account/execution profile requirements. Інтерфейс `initialize(context)`, `on_event(event,context)` → `OrderIntent[]`; contexts не дають майбутні записи. Intent містить instrument, side/type/qty, decision_at, earliest_execution_at, price/stop constraints та source feature references. Concrete engine classes не проникають у strategy ABI. `EventStudySpec` повертає Event records, не orders: event_time, available_at, condition/version, input refs, eligibility/reason. Forward outcome calculator відокремлений від detector.

`FeatureResult` PR07C baseline реалізовано вище; target extensions зберігають value exact/typed, event_time, available_at, input_refs, parameters/version, quality/reasons, confirmation lag. Ineligible — null із reason, не false/0. Trading hypotheses не є доведеними закономірностями. Назви SDK conceptual: API compatibility оформлюється PIV-04 golden contracts, а не генерацією skeleton усіх plugins.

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
| FVG | [Формування v1](#e1-a--формування-fvg-за-трьома-свічками-v1) | Три суміжні закриті свічки, підтвердження після третього close + lag |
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


##### PR08A local FX boundary v1

`liqva.fx.Decoder(profile, origin_us, limits).batches(root, relative)` single-use generator повертає immutable tuple batches; `decoder.quality` перевіряється тільки після exhaustion. Early exit потребує iterator.close(); complete означає integrity scan, не market coverage. Invalid records returned із reasons, consumer quarantine required перед quantitative use. `QuoteRecord.require` rejects executed Volume/Delta/CVD/Footprint; `domain.v2.require_execution` rejects quote envelope. Sizes exact binary32-as-Decimal/bit provenance, quote activity не executions. Example `scripts/fx_example.py` synthetic/local. `fx_calendar.local_us` London/NY wall-time conversion, explicit fold for ambiguity/nonexistent reject; `Calendar.spans` UTC half-open declared closure/unknown spans. Native FX reader/store/SDK publication у PR08B, не цьому slice. [Profile/container/quality/calendar contract](../04-Architecture/DATA_SOURCES.md#pr08a-local-quote-contract-v1).


##### PR08B1 local storage boundary v1

`liqva.fx_store.ingest(Source(root,file,sha256,profile,origin_us), fx_root, store=existing_store)` або explicit `owner_root=shared_offline_owner`; ці modes mutually exclusive. `verify(fx_root, revision=None, ...)` перевіряє explicit old revision або active snapshot, не створює pins. Marker permanently binds FX root до shared app/headless owner root. Store lifecycle caller утримує до return; native close і SQLite transaction завершуються до release heavy/OS owner. Raw-source hash ≠ object/profile identity ≠ normalized facts hash. Row-local valid ≠ clean chronological stream; source ordinal authoritative, duplicates/quarantine preserved. Integrity verified ≠ complete coverage, calendar always unknown. CLI `python -m liqva.fx_store ingest|verify --root ... --owner-root ...`; ingest потребує explicit local source/hash/symbol/time-profile/price-scale/origin-us. No path/URL/browser API.

PR08A accepted+merged PR #22; PR08B1 storage candidate. **PR08B2 pinned FX reader/SDK integration pending separate launch**; crypto ResearchReader remains crypto-only. No FX bars/features, new pin/backup/restore support, HTTP/UI/downloader/engine. [Storage contract](../04-Architecture/DATA_MODEL.md#pr08b1-immutable-local-fx-store-v1), [receipt/checkpoints](../07-Implementation/PIV-04-PR08B1.md).
