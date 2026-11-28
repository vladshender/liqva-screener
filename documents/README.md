#### Liqva — Personal Trading Research Laboratory

#### PR06 candidate — STOP для independent review · 28.11.2026

PR05 independent PASS на `f759faa`; PR8 merged `31ed29f`. [PO-P09](02-Decisions/2026-11-28_Backup_Policy.md) реалізовано як A application backup без market files та B manual selected crypto-v2 initial/incremental filesystem snapshots. [PR06 receipt/CLI/evidence](07-Implementation/piv-03-pr06/README.md): actual new-root restores, preserved old/new pins/facts, shared reuse, WAL/ownership/crash/retention preview. Local full368pytest/5SKIP,41Vitest,8Playwright PASS; required exact-head CI та final SHA — у PR delivery. **PIV-03 In Progress; independent review pending.** UI/server→PC transport, deletion/pruning, deployment та full-run/production-volume/power-loss qualification не реалізовані. Нижче — historical candidate/STOP records.


#### Поточний slice — PIV-03 PR05 · 28.11.2026

Прямий PO launch: immutable manifests/dataset pins у separate crypto-v2 root; [PR05 receipt та operator commands](07-Implementation/piv-03-pr05/README.md). PR04 independent PASS на `d5895df`, PR04-F01 closed; PR7 merged `63f1088edbed079bb8262f76d4c5b801d401f8ea`. PIV-02 implementation slices accepted; real-source/rights/resources/scheduler/physical-console gates відкриті. PIV-03 In Progress; PR05 зупиняється для independent review, PR06 не розпочато. Pin metadata, local availability, integrity і full run reproducibility — різні claims; restore не qualified.

Нижче збережено історичні delivery gates; попередні PR04 candidate/NEEDS FIX superseded наведеним closure.

Канонічний пакет v2 · 28.11.2026. **Personal Trading Research Laboratory, historical-only.** PIV-01 accepted у межах types/mapping/API compatibility; PR03 ingestion accepted після independent review та PR6 merge. Поточний PR04 — candidate перед independent review. Повний engine/MVP NOT QUALIFIED; опис target modules не означає Implemented. Historical audit/readiness та receipts зберігають власний verification scope.

#### Як читати

Поточний launch — **PIV-02 PR04**, archive planner/headless sync: [receipt та operator usage](07-Implementation/piv-02-pr04/README.md). PR6/PR03 merged `7d1fc06`; SIGINT F-01 independent PASS на `e0bccb7`. PIV-02 In Progress; PR04 candidate перед independent review, без merge/deploy/task registration/full backfill. PIV-01 прийнято у scope types/mapping/API compatibility. [PR03 receipt](07-Implementation/piv-02-pr03/README.md) зберігає historical ingestion measurements/limits. Нижче — історичний PR02 gate.

Поточний implementation gate: PR4/PR01 reviewed PASS і merged d275776; окремо launched PR02 додає API/client compatibility, реально використану в Data/Lab. [PR02 receipt](07-Implementation/piv-01-pr02/README.md), [current checkpoint](00-Project/CHECKPOINT.md). PR02 очікує independent code review; merge/deploy/наступні milestones не авторизовані, PIV-01 Completed не заявлено. Початковий audit/PR01 опис вище зберігає свій historical scope.

| Питання | Єдине джерело |
|---|---|
| Що будуємо, сценарії, критерії успіху | [PRD](03-PRD/PRD.md) |
| Межі першого релізу й наступних поставок | [Scope](03-PRD/MVP_SCOPE.md) |
| Продуктові рішення, технічні рішення, невідоме | [Decision register](02-Decisions/CURRENT_DECISION_REGISTER.md), [Open decisions](02-Decisions/OPEN_DECISIONS.md), [ADR](04-Architecture/ADR.md) |
| Компоненти, процеси, runtime | [System architecture](04-Architecture/SYSTEM_ARCHITECTURE.md) |
| Identity, exactness, storage, quality, versions | [Data architecture](04-Architecture/DATA_MODEL.md) |
| Джерела, coverage, права, витрати | [Data sources](04-Architecture/DATA_SOURCES.md) |
| Формули та Python SDK / causality | [Market analytics & SDK](03-PRD/MARKET_ANALYTICS_AND_SDK.md) |
| Simulation / engine / accounting | [Backtesting & execution](04-Architecture/BACKTESTING_AND_EXECUTION.md) |
| Статистика й доказ якості | [Testing & statistical validation](04-Architecture/TESTING_AND_VALIDATION.md) |
| Інтерфейс та реальний журнал | [UX / Journal](03-PRD/UX_UI_DESIGN.md) |
| Security, scheduler, disk, backup / restore | [Operations](04-Architecture/DEPLOYMENT_AND_OPERATIONS.md) |
| HTTP contracts / migration | [API](04-Architecture/API_SPECIFICATION.md) |
| Порядок PR, AC, залежності, release gates | [Implementation roadmap / backlog](05-Roadmap-Backlog/DEVELOPMENT_BACKLOG.md) |
| Baseline, audit, reuse, докази, що змінено | [Pivot audit](08-Pivot-20261127/AUDIT.md), [research](08-Pivot-20261127/RESEARCH.md), [change report](08-Pivot-20261127/RECONCILIATION.md) |
| Поточний стан і продовження агентом | [Status](00-Project/PROJECT_STATUS.md), [Checkpoint](00-Project/CHECKPOINT.md), [Handoff](DEVELOPMENT_HANDOFF.md) |

Пріоритет: нове пряме рішення PO → PRD/Scope → ADR і відповідний спеціалізований контракт → roadmap. При конфлікті не вгадувати; записати конкретний conflict і виправити канонічні документи. Історичні receipts не змінюють поточний scope.

Статуси: **Approved** — продуктове рішення PO; **Accepted** — делеговане технічне рішення; **Implemented** — наявний код; **Validated** — перевірений конкретний claim; **Pending evidence** — перевірки бракує; **Superseded** — історія. Ці статуси не взаємозамінні.

#### Історія та походження

`07-Implementation/` — незмінені receipts/tests/screenshots/licenses для старого M1, не вимоги нового продукту. Dated authorizations у `02-Decisions` — історичні дозволи у своїй області. [Byte-preserved pre-pivot snapshot](90-History/README.md) і [правила архіву](90-History/README.md) зберігають старі вимоги. Frozen `../../research/documents` не є активним PRD. Нові R2/R3 inputs залишені в `../../research/change_concept`; їх hashes і перераховані докази є в pivot evidence.

Старі `*_PROPOSED.md` та economics — лише redirects, не паралельні актуальні специфікації. Репозиторій/package поки називаються liqva-screener: перейменування не виконувалося. Жодних live feeds, ордерів на біржу чи SaaS у target scope.
