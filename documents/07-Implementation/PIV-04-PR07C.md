#### PIV-04 PR07C — causal feature envelope, backward as-of та strict swings

02.12.2026 · **Candidate → required Windows/Linux CI → STOP independent focused R2 review.** Без merge/наступної частини. Рекомендована модель launch/review:6.1SolHigh, Standard; R2 availability/confirmation/identity/quality/lifetime.

##### Base та implementation identity

GitHub PR #19 verified merged `9c55a1f36c47dd8727d6e2b2e51dd4c8a48d567d`; companion `research/operations/piv-04-pr07b-review-20261201/FINAL_REVIEW.md` прочитано: independent focused PASS на `82a2237f7897657ad8d13ec91d9c5c44014c2aed`. PR07B accepted у reviewed scope. HTTPS fetch у sandbox failed authentication; authorized fetch поза sandbox успішний. Fetched `origin/main=78fb678` також включає screenshot-only PR #20; PR19 ancestor verified.

Original `app` checkout лишився на PR07B branch зі стороннім modified `documents/07-Implementation/dev-01.png`, SHA256 `de4b914ade3923188b38c3034496d9e3d5790e0276913e40a7108f42d99c8b5f`. Збережено без reset/stash. Separate worktree `D:/projects/liqva screener/pr07c`, branch `feat/piv-04-pr07c-causal-features` від refreshed main. Code/tests/example **`64c1156c3062ac07ee66926751a15662b532cae6`**; наступний delivery commit лише canonical docs. Final delivery SHA/PR/actual CI/comment disposition записуються у PR description; після docs-only reconciliation full local pipeline не повторюється.

##### Outcome та PR07 crypto AC reconciliation

| AC / область | Actual bounded outcome | Remaining gap / gate |
|---|---|---|
| Exact crypto reader/bars/volume/Delta/CVD | PR07A/PR07B accepted після independent review і merge; unchanged math/lifetime | Native coverage unknown, complete scan/integrity не coverage proof |
| Immutable typed feature envelope | Frozen DatasetRef/bar series/input refs/spec/result, exact price або eligible False, null/reason; timeframe/config/quality identities checked | Public Strategy/ResearchContext/EventStudy ABI implementations pending |
| MTF / cross-market causal selection | Bounded backward availability cursor, explicit checked max_age, inclusive edges, deterministic ties, shared eligibility; no null-skip/fill | Source historical available_at absent; latest-final remains retrospective |
| Confirmed swings | Neutral strict high/low baseline, configurable left/right1…128,1/5/15m, carried window, exact confirmation and unavailable reasons | Structural/local/HH/HL/BOS/SMS/SMC methodology/R4 unresolved; full catalog unimplemented |
| Prefix/batching/quality/lifetime | Independent literal fixtures, all cutoff±1 for both sides/TFs, future perturbation; native6identities/old pin/failure/cancel/delayed close | Tiny synthetic evidence, no real-source/PIT/production RSS/throughput qualification |
| Remaining PIV-04 | PR07C candidate; PIV-04 **In Progress** | PR08FX/quote adapter/calendar/DST/source fixtures and bounded Inspector after HTTP switch pending |

[Canonical SDK contract](../03-PRD/MARKET_ANALYTICS_AND_SDK.md), [pure features](../../backend/liqva/domain/features.py), [pure as-of](../../backend/liqva/domain/asof.py), [native adapter](../../backend/liqva/sdk_features.py), [example](../../scripts/sdk_example.py). Existing SDK DatasetRef imports/fields preserved via re-export from pure module. No schema/pin/cache/publication/dependency/HTTP/frontend changes.

##### Time / unavailable semantics

Strict high must exceed every left/right high; low must be less than every left/right low. Equality is eligible **False**, not an event. Confirmation time=end of required right bar+bar lag, pivot event_time=start of pivot; actual confirmation lag=right×TF+bar lag. Unknown/excluded/empty/noncontiguous window stays null/reason. Left warmup null receives algorithm time only after required right bars; unconfirmed tail has **available_at=null/lag=null**, never an invented past confirmation.

As-of only selects available_at≤cutoff with age≤max_age. Equal availability chooses greatest event_time; duplicate/backward input and backward cutoffs reject. Latest available unavailable record blocks older eligible. Age>max_age is stale; age≥TF without next scheduled record is missing_slot, even with larger max_age. Null-availability tails are bounded terminal diagnostics, not available candidates; available records after tails reject. Full-vs-prefix lookup at each tested cutoff±1 is identical. Cross-market joined records all-null if any peer unavailable; standalone matches unchanged.

Self-review before final code found that assigning terminal diagnostics the last observed close would break as-of prefix invariance. Corrected before code commit: null availability/lag for unconfirmed tails, guarded bounded tail suffix, added actual full-vs-prefix as-of equivalence and feature/bar join regressions. Native unknown was never elevated. No test oracle uses the detector's output as its expected price/index.

##### Actual commands та results

Commands run from isolated worktree; pinned `../app/.venv/Scripts/python.exe`3.13.17 reused without environment changes. All fixtures use worktree tmp roots; no PO Store/network/benchmark. Initial native invocation had14setup errors because explicit basetemp parent `tmp` did not exist; created scratch parent, no product fix/assertion weakening. First targeted sandbox run retained at `tmp/pr07c-targeted.txt`: **210PASS/1FAIL**, existing synthetic hardlink integrity fixture denied by sandbox WinError5. Same full targeted set outside sandbox passed, no skips. No blanket full local runner.

| Command (Python prefix above) | Actual result |
|---|---|
| `-m pytest -q tests/unit/test_features.py` | Initial39PASS,0.17s; final test set expanded to45unit cases |
| `-m pytest -q tests/integration/test_sdk_features.py --basetemp=tmp/pr07c-native` |14PASS,7.82s after scratch parent created |
| `-m pytest -q -rs tests/unit/test_features.py tests/integration/test_sdk_features.py tests/unit/test_completed_bars.py tests/integration/test_sdk_bars.py tests/integration/test_sdk.py tests/integration/test_bars.py tests/unit/test_domain.py tests/unit/test_v2_domain.py --basetemp=tmp/pr07c-targeted-unrestricted` | **211PASS,16.37s**, outside sandbox; actual log `tmp/pr07c-targeted-unrestricted.txt` |
| `-m ruff check backend scripts tests` | PASS |
| `-m ruff format --check backend scripts tests` | PASS75files |
| `-m mypy backend` | PASS34modules |
| `-B scripts/sdk_example.py` | Exit0: original native null/hand exact math; native unconfirmed swing null availability; separate hand swing high3 selected at final confirmation |
| `git diff --check` | PASS |

Required final Windows full/Linux portable CI, artifact receipts and actual PR comments — final PR description. Self-tests/CI не independent focused R2 PASS. New literal tests cover high/low plateaus, left/right/warmup/tail, gaps/empty/unknown/excluded, exact price under small caller Decimal context, midnight/batch1/2/uneven/4096, supported TFs, confirmation cutoff±1, equal availability ties, max_age edges, ref/config/TF mismatch, Spot/Perp shared eligibility, input ordering/failure/cancel/laziness. Native tests include old pins after active update, unchanged immutable files/logical metadata, input fetch failure/incomplete and bar incomplete after provisional rows, actual delayed close holding owner/writer/heavy, caps and empty/large lazy ranges.

##### Bounds / limitations / next action

Window≤257bars, refs≤257/result, tail≤128, one input batch and output≤4096rows/4MiB canonical (byte-aware early flush, oversized single record rejects). As-of retains candidate+one future record, join≤16distinct sources. Same native128MiB/one thread/no spill/selected-artifact caps. Large missing1970–2100 request only consumes first2feature rows then closes incomplete; not a whole-history benchmark. Consumer retained history is outside kernel bounds. Pure caller owns stream completion/cleanup; native adapter enforces complete/incomplete/failed under existing reader reservation until actual native close.

Final targeted hand windows≤8bars, native≤5facts/day, synthetic6identity cases and old/new revisions. This proves bounded semantics on tiny fixtures; no production-volume/cold-warm/RSS, source quality/PIT, trading utility or methodology claim. Native unknown remains null. Remaining rights/real-source/resources/production/restore/correction/engine gates unchanged; PR08FX/calendar pending, PIV-04 In Progress.

**Next action: independent focused R2 review** on exact delivery HEAD: refs/config/quality, tail and as-of prefix/time/ties/max_age/no-fill, strict window confirmation and native input/cleanup lifetime. Recommended6.1SolHigh/Standard in clean context; reuse required exact-source CI receipts. **STOP without merge or next part**, no downloads/config activation/PO Store/backup/Scheduler/HTTP chart/engine.
