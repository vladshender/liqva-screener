#### PIV-04 PR08B2 — exact FX revision reader · 03.12.2026

Source code/tests/contract: `5d079d6fbf812217e7625e67678efeba2a58fec0`;
base `origin/main=232e3c56efdcd72f54ddc563116d989bcfba29fd` після merged PR #25.
Worktree `pr08b2`, branch `feat/piv-04-pr08b2-fx-reader`. Exact final delivery HEAD,
PR URL та один CI status snapshot — у PR description. **STOP independent focused R2
review**, без merge/наступних задач; self-tests не independent PASS.

Frozen FXDatasetRef прив'язує exact root/instrument/BI5 profile/scale/timebase/revision і
SHA256 точних manifest bytes, включно whitespace. Named pin/latest lookup відсутні;
crypto ABI незмінний. UTCµs half-open timestamp range + explicit include-diagnostics
для null-time rows, exact unsigned price/size bits/provenance/reasons/valid. Object order
origin+ID/source ordinal, не chronology; duplicates/equal/backward/quarantine preserved.
All selected B1 validation before yield, final ref/selected hashes before complete;
unselected Parquet pruned. Selected/returned counts+reason summary, unknown coverage/calendar
і latest-final-not-point-in-time. [Reader contract](../03-PRD/MARKET_ANALYTICS_AND_SDK.md#pr08b2--explicit-fx-revision-reader-v1),
[offline executable example](../../scripts/sdk_fx_example.py).

Reuse B1 owner/heavy/native/containment/verification; narrowly added read-only session:
existing roots/locks required, SQLite mode=ro, no schema/metadata/publication mutation.
Actual iterator/native/SQLite close precedes reservations release. One stream/session;
error/cancel failed, abandonment incomplete, exhausted integrity success complete.
OBS correlated lifecycle/duration/counts, bounded sanitized existing sinks, no per-row logs.
Selected caps256objects/256artifacts/128MiB, batch≤4096rows/4MiB including serialization
delimiters; DuckDB64MiB/one thread/no spill, не hard RSS guarantee. B1 caps unchanged.

##### Перевірки

Final **35 reader tests PASS14.27s** (`tmp/pr08b2-final.txt`): hand-packed EURUSD/USDJPY
hour/day exact oracle; batch1/2/3; range edges/empty/no-record source; quarantine/null-time
counts/reasons; frozen ref append/reopen; foreign/current/hash/profile/missing rejects;
schema/codec/semantic/hash corruption before first yield; changes after yield never complete;
read-only hashes/SQLite writes rejected; selected limits/projection/payload; sticky cancel;
delayed native close retains app heavy/offline owner/FX owner for early/exhausted/cancel paths.
Ruff check+format88files and mypy39modules PASS; example PASS (tiny two-row JSON stdout,
separate OBS stderr). `git diff --check` PASS. No full local runner.

Earlier broader affected suite **143PASS/2FAIL158.26s** (`tmp/pr08b2-targeted.txt`):
FX storage/crypto SDK/OBS regressions reused. New fstat test double lacked st_mode: corrected,
final35PASS above. Inherited crypto physical-hardlink fixture blocked by sandbox WinError5;
unchanged exact test outside sandbox **1PASS0.26s**. Initial exact-subnormal oracle used
rounded default Decimal context; replaced by independent full exact literal. Other initial
fixture mistakes (Store context manager and expected cancellation error priority) corrected;
product assertions/guards preserved. No unresolved observed failures.

Commands from pr08b2, existing pinned environments reused without modification:
`../pr08a/.venv/Scripts/python.exe -m pytest -q tests/integration/test_sdk_fx.py --basetemp=tmp/pr08b2-final --tb=short`;
broader: same pytest over test_sdk_fx.py/test_fx_store.py/test_sdk.py/tests/test_observability.py;
outside sandbox: `pytest -q tests/integration/test_sdk.py::test_selected_artifact_failure_no_fallback[hardlink]`;
`../app/.venv/Scripts/python.exe -m ruff check backend scripts tests`;
`ruff format --check backend scripts tests`; `../pr08a/.venv/Scripts/python.exe -m mypy backend`;
`../pr08a/.venv/Scripts/python.exe scripts/sdk_fx_example.py`.
Old app venv lacks tzdata; its initial mypy failure was environmental, pr08a pinned runtime passed.

##### GitHub CLI sandbox diagnosis (PO request)

Same `C:\Program Files\GitHub CLI\gh.exe`, version2.106.0 (25.11.2026), single where.exe hit.
Sandbox: gh auth status invalid/HTTP401; gh api user HTTP401; git ls-remote cannot obtain
Username (prompt script exit66). Outside sandbox: auth status valid keyring/account vladshender,
gh api user=vladshender; ls-remote main232e3c5 and git fetch PASS. GH_TOKEN/GITHUB_TOKEN/
GH_CONFIG_DIR absent in both; no secrets printed. USERPROFILE/APPDATA same; LOCALAPPDATA
sandbox package AC vs normal AppData\Local. Git credential.helper=manager in system Git config.
This localizes failure to sandbox credential access/context, not an expired account token;
the exact Windows credential-store internals were not instrumented. No re-authentication,
credential/global config/permission changes. First base synchronized through GitHub integration
using byte-identical verified Git merge object, then ordinary outside-sandbox fetch confirmed it.
Durable operational recommendation: authenticated remote Git/gh via narrow approved host
commands or connected GitHub integration, keeping credentials in normal Windows keyring.
For an in-sandbox fix, investigate the Codex sandbox credential bridge with these A/B results;
no claim that changing LOCALAPPDATA alone fixes it. Do not put plaintext tokens into repo/env.

PIV-04 **In Progress**. This is synthetic/local reader qualification only. Remaining FX bases/
quality/real-source/end-to-end capability checkpoint needs a separate launch; rights/channel/
cost/resources/full history/named FX pins/GC/backup/restore/engine gates OPEN. No FX bars,
HTTP/UI/downloader/engine/PO operations/config activation/backup/tasks/deploy. Original dirty
dev-01.png/concurrent worktrees/environments preserved. Next review recommendation:
**Sol6.1 High / Standard**, R2 identity/profile/exact facts/range/quarantine/selected integrity/lifetime.
