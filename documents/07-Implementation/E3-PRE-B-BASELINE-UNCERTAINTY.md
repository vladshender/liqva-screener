#### E3-pre B1 · невизначеність Streamed Event Study · 20.12.2026

##### Рішення

Гілка `feat/e3-pre-b` від `3e24c2d39732f8b2f1952f0f3a058b05cee77f8f`, на якому незалежний
LQA delta-3 закрив фінальний finding. Код і тести — `2735f55133e1bb1a5a4143d72b5a100e7d64e68c`.
За контрактом v2 статистика читає рядки за один верифікований скан. Строге перекриття
визначає компоненти навіть у режимі `reject`. Joint bootstrap обчислює різницю на тій
самій вибірці спільних кластерів. Причина відсутнього CI різниці — `insufficient_clusters`
або `resample_missing_cohort`. Лічильники native спроб використовують один знімок
ledger, а `trial_rank` починається з 1. [Контракт API](../04-Architecture/API_SPECIFICATION.md#e3-pre-b1--кластерні-інтервали-та-знімок-спроб).

##### Бюджет і сумісність

- Повний native retained `source.json` зі штатною карткою — **508 769 / 524 288 B**.
  Залишок **15 519 B**. Для двох запусків з однією ізольованою proof-карткою B1 зберіг
  506 905 B, база зберегла 504 604 B. Код у checkout бенчмарка звірено побайтово з
  комітом реалізації для всіх чотирьох змінених backend-модулів.
- Реальний `GET /api/v2/research/streamed/history/{run_id}/statistics` через ASGI,
  Windows, ізольований native Swing, 8 горизонтів, 256 event і 256 control anchors,
  **4096 eligible outcomes** у кожному запуску. По три читання з повною верифікацією,
  без кешу статистики. Спільні anchors: **3,875–4,299 с**, медіана **4,124 с**.
  Зміщені anchors: **3,613–4,197 с**, медіана **3,977 с**. Максимум вклався у **5 с**.
  Ціль **< 1 с** лишається відкритою.
- Для тих самих native входів база й B1 дали однакові `protocol_id`, `input_ref_id`,
  artifact ID і байти всіх файлів артефакту. Source SHA і prepared-input SHA нового
  запуску змінилися. B1 прочитав обидва старі native Swing runs, і всі збережені файли
  цих runs збіглися за SHA-256 до й після читання.
- B1 відкрив Backup A бази після restore для 7 runs, включно зі Swing, FVG,
  FVG із path, synthetic і legacy. Попередні поля відповідей, detail/outcomes і
  збережені файли збіглися. Локальні докази у `tmp/native-b1-final/{base,candidate}.json`,
  `tmp/e3-pre-b-evidence.log` і `tmp/e3-pre-b-restore.log` цього worktree.

##### Перевірки

- `python -m pytest -q -p no:cacheprovider --basetemp tmp/pytest-b1-targeted` для
  `test_study_bootstrap`, `test_study_statistics`, `test_study_artifact` і
  `test_research_streamed_api` — **59 passed, 8 skipped**. Покрито PRNG-вектор, 4
  seed-набори з незалежним oracle на `Fraction`, дотик вікон, 29/30, спільні
  репліки, tie-break UUID і родини алгоритмів. Фіксований artifact/CI golden
  закріплено в API integration test і повторно перевірено після додавання golden.
- `ruff check backend scripts tests`, `ruff format --check backend scripts tests`,
  `mypy backend` і `git diff --check` пройшли.
- Єдиний повний `python -m pytest -q -p no:cacheprovider --basetemp tmp/pytest-b1-full`
  дав **1241 passed, 25 skipped, 11 failed** за 12 хв 32 с. Усі 11 збоїв сталися під
  час створення фізичних hardlink або junction через `Access is denied` у sandbox.
  Точковий повтор цих 11 node IDs поза sandbox — **11 passed**. Повний лог
  `tmp/e3-pre-b-pytest-full.log`.
- `npm test` — **258 passed**. `npm run build` пройшов із чинним попередженням
  про розмір JS chunk. Перший прохід через `scripts/smoke.py --browser` дав
  **44 passed, 1 skipped, 1 failed**: synthetic mock мав native trial counts.
  Після виправлення mock цільовий сценарій пройшов. Фінальний
  `scripts/smoke.py --browser --grep '@smoke'` — **11 Chromium + 1 real offline sync**.

##### Передача

Локальний кандидат B1 для незалежного R2 review Claude. Виміри виконано на
офлайн fixtures. Віддалений CI і наступний етап B2 очікують окремого запуску.

#### E3-pre B2 · систематична baseline-когорта · 20.12.2026

##### Реалізація та межі

Гілка `feat/e3-pre-b` продовжена від `a67c34a`. Виправлення B1-R2-01 —
`22255a4`. Інтервал, округлений до нуля, тепер має канонічне написання
`0.000000000000`. Код, тести й специфікація B2 — `9f74ffa`. Сумісність
виклику декодера рядків відновлено в `6384c49`.

Native Swing і FVG приймають `baseline: true`. Слоти обчислюються по всьому
допустимому діапазону з фазою lag. Decoder звіряє повний набір слотів і
горизонтів. Research показує систематичні точки у статистиці та спостереженнях.
Запуск з опцією доступний через native API. Для `event − baseline`
використано joint bootstrap B1. [Контракт API](../04-Architecture/API_SPECIFICATION.md#e3-pre-b2--систематична-baseline-когорта).

- Повний native `source.json` зі штатною карткою — **511 751 / 524 288 B**.
  Приріст від B1 — 2 982 B. Залишок — 12 537 B. Навантажувальний приклад
  на `9f74ffa` з ізольованою proof-карткою зберіг closure розміром 509 768 B.
  Попереднє покоління відхиляється
  для opt-in під час публікації та верифікації.
- Один і той самий native opt-out Swing у B1 і B2 дав однакові байти
  persisted request та всіх файлів артефакту. Source SHA і prepared-input SHA
  нового запуску змінилися. Backup A, створений до B2, відновлено в нові
  корені. Перевірено сім старих runs, серед них native Swing, FVG, FVG із
  path, synthetic і legacy. Збережені файли та попередні відповіді збіглися.
- Повний B2 запуск із 8 горизонтами зберіг 4096 eligible рядків, 24 клітинки
  і 16 порівнянь. Додавання одного якоря, що дало б 4104 рядки, завершило
  job із `study_result_limit`. Сценарій із переповненням активних станів
  повернув `study_pending_limit`. Обидва jobs завершилися без нового run.
  Межі JSONL і manifest збережено.
- ASGI `GET …/statistics` на тих самих 4096 рядках після завершення pytest —
  **3,94–4,22 с**, медіана **3,98 с** за три читання з повною верифікацією.
  При одночасному pytest медіана була 5,82 с. Ціль **< 1 с** лишається відкритою.
  Логи — `tmp/e3-pre-b2-bench.log` і `tmp/e3-pre-b2-timing.log`.

##### Перевірки

- `ruff check backend scripts tests`, `ruff format --check backend scripts tests`,
  `mypy backend` і `git diff --check` пройшли.
- `npm test` — **259 passed**. `npm run build` пройшов із чинним попередженням
  про розмір JS chunk. `scripts/smoke.py --browser` зі штатним Chromium із
  кешу app — **46 passed, 1 skipped** у головному наборі та **1 passed** у
  реальному offline sync. Пройшов новий сценарій із baseline у результаті.
- B2 native HTTP-тест перевірив Swing і FVG, 422 для неприпустимих значень,
  два види порівнянь, попереднє покоління source closure й restore.
  Довідкові логи цього worktree — `tmp/e3-pre-b2-http.log`,
  `tmp/e3-pre-b2-old-restore.log`, `tmp/e3-pre-b2-limits.log` та
  `tmp/e3-pre-b2-browser.log`.
- Цільовий pytest B2 — **19 passed**. Єдиний повний pytest на Windows
  (`python -m pytest -q -p no:cacheprovider --basetemp tmp/pytest-b2-full`)
  дав **1282 passed, 11 skipped, 1 failed** за 448,94 с. Збій був у
  `test_artifact_rows_verify_path_shape_and_invariants`: декодер вимагав новий
  аргумент у наявному двоаргументному виклику. Повний лог —
  `tmp/e3-pre-b2-pytest-full.log`. Після виправлення цільовий повтор
  старих path outcomes, FVG і нових baseline-перевірок — **7 passed**.
  Лог повтору — `tmp/e3-pre-b2-pytest-decoder.log`.

##### Передача

Локальний кандидат зупинено перед незалежним R2 review Claude. Повний
набір виконано один раз до виправлення сумісності декодера. Остаточний
код декодера перевірено цільовим повтором.

##### R2 review B1/B2 і доопрацювання (Claude, 20.12.2026)

- R2 review B1 на `a67c34a` і B2 на `eec9ed6` — **PASS** (звіти в workspace research:
  `E3-PRE_B1_R2_REVIEW.md`, `E3-PRE_B2_R2_REVIEW.md`). Незалежні oracle: bootstrap —
  12 наборів, слоти baseline — 3000 конфігурацій, 0 розбіжностей. B1-R2-01 (`-0`)
  закрито в `22255a4`.
- B2-R2-01 закрито в `3d16c48`: path і baseline разом — запис і перевірка artifact,
  path на рядках усіх когорт, статистика трьох когорт і обох порівнянь, видалений path
  baseline-рядка → помилка декодування, closure вимагає обидва файли.
- `afc95d9` — кеш статистики. Профіль на ~3600 рядках: bootstrap ≈ половина часу читання
  (~2 с), решта — повна верифікація artifact, яку не пропускаємо. Пришвидшити сам bootstrap
  без зміни байтового контракту PRNG не вдалось: варіант з одним циклом дав ідентичний потік
  індексів, але без виграшу, тож його відкинуто. Тепер кожне читання так само верифікує
  artifact і job binding, а результат bootstrap береться з обмеженого (32) in-process кешу за
  ключем `content_sha256` + digest верифікованих `summaries` + профіль. Summaries у ключі
  потрібні, бо порожній artifact має однаковий content hash за будь-яких горизонтів. Кеш живе
  в API-шарі (`services/statistics_cache.py`), `study_history` отримав лише параметр
  `summarize`, тож retained closure зріс на ~60 B. Перше читання як і раніше ~4 с; повторні
  читання того самого запуску пропускають bootstrap. Ціль < 1 с для першого читання лишається
  відкритою (без нових залежностей у Python вартість кожного індексу вже на межі).
- Перевірки: ruff, format, mypy; targeted pytest (кеш, stream, artifact, event_source,
  bootstrap, statistics, streamed API, history) — **134 passed, 4 skipped**.

##### Етап C · UI невизначеності, спроб і baseline + виправлення design review (Claude, 21.12.2026)

Гілка `feat/e3-pre-c` = `feat/e3-pre-b` + локальне злиття `feat/lqa-remediation` (`044f7e9`; конфлікт
у `streamedStudy.ts` розв'язано так, що frozen body і перевірка деталей містять і `path`, і
`baseline`, а сторінка outcomes вимагає path саме на path-запусках). Дизайн — звіт design review
від 20.12.2026 (workspace research), таблиці B і C.

- Статистика: 95% інтервал кожного середнього і кожної різниці (подія − контроль/baseline),
  причина відсутності інтервалу, бейдж «Мало даних» біля кожного прапорця `insufficient_evidence`,
  колонка «Кластери», примітка «інтервал охоплює 0». Інтервал ніколи не показується без
  прапорця. Смуга «Дослідницький режим · спроба N з M … на момент перегляду»; для synthetic —
  «Лічильник спроб недоступний».
- Baseline: маркер-ромб (форма, не лише колір), чекбокс «Систематичні точки (baseline)» у формі,
  у запит іде лише `baseline: true`.
- Заголовок результату: чип бар'єрів шляху, дисклеймер «описовий результат, не прибуток угод»,
  для path — «ціна старту не є ціною виконання». Точний протокол показує bps бар'єрів.
- Readability: path-таблиця на всю ширину з автоматичною розкладкою, слова в клітинках не
  рвуться (`overflow-wrap: normal`, широкі таблиці скролляться в контейнері); рамки
  input/select/button `#7E9294` (≥ 3:1, WCAG 1.4.11); зміни, MFE/MAE і середні — нейтральний
  колір зі знаком.
- Тести: e2e baseline-результату (інтервал, причини, «Мало даних», спроби), path-тест (чекбокс
  baseline додає й прибирає `baseline: true`; чип і дисклеймер; жодне слово не ширше за клітинку
  на 1440/1280/1024 — тест падає на попередній розкладці 2/3).
- Перевірки на `908a9b5`: Vitest **260**, Playwright **47 + 1**, `scripts/check.py --windows-pr`
  **PASS**. Повний pytest **1288 passed, 10 skipped** на `984f603`; backend після нього не змінювався.
- Не зроблено: dot-plot інтервалів (значення є в таблиці), тексти станів мовою розробника
  (C6 design review) — окремим UI-R кандидатом.
