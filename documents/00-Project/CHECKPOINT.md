#### Pivot checkpoint — continuation without repeating completed work

#### E3-ZONES-02 · сетап на днях, тижнях і місяцях · 24.12.2026

`feat/e3-zones-02` від `origin/main=418cb28`, два локальні коміти (A, B), чекає R2.
[Receipt](../07-Implementation/E3-ZONES-02.md).

#### E3-ZONES-01 · довге життя формацій · 24.12.2026

`feat/e3-zones-01` від `origin/main=c51c7f2`, два локальні коміти (A, B), чекає R2.
[Receipt](../07-Implementation/E3-ZONES-01.md).

#### E3-TF-01 · таймфрейми сетапу й входу в гіпотезах · 23.12.2026

`feat/e3-tf-01` від `origin/main=6aad738`, два локальні коміти (A, B), чекає R2.
[Receipt](../07-Implementation/E3-TF-01.md).

#### E3-SEED-01 · стабільні випадкові входи · 23.12.2026

`feat/e3-seed-01` від `origin/main=8548e73`, два локальні коміти (A, B), чекає R2.
[Receipt](../07-Implementation/E3-SEED-01.md).

#### FX-IMPORT-UI-01 · імпорт файлів MT5 у застосунку · 23.12.2026

`feat/fx-import-ui-01` від `origin/main=c4ba860`, два локальні коміти (A, B), чекає R2.
[Receipt](../07-Implementation/FX-IMPORT-UI-01.md).

#### E3-YEARS-01 · гіпотеза на багатьох роках · 23.12.2026

`feat/e3-years-01` від `origin/main=fbe076a`, три локальні коміти (A, B, C), чекає R2.
[Receipt](../07-Implementation/E3-YEARS-01.md).

#### E3-EDGE-01 · відкладений період і лічильник спроб · 23.12.2026

`feat/e3-edge-01` від `origin/main=75a225a`, три локальні коміти (A, B, C), чекає R2.
[Receipt](../07-Implementation/E3-EDGE-01.md).

#### E3-UI-02 · екрани сетапів у «Гіпотезі» · 23.12.2026

`feat/e3-ui-02` від `origin/main=def4fcc`, три локальні коміти (A, B, C), чекає review.
[Receipt](../07-Implementation/E3-UI-02.md).

#### E3-COMPOSE-01 · спільний механізм сетапів · 22.12.2026

`feat/e3-compose-01` від `origin/main=3c0bb5b`, три локальні коміти (A, B, C), чекає review.
[Receipt](../07-Implementation/E3-COMPOSE-01.md).

#### SKYDIVE-FIX-03 · виправлення після тесту «Гіпотези» · 22.12.2026

`fix/skydive-qa-02` від `origin/main=e19f75e`, два локальні коміти (A; B і C), чекає review.
[Receipt](../07-Implementation/SKYDIVE-FIX-03.md).

#### SKYDIVE-FIX-01 · знахідки тестування Study · 22.12.2026

`fix/skydive-qa-01` від `origin/main=3812202`, три локальні коміти (A, B, C), чекає review.
[Receipt](../07-Implementation/SKYDIVE-FIX-01.md).

#### FX Study · UI-polish 02 · 22.12.2026

PR #62 (FX UI-polish) злито в `main`: `0066c53`. Наступна дельта Д1–Д7 —
`fix/fx-study-ui-polish-02`, локальні коміти, чекає R1.
[Receipt](../07-Implementation/FX-STUDY-UI-POLISH-02.md).

#### FX-M1-01c · історія й UI · 22.12.2026

FX-M1-01c L0 (#59, `8c6eeac`), hotfix (#60, `4417166`) і L1 (#61,
`36e7125`) увійшли до `main`. [Попередній receipt L1](../07-Implementation/FX-M1-01C-L1.md).
FX UI-polish: [receipt](../07-Implementation/FX-STUDY-UI-POLISH.md), чекає CI та дизайн-звірки.

#### STUDY-DETAIL-HOTFIX-01 · збережені результати Study

Гілка `fix/study-detail-fx-evidence` від `8c6eeac`. [Receipt з перевірками й межами](../07-Implementation/STUDY-DETAIL-HOTFIX-01.md).
**STOP перед R1 review.**

#### FX-M1-01c L0 · підсумок запуску в історії Study

Гілка `feat/fx-m1-01c-l0` від `73dec16`. Read-time `Run.summary`
для FX і crypto та строгий парсер. [Receipt з перевірками й замірами](../07-Implementation/FX-M1-01C-L0.md).
**STOP перед R1 delta review.** PO дозволив один PR. L1 після приймання L0.

#### FX-M1-02b · передача після R2

`feat/fx-m1-02b`, код `0fc3552`, інтегрована база `origin/main=a637748` після PR #57.
Study приймає окрему закріплену тикову Bid-серію за спільною політикою FX-покриття.
Січнева звірка підтвердила 103 придатні хвилини з тіків у розриві M1.
[Receipt і перевірки](../07-Implementation/FX-M1-02B.md). R2 Claude на `f86cb81` — PASS with P3.
Статус CI і перелік P3 — в PR 02b.

#### FX-M1-02a · локальний кандидат

`feat/fx-m1-02a`, код `f75ef9c` від `origin/main=6d9dee1`. Реалізовано
імпорт тикових Bid/Ask, ревізії з `verify`, точні Bid/Ask/Mid бари і звірку
з M1 Bid. Локальна звірка EURUSD і результати тестів у [receipt](../07-Implementation/FX-M1-02A.md).
Наступний крок — незалежний R2 review локальної ревізії.

#### STUDY-SOURCE-01 · локальний кандидат · 21.12.2026

`feat/study-source-01` від `origin/main=385dc9c`. Нові Study маніфести v2
зберігають до 1 MiB вихідного коду. Старі записи v1 читаються на місці.
Windows PR-профіль, цільові тести та перевірки репозиторію пройшли.
[Receipt і перевірки](../07-Implementation/STUDY-SOURCE-01.md).
Наступний крок — незалежний R2 review Claude на локальному коміті.

#### E-R4 · registry детекторів Event Study · 20.12.2026

Гілка `feat/e-r4-event-source` від merge PR #51 `46f8e6b`. R0 `2a96575`
(відновлення mojibake 03A + guard кодування), checkpoint A `f6fbe2a`
(backend registry, побайтова незмінність Swing/FVG ідентичностей і артефактів,
R51-02/03), checkpoint B — frontend registry правил. Implementer — Claude.
[Receipt із SHA, тестами й межами](../07-Implementation/E-R4-EVENT-SOURCE.md).
**STOP перед push для незалежного R2** на локальному commit; потім одна push,
один PR, один required CI. PIV-04/PIV-05 In Progress.

#### E1-D · інтегрована кваліфікація · 20.12.2026

Гілка `feat/e1-price-action-research`, база `374a7a4`. Реальний запуск із UI
й незалежний оракул дали 1 bullish і 5 bearish. Windows PR rehearsal
пройшов. Повний pytest та повтор браузерного сегмента після виправлення
Legacy mock пройшли. [Receipt із SHA, тестами й матеріалами](../07-Implementation/E1-PRICE-ACTION.md#e1-d--інтегрована-кваліфікація--20122026).
**STOP для незалежного focused R2/R1.** Required CI і дані кандидата в PR.

#### E1-C · Research UI для FVG · 20.12.2026

Локальний checkpoint `feat/e1-price-action-research` від E1-B `30302d1`.
Код `bdec78e`: форма FVG, повтор frozen intent, збережені спостереження
та перехід у Inspector до трьох свічок точної ревізії. Локально 246 Vitest,
9 цільових браузерних сценаріїв, build і повторне читання історії E1-B пройшли.
[Receipt із SHA, тестами й межами](../07-Implementation/E1-PRICE-ACTION.md#e1-c--research-ui--20122026).
**STOP після E1-C.** E1-D очікує окремого launch у цьому worktree.

#### E1-B · native streamed FVG Event Study · 20.12.2026

Локальний checkpoint `feat/e1-price-action-research` від E1-A `9c19bb3`.
Native API, воркер та історія підтримують обидва напрями FVG. На копії
кваліфікованої BTCUSDT Spot ревізії перевірено 1 bullish і 5 bearish outcomes.
[Receipt із SHA, тестами й межами](../07-Implementation/E1-PRICE-ACTION.md#e1-b--native-streamed-execution-api-та-історія--20122026).
**STOP після E1-B.** E1-C очікує окремого launch у цьому worktree.

#### E1-A · доменний детектор FVG · 20.12.2026

Локальний checkpoint `feat/e1-price-action-research` від merge PR #50 `374a7a4`.
Готовий точний детектор bullish/bearish за трьома завершеними свічками.
[Receipt із SHA, перевірками та залежностями E1-B](../07-Implementation/E1-PRICE-ACTION.md).
**STOP після E1-A.** Стан E1-B — очікує окремого launch у цьому worktree.

#### ANALYTICS-CI01 · PR #50 · 20.12.2026

На `dd00b2a` локально відтворено відсутню statistics fixture у Windows
browser smoke. Виправлення у тій самій гілці, product diff щодо попереднього
HEAD порожній. [Локальні перевірки і межі](../07-Implementation/STUDY-ANALYTICS-01.md#analytics-ci01--виправлення-windows-browser-fixture).
Delivery HEAD і стан нового Windows/Ubuntu CI фіксуються у PR #50.
**STOP для незалежного focused delta acceptance та PO merge gate.**

#### STUDY-ANALYTICS-01 · 20.12.2026

`feat/study-analytics-01` від перевіреного merge PR #49 `1064a27`. Описова
статистика збереженого Streamed Event Study. Незалежний розрахунок на
повному BTCUSDT Spot pilot збігся з API та перевіреною вкладкою Research.
[Receipt, скриншот і перевірки](../07-Implementation/STUDY-ANALYTICS-01.md).
Delivery HEAD і одноразовий стан Windows/Ubuntu CI фіксуються у PR.
**STOP для незалежного focused R2/R1 review та PO acceptance.**
PIV-04 і PIV-05 In Progress.

#### SCALE-03B-CI01 · PR #48 · 19.12.2026

Виправлено два збої Windows browser smoke на `5c78605`.
[Причини й цільова перевірка](../07-Implementation/STUDY-SCALE-03B.md#scale-03b-ci01--windows-browser-smoke).
Один required CI для нового HEAD, стан у передачі PR.
**STOP для focused review виправлення та PO acceptance.**

#### STUDY-SCALE-03B · Research UI · 19.12.2026

`feat/study-scale-03b-research-ui` від merge PR #47 `2c88c4a`.
Реальний BTCUSDT Spot pilot через Research і streamed API збігся з еталоном
за 12 спостереженнями та 4 підсумками. [Перевірки й скриншоти](../07-Implementation/STUDY-SCALE-03B.md).
Delivery HEAD і стан одного required CI зафіксовані в передачі PR.
**STOP для focused review та PO acceptance.** PIV-04 і PIV-05 In Progress.

#### CI-OPT-01 · PR #47 · 17.12.2026

База `ef6f543`, чинна гілка `feat/study-scale-03a`. Виправлено втрату фокуса
Research після закриття діалогу. Windows PR-профіль збирає 578 pytest,
8 Playwright і окремий real-sync. Ubuntu збирає 1 125 pytest, статичні
перевірки, build і Vitest. [Діагностика, виміри та межі](../07-Implementation/STUDY-SCALE-03A.md#ci-opt-01).
Один required Windows/Ubuntu run на новому HEAD. Після одноразового зчитування
статусу **STOP для focused review CI та діалогу**. Merge потребує окремого дозволу.

#### STUDY-SCALE-03A · Передача для focused R2 · 17.12.2026

`feat/study-scale-03a` після merge PR #46 `57c85a5`. Локальний paged API запускає
Study на одній кваліфікованій immutable Crypto snapshot і публікує результат одним SQLite commit.
Підтверджено HTTP BTCUSDT Spot pilot, same-key retry, reopen і Backup A restore.
[Receipt, тести й обмеження](../07-Implementation/STUDY-SCALE-03A.md).
Один required Windows/Linux CI. **STOP для незалежного focused R2 pre-merge
review** source proof, worker lifetime і публікації. PIV-04/PIV-05 In Progress.
_(Блок реконструйовано 20.12.2026 після втрати кирилиці, LQA-11.)_

#### STUDY-SCALE-02B2 · CI01 · 17.12.2026

PR #46 отримав independent R2 PASS на `b2ae2f1`. Ubuntu CI перервав
transport після 90,037 с. Точний WSL-прогін завершив 43 тести за
68,28 с wall time. Окремий transport timeout становить 150 с.
[Вимірювання та межі](../07-Implementation/STUDY-SCALE-02B2.md#scale-02b2-ci01--бюджет-ubuntu-transport--17122026)

Required Windows/Linux CI і focused CI delta перед PO merge.

#### Початкова передача STUDY-SCALE-02B2 · 16.12.2026

`feat/study-scale-02b2` від `5e7d32c`. Ізольований синтетичний
Study job публікує перевірений артефакт реального worker. Immutable
format-2 run і succeeded job стають видимими в одному SQLite commit.
[Перевірки, crash boundaries і змішаний Backup A](../07-Implementation/STUDY-SCALE-02B2.md)

PIV-04 і PIV-05 залишаються In Progress. Стан required Windows/Linux CI
фіксується в передачі PR. **STOP для незалежного R2 pre-merge review.**

#### Історично · STUDY-SCALE-02B1 · PR #45 merged · 16.12.2026

Independent R2 закрив F01 і CI01 на `6fce68e`. Required Windows/Linux
CI пройшов, merge `5e7d32c` став базою 02B2.
[Перевірки і remediation](../07-Implementation/STUDY-SCALE-02B1.md)

#### Історично · STUDY-SCALE-02A · PR #44 merged · 16.12.2026

Гілка `feat/study-scale-02a` від `0e53c0c` після merge PR #43.
Завершений синтетичний 01B artifact зберігається як immutable run і читається
порційно за UUID після Backup A restore без original market bytes.
Незалежний R2 і required Windows/Linux CI пройшли. PR #44 merged у
`42c15f4` та став базою окремого launch 02B1.
[Перевірки й вимірювання](../07-Implementation/STUDY-SCALE-02A.md)

#### Історично · STUDY-SCALE-01B · PR #43 merged · 16.12.2026

Гілка `feat/study-scale-01b` від `origin/main=4a6c012` після merge PR #42.
Staged codec формує canonical JSONL, перевіряє exact summaries та видає
сторінки з cursor, прив'язаним до перевіреного артефакту. Synthetic oracle
покриває 3240 outcomes і понад 2 MiB у файлі.
[Перевірки, ресурсна проба й межі](../07-Implementation/STUDY-SCALE-01B.md)

SCALE-B-F01, SCALE-B-F02 та SCALE-B-CI01 виправлено у тому самому PR.
PR #43 merged у `0e53c0c` і став базою окремого launch 02A.

#### Історично · STUDY-SCALE-01A · PR #42 merged · 16.12.2026

PR #42 merged у `4a6c012`. Streaming core видає provisional outcomes через
callback і повертає точні підсумки після вичерпання обох входів.
[Перевірки й межі](../07-Implementation/STUDY-SCALE-01A.md)

#### Історично · NATIVE-INSPECTOR-01B · PR #41 merged · 16.12.2026

PR #41 merged у `3cdab313`. Data Hub відкриває точну native crypto-ревізію
або pin в Inspector.
[Перевірки, скриншоти й передача](../07-Implementation/NATIVE-INSPECTOR-01B.md).
PIV-04, загальні source/coverage та FX gates відкриті.

#### Історично · NATIVE-INSPECTOR-01A · PR #40 merged

Native crypto OHLC/Volume/Delta/CVD для точної ревізії. Гілка
`feat/native-inspector-01a` від `origin/main=0e1a3f3` після merge PR #39.
[Перевірки, обмеження й передача](../07-Implementation/NATIVE-INSPECTOR-01A.md).
GitHub підтвердив merge PR #40 у `d9f1a77` 16.12.2026.

#### Історично · Завершені свічки FX · FX-BARS-F01 · PR #39 merged

PR #39, `feat/piv-04-fx-completed-bars`, remediation від reviewed HEAD
`2275ed5`. Публічний pinned reader повертає `unknown` і порожні OHLC за
непідтвердженого покриття. Синтетичні оракули Bid/Ask/Mid перевіряють те саме
ядро агрегації в test-only шляху. RED→GREEN і локальний набір 123 passed.
[Перевірки й обмеження](../07-Implementation/PIV-04-FX-COMPLETED-BARS.md).

GitHub підтвердив merge PR #39 у `0e1a3f3` 16.12.2026. PIV-04 лишається
In Progress. Реальний EURUSD Event Study очікує кваліфікований
BI5 і доказ покриття сесії. FX-Q2 PARTIAL, реальний BI5 FX-Q4 BLOCKED.

#### UX-V2-03 · Market Inspector · 15.12.2026

Кандидат B3/B5 у `feat/ux-v2-03-market-inspector` від `origin/main=52eac4f`, merge PR #37. Незалежні панелі Spot та USD-M Perpetual показують фактичне покриття імпортованих legacy-серій і спільну маску порівняння. Нативні ревізії представлені в Data Hub. [Перевірки, обмеження та скриншоти 1440/1024](../07-Implementation/UX-V2-03.md).

**STOP для focused R1 review і приймання PO.** Точний HEAD і одноразовий знімок required Windows/Linux CI наведено в PR або повідомленні передачі. Після приймання та merge наступний етап потребує окремого FX research launch.

#### Історично · UX-V2-02 · прийнято у PR #37 · 15.12.2026

PR #36 прийнято PO та змерджено як `cbb04db`. Від цього `origin/main` підготовлено Data Hub B2/B5 у `feat/ux-v2-02-data-hub`. Каталог, вибрана версія, ручний план і локальний імпорт доступні в Paper V2. [Реалізація, перевірки та скриншоти](../07-Implementation/UX-V2-02.md).

**STOP для focused R1 review та приймання PO.** Точний HEAD і одноразовий знімок required CI наведено в PR або повідомленні передачі.

#### Історично · UX-V2-01 · прийнято у PR #36 · 15.12.2026

Paper Research V2 для статистики, спостережень, створення, історії й точних даних запуску. Спільний стиль застосовано також до Data й Inspector без функціональних змін. Кластерна аналітика обмежена кваліфікованими crypto feeds за [уточненим scope](../03-PRD/MVP_SCOPE.md). [Перевірки й скриншоти](../07-Implementation/PILOT-UX-01.md#ux-v2-01--paper-research-v2--15122026).
Код `d7f2533`, 96 Vitest, 38 Playwright та 8 повторних Research після responsive корекції. Один required CI із фіксацією стану у research checkpoint. **STOP для focused R1 review та PO visual acceptance**, без merge і наступних задач.

#### PILOT-UX-01 · candidate для focused UI review та PO visual acceptance · 15.12.2026

Гілка `feat/pilot-ux-01` від `origin/main=8e260f9`, перевірений код `02438c8`.
Огляд Event Study за Paper Research, фактичні середні подій і контролю, читабельні горизонти та історія, точні деталі, UI remediation PILOT-F01.
82 targeted Vitest, 18 Playwright, build/static і скриншоти 1440/1024. [Підсумок і перевірки](../07-Implementation/PILOT-UX-01.md).
Один required Windows/Linux PR run, зі знімком статусу у research checkpoint. **STOP для focused UI review і PO visual acceptance**, без merge та наступного етапу.

#### NQ-02B / PR35 — F01 remediation / NEEDS FIX до re-review · 04.12.2026

NQ02B-F01/P2: query range/hash відокремлено від stable qualified series identity.
Actual SDK/resolver prefix/CVD/features/asof RED2FAIL→GREEN7PASS; foreign inputs і
frozen admission/drift guards збережені. Relevant31backend+5edge/71client/1browser PASS.
[Existing receipt/delta/checks](../07-Implementation/NQ-02B.md). Один final required Windows/Linux PR CI,
one read/pending→checkpoint без polling. **STOP independent focused R2 re-review**;
F01 не закрито self-tests/CI. G01 object-source CLOSED, other gates open.
Без merge/PO activation/Study pilot; original qualification receipts/card unchanged.

#### Historical PR10B F-01/F-02 remediation · 03.12.2026

**PR #31 overall NEEDS FIX; F-01/F-02 pending independent closure.** Same branch/worktree `pr10b`,
reviewed `e6f8c77`, remediation code/tests `896f6a3a2f4b6b790ad24e1f34622e7dd8ba5b32`.
Explicit editable recovery лише для доведених pre-creation409; unresolved POST зберігає frozen body/key.
Actual running/cancel_requested stages accepted; unknown stages rejected. Backend/guards/CI budgets unchanged.
[Один receipt/RED→GREEN/checks/limits](../07-Implementation/PIV-05-PR10B.md); final HEAD/PR/one-shot CI у PR metadata.
23 targeted Vitest +10 browser +1 real same-key backend regression/build/hygiene PASS.
Один new required Windows/Linux CI; pending→handoff без polling/artifacts/rerun.
**STOP independent focused delta re-review**, recommendation6.1 Sol High/Standard.
Без merge/full audit/Git cleanup/наступних features; PIV-04/PIV-05 та qualification gates OPEN.

#### Historical PIV-05 PR10B delivery · 03.12.2026

PR #30 accepted/merged `ef8d91e` за direct launch; fresh main → `pr10b` worktree,
branch `feat/piv-05-pr10b-study-setup-jobs`. Setup/preflight/durable intent/status/cancel/results candidate,
code/tests/screenshots `d2d78b535d1ab36a40255659b6b7236124feea32`.
[Єдиний receipt/checks/screenshots/limits/CI](../07-Implementation/PIV-05-PR10B.md); final HEAD/PR/one-shot CI у PR metadata.
65 Vitest +1 backend same-key restart regression +3 new browser PASS;12 existing browser regressions PASS.
Build/static/hygiene PASS. Один required Windows/Linux PR CI, pending→handoff без polling/artifacts.
**STOP independent focused R2 intent/idempotency/state review + PO visual acceptance**, без merge/наступного етапу.
Review recommendation6.1 Sol High/Standard; PIV-04/PIV-05 In Progress та quality/source/FX/PIT/rights/resources/engine gates OPEN.
Нижчі PR10A candidate/STOP записи historical; новий quality/source bridge/pilot не launched.

#### Historical PIV-05 PR10A · 03.12.2026

Direct launch після accepted/merged PR #29, fetched `origin/main=d8d4422`; clean worktree `pr10a`,
branch `feat/piv-05-pr10a-research-history`. Read-only Research history/results/navigation candidate,
code/tests/screenshots `e9a025c5d38b8c323941b7a48ae161f70fa98d4f`.
[Єдиний receipt/checks/screenshots/limits/CI](../07-Implementation/PIV-05-PR10A.md). Final delivery HEAD/PR/CI snapshot — у PR metadata.
45 final targeted Vitest PASS, build/static PASS,4 Research browser +8 existing Data/Inspector regressions PASS.
Один required Windows/Linux PR CI; pending→handoff без polling/artifacts.
**STOP focused R1 UI/state/DTO review + PO visual acceptance**, без merge/PR10B.
PIV-04/PIV-05 In Progress; production studies недоступні при native coverage unknown;
quality/source/FX/PIT/rights/resources/engine gates OPEN. Model recommendation:6.1 Sol Medium/Standard.
Нижчі PR09C candidate/NEEDS FIX snapshots historical, superseded direct accepted PR10A launch.

#### Historical PIV-05 PR09C / Windows test regression · 03.12.2026

PR #29: **F-01 containment independently CLOSED/PASS на `73b5e22`** за current re-review.
Overall delivery **NEEDS FIX**: CI47111538425 Linux SUCCESS, Windows pytest897PASS/1FAIL
через missing live child-exit wait і cleanup termination race. Same branch: narrow test
synchronization candidate; product guards/ownership/CI budgets unchanged.
[Один receipt/source/checks/limits](../07-Implementation/PIV-05-PR09C.md#windows-regression--test-synchronization-candidate--03122026).
Один новий required Windows/Linux PR CI, pending→handoff без polling/artifacts/rerun.
**STOP focused delta review**, без merge/PR10; self-tests не final delivery PASS.
PIV-05 In Progress; native coverage/quality/source/PIT/FX/rights/resources/engine gates OPEN.

#### Historical PIV-05 PR09A candidate · 03.12.2026

PR #26 accepted/merged `9d54bd4`; PR08B2 reviewed6ab474f/CI47051960412 SUCCESS.
PR09A candidate від цього fresh main: pure crypto Event Study, fixed controls/censoring,
offline synthetic JSON. [Єдиний receipt/source/checks/limits](../07-Implementation/PIV-05-PR09A.md).
127targetedPASS/static/example PASS; final HEAD/PR/one-shot required CI status у PR description.
**STOP independent focused R2 review**, без merge/наступних задач; pending CI → handoff без polling.
PIV-04 In Progress; native eligibility/FX bases/Inspector/real-source gates OPEN. PR09B/PR10 окремо.

#### Historical PIV-04 PR08B2 candidate · 03.12.2026

PR #25 accepted + merged `232e3c56efdcd72f54ddc563116d989bcfba29fd`; OBS-F01 independently CLOSED/PASS на d45cd8e, CI46985255334 SUCCESS. PR #23 storage/F01 та PR #24 CI policy accepted/merged; cleanup/adoption не повторюються.

Separate `feat/piv-04-pr08b2-fx-reader` / `pr08b2` від цього origin/main: exact explicit FX revision reader, selected integrity/range/quarantine/read-only/lifetime, offline example. Code/tests/contract `5d079d6fbf812217e7625e67678efeba2a58fec0`; final35readerPASS, relevant storage/crypto/OBS regressions, static/example PASS. [Єдиний receipt/commands/limits/GitHub sandbox diagnosis](../07-Implementation/PIV-04-PR08B2.md). Final HEAD/PR/CI snapshot у PR description; один required Windows/Linux PR CI, pending→checkpoint/handoff без polling/artifacts.

**STOP independent focused R2 review** identity/profile/exact facts/range/quarantine/selected integrity/lifetime; без merge/наступних задач. PIV-04 In Progress; frozen ref не persisted FX pin/GC protection. FX bases/quality/real-source/end-to-end capability checkpoint окремим launch; rights/cost/resources/full history/pins/restore/engine gates OPEN. Подальші candidate/pending snapshots історичні та не визначають поточну чергу.

#### Historical OBS-01 candidate · 03.12.2026

PR #25 **NEEDS FIX until independent OBS-F01 closure**: sanitized server startup/bind diagnostic bridge, app_lifespan_ready semantics; RED actual bind on1689393 →20targetedPASS на fixed candidate. [Finding/remediation/commands](../07-Implementation/OBS-01.md#obs-f01-remediation-candidate--overall-needs-fix-until-focused-closure). One new required PR CI → pending handoff без polling; STOP focused re-review, без merge/PR08B2. Initial self-tests не closure.

PR #24 accepted + merged `864a053dd692a3adf646373047aa9f9fa09bdaca`; reviewed2791072/required CI46978880473 SUCCESS. OBS-01 candidate у `feat/obs-01-local-logging`: bounded stdlib JSONL/stderr, app/HTTP/manual-sync/FX CLI boundaries, allowlisted diagnostics і owner-scoped rotation. [Receipt/tests/limits](../07-Implementation/OBS-01.md). Required Windows/Linux CI → **STOP focused R1 logging/redaction review**, без merge/PR08B2. GIT cleanup не повторюється; PR08B2 — next separate launch, qualification gates open. Старі candidate/pending snapshots нижче historical у власному scope.

#### Historical GIT-H01 / CI-T02 · 02.12.2026

PR #24 focused fix: initial b6635db Windows pytest timed out360s (724passed in357.17s), frontend/browser не виконано. Windows pytest budget600s, Linux/other commands180s і workflow15min unchanged; existing harness6PASS + relevant static checks PASS. [Причина/receipt/команди](../07-Implementation/CI-T02.md#focused-windows-pytest-budget-fix--02122026). Один новий PR CI після push; pending → handoff без polling. Acceptance pending обох green lanes; без merge/наступних задач. Git cleanup не повторювати.

PR08B1 accepted + merged: PR #23, merge `535534b26a928cbe739a48599ac4dd104789a65f`; independent F01 CLOSED/PASS на `6e5addc` (closure: research/operations/piv-04-pr08b1-review-20261202/CLOSURE.md). Scope — synthetic FX storage, PIV-04 In Progress; remaining qualification gates відкриті. Попередній NEEDS FIX нижче historical і superseded цим closure.

Maintenance `chore/ci-policy-streamline` від цього main: PR checks Windows full/Linux portable, push лише main, isolated PR concurrency; approved02.12 operating-policy adoption. [Єдиний receipt/checkpoint](../07-Implementation/CI-T02.md) містить Git cleanup, validation і delivery status. Final required CI → короткий R1 workflow review/PO disposition. **STOP після відкриття maintenance PR, без merge.** Наступна черга після maintenance acceptance: OBS-01 → PR08B2; обидві задачі не launched.

#### Historical PIV-04 PR08B1 / F01 candidate · 02.12.2026

**Overall NEEDS FIX до independent focused closure.** Independent review10be872 підтвердив PR08B1-F01: bytes-only admission допускав root4096→4098 entries, після failed import old revision verify падав. Same PR #23 remediation candidate code `ef3283100c2b7137cefa0c8fba5a438e2ce2aa9a`: existing traversal резервує peak entries до lock/marker/metadata/stage/journal mutations, conservative stage259entries; cap4096/byte reservations/verify guard/orphan policy unchanged. RED2FAIL/8PASS на old code → final80FX storage PASS24.37s, Ruff/format82files/mypy37modules PASS. Required final-head Windows/Linux CI і exact delivery SHA — у PR description; receipt/checkpoint містить failure logs/commands. F01 addressed candidate, **не CLOSED**. STOP independent focused re-review; без merge/PR08B2/Git cleanup/logging/downloads/config activation/backup. Нижчі implementation/CI дані historical для відповідних SHA; prior green CI не закриває F01.

#### Historical PR08B1 implementation delivery · 02.12.2026

PR #22 accepted+merged `afd80b1ace6d4298b1153bfbf478e14e27931c5e`, refreshed origin/main/GitHub verified; PR08A independent focused R2 PASS на e0c74c9 companion FINAL_REVIEW прочитано. Окремий worktree `pr08b1`, branch `feat/piv-04-pr08b1-fx-store`; original dirty screenshot збережено.

PR08B1 candidate code/tests/contract `9f71ca901ef66f579db8661a1a9526808e071066`: local immutable FX ZSTD quote/quarantine fragments/manifests/revisions, verified no-op/non-overlapping append, explicit conflict, atomic publication/restart/verify, shared owner/heavy та actual native-close lifetime. **506 targeted PASS/3 local physical-symlink SKIP на99c7cc4; final admission fix9f71ca9 —70storage PASS**, Ruff/format82files/mypy37modules PASS. Admission резервує artifacts+manifest+SQLite growth/journal; попередній CI наab64826 superseded, required CI має бути на final HEAD. [Receipt/checkpoints/commands/limits](../07-Implementation/PIV-04-PR08B1.md); exact delivery HEAD/required Windows full+Linux portable CI/actual PR comments у PR description. **STOP independent focused R2 review** schema/facts/interval conflicts/atomicity/recovery/ownership/cancel; CI/self-tests не independent PASS.

**PIV-04 In Progress. PR08A accepted у local/synthetic scope; PR08B1 candidate; PR08B2 pinned FX Research SDK reader pending окремий acceptance/merge/launch.** FX bars/features/HTTP/UI/network acquisition/scheduler/engine/backup integration відсутні. FX-Q2/03 rights/channel/cost, FX-Q4 real-source, FX-Q5 resources, full-history/FX pins/backup/restore/runtime/engine gates OPEN. Без merge/PR08B2/market downloads/AWS/credentials/PO data/config activation/реального backup/Task Scheduler. Нижчі snapshots historical у власному scope.


#### Історично: PIV-04 PR08A · 02.12.2026

PR #21 merged `878a28f63f946f2ed331a3b8122722b2e417fab5`, fetched origin/main verified; PR07C independent PASS25c200b companion review прочитано, accepted у bounded scope. Separate `pr08a` worktree / `feat/piv-04-pr08a-local-fx`; original dirty screenshot збережено.

PR08A candidate: bounded local BI5 decoder (explicit hourly/day/scaling/container), immutable quote/quarantine records із original size bits, separate quality/incomplete failure semantics; pinned IANA calendar/session conversion та explicit closure evidence. Synthetic/local only. [Receipt](../07-Implementation/PIV-04-PR08A.md) містить commands/limits/evidence; exact delivery SHA/required Windows+Linux CI/actual PR comments у PR description. **STOP independent focused R2 review** exact scaling/timebase/source order/quote semantics/DST; self-tests/CI не independent PASS.

PIV-04 **In Progress**. PR07 crypto bounded slices accepted; PR08A local/synthetic qualification candidate, **PR08B native FX storage/reader integration окремий launch**. FX-Q2/03/channel/rights/cost, FX-Q4 real-source і FX-Q5 production resources, full-history/source-quality/runtime/restore/engine gates відкриті. Без merge/наступної частини/market downloads/PO Store/config activation/backup/tasks/UI/engine. Нижчі snapshots historical у власному scope.


#### Історично: PIV-04 PR07C · 02.12.2026

PR #19 independent focused R2 **PASS** на `82a2237`, companion FINAL_REVIEW прочитано; merged `9c55a1f36c47dd8727d6e2b2e51dd4c8a48d567d`. PR07B accepted у bounded completed-bars scope. Refreshed `origin/main=78fb678` також містить merged screenshot-only PR #20. Separate worktree/branch `feat/piv-04-pr07c-causal-features`; сторонній dirty `dev-01.png` у original checkout збережено.

PR07C code/tests/example `64c1156c3062ac07ee66926751a15662b532cae6`: immutable typed feature/bar refs, backward availability as-of/shared eligibility та bounded configurable strict high/low swing baseline. Unconfirmed tails мають null availability/lag; available-but-unavailable records блокують старі значення. Native unknown → null, latest-final/missing source evidence збережені. **211 targeted PASS**, Ruff/format75files/mypy34modules/example PASS; [receipt/AC/commands/limits](../07-Implementation/PIV-04-PR07C.md). Required final Windows full/Linux portable CI → **STOP independent focused R2 review**, self-tests/CI не independent PASS. Exact delivery SHA/CI/comments disposition — у PR description.

**PIV-04 In Progress; PR07C candidate, PR08 FX/calendar pending.** Remaining catalog (BOS/SMC/FVG/ATR/etc.), public Strategy/ResearchContext/EventStudy/engine та native HTTP/Inspector/chart switch не реалізовані цим slice. Native quality/PIT/real-source/rights/resources/production/restore gates відкриті. Без merge/наступної частини/PO Store/downloads/config activation/backup/Scheduler. Нижчі snapshots historical у власному scope.

#### Історично: PIV-04 PR07B · 01.12.2026

PR #18 independent focused R2 **PASS** на `1b54889`, companion FINAL_REVIEW прочитано; merged `e3086162b027d12102962618dcc15d3cbd581187`, GitHub/fetched origin/main verified. PR07A accepted у bounded reader scope; нижчі PR07A candidate/STOP записи історичні.

`feat/piv-04-pr07b-exact-bars` від цього main: bounded completed crypto bars1m/5m/15m, exact OHLC/B/S/V/Delta/Delta%/notional/agg count, explicit anchor/warmup/reset segmented CVD. Code/tests/example `0099013c367d6463926974f9992d37e03f0716a4`; [receipt/commands/limits](../07-Implementation/PIV-04-PR07B.md). **Native coverage залишається unknown: metrics unavailable, complete scan не підвищує coverage.** Eligible math перевірено окремими declared hand fixtures. Targeted152PASS, Ruff/format69files/mypy30modules/example PASS. Required exact-delivery Windows full/Linux portable CI → **STOP independent focused R2 review** exactness/quality/causality/lifetime; self-tests/CI не independent PASS.

PIV-04 In Progress; PR07B candidate. PR07C remaining causal feature helpers/MTF-as-of/swings AC за потреби та PR08 FX/calendar pending, не launched. Native HTTP/Inspector/chart switch, frontend, EventStudy/engine, persistent caches поза slice. Remaining backup/pin/settings UI deferred; PIV-03 production restore/resource/correction та rights/real-source/resources/engine/FX/production gates open. Без merge/deploy/наступного scope/PO Store/downloads/config activation/backup/Scheduler.

#### PIV-04 PR07A current · 01.12.2026

PR #17 merged `8ee6d561832233a8eafeb23d33b8207f00f7d187`, GitHub/fetched `origin/main` verified. UI-R04A technical PASS `093287c` та PO acceptance підтверджені direct launch; нижчі UI-R04A candidate/STOP записи історичні.

Окрема `feat/piv-04-pr07a-pinned-reader` від цього main: immutable `DatasetRef`, exact native crypto `iter_batches`, selected-artifact validation, context-owned native lifetime. Code/test/example `7575bb89b5bc127529c81ff06ce3d6665b781e90`; [receipt/commands/limits](../07-Implementation/PIV-04-PR07A.md). Final targeted SDK29PASS; related pins/ingest/backup/native metadata199PASS/3SKIP на попередньому SDK test set, Ruff/mypy/example PASS. Required exact-delivery Windows full/Linux portable CI → **STOP independent focused R2 review** identity/time/order, pins/integrity, streaming lifetime. Self-tests/CI не independent PASS; без merge/deploy/наступної частини.

PIV-04 In Progress: PR07A candidate; **PR07B exact bars/causal features та PR08 FX adapter/calendar pending**, не launched. Native Inspector/HTTP bars/UI chart switch не входять у PR07A. PIV-03 accepted slices prerequisite, production restore/resource/correction qualification open; не Completed. Remaining backup/pin/settings UI deferred. Engine/FX/rights/resources/real-source/production/restore gates unchanged; PO Store/downloads/config/backup/Scheduler не активовано.

#### UI-R04A current · 30.11.2026

API-UI-02A independent overall **PASS; F-01/F-02 CLOSED** на `cf8c2b3`; companion F02_CLOSURE прочитано. PR #16 merged `17285c9bd8bff574d628a5b459371b27a7aae131`, GitHub/fetched main verified. Нижчі API-UI-02A NEEDS FIX/pending records історичні й superseded цим closure у bounded backend scope.

Direct UI-R04A launch у `feat/ui-r04a-manual-sync` від цього main. [Receipt, checks, screenshots і scope](../07-Implementation/UI-R04A.md); code `86bd99164e27ea89604e02a393fa0a206fd11aac`. Strict manual-sync client + Data Hub config/plan/page5/explicit bounded start/status/receipt/cancel; reload-safe original intent, explicit same-key retry, known-ID GET reconnect, visible polling/stale guards. Local117Vitest/36targeted pytest/build/static та21+1Playwright PASS;12screenshots1440/1280/1024. Required exact-delivery Windows/Linux CI → **STOP focused state/idempotency review + PO visual acceptance**, без merge/deploy. Self-tests не independent PASS.

Test-only CI follow-up `ee4acf0`: initial Windows push/PR CI failed у real-browser harness startup через TEMP8.3alias→Store resolved path mismatch; product/static/431pytest/117Vitest/21browser passed. Actual alias reproducer1FAIL/1PASS→2PASS; canonical scratch.resolve() fix, real offline browser1PASS. [Failure/digests/commands](../07-Implementation/UI-R04A.md#hosted-windows-ci-follow-up--30112026). Frontend/screenshot bytes unchanged; new required exact-head CI після actual harness code change → той самий STOP review/PO gate.


Решта API-UI-02/UI-R04 operations/settings/pins/backup deferred; actual PO config/Store/market downloads/backup/Scheduler не активовано. SDK/engine/FX/rights/resources/production/restore gates open. Старі launch/STOP snapshots нижче historical; наступний scope не запускається автоматично.

#### API-UI-02A F-02 remediation · 30.11.2026

CI follow-up: initial3b802cf PR Windows/Linux PASS, push Windows1FAIL/430PASS через existing F-01 observer race stopping-before-intent. Deterministic reproduction збережено; test-only `f3b4f0568732f88c802f8eb4e871fffebd37daff` додає bounded Event barriers із preserved assertions, F-01 product untouched. Final119targeted/static PASS; [failed receipt/final proof](../07-Implementation/API-UI-02A.md#f-02-focused-remediation--30112026). Новий required exact-head CI після actual test delta → STOP re-review; не rerun unchanged code. Overall NEEDS FIX/F-02 pending, F-01 CLOSED.

Independent F02_REVIEW_AND_PROMPT.md: **overall NEEDS FIX**, previous overall PASS/merge recommendation withdrawn; **F-01 CLOSED** на `1e7e1d9`, preserved. Actual PR #16 comments прочитано: один unresolved P2 discussion_r4739820534 = F-02. Clean continuation тієї самої branch. Code `f02440aca6d55256649ecaa6e4f12bcbd711b39a`: current-control guard для cancellation terminal mapping; historical reasons/backoff/publication/keys/owner/shutdown незмінні. [Receipt/red→green/actual tests/preservation](../07-Implementation/API-UI-02A.md#f-02-focused-remediation--30112026):2new real retry/blocked regressions,119targeted tests/Ruff/mypy PASS. Required exact-head Windows/Linux CI → **STOP independent focused R2 re-review**; F-02 pending closure, не self-PASS. Без merge/наступного етапу/UI-R04/market downloads/activation; qualification gates unchanged. Нижчі F-01 pending/initial records historical.

#### API-UI-02A F-01 remediation · 30.11.2026

PR #16 independent **NEEDS FIX** на `2c8080a`; clean continuation у тій самій `feat/api-ui-02a-manual-sync`. Code `3a4b1551bf58a27a9795adf3e1db3d6d797f5e2d`: best-effort shutdown cancel intent, mandatory cancel/join, independent ordered lifespan cleanup та exception-safe AppSync/Jobs joins перед owner release. [Receipt/raw red→green/probe/fingerprints](../07-Implementation/API-UI-02A.md#f-01-focused-remediation--30112026). New9lifecycle cases;117relevantpytest/Ruff/mypy PASS, reviewer probe now owner closed/worker stopped/no exception. Required final exact-head Windows/Linux CI → **STOP independent focused R2 re-review**, F-01 лишається pending reviewer closure. Без merge/deploy/наступного етапу/UI-R04/market downloads/PO activation; усі qualification gates unchanged. Initial candidate/CI нижче не independent closure F-01.

#### API-UI-02A current · 30.11.2026

UI-R03 technical PASS/F-01/F-02 CLOSED на `e885ea2`; PO visual acceptance прийнято direct launch; PR #15 merged `29b0ee796e3fdc77919a9f6baf005c3eef155131`, GitHub та fetched main verified. Clean start, branch `feat/api-ui-02a-manual-sync` від цього main; inherited diff відсутній. [Contract](../04-Architecture/API_SPECIFICATION.md#api-ui-02a--manual-historical-sync-v1) додано перед implementation; [receipt](../07-Implementation/API-UI-02A.md) містить actual checks/failures/evidence та code SHA.

Implemented candidate: manual-only registered config, read-only bounded plan, additive version1 owner ledger, durable idempotency/admission, actual same Store.heavy/owner, targeted cancel, joined shutdown, interrupted restart без relaunch. 19new offline tests PASS; targeted facade+historical sync+lifecycle до фінального ledger-failure test:92PASS. Full local/required exact-head Windows/Linux CI фіксуються у receipt/PR. **STOP independent focused R2 review після PR/CI**, без merge/deploy/UI-R04/market downloads/actual task registration/PO activation/backup. Remaining operations/settings/pin/backup facade separate; engine/rights/real-source/resources/production/scheduler/restore gates open. Нижчі UI-R03 candidate/NEEDS FIX entries superseded лише цим accepted closure.

Final code `322c5025cce970b5e0c61e40ddcc027d95a107ac`; full local unrestricted exit0:415pytest/5existing physical-symlinkSKIP,78Vitest,10Playwright/static/build/pip/child cleanup PASS. [Raw failed/final receipts і fingerprints](../07-Implementation/API-UI-02A.md#final-local-delivery--30112026). First full5FAIL:2v1 OpenAPI regressions fixed із unchanged assertions,3sandbox hardlink creation failures; justified repeat unrestricted, hardlink checks PASS. Після final full product/test diff відсутній; docs-only delta, next required PR CI → STOP R2 review.

#### UI-R03 F-01/F-02 remediation · 30.11.2026

PR #15 independent review **NEEDS FIX** на `e25d1c8`; direct scoped remediation у тій самій `feat/ui-r03-native-data`, clean start. Code `2292b11f3ef779622d0a46a01ffa3b243ea96ea8`: legacy-only labels, lazy bounded10-entry partition/source pages, exact-copy disclosure, compact revision IDs і UTC display. [Receipt/actual checks/screenshots](../07-Implementation/UI-R03.md#f-01f-02-focused-remediation--30112026): build/78Vitest/10Playwright PASS, initial legacy selector failure preserved. Required Windows/Linux CI → **STOP independent focused re-review + PO visual acceptance**; F-01/F-02 залишаються NEEDS FIX до reviewer closure. Без merge/deploy/API-UI-02/UI-R04. Нижчі candidate записи історичні.

#### UI-R03 current · 29.11.2026

API-UI-01B independent focused R1 PASS на `ece9f87`, PR #14 merged `e1e1656`. UI-R03 у `feat/ui-r03-native-data` від merged main: native datasets, explicit revisions і existing pins у Data Hub; [receipt](../07-Implementation/UI-R03.md). Code `fa73aa6fa30fdf672337af21169ff58fd5f1eb84`, local browser10PASS, typecheck/build та76Vitest PASS; screenshots synthetic fixture. Required Windows/Linux CI → **STOP focused UI/state review і PO visual acceptance**, без merge/deploy. Native Inspector/bars потребують SDK; наступний API-UI-02 лише окремим launch, UI-R04 залежить від нього. PIV/engine/FX/rights/resources/production/restore gates open. Нижчі launch/candidate записи історичні.

#### UI-R03 — launch checkpoint · 29.11.2026

Direct launch із `research/operations/ui-implementation-plan-20261128/UI-R03_LAUNCH_PROMPT.md`. GitHub підтвердив PR #14 merged `e1e16568f28169a5a3f18f6ca59f6ece1bbd4e54`; `git fetch origin` оновив main до цього SHA. Clean start, branch `feat/ui-r03-native-data` створено від refreshed `origin/main`; до цього запису сторонніх змін не було. Operating policy, current checkpoint/queue/UI plan, launch та початок design handoff прочитані. Existing Data Hub і native client оглянуто. Product code, tests, screenshots, CI і PR ще не виконано. API-UI-01B independent PASS наведено у launch, окремий review evidence ще потрібно прочитати.

Продовження: перевірити `git status --short; git rev-parse HEAD`, прочитати `research/operations/api-ui-01b-review-20261129/FINAL_REVIEW.md`, design manifest/previews та relevant UX/API contracts; реалізувати isolated native Data Hub з manual pagination, explicit pinned revision, independent abort/stale guards і чесними availability states. Далі targeted state/browser tests, final screenshots1440/1280/1024, required Windows/Linux CI, receipt та окремий PR. STOP для focused UI/state review і PO visual acceptance, без merge/deploy/API-UI-02/UI-R04. Цей checkpoint — незавершена робота, не acceptance або CI PASS.

#### API-UI-01B current · 29.11.2026

API-UI-01A independent focused PASS на `0c9bd54`, PR #13 merged `7663f90`; research FINAL_REVIEW прочитано. Clean launch від refreshed main у `feat/api-ui-01b-native-client`. Code `3bfb5337de457d180ad34a53ca4148449635aa83`: окремий strict native metadata client, без visible UI/backend/schema/dependency змін. Actual synthetic backend HTTP fixtures6identities/old pin, native+legacy Vitest76PASS, typecheck/build PASS. [Receipt](../07-Implementation/API-UI-01B.md). Required Windows/Linux CI → **STOP focused R1 review** parsing/identity/linkage/pages/errors; без merge/deploy/UI-R03. Наступне UI-R03 лише окремим launch. PIV/SDK/engine/FX/rights/resources/production gates open. Нижчі launch/candidate записи історичні.

#### API-UI-01A · 29.11.2026

Code `1bf4f34ab1322c50e5a8d4a273a059080e81db97`; final local full exit0:396pytest/5existing physical-symlinkSKIP,49Vitest,9Playwright/static/build/pip/child cleanup PASS. Усі22нові native tests PASS, physical hardlinks включені. [Actual commands/fingerprints/receipts](../07-Implementation/API-UI-01A.md). Product/test diff після full відсутній. Required exact-delivery Windows/Linux CI і final docs SHA — у PR delivery; **independent focused review pending**, не self-PASS. Next review targets: explicit root/security, real profiles/exact strings, pinned failure/availability та read-only/WAL old/new boundary.

Direct PO launch із companion `API-UI-01A_LAUNCH_PROMPT.md`: CWD/Git/concurrent changes перевірено, clean start; PR #12 merged і fetched `origin/main=c9a5b129045502e61f7652f0975a992d105b61fb`. Branch `feat/api-ui-01a-native-metadata` створена саме від main. Research `ci-t01-review-20261129/CLOSURE.md`: retrospective focused **PASS / F-01 CLOSED** на `63bbd43`; historical NEEDS FIX нижче superseded лише у CI-T01 scope.

Additive metadata-only reader/routes/explicit server root implemented; [contract](../04-Architecture/API_SPECIFICATION.md#api-ui-01a--native-metadata-v1), [receipt](../07-Implementation/API-UI-01A.md) — commands, code SHA, checks, limitations. Одна SQLite read transaction, actual manifests/profiles/exact strings, existing pins без latest fallback, no sync startup/DDL/market scan. **R2 candidate: required CI → STOP independent focused review; без merge/deploy/UI-R03.** Далі лише за окремим launch API-UI-01B strict client consumption, потім dependent UI-R03. PIV-03/engine/FX/rights/resources/production-volume/restore gates лишаються open. Нижчі candidate/STOP records історичні у власних scopes.

#### CI-T01 · 29.11.2026

PR #12 F-01: harness reviewed PASS, overall NEEDS FIX через push Windows browser capacity_busy при immediate reload, не pytest timeout. Прямий scope amendment — лише deterministic E2E request/state/worker completion перед healthy reload. Actual response + diagnostics heavy_busy=false, Spot/emptyPerp/URL/history збережені; product/locks без змін. Targeted regression → same PR push → push і PR exact-head CI → STOP focused F-01 re-review. Без merge/API-UI-01/UI-R03.

PR #11 / UI-R02 independent focused PASS на `65b5d29`, merged `4e686219613101c3872061bb3cd0c9616db18c76`. Clean start; direct launch CI-T01 у `fix/ci-t01-check-timeouts` від actual origin/main. Code `f0712a89b6325d755cee4abc67c4764eca3e2949`: Windows pytest360s, інші180s, timeout receipt із partial output і зупинкою. [Receipt](../07-Implementation/CI-T01.md); targeted6PASS. Final Windows full PASS374pytest/5physical-symlinkSKIP,49Vitest,9Playwright; pytest95.20s/budget360s. Required CI та PR delivery pending; потім один PR і STOP для focused tooling review, без merge/API-UI-01/UI-R03. Нижче UI-R02 candidate/recovery — historical.

#### UI-R02 launch · 29.11.2026

Delivery candidate: code `f81a6630c9603bf25559906c2bf5f22bb9e676ec`, final local full PASS368pytest/5physical-symlinkSKIP,49Vitest,9Playwright; [receipt](../07-Implementation/UI-R02.md). Далі docs/evidence commit, push, один PR та required Windows/Linux CI, потім STOP focused visual/state review; без merge/UI-R03. Нижче recovery і launch записи — historical.

PR #10 independent focused PASS на `671eab936537b4e190ed6df68f89ae3c80c244d0`, merged `9c9147044ff96d9928bb46690e847a8a16d7ec2a`; push Windows CI initial pytest timeout усунуто одним targeted rerun, final checks SUCCESS (CI-T01 лишається open). Clean старт, branch `feat/ui-r02-data-inspector` від fetched origin/main. Direct launch D0 → Data Hub → Inspector → states послідовно, один PR; required CI, STOP без merge/UI-R03. Нижче UI-R01 candidate/recovery records historical.

Recovery: робота розпочата, **UI-R02 не завершено**. Незакомічений diff: portable operating policy/AGENTS pointer, часткові FX/Perp qualification notes та UI plan, перший крок Data hierarchy — datasets перенесено перед джерелами без зміни job logic. `npm --prefix frontend run build` PASS; `npm --prefix frontend test` 49 PASS на цьому проміжному стані. Потрібно завершити D0 (benchmark follow-up, navigation/status/queue reconciliation), Data/Inspector/state presentation, visual/behavior acceptance, receipt, hygiene, commit/push/один PR і required CI. Не називати проміжні перевірки фінальним acceptance; не запускати UI-R03/merge. Джерело: `research/operations/ui-implementation-plan-20261128/UI-R02_LAUNCH_PROMPT.md`; робоче дерево зберегти, no reset/stash.

#### Поточний slice — UI-R01 Paper Research · 28.11.2026

Delivery checkpoint: [PR #10](https://github.com/vladshender/liqva-screener/pull/10) OPEN, branch `feat/ui-r01-paper-foundation`; code `40cd1b1`, docs/evidence delivery `8a6dee18be64b0b2b3ef6ee366a72021f7f7c705`. Push виконано; standard hygiene PASS441files/416links/16ignoreprobes, violations0. Цей checkpoint є наступним docs-only commit; executable tree і final local receipts незмінні. Залишилося перевірити required Windows full/Linux portable CI на actual PR HEAD і доповнити PR delivery; після SUCCESS — STOP independent UI/code review. Якщо роботу знову перервано, почати з PR #10/actual HEAD/CI, не повторювати implementation або full local runner. Без merge/UI-R02.

Recovery checkpoint після переривання: implementation commit `40cd1b1af58446a764747aa0418218cee4cd93fe` збережений; executable tree незмінний, local full PASS у `tmp/ui-r01/checks-final.json` і [tracked copy](../07-Implementation/ui-r01/checks.json). 23 fixture screenshots + source/acceptance receipts у `documents/07-Implementation/ui-r01/`; docs/evidence staged, ще не delivery commit на момент цього checkpoint. Interrupted hygiene process не залишив receipt — повторюється лише read-only hygiene, не full pipeline. Залишилося: final hygiene → docs/evidence commit → push → окремий PR → required Windows/Linux CI → STOP independent UI/code review. Без merge/UI-R02. Фактичні delivery SHA/PR/CI записуються у UI-R01 receipt/PR; не повертатися до реалізації з нуля.

PR #9 / PIV-03 PR06 отримав independent **PASS** на `889eb54095e3457fc6e66edc24cd52e6bd71a5c9` і merged у `a20287dc3e9b027264f723b1d87bded59d778a9f`; GitHub та fetched origin/main перевірено. Новий direct PO launch: `feat/ui-r01-paper-foundation` від цього main. Paper shell/tokens/controls/session-safe navigation поверх чинних Data/Inspector APIs; backend/schema/locks/dependencies без змін. [Canonical UI plan](../05-Roadmap-Backlog/UI_IMPLEMENTATION_PLAN.md), [UI-R01 receipt](../07-Implementation/UI-R01.md).

Code `40cd1b1af58446a764747aa0418218cee4cd93fe`; final local full exit0:368pytest/5physical-symlinkSKIP,49Vitest,9Playwright/static/build/child cleanup PASS. Required exact-delivery CI та final docs SHA — у PR delivery.

**UI-R01 candidate — independent UI/code review pending. STOP після PR/required CI**, без merge/deployment/UI-R02. Наступний UI-R02 — Data Hub/Inspector presentation за окремим launch. PIV-03 In Progress; native reader/operations HTTP bridges, engine/FX/rights/resources/production-volume/restore gates відкриті. Нижче — historical delivery records; їхні pending/STOP не є поточною чергою.

#### Історично: PR06 candidate — STOP для independent review · 28.11.2026

PR05 independent PASS на `f759faa`, PR8 merged `31ed29f56e8636e1560760598c27a092b868dc27`. Direct launch за [PO-P09](../02-Decisions/2026-11-28_Backup_Policy.md) виконано у `feat/piv-03-pr06-scoped-backup`; inherited12tracked+1policy збережено й включено окремим docs commit `c576d49`. [Один PR06 receipt](../07-Implementation/piv-03-pr06/README.md) містить inventory/CLI/rollback/limits/actual evidence. A backup/restore implemented metadata/manifests/settings без market bytes; B separate manual initial/incremental selected crypto-v2 filesystem snapshots із shared-reference reuse. New-root old/new pins/facts перевірено після source unavailable; backup validity/data integrity/full-run reproducibility розділені. Retention/source GC лише preview, no deletion; UI/server→PC transport deferred.

Local Windows full PASS:368pytest/5physical-symlinkSKIP,41Vitest,8Playwright,build/static/pip та owned-child cleanup. Focused50PASS/1SKIP; initial Windows flush defect і restricted hard-link failure збережені у receipt. Exact final SHA/required Windows full+Linux portable CI — у PR delivery; self-tests не independent PASS. **PIV-03 In Progress; STOP для independent PR06 review після PR/required CI.** Без merge/deploy/actual PO backup/market downloads/task registration/next features. Full-run/engine, production-volume/rights/resources/power-loss/correction/compaction gates відкриті. Нижче — historical delivery records у власному scope.


#### PIV-03 PR05 — manifests/pins · 28.11.2026

Startup: actual CWD `D:/projects/liqva screener/app`, clean `feat/piv-02-pr04-historical-sync`, HEAD `d5895df16139a4f5fe7cbab161bcb11bc3b1e035`. Elevated fetch підтвердив origin/main `63f1088edbed079bb8262f76d4c5b801d401f8ea`; GitHub PR7 merged. Нову `feat/piv-03-pr05-manifests-pins` створено саме від цього main. Independent companion F01 re-review прочитано: PASS на d5895df, PR04-F01 CLOSED. PIV-02 implementation slices accepted; real-source/resources/rights/scheduler/physical-console gates відкриті. Старі receipts не перегенеровано; reset/stash/history rewrite не виконувалися, чужого diff на старті немає.

PO authorizes bounded PR05 implementation/tests/commits/push/PR/required CI. Minimal additive immutable pin tables у crypto-v2.sqlite3, existing manifests/revisions/active/shared bytes reused; bounded offline CLI/application service. [PR05 receipt](../07-Implementation/piv-03-pr05/README.md) — фактичні commands/results/source identity/limits/rollback. Baseline hashes і originals: ignored `tmp/piv-03-pr05-20261128/`; User Store не відкривався. **PIV-03 In Progress; STOP для independent review PR05**, без merge/deploy/downloads/task registration/PR06/SDK/engine/UI integration. Наступні historical records збережено у власному verification scope.

Actual final Windows full:317pytestPASS/3physical-symlinkSKIP,41Vitest,8Playwright,static/build/pip та actual child cleanup PASS; [raw receipt/source identity](../07-Implementation/piv-03-pr05/README.md).377baseline files і78historical JSON receipts поза scoped docs збережені. Final SHA/PR/required Windows full+Linux portable CI — у PR delivery після commit; independent PR05 PASS не заявлено.

PR05 CI follow-up: initial run46127450823 на6ea05a7 виявив test-only reason mismatch external symlink (`source_outside_root` замість очікуваного `source_link`); product guard працював fail-closed. Assertion виправлено, додано internal/external cases; focused46PASS/2physical-symlinkSKIP, staticPASS. Original full JSON/source receipts збережено на6ea05a7; final test fingerprint/evidence — [CI portability](../07-Implementation/piv-03-pr05/ci-portability.json), actual final head/CI — PR8 delivery. Product code unchanged; independent review PR05 pending.

#### PR04-F01 — scoped fairness remediation · 28.11.2026

Actual CWD `D:/projects/liqva screener/app`, clean start на `feat/piv-02-pr04-historical-sync`, baseline/PR7 HEAD `b6a623a912aa77efbcec0a4aea900205278a1423`; open/unmerged підтверджено через GitHub. Прочитано independent FINAL_REVIEW, REMEDIATION_PROMPT, independent_queue_probe.py та queue-probe-expanded.json у companion `research/operations/piv-02-pr04-review-20261128/`. Чужих змін немає; originals/review evidence не змінюються.

PO authorizes focused fix/tests/commit/push/required exact-head CI у тому самому PR7. Product diff3additive lines: stable sort selected objects за existing persisted next_retry, tie = explicit plan order. Schema/eligibility/limits/cooldown/source selection/PR03 publication/native cleanup/ownership unchanged. Regression red5FAIL → green5PASS, включно all-verified queue й8actual child-process restarts. [Receipt/evidence](../07-Implementation/piv-02-pr04/README.md) — актуальні commands/results/identity/limits. **NEEDS FIX до focused independent re-review PR04-F01**; PR03 SIGINT F-01 не перевідкрито. Без merge/deploy/task registration/real downloads/PIV-03. Нижче — historical initial delivery, не current acceptance.

Actual `.venv/Scripts/python -B scripts/check.py --receipt tmp/pr04-f01-20261128/checks-final.json` exit0/PASS:271pytest/2physical-symlinkSKIP,41Vitest,8Playwright,build/pip/Ruff/mypy/native/server cleanup. [Actual full receipt](../07-Implementation/piv-02-pr04/f01-checks.json), [red/green/source identity](../07-Implementation/piv-02-pr04/f01-regression.json);379other baseline files unchanged, historical JSON evidence preserved. Exact final commit/remote CI — у PR7 focused delivery після commit. Local full не повторювати без code change/failure reason.

#### PIV-02 PR04 — поточний slice · 28.11.2026

Startup: CWD `D:/projects/liqva screener/app`, clean `feat/piv-02-pr03-crypto-ingest`, HEAD `e0bccb7c49113bea0dd1cd9721961832512e21da`. Fetch підтвердив actual origin/main `7d1fc065e0007137f0e3c3656edf938fed0fe5fa`, PR6 merged; branch `feat/piv-02-pr04-historical-sync` створена саме від main. Independent `sigint-rereview-20261128/FINAL_REVIEW.md` прочитано: F-01 CLOSED/PASS на e0bccb7. Чужих/concurrent changes на старті немає; reset/stash/history rewrite не виконувалися.

Direct PO launch authorizes implementation/tests/commits/push/PR/CI. Shared `historical_sync` config/planner/progress та CLI реалізовано з PR03 pipeline; OS writer exact app root + actual Store.heavy, separate v2 output. Bounded checksum/ZIP/HEAD acquisition, monthly404 fallback, no-op, retry/backoff/cooldown, correction conflict, app worker shutdown join, Task Scheduler opt-in preview/apply commands. [Один PR04 receipt](../07-Implementation/piv-02-pr04/README.md) містить actual commands/results/identity/CI/usage/rollback. Historical receipts/PR03 measurements не регенеруються.

Next gate: **STOP для independent review PR04**, PIV-02 In Progress. Без merge/deployment/task registration/market downloads/full history/FX/pins/restore/engine. Нижче — незмінена історія попередніх verification scopes; старі PR03 NEEDS FIX superseded PASS та merge.

PR04 actual checks: focused129PASS; `.venv/Scripts/python -B scripts/check.py --receipt tmp/piv-02-pr04-20261128/checks-final.json` exit0/PASS —266pytest/2physical-symlinkSKIP,41Vitest,8Playwright,build/static/pip,actual child stop/reap. [Full receipt](../07-Implementation/piv-02-pr04/checks.json), [fingerprints/baseline76unchanged blobs](../07-Implementation/piv-02-pr04/source-identification.json). Initial full failure (obsolete sentinel-append assertion) та pre-verifier-change PASS збережені в ignored tmp; final run виконаний після shared verifier Control change. Final exact commit/PR/remote CI — у delivery report; pending CI не названо PASS.

#### PR6 F-01 — focused SIGINT remediation · 27.11.2026

Independent finding `research/operations/piv-02-pr03-review-20261127/SIGINT_FOLLOWUP.md`: **NEEDS FIX**, supersedes prior PASS/merge recommendation на baseline `d9100491a964f59088dd9eafb505f9ee3361cdaf`. Actual CWD/HEAD/branch перевірено, clean start на `feat/piv-02-pr03-crypto-ingest`; чужого diff немає. Direct PO authorization лише focused fix/tests/PR6 delivery/CI, без merge/deploy/PR04. Historical receipts/research finding збережені.

Minimal fix: handler робить лише sticky bool assignment, без Event.set/lock/native/cleanup/I/O. CLI owns/join dispatcher, який interrupt-ить під existing nonrecursive connection lifetime lock; previous handler restored after cleanup. Programmatic cancel preserved, immediate request visible to check/terminal state; native pointer cleared + close під тим самим lock, writer root не звільняється раніше actual native/staging/metadata cleanup. Publication transaction/schema/caps/dependencies/API/UI unchanged.

Red: production main handler under acquired control.lock timed out20s; child terminated/reaped, marker entered_control_lock без return. Green focused83PASS (new6SIGINT + crypto/v1 ingest/storage), Ruff/format/mypyPASS. New children cover main-thread production handler/controlled validate+finally native.close/repeated SIGINT/cancel/active DuckDB work including main-thread SQL/terminal cancelled/old snapshot+bytes/next process writer ownership; all timeout→terminate/kill→communicate/reap. Initial UDF test harness required absent NumPy: replaced by native query/query_progress, dependencies unchanged. [Actual receipts/commands/source hashes/limits](../07-Implementation/piv-02-pr03/README.md#sigint-f-01-focused-remediation).

Tests use `signal.raise_signal`, including a trigger thread while main executes SQL; це не external physical Windows console Ctrl+C/GenerateConsoleCtrlEvent qualification. Prior resource measurements remain historical before this fix; benchmark не повторювався. Final fix SHA/full runner/hygiene/required Windows/Linux CI записуються у focused delivery. **NEEDS FIX до independent focused re-review; STOP без merge/PR04.**

Actual final local full command `.venv/Scripts/python -B scripts/check.py --receipt tmp/piv-02-pr03-20261127/sigint-full-checks.json`: exit0/PASS200pytest/2SKIP,41Vitest,8Playwright,build/pip/Ruff/format42files/mypy19modules; owned child stopped/reaped. Module SHA256 `e838276b321d011a71fb0e3833bf490a4a2d6f19143a84fe788cd02716a597ca`; [focused source/runtime/no-mutation receipt](../07-Implementation/piv-02-pr03/sigint-followup.json).371baseline files outside the4tracked remediation paths unchanged; new test/evidence additive. Exact final commit SHA and required CI — PR6 focused delivery; local PASS не independent re-review.

#### PIV-02 PR03 — bounded Crypto ingestion/ZSTD · 27.11.2026

Direct PO launch PR03 отримано; CWD `D:/projects/liqva screener/app`, clean starting tree. Git fetch actual origin/main `c2bb1f8b44199889d46034c29bcf2e7f12aafb82`; GitHub підтвердив PR5 merged. Нова branch `feat/piv-02-pr03-crypto-ingest` від цього main. PR02 independent review PASS на `67e995fe842897cdc627c36814699addc2c26617` прочитано: PIV-01 accepted саме як types/mapping/API compatibility, без attribution ingestion/pins/restore.

Additive `liqva.crypto_ingest`:6instrument/market agg identities, explicit daily/monthly/header/no-header/time profiles, checked exact facts/provenance, streaming canonical CSV + bounded DuckDB sort/dedup, immutable daily ZSTD artifacts. Separate marked v2 root та OS writer lock, stage/read-back/fsync/rename → one SQLite revision+active pointer+job success transaction. Other dates/revisions reuse existing bytes; repeat source dataset no-op, conflicting event rejects entire job. Coverage always unknown; legacy mask не переноситься. Existing v1 code/storage/API/client/locks/pins не змінено; tests лише isolated roots, без user Store access/migration.

[PR03 receipt](../07-Implementation/piv-02-pr03/README.md) містить actual commands, exact code/input/runtime identification, independent integer/Decimal facts, crash/cancel/no-mutation evidence, resource measurements і delivery CI. Initial development failures (DuckDB CREATE VIEW prepared parameter; empty fixture extra blank line) виправлені. Initial per-row-insert experiment interrupted; streaming typed CSV bulk load прийнято до final qualification. Sampled RSS/temp не гарантовані peaks; не extrapolate full-history.

Implementation commit `10f4ec5`:57focusedPASS; full runner exit0/PASS194pytest/2SKIP,41Vitest,build,pip/Ruff/format/mypy19modules,8Playwright, child stopped/reaped. Stronger actual second-interpreter OS-lock test після full runner1PASS, product unchanged. Standard post-staging hygiene exit0/PASS375files/302links/16ignoreprobes;77existing product/test/tooling/dependency/workflow/config blobs unchanged. Measurements2000/8000rows:0.298133/0.781676s, sampledRSS56,336,384/65,994,752B, sampledstage687,273/2,707,750B. Наступний docs delivery commit не змінює tested product tree; exact delivered head і final required CI results фіксуються у PR delivery, pending CI не є PASS.

STOP для independent code review PR03 після PR/required CI. PIV-02 In Progress, PR04 planner/headless scheduler pending separate launch. Merge/deploy/download/backfill/наступні features не авторизовані. Нижче — незмінена історія попередніх checkpoints.

#### PIV-01 PR02 — API/client compatibility candidate · 27.11.2026

Direct PO launch після PR4 merged `d27577642c38f99ea7abf372b051ccb3ed65a917`; PR01 independent review PASS прочитано, весь research/audit не повторювався. Actual CWD `D:/projects/liqva screener/app`; branch `feat/piv-01-pr02-api-client` від verified origin/main. Inherited9FXdocs files збережені byte-identical із before copies/hashes/exact diff у ignored `tmp/piv-01-pr02-api-client-20261127/`; окремий commit `b23b760a19afae85caa2b8ec5609a94d8ffc2de0`, standard post-staging hygiene PASS358files/268links.

Реалізовано GET `/api/v2/instruments`, `/datasets`, `/datasets/{s2}/revisions/{UUID}`, `/datasets/{s2}/bars`, `/pairs`. Pure PR01 mapping + already-owned app Store/Bars/read_pairs; pinned legacy UUIDs окремо від i2/s2, без migration CLI/нового writer lock/schema/pointer mutation. Type catalog, imported datasets, model/data qualification та capabilities розділені; catalog/reader/data bounds явні. Реальний Data/Lab read/selection/import-refresh/reload використовує strict typed/runtime-validated v2 client; v1 imports/jobs/cancel/session збережені через adapter. Несумісні pairs блокуються, standalone panels незалежні; redesign немає.

Implementation commit `4d38537`. Actual commands/results/code+input+runtime fingerprints/no-mutation/CI delivery — у [PR02 receipt](../07-Implementation/piv-01-pr02/README.md). Initial full run мав2OpenAPI expectation failures і1browser harness timeout; причини виправлені зі збереженням v1 schemas/history, initial receipt лишився в ignored output. Final local full runner PASS137pytest/2SKIP,41Vitest,build,7Playwright; додатковий browser прогін8PASS перевіряє v2 network path і incompatible feed selection. Exact delivered SHA/remote CI фіксуються у PR delivery після publication; до завершення remote checks PASS не заявлено.

STOP для independent code review PR02; merge/deploy/наступні milestones не авторизовані. PIV-01 Completed не заявлено до review gate. FX rights/reliability/storage, engine/funding/margin, durable v2 store/pins/restore та решта downstream gates відкриті. Нижче збережена історія попередніх checkpoint scopes.

PR5 initial CI на c1ee986: Linux SUCCESS139pytest/41Vitest, Windows browser capacity_busy у новому feed-selection test при passing pytest/build/Vitest. Downloaded artifacts/SHA256 і targeted helper ordering correction описані у receipt: exact new job+refreshedrevision+native heavy exit, без product/guard changes. Required CI final head/result — у PR delivery; failure не підміняється локальним PASS.

27.11.2026 · Stage: documentation/research reconciliation та independent Final Audit завершено; **F-01 docs remediation — focused review PASS, переданий PO; readiness PIV-01 PR01 PASS**. Нова концепція PO: [PRD](../03-PRD/PRD.md), канонічний [index](../README.md).

#### FX benchmark / continuation — 27.11.2026

Новий PO input `research/R3-forex-storage-benchmark-results.md` інтегровано: [qualification card](../08-Pivot-20261127/FOREX_BENCHMARK_INTEGRATION.md), [verification JSON](../08-Pivot-20261127/forex-benchmark-verification.json). Повністю прочитані primary JSON/CSV:56daily/1344hourly entries,1736parsed fields parity і totals PASS; raw-file byte transfer unavailable, report-declared hashes не independently verified; BI5/Parquet/source script відсутні. Full benchmark/network diagnostic/paid calls не повторювалися. OD-02partial: decoder/sourcequality/productruntime/coverage та reliability OPEN; FX-Q2…Q5 і PR08/PR19 AC доповнені. Working envelope300–450GB excludes allCryptoZIP≈206GB; with retained ZIP≈506–656GB before independent backup/retention. Existing originals/caps/config незмінні.

PR4/PR01 independent review PASS на87b53ff збережено у `research/operations/piv-01-pr01-review-20261127/FINAL_REVIEW.md`. До PR02 перевірити merge. Поточний FX docs delta зроблено Work без product edits/index/refs/commit; він не входить у reviewedPR4SHA. Preserve uncommitted docs, не add їх у PR4 автоматично; у наступному авторизованому VSCode delivery зберегти окремим docs commit перед API edits; це може бути в PR02 без нового повного documentation audit. Повтор pivot audit/усіх tests не потрібний.

#### PIV-01 PR01 — launch та implementation, 27.11.2026

Прямий PO prompt авторизував лише PR01 implementation/tests/branch/commit/push/PR. GitHub підтвердив Documentation PR3 merged, merge `7a9680d75226119dc1a944dc9cd5f0e7335c4903`; fetch→нова `feat/piv-01-pr01-identity-mapping` від verified origin/main, чистий старт. Baseline347file hashes у ignored `app/tmp/piv-01-pr01-20261127/before-state.json`; previous refs і source originals не переписувалися.

Реалізовано v2 types/contracts, deterministic identity/key namespaces, explicit UTC/time/Decimal profiles, separate FXQuote/Execution capabilities, вузький v1 read-only mapping/reader і CLI dry-run. Source root тільки offline/quiescent під OS writer lock; no activation/user-store migration. Original v1 modules/IDs/queries/DTO/routes/UI unchanged. Golden-based pinned query та 7-event dry-run repeat/rollback підтверджені на isolated fixtures, source/inbox16files byte-identical. [Receipt/checks/reports](../07-Implementation/piv-01-pr01/README.md) — актуальна evidence цього slice; попередні audit receipts не перегенеровано.

Фактичні checks: focused pytest81PASS/2SKIP (Windows physical symlink privilege); `.venv/Scripts/python -B scripts/check.py --receipt tmp/piv-01-pr01-20261127/checks-final.json` — exit0/PASS (pip/Ruff/mypy17modules,132pytest PASS/2SKIP,20Vitest, build,7Playwright, child stopped/reaped). CLI dry-run — exit0, identical repeat,7mappings і16/16source/inboxfiles byte-identical. Code/input/runtime identification та rollback proof збережені у linked receipt; full pipeline повторно без code change не запускається. Self-review correction: UTF-8 manifest byte cap і contained control/lock paths; red→green test та justified repeat full pipeline PASS. Final Git hygiene/staged review та exact commit CI — у PR delivery.

PR02 (API/client compatibility), ingestion/sync/FX decoder, durable v2 store/pins та всі engine/FX execution/Journal milestones не розпочаті. Engine/data/rights/resource/restore gates лишаються відкритими. STOP для independent code review PR01; без merge/deployment/PR02.

#### Documentation delivery — 27.11.2026

Прямий PO prompt авторизував окрему гілку, curated staging/commits/push і PR у main, без merge/deployment/product implementation. CWD `D:/projects/liqva screener/app`; старт HEAD `f0192f110bccb271c60a41c789213d4e2344f6b2`, попередня гілка `feat/ui-01-penpot-m1`; поточна docs-гілка `docs/product-pivot-delivery`. Remote main `dc518aab96575aa062bf4e341e2bc6f15a938bb7`, PR2 merged; стартовий HEAD є ancestor main з ідентичним tree. Усі 22 tracked modifications + 24 untracked files збережено; before copies/diff у ignored `app/tmp/docs-product-pivot-delivery-20261127/`.

Independent Final Audit завершено; F-01 docs-only focused review PASS отримано від PO у delivery prompt. PIV-01 PR01 readiness PASS не закриває engine/funding/FX/data/rights/resource/restore gates. Інвентаризація, зовнішні evidence hashes і актуальні delivery checks — у [RECONCILIATION](../08-Pivot-20261127/RECONCILIATION.md). DELETE=0: явних зайвих дублікатів немає; historical receipts/research/PoC/archive/tmp evidence збережені. Full local product pipeline не повторюється; наступна дія — review Documentation PR, потім окремий launch PIV-01 PR01. Merge та реалізація не авторизовані.

Delivery checks: `python -B tmp/docs-product-pivot-delivery-20261127/check_prospective.py` exit 0 (347 files /244 links, broken=0, 10 ignore probes); `git diff --cached --check` exit 0; після curated staging actual `python -B scripts/repository_hygiene.py --check` exit 0 / pass=true (347 tracked /244 links, manifest/ignore errors=0). 69 product/test/tooling/dependency/workflow paths unchanged проти старту та remote main; F-01 execution/validation/PIV-10 slice unchanged. Після цього запису виконується final staged recheck; його receipt `app/tmp/docs-product-pivot-delivery-20261127/standard-hygiene-final.stdout.json`, final SHA/CI — у Documentation PR. Product full local pipeline не повторювався.

Нижче — записи попередніх етапів у їхньому початковому verification scope; їхні snapshots не перегенеровуються.

#### F-01 docs-only remediation — 27.11.2026

Джерело: `research/operations/pivot-final-audit-20261127/FINAL_AUDIT.md`, F-01, `REMEDIATION_PROMPT.md` та `causality-counterexample.json` у sibling research. Issue F-01; CWD `D:/projects/liqva screener/app`, branch `feat/ui-01-penpot-m1`, HEAD `f0192f110bccb271c60a41c789213d4e2344f6b2`. Before-edit snapshot: усі 378 audit paths byte-identical; HEAD/branch/status/staged збігаються з audit, 22 tracked modifications + 24 untracked files збережено. Лише execution/validation/PIV-10 AC та цей checkpoint: causal scheduled exit, future-only fill, явний failure без retrospective fill або outcome filtering; fixture requirements записані, production FX execution не реалізований і не перевірений.

Engine/funding, FX benchmark/channel/source-rights та disk gates збережені; downstream limitations не змінюють PIV-01 readiness. Product code/tests/dependencies/DB/config не змінювалися; stage/commit/push/merge/branch switching і PIV-01 не виконувалися. Next step — STOP для focused review F-01, не launch.

Цільові перевірки: `python -B tmp/f01-remediation-20261127/run_checks.py` exit 0 — docs assertions 8/8, prospective tracked∪untracked hygiene PASS: 347 files, 240 local file links, broken=0, prohibited/large/secret/ignored paths=0. Викликаний ним `python -B scripts/repository_hygiene.py --check` — exit 1 / pass=false: усі 45 occurrences пояснені tracked→untracked links, інших violations немає; це не standard hygiene PASS. `git diff --check` — exit 0. Evidence/originals/точний remediation diff у ignored `app/tmp/f01-remediation-20261127/`; перевірки документації не є production FX tests. Final Audit та historical receipts не переписані.

#### Funding follow-up — 27.11.2026

[Investigation](../08-Pivot-20261127/FUNDING_INVESTIGATION.md) and [receipt](../08-Pivot-20261127/funding-investigation.json): 24 synthetic runs /8 scenarios PASS for investigation assertions. Native funding cashflow remains0; custom SimulationModule correctly applies ±0.50USDT, before/after exposure and single-event duplicate guard. Callback/cache verified. Native position realized_pnl excludes this external wallet adjustment: funding ledger/reporting/margin qualification still pending. Engine production readiness unchanged; no product implementation or dependency changes.

PO can free500+GB on D:; this is a planned budget after cleanup, not measured available space. Forex benchmark is running separately; await supplied results without rerun.

#### Verified baseline / scope of changes

Repo `D:/projects/liqva screener/app`, branch feat/ui-01-penpot-m1, HEAD f0192f110bccb271c60a41c789213d4e2344f6b2, initially clean; PR2 merged independently confirmed. Current product code 53d3d49. Work не виконував commit/push/merge/branch/reset/stash, не змінював product files/tests/dependencies/DB чи permissions. Поточний diff — documentation/AGENTS/evidence; hashes protected68files у[baseline receipt](../08-Pivot-20261127/baseline-and-input-verification.json), [finalcheck](../08-Pivot-20261127/final-consistency.json).

#### Completed phases / evidence

A: source/docs/test/CI inventory і impact audit. B: target identity/precision/atomic storage/pins/quality/budget design. C: primary-source research+bounded free aux probes, без full history/paidcalls; Forexbenchmark не повторювався. D: neutral causal PythonSDK contracts + R4questioncatalog. E: engine comparison, installedWindowsNautilus1.231.0; nativeFX/crossmarket/repeat PASS, funding0vs−0.50 USDT → NOT_QUALIFIED; Decimalreference601prefixchecks і named cases; не заявляти sixnativecasesqualified. F: minimum statistical/OOS/trial/cost/uncertainty protocol. G: targetUX/Journal spec, існуючий Penpot/UI reused без дизайнових edits. H/I: archive+canonical rewrite, migration/PIVroadmap, final consistency controls.

Inputs verified: all33 850objects,30benchmarkrecords/CSVparity,693ZIP=205 923 935 973B; rawZSTD130.243766 GB forecast. PrimaryZIP/script/manifest benchmark absent: no independent rawrevalidation. FirstfundingREST record може матиemptyassociatedmark. Dfree≈207.9 GB baseline, fullZIP+raw>336 GB beforeFX/backup; no bulkdownload authorized.

#### Working evidence / reproduction

Original inputs і prompt: `D:/projects/liqva screener/research/change_concept` unchanged. Isolated scripts/env/checkpoint: `research/change_concept/review-20261127`. Small scripts/receipts copied into app `documents/08-Pivot-20261127`, no engineenv in Git. PoC dependencies frozen inside JSON. `verify_inputs.py` не перезаписує baseline receipt; для rerun використовувати новий output location/version. Original docs archive: `research/change_concept/review-20261127/pre-pivot-20261127.zip` (local companion) із hashmanifest.07implementationreceipts/history retained.

#### Continue

Не повторювати entire M1 audit/benchmarks/скачування. Reviewer читає index, audit, changed contracts і evidence; перевіряє PIV-01 readiness, version/funding gap, v1compatibility/masks/precision, storage/rights gates. Після independent PASS — docsdelivery і PIV-01 launch у VSCode. New PO Forex/R4 inputs → corresponding qualification/OD/contracts, не глобальний rerun. Нерозв'язані data/engine gates є в [Open decisions](../02-Decisions/OPEN_DECISIONS.md).

Archive clarification: pre-pivot ZIP збережено у companion research/change_concept/review-20261127, у Git лишаються original-path/hash manifest і baseline f0192f1. No ZIP exception у .gitignore; canonical history guide визначає recovery. Original archive entries26 перевірені.
