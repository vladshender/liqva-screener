#### PIV-05 PR09A — Event Study kernel candidate · 03.12.2026

Base `origin/main=9d54bd4263df13213b284c62d403746726b412f5` після merged PR #26,
GitHub/fresh host fetch verified. Worktree `pr09a`, branch `feat/piv-05-pr09a-event-study-core`.
Code/tests/contracts source **`6c14fd142fecc12ce9af25ca79899226c77a8914`**; наступний commit
лише status/receipt/backlog. Final delivery HEAD/PR/одноразовий CI snapshot — у PR description.
Original app dirty `dev-01.png`, concurrent files/environments збережені.

Pure synchronous kernel повторно використовує `BarRecord`/`FeatureResult`/confirmed swings;
frozen protocol, completed-close availability/lag, actual-start horizons, fixed controls,
explicit overlap/censoring, exact source endpoints і Decimal100/HALF_EVEN scale12 returns/mean.
Input refs/protocol/algorithm/result identity, separate cohort/horizon denominators.
Executable `scripts/event_study_example.py`: synthetic, 8outcomes /7eligible /1missing_end,
byte-identical repeat. Це descriptive price change; scientific/trading utility не qualified.
[Контракт](../03-PRD/MARKET_ANALYTICS_AND_SDK.md), [validation](../04-Architecture/TESTING_AND_VALIDATION.md),
[backlog](../05-Roadmap-Backlog/DEVELOPMENT_BACKLOG.md), [checkpoint](../00-Project/CHECKPOINT.md).

#### Перевірки

Із `pr09a`, interpreter `../app/.venv/Scripts/python.exe -B` (env read-only):

- `-m pytest -q tests/unit/test_event_study.py tests/unit/test_features.py tests/unit/test_completed_bars.py tests/integration/test_sdk_features.py tests/integration/test_event_study_example.py` — **127PASS /10.38s**, з них32нові. Literal fixtures перед implementation, TF1/5/15m/lag, actual-start sampling, delay/range edges, null/zero/quality/gaps, overlap/ties, batch/prefix/future perturbation, precision/traps, limits та failed exhaustion.
- `-m ruff check backend scripts tests` і `-m ruff format --check backend scripts tests` — PASS,92files.
- `../pr08a/.venv/Scripts/python.exe -B -m mypy backend` — PASS,40modules; existing env має pinned tzdata2025.2. Initial app-env full mypy failed лише missing tzdata/unused-ignore у unchanged fx_calendar; env не змінювався.
- JSON example перевірено subprocess regression двічі, bounded15s/call. Initial example tuple time/ID order та source-price formatting assertion виправлені; initial cap fixture включав один exact scheduled slot, oracle уточнено. Final assertions вище PASS. Це fixture/example помилки, не приховані reruns CI.
- Curated staged diff та `scripts/repository_hygiene.py --check` — PASS:597tracked/717portable links, broken/manifest/ignore errors0. Full local runner/artifact downloads не запускалися. Required PR Windows full/Linux portable CI — після push; pending => checkpoint/handoff без polling/rerun.

#### Межі та handoff

8horizons /256total anchors /128pending labels /2048results /4096rows per tuple batch;
100000batches/observations/features, fail-closed. Caller owns input lifecycle; success лише
після exhaustion обох streams. Native unknown → censored/unavailable, без quality override.
PIV-04 **In Progress**: crypto math/types та FX reader accepted; native eligibility/FX bases/
Inspector/source-rights/resources/PIT/restore/engine gates OPEN. Pure synthetic crypto kernel
не чекає всіх FX slices; actual runs потребують відповідного data qualification.

**STOP independent focused R2 review** availability/outcome sampling/censoring/controls/
precision/stream bounds. Рекомендовано **6.1 Sol High / Standard**; unchanged accepted code
перевіряти за ризиком, escalation лише для конкретної unresolved contract/defect суперечності.
Self-tests/CI не independent PASS. PR09B persisted execution/history і PR10 UI — окремі launches;
merge/наступні задачі/PO datasets/downloads/config activation/backup/tasks/deployment не виконані.
