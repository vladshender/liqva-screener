#### PIV-03 PR05 — Immutable Manifests & Dataset Pins

##### CI portability follow-up · 28.11.2026

Initial CI run46127450823 на source HEAD `6ea05a7befa9b0975e6ecbf5a149a40fbb2d1cc6`: обидва platforms319pytestPASS/1FAIL; усі інші checks, включно Windows8Playwright, PASS. Failure лише у test expectation: external symlink справедливо відхилено existing containment guard із `source_outside_root`, test очікував `source_link`. Product code/guards незмінні. Test тепер окремо перевіряє internal→`source_link` і external→`source_outside_root`, explicit unavailable без facts. Focused final48cases:46PASS/2physical-symlinkSKIP,12.25s; Ruff/format PASS. [Follow-up source/commands/evidence](ci-portability.json). Final exact-head required Windows/Linux CI фіксується у PR8 delivery; original full317PASS/3SKIP та source-identification JSON нижче належать code/test snapshot6ea05a7 і не перегенеровані. Final product blob той самий; test blob зафіксовано у follow-up evidence. Full local runner після test-only expectation correction не повторюється; real physical cases перевіряє required CI.

##### Scope та стан

28.11.2026 · Direct PO launch. Branch `feat/piv-03-pr05-manifests-pins`, base actual origin/main `63f1088edbed079bb8262f76d4c5b801d401f8ea` (PR7 merged). Independent PR04 PASS на `d5895df`, PR04-F01 CLOSED; PIV-02 implementation slices accepted. Real-source/rights/resources/scheduler/physical-console gates лишаються відкритими. **PIV-03 In Progress; PR05 candidate, STOP для independent review.**

`backend/liqva/dataset_pins.py` + `scripts/dataset_pins.py`: immutable data pin на explicit series/revision, metadata show/list із pagination, resolve до existing crypto-snapshot-v2 manifest, local integrity verification і bounded exact facts. Pin фіксує manifest hash, який включає identity/schema/writer/profile versions, source/quality provenance і per-partition physical/semantic hashes. Manifest та Parquet не копіюються; новий pin отримує новий UUID. Active revision ніколи не використовується як fallback. Existing conflict guard збережено.

`show/list` підтверджують лише metadata existence. `resolve` перевіряє metadata/manifest linkage; `verify` перевіряє local bytes, physical schema/codec/semantic hashes через existing PR03 verifier і exact physical manifest file. `facts` робить ті самі full-snapshot integrity checks перед bounded output. `integrity_verified_local` означає успішну перевірку в момент операції; це не persistent availability status, full research-run reproducibility або `restorable_verified`. Missing/corrupt references дають `unavailable`/reason без facts/latest/re-download. Coverage збережено `unknown`, unobserved range unavailable; часткові спостереження не є complete interval.

##### Schema compatibility, publication та ownership

Existing `crypto-v2.sqlite3` user_version залишається2. Versioned additive extension: `dataset_pin_schema(version=1)` і `dataset_pins(id,payload,sha256)`. Unknown main/extension/payload/manifest/profile versions відхиляються. Extension DDL і перший pin INSERT виконуються в одній explicit SQLite transaction із synchronous FULL; UPDATE/DELETE pin rows блокують triggers. Existing revisions/active/jobs та separate sync progress не змінюються. Старий PR03/PR04 код ігнорує additive tables та продовжує працювати із schema2. Немає міграції User Store або legacy HTTP activation.

Pin не має власного data stage/rename: потрібні bytes уже опубліковані PR03 stage/validate/fsync/rename. Pin publication — один metadata commit. Failure/cancel/crash до commit лишає попередній стан; crash після commit може залишити complete pin, навіть без receipt у caller — list дозволяє його знайти. Це process-crash evidence, не power-loss/device-durability qualification. No automatic GC, committed/original files не видаляються.

`create_owned` призначено для caller, який утримує actual app writer і actual shared heavy reservation; synchronous return лише після native close. Native verify/facts також вимагають caller-owned heavy slot. Offline CLI для create/verify/facts бере actual owner OS lock, перевіряє existing sync owner binding і утримує v2 writer lock до cleanup. Не запускати offline native commands поруч із працюючою app; busy дає explicit unavailable/exit2. Metadata-only list/show можуть читати committed old/new state під час publication. Нових HTTP/UI endpoints немає; threading.Lock не видається за shared між processes.

##### Operator commands

Запускати з app; roots нижче — placeholders для existing separate marked v2 root і actual app owner root. Немає default/latest revision. `--owner-root` має збігатися з sync binding, якщо воно існує. Native commands fail closed для missing/unmarked/legacy roots.

```powershell
.venv/Scripts/python -B scripts/dataset_pins.py create --root '<v2-root>' --owner-root '<actual-app-root>' --series-id '<s2-id>' --revision '<explicit-uuid>'
.venv/Scripts/python -B scripts/dataset_pins.py list --root '<v2-root>' --limit 100
.venv/Scripts/python -B scripts/dataset_pins.py list --root '<v2-root>' --after '<last-pin-uuid>' --limit 100
.venv/Scripts/python -B scripts/dataset_pins.py show --root '<v2-root>' --pin-id '<pin-uuid>'
.venv/Scripts/python -B scripts/dataset_pins.py verify --root '<v2-root>' --owner-root '<actual-app-root>' --pin-id '<pin-uuid>'
.venv/Scripts/python -B scripts/dataset_pins.py facts --root '<v2-root>' --owner-root '<actual-app-root>' --pin-id '<pin-uuid>' --start 2025-01-01 --end 2025-01-03 --max-rows 10000
```

Dates `[start,end)` canonical UTC days, максимум31день; output≤10000rows, selected physical artifacts≤64MiB. Overflow/unobserved range → unavailable без partial facts. Facts prices/quantities/IDs/time — exact JSON strings, maker boolean. List≤1000pins/page, default100. Metadata≤existing1MiB. Native128MiB/one thread/no spill; full verification залишається proportional pinned snapshot bytes, не qualified fast historical startup. Resource caps/dependencies не піднято.

##### Tests, evidence та self-review

Tiny synthetic fixtures у `tests/integration/test_dataset_pins.py`, isolated roots, без User Store/market requests. Незалежний literal oracle з >2^53/38-digit IDs, UTCµs та Decimal prices/qty; A→pinA→B, unchanged shared references/zero byte duplication, explicit B facts, actual new CLI process, source conflict, all6identities, metadata/artifact/manifest corruption, unsafe/cross-series refs/unknown versions, UPDATE/DELETE refusal, bounds/pagination, owner binding, full old/new publication readers, failure/cancel та actual process exits до/після commit й під час first additive migration. PR03/PR04 ownership/SIGINT/retry/fairness regressions збережені.

Actual final command `.venv/Scripts/python -B scripts/check.py --receipt tmp/piv-03-pr05-20261128/checks-final.json` — exit0/PASS: **317pytest PASS/3physical-symlinkSKIP,41Vitest,8Playwright**, build/pip/Ruff/format/mypy22modules та actual loopback/owned-child stop+reap PASS. [Незмінена копія actual full stdout/results](checks.json), [source/runtime fingerprints і baseline comparison](source-identification.json). TEMP/TMP/TMPDIR для final run явно спрямовано у власний ignored `tmp/piv-03-pr05-20261128/runtime-temp`; User Store не використовувався. Required exact-final-SHA Windows full/Linux portable CI та PR number записуються у PR delivery після commit; local PASS не є independent review.

Focused command `.venv/Scripts/python -B -m pytest -q tests/integration/test_dataset_pins.py tests/integration/test_crypto_ingest.py tests/integration/test_crypto_sigint.py tests/integration/test_historical_sync.py --tb=short --durations=5 --basetemp=tmp/pr05-pytest-regressions` —178PASS/1physical-symlinkSKIP,33.54s перед final hard-link/sidecar guards і row-metadata validation; final full вище включає ці зміни. Initial sandbox/default-temp run перерваний як власний незвично повільний isolated process; subsequent focused32PASS/1SKIP,9.03s. Prefinal full також PASS, збережений у ignored `checks-prefinal.json`; final full повторено лише після code change, яка прибрала помилкове перенесення10M source-row ingest cap на cumulative partition row metadata. Facts output caps залишаються явними. Після final code change full runner не повторюється для docs-only edits.

Self-review: existing PR03/PR04 product/test/tooling/dependencies/workflow blobs незмінні;377baseline files поза10узгодженими docs byte-identical, усі78historical implementation JSON receipts збережені. New source/tests additive; active pointers/jobs/sync progress не переписуються pin service. Original docs/baseline — ignored `tmp/piv-03-pr05-20261128/`. Final source fingerprints звіряються з committed Git blobs перед publication; стандартний staged hygiene та final Git identity фіксуються у delivery.

##### Rollback та відкриті gates

Rollback product code до base звичайним reviewed revert; additive pin metadata й усі referenced bytes залишити. PR03/PR04 schema2 readers/ingestion сумісні; pin output без цього service недоступний, тому старі таблиці/manifest/data не видаляти. Missing bytes не відновлюються автоматично. Немає backup/restore/GC/compaction/correction engine, run/SDK/execution framework або UI integration. Real correction/compaction/restore qualification pending; pin tests використовують append-new-date publication і existing conflict refusal. PR06 окремий launch після review; весь PIV-03 Completed не заявлено. Без merge/deploy/downloads/task registration.
