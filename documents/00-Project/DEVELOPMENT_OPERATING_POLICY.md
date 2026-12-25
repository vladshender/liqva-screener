#### Liqva — економний development workflow

#### Уточнення PO · 20.12.2026 — поставка епіками

Один погоджений епік використовує одну гілку й один ізольований worktree
від перевіреного `origin/main`. Кожний проміжний checkpoint потребує
явного launch і завершується цільовими локальними перевірками, локальним
комітом, коротким receipt і STOP. Фінальний launch дозволяє один спільний
push, один PR і відповідний required Windows/Ubuntu CI. Діють ризикові
вимоги до незалежного review та PO gate перед merge. Для E1 поточний
стан і межі наступного launch наведено в [receipt](../07-Implementation/E1-PRICE-ACTION.md).

#### Уточнення PO · 02.12.2026 — мінімально достатня перевірка

**Approved; застосовується відразу до нових launch/review і має пріоритет над старими receipt/prompts із дубльованими вимогами.** Нуль багів не обіцяємо; зберігаємо critical data/security/causality gates, скорочуємо повторення однакових доказів.

1. **Один required CI run на тестовому merge commit PR.** Windows PR-профіль CI-OPT-01 і повний pytest, статичні та frontend-перевірки на Ubuntu. Workflow запускається на `pull_request` і за ручним `workflow_dispatch`. Перевірки йдуть частинами на окремих машинах, підсумковий job — `checks` ([CI-T04](../07-Implementation/CI-T04.md)). Security permissions зберігаються. Відомий failed run тих самих змін потребує розбору причини. Перед merge застосовується процедура CI-OPT-02 нижче.
2. **Без активного CI очікування.** Після push/створення PR отримати status одним викликом. Якщо pending — короткий resumable checkpoint і handoff `CI pending`, завершити turn. Не запускати watch/poll loops, не читати кожні12–30секунд jobs/steps, не оновлювати PR description на кожний progress event. Наступна перевірка на resume/запит PO; final PASS лише після необхідних green checks. Немає автоматичного rerun заради green.
3. **Artifacts не завантажувати/хешувати за замовчуванням.** Достатньо GitHub run/source identity і required job conclusions. Logs/ZIP/checks.json діставати тільки для failure, суперечності або конкретного питання; SHA256 лише якщо є питання provenance/integrity чи відповідний release/restore gate. Не зберігати full API JSON/HTML для звичайного green receipt.
4. **Tests:** targeted regressions під час розробки; один final required CI. Локальний full runner додатково до ідентичного CI — тільки за конкретної потреби (наприклад, Windows runtime investigation), не ритуал. Docs-only delta не запускає новий pipeline вручну; чесно вказати перевірений code/source SHA, якщо CI був на попередньому docs-identical source. Workflow docs filtering — лише якщо без missing-required-check deadlock, не ускладнювати CI-T02 заради цього.
5. **Focused review за ризиком.** R2 лишається незалежним pre-merge; reviewer читає changed code і потрібні caller/contracts, а не аудит усієї платформи. Для remediation — finding-related diff + meaningful edge regression, reuse accepted unchanged blocks і green CI. Existing tests не перезапускати незалежно автоматично; запуск виправданий власною гіпотезою або потрібним oracle. R0/R1 — за таблицею нижче.
6. **Один короткий receipt:** source SHA, що змінено, relevant tests/CI link/status, findings/limits, next action. Existing receipt доповнювати, не створювати новий багатосторінковий audit package на кожний fix. Current status/checkpoint містить короткий стан+link; commands/details зберігати в одному місці. Comments/reviews читати перед final disposition один раз; повторно лише якщо є нові comments/head або відновлено роботу, не polling. У final findings не закривати лише зі слів implementer.

CI-T02 переніс цю approved policy до canonical app docs та workflow. Historical receipts зберігають свої факти. Зміни global configs/model settings потребують окремого PO scope.

29.11.2026 · Прийнята PO policy для наступних launches. Один bounded outcome, actual base/branch, risk, read set, acceptance, checks і delivery gate у кожному prompt. Декілька пов'язаних підзадач виконуються послідовно в одній гілці та одному PR. Новий API/schema/engine contract потребує окремого scope. Не повторювати research або full pipeline після docs-only змін без причини; фіксувати code SHA, failures і resumable checkpoint.

##### Приймання merge candidate · CI-OPT-02

`main` оновлюється через PR. Перед merge звірте актуальні SHA `main` і PR head з батьками тестового merge commit `refs/pull/<N>/merge`. `actions/checkout` у PR бере цей commit за замовчуванням. Зафіксуйте SHA і tree цього кандидата та відповідний CI run. Для merge потрібен `success` job `checks` саме для цього кандидата: він зелений, лише коли всі частини Ubuntu й Windows мають `success`, та завершений review за класом ризику. Після зміни head або base потрібні свіжі результати для нового кандидата. Pending, failure або вичерпана квота блокують merge.

Якщо GitHub protection або rulesets не забезпечують ці умови, PO вручну виконує перевірку перед merge. Використовуйте PR merge з очікуваним head SHA та стратегію, що відтворює перевірене дерево; повторно звірте `main` безпосередньо перед merge. Прямий push і bypass заборонені у штатному потоці. Після merge звірте tree фактичного `main` з tree кандидата read-only. Інший commit SHA допустимий за рівності tree. Розбіжність або прямий аварійний push вимагають явної кваліфікації фактичного `main` до продовження розробки.

Тригер `push` до `main` прибрано, щоб після прийнятого PR не витрачати Actions minutes на повторну пару Ubuntu/Windows jobs. Бюджетне рішення й докази наведено в [receipt CI-OPT-02](../07-Implementation/CI-OPT-02.md).

##### Повний Windows regression · CI-OPT-01

В Actions відкрийте **Tiny offline qualification → Run workflow** і виберіть ref
кандидата. Вручну запускається повний Windows-профіль (частина `rest` і три частини pytest) із pytest, статичними
перевірками, Vitest, повним offline Playwright і окремим real-sync сценарієм.
Локальний еквівалент на Windows з установленими залежностями і Chromium:
`.venv/Scripts/python scripts/check.py`. Для звичайного PR-профілю додайте
`--windows-pr`. GitHub відкриє ручний запуск, коли workflow буде на default branch.

Зелений full Windows regression на SHA кандидата обов’язковий перед випуском
кожної версії та до merge змін, які зачіпають:

- Windows launcher, пакування, Task Scheduler, wheel/runtime або lock-оновлення
  Python, DuckDB/SQLite, Node чи Playwright/Chromium;
- створення, скасування, завершення, reaping або crash recovery дочірніх процесів
  і передачу ownership/shared slot;
- файлові операції, Windows ACL/reparse points, native close, atomic publication,
  SQLite schema/migration/transactions, Backup A, restore або retention/pins.

Нову платформозалежну регресію додайте до Windows PR-профілю за відповідним
файлом або node ID. Перелік у [scripts/check.py](../../scripts/check.py) і
`@smoke` у Playwright визначають поточний scope. Виміри й обґрунтування
переходу є в [receipt CI-OPT-01](../07-Implementation/STUDY-SCALE-03A.md#ci-opt-01).

##### Model routing

Default Standard: 6.1 Sol Medium — bounded docs/known fix/UI; 6.1 Terra High — layout/visual/keyboard; 6.1 Sol High — exact math, security, identity, locks, schema, engine та critical review. Astra — окреме складне нерозв'язане питання. Після двох суттєвих невдалих fix cycles або contract ambiguity передати вузьку діагностику Sol High. Це routing policy, не гарантія performance або cache.

##### Перевірки та review

Цільові тести під час роботи, final code fingerprint і required Windows/Ubuntu CI за workflow. Тести у isolated roots; без PO Store, market downloads чи копіювання environments. Screenshots один раз на final code, без повторення historical evidence. Timeout/failure зберігати, не приховувати skips або необмеженими retries.

R0 docs/layout: self-review, checks/CI та PO visual smoke. R1 routing/state/typed client/job presentation: targeted behavioral tests і focused review coherent block. R2 exactness/time/causality, publication/locks, security/session, pins/restore/deletion, money/engine: independent focused pre-merge review та relevant oracle. Risk визначає actual diff; self-tests/CI не independent review. Merge/deploy лише за відповідним PO scope; qualification gates лишаються окремими.
