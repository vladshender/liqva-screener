#### Indicator Specifications — Proposed, 25.11.2026

#### Чинне уточнення після PO Technical Design authorization

Стартові конфігуровані defaults E1 1m/N60/k2/F0, окремі CVD/reset та напрям A→B-S схвалені прямим новим PO запитом; старі фрази «жоден default не PO-approved» нижче описують попередній research draft. Точні implementation precision/API/quality контракти в `../04-Architecture/DATA_MODEL.md`; scope в `MVP_SCOPE.md`. Нові технічні tie/rounding/grid правила прийняті в межах делегованого дизайну, не Pending PO. Вони залишаються non-predictive й потребують tests фактичної реалізації.

Ручна історична зона має `created_at` (реальна дата створення) та `known_at` (час доступності у досліді) і mode. Retrospective annotation дозволена для опису, але не називається causal. Causal replay використовує тільки prospective/preregistered zone; не підставляти historical known_at заднім числом як доказ відсутності look-ahead.

Розрахунковий контракт для реалізації в межах чинних уточнень; archival status у назві файла. Мета — однозначні розрахунки для незалежних BTCUSDT Spot та USD-M Perpetual представлень. Жодне правило не означає trading edge. TradingView зберігає price-action/chart workflow; Liqva надає перевірювані додаткові дані, не дублює повний charting terminal.

#### Джерела і рівні доказів

Локальні джерела: `../../../research/documents/01-Research/Phase-2/P2-W2/P2-W2_Frozen_Rules_2026-11-17_Validation.md`, `../../../research/documents/01-Research/Phase-2/P2-W2/P2-W2_Accepted_Exclusion_and_Working_Model_2026-11-25.md`, чинні `../02-Decisions/2026-11-25_Working_Decisions_Addendum.md`, `../../../research/documents/01-Research/Phase-2/P2-W2/CURRENT_DATA_QUALIFICATION_CARDS.md`. Назви без повного шляху в цьому абзаці означають файли тієї самої P2-W2 папки. Дані, наведені там, не перераховані цим документом.

**Підтверджено в описаній історичній вибірці:** контроль raw/Kline 17.11; Spot raw/agg E1 parity 48/48; Perpetual 42/48, з одним minute Delta sign flip. **Перевірено синтетично тут:** арифметичні інваріанти й граничні випадки. Статус за чинним scope: configurable E1 defaults approved, compact bins і manual zone delegated; VP та automatic swing/divergence — future. **Не доведено:** exact raw/live agg parity, довгий live lifecycle, usefulness/edge.

#### Спільний контракт даних і часу

- Ключ набору: venue + market + symbol + source_kind(raw/agg) + source_profile(archive/live/fixture) + schema_version + timestamp_precision + extraction/revision_id. Ринки й raw/agg не зливаються і не підмінюються без явної зміни series identity.
- Мінімальний trade: source event ID, event trade-time, price p>0, base quantity q>0, buyer-maker boolean m; receive-time окремо. При m=true агресор Sell, при false Buy. Невідома сторона не прирівнюється до Buy/Sell: запис карантинується, залежні метрики неповні.
- Для Binance BTCUSDT q вимірюється в BTC, p у USDT/BTC, p*q у USDT. USDT не називати USD. Інверсні/coin-margined контракти поза цією специфікацією.
- UTC бар [k*TF,(k+1)*TF); timestamp на правій межі належить наступному бару. Зберігати precision джерела, не округлювати до межі; індивідуальний порядок для open/close: (trade-time, numeric source-ID). Precision нормалізується явно, receive-time не визначає історичний бар.
- Точна десяткова арифметика або integer ticks/lots; не округлювати проміжні суми. Display rounding не змінює E1 чи класифікацію знака. Не вигадувати precision/tickSize: використовувати versioned exchange metadata.
- Повторний ідентичний ID — dedup; той самий ID з іншими даними — conflict, quarantine/quality fail. ID gap лише підозра, не доказ втрати. Гарантію повноти не виводити з відсутності ID gaps.
- Бар без trades має V=0 лише за підтвердженого покриття інтервалу. Невідоме покриття — missing, не zero. Окремі axes: coverage(complete/recovered/unknown/excluded), source(raw/agg), lifecycle(provisional/final/revised), baseline(ready/insufficient).
- Live finalization після Proposed watermark 2s — operational policy, не доказ відсутності late events. Late events перераховують бар і залежні метрики з revision_id; сповіщення мають corrections/retractions, не дублікати. Unrecovered gaps роблять current/dependent windows invalid. Recovery — pagination до явного endpoint, dedup та reconciliation; безуспішна перевірка не позначається complete.
- Прийняте виключення Perpetual 16.11 [14:50,15:13) UTC і відповідна парна Spot mask залишаються. Окремий Spot ряд маску не отримує. Час не стискається; window, що торкається excluded/missing, непридатний. Відомі пропуски не розслідуються повторно.

#### Buy/Sell Volume, Delta та Delta %

Для бару B: Buy_B=Σ q_i при m_i=false; Sell_B=Σ q_i при m_i=true; V_B=Buy_B+Sell_B; Delta_B=Buy_B−Sell_B (усе BTC). DeltaPercent_B=100*Delta_B/V_B (%); при V_B=0 значення null з reason=zero_volume. QuoteVolume=Σ p_i*q_i, не V*close. Quote Delta, якщо додана пізніше, має окрему назву, не замінює base Delta.

Параметри: source identity, TF, UTC anchor, coverage policy. Proposed початковий TF=1m, доступні 5m/15m; це не оптимальні торгові TF. Агресивна купівля не доводить відкриття long або absorption.

Acceptance: Buy≥0, Sell≥0, Buy+Sell=V, |Delta|≤V, −100≤Delta%≤100 для V>0. Суми дочірніх complete bars дорівнюють батьківському; батьківський з missing child invalid. Decimal рівність для тих самих executions; допуск до Klines задається precision конкретного поля, не довільний epsilon. Перевірка — ручний fixture, незалежна Decimal агрегація, raw/Kline reconciliation у допустимих вікнах. Agg count не дорівнює execution count.

#### CVD

CVD_j=Σ Delta_k у поточному неперервному сегменті від anchor до завершеного j, BTC; перший displayed bar містить його Delta, baseline перед першим баром дорівнює 0. Proposed anchor=00:00 UTC; дозволений explicit session/manual anchor з видимою міткою. Gap/exclusion починає новий незалежний segment_id. Немає дивергенції через межу сегментів. Втрата baseline/history не заповнюється уявним нулем: позначка partial_start.

Acceptance: CVD_j−CVD_(j−1)=Delta_j лише всередині сегмента; terminal CVD дорівнює сумі допустимих Delta сегмента. Revisions перераховують суфікс до наступного reset. Raw та agg CVD різні series; добовий збіг не доводить внутрібарний. Перевірка — prefix replay, сегментовані ручні fixture, зіставлення кінцевої суми з незалежним accumulator.

#### Footprint / Cluster Charts

Trade-based executed volume, не order book. Потрібні p,q,m,trade-time та metadata tick τ. Ціновий крок h=integer_multiple*τ; Proposed h не фіксується у доларах до UX-перевірки. Row r=floor(p/h)*h, діапазон [r,r+h); integer tick arithmetic. Для кожного time bar,row збирати Buy,Sell,V,Delta; відображати Sell ліворуч, Buy праворуч (taker semantics), з легендою. Порожні підтверджені rows=0, missing bar — unavailable. Не називати cells resting bid/ask liquidity.

Agg event весь відноситься за його event timestamp; не розкладати aggregate на вигадані індивідуальні executions. Agg footprint маркується source-limited: exact raw minute parity не гарантована. Imbalances/absorption/exhaustion поза базовою специфікацією; не вводити їх неперевірені labels.

Acceptance: Σ_rows Buy=bar Buy, аналогічно Sell/V/Delta; price на межі йде у верхній row; масштабування h зберігає загальні суми. Тести: boundary fixture, decimal tick fixture, незалежна map-reduce агрегація; historical truth проти того самого input type. VP/footprint rendering та UX ще не перевірені.

#### Volume Profile, POC, VAH, VAL

Executed base volume за ціною у явному вікні [start,end), не реконструкція обсягу з OHLCV. Ті самі h та row origin=0. Proposed session UTC day або manual completed interval. Developing profile має окрему lifecycle мітку. Жодних future trades для developing POC.

POC row = argmax V_r; рівні максимуми: найнижчий row. Value-area fraction α Proposed=0.70. Почати з POC; по одному додавати сусідній row з більшим V (на межі — доступний). За рівності додати нижній row. Повторювати до Σ_selected V≥α*V_total. Рядки між мінімальною й максимальною ціною без trades мають 0; тому вибраний інтервал завжди суміжний. Якщо загальний V=0: POC/VAH/VAL=null. VAL=нижня межа нижнього вибраного row; VAH=верхня межа верхнього row (у price grid це r_high+h). Виводити POC як row interval/центр, не невідому точну ціну. Синтетичний script повертає indices нижніх меж: для UI VAH до нього додається h.

Цей алгоритм навмисно однозначний; різні платформи можуть розширювати VA парами rows та мати інші tie rules. Відмінність від TradingView не автоматично баг. Зміна h/anchor/algorithm_version змінює POC/VA; зберігати параметри з результатом.

Acceptance: conserved volume; POC має максимальний row volume; area contiguous і містить POC; selected_volume≥target; останнє додавання перше, яке досягло target (не мінімальна глобальна VA). Tick alignment, α∈(0,1]. Missing trades роблять повний profile incomplete, не silently complete. Тестувати ties, one-row, empty, sparse rows, alpha=1; незалежне ручне очікування. Наявні історичні дослідження не кваліфікують весь VP алгоритм.

#### Volume Anomaly E1

Для завершеного допустимого бару t: M_t=median(V_(t−N),...,V_(t−1)); E1_t=(V_t≥k*M_t) AND (V_t≥F). Усі N попередніх барів мають бути завершеними, послідовними в UTC і допустимими; current bar не входить у baseline. Для парного порівняння спільна eligibility mask. Якщо M_t=0: Proposed result=unavailable(reason=zero_baseline), не infinite ratio/alert. Ratio=V_t/M_t лише за M_t>0. Missing/warm-up результат null, не false.

Параметри, які реально перевірялися: TF=1/5/15m, N=30/60/120, k=1.5/2/3, F=0/100 BTC; це consistency grid. N=60,k=2 показав event parity на описаних вікнах. Proposed UI default N=60,k=2,F=0 для роздільних ринків, оскільки однаковий 100 BTC floor різко пригнічує Spot; ці конфігуровані defaults схвалені PO, experimental. Результат zero-baseline policy тут новий і не переіменовує минулі replay. Зміна будь-якого правила → новий rule_version.

Acceptance: historical theoretical availability=bar end, фактичне observed_at окремо; B availability не раніше finalization та залежних inputs.  exact ≥ boundary; prefix-invariance; недопустимі baseline виключені без time compression; dedup event logical key=(series,TF,bar_start,config_hash,mask_version); occurrence додає dataset revision. Revised volumes можуть retract event. Validation: fixture, frozen historical replay з точними event indices, raw/agg comparison в їхній семантиці. Не optimізувати k/N за прибутком у цій фазі. E1 — marker unusual executed volume, не BUY/SELL.

#### Cross-market comparison

Два окремі source identities з однаковими TF, UTC boundaries та shared eligibility. Відображати V, Delta%, E1 ratio, sign Delta та quality поруч. Не сумувати raw CVD і не віднімати абсолютні spot/perp CVD як spread. Price basis Perp−Spot окремий показник, не arbitrage edge, і потребує синхронних price semantics.

Узгоджений знак: sign(x)∈{−1,0,+1}; opposite_delta=true лише коли добуток sign(Delta_s)*sign(Delta_p)=−1. Нуль не вважати розбіжністю напрямку. Pearson V/Delta% тільки по complete paired bars; для нульової variance/null returns correlation=null, count n видимий. Кореляція contemporaneous descriptive, не causal lead/lag. Різний feed type завжди показується. Resampling Delta% через суми Buy/Sell, не середнє відсотків. Acceptance: deterministic join, no nearest-future match, identical mask, separate units/series, missing pair never filled by zero. Tests — opposite signs/zero, boundaries, reordering and exclusion fixture; вже наявні 16/17.11 результати залишаються sample-specific.

#### Causal zone/swing methodology — Proposed, future validation required

UC-01: inclusive zone [L,U] з server created_at, declared known_at і mode. A manual retrospective review може описати історичний touch. Prospective simulated replay вимагає immutable preregistration до фіксованого replay; B real-time activation не раніше actual recorded knowledge. Trade touch є перший `(T, numeric ID)` з p∈[L,U] після activation; unknown coverage перед ним робить first touch unknown. Snapshot зберігає zone bounds, source і activation time. Метрики до/під час/після touch мають явні fixed windows; post-window доступне лише після його закриття. Немає автоматичного absorption verdict.

Мінімальна UC-02: completed-candle pivot with left=2,right=2 Proposed. High pivot c: H_c строго більше всіх чотирьох neighbor highs; low аналогічно, ties не pivot. Pivot becomes known лише після close(c+2), саме тоді фіксуються confirmed_at та anchor=c. Retrospective label на c допускається з видимим confirmation lag; realtime action не датувати c. CVD порівнюється лише в одному segment_id та source identity, за значеннями на pivot candle close. HH з lower CVD — descriptive divergence, не прогноз. Missing у п'яти-bar window → no pivot. Не порівнювати pre/post-gap swings.

Acceptance: усічення даних у будь-який момент не змінює вже confirmed pivots/events; між c та c+2 сигнал відсутній. Для ручних зон заборонено створювати історичні input zones після результату й називати їх causal. Before usefulness test зафіксувати windows/definitions; оцінювати час до контексту, missing alerts, false impressions у коротких задачах поруч із TradingView. Пропонований мінімум UX: 5 заздалегідь вибраних прикладів з різним знаком Delta/volume, сліпе порівняння з baseline workflow, без заяв про statistical edge. Торгові claims потребуватимуть окремого preregistered out-of-sample дослідження з fees/slippage.

#### Виконана синтетична перевірка і межі

`../../../research/documents/06-Data-Evidence/Processed/specs_reference_validation.py` виконано Python 3.13 локально. JSON `../../../research/documents/06-Data-Evidence/Processed/specs_reference_validation.json`: 10/10 cases PASS — conservation, ручний VP/VA приклад, VA tie, POC tie, E1 очікувані events та prefix replay, gap dependency, zero median, raw/agg boundary counterexample із рівною daily Delta й різним знаком minute Delta, sparse/empty VP та causal pivot confirmation/prefix-invariance. Джерела історії не змінені, нові дати не завантажені.

Це reference math experiments, не незалежна повна сертифікація, не реалізація/тест продукту. Повний revision engine, реальний charting/UX і довгий live досі потрібні до приймання відповідних функцій. Перед розробкою обраного MVP команда має перетворити ці Acceptance Criteria на незалежні fixtures для фактичного продуктового implementation; повторення формули в тесті саме по собі недостатнє.

#### Уточнення для exact engine

- E1 warm-up залежить від попередніх UTC slots, продовжується через midnight за безперервного покриття. Midnight reset стосується CVD. Без gap після погодженої маски N60 дає перший eligible bar start 16.11 о 16:13 (1m), 20:15 (5m) і 17.11 о 06:15 (15m); доступність лише після відповідного close. Це synthetic chronology, не число історичних events.
- Cluster A віддає sparse occupied bins за обраний interval; unoccupied price levels не додають обсягу. Unavailable interval не має numeric totals. VP, коли реалізується, бере contiguous grid між min/max, включно з 0 bins, bounded до 2000 row slots. При перевищенні → explicit coarsening, без непомітного видалення нульових сусідів.
- CVD prefix і paired E1/CVD під union mask визначені DATA_MODEL; unknown pair має opposite_delta=null, covered zero має false. Replay використовує cutoff as-of revision; перескладання corrected history створює новий snapshot і не доводить, що corrected inputs були відомі раніше.
- Ratio в API округлюється для показу; comparator і optional ratio sorting використовують exact integers/Decimal cross multiplication. Конфіги k, F — bounded plain-decimal scale≤8 та checked range із API.
