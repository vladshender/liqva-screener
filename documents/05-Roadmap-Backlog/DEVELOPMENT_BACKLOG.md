#### Liqva — migration roadmap / Codex backlog v2

#### Поточний стан · 20.12.2026

`main` = `46f8e6b` (merge PR #51: E1 FVG formation у native Event Study, CI SUCCESS,
незалежний R2 PASS). Локальна гілка `feat/e-r4-event-source` — E-R4 registry
детекторів (LQA-04) + R0 відновлення mojibake; PR ще немає, спершу незалежне R2 на
локальному commit. Блоки нижче, від NQ-02B 04.12.2026, — історичні, не поточна черга.
Актуальний стан і receipts — у [CHECKPOINT](../00-Project/CHECKPOINT.md). Workspace-план (не portable):
`research/operations/ui-implementation-plan-20261128/EPIC_DELIVERY_PLAN_PROPOSED.md`.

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

#### Historical PIV-05 PR09A candidate · 03.12.2026

PR #26 accepted/merged `9d54bd4`; PR08B2 reviewed6ab474f/CI47051960412 SUCCESS.
PR09A candidate від цього fresh main: pure crypto Event Study, fixed controls/censoring,
offline synthetic JSON. [Єдиний receipt/source/checks/limits](../07-Implementation/PIV-05-PR09A.md).
127targetedPASS/static/example PASS; final HEAD/PR/one-shot required CI status у PR description.
**STOP independent focused R2 review**, без merge/наступних задач; pending CI → handoff без polling.
PIV-04 In Progress; native eligibility/FX bases/Inspector/real-source gates OPEN. PR09B/PR10 окремо.

#### Historical PIV-04 PR08B2 candidate · 03.12.2026

PR #25 accepted + merged `232e3c56efdcd72f54ddc563116d989bcfba29fd`; OBS-F01 independently CLOSED/PASS на d45cd8e, CI46985255334 SUCCESS. PR #23 storage/F01 та PR #24 CI policy accepted/merged; cleanup/adoption не повторюються.

Separate `feat/piv-04-pr08b2-fx-reader` / `pr08b2` від цього origin/main: exact explicit FX revision reader, selected integrity/range/quarantine/read-only/lifetime, offline example. Code/tests/contract `5d079d6fbf812217e7625e67678efeba2a58fec0`; final35readerPASS, relevant storage/crypto/OBS regressions, static/example PASS. [Єдиний receipt/commands/limits/GitHub sandbox diagnosis](../07-Implementation/PIV-04-PR08B2.md). Final HEAD/PR/CI snapshot у PR description; один required Windows/Linux PR CI, pending→checkpoint/handoff без polling/artifacts.

**STOP independent focused R2 review** identity/profile/exact facts/range/quarantine/selected integrity/lifetime; без merge/наступних задач. PIV-04 In Progress; frozen ref не persisted FX pin/GC protection. FX bases/quality/real-source/end-to-end capability checkpoint окремим launch; rights/cost/resources/full history/pins/restore/engine gates OPEN. Подальші candidate/pending snapshots історичні та не визначають поточну чергу.

#### Historical OBS-01 candidate · 03.12.2026

PR #24 accepted + merged `864a053dd692a3adf646373047aa9f9fa09bdaca`; reviewed2791072/required CI46978880473 SUCCESS. OBS-01 candidate у `feat/obs-01-local-logging`: bounded stdlib JSONL/stderr, app/HTTP/manual-sync/FX CLI boundaries, allowlisted diagnostics і owner-scoped rotation. [Receipt/tests/limits](../07-Implementation/OBS-01.md). Required Windows/Linux CI → **STOP focused R1 logging/redaction review**, без merge/PR08B2. GIT cleanup не повторюється; PR08B2 — next separate launch, qualification gates open. Старі candidate/pending snapshots нижче historical у власному scope.

#### Historical PIV-04 PR08B1 / F01 · 02.12.2026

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

UI-R03 independent technical PASS/F-01/F-02 CLOSED на `e885ea2`, PO visual acceptance за direct launch; PR #15 merged `29b0ee7`. [Manual sync contract](../04-Architecture/API_SPECIFICATION.md#api-ui-02a--manual-historical-sync-v1) та [receipt](../07-Implementation/API-UI-02A.md): persisted manual cycle/admission/idempotency/cancel/recovery backend-only candidate. Required CI → **STOP independent focused R2 review**, без merge. API-UI-02 operations/settings/backup/pins та UI-R04 лишаються окремими gates; PIV/engine/FX/rights/resources/real-source/scheduler/production/restore readiness не змінено. Нижчі UI-R03 launch states історичні.

#### UI-R03 current · 29.11.2026

API-UI-01B independent focused R1 PASS на `ece9f87`, PR #14 merged `e1e1656`. UI-R03 у `feat/ui-r03-native-data` від merged main: native datasets, explicit revisions і existing pins у Data Hub; [receipt](../07-Implementation/UI-R03.md). Code `fa73aa6fa30fdf672337af21169ff58fd5f1eb84`, local browser10PASS, typecheck/build та76Vitest PASS; screenshots synthetic fixture. Required Windows/Linux CI → **STOP focused UI/state review і PO visual acceptance**, без merge/deploy. Native Inspector/bars потребують SDK; наступний API-UI-02 лише окремим launch, UI-R04 залежить від нього. PIV/engine/FX/rights/resources/production/restore gates open. Нижчі launch/candidate записи історичні.

#### API-UI-01B current · 29.11.2026

API-UI-01A independent focused PASS на `0c9bd54`, PR #13 merged `7663f90`; research FINAL_REVIEW прочитано. Clean launch від refreshed main у `feat/api-ui-01b-native-client`. Code `3bfb5337de457d180ad34a53ca4148449635aa83`: окремий strict native metadata client, без visible UI/backend/schema/dependency змін. Actual synthetic backend HTTP fixtures6identities/old pin, native+legacy Vitest76PASS, typecheck/build PASS. [Receipt](../07-Implementation/API-UI-01B.md). Required Windows/Linux CI → **STOP focused R1 review** parsing/identity/linkage/pages/errors; без merge/deploy/UI-R03. Наступне UI-R03 лише окремим launch. PIV/SDK/engine/FX/rights/resources/production gates open. Нижчі launch/candidate записи історичні.

#### API-UI-01A — поточний bounded slice · 29.11.2026

PR #11 / UI-R02 merged `4e68621`; PR #12 / CI-T01 merged `c9a5b12`, research retrospective focused PASS / F-01 CLOSED на `63bbd43`. Direct PO launch API-UI-01A у `feat/api-ui-01a-native-metadata` від refreshed main: existing crypto-v2 configured-store status, bounded deterministic active dataset listing, explicit revision та existing pin metadata. [Contract](../04-Architecture/API_SPECIFICATION.md#api-ui-01a--native-metadata-v1), [receipt](../07-Implementation/API-UI-01A.md). Actual profiles/exact strings; read-only schema/pointers/pins/source bytes, WAL-consistent old/new snapshot; no latest fallback, AppSync startup або native artifact scan. **Candidate; required CI → STOP independent R2 focused review, без merge/UI-R03.** Наступний окремий **API-UI-01B strict client consumption**, потім dependent **UI-R03**; bars/SDK/FX/engine/operations/pin mutations excluded. PIV-03 та qualification gates не закриті. Нижчі UI launch/queue записи історичні.

29.11.2026 · PIV-04/07/09/10 qualification refinements: [FX/Perpetual source follow-up](../04-Architecture/DATA_SOURCES.md), [OD-02…06](../02-Decisions/OPEN_DECISIONS.md), [independent fixtures](../04-Architecture/TESTING_AND_VALIDATION.md). Не змінює milestone IDs, dependencies або target seven FX pairs; gates відкриті. UI-R02 direct launch після PR #10 independent PASS/merge `9c91470`.

27.11.2026 · Target delivery design Accepted. Нова namespace **PIV-01…12**; старі DEV-01…08/UI-1 є implementation history, DEV-06/09…19 не активна черга. PIV-01 PR01 **readiness PASS після OD-12 audit та F-01 focused review; launch окремо після documentation delivery**. Нічого з цього roadmap не реалізовувалося у Work.

#### Поточна UI черга · 28.11.2026

PR06 independent PASS на `889eb54`, PR #9 merged `a20287d`. Direct launch **UI-R01**: Paper shell/tokens/type/controls і session-safe query navigation; [canonical UI plan](UI_IMPLEMENTATION_PLAN.md), [receipt](../07-Implementation/UI-R01.md). UI-R01 candidate, independent UI/code review pending; STOP без merge/UI-R02. Наступний **UI-R02** — presentation чинних Data/Inspector APIs після окремого launch. API-UI-01/02 native readers/operations — окремі bounded changes; не частина CSS/nav. PIV-03 In Progress; engine/FX/rights/resources/restore qualification не закрита. Початковий27.11 readiness та кандидатні delivery paragraphs нижче — history свого етапу.

#### Migration policy та спільний DoD

Документаційний пакет спочатку проходить незалежний Final Audit і окремий documentation PR із збереженням поточного diff. Потім один vertical slice/PR, без всього target за один раз. Старий v1 root зберігається read-only rollback; v2 створюється поруч, migration tool dry-run→mapping→verify→explicit activate. Старі IDs/pins/export історії не переписувати. API v1 compatibility відділена від v2. Reuse68 baseline protected files за змістом/тестами, не blanket копіювання legacy hardcodes.

Для **кожного** milestone DoD: AC нижче + релевантні independent golden/integration/security/Windows checks, output evidence із code/input/runtime hashes, updated canonical docs/status/checkpoint, self-review і незалежний review; no secrets/data in Git, CI offline, no merge без дозволу. Resource changes мають measured bounds, migrations мають rollback/restore; не збільшувати caps без evidence. Deploy/release не implied by merge. Цей common DoD додається до кожного спеціального acceptance нижче.

```mermaid
flowchart TD
  A["PIV-01 identity and migration"] --> B["PIV-02 ingest and sync"]
  B --> C["PIV-03 pins and restore"]
  C --> D["PIV-04 SDK and analytics"]
  D --> E["PIV-05 Event Study"]
  D --> G["PIV-07 engine qualification"]
  E --> F["PIV-06 strategy registry"]
  F --> H["PIV-08 Spot backtest"]
  G --> H
  H --> I["PIV-09 Perpetual"]
  H --> J["PIV-10 Forex"]
  F --> K["PIV-11 real journal"]
  I --> L["PIV-12 research release"]
  J --> L
  K --> L
```

#### Milestones

##### PIV-01 — instrument identity, time/schema contracts та migration

Мета: безпечна основа crypto 6 і FX. Scope: instrument/series/event-kind v2, timestamp profiles1970–2100, instrument-scoped masks, typed metadata, v1 reader adapter. Reuse domain exact validators, series/snapshot/quality tests; update BTC literals у domain/API/client/selection, replace implicit identity hash. New mapping/dry-run migration; remove global BTC assumptions лише з нової v2 гілки. Dependencies: OD-12, launch; ризик silent cross-symbol ID collision.

AC: однаковий source ID у трьох symbols/двох markets не змішується; 2024ms/2025µs та FX quote fixtures мають правильний UTC/units; mask BTC не застосовується до ETH/SOL; legacy snapshot/query still identical. DTO price/qty scale/profile explicit; arbitrary instrument/path rejected. Deliverables: contract/migration report, tiny fixture v2, rollback proof. Tests: identity negatives, bounds, golden legacy equivalence, API runtime validation. **PR01** — types/mapping; **PR02** — API/client compatibility slice. Не інсталювати engine і не скачувати історію.

PR01 implementation delivery: additive `domain/v2.py` + read-only `migration.py`, exact profiles/capabilities/scoped compatibility masks, bounded CLI dry-run та golden/prefix identity tests. [Фактичний receipt](../07-Implementation/piv-01-pr01/README.md). Independent PR01 review PASS на87b53ff; PR4 merged d275776. Direct PO launch PR02: additive v2 catalog/dataset/revision/bar/pair API та strict typed client реально інтегровані у Data/Lab. V1 залишається BTC-only, explicit legacy UUID mapping/pins/quality/facts збережені; schema/active pointers не мігрують. [PR02 receipt/checks](../07-Implementation/piv-01-pr02/README.md). **PR02 candidate очікує independent code review; весь PIV-01 не Completed.** No activation або user-store migration; engine/FX/downstream gates незмінні.

##### PIV-02 — bounded historical ingestion, ZSTD та daily sync

28.11.2026 current reconciliation: PR04 independent PASS на `d5895df`, PR04-F01 CLOSED; PR7 merged `63f1088`. PIV-02 implementation slices accepted. Real-source/rights/production-volume/resources/actual scheduler/physical-console qualification gates лишаються відкритими; нижче historical PR04 launch state.

Current delivery: PIV-01 accepted у scope types/mapping/API compatibility. PR03 independent PASS (SIGINT F-01 closed на `e0bccb7`), PR6 merged `7d1fc06`; [PR03 receipt](../07-Implementation/piv-02-pr03/README.md). Direct PO launch **PR04**: shared archive planner/config, bounded headless/app sync, persisted per-object progress/retry, opt-in task commands; [PR04 receipt](../07-Implementation/piv-02-pr04/README.md). **PIV-02 In Progress, не Completed**; PR04 candidate для independent review. V2 root окремий, legacy HTTP reader не активує нові artifacts; pins/restore — PIV-03. Merge/deploy/task registration/full backfill не виконуються.

Dependencies:PIV-01; OD-01 before значного backfill; OD-07 measurements. Reuse ZIP containment/checksum/dedup/atomic publication/cancel/key guards. Update daily registry100-file limit і one-day-only parser; new monthly streaming split, archive planner, source profiles, effective sync config і headless Task Scheduler entry. Remove blind daily-vs-monthly overlap. Ризики: staging/disk, unknown schema, corrected source.

AC: representative daily + monthly (bounded sample, усі6profile identities)→same semantic daily artifacts; checked exactness; ZSTD explicit; same source repeated no-op; changed payload conflict; other dates і pins unchanged; interruption/429/offline/catch-up/cancel safe. Source integrity не сама coverage. Memory/temp high-water і throughput measured на product runtime, compare зі supplied benchmark без перенесення claims. Deliverables: source qualification cards + sync receipt, opt-in scheduler command. Tests: no huge CI; tiny synthetic month, mixed schemas, missed-run/source correction. **PR03** crypto parser/writer; **PR04** planner/headless scheduler. FX online downloader gated OD-03.

##### PIV-03 — snapshots, pins, backup/restore та storage control

Historical candidate28.11.2026 (superseded PASS+merge вище): PR05 independent PASS на `f759faa`, PR8 merged `31ed29f`. PR06 за [PO-P09](../02-Decisions/2026-11-28_Backup_Policy.md) implemented candidate: A application metadata/manifests/settings без market bytes; B manual selected crypto-v2 initial/incremental filesystem snapshot із exact retained-origin closure і verified reuse. [PR06 receipt](../07-Implementation/piv-03-pr06/README.md): new-root old/new pin literal facts, source unavailable, WAL/owner/crash/cancel/admission/unique-byte evidence. Local full368pytest/5SKIP,41Vitest,8Playwright PASS; final SHA/required CI у PR delivery. Retention/source GC preview only; UI/server→PC transport/deletion deferred. **PIV-03 In Progress, STOP independent PR06 review**; no merge/deploy/PO backup/full-run/production-volume/power-loss claim. Old PR05 candidate paragraph below is historical.

28.11.2026 direct launch **PR05**: branch `feat/piv-03-pr05-manifests-pins` від main `63f1088`; [implementation receipt](../07-Implementation/piv-03-pr05/README.md). Immutable explicit series/revision data pins, existing manifest/shared artifacts, restart/list/verify/bounded facts та unavailable без fallback. **PIV-03 In Progress; PR05 independent review pending.** PR06 backup/restore/scrub/storage UX/GC deletion не розпочато. Correction/compaction qualification pending: production paths ще немає; pin tests не послаблюють source conflict guard і не заявляють повну run reproducibility або verified restore.

Dependencies:PIV-02. Reuse immutable Parquet+SQLite atomic pointers; update eager all-revision hashing, add shared artifact references/run pins/verified scrubbing і consistent backup. Remove repeated copying unchanged partitions; не delete existing originals. Ризики old data unavailability/GC/recovery.

AC: два revisions reuse unchanged bytes; old pinned ref query identical після нової publication, correction/compaction qualification окремо pending; corrupt referenced artifact unavailable без fallback. A backup/restore у new root зберігає implemented user-owned artifacts/metadata/pins/results без market files, не читає всю market history для основного backup; excluded market refs явно unavailable для rerun, missing required app artifact invalid. B initial/incremental snapshots reuse existing verified bytes, restore old/new pin IDs/facts/shared origin refs; raw ZIP/cache excluded, failed copy не замінює valid snapshot. Safe retention не видаляє reachable shared bytes; source GC preview не видаляє active/pinned/in-use/unknown files. Admission includes destination/retained/staging/backup/scratch, disk-full preserves prior valid state. Tests: actual new-root restores обох scopes, WAL consistency, external-vs-required refs, pin graph, missing/corrupt files, crashes/cancel, unchanged-file transfer reuse. **PR05** manifests/pins; **PR06** scoped backup/restore/integrity/storage CLI, UI/remote transport deferred. PIV-03 In Progress до independent review; no full-run/production-volume/power-loss claim.

##### PIV-04 — shared SDK, causal analytics і FX data adapter

Dependencies:PIV-03; local FX samples можуть бути synthetic/lawful; OD-02 для real BI5 qualification. Reuse exact bars/Delta/CVD і pane/table foundation. Update supported TF/bases/available_at; new quote schema/decoder, session calendar, batch/as-of SDK and plugin interfaces. Remove FX executed-volume aliases. Ризик look-ahead/batch carry / quote precision.

AC: independent volume invariants, MTF prefix at every cutoff, swings confirmation lag configurable, as-of no future join, gaps/closed sessions distinct; FX bid/ask/JPY/hourly/day source fixture correct, trade CVD request for quote data rejects. Multi-batch semantic output identical; bounded inspector after API switch. Deliverables: SDK contract v1 + examples + qualified basic features. Tests: hand fixtures, prefix perturbation, DST/calendar, original sizes semantics. **PR07A** pinned native crypto reader accepted, PR #18 merged e308616; **PR07B** exact completed bars/Delta/segmented CVD accepted: independent PASS82a2237, PR #19 merged9c55a1f (native unknown unavailable; declared hand math evidence only); **PR07C** accepted: independent PASS25c200b, PR #21 merged878a28f; **PR08A** accepted local/synthetic: independent PASSe0c74c9, PR #22 mergedafd80b1; **PR08B1** accepted local/synthetic storage: independent F01 CLOSED/PASS6e5addc, PR #23 merged535534b; **PR08B2** accepted local/synthetic reader: independent PASS6ab474f, PR #26 merged9d54bd4 ([receipt](../07-Implementation/PIV-04-PR08B2.md)); PIV-04 In Progress, native eligibility/FX bases/Inspector/source qualification pending. PR07B не закриває весь PIV-04. FX benchmark follow-up: [FX-Q4/05](../08-Pivot-20261127/FOREX_BENCHMARK_INTEGRATION.md) — actual lawful hourly/day format/scaling qualification, crossed-quote/source-order fixtures, error/empty/calendar axes; reported verified flags не raw-data proof. R4 subjective definitions лишають plugin scope, не hardcoded BOS engine.

##### PIV-05 — Event Study, run history та results

Dependencies: accepted PIV-04 crypto math/types дозволяють pure synthetic crypto PR09A без завершення FX bases/native Inspector. PIV-04 лишається In Progress; actual data runs gated відповідними native coverage/source/rights/resources, FX-specific runs — FX bars/calendar/spec evidence. Reuse jobs/locks/security/snapshot refs у наступному persisted slice; new detector→outcome/control separation, immutable result manifests, events table/distributions/export і run history. Update Lab navigation у Research/Data Hub поступово. Ризик overlap/leakage/censored labels.

AC: hand-checkable event emits лише після available_at; forward horizons/controls use declared mask, censored not0, non-overlap/block policy saved; runs pinned and repeat after restart/restore; failed/cancelled output не success. Compare same inputs/protocol and disclose differences, CSV exact+safe. Deliverables: end-to-end research increment і minimal protocol UI, не completed MVP. Tests: independent expected event indices/returns, predeclared fixed controls PR09A (seed лише для майбутнього random sampler), withheld suffix, saved artifact loss, keyboard/empty/loading/error. **PR09A** accepted/merged PR #27 bounded pure kernel+offline example ([receipt](../07-Implementation/PIV-05-PR09A.md)); **PR09B** accepted/merged PR #28 immutable completed-result persistence/provenance + A backup/restore ([receipt](../07-Implementation/PIV-05-PR09B.md)); **PR09C** accepted/merged PR #29 за direct PR10A launch, ([receipt](../07-Implementation/PIV-05-PR09C.md)), parent owns SQLite/publication/heavy до actual child exit; **PR10A** read-only Research/history/results candidate ([receipt](../07-Implementation/PIV-05-PR10A.md)), focused R1 UI/state/DTO + PO visual acceptance pending; **PR10B** setup/preflight/start/status/cancel — окремий майбутній launch. Кожний наступний slice потребує окремого launch. PIV-05 не Completed.

**STUDY-SCALE-02A** · immutable streamed history і Backup A для
синтетичного fixture прийнято та merged у PR #44. Public paged history/UX
іде окремим зрізом. PIV-04 і PIV-05 залишаються In Progress.
[Перевірки й межі](../07-Implementation/STUDY-SCALE-02A.md)

**STUDY-SCALE-02B1** · ізольований синтетичний parent/child transport
прийнято й merged у PR #45. F01 і CI01 закрито незалежним R2 review.
[Перевірки й межі](../07-Implementation/STUDY-SCALE-02B1.md)

**STUDY-SCALE-02B2** · tagged job і фактичний веріфікований артефакт
worker публікуються одним commit у чинних Study jobs/history. Порційне
читання й змішаний Backup A restore для внутрішнього синтетичного job
проходять незалежний R2 перед окремим launch для public API й UX.
[Перевірки й межі](../07-Implementation/STUDY-SCALE-02B2.md)

**STUDY-ANALYTICS-01** · кандидат описової статистики збереженого Streamed
Event Study у Research. Один верифікований скан на запит, точний розподіл і
порівняння з контролем для спільних горизонтів. STOP для незалежного focused
R2/R1 review та PO acceptance. PIV-04 і PIV-05 залишаються In Progress.
[Перевірки й межі](../07-Implementation/STUDY-ANALYTICS-01.md)

##### PIV-06 — Strategy Library і trusted worker lifecycle

Dependencies:PIV-05. Reuse context/locks/run history; new registered Python source/version/dependency snapshots, parameter schemas, code diff і child worker. Update jobs scheduler shared ownership. Remove arbitrary browser code/path execution. Ризик untrusted code/process cancellation/env drift.

AC: code/params/data requirements hashed; old version stays available; preflight missing capability blocks run; child process cancellation/restart doesn't release slot early or corrupt store; no inherited tokens/logged notes; trusted-code boundary truthful. Deliverables: one sample strategy + registry UI and run handoff; no optimizer. Tests: hung worker, exception, invalid params/env, start twice, code-change detection. **PR11** registry/environment; **PR12** worker/API/UI.

##### PIV-07 — production engine selection / qualification

Dependencies:PIV-04; parallel PIV-05/06, OD-06. Reuse isolated PoC/oracle і SDK ABI. New bounded candidate adapter experiments; choose pinned Nautilus version+modules або LEAN fallback із actual evidence. Не переписувати production engine і не додавати кілька runtimes default. Ризик latest/stable mismatch, funding/margin missing, all-history RAM load.

AC: усі six scenarios execution contract, Spot cash holdings, Perp long/short/funding/mark margin/liquidation, FXconversion/swaps/quotes, fee rounding, batch-stream consistency і cancellation. Independent Decimal ledger oracle, no missing-data fills. Real bounded crypto trade-only та FX quote sample path must run; cold/warm RSS/temp/time записані. Full-history speed не extrapolate з tiny PoC. Deliverables: amended ADR-P04 with chosen version/limitations/license, reproducible env lock, qualification matrix. **PR13** qualification-only research artifacts; product dependency pin лише в наступному integration PR після PASS. Якщо немає кандидата PASS — milestone BLOCKED, попередні дослідницькі модулі usable.

##### PIV-08 — Spot backtesting та базові performance results

Dependencies:PIV-06+07. Reuse data/SDK/strategy/results; new engine adapter integration, cash ledger і price/cost profile. Update analysis equity/trades/cashflows. Ризик default optimistic fills.

AC: long/flat cash conservation, no unsupported short/borrow, next eligible event після signal, fee/slippage source assumptions explicit, open/closed exposures reconcile; deterministic repeat+restore. Deliverables: run Spot strategy через UI/Python, hand oracle і net metrics. Tests: min lot/notional, partial close, feescurrency, gaps/insufficient cash, chronological OOS metadata. **PR14** simulation/ledger; **PR15** result comparisons/export.

##### PIV-09 — Perpetual full position simulation

Dependencies:PIV-08; OD-04/05 profile coverage. Reuse adapter/ledger; new funding events, mark reference, isolated margin/liquidation policy; update required-data preflight. Remove OF-only Perp limitation, не додаючи live orders. Ризик false historical accuracy/intrabar ambiguity.

AC: Long/Short entry/close/reversal/partial close, fees/funding signed exactly once, available-rate causality, initial/MM tier reservation, rejection/forced liquidation, wallet/equity balance; missing mark/tiers blocks strict profile, explicit assumed scenario export. No hardcoded8h; ambiguous1m mark outcome bounded/fails, не outcome-selected filtering. Deliverables: qualified fidelity profile + results; historical exact-path profile може лишатися unavailable. Tests: independent liquidation threshold/funding boundaries/duplicateevents/account deficit. **PR16** auxiliary ingest/funding; **PR17** margin/liquidation/account acceptance.

##### PIV-10 — Forex execution та market qualification

Dependencies:PIV-08 + PIV-04quotes, OD-02/03/09. Reuse engine/run/results/SDK; new bid/ask conversion, cost/rollover/calendar profiles. Ризик wrong JPY/scaling/overnight money.

AC: EURUSD long/short oracle, USDJPY/USDCAD conversion із causal cross rates, staleness/gaps/closures; quote sizes не trade volume. Intraday exit за [execution contract](../04-Architecture/BACKTESTING_AND_EXECUTION.md): наперед заданий `exit_decision_at`, pinned buffer/latency/calendar/tzdb/DST; перша eligible майбутня Bid/Ask quote строго після decision+latency і до cutoff, exact arrival/cutoff виключені. Missing/stale quote до cutoff → intraday policy breach/run failure зі збереженням невиконаного order/open exposure/error у history/counts без outcome selection; no backdating, valuation-as-fill чи автоматичний overnight fallback. Overnight profile обраний до run; swaps/triple-day або assumed schedule і warnings. Source rights/channel і measured FX budget до scheduled bulk download. Deliverables: pilot FXbacktest + catalogqualification; all7symbols не заявляти validated за одним EURUSD.

Tests: planned actual-adapter fixtures із [validation contract](../04-Architecture/TESTING_AND_VALIDATION.md): однаковий prefix через виконаний exit / різний suffix; no quote до cutoff, stale/cached quote, exact arrival/cutoff, latency, Long Bid / Short Ask, DST/holiday/calendar versions, збереження failed exposure/error та відокремлення valuation/fill; spread double-count, conversion missing, sample early/recent format. Analytical witness не зараховується як production FX qualification. **PR18** execution/conversion; **PR19** qualified FX sources/sync aftergate. PR19 prerequisites: [FX-Q2…Q5](../08-Pivot-20261127/FOREX_BENCHMARK_INTEGRATION.md) — allowed channel/cost, bounded same-object network diagnostic, complete quality-checked sessions і actual-runtime sizing; current downloader583/1344errors не qualification PASS. Persist per-object state/retry/hash checkpoints, resume verified bytes, bounded backoff/concurrency/circuit breaker; no partial day silently complete. FX target7pairs/10–20+years збережено, initial pilot ordering не scope reduction.

##### PIV-11 — real Trading Journal

Dependencies:PIV-06, independent from engine fundinggate. Reuse security/version/artifact infrastructure; new real-trade schema/manual fills/costs/risk/setup/notes/screenshots, history/export. Старий observation-journal proposal replace, не literalcopy. Ризик private data/PnL/unit mismatch.

AC: real vs simulated records окремі; partial fills/costs/net PnL/unknown risk truthful, edit history preserved, raster attachment integrity/limits, no unsafe HTML/CSV export; restore recovers entries/attachments. Manual link strategy/run with comparability, automatic matching deferred. Deliverables: minimal useful journal workflow. Tests: independent money fixtures, currency/partial close, traversal/image limits, privacy/export/restore. **PR20** journal backend; **PR21** minimal UI.

##### PIV-12 — Research MVP validation / staged full history

Dependencies:PIV-09+10+11; OD-01…11 relevant gates. Reuse all modules, new integrated acceptance campaign, monthly/multi-year data/research measurement, reference report і PO utility. Remove stale scope claims, fix measured regressions only. Ризик storage/false edge/generalization.

AC: M-01…08 scope matrix, known baseline and variant identical conditions, sealed OOS/trialhistory, independent metrics/ledger checks, reproduce from fresh env/verified restore, overnight/aux data coverage, low-disk/cancel/restart/CIrace trace; measured RSS/temp/time for representative years before expanding full history. All6crypto catalog and FXpilot declared actualqualified ranges; full10–20+ years claim лише за verified content. PO utility feedback real, не fabricated PASS. Deliverables: release readiness READY/conditions+bounded datasetmanifest, rollback/runbook. **PR22** measured remediation; **PR23** validation/evidence/release review. Paid/full-history action лише в authorizedbudget; не є дозвіл у цьому plan.

#### Technical debt / explicit deferrals

P1 pivot gaps: instrumentless identity,2025 floor/Spotprecision, global Perpmask, BTC-only DTO and frontend. P2 scaling debt: Python per-event parsing/aggregate, all-revision hash scan, registry100files/day-only, implicit Parquetcodec, old budget; не всі потребують rewrite — profile before optimize. P2 E2E capacity_busy race trace OD-10. Full Footprint/VP, detailed subjective R4 strategies, cross-margin/hedge/multi-collateral, automated matching/optimization deferred. Old live DEV-14…16 removed from active roadmap, evidence retained.

Independent Final Audit завершено; F-01 docs remediation пройшла focused review PASS (PO delivery prompt). Найближча дія — документаційний PR, потім окремий launch **PIV-01 PR01**. Не запускати наступні milestones автоматично лише за зеленим CI поточного.
