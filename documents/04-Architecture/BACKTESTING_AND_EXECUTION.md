#### Backtesting architecture & execution contract

#### Qualification уточнення · 29.11.2026

Friday/NZD calendar specificity, dated tier changes із невизначеним effective time та intrabar-position ambiguity потребують versioned evidence і explicit unavailable/assumption behavior. Це не змінює approved strict-after FX exit, funding signs/ledger або engine ownership. [Tests](TESTING_AND_VALIDATION.md), [OD](../02-Decisions/OPEN_DECISIONS.md).

27.11.2026. Hybrid adapter architecture Accepted; конкретний production engine **Pending qualification** (ADR-P04). [PoC](../08-Pivot-20261127/backtest-poc.json) перевіряє tiny synthetic scenarios, не multi-year performance або біржову fidelity.

#### Рушій і межі відповідальності

Liqva owns immutable data, feature availability/quality, strategy ABI, run state, authoritative accounting reconciliation і statistical reports. Engine adapter owns event-driven order lifecycle/matching/positions через explicit profile. Inputs stream from canonical partitions, outputs — append-only orders/fills/cashflows plus final summaries. Не дублювати authoritative ledger двома незалежними engine і Liqva моделями: Liqva reconciles adapter ledger з Decimal oracle; відмінність — error, не silent adjustment.

PoC Nautilus1.231.0 Windows/Python3.13: FX Long/Short fills правильні; Spot CVD→Perp execution і identical repeat пройшли. Native `FundingRateUpdate` у перевіреній конфігурації не змінив balance, oracle очікує−0.50 USDT. `liquidation_enabled` відсутній у installed add_venue signature. Latest2.x docs описують інший API і settlement. Це **не доводить неможливість custom module**, але спростовує blanket «готовий Perp engine із коробки» для перевіреного1.x setup. PIV-07 обирає pinned version/custom extension лише після шести сценаріїв, margin/liquidation oracle та streaming tests. Не починати власний універсальний engine як автоматичну реакцію.

#### Run manifest та scheduler

##### PR09C — bounded built-in study jobs v1 · 03.12.2026

`/api/v2/research`: GET availability, POST preflight, POST jobs з Idempotency-Key,
GET jobs/{UUID}, POST jobs/{UUID}/cancel, GET history з after UUID/limit≤100,
GET history/{UUID}. Existing exact Host/Origin/session/CSRF/JSON guards збережені.
Strict request: server-registered native series + explicit revision + manifest SHA256,
UTCµs range, TF60/300/900, strict swing left/right1…128/side, frozen PR09A
horizons/max-delay/fixed controls/overlap. Integers — canonical exact strings.
Epoch-aligned range≤4096TF slots, lag0/warmup none, max-delay0…TF, horizons≤range.
Input≤8MiB, child output≤1MiB, execution deadline60s, cancel grace1s→terminate/reap.
Browser не задає paths/source/code/SQL/quality/output. Native coverage unknown дає
конкретне unavailable до job/child; integrity не означає eligibility. Tiny qualified
reader дозволений тільки test injection, без production fixture registration.

Один persisted job без queue, ledger/staging cap512. Стани queued→running→committing→succeeded;
queued/running→cancel_requested→cancelled; fault→failed; startup active→interrupted.
Progress stage-based: preparing/worker/validating/committing, без відсотків.
Same key+canonical frozen request повертає той самий job після terminal/restart/uncertain
POST; changed body→conflict. Ledger uncertainty блокує нові launches до owned recovery.
Parent утримує OS owner/shared heavy від admission через SDK native close, actual child
exit і publication/cleanup. Private owned SDK/history paths не release/reacquire slot.
Child — fixed trusted Python module, bounded versioned JSON/JSONL staging, без Store,
SQLite/owner, pickle, arbitrary import або stdout pipes. Parent перевіряє exit, caps,
format, hashes, protocol/input identity без повторного обчислення labels.
History row + job succeeded/run link мають один SQLite commit. Cancel serialized із
входом у committing; потім advisory і не робить committed result cancelled.
Precommit artifacts — невидимі counted orphans; postcommit fault/restart зберігає один run.
Shutdown сигналізує поточний control без ledger reads/writes, join/reap до release;
lifespan cancellation не від'єднує startup/close thread від Store, усі services закриваються.

Provenance містить concrete executor/SDK/kernel source closure, lock, prepared input/bars
hashes, synthetic/native input profile та latest-final/PIT limitations. Source drift під
час child відхиляється. Fixture inputs/environment не bundled і не є production readiness.
Backup A strict optional schema включає study jobs та actual app sync-operation tables;
restored active→interrupted, committed history читається без market bytes. Unknown-schema/
path guards збережені. React/FX/plugins/scheduler/export/GC поза scope; PIV-05 In Progress.

F-01 containment delta: parent до spawn бере `research-worker.lock`; його exclusive
Windows handle/Linux flock успадковується actual child атомарно разом із CreateProcess/exec.
Кожний app/headless owner перевіряє lease до Store/SQLite reconciliation: occupied lease→
`worker_recovery_busy`, без heavy admission. До OS registration child теж утримує lease;
тому parent death у handoff gap не дозволяє новому owner почати heavy work.
Windows bootstrap реєструє unnamed Job Object/KILL_ON_JOB_CLOSE, перевіряє inherited exact
parent process handle й закриває child job handle до kernel. Popen запускає actual CPython
interpreter зі збереженням venv, без redirector, який утримував би job handle.
Linux bootstrap ставить PR_SET_PDEATHSIG/SIGKILL і перевіряє EOF inherited parent-only pipe
після registration (parent already dead race); detection не залежить від kernel records/GIL.
PID lookup/kill не застосовується. Lease закривається OS лише після actual child exit;
parent також тримає власні handles до reap/cleanup. Lease inode не unlink/recreate.
Перший adoption legacy root з active study без containment marker→`worker_recovery_unproven`,
без автоматичного interrupted/rerun/adoption. Empty/unknown marker теж fail closed.
Backup A не переносить runtime lease, active states restore→interrupted у новому root;
strict schema не змінено. Новий concrete source closure зберігається разом із підтримкою
pre-F01 completed executor snapshots; committed studies не переписуються.

##### PR09B — completed-study history v1 · 03.12.2026

Owned `StudyHistory(Store)` приймає готовий typed `StudyResult` і provenance; той самий
OS owner та `Store.heavy`, без worker/job/API. Offline demo бере `Store`, read CLI —
той самий OS lock без startup mutations. Additive optional `study_runs` у
`control.sqlite3` (format=1, UUID, created_us, parent_id FK, kernel result_id,
manifest/output/source SHA256; UPDATE/DELETE blocked). Старі stores/snapshots без таблиці — empty history.
`research-v1/<run UUID>/{output,manifest,source}.json`; path завжди derived, без user path.
Kernel payload canonical JSON з exact strings, result_id не artifact hash.
UUID/time/parent не впливають на semantic identity. Parent — наявний immutable run.

Limits: output/manifest ≤1MiB кожний, source snapshot ≤512KiB; ≤512 run/staging
directories, ≤1536 artifact files, list ≤100/page з UUID keyset. Admission резервує
три files/directory та SQLite growth до створення artifacts. Snapshot — explicit
built-in example/kernel source closure + pyproject/requirements.lock, не Git/env/data.
Manifest фіксує hashes, actual app/kernel/runtime/numeric profile, protocol/input refs,
synthetic flag та latest-final/PIT limitation. Spec/quality — declared input refs,
не historical qualification; calendar/cost/engine — not applicable для crypto price labels.

Commit: exclusive bounded staging writes/fsync → verify → directory rename/fsync →
один SQLite insert transaction. Тільки committed rows видимі; read перевіряє format,
paths/links, hashes, identities. Precommit crash лишає невидимі orphan artifacts;
postcommit crash — readable complete run. Failed invocation прибирає лише власний
неопублікований stage; crash orphans зберігаються й рахуються у capacity, без GC.
Existing committed bytes не змінюються. Process crash proof не power-loss qualification.
Backup A strict optional schema/trigger allowlist включає весь committed research
closure; restore без original source читає результати/lineage, market refs не rerun proof.
PR09C execution/jobs і PR10 UI — наступні окремі launches; PIV-05 In Progress.

##### STUDY-SCALE-02A · історія streamed Study

Перший streamed save створює або транзакційно розширює `study_runs` у чинній
`control.sqlite3` із `user_version=1`. Рядки format=1 зберігають UUID, result ID,
SHA-256, files і parent links. Format=2 має окремий artifact ID і hashes codec
manifest/JSONL. Обидва формати мають спільний UUID key, parent FK та immutable
UPDATE/DELETE triggers. Під час заміни таблиці лише приватне SQLite з'єднання
тимчасово вимикає FK enforcement. Перед commit виконується перевірка всього
FK graph, включно з `study_jobs.run_id`. Parent може належати до будь-якого
підтримуваного формату і проходить повну перевірку.

Run лежить у `research-v2/<UUID>/`. Canonical `run.json` формату
`completed-streamed-study-history-v1` або `completed-streamed-study-history-v2`
фіксує UUID, час у microseconds, parent,
повний codec manifest із protocol/input identity і exact summaries, SHA-256
усіх трьох codec files та provenance. `source.json` містить bounded source/lock
snapshot. Run manifest SHA-256 і source SHA-256 зберігаються в SQLite. Підкаталог
`artifact/` містить оригінальні `manifest.json`, `outcomes.jsonl` та
`complete`. Повторна публікація того самого artifact ID отримує свій run UUID.

Під чинним Store owner і heavy slot admission рахує обидва формати та incomplete
і crash-orphan каталоги. Межі становлять 512 run/staging directories,
1536 artifact files і 1 MiB для run manifest. Для `source.json` версія v1
зберігає межу 512 KiB, а v2 приймає до 1 MiB включно. Нові записи мають
маніфест `completed-streamed-study-history-v2` або `completed-study-history-v2`
для формату з `output.json`. Версію для читання визначає перевірений маніфест.
Поточні рядки SQLite і каталоги обох форматів сумісні з v1 та v2 маніфестами.
Окремо враховуються codec підкаталог, пікові bytes, SQLite/WAL reservation
і глобальний Store disk budget. Exclusive stage на тому самому volume отримує
chunked exact copies із SHA-256 і fsync. Після перевірки stage публікується
directory rename, потім запис run додається одним SQLite commit. Рядки стають
видимими після commit. Власний неопублікований stage можна прибрати, а crash
orphans лишаються на диску та враховуються в admission.

[Перевірки й межі](../07-Implementation/STUDY-SCALE-02A.md)

##### STUDY-SCALE-02B1 · транспорт між parent і streamed worker

Внутрішній `run_fixture` приймає фіксований синтетичний набір під чинним
Store owner та `Store.heavy`. Поточний Study HTTP job продовжує використовувати
native evidence admission, `study-worker-input-v1` і межі 4096 bars, 8 MiB
input та 1 MiB output. Новий запуск використовує той самий canonical writer
для bars і той самий OS lease/actual worker bootstrap.

Окремі версії `study-stream-worker-input-v1` і `study-stream-worker-receipt-v1`
зв'язують точний protocol, immutable fixture refs, SHA-256/count/bytes bars
та SHA-256 збереженого source/lock snapshot. Parent передає SHA-256
оригінальних input metadata окремим аргументом actual child при spawn.
Child звіряє digest до декодування metadata, потім читає staged bars двічі
потоково, окремо для bars і `iter_swings`. Обидва читання звіряють фактичні
bytes до завершення codec. Child повторно звіряє metadata перед записом
receipt для перевіреного повного артефакту.

Stage містить фіксовані файли та ексклюзивний `artifact/`. Межі
становлять 24 576 bars, 16 KiB на bar row, 32 MiB на bars, батч до 256,
1 MiB на metadata та 2 KiB на receipt. Codec обмежує 4096 outcomes,
1024 anchors, 64 KiB на outcome row, 32 MiB JSONL та 1 MiB manifest.
До створення stage parent резервує всі bytes одночасно з 128 KiB запасу
на структуру каталогу й округлення. Загальний бюджет 128 MiB і чотири stages
включають orphans. Admission перевіряє також чинні spill/cap/free-floor
обмеження Store в ізольованому корені з фіксованим набором файлів.

Parent дає 60 с на підготовку, виконання і перевірку з порційним читанням
усередині довіреного callback. Скасування сигналізується окремим файлом.
Після 1 с grace parent примусово завершує child, якщо той ще живий.
Після reap parent звіряє оригінальні input metadata і фактичні bars,
source/lock, receipt і повний codec artifact з protocol/input IDs,
manifest, JSONL та complete marker. Callback отримує перевірені metadata
й порційне читання під owner і heavy slot. Handle закривається перед
cleanup. Запис і читання історії та job ledger ідуть чинним шляхом.
[Перевірки й межі](../07-Implementation/STUDY-SCALE-02B1.md)

##### STUDY-SCALE-02B2 · атомарна публікація streamed job і history

`StudyJobs.start_streamed_fixture` створює фіксований синтетичний job
в ізольованому Store. Тег `streamed-study-job-v1` у canonical `body_json`
задає fixture, size, batch, protocol/input refs і SHA-256 source snapshot.
Нетеговані v1 bodies та чинна DDL використовують той самий ledger, UUID,
idempotency key, FK і глобальний ліміт 512 jobs. HTTP v1 читання й cancel
доступні для v1 jobs. Колізія idempotency key між режимами дає conflict.

Parent резервує worker stage, копію codec files, run manifest, source
snapshot і SQLite/WAL scratch перед записом queued job. Bounded inventory
рахує файли чинних history та orphans під загальними межами Store.
OS owner і shared heavy slot охоплюють підготовку, actual child reap,
перевірку, публікацію і cleanup. Transport передає чинний verified stage
всередині його lifetime. Parent копіює фактичні bytes і перевіряє їх після
rename. Перехід у committing визначає момент, з якого cancel і deadline
мають advisory значення.

Format-2 run manifest додає execution evidence для transported fixture.
Вона зв'язує job UUID, canonical request, prepared input SHA-256,
фактичні bars SHA-256/count/bytes і retained source/lock. Той самий SQLite
commit додає immutable run і умовно переводить відповідний committing job
у succeeded з FK на новий UUID. Active rows після restart або restore
стають interrupted. Файлова публікація до транзакції може залишити
невидимий orphan, який далі займає місце в admission. Fixed fixture можна
відтворити з retained source для відповідного середовища.

[Verification, Backup A і межі](../07-Implementation/STUDY-SCALE-02B2.md)

#### Run identity і worker ownership

Run identity: type Event Study/Backtest, immutable code+dependencies lock, parameters, signal/execution dataset refs, quality/spec/calendar revisions, timeframe/bar basis, engine/adapter version, execution/fee/funding/margin/conversion policies, initial account state, seed, statistical protocol, OS/numeric profile і output hashes. Created_at/job UUID — metadata, не semantic result. Re-run створює окремий record із parent/lineage, не перезаписує старий output. Run states queued/running/cancel_requested/committing/succeeded/failed/interrupted; only committed outputs є результатами, partial diagnostics позначені partial.

Parent owns SQLite writes/publication та heavy reservation; child пише лише isolated staging і повертає manifest/progress. Output commit відбувається parent після перевірки та закриття child handles, не через другий незалежний writer. SDK не передає writable Store connection у engine worker.

#### Fidelity axes

Не зводити fidelity до одного «точно». Input granularity (bar/trade/quote/book), price/fee/spec history (verified/assumed/missing), execution mechanics (modeled/observed), event availability (historical/PIT/corrected), liquidity/latency/impact policy — окремі поля. Strict тут означає відповідність declared requirements, **не точне відтворення біржі**. Відсутні required data → run preflight fail. Exploratory assumptions versioned і видимі в results/export; zero costs лише як named counterfactual scenario, не default.

#### Спільне виконання

Рішення має `decision_at` і earliest arrival. Signal з finalized bar не виконується за вже відомим close; minimum default — перший допустимий execution event після decision+latency. Для однакових timestamps explicit priority/sequence і strict-after rule. Cross-market fill використовує execution stream; Spot price не стає Perp fill. Missing/stale quote/trade, excluded interval чи paused market блокують нові fills; existing positions лишаються в ledger з unknown valuation, а не зникають. Заборонені forward-fill через unknown і заповнення gaps синтетичними executions.

Market/limit/stop support і time-in-force задає profile. Trade print ≠ гарантований fill resting limit order; без book queue/impact невідомі. MVP market orders і protective stop/target мають явно conservative price/slippage policy та size cap; unsupported order rejects до run. Bar-only SL і TP у тій самій свічці — ambiguous: conservative bound/branch policy або strict failure, не довільний вигідний порядок. Не виключати ambiguous збиткові trades за outcome: показати bounded results або failure. Partial fills, order queue і impact не оголошуються validated за aggTrades.

#### Spot

Cash account, long/flat, holdings і cash conservation. Sell не перевищує доступний asset; unbacked short/margin borrow не входять. Order quantity/tick/min-notional/cost currency/effective fee визначені profile. Fee в base/quote/third currency має відповідний ledger і causal valuation; MVP може обмежити fee currency explicit supported quote. Slippage і conservative spread estimate для trade-only даних — assumptions, а не reconstructed BBO.

#### USD-M Perpetual

Підтримати signed position q, Long/Short, realized/unrealized PnL, margin reservation/release, fees, funding та liquidation policy. Linear USDT contract: realized PnL=q_signed×(exit−entry) для закритої кількості, multiplier із specs. Equity=wallet+unrealized, initial/maintenance margin за declared model. Не застосовувати inverse/coin-margined формулу до USD-M.

Funding event cashflow `−q_signed×mark_at_settlement×rate` для відкритої позиції; positive rate: long платить, short отримує. Проводка рівно один раз на event/instrument/account, ledger окремий від trading fees. Known settled rates не доступні стратегії до release/settlement, якщо немає доказу прогнозованого rate. Interval не завжди8h. Funding біля boundary й порядок fills/settlement pinned; біржова operational deviation не реконструюється за timestamp alone.

MVP profile: один isolated USDT margin pool на позицію, одна net position/instrument, явно задані leverage/tiers/MMR/deduction, account solvency та insufficient-margin rejection. MMR reference `max(0,notional×rate−deduction)` із qualified tier та effective dates. Liquidation trigger — equity vs maintenance/close-cost rule профілю; mark path, fees і forced close assumptions explicit. Ліквідація змінює positions/balance й блокує подальші orders за правилом account. Cross-margin, hedge/multi-collateral — post-MVP qualification, не автоматично всі режими за фактом Long/Short.

Historical tiers/fee/spec history не підтверджені повністю. Current specs можна застосувати лише як named assumed scenario.1m mark OHLC дозволяє bounds/ambiguity, але не exact liquidation time чи порядок SL/TP/funding усередині хвилини. Для strict exact-path профілю потрібна кваліфікована mark event path; за її відсутності цей профіль unavailable. Margin simulation із assumptions лишається full position simulation, її fidelity не приховується.

#### Forex

Long ask→bid; Short bid→ask; spread уже враховано, не віднімати двічі. Units/contracts, lot increments, leverage/margin, commissions, account currency і provider calendar explicit. `pnl_quote=q_signed×(exit−entry)`, conversion в account currency використовує тодішній side-aware rate; USDCAD/USDJPY не еквівалентні EURUSD лише за зміною symbol.

Intraday profile без overnight задає `exit_decision_at` наперед за versioned session policy, наприклад `cutoff - configured_exit_buffer`. Run profile фіксує buffer, latency, calendar/session revision, timezone/tzdb version та DST/holiday rules; schedule не залежить від майбутніх quotes. `earliest_arrival = exit_decision_at + latency`; preflight вимагає `exit_decision_at <= earliest_arrival < cutoff`.

Cutoff exit виконується лише на першій допустимій майбутній execution quote, для якої `earliest_arrival < quote_at < cutoff`, із загальними availability/quality та priority/sequence rules. Для цього profile quote рівно на earliest arrival або cutoff не eligible: execution window end-exclusive, cutoff не має винятку з strict-after. Long закривається продажем за Bid, Short — купівлею за Ask із declared costs/slippage. Missing/stale quotes, gaps/excluded intervals і closed market не дають fill; freshness/max_age policy pinned у run profile. Cached quote з минулим timestamp не стає execution event нового ордера.

Якщо до cutoff немає допустимого fill, це явний intraday policy breach і run failure; невиконаний exit order, відкрита позиція та причина зберігаються у failed-run diagnostics/history. Такий run не має succeeded intraday result, а невиконану позицію/помилку не видаляють із звітних counts за outcome. Заборонені backdated fill і автоматичне перемикання на overnight після failure; пізніші quotes не виправляють минулий breach або вже виконаний exit.

Valuation snapshot відділений від executable fill: last-known quote може бути лише позначеною оцінкою з timestamp/age за valuation policy; missing/stale valuation явно unavailable і ніколи не підміняє fill. Окремий overnight profile обирається до run і потребує broker-specific swaps/rollover dates/triple-day/holidays або explicit assumed swap schedule. Zero swap не default. Missing conversion/swap/quote coverage preflight fails відповідний profile. Forex quote size не real executed liquidity; slippage/capacity — modeled.

USD та USDT — різні валюти. Account-currency conversion або порівняння абсолютних equity між Crypto/Forex не припускають паритет1:1 без explicit versioned scenario; відсутній required conversion path робить ці суми unavailable. Normalized returns/R можуть порівнюватися лише із видимими currency/cost/fidelity відмінностями.

##### Ядро FX на хвилинах · E4-CORE-01 · 27.12.2026

`liqva.domain.backtest` — чинне ядро для однієї пари з USD, одного напряму й одного рахунку. [Квитанція](../07-Implementation/E4-CORE-01.md). Правила вище про FX чинні; тут записано, як саме їх виконано на хвилинах. ADR-P04 для крипти лишається відкритим.

**Вхід.** Збережений запуск дослідження: його входи, стопи й цілі, перевірені хешами, і хвилини тієї самої ревізії. Ядро не шукає нових входів. Режим `research` закриває угоду так, як це робить `domain/trade.py`; режим `account` — так, як міг би рахунок: спершу рішення, потім перша ціна після нього.

**Порядок однієї хвилини.**

1. Ночі, що минули; виходи, строк яких настав, і стопи, за які хвилина відкрилася, — за ціною відкриття.
2. Входи на відкритті: ринкові ордери й ті, за рівень яких хвилина відкрилася; раніше рішення — раніше виконання.
3. Усередині: стопи, потім ордери, яких торкнулися, потім частини й цілі.
4. Стоп переноситься за закритою хвилиною й діє з наступної.

Лімітний ордер потребує, щоб ціна пройшла рівень хоча б на пункт. Стоп і ціль в одній хвилині — стоп. У хвилину входу за ордером стоп зараховується, а ціль ні. Місце й гроші, звільнені всередині хвилини, доступні з наступної.

**Ціни.** Long входить за Ask, виходить за Bid; Short навпаки. Прослизання додається до ринкового входу, входу на пробій, стопа й виходу за часом; до лімітного ордера й цілі — ні.

**Закриття й дані.** Рішення вийти — за `close_buffer_minutes` до закриття ринку (типово 10: у частині п'ятниць ціни закінчуються за 5–10 хв до нього), нових входів після нього немає. Немає ціни до закриття — запуск `failed`, без сум. Пропуск понад 5 хв лишає угоду з позначкою. Перед незавантаженим часом угода закривається останньою відомою ціною з позначкою `data_end`.

**Гроші.** `Decimal` у центах, кожен рух округлено один раз до парного. Лот — униз до кроку; менший за найменший — угоди немає. Результат в іншій валюті конвертується ціною свого моменту: прибуток за Ask, збиток за Bid. Маржа — розмір позиції, поділений на плече. Просадка рахується за балансом і за вартістю з відкритою позицією; у хвилині спершу береться найкраща ціна, потім найгірша. Доба рахунку починається о 17:00 New York, якщо запит не каже інакше.

**Файли.** `request.json`, `result.json`, `trades.jsonl`, `skipped.jsonl`, `book.jsonl`, `curve.jsonl`, `manifest.json` із SHA-256 кожного. Відбиток — правила `fx-backtest-core-v1`, запит і маніфест запуску. Години розрахунку й машини у файлах немає, тому повтор дає ті самі байти. Інший порядок подій чи інша формула — нова версія правил.

#### Метрики та acceptance

Orders→fills→positions→cashflows→equity мають сходитися в Decimal до declared money rounding. Симуляція не змішується з real journal trades. Завершені/open trades, funding і costs окремі; open exposures оцінені mark/bid/ask за profile, missing valuation явно unavailable. [Statistical contract](TESTING_AND_VALIDATION.md) визначає returns/annualization/деномінатори.

PIV-07 gate: Spot CVD→Perp; FX Long/Short Bid/Ask; MTF prefix invariant; funding signs/timing/dedup/PnL; repeat across restart/batch sizes; missing signal/execution/funding не створює fills. Додатково partial close/reversal, fee rounding, insufficient margin, mark-trigger liquidation, simultaneous events, cancel/restart, FX conversion, tiny trade-only і quote-only paths, bounded multi-month streaming. Native vs wrapper tests позначені окремо. Until PASS — production engine не pin у product dependencies.
