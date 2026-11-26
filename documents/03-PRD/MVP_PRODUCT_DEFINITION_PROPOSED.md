#### Liqva Screener — Product Definition / PRD Candidate

Чинна авторизація: `../02-Decisions/2026-11-25_Technical_Design_Authorization.md` проходить попередній G1; scope/defaults/tech delegation більше не Pending PO. Реалізаційний scope — `MVP_SCOPE.md`, details — technical contracts/ADR; попередній текст нижче збережений як reasoning PRD. A01–A08 — перший release; B-S пізніший live milestone. Work не створює product code.

Версія 0.1 · 25.11.2026 · **Proposed — Product Owner Approval Gate**. Підготовлено за автономним дорученням PO; це не затвердження scope, джерел, бюджету, архітектури або початку розробки. Числові NFR і продуктова конфігурація нижче — Proposed, якщо явно не зазначено інше.

#### Проблема й очікувана користь

Один користувач аналізує BTC intraday у вже наявному платному TradingView. Після контакту з важливою зоною він потребує пояснюваних executed Buy/Sell Volume, Delta/CVD та стану якості даних, щоб записати «узгоджується / суперечить / невизначено». Liqva додає докази Order Flow та журнал спостережень; економія підписки TradingView не включається в бізнес-кейс, оскільки TradingView залишається у workflow.

Ціль — швидший обґрунтований розгляд ситуації, а не прогнозування ціни чи BUY/SELL. Потреба погоджена в P2-W1; корисність конкретного подання та числові KPI ще не виміряні.

#### Реалістичні варіанти

| Варіант | Практична користь | Складність | Додаткова cash-вартість, модель | Ключовий ризик | Рекомендація |
|---|---|---|---|---|---|
| A — Historical Trade Lab | Перевірка формул, ручний аналіз зони, журнал історичних E1 | Найнижча; імпорт/агрегація/перегляд | Наявний ПК + диск/backup; електроенергія за час запуску; без вимоги постійного хоста | Не допомагає в поточній сесії; UX-користь легко переоцінити на вибраних прикладах | Обов'язковий перший вертикальний зріз, fallback для MVP |
| B-S — Session Companion | UC-01 і UC-03 під час відкритої сесії; два ринки окремо, локальна історія та журнал | Середня; live/recovery плюс вузький інтерфейс | A + додаткове навантаження й живлення під час сесії; без платного API або 24/7 вимоги | Spot raw recovery не гарантований на всіх маршрутах; Perpetual agg не еквівалент raw на коротких барах; права real-trading use не підтверджені | **Цільовий кандидат Product MVP**, лише після A та source/rights/live release gates |
| B-24 — Continuous Radar | Події поза торговою сесією, безперервний збір | Найвища; endurance, rotation, unattended recovery, backup/monitoring | Постійний compute/storage/network/ops; потрібен окремий бюджет | Невиміряні peak, багатосторінковий recovery, restart; ризик непропорційної вартості | Future scope до доказу потреби |

Це відносна оцінка обсягу робіт, не benchmark чи комерційна котировка. Абсолютні сценарні суми має містити загальний Decision Package; не переносити неповний R7 як достовірну економіку.

**Рекомендований найближчий результат — A, персональний historical research Trade Lab**, без використання для реальних торгових рішень до закриття source/rights gate. Це узгоджено з погодженим A→B→C: A є delivery milestone, а не прихованою заміною цільового Product MVP B. A не виконує повністю основну роботу «оцінити поточний контакт ціни із зоною»; така невідповідність приймається лише як тимчасова дослідницька межа. B-S залишається цільовим кандидатом після source/rights/live qualification та PO approval. Непублічність/персональність самі по собі не дають права на production або real-trading analytics. Актуальний правовий review і первинні умови зберігає головний Decision Package.

#### Мінімальний найближчий scope A — Proposed

Обмежена наявна історична вибірка без розширення заради обсягу; дві незалежні source-series Spot/Perpetual із явними raw/agg labels. Offline import/qualification, Buy/Sell Volume, Delta/Delta%, сегментований CVD, causal E1, завершений інтервал/ручна retrospective зона, вузька price-bin таблиця та самодостатній observation export/journal. TF=1m початковий; 5m/15m опційні. E1 рівно за `INDICATOR_SPECIFICATIONS_PROPOSED.md`: median попередніх N eligible барів; V≥k×median та V≥F; Proposed N=60,k=2,F=0. Інтерпретація retrospective зони не видається за real-time causal сигнал.

Для A не входять live ingest/recovery, freshness SLA, повідомлення, session continuity або фактичне використання як торгової підтримки. NFR-04 та FR-09 нижче — тільки для B-S; A має deterministic offline/malformed-input/restart та data integrity acceptance. Research A не означає завершення B primary job. Розширення до B-S можливе лише після окремих source/rights/live gates.

#### Scope B-S як умовний цільовий кандидат

| Область | Must для першого релізу | Межі |
|---|---|---|
| Інструмент | BTCUSDT Spot та USD-M Perpetual як незалежні контекстні панелі | Остаточний venue — рішення PO. Binance є дослідженим кандидатом; raw Spot / native agg Perpetual — Proposed feed profile, а не primary/secondary |
| Метрики | Buy/Sell Volume, total Volume, Delta, Delta %, CVD з явним сегментом/reset; TF=1m початковий, 5m/15m опційні | При зміні raw/agg профілю — нова series identity, без тихого склеювання |
| UC-01 | Ручна зона [low,high], відома користувачу на час створення; вибір інтервалу; компактна таблиця executed volume за ціною | Автоматичний SMC/absorption/iceberg детектор не входить |
| UC-03 | E1 за закритим баром, causal baseline, пояснення порога, список подій | Лише volume anomaly. Baseline=60, multiplier=2 — досліджена конфігурація, не доведений оптимум; floor=0 для первинного Proposed profile; жодного прихованого спільного floor між ринками |
| Контекст | Спільний UTC cursor, окремі цифри й якість ринків; ручні примітки | Не сумувати CVD, не називати розбіжність доказом причинності |
| Перегляд | Завершені інтервали поточної/збережених сесій; export observations CSV/JSON | Це статичний historical review, не tick-by-tick replay |
| Якість | Gap/stale/partial/warm-up labels, явне відключення залежних подій | Порожня історія не дорівнює нульовому обсягу |
| Журнал | Картка події, версія даних/формул, market/feed, час доступності, висновок та нотатка | Не включає ордери/позиції/API-ключі |

Компактна таблиця ціна × Buy/Sell Volume є вузьким Footprint-поданням вибраного інтервалу, без повного графічного терміналу та автоматичних imbalance/absorption labels. Volume Profile/POC/VAH/VAL специфікуються для узгодженості, але автоматично не входять у Must: TradingView уже використовується для зон; додаткова користь VP у Liqva ще не доведена.

Proposed retention: до 7 календарних днів нормалізованих session data з явним лімітом диска; для журналу зберігати компактні самодостатні evidence snapshots. Після видалення raw не обіцяти повного перерахунку. Ротація лише після перевірки export/backup; жодного прихованого накопичення. Точні caps/retention — PO gate, не факт наявної реалізації.

#### Future scope та явні exclusions

Should після перевірки користі: session VP, вибрані price-bin presets, простий in-app notification при відкритому застосунку, ручне порівняння підтверджених swing/CVD. Later: автоматичний divergence detector, сезонний baseline E1, event studies/OOS, повний replay, 24/7 alerts, інші біржі/символи, L2 heatmap/walls. Публічна публікація/розповсюдження даних, multi-user SaaS і торгове виконання виключені з рекомендованого MVP.

#### UX-концепція

Один екран: зверху instrument + market/feed + UTC/local display + session quality; основна зона — дві рівноправні панелі Volume/Delta/CVD; збоку — список E1; нижче — деталі вибраної події/інтервалу, price-bin таблиця та нотатка. Для одного неповного ринку інший залишається доступним, paired comparison позначається unavailable.

Послідовність: визначити контекст у TradingView → вручну перенести межі зони й instrument → відкрити інтервал у Liqva → перевірити data status і numeric evidence → записати висновок → за потреби повернутися до TradingView. Автоматична інтеграція/синхронізація TradingView не передбачається. Chart timestamps усередині зберігаються в UTC; locale Europe/Kyiv є лише відображенням із DST. Screenshot/path/link можна додати вручну, без обіцянки зовнішнього API.

Останній незавершений бар позначений provisional; E1 за ним не фіналізується. У картці visible: event interval, detected_at, source/feed, data state, V/B/S/Delta, baseline value, threshold, config/version, просте пояснення. Unknown показується текстом; колір не є єдиним носієм значення.

#### User Stories, FR та Acceptance Criteria

| ID / UC | User story та вимога | Acceptance Criteria |
|---|---|---|
| FR-01 / всі | Як користувач, хочу бачити походження чисел | Кожна панель, export і картка мають venue/market/symbol/feed/granularity/units/version; raw/agg і Spot/Perpetual ніколи не зливаються |
| FR-02 / UC-01 | Хочу отримати правильні метрики потрібного інтервалу | Еталонні граничні cases відповідають специфікації; ΣB+ΣS=V, B−S=Delta; межі [start,end); повторний імпорт не змінює суми |
| FR-03 / UC-01 | Хочу заздалегідь позначити зону та її контакт | Зона має created_at/known_at і власний instrument; історичний контакт до known_at не видається за causal event; overlap ціни зафіксовано за правилом контракту |
| FR-04 / UC-03 | Хочу пояснення E1 | Лише попередні завершені eligible бари в baseline; видимі параметри/поріг; prefix replay не змінює вже доступні events; warm-up/gap не дають спрацювання |
| FR-05 / всі | Хочу знати, коли даним не можна довіряти | Gap/recovery/conflict/stale виводяться явно; залежні CVD/E1 invalidated; перерахунок після recovery версіонується, попередні journal evidence не змінюються мовчки |
| FR-06 / UC-01 | Хочу деталі виконань за ціною | Сума bins дорівнює обсягу вибраного eligible інтервалу; межі bins та rounding видимі; агресор не називається resting order book |
| FR-07 / UC-04 | Хочу зберегти перевірюване спостереження | Snapshot/export містить інтервал, known_at/detected_at, числові причини, статус даних, parameters, source version та висновок; повторне відкриття відтворює snapshot |
| FR-08 / cross-market | Хочу одночасний контекст двох ринків | Спільні UTC межі й paired mask; для 16.11 застосовано чинне виключення; unavailable не замінюється нулем/forward-fill |
| FR-09 / live | Хочу відновити сесію після disconnect/restart | Dedup за source identity+ID, конфлікти fail closed; checkpoint відновлюється; outage поза REST reach не приховується; історичний backfill не породжує live alert як нову подію |

#### Нефункціональні вимоги — Proposed, не виміряні SLA

| ID | Ціль | Як приймати |
|---|---|---|
| NFR-01 Correctness | Нуль тихих критичних розривів і нуль мовчазних side/unit conversions | Injection tests: duplicate, overlap, malformed event, timestamp boundary, absent interval, late event; всі мають передбачений quality outcome |
| NFR-02 Freshness | За активного потоку target p95 від local receive до оновлення UI ≤1s; stale threshold 10s без повідомлень | Виміряти на погодженому ПК під replay/live. Це не exchange-to-screen SLA; inactivity ≠ доведений gap; stale спирається також на connection state |
| NFR-03 Performance | Перегляд 1 дня вже агрегованих 1m даних двох ринків target ≤2s; без необмеженого завантаження raw в UI | Recorded cold/warm scenario; обидва ринки; peak replay. Resource envelope визначити після Technical Design без вибору стеку тут |
| NFR-04 Session resilience | Контрольовані 2h сесії + reconnect + multi-page outage + restart; ні silent loss, ні double count | Порівняння з незалежним контрольним capture для спільного інтервалу; короткий існуючий recovery не зараховується за цей gate |
| NFR-05 Reproducibility | Однакові input/config/version → однакові finalized results | Manifest/hash + frozen config, повторний offline run, fixed-point/Decimal reference; жодних outcome-dependent змін порогів |
| NFR-06 Safety/privacy | Лише public market data; no order execution/private credentials; особистий журнал не публікується | Немає вимоги API secret; export/backup контрольовані користувачем; публічний доступ не входить у scope |
| NFR-07 Storage | Явний retention/cap, припинення запису з видимою помилкою при нестачі диска | Disk-full simulation; попередні записи не пошкоджені; export/backup restore перевірені до release |

Target 2h обрано як мінімальне session-випробування, а не як доказ будь-якої майбутньої 24/7 підтримки. Статус NFR перед реалізацією — вимоги-кандидати, не PASS.

#### Перевірка практичної користі й межа статистичних висновків

Реальні рішення користувача не можна замінити synthetic fixtures. Після першого usable вертикального зрізу провести E-Utility із 15–20 pre-registered прикладів, включно зі звичайною активністю та невизначеними випадками: instrument/zone known_at, відповідь лише TradingView, час аналізу, додана інформація Liqva, зміна впевненості/висновку, помилки трактування raw/agg. Чергувати порядок перегляду або розділити matched cases, щоб зменшити learning/order effect. Враховувати вимушене «невідомо» як правильний результат за неповноти, а не недолік інтерфейсу.

Proposed utility gate: користувач правильно визначає market/side/quality в усіх контрольних задачах; у більшості валідних кейсів є конкретна додаткова інформація або скорочення часу без втрати обґрунтованості; фактичні частки/час опублікувати разом із кейсами. 30% швидше та 1–5 подій/сесію лишаються історичними гіпотезами, не оптимізувати пороги під ці цифри. E1 при floor=0 давав сотні events/day у досліджених днях; потрібні сортування/ручний review, а не обіцянка «низького шуму».

Цей gate є beta/release gate, бо потребує користувача й реалізації. До нього можна погодити вузький scope для розробки з ризиком невідомої utility. При заяві про predictive pattern потрібен окремий preregistered event study, baseline, OOS, false positives, look-ahead/multiple-testing контроль і витрати виконання; це не умова математичного відображення executed data та не виконаний тут експеримент.

#### Ризики й readiness

| Ризик | Рішення для мінімального scope | Gate |
|---|---|---|
| Native Perpetual agg не має exact raw bar parity | Feed явно названий; історія порівнюється з native agg; raw — окреме reference-подання | PO приймає semantic limitation; без acceptance не називати raw-еквівалентом |
| Recovery endpoints/права доступу можуть змінитися | Не покладатися на один успішний keyless Spot запит; недосяжний gap зупиняє залежні метрики | Повторна API validation при Technical Design + live test перед release |
| Ліцензія/умови використання не закриті | A лише в допустимих research межах; персональний непублічний scope не надає права real-trading use | `MVP_ECONOMICS_AND_DATA_RIGHTS.md`: актуальні Vision Dataset Terms містять non-production research обмеження; B actual trading support не дозволяти до source/use gate |
| Корисність ще не доведена | A як перший зріз, utility gate до додавання складних charts | Beta gate за наведеним протоколом |
| Обсяг/піки й endurance неповні | Session-only; bounded retention; 24/7 відкладено | Capacity/recovery acceptance на реальному target середовищі |

Readiness до Technical Design: PRD та indicator contracts reviewed; 5 PO рішень консолідовано у головному пакеті; обмеження даних зрозумілі; testable AC і release gates визначені; provisional cost envelope наданий. Для A — лише дозволене умовами research use; для B-S source/rights gate є блокером actual trading deployment, навіть якщо технічна частина буде готова. Readiness не дорівнює validation продукту: незавершені live/UX/performance gates не отримують PASS без виконання. Архітектура, стек і початок продуктової розробки потребують наступного дозволу.

#### Джерела й provenance

- `../../../research/documents/01-Research/Phase-2/P2-W1/P2-W1_Approval_Record_2026-11-23.md`: Approved vision/jobs/A→B→C, межі approval.
- `../../../research/documents/01-Research/Phase-2/P2-W1/P2-W1_Product_Vision.md` та `../../../research/documents/01-Research/Phase-2/P2-W1/P2-W1_Trading_Use_Cases.md`: workflow, UC-01…05, E-Utility Proposed.
- `../02-Decisions/2026-11-25_Working_Decisions_Addendum.md`: чинні ринки, маска, заборона звернень.
- `../../../research/documents/01-Research/Phase-2/P2-W2/CURRENT_DATA_QUALIFICATION_CARDS.md`: джерела Qualified with limitations.
- `../../../research/documents/01-Research/Phase-2/P2-W2/P2-W2_Frozen_Rules_2026-11-17_Validation.md`: raw/agg boundaries, E1 counts і parity, cross-market статистика.
- `../../../research/documents/01-Research/Phase-2/P2-W2/P2-W2_Controlled_Live_2026-11-25.md`: short recovery PASS; lifecycle/endurance OPEN.
- `MVP_ECONOMICS_AND_DATA_RIGHTS.md`: перевірені 25.11.2026 офіційні Dataset Terms та сценарна економіка; архівні/derived analytics умови не переносити автоматично на всі live endpoints.

Рекомендація B-S та числові NFR є продуктовим висновком на основі цих локальних доказів, не новим емпіричним виміром. Формальні індикаторні контракти ведуться окремо в `INDICATOR_SPECIFICATIONS_PROPOSED.md`.

#### Поточне застосування PRD

[MVP_SCOPE](MVP_SCOPE.md) і [Final pre-development audit](../../../research/documents/00-Project/FINAL_PRE_DEVELOPMENT_AUDIT.md) задають чинний delivery. У A TradingView дає структурний price context, Liqva додає відтворюване evidence з executed BTC by buyer-maker side, explicit coverage і snapshot. UC-01 застосовує manual interval/zone; UC-03/04 — descriptive Volume/E1 та quality-aware comparison. UC-02 доступний як ручна оцінка CVD в одному segment; auto-divergence відкладено. UC-05 вимагає L2 та лишається future. Користь вимірюється у DEV-18 без активного trading support для Vision archive. Старі Proposed/approval statements залишені як історія Product Definition.
