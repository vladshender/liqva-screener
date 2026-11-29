#### Liqva — економний development workflow

29.11.2026 · Прийнята PO policy для наступних launches. Один bounded outcome, actual base/branch, risk, read set, acceptance, checks і delivery gate у кожному prompt. Декілька пов'язаних підзадач виконуються послідовно в одній гілці та одному PR. Новий API/schema/engine contract потребує окремого scope. Не повторювати research або full pipeline після docs-only змін без причини; фіксувати code SHA, failures і resumable checkpoint.

##### Model routing

Default Standard: 6.1 Sol Medium — bounded docs/known fix/UI; 6.1 Terra High — layout/visual/keyboard; 6.1 Sol High — exact math, security, identity, locks, schema, engine та critical review. Astra — окреме складне нерозв'язане питання. Після двох суттєвих невдалих fix cycles або contract ambiguity передати вузьку діагностику Sol High. Це routing policy, не гарантія performance або cache.

##### Перевірки та review

Relevant targeted tests під час роботи, final code fingerprint і required Windows full/Linux portable CI за workflow. Тести у isolated roots; без PO Store, market downloads чи копіювання environments. Screenshots один раз на final code, без повторення historical evidence. Timeout/failure зберігати, не приховувати skips або необмеженими retries.

R0 docs/layout: self-review, checks/CI та PO visual smoke. R1 routing/state/typed client/job presentation: targeted behavioral tests і focused review coherent block. R2 exactness/time/causality, publication/locks, security/session, pins/restore/deletion, money/engine: independent focused pre-merge review та relevant oracle. Risk визначає actual diff; self-tests/CI не independent review. Merge/deploy лише за відповідним PO scope; qualification gates лишаються окремими.
