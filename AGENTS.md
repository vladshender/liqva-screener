#### Liqva Screener — правила агентної розробки

Документація та комунікація українською, код/ідентифікатори англійською. Заголовки документації H4/H5. KISS/DRY/YAGNI.

#### Старт сесії

Продуктовий Git root — цей каталог `app/`; container parent не є репозиторієм. `app/documents` — єдине джерело чинних вимог. Sibling `../research` — історичний архів, originals/imports/backups і Work; не обов'язкова залежність стандартних tests/build. Traceability: `documents/ARCHIVE_TRACEABILITY.md`. Після workspace migration STOP для незалежного Technical Review; DEV-06/09 та наступні features не починати без нового PO launch prompt. Не переносити архівні datasets або локальні `.codex` у Git.

1. Відкрий `documents/DEVELOPMENT_HANDOFF.md` і `documents/00-Project/CHECKPOINT.md`.
2. У `documents/05-Roadmap-Backlog/DEVELOPMENT_BACKLOG.md` знайди конкретну ready задачу. Бери її AC і тільки потрібні секції контрактів з handoff.
3. Нові прямі рішення PO → PO authorization → MVP_SCOPE для scope → Architecture/Data/API для implementation → Indicator Specifications для формул. Старі Proposed/Research/receipts відкривай за конкретним claim. Суперечність, що впливає на correctness, узгодь у документах/ADR в тому самому issue.

Продуктова робота стартує у VS Code після прямого launch prompt PO. Work виконує документацію/дослідження/PoC. Порядок A Historical Trade Lab → B-S Session Companion; перший issue DEV-01. Published dependency or market docs не є результатом локального тесту.

#### Інваріанти

- Single writer, immutable Parquet і SQLite atomic active snapshot. One heavy DuckDB slot; worker release після фактичного завершення. No unbounded in-memory day dedup. Перевіряй cross-date ID conflicts.
- Розділяй market/raw/agg/source_profile. Agg message count ≠ execution count. Epoch µs int64 + original precision; canonical JSON integer/decimal strings. Strict TS/runtime validation. Binary float тільки на chart display boundary. Exact Decimal context 100 і checked casts; DuckDB decimal division не authoritative.
- UTC half-open ranges, unknown/excluded ≠ zero. Verified coverage needs qualification manifest. Perp 16.11.2026 [14:50,15:13) UTC excluded, Spot mask лише в paired analysis. CVD segment breaks; E1 тільки попередні contiguous completed eligible slots, no compression. Distinguish historical theoretical availability, actual observed time й live revisions. Raw originals immutable.
- Loopback, exact Host/Origin і session+CSRF for writes. No arbitrary path/SQL/URL from API. Source handle containment, ZIP byte limits, tokens/notes/data out of logs/Git, plain-text journal, backup via consistent manifest. A offline research; private keys/orders/production access excluded. B gated by rights and actual qualification.

#### Виконання

Issue → branch → code → tests → self-review → PR → review → merge. Для локального Git без authorized remote залиш local commits/self-review; remote creation, publication або merge потребують явного дозволу. Локальний DEV-01 bootstrap робиться з curated staging після ignore rules; без `git add .`. Не переписуй чужі зміни. Одна невелика вертикальна задача; не створюй skeleton майбутніх features.

Pin exact dependencies і lockfiles. Релевантні pytest/Ruff/type та frontend tsc/Vitest/build/Playwright зі стратегії тестів запускаються після появи toolchain. Golden expected values незалежні; boundary, precision, gaps, failure paths та prefix replay. Deterministic CI — лише tiny fixtures. Self-review звіряє AC, query bounds, numeric semantics, safety, provenance та UI empty/error/quality. Exact tests не доводять trading utility/edge.

У TASK_QUEUE/CHECKPOINT записуй issue/branch/commit, commands + результати, paths evidence, limitations і наступну дію. Попередні receipts залишаються історією. Оборотні technical choices делеговані; звертайся до PO за external/paid/irreversible дією, істотною зміною цілі або справжнім blocker.
