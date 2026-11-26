#### UX/UI design — функціональний контракт

#### UI-1 implementation notes — 27.11.2026

PO затвердив D3.2 у Penpot file `e7ca6b81-c0d3-8029-8009-003ba4fb8f8e`, page `8f6bbfb6-f3e1-8036-8009-0187f5e53454`: final frames11–16, anatomy10. [Фактичний read-only MCP extract](../07-Implementation/ui-1/design.json), [єдиний UI-1 receipt](../07-Implementation/UI-1.md). Frames00–08 не є implementation target; наступні функціональні slices не авторизовані.

CSS variables відтворюють LiqvaM1 colors/spacing/radius/type/chart tokens. Shell48px, controls32px, дві панелі від1100px, stacked нижче; charts560px/540px і panes48/14/18/20. Нативні details/table/source disclosures згорнуті; exact/copy лишають DTO strings. Arrow cursor працює при focus Lab, не перехоплює input/select/button/summary. UTC query зберігається в URL; Kyiv із GMT offset — тільки display. Range summary рахує response slots, union unavailable один раз, unknown/excluded reasons можуть перетинатись. Selected-bar reasons видимі під chart без відкриття details.

Fonts: Penpot Inter Tight / Roboto Mono; CSS використовує ці локальні шрифти, якщо встановлені, і fallback Segoe UI/system-ui та Consolas/Liberation Mono. Bundled fonts і runtime CDN не додаються; метрики й glyphs fallback можуть відрізнятися. Scales/ticks обчислює Lightweight Charts5.3.0 із реальних API values, gutter мінімум96px із автоматичною шириною; великі display coordinates можуть мати scientific notation, exact strings збережені. Actual TradingView logo/notice замість статичного attribution slot. CVD reset marker показує фактичний UTC початок видимого сегмента; authoritative ID/anchor у details.

Чинні source/series DTO не містять explicit original-precision field або повного qualification manifest/evidence_ref. Data показує фактичні schema/profile/hash/validation_method, Lab — canonical µs, versions/criterion/observed time; original precision не вгадується за market. Повний manifest лишається операторським джерелом. Це documented design/API limitation; backend не розширювався заради макета.

#### Історичний функціональний дизайн — 25.11.2026

25.11.2026 · Decided under delegated design authority. Авторитет scope: `MVP_SCOPE.md`; формули й source semantics: `INDICATOR_SPECIFICATIONS_PROPOSED.md`; технічні ресурси: `../04-Architecture/API_SPECIFICATION.md`. Це дизайн для реалізації Codex, не реалізований або протестований користувачем інтерфейс. Макет: `wireframes.svg`, schematic fixture data only. Сильні сторони потрібного workflow виведені з P2-W1 job і наявного TradingView: швидкий перехід від контексту до доказу, стабільні часові межі, явна якість, відтворюваний журнал. Конкурентні screens не копіювалися.

#### Принципи та інформаційна архітектура

Price grid: historical metadata або явний `assumed_grid` research-grid із version label. Не маскувати припущений крок під історичний біржовий tick. При зміні grid потрібен новий config/version і повторний запит; попередні snapshots не переписувати.

Чотири розділи: **Lab**, **Journal**, **Data**, **Settings**. Session з'являється після B-S milestone; у A навігація містить тільки доступні розділи. App працює локально. TradingView лишається окремим інструментом ціни/зон; вставка bounds або посилання ручна.

Основна desktop ширина 1280–1920px. При <1100px ринкові панелі стають вертикальними, shared cursor лишається; мобільний трейдинг не ціль. Жоден ринок не прихований за default primary. Scroll/zoom у двох panels зв'язаний лише за явного toggle; дані не forward-fill. Відкриття деталі завжди зберігає selected UTC interval.

#### Екрани та елементи

| Screen / IDs | Вміст і дії | Стан / результат |
|---|---|---|
| Data D01–D05 | Dataset list; registered source-file selection; manifest summary; job progress/cancel; quality report | Прийнятий dataset з series і hashes; невдала операція не публікує partial dataset |
| Lab L01 | Header: dataset, BTCUSDT, UTC/local display, TF1m/5m/15m, dates, config revision | Apply змінює query identity, показує loading; old response не підмінює новий selection |
| Lab L02/L03 | Рівні Spot / Perpetual cards з market/feed/precision/coverage | Raw badge та Agg badge видимі завжди. Немає універсального «all green = true market» |
| Lab L04 | Price candles, volume histogram, signed Delta histogram, CVD line | Часовий cursor synchronized, значення й units у numeric tooltip; gap — розрив, не лінійна інтерполяція |
| Lab L05 | E1 list: market, bar-end, ratio, V, state; filters by market/TF/date | Default chronological descending; user може sort ratio; ні прихованого top-N, ні labels buy/sell signal |
| Lab L06 | Selected interval, zone bounds/known_at, compact price-bin table, summary totals | Sell left, Price center, Buy right, Delta separate. «Executed BTC», не resting bids/asks |
| Lab L07 | Evidence card, note, conclusion, Save observation / Export | Snapshot містить inputs/config/revision/quality; Save підтверджує ID, невдала операція лишає draft |
| Journal J01–J03 | List, filters, immutable snapshot details, export; add note revision | Original evidence незмінне, addendum окремий; «open current data» не змінює старий snapshot |
| Settings S01–S04 | Indicator profiles, timezone display, managed storage diagnostics | Validation до Apply; defaults restore створює новий config revision, не перераховує journal без згоди |

#### Flow: перший історичний аналіз

1. Оператор задає readonly source_roots/managed inbox локально, catalogue refresh реєструє file IDs. Data → вибрати зареєстроване джерело → preview market/feed/date/schema/розмір → Import. Браузер не надсилає довільний path або URL; market не вгадується лише з імені ZIP.
2. Job відображає stages validation→normalization→aggregation→commit. Cancel означає cooperative stop; committed datasets не видаляються; незавершений output unavailable.
3. Після успіху Open Lab → 1m → вибрати день. Порожня база показує «Імпортуйте dataset», а не порожній графік із нулями.
4. Header показує active series, UTC bounds і E1 profile. При першому відкритті завантажуються bounded aggregate bars, raw trades не надсилаються у browser.
5. Cursor або E1 row вибирає completed bar; drag range задає [start,end). Таблиця bins отримує лише вибраний interval. Обидва ринки показують власні totals; shared comparison додає paired mask.
6. Користувач записує висновок і зберігає evidence. Success показує observation ID і кнопку Journal. Export містить units/source/rule/revision; display rounding не змінює значення експорту.

#### Flow: ручна зона / причинність

Zone form: market/source, lower, upper, known_at, mode retrospective/causal, optional TradingView URL. lower≤upper, ціни >0, tick-aligned; known_at UTC потрібний для causal mode. Retrospective дозволяє історичний annotation із явним badge і не видає заднім числом сигнал.

API mapping: retrospective→manual_retrospective, causal→manual_prospective. created_at_us задає server; backdated known_at без preregistration не робить annotation causal. Прикріплення до конкретного touch перевіряє eligibility; retrospective snapshot завжди causal_eligible=false.

Trade-touch використовує перший trade з p∈[L,U] після known_at у pinned source, якщо coverage до нього підтверджено. Форма A default retrospective; prospective causal badge доступний лише для immutable preregistration і має label «симульований replay». Межі zone inclusive; часові вікна half-open. За недостатнього покриття — contact unknown. Post-contact evidence доступне лише після закриття відповідного вікна; у historical hindsight-view показується «ретроспективні дані». Автоматичний висновок «absorption» відсутній.

#### Flow: B-S сесія

Start Session вказує market/feed profiles й operational quality, не створює торговий ордер. Перехід Connecting→Observing→Recovering/Degraded→Stopped показує причину. Stop не видаляє історію, bars після остановки не вважаються zero. Reconnect banner має останній reconciled interval, recovery progress та unknown span. Неповний ринок не блокує незалежний інший; paired operations unavailable. Recovered historical E1 не спливає як новий live alert. Після gap CVD має новий segment marker; зміна source profile очищає comparison selection і створює нову series identity.

#### Якість: видимі orthogonal states

| Axis / code | Текст UI | Відображення й обмеження |
|---|---|---|
| coverage complete | «Покриття перевірено за вказаним критерієм» | Tooltip називає критерій, не global source guarantee |
| recovered | «Відновлено, звірено» | Показати source/recovery revision; не приховувати provenance |
| unknown / gap | «Невідоме покриття / пропуск» | Hatched interval + text; залежні E1 unavailable, CVD segment break |
| excluded | «Виключено дослідницькою маскою» | Покажчик конкретної причини/меж; не кнопка silently delete |
| conflict / quarantined | «Конфлікт джерела / карантин» | Numeric finalization blocked; відкривається diagnostics, без last-write-wins |
| lifecycle provisional / revised | «Незавершений / переглянутий» | Revised badge з version; provisional не finalized E1 |
| baseline insufficient / zero | «Недостатньо історії / нульова база» | E1 «недоступно», не false і не infinity |
| freshness stale (B only) | «Давно немає повідомлень» | Час local receive і connection окремо; не твердження про втрату trades |

Zero-volume complete bar відображає V=0, Delta=0, Delta%=«— (zero volume)». Missing bar не має OHLC/volume values. Всі statuses мають текст/іконку: червоний/зелений не є єдиним носієм змісту.

#### Налаштування й numeric presentation

| Control | Старт / правила |
|---|---|
| E1 | TF1m, N60, k2, F0; N positive integer (bounded API), k>0, F≥0; apply per profile, не спільна прихована зміна ринків |
| CVD | UTC-day anchor плюс явні gap resets; ручний anchor окрема action з новим config identity |
| TF | 1/5/15m; resample Buy/Sell sums, Delta% із сум; baseline warm-up показати після зміни |
| Price bins | h = integer grid multiple, origin=0; за capacity error запропонувати coarse step, зберегти interval і вимагати явного Apply |
| Numeric values | Locale display; точні decimal strings у details/export; BTC і USDT/BTC явні; quote volume не називати USD |
| Time | UTC default; Europe/Kyiv optional display з offset/DST. API selection залишається UTC; ambiguous local input вимагає offset |
| Storage | A retention preview/cleanup через локальний CLI з переліком refs, UI показує storage/diagnostics без delete button. B retention окремий milestone |

Відповідь API з іншою query/config/revision не оновлює поточний екран. Loading skeleton не містить вигаданих чисел. Empty valid event list означає «Подій E1 за eligible інтервалами немає»; якщо eligible=0, показати «Немає допустимих перевірок».

#### Footprint і Volume Profile: функціональний дизайн по фазах

A реалізує **один обраний interval як semantic HTML price-bin table**, це компактне executed-volume подання. Totals під таблицею та labels source/market/interval/h обов'язкові. Сортування цін descending; virtualized rows, keyboard navigation, доступний semantic table fallback. Рядки не називаються passive bid/ask.

Після A, якщо додаткова користь підтверджена: multi-bar Footprint як zoomable fixed grid, bar-end labels, Sell|Buy cells, max cell count/LOD, explicit source-limited agg label; пропуск лишає порожній blocked column. VP panel праворуч вибраного interval показує horizontal executed-volume bars, POC row band і [VAL,VAH) band; α0.70 і deterministic ties із специфікації, interval/developing state видимі. Ніякого claim узгодження з іншими платформами за іншого binning/VA алгоритму.

A навігація не показує декоративно заповнені VP або multi-bar Footprint, які ще не реалізовані. Наявність цих screen specifications забезпечує наступність B, але не розширює перший milestone.

#### Декоративний шар і доступність

Перший UI має нейтральну темну палітру з одним accent для selection, не neon trading terminal. Semantic HTML, читабельний tabular font, body≥14px, numeric monospace, contrast WCAG AA target, keyboard focus visible, ≥32px desktop controls. Знаки +/− і текст важливіші за колір; reduced motion. Chart Canvas має доступний numeric summary/table і не є єдиним способом читання.

Обов'язкова функціональна перевірка важливіша за exact pixels: один екран дає відповідь який market/feed, який час, якість, що спрацювало, де journal evidence. Декоративні теми/анімації/редизайн не блокують наскрізний slice.

#### UX acceptance та traceability

API binding: L01 series selector використовує `GET /api/v1/series`; L04 — `GET /api/v1/series/{series_id}/bars` з from_us/to_us/tf та bound revision_id; L05 — `/events`; L06 — `/price-bins` з bin_ticks, limit default500/max2000; paired view — `/api/v1/pairs`. Zone save — `POST /api/v1/zones`; journal save — `POST /api/v1/observations`. A import jobs опитуються polling; B `/api/v1/stream?session_id=` — SSE. Decimal, timestamps та IDs приходять рядками; chart adapter перетворює лише bounded display coordinates, exact details зберігаються. Cursor включає query/revision binding; UI не склеює різні revisions. `422 bin_limit_exceeded` показує форму більшого bin_ticks; pagination bars не означає непомітне обмеження обраного interval. Усі остаточні DTO/помилки визначає API_SPECIFICATION.

| UX test | Перевірка | Scope / requirement |
|---|---|---|
| UX-01 | New dataset → Lab → event → exact reasons → Save → reopen snapshot | A01/A04/A07, FR01/04/07 |
| UX-02 | Raw/agg та два markets видимі у header/tooltip/export, shared cursor не змішує sums | A02/A06, FR01/08 |
| UX-03 | Gap, zero volume, warm-up, excluded, no events, no eligible windows відрізняються | A02/A04, FR05, NFR01 |
| UX-04 | TF/settings change invalidates pending response; config shown; journal unchanged | A03/A04/A07, NFR05 |
| UX-05 | Price-bin totals = interval totals; h overflow explicit; keyboard/table fallback | A05, FR06 |
| UX-06 | Causal zone never triggers before known_at; retrospective badge remains in snapshot | A05, FR03 |
| UX-07 | Import cancel/conflict/disk-full залишає valid dataset і draft note intact | A01/A08, NFR07 |
| UX-08 | Recovering/revised/stale/stop не видають fake final events | B-S, FR09/NFR04 |

Реальна E-Utility 15–20 попередньо вибраних mixed cases із PO й TradingView виконується після usable A/B UI, не симулюється тут. Час аналізу, додана інформація та помилки інтерпретації фіксуються до претензій на користь; synthetic fixture PASS не замінює результат користувача.

#### Chart implementation і prototype gates

A. Lightweight Charts panes для price/Volume/Delta/CVD. Обидві карти отримують UTC time slots, однакові для paired comparison, окремі price/CVD scales і exact data object для tooltip. Shared time cursor синхронізує лише UTC slot; за missing counterpart показує його quality без штучного price marker. Explicit sync toggle with feedback-loop guard та chart resize; CVD лінія фізично розділена на segment boundaries (whitespace placeholder для осі часу; окремий render path для CVD, якщо built-in line з'єднує segments). Color Delta centered at 0 зі знаком. DOM table totals/coverage visible, фокус клавіатури та copied numeric values без Canvas. Shift/drag zoom, TF switching і interval detail не змінюють canonical UTC selection.

Optional multi-bar Footprint. Lightweight Charts candle series + bounded `ISeriesPrimitive` Canvas overlay attached to candle price scale. Derive x from exact bar UTC slot via timeToCoordinate, y via priceToCoordinate of grid edges, render adjacent Sell/Buy halves and delta color; viewport clip, only visible slots/rows, repaint once per animation frame. Pointer converts to time/grid cell and shows exact DTO tooltip. Zoom-out LOD: text лише при достатній висоті сітки ≥14 CSS px і достатній measured width; при меншому zoom явна density без цінових підмін. VP render може використати цей самий price scale для aligned interval band/histogram, без auto-scaling несумісних price grids.

DEV-08 chart spike: 2 × 1440 slots, 1280/1600 CSS width, DPR 1/2, resize+pan+zoom, state changes/reordering, synchronized UTC selection, exact tooltips, gap/reset breaks. DEV-10: ≤2000 occupied bins, oversize/incomplete cases, keyboard plus numeric totals; at most a viewport of DOM rows. Optional footprint spike after A utility: 200 bars × 200 visible grid levels (40k cells cap), text/LOD switches, one gap, color/sign readout, VP alignment; ≥90% animation frames ≤33 ms on target machine during a 10s scripted pan/zoom, no >100 ms main-thread task, coordinate drift ≤1 CSS px at DPR 1/2, visible panning/deallocation after reload. Failure keeps table and deferred enhancement; A scope stands. These are target criteria, require browser measurement.
