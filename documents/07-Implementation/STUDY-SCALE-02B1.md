#### STUDY-SCALE-02B1 · перевірений транспорт Study worker

Гілка `feat/study-scale-02b1` у `app/tmp/worktrees/study-scale-02b1`
від `42c15f493a7341d2b8db935ea5b79cc1c19a656c` після merge PR #44.
Код і тести у `8fa432fcb5b3be40948ae54923b5537ea3ab9e85`. Delivery HEAD та одноразовий
знімок required Windows/Linux CI фіксуються в передачі PR.

##### Контракт і межі

Окремі версії `study-stream-worker-input-v1` та
`study-stream-worker-receipt-v1` діють для фіксованого синтетичного fixture.
Parent утримує original metadata, фактичний SHA-256/count/bytes bars,
точні fixture refs і snapshot виконаних source/lock. Child вичерпує два
потоки bars через чинний kernel і codec. Після фактичного reap parent
звіряє original input і source з файлами та перевіряє повний артефакт
і receipt. Порційне читання та cleanup виконуються під OS owner і shared
heavy slot. Native evidence admission та межі Study HTTP v1 застосовуються
в чинному coordinator.

Admission резервує **69 339 136 B** до створення stage. Це 32 MiB bars,
32 MiB outcomes, два metadata файли до 1 MiB, receipt до 2 KiB, два
порожні маркери і 128 KiB запасу на структуру й округлення. До 4 stages
разом із orphans вкладаються у 128 MiB і чинні disk limits Store. Межі
24 576 bars та 256 bars/batch дають 3840 outcomes на максимальному
fixture і не перевищують меж codec 4096 outcomes. Бюджет 60 с перевіряється
під час підготовки, очікування й валідації, у тому числі під час читання
сторінки. Grace та фактичний reap можуть продовжити утримання owner.
[Контракт](../04-Architecture/BACKTESTING_AND_EXECUTION.md#study-scale-02b1--транспорт-між-parent-і-streamed-worker)

##### Windows acceptance

- `python -B -m pytest -q -s -r s tests/integration/test_study_stream_transport.py`
  у Windows host дав 25 PASS. Фінальний delta `-k 'actual_streamed_input_byte_cap
  or actual_child_rejects'` дав 7 PASS, включно з 4 повторно перевіреними
  сценаріями та 3 новими. Разом **28 унікальних PASS**. Охоплено граничні
  розміри і +1, підміну input з новим receipt від реального child, несумісні
  версії/refs/source, пошкоджений output, відсутній marker/receipt, пікове
  admission з orphan, фізичні hardlink/junction, crash, cancel/timeout,
  фактичний reap перед cleanup. Store після запуску мав лише базові таблиці.
- **20 480 bars / 12 911 774 B**, **3 200 outcomes / 2 639 360 B**.
  Батчі 1 і 127 дали однакові artifact ID, JSONL і manifest, збіглися
  з прямим codec writer і окремим оракулом на `Fraction`. У завершеному
  stage одночасно було 15 558 340 та 15 558 342 B. Це найбільший фактичний
  логічний розмір файлів успішної проби, де всі файли до cleanup
  співіснували. Прогони з перевіркою та читанням сторінки тривали 7,899
  і 7,605 с. Сторінка на 100 рядків зайняла 0,246 і 0,268 с. Це синтетична
  Windows-проба. Ліміт batch, послідовні читання і byte caps обмежені
  кодом. RSS та обсяг, виділений файловою системою, не вимірювались.
- Targeted regression для `test_study_jobs.py`, `test_study_parent_death.py`,
  `test_study_history.py`, `test_streamed_study_history.py`,
  `test_study_artifact.py` і `test_event_study_stream.py` дав **161 PASS,
  15 SKIP** у Windows sandbox. Skips стосувалися створення фізичних links
  у старих fixtures. Окремий host acceptance вище перевірив hardlink і
  junction саме для нового transport. Ruff check/format, mypy для win32
  і linux та repository hygiene пройшли.

##### Передача

Один required Windows/Linux CI. **STOP для незалежного R2 pre-merge review.**
02B2 після приймання 02B1 охоплює atomic job/history publication. PIV-04
і PIV-05 залишаються In Progress. Цей receipt кваліфікує синтетичний
transport в ізольованому Store.
