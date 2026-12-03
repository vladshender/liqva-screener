#### PIV-05 PR09B — completed-study history · 03.12.2026

Base `origin/main=b735369b871ad511eaa3b8afeebc6f91ccf44bdf` після merged PR #27,
verified fresh host fetch. Worktree `pr09b`, branch `feat/piv-05-pr09b-study-history`.
Code/tests/contracts source **`176a181dde420cd342f4f7eaac2f92a5cfaad1e6`**; наступний
commit — лише цей receipt/current status/backlog. Delivery HEAD/PR/одноразовий CI status
у PR description; required Windows full/Linux portable CI pending publication.
Original app dirty screenshot/concurrent worktrees/environments збережені.

Owned `StudyHistory(Store)` save/list/show/verify зберігає готовий `StudyResult`:
точний kernel payload, окремі run UUID/time/parent, immutable SQLite records та три
hash-bound files/run. Протокол/input refs/availability/numeric/kernel result_id не
підміняються artifact hash. Built-in synthetic provenance має actual application/kernel/
Python/platform, explicit retained source closure + requirements.lock (~78KiB), code/lock
hashes. Без Git/env/market copy; calendar/cost/engine not applicable, historical quality
не qualified. Existing observability отримує лише correlated sanitized persistence events.

Bounded stage/fsync/verify/rename → один SQLite schema+insert transaction → visible result.
Precommit orphan не history entry; crash orphan retained/counted, без GC. Cleanup тільки
власного успішно створеного stage, UUID collision не чіпає preexisting bytes. Limits:
output/manifest1MiB, snapshot512KiB,512directories/1536files,100records/page; admission
до artifact files. Backup A strict optional schema/trigger/path closure включає committed
outputs/manifests/sources; old stores/snapshots без studies supported. Restore після
приховування original owner/market читає exact results/lineage без market bytes.
[Контракт](../04-Architecture/BACKTESTING_AND_EXECUTION.md),
[validation](../04-Architecture/TESTING_AND_VALIDATION.md).

##### Перевірки

Із `pr09b`; reused pinned tools read-only, без нового env/install/full local runner:

- `../pr08a/.venv/Scripts/python.exe -m pytest -q tests/integration/test_study_history.py tests/integration/test_event_study_example.py tests/integration/test_scoped_backup.py tests/integration/test_dataset_pins.py::test_hard_links_refused` у host context — **103PASS/2physical-symlinkSKIP,40.89s**, перед фінальним collision fix. Actual subprocess demo twice → distinct records/same semantic+output; separate read CLI не викликає kernel. Actual process exits at staged/published/before_commit/committed, first-schema transaction rollback, parent/immutable records, missing/tampered bytes/versions/provenance, bounds, owner/heavy contention, physical hardlinks, A new-root restore та failed required-artifact copy preserving prior snapshot.
- Final collision/cleanup delta: `../pr08a/.venv/Scripts/python.exe -m pytest -q tests/integration/test_study_history.py -k 'uuid_collision or fail or actual_process_crash or schema_extension'` — **14PASS/38deselected,7.27s** на delivered code. До successful exclusive mkdir stage не cleanup target; existing target відхиляється до rename. Unchanged accepted persistence/backup checks вище не повторено ритуально.
- `../pr08a/.venv/Scripts/python.exe -m pytest -q tests/test_observability.py tests/test_server_logging.py tests/integration/test_storage.py` — **28PASS,20.12s**; existing Starlette/httpx deprecation warning. Pins/observability/storage sandbox run додатково72PASS/2physical-symlinkSKIP; два hardlink setup failures від sandbox WinError5 перевірені host command вище — PASS. Existing tests не послаблено.
- `../app/.venv/Scripts/ruff.exe check backend scripts tests`; `... ruff.exe format --check backend scripts tests` — PASS,94files. `../pr08a/.venv/Scripts/python.exe -m mypy backend` — PASS,41modules. `python -m ruff` у reused pr08a env не знаходить launcher; наявний exact-pinned app `ruff.exe` використано без env changes.
- `git diff --check` — PASS. Curated staged diff та `../pr08a/.venv/Scripts/python.exe scripts/repository_hygiene.py --check` — PASS:600tracked files/729portable links, broken/manifest/ignore errors0. Final status/backlog delta додає лише наявний receipt link; full pipeline не дублювався.

Initial new-test assertions брали control замість first event та неправильний backup status
key; assertions виправлено. Initial sandbox physical hardlink setup denied (WinError5),
host qualification відокремлена вище. Known failures не приховано автоматичним CI rerun.

##### Offline demo / окремий read process (PowerShell)

```powershell
$env:PYTHONPATH = (Resolve-Path backend).Path
$py = '..\pr08a\.venv\Scripts\python.exe'
& $py scripts/event_study_example.py --save-owner-root tmp/pr09b-proof-owner
& $py -m liqva.study_history list --owner-root tmp/pr09b-proof-owner --limit 25
& $py -m liqva.study_history show --owner-root tmp/pr09b-proof-owner --run-id <UUID>
& $py -m liqva.study_history verify --owner-root tmp/pr09b-proof-owner --run-id <UUID>
# New saved run with the same example result and an existing parent:
& $py scripts/event_study_example.py --save-owner-root tmp/pr09b-proof-owner --parent-run-id <UUID>
```

Demo запускає лише fixed synthetic fixture; CLI не імпортує arbitrary result JSON/Python.
Це persistence acceptance, не production/native execution, automatic rerun або evidence of edge.
Source/lock snapshot і hashes не означають bundled runnable environment/data.

##### STOP / наступна дія

**Independent focused R2 pending**: atomic persistence/recovery, actual owner/heavy,
provenance/output identity, strict A backup/restore/old compatibility. Рекомендовано
**6.1 Sol High / Standard**, без повторного аудиту accepted PR09A mathematics.
Self-tests/CI не independent PASS. Після push один required PR CI status query;
pending → handoff без polling/artifacts/rerun. Merge не виконувати.

PIV-05 **In Progress**. PR09A accepted/merged за launch; PR09B — цей candidate,
PR09C execution/jobs facade → PR10 Research/results/history UI — окремі launches
після acceptance. Parent owns publication/heavy до actual child exit; цей PR child/job/API/UI
не вводить. Native coverage/quality/source/rights/resources/PIT/FX/engine/production-volume/
power-loss gates OPEN. PO Store/downloads/config activation/actual PO backups/deploy не виконані.
