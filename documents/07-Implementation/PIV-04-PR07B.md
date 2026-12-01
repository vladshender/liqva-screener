#### PIV-04 PR07B — completed crypto bars, Delta та segmented CVD

01.12.2026 · **Candidate → required CI → STOP independent focused R2 review.** Без merge/наступної частини.

##### Base та scope

CWD `D:/projects/liqva screener/app`; clean start `1b54889` у `feat/piv-04-pr07a-pinned-reader`. Independent companion `research/operations/piv-04-pr07a-review-20261201/FINAL_REVIEW.md` прочитано: PASS на1b54889; PR #18 merged `e3086162b027d12102962618dcc15d3cbd581187`, actual GitHub/fetched origin/main verified. Нова `feat/piv-04-pr07b-exact-bars` від цього main; inherited modifications відсутні. Originals/refs збережені; reset/stash/history rewrite не виконувалися.

Code/tests/example **`0099013c367d6463926974f9992d37e03f0716a4`**. [Canonical ABI/quality/anchor/resource contract](../03-PRD/MARKET_ANALYTICS_AND_SDK.md), [pure kernel](../../backend/liqva/domain/completed_bars.py), [native adapter](../../backend/liqva/sdk_bars.py), [reader integration](../../backend/liqva/sdk.py). Existing exact_sum/exact_product/Bar/percent reused. Legacy eager day aggregation/resampling/CVD лишилися unchanged через incompatible materialization/default-anchor/BTC-mask semantics.

**Native unknown лишається unavailable** для OHLC/volume/Delta/notional/counts/CVD. Немає quality override/observed-only diagnostic path чи schema migration заради eligible прикладу. Окремий pure hand-fixture QualityPolicy із evidence IDs перевіряє math; він не qualifies native provider coverage. Example друкує native-unknown null metrics та separate declared-hand-fixture exact B0.4/S0.1/V0.5/Delta0.3/notional0.75/Delta%60/CVD0.3,2agg messages, raw executions null.

##### Actual checks

| Command | Actual result |
|---|---|
| `.venv/Scripts/python -m pytest -q tests/unit/test_completed_bars.py` | 36PASS,0.15s; literal+Fraction oracle |
| `.venv/Scripts/python -m pytest -q tests/integration/test_sdk_bars.py tests/unit/test_completed_bars.py` | 53PASS,11.87s; native integration/cleanup included |
| `.venv/Scripts/python -m pytest -q -rs tests/unit/test_completed_bars.py tests/integration/test_sdk_bars.py tests/integration/test_sdk.py tests/integration/test_bars.py tests/unit/test_domain.py tests/unit/test_v2_domain.py` | **152PASS,15.05s**, outside sandbox, isolated temporary roots; actual log `tmp/pr07b/targeted.txt`; no skips |
| `.venv/Scripts/python -m ruff check backend scripts tests` | PASS |
| `.venv/Scripts/python -m ruff format --check backend scripts tests` | PASS,69files |
| `.venv/Scripts/python -m mypy backend` | PASS,30source files |
| `.venv/Scripts/python -B scripts/sdk_example.py` | Exit0; original raw example + honest native null bar + separate hand-fixture exact output |
| `git diff --check` | PASS; product dependencies/workflow/frontend/legacy bar kernels unchanged |
| `.venv/Scripts/python -B scripts/repository_hygiene.py --check` | Exit0/PASS:565tracked files/646portable links; broken/manifest/ignore/secret/prohibited errors0; actual receipt `tmp/repository-hygiene.json` |

Initial unused integration-test import виправлений до final static PASS; test assertions/product guard не послаблювалися. Full local runner не повторювався. Required Windows full/Linux portable CI на final delivery SHA — actual results у PR description, разом із actual PR comments disposition. Self-tests/CI не independent R2 PASS.

##### Evidence та limitations

- [Unit oracle](../../tests/unit/test_completed_bars.py): literal mixed/all-buy/all-sell/covered-empty/unknown/excluded, same-time >2^53IDs, aggregate count vs raw count semantics, Fraction notional/conservation/Delta%12dp tolerance. Context6 caller не округлює exact calculation; context100 checked scale8/16 overflow/inexact reject. Supported time domain1970–2100.
- Whole-contained1/5/15-minute bars: exact ends, partial first/last, algorithm close+lag≤as_of. Relevant cutoffs/future-suffix perturbations дають identical completed prefix за тих самих input/quality identities. Higher TF directly aggregates exact ordered facts лише з full-interval quality evidence; missing/unknown child interval робить всю bar unavailable.
- Explicit anchor/from-anchor warmup/none, before-anchor unavailable CVD, missing-prefix unknown baseline, excluded/unknown breaks і explicit reset/local segment identity; midnight carry. No day reset default/no scoped BTC legacy mask inherited by ETH/SOL. Segment after gap є local, `partial_start=true`, не silently reconstructed global baseline.
- [Native integration](../../tests/integration/test_sdk_bars.py):6identities та batch1/2/3/4096 semantic equivalence, old pin after active update, all unknown metrics null, quality override rejects, before/after immutable revision files і logical SQLite dump identical. PR07A reader/regressions збережені.
- Input failure/incomplete після provisional outputs → derived failed, не complete. Delayed close early/cancel/consumer error: owner+crypto writer lock+Store.heavy held до actual native cleanup, bounded Event synchronization/finally release. Raw/derived one-stream policy включає empty completed range. Output4MiB/rows caps fail closed; large missing1970–2100 range test спожив лише перші2bars lazily, потім incomplete, це не full-history benchmark.
- Measured synthetic facts≤6 у hand math,≤2/day у native integration; output fixture windows≤30minutes, окремі pre2025/end-domain/large-missing lazy edges. Wall times вище — test-suite timing, не throughput/RSS qualification. No cold/warm production-volume capacity або real-source/coverage/PIT qualification claim. Input native128MiB/no spill і2GiB artifact caps PR07A unchanged; output≤4096bars/4MiB, one accumulator/lookahead/input+output batch і bounded quality/reset metadata.

PIV-04 In Progress; PR07A accepted/merged, PR07B candidate; PR07C remaining causal helpers/MTF-as-of/swings AC за потреби та PR08 FX/calendar pending. Native HTTP/Inspector/chart switch/frontend/FX/EventStudy/engine/cache/PO Store/network/config activation/downloads/backup/Scheduler не входять у slice. Remaining backup/pin/settings UI deferred; rights/real-source/resources/production/restore/correction/engine gates open.

##### Delivery gate

Final delivery HEAD/PR/CI/artifact evidence — у PR description без повторного code pipeline після docs-only delta. **STOP independent focused R2 review exactness, quality non-elevation, boundaries/causality/CVD і input/native lifetime. Без merge та початку наступної частини.**
