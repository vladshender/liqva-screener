#### PIV-05 / PR09C — bounded Event Study jobs/API · 03.12.2026

##### F-01 — same-PR remediation candidate · 03.12.2026

**PR #29 overall NEEDS FIX до independent focused delta closure.** Reviewed `a20b4b4`,
independent finding/probe: `research/operations/piv-05-pr09c-review-20261203/REVIEW_AND_FIX.md`.
Initial CI47100775169 SUCCESS reported у цьому review; це не closure F-01.
Та сама branch/worktree; remediation source `45a73625a18b134f40368e3f0ae8d2943061ff35`.
Final review/CI HEAD — у PR; наступний commit змінює лише цей receipt.

Delta: inherited `research-worker.lock` handle/flock існує до spawn і атомарно переходить
actual child. App/headless ownership перевіряє lease **до** Store/SQLite reconciliation:
live worker→`worker_recovery_busy`; legacy active без proof→`worker_recovery_unproven`,
без ledger mutations/adoption/rerun. Empty/unknown marker теж блокує. Windows unnamed Job
Object/KILL_ON_JOB_CLOSE + exact parent process handle; Linux PDEATHSIG/SIGKILL + inherited
parent-only pipe закривають parent-already-dead race. Kernel records/GIL не потрібні для
detection. Early registration gap утримує lease, тому admission залишається blocked.
Pinned CPython Windows venv redirector утримував би job handles; direct interpreter handoff
зберігає venv і робить Popen PID actual worker PID. PID lookup/kill не використовується.
Parent reap/cleanup/shared heavy, atomic history+job commit, secured input/preflight,
backup schema та accepted math не послаблені. Pre-F01 completed source closure підтриманий.

RED на reviewed code: **2 FAIL**, live kernel і early-registration parent death допускали
новий owner одночасно з actual живим worker; усі test processes прибрано через exact handles.
GREEN native Windows: `python -m pytest tests/integration/test_study_parent_death.py tests/integration/test_study_jobs.py -q`
— **38 PASS** (9 F-01 +29 existing): parent kill/os._exit у live native GIL-held kernel і
до registration, immediate app/headless admission, exact OS termination, no orphan output,
legacy/uncertain recovery, spawn handoff failure cleanup і old completed history compatibility.
Barrier sockets/Events, isolated roots; cleanup тільки test-created processes через OS handles/pidfd.
Relevant edge regression — **20 PASS**:
`pytest test_sdk.py::{test_actual_close_holds_shared_heavy_and_os_owner,test_offline_owner_held_until_actual_close}, test_historical_sync.py::test_actual_app_owner_blocks_headless_and_two_headless, test_scoped_backup.py::{test_busy_actual_owner_and_v2_and_repository,test_application_excludes_market_without_opening_it_and_restores,test_pair_databases_wal_and_explicit_owner_rebind,test_schema_completeness_scope_and_destination_admission}, test_storage.py::test_actual_process_exit -q`
(усі paths під `tests/integration`; braces тут скорочують перелік node IDs).
Ruff/format, mypy native Windows та `mypy --platform linux backend` (47 modules) — PASS.
Linux runtime locally не виконано: WSL list→E_ACCESSDENIED; Linux paths мають ті самі
mandatory regressions без platform skip у required CI. Стару unchanged math suite не дублювали.

OS contracts: [Windows Job Objects](https://learn.microsoft.com/en-us/windows/win32/procthread/job-objects),
[Linux PDEATHSIG race/thread semantics](https://man7.org/linux/man-pages/man2/PR_SET_PDEATHSIG.2const.html),
[CPython multiprocessing Windows venv handoff](https://github.com/python/cpython/blob/3.13/Lib/multiprocessing/popen_spawn_win32.py).
Один новий Windows/Linux PR CI; status один раз, pending→handoff без polling/artifacts.
Actual PR comments прочитано: одна F-01-equivalent P2 suggestion, closure не виставлялась.
**STOP independent focused re-review**, 6.1 Sol High / Standard: containment/lease handoff,
actual exit before admission, legacy recovery та preserved cancel/commit/idempotency.
Без merge/PR10/PO data/downloads/config/backup/deployment. Native quality gates незмінні.

##### Initial implementation receipt — historical

Branch `feat/piv-05-pr09c-study-jobs-api`, clean worktree `pr09c`, base fresh
`origin/main=e63a253571a7220ada463205ef3cb82df6d79c1c` після merged PR #28.
Implementation source `98618007e68408eb0812bc39e6162645e4ef68f5`;
final review/CI HEAD — у PR (наступний commit змінює лише цей receipt).
**STOP independent focused R2 review; без merge/PR10.** Рекомендація reviewer:
6.1 Sol High / Standard, ownership/lifecycle/idempotency/security/publication/A compatibility.
Один implementation agent, без delegation; accepted PR09A kernel math не змінено.

Реалізовано strict request/service/API: availability/preflight, idempotent single-flight
start/get/cancel, bounded history/show. Shared Store owner/heavy утримується без розриву
через preparation/native close, actual trusted child exit і parent publication/cleanup.
JSON/JSONL caps, cooperative cancel→grace→terminate/reap, deadline, recovery без rerun;
history row + job success/run link мають спільний SQLite commit. Source/lock/input hashes
та synthetic/native provenance збережені. Backup A включає actual initialized app schema
(також existing sync operation tables), restore interrupted states та history без market.
[Контракт](../04-Architecture/BACKTESTING_AND_EXECUTION.md#pr09c--bounded-built-in-study-jobs-v1--03122026),
[testing](../04-Architecture/TESTING_AND_VALIDATION.md),
[checkpoint](../00-Project/CHECKPOINT.md), [backlog](../05-Roadmap-Backlog/DEVELOPMENT_BACKLOG.md).

##### Перевірки і конкретні обмеження

Ізольований `pr09c/.venv`, exact `requirements.lock`; чужі environments не змінювались.
`python -m ruff check backend scripts tests`, `ruff format --check backend scripts tests`,
`mypy backend` (45 modules), `pip check` — PASS.

`python -m pytest tests/integration/test_study_jobs.py -q` — **29 PASS** на final code:
literal synthetic fixture через actual spawned kernel + secured TestClient; exact result/
restart/retry, concurrent/uncertain POST, body conflict, native unknown/stale refs без child,
real import/sync/analytics contention, SDK/history heavy contention, prepare/child/commit
cancel, delayed native close, noncooperative terminate/reap, crash/timeout/invalid output,
ledger I/O та cleanup failures, actual parent exits до/після atomic commit, full-app A restore,
cancelled lifespan initialization. Synchronization Events/barriers, fixture roots only.

Розширений relevant regression run під час реалізації:
`python -m pytest tests/integration/test_study_jobs.py tests/integration/test_study_history.py tests/integration/test_scoped_backup.py tests/integration/test_sync_operations.py tests/integration/test_api_lifecycle.py tests/integration/test_sdk.py -q`
— **190 PASS / 2 physical-symlink SKIP**, host context, до final lifecycle/progress delta;
цей delta покритий final29 tests і static checks.
Final `python -m pytest tests/integration/test_api_lifecycle.py tests/integration/test_sync_operations.py -q`
— **33 PASS**, після final lifespan/progress changes.
`python -m pytest tests/test_observability.py tests/test_server_logging.py -q` — **17 PASS**.
Initial sandbox regression:89PASS/1SKIP, потім Windows заборонив `os.link` у existing backup
test; host repeat пройшов цей hardlink case. Assertions/guards не послаблювались.
Initial reused app environment не мав tzdata; final isolated pinned environment mypy PASS.
Local self-tests не є independent R2 PASS чи hosted CI acceptance.

Native SDK приймає coverage unknown; production preflight чесно unavailable. Успішні
studies тут лише через test-injected tiny qualified reader, без HTTP override/demo dataset.
Native eligibility/quality/source/PIT/FX/rights/resources/engine gates OPEN; PIV-05 In Progress.
Не виконувались real-data runs, PO Store/downloads/config activation/backups/deploy/UI/GC.
Initial app dirty `documents/07-Implementation/dev-01.png` і concurrent worktrees збережені.

##### Delivery / resume

Один required PR Windows/Linux CI, один status query після публікації. Pending→handoff
без polling/artifact downloads. Resume: перевірити actual final-head CI/comments, далі
independent focused R2 review changed code + потрібні callers/contracts; без merge/PR10.
