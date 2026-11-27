#### UI-1 завершено — independent PASS, merge authorized

27.11.2026 · PO передав **focused independent re-review PASS**: F1/F2 закриті на code `53d3d49e3ecf0f62857ce7fca366da27d945bbcf`, перевірений HEAD `17e58e5219b5a040c52b5381798b22f907c2e6dd`. Перед doc-only завершенням підтверджено local/remote HEAD, clean tree і відсутність нових продуктових змін; [PR CI45954048364](https://github.com/vladshender/liqva-screener/actions/runs/45954048364) SUCCESS Windows full + Linux portable. [Наявний UI-1 receipt](07-Implementation/UI-1.md) зберігає findings/checks як історію. PO дозволив лише документаційний commit/push і **merge commit [PR2](https://github.com/vladshender/liqva-screener/pull/2)** з expected head SHA; фактичний merged status/SHA перевіряється у PR та remote main. Full local pipeline для документації не повторюється.

UI-1 acceptance не закриває full-day performance/reconciliation, restore, PO utility чи A/B release gates. Після merge та remote verification — **STOP**. Старий локальний main `c891f479bdbe71bd9e75aca3e3802852b6f24f7c` зберегти; без force push/history rewrite, deployment/public visibility або DEV-06/09+ та інших features. Нижчі записи — історія.

#### Історія UI-1 focused remediation — NEEDS FIX, re-review pending

27.11.2026 · Independent review **NEEDS FIX** за PO: F1 actual `process_interrupted` recovery; F2 duplicate retry / idempotency. Fix **`53d3d49e3ecf0f62857ce7fca366da27d945bbcf`** у `feat/ui-01-penpot-m1` / [PR2](https://github.com/vladshender/liqva-screener/pull/2), baseline `03e269c`. Synchronous guard + pending disabled; новий key один раз на terminal job, transport replay зберігає key/job. [Receipt](07-Implementation/UI-1.md), [focused checks](07-Implementation/ui-1/import-recovery/checks.json), [actual backend proof](07-Implementation/ui-1/import-recovery/regression.json):20 Vitest/7 built-app Playwright/build/strict typecheck PASS. [Actual PR CI45954048364](https://github.com/vladshender/liqva-screener/actions/runs/45954048364) **SUCCESS Windows full + Linux portable** на53d3d49. Final doc-only update `[skip ci]`: `git log -1 --grep='record import recovery'`; executable source/workflow/locks незмінні. Старі CI нижче історичні.

Independent verdict самостійно не змінюється. Дизайн/backend/API/dependencies/formulas/fixtures не змінені. Наступна дія — **focused independent re-review, STOP**; без force push, merge/deployment або DEV-06/09.

#### UI-1 — PR ready, CI PASS, STOP для review

27.11.2026 · [Issue1](https://github.com/vladshender/liqva-screener/issues/1), branch `feat/ui-01-penpot-m1`, implementation **`146bf386255a81a567d842f24b09d58f90510d0d`** від `origin/main5800c61`; [PR2](https://github.com/vladshender/liqva-screener/pull/2) OPEN, не merged. [Actual PR CI45903076706](https://github.com/vladshender/liqva-screener/actions/runs/45903076706) **SUCCESS Windows+Linux**. [Єдиний UI-1 receipt](07-Implementation/UI-1.md), [final local checks](07-Implementation/ui-1/checks.json):69 pytest/20 Vitest/6 actual-loopback Playwright, pip/Ruff/format/mypy/tsc/build PASS; strict/noUnused PASS. Built app1440/1280/1024 DPR1/2, exact keyboard/copy, query identity/reload, states/gaps/precision перевірено; screenshots і manual/open межі у receipt.

Curated commit/push/PR і self-review завершені; final doc-only evidence update `[skip ci]` знаходиться через `git log -1 --grep='record UI-1'`, code/workflow/locks відповідають перевіреному146bf38. Backend/API/security/fixtures та локальний main/інші refs/history збережені. **STOP для independent UI/code review**. Merge/public/deployment, DEV-06/09+, full-day performance/full restore/PO utility та A/B release gates не закриті. Нижчі checkpoints/receipts — історія.

#### Private GitHub handoff — 26.11.2026

26.11.2026 · Private GitHub setup завершено: [vladshender/liqva-screener](https://github.com/vladshender/liqva-screener), visibility PRIVATE, origin `https://github.com/vladshender/liqva-screener.git`, default remote branch `main`. Code HEAD **`d9039116ef2c74a06a58ebd8a995880ff4c08721`**, [actual CI SUCCESS Windows+Linux](https://github.com/vladshender/liqva-screener/actions/runs/45865672038): Windows69pytest/18Vitest/4Playwright/actual startup+cleanup; Linux portable69pytest/18Vitest; lint/format/type/build PASS. Фінальний doc-only HEAD: `git log -1 --grep='record private GitHub'`; commit `[skip ci]` не змінює перевірений executable source/workflow/locks. Локальна гілка `chore/github-setup`; локальний main збережений наc891f479bdbe71bd9e75aca3e3802852b6f24f7c, інші refs/history збережені.

Accepted3fcf592 focused independent re-review16 PASS за повідомленням PO. Під час CI виправлені platform guards, cancellation commit-before-interrupt та harness shutdown/UTF-8/gesture ordering; [setup receipt](07-Implementation/GITHUB-SETUP.md), обидва історичні installer logs перевірені: credentials не знайдено, history не переписано. Ручний PO smoke **відкладений**, performance/full restore/utility/release gates відкриті; це не завершений реліз Historical Trade Lab. Наступний етап **Penpot за окремим launch**, після setup **STOP**. DEV-06/09+, redesign/deployment не починати.

#### Liqva Screener — Development Handoff

26.11.2026 · **M1 review F1–F8 remediated local**, implementation `228f198` на `fix/m1-review-remediation`; [receipt](07-Implementation/M1-REVIEW-REMEDIATION.md). Full Windows export без research:69 pytest/18 Vitest/4 Playwright PASS. **STOP для focused independent re-review**; нові DEV-06/09+ не авторизовані. Нижче попередні checkpoints — історія.

26.11.2026 · **Product Git root тепер `app/`**, historical/Work sibling `../research/`. [Migration report](REPOSITORY_MIGRATION_REPORT.md), [current document index](00-Project/README.md), [archive traceability](ARCHIVE_TRACEABILITY.md). Original Git history/refs збережені. Standard checks не потребують research. Наступна дія — незалежний Technical Review та окремий UI Design у Penpot; DEV-06/09 не авторизовані.

26.11.2026 · **DEV-04/05/07/08 PASS local**, після DEV-08 **STOP для незалежного Technical Review** за прямим PO. [DEV-08](07-Implementation/DEV-08.md), [актуальний CHECKPOINT](00-Project/CHECKPOINT.md), [черга](00-Project/TASK_QUEUE.md), [локальний запуск](../README.md). UI функціональний, фінальний дизайн Penpot окремо. Нижчі launch/readiness записи збережені як історія; DEV-01–03 не повторювати, наступний функціональний issue автоматично не починати.

25.11.2026 · **DEV-01/02/03 PASS local**, parent DEV-03 `b2492d2`; [receipts](07-Implementation/DEV-03.md), [checkpoint](00-Project/CHECKPOINT.md). Repository Structure & Git Hygiene Review — PASS перед DEV-04; receipt у documents/07-Implementation/REPOSITORY_STRUCTURE_AND_GIT_HYGIENE.md. Поточний layout: packages `backend/liqva/{api,domain,ingest}`, `tests/{unit,integration,golden/v1}`, browser E2E у `frontend/e2e` поруч із npm lock. Future storage/services/features додаються тільки за issue. Primary research/evidence/import/backups збережені локально поза Git; локальні посилання позначені plain paths. Наведений нижче audit status — історичний стан Work до launch, не поточна відсутність продуктового коду.

25.11.2026 · **READY WITH LIMITATIONS для початку DEV-01** за прямим [launch prompt](CODEX_START_PROMPT.md) у VS Code. Незалежний аудит (локальне джерело поза Git: `../../research/documents/00-Project/FINAL_PRE_DEVELOPMENT_AUDIT.md`), [CHECKPOINT](00-Project/CHECKPOINT.md), [TASK_QUEUE](00-Project/TASK_QUEUE.md). Немає продуктового коду, встановленого стеку чи release approval. Попередній G1 пройдено за [PO authorization](02-Decisions/2026-11-25_Technical_Design_Authorization.md).

#### Вхід у конкретну задачу

| Задача | Мінімальний контекст |
|---|---|
| DEV-01 | [Backlog](05-Roadmap-Backlog/DEVELOPMENT_BACKLOG.md) DEV-01; [ADR](04-Architecture/ADR.md) 001–004 та audit amendments; [Data Model](04-Architecture/DATA_MODEL.md) canonical schema; [Operations](04-Architecture/DEPLOYMENT_AND_OPERATIONS.md) local/Git; [Testing](04-Architecture/TESTING_AND_VALIDATION.md) before-component gates |
| DEV-02–06 | Issue + Data Model + потрібні [формули](03-PRD/INDICATOR_SPECIFICATIONS_PROPOSED.md) й golden/coverage tests; qualification evidence тільки для потрібного source |
| DEV-07–13 | Issue + [API](04-Architecture/API_SPECIFICATION.md), [UX](03-PRD/UX_UI_DESIGN.md), [MVP Scope](03-PRD/MVP_SCOPE.md), відповідні [Architecture](04-Architecture/SYSTEM_ARCHITECTURE.md)/testing/ops sections |
| B-S після A | Issue + Architecture B-S, API B-S, [Economics/Rights](03-PRD/MVP_ECONOMICS_AND_DATA_RIGHTS.md), current official endpoint contracts і відповідні source-specific proofs |

Root `AGENTS.md` застосовується до всього проєкту. Не перечитувати R1–R8 для кожної Issue. Scope встановлює MVP_SCOPE. Чинні API/Data Model конкретизують representation та quality; формули в Indicator Spec із технічними уточненнями. [Decision Register](02-Decisions/CURRENT_DECISION_REGISTER.md) індексує чинні рішення.

#### Найближчий результат

DEV-01: Python 3.13 x64, Node 24 LTS; мінімальні pinned FastAPI/DuckDB та React/TS/Vite, exact DuckDB writer→Parquet→reader roundtrip, license notices, локальний smoke на Windows, без market network calls. У Work ці wheels не вдалося отримати, shell DNS до PyPI недоступний. Це стартова qualification задача. Якщо exact roundtrip fail — діагностика compatibility/ADR fallback перед залежними DEV-02…05; no silent downgrade. Git не ініціалізований у Work. DEV-01 готує ignore й curated local base/branch; доступ до remote чи merge не надано.

DEV-02→03→04→05→07→08: reviewed golden sample → managed source → immutable commit → exact bars API → UI. M1 acceptance допускає одну functional panel та empty counterpart, fixtures доводять isolation/pairs. Після M1 E1, manual zone/interval, compact price bins, journal/export та restore. Default A Spot raw + Perp raw; agg source профіль окремий. A не використовує live; B-S research/actual live release має окремі gates. DEV-11 optional, не dependency будь-якого першого релізу.

#### Контроль релізів

A: A01–A08, independent math/gaps/atomic failure tests, security, local performance, restore та PO E-Utility на offline research. B-S: права на конкретне використання і source/access, фактичні recovery, restart, 2h/endurance, rotation, revisions/freshness та PO validation. Майбутній cap $20/міс для infrastructure; A не потребує нових paid services. Work audit measured archive scan, six minute checks and reference arithmetic; product benchmarks and chart interaction ще не виміряні.

Runtime state у gitignored `data/`; documents, Raw evidence, imports і backups не переміщувати. Не stage research data або backup ZIP. Release evidence ведеться окремо по A/B; current audit receipt — `../../research/documents/00-Project/FINAL_PRE_DEVELOPMENT_AUDIT_ARTIFACTS.json`.
