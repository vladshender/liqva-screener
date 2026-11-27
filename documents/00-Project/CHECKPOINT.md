#### UI-1 завершено — independent PASS, merge authorized

27.11.2026 · PO передав **focused independent re-review PASS**: F1/F2 закриті на code `53d3d49e3ecf0f62857ce7fca366da27d945bbcf`, перевірений HEAD `17e58e5219b5a040c52b5381798b22f907c2e6dd`. Перед doc-only завершенням підтверджено local/remote HEAD, clean tree і відсутність нових продуктових змін; [PR CI45954048364](https://github.com/vladshender/liqva-screener/actions/runs/45954048364) SUCCESS Windows full + Linux portable. [Наявний UI-1 receipt](../07-Implementation/UI-1.md) зберігає findings/checks як історію. PO дозволив лише документаційний commit/push і **merge commit [PR2](https://github.com/vladshender/liqva-screener/pull/2)** з expected head SHA; фактичний merged status/SHA перевіряється у PR та remote main. Full local pipeline для документації не повторюється.

UI-1 acceptance не закриває full-day performance/reconciliation, restore, PO utility чи A/B release gates. Після merge та remote verification — **STOP**. Старий локальний main `c891f479bdbe71bd9e75aca3e3802852b6f24f7c` зберегти; без force push/history rewrite, deployment/public visibility або DEV-06/09+ та інших features. Нижчі записи — історія.

#### Історія UI-1 focused remediation — NEEDS FIX, re-review pending

27.11.2026 · Independent review **NEEDS FIX** за PO: F1 actual `process_interrupted` recovery; F2 duplicate retry / idempotency. Fix **`53d3d49e3ecf0f62857ce7fca366da27d945bbcf`** у `feat/ui-01-penpot-m1` / [PR2](https://github.com/vladshender/liqva-screener/pull/2), baseline `03e269c`. Synchronous guard + pending disabled; новий key один раз на terminal job, transport replay зберігає key/job. [Receipt](../07-Implementation/UI-1.md), [focused checks](../07-Implementation/ui-1/import-recovery/checks.json), [actual backend proof](../07-Implementation/ui-1/import-recovery/regression.json):20 Vitest/7 built-app Playwright/build/strict typecheck PASS. [Actual PR CI45954048364](https://github.com/vladshender/liqva-screener/actions/runs/45954048364) **SUCCESS Windows full + Linux portable** на53d3d49. Final doc-only update `[skip ci]`: `git log -1 --grep='record import recovery'`; executable source/workflow/locks незмінні. Старі CI нижче історичні.

Independent verdict самостійно не змінюється. Дизайн/backend/API/dependencies/formulas/fixtures не змінені. Наступна дія — **focused independent re-review, STOP**; без force push, merge/deployment або DEV-06/09.

#### UI-1 — PR ready, CI PASS, STOP для review

27.11.2026 · [Issue1](https://github.com/vladshender/liqva-screener/issues/1), branch `feat/ui-01-penpot-m1`, implementation **`146bf386255a81a567d842f24b09d58f90510d0d`** від `origin/main5800c61`; [PR2](https://github.com/vladshender/liqva-screener/pull/2) OPEN, не merged. [Actual PR CI45903076706](https://github.com/vladshender/liqva-screener/actions/runs/45903076706) **SUCCESS Windows+Linux**. [Єдиний UI-1 receipt](../07-Implementation/UI-1.md), [final local checks](../07-Implementation/ui-1/checks.json):69 pytest/20 Vitest/6 actual-loopback Playwright, pip/Ruff/format/mypy/tsc/build PASS; strict/noUnused PASS. Built app1440/1280/1024 DPR1/2, exact keyboard/copy, query identity/reload, states/gaps/precision перевірено; screenshots і manual/open межі у receipt.

Curated commit/push/PR і self-review завершені; final doc-only evidence update `[skip ci]` знаходиться через `git log -1 --grep='record UI-1'`, code/workflow/locks відповідають перевіреному146bf38. Backend/API/security/fixtures та локальний main/інші refs/history збережені. **STOP для independent UI/code review**. Merge/public/deployment, DEV-06/09+, full-day performance/full restore/PO utility та A/B release gates не закриті. Нижчі checkpoints/receipts — історія.

#### Private GitHub setup — CI PASS, STOP

26.11.2026 · Private GitHub setup завершено: [vladshender/liqva-screener](https://github.com/vladshender/liqva-screener), visibility PRIVATE, origin `https://github.com/vladshender/liqva-screener.git`, default remote branch `main`. Code HEAD **`d9039116ef2c74a06a58ebd8a995880ff4c08721`**, [actual CI SUCCESS Windows+Linux](https://github.com/vladshender/liqva-screener/actions/runs/45865672038): Windows69pytest/18Vitest/4Playwright/actual startup+cleanup; Linux portable69pytest/18Vitest; lint/format/type/build PASS. Фінальний doc-only HEAD: `git log -1 --grep='record private GitHub'`; commit `[skip ci]` не змінює перевірений executable source/workflow/locks. Локальна гілка `chore/github-setup`; локальний main збережений наc891f479bdbe71bd9e75aca3e3802852b6f24f7c, інші refs/history збережені.

Accepted3fcf592 focused independent re-review16 PASS за повідомленням PO. Під час CI виправлені platform guards, cancellation commit-before-interrupt та harness shutdown/UTF-8/gesture ordering; [setup receipt](../07-Implementation/GITHUB-SETUP.md), обидва історичні installer logs перевірені: credentials не знайдено, history не переписано. Ручний PO smoke **відкладений**, performance/full restore/utility/release gates відкриті; це не завершений реліз Historical Trade Lab. Наступний етап **Penpot за окремим launch**, після setup **STOP**. DEV-06/09+, redesign/deployment не починати.

#### M1 review remediation — PASS local, STOP для re-review

26.11.2026 · Локальний issue M1-TR-REMEDIATION, branch `fix/m1-review-remediation`; baseline `087b067`, implementation **`228f198816387c06a1c3b7875f747c6e03142ca0`**. Прямо авторизовані F1–F8 виправлені; [єдиний remediation receipt](../07-Implementation/M1-REVIEW-REMEDIATION.md), [checks](../07-Implementation/m1-remediation/checks.json), [export/source match](../07-Implementation/m1-remediation/source-match.json), [Git hygiene](../07-Implementation/m1-remediation/git-hygiene.json). Control/evidence commit: `git log -1 --grep='record M1 remediation'`.

Фінальний Windows full `../venv/Scripts/python.exe scripts/check.py --receipt ../checks.json` у isolated `app/tmp/m1-remediation-20261126/source`: **69 pytest /18 Vitest /4 actual-loopback Playwright**, pip/Ruff/format/mypy/tsc/Vite PASS. Власні runtime/TEMP/cache/output; sibling research відсутній; код відповідає implementation commit. В app виконано focused16 regressions, Vitest18, lint/type/build; той самий full pipeline не дублювався. Curated staging і self-review; remotes/PR/push/merge відсутні.

Межі: CVD typed422 поза signedDECIMAL(38,8), recovery лише new-store reimport без старих IDs/history; RSS/performance/full restore/PO utility/release gates відкриті. Старі receipts — історія. Наступна дія **focused independent re-review F1–F8, STOP**; DEV-06/09+ і UI redesign не починати.

#### Контрольна точка — Repository / Research Workspace Separation, 26.11.2026

Branch `chore/workspace-separation`, before HEAD `6bad9aab6ed91a2b1b42baf6cafe90fb6f10120f`; migration commit **`de1a8cf` (`de1a8cfe75e4bd7f285b898c06686aaae2fd1e79`)**. Product Git та актуальні контракти в `app`, frozen archive/Work у sibling `research`. [Report](../REPOSITORY_MIGRATION_REPORT.md), [checks](../07-Implementation/repository-migration/checks.json), [integrity](../07-Implementation/repository-migration/primary-integrity.json), [backup](../07-Implementation/repository-migration/backup.json), [configuration probes](../07-Implementation/repository-migration/config-and-permissions.json).

53 pytest /16 Vitest /4 Playwright, Ruff/mypy/build та TypeScript strict/noUnused PASS у новому app environment; той самий full pipeline PASS у standalone source export без research. Full backup13553 files/2958528880 bytes, Git bundle restore14 refs, relocation verification і 9798 research hashes PASS. [Git hygiene PASS](../07-Implementation/repository-migration/git-hygiene.json):188 portable links,9 optional archive links,16 ignore probes. Original backend/frontend source, golden fixtures/locks та SQLite logical state збережені. Imports/backups не видалялись, global config/Windows permissions не змінювались. Вердикт **PASS local**, повні докази у report.

**STOP для незалежного Technical Review та окремого UI Design у Penpot.** У VS Code відкрити folder `D:\projects\liqva screener\app`, Work — `D:\projects\liqva screener\research`, почати нові session і перевірити actual CWD/permissions. DEV-06/09 чи нові product features не починати. Remote/push/merge відсутні.

#### Попередня контрольна точка — DEV-08 PASS local, STOP для Technical Review, 26.11.2026

`feat/dev-08-historical-lab`, implementation commit `2152fc5` (`2152fc5956be5085d78ff0b65843e60158787f09`), parent DEV-07 `6d50d96`. [Консолідований звіт](../07-Implementation/DEV-04-08-CONSOLIDATED.md), [receipt](../07-Implementation/DEV-08.md), [53 pytest / 16 Vitest / 4 Playwright та full checks](../07-Implementation/dev-08-checks.json), [OpenAPI](../07-Implementation/dev-08-openapi.json), [pair JSON](../07-Implementation/dev-08-pairs.json), [chart smoke](../07-Implementation/dev-08/chart-smoke.json), [working UI](../07-Implementation/dev-08/paired-lab.png). Data→actual import→immutable series→exact API→functional Lab, independent markets і paired union mask/CVD PASS. Локальні commits/self-review; remote/PR/merge відсутні. Documents/imports/backups/.codex не переміщувались і не видалялись. Фінальний дизайн Penpot не виконувався.

**Наступна дія — незалежний Technical Review. Зупинено після DEV-08 за PO.** DEV-06/09/10/12/13, full-day performance, restore, PO utility та A/B release gates відкриті; автоматично наступну задачу чи реорганізацію не починати. Локальний запуск: [README](../../README.md). Попередні receipts — історія.

#### Попередня контрольна точка — DEV-07 PASS local, 26.11.2026

`feat/dev-07-versioned-api`, parent `281fbce`; SHA: `git log --grep='complete DEV-07'`. [Receipt](../07-Implementation/DEV-07.md), [48 pytest та full checks](../07-Implementation/dev-07-checks.json), [OpenAPI](../07-Implementation/dev-07-openapi.json), [sample JSON](../07-Implementation/dev-07-sample-bars.json). Secured versioned M1 API, bounded pinned bars/cursors, native interrupt lifecycle PASS. Локальний self-review; remote/PR/merge відсутні. Наступна DEV-08: functional UX/UI, pairs backend + chart checks. Після DEV-08 STOP для незалежного Technical Review. E1/config/journal/live/release gates залишаються поза цим slice.

#### Попередня контрольна точка — DEV-05 PASS local, 26.11.2026

`feat/dev-05-exact-bars`, commit `098048a`, parent DEV-04 `bef01eb`. [Receipt](../07-Implementation/DEV-05.md), [42 pytest і full checks](../07-Implementation/dev-05-checks.json), [exact fields](../07-Implementation/dev-05-bars.json). Immutable 1m/5m/15m exact bars, qualification/Perp exclusion, segmented CVD і pinned prefix/pagination PASS. Self-review виконано, remote/PR/merge відсутні. Full-day reference/performance, restore та release gates відкриті. Наступна дія DEV-07 → DEV-08, потім STOP для незалежного Technical Review.

#### Контрольна точка — DEV-04 PASS local, 26.11.2026

`feat/dev-04-atomic-storage`, commit `bef01eb`, parent `7ab0a97`. [Receipt](../07-Implementation/DEV-04.md), [checks](../07-Implementation/dev-04-checks.json), [artifact hashes](../07-Implementation/dev-04-artifacts.json). Atomic immutable snapshot/job, bounded dedup, cross-date conflicts, disk/cancel/restart PASS. 38 pytest + Ruff/mypy + frontend build/Vitest/browser smoke PASS. Локальний self-review; remote/PR/merge відсутні. Originals/documents/imports/backups/.codex не переміщувались. Обмеження: full-day performance, retention/restore і release gates відкриті. Наступна задача DEV-05 → DEV-07 → DEV-08; після DEV-08 зупинка для незалежного Technical Review.

#### Контрольна точка — Repository Structure & Git Hygiene Review

`chore/repository-hygiene`, parent DEV-03 `b2492d2`. [Review](../07-Implementation/REPOSITORY_STRUCTURE_AND_GIT_HYGIENE.md), [Git audit](../07-Implementation/repository-hygiene.json), [structure regression](../07-Implementation/repository-structure-checks.json). Package/test layout узгоджено, paths/manifests/locks перевірені, primary research/runtime/secrets поза index/history. Два зайві DEV-01 installer logs прибрані з index зі збереженням локальних файлів і історії. DEV-01–03 не перевиконувались. Наступна ready — DEV-04; продуктових змін DEV-04 ще немає. Review commit: `07aab41` (07aab41b2d5f1e8adeae13dfa15b21d146170681); checkpoint фіксація окремим commit. Git hygiene PASS: 16 ignore probes, 40 portable links, manifests/locks, index/history.

#### Попередня контрольна точка — DEV-03 PASS, 25.11.2026

`feat/dev-03-managed-parser`, parent `36e3bb3`; [receipt](../07-Implementation/DEV-03.md). Catalogue і bounded parser, qualification spans, safety guards; real32×2 parser без import. Spot archive boolean mismatch узгоджено DATA_MODEL/ADR. Наступна ready DEV-04. SHA через `git log --grep=DEV-03`.

#### Попередня контрольна точка — DEV-02

DEV-02: `feat/dev-02-canonical-golden`, parent `e4f730d`, [receipt](../07-Implementation/DEV-02.md). Canonical exact types і hashed independent fixtures; 18 pytest PASS, strict mypy PASS. Наступна ready DEV-03. Implementation SHA через `git log --grep=DEV-02`. Gates M1/API/release ще відкриті.

#### Попередня контрольна точка — DEV-01

DEV-01 завершено локально на `feat/dev-01-foundation`; curated base `c891f47`, implementation commit у `git log --grep=DEV-01`. [Виміряний receipt](../07-Implementation/DEV-01.md), [fresh checks](../07-Implementation/dev-01-fresh-checks.json), [versions](../07-Implementation/versions.json). Exact DuckDB roundtrip PASS; Python 3.13 x64/Node24, locks/notices, health/build/browser smoke PASS. Remote/PR/merge відсутні. Наступна ready — DEV-02; прямий PO запит авторизує послідовний M1 slice після gates. Попередній audit нижче — історія.

#### Попередня контрольна точка — незалежний аудит

**READY WITH LIMITATIONS для початку DEV-01.** Audit → evidence → remediation → re-validation виконано в Work. Аудит (локальне джерело поза Git: `../../../research/documents/00-Project/FINAL_PRE_DEVELOPMENT_AUDIT.md`), receipt (локальне джерело поза Git: `../../../research/documents/00-Project/FINAL_PRE_DEVELOPMENT_AUDIT_ARTIFACTS.json`), [чинна черга](TASK_QUEUE.md), [handoff](../DEVELOPMENT_HANDOFF.md).

Перший крок у VS Code — [CODEX_START_PROMPT](../CODEX_START_PROMPT.md). Branch/commit відсутні; Work не ініціалізував git. Почати DEV-01: curated Git, Windows Python3.13 x64/Node24 LTS, pinned dependencies, exact DuckDB Parquet DECIMAL й int64 roundtrip, minimal health/UI build і licence notices. Локальний pypi.org DNS failure залишає roundtrip open до фактичного bootstrap. Невдача блокує залежні issues, дозволений compatible fallback через ADR amendment.

Package fixes: qualified coverage, cross-date disk-backed dedup, shared heavy slot, consistent SQLite job/pointer commit, exact data/API/causality, pair-specific masks, bounded HTML price table й gated optional Canvas, незалежні A/B tasks 17–19. Рішення PO щодо маски та local/no paid/future $20 збережено.

Наступний slice після DEV-01 PASS: DEV-02→03→04→05→07→08. A release gates і B-S rights/perf/evidence відкриті. Немає продуктового коду/мережевого capture/фонових задач у Work.
