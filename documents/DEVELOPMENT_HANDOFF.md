#### Liqva pivot — development handoff

#### NATIVE-INSPECTOR-01B · передача на незалежний review і приймання PO · 16.12.2026

Кандидат від `origin/main=d9f1a77` після merge PR #40. Дані відкривають
зафіксовану crypto-ревізію в Market Inspector. [Перевірки й скриншоти](07-Implementation/NATIVE-INSPECTOR-01B.md).
Наступний крок — focused independent R2/R1 review і PO visual acceptance.
Загальні crypto source/coverage і FX gates відкриті.

#### Історично · NATIVE-INSPECTOR-01A · PR #40 merged

Кандидат від `origin/main=0e1a3f3` після merge PR #39 читає native crypto
OHLC/Volume/Delta/CVD через чинний pinned SDK.
[Перевірки, межі й наступний крок](07-Implementation/NATIVE-INSPECTOR-01A.md).
Загальна crypto source/coverage qualification і FX gates відкриті.

#### Історично · NQ-02B / PR35 — F01 remediation · 04.12.2026

NQ02B-F01/P2: query range/hash відокремлено від stable qualified series identity.
Actual SDK/resolver prefix/CVD/features/asof RED2FAIL→GREEN7PASS; foreign inputs і
frozen admission/drift guards збережені. Relevant31backend+5edge/71client/1browser PASS.
[Existing receipt/delta/checks](07-Implementation/NQ-02B.md). Один final required Windows/Linux PR CI,
one read/pending→checkpoint без polling. **STOP independent focused R2 re-review**;
F01 не закрито self-tests/CI. G01 object-source CLOSED, other gates open.
Без merge/PO activation/Study pilot; original qualification receipts/card unchanged.

#### Historical PR10B F-01/F-02 remediation · 03.12.2026

**PR #31 overall NEEDS FIX; F-01/F-02 pending independent closure.** Same branch/worktree `pr10b`,
reviewed `e6f8c77`, remediation code/tests `896f6a3a2f4b6b790ad24e1f34622e7dd8ba5b32`.
Explicit editable recovery лише для доведених pre-creation409; unresolved POST зберігає frozen body/key.
Actual running/cancel_requested stages accepted; unknown stages rejected. Backend/guards/CI budgets unchanged.
[Один receipt/RED→GREEN/checks/limits](07-Implementation/PIV-05-PR10B.md); final HEAD/PR/one-shot CI у PR metadata.
23 targeted Vitest +10 browser +1 real same-key backend regression/build/hygiene PASS.
Один new required Windows/Linux CI; pending→handoff без polling/artifacts/rerun.
**STOP independent focused delta re-review**, recommendation6.1 Sol High/Standard.
Без merge/full audit/Git cleanup/наступних features; PIV-04/PIV-05 та qualification gates OPEN.

#### Historical PIV-05 PR10B delivery · 03.12.2026

PR #30 accepted/merged `ef8d91e` за direct launch; fresh main → `pr10b` worktree,
branch `feat/piv-05-pr10b-study-setup-jobs`. Setup/preflight/durable intent/status/cancel/results candidate,
code/tests/screenshots `d2d78b535d1ab36a40255659b6b7236124feea32`.
[Єдиний receipt/checks/screenshots/limits/CI](07-Implementation/PIV-05-PR10B.md); final HEAD/PR/one-shot CI у PR metadata.
65 Vitest +1 backend same-key restart regression +3 new browser PASS;12 existing browser regressions PASS.
Build/static/hygiene PASS. Один required Windows/Linux PR CI, pending→handoff без polling/artifacts.
**STOP independent focused R2 intent/idempotency/state review + PO visual acceptance**, без merge/наступного етапу.
Review recommendation6.1 Sol High/Standard; PIV-04/PIV-05 In Progress та quality/source/FX/PIT/rights/resources/engine gates OPEN.
Нижчі PR10A candidate/STOP записи historical; новий quality/source bridge/pilot не launched.

#### Historical PIV-05 PR10A · 03.12.2026

Direct launch після accepted/merged PR #29, fetched `origin/main=d8d4422`; clean worktree `pr10a`,
branch `feat/piv-05-pr10a-research-history`. Read-only Research history/results/navigation candidate,
code/tests/screenshots `e9a025c5d38b8c323941b7a48ae161f70fa98d4f`.
[Єдиний receipt/checks/screenshots/limits/CI](07-Implementation/PIV-05-PR10A.md). Final delivery HEAD/PR/CI snapshot — у PR metadata.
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
[Один receipt/source/checks/limits](07-Implementation/PIV-05-PR09C.md#windows-regression--test-synchronization-candidate--03122026).
Один новий required Windows/Linux PR CI, pending→handoff без polling/artifacts/rerun.
**STOP focused delta review**, без merge/PR10; self-tests не final delivery PASS.
PIV-05 In Progress; native coverage/quality/source/PIT/FX/rights/resources/engine gates OPEN.

#### Historical PIV-05 PR09A candidate · 03.12.2026

PR #26 accepted/merged `9d54bd4`; PR08B2 reviewed6ab474f/CI47051960412 SUCCESS.
PR09A candidate від цього fresh main: pure crypto Event Study, fixed controls/censoring,
offline synthetic JSON. [Єдиний receipt/source/checks/limits](07-Implementation/PIV-05-PR09A.md).
127targetedPASS/static/example PASS; final HEAD/PR/one-shot required CI status у PR description.
**STOP independent focused R2 review**, без merge/наступних задач; pending CI → handoff без polling.
PIV-04 In Progress; native eligibility/FX bases/Inspector/real-source gates OPEN. PR09B/PR10 окремо.

#### Historical PIV-04 PR08B2 candidate · 03.12.2026

PR #25 accepted + merged `232e3c56efdcd72f54ddc563116d989bcfba29fd`; OBS-F01 independently CLOSED/PASS на d45cd8e, CI46985255334 SUCCESS. PR #23 storage/F01 та PR #24 CI policy accepted/merged; cleanup/adoption не повторюються.

Separate `feat/piv-04-pr08b2-fx-reader` / `pr08b2` від цього origin/main: exact explicit FX revision reader, selected integrity/range/quarantine/read-only/lifetime, offline example. Code/tests/contract `5d079d6fbf812217e7625e67678efeba2a58fec0`; final35readerPASS, relevant storage/crypto/OBS regressions, static/example PASS. [Єдиний receipt/commands/limits/GitHub sandbox diagnosis](07-Implementation/PIV-04-PR08B2.md). Final HEAD/PR/CI snapshot у PR description; один required Windows/Linux PR CI, pending→checkpoint/handoff без polling/artifacts.

**STOP independent focused R2 review** identity/profile/exact facts/range/quarantine/selected integrity/lifetime; без merge/наступних задач. PIV-04 In Progress; frozen ref не persisted FX pin/GC protection. FX bases/quality/real-source/end-to-end capability checkpoint окремим launch; rights/cost/resources/full history/pins/restore/engine gates OPEN. Подальші candidate/pending snapshots історичні та не визначають поточну чергу.

#### Historical OBS-01 candidate · 03.12.2026

PR #24 accepted + merged `864a053dd692a3adf646373047aa9f9fa09bdaca`; reviewed2791072/required CI46978880473 SUCCESS. OBS-01 candidate у `feat/obs-01-local-logging`: bounded stdlib JSONL/stderr, app/HTTP/manual-sync/FX CLI boundaries, allowlisted diagnostics і owner-scoped rotation. [Receipt/tests/limits](07-Implementation/OBS-01.md). Required Windows/Linux CI → **STOP focused R1 logging/redaction review**, без merge/PR08B2. GIT cleanup не повторюється; PR08B2 — next separate launch, qualification gates open. Старі candidate/pending snapshots нижче historical у власному scope.

#### Historical GIT-H01 / CI-T02 · 02.12.2026

PR08B1 accepted + merged: PR #23, merge `535534b26a928cbe739a48599ac4dd104789a65f`; independent F01 CLOSED/PASS на `6e5addc` (closure: research/operations/piv-04-pr08b1-review-20261202/CLOSURE.md). Scope — synthetic FX storage, PIV-04 In Progress; remaining qualification gates відкриті. Попередній NEEDS FIX нижче historical і superseded цим closure.

Maintenance `chore/ci-policy-streamline` від цього main: PR checks Windows full/Linux portable, push лише main, isolated PR concurrency; approved02.12 operating-policy adoption. [Єдиний receipt/checkpoint](07-Implementation/CI-T02.md) містить Git cleanup, validation і delivery status. Final required CI → короткий R1 workflow review/PO disposition. **STOP після відкриття maintenance PR, без merge.** Наступна черга після maintenance acceptance: OBS-01 → PR08B2; обидві задачі не launched.

#### Historical PIV-04 PR08B1 / F01 candidate · 02.12.2026

**Overall NEEDS FIX до independent focused closure.** Independent review10be872 підтвердив PR08B1-F01: bytes-only admission допускав root4096→4098 entries, після failed import old revision verify падав. Same PR #23 remediation candidate code `ef3283100c2b7137cefa0c8fba5a438e2ce2aa9a`: existing traversal резервує peak entries до lock/marker/metadata/stage/journal mutations, conservative stage259entries; cap4096/byte reservations/verify guard/orphan policy unchanged. RED2FAIL/8PASS на old code → final80FX storage PASS24.37s, Ruff/format82files/mypy37modules PASS. Required final-head Windows/Linux CI і exact delivery SHA — у PR description; receipt/checkpoint містить failure logs/commands. F01 addressed candidate, **не CLOSED**. STOP independent focused re-review; без merge/PR08B2/Git cleanup/logging/downloads/config activation/backup. Нижчі implementation/CI дані historical для відповідних SHA; prior green CI не закриває F01.

#### Historical PR08B1 implementation delivery · 02.12.2026

PR #22 accepted+merged `afd80b1ace6d4298b1153bfbf478e14e27931c5e`, refreshed origin/main/GitHub verified; PR08A independent focused R2 PASS на e0c74c9 companion FINAL_REVIEW прочитано. Окремий worktree `pr08b1`, branch `feat/piv-04-pr08b1-fx-store`; original dirty screenshot збережено.

PR08B1 candidate code/tests/contract `9f71ca901ef66f579db8661a1a9526808e071066`: local immutable FX ZSTD quote/quarantine fragments/manifests/revisions, verified no-op/non-overlapping append, explicit conflict, atomic publication/restart/verify, shared owner/heavy та actual native-close lifetime. **506 targeted PASS/3 local physical-symlink SKIP на99c7cc4; final admission fix9f71ca9 —70storage PASS**, Ruff/format82files/mypy37modules PASS. Admission резервує artifacts+manifest+SQLite growth/journal; попередній CI наab64826 superseded, required CI має бути на final HEAD. [Receipt/checkpoints/commands/limits](07-Implementation/PIV-04-PR08B1.md); exact delivery HEAD/required Windows full+Linux portable CI/actual PR comments у PR description. **STOP independent focused R2 review** schema/facts/interval conflicts/atomicity/recovery/ownership/cancel; CI/self-tests не independent PASS.

**PIV-04 In Progress. PR08A accepted у local/synthetic scope; PR08B1 candidate; PR08B2 pinned FX Research SDK reader pending окремий acceptance/merge/launch.** FX bars/features/HTTP/UI/network acquisition/scheduler/engine/backup integration відсутні. FX-Q2/03 rights/channel/cost, FX-Q4 real-source, FX-Q5 resources, full-history/FX pins/backup/restore/runtime/engine gates OPEN. Без merge/PR08B2/market downloads/AWS/credentials/PO data/config activation/реального backup/Task Scheduler. Нижчі snapshots historical у власному scope.


#### Історично: PIV-04 PR08A · 02.12.2026

PR #21 merged `878a28f63f946f2ed331a3b8122722b2e417fab5`, fetched origin/main verified; PR07C independent PASS25c200b companion review прочитано, accepted у bounded scope. Separate `pr08a` worktree / `feat/piv-04-pr08a-local-fx`; original dirty screenshot збережено.

PR08A candidate: bounded local BI5 decoder (explicit hourly/day/scaling/container), immutable quote/quarantine records із original size bits, separate quality/incomplete failure semantics; pinned IANA calendar/session conversion та explicit closure evidence. Synthetic/local only. [Receipt](07-Implementation/PIV-04-PR08A.md) містить commands/limits/evidence; exact delivery SHA/required Windows+Linux CI/actual PR comments у PR description. **STOP independent focused R2 review** exact scaling/timebase/source order/quote semantics/DST; self-tests/CI не independent PASS.

PIV-04 **In Progress**. PR07 crypto bounded slices accepted; PR08A local/synthetic qualification candidate, **PR08B native FX storage/reader integration окремий launch**. FX-Q2/03/channel/rights/cost, FX-Q4 real-source і FX-Q5 production resources, full-history/source-quality/runtime/restore/engine gates відкриті. Без merge/наступної частини/market downloads/PO Store/config activation/backup/tasks/UI/engine. Нижчі snapshots historical у власному scope.


#### Історично: PIV-04 PR07C · 02.12.2026

PR #19 independent focused R2 **PASS** на `82a2237`, companion FINAL_REVIEW прочитано; merged `9c55a1f36c47dd8727d6e2b2e51dd4c8a48d567d`. PR07B accepted у bounded completed-bars scope. Refreshed `origin/main=78fb678` також містить merged screenshot-only PR #20. Separate worktree/branch `feat/piv-04-pr07c-causal-features`; сторонній dirty `dev-01.png` у original checkout збережено.

PR07C code/tests/example `64c1156c3062ac07ee66926751a15662b532cae6`: immutable typed feature/bar refs, backward availability as-of/shared eligibility та bounded configurable strict high/low swing baseline. Unconfirmed tails мають null availability/lag; available-but-unavailable records блокують старі значення. Native unknown → null, latest-final/missing source evidence збережені. **211 targeted PASS**, Ruff/format75files/mypy34modules/example PASS; [receipt/AC/commands/limits](07-Implementation/PIV-04-PR07C.md). Required final Windows full/Linux portable CI → **STOP independent focused R2 review**, self-tests/CI не independent PASS. Exact delivery SHA/CI/comments disposition — у PR description.

**PIV-04 In Progress; PR07C candidate, PR08 FX/calendar pending.** Remaining catalog (BOS/SMC/FVG/ATR/etc.), public Strategy/ResearchContext/EventStudy/engine та native HTTP/Inspector/chart switch не реалізовані цим slice. Native quality/PIT/real-source/rights/resources/production/restore gates відкриті. Без merge/наступної частини/PO Store/downloads/config activation/backup/Scheduler. Нижчі snapshots historical у власному scope.

#### Історично: PIV-04 PR07B · 01.12.2026

PR #18 independent focused R2 **PASS** на `1b54889`, companion FINAL_REVIEW прочитано; merged `e3086162b027d12102962618dcc15d3cbd581187`, GitHub/fetched origin/main verified. PR07A accepted у bounded reader scope; нижчі PR07A candidate/STOP записи історичні.

`feat/piv-04-pr07b-exact-bars` від цього main: bounded completed crypto bars1m/5m/15m, exact OHLC/B/S/V/Delta/Delta%/notional/agg count, explicit anchor/warmup/reset segmented CVD. Code/tests/example `0099013c367d6463926974f9992d37e03f0716a4`; [receipt/commands/limits](07-Implementation/PIV-04-PR07B.md). **Native coverage залишається unknown: metrics unavailable, complete scan не підвищує coverage.** Eligible math перевірено окремими declared hand fixtures. Targeted152PASS, Ruff/format69files/mypy30modules/example PASS. Required exact-delivery Windows full/Linux portable CI → **STOP independent focused R2 review** exactness/quality/causality/lifetime; self-tests/CI не independent PASS.

PIV-04 In Progress; PR07B candidate. PR07C remaining causal feature helpers/MTF-as-of/swings AC за потреби та PR08 FX/calendar pending, не launched. Native HTTP/Inspector/chart switch, frontend, EventStudy/engine, persistent caches поза slice. Remaining backup/pin/settings UI deferred; PIV-03 production restore/resource/correction та rights/real-source/resources/engine/FX/production gates open. Без merge/deploy/наступного scope/PO Store/downloads/config activation/backup/Scheduler.

#### PIV-04 PR07A current · 01.12.2026

PR #17 merged `8ee6d561832233a8eafeb23d33b8207f00f7d187`, GitHub/fetched `origin/main` verified. UI-R04A technical PASS `093287c` та PO acceptance підтверджені direct launch; нижчі UI-R04A candidate/STOP записи історичні.

Окрема `feat/piv-04-pr07a-pinned-reader` від цього main: immutable `DatasetRef`, exact native crypto `iter_batches`, selected-artifact validation, context-owned native lifetime. Code/test/example `7575bb89b5bc127529c81ff06ce3d6665b781e90`; [receipt/commands/limits](07-Implementation/PIV-04-PR07A.md). Final targeted SDK29PASS; related pins/ingest/backup/native metadata199PASS/3SKIP на попередньому SDK test set, Ruff/mypy/example PASS. Required exact-delivery Windows full/Linux portable CI → **STOP independent focused R2 review** identity/time/order, pins/integrity, streaming lifetime. Self-tests/CI не independent PASS; без merge/deploy/наступної частини.

PIV-04 In Progress: PR07A candidate; **PR07B exact bars/causal features та PR08 FX adapter/calendar pending**, не launched. Native Inspector/HTTP bars/UI chart switch не входять у PR07A. PIV-03 accepted slices prerequisite, production restore/resource/correction qualification open; не Completed. Remaining backup/pin/settings UI deferred. Engine/FX/rights/resources/real-source/production/restore gates unchanged; PO Store/downloads/config/backup/Scheduler не активовано.

#### UI-R04A current · 30.11.2026

API-UI-02A independent overall **PASS; F-01/F-02 CLOSED** на `cf8c2b3`; companion F02_CLOSURE прочитано. PR #16 merged `17285c9bd8bff574d628a5b459371b27a7aae131`, GitHub/fetched main verified. Нижчі API-UI-02A NEEDS FIX/pending records історичні й superseded цим closure у bounded backend scope.

Direct UI-R04A launch у `feat/ui-r04a-manual-sync` від цього main. [Receipt, checks, screenshots і scope](07-Implementation/UI-R04A.md); code `86bd99164e27ea89604e02a393fa0a206fd11aac`. Strict manual-sync client + Data Hub config/plan/page5/explicit bounded start/status/receipt/cancel; reload-safe original intent, explicit same-key retry, known-ID GET reconnect, visible polling/stale guards. Local117Vitest/36targeted pytest/build/static та21+1Playwright PASS;12screenshots1440/1280/1024. Required exact-delivery Windows/Linux CI → **STOP focused state/idempotency review + PO visual acceptance**, без merge/deploy. Self-tests не independent PASS.

Test-only CI follow-up `ee4acf0`: initial Windows push/PR CI failed у real-browser harness startup через TEMP8.3alias→Store resolved path mismatch; product/static/431pytest/117Vitest/21browser passed. Actual alias reproducer1FAIL/1PASS→2PASS; canonical scratch.resolve() fix, real offline browser1PASS. [Failure/digests/commands](07-Implementation/UI-R04A.md#hosted-windows-ci-follow-up--30112026). Frontend/screenshot bytes unchanged; new required exact-head CI після actual harness code change → той самий STOP review/PO gate.


Решта API-UI-02/UI-R04 operations/settings/pins/backup deferred; actual PO config/Store/market downloads/backup/Scheduler не активовано. SDK/engine/FX/rights/resources/production/restore gates open. Старі launch/STOP snapshots нижче historical; наступний scope не запускається автоматично.

#### API-UI-02A F-02 current · 30.11.2026

Verification follow-up `f3b4f05`: deterministic Event synchronization fixes observed initial push Windows observer race, без product/contract delta; F-01 CLOSED/product preserved.119targeted/static PASS, [failed/final evidence](07-Implementation/API-UI-02A.md#f-02-focused-remediation--30112026). New exact-head required CI → STOP independent re-review F-02; overall NEEDS FIX.

PR #16 overall **NEEDS FIX**, reviewed `1e7e1d9`; scoped F-01 CLOSED/preserved, F-02 code `f02440a` current-control guard. [Receipt/actual comments/tests/preservation](07-Implementation/API-UI-02A.md#f-02-focused-remediation--30112026),119targeted/static PASS. Required CI → **STOP independent focused R2 re-review** F-02; no self-closure, previous overall PASS/merge recommendation withdrawn. No merge/next stage/UI-R04/downloads/activation; gates unchanged. Нижчі pending F-01 записи historical.

#### API-UI-02A F-01 current · 30.11.2026

PR #16 independent **NEEDS FIX** reviewed `2c8080a`; scoped exception-safe shutdown remediation code `3a4b155`, [receipt/checks/probe](07-Implementation/API-UI-02A.md#f-01-focused-remediation--30112026).117relevant tests/static PASS; final required Windows/Linux CI → **STOP independent R2 re-review**, F-01 pending closure. No merge/next stage/UI-R04/market downloads/PO activation; qualification gates unchanged. Нижчі initial candidate records історичні.

#### API-UI-02A · 30.11.2026

Direct launch після accepted UI-R03: technical PASS/F-01/F-02 CLOSED на `e885ea2`, PO visual accepted за launch, PR #15 merged `29b0ee796e3fdc77919a9f6baf005c3eef155131`. Clean start і refreshed main verified; branch `feat/api-ui-02a-manual-sync`. [Contract](04-Architecture/API_SPECIFICATION.md#api-ui-02a--manual-historical-sync-v1), [receipt/checks/limitations](07-Implementation/API-UI-02A.md). Backend manual-sync facade implemented candidate; **required Windows/Linux CI → STOP independent focused R2 review**. No merge/deploy/UI-R04/PO config activation/downloads/task registration/backup. Remaining API-UI-02 operations separate, SDK/engine/FX/rights/resources/production/restore gates open. Нижчі launch states історичні.

#### UI-R03 current · 29.11.2026

API-UI-01B independent focused R1 PASS на `ece9f87`, PR #14 merged `e1e1656`. UI-R03 у `feat/ui-r03-native-data` від merged main: native datasets, explicit revisions і existing pins у Data Hub; [receipt](07-Implementation/UI-R03.md). Code `fa73aa6fa30fdf672337af21169ff58fd5f1eb84`, local browser10PASS, typecheck/build та76Vitest PASS; screenshots synthetic fixture. Required Windows/Linux CI → **STOP focused UI/state review і PO visual acceptance**, без merge/deploy. Native Inspector/bars потребують SDK; наступний API-UI-02 лише окремим launch, UI-R04 залежить від нього. PIV/engine/FX/rights/resources/production/restore gates open. Нижчі launch/candidate записи історичні.

#### API-UI-01B current · 29.11.2026

API-UI-01A independent focused PASS на `0c9bd54`, PR #13 merged `7663f90`; research FINAL_REVIEW прочитано. Clean launch від refreshed main у `feat/api-ui-01b-native-client`. Code `3bfb5337de457d180ad34a53ca4148449635aa83`: окремий strict native metadata client, без visible UI/backend/schema/dependency змін. Actual synthetic backend HTTP fixtures6identities/old pin, native+legacy Vitest76PASS, typecheck/build PASS. [Receipt](07-Implementation/API-UI-01B.md). Required Windows/Linux CI → **STOP focused R1 review** parsing/identity/linkage/pages/errors; без merge/deploy/UI-R03. Наступне UI-R03 лише окремим launch. PIV/SDK/engine/FX/rights/resources/production gates open. Нижчі launch/candidate записи історичні.

#### API-UI-01A — поточний launch · 29.11.2026

Clean branch `feat/api-ui-01a-native-metadata` від refreshed `origin/main=c9a5b12` після merged PR #12. Research retrospective focused PASS / F-01 CLOSED на `63bbd43` прочитано; historical NEEDS FIX нижче superseded. [Contract](04-Architecture/API_SPECIFICATION.md#api-ui-01a--native-metadata-v1), [receipt/code/checks/limits](07-Implementation/API-UI-01A.md), [checkpoint](00-Project/CHECKPOINT.md). Reader/HTTP implemented; **required CI → STOP independent R2 focused review**, без merge/deploy/UI-R03. Next окремий API-UI-01B strict native client consumption, потім dependent UI-R03. PIV-03 In Progress; native SDK/engine/FX/rights/resources/production-volume/restore gates open. Нижчі launch/STOP paragraphs історичні.

#### UI-R02 — поточний launch · 29.11.2026

PR #10 / UI-R01 independent focused PASS на `671eab9`, merged `9c91470`; CI-T01 initial Windows timeout пройшов після одного targeted rerun. UI-R02 у branch `feat/ui-r02-data-inspector`: Data Hub / Inspector presentation, один PR та required CI, потім focused review; без merge/UI-R03. Попередні candidate/STOP записи нижче історичні. [UI plan](05-Roadmap-Backlog/UI_IMPLEMENTATION_PLAN.md), [operating policy](00-Project/DEVELOPMENT_OPERATING_POLICY.md).

#### Історично: UI-R01 Paper Research · 28.11.2026

PR #9 / PIV-03 PR06 отримав independent **PASS** на `889eb54095e3457fc6e66edc24cd52e6bd71a5c9` і merged у `a20287dc3e9b027264f723b1d87bded59d778a9f`; GitHub та fetched origin/main перевірено. Новий direct PO launch: `feat/ui-r01-paper-foundation` від цього main. Paper shell/tokens/controls/session-safe navigation поверх чинних Data/Inspector APIs; backend/schema/locks/dependencies без змін. [Canonical UI plan](05-Roadmap-Backlog/UI_IMPLEMENTATION_PLAN.md), [UI-R01 receipt](07-Implementation/UI-R01.md).

Code `40cd1b1af58446a764747aa0418218cee4cd93fe`; final local full exit0:368pytest/5physical-symlinkSKIP,49Vitest,9Playwright/static/build/child cleanup PASS. Required exact-delivery CI та final docs SHA — у PR delivery.

**UI-R01 candidate — independent UI/code review pending. STOP після PR/required CI**, без merge/deployment/UI-R02. Наступний UI-R02 — Data Hub/Inspector presentation за окремим launch. PIV-03 In Progress; native reader/operations HTTP bridges, engine/FX/rights/resources/production-volume/restore gates відкриті. Нижче — historical delivery records; їхні pending/STOP не є поточною чергою.

#### Історично: PR06 candidate — STOP для independent review · 28.11.2026

PR05 independent PASS на `f759faa`, PR8 merged `31ed29f56e8636e1560760598c27a092b868dc27`. Direct launch за [PO-P09](02-Decisions/2026-11-28_Backup_Policy.md) виконано у `feat/piv-03-pr06-scoped-backup`; inherited12tracked+1policy збережено й включено окремим docs commit `c576d49`. [Один PR06 receipt](07-Implementation/piv-03-pr06/README.md) містить inventory/CLI/rollback/limits/actual evidence. A backup/restore implemented metadata/manifests/settings без market bytes; B separate manual initial/incremental selected crypto-v2 filesystem snapshots із shared-reference reuse. New-root old/new pins/facts перевірено після source unavailable; backup validity/data integrity/full-run reproducibility розділені. Retention/source GC лише preview, no deletion; UI/server→PC transport deferred.

Local Windows full PASS:368pytest/5physical-symlinkSKIP,41Vitest,8Playwright,build/static/pip та owned-child cleanup. Focused50PASS/1SKIP; initial Windows flush defect і restricted hard-link failure збережені у receipt. Exact final SHA/required Windows full+Linux portable CI — у PR delivery; self-tests не independent PASS. **PIV-03 In Progress; STOP для independent PR06 review після PR/required CI.** Без merge/deploy/actual PO backup/market downloads/task registration/next features. Full-run/engine, production-volume/rights/resources/power-loss/correction/compaction gates відкриті. Нижче — historical delivery records у власному scope.


#### Історично: PIV-03 PR05 · 28.11.2026

PR04 independent PASS на `d5895df16139a4f5fe7cbab161bcb11bc3b1e035`, PR04-F01 CLOSED; PR7 merged `63f1088edbed079bb8262f76d4c5b801d401f8ea`, підтверджено GitHub і actual origin/main. Прочитано companion `research/operations/piv-02-pr04-review-20261128/f01-rereview-20261128/FINAL_REVIEW.md`; historical receipts/JSON збережені. PIV-02 implementation slices accepted; real-source/rights/resources/Task Scheduler/physical-console qualification лишаються відкритими.

Прямий PO launch PR05: branch `feat/piv-03-pr05-manifests-pins` від `63f1088`, immutable explicit-series/revision pin у existing metadata, read/list/verify і bounded exact facts. [Один PR05 receipt](07-Implementation/piv-03-pr05/README.md) містить schema compatibility, commands, actual checks/evidence/rollback/limits. New pin tables мають власний version guard; main metadata user_version=2, existing revisions/active/jobs/sync progress збережені. App caller owns writer/heavy до synchronous return; offline CLI бере actual owner і v2 writer.

**PIV-03 In Progress; STOP для independent review PR05.** Без merge/deploy/real downloads/task registration, PR06/backup/restore/GC/correction/compaction/engine/SDK/UI integration. Data pin не доводить full run reproducibility; historical gates нижче superseded лише у відповідному scope.

#### PR04-F01 — поточний focused gate · 28.11.2026

PR7 baseline `b6a623a` independent review: **NEEDS FIX** через refresh starvation. Direct scoped remediation використовує existing persisted next_retry для stable fair ordering; нові5regressions red→green охоплюють catch-up/all-verified/multiple instruments+periods/repeated due runs/actual new processes та eligibility/cooldown. [Current PR04 receipt](07-Implementation/piv-02-pr04/README.md) — actual checks/evidence/limits. Next: required exact-head CI → **STOP для focused independent re-review**, NEEDS FIX до closure reviewer-ом. PR03 SIGINT F-01 closed; PIV-02 In Progress. Без merge/deploy/task registration/real downloads/PIV-03; initial delivery нижче historical.

#### PIV-02 PR04 — актуальне продовження · 28.11.2026

PR6/PR03 merged `7d1fc06`, SIGINT F-01 independent PASS на `e0bccb7`. Окремий direct PO launch PR04: branch `feat/piv-02-pr04-historical-sync` від actual origin/main `7d1fc065e0007137f0e3c3656edf938fed0fe5fa`, clean start. Shared archive planner/config та bounded app/headless historical sync reused PR03 parser/writer/publication; persisted progress/retry/cooldown і opt-in Windows task commands. [PR04 receipt](07-Implementation/piv-02-pr04/README.md) — єдине джерело operator usage, actual tests/code identity/CI, limitations/rollback.

App/headless координуються через actual app OS writer root і actual Store.heavy; v2 output окремий. Default sync disabled, task commands preview без `--apply`; task на PO machine не встановлювався, market archives не скачувались. **PIV-02 In Progress; STOP для independent review PR04** після checks/CI. Merge/deploy/UI/FX/pins/restore/engine не починати. Нижче — historical handoffs; їхні pending/NEEDS FIX не є поточним PR03 gate.

PR04 actual local qualification: focused129PASS; Windows full266pytest/2physical-symlinkSKIP,41Vitest,8Playwright/static/build/pip/child-cleanup PASS. Existing76protected blobs unchanged; verifier now accepts shared Control/deadline. Full receipt і source identity — у linked PR04 receipt, final exact code SHA/PR/remote CI — у delivery report. Не повторювати full local runner без code change/failure reason.

27.11.2026. Entry: [Documentation Index](README.md), [Status](00-Project/PROJECT_STATUS.md), [Checkpoint](00-Project/CHECKPOINT.md), [Audit](08-Pivot-20261127/AUDIT.md), [Roadmap](05-Roadmap-Backlog/DEVELOPMENT_BACKLOG.md).

#### PIV-02 PR03 — поточне продовження

Direct PO launch PR03 дозволяє implementation/tests/branch/commits/push/PR, без merge/deploy/backfill/PR04. Verified actual origin/main `c2bb1f8b44199889d46034c29bcf2e7f12aafb82` містить merge PR5; independent PR02 PASS на `67e995fe842897cdc627c36814699addc2c26617` прочитано. PIV-01 accepted лише як types/mapping/API compatibility, без multi-symbol ingestion/persistent research pins/restore.

Branch `feat/piv-02-pr03-crypto-ingest`; streaming offline daily/monthly aggTrades parser для6identities, exact v2 ZSTD daily artifacts, narrow SQLite publication metadata у новому root та CLI ingest/verify. HTTP reader лишається legacy-only; v1 originals/schema/IDs/pointers та dependencies unchanged. [PR03 implementation receipt](07-Implementation/piv-02-pr03/README.md) — актуальні profiles/commands/evidence/limits. Next gate: independent code review PR03. PIV-02 лишається In Progress; PR04 planner/headless scheduler потребує окремого launch. Старі записи нижче — historical gates.

#### PIV-01 PR01 delivery — 27.11.2026

Current continuation: PR01 independent review PASS на87b53ff, PR4 merged d275776; direct PO launch PR02 виконано на branch `feat/piv-01-pr02-api-client`. Additive `/api/v2` compatibility реально використовується Data/Lab; [PR02 receipt](07-Implementation/piv-01-pr02/README.md). Inherited FX delta — окремий b23b760 commit із byte-preserved before evidence. Наступний gate — independent code review PR02; без merge/deploy/PIV-02. Попередні paragraphs нижче — історія PR01 scope, не поточна черга. Весь PIV-01 Completed не заявлено.

Documentation PR3 merged (`7a9680d75226119dc1a944dc9cd5f0e7335c4903`), окремий direct PO launch PR01 отримано. Поточна feature-гілка `feat/piv-01-pr01-identity-mapping` від актуального origin/main. Additive v2 types і bounded read-only mapping/dry-run реалізовані; [receipt/CLI/limits](07-Implementation/piv-01-pr01/README.md). V1 code/data/DTO/routes/UI та dependency stack unchanged; повний PIV-01 не закрито, PR02 не запускається автоматично. Next gate — independent code review PR01, без merge/deploy/next milestones. Розділи нижче зберігають pivot/delivery baseline свого етапу.

#### Scope / baseline

Personal Trading Research Laboratory, historical-only/local Windows/single-user, cryptoBTC/ETH/SOLSpot+USD-M, Forexmajors, Python Event Study/Backtest/versions/history, real Journal. Perpetual має full Long/Short simulation; це більше, ніж OFsignal source. Live/Replay/SessionCompanion/SaaS/no-code/autooptimizer excluded.

Repo `D:/projects/liqva screener/app`; Work research sibling. Code baseline 53d3d49; старт docs delivery HEAD f0192f1 із feat/ui-01-penpot-m1. Remote main dc518aa/PR2 merged; дерева main та стартового HEAD ідентичні. Нова docs-гілка `docs/product-pivot-delivery` зберігає весь inherited pivot diff. Прямий PO delivery prompt авторизує curated staging/commits/push/PR; merge, deployment і product implementation не авторизовані. Product source/tests/locks і original inputs unchanged; documentation ignore exception described below. Не reset/checkout/stash чужі зміни; docsdelivery окремо від featureimplementation, без force.

#### Ready / not ready

Independent Final Audit: readiness PIV-01 PR01 PASS; F-01 docs remediation — focused review PASS, переданий PO. Documentation delivery merged; direct PO launch PR01 отримано, additive types/read-only mapping candidate реалізовано. SDK/storage design лишається target; v2 store activation та user-data migration відсутні. PIV-07engine Pending: Nautilus1.231.0 native funding mismatch/2.xdocsdifferent, no productiondependency approval. FXbenchmark/channel/terms, historicalaux/specs, monthly/multiyear capacity і diskbudget OD-01…11 gate відповідні slices, не всі роботи. Entire MVP не оголошувати Ready.

#### Invariants to preserve

Atomic files→oneSQLitepointer/job transaction, sharedimmutablepartitions/pins; no factsloss/otherdatesdeletion, conflictquarantine; one writer/heavyslot untilactual worker exit. ExactDecimal/stringwire, UTCclosed-open, explicitsourceprecision, instrumentfeednamespaces. Unknown/excluded≠zero; Forexquotes≠Cryptoexecutions; funding/margin assumptions explicit; nofuturefeature/fill. Reproduсibility needs bytes+code+environment, не лишеhash.

#### Evidence / continuing

[Input audit](08-Pivot-20261127/baseline-and-input-verification.json), [probes](08-Pivot-20261127/source-probes.json), [PoC](08-Pivot-20261127/backtest-poc.json), [research limitations](08-Pivot-20261127/RESEARCH.md), [change report](08-Pivot-20261127/RECONCILIATION.md), [final consistency](08-Pivot-20261127/final-consistency.json). Primary raw archive benchmark source/package absent — не називати checksumrawindependentlyverified. Oldtestreceipts unchanged, full pipeline не repeated; testsproduct при новихcode changes per strategy.

Наступний concrete implementation task після gates: PIV-01 PR01 (identity/time/schema/migrationdry-run), AC уroadmap. Не весьdatahub/backtester однимPR. NewForexbenchmark/R4materials доповнюють existingcontracts/qualificationcards ізhashes; весьaudit повторно не проводити. Work залишаєтьсяresearch/docs/review, productimplementation уVSCode. No permission implied forpaidcalls/full historydownload/merge/deploy.

Hash inventory містить68 baseline protected paths;67 unchanged, `.gitignore` — єдиний deliberate exception для narrow documentation allowlist. Не трактувати цей config diff як product implementation. Current generated package не залежить від research sibling для build/tests.

Documentation delivery включає всі **24 нові файли**, а не лише inherited tracked diff. Standard index-based hygiene до staging був FAIL; після curated staging обов’язковий actual PASS. Поточні checks/інвентаризація/provenance — у [delivery report](08-Pivot-20261127/RECONCILIATION.md), локальні before snapshots у ignored `app/tmp/docs-product-pivot-delivery-20261127/`. Byte-preserved history ZIP лишається в research companion, не порушує no-ZIP-in-Git rule.
