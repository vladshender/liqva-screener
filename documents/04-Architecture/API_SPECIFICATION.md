#### HTTP boundary та API migration v2

27.11.2026. `/api/v1` — наявний M1 contract; PIV-01 PR02 додає описаний нижче compatibility boundary. Інші target families Proposed для своїх milestones. Строгі Pydantic/runtime TS schemas, decimal/large integers/time як strings, opaque IDs і bounded pages зберігаються.

#### PIV-01 PR02 — реалізований compatibility boundary

Окремий PO launch після merged PR4 `d27577642c38f99ea7abf372b051ccb3ed65a917`. Реалізація PR02 additive; independent review/merge лишаються окремим gate. [Receipt](../07-Implementation/piv-01-pr02/README.md) містить actual checks та обмеження. Нижче target families зберігають свої milestone gates.

| GET route | Реалізована семантика |
|---|---|
| `/api/v2/instruments` | 6 Crypto instrument types + 7 FX majors; i2 identity, currencies, event kinds, type capabilities, `type_catalog_only`, canonical bounds 1970–2100. Жодного твердження про imported data, rights або qualified model |
| `/api/v2/datasets?instrument_id=…` | Тільки фактично зареєстровані legacy BTC series; optional registered i2 filter. `meta.availability/reason`: available/legacy_datasets_listed або unavailable/no_imported_datasets. Unavailable revision лишається видимою з capabilities=[] |
| `/api/v2/datasets/{s2}/revisions/{UUID}?instrument_id=…` | Metadata саме pinned revision, без fallback. Missing/unavailable →410. s2 series identity та legacy series/revision UUIDs — різні namespaces |
| `/api/v2/datasets/{s2}/bars` | Required instrument_id, revision_id, from_us, to_us; optional tf=1m/5m/15m, limit=1…5000 (default2000), signed cursor. Existing Bars service, standalone quality/CVD та exact facts |
| `/api/v2/pairs` | Required spot/perp series_id (s2), instrument_id (i2), revision_id (UUID), from_us/to_us; optional tf. Same symbol, Spot/Perp roles, feed, source та numeric profiles; max2000 slots, paired-union-v1. Несумісність →422; standalone reads незалежні |

Dataset DTO: `series_id:s2`, `instrument_id:i2`, full `identity` (instrument, event_kind/feed, source/time/numeric/schema/normalizer/spec versions), `legacy:{series_id:UUID,revision_id:UUID}`, `data_bounds`, `query_bounds`, `date_count`, `observed_at_us`, `validation_methods`, exact scoped `exclusions`, `qualification:{data,model,rights,reason}`, concrete reader `capabilities`. Numeric profile PR01 `decimal38-8-8-v1`: precision38, price/qty scales8, quote products16; fields — strings. Dataset qualification не підвищується до production source або model qualification.

Read envelopes: `meta.contract_version=v2`, request_id, truncated=false, pinned Dataset metadata, exact-string quality_summary counts; bars додає config_hash/next_cursor, pairs — обидва pinned datasets/config hashes та mask_version. Bar payload byte-value equivalent v1 для одного snapshot: unknown/excluded metrics лишаються null. Catalog canonical range1970–2100 відокремлений від legacy reader2025–2100 і actual dataset day bounds. Standalone cap31days, native deadline30s, pair2000slots; data поза imported coverage не стають zero.

HTTP mapping використовує лише pure PR01 `legacy_identity/legacy_exclusions` і вже відкритий app Store/read services. Offline legacy_snapshot/dry-run CLI не викликається, новий Store/writer lock не відкривається, schema/active pointers не змінюються. Invalid namespaces, instrument substitutions, unknown/duplicate query parameters відхиляються; курсор прив'язаний до v2 query+identity+revision. Загальні session/exact Host/Origin/CSRF/body caps/sanitized errors/timeout/cancellation guards збережені.

`frontend/src/api/v2.ts` — реальний Data/Lab read adapter: instruments+datasets при refresh/import/reload, bars/pairs через v2; v1 session/source/import/job/cancel лишають retry/idempotency semantics. UI selection/reload зберігає legacy UUID як compatibility reference, HTTP read передає s2+i2+explicit UUID revision. TS перевіряє canonical SHA256 i2/s2 та legacy UUIDv5 mapping, currency/profile/scales/capabilities/bounds і всю pinned metadata; authoritative числа не переводяться у JS Number. Functional labels/units/catalog unavailable states додані в existing components, layout/charts/navigation не перероблено.

Sync/backfill, multi-symbol ingest, FX decoder, durable v2 store/pins/restore, research/engine/Journal endpoints не реалізовані PR02.

#### API-UI-01A — native metadata v1

Additive read-only namespace `/api/v2/native`, `meta.contract_version=native-metadata-v1`. Legacy `/api/v2/datasets` і його strict client не отримують native rows. API-UI-01B — наступний окремий strict client slice, UI-R03 залежить від нього; native bars/SDK та operations мають власні gates.

Серверний opt-in: `create_app(native_metadata_root=Path(<absolute-existing-root>))` або `python -m liqva --native-metadata-root '<absolute-existing-root>'`. Default root відсутній; немає discovery, auto-init або inference із sync config. Ця настройка не запускає AppSync/download. Actual app owner і native root мають бути окремими; existing sync binding повинен збігатися з actual owner. Root не повертається browser-у; paths/URLs/SQL у query заборонені. Existing exact Host/Origin/session guards застосовуються до всіх routes; mutation endpoint не додано.

| GET route | Контракт |
|---|---|
| `/status` | `data:{state,reason}`; state=`unconfigured/unavailable/corrupt/metadata_readable`. HTTP200 для діагностики стану; readable означає доступність metadata connection/schema, не перевірку всіх datasets/artifacts |
| `/datasets?after=<s2>&limit=20` | `data:{items:NativeDataset[],next_after:s2|null}`; actual active series, lexical s2 order, keyset pagination, limit1…100, query бере limit+1. Порожній configured store — empty items; missing/corrupt reference не стає empty success |
| `/datasets/{s2}/revisions/{UUID}` | Один `NativeDataset` для explicit revision тієї самої series, без latest fallback |
| `/pins?after=<UUID>&limit=20` | `data:{items:NativePin[],next_after:UUID|null}`; existing immutable pin metadata, lexical UUID order, limit1…100. Відсутня additive pin schema означає empty list, без DDL; listing не resolve-ить artifacts/revisions |
| `/pins/{UUID}` | `data:{pin:NativePin,dataset:NativeDataset}`; existing pin → exact series/revision → matching manifest SHA256 і physical manifest file. Missing pinned revision/manifest — error; fallback відсутній |

`NativeDataset={instrument_id,manifest_sha256,manifest,availability,capabilities:[]}`. Full strict manifest походить із crypto-snapshot-v2: series/revision IDs, actual instrument/series identity, source/time/numeric/spec/schema/normalizer versions, writer schema/codec/order, partition relative refs/hashes/exact row counts/quality, source hashes/profiles/ranges і observed_at_us. No legacy UUID mapping або fabricated numeric profile. Native PR03 profile наразі має actual `decimal38-8-8-v1`, `binance-agg-archive-v1`, `unqualified-spec-v1` та market-specific time profile; непідтримані profiles відхиляються existing manifest validator. Decimal/integers/times/scales/counts залишаються JSON strings, без float conversion. NativePin — exact existing `dataset-pin-v1` payload з pin/series/revision IDs, manifest_sha256 і created_at_us.

`availability={metadata:readable,manifest_file:matches_metadata,artifacts:not_checked,integrity:not_checked,rerun:unknown}`: bounded physical manifest bytes порівнюються з metadata; Parquet presence/schema/hash/semantic integrity не читаються. Missing Parquet може coexist із metadata-readable. Native bars/Delta/CVD/execution/full-run reproducibility не заявлені. Немає heavy/native analytical connection.

Кожна відповідь читає pointers/revisions/pins в одній SQLite `BEGIN` transaction через existing `mode=ro` helper + query_only. Publication, яка commit-иться посеред читання, не змішує old/new; новий HTTP request бачить наступний committed state. Pages окремих requests не є frozen multi-page snapshot. Immutable manifests/ancestor refs перевіряються existing helpers; кожний manifest/pin payload≤1MiB, `data` payload≤4MiB; overflow413 без partial success. Read transaction busy_timeout=1000ms; preliminary existing metadata/binding helper opens зберігають default SQLite timeout5s. No full-history hashing/Parquet/root scan. WAL-aware read допускає звичайні SQLite reader WAL/SHM sidecar зміни; schema/rows/active/pins/immutable/source bytes не змінюються. Не використовувати immutable SQLite mode для live WAL store і не видаляти sidecars. Metadata/sidecar hardlinks, symlinks/reparse/outside-root refs відхиляються.

Errors у чинному sanitized envelope: invalid namespace/UUID/limit422, unknown/duplicate query422; pin_not_found404; missing revision410; physical manifest missing/mismatch410 `native_manifest_unavailable`; corrupt metadata/profile/schema/binding409 `native_metadata_corrupt`; unconfigured503 `native_store_unconfigured`; missing/inaccessible/busy store503 `native_store_unavailable`; response bound413 `native_metadata_limit`. Без paths/raw exception text. Відповідний [receipt](../07-Implementation/API-UI-01A.md) зберігає actual evidence; independent R2 focused review pending.

#### NATIVE-INSPECTOR-01A — нативні завершені свічки crypto

`GET /api/v2/native/datasets/{s2}/revisions/{UUID}/bars` читає явну immutable
ревізію в наявному `native_metadata_root`. Потрібні `from_us`, `to_us`,
`as_of_us` як канонічні цілі UTCµs у домені SDK 1970–2100 і `tf=1m|5m|15m|1h|4h|1d` (1h/4h/1d — LQA-05, див. нижче).
Діапазон `[from_us,to_us)` повертає лише повністю вміщені, вирівняні від Unix
epoch слоти з `end_us <= as_of_us`. За відсутності завершених слотів
`bars=[]` для валідної ревізії. Зайві та повторні параметри відхиляються.

Тривалість запитаного вікна обмежена 2 000 кроками TF навіть за раннього
`as_of_us`. CVD використовує якір першого повного слота й `warmup=none`;
для порожнього вікна в метаданих лишається округлений вниз початок.
SDK починає CVD з локального нуля на якорі, після розриву формує новий сегмент
з `partial_start=true`. Зміна початку вікна може змінити CVD. До відкриття
DuckDB ліміт для всіх денних Parquet, яких торкається scan, становить
10 000 000 задекларованих рядків і 512 MiB сумарних фактичних байтів.
Доказ джерела додатково проходить чинні ліміти та перевірки SDK.

`meta` містить `contract_version=native-bars-v1`, `request_id` та
`truncated=false`. Поля `data` описані нижче.

- `dataset` містить фактичні instrument/series/revision IDs, `manifest_sha256`,
  повний профіль `identity` і `observed_at_us`.
- `request` містить діапазон, cutoff, TF у секундах, якір, warmup, lag, resets і
  політика меж SDK. `algorithm`, `availability`, `availability_semantics`
  та `delta_percent_profile` описують алгоритм і час доступності.
  `as_of_us` обмежує завершення свічок за latest-final ревізією.
- `quality` містить фактичну `policy` SDK і `source_admission` з діапазоном та
  `record_sha256` і `quality_sha256` прийнятого доказу або `null`.
- `bars` містить послідовні SDK rows з `start_us`, `end_us`,
  `algorithm_available_at_us`, OHLC, `buy_base`, `sell_base`, `volume_base`,
  `delta_base`, `delta_percent`, `quote_volume`, `cvd_base` і лічильниками.
  Час, десяткові значення та лічильники передаються рядками. `coverage`,
  `reasons`, `unavailable_reason`, `cvd_unavailable_reason`, `anchor_us`,
  `segment_id`, `segment_start_us` і `partial_start` зберігають стан кожного
  слота. Метрики `unknown` або `excluded` лишаються `null` навіть за наявності
  угод. Для agg feed `execution_count=null`; `aggregate_event_count` рахує
  повідомлення агрегованих угод.

Відповідь формується після повного успішного вичерпання потоку та закриття
reader. Працюють чинні session, Host і Origin checks, єдиний `Store.heavy`
та native writer lock. Disconnect і 30-секундний deadline скасовують
читання з утриманням блокувань до завершення native close. Чинний envelope
повертає 422 для невалідного запиту, 410 для відсутньої або
чужої ревізії чи недоступного маніфесту, 413 `native_bar_limit`,
429 `capacity_busy` із `Retry-After`, 409 `native_bars_read_failed` або
`query_cancelled`, 503 для відсутнього/неналаштованого native Store.
Читання використовує точну ревізію та не публікує файли, піни чи DB-зміни.
[Перевірки та передача на review](../07-Implementation/NATIVE-INSPECTOR-01A.md).

##### Клієнт NATIVE-INSPECTOR-01B

Market Inspector читає цей endpoint через strict `native-bars-v1` parser.
Клієнт перевіряє pinned series/revision, canonical instrument/series
identity, SHA маніфесту за точними метаданими, усі повні впорядковані
UTC-слоти, coverage/null, CVD-якір, сегменти та діапазон допуску.
У графіку `as_of_us=to_us`. URL `view=inspector&mode=native` зберігає
`native_series`, `native_revision`, `native_from_us`, `native_to_us` і
`native_tf`. Після reload клієнт звіряє точні метадані ревізії. Заміна
режиму, ревізії чи діапазону скасовує поточне читання; результати
попереднього запиту не відображаються. Retry після 429 доступний після
`Retry-After`.
[Перевірки та передача 01B](../07-Implementation/NATIVE-INSPECTOR-01B.md).

#### API-UI-02A — manual historical-sync v1

Additive backend-only contract, 30.11.2026. Server opt-in `create_app(manual_sync_config=Path(...))` / `--manual-sync-config` реєструє один local Config, без AppSync loop/download/init output root. Default unconfigured; `enabled=false` дозволяє plan, забороняє start. Existing `--sync-config` лишається automatic opt-in. Config owner дорівнює actual Store.root; separate roots/containment/existing binding перевіряються existing guards. Browser не задає paths/URLs/SQL/config.

Префікс `/api/v2/sync`, existing envelope та exact Host/Origin/session/CSRF/body limits:

| Method / suffix | Contract |
|---|---|
| GET `/config` | `{state:unconfigured\|disabled\|enabled, config:null\|summary}`; summary: opaque config_id, version=`historical-sync-config-v1`, SHA256 fingerprint, explicit dates/instruments/identities/profiles, caps, coverage=`unknown` |
| GET `/plan?config_id=&after=0&limit=20` | dry-run existing planner, UTC completed periods; 1…100 items, numeric offset≤60000, next_after, total, availability=`unprobed`, coverage=`unknown`; no progress DB open/DDL, activation/network |
| POST `/operations` | required single printable ASCII `Idempotency-Key` 1…128; strict body `{config_id,config_version,config_fingerprint}`. 202 лише після FULL/WAL durable acceptance. Same normalized body + current config fingerprint/key → same operation even after reload/restart; changed body/config →409 idempotency_conflict; stale fingerprint/version→409 sync_config_conflict |
| GET `/operations?after=&limit=20` | UUID keyset pagination, 1…100; persisted items, next_after; no automatic relaunch |
| GET `/operations/{operation_id}` | durable detail; missing404 |
| POST `/operations/{operation_id}/cancel` | strict empty JSON, persisted cancellation_requested; targets only this operation; terminal immutable, repeated cancel safe |

Operation DTO: operation_id/config_id/config_version/config_fingerprint, state=`accepted\|running\|succeeded\|failed\|cancelled\|interrupted`, cancellation_requested bool, created_at_us/updated_at_us exact strings, error_code nullable, receipt nullable. Receipt projects actual existing sync result: status/coverage/attempted/states, at most100 object results (object key/state/attempts/next_retry/hash/series/revision, allowlisted reason), total_objects/truncated. No paths/raw exceptions/config payload. `succeeded` means one bounded cycle (`ok` or `bounded`), не full-range completeness; retry/attention → failed with explicit receipt, cancellation може зберегти вже published revisions. Commit semantics existing ingestion не змінюються; cancellation after publication не перетворює published success у rollback claim.

Admission uses actual Store.heavy nonblocking: busy409 `job_busy`, no new ledger row/key reservation. Duplicate lookup precedes admission, concurrent starts serialized. Worker borrows app owner, calls existing sync_owned/SyncControl, retains slot through native/temp/DB cleanup; request cancellation/disconnect не скасовує durable operation. Shutdown requests cancel and joins non-daemon worker before Store.close. Additive version1 sync ledger in owner control.sqlite3, без зміни import_jobs/user_version1. Restart recovery marks unfinished operations interrupted/process_interrupted only after Store OS owner acquired; output progress/revisions untouched, no relaunch.

Unknown/duplicate query/body fields, malformed IDs/keys/pages422; unknown config404; unconfigured503 `sync_unconfigured`, disabled409 `sync_disabled`, stale config409 `sync_config_conflict`. Runtime errors sanitized `sync_failed`; safe receipt reasons allowlisted. API-UI-02A independent focused R2 PASS/F-01/F-02 CLOSED на cf8c2b3; PR #16 merged17285c9. Frontend consumption — bounded UI-R04A slice з окремим focused review/PO visual gate. Scheduling/settings/backup/pin mutations та решта UI-R04 excluded.

#### STUDY-SCALE-03A · streamed Crypto Event Study

> **Реконструкція 20.12.2026 (LQA-11).** Кирилицю цього розділу було втрачено (`?`) уже в commit `12dc92c`. Текст відтворено зі збережених токенів, чинного коду `backend/liqva/api/research_streamed.py` і [PR #47](https://github.com/vladshender/liqva-screener/pull/47). Контракт не змінено.

Префікс `/api/v2/research/streamed` використовує спільний envelope, loopback
Host, Origin, session і CSRF. Native root задається лише параметром запуску
`--native-metadata-root`. Study запускається на одному immutable Crypto snapshot
через `series_id`, `revision_id` і `manifest_sha256`. Наявна кваліфікація
джерела охоплює лише один об'єкт BTCUSDT Spot 2018-07-21 і не поширюється далі.

| Метод і шлях | Поведінка |
|---|---|
| POST `/preflight` | Тіло StudyRequest із діапазоном `[start_us,end_us)`, TF 60/300/900/3600/14400/86400 с, strict high/low swing, горизонтами, controls, max delay і overlap. `available` повертає стан без запуску. Якщо дані придатні, відповідь містить `quality_sha256`, `source_record_sha256`, `protocol_id` і `input_ref_id`. |
| POST `/jobs` | Те саме тіло з отриманим `quality_sha256` та заголовком `Idempotency-Key`. 202 означає durable запис. Той самий ключ із тим самим тілом повертає той самий job, зокрема після restart. Той самий ключ з іншим тілом дає 409. |
| GET `/jobs/{job_id}`, POST `/jobs/{job_id}/cancel` | Стан, фаза, часи UTC µs, код помилки і після успіху `run_id`. Cancel приймає `{}` до commit boundary. Після commit або в terminal state повертається поточний стан. |
| GET `/history?after=&limit=25` | До 100 записів, найновіші зверху (`created_us DESC, id DESC`). `after` — UUID останнього показаного рядка (`next_after`); далі йдуть старші за нього записи, невідомий `after` дає 400 `invalid_cursor`. Так само впорядковано `/api/v2/research/history` і CLI. `summary` native-запуску: ринок, інструмент, таймфрейм, джерело, `rule` (`high\|low\|bullish\|bearish`), `start_us`, `end_us`, `horizons_us` із перевіреного запиту. `mode=native\|synthetic` визначається за job ledger. Старий format-2 fixture без job має `mode=synthetic`. |
| GET `/history/{run_id}` | Pinned IDs, джерело, protocol, кількість outcomes і незмінні cohort/horizon summaries. |
| GET `/history/{run_id}/outcomes?limit=100&cursor=` | До 100 рядків і 256 KiB канонічного JSONL на сторінку. `content_bytes` враховує один LF на рядок. `next_cursor` прив'язаний до immutable artifact ID. Чужий або некоректний cursor/offset дає 400. |

Межі одного запуску: 20 480 завершених барів, 32 MiB staged bars,
до 8 горизонтів, 256 controls, 1024 anchors і 4096 outcomes. Admission
враховує staging, history copy, SQLite reserve, orphan bytes і вільне місце.
Preflight бере heavy slot лише nonblocking (зайнято → 409 `job_busy`) і не
створює job; розбіжність `quality_sha256` на start дає 409 `study_unavailable`.
Нестача дискового простору дає 409 з `disk_capacity` або `disk_free_floor`.
Oversized body/protocol і невалідні поля відхиляються до запуску з 413/422.
HTTP start приймає лише кваліфіковане provider source.

Усі результати описові, без торгової інтерпретації. Для paged rows
збережено незмінний порядок і точність. Exact results рахуються лише
від completed closes. Доступність даних позначено як latest-final,
а не point-in-time. Відсутні labels мають `null`, а не нуль.
API повертає збережені summary, counts і hashes, без повторного обчислення
та без source bundle чи шляхів Store. Чинні `/api/v2/research` DTO та
`/api/v1` endpoints залишаються без змін.
[Receipt і перевірки](../07-Implementation/STUDY-SCALE-03A.md).

##### E1-B · FVG formation у native streamed Event Study

`POST /api/v2/research/streamed/preflight` і `POST /api/v2/research/streamed/jobs`
приймають FVG із `rule: "strict-three-candle-fvg-v1"` та `direction: "bullish"`
або `"bearish"`. FVG має фіксоване вікно з трьох свічок. Змішані запити з
`left`, `right` чи `side` ідентифікуються як помилкові та отримують 422.
Чинна форма Swing без `rule` використовує `left`, `right` і `side`.
Спільні поля і правила допуску native-ревізії, `quality_sha256` та
`Idempotency-Key` описано вище.

У FVG-історії `protocol.series.spec` містить `algorithm`, `timeframe_s` і
`direction`. Форма outcome, cursor та описова статистика спільні для
обох правил. `input_refs` FVG містить рівно три посилання на початкові
свічки. Маркер — початок C2, `available_at_us` — закриття C3 плюс lag.
Точні межі можна відтворити за цими посиланнями з доступної кваліфікованої
ревізії. Сам артефакт і Backup A зберігають посилання та результати.
Підтверджене дослідження без подій може успішно повернути нуль рядків.
Чинні ліміти, скасування та атомарна публікація застосовуються до FVG.
[Правило та доступність](../03-PRD/MARKET_ANALYTICS_AND_SDK.md#e1-a--формування-fvg-за-трьома-свічками-v1).

FX-запит (хвилини й тіки), період якого кінчається пізніше за 2026-01-01T00:00 UTC, отримує `reserved_period` до
читання цін: `POST /preflight` — `available: false`, `POST /jobs` — 409. Кінець рівно на межі дозволено. Криптовалюти
це не стосується.

##### E3-pre · path outcomes (opt-in) · 20.12.2026

Native `POST /api/v2/research/streamed/preflight|jobs` (Swing і FVG) приймають необов'язковий
блок `path: {"upper_bps"?: "1..100000", "lower_bps"?: "1..9999"}` — бар'єри в базисних пунктах
від старт-ціни. Синтетичний/legacy запит із `path` → 422 (`study_path_unsupported`).

- Протокол тоді має `path_barriers: {"upper_bps": str|null, "lower_bps": str|null}`; це інший
  `protocol_id`. Протокол без `path` не має цього ключа: id, payload і artifacts старих runs
  побайтово незмінні.
- Кожен рядок outcomes такого run має `path: {mfe_ratio, mae_ratio, touch,
  touch_available_at_us, reason}`. Шлях — ті самі бари, що й `return_ratio` (після старт-close
  до end-close включно). `mfe_ratio ≥ return_ratio ≥ mae_ratio`, `mfe ≥ 0 ≥ mae`, 12 знаків
  ROUND_HALF_EVEN. `touch` ∈ `upper|lower|ambiguous|none` (`null`, якщо бар'єрів немає);
  `ambiguous` — обидва бар'єри в одному барі. Для цензурованого рядка всі поля `null`,
  `reason = "outcome_unavailable"`.
- Мітки описові: старт-ціна не є ціною виконання (LQA-16).
- Якщо горизонт коротший за крок бару, path однаково охоплює бари до scheduled end-close
  (з урахуванням `max_delay_us`), а не рівно `horizon_us`: це той самий інтервал, що й у
  `return_ratio`, а не вимір «рівно за N секунд».

##### LQA-03 · місткість журналу Study · 20.12.2026

`GET /api/v2/research/streamed/capacity` (без query) повертає
`{jobs:{used,limit,prunable}, runs:{used,limit}, retention_days}` (цілі як рядки). Тільки
читання. Коли журнал jobs повний (`MAX_JOBS`=512), новий запуск (legacy і streamed) спершу
видаляє jobs у станах `failed`/`cancelled`/`interrupted` без `run_id`, оновлені понад
`retention_days` (30) тому. Jobs із run — lineage збережених результатів — не видаляються
ніколи; runs теж (тригери append-only без змін). Якщо видаляти нічого, як і раніше
`study_job_limit`. Наслідок: повтор того самого `Idempotency-Key` для видаленої спроби
створює новий job.

##### LQA-05 · старші таймфрейми native crypto · 20.12.2026

Native crypto bars, chart `GET …/bars` (`tf=1h|4h|1d`) і streamed Swing/FVG Study
(`timeframe_s` = `3600|14400|86400`) приймають старші таймфрейми. Слоти вирівняні до
UTC epoch (1d = UTC-доба, 4h = 00/04/…/20 UTC), кожна ширина ділить добу, тож бар не
перетинає межу денної partition. Ті самі межі: chart до 2 000 слотів, Study до 20 480
барів, обидва з бюджетом вибраних trades (`MAX_SELECTED_ROWS`): старший TF на
довгому діапазоні впирається в цей бюджет (LQA-02, похідні bars), а не в кількість
слотів. Synthetic/legacy studies, `/api/v2/datasets/{s2}/bars`, pairs і FX bars лишаються
на 1m/5m/15m. FX потребує окремого вирівнювання за сесіями. Нові значення — нові
ідентичності специфікацій; наявні runs і їхні id не змінюються.

##### E-R4 · Registry детекторів

HTTP-форми, version strings jobs/worker input, `protocol_id`, `input_ref_id`,
байти артефактів і сторінок для Swing і FVG не змінились; це закріплено
golden-тестом від `46f8e6b`. Backend обирає правило через закритий registry
`domain/event_source.py` + `StudyRule` у `study_job_contract.py`, а не через
перевірки конкретних типів. Одна зміна поведінки (R51-03): вичерпання
`study_pending_limit` у native run без `baseline` повертається як
`study_result_limit` для Swing і FVG. Новий детектор потребує доменного модуля,
запису в `DETECTORS`,
`StudyRule` і модель запиту в union `NativeStudyRequest`.
[Receipt](../07-Implementation/E-R4-EVENT-SOURCE.md).

#### STUDY-ANALYTICS-01 · Описова статистика Streamed Event Study

`GET /api/v2/research/streamed/history/{run_id}/statistics` читає завершений
format-2 run за UUID із чинними loopback і session guards. Query parameters
відхиляються. Повертає envelope v2 з `record` (run UUID, режим, artifact ID,
manifest і content SHA-256), `profile: streamed-study-descriptive-v1`,
`outcome_count`, `cells` і `comparisons`. Сторінкування спостережень зберігає
власний endpoint і cursor.

Один повний скан до 4096 outcomes перевіряє артефакт і канонічні підсумки.
Історія перевіряє прив’язку до збереженого run і завершеного job, якщо він є. Відповідь
доступна після всіх перевірок. Відсутній run повертає `not_found`, втрата
або невідповідність артефакту чи job повертає `study_unavailable`.

У `cells` є один рядок на `cohort × horizon_us`, зі збереженими
`anchors`, `eligible`, `censored`, `excluded`, `overlap_rejected` і `mean_return`.
`positive`, `negative`, `zero` містять `count` і `share`, де знаменник —
`eligible`. Додаткові поля — `minimum_return`, `p25_return`, `median_return`,
`p75_return`, `maximum_return`. За `eligible=0` усі три sign counts нульові,
а частки й оцінки мають значення `null`. Цензуровані точки зберігають причини
у run detail. `comparisons` містить `horizon_us`, `event_eligible`,
`control_eligible` і `mean_difference` лише для горизонтів із двома
непорожніми вибірками. Research показує різницю `event − control` у відсоткових
пунктах. Це описове порівняння змін ціни. Точні числові поля — десяткові
рядки scale 12, горизонти — цілочисельні рядки в мікросекундах.

##### E3-pre B1 · Кластерні інтервали та знімок спроб

`statistics_profile: cluster-bootstrap-2000-p2.5-p97.5-min30-v1` версіонує
поля, обчислені після верифікації збереженого артефакту та job. Клітинка містить
`independent_clusters`, `mean_ci_low`, `mean_ci_high` і `insufficient_evidence`.
Кластер є компонентою строгих перетинів вікон eligible outcomes від
`start.available_at_us` до `end.available_at_us`. Вікна зі спільною кінцевою
точкою належать до різних компонент, якщо їх не з’єднує інше вікно. Правило діє
для всіх режимів overlap. Часова незалежність різних компонент є припущенням.
`insufficient_evidence` істинне за менш ніж 30 кластерів або eligible outcomes.
Межі клітинки дорівнюють `null` за менш ніж двох кластерів.

Для `event − control` обидві когорти утворюють спільні кластери. Репліка
повторно вибирає стільки кластерів, скільки було у вибірці, із поверненням.
Для клітинки оцінка є середнім усіх рядків обраних кластерів. Для порівняння
оцінка є різницею середніх по рядках відповідних когорт тієї самої репліки.
`difference_ci_low` і `difference_ci_high` дорівнюють `null` із
`difference_ci_reason: insufficient_clusters` за менш ніж двох спільних
кластерів або `resample_missing_cohort`, якщо хоча б одна репліка не містить
рядків однієї з когорт. Для наявного інтервалу причина дорівнює `null`.
`insufficient_evidence` порівняння істинне, коли його має хоча б одна клітинка.

У 2000 репліках суми накопичуються в цілих одиницях scale 12, середні та
різниці обчислюються як точні дроби. Межі є 2,5-м і 97,5-м перцентилями
з лінійною інтерполяцією за індексом `(B − 1) × p` та фінальним half-even до
scale 12. Кластери мають канонічний порядок за початком, кінцем і ключем
першого рядка. Seed — 32 байти SHA-256 від ASCII
`liqva-bootstrap-v1|<artifact_content_sha256>|<label>|<horizon_us>`.
Мітки потоку — `event`, `control` і `event-minus-control`. Потік хешує
seed і беззнаковий 8-байтовий big-endian counter від нуля, читаючи кожен блок
як чотири послідовні big-endian uint64. З (n) кластерів береться
`x mod n` після відхилення `x ≥ 2^64 − (2^64 mod n)`.

`trial_status` завжди має значення `exploratory`. `trials_in_snapshot` рахує
збережені native streamed runs за тією самою трійкою `series_id`,
`revision_id`, алгоритм події. `trial_rank` починається з 1 у порядку
`(created_us, id)`. `trials_on_revision` рахує всі сімейства тієї самої
пари series і revision. Три числа беруться з одного знімка ledger і можуть
змінитися після нових збережених запусків. Невдалі й незбережені спроби
пропускаються. Для synthetic три числа дорівнюють `null`.

##### E3-pre B2 · систематична baseline-когорта

Native Swing і FVG у `POST /api/v2/research/streamed/preflight` та `/jobs`
приймають необов’язковий літерал `"baseline": true`. Інші значення, зокрема
`false`, `null` і `1`, та передавання ключа в legacy/synthetic запиті дають HTTP 422.
Opt-in додає `baseline: true` до збереженого протоколу та змінює `protocol_id`.
`input_ref_id` зберігає ідентичність series. За відсутності параметра протокол,
persisted request і артефакт зберігають попередні формати й байти для тих самих
входів. Source SHA та prepared-input SHA нового запуску враховують новий код.

Слоти обчислюються з протоколу до читання барів та оцінки придатності.
Перший доступний close належить першому повному бару з діапазону й ураховує
`lag_us`. Для останнього допустимого close виконується
`close + max(horizons_us) + 2 × max_delay_us < range.end_us`. Мінімальний
інтервал між слотами дорівнює `max(horizons_us) + 2 × max_delay_us + step`,
округленому вгору до кроку бару. Для `H` горизонтів
`K = min(256, floor(4096 / (4 × H)))`, а кількість слотів
`k = min(K, 1 + floor((last − first) / spacing))`. Якщо допустимих closes
немає, `k = 0`. Для одного слота береться `first`. Для `k ≥ 2` рівномірний
поділ інтервалу від `first` до `last` округлює кожну точку вниз по сітці.

Кожен слот має `cohort: baseline`, однакові `event_time_us` і
`available_at_us`, порожні `input_refs` та outcome для кожного горизонту.
Пропуски й виключення обробляються звичайними правилами цензурування.
Перевірка артефакту вимагає повного набору слотів × горизонтів.
Спільні ліміти — 1024 якорі, 4096 рядків і 128 активних станів. Opt-in job
повертає `study_result_limit` за переповнення виходу або
`study_pending_limit` за переповнення активних станів. Частковий результат
не публікується. Чинні ліміти формату 64 KiB на рядок, 32 MiB на JSONL і
1 MiB на manifest збережено.

`detail` і `statistics` охоплюють до 24 клітинок. У `comparisons` можливі
до 16 записів, по одному на пару когорти порівняння й горизонту.
`event − control` зберігає попередню форму. `event − baseline` має
`comparison_cohort: baseline` і `baseline_eligible` та використовує той самий
joint bootstrap із мітками `baseline` і `event-minus-baseline` для seed.
Порівняння публікується, коли в обох когорт є eligible outcomes.
Публікація та restore opt-in run вимагають retained
`backend/liqva/domain/study_baseline.py` у source closure.

#### Гіпотези · `/api/v2/research/hypotheses`

Запуск, перебіг, історія й переходи описані в
[E3-BACKEND-01](../07-Implementation/E3-BACKEND-01.md). E3-COMPOSE-01 додає:

- `GET /setups` — каталог сетапів. Рядок: `id`, `name`, `description`, `steps`
  (`state`, `name`, `note` у порядку проходження) і `parameters`
  (`name`, `label`, `type`, `minimum`, `maximum`, `note`, `default`). `default` — типове значення кожної
  дозволеної пари: `{"<zone_tf_s>": {"<observation_tf_s>": число}}`. Пари в усіх параметрів однакові,
  інших сервер не приймає. `{entry}` у `note` — місце для назви таймфрейму входу.
- Необов'язкове поле запиту `setup`. Без нього діє `fvg-retest-rejection-swing-v1`.
  Явно названий перший сетап дає ті самі байти запиту й ту саму ідентичність.
  Невідомий сетап або параметр іншого сетапу — відмова 422.
- Рядок історії має `setup` лише для запуску з іншим сетапом. Його `parameters` — параметри
  цього сетапу.
- Для `swing-sweep-reclaim-v1` перехід може мати `level` (ціна й час Swing), `stop`
  і `merged_into`; підсумок має окремий стан `merged`.
- `GET /history/{id}` нового запуску має `comparison`. У старих результатах поля немає,
  вони не перераховуються.
- Рядок історії має `comparison`: `compared`, `difference_pp`, `difference_ci_low_pp`,
  `difference_ci_high_pp` з перевіреного результату. Якщо в результаті порівняння немає або
  запис пошкоджено — `null`.

##### Таймфрейми сетапу й входу

- `zone_tf_s` — свічки сетапу: 60, 300, 900, 3600, 14400, 28800, а для `v2` ще день, тиждень і місяць
  (нижче). `observation_tf_s` — свічки входу, зняття,
  повернення, цілі й Swing цілі: 60, 300, 900, 3600; без поля — 300. Вхід не довший за сетап, інакше 422
  із полем `body.observation_tf_s`.
- 8 год — три свічки торгового дня FX від 17:00 Нью-Йорка. Є лише в гіпотезах.
- Межі періоду діляться на свічку входу, а для сетапу від 1 год — на цілу годину. Прогрів — 2 дні,
  для 4 і 8 год — 7 днів.
- Усі `*_bars` — у свічках входу, максимум очікувань 20 000. У збереженому запиті `null` мають лише
  `return_bars` і `reclaim_bars`, решта типових значень — числа своєї пари.
- `source.grids` має рядок на кожен таймфрейм, від меншого. Поріг 90% діє для кожного.
- Межа часу — 60 с на крок, для входу 1 хв і для сетапу від дня — 300 с.
- Нові `error_code` запуску, що завершився без результату: `hypothesis_active_limit` (забагато одночасно
  активних випадків) і `hypothesis_artifact_limit` (події одного періоду понад 256 МіБ). `message` каже,
  що змінити.

##### Довге життя формацій · версії `v2`

`fvg-retest-rejection-swing-v2` і `swing-sweep-reclaim-v2` чекають у торгових свічках. Запити, події
й результати `v1` ті самі байт у байт; сервер приймає обидві версії.

- `GET /setups`: `current` — чи це чинна версія; рядки обох версій мають однакову `name`. `unit` параметра —
  `entry` (свічки входу) або `setup` (свічки сетапу). У свічках сетапу рахуються `return_bars`
  («Зона», 1–500: 48 до 15 хв, 24 від 1 год) і `sweep_bars` («Зняття», 1–500: 288 для 1 і 5 хв, 96 для
  15 хв, 24 від 1 год).
- Очікування — свічки сітки, у яких є хоч одна торгова хвилина за календарем. Вихідні й свята до входу
  пропускаються; відкриту угоду закриття завершує (`market_closed`). Формацію через закриття не складаємо.
- Свічка придатна, якщо має котирування, а решта її хвилин тихі або в пропусках до 5 хв; ціни — з наявних
  хвилин. Без котирувань вона порожня: її пропускаємо, зокрема всередині формації. Хвилина довшого пропуску
  або незавантажених даних робить її непридатною. Довжина пропуску — цілком, у торгових хвилинах сесії.
- До входу довгий пропуск пропускаємо й позначаємо, після входу він дає `unknown`. Незавантажені дані
  дають `unknown` завжди. Без відповідної цілі — `no_target`.
- Періоду належать рішення в `(start_us, end_us]`: рівно на межі — тому, що закінчується. Випадок належить
  періоду, якщо утворився в ньому або ще чекав на вхід на його початку.
- Рушій сам читає історію, потрібну найстаршій формації й цілі. Поріг 90% діє лише для періоду. Неповна
  історія не є відмовою.
- Подія `tracking` має `gap_minutes` — хвилини довгих пропусків від формації до входу.
- `summary.carried_in` — випадки, що чекали на початку періоду. `summary.long_gaps`: `cases` — усі випадки
  з довгим пропуском до входу, `entries` — ті з них, що ввійшли.
- `history`: `start_us` — звідки потрібна історія, `known_from_us` — звідки вона завантажена без розривів;
  `null`, якщо вся.
- `source.grids`: замість `warmup_start_us` — `silent_bars`, `gap_bars`, `not_loaded_bars` і `bar_rule`.
- Кілька років: рядок року збігається з окремим запуском цього року. Якщо між сусідніми вибраними роками
  немає торгів, випадок, що чекав через межу, входить до загального підсумку раз — у році, де закінчився.
  `handed_over` — кількість таких переходів: випадок, що чекав цілий рік, переходить двічі. Обидва роки мають назвати ті самі випадки, інакше запуск зупиняється з
  `hypothesis_years_mismatch`. `summary.carried_in` загального підсумку — лише ті, що прийшли ззовні вибраних років.

##### Звіт запуску

`GET /history/{id}/report` повертає `file_name` і `markdown` — готовий текст для аналізу агентом. Працює
для кожного збереженого запуску, також під час розрахунку іншої гіпотези.

- Джерела — лише перевірені файли запуску, каталог сетапів і лічильник спроб. Ринкових даних звіт не читає,
  нічого не перераховує й не записує. Чого в старому запуску немає, те сказано словами.
- `file_name` — латинські літери, цифри й дефіси з `.md` у кінці, наприклад
  `liqva-EURUSD-1h-5m-long-2023-2025-c9d68807.md`. Текст — до 200 КБ.
- Той самий запуск дає той самий текст, крім лічильника спроб і часу створення звіту.
- Вхід — подія `tracking`. Ціна — закриття її свічки, `inputs[0].prices.close`. Відстань до стопа — до поля
  `stop`, якщо воно є, інакше до дальнього краю зони. Вхід через межу років рахується раз, у році самого входу.
- Розрізи охоплюють усі входи, також не порівняні з випадковими. Вхід без додатного стопа є лише в розрізах
  за часом. Групи відношення цілі до стопа: `<1`, `1–2`, `2–3`, `3–5`, `≥5`; нижня межа входить.
- Чверті стопа розділяють 25, 50 і 75% розподілу, лінійно між сусідніми значеннями. Значення на межі
  належить нижчій чверті. Однакові стопи не розділяємо, тому чверті бувають нерівні або порожні.
- Піпс: 5 знаків — 0,0001; 3 знаки — 0,01. За іншої кількості знаків відстані лише в ціні.
- `study_unavailable` — файли запуску відсутні або пошкоджені. `hypothesis_report_mismatch` (409) — файли
  цілі, але числа журналу подій не сходяться з підсумком. В обох випадках часткового звіту немає.

##### Сетап на днях, тижнях і місяцях

Лише версії `v2`; `v1` з таким `zone_tf_s` дає 422 із полем `body.zone_tf_s`. Запити, події й результати
пар до 8 год ті самі байт у байт.

- `zone_tf_s`: 86400 — день, 604800 — тиждень, 2592000 — місяць. Число місяця — лише назва. Вхід — 60, 300, 900
  або 3600.
- Межі — 17:00 Нью-Йорка: день від 17:00 до 17:00, тиждень від неділі до неділі, місяць від останнього
  календарного дня попереднього місяця. Літній час, свята й вихідні меж не зсувають.
- Стан свічки. Лічимо торгові хвилини за календарем:

| Умова | Стан |
|---|---|
| торгових хвилин немає | закрита |
| є незавантажена хвилина | `not_loaded` |
| хвилин у пропусках понад 5 хв не більше за `торгові // 200`, а від початку торгів до першого котирування й від останнього до кінця — не більше ніж 15 хв | придатна |
| решта | `gap` |

- Свічка відома, коли жодна пізніша хвилина вже не змінить її стану.
- Формація з'єднує свічки через закриті. Свічка `gap` або `not_loaded` її розриває.
- `return_bars` і `sweep_bars` — у цілих торгових днях, тижнях або місяцях після формації й ще одна свічка входу:
  типово 20, 12 і 6, найбільше 500, 104 і 24. `reclaim_bars` — 24 год у свічках входу.
- `GET /setups`: параметр має `maximum_by_setup` — менший максимум окремих таймфреймів сетапу,
  `{"604800": 104, "2592000": 24}` або `{}`.
- `spec` називає ці правила окремо: `window_rule` = `trading-calendar-release-half-open-v3`,
  `quality_rule` = `join-closures-tolerate-gaps-v3`; рядок `source.grids` має `bar_rule` = `fx-calendar-bars-v1`.
- Поріг 90% — лише для свічок входу. Велика свічка належить періоду, в якому закривається. Якщо в періоді
  або в одному з років немає жодної придатної, запуск відмовляє з `fx_study_insufficient_coverage`.

##### Старший таймфрейм як контекст входу

Необов'язкове поле запиту `context` — один або два шари, від старшого до меншого:
`[{"timeframe_s": 86400, "condition": "trend", "bars": 20}]`. Без шарів поля немає зовсім: запит, числа
й файли ті самі байт у байт. Умови описує таблиця нижче, їхній чинний перелік дає `GET /setups`.

- `timeframe_s`: 300, 900, 3600, 14400, 28800, 86400, 604800, 2592000; більший за `zone_tf_s`, у двох шарів різний.
  `bars` — кількість свічок; без поля в запиті зберігається типове значення.
- Лише сетапи `v2`. Порушення правила — 422 із назвою поля.
- `GET /setups` має ще `conditions`: `id`, `name`, `short` (назва після таймфрейму), `description` і `bars`
  (`label`, `note`, `minimum`, `maximum` і `default` за таймфреймами). `{layer}` у `note` — місце для назви таймфрейму.

| Умова | Виконано для Long, для Short дзеркально | Типово |
|---|---|---|
| `fvg_zone` | ціна входу в живій висхідній зоні FVG, межі включно | 48 до 15 хв, 24 від 1 год, 20 днів, 12 тижнів, 6 місяців |
| `trend` | останнє відоме закриття вище за закриття `bars` придатних свічок раніше; рівність — ні | 20, тиждень 12, місяць 6 |

Найбільше — 500, для тижня 104, для місяця 24.

- Вхід бачить свічку, якщо її `available_at_us` не пізніше за рішення про вхід. Ціна входу — закриття його свічки.
- Зона — той самий детектор, що в сетапу `v2`. Живе до кінця `bars`-ї торгової свічки після формації включно
  або до закриття за дальньою межею. Доказ називає найновішу зону з ціною всередині.
- Стан входу: `match`, `other`, `unknown`. `unknown` — відповідь могла б змінити незавантажена свічка або
  історія до початку даних. Свічка `gap` розриває формацію, `trend` її пропускає; сама вона `unknown` не дає.
- Шари не змінюють випадків: `summary`, `comparison`, події та `events_sha256` ті самі, що без них.

Результат має `context`:

- `layers` — рядок на шар: `timeframe_s`, `condition`, `bars`, `candles` (`usable`, `silent`, `gap`, `not_loaded` за
  період), `groups` (`match`, `other`, `unknown`, кожна — поля `comparison`) і `match_minus_other`.
- `match_minus_other`: `difference_pp` — різниця з випадковими в `match` мінус така сама в `other`, межі 95% інтервалу
  і `difference_ci_reason`. Дні для обох груп вибираються разом. Менше 30 днів в одній із груп —
  `insufficient_days`. Якщо у вибірці днів одна з груп лишилася порожньою — `resample_missing_cohort`.
- `both` — лише для двох шарів: `match` — виконано обидва, `other` — відомо обидва, але виконано не обидва.
- `entries` і `evidence_sha256` — кількість рядків доказу та SHA-256 нестисненого тексту.
- На кількох роках рядок `years` має свій `context` без `entries` і `evidence_sha256`. Загальний — сума входів.

Доказ — файл запуску `context.jsonl.gz`, один і для кількох років, до 128 МіБ: рядок на вхід зі станом, причиною,
свічками, часом, коли вони стали відомі, закриттями й межами зони. Він входить у manifest, перевірку
й backup. API файл не віддає. Рядок історії має `context` запиту.

##### Відкладений період і фінальна перевірка

Версія `fx-holdout-2026-v1`: `[2026-01-01, 2027-01-01)` UTC для всіх FX-пар. Це константа коду,
не налаштування.

- `end_us` звичайного запуску — не пізніше 2026-01-01T00:00 UTC. Інакше `reserved_period`. Те саме діє в «Подіях» для FX
  і в самому розрахунку, якщо його викликано без API.
- Необов'язкове поле запиту `final_of` — id збереженого запуску. Період такого запиту — рівно
  `[2026-01-01T00:00, 2026-12-31T22:00)` UTC. Без поля байти й ідентичність запиту не змінюються.
- `POST /preflight` відповідає `available: false`, `reason` і, для `final_exists`, `run_id`.
  `POST /jobs` відповідає 409 з тим самим кодом до читання цін і без створення запуску;
  `final_exists` має `details: [{"run_id": …}]`. Повтор із тим самим ключем повертає той самий запуск.

| Код | Причина |
|---|---|
| `reserved_period` | період зачіпає 2026 рік або фінальний період інший |
| `final_origin_unavailable` | вихідного запуску немає, він пошкоджений або сам фінальний |
| `final_no_interval` | вихідний запуск не має порівняння з інтервалом |
| `final_mismatch` | сетап, напрям, один із таймфреймів, параметри, шари `context`, план, умови входу або серія інші; ревізія може бути новішою |
| `final_exists` | для цього варіанта або для його двійника (див. `/trials`) вже є успішна фінальна перевірка |
| `final_data_incomplete` | дані не покривають усіх торгових сесій 2026 року |
| `study_unavailable` | дані вихідної або вибраної ревізії недоступні |

- `GET /history/{id}/final` — чи можна перевірити цей запуск зараз: `holdout`, `reason`, `run_id`
  наявної перевірки та `request` — готове тіло для `POST /jobs`. `request` є лише без `reason`.
  Читання нічого не створює; вирішує однаково `POST /jobs`.
- `GET /history/{id}` фінального запуску має `final_rank` — номер серед фінальних перевірок
  сетапу за `(created_us, id)`. Його рахуємо під час читання, у збереженому файлі поля немає.
- Рядок історії фінального запуску має `final_of`.

##### Запуск на кількох роках

Рік — `[Y-01-01T00:00, Y-12-31T22:00)` UTC. Кожен рахується окремо, як звичайний запуск на цьому періоді.

- `GET /years` — роки кожної серії: `series_id`, `revision_id` і `years` (`year`, `whole` — завантажено
  всі торгові сесії, `reserved` — рік відкладено). Року без даних у списку немає.
- Необов'язкове поле запиту `years`: від 1 до 30 унікальних років за зростанням. `start_us` —
  початок першого, `end_us` — кінець останнього. Не поєднується з `final_of`. Без поля байти
  й ідентичність запиту не змінюються.
- До створення запуску `POST /jobs` перевіряє, що кожен рік завантажено хоч частково. Відмова 409:
  `reserved_period` або `years_not_loaded`, `details: [{"year": "2020"}, …]`. `POST /preflight`
  відповідає `available: false`, `reason` і `years`.
- Робочий процес спершу перевіряє повноту всіх років. Якщо якийсь нижче порогу, запуск завершується
  з `fx_study_insufficient_coverage`, а `message` називає всі такі роки з їхніми частками.
- `progress` запуску має ще `year`: `step` (`checking`, `computing`, `combining`), `number`, `total`,
  `year`. Межа часу діє на кожен крок і кожен рік окремо.
- Результат має `format` = `fx-hypothesis-years-v1`. `summary`, `comparison` і `event_count` — для всіх
  років разом: частки рахуються з усіх входів, інтервал — з днів усіх років. `years` — рядок на рік:
  `year`, `start_us`, `end_us`, `grids`, `summary`, `comparison`, `censored`, `event_count`,
  `events_sha256`. Загальних `censored`, `events_sha256` і `source.grids` немає.
- `GET /history/{id}/transitions` такого запуску вимагає `year`, для звичайного запуску `year` — відмова 422.
- Рядок історії має `years`. У лічильнику спроб запуск на кількох роках — одна перевірка.

##### `plan` · план угоди й результат у R

Формація вирішує, чи є вхід і де її рівень скасування. План вирішує, де ціль, де стоп і коли вихід.
Запит має необов'язкове `plan`: `{"id": "risk-multiple-v1", "parameters": {"multiple": 3}}`. Пропущений параметр
отримує типове значення, збережений запит має всі. Без `plan` запит, правила й результат такі, як були.
Помилки 422: `body.plan.id` (невідомий або не пропонується сетапом), `body.plan.parameters.<назва>`.

- `GET /setups` має ще `plans`: `id`, `name`, `short` (назва після формації, `{параметр}` — місце числа),
  `choice` (назва у списку цілей, з такими самими місцями чисел), `description`, `through_close` (чи тримати через закриття ринку), `parameters` (`name`, `label`, `note`, `default`,
  `minimum`, `maximum`, `words`) і `reasons` — чому вхід може не стати угодою.
- `target_long` і `target_short` плану — де ціль, одним реченням після слів «Ціль — ». Місце `{параметр}` займає
  слово з `words`: по одному на кожне значення від `minimum` до `maximum`; порожній список — саме число.
- Рядок сетапу: `plans` — id планів, які він пропонує; `formation` — `name` і `description` без власної
  цілі сетапу, `entry_long` і `entry_short` — коли входимо в кожному напрямку, `stop` — де стоп (після слів
  «Стоп — »), або `null`. Форма показує ці тексти, а не складає свої.
- `uses` сетапу й плану: `setup_timeframe` і `swing` — чи можуть таймфрейм сетапу та свічки Swing змінити його входи
  (сетап) або рівні угоди (план) за тих самих чисел у параметрах. Для запуску поле діє, якщо `true` хоч в одного з них;
  без плану ціль — Swing сетапу, тож Swing діє завжди. Форма не показує поля, яке не діє: замість таймфрейму сетапу
  надсилає таймфрейм входу, замість Swing — типові числа. Запитів це не обмежує: сервер приймає всі дозволені значення.
- План — модуль у `domain/plans` і рядок у реєстрі. Механізм, API, звіт і форма не знають назв планів.

Результат із планом має `trades` і не має `comparison`: частка цілі рахувалася б з іншим стопом. `summary` та
події ті самі, що без плану. Поля `trades`:

- `entries`, `trades`, `no_trade` (причина → кількість), `median_stop_pips`, `pip_points`,
  `nights` (`trades` — угоди, що перейшли 17:00 Нью-Йорка, `nights` — скільки таких меж), `rules`, `profile`.
- `gross` — до витрат, `net` — після спреду: `ends` (`target`, `stop`, `time`, `market_closed`, `unknown`),
  `doubtful` (стоп і ціль в одній хвилині, пораховано збитком), `known`, `mean_r`, `median_r`, `profitable`,
  `mean_win_r`, `mean_loss_r`, `worst_r`, `without_best` (без 1% найкращих, щонайменше без однієї),
  `unknown_as_loss_r`, `quarters` (за розміром стопа), `extra_costs` (`pips` на всю угоду → `mean_r`),
  `break_even_pips` — скільки ще піпсів витримує середній результат.
- `net` має ще 95% інтервал середнього (`mean_ci_low_r`, `mean_ci_high_r`, `mean_ci_reason`) і `against_random`:
  `pairs`, `random_ends`, `random_mean_r`, `difference_r` з інтервалом — головне число.
- `net.reserve` — `pips` (`"0.5"`) і `mean_ci_low_r`: нижня межа середнього після ще стількох піпсів витрат на кожну
  угоду; `null` без інтервалу. «Так, заробляє» — лише коли і `mean_ci_low_r`, і ця межа вищі за нуль. Показані середнє
  й межі запасу не мають.
- Інтервал рахується за днями або, якщо угода може тривати добу чи довше, за тижнями: `interval_unit` = `days` чи
  `weeks`, кількість — у полі з цією назвою. Менше 30 — `insufficient_days` або `insufficient_weeks`.
- Без спреду у файлі `net` — `null`, `net_reason` = `no_spread`. На кількох роках досить одного такого року;
  `years_without_spread` називає їх.
- `random_per_trade` — до 1000 випадкових входів тієї самої години, перші можливі в незмінному порядку; якщо можливих
  менше, беруться всі. `few_random_candles` — угоди, що мають менше `random_at_least` (100) можливих: їх не порівняно.
- `profile` — за якими правилами пораховано запуск:

| `profile` | Запуски | Інтервал середнього й різниці з випадковими | Випадкових | Тижні |
|---|---|---|---|---|
| `same-hour-1000-possible-r-bootstrap-t-2000-p2.5-p97.5-min30-v2` | нові, з HONEST-01 | bootstrap-t: кожне повторне середнє міряється власною похибкою; межі не виходять за найгіршу й найкращу угоду | до 1000, від 100 | строк від доби |
| `same-hour-100-possible-r-bootstrap-2000-p2.5-p97.5-min30-v1` | збережені раніше, не перераховуються | перцентилі | рівно 100 | строк довший за добу |

  Старі запуски не мають `reserve` і `random_at_least`: для них «Так» — коли `mean_ci_low_r` вище нуля. Різниця груп і
  порівняння двох запусків в обох профілях — перцентилі.

Числа — рядки: R з 12 знаками, піпси стопа з 4. На кількох роках рядок `years` має свій `trades` без
`evidence_sha256`. З шарами група `context` має `entries`, `trades`, `median_stop_pips`, `net` (`known`,
`mean_r`, `against_random`) і `net_reason`, а `match_minus_other` — `difference_r` з інтервалом.

Правила ціни: вхід — перша ціна не раніше за рішення, не пізніше ніж через 5 хв і до кінця строку угоди. Ціна рівно
в кінці строку вже запізнилася: причина `no_quote`, а випадковий вхід замінюється іншим. Ціни файлу — Bid,
Ask = Bid + спред тієї самої хвилини. Купівля після спреду входить за Ask, продаж за Ask виходить, тож
може завершитися інакше, ніж до витрат. Стоп не більший за спред — угоди немає.

Доказ — файл запуску `trades.jsonl.gz`, один і для кількох років, до 128 МіБ: рядок на вхід із ціною, спредом,
рівнями, обома виходами в пунктах або причиною, чому угоди немає. Він входить у manifest, перевірку
резервної копії та звіт.

`GET /history`: рядок із планом має `plan` і `trades` (`trades`, `after_spread`, `mean_r`, `mean_ci_low_r`
і `mean_ci_high_r` — збережені межі середнього після спреду, `null` без спреду чи без інтервалу, `difference_r`
з межами; у нових запусків зі спредом ще `reserve_ci_low_r` = `net.reserve.mean_ci_low_r`),
а `reached` і `comparison` — `null`. План із параметрами — частина варіанта в `/trials` і правил фінальної перевірки.

##### `hours`, `context_required` · умови входу

Обидва поля необов'язкові й діють лише разом із `plan`. Без них запит, файли й числа ті самі байт у байт.

- `hours`: `{"city": "london", "start": "08:00", "end": "17:00"}`. `city` — `london` або `new_york`, час — місцевий,
  з урахуванням літнього. Момент рішення про вхід — не раніше за `start` і раніше за `end`. Якщо `end` менший за
  `start`, вікно переходить через північ. Вікно діє лише на вхід: угода закривається за планом.
- `context_required`: `true` — входити лише тоді, коли виконано всі шари `context`. `false` дорівнює відсутності поля
  й не зберігається.
- Відмови 422:

| Поле | `reason` | Причина |
|---|---|---|
| `body.hours` | `hours_need_plan` | немає `plan` |
| `body.hours.end` | `hours_are_equal` | початок і кінець однакові |
| `body.hours.end` | `hours_shorter_than_entry` | вікно коротше за свічку входу |
| `body.context_required` | `required_context_missing` | немає `context` |
| `body.context_required` | `required_context_needs_plan` | немає `plan` |

- Кожен вхід — угода або одна причина в `trades.no_trade`, у такому порядку: `outside_hours`, `condition_not_met` (хоч один
  шар `other`), `condition_unknown`, далі причини плану. Перша є лише з `hours`, дві наступні — лише з `context_required`.
- Випадкові входи виконують ті самі умови у свій момент рішення й за своєю ціною. З `hours` вони тієї самої місцевої
  години цього міста, без нього — години UTC.
- З `context_required` результат має `context.layers` без `groups` і `match_minus_other`, поля `both` немає: порівнювати
  нема з чим. Доказ `context.jsonl.gz` той самий.
- Випадки, `summary`, події й `spec_id` не змінюються.
- У `/trials` інші години або інша обов'язкова умова — інший варіант. Шар, який лише ділить входи, і той самий шар як
  обов'язковий — один варіант. Фінальна перевірка має ті самі `hours`, `context` і `context_required`, інакше `final_mismatch`.
- Рядок `GET /history` має `hours` і `context_required`, якщо вони є в запиті.

##### `level_hours` · рівень із заданих годин

Поле має лише сетап, чий рівень — найнижча (Long) або найвища (Short) ціна заданих годин із тінями свічок: у каталозі
це `session-sweep-reclaim-v1`. Інші запити, події й результати поля не мають, їхні байти ті самі.

- `level_hours`: `{"city": "tokyo", "start": "09:00", "end": "17:00"}`. `city` — `london`, `new_york` або `tokyo`, час
  місцевий, з урахуванням літнього (Токіо годинник не переводить). `start` входить, `end` — ні; якщо `end` менший
  за `start`, вікно переходить через північ. Це не `hours`: ті обмежують вхід і Токіо не мають.
- `GET /setups`: `level_hours` — типові години сетапу або `null`, якщо рівень не з годин. Запит називає їх завжди.
- Відмови 422:

| Поле | `reason` | Причина |
|---|---|---|
| `body.level_hours` | `level_hours_required` | сетапу потрібні години |
| `body.level_hours` | `level_hours_not_used` | рівень сетапу не з годин |
| `body.level_hours.end` | `hours_are_equal` | початок і кінець однакові |
| `body.level_hours.end` | `hours_shorter_than_entry` | вікно коротше за свічку входу |
| `body.level_hours.start` або `.end` | `hours_split_a_candle` | вікно не складається з цілих свічок входу |

- `zone_tf_s` — до 8 год; день і більші дають 422. На рівні він не впливає: від нього залежать типове
  `reclaim_bars`, ціль `setup-swing-v1` і найменший старший таймфрейм. `sweep_bars` сетап не має.
- Рівень відомий, коли відома остання свічка вікна. Свічка, відкрита раніше, його не знімає; якщо ціна вже за
  рівнем — `invalidated`, `taken_before_known`. Рівень діє до кінця наступного вікна, яке за календарем
  відкрите повністю, разом з останньою його свічкою; далі — `expired`, `not_swept`.
- Перша подія випадку має `reason` = `hours_ended`, `level` (ціна й перша свічка, що її торкнулася) і `window`
  (`start_us`, `end_us`) — вікно рівня.
- `summary.level_windows`, також у кожному році: `total`, `levels` і `without` — вікна без рівня за причиною. Причина одна,
  у такому порядку: `closed` (частину вікна ринок закритий), `not_loaded`, `gap` (пропуск понад 5 хв), `no_quotes` (жодного
  котирування). Повністю закрите вікно не рахується. `total` = `levels` + сума `without`; загальне = сума років.
- Вікно належить періоду, у якому стала відома остання його торгова свічка. Рівень грудня, що чекає в січні,
  є вікном старого року.
- Свічок `zone_tf_s` рушій для такого сетапу не читає: `source.grids` має лише таймфрейм входу. Поріг 90% діє для нього.
- Інше місто, початок чи кінець — інший `spec_id` і варіант у `/trials`; у фінальній перевірці — `final_mismatch`.
- Рядок `GET /history` має `level_hours`, якщо вони є в запиті.

##### `GET /history/{id}/cases` · список випадків

Лише читає: нічого не рахується наново й не зберігається, лічильник спроб не змінюється. Один випадок — один рядок,
також коли він переходить через межу року. Виняток — вибрані роки, між якими є торги: випадок, що чекав крізь них,
результат рахує в обох, тому рядків два, обидва з `repeated: true`.

Запит: `group`, `step`, `reason`, `year` — фільтр, `cursor`, `limit` 1–50 (типово 50). Без `group` діє перша група.
Значення, якого в запуску немає, — 422. Курсор належить одному запуску, фільтру й порядку, інакше 400 `invalid_cursor`.

`order` — порядок угод за результатом: `worst` від найгіршої, `best` від найкращої; без нього рядки йдуть від найдавнішого.
Сортуються всі угоди фільтра, а не сторінка, за точним, не округленим R тієї сторони, яку показує `after_spread`. Однаковий R
— за часом, угоди з невідомим результатом — завжди в кінці. Порядок є лише в групі `trade`, в інших — 422.

- `groups` — групи запуску. З планом: `trade`, `no_trade` (вхід, який не став угодою), `no_entry`; без плану: `entered`,
  `no_entry`. Кожен випадок рівно в одній.
- `after_spread` — який результат показують `reason` і R угод: `true` після спреду, `false` до витрат, бо спреду
  в даних немає, `null` без плану.
- `counts` — рядки `group`, `step`, `reason`, `year`, `cases` для всього запуску, лише ненульові. `reason`: в угоди — `end`
  плану; у `no_trade` — ключ `trades.no_trade`; інакше — кінцевий стан або `censored`. `step` має лише `no_entry` — крок, на
  якому випадок зупинився.
- Рік рядка — календарний рік UTC показаного часу; мить рівно в кінці року належить цьому року. Випадок, що
  сформувався до першого вибраного року й не ввійшов, має рік своєї появи.
- `group`, `total`, `offset`, `rows`, `next_cursor` — сторінка фільтра від найдавнішого рядка або за `order`; `server` — сервер, чий
  годинник показує час `server`.

Рядок: `candidate`, `group`, `step`, `reason`, `at`, `level`, `zone`, `pivot`, `window`, `entry`, `trade`, `steps`, `layers`,
`merged_into`, `repeated`. Кожен час — `us` (UTC) і `server` (годинник сервера з профілю даних, без зсуву).

- `at` — вхід, для угоди й спроби входу з котируванням — хвилина входу; без входу — поява випадку.
- `entry` — `at`, `price`, `stop`, `target`, `stop_pips`, `spread_pips`; невідоме — `null`. Рівень `stop` — плану, без плану
  — сетапу.
- `trade` — `nights` і результати `gross` та `net` (`null` без спреду): `end`, `at`, `price`, `r` (12 знаків, без відомого
  результату `null`), `doubtful` — стоп і ціль в одній хвилині.
- `steps` — події сетапу: `state`, `candle` (початок свічки), `known` (коли стало відомо), `close`. З планом — лише до
  сигналу: угода завершується за планом, тому пізніша власна ціль сетапу не показується.
- `layers` — `timeframe_s`, `condition`, `state` старших таймфреймів на момент входу; `merged_into` — `null`,
  якщо спільного входу не було; інакше `listed`, `level`, `zone` випадку, що взяв цей вхід. `listed: false` — його в журналі
  немає: `v1` рахує із запасом до періоду (року), але зберігає лише випадки, що з'явилися в ньому; тоді `level` і `zone` —
  `null`. У `v2` такий випадок у журналі є завжди, його відсутність — `study_unavailable`.

Перед відповіддю запуск перевіряється за manifest, а перелічені рядки — за збереженим результатом: випадки, стани, входи,
відмови, завершення й середній R, також за роками. Розбіжність або пошкоджений файл — `study_unavailable`.

##### Порівняння двох запусків із планом

Обидва запити лише читають: нічого не рахується наново й не зберігається, лічильник спроб не змінюється.

- `GET /history/{id}/comparable` — `reason` і `runs`: збережені запуски, які можна порівняти з цим, рядками історії.
  Спершу того самого сетапу, нові згори. `reason` (`final` або `no_plan`) — чому цей запуск не порівнюється взагалі.
  Пошкоджених запусків у переліку немає.
- `GET /history/{id}/comparison/{other_id}` — `reason` і `comparison`; одне з двох завжди `null`. Порядок id не має
  значення: `was` — збережений раніше, `became` — пізніше.

| `reason` | Чому порівняння немає |
|---|---|
| `final` | один із запусків — фінальна перевірка |
| `no_plan` | один із запусків без плану угоди |
| `other_instrument`, `other_direction` | інший інструмент або бік |
| `other_period` | інші роки або відрізок; один цілий рік дорівнює відрізку з тими самими межами |
| `other_data` | інша серія або ревізія даних |
| `same_variant` | повтор або відмінність лише в шарах, які ділять входи |

Поля `comparison`:

- `was`, `became` — рядок історії й `result`: збережені `trades` цього запуску.
- `changes` — лише те, що відрізняється: `field` (`setup`, `zone_tf_s`, `observation_tf_s`, `parameter`, `plan`,
  `plan_parameter`, `hours`, `context`, `level_hours`), `name` параметра або `null`, `was`, `became`. Параметри — розв'язані значення;
  `null` — у цього сетапу чи плану такого параметра немає. `hours` — поле запиту або `null` (весь день), `context` —
  обов'язкові шари або `null`, `level_hours` — поле запиту або `null` (рівень не з годин). Строк рівня в годин і в Swing
  різний за суттю, тому в такій парі `sweep_bars` серед відмінностей немає.
- `difference` — головне число: середній R після спреду всіх угод `became` мінус середній R усіх угод `was`;
  `against_random` — те саме для «угода мінус її випадкові входи». Обидва мають `difference_r`,
  `difference_ci_low_r`, `difference_ci_high_r`, `difference_ci_reason` і кількість днів або тижнів кожного
  запуску (`was_days`, `became_days` або `was_weeks`, `became_weeks`).
- `verdict` — `better`, `worse`, `no_difference` (інтервал містить нуль), `not_enough` (інтервалу немає) або `null`
  без спреду. `became_interval` — де інтервал самого `became` після спреду, без запасу `net.reserve`: `above_zero`,
  `below_zero`, `includes_zero`, `no_interval`.
- `unchanged` — `true`, лише коли в обох запусках ті самі угоди й хоч одна є: попарно збігаються мить рішення, рівень стопа
  сетапу, стоп і результат (завершення та пункти) до витрат і після спреду, також в угод із невідомим кінцем. Рівність
  середніх цього не означає.
- `groups` — опис без інтервалу: `common` (`trades`, `was_mean_r`, `became_mean_r`), `removed` і `added` (`trades`,
  `mean_r`). Угода спільна, якщо збігаються момент рішення й рівень стопа сетапу, а не плану. Лише угоди з відомим
  результатом: `common` + `removed` — усі такі угоди `was`, `common` + `added` — усі такі `became`.
- `sum_r` — сума R кожного запуску, не рахунок. `years` — `null` для одного періоду, інакше `rows` (`year`, `was` і
  `became` з `known` та `mean_r`, `difference_r`), `compared` і `better` — у скількох роках `became` краще.
- `after_spread`, `reason`: без спреду хоч в одного — `false` і `no_spread`. Тоді головних чисел немає, а
  `groups`, `sum_r` і `years` — до витрат.
- `tried` — `setup` і `variants` з `/trials` для кожного сетапу пари.

Дні або тижні вибираються разом для обох запусків; якщо один рахує тижнями, то й порівняння. Якщо хоч один запуск нового
профілю, строк рівно в добу теж дає тижні; два старі порівнюються, як раніше. Seed інтервалу залежить від
інструмента й періоду, не від порядку: зворотний порядок дає ті самі числа з іншим знаком. Менше 30 днів
(тижнів) хоч в одного — інтервалу немає.

Перед розрахунком обидва запуски перевіряються за manifest (`study_unavailable`). Числа кожного запуску й
кожного його року рахуються з доказів ще раз і мають точно збігтися зі збереженими, інакше 409
`hypothesis_variants_mismatch`.

##### `GET /history`, `GET /history-groups` · фільтр списку запусків

`GET /history` приймає ще `setup` (id сетапу), `symbol` і `result`: `r` — запуск із планом, тобто з угодами в R;
`other` — без плану; `damaged` — збережений файл не читається. Умови діють разом. Без них відповідь та сама, що й раніше.

- Порядок, `after`, `limit` і `next_after` ті самі: фільтр не дає ні пропуску, ні повтору між сторінками. `after` може
  бути будь-яким збереженим запуском.
- Невідоме значення `result` — 422. Сетап або пара без запусків — порожній список.
- Сетап і пара пошкодженого запуску невідомі, тому з `setup` чи `symbol` його в списку немає.

`GET /history-groups` приймає `setup` і `symbol`:

- `setups`, `symbols` — що є серед усіх читабельних запусків, незалежно від фільтра.
- `counts` — `r` і `other` для вибраних фільтрів, `damaged` — завжди всі пошкоджені. Без фільтрів сума дорівнює
  кількості збережених запусків.

Ознаки бере той самий лічильник, що й `/trials`: він читає кожен збережений запуск один раз. Якщо файл пошкодили вже
після цього, до перезапуску сервера запуск лишається у своїй групі, а його рядок має всі поля `null`.

##### `GET /trials` · лічильник спроб

`setups` (рядок на сетап) і `total`: `variants`, `checks`, `above_zero`, `below_zero`,
`includes_zero`, `no_interval`, `finals`; `unreadable` — лише в `total`. Варіант — сетап,
інструмент, напрям, обидва таймфрейми й розв'язані параметри. Перевірка — варіант плюс період; повтор
її не додає, діє найновіший результат. Двійники — варіанти одного сетапу, інструмента й напряму, що мають спільний період,
і на кожному спільному періоді угоди в них ті самі: вхід, стоп, ціль, завершення й результат до і після спреду. Вони
рахуються як один варіант; запуск без угод двійника не має. Сума чотирьох станів інтервалу дорівнює `checks`.
Фінальні запуски входять лише до `finals`.
Запуск із шарами дає кілька перевірок: сетап без шарів (та сама, що у звичайного запуску), кожен шар і обидва разом;
інтервал шару — різниця групи `match` з випадковими. Його фінальна перевірка рахується раз. Після фінальної
перевірки без шарів можна зробити ще одну з шарами; навпаки — `final_exists`, бо сетап без шарів уже показано.

##### `comparison` · порівняння з випадковими входами

`entries` — кандидати, що отримали ціль; `compared` — ті, що увійшли в порівняння;
`excluded` — решта: `no_stop_distance` (немає відстані до стопа) і `few_random_candles`
(менше `random_per_entry` інших свічок цієї години). `setup` і `random` мають `terminal` та `reached_share`
(`numerator`, `denominator`). `difference_pp` — різниця часток у відсоткових пунктах,
`difference_ci_low_pp` / `difference_ci_high_pp` — її 95% інтервал. Менше 30 днів із входами:
меж немає, `difference_ci_reason` = `insufficient_days`. Медіани відстаней до цілі й стопа —
у ціні, `median_target_to_stop` — їх відношення по входах. `limits` показуємо дослівно.
Десяткові числа — рядки.

`profile` і `random_per_entry` — одна з двох пар:

| `profile` | `random_per_entry` | Запуски |
|---|---:|---|
| `same-hour-100-paired-day-bootstrap-2000-p2.5-p97.5-min30-v2` | 100 | нові, з E3-SEED-01 |
| `same-hour-20-paired-day-bootstrap-2000-p2.5-p97.5-min30-v1` | 20 | збережені раніше, не перераховуються |

Випадкові свічки у `v2` залежать лише від профілю, `instrument_id`, `observation_tf_s`, меж періоду
й часу свічки входу; інтервал — від того самого без часу входу, а для кількох років — від переліку
років замість меж. Ревізія, серія, сетап, напрям, ціль і стоп на вибір не впливають.
У запуску на кількох роках усі рядки й загальний підсумок мають один профіль.

#### Імпорт хвилинних барів MT5 · `/api/v2/fx/m1-import`

Файли беруться з однієї папки `LIQVA_MT5_INBOX` (абсолютний шлях). Пише лише `fx_m1.ingest`:
файл входить цілком або не лишає жодного бара. Шлях папки API не віддає і від клієнта не приймає.

- `GET /files` — `folder` (`ready`, `unconfigured`, `unavailable`), `servers` і `files`: кожен `.csv`
  верхнього рівня з `name`, `size`, `symbol`, `start` і `end` (час сервера з назви), `sha256`,
  `reserved` (зачіпає відкладений рік), `loaded` (сервери, для яких цей файл уже завантажено) і
  `file_id`. Файл, який імпортувати не можна, має `file_id: null` і `reason`: `link`, `size`, `name`,
  `symbol`, `unreadable`. Посилання й завеликі файли не читаються.
- `POST /jobs` з `Idempotency-Key` — `server` і `file_ids` із переліку, від 1 до 1000. `file_id`
  визначає назву й вміст, тож змінений файл — уже інший. Відмови 409: `mt5_files_changed`,
  `mt5_inbox_unconfigured`, `mt5_inbox_unavailable`, `job_busy` (робота вже триває),
  `idempotency_conflict`. Той самий ключ із тим самим тілом повертає ту саму роботу.
- `GET /job` — остання робота цього процесу або `null`. `state`: `running`, `cancel_requested`,
  `cancelled`, `finished`. Файли йдуть за датою початку, стан кожного: `waiting`, `importing`,
  `imported`, `unchanged`, `failed`, `cancelled`. `result` — кількості рядків та ідентифікатори
  ревізії, `error` — `code` і, якщо відомо, `row` (рядок файла) або `time_us` (хвилина UTC).
- `POST /jobs/{id}/cancel` діє між файлами: розпочатий завершується.

Імпорт не займає спільного слота розрахунків. Сховище лише дописується, а розрахунок читає ревізію
зі свого запиту, тому його результат не змінюється.

#### Existing v1 baseline

Фактичні handlers/DTO — `backend/liqva/api/{__init__,contracts}.py`, клієнт `frontend/src/api/client.ts`. Health/bootstrap/session/logout, source-files, imports/jobs/cancel, series/bars, pairs, diagnostics і SPA serving реалізовані. Source/series DTO BTC-only; TF1m/5m/15m, chart/query caps і signed process-local cursors. Original precision/full manifest у Source DTO відсутні. Exact historical v1 details збережені у [archive](../90-History/README.md) та source baseline f0192f1.

Не розширювати literal symbol/fields у v1 так, щоб старий client мовчки приписував BTC одиниці ETH/FX. PIV-01 вводить additive `/api/v2` instrument-aware catalog/data endpoints; старий v1 лишається adapter лише для legacy BTC snapshots до explicit deprecation. Старі revision/cursor contracts не переінтерпретовуються. Після переведення frontend на v2 видалення v1 — окремий reviewed migration, не Big Bang.

PIV-01 PR01 реалізує лише Python types/contracts/read-only mapping/dry-run; жодного нового HTTP endpoint/DTO/client behavior. Additive API/client compatibility нижче — окремий PR02, не результат PR01. Чинний `/api/v1` лишається BTC-only.

#### Target endpoint families

| Milestone | Routes / purpose | Основні rules |
|---|---|---|
| PIV-01/02 | GET instruments, datasets, revisions, quality; POST sync/backfill/import; GET jobs; POST cancel | Instrument/event-kind identities, qualified source IDs/ranges; source URL/path не з UI |
| PIV-03 | POST backup/restore/verify; GET artifacts metadata | Registered destination IDs, new-root restore, explicit job lifecycle, no arbitrary filesystem API |
| PIV-04 | GET bounded inspector bars/features | Decimal strings, price basis, quality/availability/config refs; no million-row responses |
| PIV-05 | POST event-studies/runs; GET runs/events/summaries/comparison/export | Registered definition version; immutable run; outcome computation background |
| PIV-06 | GET strategy versions; POST register local approved code snapshot | Allowlisted source registry, trusted_code flag, lock/code hash, parameter/data requirement schema |
| PIV-08…10 | POST backtests; GET orders/fills/positions/cashflows/equity | Registered strategy+execution profile+dataset refs, seed, preflight result; no real orders |
| PIV-11 | Journal entries/versions/attachments/export | Real trade type explicit, exact costs/currency, immutable attachment IDs and audit history |
| Settings | Effective resource/calendar/scheduler/profile settings | Validated versions, redacted paths/secrets; paid channel disabled until authorization |

API request range `[from_us,to_us)`, no duplicated/unknown parameters, explicit row/page caps, query timeout/cancellation. UI pages adapt new instruments/currencies/time min consistently; multi-year research creates job with bounded output pagination. Cursor binds query + pinned dataset/run version; cross-process persistent research state не залежить від short-lived cursor. Response includes request_id, contract_version, pinned input refs, next_cursor, truncation and typed quality/model status.

Mutating requests session+CSRF, exact Origin; idempotency key hashes body and returns same job after uncertain transport result. «Нова спроба» terminal job rotates once, pending sync guard preserved. Error classes: input/unsupported capability422, revision unavailable410, conflict409, capacity429 with Retry-After, source/network temporary unavailable, resource exhausted explicit; no raw traces/secrets. Missing fees/mark/conversion data повідомляються preflight, не generic successful empty result.

Research outputs stay versioned files; download via authenticated artifact ID with safe headers/content types. CSV text neutralization і exact JSON export; table preview містить bounded rows і totals/missing counts. E1 fixed-null baseline placeholder більше не required новим ABI: optional feature capability negotiation, explicit unavailable reason замість умовного numeric0. Session/scheduler paths не взаємозамінні: headless command uses local process/config trust, browser routes лишають auth boundary.
