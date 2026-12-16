#### STUDY-SCALE-01B · staged result artifact і page reader

GitHub і fetch підтвердили PR #42 merged у
`origin/main=4a6c01211c5ea11749e916d0ab9f76c37688822a`. Чистий окремий worktree
`tmp/worktrees/study-scale-01b`, гілка `feat/study-scale-01b`.
Код, тести й контракт зафіксовано в `677ce28d27beb743ae214c39350a2498924055bc`.
Delivery HEAD та required Windows/Linux CI наведено в PR.

Caller створює результат у новому stage через `write_artifact`. Повна
перевірка JSONL і manifest передує ексклюзивному маркеру `complete`.
`read_page` перечитує весь артефакт і повертає обмежену сторінку з cursor,
прив'язаним до artifact identity. Відновлення точних returns і summary cells
використовує ті самі Decimal primitives, що й accepted kernel. Канонічний
v1 payload і result ID підтверджено frozen regression.
[Канонічний контракт](../03-PRD/MARKET_ANALYTICS_AND_SDK.md#study-scale-01b--staged-artifact-і-порційне-читання)

##### Перевірки й обмеження

- Незалежний synthetic oracle та перевірка порядку виданих рядків охопили
  **20 480 bars, 648 anchors, 5 horizons і 3240 outcomes**. Батчі 1, 127 і
  4096 дали однакові JSONL, manifest та identity. Конкатенація сторінок
  збіглася з emitted sequence, включно з zero, null і censoring.
- Ресурсна проба на Windows/Python 3.13.17 із batch 127 виміряла
  **2 645 081 байт JSONL** і **4865 байт manifest**, найбільший рядок
  825 байтів. Запис із повною перевіркою тривав 1,620 с, перша перевірена
  сторінка 0,402 с. Пік становив один live writer outcome, два decoded
  row objects під час присвоєння наступного рядка та 648 anchor keys.
  Сторінка утримувала 100 рядків / 74 335 байтів. Після повернення
  writer і reader не тримали живих outcome або decoded row objects.
- Межі у 64 KiB/рядок і 32 MiB/JSONL дозволяють великі outcomes з typed
  refs, зберігаючи жорстку межу повного сканування. Manifest до 1 MiB
  покриває frozen protocol і summaries. Сторінка має одночасні caps
  100 рядків і 256 KiB. Перевірено точний cap 4096 outcomes, count/bytes
  plus one, byte-limited continuation, truncation і підміну, cursor
  від іншого артефакту, late input/callback failure, cancel, no-clobber
  та malformed rows/duplicate/contradictory summary з перерахованими hash.
- `pytest -q` для `test_study_artifact.py`, `test_event_study.py`,
  `test_event_study_stream.py`, `test_event_study_example.py` і
  `test_study_history.py` дав **125 passed, 14 skipped** за 42,41 с
  у Windows sandbox. Окремий Windows host запуск фізичних link fixtures
  дав **4 passed, 4 skipped**. Три hardlinks і junction відхилено.
  Чотири symlink fixtures очікують Linux CI через Windows privilege 1314.
  Ruff check і format пройшли на 117 файлах, mypy на 52 модулях.
- Windows smoke виявив різні `ctime` у `lstat` і `fstat` для того самого
  незміненого файла. Порівняння path і handle між собою використовує file ID
  та розмір. До і після читання кожне представлення перевіряється окремо.

##### Передача

**STOP для focused independent R2 pre-merge review.** Один required Windows/Linux
PR CI та один знімок стану. PIV-04 і PIV-05 залишаються In Progress.
Цей evidence охоплює staged codec і sequential reader. Багаторічна кваліфікація,
довіра до джерела, immutable history publication, Backup A та restore/access
потребують окремих gates. Наступний launch очікує приймання цього зрізу.

##### Remediation для PR #43 · 16.12.2026

Independent review на `a5a5645aa8394cc83529fb6ec216740aa3b31b3b` встановив
NEEDS FIX. Findings і попередній Linux CI failure зафіксовано в останньому
записі `research/operations/ui-implementation-plan-20261128/CHECKPOINT.md`.

- **SCALE-B-F01.** Eligible row потребує complete quality на всьому шляху
  між endpoint bars. Сусідні complete spans проходять. Resealed rows з
  intermediate unknown або excluded відхиляють і verify, і page reader.
- **SCALE-B-F02.** Reader перевіряє єдиний overlap status для всіх horizons
  anchor й повторно застосовує shared kernel reservation за cohort, availability
  і event time. Тести охоплюють перший anchor, фактичне перекриття, дотик
  вікон, незалежні cohorts і збереження резервування після censoring.
- **SCALE-B-CI01.** Portable Win32 bit mask зберігає reparse guard.
  Тест без platform-specific stat attribute пропускає regular file і
  відхиляє reparse point. Linux-режим mypy більше не має `attr-defined`.

`pytest -q tests/unit/test_study_artifact.py -k scale_b` на reviewed source
дав **6 failed, 1 passed**, після зміни **7 passed**. Targeted artifact/v1/stream
та offline example дали **86 passed, 8 skipped** у Windows sandbox.
Окремий Windows host link run дав **4 passed, 4 skipped**. Hardlinks і
junction відхилено, чотири symlink fixtures пропущено через Windows privilege.
Ruff check/format та mypy для `--platform linux` і `--platform win32` пройшли.
V1 payload, resource caps і Windows file guards збережено.

**NEEDS FIX до незалежного focused delta review.** Один required Windows/Linux
CI на новому HEAD. Точний HEAD і одноразовий CI status у PR або передачі.
