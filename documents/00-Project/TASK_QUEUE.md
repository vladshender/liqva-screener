#### Current task queue — Liqva Research

#### STUDY-SCALE-01B · independent focused delta review · 16.12.2026

Наступний крок — незалежна pre-merge перевірка remediation для SCALE-B-F01,
SCALE-B-F02 та SCALE-B-CI01 у PR #43. Статус NEEDS FIX до завершення review.
[Кандидат, перевірки й передача](../07-Implementation/STUDY-SCALE-01B.md)

PIV-04 і PIV-05 залишаються In Progress. Після приймання наступний окремий
launch охопить immutable history publication, Backup A, restore та paged access.

#### Історично · STUDY-SCALE-01A · PR #42 merged · 16.12.2026

PR #42 merged у `4a6c012`. [Streaming core, перевірки й межі](../07-Implementation/STUDY-SCALE-01A.md)

#### Історично · NATIVE-INSPECTOR-01B · PR #41 merged · 16.12.2026

PR #41 merged у `3cdab313`. Market Inspector показує native crypto-графік
точної ревізії. [Перевірки й обмеження](../07-Implementation/NATIVE-INSPECTOR-01B.md).
PIV-04 і загальна crypto source/coverage qualification відкриті.
FX-Q2 PARTIAL, реальний BI5 FX-Q4 BLOCKED.

#### Історично · NQ-02B / PR35 — F01 remediation · 04.12.2026

NQ02B-F01/P2: query range/hash відокремлено від stable qualified series identity.
Actual SDK/resolver prefix/CVD/features/asof RED2FAIL→GREEN7PASS; foreign inputs і
frozen admission/drift guards збережені. Relevant31backend+5edge/71client/1browser PASS.
[Existing receipt/delta/checks](../07-Implementation/NQ-02B.md). Один final required Windows/Linux PR CI,
one read/pending→checkpoint без polling. **STOP independent focused R2 re-review**;
F01 не закрито self-tests/CI. G01 object-source CLOSED, other gates open.
Без merge/PO activation/Study pilot; original qualification receipts/card unchanged.

#### PR10B F-01/F-02 remediation current · 03.12.2026

**PR #31 overall NEEDS FIX; F-01/F-02 pending independent closure.** Same branch/worktree `pr10b`,
reviewed `e6f8c77`, remediation code/tests `896f6a3a2f4b6b790ad24e1f34622e7dd8ba5b32`.
Explicit editable recovery лише для доведених pre-creation409; unresolved POST зберігає frozen body/key.
Actual running/cancel_requested stages accepted; unknown stages rejected. Backend/guards/CI budgets unchanged.
[Один receipt/RED→GREEN/checks/limits](../07-Implementation/PIV-05-PR10B.md); final HEAD/PR/one-shot CI у PR metadata.
23 targeted Vitest +10 browser +1 real same-key backend regression/build/hygiene PASS.
Один new required Windows/Linux CI; pending→handoff без polling/artifacts/rerun.
**STOP independent focused delta re-review**, recommendation6.1 Sol High/Standard.
Без merge/full audit/Git cleanup/наступних features; PIV-04/PIV-05 та qualification gates OPEN.

#### Historical PIV-05 PR10B delivery · 03.12.2026

PR #30 accepted/merged `ef8d91e` за direct launch; fresh main → `pr10b` worktree,
branch `feat/piv-05-pr10b-study-setup-jobs`. Setup/preflight/durable intent/status/cancel/results candidate,
code/tests/screenshots `d2d78b535d1ab36a40255659b6b7236124feea32`.
[Єдиний receipt/checks/screenshots/limits/CI](../07-Implementation/PIV-05-PR10B.md); final HEAD/PR/one-shot CI у PR metadata.
65 Vitest +1 backend same-key restart regression +3 new browser PASS;12 existing browser regressions PASS.
Build/static/hygiene PASS. Один required Windows/Linux PR CI, pending→handoff без polling/artifacts.
**STOP independent focused R2 intent/idempotency/state review + PO visual acceptance**, без merge/наступного етапу.
Review recommendation6.1 Sol High/Standard; PIV-04/PIV-05 In Progress та quality/source/FX/PIT/rights/resources/engine gates OPEN.
Нижчі PR10A candidate/STOP записи historical; новий quality/source bridge/pilot не launched.

#### Historical PIV-05 PR10A · 03.12.2026

Direct launch після accepted/merged PR #29, fetched `origin/main=d8d4422`; clean worktree `pr10a`,
branch `feat/piv-05-pr10a-research-history`. Read-only Research history/results/navigation candidate,
code/tests/screenshots `e9a025c5d38b8c323941b7a48ae161f70fa98d4f`.
[Єдиний receipt/checks/screenshots/limits/CI](../07-Implementation/PIV-05-PR10A.md). Final delivery HEAD/PR/CI snapshot — у PR metadata.
45 final targeted Vitest PASS, build/static PASS,4 Research browser +8 existing Data/Inspector regressions PASS.
Один required Windows/Linux PR CI; pending→handoff без polling/artifacts.
**STOP focused R1 UI/state/DTO review + PO visual acceptance**, без merge/PR10B.
PIV-04/PIV-05 In Progress; production studies недоступні при native coverage unknown;
quality/source/FX/PIT/rights/resources/engine gates OPEN. Model recommendation:6.1 Sol Medium/Standard.
Нижчі PR09C candidate/NEEDS FIX snapshots historical, superseded direct accepted PR10A launch.

#### Historical PIV-05 PR09C / Windows test regression · 03.12.2026

PR #29: **F-01 containment independently CLOSED/PASS на `73b5e22`** за current re-review.
Overall delivery **NEEDS FIX**: CI47111538425 Linux SUCCESS, Windows pytest897PASS/1FAIL
через missing live child-exit wait і cleanup termination race. Same branch: narrow test
synchronization candidate; product guards/ownership/CI budgets unchanged.
[Один receipt/source/checks/limits](../07-Implementation/PIV-05-PR09C.md#windows-regression--test-synchronization-candidate--03122026).
Один новий required Windows/Linux PR CI, pending→handoff без polling/artifacts/rerun.
**STOP focused delta review**, без merge/PR10; self-tests не final delivery PASS.
PIV-05 In Progress; native coverage/quality/source/PIT/FX/rights/resources/engine gates OPEN.

#### Historical PIV-04 PR08B1 / F01 candidate · 02.12.2026

**Overall NEEDS FIX до independent focused closure.** Independent review10be872 підтвердив PR08B1-F01: bytes-only admission допускав root4096→4098 entries, після failed import old revision verify падав. Same PR #23 remediation candidate code `ef3283100c2b7137cefa0c8fba5a438e2ce2aa9a`: existing traversal резервує peak entries до lock/marker/metadata/stage/journal mutations, conservative stage259entries; cap4096/byte reservations/verify guard/orphan policy unchanged. RED2FAIL/8PASS на old code → final80FX storage PASS24.37s, Ruff/format82files/mypy37modules PASS. Required final-head Windows/Linux CI і exact delivery SHA — у PR description; receipt/checkpoint містить failure logs/commands. F01 addressed candidate, **не CLOSED**. STOP independent focused re-review; без merge/PR08B2/Git cleanup/logging/downloads/config activation/backup. Нижчі implementation/CI дані historical для відповідних SHA; prior green CI не закриває F01.

#### Historical PR08B1 implementation delivery · 02.12.2026

PR #22 accepted+merged `afd80b1ace6d4298b1153bfbf478e14e27931c5e`, refreshed origin/main/GitHub verified; PR08A independent focused R2 PASS на e0c74c9 companion FINAL_REVIEW прочитано. Окремий worktree `pr08b1`, branch `feat/piv-04-pr08b1-fx-store`; original dirty screenshot збережено.

PR08B1 candidate code/tests/contract `9f71ca901ef66f579db8661a1a9526808e071066`: local immutable FX ZSTD quote/quarantine fragments/manifests/revisions, verified no-op/non-overlapping append, explicit conflict, atomic publication/restart/verify, shared owner/heavy та actual native-close lifetime. **506 targeted PASS/3 local physical-symlink SKIP на99c7cc4; final admission fix9f71ca9 —70storage PASS**, Ruff/format82files/mypy37modules PASS. Admission резервує artifacts+manifest+SQLite growth/journal; попередній CI наab64826 superseded, required CI має бути на final HEAD. [Receipt/checkpoints/commands/limits](../07-Implementation/PIV-04-PR08B1.md); exact delivery HEAD/required Windows full+Linux portable CI/actual PR comments у PR description. **STOP independent focused R2 review** schema/facts/interval conflicts/atomicity/recovery/ownership/cancel; CI/self-tests не independent PASS.

**PIV-04 In Progress. PR08A accepted у local/synthetic scope; PR08B1 candidate; PR08B2 pinned FX Research SDK reader pending окремий acceptance/merge/launch.** FX bars/features/HTTP/UI/network acquisition/scheduler/engine/backup integration відсутні. FX-Q2/03 rights/channel/cost, FX-Q4 real-source, FX-Q5 resources, full-history/FX pins/backup/restore/runtime/engine gates OPEN. Без merge/PR08B2/market downloads/AWS/credentials/PO data/config activation/реального backup/Task Scheduler. Нижчі snapshots historical у власному scope.


#### Історично: PIV-04 PR08A · 02.12.2026

PR #21 merged `878a28f63f946f2ed331a3b8122722b2e417fab5`, fetched origin/main verified; PR07C independent PASS25c200b companion review прочитано, accepted у bounded scope. Separate `pr08a` worktree / `feat/piv-04-pr08a-local-fx`; original dirty screenshot збережено.

PR08A candidate: bounded local BI5 decoder (explicit hourly/day/scaling/container), immutable quote/quarantine records із original size bits, separate quality/incomplete failure semantics; pinned IANA calendar/session conversion та explicit closure evidence. Synthetic/local only. [Receipt](../07-Implementation/PIV-04-PR08A.md) містить commands/limits/evidence; exact delivery SHA/required Windows+Linux CI/actual PR comments у PR description. **STOP independent focused R2 review** exact scaling/timebase/source order/quote semantics/DST; self-tests/CI не independent PASS.

PIV-04 **In Progress**. PR07 crypto bounded slices accepted; PR08A local/synthetic qualification candidate, **PR08B native FX storage/reader integration окремий launch**. FX-Q2/03/channel/rights/cost, FX-Q4 real-source і FX-Q5 production resources, full-history/source-quality/runtime/restore/engine gates відкриті. Без merge/наступної частини/market downloads/PO Store/config activation/backup/tasks/UI/engine. Нижчі snapshots historical у власному scope.


#### Історично: PIV-04 PR07C · 02.12.2026

PR #19 independent focused R2 **PASS** на `82a2237`, companion FINAL_REVIEW прочитано; merged `9c55a1f36c47dd8727d6e2b2e51dd4c8a48d567d`. PR07B accepted у bounded completed-bars scope. Refreshed `origin/main=78fb678` також містить merged screenshot-only PR #20. Separate worktree/branch `feat/piv-04-pr07c-causal-features`; сторонній dirty `dev-01.png` у original checkout збережено.

PR07C code/tests/example `64c1156c3062ac07ee66926751a15662b532cae6`: immutable typed feature/bar refs, backward availability as-of/shared eligibility та bounded configurable strict high/low swing baseline. Unconfirmed tails мають null availability/lag; available-but-unavailable records блокують старі значення. Native unknown → null, latest-final/missing source evidence збережені. **211 targeted PASS**, Ruff/format75files/mypy34modules/example PASS; [receipt/AC/commands/limits](../07-Implementation/PIV-04-PR07C.md). Required final Windows full/Linux portable CI → **STOP independent focused R2 review**, self-tests/CI не independent PASS. Exact delivery SHA/CI/comments disposition — у PR description.

**PIV-04 In Progress; PR07C candidate, PR08 FX/calendar pending.** Remaining catalog (BOS/SMC/FVG/ATR/etc.), public Strategy/ResearchContext/EventStudy/engine та native HTTP/Inspector/chart switch не реалізовані цим slice. Native quality/PIT/real-source/rights/resources/production/restore gates відкриті. Без merge/наступної частини/PO Store/downloads/config activation/backup/Scheduler. Нижчі snapshots historical у власному scope.

#### Історично: PIV-04 PR07B · 01.12.2026

PR #18 independent focused R2 **PASS** на `1b54889`, companion FINAL_REVIEW прочитано; merged `e3086162b027d12102962618dcc15d3cbd581187`, GitHub/fetched origin/main verified. PR07A accepted у bounded reader scope; нижчі PR07A candidate/STOP записи історичні.

`feat/piv-04-pr07b-exact-bars` від цього main: bounded completed crypto bars1m/5m/15m, exact OHLC/B/S/V/Delta/Delta%/notional/agg count, explicit anchor/warmup/reset segmented CVD. Code/tests/example `0099013c367d6463926974f9992d37e03f0716a4`; [receipt/commands/limits](../07-Implementation/PIV-04-PR07B.md). **Native coverage залишається unknown: metrics unavailable, complete scan не підвищує coverage.** Eligible math перевірено окремими declared hand fixtures. Targeted152PASS, Ruff/format69files/mypy30modules/example PASS. Required exact-delivery Windows full/Linux portable CI → **STOP independent focused R2 review** exactness/quality/causality/lifetime; self-tests/CI не independent PASS.

PIV-04 In Progress; PR07B candidate. PR07C remaining causal feature helpers/MTF-as-of/swings AC за потреби та PR08 FX/calendar pending, не launched. Native HTTP/Inspector/chart switch, frontend, EventStudy/engine, persistent caches поза slice. Remaining backup/pin/settings UI deferred; PIV-03 production restore/resource/correction та rights/real-source/resources/engine/FX/production gates open. Без merge/deploy/наступного scope/PO Store/downloads/config activation/backup/Scheduler.

#### PIV-04 PR07A current · 01.12.2026

PR #17 merged `8ee6d561832233a8eafeb23d33b8207f00f7d187`, GitHub/fetched `origin/main` verified. UI-R04A technical PASS `093287c` та PO acceptance підтверджені direct launch; нижчі UI-R04A candidate/STOP записи історичні.

Окрема `feat/piv-04-pr07a-pinned-reader` від цього main: immutable `DatasetRef`, exact native crypto `iter_batches`, selected-artifact validation, context-owned native lifetime. Code/test/example `7575bb89b5bc127529c81ff06ce3d6665b781e90`; [receipt/commands/limits](../07-Implementation/PIV-04-PR07A.md). Final targeted SDK29PASS; related pins/ingest/backup/native metadata199PASS/3SKIP на попередньому SDK test set, Ruff/mypy/example PASS. Required exact-delivery Windows full/Linux portable CI → **STOP independent focused R2 review** identity/time/order, pins/integrity, streaming lifetime. Self-tests/CI не independent PASS; без merge/deploy/наступної частини.

PIV-04 In Progress: PR07A candidate; **PR07B exact bars/causal features та PR08 FX adapter/calendar pending**, не launched. Native Inspector/HTTP bars/UI chart switch не входять у PR07A. PIV-03 accepted slices prerequisite, production restore/resource/correction qualification open; не Completed. Remaining backup/pin/settings UI deferred. Engine/FX/rights/resources/real-source/production/restore gates unchanged; PO Store/downloads/config/backup/Scheduler не активовано.

#### UI-R04A current · 30.11.2026

API-UI-02A independent overall **PASS; F-01/F-02 CLOSED** на `cf8c2b3`; companion F02_CLOSURE прочитано. PR #16 merged `17285c9bd8bff574d628a5b459371b27a7aae131`, GitHub/fetched main verified. Нижчі API-UI-02A NEEDS FIX/pending records історичні й superseded цим closure у bounded backend scope.

Direct UI-R04A launch у `feat/ui-r04a-manual-sync` від цього main. [Receipt, checks, screenshots і scope](../07-Implementation/UI-R04A.md); code `86bd99164e27ea89604e02a393fa0a206fd11aac`. Strict manual-sync client + Data Hub config/plan/page5/explicit bounded start/status/receipt/cancel; reload-safe original intent, explicit same-key retry, known-ID GET reconnect, visible polling/stale guards. Local117Vitest/36targeted pytest/build/static та21+1Playwright PASS;12screenshots1440/1280/1024. Required exact-delivery Windows/Linux CI → **STOP focused state/idempotency review + PO visual acceptance**, без merge/deploy. Self-tests не independent PASS.

Test-only CI follow-up `ee4acf0`: initial Windows push/PR CI failed у real-browser harness startup через TEMP8.3alias→Store resolved path mismatch; product/static/431pytest/117Vitest/21browser passed. Actual alias reproducer1FAIL/1PASS→2PASS; canonical scratch.resolve() fix, real offline browser1PASS. [Failure/digests/commands](../07-Implementation/UI-R04A.md#hosted-windows-ci-follow-up--30112026). Frontend/screenshot bytes unchanged; new required exact-head CI після actual harness code change → той самий STOP review/PO gate.


Решта API-UI-02/UI-R04 operations/settings/pins/backup deferred; actual PO config/Store/market downloads/backup/Scheduler не активовано. SDK/engine/FX/rights/resources/production/restore gates open. Старі launch/STOP snapshots нижче historical; наступний scope не запускається автоматично.

F-02 verification follow-up:3b802cf PR CI PASS/push Windows1FAIL/430PASS (observer race). Test-only `f3b4f05` Event synchronization,119targeted/static PASS; [failure/final proof](../07-Implementation/API-UI-02A.md#f-02-focused-remediation--30112026). Required new exact-head CI → STOP independent re-review, F-01 CLOSED/product preserved; overall NEEDS FIX/F-02 pending. Без merge/next stage.

30.11.2026 current: PR #16 **overall NEEDS FIX**; F-01 CLOSED independently на1e7e1d9 і preserved. F-02 discussion_r4739820534 addressed candidate `f02440a`, [receipt/tests](../07-Implementation/API-UI-02A.md#f-02-focused-remediation--30112026),119targeted/static PASS; required CI → **STOP focused independent R2 re-review**, F-02 pending closure. Previous overall PASS/merge recommendation withdrawn. No merge/next stage/UI-R04; gates unchanged. Нижчі F-01 pending snapshots historical.

30.11.2026 current: PR #16 **NEEDS FIX**, reviewed `2c8080a`; F-01 shutdown remediation `3a4b155` у тій самій branch, [receipt](../07-Implementation/API-UI-02A.md#f-01-focused-remediation--30112026).117relevant tests/static PASS; required Windows/Linux CI → **STOP independent focused R2 re-review**, F-01 pending closure. No merge/next stage/UI-R04; решта gates unchanged. Нижчі API-UI-02A initial candidate записи історичні.

30.11.2026 current: UI-R03 technical PASS/F-01/F-02 CLOSED на `e885ea2`, PO visual accepted за direct launch, PR #15 merged `29b0ee7` verified. **API-UI-02A** у `feat/api-ui-02a-manual-sync` від refreshed main: [contract](../04-Architecture/API_SPECIFICATION.md#api-ui-02a--manual-historical-sync-v1), [receipt](../07-Implementation/API-UI-02A.md). Persisted manual sync candidate → required CI → **STOP independent focused R2 review**, без merge. Remaining API-UI-02 operations/settings/backup/pins не launched; UI-R04 не ready. Qualification gates open; нижчі candidate/NEEDS FIX snapshots superseded accepted UI-R03 closure.

30.11.2026: UI-R03 PR #15 **NEEDS FIX** на reviewed `e25d1c8`; F-01/F-02 scoped remediation `2292b11`, [receipt](../07-Implementation/UI-R03.md#f-01f-02-focused-remediation--30112026). Required CI → STOP focused re-review і PO visual acceptance; без merge/API-UI-02/UI-R04. Попередні candidate states нижче історичні.

#### UI-R03 current · 29.11.2026

API-UI-01B independent focused R1 PASS на `ece9f87`, PR #14 merged `e1e1656`. UI-R03 у `feat/ui-r03-native-data` від merged main: native datasets, explicit revisions і existing pins у Data Hub; [receipt](../07-Implementation/UI-R03.md). Code `fa73aa6fa30fdf672337af21169ff58fd5f1eb84`, local browser10PASS, typecheck/build та76Vitest PASS; screenshots synthetic fixture. Required Windows/Linux CI → **STOP focused UI/state review і PO visual acceptance**, без merge/deploy. Native Inspector/bars потребують SDK; наступний API-UI-02 лише окремим launch, UI-R04 залежить від нього. PIV/engine/FX/rights/resources/production/restore gates open. Нижчі launch/candidate записи історичні.

#### API-UI-01B current · 29.11.2026

API-UI-01A independent focused PASS на `0c9bd54`, PR #13 merged `7663f90`; research FINAL_REVIEW прочитано. Clean launch від refreshed main у `feat/api-ui-01b-native-client`. Code `3bfb5337de457d180ad34a53ca4148449635aa83`: окремий strict native metadata client, без visible UI/backend/schema/dependency змін. Actual synthetic backend HTTP fixtures6identities/old pin, native+legacy Vitest76PASS, typecheck/build PASS. [Receipt](../07-Implementation/API-UI-01B.md). Required Windows/Linux CI → **STOP focused R1 review** parsing/identity/linkage/pages/errors; без merge/deploy/UI-R03. Наступне UI-R03 лише окремим launch. PIV/SDK/engine/FX/rights/resources/production gates open. Нижчі launch/candidate записи історичні.

29.11.2026 current: **API-UI-01A** у `feat/api-ui-01a-native-metadata` від fetched `origin/main=c9a5b12`. PR #12 merged; research retrospective CI-T01 focused PASS / F-01 CLOSED на `63bbd43`. [Native metadata contract](../04-Architecture/API_SPECIFICATION.md#api-ui-01a--native-metadata-v1), [implementation receipt](../07-Implementation/API-UI-01A.md): reader/HTTP implemented, required CI → **STOP independent R2 focused review**. Без merge/deploy/UI-R03. Next окремий launch: **API-UI-01B strict native client consumption**, потім **UI-R03**. Native bars/SDK/operations і всі PIV/engine/FX/rights/resources/production gates окремі. Нижчі queue snapshots історичні.

29.11.2026 current: UI-R02 PR #11 independent PASS, merged `4e68621`. **CI-T01** у роботі, [receipt](../07-Implementation/CI-T01.md); required CI → targeted harness review. Після окремого launch — API-UI-01 native metadata; UI-R03 чекає bridge. Таблиця нижче — snapshot до PR #11 merge.

29.11.2026. Поточний direct PO launch — UI-R02; [canonical UI plan](../05-Roadmap-Backlog/UI_IMPLEMENTATION_PLAN.md), [roadmap/AC](../05-Roadmap-Backlog/DEVELOPMENT_BACKLOG.md). UI-R01 independent PASS, PR #10 merged `9c91470`.

| Порядок | Task | State / gate |
|---|---|---|
| 1 | Pivot Final Audit / docs F-01 / docs delivery | DONE; PR3 merged |
| 2 | PIV-01 types/mapping/API compatibility | Accepted у bounded scope |
| 3 | PIV-02 ingestion/planner/sync | Implementation slices accepted; real-source/rights/resources/scheduler gates open |
| 4 | PIV-03 PR05 pins / PR06 scoped backup CLI | Independent PASS; PR8 merged31ed29f; PR9 mergeda20287d; PIV-03 In Progress |
| 5 | **UI-R01 Paper foundation** | Independent PASS, PR #10 merged; [receipt](../07-Implementation/UI-R01.md) |
| 6 | **UI-R02 Data Hub / Market Inspector presentation** | Direct launch; один PR, required CI, focused review gate |
| 7 | Native reader/operations bridges + UI-R03/04 | Planned; API-UI-01/02 prerequisites |
| 8 | SDK/Event Study/Strategy/qualified Backtest/Journal | PIV-04…12 та UI-R05…10 за roadmap; не launched |

Старі DEV/UI-1 receipts — history. No auto-start наступного slice. Actual PO Store/downloads/tasks/backups/deploy у UI-R01 не дозволені. PIV-03/engine/funding/FX/rights/resources/production-volume/power-loss/off-device gates лишаються open. Нові PO inputs інтегруються до відповідного contract/OD, без rerun всього research.
