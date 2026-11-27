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
