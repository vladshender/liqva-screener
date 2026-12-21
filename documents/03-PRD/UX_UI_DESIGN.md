#### UX / інформаційна архітектура та Trading Journal v2

##### Paper Research V2

Фактичні токени в [`:root` style.css](../../frontend/src/style.css) використовують світлу бірюзову палітру та системні шрифти офлайн. Їм відповідають набір `LiqvaResearchV2` і дошка F0 «Foundations V2» (`47acae3f-8aa1-8068-8009-20a1305f3041`) на сторінці [Penpot · Liqva — UX-D01 · Trader-first](https://design.penpot.app/?screen=workspace&team-id=3db45ae8-1dfd-81ce-8009-003ac78d991e&file-id=e7ca6b81-c0d3-8029-8009-003ba4fb8f8e&page-id=6d39acad-5ffd-8091-8009-19911c602ef8).

| Призначення | Фактичні значення |
|---|---|
| Фон, поверхня, піднятий блок | `#F5F7F6`, `#FFFFFF`, `#ECF2F1` |
| Текст, другорядний текст, текст на акценті | `#182F35`, `#526A70`, `#FFFFFF` |
| Декоративна межа, сітка, рамка контролів | `#D2DFDF`, `#E5EEEE`, `#7E9294` |
| Акцент, наведення, активний фон | `#17666B`, `#105358`, `#E4F1EF` |
| Позитивний, негативний, попереджувальний стани | `#147458 / #EEF6F4`, `#AA2638 / #FBEAEB`, `#794519 / #FFF5E5` |
| Відступи й розміри тексту | 4/8/12/16/24/32/40/48 px і 12/14/16/20/28/32 px |
| Контроли й поверхні | Висота контролів 40 px, фокус 2 px, межі 1 px, `--radius-sm: 8px`, панелі 12 px, чипи 7 px |
| Шрифти | Segoe UI / system-ui, Consolas / Liberation Mono |

Paper Research v1.1, D3.2, M1 і їхні скриншоти залишаються історичною основою. [Походження дизайну й посилання на дошки](../05-Roadmap-Backlog/UI_IMPLEMENTATION_PLAN.md#provenance-та-прийнятий-дизайн).

#### Навігація без зайвих екранів

Target primary: **Data Hub · Research · Strategies · Backtests · Journal**. Analytics — контекстний result view / Compare всередині Research/Backtests, не дубльована сторінка з іншими числами. Settings — utility entry. На кожному milestone показувати лише реалізовані маршрути; без disabled майбутнього меню. До появи Research лишити працездатні Дані/Market Inspector; `?view=lab` — legacy alias. Lab стає optional Market Inspector, а не головний trading terminal.

| Екран | Основні controls / дані | Progressive disclosure |
|---|---|---|
| Data Hub | Instrument/feed/type, available dates, quality, active/pinned snapshot, sync status, disk usage; Import/Sync/Backfill | Source hashes/schema/terms, partition exceptions, revisions і diagnostics |
| Research / Event Study | Definition version, datasets/time/horizons, protocol, Run; saved history | Control sample, overlap/regime policies, advanced parameters |
| Strategies | Name/version/code hash, local source registry, requirements, parameters, run history | Environment lock/diff/trusted-code boundary; код редагується у VS Code |
| Backtest setup | Signal vs execution instruments, date/data refs, account/capital, strategy params, execution profile | Fees/funding/margin/swap/slippage assumptions; missing-data preflight |
| Results / Compare | Equity/drawdown, net metric cards, trades/cashflows/events tables, comparability labels | Formula/version/units, quality exclusions, uncertainties, lineage і raw export |
| Journal | Реальні угоди, status/instrument/setup/version/risk/net result, filters і Add | Partial fills/costs/screenshots, mistakes/discipline/comments, edit history |
| Settings | Data root IDs/disk budget, sync schedule, timezone display, backup status, calendars | Effective profile versions, restore verification, advanced resource limits |

Market Inspector retains four panes candles/Volume/Delta/CVD лише для supported crypto trade data. Для Forex — price basis Bid/Ask/Mid і quote activity окремо; не показувати порожні Delta/CVD із вигаданим0. Exact values visible on demand; chart numeric precision fallback не забирає таблицю/copy. 1440/1280 adjacent й1024 stacked pattern повторно використовувати там, де потрібне порівняння; результатам частіше достатньо широкої таблиці й performance chart. Детальні свічкові графіки кожної симульованої угоди не будувати.

#### Основні flows

##### NATIVE-INSPECTOR-01B · графік точної нативної ревізії

У Даних відкрийте вибрану crypto-ревізію або розв’язаний pin і натисніть
«Відкрити графік». Inspector показує один повноширинний графік OHLC,
Volume, Delta і CVD. Початкове 30-хвилинне UTC-вікно починається опівночі
першої дати з маніфесту. URL зберігає точну серію, ревізію, діапазон і TF.
Оновлення сторінки та навігація «Назад» і «Вперед» відновлюють це посилання.
«До Даних» та «Графіки імпортованих серій» доступні з кожного стану.
Графіки імпортованих серій зберігають вибрані ринки
й парний режим читання як окремий робочий сценарій.

Покриття перевіряється для вибраного вікна. Невідоме покриття, виключений
слот і перевірений нульовий обсяг мають окремі стани. CVD починається з
локального якоря вікна й розривається разом із сегментами SDK; джерело
позначене latest-final. Точні значення, таблиця, копіювання JSON і
доказ покриття доступні поруч із графіком.
[Параметри й межі API](../04-Architecture/API_SPECIFICATION.md#native-inspector-01a--нативні-завершені-свічки-crypto).

Data→select period→preflight quality/disk→job→qualified snapshot→Research/Backtest. Strategy version→requirements check→pinned inputs+execution assumptions→Run→saved immutable result→Compare→Export. Backtest comparison попереджає про різні inputs/costs/calendar/fidelity; не показує різницю як чистий strategy improvement, якщо змінились інші умови.

UI research history: date/name/type/strategy version/period/instruments/status, coverage, net result summary і reproducibility state. Повторний запуск — «Run again» із preset, новий ID. Наявність latest corrected data не підмінює старий run. Cancel явно очікує worker exit; committing не cancel; reload reconnects до persisted job, а не стартує його знову. Progress indeterminate до відомого work denominator, processed partitions/rows/stage, без fake percentage.

#### Стани та попередження

Loading показує query/run identity і прибирає stale results. Empty catalog → register/import; empty events/trades → successful zero findings лише за successful run+coverage, не network/data failure. Unknown/excluded/market closed/zero activity/model unsupported — окремі причини. Missing counterpart не блокує standalone analysis. Funding/fees/spec/quote absence блокує відповідний strict profile з переліком missing prerequisites; exploratory assumptions помітні **до запуску і в результатах**, не сховані в technical details.

429 retry після Retry-After, no retry storm;410 revision unavailable із restore/new-store distinction;422 input/numeric/capability reason без blind retry; conflict requires source/provenance check; interrupted process offers new idempotent attempt. Warnings не тільки кольором; charts доступні таблицею/keyboard. Reduced motion, clear focus, labels/units, UTC canonical і local display option без зміни identity. Windows native controls/fonts і actual chart attribution можуть відрізнятися від Penpot; ніяких зовнішніх CDN fonts за замовчуванням.

#### Trading Journal contract

`RealTrade`: instrument/provider/account alias, side, entry/exit fill records (UTC,qty,price,currency), commission/funding/swap/other costs, initial planned risk/SL optional, strategy version/setup tags, status open/closed, note/mistakes/discipline, attachment hashes. Size/cost currency exact; FX conversion policy explicit. Real fills не simulation outputs і не обов'язково збігаються з backtest periods. Net PnL authoritative з fills/cashflows; manual override має reason і version, не стирає calculation.

Create→validate→save→attach raster screenshots→review→new edit version. Видалення/редакція — audited soft-delete/new version для записів, attachments cleanup лише коли unreferenced. Screenshots/comments приватні й не telemetry. Невідомий initial risk → R unavailable, не0. Backtest vs Reality у MVP — side-by-side manual link/comparability; автоматичне matching/causal performance claims post-MVP. Жодних broker trading credentials або реальних orders.

#### UI acceptance

Design implementation після contract milestones, малими feature slices з реальним API. 1440/1280/1024 DPR1/2, keyboard editing/cursor isolation, no horizontal page overflow, exact copy/export, stale response guards, warning visibility, persistent job reload. Screen-reader/other browser та PO utility залишаються окремими acceptance; старий screenshot не підтверджує нові екрани. Paper Research PO approval чинне; read-only frame properties за потреби, без нового design audit.
