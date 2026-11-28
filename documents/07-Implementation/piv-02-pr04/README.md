#### PIV-02 PR04 — Archive Planner & Headless Historical Sync

28.11.2026 · Branch `feat/piv-02-pr04-historical-sync`, baseline/main `7d1fc065e0007137f0e3c3656edf938fed0fe5fa` (PR6 merged). Прямий PO launch дозволяє implementation/tests/commits/push/PR/required CI. **PIV-02 In Progress; PR04 candidate для independent review.** Merge/deployment, реєстрація task на машині PO, market downloads, FX, pins/restore та engine не виконуються. PR03 F-01 закрито independent PASS на `e0bccb7c49113bea0dd1cd9721961832512e21da`; прочитано companion `research/operations/piv-02-pr03-review-20261127/sigint-rereview-20261128/FINAL_REVIEW.md`. Historical PR03 JSON receipts незмінні.

##### Реалізація та ownership

`liqva.historical_sync.Config/plan/sync_owned/run` — один service для app/headless. Шість identities BTCUSDT/ETHUSDT/SOLUSDT × `spot`/`usd_m_perpetual`, explicit `header`/`no-header` PR03 profile. Нового parser/writer немає: downloaded ZIP → SHA256/checksum document → `ArchiveSource` → existing PR03 `ingest`/atomic publication. У PR03 verifier додано optional shared Control: refresh тепер спостерігає той самий deadline/cancel і detach/close native під lifetime lock. Parser/writer/publication, v1/v2 DTO/readers, UI та dependencies незмінні.

`liqva.ownership.acquire` винесено з `Store`: той самий `<owner_root>/writer.lock`, OS lock byte0 на Windows / flock на Linux. Headless утримує його весь run без відкриття legacy SQLite. App утримує writer протягом lifespan; `AppSync` використовує саме `store.heavy`, спільний із legacy imports/queries, і перевіряє due work без нового HTTP endpoint. App із opt-in config отримує worker; без config sync disabled. Busy owner → `owned_by_app_or_headless`, exit2/retry; app heavy busy → `heavy_busy`, без download. `sync.sqlite3` прив'язує separate v2 root до exact canonical owner root; інший owner відхиляється. Locks у різних roots не називаються shared.

Shutdown/cancel утримує heavy/owner до повернення синхронного PR03, native close, temporary-directory cleanup і SQLite close. SIGINT використовує незмінний lock-free request handler PR03 та joined dispatcher; app shutdown cancel/join worker перед jobs/store.close. Між processes не передається threading.Lock або DB connection. Direct PR03 CLI залишається offline operator tool; scheduler працює через PR04 command.

##### Plan, progress та acquisition

Range `[start,end)` — явні UTC dates, до10000days; максимум6unique instrument/market pairs. Dry-run не відкриває roots і не робить network calls; availability `unprobed`, coverage `unknown`. Завершені повні місяці → monthly, решта завершених днів → daily; current UTC day не планується. Daily selection зберігається між runs/розширеннями range, verified monthly прибирає повторні daily requests. Verified archive означає integrity/publication, **не complete executions coverage**.

Лише `https://data.binance.vision/data/{spot|futures/um}/{daily|monthly}/aggTrades/...zip[.CHECKSUM]`, без credentials/proxies/arbitrary URL. Redirect destination перевіряється до request і мусить зберігати exact object path; максимум3redirects. Спочатку checksum; його404 не доводить відсутність ZIP: bounded HEAD перевіряє archive. Лише ZIP404 перемикає monthly на daily, без monthly body download. Timeout/offline/429/503 не стають availability gap. Офіційний [Binance public-data README](https://github.com/binance/binance-public-data#checksum) описує paired CHECKSUM і можливі archive corrections; фактичний publish hour не hardcoded.

HTTP timeouts1…30s; no immediate retry loop. Object attempts1…10, exponential persisted backoff60s…24h, HTTP Retry-After seconds/date враховується до24h. 429/503 зберігає також server cooldown між runs; поточний run припиняється. Одна спроба може містити checksum/ZIP або checksum/HEAD, кожний із bounded redirects. Defaults: max1object/run,300s cooperative deadline,10s socket timeout,64MiB ZIP; explicit caps не вище existing2GiBZIP. Deadline перевіряється між network chunks/ingest checkpoints; native call/socket cleanup може додати latency до завершення, ownership не відпускається завчасно. Existing768MiB/4GiBspill/20GiBroot/2GiBfloor, expanded/line/ratio/row caps PR03 не піднято. Temporary ZIP перевіряє окремий filesystem free floor і output admission; не зберігається як valid source до повного download+checksum. No process-RSS/physical-disk quota claim.

`sync.sqlite3` містить object key/state/attempts/next_retry/reason/hash/series/revision, SQLite FULL/WAL. Running після restart → interrupted/retry; success лише після committed PR03 і actual cleanup. Crash після publication до sync checkpoint повторює PR03 safely/no-op. Verified objects default не скачуються й не ingest-яться повторно. `refresh_verified=true` після next_retry перевіряє checksum; unchanged checksum → existing verifier, changed → PR03 conflict policy. Conflict/checksum/schema/cap failure → `blocked`, old active/revisions збережені; explicit `retry` лише re-arms конкретний failed object і не змінює facts. Unknown лишається unknown, registry не є research pins/coverage qualification.

JSON stdout receipt: effective config, UTC observation, status, attempted count, processed/deferred object states, attempts/next_retry/reason/hash/revision та `coverage=unknown`. App тримає latest receipt у worker і persisted per-object progress у v2 metadata. `ok`/`bounded` exit0, `retry`/`attention`/busy/failure exit2; bounded означає chunk завершено, а не весь range complete. Retry command exit0 лише підтверджує re-arm.

##### Operator usage

Зберігати personal config поза Git, наприклад `data/sync-config.json`. Це disabled приклад; конкретні roots/range/variant/limits задає оператор. `owner_root` має точно збігатися з actual app root (`LIQVA_DATA_ROOT`, default absolute `app/data/runtime`); v2 root окремий і не відкривається через legacy HTTP reader. End date exclusive, не rolling future backfill без меж.

```json
{
  "owner_root": "D:/projects/liqva screener/app/data/runtime",
  "output_root": "D:/projects/liqva screener/app/data/historical-v2",
  "start": "2025-01-01",
  "end": "2025-01-03",
  "instruments": [["ETHUSDT", "spot", "no-header"]],
  "enabled": false,
  "max_objects": 1,
  "max_seconds": 300,
  "timeout": 10,
  "max_download_bytes": 67108864,
  "max_attempts": 5,
  "retry_seconds": 300,
  "refresh_verified": false
}
```

```powershell
.venv/Scripts/python -B scripts/historical_sync.py plan --config 'data/sync-config.json'
# Лише після operator opt-in enabled=true та відповідного download scope:
.venv/Scripts/python -B scripts/historical_sync.py run --config 'data/sync-config.json'
.venv/Scripts/python -B scripts/historical_sync.py retry --config 'data/sync-config.json' --object-key 'ETHUSDT/spot/no-header/2025-01-01'
# Preview за замовчуванням, без системної реєстрації:
.venv/Scripts/python -B scripts/historical_sync.py task-install --config 'data/sync-config.json' --hour 6
.venv/Scripts/python -B scripts/historical_sync.py task-remove --config 'data/sync-config.json'
# Окремий operator opt-in для фактичної install/remove: додати --apply.
# App із тим самим config, existing launch setup/PYTHONPATH=backend:
.venv/Scripts/python -B -m liqva --open --sync-config 'data/sync-config.json'
```

Task action використовує exact interpreter, absolute wrapper/config paths та WorkingDirectory=app; wrapper сам встановлює import path, без ambient PYTHONPATH/browser session. Windows argument quoting підтримує пробіли; PowerShell literals екранують apostrophe. AtLogOn + daily trigger, StartWhenAvailable, IgnoreNew; без `-Force` overwrite existing task. Task install вимагає Windows + enabled config + `--apply`. Цей delivery тестує registration/removal через mock subprocess; **реальний task не реєструвався і OS Task Scheduler execution не qualified**.

##### Actual checks та self-review

Tests працюють тільки з isolated roots і generated tiny ZIP/mock HTTPS; реальних Binance payloads цей delivery не завантажує. Existing PR03 signal regression залишається у full suite. Self-review: exact product diff, lock reuse/cleanup, checksum/redirect limits, interrupted publication і Git hygiene. Виправлено два verification gaps: старий migration test очікував sentinel append contender-ом (тепер перевіряє незмінність lock bytes); unchanged-checksum verifier отримав shared Control/deadline із native lifetime cleanup. Це не independent PASS. Initial failure та проміжний full PASS до verifier change збережено окремо в ignored `tmp/piv-02-pr04-20261128/`; final checks після останньої code change наведені нижче.

Actual commands/results: `.venv/Scripts/python -m pytest -q tests/integration/test_historical_sync.py tests/integration/test_crypto_ingest.py tests/integration/test_crypto_sigint.py --tb=short` — **129 PASS**,33.55s. `.venv/Scripts/python -B scripts/check.py --receipt tmp/piv-02-pr04-20261128/checks-final.json` — **exit0/PASS**, pip/Ruff/format46files/mypy21modules, **266 pytest PASS /2 SKIP**,41Vitest,8Playwright,build,actual loopback і owned-child stop/reap PASS. Два local SKIP — physical symlink privilege, не приховані failures. [Незмінена копія actual full receipt](checks.json), [source fingerprints та baseline comparison](source-identification.json). Existing76product/test/tooling/dependency/workflow blobs незмінні; intentional existing changes — app entry/lifespan, Store lock extraction, verifier Control, migration lock-metadata assertion. Protected frontend/goldens/locks/workflow/AGENTS unchanged.

Final standard `.venv/Scripts/python -B scripts/repository_hygiene.py --check` — exit0/PASS:385tracked files,320portable links,16ignore probes, violations0. Cached/worktree whitespace checks exit0; усі24source fingerprints збігаються зі staged Git blobs, unstaged changes0. Actual hygiene JSON збережено в ignored `tmp/piv-02-pr04-20261128/repository-hygiene.json`. Exact final SHA/PR/remote Windows full + Linux portable CI results записуються у PR і фінальному звіті після commit, без self-referential SHA у цьому receipt. Full local runner після docs-only updates не повторюється; незалежний review ще не виконаний.

##### Rollback та відкриті gates

Disable config/remove app `--sync-config`; opt-in uninstall через той самий task-remove `--apply` лише оператором. Повернення до baseline code після review — звичайний окремий revert, без reset/history rewrite. Existing app/v1 Store/API не мігрувалися. Зберегти v2 revisions, progress і originals; previous explicit PR03 revision читається `verify`, без automatic activation/fallback/GC. Failure не потребує відновлення User Store, бо headless відкриває лише його writer.lock.

Open: independent PR04 review; actual Windows scheduler/console Ctrl+C acceptance; real-source6profiles/monthly content і rights; production-volume/RSS/temp/throughput/capacity; power-loss; durable research pins/backup/restore; historical specs/funding/fees/margin; FX та engine. Synthetic success не закриває жоден із цих gates. **STOP для independent review; PIV-02 не Completed.**
