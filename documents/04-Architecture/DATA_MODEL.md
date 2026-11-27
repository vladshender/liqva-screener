#### Liqva — data architecture, quality та lineage v2

27.11.2026 · Accepted target. Schema v1 та data root не змінено. Жодного destructive migration або reinterpretation старих facts.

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

Logical partition: один UTC день / instrument / event_kind / feed. Monthly archive streaming розбивається на day artifacts у одному bounded job; transaction може публікувати набір днів одним snapshot після повної перевірки. Multi-day ingest checkpoint не публікує неперевірений частковий місяць як complete. Parquet ZSTD — обраний target codec після R3 sample evidence; level/row groups/sort/file sizing — measured profile PIV-02. Не створювати thousands of tiny cluster files наперед. Sort trades за time/event ID, quotes за time/source ordinal. Compaction створює нові immutable artifacts і mapping, не переписує старі файли, потрібні runs.

Snapshot manifest містить identity/schema versions, date→partition references, quality evidence, source hashes, artifact hashes, observed_at. Фізичний layout може мінятися без зміни semantic dataset identity лише за перевіреної еквівалентності; обидва hashes відрізняються й зберігаються. SQLite тримає metadata/active pointers/jobs/pins, не per-tick rows. Перша v2 реалізація може лишити canonical manifest JSON і shared file references; CAS/Merkle tree або окрема lakehouse платформа не потрібні. Snapshot не копіює файли незмінених дат.

Run pin — точний набір snapshot/partition hashes + quality/spec/calendar versions. Research manifest посилається на них, code/environment та execution profile. Hash без доступних bytes не гарантує reproduсibility. Status `reproducible_local`, `restorable_verified`, `unavailable` відрізняються; offline restore також перевіряє engine/code artifacts. Retention і GC — тільки за reachability від active datasets, run/journal pins, in-flight readers і backup manifests; grace period та explicit preview. Originals/історичні input datasets користувача не видаляються автоматично.

#### Ingestion та atomic publication

Discover registered allowlisted source → reserve disk/lock/job/idempotency → bounded download/stage → hash/checksum/schema/domain/dedup/coverage validation → exact derived artifacts → close/fsync → same-volume rename → **одна SQLite transaction** для revision registration, active pointer, job succeeded. Readers pin старий або новий complete snapshot. Job request key ≠ semantic duplicate source detection: повтор bytes+qualified identity no-op; conflicts same event ID/different facts quarantine. Щоденне заміщення зберігає інші дати та попередні qualified facts. Authorized archive correction, що змінює старі facts, — окремий reviewed correction revision із diff/provenance; існуючий anti-regression guard не вимикати глобально.

Catalog updates/history і download checkpoints persisted. Daily/monthly overlap dedup за source IDs і semantic payload, не за timestamp alone. ETag не SHA256; listed CHECKSUM не verified checksum; verified checksum не proof усіх executions. Corruption робить конкретний revision unavailable; без silent fallback на active/latest. Startup в target не повинен перечитувати всі bytes кожного pinned історичного snapshot: verify new/imported artifacts при publication, check availability на open, background scheduled scrub з last_verified_at. Потрібен окремий regression integrity до зміни поточного eager reconcile.

#### Quality та availability

Окремі axes: source integrity, coverage, calendar, lifecycle, model requirements. Coverage: complete/recovered/unknown/excluded; reasons можуть співіснувати. Нуль trade volume лише у перевіреному complete інтервалі без executions. FX market closed — calendar state, не fabricated quote чи нуль trade volume. HTTP404/empty S3 day не стає automatically verified closed: потрібні календар і source evidence.

Legacy exclusion `[2026-11-16 14:50,15:13) UTC` прив'язана до кваліфікованого **BTCUSDT USD-M feed/profile**, не до всіх Perpetual. У v2 versioned masks scoped instrument/feed/source evidence; не поширювати автоматично на ETH/SOL чи новий agg profile без qualification. Paired analyses беруть union mask, standalone Spot не змінюється. Немає forward filling для signals/fills через gaps. CVD починає новий segment; baseline вікна залишають UTC slots, не стискають час.

Historical final data не є знанням у минулому. `event_time`, `available_at` (за правилами/публікацією), `observed_at` ingestion і data revision зберігаються окремо. Перерахунок corrected history явно `retrospective_corrected`, не point-in-time dataset. Свідомий latest-final analysis дозволений із цим label; historical availability відсутня — не вигадувати PIT fidelity.

#### Cache, performance та storage

Canonical events лишаються source; повні 1m OHLC/buy/sell/counts/quality caches — нова qualification (R3 minute cache містить лише volume/delta). CVD — anchor/config-залежний segmented output; не зберігати один global CVD як універсальний. Footprint/profile selective/on demand; не відновлювати price distribution з OHLC.

Queries мають partition pruning/column projection, bounded streaming batches і cancellable resource reservation. Довгий Event Study проходить роки потоково з carry state між batches і overlap warm-up; cache key включає всі input/config/algorithm versions. Ні full-history Python dataframe, ні повна копія base для кожного run не default. Current eager hashing/all-file disk scan та Python per-event aggregation — [audit](../08-Pivot-20261127/AUDIT.md) performance debt, не доведений acceptable full-history pipeline.

R3 forecast raw ZSTD 130.244 GB, clusters34.985 GB, tiny minute V/Delta0.331 GB. Це estimates, не budget усієї системи. На D: близько207.9 GB free на baseline; all ZIP+raw ≈336.17 GB ще до FX/backup/staging. Admission потребує declared artifact set, retained versions, one bounded archive scratch, safety reserve та off-device backup policy. Full-history download **не авторизований** цим пакетом. [Operations](DEPLOYMENT_AND_OPERATIONS.md) та OD-01 визначають gate.
