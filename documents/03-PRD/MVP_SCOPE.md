#### Liqva MVP Scope — чинний delivery contract

27.11.2026 · Прямий PO launch **UI-1** затвердив Penpot D3.2, frames11–16 та anatomy10 і авторизував frontend M1 integration: shell/Data/Lab/charts/exact/accessibility/states, feature branch push і PR. Backend/API semantics, locks і fixtures збережені; E1/Journal/zones/price-bins/VP/live, merge/public/deployment не авторизовані. [UI-1 receipt](../07-Implementation/UI-1.md), [issue1](https://github.com/vladshender/liqva-screener/issues/1). Це окремий UI slice, не закриття A01–A08 чи release gates.

25.11.2026. Напрям A → B-S та вихідні обмеження **Approved PO** прямим дорученням Autonomous Technical Design & Development Readiness. Деталі нижче **Decided — delegated reversible design**; реалізація продукту виконується окремо Codex у VS Code, не в Work. Цей документ уточнює попередній Proposed PRD; математичні формули — `INDICATOR_SPECIFICATIONS_PROPOSED.md`, API/дані — `../04-Architecture/API_SPECIFICATION.md` і `../04-Architecture/DATA_MODEL.md`.

#### A — Historical Trade Lab: початковий реліз

Приватний локальний non-production research для одного користувача, BTCUSDT Binance Spot та USD-M Perpetual. Використовується збережена кваліфікована історія, а не обов'язковий новий збір. Рівноправність ринків означає однакові можливості інтерфейсу; вона не вимагає однакового feed або сумування метрик.

| Scope ID | Must у A | Межі приймання |
|---|---|---|
| A01 | Локальний імпорт із manifest/provenance, schema validation, quality report, повторне відкриття dataset | Ідентичний імпорт no-op; conflict/quarantine не стає valid; hash input і calculation version збережені |
| A02 | Candles + Buy/Sell/total Volume, Delta%, Delta, CVD для незалежних series | Decimal/integer розрахунки; raw/agg та timestamp precision явні; відсутнє не zero |
| A03 | TF 1m; 5m/15m як конфігуровані завершені агрегації | Перша наскрізна задача лише 1m; ширший TF зберігає суми та quality masks |
| A04 | E1 events із поясненням, параметрами й rule version | Стартові N60/k2/F0; тільки попередні eligible completed bars; zero baseline unavailable; без BUY/SELL |
| A05 | Ручний інтервал та зона з known_at, price-bin таблиця Sell/Price/Buy/Delta | Bin step кратний versioned tick/grid; conservative sums; retrospective zone явно позначена |
| A06 | Дві панелі Spot/Perpetual, shared cursor, роздільні quality badges | Pair unavailable при відсутньому/виключеному барі; 16.11 чинна paired mask; окремий Spot analysis інтервал зберігає |
| A07 | Journal observations + CSV/JSON self-contained evidence export | Висновок узгоджується/суперечить/невизначено — вводить користувач; immutable snapshot; revisions не переписують його мовчки |
| A08 | Дані/налаштування/діагностика/backup-restore локально | Ніякого public hosting, ключів, торгів або paid integration; явна помилка disk full |

Default archive views: Spot raw і Perpetual raw як окремі research-series. Perpetual agg доступний окремим feed profile для перевірки семантики; його вибір не замінює raw у вже збереженому journal. Після переходу до B-S native Perpetual agg створює нову series; графік не склеюється непомітно з raw.

Для A05 за відсутності historical tick metadata дозволено versioned research-grid з `assumed_grid=true`, помітно названий припущенням у UI/export. Bin step кратний цьому grid; це не підтверджений historical exchange tick. Один grid_version використовується в API, відображенні та відтворенні.

Не входить у A: live transport/recovery/freshness SLA; tick-by-tick replay з торговим execution simulator; повний multi-bar Footprint terminal; VP/POC/VAH/VAL UI; автоматична divergence/absorption/imbalance/iceberg інтерпретація; автоматичний TradingView API sync. Наявність математичної специфікації цих індикаторів не додає їх у A Must.

#### B-S — Session Companion: наступний milestone

Додає public live session capture, bounded reconnect/backfill, durable recovery state, revisions, quality-aware UI updates, late/conflict handling та manual start/stop. Spot raw і native Perpetual agg лишаються відмінними feed contracts. До release потрібні конкретні rights, фактичні 2h lifecycle/outage/multi-page/restart тести, capacity/freshness і користувацька E-Utility. Відсутність цих перевірок не блокує історичний A, але блокує відповідні claims B-S.

Після A utility review допустимі окремі невеликі enhancements: multi-bar Footprint та VP для вибраного interval, з API caps і reference tests. Їх не додавати до першого vertical slice заради декоративного завершення екрану.

#### Future / exclusions

24/7 hosted radar, зовнішні alerts, L2 heatmap/walls, інші venue/symbols, multi-user SaaS, order execution, автоматична прибуткова стратегія — поза початковим scope. До майбутнього infrastructure cash cap $20/місяць; зараз $0 нових paid services. Користувацький час та ліцензійні права не вважаються безкоштовними через цей cap.

#### Приймання релізів

A: усі A01–A08 AC, golden/precision/prefix/gap tests, наскрізний import→analysis→snapshot→reopen, локальна безпека, restore та measured acceptance пройдені; пройдена ручна E-Utility на historical cases, research limitation видима. B-S: додаткові live/rights/reliability gates пройдені. Correct implementation не означає trading edge; PnL/OOS claims потребують окремого дослідження. Деталі екранів у `UX_UI_DESIGN.md`.
