#### PILOT-UX-01 · Event Study для трейдера · 15.12.2026

База `8e260f9510ee21402e83ba32120693ddcd03d700`. Гілка `feat/pilot-ux-01`, перевірений код `02438c83cce3da6a3d76c897bdd643f7397991b9`. R1, focused UI review і PO visual acceptance очікуються.

- Paper Research за `eventResults.png`. Спочатку назва події, ринок, діапазон, правило підтвердження й картки з явним горизонтом. Порівняння показує збережені середні подій і контролю на спільній шкалі з нулем, з таблицею та знаменниками під графіком.
- Відсотки формуються з точних десяткових рядків через BigInt. Нуль, малі додатні й від’ємні значення та відсутній результат відображаються окремо. Точні числа, UTC μs, UUID, хеші, джерела й дії копіювання доступні в деталях. Історія показує час і короткий ідентифікатор зі збереженням порядку курсора. PILOT-F01 виправлено у формулюванні загальної доступності та передумов запуску, без змін у preflight чи quality guards.
- Збережені застереження про описові результати, synthetic, source-only та latest-final. Backend, API, математика, persisted DTO, залежності й архітектура без змін.

##### Перевірки

- `npm.cmd run test -- src/features/research/presentation.test.ts src/api/research.test.ts src/api/studyJobs.test.ts src/api/qualifiedStudy.test.ts` — 82 PASS.
- `npm.cmd run build -- --outDir ../tmp/pilot-ux-01/site` — TypeScript/Vite PASS. Vite попередив про розмір основного чанка понад 500 кБ.
- `playwright test e2e/research.spec.ts e2e/study-jobs.spec.ts --workers=1` із локальними HTTP-підстановками та `LIQVA_PILOT_UX_CAPTURE` — 18 PASS. Перевірено порожні вибірки, усі спостереження без результату, Perp/synthetic, точне копіювання, клавіатуру, переходи/перезавантаження, сторінки історії, preflight і збереження intent. Початкові три браузерні збої виправлено адресною прив’язкою підпису вибірки та уточненням локаторів.
- Скриншоти actual Chromium 1440×1000 і 1024×1260 переглянуто. Збережено у `research/operations/native-quality-20261204/pilot-01/po-feedback-20261215/pilot-ux-01-evidence/` поза продуктовим Git. Браузер прочитав збережені HTTP-відповіді pilot із чотирма фактичними середніми. Новий кількісний запуск і доступ до PO Store не виконували.
- `git diff --check` PASS. Один required Windows/Linux PR run. Його одноразовий знімок фіксується в дослідницькому checkpoint після відкриття PR.

**STOP** для focused UI review та PO visual acceptance. Без merge і наступного етапу.

#### UX-V2-01 · Paper Research V2 · 15.12.2026

[PR #36](https://github.com/vladshender/liqva-screener/pull/36) · `feat/pilot-ux-01` · перевірений код `d7f2533ca18f55edfdb93be92e2f9b4bb5ded423` від попереднього HEAD `3204c7c`, база `8e260f9`. [Погоджений V2 handoff](../../../research/operations/ui-implementation-plan-20261128/UX-D01_V2_CHECKPOINT.md).

- Статистика на збережених підсумках. Спільна нульова шкала з фактичними середніми та знаменниками. Панель контролю з’являється лише за наявності точок порівняння. Повторні вимірювання показано окремо від числа подій.
- Вкладка спостережень з фільтрами, посторінковим переглядом і точною карткою вибраного рядка. Огляд групує часові інтервали лише для однозначних точок, звірених зі збереженими підсумками. Клавіатурні вкладки, Escape і повернення фокуса з діалогу «Дані запуску». Оригінальні поля, дії копіювання та посилання доступні в деталях.
- Налаштування, перевірка вибраної версії й історія мають окремі панелі. Незмінні формати введення UTC μs, правила preflight, відновлення frozen intent, скасування, статус і курсор історії. Дата в нативному полі вводу залежить від локалі браузера. Ціновий графік на зафіксованій версії, експорт, реєстр довільних правил і Backtest потребують окремих можливостей.
- Data й Inspector отримали спільні кольори та навігацію Paper V2. Їхні функції, бекенд, API, математика й залежності залишилися без змін. [Рішення про кластерну аналітику лише для кваліфікованих crypto feeds](../03-PRD/MVP_SCOPE.md).

##### Перевірки

- `npm.cmd run test -- src/features/research/presentation.test.ts src/api/research.test.ts src/api/studyJobs.test.ts src/api/qualifiedStudy.test.ts src/app/navigation.test.ts` — 96 PASS.
- `npm.cmd run build -- --outDir ../tmp/ux-v2-01/site` та `git diff --check` — PASS. Vite попередив про основний чанк понад 500 кБ.
- Playwright `research.spec.ts study-jobs.spec.ts lab.spec.ts sync.spec.ts --workers=1` — 38 PASS на ізольованому loopback сервері. Lab перевірено з реальним API на локальних fixtures. Після корекції ширини стовпців на 1024 px — 8 Research PASS на фінальному build. Початковий запуск на статичному preview не мав backend для Lab; багатоденний fixture також доповнено змінним знаменником, потрібним для його перевірки.
- Actual Chromium зображення, порівняні з V2: [A1 · 1440](../../../research/operations/ui-implementation-plan-20261128/ux-v2-01-evidence/ux-v2-01-statistics-1440.png), [A2 · 1440](../../../research/operations/ui-implementation-plan-20261128/ux-v2-01-evidence/ux-v2-01-observations-1440.png), [B1 · 1440](../../../research/operations/ui-implementation-plan-20261128/ux-v2-01-evidence/ux-v2-01-setup-history-1440.png), [B4 · 1024](../../../research/operations/ui-implementation-plan-20261128/ux-v2-01-evidence/ux-v2-01-statistics-1024.png). A1/A2/B4 використовують збережені HTTP-відповіді реального pilot, B1 поєднує його збережену історію та наявний тестовий preflight fixture. PO Store і повторний кількісний запуск не використовувалися. PNG збережено у research поза Git.
- Один required Windows/Linux PR CI. Одноразовий стан і delivery HEAD фіксуються у дослідницькому checkpoint після push.

**STOP** для focused R1 review і PO visual acceptance. UX-V2-02 та UX-V2-03 потребують окремих запусків.
