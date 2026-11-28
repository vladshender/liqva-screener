#### PIV-02 PR03 — bounded local Crypto ingestion/ZSTD

**Current reconciliation · 28.11.2026: PR03 accepted/merged PR6 `7d1fc065e0007137f0e3c3656edf938fed0fe5fa`.** SIGINT F-01 закрито independent PASS на `e0bccb7c49113bea0dd1cd9721961832512e21da`, companion `research/operations/piv-02-pr03-review-20261127/sigint-rereview-20261128/FINAL_REVIEW.md` прочитано. Це supersedes NEEDS FIX нижче. PIV-02 In Progress; окремий direct launch [PR04](../piv-02-pr04/README.md) — поточний slice. Решта цього receipt і його JSON evidence збережені як історія їхнього verification scope; старі pending/STOP не є поточним gate.

27.11.2026 · Branch `feat/piv-02-pr03-crypto-ingest`, baseline/main `c2bb1f8b44199889d46034c29bcf2e7f12aafb82` (PR5 merged). Direct PO launch authorizes implementation/tests/commits/push/PR, без merge/deploy/full-history/PR04. PR02 independent PASS на `67e995fe842897cdc627c36814699addc2c26617` прочитано. **PIV-01 accepted як types/mapping/API compatibility**; йому не приписуються ingestion, durable research pins або restore.

Це PR03 implementation candidate перед independent code review. PIV-02 In Progress: planner/headless scheduler — окремий PR04. Canonical sources: [data model](../../04-Architecture/DATA_MODEL.md), [source profiles](../../04-Architecture/DATA_SOURCES.md), [operations](../../04-Architecture/DEPLOYMENT_AND_OPERATIONS.md), [validation](../../04-Architecture/TESTING_AND_VALIDATION.md), [backlog](../../05-Roadmap-Backlog/DEVELOPMENT_BACKLOG.md).

#### Profiles та exact facts

`liqva.crypto_ingest.ArchiveSource`/`ingest`/`verify`, source profile `binance-agg-archive-v1`. Шість independent identities: BTCUSDT/ETHUSDT/SOLUSDT × `spot`/`usd_m_perpetual`; event kind `agg_trade`, feed `agg`, source `vision_archive`. PR01 `SeriesIdentity`/`Timestamp`/`Execution`/numeric validators reused. Spec `unqualified-spec-v1`: storage scales не означають historical tick/lot/execution specification qualification.

| Profile / variant | Exact schema/time | Qualification |
|---|---|---|
| Spot no-header |8columns `a,p,q,f,l,T,m,M`; до2025ms, від2025µs | Synthetic product tests; R3 external daily sample evidence, raw bytes не надані цьому запуску |
| Spot header | Exact `a,p,q,f,l,T,m,M`; same time profile | Synthetic-only, real-source variant pending |
| Perpetual no-header/header |7columns `agg_trade_id,price,quantity,first_trade_id,last_trade_id,transact_time,is_buyer_maker`; незалежний epoch ms | Synthetic product tests; R3 external daily evidence, product real-source validation pending |
| Daily / monthly | Explicit YYYY-MM-DD / YYYY-MM UTC closed-open range; no unit inference | All6daily/monthly/order/batch semantic equivalence synthetic PASS; real monthly/production-volume pending |

Unknown header/schema/side/inexact/overflow/out-of-range → explicit failure, entire job unpublished. Spot boolean parser accepts exact lowercase/title-case; Perpetual lowercase only, без casefold guesses. IDs parsed decimal integer strings `<10^38`, не float. Original timestamp/precision, source SHA256/record ordinal збережені. Aggregate count не raw execution count; first/last IDs не створюють synthetic fills. All observed/unobserved coverage unknown, без implicit complete/zero/excluded або copied legacy BTC mask. Availability label `latest-final-not-point-in-time`.

#### Artifact/publication boundary

Explicit separate output root із `crypto-v2.json` marker; nonempty unowned/v1 roots rejected **before SQLite open**. Source/output roots separate, contained inputs/artifacts, output parent link/reparse checks. Немає user-store discovery, activation, migration або HTTP routing. Existing v1 RAW/AGG/Store/API/client/dependencies/workflows unchanged.

`crypto-agg-zstd-v1`: daily Parquet, ZSTD level3, row group122880, sort `(trade_time_us,source_event_id)`. IDs DECIMAL(38,0), price/qty DECIMAL(38,8), UTC µs/original timestamp BIGINT, precision/hash VARCHAR, maker BOOLEAN, ordinal BIGINT. No SQL decimal division; Python Decimal context100 validates representability and product scale16 before storage. Physical schema/codec та exact semantic digest read-back required до publication. Expected test facts/digests — literal integer/Decimal oracle, не generated from writer.

Parser streams one bounded ZIP CSV into canonical CSV; DuckDB typed bulk load/sort/dedup may spill under cap. Python не тримає month/day list або DataFrame, only one row; `batch_rows` — flush/cancel/admission checkpoint interval. Global within-series `(source_event_id)` conflict check охоплює previous active days; changed payload або moved event time/day rejects job. Equal incoming duplicates/day-month overlap dedup, stable provenance prefers previous artifact. Other dates/unchanged daily partitions reuse immutable refs; old revisions remain readable.

`crypto-snapshot-v2` manifest має explicit identity/source/time/numeric/schema/writer versions, source ranges/hashes/variant, artifact physical+semantic hashes, observed_at, unknown coverage і provenance. Narrow `crypto-v2.sqlite3` v2 metadata: revisions, active pointer per series, jobs. Stage → validate/read-back → native close/file fsync → same-volume rename → **one SQLite transaction** registers revision, advances active pointer, marks job succeeded. OS writer lock залишається до actual native close та metadata close. Reader отримує old або complete new snapshot. Same source repeat leaves same revision/bytes (dataset no-op; operational job row recorded); new equivalent source can add provenance revision без doubled volume.

Clean failure removes only own UUID stage. Crash may leave unreferenced stage/revision; startup marks unfinished jobs interrupted, без automatic GC. Three actual `os._exit(73)` children stop at day staging, after rename, inside SQLite transaction: old snapshot survives; repeat succeeds after actual child exit. Cancel/disk-injected failures at batch/parsed/day_staged/validated/renamed/transaction preserve old active set; metadata transaction rolls back even after pointer update before commit. Windows file flush/rename/process-kill evidence не є power-loss/device-failure qualification; Linux additionally fsyncs directories.

Rollback/read path: `verify(..., revision=<old UUID>)` checks preserved old bytes, без active fallback. User application продовжує старий v1 root. Research pins, backup/restore, activation і GC не реалізовані цим narrow publication layer.

#### Operator commands

PowerShell, з app root; ZIP має бути локальним, SHA256 отриманий оператором із trusted source evidence. Приклад використовує only generated synthetic file з measurement root, без network.

```powershell
$env:PYTHONPATH='backend'
$ingestResult = .venv/Scripts/python -B -m liqva.crypto_ingest ingest --source-root tmp/piv-02-pr03-20261127/measure-2000-reviewed/inbox --file synthetic.zip --sha256 3e868752eed1039665ac414c784a7bda54e87a242d373046c6d20d57aaa1de64 --symbol ETHUSDT --market spot --period 2025-01 --variant no-header --output-root tmp/operator-crypto-v2 | ConvertFrom-Json
.venv/Scripts/python -B -m liqva.crypto_ingest verify --root tmp/operator-crypto-v2 --series-id $ingestResult.series_id --revision $ingestResult.revision_id
```

Fresh reproducible synthetic measurement command (root must not exist):

```powershell
$env:PYTHONPATH='backend'
.venv/Scripts/python -B scripts/qualify_crypto_ingest.py --root tmp/operator-pr03-measure --rows 2000
```

CLI ingest/verify actual subprocess tests PASS; library verifier checks artifact SHA256/physical schema/ZSTD/semantic facts and explicit old revision, corrupt/missing revision rejects без fallback. Ctrl+C requests cancellation and interrupts native connection; final pointer transaction observes cancellation before commit.

#### Resources та evidence

Baseline caps unchanged: native768MiB/1thread, spill4GiB, root20GiB із95%admission, free floor2GiB; ZIP2GiB/expanded20GiB/line64KiB/oneCSV/ratio200; source ceiling10Mrows, checkpoint interval1…100000. Projection `expanded_size×12 + previous_series_rows×1024` must fit spill/root/free policy. Великі inputs можуть відхилятися; немає дозволу підвищити cap заради реального місяця. Native memory cap не process RSS cap, disk checks не OS filesystem quota. This bounds admission/scratch and fails safely, не full-history capacity qualification. Manifest UTF-8 cap1MiB.

| Synthetic rows | First ingest seconds / rows per second | Sampled RSS high-water bytes | Sampled stage / root bytes | Repeat no-op seconds |
|---|---|---|---|---|
|2000|0.298133 /6708.42|56,336,384|687,273 /773,643|0.231834|
|8000|0.781676 /10234.42|65,994,752|2,707,750 /2,794,120|0.634503|

[Measurements](measurements.json): separate fresh processes, Python3.13.17/Windows11/DuckDB1.4.5, canonical synthetic ETH Spot month із2observed days. Working set через Windows GetProcessMemoryInfo;20ms target sampling лише під час first ingest, actual10/19samples. Це sampled high-water, **не guaranteed peaks**; OS cache uncontrolled, не cold-cache benchmark. Byte hashes/code fingerprints/source bytes/runtime/method збережено. Initial per-row DuckDB-insert experiment був interrupted без measurement PASS; retained ignored `tmp/piv-02-pr03-20261127/measure-2000/`. Final typed streaming CSV approach перевірено повторно після self-review corrections.

R3 Crypto benchmark (external sample: Python3.12.10/DuckDB1.5.6,60,977,664rows) обґрунтував target ZSTD, не є baseline throughput comparison з цим end-to-end tiny parser. Числового full-history forecast із цих2/8k experiments немає; no market download/paid calls/research benchmark rerun. Real6history/monthly variants/rights/completeness/production-volume/resource envelope залишаються pending.

#### Checks, source identification та stop

57 focused synthetic tests PASS до final full runner. `.venv/Scripts/python -B scripts/check.py --receipt tmp/piv-02-pr03-20261127/checks-final.json`: exit0/PASS,194pytest/2SKIP,41Vitest,build,pip/Ruff/format/mypy19modules,8Playwright; owned child stopped/reaped. [Actual Windows full commands/stdout/stderr](checks.json), [protected baseline/code/input identification](source-identification.json). Local2physical-symlink SKIP залежать від Windows privilege; exact-head CI має перевірити platform results окремо. Після full run посилено лише cross-process OS-lock test (actual second interpreter), focused1/1PASS; product/measurement code незмінний, full pipeline локально без причини не повторювався. Checkpoint interval/memory/cap policy не послаблені; golden v1 files не регенерувалися.

Self-review exact diff: product change additive one module, isolated tests та offline measurement script; existing source/services/storage/API/client/locks/dependencies/workflow blobs unchanged. No real user-store open/hash/migration; sentinel non-v2 root refusal test зберіг усі bytes і filenames без SQLite open. Existing full runner працює лише з own isolated synthetic roots. This is root-refusal/no-activation evidence, не backup/restore qualification користувацьких даних.

Implementation commit `10f4ec5` містить tested product tree. Protected baseline77files byte-equivalent за Git blobs; source fingerprints відповідають checked-in files. Standard post-staging repository hygiene exit0/PASS375tracked/302portable links/16ignore probes, violations0; cached/worktree whitespace checks exit0, no unstaged changes before commit. Current documentation identification commit залишає product/tests unchanged. Exact delivered head, PR URL та final Windows/Linux CI artifacts/results фіксуються у PR delivery; до їх завершення remote PASS не заявлено.

Initial focused failures: unsupported prepared parameter у DuckDB CREATE VIEW → relation API; empty fixture generator додавав extra blank line → fixture corrected, parser не послаблено. Final source/output/time/profile/bounds/conflict/CRC/cancel/crash/legacy regressions — у actual checks. Standard Git hygiene та exact delivered SHA/remote CI записуються у delivery; pending checks не позначаються PASS. Historical receipts не змінено.

**STOP для independent code review PR03 після required Windows full + Linux portable CI.** Без merge, deployment, scheduler, full-history backfill або наступних features; PIV-02 не Completed.

#### SIGINT F-01 focused remediation

27.11.2026 · PR6, branch `feat/piv-02-pr03-crypto-ingest`, reviewed baseline `d9100491a964f59088dd9eafb505f9ee3361cdaf`. Finding source: `research/operations/piv-02-pr03-review-20261127/SIGINT_FOLLOWUP.md` (read-only); original product SHA256 `4995b9797ba0aa8bba130fe4a67e3d07a5ce48912f025ae471c344c4d9df674d`. **NEEDS FIX до focused independent re-review.** Original PASS/merge recommendation superseded; historical functional/CI results не доводили signal reentry safety.

`Control.request_cancel` — actual production SIGINT handler, only sticky bool assignment. Він не викликає Event.set, Lock/RLock, native interrupt/close, cleanup або I/O. CLI `sigint_cancellation` installs/restores handler і owns one20ms dispatcher thread; dispatcher викликає existing `cancel()` outside handler context. Lifetime synchronization залишається existing nonrecursive `Control.lock`: interrupt під lock, pointer clear + close під тим самим lock. Repeat request idempotent, dispatcher repeats while requested (idle interrupt між queries не губить cancellation); `check()` і terminal state бачать request одразу, до dispatcher tick. Programmatic `cancel()` semantics збережено. No schema/atomic publication/resource cap/dependency/API/UI/scheduler change.

Dispatcher stop/join і previous-handler restoration відбуваються у finally після ingest cleanup. Ingest root lock лишається до actual native/staging/SQLite close. Dispatcher не може interrupt-ити connection одночасно з close або через очищений pointer; native-close tests перевіряють відсутність overlap/closed use та writer_busy до native close. При SIGINT у validate-close job завершується cancelled без pointer advance; repeated SIGINT під finally-close не зриває cleanup. Cancellation після final commit check не відкочує вже linearized successful transaction.

Regression children invoke **production `main()`**, не копію handler. Scenarios: handler under acquired lock; repeated signals під обома production close paths; active native range query with query_progress confirming execution, signal і programmatic cancellation; main-thread native SQL зі signal request від trigger thread. Isolated real ingest retains previous active manifest/bytes, terminal job cancelled, exactly-once native close, no staging residue; після actual child exit/reap наступний process obtains root writer lock. Native query tests use actual DuckDB without NumPy/UDF/dependency additions. Test child deadlines20s; communicate timeout → terminate →3s wait → kill if needed →3s communicate/reap; finally also kills/reaps any survivor.

**Red evidence:** baseline production main under held lock printed only entered_control_lock;20s timeout, child terminated/reaped, test FAIL. **Green focused:**6new scenarios PASS, combined SIGINT/crypto/v1 ingest/storage83PASS in44.96s; Ruff check/format42files/mypy19modules PASS. Initial harness UDF failed because NumPy absent; changed only test harness to native query/progress, no product dependency installed. [Focused commands/stdout/runtime/source identification](sigint-followup.json), [full runner actual output](sigint-checks.json). Final code/fix SHA/CI recorded in focused PR delivery; pending CI не є PASS.

Final local full command `.venv/Scripts/python -B scripts/check.py --receipt tmp/piv-02-pr03-20261127/sigint-full-checks.json`: exit0/PASS200pytest/2SKIP (Windows physical symlink privilege),41Vitest,8Playwright,build/pip/Ruff/format42files/mypy19modules; owned child stopped/reaped. Module SHA256 `e838276b321d011a71fb0e3833bf490a4a2d6f19143a84fe788cd02716a597ca`; new test source hash/runtime у focused JSON.371baseline files outside4tracked remediation paths unchanged; historical checks/measurements/source identification JSON не переписані. Final fix commit/required Windows/Linux CI артефакти та висновки — у PR6 focused delivery, без повторного локального full pipeline після docs-only edits.

Signal evidence uses `signal.raise_signal(SIGINT)` under Python3.13.17, including repeat delivery on main thread and trigger-thread request during main-thread SQL. Це actual registered Python handler/native interruption/lifetime evidence на Windows/Linux CI, **не external physical console Ctrl+C або Windows GenerateConsoleCtrlEvent test**. OS console setup/delivery and hard power loss не qualified. Native range workload is interrupted promptly under a child timeout; no market download, benchmark rerun or user Store access. Initial performance receipts залишаються historical measurements, не повторна performance qualification цього thread change.

Close-boundary injection відбувається на вході test wrapper, коли production code уже утримує actual lifetime lock і очистив native pointer; потім wrapper викликає actual DuckDB close рівно один раз. Це контрольована межа close, не доказ delivery всередині native C implementation.

Self-review/green CI не закривають independent F-01. **STOP для focused independent re-review; PR6 open/unmerged, NEEDS FIX до re-review, без deployment/PR04.**
