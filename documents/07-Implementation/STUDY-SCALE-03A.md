#### STUDY-SCALE-03A · native Crypto Study через paged Research API

> **Реконструкція 20.12.2026 (LQA-11).** Кирилицю в цьому блоці було втрачено (замінено на `?`) уже в першому commit `12dc92c`, і байтово її не відновити. Текст відтворено зі збережених токенів (SHA, ID, команди, числа, назви тестів), опису [PR #47](https://github.com/vladshender/liqva-screener/pull/47) і структури речень. Нових фактів не додано; формулювання не є дослівним оригіналом.

Гілка `feat/study-scale-03a` від merge PR #46
`57c85a5db798dd9b8cac854141481022c3d17e19`. Робочий worktree
`app/tmp/worktrees/study-scale-03a`. Фінальний delivery HEAD — у PR.
[Контракт API](../04-Architecture/API_SPECIFICATION.md#study-scale-03a--streamed-crypto-event-study).

##### Локальна HTTP-перевірка

- Uvicorn на loopback із чинним owner і даними `pilot-01/run-002/native`.
  BTCUSDT Spot, ревізія `45a6f41b-044e-4c4c-9141-1f9d5582ecc8`,
  manifest `dc6b0aecc992360fbf8101c765ff33ebf80908c04f7399ae9d7e490041402d75`.
  Діапазон 2018-07-21 00:00–00:30 UTC, 1m.
  Preflight повернув range proof `fcd07bfeca6629672202f2dda7bc7582a1542f0165c80018f9167bac500f4f2a`.
- HTTP preflight, durable start, status, success, history і 4 сторінки
  по 3 outcomes. Усі 12 outcomes і 4 summary cells точно збіглися з retained
  bounded reference, разом із source/protocol refs; відсутні значення
  залишились null. SHA staged bars
  `e6ade6a6a6dc2e78343e5235fedd009fa9e32c5237b9da6c210d593982d554c6`.
  Same-key retry повернув той самий run. History, detail і сторінки outcomes
  мали той самий вміст після reopen і після Backup A restore під новим owner.
  SHA файлів кваліфікованого native Store не змінились.
  Evidence: `tmp/03a-evidence/c4a05fb1-cf51-4c8b-af54-1e647209c26f/acceptance.json`
  цього worktree (з 20.12.2026 перенесено до workspace-архіву
  `research/backups/worktree-evidence-20261220/study-scale-03a/tmp/03a-evidence/`).
  Розмір pilot не є статистичним доказом.
- Цільовий `python -B -m pytest -q` для `test_check_harness.py`,
  `test_research_streamed_api.py`, `test_source_evidence.py`, `test_api.py`
  і `test_pairs.py` з фільтром
  `check_harness or research_streamed_api or openapi or shipped_portable or evidence_drift or sdk_proof_drift`
  дав **17 passed** на фінальному коді. HTTP-сценарії в
  disposable package перевіряють actual child, cancel, drift перед exit,
  admission, cap, cursor, сумісність v1 history і обидва streamed modes.
  Окремі compatibility-перевірки HTTP і mixed restore дали
  **4 passed**. Для 20 480 bars використано
  [чинний transport evidence](STUDY-SCALE-02B2.md).
- Ruff check і format, mypy Windows/Linux з урахуванням lock-пакета
  tzdata 2025.2, Git diff check і repository hygiene пройшли.

##### CI-діагностика

Коміт `0b16677` додає verbose node IDs, timing і bounded stdout/stderr
Windows pytest без зміни бюджетів і наборів тестів. Для PR #46 зафіксовано
R2 і Ubuntu PASS при Windows pytest timeout 600 с. Чинні бюджети й набори
тестів збережено. Один required Windows/Linux CI на delivery HEAD, стан —
у PR.

**STOP для незалежного focused R2 pre-merge review.** Scope review:
source proof, native prepare, атомарний commit і сторінкові DTO.
Кваліфікація охоплює лише один BTCUSDT Spot об'єкт. Корисність досліджень,
масштаб, PIT і FX не кваліфіковано; Research UI — окремий launch.
PIV-04 і PIV-05 залишаються In Progress.
##### SCALE-03A-CI01 · бюджет Windows pytest

Продуктовий focused R2 PASS для `12dc92c9871048654fc70a908c322d2aff86d4fa`.
У [run 50033149690](https://github.com/vladshender/liqva-screener/actions/runs/50033149690)
Ubuntu пройшла. [Windows job](https://github.com/vladshender/liqva-screener/actions/runs/50033149690/job/154235829483)
вичерпав 600,01 с на 66%. Останній node — `test_streamed_job_cancel_validation_and_commit_boundary[postcommit_fault]`.
Стек у stderr відсутній. Локально цей сценарій пройшов за 1,67 с.

Послідовні виміри на точному `12dc92c`, Windows, Python 3.13.17,
локальне середовище з `tzdata==2025.2`.

```powershell
python -B -m pytest -vv --durations=15 -o faulthandler_timeout=45 tests/integration/test_study_stream_transport.py
python -B -m pytest -vv --durations=15 -o faulthandler_timeout=45 --ignore tests/integration/test_study_stream_transport.py
```

| Група | Wall time | Результат у sandbox |
|---|---:|---|
| 43 transport | 128,54 с | 41 PASS, 2 відмови створення посилань |
| 1 081 решта | 698,70 с | 1 048 PASS, 24 SKIP, 9 відмов створення посилань |

Усі 11 hardlink/junction сценаріїв пройшли у вузькому повторі на Windows host.
Два FX-тести межі каталогу пройшли за 64,67 і 98,79 с у sandbox та за
5,76 і 8,63 с на host. Стек sandbox вказав на обхід файлів у
`fx_store._admit`. Native HTTP integration пройшла за 10,84 с.
Локальні часи залежать від файлового середовища. Логи в `tmp/03a-ci01/`.

Ліміти 210 і 870 с дають приблизно 63% і 25% запасу до виміряного wall time.
Підготовка й перевірки перед pytest зайняли близько 91 с у failed job.
Кроки після pytest зайняли близько 117 с у
[попередньому успішному Windows job](https://github.com/vladshender/liqva-screener/actions/runs/50017830767/job/154183349698),
де pytest тривав 557 с. 1 080 с на дві групи плюс близько 208 с на інші
кроки потребують 22 хвилин Windows job timeout. Ubuntu зберігає 15 хвилин
і чинні бюджети тестів.

Звірені всі 1 124 node IDs. Групи вичерпують колекцію й не перетинаються.
Harness 9 PASS, Ruff і Git diff check PASS. Один required PR CI, стан
у передачі. **STOP для focused CI-delta acceptance.**

##### CI-OPT-01

Чинні `feat/study-scale-03a` і [PR #47](https://github.com/vladshender/liqva-screener/pull/47),
база `ef6f5437f445e0bc4a1779909502c64088454b45`. Продуктовий focused R2 PASS
належить попередньо перевіреному продуктовому SHA. Ця зміна очікує focused
review CI-профілів і клавіатурного фокуса.

[Windows job 154283925573](https://github.com/vladshender/liqva-screener/actions/runs/50047127844/job/154283925573)
та [artifact 17112672936](https://github.com/vladshender/liqva-screener/actions/runs/50047127844/artifacts/17112672936)
містять `checks.json` і `error-context.md` для `research.spec.ts:105`.
Після Escape Chromium одразу повертав фокус на кнопку діалогу. `ArrowRight`
активував «Спостереження» (snapshot `[selected]`), після чого відкладений
React `onClose` повертав фокус до opener вдруге. Playwright отримав
`inactive` при очікуванні фокуса 5 с. Локально на старому компоненті
відтворено той самий збій, доставивши подію `close` після клавіатурного
переходу. Після видалення повторного повернення фокуса стандартний
`showModal()`/close відновлює opener, а натискання клавіші зберігає
фокус і selected state вкладки.
[HTML Standard, close the dialog](https://html.spec.whatwg.org/multipage/interactive-elements.html#close-the-dialog).

| Перевірка | До, GitHub Windows `50047127844` | Після |
| --- | --- | --- |
| pytest transport | 43 PASS, 76,12 с | 43 у required |
| pytest решта | 1 081 PASS, 349,95 с | 535 у required |
| Playwright і offline sync | 41 PASS / 1 FAIL, 91,10 с. Offline sync ще не розпочався | Локально 8 + 1 PASS, 19,29 с за команду smoke |
| Windows job, з install і post steps | 9 хв 39 с, FAIL | Ціль 5–7 хв. GitHub час фіксується з required run цього HEAD |
| Повний pytest | 1 124 | 1 125, включно з новою перевіркою профілю |
| Повний Playwright | 42 + окремий offline sync | 42 + окремий offline sync |

З `checks.json` найбільші measured call times: transport mixed Backup A
20,01 с, large worker + незалежний oracle 10,95 с (setup 3,20 с),
кількісна межа transport 5,95 с, mixed history restore 9,51 с,
codec deterministic pages 8,38 с, storage 100k dedup 6,77 с,
FX entry caps 6,29 і 4,50 с, isolated native HTTP 6,19 с.
Залишено 43 transport і всі критичні Windows suites для fs/SQLite, rollback,
crash/cancel/reap, mixed та scoped Backup A, API/loopback. Transport oracle,
розміри corpus, межі та crash points збережено. Важкі fixtures в цих tests
створюються окремо для перевірки snapshot/cap/rollback. Shared root між ними
спотворив би ці сценарії.

| Перенесено з Windows PR у повний Windows | Чому |
| --- | --- |
| 392 pytest у math/time/domain, golden/causal prefix, SDK, bars/pairs | Платформонезалежні oracle- і boundary-матриці повністю обов’язкові на Ubuntu. Windows зберігає реальні transport, native I/O та API. |
| 69 pytest у historical planner, retry/config/HTTP і базовому ingest | Параметризовані планувальник, mocked transport та форматні сценарії обов’язкові на Ubuntu. На Windows лишаються OS process/restart/owner, scheduler CLI, crypto/FX ingest і actual manual sync. |
| 86 pytest у native quality, source proof, artifact codec і CLI example | Знято повторні на Windows PR schema/DTO/codec/quality assertions і дворазовий запуск демонстраційного CLI. Windows зберігає native/research HTTP, exact worker bytes, CLI quality, фізичні посилання, restore та transport admission. Ubuntu проганяє всі варіанти. |
| 34 Playwright у Lab/Inspector, Research, Study Jobs і Sync | Повний Windows зберігає додаткові DPR/viewport, resize/canvas, pagination, error/intent/retry та fixture-варіанти. PR зберігає реальні імпорт і синхронізацію, exact API/chart, pinned Inspector, фокус/clipboard/history, null vs zero і Study Setup/cancel. |
| Ruff, mypy і Vitest із Windows PR | Ті самі lint/types та 235 frontend unit-перевірок обов’язкові на Ubuntu. Windows зберігає pip check і збірку для реального smoke. |

Цілковито дубльованих assertions із доведеною еквівалентністю для видалення
в найдорожчих групах не виявлено. Повторні subprocess у crash/owner probes
перевіряють окремі process lifetime та commit points. Множини 43 transport
і 535 Windows integration зібрані без перетину і входять до повної колекції.
Локально harness 10 PASS, Vitest 235 PASS, Ruff, mypy та build PASS.
Прямий запуск `python scripts/smoke.py --browser --grep '@smoke'` перевірив
відремонтований сценарій і offline sync. [Політика повного Windows regression](../00-Project/DEVELOPMENT_OPERATING_POLICY.md#повний-windows-regression--ci-opt-01).

Локальний Windows PR-профіль у зібраному checkout пройшов за 348,88 с
без install/setup. Transport 43 PASS за 95,75 с, selected integrations
233,58 с (524 PASS, 10 наявних symlink SKIP через host privilege, 1 FAIL).
Smoke в цьому ж профілі пройшов за 17,10 с. Локальне падіння
`test_http_correlation_without_query_cookie_or_exception_text` відтворено
окремо: попередній build монтував статичний `/` перед тестовим `/failure`
і повертав 404. Тепер цей тест ізолює `ASSETS` у tmp_path і зберігає
перевірки HTTP 500, request ID та редагування секретів. Після зміни
observability і check harness разом дали 22 PASS на Windows host;
валідація YAML/expressions через actionlint пройшла. Повний offline smoke
без фільтра пройшов на Windows за 65,38 с (42 Playwright + 1 offline sync).
