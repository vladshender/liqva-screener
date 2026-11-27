#### PIV-01 PR01 — types, legacy reader та migration dry-run

27.11.2026. Окремий direct PO launch після Documentation PR3 merged (`7a9680d75226119dc1a944dc9cd5f0e7335c4903`); branch `feat/piv-01-pr01-identity-mapping` від verified origin/main. Candidate implementation, **independent code review pending**. Весь PIV-01 не завершено; PR02 API/client compatibility не розпочато. Merge/deploy/next milestones не авторизовані.

#### Реалізовано

- [V2 domain types](../../../backend/liqva/domain/v2.py): Instrument/SeriesIdentity; deterministic versioned canonical JSON hashes i2/s2/e2/q2; price/qty/time/ordinal serialization exact strings. Provider/venue/market/instrument/event kind/feed/source/time/numeric/schema/normalizer/spec versions не змішуються.
- Explicit UTCµs1970–2100 end-exclusive; source-date Spot2024ms/2025µs, independent Perpms, synthetic epoch ms/us, BI5 UTC hour/day offsetms+origin. Original timestamp/precision збережені; checked ns. Numeric precision≤38, context100, explicit price/qty/derived scales, overflow/inexact/nonpositive values rejected.
- Crypto Execution і integer-scaled FXQuote мають різні capabilities; quote не має executed qty/maker-side/Delta. Tiny EURUSD/USDJPY fixtures — contract tests, не real FX decoder/benchmark/execution qualification.
- [Read-only adapter/CLI](../../../backend/liqva/migration.py): existing v1 UUIDs/snapshots/selected revisions лишаються readable. Known implicit BTC mapping і legacy raw/agg exclusion мають exact profile/version scope; нові ETH/SOL/Spot/feed profiles її не успадковують. V1 modules/DTO/routes/UI unchanged.
- Bounded dry-run report: source/target identities/versions, event key mappings, conflicts/unsupported errors, validation, input/code/runtime fingerprints. No activation або v2 data artifacts; full source bytes/active pointers/saved opaque refs не змінюються.

#### CLI та межі

З CWD app, тільки для окремого offline checkpointed test copy, без активного Store:

```powershell
$env:PYTHONPATH = 'backend'
.venv/Scripts/python -B -m liqva.migration `
  --source-root tmp/piv-01-pr01-20261127/acceptance-source/store `
  --series-id 7841822b-59c0-5fc1-beb6-b4e5ac2256e1 `
  --revision-id 7c986772-4fbb-4f14-8e77-4c096453735b `
  --output-root tmp/piv-01-pr01-20261127/new-review-output
```

Ці source/revision IDs — actual tiny fixture цього receipt; output root має бути **новим** і поза source. У Git цього source store немає: його generated inputs побудовані з checked-in `tests/golden/v1` у власному ignored root. Тест `test_pinned_reader_golden_queries_and_repeatable_cli_dry_run` відтворює provisioning→CLI без research dependency. stdout/output `mapping-report.json` містить результат; exit0 лише для validation=pass, exit1 для failed mapping, exit2 для invalid CLI/output root. Failed report не є migrated dataset. `source_unchanged=null` — verification не завершилася, не PASS або mutation claim.

Ліміти: ≤10000 records, ≤31 partitions, ≤4 files/partition; SQLite≤64MiB, selected artifacts сумарно≤64MiB, manifest≤1MiB; DuckDB128MiB/one thread/no spill. Physical Parquet schema перевіряється до int casts; fractional source IDs не truncates. Unknown legacy versions/identity extras/schema або unavailable/corrupt references → fail, без fallback. OS writer lock спільний з чинним Store протягом читання/validation; SQLite ro/immutable тільки без WAL/SHM/journal. Не видаляти sidecars заради запуску — потрібен належний stopped/checkpointed test copy. Native handles закриваються до release lock; reader після context exit відхиляє нові reads.

Rollback тут означає **відсутність activation**: source v1 artifacts/revisions/IDs не переписувалися, pinned query повторно дає попередній golden result. Це не реалізація durable v2 restore/pins або migration activation. Existing Store contention може append sentinel у writer.lock до своєї невдалої спроби lock; тест відокремлює цей відомий contender metadata write від immutable DB/artifact facts. Сам reader writer.lock bytes не змінює.

#### Фактичні перевірки / evidence

| Команда / перевірка | Результат | Evidence |
|---|---|---|
| `.venv/Scripts/python -m pytest -q tests/unit/test_v2_domain.py tests/integration/test_migration.py tests/unit/test_domain.py tests/integration/test_bars.py` | **81 PASS /2 SKIP**:65newcases +18legacy domain/bar cases;2physical symlink cases skipped через Windows privilege | Source tests, full receipt нижче |
| `.venv/Scripts/python -B scripts/check.py --receipt tmp/piv-01-pr01-20261127/checks-final.json` | **PASS**: pip check, Ruff check/format, strict mypy17modules,132pytest PASS /2SKIP,20Vitest, build,7actual-loopback Playwright; owned child stopped/reaped | [Actual commands/stdout/stderr](checks.json) |
| CLI вище з acceptance-output-final root | **exit0 / PASS**,7events mapped; identical repeat; pinned revision7c986772… з active6b6331c6… не змішуються | [Mapping report](dry-run.json) |
| Before/after SHA256 source/inbox | **16/16 byte-identical**; control DB, artifacts, source ZIP/qualification/originals unchanged; golden first-minute volume0.70000000/delta0.30000000; source IDs unchanged | [Integrity + runtime/input/code evidence](dry-run-integrity.json) |
| Self-review | Only additive v2/migration code and new tests; v1 golden sources/modules/API/frontend/dependencies/workflows unchanged. Scope/precision/capability/lock/containment/error handling reviewed; no future module skeletons | [Exact source/input/lock hashes](source-identification.json) |

Self-review red→green: UTF-8 manifest byte gate тепер використовує SQLite length(BLOB), control.sqlite3/writer.lock проходять contained-path resolve. Повторний full runner обґрунтований цією code correction; initial receipt/source state лишається у першому commit і ignored tmp. Windows2SKIP — лише physical symlink creation, яку OS не дозволила для fixture; actual symlink cases перевіряє Linux CI, їх не оголошено Windows PASS.

Full runner має один inherited Starlette TestClient deprecation warning (httpx/httpx2); dependencies не змінювалися. Немає engine install, live/network market calls, history download, benchmarks/scheduler, user DB access або data migration. Unit/migration fixtures synthetic/offline; тести не доводять market fidelity, масштаб, реальні source rights чи trading utility. Standard hygiene/final staged diff та CI з exact delivered SHA фіксуються в PR; historical receipts не перегенеровуються.

#### Наступний gate

Independent code review лише PR01. PR02 має окремо додати API/client v2 compatibility; multi-symbol ingestion, BI5 decoder/calendar qualification, durable shared v2 artifacts/pins/restore та engine/FX execution/Journal залишаються своїм milestones. Поточний v1 runtime не приймає new identities і зберігає BTC-only semantics. Не називати весь PIV-01 Completed або engine/MVP READY.
