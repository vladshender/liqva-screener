#### Liqva — data architecture, quality та lineage v2

27.11.2026 · Accepted target; PIV-01 PR01 додає робочі Python v2 types та read-only v1 mapping/dry-run. Schema v1 та data root не змінено. Жодного destructive migration або reinterpretation старих facts.

#### Реалізація PIV-01 PR01

`backend/liqva/domain/v2.py`: Instrument/SeriesIdentity та versioned canonical JSON→SHA256 namespaces i2/s2/e2/q2; source event ID не переноситься між instrument/market/feed identities. Серіалізація чисел профілю/часу/ordinal — exact strings. Registry першого slice обмежений BTC/ETH/SOL Spot/USD-M і сімома FX majors; це type catalog, не real-data qualification. Versioned numeric profiles містять precision, price/qty/derived scales; finite positive values, overflow/inexact casts відхиляються. Execution і integer-scaled FXQuote мають різні capabilities; quote не дає executed qty/side/Delta.

Timestamp профілі явно розділяють Spot source-date ms→us boundary2025, незалежний Perp ms, synthetic epoch ms/us та BI5 UTC hour/day offset ms із source_day/origin. Canonical range1970–2100 end-exclusive; 2100 допустимий лише range end, engine ns checked. Це conversion/types для tiny fixtures, не BI5 decoder або новий ingest.

`backend/liqva/migration.py`: `legacy_snapshot` бере existing Store OS writer lock, відкриває SQLite mode=ro/immutable лише для quiescent checkpointed root без WAL/SHM/journal і перевіряє manifest/artifact hashes/schema/containment. Explicit pinned revision, source UUIDs та active pointer не змінюються; unknown versions/identity extras/physical Parquet types відхиляються, fractional IDs не truncates. `legacy_identity` зіставляє лише відомий implicit BTC v1 namespace; compatibility exclusion scoped на exact mapped BTC USD-M raw/agg legacy identities та їх versions. Нові ETH/SOL/Spot або profile/spec/normalizer versions її не успадковують. Чинні v1 services лишаються BTC-only; v2 events у них не підставляються.

Bounded dry-run: ≤10000 records, ≤31 partitions, ≤4 files/partition, SQLite≤64MiB, selected artifact bytes≤64MiB, manifest≤1MiB, DuckDB128MiB/one thread/no spill. Row-count preflight перед сортуванням. Reader native handles закриваються до release OS lock. Вихід — лише mapping report у новому explicit output root поза source; жодного v2 dataset artifact, activation, copy або SQLite publication. Invalid/partial report — fail, не migrated dataset. `source_unchanged=null` означає, що повна перевірка не завершилась; це не PASS або твердження про mutation. Не видаляти WAL/SHM для обходу відмови.

[PR01 receipt, CLI та rollback evidence](../07-Implementation/piv-01-pr01/README.md). V1 DTO/routes/UI unchanged; API/client v2 compatibility — окремий PR02. Durable v2 storage/pins/restore лишаються наступними milestones.

#### Identity та schemas

Instrument identity: venue/provider + asset_class + market_type + symbol + base/quote/settlement currency. Series додає event_kind, feed raw/agg/quote, source_profile, schema/normalizer/instrument-spec versions. `BTCUSDT` Spot ≠ Perpetual; ETH/SOL ніколи не ділять namespace IDs з BTC. Ключ crypto event — series identity + source event ID; FX quote — provider/instrument + source object hash + record ordinal (не вигаданий trade ID).

| Event / artifact | Exact fields / семантика |
|---|---|
| Crypto trade / aggTrade | event_id, UTC `time_us` int64, original timestamp/unit, price, base_qty, buyer-maker, first/last trade IDs для agg, source hash/ordinal |
| Forex quote | UTC time_us, original offset/timebase, bid/ask exact integer-scaled prices, optional source float32 bid/ask sizes та їх original bits, provider/instrument/schema/version |
| Funding | instrument, settlement_at_us, observed/available_at_us, settled rate, associated mark nullable, interval/evidence, source hash; duplicate identity explicit |
| Mark/index | price type, interval, OHLC, original times/precision, coverage; kline volume fields не executed volume |
| Instrument specifications | valid_from/valid_to, observed_at, tick/lot/min notional/currencies, fee/margin profile; historical evidence чи assumed позначено |
| Derived bars/features | input partition hashes, algorithm/config/quality/calendar versions, interval, available_at, exact values та unavailable reasons |

Canonical time v2: UTC epoch µs int64, supported `[1970-01-01,2100-01-01)`, exclusive верхній endpoint дозволений лише як range end. Profile explicit `ms/us` та epoch/BI5 offset; не визначати unit за кількістю цифр без source/date contract. Spot до 2025 — ms, з 2025 — µs; Perp archive profile перевіряється незалежно. Engine nanoseconds отримуються checked `time_us*1000`; timezone не змінює key. Source ordering + deterministic tie policy `(available_at,event_time,priority,source_sequence)` версіонується; cross-market timestamps не доводять фактичну latency.

Decimal context100, JSON decimal/integer strings. Existing v1 price/qty DECIMAL(38,8), products scale16 зберігаються. У v2 кожний qualified profile декларує price/qty/derived storage scales та bounds; overflow/inexact cast fail/quarantine, без rounding. DuckDB має max decimal precision38: multiplication/sums проходять independent Decimal oracle; non-representable output typed unavailable/error, а не float. Не переносити benchmark schema як product schema. Price ticks/lots для execution походять із effective-dated specs або видимого assumed profile. FX quote sizes float32 не перетворюються на «точний executed volume».

Окремий statistics float64 profile дозволений для moments/volatility/CI, як визначено у [validation contract](TESTING_AND_VALIDATION.md). Це нова явна межа quantitative reporting, не float downgrade market facts/accounting. Approximate feature/estimate має numeric_profile і tolerance; фінансовий ledger не споживає його як rounded authoritative money.

#### Physical layout і versioning

PR03 implementation boundary: [receipt/schema/entry point](../07-Implementation/piv-02-pr03/README.md), `backend/liqva/crypto_ingest.py`. `crypto-snapshot-v2`/`crypto-agg-zstd-v1`: exact DECIMAL(38,0) aggregate/first/last IDs, price/qty DECIMAL(38,8), int64 UTC µs/original timestamp, original precision, maker flag, source hash/ordinal. Per-file series identity береться з versioned manifest; це окрема namespace від v1 BTC artifacts. Немає derived SQL decimal division або JS math. Daily facts sort `(trade_time_us,source_event_id)`, ZSTD level3/row group122880; read-back physical schema/codec і streaming semantic SHA256 перевіряються до publication.

PR03 narrow metadata — `crypto-v2.sqlite3` у marked explicit new root: revisions/manifests, per-series active pointer та jobs. All affected observed days publish одним transaction після file stage/validate/close/fsync/rename. Same series/event ID із різними facts fail; unchanged days reuse immutable references, other dates/old revisions збережені. Source provenance поповнюється без подвійного volume на daily/monthly overlap. Це не research pins/GC/backup/restore/PIV-03; user Store та HTTP reader не мігрують. Coverage unknown, unobserved days unknown-not-zero, latest-final-not-point-in-time. Generic target layout нижче лишається цільовим контрактом для наступних slices.

Logical partition: один UTC день / instrument / event_kind / feed. Monthly archive streaming розбивається на day artifacts у одному bounded job; transaction може публікувати набір днів одним snapshot після повної перевірки. Multi-day ingest checkpoint не публікує неперевірений частковий місяць як complete. Parquet ZSTD — обраний target codec після R3 sample evidence; level/row groups/sort/file sizing — measured profile PIV-02. Не створювати thousands of tiny cluster files наперед. Sort trades за time/event ID, quotes за time/source ordinal. Compaction створює нові immutable artifacts і mapping, не переписує старі файли, потрібні runs.

Snapshot manifest містить identity/schema versions, date→partition references, quality evidence, source hashes, artifact hashes, observed_at. Фізичний layout може мінятися без зміни semantic dataset identity лише за перевіреної еквівалентності; обидва hashes відрізняються й зберігаються. SQLite тримає metadata/active pointers/jobs/pins, не per-tick rows. Перша v2 реалізація може лишити canonical manifest JSON і shared file references; CAS/Merkle tree або окрема lakehouse платформа не потрібні. Snapshot не копіює файли незмінених дат.

Run pin — точний набір snapshot/partition hashes + quality/spec/calendar versions. Research manifest посилається на них, code/environment та execution profile. Hash без доступних bytes не гарантує reproduсibility. Status `reproducible_local`, `restorable_verified`, `unavailable` відрізняються; offline restore також перевіряє engine/code artifacts. Retention і GC — тільки за reachability від active datasets, run/journal pins, in-flight readers і backup manifests; grace period та explicit preview. Originals/історичні input datasets користувача не видаляються автоматично.

#### Ingestion та atomic publication

Discover registered allowlisted source → reserve disk/lock/job/idempotency → bounded download/stage → hash/checksum/schema/domain/dedup/coverage validation → exact derived artifacts → close/fsync → same-volume rename → **одна SQLite transaction** для revision registration, active pointer, job succeeded. Readers pin старий або новий complete snapshot. Job request key ≠ semantic duplicate source detection: повтор bytes+qualified identity no-op; conflicts same event ID/different facts quarantine. Щоденне заміщення зберігає інші дати та попередні qualified facts. Authorized archive correction, що змінює старі facts, — окремий reviewed correction revision із diff/provenance; існуючий anti-regression guard не вимикати глобально.

Catalog updates/history і download checkpoints persisted. Daily/monthly overlap dedup за source IDs і semantic payload, не за timestamp alone. ETag не SHA256; listed CHECKSUM не verified checksum; verified checksum не proof усіх executions. Corruption робить конкретний revision unavailable; без silent fallback на active/latest. Startup в target не повинен перечитувати всі bytes кожного pinned історичного snapshot: verify new/imported artifacts при publication, check availability на open, background scheduled scrub з last_verified_at. Потрібен окремий regression integrity до зміни поточного eager reconcile.

#### Quality та availability

NQ-02 підкрок1: [source evidence predicate і NQ-02-G01](../03-PRD/MARKET_ANALYTICS_AND_SDK.md#nq-02--evidence-sufficiency-gate--stop-before-enabling).
Accepted primary/exhaustive/durable source proof поки недостатньо для native eligibility;
published-source completeness не прирівнюється до market completeness. Enabling STOP,
schema/manifests/pins/results/backup semantics незмінні; NQ-01 — diagnostic checklist.

PR06 implemented candidate: [scoped backup/restore receipt](../07-Implementation/piv-03-pr06/README.md). A retains actual DB/manifests/settings bytes plus explicit excluded expected market refs; B retains selected crypto-v2 history including origin revision rows/shared files. New-root restore preserves IDs/pin payloads/active refs; A queries remain unavailable, B literal old/new pin facts verified. No latest fallback or pin rewriting; metadata backup validity, current byte integrity and full strategy-run reproducibility remain separate. Retention/source GC preview only; correction/compaction/production-volume/power-loss gates remain open. PR05 pending-restore sentence below is historical scope.

PR05 data-layer implementation: [pin receipt/schema/CLI](../07-Implementation/piv-03-pr05/README.md), `liqva.dataset_pins`. Additive extension version1 у existing schema2 SQLite: immutable pin→explicit series/revision+manifest SHA256; existing manifest pins усі identity/writer/profile/quality/source/partition hashes без копіювання history. Metadata existence, local integrity verification і full run reproducibility розрізняються. Missing/corrupt/unsafe references → unavailable, active/latest fallback відсутній. Coverage unknown збережено; specs/calendar evidence не вигадуються. PR06/restore/GC/correction/compaction pending; historical PR03 boundary вище не є поточним статусом PR05.

Окремі axes: source integrity, coverage, calendar, lifecycle, model requirements. Coverage: complete/recovered/unknown/excluded; reasons можуть співіснувати. Нуль trade volume лише у перевіреному complete інтервалі без executions. FX market closed — calendar state, не fabricated quote чи нуль trade volume. HTTP404/empty S3 day не стає automatically verified closed: потрібні календар і source evidence.

Legacy exclusion `[2026-11-16 14:50,15:13) UTC` прив'язана до кваліфікованого **BTCUSDT USD-M feed/profile**, не до всіх Perpetual. У v2 versioned masks scoped instrument/feed/source evidence; не поширювати автоматично на ETH/SOL чи новий agg profile без qualification. Paired analyses беруть union mask, standalone Spot не змінюється. Немає forward filling для signals/fills через gaps. CVD починає новий segment; baseline вікна залишають UTC slots, не стискають час.

Historical final data не є знанням у минулому. `event_time`, `available_at` (за правилами/публікацією), `observed_at` ingestion і data revision зберігаються окремо. Перерахунок corrected history явно `retrospective_corrected`, не point-in-time dataset. Свідомий latest-final analysis дозволений із цим label; historical availability відсутня — не вигадувати PIT fidelity.

#### Cache, performance та storage

PR07A accepted/PR #18 merged e308616: [reader ABI/resource/quality contract](../03-PRD/MARKET_ANALYTICS_AND_SDK.md#pr07a--реалізований-reader-abi-v1), `liqva.sdk`. Immutable exact revision/pin ref перевіряється проти native manifest при scan, active не підставляється. Selected UTC days перевіряються shared `verify_artifact` (contained file, single link, hash/schema/codec/semantic hash); metadata всіх declared refs перевіряється existing `manifest_for`, physical selected origin manifests — теж. Unselected Parquet не відкриваються; corrupted unselected day не робить tiny selected-range claim whole-history PASS. Range summary зберігає native `unknown` coverage/reasons, unobserved days і latest-final-not-point-in-time; observed empty query не стає verified complete zero-volume interval. Exact prices/qty/IDs лишаються native Decimal, original timestamp/precision/source hash/ordinal доступні через projection. Reader не змінює schema/active/pins/artifacts.

PR07B accepted (independent PASS82a2237, PR #19 merged9c55a1f): [completed bars/quality/anchor/availability contract](../03-PRD/MARKET_ANALYTICS_AND_SDK.md), [receipt](../07-Implementation/PIV-04-PR07B.md). Native `iter_bars` не приймає coverage overrides: existing unknown → unavailable metrics/counts/CVD, без observed-only bypass. Separate pure hand-fixture quality evidence не мігрує schema і не qualifies native coverage. Whole-contained epoch-aligned1m/5m/15m bars, close+lag≤as_of, exact state carry; anchor/warmup/local post-gap segment semantics explicit. Missing prefix → unavailable baseline. No persistent derived artifacts; actual pin/manifest/identity/spec/source/quality/algorithm/request provenance збережена. PR07C candidate: typed feature/bar refs, strict swing baseline та backward availability as-of/shared eligibility; [time/identity/quality contract](../03-PRD/MARKET_ANALYTICS_AND_SDK.md), [receipt](../07-Implementation/PIV-04-PR07C.md). Latest available unavailable blocks older eligible; unconfirmed tail has null availability/lag. Native unknown/source evidence не підвищуються. PR08 FX/calendar та quality/PIT qualification pending.

Canonical events лишаються source; повні 1m OHLC/buy/sell/counts/quality caches — нова qualification (R3 minute cache містить лише volume/delta). CVD — anchor/config-залежний segmented output; не зберігати один global CVD як універсальний. Footprint/profile selective/on demand; не відновлювати price distribution з OHLC.

Queries мають partition pruning/column projection, bounded streaming batches і cancellable resource reservation. Довгий Event Study проходить роки потоково з carry state між batches і overlap warm-up; cache key включає всі input/config/algorithm versions. Ні full-history Python dataframe, ні повна копія base для кожного run не default. Current eager hashing/all-file disk scan та Python per-event aggregation — [audit](../08-Pivot-20261127/AUDIT.md) performance debt, не доведений acceptable full-history pipeline.

R3 forecast raw ZSTD 130.244 GB, clusters34.985 GB, tiny minute V/Delta0.331 GB. Це estimates, не budget усієї системи. На D: близько207.9 GB free на baseline; all ZIP+raw ≈336.17 GB ще до FX/backup/staging. Admission потребує declared artifact set, retained versions, one bounded archive scratch, safety reserve та off-device backup policy. Full-history download **не авторизований** цим пакетом. [Operations](DEPLOYMENT_AND_OPERATIONS.md) та OD-01 визначають gate.


##### PR08A quote envelope v1

`liqva.fx.QuoteRecord` — immutable local decoder envelope, окремий від validated-only `domain.v2.FXQuote`: quarantine зберігає crossed/zero/nonfinite/out-of-range/backward records, original unsigned integers/binary32 bits/source hash+ordinal/profile/origin. Invalid offset має null time_us; reason explicit. Duplicate/equal timestamp збережені. No crypto qty/maker/mask aliases. Decoder Quality immutable snapshots: lifecycle/source/integrity≠coverage/calendar; incomplete output provisional. Coverage/calendar unknown навіть після successful scan. [Source contract](DATA_SOURCES.md#pr08a-local-quote-contract-v1).

##### PR08B1 immutable local FX store v1

Окремий explicit FX root із marker `fx-store-v1`, persisted shared owner-root binding;
не crypto/v1 directory. Один snapshot active pointer у власному SQLite, immutable UUID
revisions/manifests та ZSTD Parquet fragments. Manifest `fx-snapshot-v1`, schema
`fx-quotes-zstd-v1`: unsigned offset/ask/bid/size bits, nullable UTCµs, source ordinal/hash,
profile ID/origin, row-local valid і canonical reasons. Accepted/quarantine — явна row
classification, всі decoder records у source order; row-valid ≠ monotonic chronology.
Profile payload містить instrument/scale/timebase/compression/version. Raw source SHA256,
profile/object identity і normalized full-record semantic SHA256 — різні поля.

Один object/import (explicit interval від aligned origin + profile hour/day width).
Object ID = profile+origin; exact same ID/hash → verified no-op. Byte-different replacement
або overlapping intervals одного instrument (навіть інший scale/hour/day profile) → conflict.
Інші instruments можуть мати equal times. Snapshot append зберігає всі старі objects і
immutable artifact references; no correction/dedup/retention/GC. Empty source/object
зберігає explicit source state, не coverage/closed proof; missing/error не публікуються.
Coverage/calendar unknown; latest-final-not-point-in-time, source availability unqualified.

Ownership: existing app Store.heavy + already held app owner OR explicit offline shared
owner root; persisted binding rejects wrong owner. FX OS writer lock додатково серіалізує
store. Reservations охоплюють decoder/native/SQLite lifetime, including actual native close.
Sticky SIGINT через existing Control/sigint_cancellation, bounded-loop checks та pre-commit;
SQLite commit — linearization, успішна publication не стає cancelled ретроспективно.
Staged artifacts+manifest validated/fsynced, native closed, immutable rename, потім одна
transaction revisions+active pointer. Restart ігнорує unreferenced stage/revision directories;
цей slice не видаляє orphan або referenced bytes. Verify — integrity/facts, не completeness.

Hard caps: decoder PR08A limits; ≤256objects/snapshot, ≤512revisions/store, manifest≤1MiB,
SQLite≤32MiB, ≤256fragments/object, fragment≤8MiB, import artifacts≤32MiB,
root admission≤256MiB/4096entries, free-floor64MiB, native64MiB/one-thread/no-spill.
Перед import резерв97MiB =32MiBartifacts+1MiBmanifest+2×32MiBSQLite growth/journal;
після stage повторний резерв64MiB для metadata commit. Це conservative bounded admission.
PR08B1-F01 candidate: той самий traversal резервує також майбутні entries до mutation:
missing writer lock/marker — по1, SQLite initialization — missing DB+rollback journal,
до stage —259 (256possible fragments+directory+manifest+journal), до publication —
missing journal. Rename не збільшує count. Cap4096 та verify guard незмінні;
failed/cancelled stages можуть залишатися, але admitted attempt має peak headroom.
Batch≤4096; fragment per decoder batch, cap exhaustion fails explicitly. Metadata/snapshot
lists bounded before materialization. No full-history DataFrame/native table, only one batch.
Source/output/owner roots disjoint; containment/single-link checks before local opens.
Windows file fsync+rename qualified with tiny fixtures; production power-loss/FX pins/
backup/restore/resource/source qualification OPEN. PR08B2 pinned reader separate launch.
