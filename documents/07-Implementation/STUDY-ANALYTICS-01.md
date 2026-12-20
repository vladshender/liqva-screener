#### STUDY-ANALYTICS-01 · Статистика збереженого Event Study

Гілка `feat/study-analytics-01`, база `1064a2710a03905081ca6b41e6d156ea20636554`
(merge PR #49). Код і тести `f8440fe0a3d402a5a1707c03690395571c1a054f`.
Вкладка «Статистика» читає новий GET для збереженого run. Відповідь надходить
після одного скану всіх outcomes (до 4096) і перевірки зв’язку артефакту із
запуском. Формати історії та артефакту сумісні з чинними даними.
[Контракт API](../04-Architecture/API_SPECIFICATION.md#study-analytics-01--описова-статистика-streamed-event-study)

##### Формули і точний приклад

Для `cohort × horizon` знак визначається за канонічним return ratio.
`Частка = кількість / eligible`. Квантилі інтерполюють між сусідами
відсортованої вибірки на індексі `(n−1)·p`, де `p = 0,25 / 0,50 / 0,75`.
Decimal precision 100, half-even, scale 12. Середнє береться з канонічного
summary. Різниця дорівнює канонічному середньому подій мінус канонічне
середнє контролю. Порожні вибірки мають `null` для оцінок і часток.

BTCUSDT Spot, горизонт 1 хв. Із чотирьох точок подій оцінено три.
Дві позитивні зміни дають частку `0.666666666667`. P25 становить
`-0.000476470378`, медіана `0.000202433857`, P75 `0.000344534269`.
Середнє подій `-0.000155435359` (n=3) і середнє контролю `0.000297410929`
(n=2) дають різницю `-0.000452846288`, тобто `−0,0452846288` в. п.
Це опис історичних змін ціни у вибірці latest-final, де спостереження
можуть залежати одне від одного.

##### Перевірки

- `pytest -q tests/unit/test_study_statistics.py tests/integration/test_research_streamed_api.py tests/unit/test_study_artifact.py -k 'not large_deterministic_artifact'` — 43 PASS, з них 3 нові тести. Вісім наявних сценаріїв filesystem links/junction пропущено локально. Окремий масштабний тест артефакту лишається в CI. Новий API-тест звіряє всі рядки та відмову за пошкодження після першої сторінки. Native HTTP-тест перевіряє невідповідність job.
- `npm test -- src/api/streamedStudy.test.ts src/api/research.test.ts src/features/research/presentation.test.ts` — 61 PASS, з них один новий. `scripts/smoke.py --browser --grep 'saved streamed statistics'` — розширений Playwright scenario PASS, штатний offline sync PASS. Ці тести підбирають чинні профілі CI.
- Ruff, форматування, mypy, frontend build, whitespace і repository hygiene — перевірено. Vite повідомив про розмір основного chunk.
- На копії збереженого run `4dd3be34-2cdb-432f-8f41-a38e5a5e5bf7`, ревізія `45a6f41b-044e-4c4c-9141-1f9d5582ecc8`, `tmp/pilot-statistics.py` зіставив 12 outcomes із прийнятим `pilot-01/run-002/result-first.json`. Незалежний oracle на `Fraction` підтвердив усі 4 групи і 2 порівняння API. Chromium відкрив цей run з історії і перевірив вкладки. Оригінал був байтово тотожний, джерело ринку не знадобилось, нового job не було. [Скриншот Research, 1440 px](study-analytics-01/statistics-1440.png)

Один Windows/Ubuntu PR CI, точний кандидат і стан у PR. **STOP для незалежного
focused R2 review статистики та перевірок читання, R1 review UI і PO acceptance.**
PIV-04 і PIV-05 залишаються In Progress.
