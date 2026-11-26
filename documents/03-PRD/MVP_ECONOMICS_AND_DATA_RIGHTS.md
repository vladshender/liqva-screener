#### Витрати та права — Proposed, 25.11.2026

Чинне PO уточнення: local first, зараз без нових paid services; майбутня infrastructure ceiling **$20/місяць**. Hosted орієнтир $10–30 нижче — попередня sensitivity estimate, не дозволений бюджет: варіант понад $20 відхиляється/перепроєктовується або потребує окремого PO рішення. Вибраний дизайн локального A має $0 нових сервісних платежів; власний час/живлення/диски не прирівнюються до нуля. Runtime/license та повні benchmark дані — `../../../research/documents/04-Architecture/TECHNOLOGY_RESEARCH.md`.

Ціль: приватний локальний research companion до вже наявного TradingView. Це оцінка для рішення, не бюджет, замовлення чи юридичне погодження.

#### Перевірені джерела

1. [Binance Vision Dataset Terms v1.0, 26.08.2026](https://github.com/binance/binance-public-data/blob/master/TERMS_AND_CONDITIONS.md), прочитано 25.11: §§2.4,3,4,6,7. Архівні дані й похідні показники підпадають під ці умови; названо CC BY-NC-SA та обмежений non-production research. Комерційне використання вимагає окремої угоди. Не слід переносити цей висновок на всі live endpoints або вважати приватність достатнім дозволом для будь-якого продуктового застосування. Права на фактичний trading-support workflow залишаються gate; правова інтерпретація не підтверджена. Binance не контактували.
2. [Cloudflare R2 pricing](https://developers.cloudflare.com/r2/pricing/), прочитано 25.11: Standard $0.015/GB-month, 10 GB-month free; Class A $4.50/million (1 million free), B $0.36/million (10 million free), egress без плати. Є округлення тарифних одиниць. Це приклад резервного зберігання, не обрана інфраструктура.
3. [Hetzner cloud](https://www.hetzner.com/cloud/) відкрито, але числові тарифи не відобразилися; сторінка price-adjustment з пошуку повернула 404. Тому VPS нижче — планове припущення, не перевірена котировка. Не використовувати стару ціну як факт.

Перевірка джерел зберігає URL, дату й конкретні положення; це не повний юридичний аудит. Search snippets не підміняють текст офіційних умов.

#### Нове вимірювання storage без повторення ринкових досліджень

Скрипт `../../../research/documents/06-Data-Evidence/Processed/economics_readiness.py`, результат `../../../research/documents/06-Data-Evidence/Processed/economics_readiness_results.json`. Прочитано лише ZIP metadata 12 наявних архівів (raw+agg, два ринки, 15–17.11), без нового завантаження або перерахунку метрик.

| Дата | ZIP GB, decimal | CSV GB |
|---|---:|---:|
| 15.11 | 0.161643 | 1.280189 |
| 16.11 | 0.104268 | 0.806461 |
| 17.11 | 0.104591 | 0.828307 |

30 днів за найбільшим спостереженим ZIP-днем = 4.8493 GB; stress ×3 = 14.5479 GB. Це сценарій, не доведений 7-day peak. Дублікати report packages, похідні таблиці/індекси, тимчасові CSV і snapshots додаються окремо. Орієнтир робочого диска 20 GB для вузької історичної вибірки; перевірити bounded-memory обробку, не завантажувати десятки GB CSV у RAM одночасно. Загальний обсяг оригінального сховища не прирівнюється до майбутнього продуктового storage.

#### Сценарна економіка

| Варіант | Incremental recurring cash / місяць | 12 / 24 місяці | Припущення та додаткові витрати |
|---|---|---|---|
| A: локальна історична вибірка | $0 нових сервісів; optional R2 ≈$0–1 | $0–12 / $0–24 | Наявний ПК/інтернет/TradingView; electricity, AI quota, власний час та новий диск не включені |
| B: локальний live on-demand | $0–5 сценарний резерв | $0–60 / $0–120 | Резерв не тариф; живлення/інтернет/recovery/support додаткові, live права не підтверджені |
| C: hosted 24/7 | $10–25 плановий VPS + $0–5 backup | $120–360 / $240–720 | Не котировка, до VAT/FX/ліцензії; capacity benchmark не виконано |

R2 приклад: один 15 GB Standard backup цілий місяць ≈$0.075 storage після 10 GB free (до rounding, в межах free operations). До $1 резерву включено snapshots/округлення; free allowance може бути зайнятий іншими даними. Опція потребує окремого дозволу на зовнішнє розміщення даних; нічого не завантажували.

Формула повної вартості: TCO(N)=одноразові hardware/ліцензія + N×(compute+storage+network+backup+data fee+electricity) + development_hours×hour_value + N×maintenance_hours×hour_value. Невідомі data license fees не вважаються нулем для production.

Proposed effort для A: 40–80 інженерних годин + 8–16 годин PO/валідації, підтримка 1–3 год/місяць. B додає 30–60 годин live reliability, C ще 20–40 deployment/security/operations. Це planning ranges, не виміряна продуктивність агента й не календарна обіцянка. При умовній оцінці години $10 A має $480–960 початкового opportunity cost, плюс $10–30/місяць підтримки. Чутливість прямо пропорційна вартості години.

TradingView залишається у workflow та не рахується економією. Break-even на заміні сторонньої підписки не заявляється, поки реально не відмовлено від конкретної додаткової підписки. Формула після такого рішення: місяці до окупності = початкові витрати / (фактична місячна економія − incremental recurring − maintenance opportunity cost), лише за позитивного знаменника.

#### Уточнення незалежного аудиту

Vision §§1.2, 2.1, 2.4, 3, 4, 6 застосовуються з урахуванням Binance Terms of Use, до архівів, associated endpoints у межах їх застосовності та похідних даних. Для A обмежити використання purely personal non-production historical research/backtesting; snapshot/export лишається локальним. Commercial use/redistribution мають окремі умови. General public WS/REST documentation і успішний HTTP не є licence grant. Відкрите питання: конкретний channel, endpoint/host, jurisdiction, permitted purpose, caching/retention, derived exports, hosting/redistribution. Rights matrix має розрізняти synthetic/recorded offline engineering, authorized research capture та live trading-support release.

Observed 15.11 raw-only: 14,179,578 записів, 0.09961 GB ZIP і 0.91957 GB CSV. 30× observed raw day ≈2.99 GB ZIP / 27.59 GB CSV; ×3 ≈8.97 / 82.76 GB. CSV projection — traffic/work input, streaming avoids full unpack. Parquet ratio і transient duplication невідомі. Навіть локальна same-volume backup потребує physical free reserve; three copies may not fit. Win target PC, measured normalized+derived+spill size, peak message rate і actual post-tax bill перевірити перед будь-яким hosted proposal. $20 включає compute+storage+backup+network для infra; data licence rows оцінюються окремо і можуть зробити сценарій непридатним. Поточний baseline $0 new services.

#### Висновок

Для першого рішення достатньо локального A з вузькою збереженою вибіркою й явною non-production research межею. Live і hosted не потрібні для перевірки корисності історичного workflow. Перед production необхідні права на конкретне джерело/канал/retention/використання; якщо це неможливо без забороненого контакту, залишити gate відкритим або дослідити інше джерело, не обходити умови й не затверджувати його автоматично.
