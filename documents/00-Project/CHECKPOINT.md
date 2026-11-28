#### Pivot checkpoint — continuation without repeating completed work

#### Актуальне продовження — PR06 / PO-P09 · 28.11.2026

PR05 independent PASS на `f759faa72c2fd93c6c907f7e306948b882ab8900`; PR8 merged `31ed29f56e8636e1560760598c27a092b868dc27`. Independent report у companion `research/operations/piv-03-pr05-review-20261128/FINAL_REVIEW.md`. Наступний launch — PIV-03 PR06 за [PO-P09](../02-Decisions/2026-11-28_Backup_Policy.md): A application/research backup без market bytes та B separate manual initial/incremental normalized-market filesystem snapshots. App restore не потребує market inputs; exact rerun/data availability окремі. Original ZIP/cache excluded; pins/IDs/latest-fallback guards unchanged. UI/server→PC transport deferred. Код PR06 ще не реалізовано; PIV-03 In Progress. Нижче — historical PR05/older delivery records, не поточні gates.

#### PIV-03 PR05 — manifests/pins · 28.11.2026

Startup: actual CWD `D:/projects/liqva screener/app`, clean `feat/piv-02-pr04-historical-sync`, HEAD `d5895df16139a4f5fe7cbab161bcb11bc3b1e035`. Elevated fetch підтвердив origin/main `63f1088edbed079bb8262f76d4c5b801d401f8ea`; GitHub PR7 merged. Нову `feat/piv-03-pr05-manifests-pins` створено саме від цього main. Independent companion F01 re-review прочитано: PASS на d5895df, PR04-F01 CLOSED. PIV-02 implementation slices accepted; real-source/resources/rights/scheduler/physical-console gates відкриті. Старі receipts не перегенеровано; reset/stash/history rewrite не виконувалися, чужого diff на старті немає.

PO authorizes bounded PR05 implementation/tests/commits/push/PR/required CI. Minimal additive immutable pin tables у crypto-v2.sqlite3, existing manifests/revisions/active/shared bytes reused; bounded offline CLI/application service. [PR05 receipt](../07-Implementation/piv-03-pr05/README.md) — фактичні commands/results/source identity/limits/rollback. Baseline hashes і originals: ignored `tmp/piv-03-pr05-20261128/`; User Store не відкривався. **PIV-03 In Progress; STOP для independent review PR05**, без merge/deploy/downloads/task registration/PR06/SDK/engine/UI integration. Наступні historical records збережено у власному verification scope.

Actual final Windows full:317pytestPASS/3physical-symlinkSKIP,41Vitest,8Playwright,static/build/pip та actual child cleanup PASS; [raw receipt/source identity](../07-Implementation/piv-03-pr05/README.md).377baseline files і78historical JSON receipts поза scoped docs збережені. Final SHA/PR/required Windows full+Linux portable CI — у PR delivery після commit; independent PR05 PASS не заявлено.

PR05 CI follow-up: initial run46127450823 на6ea05a7 виявив test-only reason mismatch external symlink (`source_outside_root` замість очікуваного `source_link`); product guard працював fail-closed. Assertion виправлено, додано internal/external cases; focused46PASS/2physical-symlinkSKIP, staticPASS. Original full JSON/source receipts збережено на6ea05a7; final test fingerprint/evidence — [CI portability](../07-Implementation/piv-03-pr05/ci-portability.json), actual final head/CI — PR8 delivery. Product code unchanged; independent review PR05 pending.

#### PR04-F01 — scoped fairness remediation · 28.11.2026

Actual CWD `D:/projects/liqva screener/app`, clean start на `feat/piv-02-pr04-historical-sync`, baseline/PR7 HEAD `b6a623a912aa77efbcec0a4aea900205278a1423`; open/unmerged підтверджено через GitHub. Прочитано independent FINAL_REVIEW, REMEDIATION_PROMPT, independent_queue_probe.py та queue-probe-expanded.json у companion `research/operations/piv-02-pr04-review-20261128/`. Чужих змін немає; originals/review evidence не змінюються.

PO authorizes focused fix/tests/commit/push/required exact-head CI у тому самому PR7. Product diff3additive lines: stable sort selected objects за existing persisted next_retry, tie = explicit plan order. Schema/eligibility/limits/cooldown/source selection/PR03 publication/native cleanup/ownership unchanged. Regression red5FAIL → green5PASS, включно all-verified queue й8actual child-process restarts. [Receipt/evidence](../07-Implementation/piv-02-pr04/README.md) — актуальні commands/results/identity/limits. **NEEDS FIX до focused independent re-review PR04-F01**; PR03 SIGINT F-01 не перевідкрито. Без merge/deploy/task registration/real downloads/PIV-03. Нижче — historical initial delivery, не current acceptance.

Actual `.venv/Scripts/python -B scripts/check.py --receipt tmp/pr04-f01-20261128/checks-final.json` exit0/PASS:271pytest/2physical-symlinkSKIP,41Vitest,8Playwright,build/pip/Ruff/mypy/native/server cleanup. [Actual full receipt](../07-Implementation/piv-02-pr04/f01-checks.json), [red/green/source identity](../07-Implementation/piv-02-pr04/f01-regression.json);379other baseline files unchanged, historical JSON evidence preserved. Exact final commit/remote CI — у PR7 focused delivery після commit. Local full не повторювати без code change/failure reason.

#### PIV-02 PR04 — поточний slice · 28.11.2026

Startup: CWD `D:/projects/liqva screener/app`, clean `feat/piv-02-pr03-crypto-ingest`, HEAD `e0bccb7c49113bea0dd1cd9721961832512e21da`. Fetch підтвердив actual origin/main `7d1fc065e0007137f0e3c3656edf938fed0fe5fa`, PR6 merged; branch `feat/piv-02-pr04-historical-sync` створена саме від main. Independent `sigint-rereview-20261128/FINAL_REVIEW.md` прочитано: F-01 CLOSED/PASS на e0bccb7. Чужих/concurrent changes на старті немає; reset/stash/history rewrite не виконувалися.

Direct PO launch authorizes implementation/tests/commits/push/PR/CI. Shared `historical_sync` config/planner/progress та CLI реалізовано з PR03 pipeline; OS writer exact app root + actual Store.heavy, separate v2 output. Bounded checksum/ZIP/HEAD acquisition, monthly404 fallback, no-op, retry/backoff/cooldown, correction conflict, app worker shutdown join, Task Scheduler opt-in preview/apply commands. [Один PR04 receipt](../07-Implementation/piv-02-pr04/README.md) містить actual commands/results/identity/CI/usage/rollback. Historical receipts/PR03 measurements не регенеруються.

Next gate: **STOP для independent review PR04**, PIV-02 In Progress. Без merge/deployment/task registration/market downloads/full history/FX/pins/restore/engine. Нижче — незмінена історія попередніх verification scopes; старі PR03 NEEDS FIX superseded PASS та merge.

PR04 actual checks: focused129PASS; `.venv/Scripts/python -B scripts/check.py --receipt tmp/piv-02-pr04-20261128/checks-final.json` exit0/PASS —266pytest/2physical-symlinkSKIP,41Vitest,8Playwright,build/static/pip,actual child stop/reap. [Full receipt](../07-Implementation/piv-02-pr04/checks.json), [fingerprints/baseline76unchanged blobs](../07-Implementation/piv-02-pr04/source-identification.json). Initial full failure (obsolete sentinel-append assertion) та pre-verifier-change PASS збережені в ignored tmp; final run виконаний після shared verifier Control change. Final exact commit/PR/remote CI — у delivery report; pending CI не названо PASS.

#### PR6 F-01 — focused SIGINT remediation · 27.11.2026

Independent finding `research/operations/piv-02-pr03-review-20261127/SIGINT_FOLLOWUP.md`: **NEEDS FIX**, supersedes prior PASS/merge recommendation на baseline `d9100491a964f59088dd9eafb505f9ee3361cdaf`. Actual CWD/HEAD/branch перевірено, clean start на `feat/piv-02-pr03-crypto-ingest`; чужого diff немає. Direct PO authorization лише focused fix/tests/PR6 delivery/CI, без merge/deploy/PR04. Historical receipts/research finding збережені.

Minimal fix: handler робить лише sticky bool assignment, без Event.set/lock/native/cleanup/I/O. CLI owns/join dispatcher, який interrupt-ить під existing nonrecursive connection lifetime lock; previous handler restored after cleanup. Programmatic cancel preserved, immediate request visible to check/terminal state; native pointer cleared + close під тим самим lock, writer root не звільняється раніше actual native/staging/metadata cleanup. Publication transaction/schema/caps/dependencies/API/UI unchanged.

Red: production main handler under acquired control.lock timed out20s; child terminated/reaped, marker entered_control_lock без return. Green focused83PASS (new6SIGINT + crypto/v1 ingest/storage), Ruff/format/mypyPASS. New children cover main-thread production handler/controlled validate+finally native.close/repeated SIGINT/cancel/active DuckDB work including main-thread SQL/terminal cancelled/old snapshot+bytes/next process writer ownership; all timeout→terminate/kill→communicate/reap. Initial UDF test harness required absent NumPy: replaced by native query/query_progress, dependencies unchanged. [Actual receipts/commands/source hashes/limits](../07-Implementation/piv-02-pr03/README.md#sigint-f-01-focused-remediation).

Tests use `signal.raise_signal`, including a trigger thread while main executes SQL; це не external physical Windows console Ctrl+C/GenerateConsoleCtrlEvent qualification. Prior resource measurements remain historical before this fix; benchmark не повторювався. Final fix SHA/full runner/hygiene/required Windows/Linux CI записуються у focused delivery. **NEEDS FIX до independent focused re-review; STOP без merge/PR04.**

Actual final local full command `.venv/Scripts/python -B scripts/check.py --receipt tmp/piv-02-pr03-20261127/sigint-full-checks.json`: exit0/PASS200pytest/2SKIP,41Vitest,8Playwright,build/pip/Ruff/format42files/mypy19modules; owned child stopped/reaped. Module SHA256 `e838276b321d011a71fb0e3833bf490a4a2d6f19143a84fe788cd02716a597ca`; [focused source/runtime/no-mutation receipt](../07-Implementation/piv-02-pr03/sigint-followup.json).371baseline files outside the4tracked remediation paths unchanged; new test/evidence additive. Exact final commit SHA and required CI — PR6 focused delivery; local PASS не independent re-review.

#### PIV-02 PR03 — bounded Crypto ingestion/ZSTD · 27.11.2026

Direct PO launch PR03 отримано; CWD `D:/projects/liqva screener/app`, clean starting tree. Git fetch actual origin/main `c2bb1f8b44199889d46034c29bcf2e7f12aafb82`; GitHub підтвердив PR5 merged. Нова branch `feat/piv-02-pr03-crypto-ingest` від цього main. PR02 independent review PASS на `67e995fe842897cdc627c36814699addc2c26617` прочитано: PIV-01 accepted саме як types/mapping/API compatibility, без attribution ingestion/pins/restore.

Additive `liqva.crypto_ingest`:6instrument/market agg identities, explicit daily/monthly/header/no-header/time profiles, checked exact facts/provenance, streaming canonical CSV + bounded DuckDB sort/dedup, immutable daily ZSTD artifacts. Separate marked v2 root та OS writer lock, stage/read-back/fsync/rename → one SQLite revision+active pointer+job success transaction. Other dates/revisions reuse existing bytes; repeat source dataset no-op, conflicting event rejects entire job. Coverage always unknown; legacy mask не переноситься. Existing v1 code/storage/API/client/locks/pins не змінено; tests лише isolated roots, без user Store access/migration.

[PR03 receipt](../07-Implementation/piv-02-pr03/README.md) містить actual commands, exact code/input/runtime identification, independent integer/Decimal facts, crash/cancel/no-mutation evidence, resource measurements і delivery CI. Initial development failures (DuckDB CREATE VIEW prepared parameter; empty fixture extra blank line) виправлені. Initial per-row-insert experiment interrupted; streaming typed CSV bulk load прийнято до final qualification. Sampled RSS/temp не гарантовані peaks; не extrapolate full-history.

Implementation commit `10f4ec5`:57focusedPASS; full runner exit0/PASS194pytest/2SKIP,41Vitest,build,pip/Ruff/format/mypy19modules,8Playwright, child stopped/reaped. Stronger actual second-interpreter OS-lock test після full runner1PASS, product unchanged. Standard post-staging hygiene exit0/PASS375files/302links/16ignoreprobes;77existing product/test/tooling/dependency/workflow/config blobs unchanged. Measurements2000/8000rows:0.298133/0.781676s, sampledRSS56,336,384/65,994,752B, sampledstage687,273/2,707,750B. Наступний docs delivery commit не змінює tested product tree; exact delivered head і final required CI results фіксуються у PR delivery, pending CI не є PASS.

STOP для independent code review PR03 після PR/required CI. PIV-02 In Progress, PR04 planner/headless scheduler pending separate launch. Merge/deploy/download/backfill/наступні features не авторизовані. Нижче — незмінена історія попередніх checkpoints.

#### PIV-01 PR02 — API/client compatibility candidate · 27.11.2026

Direct PO launch після PR4 merged `d27577642c38f99ea7abf372b051ccb3ed65a917`; PR01 independent review PASS прочитано, весь research/audit не повторювався. Actual CWD `D:/projects/liqva screener/app`; branch `feat/piv-01-pr02-api-client` від verified origin/main. Inherited9FXdocs files збережені byte-identical із before copies/hashes/exact diff у ignored `tmp/piv-01-pr02-api-client-20261127/`; окремий commit `b23b760a19afae85caa2b8ec5609a94d8ffc2de0`, standard post-staging hygiene PASS358files/268links.

Реалізовано GET `/api/v2/instruments`, `/datasets`, `/datasets/{s2}/revisions/{UUID}`, `/datasets/{s2}/bars`, `/pairs`. Pure PR01 mapping + already-owned app Store/Bars/read_pairs; pinned legacy UUIDs окремо від i2/s2, без migration CLI/нового writer lock/schema/pointer mutation. Type catalog, imported datasets, model/data qualification та capabilities розділені; catalog/reader/data bounds явні. Реальний Data/Lab read/selection/import-refresh/reload використовує strict typed/runtime-validated v2 client; v1 imports/jobs/cancel/session збережені через adapter. Несумісні pairs блокуються, standalone panels незалежні; redesign немає.

Implementation commit `4d38537`. Actual commands/results/code+input+runtime fingerprints/no-mutation/CI delivery — у [PR02 receipt](../07-Implementation/piv-01-pr02/README.md). Initial full run мав2OpenAPI expectation failures і1browser harness timeout; причини виправлені зі збереженням v1 schemas/history, initial receipt лишився в ignored output. Final local full runner PASS137pytest/2SKIP,41Vitest,build,7Playwright; додатковий browser прогін8PASS перевіряє v2 network path і incompatible feed selection. Exact delivered SHA/remote CI фіксуються у PR delivery після publication; до завершення remote checks PASS не заявлено.

STOP для independent code review PR02; merge/deploy/наступні milestones не авторизовані. PIV-01 Completed не заявлено до review gate. FX rights/reliability/storage, engine/funding/margin, durable v2 store/pins/restore та решта downstream gates відкриті. Нижче збережена історія попередніх checkpoint scopes.

PR5 initial CI на c1ee986: Linux SUCCESS139pytest/41Vitest, Windows browser capacity_busy у новому feed-selection test при passing pytest/build/Vitest. Downloaded artifacts/SHA256 і targeted helper ordering correction описані у receipt: exact new job+refreshedrevision+native heavy exit, без product/guard changes. Required CI final head/result — у PR delivery; failure не підміняється локальним PASS.

27.11.2026 · Stage: documentation/research reconciliation та independent Final Audit завершено; **F-01 docs remediation — focused review PASS, переданий PO; readiness PIV-01 PR01 PASS**. Нова концепція PO: [PRD](../03-PRD/PRD.md), канонічний [index](../README.md).

#### FX benchmark / continuation — 27.11.2026

Новий PO input `research/R3-forex-storage-benchmark-results.md` інтегровано: [qualification card](../08-Pivot-20261127/FOREX_BENCHMARK_INTEGRATION.md), [verification JSON](../08-Pivot-20261127/forex-benchmark-verification.json). Повністю прочитані primary JSON/CSV:56daily/1344hourly entries,1736parsed fields parity і totals PASS; raw-file byte transfer unavailable, report-declared hashes не independently verified; BI5/Parquet/source script відсутні. Full benchmark/network diagnostic/paid calls не повторювалися. OD-02partial: decoder/sourcequality/productruntime/coverage та reliability OPEN; FX-Q2…Q5 і PR08/PR19 AC доповнені. Working envelope300–450GB excludes allCryptoZIP≈206GB; with retained ZIP≈506–656GB before independent backup/retention. Existing originals/caps/config незмінні.

PR4/PR01 independent review PASS на87b53ff збережено у `research/operations/piv-01-pr01-review-20261127/FINAL_REVIEW.md`. До PR02 перевірити merge. Поточний FX docs delta зроблено Work без product edits/index/refs/commit; він не входить у reviewedPR4SHA. Preserve uncommitted docs, не add їх у PR4 автоматично; у наступному авторизованому VSCode delivery зберегти окремим docs commit перед API edits; це може бути в PR02 без нового повного documentation audit. Повтор pivot audit/усіх tests не потрібний.

#### PIV-01 PR01 — launch та implementation, 27.11.2026

Прямий PO prompt авторизував лише PR01 implementation/tests/branch/commit/push/PR. GitHub підтвердив Documentation PR3 merged, merge `7a9680d75226119dc1a944dc9cd5f0e7335c4903`; fetch→нова `feat/piv-01-pr01-identity-mapping` від verified origin/main, чистий старт. Baseline347file hashes у ignored `app/tmp/piv-01-pr01-20261127/before-state.json`; previous refs і source originals не переписувалися.

Реалізовано v2 types/contracts, deterministic identity/key namespaces, explicit UTC/time/Decimal profiles, separate FXQuote/Execution capabilities, вузький v1 read-only mapping/reader і CLI dry-run. Source root тільки offline/quiescent під OS writer lock; no activation/user-store migration. Original v1 modules/IDs/queries/DTO/routes/UI unchanged. Golden-based pinned query та 7-event dry-run repeat/rollback підтверджені на isolated fixtures, source/inbox16files byte-identical. [Receipt/checks/reports](../07-Implementation/piv-01-pr01/README.md) — актуальна evidence цього slice; попередні audit receipts не перегенеровано.

Фактичні checks: focused pytest81PASS/2SKIP (Windows physical symlink privilege); `.venv/Scripts/python -B scripts/check.py --receipt tmp/piv-01-pr01-20261127/checks-final.json` — exit0/PASS (pip/Ruff/mypy17modules,132pytest PASS/2SKIP,20Vitest, build,7Playwright, child stopped/reaped). CLI dry-run — exit0, identical repeat,7mappings і16/16source/inboxfiles byte-identical. Code/input/runtime identification та rollback proof збережені у linked receipt; full pipeline повторно без code change не запускається. Self-review correction: UTF-8 manifest byte cap і contained control/lock paths; red→green test та justified repeat full pipeline PASS. Final Git hygiene/staged review та exact commit CI — у PR delivery.

PR02 (API/client compatibility), ingestion/sync/FX decoder, durable v2 store/pins та всі engine/FX execution/Journal milestones не розпочаті. Engine/data/rights/resource/restore gates лишаються відкритими. STOP для independent code review PR01; без merge/deployment/PR02.

#### Documentation delivery — 27.11.2026

Прямий PO prompt авторизував окрему гілку, curated staging/commits/push і PR у main, без merge/deployment/product implementation. CWD `D:/projects/liqva screener/app`; старт HEAD `f0192f110bccb271c60a41c789213d4e2344f6b2`, попередня гілка `feat/ui-01-penpot-m1`; поточна docs-гілка `docs/product-pivot-delivery`. Remote main `dc518aab96575aa062bf4e341e2bc6f15a938bb7`, PR2 merged; стартовий HEAD є ancestor main з ідентичним tree. Усі 22 tracked modifications + 24 untracked files збережено; before copies/diff у ignored `app/tmp/docs-product-pivot-delivery-20261127/`.

Independent Final Audit завершено; F-01 docs-only focused review PASS отримано від PO у delivery prompt. PIV-01 PR01 readiness PASS не закриває engine/funding/FX/data/rights/resource/restore gates. Інвентаризація, зовнішні evidence hashes і актуальні delivery checks — у [RECONCILIATION](../08-Pivot-20261127/RECONCILIATION.md). DELETE=0: явних зайвих дублікатів немає; historical receipts/research/PoC/archive/tmp evidence збережені. Full local product pipeline не повторюється; наступна дія — review Documentation PR, потім окремий launch PIV-01 PR01. Merge та реалізація не авторизовані.

Delivery checks: `python -B tmp/docs-product-pivot-delivery-20261127/check_prospective.py` exit 0 (347 files /244 links, broken=0, 10 ignore probes); `git diff --cached --check` exit 0; після curated staging actual `python -B scripts/repository_hygiene.py --check` exit 0 / pass=true (347 tracked /244 links, manifest/ignore errors=0). 69 product/test/tooling/dependency/workflow paths unchanged проти старту та remote main; F-01 execution/validation/PIV-10 slice unchanged. Після цього запису виконується final staged recheck; його receipt `app/tmp/docs-product-pivot-delivery-20261127/standard-hygiene-final.stdout.json`, final SHA/CI — у Documentation PR. Product full local pipeline не повторювався.

Нижче — записи попередніх етапів у їхньому початковому verification scope; їхні snapshots не перегенеровуються.

#### F-01 docs-only remediation — 27.11.2026

Джерело: `research/operations/pivot-final-audit-20261127/FINAL_AUDIT.md`, F-01, `REMEDIATION_PROMPT.md` та `causality-counterexample.json` у sibling research. Issue F-01; CWD `D:/projects/liqva screener/app`, branch `feat/ui-01-penpot-m1`, HEAD `f0192f110bccb271c60a41c789213d4e2344f6b2`. Before-edit snapshot: усі 378 audit paths byte-identical; HEAD/branch/status/staged збігаються з audit, 22 tracked modifications + 24 untracked files збережено. Лише execution/validation/PIV-10 AC та цей checkpoint: causal scheduled exit, future-only fill, явний failure без retrospective fill або outcome filtering; fixture requirements записані, production FX execution не реалізований і не перевірений.

Engine/funding, FX benchmark/channel/source-rights та disk gates збережені; downstream limitations не змінюють PIV-01 readiness. Product code/tests/dependencies/DB/config не змінювалися; stage/commit/push/merge/branch switching і PIV-01 не виконувалися. Next step — STOP для focused review F-01, не launch.

Цільові перевірки: `python -B tmp/f01-remediation-20261127/run_checks.py` exit 0 — docs assertions 8/8, prospective tracked∪untracked hygiene PASS: 347 files, 240 local file links, broken=0, prohibited/large/secret/ignored paths=0. Викликаний ним `python -B scripts/repository_hygiene.py --check` — exit 1 / pass=false: усі 45 occurrences пояснені tracked→untracked links, інших violations немає; це не standard hygiene PASS. `git diff --check` — exit 0. Evidence/originals/точний remediation diff у ignored `app/tmp/f01-remediation-20261127/`; перевірки документації не є production FX tests. Final Audit та historical receipts не переписані.

#### Funding follow-up — 27.11.2026

[Investigation](../08-Pivot-20261127/FUNDING_INVESTIGATION.md) and [receipt](../08-Pivot-20261127/funding-investigation.json): 24 synthetic runs /8 scenarios PASS for investigation assertions. Native funding cashflow remains0; custom SimulationModule correctly applies ±0.50USDT, before/after exposure and single-event duplicate guard. Callback/cache verified. Native position realized_pnl excludes this external wallet adjustment: funding ledger/reporting/margin qualification still pending. Engine production readiness unchanged; no product implementation or dependency changes.

PO can free500+GB on D:; this is a planned budget after cleanup, not measured available space. Forex benchmark is running separately; await supplied results without rerun.

#### Verified baseline / scope of changes

Repo `D:/projects/liqva screener/app`, branch feat/ui-01-penpot-m1, HEAD f0192f110bccb271c60a41c789213d4e2344f6b2, initially clean; PR2 merged independently confirmed. Current product code 53d3d49. Work не виконував commit/push/merge/branch/reset/stash, не змінював product files/tests/dependencies/DB чи permissions. Поточний diff — documentation/AGENTS/evidence; hashes protected68files у[baseline receipt](../08-Pivot-20261127/baseline-and-input-verification.json), [finalcheck](../08-Pivot-20261127/final-consistency.json).

#### Completed phases / evidence

A: source/docs/test/CI inventory і impact audit. B: target identity/precision/atomic storage/pins/quality/budget design. C: primary-source research+bounded free aux probes, без full history/paidcalls; Forexbenchmark не повторювався. D: neutral causal PythonSDK contracts + R4questioncatalog. E: engine comparison, installedWindowsNautilus1.231.0; nativeFX/crossmarket/repeat PASS, funding0vs−0.50 USDT → NOT_QUALIFIED; Decimalreference601prefixchecks і named cases; не заявляти sixnativecasesqualified. F: minimum statistical/OOS/trial/cost/uncertainty protocol. G: targetUX/Journal spec, існуючий Penpot/UI reused без дизайнових edits. H/I: archive+canonical rewrite, migration/PIVroadmap, final consistency controls.

Inputs verified: all33 850objects,30benchmarkrecords/CSVparity,693ZIP=205 923 935 973B; rawZSTD130.243766 GB forecast. PrimaryZIP/script/manifest benchmark absent: no independent rawrevalidation. FirstfundingREST record може матиemptyassociatedmark. Dfree≈207.9 GB baseline, fullZIP+raw>336 GB beforeFX/backup; no bulkdownload authorized.

#### Working evidence / reproduction

Original inputs і prompt: `D:/projects/liqva screener/research/change_concept` unchanged. Isolated scripts/env/checkpoint: `research/change_concept/review-20261127`. Small scripts/receipts copied into app `documents/08-Pivot-20261127`, no engineenv in Git. PoC dependencies frozen inside JSON. `verify_inputs.py` не перезаписує baseline receipt; для rerun використовувати новий output location/version. Original docs archive: `research/change_concept/review-20261127/pre-pivot-20261127.zip` (local companion) із hashmanifest.07implementationreceipts/history retained.

#### Continue

Не повторювати entire M1 audit/benchmarks/скачування. Reviewer читає index, audit, changed contracts і evidence; перевіряє PIV-01 readiness, version/funding gap, v1compatibility/masks/precision, storage/rights gates. Після independent PASS — docsdelivery і PIV-01 launch у VSCode. New PO Forex/R4 inputs → corresponding qualification/OD/contracts, не глобальний rerun. Нерозв'язані data/engine gates є в [Open decisions](../02-Decisions/OPEN_DECISIONS.md).

Archive clarification: pre-pivot ZIP збережено у companion research/change_concept/review-20261127, у Git лишаються original-path/hash manifest і baseline f0192f1. No ZIP exception у .gitignore; canonical history guide визначає recovery. Original archive entries26 перевірені.
