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

##### LQA-10 · повний Windows-прогін

Уже є в `main`: `workflow_dispatch` у `checks.yml` запускає повний профіль
`scripts/check.py` на Windows (усі Playwright-тести). Scheduled-запуск свідомо не
додано: Actions-бюджет до кінця 2026 ≈100 хв, повний Windows-прогін — до 22 хв.
Правило: ручний `workflow_dispatch` перед release-тегом. Локальний еквівалент
`python scripts/check.py`.

##### LQA-03 (E2-B) · не реалізовано, чекає рішення PO

Ліміти 512 jobs / 512 runs захищають не лише диск: `streamed_links` під час
верифікації історії читає весь job ledger (lineage streamed runs), `_capacity`
сканує всі каталоги runs на кожному save, а `history_schema` відмовляє відкривати
історію понад межу. Тригери забороняють DELETE/UPDATE `study_runs`. Зняти межу
«за весь час» без політики retention означає змінити модель provenance. Варіанти
для PO — у workspace-плані (не portable):
`research/operations/ui-implementation-plan-20261128/E2-B_RETENTION_OPTIONS.md`.

##### Перевірки

| Перевірка | Результат |
|---|---|
| `tsc --noEmit`, Vitest | PASS, 248 |
| Повний Playwright (`scripts/smoke.py --browser`) до виправлення e2e | 44 passed, 1 очікувано RED (frozen body з `allow`) |
| Виправлений e2e | PASS |
