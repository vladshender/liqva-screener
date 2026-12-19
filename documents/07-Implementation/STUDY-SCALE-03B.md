#### STUDY-SCALE-03B · Native Event Study в Research

Гілка `feat/study-scale-03b-research-ui` від merge PR #47
`2c88c4a1992ae3380813a0915d01a26e7e583d68`. Окремий worktree
`app/tmp/worktrees/study-scale-03b`. Research використовує прийнятий
[streamed API](../04-Architecture/API_SPECIFICATION.md#study-scale-03a--streamed-crypto-event-study).
Setup фіксує ревізію й manifest, вимагає актуальний preflight і зберігає body, ключ
та посилання на job до відновлення. Записи та job links попереднього формату
продовжують працювати через свій API. Streamed-історія показує режим джерела,
а результат читає спостереження по 10 за cursor конкретного артефакту.

##### Приймання BTCUSDT Spot

На копії `pilot-01/run-002/native`, ревізія
`45a6f41b-044e-4c4c-9141-1f9d5582ecc8`, відкрито 2018-07-21 00:00–00:30 UTC,
1 хв. Chromium пройшов preflight → durable POST → reload і GET того самого job →
історію → деталі → обидві сторінки → reload. Ключі протоколу й джерела
збіглися з прийнятим preflight. **12 спостережень і 4 підсумки** збіглися
поле в поле з `result-first.json`. Run `4dd3be34-2cdb-432f-8f41-a38e5a5e5bf7`.
Перевірка оригінального Store підтвердила байтову тотожність.

[Перевірка перед запуском, 1440](study-scale-03b/setup-1440.png) ·
[Статистика, 1440](study-scale-03b/statistics-1440.png) ·
[Спостереження, 1024](study-scale-03b/observations-1024.png).

##### Цільові перевірки

- `npm.cmd --prefix frontend run build` — PASS, попередження Vite про розмір chunk.
- `npm.cmd test -- src/api/streamedStudy.test.ts src/api/research.test.ts src/api/qualifiedStudy.test.ts src/features/research/presentation.test.ts src/app/navigation.test.ts` з `frontend` — 83 PASS, з них 4 нові перевірки DTO.
- `python -B tmp/run-pilot.py study-native-pilot.spec.ts study-jobs.spec.ts research.spec.ts --workers=2` з ізольованим Store — 20 PASS. Локальний runner і лог під `app/tmp/worktrees/study-scale-03b/tmp/`, лог `browser-final.log`. Pilot використовує `LIQVA_STUDY_PILOT` і локальну bootstrap-сесію. Перевірки невизначеного POST, скасування, порожньої сторінки, помилки й простроченої відповіді використовують контрольовані HTTP-відповіді браузерних тестів. Windows PR-профіль підбирає позначені `@smoke` регресії.
- [CI бази](https://github.com/vladshender/liqva-screener/actions/runs/50477957360) — Ubuntu та Windows SUCCESS. Кандидат використовує чинний профіль CI-OPT-01.

**STOP для незалежного focused review та PO visual acceptance.** R2 охоплює
ідентичність джерела, зафіксований намір та прив’язку результату. R1 охоплює
поведінку UI. PIV-04 і PIV-05 залишаються In Progress.

##### SCALE-03B-CI01 · Windows browser smoke

У [Windows job 155764368420](https://github.com/vladshender/liqva-screener/actions/runs/50481502548/job/155764368420)
на `5c78605` пройшли обидві групи pytest і збірка. Browser smoke завершився
з кодом 1 за 39,98 с. [Артефакт](https://github.com/vladshender/liqva-screener/actions/runs/50481502548/artifacts/17307875688)
містить `checks.json` і два Playwright `error-context.md`.

- Foundation під час відкриття сесії знаходив два елементи `role=status`.
  Перевірка очікує статус сервера всередині `banner`.
- Lab починав 5-секундне очікування заголовка, поки ще відкривалася сесія.
  Тест чекає успішних відповідей bootstrap, instruments і datasets, а потім
  перевіряє той самий заголовок та імпорт.

На звичайному Windows smoke-стенді з реальним loopback і штатними fixtures
керована затримка стартових відповідей відтворила обидва збої (**2 FAIL → 2 PASS**).
`python -B scripts/smoke.py --browser --grep '@smoke'` — **9 PASS + 1 offline sync PASS**.
Локальні логи до й після у `tmp/scale-03b-ci01/` цього worktree.
Focused R2/R1 PASS за продуктовим кодом `5c78605` збережено.
**STOP для focused review цього виправлення та PO visual acceptance.**
