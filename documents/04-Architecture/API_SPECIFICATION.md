#### HTTP boundary та API migration v2

27.11.2026. `/api/v1` — наявний M1 contract; нові target routes нижче Proposed для implementation milestones, не існують автоматично. Строгі Pydantic/runtime TS schemas, decimal/large integers/time як strings, opaque IDs і bounded pages зберігаються.

#### Existing baseline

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
