#### STUDY-SCALE-02A · immutable streamed Study history і Backup A

База `0e53c0c234a73e7eb08226cc687dfacd41e4ac61` після merge PR #43.
Гілка `feat/study-scale-02a`, worktree `app/tmp/worktrees/study-scale-02a`.
Перевірений commit коду й тестів `0d4254afe8f5e3c04b6e61fb3d4b6520a73f376b`.
PO окремо авторизував публікацію цього зрізу після початкової відмови
автоматичної перевірки. Стан required Windows/Linux CI на delivery HEAD
зафіксовано у передачі PR.

##### Схема та публікація

Контрольна БД використовує одну `study_runs` для обох форматів.
Транзакційна заміна legacy DDL зберігає v1 UUID, SHA-256, bytes, immutable
triggers і `study_jobs.run_id` FK. Спільна таблиця дає єдину lineage та
дозволяє майбутньому job success посилатись на той самий ключ. Для format=2
`completed-streamed-study-history-v1` зв'язує окремі run UUID і artifact ID
із точними protocol/input/summary, source/lock та всіма codec files.

У кожній публікації Store owner утримує heavy slot від admission до cleanup.
Backup A використовує наявний формат snapshot і відновлює обидва формати в
новий root. Синтетична перевірка охоплює читання з відновленого Store.
Native source, PIT, rerun environment і power-loss qualification окремі.
[Контракт](../04-Architecture/BACKTESTING_AND_EXECUTION.md#study-scale-02a--історія-streamed-study)

##### Фактичні перевірки Windows

- `python -m pytest -q -r s` для `test_streamed_study_history.py`,
  `test_study_history.py`, `test_study_jobs.py`, `test_scoped_backup.py` та
  `test_study_artifact.py`. У sandbox 182 PASS, 16 SKIP і 1 FAIL на створенні
  hardlink з `WinError 5`. Два вузькі прогони на Windows host закрили hardlink
  і junction cases. Сумарно 193 унікальні PASS, з них 18 нових, і 6 SKIP для
  фізичних symlinks через відсутній привілей Windows.
- `ruff check backend scripts tests`, `ruff format --check backend scripts tests`,
  `mypy backend` і `git diff --check` пройшли. Для повного mypy використано
  lock-пін `tzdata==2025.2` в окремому scratch target.
- Окремий процес прочитав 23 сторінки, 2 247 outcomes та 1 852 598 bytes JSONL.
  Звірено SHA-256 послідовності сторінок, exact summaries і retained
  source/lock. Той самий результат прочитано після Backup A restore з
  прихованими вихідними owner, market і producer stage.

| Операція Windows host | Фактичний обсяг | Час |
| --- | ---: | ---: |
| Синтетичний codec stage | 3 файли, 1 856 288 B | 0,808 с |
| Owned save, з міграцією v1 | 5 staged файлів, 2 112 777 B. Admission 4 291 849 B разом із SQLite reserve | 0,720 с |
| Incremental Backup A | 12 required файлів. 2 289 794 B hash reads, 2 207 840 B copy reads, 81 920 B staged SQLite | 0,615 с |
| Restore у новий root | 13 файлів, 2 290 271 B | 0,333 с |

Розміри наведені як логічні bytes файлів. Часи виміряно для одного
ізольованого fixture. Обсяг і час production history потребують власного
вимірювання.

##### Поточний gate

Один required Windows/Linux run запускається відкриттям PR. Стан зчитується
один раз для передачі на незалежний focused R2 pre-merge review. PIV-04 і
PIV-05 залишаються In Progress.
