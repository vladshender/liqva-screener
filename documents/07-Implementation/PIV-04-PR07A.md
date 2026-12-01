#### PIV-04 PR07A — pinned native crypto batch reader

01.12.2026 · **Candidate; STOP independent focused R2 review після required CI.** Без merge/deploy/PR07B/PR08.

##### Base, scope та реалізація

CWD `D:/projects/liqva screener/app`; clean start `093287c` у попередній `feat/ui-r04a-manual-sync`. GitHub PR #17 merged verified, merge `8ee6d561832233a8eafeb23d33b8207f00f7d187`; refresh origin/main → окрема `feat/piv-04-pr07a-pinned-reader`. Concurrent tracked/untracked changes на старті відсутні, Python/node processes не виявлено. Попередні refs/originals збережені, reset/stash/history rewrite не виконувалися. Direct launch приймає UI-R04A technical PASS093287c/PO acceptance; historical candidate status superseded.

Code/tests/example commit **`7575bb89b5bc127529c81ff06ce3d6665b781e90`**. Public `liqva.sdk` містить immutable DatasetRef, explicit pin/revision resolver, bounded exact batch stream та range-quality summary. Shared `crypto_ingest.verify_artifact` виділено з існуючого verifier, додано single-link guard; legacy whole-snapshot verify використовує цей самий validator. `read_facts` не викликається. Немає нових dependencies, schema/HTTP/frontend changes.

Canonical [SDK ABI/resource/provenance contract](../03-PRD/MARKET_ANALYTICS_AND_SDK.md#pr07a--реалізований-reader-abi-v1), [data contract](../04-Architecture/DATA_MODEL.md), [source](../../backend/liqva/sdk.py), [independent literal oracle/lifetime tests](../../tests/integration/test_sdk.py), [tiny executable example](../../scripts/sdk_example.py). Ref exact identity/json strings та manifest hash перевіряються повторно перед scan. Selected files перевіряються до першої batch, а подальша exception видима як failed. Source profiles/defaults не перетворені на historical specs/calendar/available_at evidence.

##### Actual local commands/results

| Command | Actual result |
|---|---|
| `.venv/Scripts/python -m pytest -q tests/integration/test_sdk.py` initial sandbox run | 22PASS/1FAIL,13.87s: OS sandbox заборонив real hardlink creation WinError5; SDK assertion не запускався для цього case |
| `.venv/Scripts/python -m pytest -q tests/integration/test_sdk.py tests/integration/test_dataset_pins.py tests/integration/test_crypto_ingest.py tests/integration/test_scoped_backup.py tests/integration/test_native_metadata.py` outside sandbox, isolated temporary roots | 199PASS/3SKIP,67.45s; real hardlink guard PASS. Це попередній SDK test set; додаткові final tests нижче |
| `.venv/Scripts/python -m pytest -q tests/integration/test_sdk.py -k 'pruning or native_exception or source_precision or offline_owner_held'` | 6PASS/21deselected,2.50s |
| `.venv/Scripts/python -m pytest -q tests/integration/test_sdk.py` final, outside sandbox | **29PASS,7.60s**, без skips; real hardlink, projection/native access tracing, source precision, byte limits включено |
| `.venv/Scripts/python -m ruff check backend scripts tests` | PASS |
| `.venv/Scripts/python -m ruff format --check backend scripts tests` | PASS,65files |
| `.venv/Scripts/python -m mypy backend` | PASS,28source files |
| `.venv/Scripts/python -B scripts/sdk_example.py` | Exit0; exact row `[9007199254740993,1735689600000001,123.00000001,0.12345678]` як JSON strings; scan complete/coverage unknown/selected-artifacts-only/latest-final-not-point-in-time |
| `.venv/Scripts/python -B scripts/repository_hygiene.py --check` | Exit0/PASS:560tracked files,628portable links, broken/manifest/ignore/secret/prohibited errors0; receipt `tmp/repository-hygiene.json` |

3 related-suite skips — existing physical symlink privilege cases. Existing FastAPI testclient deprecation warning збережений; dependencies не змінюються. Initial example validation fail `source_output_roots_must_be_separate` виправлено separate synthetic inbox/native roots, guard не послаблено. Initial unused import та generator annotation виправлені до final static PASS. Full local runner не повторювався; required Windows full/Linux portable pipeline виконується hosted CI на final delivery SHA.

##### Докази та межі

- Literal >2^53 Decimal IDs, eight-decimal prices/qty, same-time ID order, µs half-open edges та batch1/2/4096 equivalence для всіх6 BTC/ETH/SOL Spot/USD-M identities. Old pin лишається old revision після active update. Explicit ref mismatch відхиляється; source original ms/us до/після2025, independent Perp ms, original timestamp/hash/ordinal збережені.
- Pruning доведено observed contained-open та native from_parquet/parquet_metadata/read_parquet accesses: selected day відкрито, unrelated corrupt day не відкрито; full requested range явно fail. Shared origin manifest/series refs перевіряються. Missing/corrupt/hardlink/unsafe/foreign/missing-origin/physical-schema cases fail без active fallback.
- App delayed-close tests для early exit/cancel/consumer error/exhaustion: actual OS owner+crypto writer lock+Store.heavy busy до close return. Offline owner також утримується до delayed close. Native fetch exception після yielded batch дає failed; closed reader не працює. Event synchronization із bounded wait/finally cleanup, без arbitrary sleeps.
- Before/after immutable revision files byte-identical та logical SQLite dump (schema/active/revisions/pins/jobs) identical для6identities. SQLite reader sidecars не входять у byte invariant. Reader не створює pins, caches чи derived files.
- Measured tiny facts:1–3rows/day;1–2observed days у synthetic revisions, з окремими unobserved UTC ranges1970/2100.29test wall time7.60s — не throughput benchmark. No measured RSS/full-history/cold-warm/production qualification. Native128MiB/one-thread/no-spill,4MiB delivered batch і2GiB artifact — configured enforcement, не measured production envelope. Verification читає selected day facts навіть для projection/tiny sub-day range. Large day sort може явно не вміститися в native cap; це failed scan, не successful partial range.

PIV-03 accepted slices prerequisite; resource/correction/production restore qualification залишається open. PIV-04 In Progress: PR07A candidate; PR07B exact bars/causal features та PR08 FX adapter/calendar pending. Remaining settings/pins/backup UI deferred. Engine/FX/rights/resources/real-source/production/restore gates unchanged. PO Store/market network/config activation/downloads/backup/Scheduler не використовувалися.

##### Delivery gate

Final delivery SHA/PR/required Windows/Linux CI та прочитані actual PR comments фіксуються у PR description. Self-review/CI не independent PASS. **STOP independent focused R2 review exact identity/time/order, selected pins/integrity scope, native lifetime. Без merge та початку наступної частини.**
