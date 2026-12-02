#### Forex benchmark — qualification card та уточнення плану

#### Follow-up · 29.11.2026

FX-Q2: S3-first investigation; документація каналу встановлена, rights/access/cost/content inventory відкриті. FX-Q3 планувати після inventory layout; HistData fixed UTC−05 — окремий кандидат. Friday/NZD calendar та historical policy versions потребують qualification. Первинні 56-day benchmark measurements не повторювалися і не змінюються. [Sources](../04-Architecture/DATA_SOURCES.md), [OD-02/03](../02-Decisions/OPEN_DECISIONS.md), [fixtures](../04-Architecture/TESTING_AND_VALIDATION.md).

27.11.2026. **Benchmark report/value reconciliation PASS; FX full backfill NOT READY; production decoder/storage NOT QUALIFIED цим benchmark.** Стек Python/DuckDB/Parquet ZSTD зберігається. Identity/API/neutral SDK milestones не блокуються. Це документаційна інтеграція нових PO inputs, не новий дозвіл на downloads, paid access, engine installation або feature launch.

#### Provenance та факти

Вхідний незмінений звіт: `D:/projects/liqva screener/research/R3-forex-storage-benchmark-results.md`. Первинні `benchmark(1).json` / `benchmark(1).csv` прочитані повністю з раніше наданих файлів; 56 daily records /1736 полів узгоджені за parsed values, daily rows/bytes/OK hours звірені з1344 hourly entries. [Independent receipt](forex-benchmark-verification.json) містить source identifiers, report-declared raw-file SHA256, перераховані числа та межі evidence. Library raw-byte transfer був недоступний; raw-file hashes тут повторно не перевірені. BI5/Parquet/downloader source не надані; `verified=true` — твердження benchmark, не власний повторний decode/checksum proof. Повний benchmark не запускався заново.

| Claim | Фактичні результати / межа |
|---|---|
| Sample | 7symbols ×8dates ×24hours =1344objects; 2,887,377 received quote records |
| Acquisition | 758OK,583ERROR,3EMPTY_HTTP_200;3068attempts; wall≈4.793h. 53/56days incomplete;3days із24OKhours, але AUDUSD2007-06-13 має96crossedquotes/6064records |
| Nominal daily OK | AUDUSD2004-06-16 та USDJPY2026-10-28;24HTTP successes не є доказом повноти всіх ticks або continuous history |
| Error strings | 249WinError10060,212HTTP503,80WinError10054,42readtimeout;269terminal errors містять http_status503, це overlapping classification |
| Empty | AUDUSD2012-06-13,00–02UTC: empty HTTP200; причина/coverage unknown, не automatically market closed |
| Storage | BI5 13,990,058B; CSV190,769,624B; Snappy37,788,100B; ZSTD19,196,139B; minute1,169,744B/45056rows |
| Compression | ZSTD −49.20% vs Snappy, але +37.21% vs BI5. Canonical Parquet потрібний для schema/query, це не економія проти retained source BI5 |
| Sample throughput | Decode/CSV7.751s, load/validate1.922s, ZSTDwrite0.703s сумарно. Daily query timings і sampled RSS≈101.6MiB не multi-year performance/peak guarantees |
| Runtime | Benchmark Python3.12.10 / DuckDB1.5.6 /4threads /4GB; product Python3.13 / DuckDB1.4.5. Product limits/runtime не оновлювалися |
| History | Records на2004-06-16 є для всіх7symbols; earliest date, continuity та10–20+years per-pair content не доведені |

HTTP/network error не дорівнює відсутності source object. За цим receipt не встановлено причину помилок: provider limit, ISP, proxy, connection reuse або downloader behavior не можна оголошувати доведеним діагнозом. Не лікувати це автоматичним збільшенням concurrency чи зміною мови.

#### Мінімальні research checkpoints

| Checkpoint | Deliverable / exit criterion | Залежність / milestone |
|---|---|---|
| FX-Q1 — supplied results | Ця reconciliation завершена; raw BI5/Parquet verification лишається pending | OD-02 оновлено частково; не повторювати56days benchmark |
| FX-Q2 — source/channel | Підтвердити дозволений automation/bulk/export channel, terms/version і request/egress cost; порівняти підтримувані bulk options із hourly retrieval | OD-03; до online acquisition; paid/full-history потребують PO scope |
| FX-Q3 — bounded acquisition diagnostic | Після дозволеного channel — наперед заданий малий список ідентичних objects, request/retry/wall-time cap, низька concurrency; attempts/status/latency/retry recovery та sanitized settings збережені. За measured failure/no-progress — stop/circuit break. Root cause лише за доказами | OD-02/03; необхідно перед PR19 downloader qualification; не blocker local/synthetic parser |
| FX-Q4 — format/quality samples | Lawful local source fixtures із source hashes; exact scaling inclJPY, LZMA/length bounds, hour/day variants окремо, timestamp order+ordinal, crossed quotes preserved/quarantined, missing/error/closed distinct. Hourly benchmark не кваліфікує daily layout | PIV-04 PR08; tiny synthetic fixtures можуть передувати real samples |
| FX-Q5 — actual runtime sizing | Повні quality-checked сесії різних років/символів, включноJPY і calendar/DST cases; виміряти на product pins cold/warm RSS/temp/query/write. Coverage denominators explicit, claims лише для observed ranges | OD-02/07; PIV-10 PR19/PIV-12; перед budget/scale sign-off |

Перший bounded pilot EURUSD/GBPUSD і JPY reference є послідовністю qualification, не зменшенням approved7symbols/10–20+year target. За недостатніх lawful samples планувати explicit missing evidence, не вигадувати source coverage. Ця задача не виконувала FX-Q2…Q5 або market network calls.

#### Development implications

PIV-04 PR08 додає local quote decoder/calendar/quality boundary; PIV-10 PR19 — online FX acquisition лише після rights/reliability/budget gates. Reuse спільного planner/scheduler можливий, але PIV-02 crypto PR03/04 не розширюються до всього FX downloader.

Майбутній downloader має persisted per-symbol/object interval manifest: status, attempt history, hash/bytes, validation та next-retry checkpoint; atomic publication і resume failed/unverified objects без повторного завантаження verified bytes. Bounded backoff/jitter, timeout/request/concurrency caps і circuit breaker; retry не перетворює HTTP200/empty або53partialdays на complete. Coverage залежить від versioned source calendar, а не механічної вимоги24HTTP objects на кожний ринковий день. Quote records зі спільним timestamp зберігають source ordinal; invalid crossed quotes не виправляти swap/drop без evidence та quality state. Quote size не trade volume/Delta/CVD.

#### Capacity: сценарії, не виміряний budget

Нормування цього неповного sample дає≈1.106GB/year для7pairs,≈11.1/22.1GB за10/20weekdays-onlyyears. Воно упереджене gaps/date mix/file overhead і не є надійним forecast. ≈65/130days для10/20year hourly pass за observed request pace та≈36min daily168objects — сценарії поточного незадовільного run, не ETA/SLO або приймальна норма.

Crypto R3 budget250–350GB стосується canonical/cache/staging **без усіх source ZIP і backup**. Додавання provisional FX50–100GB дає300–450GB робочий envelope лише як assumption. Retained усі listed Crypto ZIP205.924GB → **≈506–656GB** до independent backup, додаткових futures datasets, retention growth та інших workloads. Нижній payload-only сценарій Crypto≈166GB +FXreserve50–100GB +allZIP≈206GB =≈422–472GB, ще без достатнього staging/reserve/backup. Не змішувати ці два рівні headroom.

PO planned500+GB після cleanup не є actual free/reserved capacity. Потрібні explicit artifact set/retention/source-ZIP policy, current free/cap/reserve та off-device backup. Existing originals не видаляти. New selective streaming source policy — окрема кваліфікована схема; benchmark не підвищує v1 cap і не авторизує full download або купівлю hardware.

#### Продовження

PR4/PR01 має independent review PASS на87b53ff; перед PR02 перевірити merge. Цей новий docs delta не входить у перевірений PR4 SHA: не домішувати його до PR4 автоматично і не губити при переході гілки. Передати через окремий невеликий docs commit/PR у VS Code за Git authorization. Після merge PR4 — окремий launch PR02; FX qualification може плануватися паралельно без повтору pivot audit. Engine/funding/margin, rights, restore та capacity gates збережені.


##### PR08A boundary · 02.12.2026

Local/synthetic decoder+calendar candidate, не rerun56day benchmark. FX-Q4 synthetic hour/day/scaling/order/quality/DST tests додають local format evidence, **real early/recent/hour/day BI5 qualification OPEN**. FX-Q5 tiny configured resource caps не production resource gate. PR08B native storage/reader integration pending separate launch; FX-Q2/03 allowed channel/rights/cost/inventory unchanged/open. [Receipt](../07-Implementation/PIV-04-PR08A.md).


##### PR08B1 boundary · 02.12.2026

Local immutable FX storage candidate, accepted decoder reused; synthetic persistence/integrity не real-source qualification. PR08B2 pinned reader separate launch. FX-Q2/03 rights/channel/cost, real-source FX-Q4 і resources FX-Q5 OPEN; FX pins/backup/restore/full-history/runtime/engine gates OPEN. [Receipt/checkpoints](../07-Implementation/PIV-04-PR08B1.md). No benchmark rerun or market downloads.
