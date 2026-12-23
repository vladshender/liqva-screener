#### Local operations, security, backup & recovery v2

#### OBS-01 — локальні diagnostics

OBS-F01: `app_lifespan_ready` означає ASGI initialization, **не socket listening**. `server_failed`, stage=startup, reason=server_bind_failed — server не зміг bind (перевірити, чи вже зайнятий configured loopback port); diagnostic потрапляє у чинний file sink до lifespan shutdown. Framework payload/messages не друкуються. Other framework failures — server_error; early nonzero startup exit — server_startup_failed у safe stderr. Integer exit status/owner cleanup збережено, exit0/help не failure, interrupt класифікується окремо; raw Uvicorn error output не повертається.

Stdlib events: INFO за замовчуванням, explicit DEBUG через `$env:LIQVA_LOG_LEVEL='DEBUG'` у PowerShell або `LIQVA_LOG_LEVEL=DEBUG` у shell перед чинною app/FX CLI командою. Один UTF-8 JSONL sink `<owner-root-parent>/<owner-root-name>-logs/events.jsonl`, наприклад `data/runtime-logs/events.jsonl`; не всередині Store/FX root. File writer відкривається лише під чинним owner та закривається до його release. Offline FX використовує свій `--owner-root`; app FX reuse app owner/sink. Ранні/busy CLI failures можуть бути stderr-only. Один fixed file/owner, active10MiB +3archives (до40MiB на configured owner, без session/PID files); record ≤4096ASCII bytes. Stage events лише validated/rename/pre-commit, без per-row progress. Logs excluded з Git та чинного root-scoped backup closure; не обирати backup destination як owner/log directory.

Знайти request: response `X-Request-ID` / existing error request_id → `Select-String -LiteralPath data/runtime-logs/events.jsonl -Pattern '<request_id>'`. Для FX/manual-sync — operation_id із log (manual-sync ID збігається з API); grep/Select-String також перевіряє3rotated archives. Поля: UTC timestamp, level/event/module, PID/version, UUID IDs, stage/reason, monotonic duration_ms, доступні rows/status. HTTP не логить URL/query/body/headers/cookies. Exceptions — type і до8sanitized module/function/line frames, без message/locals/source payloads; DEBUG не змінює allowlist. Failed/succeeded/cancelled/interrupted відрізняються; busy/invalid CLI stdout не отримує traceback. CLI stdout лише existing result JSON, logs stderr/file. Sink setup/write/rotation/disk-full failure → bounded fixed stderr warning (≤1/60s), original result/cleanup unchanged. Logs не є immutable evidence або самостійною performance qualification.

Tiny offline приклад без PO data: `python -m pytest tests/test_observability.py -q` перевіряє synthetic import success/cancel/failure/interruption, secret sentinels, ID correlation, rotation і injected disk failure. SDK/research/engine/інші CLI поки не instrumented; додають цей самий event interface у власних slices. Logging/redaction acceptance — focused review після required Windows/Linux CI.

27.11.2026 · Accepted target; поточний launcher/security лишилися без змін. Windows local-first, один користувач, без нових paid services/deployment. Repo `app`, frozen research sibling не build dependency.

#### Runtime / permissions

Current pins і installed notices лишаються baseline; нові engine/SDK/codec dependencies проходять isolated qualification і окремий product PR. Python child worker не отримує browser cookies/bootstrap token у environment/logs. Локальні trusted Python стратегії можуть виконувати довільний код із правами користувача: process isolation обмежує fault/resource lifecycle, не права ОС. Не запускати неперевірені third-party strategies через UI як «безпечний sandbox». Notebook/strategy registration лише operator-approved roots, immutable code hash і явне trusted_code acknowledgment один раз для версії, а не повторні погодження кожного run.

Зберегти loopback127.0.0.1, exact Host/Origin, same-origin bundle, single-use bootstrap, HttpOnly SameSite session, CSRF writes, CSP, bounded request/response, no arbitrary URL/path/SQL. Download adapters мають allowlisted host/template, redirect policy, timeout/retry/rate limits і max bytes. Не дозволяти API proxy URLs, shell commands, raw Python text execution чи filesystem path selection із неперевірених payloads. API paths повертають artifact IDs, не secrets/local absolute paths.

Secrets/notes/code payloads/cookies не логувати. Structured logs: job/run/dataset IDs, duration, rows, errors, sanitized config; bounded rotating logs. Journal free text escaped, screenshot raster only (PNG/JPEG) із MIME/signature/byte/pixel limits, random managed names, no SVG/HTML/path traversal; attachments immutable/hash referenced. CSV export нейтралізує formula prefixes у free text, exact numeric JSON лишається без втрати.

#### Daily sync

API-UI-02A30.11.2026 additive candidate: `--manual-sync-config <operator-local-json>` реєструє manual HTTP config без loop/startup download/output init. Existing `--sync-config` automatic behavior незмінний; manual/automatic calls share actual Store.heavy. [API contract](API_SPECIFICATION.md#api-ui-02a--manual-historical-sync-v1), [receipt](../07-Implementation/API-UI-02A.md). Default unconfigured, disabled config permits only plan; owner binding validated без progress writer. Owner control.sqlite3 має additive version1 sync ledger (v1 import/user_version unchanged); GET не створює output/progress DB. Accepted/running після owned restart → interrupted, no relaunch. Shutdown cancel+join перед Store.close. Terminal ledger persistence failure logs лише sanitized code, блокує подальший manual admission до restart; uncertain persisted operation reconciles interrupted, не fake success. No scheduler registration, actual operator activation або downloads у delivery. Backup/settings/pin HTTP mutations і UI-R04 окремо; restore qualification ledger поза цим slice.

28.11.2026 reconciliation: PR04 independent PASS на `d5895df`, F01 CLOSED; PR7 merged `63f1088`. Implementation slices accepted; scheduler/physical-console/real-source/resources gates відкриті. PR05 [pin CLI/receipt](../07-Implementation/piv-03-pr05/README.md) працює лише з existing separate marked v2 root. Metadata existence не означає local availability; verify/facts перевіряють exact pinned bytes без active/latest fallback. Additive pin tables не змінюють user Store/sync progress. Native operations утримують actual owner/heavy/v2 writer до cleanup. Ніякого GC/deletion, backup/restore або task registration у PR05; PR06 лишається окремим gate. Наступний PR04 candidate paragraph — historical launch description.

PR04 implementation candidate: [operator usage/receipt](../07-Implementation/piv-02-pr04/README.md). `python scripts/historical_sync.py plan|run|retry|task-install|task-remove --config <explicit-json>`; task commands default preview, actual install/remove лише `--apply`, не виконано під час delivery. Default config disabled; app opt-in `--sync-config` використовує той самий service і existing Store.heavy. Headless бере actual app `<owner_root>/writer.lock`, не відкриває legacy DB; separate v2 root прив'язаний до owner у progress metadata. Busy → explicit owned result/retry. Verified objects default no-op; corrected checksum лише через explicit refresh і PR03 conflict policy. Daily/monthly availability, persisted backoff/server cooldown і coverage=unknown — у receipt. Наступний абзац описує збережений PR03 offline tool.

PR03 operator-only offline entry: `python -m liqva.crypto_ingest ingest ... --output-root <explicit-new-root>` та `verify --root ... --series-id ... --revision ...`; [повні команди/limits](../07-Implementation/piv-02-pr03/README.md). Marked separate root, OS writer lock охоплює весь native lifecycle; не відкривати новий root через v1 app Store. Nonempty unowned/v1 root відхиляється до SQLite open; output/source containment і link/reparse guards збережені. No scheduler/download task створено.

PR03 лишає baseline admission limits:768MiB native memory,4GiB spill,20GiB root cap (95% admission threshold),2GiB free floor; parser2GiB ZIP/20GiB expanded/64KiB line/oneCSV/200×ratio,10Mrow ceiling. Conservative scratch projection source expanded×12 + prior series rows×1024 повинен вкладатися у spill/cap/free policy; тому великий місячний архів може бути відхилений. Caps не підняті. Actual checks під час batches/after each day доповнюють native spill cap; це не OS filesystem quota або гарантований process RSS ceiling.

Failure/cancel/process exit залишає old pointer або complete new snapshot; unreferenced renamed revisions і crash stages не активуються, автоматичного GC немає. Clean failure прибирає лише own UUID stage, startup marks unfinished jobs interrupted. `verify` перевіряє pinned artifacts без fallback. Rollback PR03 — читати попередній explicit revision; user app продовжує v1. Activation/restore/GC — окремі slices. Windows flush+rename/process-kill перевірки не є power-loss/device-failure qualification; Linux також fsync directories. No user originals cleanup.

Windows Task Scheduler — проста локальна інтеграція, не Cron/Kubernetes. Run only completed UTC intervals; source publish lag має retry availability, не fixed guaranteed hour. Persist due range/checkpoints; при next boot manual/headless sync робить catch-up bounded chunks. Offline/network error відрізняється від source gap/calendar closure. Один writer/heavy slot; другого owner не запускати паралельно. Headless task використовує той самий root/config і не потребує interactive browser auth.

Скрипт/Task registration PIV-02 має бути opt-in install command у VS Code delivery; цей аудит його не створював. Default proposed schedule — щоденна перевірка після boot/user logon плюс щоденний task з retry; конкретний час змінний setting, поки availability lag не виміряно. Daily/monthly corrections refresh hashed manifests, не silently rewrite pinned research. Allowlisted public calls лише; authenticated paid FX bulk route заблокований до budget/channel gate.

FX acquisition reliability: за [benchmark qualification card](../08-Pivot-20261127/FOREX_BENCHMARK_INTEGRATION.md) майбутній PR19 має persisted per-symbol/object interval states, attempts/hash/validation/next retry, bounded backoff/jitter/timeouts/concurrency та circuit breaker; verified objects не скачуються заново, unresolved errors/empty не стають complete/closed. Спільний writer/scheduler і atomic publication зберігаються; PR04 crypto planner не є дозволом реалізувати FX online route.

#### Disk policy

Actual baseline D free≈207.9 GB; C≈748 GB, measured once, не резервований volume і не доказ двох незалежних physical drives. Forecast raw130.244 GB безForex/versions/backup. All source ZIP+raw≈336.17 GB. Не планувати full download на D без окремого budget/preflight. Selective streaming download→canonical може зменшити scratch, але provenance/old-version retention мають бути погоджені технічно й реально забезпечені. Існуючі historical originals не видаляти.

Admission uses current free bytes, configured cap/reserve, retained canonical+derived+run artifacts, current job temporary estimate і aggregate reservations. 20 GiB v1 cap лишається до explicit config migration, не піднімати до довільного1TB. Диск stop до publication залишає old snapshot; interrupts не видаляють committed files. Storage settings показують active/pinned/cache/staging/backup usage окремо. Cache purge лише unpinned recomputable artifacts; revision GC — reference reachability + preview, не «старше7 днів».

FX sizing update: Crypto250–350GB +provisional FX50–100GB →300–450GB working envelope **без усіх source ZIP/independent backup**. Збереження всіх listed Crypto ZIP205.924GB додається окремо:≈506–656GB до backup/retention growth/extra futures. Це assumptions, не measured admission. PO500+GB після cleanup — planned, не поточний reserve. FX sample1.106GB/year не є qualified full-history forecast; pins/cap/reserve/retained artifact set перевіряються окремо.

#### Backup / restore

PR06 implemented candidate: [service/CLI/receipt](../07-Implementation/piv-03-pr06/README.md), versioned `liqva-scoped-backup-v1` repository. Actual scopes: legacy control metadata + crypto-v2 metadata/manifests/pins + optional sync progress/validated settings; B selects retained crypto-v2 series, other market refs remain external. Restore uses new empty wrapper `owner/market`, explicit owner rebinding, disabled sync settings та interrupted/retry jobs. Retention/source GC preview only, no deletion or activation. Existing20GiB/4GiB/2GiB caps preserved; DB64MiB/manifest1MiB (E3-YEARS-01: manifest знімка4MiB)/10k records/refs. Local/CI qualification та boundaries у linked receipt; independent review pending, PIV-03 In Progress.

Чинний scope задає [PO-P09 — Backup scopes та recovery policy](../02-Decisions/2026-11-28_Backup_Policy.md), Approved28.11.2026; попередня вимога включати market bytes у кожний основний backup superseded. **A:** application/research state, saved results/user artifacts/Journal/settings/code versions і manifests/pins/source hashes; market ZIP/CSV/canonical Parquet/recomputable caches виключені. **B:** окремий opt-in snapshot normalized market history з metadata/reference closure, initial full для declared scope і incremental reuse new/changed files при наступних запусках. Наявні source ZIP/originals не видаляти. Classification задається artifact semantics, не extension: research-output Parquet може бути required application artifact.

Consistent backup: publication quiesce під actual owner/heavy → SQLite online backup із WAL-consistent point → required artifact closure відповідного scope → hashes/version manifest → verification → atomic publication. Не копіювати працюючий SQLite як звичайний файл. Required application refs і excluded external market refs мають бути різними; missing required artifact invalid, excluded market bytes не роблять A invalid. A не вимагає повного читання market history; B зберігає actual data та origin revision metadata/shared references, без дублювання unchanged bytes. Partial backup/transfer не отримує success marker.

Restore тільки у **новий порожній root**, без overwrite або automatic activation/sync/task startup. A відновлює власні дані/metadata навіть без market files; input availability та exact rerun лишаються окремими unavailable/pending states. Pins/IDs не переписуються, active/latest не fallback. B окремо доводить data restore actual old/new pin facts/reference graph. External re-download не є proof original bytes. Future full-run restore також потребує code/environment/spec/run/journal artifacts; не заявляти його за data-only tests.

##### STUDY-SCALE-02A · необхідні файли історії в Backup A

`liqva-scoped-backup-v1` підтримує старі empty/v1-only snapshots і змішану
історію. Для кожного committed streamed run інвентар із SQLite вимагає
run manifest, source snapshot і всі три codec files, включно з порожнім
completion marker. Orphans і stages поза snapshot. Create, verify і restore
відхиляють відсутній, змінений чи linked required file. Restore у новий owner
root зберігає обидва формати й дозволяє читати streamed pages за тим самим UUID
без вихідних market bytes. Для exact rerun потрібні окремі qualification evidence.
[Перевірки й вимірювання](../07-Implementation/STUDY-SCALE-02A.md)

Для 02B2 Backup A перевіряє точну відповідність tagged succeeded job
і format-2 run за UUID, request та retained evidence. Restore в новий owner
читає змішані v1, 02A і worker-run artifacts. Snapshot охоплює committed
history і job ledger. Stages та файлові orphans обліковуються в admission
вихідного Store. Active jobs у відновленому ledger переходять в interrupted.
[Перевірки змішаного restore](../07-Implementation/STUDY-SCALE-02B2.md)

Ручна filesystem копія та майбутня кнопка server→PC — різні delivery boundaries; remote transport/UI — окрема задача. Старий valid backup не прибирати до завершення й перевірки нового на фактичному destination; retention має зберігати bytes, reachable з інших snapshots. Source GC лише preview у PR06; safe backup pruning лише за explicit qualified policy. Same-disk copy не покриває втрату physical disk; actual off-device destination/retention/capacity — OD-01. Network/cloud backup/task registration не вмикаються цим рішенням.

Corrupt/missing market revision → explicit unavailable без silent latest; збережені research outputs/Journal після A restore доступні незалежно від можливості rerun. Pending jobs після restart не стають succeeded; stage cleanup лише app-owned UUID paths під verified root. Research/root/source directories не cleanup targets. Preserve rollback v1 read-only root; process-kill tests не доводять power-loss durability.

#### Workflow

Issue → small branch/PR → code+relevant tests+self-review → independent review → authorized merge. Work робить docs/research/PoC, продукт — VS Code. Цей pivot authorization дозволяє documentation reconciliation і isolated experiments, не product implementation/commit/push/merge. New launch після Final Audit. No global config/Windows permissions changes. Tests use isolated temp roots і не той root, де PO досліджує/імпортує дані. Public source tests не робити blocking network CI.

Daily owner: активний app сам планує due sync через той самий service; headless task при зайнятому root повідомляє owned-by-app і завершується. Коли app закритий, task набуває lock і виконує planner. Це не обходить writer lock і не потребує відкритого scheduler HTTP endpoint. Після одночасного boot обраний lock owner робить persisted catch-up.
