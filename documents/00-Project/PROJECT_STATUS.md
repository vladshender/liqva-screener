#### Liqva — Project Status, 27.11.2026

#### UX-V2-01 · candidate у PR #36 · 15.12.2026

Paper Research V2 для статистики, спостережень, створення, історії й точних даних запуску. Спільний стиль застосовано також до Data й Inspector без функціональних змін. Кластерна аналітика обмежена кваліфікованими crypto feeds за [уточненим scope](../03-PRD/MVP_SCOPE.md). [Перевірки й скриншоти](../07-Implementation/PILOT-UX-01.md#ux-v2-01--paper-research-v2--15122026).
Код `d7f2533`, 96 Vitest, 38 Playwright та 8 повторних Research після responsive корекції. Один required CI із фіксацією стану у research checkpoint. **STOP для focused R1 review та PO visual acceptance**, без merge і наступних задач.

#### PILOT-UX-01 · candidate для focused UI review та PO visual acceptance · 15.12.2026

Гілка `feat/pilot-ux-01` від `origin/main=8e260f9`, перевірений код `02438c8`.
Огляд Event Study за Paper Research, фактичні середні подій і контролю, читабельні горизонти та історія, точні деталі, UI remediation PILOT-F01.
82 targeted Vitest, 18 Playwright, build/static і скриншоти 1440/1024. [Підсумок і перевірки](../07-Implementation/PILOT-UX-01.md).
Один required Windows/Linux PR run, зі знімком статусу у research checkpoint. **STOP для focused UI review і PO visual acceptance**, без merge та наступного етапу.

#### NQ-02B / PR35 — F01 remediation / NEEDS FIX до re-review · 04.12.2026

NQ02B-F01/P2: query range/hash відокремлено від stable qualified series identity.
Actual SDK/resolver prefix/CVD/features/asof RED2FAIL→GREEN7PASS; foreign inputs і
frozen admission/drift guards збережені. Relevant31backend+5edge/71client/1browser PASS.
[Existing receipt/delta/checks](../07-Implementation/NQ-02B.md). Один final required Windows/Linux PR CI,
one read/pending→checkpoint без polling. **STOP independent focused R2 re-review**;
F01 не закрито self-tests/CI. G01 object-source CLOSED, other gates open.
Без merge/PO activation/Study pilot; original qualification receipts/card unchanged.

#### Historical PR10B F-01/F-02 remediation · 03.12.2026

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

#### API-UI-02A F-02 current · 30.11.2026

Initial3b802cf PR CI PASS, push Windows observer race1FAIL/430PASS diagnosed/reproduced. Test-only correction `f3b4f05`, final119targeted/static PASS; [actual receipt/proof](../07-Implementation/API-UI-02A.md#f-02-focused-remediation--30112026). New exact-head CI pending після code/test delta; F-01 product CLOSED/preserved, overall NEEDS FIX до F-02 independent closure.

PR #16 **overall NEEDS FIX** на reviewed `1e7e1d9`; F-01 independently CLOSED і preserved, F-02 current cancellation guard candidate `f02440a`, [receipt/preservation](../07-Implementation/API-UI-02A.md#f-02-focused-remediation--30112026).119targeted tests/static PASS; required CI → STOP independent focused R2 re-review F-02. Actual bot P2 thread unresolved/pending closure; previous overall PASS/merge recommendation withdrawn. No merge/next stage/UI-R04, gates unchanged. Нижчі F-01 pending записи historical.

#### API-UI-02A F-01 · 30.11.2026

PR #16 **NEEDS FIX** на `2c8080a`; focused shutdown remediation code `3a4b155`, [receipt/regressions](../07-Implementation/API-UI-02A.md#f-01-focused-remediation--30112026).117relevant tests/static checks PASS; required exact-head Windows/Linux CI → STOP independent R2 re-review. F-01 pending independent closure. Без merge/наступного етапу/UI-R04; qualification gates unchanged.

#### API-UI-02A current · 30.11.2026

UI-R03 technical PASS/F-01/F-02 CLOSED на `e885ea2`, PO visual accepted за direct launch; PR #15 merged `29b0ee7`, GitHub/fetch verified. `feat/api-ui-02a-manual-sync` від main: [persisted manual sync facade receipt](../07-Implementation/API-UI-02A.md), backend-only candidate, required Windows/Linux CI → **STOP independent focused R2 review**. API-UI-02 не complete: automatic operations/settings/backup/pin mutations окремо; UI-R04 не ready/не launched. Без merge/deploy/PO activation/task registration/market downloads/backup; engine/FX/rights/resources/production/restore gates open. Нижчі UI-R03 pending/NEEDS FIX records історичні.

#### UI-R03 focused remediation · 30.11.2026

PR #15 independent **NEEDS FIX** на `e25d1c8`; scoped F-01/F-02 remediation code `2292b11`, [receipt та screenshots](../07-Implementation/UI-R03.md#f-01f-02-focused-remediation--30112026). Required CI → STOP independent focused re-review і PO visual acceptance; findings не закриваються self-tests. Без merge/API-UI-02/UI-R04.

#### UI-R03 current · 29.11.2026

API-UI-01B independent focused R1 PASS на `ece9f87`, PR #14 merged `e1e1656`. UI-R03 у `feat/ui-r03-native-data` від merged main: native datasets, explicit revisions і existing pins у Data Hub; [receipt](../07-Implementation/UI-R03.md). Code `fa73aa6fa30fdf672337af21169ff58fd5f1eb84`, local browser10PASS, typecheck/build та76Vitest PASS; screenshots synthetic fixture. Required Windows/Linux CI → **STOP focused UI/state review і PO visual acceptance**, без merge/deploy. Native Inspector/bars потребують SDK; наступний API-UI-02 лише окремим launch, UI-R04 залежить від нього. PIV/engine/FX/rights/resources/production/restore gates open. Нижчі launch/candidate записи історичні.

#### API-UI-01B current · 29.11.2026

API-UI-01A independent focused PASS на `0c9bd54`, PR #13 merged `7663f90`; research FINAL_REVIEW прочитано. Clean launch від refreshed main у `feat/api-ui-01b-native-client`. Code `3bfb5337de457d180ad34a53ca4148449635aa83`: окремий strict native metadata client, без visible UI/backend/schema/dependency змін. Actual synthetic backend HTTP fixtures6identities/old pin, native+legacy Vitest76PASS, typecheck/build PASS. [Receipt](../07-Implementation/API-UI-01B.md). Required Windows/Linux CI → **STOP focused R1 review** parsing/identity/linkage/pages/errors; без merge/deploy/UI-R03. Наступне UI-R03 лише окремим launch. PIV/SDK/engine/FX/rights/resources/production gates open. Нижчі launch/candidate записи історичні.

#### API-UI-01A current · 29.11.2026

PR #12 merged `c9a5b12`; research retrospective focused closure **PASS / F-01 CLOSED** на `63bbd43` прочитано, historical NEEDS FIX superseded. Direct launch у `feat/api-ui-01a-native-metadata` від refreshed main: additive read-only native metadata HTTP, actual manifests/identity/pins та explicit opt-in root без AppSync. [Contract](../04-Architecture/API_SPECIFICATION.md#api-ui-01a--native-metadata-v1), [receipt/checks/code identity](../07-Implementation/API-UI-01A.md). **Candidate для independent R2 focused review після required CI; без merge/UI-R03.** API-UI-01B strict client consumption — наступний окремий launch, потім dependent UI-R03. PIV-03 In Progress; engine/FX/rights/resources/production-volume/restore та native SDK gates open. Нижче — historical records.

#### CI-T01 current · 29.11.2026

UI-R02 PR #11 independent PASS і merged `4e68621`. CI-T01 bounded tooling fix у `fix/ci-t01-check-timeouts`, [receipt](../07-Implementation/CI-T01.md); required CI та focused review pending. Без merge/API-UI-01/UI-R03. Нижчі UI-R02 candidate records historical.

#### UI-R02 — поточний launch · 29.11.2026

PR #10 / UI-R01 independent focused PASS на `671eab9`, merged `9c91470`; CI-T01 initial Windows timeout пройшов після одного targeted rerun. UI-R02 у branch `feat/ui-r02-data-inspector`: Data Hub / Inspector presentation, один PR та required CI, потім focused review; без merge/UI-R03. Попередні candidate/STOP записи нижче історичні. [UI plan](../05-Roadmap-Backlog/UI_IMPLEMENTATION_PLAN.md), [operating policy](../00-Project/DEVELOPMENT_OPERATING_POLICY.md).

#### Історично: UI-R01 Paper Research · 28.11.2026

PR #9 / PIV-03 PR06 отримав independent **PASS** на `889eb54095e3457fc6e66edc24cd52e6bd71a5c9` і merged у `a20287dc3e9b027264f723b1d87bded59d778a9f`; GitHub та fetched origin/main перевірено. Новий direct PO launch: `feat/ui-r01-paper-foundation` від цього main. Paper shell/tokens/controls/session-safe navigation поверх чинних Data/Inspector APIs; backend/schema/locks/dependencies без змін. [Canonical UI plan](../05-Roadmap-Backlog/UI_IMPLEMENTATION_PLAN.md), [UI-R01 receipt](../07-Implementation/UI-R01.md).

Code `40cd1b1af58446a764747aa0418218cee4cd93fe`; final local full exit0:368pytest/5physical-symlinkSKIP,49Vitest,9Playwright/static/build/child cleanup PASS. Required exact-delivery CI та final docs SHA — у PR delivery.

**UI-R01 candidate — independent UI/code review pending. STOP після PR/required CI**, без merge/deployment/UI-R02. Наступний UI-R02 — Data Hub/Inspector presentation за окремим launch. PIV-03 In Progress; native reader/operations HTTP bridges, engine/FX/rights/resources/production-volume/restore gates відкриті. Нижче — historical delivery records; їхні pending/STOP не є поточною чергою.

#### Історично: PR06 candidate — STOP для independent review · 28.11.2026

PR05 independent PASS на `f759faa`, PR8 merged `31ed29f56e8636e1560760598c27a092b868dc27`. Direct launch за [PO-P09](../02-Decisions/2026-11-28_Backup_Policy.md) виконано у `feat/piv-03-pr06-scoped-backup`; inherited12tracked+1policy збережено й включено окремим docs commit `c576d49`. [Один PR06 receipt](../07-Implementation/piv-03-pr06/README.md) містить inventory/CLI/rollback/limits/actual evidence. A backup/restore implemented metadata/manifests/settings без market bytes; B separate manual initial/incremental selected crypto-v2 filesystem snapshots із shared-reference reuse. New-root old/new pins/facts перевірено після source unavailable; backup validity/data integrity/full-run reproducibility розділені. Retention/source GC лише preview, no deletion; UI/server→PC transport deferred.

Local Windows full PASS:368pytest/5physical-symlinkSKIP,41Vitest,8Playwright,build/static/pip та owned-child cleanup. Focused50PASS/1SKIP; initial Windows flush defect і restricted hard-link failure збережені у receipt. Exact final SHA/required Windows full+Linux portable CI — у PR delivery; self-tests не independent PASS. **PIV-03 In Progress; STOP для independent PR06 review після PR/required CI.** Без merge/deploy/actual PO backup/market downloads/task registration/next features. Full-run/engine, production-volume/rights/resources/power-loss/correction/compaction gates відкриті. Нижче — historical delivery records у власному scope.


#### Поточний PIV-03 PR05 · 28.11.2026

PR04 independent PASS на `d5895df`, PR04-F01 CLOSED; PR7 merged `63f1088edbed079bb8262f76d4c5b801d401f8ea`. PIV-02 implementation slices accepted; real-source/rights/resources/scheduler/physical-console qualification gates відкриті. Попередні NEEDS FIX/candidate paragraphs нижче — історія своїх baseline.

Direct launch PR05 дозволяє implementation/tests/branch/commit/push/PR/required CI. Branch `feat/piv-03-pr05-manifests-pins` від actual main `63f1088`: immutable pins explicit series/revision, shared crypto-snapshot-v2 references, durable metadata/list/verify і bounded exact facts. [PR05 receipt](../07-Implementation/piv-03-pr05/README.md) — commands, actual results, source identity, compatibility та rollback. **PIV-03 In Progress; STOP для independent review PR05.** Full run reproducibility/restore не qualified; PR06/GC/correction/compaction/SDK/engine/UI integration не реалізовано.

#### PR04-F01 — NEEDS FIX до focused re-review · 28.11.2026

Independent PR7 review на `b6a623a912aa77efbcec0a4aea900205278a1423` підтвердив refresh starvation. Scoped remediation: stable oldest-next_retry-first ordering із existing persisted progress, без schema/API/UI/dependency/publication/owner changes. New5regressions red→green: multi-instrument/period catch-up, all-verified refresh, repeated due runs та actual new-process restarts, retry/blocked/cooldown guards. [Current receipt](../07-Implementation/piv-02-pr04/README.md) містить actual evidence/results. Self-tests/CI не закривають PR04-F01; PR03 SIGINT finding лишається closed. **PIV-02 In Progress; STOP для focused independent re-review**, без merge/deploy/task registration/real downloads/PIV-03. Initial delivery results нижче — історія baseline.

Remediation actual local full PASS:271pytest/2physical-symlinkSKIP,41Vitest,8Playwright,build/static/pip і actual child cleanup. New regression red5FAIL→green5PASS. Final code SHA/required Windows full+Linux portable CI — у PR7 focused delivery; independent closure ще немає.

#### Поточний PIV-02 PR04 · 28.11.2026

PR6/PR03 merged `7d1fc065e0007137f0e3c3656edf938fed0fe5fa`; SIGINT F-01 independent PASS на `e0bccb7`. Direct PO launch PR04 виконується на `feat/piv-02-pr04-historical-sync`: shared config/planner, bounded archive acquisition та app/headless service, persisted object progress/retry, opt-in Task Scheduler commands. [PR04 receipt](../07-Implementation/piv-02-pr04/README.md) — operator usage, actual checks/CI, limits та rollback. Existing PR03 parser/publication reused; separate v2 root, actual app writer/heavy coordination; legacy reader/Store schema/UI/dependencies незмінні.

**PIV-02 In Progress, PR04 candidate для independent review.** Merge/deploy/реєстрація task/market downloads/full backfill/наступні milestones не виконуються. Real-source/rights/production-volume/resource, actual OS scheduler, pins/restore, FX і engine gates відкриті. Старі candidate/NEEDS FIX/STOP paragraphs нижче — історія; актуальний PR03 gate superseded independent PASS і merge.

PR04 local Windows full PASS:266pytest/2symlinkSKIP,41Vitest,8Playwright,build/static/pip і actual child cleanup; focused129PASS. Actual commands/fingerprints у linked PR04 receipt. Required remote exact-HEAD Windows/Linux CI та final Git identity фіксуються у PR delivery; independent PR04 PASS не заявлено.

#### Поточний PIV-02 PR03 candidate

**NEEDS FIX до focused independent re-review F-01.** Independent `SIGINT_FOLLOWUP.md` supersedes original PR03 PASS/merge recommendation на `d910049`. Direct PO focused remediation: production SIGINT handler лише sticky request assignment; native interruption — dispatcher поза handler під existing lifetime lock, без RLock/native reentry. [Focused receipt/results/limits](../07-Implementation/piv-02-pr03/README.md#sigint-f-01-focused-remediation). Self-tests/CI не закривають independent finding. Merge/deploy/PR04 не виконуються.

PR5 merged `c2bb1f8`, independent PR02 PASS на `67e995f`; PIV-01 accepted у межах types/mapping/API compatibility. Direct PO launch PR03 отримано; branch `feat/piv-02-pr03-crypto-ingest`. Реалізовано bounded local aggTrades ingest для BTC/ETH/SOL × Spot/USD-M, daily/monthly streaming, exact v2 Parquet ZSTD та atomic affected-day publication у separate explicit root. CLI ingest/verify; legacy HTTP/user Store не активує v2. [PR03 receipt](../07-Implementation/piv-02-pr03/README.md) містить actual checks/resource measurements та qualification boundaries.

PR03 — implementation candidate перед independent review. **PIV-02 In Progress**, PR04 planner/headless scheduler pending. Real-source six-history coverage, monthly production volume/capacity, durable research pins/GC/backup/restore, engine/FX/Journal не qualified цим PR. Merge/deploy/full-history та наступні slices не виконуються. Нижче — історія попередніх gates.

#### Поточний PIV-01 PR02 candidate · 27.11.2026

PR4/PR01 independent review PASS і merge `d27577642c38f99ea7abf372b051ccb3ed65a917` підтверджено; direct PO launch PR02 отримано. Branch `feat/piv-01-pr02-api-client`; inherited FX docs delta окремо в `b23b760a19afae85caa2b8ec5609a94d8ffc2de0`. Additive instrument-aware v2 catalog/datasets/pinned revisions/bars/pairs реально інтегровані у Data/Lab; v1 BTC contracts/import lifecycle збережені. [PR02 receipt](../07-Implementation/piv-01-pr02/README.md) — актуальні checks/CI/compatibility/no-mutation evidence та межі.

PR02 implementation candidate перед independent code review; **весь PIV-01 Completed не заявлено**. Multi-symbol/FX ingest, engine/Journal/durable pins/restore відсутні; FX rights/reliability/storage та engine qualification лишаються відкритими. Merge/deploy/наступні milestones не виконуються. Нижче записи попередніх delivery scopes, які цей current block уточнює.

**Product pivot: Personal Trading Research Laboratory.** Historical-only, local Windows, one user, Crypto 6 feeds + Forex, Python Event Study/Backtest, reproducible research history, real Trading Journal. Старий A→B-S roadmap superseded.

**Readiness PIV-01 PR01: PASS за Independent Final Audit; F-01 закрито на рівні документації після Tech Lead focused review PASS, переданого PO.** Documentation PR3 merged; прямий launch PR01 отримано, implementation candidate очікує independent code review. Повний backtesting MVP не ready до реалізації всім обсягом; engine funding/liquidation, FX data/channel, historical specs і resource gates відкриті. Це не повтор старого DEV-01 readiness.

#### PIV-01 PR01 — реалізований slice, independent review pending

Прямий PO launch після merged Documentation PR3 (`7a9680d75226119dc1a944dc9cd5f0e7335c4903`); branch `feat/piv-01-pr01-identity-mapping` від verified origin/main. Реалізовано additive v2 instrument/series/event identities, exact time/numeric profiles, execution/quote capability boundary, scoped legacy mask, read-only v1 adapter та bounded CLI mapping/dry-run без activation. V1 source/storage/API/UI не змінюються. [Receipt](../07-Implementation/piv-01-pr01/README.md) містить commands/runtime/input/code hashes та proof originals unchanged. **Це PR01, не весь PIV-01**; PR02 API/client compatibility не розпочато. STOP для independent code review; merge/deploy/наступні slices не авторизовані.

#### Forex benchmark integration — 27.11.2026

[FX card](../08-Pivot-20261127/FOREX_BENCHMARK_INTEGRATION.md):56daily/1344hourly records і1736JSON/CSV fields звірені;2.887Mreceived quotes →19.196MBZSTD.53days incomplete,583hour errors,3emptyhours та96crossedquotes; full backfill/sync NOT READY. Python3.12/DuckDB1.5.6 benchmark не product3.13/1.4.5 qualification. OD-02 partial, OD-03/07 відкриті; FX-Q2…Q5 плануються окремо.500+GBplanned не measured reserve; allCryptoZIP додають≈206GB до working300–450GB scenario. PIV-01/API/neutral SDK продовжуються. PR4 має independent review PASS на87b53ff; перед наступним launch перевірити merge, який цей FX task не виконує.

#### Implemented baseline

Старт delivery: HEAD f0192f110bccb271c60a41c789213d4e2344f6b2, попередня гілка feat/ui-01-penpot-m1; product code 53d3d49. Remote main dc518aab96575aa062bf4e341e2bc6f15a938bb7, UI-1/PR2 merged; його дерево ідентичне стартовому HEAD. Окрема гілка документації docs/product-pivot-delivery створена зі стартового HEAD зі збереженням усіх 22 tracked modifications і 24 untracked files. Exact BTC trade ingestion, immutable atomic SQLite/Parquet store,1m/5m/15m bars/Delta/CVD, independent/paired Data/Lab, security/cancel/retry. Previous delivery69 pytest/20 Vitest/7 Playwright та CI success; ці тести не запускались заново заради зміни документації.

Не integrated у product runtime: multi-symbol/Forex ingest/API (v2 types/mapping уже в PR01), automatic daily sync/backfill, full backup/restore/pins, Python strategy registry/SDK, Event Study/history, simulated trading/accounting, real Journal. Згадки target у документах не змінюють цей status.

#### Виконано в pivot task

Інвентаризація251 tracked docs/evidence і68 protected code/test/runtime/workflow hashes; всі10 input files (prompt+9inputs), повний offline CSV/JSON audit.205.924 GB ZIP та130.244 GB raw forecast підтверджено як різні claims. Нові bounded public auxiliary probes і Windows isolated Nautilus1.231.0 experiment; native FX/cross-market/repeat smoke PASS, funding cashflow mismatch → engine NOT_QUALIFIED. Product source/DB/locks/refs не змінено.

Канонічні PRD/Scope/Architecture/Data/API/SDK/Execution/Statistics/UX/Operations/ADR/Backlog/agent workflow фактично reconciled; originals byte-preserved у90-History. [Audit](../08-Pivot-20261127/AUDIT.md), [research](../08-Pivot-20261127/RESEARCH.md), [change report](../08-Pivot-20261127/RECONCILIATION.md), [final consistency receipt](../08-Pivot-20261127/final-consistency.json).

#### Наступне

Independent Final Audit та documentation delivery PR3 завершені; поточна дія — independent code review PIV-01 PR01. [Delivery inventory/evidence](../08-Pivot-20261127/RECONCILIATION.md) містить provenance і scope перевірок. Engine/FX/data/channel/rights/resource/restore gates лишаються відкритими. PR01 реалізує лише types/mapping/dry-run; PR02 вимагає окремого наступного launch. Повний PIV-01 не завершено. Не продовжувати старі DEV-06/09 або live features. [Open decisions](../02-Decisions/OPEN_DECISIONS.md) розділяє upstream constraints і downstream gates; Forex benchmark/R4 інтегруються без повтору всього audit. Ручний PO utility лишається acceptance, не автоматично PASS.

Documentation delivery exception: `.gitignore` отримав лише narrow allowlist для чотирьох нових canonical Markdown paths, які старі ignore rules приховували. Product source/tests/dependencies/workflow незмінні; final check розрізняє67 unchanged protected files і цю одну documentation-config зміну.
