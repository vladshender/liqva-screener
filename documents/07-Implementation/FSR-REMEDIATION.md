#### FSR remediation · 03.12.2026 · кандидат на independent review

**FSR-02 / FSR-01 OPEN, overall NEEDS FIX до незалежного closure.**
Base `origin/main=08e6ff28719c6cbc4426b90ffc86bb3e44174f05`; relevant delta від audited baseline відсутній.
Clean new worktree `fsr-remediation`, branch `fix/fsr-audit-remediation`; all existing worktrees/envs and inherited screenshot preserved.
Exact code/tests SHA `709b0d141506f7ad697febdd329cc3a8fe505663`; final documentation HEAD/PR/CI identity у PR metadata та research remediation checkpoint.
Launch recommendation6.1 Sol High/Standard; current Codex session used because runtime model switching unavailable, disclosed before implementation.

##### Зміни та RED → GREEN

- FSR-02/R2: stdlib-only lexical ancestor/directory lstat + reparse-bit checks before resolve/mkdir/open; regular-file/nlink/reparse checks for all rotation slots. Recheck before emit/rotation prevents later introduced links. Unsafe sink adds no SafeFile; bounded sanitized fallback and owner-bound handler cleanup retained.
- Physical Windows directory junction and parent junction:2 RED failures →2 GREEN; external sentinel/current/rotation bytes unchanged, no unsafe handler. No capability skip on Windows; junction removal only verified nonrecursive rmdir. Linux explicitly skips physical Windows cases, applicable guards remain tested.
- `../app/.venv/Scripts/python.exe -B -m pytest tests/test_observability.py tests/test_server_logging.py -q ...`:21 PASS. Added late-slot hardlink regression separately1 PASS. Existing ordinary append/rotation, hardlink/nonregular refusal, redaction/fallback/startup/shutdown covered. No broad local runner.
- FSR-01/R1: strict synthetic Spot→fixture-us / Perp→fixture-ms matrix; archive profiles unchanged. UTCµs values are preserved without conversion. Portable `researchPerp.fixture.json` is byte-for-byte accepted audit backend child/history capture from main08e6ff2; no research runtime/build dependency.
- `npm.cmd test -- src/api/research.test.ts`: RED3 failures/42pass (legal Perp refused, illegal Perp+us accepted); changed parser GREEN. `npm.cmd test -- src/api/research.test.ts src/api/studyJobs.test.ts`:68 PASS including exact/null/binding/unknown gates and coherent crossed-profile negatives.
- `npm.cmd run build`: PASS (existing bundle-size advisory). Owned Vite preview + Playwright `research.spec.ts --grep 'actual saved|saved result, exact copy'`:2 PASS, actual Perp market/SYNTHETIC/limits and Spot navigation/copy flow. Browser mocks are test-only; no job mutation; browser/server reaped.
- Ruff check backend/scripts/tests, format changed Python files, `git diff --check`:PASS. `mypy --python-executable ../app/.venv/Scripts/python.exe backend/liqva/observability.py`:PASS. Whole-backend local mypy **environment-limited**: borrowed environment lacks locked tzdata (`find_spec=None`), producing unchanged fx_calendar import-not-found/unused-ignore; no unrelated code/env edits. Required CI installs requirements.lock and must resolve this check before acceptance.
- Hygiene: `python -B scripts/repository_hygiene.py --check` after staging PASS (645 tracked paths; source709b0d1). Evidence copied under `fsr-remediation/`; original audit files unchanged. Initial test harness missing evidence parent/npm.ps1 execution-policy errors corrected via directory creation/npm.cmd, no global policy change.

##### Delivery gate та limits

One final required PR CI Windows full + Linux portable; one status read, pending→STOP without polling/artifact downloads/rerun. Independent focused review must inspect guard/parser delta + edge evidence; self-tests/CI do not close findings. Next recommendation6.1 Sol High/Standard, independent context.

No merge/deploy/Git cleanup/features/market downloads. API/schema/worker policy and native unknown/source/rights/PIT/FX/resources/engine gates unchanged; no pilot qualification.
