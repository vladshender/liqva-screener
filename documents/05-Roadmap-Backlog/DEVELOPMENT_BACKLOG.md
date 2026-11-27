#### Development Backlog — Codex-ready

##### UI-1 — затверджений Penpot M1 frontend

27.11.2026 · **ЗАВЕРШЕНО за отриманим focused independent PASS від PO**: F1/F2 закриті на code `53d3d49`, перевірений HEAD `17e58e5`, нових продуктових змін немає. [PR CI45954048364](https://github.com/vladshender/liqva-screener/actions/runs/45954048364) SUCCESS Windows+Linux. PO авторизував doc-only завершення та merge commit [PR2](https://github.com/vladshender/liqva-screener/pull/2); [receipt](../07-Implementation/UI-1.md). Release gates performance/reconciliation/restore/PO utility/A/B лишаються відкритими. Після merge/remote verification STOP; DEV-06/09 та інші features не починати. Нижче історія findings/delivery.

27.11.2026 · Focused independent review **NEEDS FIX**: import recovery та retry/idempotency; прямий PO follow-up дозволив вузький fix у тому самому PR2. Fix `53d3d49`,20 Vitest/7 Playwright/build/strict typecheck PASS; [PR CI45954048364](https://github.com/vladshender/liqva-screener/actions/runs/45954048364) SUCCESS Windows+Linux. **Focused re-review pending**, не PASS незалежного review. [Оновлений receipt](../07-Implementation/UI-1.md). Наступні features не авторизовані; нижче історичний initial delivery.

27.11.2026 · **Implemented / PASS local**, [issue1](https://github.com/vladshender/liqva-screener/issues/1), branch `feat/ui-01-penpot-m1` від `origin/main5800c61`. Затверджені D3.2 frames11–16/anatomy10; frontend shell/Data/Lab/charts/exact/states/accessibility. AC: фактичні tokens, independent markets, four panes48/14/18/20, UTC query/cursor/pan sync, collapsed exact/table/source/copy, union range coverage й critical states; actual built import→API→Lab→reload;1440/1280/1024 DPR1/2; чинні tests і final full check.69 pytest/20 Vitest/6 Playwright PASS. Backend/API/locks/fixtures збережені. [Receipt](../07-Implementation/UI-1.md). Push/PR дозволені; після delivery STOP для independent UI/code review, без merge/deployment чи DEV-06/09+.

26.11.2026 · DEV-04 → DEV-05 → DEV-07 → DEV-08 завершено локально; [CHECKPOINT](../00-Project/CHECKPOINT.md), [DEV-08 receipt](../07-Implementation/DEV-08.md). **STOP для незалежного Technical Review після DEV-08** за PO. Подальші tasks/release gates не оголошені виконаними. Старі readiness записи нижче — стан дизайну 25.11, не поточний backlog status.

25.11.2026 · Design selected under delegated PO authority. Жодна задача нижче не реалізована в Work. Початок продуктової реалізації — окремо у VS Code через DEVELOPMENT_HANDOFF; не переносити research scripts у статус готового продукту. Development issues тут локальні, GitHub Issues ще не створені.

#### Milestones і порядок

| Milestone | Issues | Вихід / gate |
|---|---|---|
| M0 Foundation spike | DEV-01/02 | Відтворюваний Windows stack, exact numeric oracle; не порожній UI shell |
| M1 First vertical slice | DEV-03/04/05/07/08 | Один tiny historical dataset → commit → API bars → одна функціональна панель; друга рівноправна панель може бути empty; без live/journal |
| M2 Historical Trade Lab A | DEV-06/09/10/12/13 | E1, interval/zone, compact Footprint, journal/export, integrity+restore |
| M3 Optional historical profile | DEV-11 | Після DEV-18A і підтвердженої користі; не prerequisite A/B-S |
| M4 Session Companion B-S | DEV-14/15/16/17 | Rights-gated local live sessions, measured recovery/resilience |
| Release A | DEV-17A/18A/19A | Performance → PO historical utility → release evidence A | 
| Release B-S | DEV-17B/18B/19B | Actual live qualification, rights/use & PO utility → separate release evidence |

DEV-01 → DEV-02 → DEV-03 → DEV-04 → DEV-05 → DEV-07 → DEV-08 — найкоротший перший наскрізний шлях. DEV-06 може виконуватись паралельно з API після DEV-05; не будувати всі аналітичні features до робочого dataset-to-screen. MVP_SCOPE визначає обов'язковість профілю в конкретному delivery; цей backlog робить DEV-11 optional до рішення додаткової користі.

#### Спільні входи, layout і виходи

Уточнення фактичного DEV-03 layout після repository review: `backend/liqva/{api,domain,ingest}` — Python packages; `tests/{unit,integration,golden/v1}`. Playwright E2E живе в `frontend/e2e` для resolution locked npm dependencies. Root `liqva.catalogue` — compatibility CLI до `liqva.ingest`. Storage/services/UI feature directories створювати лише при реалізації відповідної issue, без порожнього skeleton.

На старті сесії прочитати AGENTS.md, DEVELOPMENT_HANDOFF і CHECKPOINT. Для наступної Issue читати її rows/AC та лише названі contract sections. Дослідження відкривати за конкретним claim/trace. Future layout: `backend/liqva/{api,domain,ingest,storage,services}`, `frontend/src/{features,components,api}`, `tests/{golden,integration,e2e,performance}`, `scripts`. Якщо handoff зафіксував уточнення layout, оновити цей backlog у тому самому PR.

Кожна Issue: branch `feat/dev-NN-short-name` або `fix/dev-NN-*`, implementation+meaningful tests+doc delta, self-review, PR description problem/result/validation/limits. Після checks агент переходить до наступної дозволеної Issue без повторного погодження дрібниць; merge/deployment правила успадковує актуальний VS Code запит. Без user secrets, платних сервісів, orders, публічного hosting або зміни первинних research inputs.

#### Epics та конкретні Issues

##### DEV-01 — E0: Repository, dependency spike і test harness

P0 · залежності: handoff. Області: root lockfiles/tooling, `backend`, `frontend`, `scripts`, CI. Ініціалізувати Git (якщо його ще немає) з локальним base commit лише з curated code/docs set після `.gitignore`; `git add --dry-run` для guarded inputs. Мінімальні locked Python/FastAPI/DuckDB та React/TS/Vite dependencies, lint/type/test commands і loopback-only hello/status route. Перевірити Windows wheels/runtime та exact roundtrip DuckDB table → Parquet → Python/API scalar у тимчасовому root (DECIMAL(38,8), (38,16), (38,0), INT64 µs, ≥2^53 ID, null/negative й checked precision). Кваліфікувати Node v24 LTS, Python x64 3.13, pinned Windows wheels, npm/Playwright runtime availability. Якщо primary spike fail — зберегти receipt, перевірити compatible pinned package чи isolated alternate Parquet writer під ADR-003; dependent DEV-02/04 hold до exact PASS. Не починати domain implementation до PASS spike.

AC: fresh local environment за documented commands відтворює checks/build; no paid service/private API key; data/cache/temp/secrets excluded Git; LICENSE/NOTICE obligations задокументовані; smoke запускається/зупиняється без сторонніх process kills. Tests: T-08 basic route, dependency roundtrip + over-width, fresh Windows lock install і minimal frontend build. Source/backup/import/raw trees ніколи не stage; без `git add .` під час bootstrap. Evidence: versions, commands, stdout, temporary output cleanup. No claim completed stack install до фактичного VS Code run.

##### DEV-02 — E1: Independent golden fixtures і canonical domain types

P0 · DEV-01. Області: `domain`, `tests/golden/v1`. Входи DATA_MODEL та INDICATOR_SPECIFICATIONS. Створити незалежні T-01…06/09/15 fixtures та canonical identity/time/qty/side/quality types; VP expected fixtures відкладаються до DEV-11. Окремо зафіксувати pair masks, threshold ties і zone chronology як expected outputs. Цілі IDs/epoch_us в JSON strings, precise Decimal storage без implicit float.

AC: signed side semantics, checked scales, timestamp boundary/2^53 IDs, malformed values, exact expected arithmetic проходять; fixtures versioned/hash manifest; raw і agg окремі oracle; data classes/domain не імпортують HTTP/storage. Tests: T-01/02/03/04 core types; майбутні engine expectations reviewed separately for T-05/06/09/15. Evidence: fixture review notes та assertion results.

##### DEV-03 — E1: Managed inbox, archive parser і normalization

P0 · DEV-02. Області: `ingest`, `domain`, parser integration tests. Підтримати тільки конкретні BTCUSDT archive raw/agg schemas з explicit feed/timestamp precision, source_file registry і bounded streaming. A default raw Spot+raw Perpetual; agg — окрема optional reference series. Ніякого silent auto-switch.

AC: server startup catalogue scans тільки configured managed inbox/source_roots, registers opaque source_file_ids with hash/schema/market/feed; operator provisioning via documented local config/CLI до browser import; CLI/service catalogue повертає tiny fixture та provenance. GET /source-files належить DEV-07. Schema/header detection задокументована; unsupported/ambiguous schema rejected; ZIP traversal/bomb/corrupt input має конкретний error; parser доводить canonical payload та safety; same-ID across-chunk dedup/conflict належить DEV-04; qualification spans required, accepted row не робить minute complete; original input readonly. Tests: T-02/03/07, tiny raw/agg ZIP і deterministic bounded real parser fixture. Evidence: catalogue→file_id→import demonstration, counts accepted/rejected/conflict та provenance.

##### DEV-04 — E1: Atomic immutable analytics і metadata job lifecycle

P0 · DEV-03. Області: `storage`, `services/jobs`, SQLite migrations. Implement staged normalized Parquet, manifest/hash, single writer queue, versioned commit metadata. One writer, one source/job, cancellation/reconciliation; DuckDB disk-backed batch dedup + sort, cross-date ID candidate verification, shared heavy slot і projected spill/disk admission. Single SQLite transaction writes active pointer + job success; no per-event SQLite ledger.

AC: queries бачать тільки committed revision; failure до/після rename не псує попередню; repeat import idempotent; disk-full/cancel зрозумілі; retention не чіпає raw research originals. Tests: T-03/07/10/12/16 including same-ID across chunk/date, low spill, cancellation readiness, restart before/after SQLite commit, active readers and stale revision. Bounded 100k+ rows prove no unbounded set. Evidence: state transition table і committed artifact hashes.

##### DEV-05 — E2: Bar aggregation і segmented CVD

P0 · DEV-04. Області: pure `domain/indicators`, batch services, bar artifacts. Buy/Sell/V/Delta/Delta%, quote volume, OHLC ordering, 1m і 5/15m resampling, quality propagation, CVD anchor/segment.

AC: Decimal exact sums, division лише explicit Decimal (не DuckDB float `/` для authoritative ratio); `[start,end)`; child missing invalidates parent; accepted Perp exclusion і independent standalone Spot; paired application in DEV-08. CVD exact across pagination рендер без з'єднання через gap/reset; 5m/15m OHLC бере лише nonempty covered children. Tests: T-01/02/04/09, independent fixtures та existing limited reference reconciliation. Evidence: expected/actual exact fields, versions.

##### DEV-06 — E2: Causal E1 engine і configuration versions

P0 · DEV-05. Області: domain E1, config validation, event artifacts. Defaults 1m/N60/k2/F0 configurable; previous N contiguous closed eligible bars; median/threshold comparisons exact; fixed historical theoretical vs live arrival split; zero median unavailable; missing not false; versioned events.

AC: exact threshold ties pass; for N=60 first valid post-gap bar start =16:13/20:15/next day 06:15 UTC under otherwise complete coverage; current/future excluded; every-cutoff prefix invariance; dependent gap/warm-up unavailable; config changes не переписують journal. Tests T-05/10; N30/60/120 references де доречно. Evidence: exact event indices й explicit unavailable reasons. Жодних BUY/SELL/low-noise/edge claims.

##### DEV-07 — E3: Versioned API, security та bounded queries

P0 · DEV-05. Області: `api`, service query adapters, contract tests. M1 routes лише health, diagnostics, session, source-files/imports/jobs, series і bars. /bars E1 not_enabled до DEV-09; no stub write routes для майбутніх features.

AC: all decimals/IDs/us strings; opaque series/revision/query-bound cursors, exact range validation/caps; errors typed; no arbitrary path/SQL/URL input; exact Host/Origin/token handling; response не leak notes/raw errors. Tests T-08/12 hostile origins, token missing, invalid range, stale cursor and unsupported query. Evidence: OpenAPI snapshot + sample JSON matching specification.

##### DEV-08 — E3: First dataset-to-screen vertical slice

P0 · DEV-07. Області: `frontend/src/features/import`, `markets`, API client. Managed source/import status → committed series selection → Volume/Delta/CVD panels. DEV-08 також власник /pairs backend/contract (pins independent source/revision/config, shared mask prefix). Tiny first acceptance permits one panel empty; pair acceptance with both fixtures and opposite_delta tri-state. Tiny fixtures спочатку, no live network dependency.

AC: frontend не перераховує authoritative metrics з rounded values; no-data/failed/unknown/partial відмінні; one market unavailable не вимикає інший; UTC cursor + Kyiv display separate; missing not zero; actual import → API → screen E2E PASS. Tests T-08/09/11/12, UI time sync plus explicit gaps; 1440×2 chart smoke as specified in UX. Evidence: screenshot і recorded deterministic smoke.

##### DEV-09 — E3: E1 explorer і settings

P0 · DEV-06/08. Області: frontend events/settings, immutable indicator-configs/events routes, enable E1 in bars and pairs for pinned configs. Список E1, завершений interval, reason card/threshold/baseline/config/version; timeframe controls, busy/cancel/error/warmup states.

AC: server rule is source of truth; no provisional or missing event as valid; counts не приховують сотні events; deterministic sorting/paging; invalid config gives actionable validation. Tests T-05/08/11, selected event row/details consistency. Evidence: exact fixture case screenshot та request/response.

##### DEV-10 — E4: Interval/zone і compact Footprint

P0 · DEV-05/08. Області: domain binning, price-bins API, frontend interval/zone/details. Semantic HTML Sell-left/Buy-right price-bin table, occupied rows; /zones і /zones/{id}/touch власність DEV-10. Full multi-bar renderer deferred. Zone known_at/retrospective mode і tick-multiple bins.

AC: sum bins=interval metrics; boundary row верхній; tick alignment видно; display is executed volume не resting bid/ask; oversized requests fail explicitly/coarsen лише user choice; versioned assumed grid, unavailable interval null, first touch bounded coverage and retrospective/simulated label; exact numbers available by keyboard. Tests T-06/08/11/12/15. Evidence: golden bins plus manual keyboard/pan/selection check.

##### DEV-11 — E4: Optional Volume Profile / POC / VAH / VAL

P1 optional · DEV-10 + DEV-18A utility evidence, outside critical path. Full Footprint remains separate future enhancement. Області: domain profile, profile presentation/API contract extension. Використати вже specified contiguous VA expansion/tie rules та α=.70 default; selected interval only.

AC: one-row/sparse/empty/ties conserved; dense span ≤2000 slots, reject over-limit with clear coarsening; VAH upper edge, VAL lower edge; algorithm/config visible; differences from TradingView не silently «виправляти» під screenshot. Tests T-06/11/12. Scope optional, не release blocker A якщо MVP_SCOPE його deferred.

##### DEV-12 — E5: Observation journal та evidence export

P0 · DEV-09/10. Області: SQLite metadata, observations API, frontend journal; zones supplied by DEV-10. Immutable evidence snapshot з selected source/revision/config/time/quality/numeric reasons та висновком; notes editable як окрема journal revision.

AC: повторне відкриття не залежить від наявності retained raw; snapshot не змінюється після recalculation; no unsafe HTML; CSV formula injection blocked; export provenance exact strings, known_at/detected_at separate. Tests T-08/10/11/15. Evidence: export/reopen/revision regression fixture.

##### DEV-13 — E6: Local launch, backup/restore, retention і disk guard

P0 · DEV-04/12. Області: `scripts`, storage/admin UI, config. Single-process launcher, managed data root, lock, healthy shutdown, consistent SQLite+immutable artifacts backup, restore new root, safe retention preview/pinning.

AC: Windows documented startup works; second writer refused; backup marker only after complete hash manifest; restore drill reopens dataset/journal; disk full does not destroy committed version; originals never deletion target. Tests T-10/16 плюс manual Windows smoke. Evidence: restore report, before/after hashes, cap/error screenshots.

##### DEV-14 — E7: B-S source contract validation і session capture

P0 B-S only · DEV-19A. Offline recorded/synthetic work can proceed within rights constraints; actual capture requires mode/host/feed-specific permission and access. Області: `ingest/live`, source adapters/session metadata. Spot raw trade та Perp agg separate contracts; public only, revalidate Spot main-host keyless recovery and µs setting, Perp /market route, q/nq/st, REST overlap/time scope/weights; no key workaround.

AC: capture preserves source precision/receive time; event validation/quarantine and event ID namespace; permission/host/auth assumptions documented; live feature disabled by default A. Tests T-02/03/13 recorded captures + small public smoke only if mode/host/feed research use is authorized. Evidence: endpoint/schema logs sans secrets; no production use while rights unresolved.

##### DEV-15 — E7: Recovery state machine та durable checkpoint

P0 B-S · DEV-14. Області: ingest recovery/storage/checkpoint. Bounded reconnect/backoff, source-matched REST pagination, dedup overlap/conflict, durable checkpoint, restart reconciliation; failure beyond reach marks unreconciled.

AC: multi-page gap with oracle recovered to explicit endpoint, no silent loss/double count, progress persisted safely, 429 respects headers/backoff, exhausted retry visible; id gap alone not missing-execution truth. Tests T-03/04/13/16, process interruption до/після durable write. Evidence: missing/conflict/duplicate counts та joint reference interval.

##### DEV-16 — E7: Live closed bars, revisions та session UI

P0 B-S · DEV-06/09/15. Області: live aggregation/service API stream/SSE/frontend session. Provisional/final/revised lifecycle, late events/corrections, bounded updates, reconnect UI; historical backfill не new alert.

AC: immutable historical identity separate native agg; no raw→agg silent switch; corrected event retract/revision; disconnected UI fetches snapshot after stream gap; session boundaries/CVD reset visible. Tests T-04/05/11/13; monotonic local receive→UI measurement. Evidence: deterministic recorded-stream E2E then controlled session.

##### DEV-17 — E6/E7: Performance та reliability qualification

Один ID, незалежні checkpoints: DEV-17A ← DEV-13, DEV-17B ← DEV-16. A release ніколи не чекає B-S. Області: tests/performance, results artifacts. Benchmark bounded historical day, ≥2h B session, forced transport failure, multi-page outage, restart, late conflict, disk/restore; quantify limits.

AC: TESTING_AND_VALIDATION targets measured or explicit unresolved blocker; no scope-independent blanket PASS; machine/input/versions/repeats/RSS documented. A does not wait for B endurance. Tests: T-12/16 in A, add actual T-13 in B. Evidence: JSON report + concise interpretation; no large online load tests.

##### DEV-18 — E8: Manual acceptance і TradingView utility

Окремі checkpoints DEV-18A ← DEV-17A; DEV-18B ← DEV-17B і право на фактичний користувацький сценарій. Області: acceptance protocol/results, UI bug fixes only. Провести з PO mixed historical examples, clear market/side/quality, time/information gain, no profit claims.

AC: actual PO observations distinguish measured useful/not useful/unknown; no simulated satisfaction; each must FR manually demonstrated; UX defects fixed and regression-covered. Tests T-11/14/15. Evidence: pre-registered cases+anonymized findings, accepted limitations. Не розширювати історію задля nice examples.

##### DEV-19 — E8: Release review і handoff maintenance

Окремі checkpoints DEV-19A ← DEV-18A + A01–A08; DEV-19B ← DEV-18B + B-S qualification/rights. DEV-11 optional. Області: changelog/release manifest/docs/CI. Traceability every Must→test→result; versions/known issues/rights/mode prominent; A/B tags independent.

AC: deterministic CI green, no unresolved critical correctness/security/storage issue; dependency/license notices preserved; reproducible install/restore instructions; no live rights/utility/endurance claim without evidence. Release approval follows current user authorization; no automatic public deploy. Tests: review per-scope T-01…16 receipts, rerun locked offline CI and published smoke/restore checks. Evidence: release checklist, tag/commit, artifact checksums, remaining gates.

#### Definition of Ready / Done

Ready: конкретні inputs/contract versions, dependencies passed, scope A/B визначений, expected oracle та data access зрозумілі. Якщо змінюється irreversible product goal, потрібні права/paid access або дані не мають достатньої семантики — зафіксувати blocker, виконувати independent issues, не обходити restrictions.

Done: AC виконані фактично; meaningful selected tests, lint/type/build green; security/data review; expected edge cases covered; new source/algorithm/schema version і migrations documented; self-review з unsupported claims removed; PR includes evidence/limits, docs/queue checkpoint updated. «Код компілюється» не дорівнює правильній ринковій математиці, «математика правильна» не дорівнює торговому edge.

#### CI / Git / Release strategy

PR CI offline tiny fixtures, locked dependency install, Python lint/type/unit+integration/API contract, frontend lint/type/unit/build, small Playwright vertical E2E; Linux common lane + Windows runtime/launcher smoke lane. Downloaded full archives та live endpoints у deterministic CI не потрібні. Optional manual integration captures зберігають source hashes і часові межі; без secrets та paid operations.

Issue→branch→code→tests→self-review→PR→review→merge. Не комітити generated raw data/local token/config secrets; не force-push shared main. Future hosted deployment/remote create потребує відповідного явного scope. A release може вийти без B-S, але повинен називатися Historical Research, не Live Companion. Release rollback відновлює compatible binary/schema або new-root verified backup; не запускає destructive downgrade metadata.

#### Traceability

Повна FR-01…09/NFR-01…07→T-01…16→DEV-01…19 матриця у `../04-Architecture/TESTING_AND_VALIDATION.md`. Backlog references physical paths as planned areas, not existing product files. Архітектура/API/Data Model є implementation contracts; значущі зміни передаються через ADR і узгоджений update tests/backlog, не через локальний workaround.

#### Умови переходу між зрізами

Ready now: тільки DEV-01 після direct launch. DEV-02…08 мають послідовні component gates: exact runtime → reviewed golden values → bounded adapter → atomic snapshot → exact bars → secured JSON/OpenAPI → tiny Playwright. Після DEV-08: DEV-06 (можна почати після DEV-05), DEV-09/10 → DEV-12/13 → DEV-17A/18A/19A. Далі DEV-14→15→16→17B→18B→19B із source gates. Статуси A/B по DEV-17/18/19 вести окремо у checkpoint. Без authorized remote використовувати local issue ID, branch/commits і локальний self-review summary (no fake PR/merge).
