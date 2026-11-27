#### Documentation change report — 27.11.2026

Робота виконана за новим прямим pivot prompt. Це фактична reconciliation у app, не окремий proposal поруч зі старим PRD.

#### Перенесення та збереження

Original core Markdown/README/AGENTS byte-preserved перед першою зміною у `research/change_concept/review-20261127/pre-pivot-20261127.zip` (local companion); `pre-pivot-manifest.json` дає SHA256 original members. Старі current requirements superseded, useful math/atomic/security/runtime/test/UX contracts перенесено до new canonical files. Старий PRD/formulas/economics filenames лишилися redirects, без дубльованого active content. Dated authorizations і migration/07-Implementation evidence не видалено. Existing market data/originals/backups/frozen research не чіпались.

Full document inventory251tracked artifacts і hashes у baseline JSON. Current index links all canonical domains, history explicitly classified. Readiness та source evidence levels відділені від Implemented/Validated. Product scope A→B-S і старий DEV continuation прибрані з active control files.

#### Фактичні file actions

| Path | Action |
|---|---|
| `.gitignore` | UPDATED |
| `AGENTS.md` | UPDATED |
| `README.md` | UPDATED |
| `documents/00-Project/CHECKPOINT.md` | UPDATED |
| `documents/00-Project/PROJECT_STATUS.md` | UPDATED |
| `documents/00-Project/README.md` | UPDATED |
| `documents/00-Project/TASK_QUEUE.md` | UPDATED |
| `documents/02-Decisions/CURRENT_DECISION_REGISTER.md` | UPDATED |
| `documents/02-Decisions/OPEN_DECISIONS.md` | NEW |
| `documents/02-Decisions/README.md` | NEW |
| `documents/03-PRD/INDICATOR_SPECIFICATIONS_PROPOSED.md` | REDIRECT / SUPERSEDED |
| `documents/03-PRD/MARKET_ANALYTICS_AND_SDK.md` | NEW |
| `documents/03-PRD/MVP_ECONOMICS_AND_DATA_RIGHTS.md` | REDIRECT / SUPERSEDED |
| `documents/03-PRD/MVP_PRODUCT_DEFINITION_PROPOSED.md` | REDIRECT / SUPERSEDED |
| `documents/03-PRD/MVP_SCOPE.md` | UPDATED |
| `documents/03-PRD/PRD.md` | NEW |
| `documents/03-PRD/UX_UI_DESIGN.md` | UPDATED |
| `documents/04-Architecture/ADR.md` | UPDATED |
| `documents/04-Architecture/API_SPECIFICATION.md` | UPDATED |
| `documents/04-Architecture/BACKTESTING_AND_EXECUTION.md` | NEW |
| `documents/04-Architecture/DATA_MODEL.md` | UPDATED |
| `documents/04-Architecture/DATA_SOURCES.md` | NEW |
| `documents/04-Architecture/DEPLOYMENT_AND_OPERATIONS.md` | UPDATED |
| `documents/04-Architecture/SYSTEM_ARCHITECTURE.md` | UPDATED |
| `documents/04-Architecture/TESTING_AND_VALIDATION.md` | UPDATED |
| `documents/05-Roadmap-Backlog/DEVELOPMENT_BACKLOG.md` | UPDATED |
| `documents/08-Pivot-20261127/AUDIT.md` | NEW |
| `documents/08-Pivot-20261127/RESEARCH.md` | NEW |
| `documents/90-History/README.md` | NEW |
| `documents/CODEX_START_PROMPT.md` | UPDATED |
| `documents/DEVELOPMENT_HANDOFF.md` | UPDATED |
| `documents/README.md` | NEW |

`documents/08-Pivot-20261127/{verify_inputs.py,probe_sources.py,backtest_poc.py}` — isolated research source copies, не application modules. JSON receipts copied with hashes; engine environment і5.5MBinput CSV не копіюються в Git. Input source paths та SHA256 збережені. `research/change_concept/review-20261127` — resumable working evidence/checkpoint.

No commit/push/merge/Git ref changes; local HEADf0192f1 лишився. Git diff містить документацію, README, AGENTS та одну вузьку `.gitignore` documentation allowlist зміну (новіPRD/SDK/OD/index ; ZIP archives залишаються excluded).67other protected source/test/runtime/workflow files лишилися byte-identical; production lockfiles/dependencies/math не змінювалися. Новий engine тільки в isolated researchenv. Automated tasks/Windows permissions/actual database не модифіковані.

#### Verification / handoff

Фактичні checks: full input recomputation, bounded source probes, isolated native/oracle PoC і `pip check`; final integrity/link/scope/hash results у `final-consistency.json`. Не повторювався full product pipeline без source change. Prior UI-1CI/pytest evidence лишається historical baseline. Відсутні primarybenchmarkZIP/script/manifest та Forexbenchmark явно позначені. Source rights/fees/margin/full history capacity не проголошені closed.

Independent Final Audit наступний. Потім documentation PR у VSCode за окремою Gitauthorization, PIV-01 PR01 launch; roadmap має scoped AC/tests/DoD/risks/dependencies. Entire backtesting MVP не ready без downstream qualification. NewForex/R4results інтегруються локально у correspondingOD/contracts, без повтору всього audit.

Archive clarification: pre-pivot ZIP збережено у companion research/change_concept/review-20261127, у Git лишаються original-path/hash manifest і baseline f0192f1. No ZIP exception у .gitignore; canonical history guide визначає recovery. Original archive entries26 перевірені.

#### Final verification scope

Додатково створено `validate_package.py`, `final-consistency.json` та `index-hygiene-before-staging.json`. Research AGENTS оновлено під pivot; його original збережений у companion `research-agents.pre-pivot.md`. Current canonical files відформатовані з LF; вихідні26documents збережені без зміни bytes, а Git-blob hashes записані окремо з перевіркою CRLF/LF text equivalence.

Стандартний `scripts/repository_hygiene.py --check` повернув exit1: його portable-links rule вимагає, щоб нові target files уже були tracked у Git index. Тут вони навмисно untracked, оскільки Work не змінює index. Це **не PASS** і не фактично відсутні файли. Окремий prospective-package check перевіряє tracked∪new paths, усі portable links, ті самі prohibited-path/high-confidence-secret rules без staging; його outcomes у final-consistency. Standard hygiene треба повторити після curated staging у documentation delivery, перед PR. Full product pipeline не повторювався.

#### Documentation delivery та інвентаризація — 27.11.2026

Окрема PO authorization дозволяє docs-гілку, curated staging/commit/push та PR у main; merge/deployment/product implementation не входять у scope. Старт: `f0192f110bccb271c60a41c789213d4e2344f6b2`, `feat/ui-01-penpot-m1`; remote main `dc518aab96575aa062bf4e341e2bc6f15a938bb7`, PR2 closed/merged. Стартовий HEAD є ancestor main, їхні дерева ідентичні. Поточна гілка `docs/product-pivot-delivery` створена зі стартового HEAD, без перемикання dirty tree на main. Збережено всі 22 tracked modifications + 24 untracked files; їхні before bytes/hashes та inherited diff — у ignored `app/tmp/docs-product-pivot-delivery-20261127/`.

Доставляються 46 перевірених шляхів: 22 змінені tracked + 24 нові, canonical contracts/PRD/Scope/SDK/roadmap/control docs, AGENTS/README, вузький чотиришляховий `.gitignore` Markdown allowlist, research PoC sources/receipts та archive recovery manifest. Evidence Python у `documents/08-Pivot-20261127` — byte-preserved research source copies, не runtime/tooling changes або нові dependencies. Цей розділ доповнює попередні snapshots; audit reports і historical receipts не перегенеровано.

##### Інвентаризація кандидатів

Перевірено імена/призначення документів, references та SHA256 усіх 48 Markdown files у documents; byte-identical Markdown groups=0. Ignored documents у documents відсутні. Вміст великих datasets/dependencies/environments не сканувався. Однозначних зайвих документаційних дублікатів для DELETE не знайдено: DELETE=0, DEFER=0. Superseded redirects і тимчасові evidence не видаляються лише заради чистого PR.

| Шлях | Призначення | Причина можливого видалення | Canonical replacement | Посилання / споживачі | Рішення | Обґрунтування |
|---|---|---|---|---|---|---|
| `documents/03-PRD/MVP_PRODUCT_DEFINITION_PROPOSED.md` | Legacy redirect | Superseded назва | `documents/03-PRD/PRD.md`, `MVP_SCOPE.md` | `REPOSITORY_MIGRATION_REPORT.md:59`, Git history | KEEP | Потрібний working target historical link; active content не дублює PRD |
| `documents/03-PRD/INDICATOR_SPECIFICATIONS_PROPOSED.md` | Legacy redirect | Старі formulas | `documents/03-PRD/MARKET_ANALYTICS_AND_SDK.md` | `REPOSITORY_MIGRATION_REPORT.md:61`, archive manifest | KEEP | Зберігає provenance та маршрут до current contract |
| `documents/03-PRD/MVP_ECONOMICS_AND_DATA_RIGHTS.md` | Legacy redirect | Старий hosting/economics scope | `DATA_SOURCES.md`, `DEPLOYMENT_AND_OPERATIONS.md` | `REPOSITORY_MIGRATION_REPORT.md:62` | KEEP | Historical link лишається коректним; нові права/бюджет мають canonical contracts |
| `documents/02-Decisions/2026-11-25_*.md`, `2026-11-26_*.md` | Dated authorizations | Старі stage boundaries | Current decision register / ADR | Decisions README, implementation history | KEEP | Scope history не є дозволом на майбутні actions, але потрібна для audit |
| `documents/08-Pivot-20261127/{backtest_poc.py,funding_investigation.py,verify_inputs.py,probe_sources.py,validate_package.py}` та JSON/Markdown receipts | Research evidence / reproduction sources | Нові untracked scripts можуть виглядати як temporary | Canonical execution/testing/source contracts | RESEARCH, FUNDING_INVESTIGATION, checkpoint/handoff | KEEP | Незалежна provenance і відтворюваність; validator не запускати як read-only check, старі outputs не переписувати |
| `documents/07-Implementation/**`, `ARCHIVE_TRACEABILITY.md`, `REPOSITORY_MIGRATION_REPORT.md` | Historical receipts/licenses/recovery | Старий продукт/stages | Current index / contracts | Notices, historical PRs, original hashes | KEEP | Не паралельні active requirements; evidence не втрачається |
| `documents/90-History/{README.md,pre-pivot-manifest.json}` | Portable archive recovery | Superseded originals | Current documentation index | Index/history links, baseline f0192f1 | KEEP | Exact bytes recoverable через Git/companion ZIP; manifest не замінюється новим snapshot |
| `app/tmp/f01-remediation-20261127/` | Remediation originals/diff/checks | Temporary ignored output | Current execution/validation/PIV-10 AC | PO focused review; provenance нижче | EXCLUDE FROM PR | Повністю зберегти на місці; ignore exclusion не означає DELETE |
| Інші наявні `app/tmp/` outputs: `github-ci*`, `m1-remediation-20261126`, `ui-1*`, dispatch/check JSON | Historical local diagnostics | Старі проміжні outputs | Relevant 07-Implementation receipts | CI/harness/debug history | EXCLUDE FROM PR | Не доведено, що recovery/debug data зайві; видалення не потрібне для delivery |
| `app/tmp/docs-product-pivot-delivery-20261127/` | Новий delivery snapshot/checks/PR body | Temporary outputs цього delivery | Цей розділ + PR/CI | Curated staging/self-review | EXCLUDE FROM PR | Власний output directory; без Git/build dependency |
| `../research/operations/pivot-final-audit-20261127/`, `../research/change_concept/` з inputs/benchmark/archive/engine-env | Independent audit, primary inputs, ZIP/benchmark/PoC environment | Companion поза app Git | У Git лише contracts + existing selected evidence + hashes | Audit/research/restore provenance | EXCLUDE FROM PR | Зберегти без переміщень/видалень; весь research не stage |

##### Зовнішні evidence та readiness

| Evidence path | SHA256 | Verdict / scope |
|---|---|---|
| `D:/projects/liqva screener/research/operations/pivot-final-audit-20261127/FINAL_AUDIT.md` | `9af06ff2b0373753c3e551487c22908ecb6c75a33665329469f96b5233e4ecf2` | Independent Final Audit: PIV-01 PR01 readiness PASS; original downstream F-01 NEEDS FIX збережений як історичний finding. Full engine/MVP NOT QUALIFIED |
| `app/tmp/f01-remediation-20261127/remediation.diff` | `8a8d96db76bb4d93a8c8a91029e84cb96029c821e192fa2f6f63ea693b9520b8` | Docs-only F-01 patch у чотирьох canonical files; causal exit/failure/valuation requirements |
| `app/tmp/f01-remediation-20261127/final-integrity.json` | `4e46ffb36803224c829aeff9e19d738e0a75e612a1bcef5680f30e9fd29405d9` | Remediation integrity PASS: інші343files незмінні; HEAD/branch/index/status unchanged на той момент; не current delivery snapshot і не production FX test |
| `C:/Users/shend/.codex/attachments/3b03c4e0-8549-4574-a2be-8041ab82c579/Вставлений текст.txt` | `d956df035797888b9f4804a56378563bbd1f10778bf419dc73fbc51f0fe48e5a` | PO delivery prompt передає Tech Lead focused review PASS: F-01 закрито на рівні документації. Окремого reviewer report у цьому запиті не надано; attribution не підміняється власним independent review |

Calendar/DST/version/buffer/latency, strict-after future Bid/Ask fill та policy breach за missing/stale quote узгоджені у execution/validation/PIV-10 AC. Future suffix не змінює виконаний exit; valuation не fill. Actual production FX tests залишаються future qualification. PIV-01 PR01 readiness PASS не є launch: після documentation delivery потрібна окрема пряма PO команда лише на цей slice. Engine/funding/ledger/margin, historical FX/aux/spec/data/channel/rights, resource/disk/capacity та restore gates OD-01…11 залишаються відкритими. Full local product pipeline не повторювався; product code/tests/tooling/dependencies/workflows/дані не змінюються, `.gitignore` має лише успадковану narrow documentation exception.

##### Фактичні delivery checks

| Перевірка / команда | Результат | Evidence |
|---|---|---|
| `git ls-remote --heads origin`; GitHub PR2/branches | Remote main dc518aa; PR2 merged; старт f0192f1 ancestor main, tree diff empty | Initial snapshot + remote verification; PR2 metadata |
| `python -B tmp/docs-product-pivot-delivery-20261127/check_prospective.py` | exit 0, PASS: 347 files, 244 local file links, broken/prohibited/large/high-confidence-secret/ignored-package=0; 10 ignore probes закриті | `app/tmp/docs-product-pivot-delivery-20261127/prospective-hygiene.json` |
| Curated stage через explicit 46-path manifest; `git diff --cached --check` | 22 modified +24 added, DELETE=0; whitespace check exit 0 | `curated-paths.txt`, exact staged diff/review у власному output directory |
| `python -B scripts/repository_hygiene.py --check` після staging | **exit 0, pass=true**; 347 tracked, 244 links, broken=0, manifest/ignore/history/prohibited/secret checks без violations | `standard-hygiene-first-staged.stdout.json`; після запису цього результату final staged recheck — `standard-hygiene-final.stdout.json` у власному output directory |
| Scope/integrity | 69 product source/test/tooling/dependency/workflow paths unchanged проти старту і remote main; inherited `.gitignore` unchanged; зовнішні audit/remediation hashes unchanged; execution/validation та PIV-10 F-01 slice unchanged від focused-reviewed стану | Prospective receipt + exact staged review |

`.gitattributes` уже задає `text=auto eol=lf`: Git index нормалізує CRLF→LF для тексту; existing working-tree bytes/первинні receipts не перезаписувалися. Snapshot JSON описують свої минулі стани, не актуальний index. Link validation перевіряє local file targets, не remote URLs або anchor semantics; secret scan використовує вузькі high-confidence repository patterns, без universal guarantee.

Full local product pipeline не запускався. Existing `checks.yml` має `on: [push, pull_request]` без path filters; CI не вимикається і не пропускається. Фактичний final commit SHA та завершені Windows full/Linux portable CI outcomes фіксуються в Documentation PR та його CI links; результати не екстраполюються на production FX/engine/MVP. STOP для review PR, без merge/deploy/PIV-01.
