#### Paper Research — UI implementation plan

#### UX-V2-02 · Data Hub · 15.12.2026

Реалізація B2/B5 готова до focused R1 review та приймання PO. Каталог показує метадані й точні ревізії. Графіки використовують окремо імпортовані серії. План ручного оновлення та локальний імпорт мають власні панелі. [Перевірки й скриншоти](../07-Implementation/UX-V2-02.md).

#### Історично · UX-V2-01 · прийнято у PR #36 · 15.12.2026

Paper Research V2 для статистики, спостережень, створення, історії й точних даних запуску. Спільний стиль застосовано також до Data й Inspector без функціональних змін. Кластерна аналітика обмежена кваліфікованими crypto feeds за [уточненим scope](../03-PRD/MVP_SCOPE.md). [Перевірки й скриншоти](../07-Implementation/PILOT-UX-01.md#ux-v2-01--paper-research-v2--15122026).
Код `d7f2533`, 96 Vitest, 38 Playwright та 8 повторних Research після responsive корекції. Один required CI із фіксацією стану у research checkpoint. **STOP для focused R1 review та PO visual acceptance**, без merge і наступних задач.

#### NQ-02B / PR35 — F01 remediation / NEEDS FIX до re-review · 04.12.2026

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

#### Historical PIV-04 PR08B2 candidate · 03.12.2026

PR #25 accepted + merged `232e3c56efdcd72f54ddc563116d989bcfba29fd`; OBS-F01 independently CLOSED/PASS на d45cd8e, CI46985255334 SUCCESS. PR #23 storage/F01 та PR #24 CI policy accepted/merged; cleanup/adoption не повторюються.

Separate `feat/piv-04-pr08b2-fx-reader` / `pr08b2` від цього origin/main: exact explicit FX revision reader, selected integrity/range/quarantine/read-only/lifetime, offline example. Code/tests/contract `5d079d6fbf812217e7625e67678efeba2a58fec0`; final35readerPASS, relevant storage/crypto/OBS regressions, static/example PASS. [Єдиний receipt/commands/limits/GitHub sandbox diagnosis](../07-Implementation/PIV-04-PR08B2.md). Final HEAD/PR/CI snapshot у PR description; один required Windows/Linux PR CI, pending→checkpoint/handoff без polling/artifacts.

**STOP independent focused R2 review** identity/profile/exact facts/range/quarantine/selected integrity/lifetime; без merge/наступних задач. PIV-04 In Progress; frozen ref не persisted FX pin/GC protection. FX bases/quality/real-source/end-to-end capability checkpoint окремим launch; rights/cost/resources/full history/pins/restore/engine gates OPEN. Подальші candidate/pending snapshots історичні та не визначають поточну чергу.

#### Historical GIT-H01 / CI-T02 · 02.12.2026

PR08B1 accepted + merged: PR #23, merge `535534b26a928cbe739a48599ac4dd104789a65f`; independent F01 CLOSED/PASS на `6e5addc` (closure: research/operations/piv-04-pr08b1-review-20261202/CLOSURE.md). Scope — synthetic FX storage, PIV-04 In Progress; remaining qualification gates відкриті. Попередній NEEDS FIX нижче historical і superseded цим closure.

Maintenance `chore/ci-policy-streamline` від цього main: PR checks Windows full/Linux portable, push лише main, isolated PR concurrency; approved02.12 operating-policy adoption. [Єдиний receipt/checkpoint](../07-Implementation/CI-T02.md) містить Git cleanup, validation і delivery status. Final required CI → короткий R1 workflow review/PO disposition. **STOP після відкриття maintenance PR, без merge.** Наступна черга після maintenance acceptance: OBS-01 → PR08B2; обидві задачі не launched.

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

#### API-UI-02A current · 30.11.2026

UI-R03 technical PASS/F-01/F-02 CLOSED на `e885ea2`, PO visual acceptance за direct launch; PR #15 merged `29b0ee7`, verified GitHub/main. [API-UI-02A receipt](../07-Implementation/API-UI-02A.md): manual-only registered sync plan/start/persisted status/list/cancel/recovery, backend-only candidate; required CI → **STOP independent focused R2 review**, без merge. API-UI-02 решта operations/settings/backup/pins — separate launches. **UI-R04 не ready/не launched**; жодного frontend change. Нижчі UI-R03 pending/NEEDS FIX snapshots історичні. Engine/FX/rights/real-source/resources/production/scheduler/restore gates open.

#### UI-R03 current · 29.11.2026

API-UI-01B independent focused R1 PASS на `ece9f87`, PR #14 merged `e1e1656`. UI-R03 у `feat/ui-r03-native-data` від merged main: native datasets, explicit revisions і existing pins у Data Hub; [receipt](../07-Implementation/UI-R03.md). Code `fa73aa6fa30fdf672337af21169ff58fd5f1eb84`, local browser10PASS, typecheck/build та76Vitest PASS; screenshots synthetic fixture. Required Windows/Linux CI → **STOP focused UI/state review і PO visual acceptance**, без merge/deploy. Native Inspector/bars потребують SDK; наступний API-UI-02 лише окремим launch, UI-R04 залежить від нього. PIV/engine/FX/rights/resources/production/restore gates open. Нижчі launch/candidate записи історичні.

#### API-UI-01B current · 29.11.2026

API-UI-01A independent focused PASS на `0c9bd54`, PR #13 merged `7663f90`; research FINAL_REVIEW прочитано. Clean launch від refreshed main у `feat/api-ui-01b-native-client`. Code `3bfb5337de457d180ad34a53ca4148449635aa83`: окремий strict native metadata client, без visible UI/backend/schema/dependency змін. Actual synthetic backend HTTP fixtures6identities/old pin, native+legacy Vitest76PASS, typecheck/build PASS. [Receipt](../07-Implementation/API-UI-01B.md). Required Windows/Linux CI → **STOP focused R1 review** parsing/identity/linkage/pages/errors; без merge/deploy/UI-R03. Наступне UI-R03 лише окремим launch. PIV/SDK/engine/FX/rights/resources/production gates open. Нижчі launch/candidate записи історичні.

##### API-UI-01A current · 29.11.2026

UI-R02 PR #11 merged `4e68621`; CI-T01 PR #12 merged `c9a5b12`, research retrospective focused PASS / F-01 CLOSED на `63bbd43`. Direct launch API-UI-01A від refreshed main: [read-only native metadata contract](../04-Architecture/API_SPECIFICATION.md#api-ui-01a--native-metadata-v1), [receipt](../07-Implementation/API-UI-01A.md), branch `feat/api-ui-01a-native-metadata`. Reader/HTTP implemented; required CI → **STOP independent R2 focused review**, без merge/UI-R03. API-UI-01B strict client consumption і UI-R03 ще не launched. Нижчий UI-R02 launch/gate wording історичний; qualification gates збережені.

28.11.2026 · Прийнятий PO напрям **Paper Research v1.1**. Canonical implementation queue; functional contracts лишаються у [UX](../03-PRD/UX_UI_DESIGN.md), [roadmap](DEVELOPMENT_BACKLOG.md), [API](../04-Architecture/API_SPECIFICATION.md) та [operations](../04-Architecture/DEPLOYMENT_AND_OPERATIONS.md). UI-Rxx — work IDs, а не GitHub PR numbers або старий UI-1.

##### Provenance та прийнятий дизайн

Source package: `research/Liqva_Research_UI_Review_2026-11-28.zip`, SHA256 `c76791d7c216dbc04c4df9de48c64ac525dc25e7bffc8b361166800ec85bb0c6`. Незмінені `UI_IMPLEMENTATION_PLAN.md`, `design-package/DESIGN_HANDOFF.md`, `design-manifest.json` і 26 PNG зберігаються поза app у `research/operations/ui-implementation-plan-20261128/`. Вони не build/runtime dependencies; необхідні reviewer-у вимоги наведені тут.

Penpot file `e7ca6b81-c0d3-8029-8009-003ba4fb8f8e`; прийнята version **Liqva Research Paper v1.1 · Reviewed layout · 2026-11-28**, savedAt `2026-11-28T12:04:55.185Z`. Pages Research / System & States / Responsive: 21 main frames + 5 sheets/variants, 149 prototype transitions; це target design, не 149 implemented actions. Initial Proposed у source handoff superseded прямим PO approval/launch. Старий M1 збережений у version **Before Research Lab redesign · 2026-11-28**; historical receipts не перемальовуються.

| Reference | Frame ID | Використання |
|---|---|---|
| Foundations | `7339e546-090b-808c-8009-03965c866e98` | UI-R01 tokens/type/controls |
| Data | `7339e546-090b-808c-8009-03950594fdaa` | UI-R01 shell; UI-R02 hierarchy |
| Inspector | `7339e546-090b-808c-8009-0395cd7d629a` | UI-R01 light chart; UI-R02 hierarchy |
| 1280 / 1024 | `7339e546-090b-808c-8009-0396f187473b` / `7339e546-090b-808c-8009-0396f4da4c36` | Adjacent / stacked-scroll patterns |

Чинна основа Paper Research V2 використовує фон `#F5F7F6`, поверхню `#FFFFFF`, текст `#182F35`, другорядний текст `#526A70`, акцент `#17666B` і рамку контролів `#7E9294`. Фокус 2 px, контроли 40 px, `--radius-sm: 8px`, панелі 12 px і чипи 7 px. У браузері використовуються Segoe UI та Consolas з офлайн-резервами. [Повні фактичні токени V2](../03-PRD/UX_UI_DESIGN.md#paper-research-v2).

Набір `LiqvaResearchV2` і дошка F0 «Foundations V2» (`47acae3f-8aa1-8068-8009-20a1305f3041`) доступні на сторінці [Penpot · Liqva — UX-D01 · Trader-first](https://design.penpot.app/?screen=workspace&team-id=3db45ae8-1dfd-81ce-8009-003ac78d991e&file-id=e7ca6b81-c0d3-8029-8009-003ba4fb8f8e&page-id=6d39acad-5ffd-8091-8009-19911c602ef8). Посилання на v1.1 вище фіксують походження UI-R01/UI-R02.

##### Послідовність поставок

PR #10 / UI-R01 independent focused PASS на `671eab936537b4e190ed6df68f89ae3c80c244d0`, merged у `9c9147044ff96d9928bb46690e847a8a16d7ec2a`. UI-R02 direct launch на refreshed main; один writer, один PR. [Risk-based operating policy](../00-Project/DEVELOPMENT_OPERATING_POLICY.md).

| Work | Поставка / frames | Залежність / gate |
|---|---|---|
| **UI-R01** | Shell, light tokens/type/controls, safe session/navigation; foundation/data/inspector | [Receipt](../07-Implementation/UI-R01.md); independent PASS, PR #10 merged |
| **UI-R02** | Data Hub / Inspector hierarchy; existing import running/cancel/recovery states; data/inspector/state-data/dataRunning/dataCancel | Independent PASS, PR #11 merged `4e68621`; CI-T01 F-01 research closure PASS, PR #12 merged `c9a5b12` |
| **API-UI-01A** | Existing native-root status/metadata/revisions/pins read-only HTTP | Direct launch; [receipt](../07-Implementation/API-UI-01A.md); required CI → independent R2 focused review; без merge |
| API-UI-01B | Strict native metadata client consumption; preserve legacy validators/isolation | Наступний окремий launch після API-UI-01A review/merge; ще не launched |
| UI-R03 | Native Data/versions/pins/lineage; native Inspector за actual capabilities | Technical PASS/F-01/F-02 CLOSED e885ea2; PO visual accepted; PR #15 merged29b0ee7; SDK/bars окремий gate |
| API-UI-02A | Manual registered bounded sync plan/start/status/list/cancel/recovery | Independent PASS/F-01/F-02 CLOSED cf8c2b3; PR #16 merged17285c9 |
| API-UI-02 remaining | Automatic operations/settings/backup/pin mutations facade | Separate bounded launches; same owner/heavy, registered IDs; не launched |
| **UI-R04A** | Manual-sync client/panel; config/plan/explicit start/reload/status/cancel | Technical PASS093287c; PO accepted; PR #17 merged8ee6d56 |
| PIV-04 PR07A | Pinned native crypto SDK reader; без HTTP/UI switch | Independent focused R2 PASS1b54889; PR #18 merged e308616 |
| PIV-04 PR07B | Completed bars/Delta/segmented CVD; native unknown unavailable | [Receipt](../07-Implementation/PIV-04-PR07B.md); candidate → required CI → independent R2 review; PR07C/PR08 pending, native HTTP/chart switch окремий gate |
| UI-R04 remaining | Operations/settings/pins/backup beyond bounded manual sync | Deferred; окремі API/scope launches; PO-P09 A/B/remote server→PC transport окремо |
| UI-R05 | Research/setup/results/events/history/lineage; research/eventSetup/eventResults/eventDetails/state-research | PIV-04 SDK + PIV-05 PR09 runner/persistence; UI у PR10 |
| UI-R06 | Strategy registry/trusted version registration; strategies/strategyRegister | PIV-06 PR11/12; edits у VS Code |
| UI-R07 | Spot setup/results/history/trades/cashflows; backtestSetup/backtests/backtestHistory/backtestTables/blocked | PIV-06 + qualified PIV-07 engine + PIV-08 PR14; UI у PR15 |
| UI-R08 | Context Compare / saved-result reproduction; compare/lineage | Actual persisted results + comparability contract |
| UI-R09 | Qualified Perpetual та FX increments у тих самих views | PIV-09 PR16/17; PIV-10 PR18/19; strict prerequisites |
| UI-R10 | Real Journal fills/costs/risk/history/attachments; journal/journalEntry | PIV-06 + PIV-11 PR20; UI у PR21; може передувати blocked engine |

##### UI-R01 acceptance та межі

Reuse React/CSS/current chart library. Виділити лише потрібні shell/session/navigation; no router/UI-kit/store/framework migration. Desktop sidebar192px; 1024 top nav, stacked content, vertical scroll. Дані — primary; Market Inspector — доступний context route під Даними. Future Research/Strategies/Backtests/Journal/Settings menus відсутні до working capability.

`?view=lab` лишається alias Inspector; unknown view відкриває Дані. Market IDs перевіряються за actual datasets і market; explicit empty counterpart зберігається. UTC range/TF bounded/aligned; route transitions push history, applied query/selection replace current entry; popstate/reload відновлюють validated identity. Hash bootstrap secret видаляється до fetch/render, не router state; session/cookies/CSRF/Host/Origin незмінні. Дані лишаються mounted; Inspector після першого відкриття зберігає context під час navigation. Import lifecycle/request keys/cancel/retry/polling не переписуються.

Light charts/axes/legends/loading/errors/locked UI; crypto panes48/14/18/20, physical CVD gaps, standalone Spot при missing Perp, paired masks, exact strings/copy/table, keyboard, selected candle та linked pan/zoom збережені. Plot floats не authoritative facts. Native TradingView attribution лишається видимою.

Actual fixture flow: Data→import/job→Inspector→selection/keyboard→table/copy→reload/back/forward. Meaningful route/session/state tests + existing client/E2E behavior, typecheck/build, full Windows/Linux portable CI. Screenshots Data/Inspector1440/1280/1024 DPR1/2, operational900px height; no horizontal page overflow; focus/skip link/labels/reduced motion/offline fonts. Native controls/font/attribution differences — у receipt. Browser evidence не замінюється Penpot QA; tiny fixtures не production-volume/FPS/full-history qualification.

##### Спільні contracts та відкриті gates

UI-R02 змінює presentation existing APIs; не активує ETH/SOL через CSS. Native API має читати actual configured crypto-v2 root і discriminated source profiles; catalog13≠13readable datasets. Instrument/venue/market/event/feed/profile/spec окремі. FX Bid/Ask/activity≠executed Volume/Delta/CVD. Unknown/excluded/censored≠zero; nofuturejoin, available_at/confirmation lag/precision contracts збережені.

Operations facade — same owner/heavy до actual native exit; parent owns SQLite/publication. POST повертає persisted identity, reload reconnects; cancel-requested не terminal, committing не cancel. Lost response reuses key; explicit new terminal attempt gets new key. Browser використовує registered IDs; no arbitrary URL/path/SQL/shell/Python endpoint. Trusted Python worker не security sandbox.

PO-P09 overrides settings demo: A — implemented own application artifacts/metadata, market files excluded; B — manual selected normalized-market initial/incremental filesystem snapshots. Missing market inputs можуть coexist із saved results, але rerun unavailable. Latest valid copy зберігається до verified new; source GC/retention only preview. Demo50GiB/10GiB не defaults і не змінює20GiB policy; CLI backup не означає copy на ПК.

Research — persisted versioned definitions/protocol/results with pins/artifacts; Study forward returns не trade PnL. Spot long/flat first; Perp/FX тільки qualified profiles. Fees/funding/mark/margin/conversion/calendar missing блокують strict run; assumptions видимі до run. Compare disclose differing data/code/cost/spec/calendar/trials/denominators. Journal реальні fills/costs/initial risk відділені від simulations; unknown risk→R unavailable; private attachments bounded/hash-verified.

Engine/funding/margin/FX/rights/resources, correction/compaction, production-volume/restore/power-loss/off-device transport, utility/screen-reader/other-browser acceptance лишаються open. UI не закриває PIV-03 або target MVP. No actual PO Store/downloads/tasks/backups/deploy у UI-R02. **STOP після PR/required CI для focused UI/state review; без merge/UI-R03.**
