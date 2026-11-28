#### Liqva — Product Requirements v2

Backup clarification28.11.2026: [Approved PO-P09](../02-Decisions/2026-11-28_Backup_Policy.md) розділяє application/research recovery та optional normalized-market copy. Saved outputs/Journal/own code/metadata відновлюються незалежно від external market files; exact повторення run після restore потребує тих самих inputs та code/environment/execution artifacts. Основний backup не гарантує доступність excluded market bytes. Нижче target reproducibility AC стосуються відновлення з усіма required inputs.

27.11.2026 · Approved product direction із прямого pivot prompt та R2 P-01…P-15; delivery details Accepted під делегованою автономією. Технічні prerequisites не є вже реалізованими функціями.

#### Проблема та користувач

Один Product Owner досліджує торгові гіпотези на локальному Windows ПК. Liqva забезпечує перевірюваний шлях від історичних даних і формалізованих Python правил до подій, симульованих угод та статистичних результатів. Практична користь — відкинути слабкі гіпотези й порівняти альтернативи на зіставних даних; прибутковість не гарантується.

Crypto: BTCUSDT, ETHUSDT, SOLUSDT Binance Spot та USD-M Perpetual як незалежні ринки. Forex: кандидатний каталог EURUSD, GBPUSD, USDJPY, AUDUSD, USDCAD, USDCHF, NZDUSD. Доступні роки встановлюються по кожному feed; target — максимальна crypto історія та 10–20+ років FX за достатніх даних. Historical-only: щоденна синхронізація завершених періодів, catch-up після вимкненого ПК, без вимоги 24/7 роботи.

#### Обов'язкові сценарії

| ID | Сценарій | Перевірюваний результат |
|---|---|---|
| R-01 | Вибрати джерело, інструмент і період, імпортувати / синхронізувати | Незмінний snapshot, coverage, provenance, bytes і пояснення gaps; повтор не дублює facts |
| R-02 | Python Event Study без Entry/SL/TP | Часи доступності подій, forward outcomes, контрольна вибірка, цензуровані результати та розподіли |
| R-03 | Зареєструвати версію Python стратегії й задати параметри | Незмінний code/config hash, data requirements, залежності, seed і історія запусків |
| R-04 | Автоматично протестувати Spot, Perpetual Long/Short або Forex | Orders/fills/trades/cashflows, equity, витрати, модель виконання й відтворюваний run manifest |
| R-05 | Використати Spot CVD як сигнал для Perpetual угоди | Явно різні signal/execution identities; as-of alignment; gap не стає сигналом або fill |
| R-06 | Порівняти Price Action baseline з OF/quant варіантом | Однакові execution/costs/period/data eligibility; різниця результатів не приховує зміну assumptions |
| R-07 | Переглянути історію та відтворити старий запуск | Доступні pinned artifacts/code/environment; semantic output збігається або показано конкретну причину неможливості |
| R-08 | Внести реальні угоди до Trading Journal | Реальні угоди із partial fills/costs/notes/screenshots відділені від симуляцій; edits залишають версії |
| R-09 | Отримати таблиці, performance charts, CSV/JSON export | Equity/drawdown і методологія метрик, quality/fidelity warnings та data/strategy/run IDs присутні в export |

#### Продуктові гарантії

Не підміняти missing/excluded нулем. Crypto trades — executed venue volume; FX quotes — bid/ask і quote activity, без fabricated trade Delta/CVD/Footprint. Agg count не дорівнює execution count. Source integrity і trading-calendar coverage перевіряються окремо.

Стратегії бачать лише інформацію, доступну до decision time: completed bars, confirmation lag swings, as-of FX conversions та відомі funding events. Signal market не визначає execution price. Реальні rates/specifications відрізняються від assumptions. Дані, strategy code, dependencies, parameters, execution/cost/calendar policies та outputs кожного run версіонуються. Latest-only посилання не є відтворюваністю.

Perpetual — повноцінні симульовані позиції Long/Short з cashflows, funding, margin і визначеною liquidation policy. Нестача історичних правил обмежує fidelity, але не скасовує цю продуктову вимогу. Модель із явно заданими assumptions допускається як exploratory; її не називати точним відтворенням Binance. Профілі й gates — у [execution contract](../04-Architecture/BACKTESTING_AND_EXECUTION.md).

#### Не входить

Live trading / live screener / Session Companion / Market Replay, реальні ордери, account API keys для торгівлі, SaaS, multi-user, no-code builder, автоматичний parameter optimizer. Детальні chart-відтворення кожної симульованої угоди не потрібні. Не відтворювати TradingView/ATAS/Bookmap. Репозиторій і технологічний стек не перейменовувати/переписувати автоматично.

#### Успіх та межі

Перший прийнятий research workflow повинен відтворити hand-checkable подію та симуляцію, зіставити baseline/variant, повторити run після restart/restore і пояснити дані/витрати/assumptions. PO оцінює корисність на власному дослідженні; автоматизовані тести не замінюють цю оцінку. Повна матриця релізів — [Scope](MVP_SCOPE.md), не всі target modules входять до першого usable increment.
