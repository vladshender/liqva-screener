#### STUDY-SCALE-02B2 · атомарна публікація локального Study

Гілка `feat/study-scale-02b2` від `5e7d32cc953fda8e6c2d73d36204df902daa5a10`
після прийнятого PR #45. Код `b530df1740b11d741c1fca9d5b0fa204daa8f884`.
Фінальний source з тестами `1f0f7e0605e07d9840c20fe1ec6ccc205ec10c90`.
Delivery HEAD і одноразовий статус required Windows/Linux CI є у передачі PR.

##### Job, history і відновлення

Внутрішній `start_streamed_fixture` використовує чинні owner, heavy slot,
`study_jobs`, idempotency keys і FK. Тег `streamed-study-job-v1` у
`body_json` додає fixture, size, batch, exact protocol/input refs та
SHA-256 source/lock до нового запиту. На старі нетеговані bodies
поширюється чинний v1 контракт. Один SQLite commit додає immutable
format-2 run і умовно переводить відповідний job із committing у succeeded.
Перед commit parent перевіряє staged input і фактичний артефакт після reap,
а також копію на її остаточному шляху. Run зберігає job UUID, request,
prepared input SHA-256 та SHA-256/count/bytes bars. Retained source
відтворює фіксовані синтетичні inputs у відповідному середовищі.

Фактичний crash після rename та перед commit залишив job interrupted і
файловий orphan. Crash після commit зберіг succeeded і відповідний run.
Перевірено FK, старий succeeded v1 link і повтор після restart без нового
worker. Cancel до committing зупинив публікацію run. Пізній cancel,
deadline і postcommit fault зберегли committed success.

##### Фактична проба і перевірки

- Windows, 20 480 bars, 3 200 outcomes і 2 639 360 B JSONL. Artifact ID,
  manifest і exact summary збіглися з direct writer. Після reopen і
  після Backup A restore прочитано по 32 сторінки з тим самим content SHA-256.
  Змішаний snapshot зберіг v1 job/run, 02A run, worker-run і source/lock.
  Активний job відновився як interrupted. Backup із пошкодженим job link
  або відсутнім source відхилено зі збереженням попереднього snapshot.
- Combined admission зарезервував **107 743 232 B**, з них 2 097 152 B
  на SQLite для вже мігрованої БД. При legacy migration додається
  подвоєний поточний logical DB size. Виміряно 15 558 342 B у worker
  stage, 3 045 538 B у publication stage і 86 016 B для SQLite та sidecars
  перед commit. Публікація тривала 9,393 с, Backup A 1,381 с, restore 0,540 с.
  Виміряно логічні розміри файлів одного локального синтетичного запуску.
- Windows `pytest` для `test_study_stream_transport.py` і focused delta
  дали 43 унікальні PASS, із них 11 нових сценаріїв 02B2. Цільові регресії
  `test_study_jobs.py`, `test_study_parent_death.py`,
  `test_streamed_study_history.py` і `test_scoped_backup.py`
  дали 113 унікальних PASS після повтору v1 retry та двох hardlink
  сценаріїв у Windows host. Одна стара перевірка symlink пропущена через
  привілей Windows.
- Ubuntu WSL виконав 90-секундний transport partition на проміжному
  source за 68,69 с, 39 PASS. Після правок окремо пройшли змішаний
  Backup A restore і три launch-binding tests. Повторено саме чотири
  сценарії, що потребували перевірки після правок.
  Ruff check/format, mypy для Windows/Linux і repository hygiene пройшли.

##### Передача

**STOP для незалежного focused R2 pre-merge review** транзакції,
змішаного restore та lifetime. Локальна синтетична кваліфікація
охоплює внутрішній coordinator. Public API й paged Research UI та
кваліфікація реальних джерел і PIT потребують окремих запусків.
PIV-04 і PIV-05 залишаються In Progress.

##### SCALE-02B2-CI01 · бюджет Ubuntu transport · 17.12.2026

Independent R2 PASS для продуктового diff на `b2ae2f1` зберігається.
У CI Windows пройшов, а Ubuntu перервав transport-модуль після 90,037 с.
Partial receipt містить 32 завершені тести. За порядком колекції наступним
був змішаний Backup A reopen/restore. Hosted receipt не містить тривалості
окремих тестів. [Початковий CI](https://github.com/vladshender/liqva-screener/actions/runs/50017830767)

У Ubuntu WSL на точному `b2ae2f1` із Python 3.13.17 команда
`pytest -vv --durations=15 -o faulthandler_timeout=55 tests/integration/test_study_stream_transport.py`
дала 43 PASS за 67,77 с pytest і 68,28 с wall time. Найдовші виклики
зайняли 20,29 с для змішаного Backup A, 12,14 с для двох batch sizes
з оракулом і 6,61 с для межі кількості bars. Локальний прогін завершив
усі тести без зависання.

Бюджет 150 с застосовується лише до Ubuntu transport-модуля. Це додає
60 с після зафіксованого hosted cutoff і дає приблизно 82 с запасу
відносно повного WSL-прогону. Бюджети решти Ubuntu pytest і Windows
pytest становлять 240 с та 600 с. Точні partition, бюджети й набір
команд перевірено у `test_check_harness.py` (8 PASS). Ruff check/format
для змінених Python-файлів і `git diff --check` пройшли.
Required Windows/Linux CI на новому HEAD визначає статус CI01.
