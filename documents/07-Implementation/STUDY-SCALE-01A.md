#### STUDY-SCALE-01A · bounded streaming Event Study core

База `origin/main=3cdab313e02bf557cfa5008eef055eab95111748`, GitHub і fetch
підтвердили merge PR #41. Чистий окремий worktree `tmp/worktrees/study-scale-01a`,
гілка `feat/study-scale-01a`.
Код, тести й контракт зафіксовано в `e2e38d793977d5dd2242154320a44382bb845cc9`.
Точний delivery HEAD і required Windows/Linux checks наведено у PR.

##### Зафіксований v1 baseline

`study(...)` повертає канонічно відсортовані outcomes після вичерпання обох входів.
Межі ядра: 8 horizons, 256 anchors, 128 pending labels, 2048 outcomes,
4096 rows/batch, окремо по 100 000 batches, bars і features. Job/API/worker
обмежені 4096 bars і 8 MiB staged input.
До змін пройшли 32 перевірки в `tests/unit/test_event_study.py` і
`tests/integration/test_event_study_example.py`.
SHA-256 canonical JSON контрольного прикладу
`03a4867fa44ce1c5e0fc7c2229e2e2ee0fc2f5dc3a96b4ee6e081de96b830efb`.

##### Дизайн

Спільний causal loop передає готові рядки в callback. V1 збирає і сортує їх;
streaming caller отримує provisional outcomes і лише після повного читання обох
входів отримує підсумки. Сукупність по cohort/horizon тримає тільки лічильники
і точну суму округлених scale12 returns. Caller володіє ресурсами та staging.
[Streaming-контракт і порядок видачі](../03-PRD/MARKET_ANALYTICS_AND_SDK.md#study-scale-01a--внутрішній-streaming-контракт)

##### Перевірки й ресурси

- Незалежний індексований оракул із `Fraction` перевірив 20 480 bars,
  648 anchors, п'ять horizons і 3240 outcomes за batch sizes 1, 127 і 4096.
  Збіглися endpoints, refs, reasons, counts та means. Покрито cross-batch
  confirmation, розриви, unknown/excluded/empty, overlap після censoring,
  zero return і terminal censoring. Окремі тести покривають future perturbation,
  late input failures, cancellation, empty cohorts і межі +1.
- Одноразове порівняння обох v1 kernels із Git baseline на 128 seeded випадках
  дало 98 ідентичних payloads і 30 ідентичних помилок. Regression test
  також перевіряє зафіксований SHA-256 payload.
- Windows, Python 3.13.17, non-retaining sink і weak references. За 1,046 с
  прочитано по 20 480 bars у кожному з двох входів, п'ять horizons,
  639 anchors, 3195 outcomes. Пік batch 127, swing window 3, до шести
  live pending objects включно з останнім об'єктом у локальній змінній циклу,
  один live outcome в callback і нуль після повернення. Це вимір
  кількості живих об'єктів для синтетичного набору.
- Межі 1024 anchors і 4096 outcomes дають запас над оракулом і обмежують
  роботу sink навіть при восьми horizons. Чинні 128 активних pending labels
  обмежують тиск щільних anchors і довгих horizons. Окремі ліміти по 100 000
  для batches, bars і features діють навіть за порожнього виходу.
- `python -B -m pytest -q` для unit Event Study, features, completed bars
  та integration SDK features, offline example, study jobs і study history
  дав **216 passed, 6 skipped** за 60,87 с, з них 14 нових перевірок.
  Windows пропустив фізичні link fixtures. Ruff check і format пройшли
  на 115 файлах. `python -B -m mypy backend` пройшов на 51 модулі з
  наявного `pr08a/.venv` із pinned `tzdata`, якого бракує в `app/.venv`.

##### Передача

**STOP для focused independent R2 pre-merge review.** Один required PR CI
на Windows/Linux, один знімок стану під час передачі. PIV-04 і PIV-05
залишаються In Progress. Кваліфікація багаторічного обсягу, більші
артефакти та pagination, staged admission і worker cancellation, UI
та реальні джерела потребують окремих запусків після приймання цього зрізу.
