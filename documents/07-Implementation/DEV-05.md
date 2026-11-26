#### DEV-05 — Exact bars та segmented CVD, 26.11.2026

Branch `feat/dev-05-exact-bars`, parent DEV-04 `bef01eb`; implementation SHA: `git log --grep='complete DEV-05'`. Self-reviewed local, remote/PR/merge відсутні.

Canonical sorted facts → fixed 1440 minute accumulators → 1m/5m/15m immutable Parquet у тому самому atomic commit. Decimal context100/traps для сум і p×q, checked DECIMAL38 casts; authoritative division лише Python Decimal100, scale12 HALF_EVEN для response. OHLC tie order numeric ID; parents використовують nonempty covered children, unknown/excluded child робить усі totals null. Raw execution count і agg message count окремі. Qualification і Perp mask застосовуються до slots; standalone Spot незалежний.

Pinned bar service читає explicit derived files з snapshot, bounded TF/range і shared heavy slot; CVD обчислює prefix від UTC day або внутрішнього manual anchor. Segment ID залежить від series/revision/TF/algorithm/mask/anchor/start, viewport його не змінює. Covered zero продовжує CVD; gap/exclusion reset із partial_start. Query deadline30s interrupts native connection, release після close. Старі DEV-04 snapshots без bars потребують повторного import; вони не перетворюються мовчки на zero/готові bars.

#### Перевірки та self-review

`.venv\Scripts\python scripts/check.py --receipt documents/07-Implementation/dev-05-checks.json` — PASS: **42 pytest**, Ruff lint/format, strict mypy, pip check, frontend tsc/Vite/Vitest та foundation browser smoke. [Receipt](dev-05-checks.json), [exact actual fields / artifact hashes](dev-05-bars.json). Незалежний oracle — незмінені `tests/golden/v1/expected_bars.json`, `expected_quality.json`; golden hashes не змінювались. Додано complete-empty child OHLC, high precision понад Decimal default28, overflow, resampling, prefix replay cutoff, midnight/manual anchor semantics, Perp/Spot isolation, immutable old snapshot та CVD pagination.

Self-review: no float/SQL division, 4096-row native fetch batches, fixed accumulators, authoritative values до display boundary, query slot/cancellation lifecycle, unavailable ≠ zero. Виявлено й усунуто можливе default-context rounding від unary Decimal negation через `copy_negate()`.

Обмеження: reconciliation — лише на наявному reviewed tiny oracle; full-day raw/Kline reconciliation та PC performance ще не виконані (DEV-17A). E1/config API та paired masks належать наступним задачам. Release/utility не оголошені. Наступна дія DEV-07.
