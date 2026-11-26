#### HTTP API v1 — implementation contract

25.11.2026. FastAPI/Pydantic produces OpenAPI 3.1 in implementation; this document is normative scope/semantics. Base `http://127.0.0.1:8765/api/v1`, frontend served same origin. Initial A has no network ingestion API, trading orders or private credentials.

#### Shared encoding and validation

Opaque IDs UUID strings. All Unix microsecond timestamps and exchange event IDs are **JSON decimal strings** (avoid JS integer loss); query params strings parsed server-side bounded int64. Monetary/qty/ratio fields decimal strings, null plus reason for unavailable; never NaN/Infinity. Chart adapters may convert validated display coordinates to Number after range check, but tooltip/export authoritative strings persist. If two relevant adjacent values collapse into the same Number coordinate or conversion is out of range, use numeric table/status without a misleading plot. UTC `[from_us,to_us)`, `from<to`, max query31 days, tf=1m|5m|15m; default limit2000 max5000 bars unless endpoint-specific. /bars, /events та /pairs вимагають from/to на межах TF; /price-bins і observation intervals допускають довільні UTC µs. MAX calendar bounds у DATA_MODEL. E1 bounded history до 10000 попередніх UTC slots; CVD reads pinned prefix (manual ≤31 day) до viewport. Query revision_id optional: resolve current committed revision once and return it; subsequent pages/cursor bind same revision. Deleted/unavailable revision→410, not silently latest.

`revision_id` тут — series-wide snapshot manifest, який посилається на date partitions усіх наявних дат (DATA_MODEL revision scope). Запит до 31 дня й prefix history використовує тільки цю map; відсутні dates стають unknown. Replacement дати створює новий snapshot із reuse незмінених parts; immutable cursors/journal не перемикаються на нього автоматично. `/events` використовує `config_id`, той самий immutable IndicatorConfig ID, що й bars/settings; `rule_version` є полем config, не іншим lookup ID.

Common response envelope `{data,meta:{request_id,series_id?,revision_id?,config_hash?,quality_summary?,next_cursor?,truncated:false}}`. Pagination `next_cursor` opaque base64url canonical payload (endpoint,filters,revision,last_key), signed process-local key generated on start, outside config/exports; restart invalidates old cursors; tampered/mismatched→400. Deterministic keyset ordering, no offset race. Cursor not privilege token. Max HTTP body1MiB (imports reference files, no arbitrary ZIP upload); note10000 Unicode chars; zones ≤1000 stored. User limits return explicit errors, never truncate metrics.

Error `{error:{code,message,details,request_id}}`, plaintext escaped UI; 400 invalid_cursor,401 session_required,403 origin_forbidden/path_forbidden,404 not_found,409 job_busy/revision_conflict/idempotency_conflict,410 revision_unavailable,413 payload_too_large,422 invalid_parameters/bin_limit_exceeded/numeric_out_of_domain,429 capacity_busy with Retry-After,500 internal_error. No stack trace/local path or raw exchange payload in API error. Validation problems include field and bound; source conflict is job failed with safe evidence ID, not HTTP partial success.

#### Endpoints A

| Method / endpoint | Input | Output / semantics |
|---|---|---|
| GET /health | none | minimal {status}; version/schema/worker paths only authenticated diagnostics |
| POST /session/bootstrap | startup_token | 200 HttpOnly session cookie; one-use bootstrap token expires5min; exact allowed Origin; token never in query/log |
| GET /session | authenticated cookie | CSRF token + mode; no secret config |
| POST /session/logout | authenticated cookie + CSRF | 204 revoke cookie/session |
| GET /source-files | market/feed optional | Registered managed-inbox sources: file_id,name,size,schema,sha256 status; API cannot scan arbitrary paths |
| POST /imports | source_file_ids[], declared market/feed, normalizer_version; Idempotency-Key | 202 job; same key+same body→same job; same key different body→409. Рівно один daily source ID/job у v1; one active writer job, max4 pending |
| GET /jobs/{job_id} | UUID | state,phase,progress_rows,total_estimate nullable,warning/error code,created/heartbeat; progress not exact completion claim |
| POST /jobs/{job_id}/cancel | empty JSON | 202 cancellation_requested; terminal immutable state returns current state, no rollback committed data |
| GET /series | market/feed optional | Available committed series/revisions, coverage intervals, metadata units, source/granularity. A defaults Spot raw + Perp raw; agg separate |
| GET /series/{id}/bars | from_us,to_us,tf,revision_id,config_id?,cursor,limit | sorted bars with exact open/high/low/close,quote_volume,Buy/Sell/V/Delta/Delta%/CVD/E1/quality and raw execution_count or agg event_count; viewport doesn't reset CVD or E1 history |
| GET /series/{id}/price-bins | from_us,to_us,bin_ticks,grid_version,revision_id,limit | ≤500 default, max2000 rows; grid_version,bin bounds and exact sums,coverage. Too many bins→422 with suggested_min_bin_ticks; don't return top bins |
| GET /series/{id}/events | from_us,to_us,tf,config_id,revision_id,cursor,limit | E1 markers with causes, available_at_us/observed_at_us, config/revision; default100/max1000; event unavailable isn't false |
| GET /pairs | spot_series_id,perp_series_id,from_us,to_us,tf,spot_revision_id?,perp_revision_id?,spot_config_id?,perp_config_id? | max2000 paired bars, independent fields,shared mask,opposite_delta. Invalid pair identity→422. No sum CVD/no nearest-future match |
| GET /indicator-configs | none | versioned presets including E1 N60,k2,F0, TF1m; optional5/15, UTC CVD, zero baseline policy |
| POST /indicator-configs | immutable config, name | 201 config hash; N 1..10000, k decimal >0 and <=100, F>=0 within DECIMAL(38,8), k and F scale≤8; arbitrary untested configs carry experimental label |
| POST /zones | series_id,grid_version,lower,upper,known_at_us,method | 201 versioned zone; lower<=upper and correct grid. Store known_at/method at creation; retrospective/causal eligibility checked when a zone is evaluated at a pinned touch/replay cutoff |
| GET /zones | series_id | bounded list w/version |
| GET /zones/{id}/touch | revision_id, to_us | first ordered trade inside inclusive [L,U] від known_at до to_us, max 24h; returns touched/no_touch/unknown with reason, mode & causal eligibility |
| POST /observations | series[{series_id,revision_id,config_id}],interval,zone_id?,bins{grid_version,bin_ticks}?,conclusion,note,Idempotency-Key | 201 immutable evidence snapshot generated by backend. Client cannot supply authoritative numerical evidence |
| GET /observations | cursor,limit100/max500 | journal summaries |
| GET /observations/{id} | UUID | snapshot+note versions/provenance/checksum |
| PATCH /observations/{id}/note | note,expected_version | new note version; stale expected→409; numeric evidence immutable |
| GET /observations/{id}/export | format=json|csv | attachment; canonical numbers/provenance; CSV injection neutralized for free text =,+,-,@; full JSON checksum authority |

Initial series can include existing research days but backend only indexes explicitly imported managed copies/sources. Rights policy `research_only` is displayed; API doesn't assert real-trading permission.

IndicatorConfig required schema: `{name,tf:"1m",e1:{n:60,k:"2",floor_base:"0",zero_baseline:"unavailable",comparator:"gte"},cvd:{reset:"utc_day"},rule_version:"v1"}`. Config POST accepts tf1m/5m/15m, reset utc_day|manual in A, session in B only; anchor_us required for manual; unknown fields reject422, no hidden coercions. Immutable config_id UUID and canonical SHA256 returned. Price-bin grid is metadata_version or explicit versioned research_grid with assumed_grid=true; API returns that label so rendering cannot imply historical exchange precision.

Bars page includes complete requested interval rows including unknown/excluded placeholders; `next_cursor` means more rows, not partial calculations. Price-bin summaries are all-or-error, no cursor partial total. Pairs over2000 time slots returns422 range_too_large; frontend requests bounded viewport. For observations, all series/revision/config tuples validated server-side and canonical interval is supplied as `{from_us,to_us}`. Zone known_at later than first trade touch marks snapshot `causal_eligible=false`; creation alone cannot establish historical knowledge.

Price bins bounded to 24h raw interval; if any intersecting quality span is unknown/excluded, return unavailable with reasons and null totals, without claiming conservation for a partial sample. Grid resolution is explicit and versioned. The `limit` is an occupied-bin capacity bound for A table: if required bins exceed min(requested limit,2000), return422 bin_limit_exceeded, never partial totals. Zone method enum exactly `manual_retrospective|manual_prospective`; created_at_us assigned by server, declared known_at_us retained with method. A retrospective method always causal_eligible=false. Local A supports retrospective annotations; prospective may only be labelled simulated causal with immutable preregistration before a fixed replay starts plus committed known_at/cutoff/reference. A backdated field alone cannot enable it. B real-time evidence uses stored actual recorded availability.

Source registry bootstrap: operator configures local readonly source_roots or copies an input into app managed inbox; startup/explicit local CLI catalogue refresh hashes/schema-registers files before GET /source-files. No arbitrary path registration HTTP endpoint. Changes during hashing/import cause source_changed failure; filenames alone never select market/schema.

GET /diagnostics is authenticated and returns bounded worker/queue/cache/disk/log counters, sanitized effective config, dataset integrity summaries and readiness reasons. GET /health is unauthenticated minimal liveness; authenticated diagnostics reports operational readiness separately, without exposing filesystem paths. A job progress uses GET /jobs polling, no SSE requirement.

All API endpoints above including session/bootstrap are under `/api/v1`; `/bootstrap` is a static SPA entry route. Підтримуваний M1 development/runtime використовує Vite build і backend static assets; static fallback serves `/bootstrap` from `127.0.0.1:8765`. Cookies Path=/, HttpOnly SameSite=Strict; use same-origin fetch, token fragment removed with history.replaceState immediately after read, no token in query or logs. Session bootstrap must reject cross-site Origin before token exchange.

Operational backup/restore/retention are local CLI actions under DEV-13, with preview and pin checks; no HTTP destructive admin action in A.

#### Request and response examples

`POST /imports`, body:

```json
{"source_file_ids":["00000000-0000-4000-8000-000000000001"],"market":"spot","feed":"raw","normalizer_version":"v1"}
```

`GET /series/{id}/bars?from_us=1794873600000000&to_us=1794873660000000&tf=1m`, conceptual response:

```json
{"data":[{"start_us":"1794873600000000","end_us":"1794873660000000","open":"100.00000000","high":"100.00000000","low":"100.00000000","close":"100.00000000","quote_volume":"600.0000000000000000","buy_base":"5.00000000","sell_base":"1.00000000","volume_base":"6.00000000","delta_base":"4.00000000","delta_percent":"66.666666666667","cvd_base":"4.00000000","segment_id":"seg-1","partial_start":false,"execution_count":"3","aggregate_event_count":null,"e1":{"value":null,"reason":"insufficient_baseline"},"quality":{"coverage":"complete","lifecycle":"final","integrity":"ok","baseline":"insufficient"}}],"meta":{"request_id":"req-1","series_id":"series-example","revision_id":"revision-example","config_hash":"sha256-example","next_cursor":null,"truncated":false}}
```

Example metadata IDs are illustrative labels; actual IDs UUID. `coverage=complete` requires named import validation and source manifest, not synthetic event count. Empty covered bar has volume0, delta0, percent null reason zero_volume; unknown bar metrics null with unknown reason; caller never guesses.

#### B-S extensions — not required for A

POST /sessions accepts allowed series identities and feed profile, not arbitrary URL; session start blocked unless research/live source policy explicitly enabled after applicable gate. GET /sessions/{id}, POST /sessions/{id}/stop; one session, max2 market sockets+controlled recovery requests. Perp live agg is new series, not replacement of raw historical series.

GET /stream?session_id= returns SSE event types: session_status,bar_updated,event_added,event_retracted,revision_invalidated,quality_changed,reset_required. Each event has monotonically increasing **string** event sequence, emitted_at_us, session_id,series_id,revision_id,payload. SSE wire id is runtime epoch + sequence; sequence string monotonic per epoch. Last-Event-ID uses ring (1000 messages or 5min); missing epoch after restart, expired or unknown sequence → reset_required and refetch pinned snapshot. SSE is UI invalidation channel, not durable market event ledger. Heartbeat15s. Slow client bounded queue1000; disconnect/reset, never unbounded memory. Reconnect with exponential backoff1..30s jitter; market WS retry logic remains backend-owned. A never requires SSE for job completion.

B replay API is Future: no unbounded raw-trade export. A historical review uses finalized bars and selected price bins; no tick replay speed slider in A. Technical replay tests use deterministic sorted prefix input offline, not HTTP per trade. If later POST /replays introduced, it must use immutable revision, clock semantics, bounded window, prefix-causal policy and separate design issue.

#### Security and HTTP lifecycle

Bind loopback only. Production browser canonical origin `http://127.0.0.1:8765`; Host exact allowlist and reject untrusted Origin; no wildcard CORS. Startup generates random one-use token through the local interactive launcher (never service/access logs, or stdout captured by log sinks); launcher opens fragment URL only on explicit option, else gives it only to interactive operator. Frontend removes fragment before the POST /session/bootstrap exchange, then obtains HttpOnly SameSite=Strict session cookie (Secure=false only local HTTP; future remote HTTPS requires Secure). CSRF token from authenticated GET /session for all state-changing methods; frontend memory only. Initial bootstrap valid token+Origin; API read endpoints also require session except /health and static assets. No state-changing GET. Expired startup token or cleared session can be reissued through restarting the local launcher; the HTTP API does not mint unauthenticated replacements. No remote image/HTML in journal, no raw HTML rendering. M1 development використовує той самий built UI origin127.0.0.1:8765; Vite dev/proxy workflow не налаштований і не є підтримуваним запуском. Backend --dev лише додає exact5173 Origin до allowlist, сам по собі proxy не створює. Do not mix localhost and127.0.0.1 or use cross-origin cookie requests. Browser security tests cover malicious external origins and DNS rebinding Host.

Source file discovery only configured `source_roots`/managed inbox through server config, resolved absolute path containment including symlinks; user input is registered file_id. Export Content-Disposition sanitizes name; no user-selected arbitrary destination. Read deadlines trigger DuckDB interrupt. Slot/revision pin/temp stay held until worker exits, including HTTP cancellation. Initial query deadline 30s; imports background. Exceed resource bound→clear retry/error, not silent partial response. Logs use request_id/job_id, redact token/cookies and raw note.

#### Acceptance mapping

FR01→series identity everywhere; FR02→bars exact sums; FR03→zones known_at; FR04→events configs/prefix; FR05→quality/revision/error; FR06→bounded price-bins conservation; FR07→observations snapshot/export; FR08→pairs mask; FR09 B→sessions/recovery/SSE. Test contract generation/schema and decimal serialization before frontend charts. Product OpenAPI in implementation must match this table or update ADR/backlog before incompatible change.

#### Деталі API для послідовної реалізації

DEV-07 уточнення: до DEV-09 `config_id` явно відхиляється як `422 unsupported_config`; omission resolve versioned built-in TF/UTC-day CVD config hash, E1 `not_enabled`. `409 query_cancelled` означає interrupt/deadline без часткових metrics. Таймер native query30s та HTTP disconnect викликають interrupt; shared slot/connection належать worker до фактичного close. `/series` повертає bounded identity/range/date_count/availability summary; детальний qualification/provenance міститься у hash-checked snapshot manifest. Повні source intervals у metadata не дублюються на кожний list response.

- DEV-07 M1 endpoints: session, health/diagnostics, source-files, imports, jobs, series та bars. Bars повертає e1={value:null,reason:"not_enabled"} до DEV-09. DEV-08 додає /pairs і дві незалежні panels, DEV-09 config/events, DEV-10 bins/zones/touch, DEV-12 observation/export. Unimplemented routes відсутні в published OpenAPI кожного зрізу.
- Для /bars та /events параметр tf має збігатися з immutable config.tf; якщо config опущено, resolve built-in default для відповідного TF. Conflicting TF/config →422; cursor bind effective config, revision(s), mask, endpoint, filters, limit, order, query key. /events order за замовчуванням bars end descending; ratio sort обирається явно й сортує exact rational ratio, ties by end descending та stable event ID. Meta повертає counts eligible/unknown/warmup за запитаним range, без плутанини empty vs no eligibility.
- /pairs приймає рівно дві independent identities, перевіряє джерело/market/symbol та tf. Для paired CVD обидва configs мають ту саму reset policy/anchor, інакше 422. Після paired mask незадоволений слот повертає opposite_delta:null; zero sign у covered pair → false. Meta повертає обидва pinned revision IDs, configs і mask_version. Descriptive correlation/price basis лишаються research поза A contract.
- Touched означає, що coverage від known_at до trade включно verified, а touch визначив порядок (T,numeric ID). No-touch вимагає verified coverage всього searched range; gap перед кандидатом → unknown. A передає pre/contact/post як явно обрані half-open intervals; жоден post interval не causal available до його end.
- POST observation: 1–2 matched unique series/revision/config tuples, bounded canonical interval, optional zone з одного tuple, required user conclusion та plain note. Backend pins revisions і фіксує exact interval totals/quality, source/unit, config and reasons, а також вибраний bounded bin result, якщо користувач ввімкнув його через grid_version/bin_ticks. Невалідний (series,revision,config) →422. Snapshot canonical checksum excludes generated ID/timestamps/notes; artifact checksum covers full export. Note versions незалежні. JSON is authoritative; CSV preserves exact numeric strings and neutralizes dangerous leading formula prefix after leading whitespace/control characters for free text.
- Security: exact Host (including configured port) на всіх routes, allowlisted Origin якщо надіслано; для browser mutations Origin обов'язковий, exact і звіряється до body exchange, JSON Content-Type та CSRF (крім bootstrap із token). Reject cross-origin fetch metadata where present; майбутній Vite proxy мусить зберігати Origin і відправляти backend Host; ignore untrusted forwarded headers. Use restrictive CSP and frame-ancestors none, Referrer-Policy no-referrer, Cache-Control no-store for authenticated/bootstrap responses. API docs/debug endpoints вимкнено у local release. Journal links display-only or HTTPS allowlist via explicit user click.

#### M1 review — cumulative domain та pair ownership

CVD output має той самий signed DECIMAL(38,8) domain, що Delta. Precision100 — робочий exact context, а не розширений output domain. Import перевіряє trades/products та всі materialized 1m/5m/15m sums/casts. Cumulative prefix перевіряється на read для конкретного pinned revision/TF/anchor/paired mask; overflow будь-де у prefix → весь запит 422 numeric_out_of_domain, без partial data, null/unknown, округлення чи clamp. UTC-day overflow і manual-anchor overflow мають однаковий typed contract; коротший допустимий anchor може мати валідний результат. M1 /pairs підтримує тільки UTC-day anchor, config/manual pair anchors ще не увімкнені.

Один heavy slot належить усьому pair worker: resolve/pin, обидва native reads, shared mask, paired CVD та cleanup. Обидва reads використовують один QueryControl/deadline; standalone CVD не обчислюється до shared mask. HTTP cancellation/disconnect/timeout не звільняє слот до виходу worker.
