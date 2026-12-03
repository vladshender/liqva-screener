#### PIV-05 / PR09C — bounded Event Study jobs/API · 03.12.2026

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
