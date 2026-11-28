#### Local operations, security, backup & recovery v2

27.11.2026 · Accepted target; поточний launcher/security лишилися без змін. Windows local-first, один користувач, без нових paid services/deployment. Repo `app`, frozen research sibling не build dependency.

#### Runtime / permissions

Current pins і installed notices лишаються baseline; нові engine/SDK/codec dependencies проходять isolated qualification і окремий product PR. Python child worker не отримує browser cookies/bootstrap token у environment/logs. Локальні trusted Python стратегії можуть виконувати довільний код із правами користувача: process isolation обмежує fault/resource lifecycle, не права ОС. Не запускати неперевірені third-party strategies через UI як «безпечний sandbox». Notebook/strategy registration лише operator-approved roots, immutable code hash і явне trusted_code acknowledgment один раз для версії, а не повторні погодження кожного run.

Зберегти loopback127.0.0.1, exact Host/Origin, same-origin bundle, single-use bootstrap, HttpOnly SameSite session, CSRF writes, CSP, bounded request/response, no arbitrary URL/path/SQL. Download adapters мають allowlisted host/template, redirect policy, timeout/retry/rate limits і max bytes. Не дозволяти API proxy URLs, shell commands, raw Python text execution чи filesystem path selection із неперевірених payloads. API paths повертають artifact IDs, не secrets/local absolute paths.

Secrets/notes/code payloads/cookies не логувати. Structured logs: job/run/dataset IDs, duration, rows, errors, sanitized config; bounded rotating logs. Journal free text escaped, screenshot raster only (PNG/JPEG) із MIME/signature/byte/pixel limits, random managed names, no SVG/HTML/path traversal; attachments immutable/hash referenced. CSV export нейтралізує formula prefixes у free text, exact numeric JSON лишається без втрати.

#### Daily sync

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

PIV-03 є prerequisite збережених research runs. Consistent backup: publication pause/quiesce → SQLite online backup із WAL-consistent point → immutable closure усіх referenced dataset/spec/code/run/journal/attachment artifacts → hashes/version manifest → verify completeness. Не робити просте копіювання працюючого sqlite-файла. Incremental backup може reuse content-hashed artifacts; не копіювати всю базу на кожний run. Частковий backup не отримує success marker.

Restore у **новий порожній root**, перевірити schema/hash/reference graph, replay known pinned run, semantic outputs та journal attachments, потім explicit activation. Немає overwrite working store. Same-disk backup не покриває втрату диска; off-device destination/retention/capacity OD-01. Network/cloud backup не вмикався і не купувався. External source re-download без підтвердження original bytes не є restore pinned version.

Corrupt/missing revision → unavailable із explanation; новий store/reimport не відновлює старі IDs/history автоматично. Pending jobs after restart → interrupted, stage cleanup лише app-owned UUID paths після перевірки resolved root. Research/root/source directories не cleanup targets. Preserve rollback v1 read-only root until migration/restore acceptance. Power-loss guarantees кваліфікувати окремо від process-kill tests.

#### Workflow

Issue → small branch/PR → code+relevant tests+self-review → independent review → authorized merge. Work робить docs/research/PoC, продукт — VS Code. Цей pivot authorization дозволяє documentation reconciliation і isolated experiments, не product implementation/commit/push/merge. New launch після Final Audit. No global config/Windows permissions changes. Tests use isolated temp roots і не той root, де PO досліджує/імпортує дані. Public source tests не робити blocking network CI.

Daily owner: активний app сам планує due sync через той самий service; headless task при зайнятому root повідомляє owned-by-app і завершується. Коли app закритий, task набуває lock і виконує planner. Це не обходить writer lock і не потребує відкритого scheduler HTTP endpoint. Після одночасного boot обраний lock owner робить persisted catch-up.
