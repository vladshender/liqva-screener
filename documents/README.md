#### Liqva — Personal Trading Research Laboratory

Канонічний пакет v2 · 27.11.2026. **Independent Final Audit: readiness PIV-01 PR01 PASS; F-01 docs remediation — focused review PASS. Після documentation delivery потрібен окремий PO launch PIV-01 PR01. Повний engine/MVP NOT QUALIFIED.** Нова концепція PO замінює Historical Trade Lab → Session Companion. Код baseline M1 залишається без змін; additive PIV-01 PR01 types/read-only mapping candidate реалізовано за окремим launch ([receipt](07-Implementation/piv-01-pr01/README.md)), independent code review pending. Опис інших target modules не означає Implemented.

#### Як читати

Поточний launch — **PIV-02 PR03**, bounded local Crypto ingestion/ZSTD у separate explicit v2 root. PR5 merged `c2bb1f8`; PIV-01 прийнято після independent PASS обох slices саме як types/mapping/API compatibility. [PR03 receipt](07-Implementation/piv-02-pr03/README.md) уточнює profiles, operator command, publication і qualification limits. Candidate перед independent review; PIV-02 не Completed, PR04 planner/scheduler не запущений. Нижче PR02 gate збережений як історичний контекст.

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
