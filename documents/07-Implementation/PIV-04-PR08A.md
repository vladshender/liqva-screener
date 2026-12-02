#### PIV-04 PR08A — local BI5 quote/quality/calendar delivery

02.12.2026 · Recommended6.1SolHigh/Standard; R2 exact scaling/timebase/source order/quote semantics/DST. Implementation у поточній Codex session, model/config не перемикались. **Candidate → STOP independent focused R2 review; no merge/next part.**

##### Identity та scope

Base fetched `origin/main=878a28f63f946f2ed331a3b8122722b2e417fab5`, merged PR #21 verified через GitHub; PR07C independent PASS25c200b companion FINAL_REVIEW прочитано. Worktree `D:/projects/liqva screener/pr08a`, branch `feat/piv-04-pr08a-local-fx`. Original app dirty `documents/07-Implementation/dev-01.png` SHA256 `de4b914ade3923188b38c3034496d9e3d5790e0276913e40a7108f42d99c8b5f` збережено; app/pr07c files/environments не змінювались. Initial sandbox fetch authentication failure resolved by authorized fetch outside sandbox; no credentials/config changes.

Code/tests/example/dependency/profile contract **`d6203dca5428c6d6d0ea091e845f8f553c50ddf1`**. Delivery commit додає тільки canonical docs/status/receipt. Exact final HEAD, PR/CI links/actual comments disposition — у PR description, без нового full pipeline після docs-only receipt.

`liqva.fx`: explicit validated instrument/scale/hourly-or-day/LZMA-alone profile; bounded contained local source, SHA256+source ordinal, immutable quote/quarantine records, exact integer/Decimal prices та original binary32 size bits (including NaN payload). Size returns exact binary32-as-Decimal, без decimal-volume precision claims. No trade qty/maker/legacy mask aliases. Crossed/zero/out-of-range/nonfinite/negative-size/backward records повертаються із reasons; duplicates/equal timestamp зберігаються. `valid` допускає duplicates/equal timestamps як valid quotes із quality anomalies; backward offset quarantine. No sort/swap/clamp/drop. Existing validated-only `domain.v2.FXQuote` не змінено. Crypto execution-volume capability rejects quote records.

Single-use generator batches provisional до exhaustion. Decoder quality snapshots окремо valid/invalid/crossed/duplicates/order/source/lifecycle. Empty bytes чи valid empty compressed object не closed/coverage proof. Missing/error/calendar незалежні. Corrupt/truncated/remainder/trailing/concatenated/XZ/raw variant rejects; failed після yielded rows не successful object. Consumer early exit має закрити iterator. Same opened handle hashed then decoded/hash checked у другому pass; concurrent mutation detected before complete. No whole-source read/history list, duplicate index bounded and explicit fail on exhaustion. Failed caps report counts/next source ordinal via records; partial output must be discarded/quarantined by consumer.

`liqva.fx_calendar`: packaged tzdata2025.2/IANA2025b rules loaded directly (не system fallback), explicit London/New_York wall-time conversion, UTCµs, ambiguous requires fold0/1, nonexistent rejects. Versioned explicit UTC half-open closure intervals із evidence; gaps unknown. NY17:00 лише caller-declared convention. Closure interval count≤1024; unordered/overlapping rejects. Synthetic weekends/holidays не source qualification. No recurring holiday guess, swap/triple-day financial model.

##### Qualification / actual commands

Commands із worktree; own `.venv` Python3.13.17. Existing app pinned packages reused read-only via own `.pth`; only tzdata installed у own worktree venv. Ruff run through existing app interpreter read-only. No shared environment mutation.

- `../app/.venv/Scripts/python.exe -m ruff check backend scripts tests` — PASS.
- `../app/.venv/Scripts/python.exe -m ruff format --check backend scripts tests` — PASS80files.
- `.venv/Scripts/python.exe -m mypy backend` — PASS36modules.
- `.venv/Scripts/python.exe -m pip check` — PASS.
- `.venv/Scripts/python.exe scripts/fx_example.py` — PASS, synthetic bid1.23450/ask1.23456, complete integrity/unknown coverage/calendar.
- `.venv/Scripts/python.exe -m pytest -q tests/unit/test_fx.py tests/unit/test_fx_calendar.py tests/unit/test_v2_domain.py tests/unit/test_domain.py tests/unit/test_completed_bars.py tests/unit/test_features.py tests/integration/test_sdk.py tests/integration/test_sdk_bars.py tests/integration/test_sdk_features.py --basetemp=tmp/pr08a-regression-native` — **277PASS,14.98s**, no skips, outside sandbox for actual hardlink fixtures. `tmp/targeted-native.txt` retained.
- Initial sandbox same regression275PASS/1SKIP/1FAIL: existing SDK hardlink creation WinError5; unchanged assertions pass outside sandbox. New FX hardlink fixture also executed successfully outside sandbox. Earlier first test invocation missing basetemp parent and Ruff launcher location corrected, no product/assertion workaround. Logs `tmp/targeted.txt`, `tmp/fx-tests.txt` retained.
- `git diff --check` — PASS. Required final hosted Windows full/Linux portable CI results in PR description; self-tests/CI не independent PASS.

New70test cases: independently hand-packed EURUSD/GBPUSD/USDJPY wire/literal expected prices; early/recent origins, hourly/day offset edges/null invalid time; context precision2; exact original subnormal/infinite/NaN/negative bits; source hash/ordinal, crossed/zero/duplicates/backward/equal timestamps; identical batch1/2/uneven/4096 semantics; malformed containers, every resource bound, exact cap edge, two-pass mutation, early-close/provisional failure, missing/empty/path/directory/hardlink, execution capability reject. Literal UTC DST expectations London/NY (including mismatched DST weeks), ambiguous folds/nonexistent time, synthetic weekend/holiday vs unknown endpoints. Existing SDK/bars/causal/identity regressions included.

##### Bounds та evidence limits

Hard configurable ceilings: compressed8MiB, expanded16MiB, records65536, batch4096(default256), decoder memory64MiB(default16MiB), exact duplicate keys65536. Streaming chunks/output≤64KiB, pending remainder<20bytes between outputs, batch≤4096 records; duplicate index≤65536 exact20byte keys. Hash pass≤64KiB. LZMA allocation limited by memlimit; Python object overhead separate/bounded by counts, no production RSS guarantee. Consumer-retained batches outside decoder bounds.

Tiny measured fixture1000identical records: compressed94B/expanded20000B, elapsed0.1177s, tracemalloc peak9585481B, complete integrity/coverage unknown. This measures Python allocations (includes exposed LZMA allocations), **не OS RSS/native-memory/production throughput qualification**. Resource bomb fixtures10002records/200040expanded bytes enforce tiny byte/record/index/memory caps.

tzdata exact pin2025.2 is deliberate reproducible historical fixture rules, not latest timezone qualification. [PyPI package](https://pypi.org/project/tzdata/2025.2/), installed metadata IANA2025b verified on Windows. License inventory/Apache notices retained. Package install only, no runtime tz download/system setting changes.

PIV-04 In Progress; PR07 crypto slices accepted; PR08A local/synthetic candidate. **PR08B native FX storage/reader integration separate launch.** FX-Q2/03 rights/allowed channel/cost/inventory, FX-Q4 actual early/recent/hour/day samples, FX-Q5 production resource, source-quality/full-history/runtime/restore/engine gates OPEN. No real sample claim, no56day benchmark rerun, no market downloads/AWS/credentials/PO Store/config activation/backup/tasks/UI/engine.

##### Independent focused R2 handoff

Review exact delivery HEAD/diff with profile/container contract, literal fixture oracles and CI receipts. Focus scale/timebase/domain, record retention/order/quality/provisional failure, bounds/contained source/two-pass hash, quote-vs-execution capability, timezone pin/DST/endpoints/unknown-vs-closed. CI/automated review не independent PASS. **STOP; без merge і наступної частини.**
