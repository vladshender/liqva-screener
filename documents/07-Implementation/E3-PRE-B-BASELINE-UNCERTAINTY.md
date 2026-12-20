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
