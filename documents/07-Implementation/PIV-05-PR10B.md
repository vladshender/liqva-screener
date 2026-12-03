#### PIV-05 PR10B — setup / durable intent / job state

03.12.2026 · Candidate. **STOP independent focused R2 intent/idempotency/state review + PO visual acceptance.**
Base fetched `origin/main=ef8d91e1a074ced70bcd52099e84e5f2f1244e19` після merged PR #30.
Worktree `pr10b`, branch `feat/piv-05-pr10b-study-setup-jobs`.
Code/tests/screenshots `d2d78b535d1ab36a40255659b6b7236124feea32`; final delivery HEAD/PR/CI — у PR metadata.
Recommendation за launch: **6.1 Sol High / Standard**, R2 intent/state; R1 presentation.

##### Поставка та межі

Strict request/preflight/job/start/status/cancel client reuse session/CSRF/AbortSignal.
Native snapshots bounded5/page або explicit existing pin resolution; frozen revision/hash без follow-latest.
UTC end-exclusive/alignment/4096TF slots, swing1…128, sorted unique horizons≤8/controls≤256,
delay≤TF; minutes→μs BigInt, без float authority. Native quality unknown залишається unavailable.
Fresh preflight прив'язаний до canonical body, invalidated/aborted при changes; late success не authorizes Start.

Versioned sessionStorage intent≤16KiB містить validated frozen body/key до POST та actual job_id після відповіді.
Synchronous controller gate блокує concurrent starts; storage failure блокує POST. Uncertain response/reload
зберігає body/key, лише explicit retry. Немає mount POST. Новий key лише explicit action після known terminal.
Known job/deep link→single-inflight GET, active polling2s після completion; terminal/unmount/session loss stop.
404/410 stop automatic reconnect, manual read доступний; temporary reads не перетворюють active state на failed.
Cancel не optimistic; committing/result authoritative. New start прибирає попередній selected result.
Succeeded відкриває returned run_id/refresh history. Data/Inspector/import owner залишились у чинному App.
Result polish: validated symbol/market і readable seconds поруч із exact horizon μs.

Backend/routes/kernel/jobs/OS containment/backup/dependencies не змінені. Positive browser path —
**test-only actual-wire HTTP mocks**; metadata та saved result reuse captured fixtures PR10A.
Це state acceptance, не real-source qualification чи reproduction/input equivalence proof.
Backend integration окремо перевіряє реальний secured job, worker, restart та same-key replay.

##### Actual checks

Commands з `pr10b`, npm із `frontend`; existing pinned tools/browser cache reused, disposable owner/inbox roots.

| Check | Result |
|---|---|
| `npm test -- src/api/studyJobs.test.ts src/api/research.test.ts src/app/navigation.test.ts` | **65 PASS**, final source: exact conversion/bounds, malformed states/ID, preflight identity, corrupt/storage failure, body/key replay |
| `PYTHONPATH=backend;. python -m pytest -q tests/integration/test_study_ui_intent.py` | **1 PASS**: accepted response lost to caller, real child succeeds, restart+same key/body returns same backend job; one history record, no new worker |
| `python tmp/browser_acceptance.py study-jobs.spec.ts` | final **3 PASS**: native unknown→zero POST; setup/preflight→double click/uncertain/reload/same key→GET/cancel_requested/committing/success; explicit new key; late preflight; storage/corruption; deep link/interrupted/missing/session |
| Earlier combined `study-jobs.spec.ts research.spec.ts lab.spec.ts` | **12 unchanged Research/Data/Inspector PASS**; new journey initially waited on intentionally disabled preflight after terminal reset; corrected test to choose input explicitly. Final3 PASS above; assertions preserved |
| `npm run build` | TypeScript/Vite **PASS**, nonblocking bundle advisory ~524kB |
| `python -m ruff check tests/integration/test_study_ui_intent.py`; `ruff format --check` | **PASS** |
| `git diff --check` | **PASS** |

Ignored local browser harness reuses `provision`/`provision_chart`, owns loopback child, EOF shutdown+wait,
scratch cleanup. CI uses unchanged `scripts/smoke.py --browser` and checked-in specs. No duplicate full local runner.

##### Visual evidence та limitations

Paper package eventSetup/eventResults/state-research + responsive references reused, no new design edits.
Existing system-font fallback; native datetime picker localization може відрізнятись, значення трактуються UTC.
Actual browser: [setup1440](PR10B-evidence/setup-unknown-1440.png), [1280](PR10B-evidence/setup-unknown-1280.png),
[1024 stacked](PR10B-evidence/setup-unknown-1024.png), [active job](PR10B-evidence/job-active.png),
[saved result](PR10B-evidence/job-result.png). No page overflow golden widths; expandable advanced/frozen details.
Mock frames may combine unknown global readiness with an isolated qualified preflight, deliberately no public quality switch.
No decorative optimizer/random/CI/Compare/backtest controls, no production fixture registration.

##### CI / next action

One required Windows full + Linux portable PR run; status once after publication, pending→handoff without polling,
default artifacts/hashes/rerun. [Candidate CI](https://github.com/vladshender/liqva-screener/actions?query=branch%3Afeat%2Fpiv-05-pr10b-study-setup-jobs).
Focused independent R2 review recommendation **6.1 Sol High / Standard**; visual **6.1 Terra High** as needed.
Self-tests/CI не independent PASS. Без merge/наступного етапу/PO data/downloads/config/backups/deploy.
PIV-04/PIV-05 In Progress; quality/source/FX/PIT/rights/resources/engine gates OPEN.
