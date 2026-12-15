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
