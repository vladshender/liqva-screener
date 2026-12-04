#### NQ-02B — accepted evidence integration · 04.12.2026

##### NQ02B-F01 — remediation / NEEDS FIX до independent re-review

Reviewed HEAD `db0340e1ebd681fb9f48cbd798159a3a5840a416`; P2 confirmed independent
review та [automated comment r4800323737](https://github.com/vladshender/liqva-screener/pull/35#discussion_r4800323737).
Query bounds/range-derived hash у effective DatasetRef змінювали BarSeriesRef/CVD
segment identity й ламали AsOfCursor для corresponding prefix. Один finding, не два.

Мінімальний fix: stable effective DatasetRef утримує scope/card/record SHA, а
query-specific range/quality_sha256 винесено до SDK `source_admission` provenance.
Same dataset/card/quality/anchor/TF тепер має однакові stable series та CVD IDs при
cutoff/end extension. Foreign-series equality/rejection і pure kernels не змінені.
Different revision/proof/quality/anchor/TF лишаються distinct.

StudyRequest quality hash/body/key та range-aware resolver/hash algorithm не змінені.
Prepare читає окремий stream admission, перевіряє frozen hash і exact body range.
Preflight/start/exhaustion/post-prepare guards збережені. Persistent job body зберігає
query hash; protocol range + stable proof/quality та prepared-input hash зберігають
query binding без додавання protocol/DB schema. Старі results не переписуються.
Strict client приймає новий stable ref і колишній captured result із paired legacy
range/hash. Active fixture повторно отримано від actual synthetic resolver/worker;
окремо збережено actual legacy wire, без ручної підгонки позитивного payload.

RED: **2FAIL** на reviewed code — cutoff-only/range-end-only series equality.
Original independent `prefix-result.json`/review збережені; нові red.log/xml окремо.
GREEN: **7PASS** — exact completed prefix/CVD/availability/quality, confirmed feature
refs і AsOfCursor;5different-proof/revision/quality/config foreign-input negatives.
Окремо **2PASS**: frozen query hash не можна використати для іншого start/end;
preflight повертає evidence_changed, POST409 без job INSERT/thread/child.
Relevant regressions **31PASS** у25.63s (включають7prefix), caps/native-close/foreign
edges **5PASS** у3.37s; client **71PASS**, targeted browser **1PASS**. Ruff110files,
mypy49modules/TypeScript/build PASS; existing chunk warning unchanged. Full local
runner/source experiment/download/Study pilot не виконувалися.

Actual RED/GREEN commands, із `PYTHONPATH=backend`, borrowed pr09c Python `-B`:

```text
python -m pytest -q tests/integration/test_qualified_prefix.py::test_qualified_shared_prefix_has_stable_series_cvd_and_asof --tb=short --junitxml=tmp/nq-02b-f01/red.xml
python -m pytest -q tests/integration/test_qualified_prefix.py --tb=short --junitxml=tmp/nq-02b-f01/green.xml
python -m pytest -q tests/integration/test_source_evidence.py tests/integration/test_qualified_prefix.py tests/integration/test_study_ui_intent.py tests/integration/test_study_jobs.py::test_real_child_http_restart_exact_history_and_retry --tb=short --junitxml=tmp/nq-02b-f01/regressions.xml
python -m pytest -q tests/integration/test_sdk_bars.py::test_derived_cleanup_holds_native_owner_heavy_until_close tests/integration/test_sdk_features.py::test_feature_caps_and_large_missing_range_are_bounded tests/integration/test_sdk_features.py::test_native_overrides_mismatches_and_empty_request --tb=short --junitxml=tmp/nq-02b-f01/edge.xml
```

Same PR35; один final required Windows/Linux CI на fix HEAD, один status read без
polling/artifacts. **F01 NEEDS FIX до незалежного focused delta closure**; self-tests/CI
не закривають finding. G01/object-source acceptance CLOSED, qualification card unchanged.
Без merge/PO activation/Study pilot. Нижче — original integration receipt/history.

Branch `feat/nq-02b-qualified-evidence-integration`, окремий clean checkout `nq-02b`.
Base — GitHub-verified main/PR34 merge `3d0aaf67fc5e74a5bb6936eb2515fd785cc9b62a`.
Рекомендація6.1 Sol High/Standard, R2; поточна сесія GPT-6.2.
NQ-01/PR33 accepted; NQ-S01 independent PASS, G01 resolved для exact object.
[Portable acceptance/card](../08-Pivot-20261127/NQ-S01_SOURCE_QUALIFICATION.md).

##### Реалізація та межі

Один vertical slice: accepted proof→SDK bars/features→Study preflight/prepare→client.
App-shipped3997Bcard має reviewed SHA256 anchor у resolver; довільні browser/operator
JSON/path/complete flags не реєструють proof. Немає registry/service/new database.
Exact identity/revision/manifest/source/artifacts/span та receipt-parent/acceptance/
verifier/rule/limitations перевіряються разом. Resource admission250000rows/64MiB і
existing integrity збережені; missing/wrong/tampered/stale/out-of-span → unavailable.
Production qualification стосується лише прийнятого BTCUSDT Spot2018-07-21 object.

Raw DatasetRef/manifest/pins не змінюються. Bars/features мають окремий effective ref
із повною card/record SHA та policy `published-source-complete-v1`; query hash/range
після F01 fix зберігаються окремо в stream admission, не у stable dataset identity.
Scoped unknown/excluded перемагає; covered-empty zero лише всередині proof span.
Warmup/scan bounds не можуть розширити proof; на exhaustion identity перевіряється знову.
Source-only completeness не стає market-complete/PIT або historical available_at.

Preflight повертає `quality_sha256`/`quality_scope` для selected input/range, global
catalog availability лишається unavailable. UI заморожує hash в optional StudyRequest
`quality_sha256`, session intent і same-key POST. Start, actual prepare/stream та
post-prepare admission повторно перевіряють proof до spawn. Для старих requests нове
поле відсутнє; `model_dump(exclude_unset=True)` зберігає canonical body/key. Existing-key
lookup виконується до нового admission: unresolved intents/reload/history не переписуються.

Protocol/provenance утримує full card і frozen quality identity; executor source closure
додає resolver/card bytes. Обидва старі executor file sets читаються як раніше. Backup A
зберігає proof metadata/результат; без market bytes rerun unavailable. Нових tables/schema
migration немає. Старий pending literal у raw manifest збережено.

##### Фактичні перевірки

Borrowed `pr09c/.venv` read-only: Python3.13.17/DuckDB1.4.5/32exact pins; imports із цього
checkout, `-B`. Frontend pinned modules/browser cache reused read-only, cache/output у
власному checkout. Installs/download/нового source experiment/real Study не було.

- Final resolver/secured HTTP/worker/job/intent: **50PASS** у38.90s. Tiny synthetic
  fixtures проходять реальний resolver/SDK/prepare, без `_inspect→available` monkeypatch.
  Exact bars/features, covered-empty/clipped unknown/excluded, missing/tamper/identity/
  revision/hash/gap, artifact corruption/resource caps, changed active revision,
  preflight→start/prepare/post-prepare drift/no spawn, old body/key/history і backup A.
- Окремі SDK bars/features/history regressions: **97PASS/6SKIP** у74.26s; skips — physical
  hardlink/symlink privileges restricted Windows. Existing lifecycle/intent paths покрито.
- Read-only normal resolver на accepted retained artifact: **PASS**, exact original
  revision/manifest/card, out-of-span→unknown. Source CSV/ZIP decode/ingest не повторювався,
  bars/Study на market data не запускалися; native read-only connection закрито.
- Strict client: **70Vitest PASS**. Actual backend synthetic resolver/worker response
  fixture: proof binding, result parser, intent retention, arbitrary proof JSON reject.
- Targeted browser journey: **1PASS**; actual captured synthetic preflight/result,
  frozen proof через uncertain POST→reload→same-key retry. Owned static server stopped/reaped.
- Ruff check/format109files, mypy49modules, TypeScript noEmit, production Vite build PASS.
  Existing chunk-size warning збережено; full local runner не дублювався.
- Cross-platform regression та повторний positive worker/backup:2PASS. Qualification
  card нормалізована LF; її trusted digest збігається зі staged Git blob на Windows/Linux.
  Direct accepted-object resolver після нормалізації PASS; out-of-span лишився unknown.
- Final staged repository hygiene PASS:795portable links,0broken/violations;
  whitespace check PASS. До staging checker правильно відхилив links на ще untracked
  нові документи; після додавання в index portability перевірена повторно.
- Початкові harness/order failures виправлено: explicit fixture quality argument,
  правильний revision-conflict assertion, timeframe validation до stream reservation.
  Кінцеві relevant regressions PASS; незалежного acceptance цим не заявлено.

Principal commands із checkout (Python нижче = `../pr09c/.venv/Scripts/python.exe -B`,
`PYTHONPATH=backend`); local logs/JUnit/probe receipt у `tmp/nq-02b`:

```text
python -m pytest -q tests/integration/test_source_evidence.py tests/integration/test_study_jobs.py tests/integration/test_study_ui_intent.py --tb=short --junitxml=tmp/nq-02b/targeted.xml
python -m pytest -q tests/integration/test_source_evidence.py tests/integration/test_sdk_features.py tests/integration/test_sdk_bars.py tests/integration/test_study_history.py --tb=short
python -m ruff check backend scripts tests
python -m ruff format --check backend scripts tests
python -m mypy backend
node frontend/node_modules/typescript/bin/tsc --noEmit -p frontend/tsconfig.json
node frontend/node_modules/vitest/vitest.mjs run --config tmp/nq-02b/vitest.config.mjs --configLoader runner src/api/qualifiedStudy.test.ts src/api/studyJobs.test.ts src/api/research.test.ts
node frontend/node_modules/vite/bin/vite.js build frontend --config tmp/nq-02b/vitest.config.mjs --configLoader runner
node node_modules/@playwright/test/cli.js test e2e/study-jobs.spec.ts --grep "qualified resolver" --workers=1 --reporter=line
```

Browser command виконувався з frontend. Raw ZIP/27MBoracle fixture/research runtime paths
не додавалися до product Git/build; original receipts/run001/run002 збережені.
PO Store/config/env/concurrent files, включно початковим app PNG diff, не змінювалися.

##### Delivery / STOP

Product implementation commit `6ea6e0e5147272009fa21d7d2fa1d58193c99534`;
delivery commit додає лише цей receipt і stronger test assertions, backend/frontend
implementation bytes незмінні. Додатково4drift regressions PASS: before-start,
preparing, prepared перевіряють actual spawn-attempt count0; SDK proof drift до
exhaustion завершується failed. Final TypeScript/whitespace PASS.

Один integration PR; independent focused R2 review pending. Final whitespace/repository
hygiene та actual PR/source/one-shot required Windows full/Linux portable CI — у delivery
нижче. Pending→checkpoint/STOP, без polling/default artifacts/full local runner.

NQ-02-G01 object-scoped CLOSED independent NQ-S01 acceptance. Інші profiles/dates,
rights/resources/FX/PIT/engine/PIV/MVP gates відкриті. Без merge/PO activation/Study pilot.
Review focus: authority/binding/scoped quality, frozen intent/drift, lifetime, old source
closures/backup і реальний client journey. Після acceptance наступний scope визначається
окремо, автоматичного enabling/pilot немає.
