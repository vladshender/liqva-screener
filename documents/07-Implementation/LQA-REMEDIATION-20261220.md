#### LQA remediation · об'єднана гілка · 20.12.2026

Гілка `feat/lqa-remediation` = E-R4 (`9d71a15`) + merge E2-A (`06dd2b3`) + дрібні
slices нижче. За рішенням PO 20.12.2026: одна push, один PR, один required CI після
незалежного review на локальному commit. Implementer — Claude. Receipts slices:
[E-R4](E-R4-EVENT-SOURCE.md), [E2-A](E2-A-INCREMENTAL-INGEST.md).

##### LQA-07 (частково) · незалежні спостереження за замовчуванням

- `StudySetup`: default `overlap` тепер `reject` (було `allow`); у списку `reject` перший.
  Якщо вибрано `allow`, показується примітка, що n не дорівнює кількості незалежних подій.
- Backend і API не змінено: обидва значення приймаються, як і раніше; збережені
  runs і frozen intents не змінюються. Повтор (retry) збереженого intent надсилає саме
  його `overlap`.
- E2e `FVG setup rechecks…` перевіряє default `reject`, відсутність примітки, а після
  вибору `allow` (fixture заморожено з `allow`) — примітку і точний frozen body.
- Не зроблено (лишається в LQA-07/E3): uncertainty (block bootstrap), N незалежних
  блоків, `insufficient_evidence`, лічильник trials. Це зміна схеми статистики й
  артефакту, потребує версіонування.

##### LQA-05 · старші таймфрейми native crypto

- Спільні `BASE_TIMEFRAMES` (60/300/900) і `NATIVE_TIMEFRAMES` (+3600/14400/86400)
  у `domain/v2.py`. Native `BarRequest`, `SwingSpec`/bar config (`features.py`),
  `FvgSpec`, chart `tf=1h|4h|1d` і native/FVG Study requests приймають старші TF.
  Synthetic `StudyRequest` лишається на базових (`study_timeframe`), FX/pairs/legacy
  v2 bars не змінено.
- Вирівнювання — UTC epoch; кожна ширина ділить добу, тож бари не перетинають денних
  partitions (той самий інваріант, що для 1m/5m/15m).
- Frontend: `NativeTF`, native range/parser, Inspector і форма Study отримали 1 год /
  4 год / 1 день; перехід із результату Study в Inspector підтримує нові TF. Legacy Lab
  лишається на `TF`.
- Обмеження: бюджет вибраних trades (`MAX_SELECTED_ROWS` 10 млн) не змінено, тож 1d
  на тижнях реального BTCUSDT упирається в нього раніше, ніж у кількість слотів.
  Це LQA-02 (похідні bars), а не LQA-05. FX session alignment — окремо.
- Тести: `test_completed_bars` (1h/4h/1d — epoch buckets, ті самі OHLC, бар недоступний
  до закриття, пізній факт не потрапляє в закритий бар, невирівняний anchor, 2h/1w
  відхилено), `test_event_source` (native приймає, synthetic відхиляє, невирівняні межі),
  native chart API параметризовано на 1h/4h/1d і відхилення 2h/1w, Vitest `nativeRange`.

##### LQA-02 (частково) · пропускна здатність exact completed bars

- `iter_completed_bars`: замість перебудови `Bar` і 4–5 нормалізацій `exact_sum` на
  кожен факт — накопичувач із сирими точними сумами в явному контексті (`prec=100`,
  trap Inexact/Rounded), одна нормалізація при закритті бару. Валідація фактів має
  швидкий шлях (достатня умова прийняття); усе нетипове йде в незмінний повільний
  шлях, тож коди помилок збережено.
- Чому результат ідентичний: кожен доданок точний на scale 8 (ціна, кількість) або 16
  (добуток); `decimal_value` квантує до фіксованого scale, тож закриті значення
  канонічні за значенням. Volume ≥ buy, sell, |delta|, тож перевірка volume і quote
  після кожного факту дає `decimal_overflow` на тому самому факті. Значення з надто
  довгим exponent (кількість < −8, добуток < −16), які валідація приймає, а старі суми
  відкидали з `decimal.Rounded`, і далі відкидаються тим самим винятком.
- Вимір (200k синтетичних фактів, Windows, локально): 1m 17 264 → ~213 000 фактів/с,
  1h 17 150 → ~255 000, 1d 24 747 → ~262 000 (≈12×). SHA payload усіх барів для
  1m/1h/1d побайтово ідентичні до/після.
- Тести: диференційний (6 seeds × 1m/1h, 3000 фактів) проти старої per-fact цепочки,
  збереженої в тесті як oracle; переповнення; довгі exponent → `Rounded` в обох.
- SDK: ліміт байтів батча (`MAX_BATCH_BYTES`) рахувався canonical JSON для кожного
  рядка (~28 % часу всього pipeline). `batch_wire_bytes` дає ту саму міру арифметично
  для друкованого ASCII без `"` і `\\`, інакше — колишній encoder; тест порівнює з
  canonical на рядках з unicode, лапками, backslash, табуляцією, DEL, U+2028.
- Увесь native pipeline (ingest 100k фактів, потім `reader.iter_bars`): ~40 600 → ~44 600
  фактів/с (після прискорення kernel). Решта часу — повна перевірка semantic hash
  кожної вибраної partition перед видачею фактів (вимога цілісності, не змінено) і
  читання DuckDB → Python.
- Не зроблено з LQA-02: DuckDB-агрегація, похідні bars як pinned artifact, межі
  `MAX_NATIVE_BARS`/`RUN_SECONDS`/`MAX_STREAM_ANCHORS` і `MAX_SELECTED_ROWS` не змінено.
  Наступне вузьке місце — читання trades із Parquet і SDK-конвертація у Decimal (не
  виміряно в цьому slice).

##### E3-pre slice A, крок 1 · path outcomes (LQA-06)

- Новий чистий модуль `domain/path_outcome.py`: для старт-ціни, моменту старту й горизонту
  — MFE (`max(high, start)/start − 1` ≥ 0), MAE (`min(low, start)/start − 1` ≤ 0) з тим
  самим округленням, що `return_ratio` (12 знаків, ROUND_HALF_EVEN), і first touch
  бар'єрів у bps від старт-ціни: `upper`/`lower`/`ambiguous` (обидва в одному барі)/
  `none`, з часом доступності (кінець бару).
- Причинність: читаються лише бари, що цілком лежать у вікні горизонту; пізніші бари не
  впливають. Вікно має бути покрите суміжними eligible барами, інакше явна причина
  (`horizon_not_contiguous`, `bar_not_eligible`), а не розрахунок на частковому шляху.
- **Ще не підключено** до protocol/artifact/API/UI: це потребує нової версії protocol і
  artifact, щоб збережені runs далі верифікувались (крок 2). Рішення щодо дизайну:
  workspace `research/operations/ui-implementation-plan-20261128/E3-PRE_OUTCOMES_LAUNCH_PROMPT.md`.
- Тести (17): 8 seeds × 25 вікон проти oracle із сирих фактів (не з барів), ambiguous,
  ігнорування майбутніх барів, недоступні шляхи, валідація бар'єрів і входів.

##### E3-pre slice A, крок 2 · wiring path outcomes

- `StudyProtocol.path_barriers` (опційно); без нього protocol id/payload/artifacts побайтово
  старі (golden-тести не змінено). `PathTracker` у циклі Study отримує бари між старт- і
  end-close; час touch — `available_at` бару (з lag серії).
- Запит `path` лише для native Swing/FVG; artifact reader перевіряє форму й інваріанти `path`;
  `path_outcome.py` — нове покоління retained source closure (старі runs верифікуються).
  Worker порівнює протокол через `payload()`.
- Frontend: парсери приймають `path_barriers`/`path` лише коли вони є.
- **Ще не зроблено:** поля бар'єрів у формі Study і колонки MFE/MAE/touch у таблиці
  outcomes; повтор durable intent поки не переносить `path` (форма його ще не надсилає).
- Перевірки: study-набори pytest 446 passed; Vitest 258; tsc, mypy, ruff чисті.

##### E3-pre slice A, крок 3 · UI path outcomes

- Форма Study → «Додаткові параметри»: перемикач «Шлях ціни: MFE/MAE і перше торкання» і
  два необов'язкові поля у відсотках від ціни старту (до 2 знаків; ціль 0.01–1000 %,
  інвалідація 0.01–99.99 %). Відсотки переводяться в bps; невалідне значення робить форму
  недійсною (запит не формується, «Перевірити дані» неактивна). Примітка: мітки описові,
  ціна старту не є ціною виконання; `ambiguous` пояснено.
- `path` входить у frozen body: preflight, POST і повтор durable intent надсилають той самий
  об'єкт; legacy/synthetic тіло з `path` відхиляється парсером (як і сервером).
- Перевірка деталей запуску відтворює тіло разом із `path_barriers`; сторінка outcomes
  вимагає `path` на кожному рядку path-запуску й на жодному іншому.
- Таблиця спостережень: колонки «MFE / MAE» і «Перше торкання» (Ціль / Інвалідація /
  Неоднозначно / Не зачеплено) лише для path-запусків.
- Тести: Vitest (native/legacy body, межі bps), e2e «path outcomes: …» (невалідні значення не
  дають запиту; preflight і POST містять `path`; колонки й мітка торкання в результаті).

##### R2 review fixes (Codex, NEEDS FIX на `9435860`)

| Finding | Виправлення | Тест (RED на старому коді, де застосовно) |
|---|---|---|
| LQA-R2-01 admission занижує root | root рахується раз без файлів SQLite; кожна перевірка додає живий розмір `crypto-v2.sqlite3*` і stage | `test_every_admission_counts_the_live_root_including_metadata` — `used` == фактичний root на кожному виклику (RED) |
| LQA-R2-02 частково непридатні footer stats | рахуються лише значення, що пройшли `TRY_CAST`; одна непридатна межа → кандидат | `test_footer_range_rejects_partially_unusable_statistics` — дві row groups (RED) |
| LQA-R2-03 порядок Decimal-помилок | спершу base суми (Rounded, overflow), потім добуток (Rounded, overflow), потім quote — як per-fact цепочка | `test_combined_failures_raise_the_reference_chain_error_on_the_same_fact` (RED на кейсі з review) |
| LQA-R2-04 форма блокується після prune | 404/410 для відомого job ID → пояснення + кнопка «Повернутися до форми» (очищує intent і job link, без POST) | e2e `known job deep link …`: deep link і збережений intent після 404 |
| LQA-R2-05 closure без `path_outcome.py` | path run вимагає `PATH_SOURCE` у closure (`_required_sources`) в обох перевірках | `test_path_run_requires_path_source_in_its_closure` |
| LQA-R2-06 суперечливий first touch | `touch` лише з увімкнених бар'єрів (`ambiguous` — обидва), час на сітці барів від старту, MFE/MAE досягають торкнутого бар'єра, `none` — не перевищують | нові негативні кейси в `test_artifact_rows_verify_path_shape_and_invariants` |
| LQA-R2-07 `TypeError` на версії ledger | не-рядкова `version` → `ValueError` | `test_corrupt_or_unknown_ledger_version_fails_closed_with_value_error` |
| (review п. 9) явний `path: null` у legacy | відхиляється (`study_path_unsupported`), як у API spec | `test_explicit_null_path_on_legacy_request_is_rejected` |

**Delta re-review (`ceaab44`, NEEDS FIX: R2-01, R2-04 не закриті повністю):**

| Finding | Доопрацювання | Тест (RED на `ceaab44`) |
|---|---|---|
| LQA-R2-01 | admission рахує живий розмір **усіх** файлів верхнього рівня root, тобто обох SQLite ledger (ingest і historical sync) з WAL/SHM, lock і маркерів; каталоги ревізій — один раз, stage — живцем | `test_every_admission_counts_the_live_root_including_metadata`: між admission росте `sync.sqlite3-wal` (8 240 B, як у review); `used` == фактичний root на кожному виклику, тобто поріг не обходиться |
| LQA-R2-04 | стан «запуск не знайдено» має пріоритет над кешованим статусом: заголовок «Запуск не знайдено», кнопка «Повернутися до форми», без «Скасувати»; intent і job link зберігаються до кліку | e2e `known job deep link …`: `running → 404` і `running → 410` у тій самій вкладці; POST = 0 |

**Delta re-review №2 (`398e2ab`):** R2-04 закрито. R2-01: база рахувалась двома обходами
(`tree_bytes − metadata_bytes`), і ріст sync WAL між ними занижував її на весь приріст. Тепер
база — `subtree_bytes`: один обхід лише підкаталогів, без віднімання; файли верхнього рівня
рахуються тільки живцем. `metadata_bytes` перевіряє файли так само, як `tree_bytes`
(`is_file`/`stat` з переходом за посиланням), тож symlink верхнього рівня теж рахується лише
живцем. Тести: ріст WAL посеред першого обходу (RED на `398e2ab`) і
`subtree_bytes + metadata_bytes == tree_bytes`.

Зауваження review п. 8 (scheduled path при horizon, коротшому за крок бару) — поведінка
задокументована: path завжди йде до scheduled end-close, тобто ті самі бари, що `return_ratio`.

##### LQA-10 · повний Windows-прогін

Уже є в `main`: `workflow_dispatch` у `checks.yml` запускає повний профіль
`scripts/check.py` на Windows (усі Playwright-тести). Scheduled-запуск свідомо не
додано: Actions-бюджет до кінця 2026 ≈100 хв, повний Windows-прогін — до 22 хв.
Правило: ручний `workflow_dispatch` перед release-тегом. Локальний еквівалент
`python scripts/check.py`.

##### LQA-03 (E2-B) · варіанти A + D за рішенням PO 20.12.2026

Межі 512 jobs / 512 runs захищають не лише диск: `streamed_links` читає весь job ledger
(lineage streamed runs), `_capacity` сканує каталоги runs, тригери роблять історію
append-only. Тому за рекомендацією (workspace-файл
`research/operations/ui-implementation-plan-20261128/E2-B_RETENTION_OPTIONS.md`):

- **A:** `StudyJobs._ensure_slot` — лише коли ledger повний, видаляє terminal jobs без
  run (`failed`/`cancelled`/`interrupted`), старші за 30 днів (`JOB_RETENTION_US`), потім
  перевіряє знову. Jobs із run, runs і тригери не змінено. Видаляти «лише коли повний» —
  щоб idempotency replay старих ключів жив якомога довше.
- **D:** `GET /api/v2/research/streamed/capacity` + примітка у формі Study: «Запусків у
  журналі: x з 512 · збережених результатів: y з 512»; від 90 % — попередження про
  правило очищення або про заповнений журнал. Помилка читання ліміту форму не блокує.
- Не зроблено (варіант C): межа 512 runs лишається; масштабування перевірок — коли
  реальне використання наблизиться до неї.
- Тести: інтеграційний (повний ledger: 30 старих видалено, нові/свіжі лишились;
  повний свіжими → `study_job_limit`; `/capacity` до/після; зайвий query → 422), Vitest
  парсера, e2e примітки.

##### Перевірки

| Перевірка | Результат |
|---|---|
| `tsc --noEmit`, Vitest | PASS, 248 |
| Повний Playwright (`scripts/smoke.py --browser`) до виправлення e2e | 44 passed, 1 очікувано RED (frozen body з `allow`) |
| Виправлений e2e | PASS |
| Чистий повний pytest на `cd0688d` (без паралельних правок) | 1220 passed, 10 skipped |
| Повний Playwright після LQA-03 | 45 passed + offline sync 1 passed |
| `scripts/check.py --windows-pr` локально на `437ad24` | PASS (`pass: true`) |
| Фінал на `611737f` (після R2 gate PASS `3e24c2d` + UI path): повний pytest / Vitest / Playwright / `--windows-pr` | 1255 passed, 10 skipped / 260 / 46 + 1 / PASS |
