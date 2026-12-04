#### NQ-02B — accepted evidence integration · 04.12.2026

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
із повною card, proof hash/range та policy `published-source-complete-v1`.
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
