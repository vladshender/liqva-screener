#### Repository & Research Workspace Separation — 26.11.2026

**Вердикт: PASS local.** Міграція фізично виконана, дані та Git history збережені, стандартні перевірки пройдено у новому app environment та незалежному source export без research. Після локального commit — **STOP для незалежного Technical Review та окремого UI Design у Penpot**. Наступні product features не починалися.

Branch `chore/workspace-separation`. HEAD до міграції `6bad9aab6ed91a2b1b42baf6cafe90fb6f10120f`; HEAD після implementation міграції **`de1a8cfe75e4bd7f285b898c06686aaae2fd1e79`**. Наступний documentation-only checkpoint commit записує цей SHA; поточний HEAD — `git rev-parse HEAD`. [PO authorization](02-Decisions/2026-11-26_Workspace_Separation_Authorization.md), [CHECKPOINT](00-Project/CHECKPOINT.md).

#### До та після

До: один container `D:\projects\liqva screener` містив `.git`, продукт, docs/research, imports/backups, Work config, два venvs і tool caches. `.git status --porcelain` повідомляв чисте дерево. Інвентаризація включно hidden: **13 553 files, 1 852 directories, 2 958 528 880 bytes**, symlink/reparse points не виявлено. Git:10 branches,0 tags,0 remotes,14 refs разом із Codex metadata refs. [Before summary](07-Implementation/repository-migration/before-summary.json).

```text
D:/projects/liqva screener/
├── app/                                  # продуктовий Git root
│   ├── .git/                             # перенесено існуючий, не re-init
│   ├── .github/, backend/, frontend/, tests/, scripts/
│   ├── documents/                        # current contracts/control/receipts
│   ├── AGENTS.md, README.md, NOTICE.md, manifests/locks
│   ├── .venv/                            # recreated exact locked dependencies
│   ├── data/, .cache/, tool caches        # app-owned, ignored
│   └── .codex/                           # local only; additional roots=[]
└── research/                             # Work та frozen archive
    ├── documents/                        # увесь початковий docs/evidence tree
    ├── imports/                          # обидва ZIP збережені
    ├── backups/legacy/                   # початковий backups без змін
    ├── backups/workspace-separation-20261126/
    │   ├── workspace/                    # повний pre-migration mirror
    │   ├── repository.bundle, bundle-restore.git/
    │   └── inventories / hashes / logs / verification
    ├── scratch/                          # початковий tmp
    ├── toolchains/old-root/               # обидва старі venvs, без видалення
    ├── operations/                       # plan / progress / verification tools
    ├── .codex/                           # Work config, stale extra root removed
    ├── AGENTS.md
    └── README.md                         # frozen archive boundary / replay paths
```

Container CWD не переносився. Перенесено26 явних дочірніх entries за resolved containment checks; [план](07-Implementation/repository-migration/relocation-plan.json). `Move-Item` перемістив Git contents, але не прибрав порожній Hidden `.git` container; після перевірки0 children та нового HEAD/fsck цей порожній каталог прибрано без recursion/ACL changes. Корінь тепер містить лише app/research.

#### Backup та integrity

Перед переносом створено повний mirror усіх13 553 files, включно `.git`, ignored research/runtime/config/dependencies. Кожен файл звірено SHA-256; source перевірено повторно незміненим під час backup. Git bundle `--all` перевірено та відновлено в ізольований bare mirror, усі14 refs збіглися; `fsck --full` PASS. SQLite додатково скопійовано online backup API, integrity `ok`. Backup на тому самому диску — rollback copy, не disaster recovery.

- [Backup verification](07-Implementation/repository-migration/backup.json): manifest SHA256 `da5ba4eff5e2eb51d1079ce380b9987e97114c09b1fd56452626e1ea63897426`; bundle SHA256 `31f8f0d39d2754965530e20438f8c9f2f3d3bd18d8bcf4dd86d581cc18f93576`.
- [Bundle restore](07-Implementation/repository-migration/bundle-restore.json):14 refs exact, original HEAD restored, fsck PASS.
- [Immediate relocation check](07-Implementation/repository-migration/relocation.json):13 553 original files обліковані,161 curated app document copies exact, жодної втрати/hash mismatch. Expected Git metadata changes — HEAD/log append/index stat cache для нової branch.
- [Final primary integrity](07-Implementation/repository-migration/primary-integrity.json):9 798 перенесених research/archive/scratch/frozen-toolchain files незмінні;56 protected backend/frontend-source/golden/manifest/lock files exact; SQLite logical state equal та integrity `ok`.
- [Git preservation](07-Implementation/repository-migration/git-preservation.json): усі старі refs/branches і Git config збережено, tags залишилися порожніми, remotes порожні. Немає history rewrite, re-init, push чи merge. Перевірочний bare restore є backup artifact, не заміна продуктового repo.

Після relocation byte-based перевірка виявила робочий `dev-01.png`, що відрізнявся від Git, хоча initial Git status був чистим. Початкові20 590 bytes збережено в research та verified mirror; у app для canonical receipt використано Git version20 589 bytes. [Обидва SHA / provenance](07-Implementation/repository-migration/preserved-png.json). Незбережених primary bytes не втрачено; unrelated image change не включено в migration commit.

#### Import duplicates — тільки пропозиція

Обидва `imports/*.zip` мають whole-file SHA duplicates у `documents/06-Data-Evidence/Original-Report-Packages` та backups. Усі ZIP member bytes також звірені з наявними файлами. [Hashes та matches](07-Implementation/repository-migration/imports-summary.json). ZIPs фізично перенесено в research/imports і **не видалено**. Після окремого погодження PO їх можна розглянути для cleanup; ця міграція його не виконувала.

#### Актуальна документація app

Єдиний current source: `app/documents`. У research весь початковий documents tree byte-for-byte, з явною frozen-archive декларацією у research README/AGENTS. Поточні docs копіювалися curated;161 files включно safe implementation evidence/licences, додано відсутні current control/decision/PRD файли. Архів не підтримується як друга актуальна специфікація.

- [PRD](03-PRD/MVP_PRODUCT_DEFINITION_PROPOSED.md) як product definition/reasoning, [MVP Scope](03-PRD/MVP_SCOPE.md) має пріоритет для approved delivery; стара Proposed назва не скасовує пізні PO decisions.
- [Architecture](04-Architecture/SYSTEM_ARCHITECTURE.md), [ADR](04-Architecture/ADR.md), [Data Model](04-Architecture/DATA_MODEL.md), [API](04-Architecture/API_SPECIFICATION.md).
- [Indicators](03-PRD/INDICATOR_SPECIFICATIONS_PROPOSED.md), [UX/UI](03-PRD/UX_UI_DESIGN.md), schematic wireframes; математичний scope не змінено.
- [Testing](04-Architecture/TESTING_AND_VALIDATION.md), [Deployment/Operations](04-Architecture/DEPLOYMENT_AND_OPERATIONS.md), [economics/rights boundaries](03-PRD/MVP_ECONOMICS_AND_DATA_RIGHTS.md).
- [Backlog](05-Roadmap-Backlog/DEVELOPMENT_BACKLOG.md), [Project Status](00-Project/PROJECT_STATUS.md), [Task Queue](00-Project/TASK_QUEUE.md), [Checkpoint](00-Project/CHECKPOINT.md), [Handoff](DEVELOPMENT_HANDOFF.md), [Codex start](CODEX_START_PROMPT.md).
- [Current decisions](02-Decisions/CURRENT_DECISION_REGISTER.md), PO authorization/working constraints, implementation receipts DEV-01…08, locks/notices.

Internal links актуалізовані; [Archive Traceability](ARCHIVE_TRACEABILITY.md) зберігає optional research references і mapping. Старі абсолютні paths у JSON/logs/receipts — historical provenance, не нові runtime settings; originals/receipts не переписувалися. У відносних research scripts layout залишився тим самим, CWD — research.

#### Configuration / paths / dependencies

- Fresh Python3.13 environment створено в app/.venv; усі requirements.lock pins встановлені, pip check PASS. Frontend `npm ci` виконано в app, manifests/locks exact unchanged. [Environment/install summary](07-Implementation/repository-migration/environment.json); повні install logs локально в backup.
- Backend/frontend source та математичні контракти не змінювалися по суті. Paths лишаються project-relative; `LIQVA_INBOX`/`LIQVA_DATA_ROOT` конфігуровані. Portable browser cache перенесено; Playwright поважає explicit cache path або app-relative default.
- Optional real parser qualification тепер вимагає explicit `--research-root`, не припускає, що research лежить у app/documents. Її повторний real parser/research replay не запускали.
- Нові checks/evidence default у ignored tmp/test-results; historical DEV receipts не перезаписуються. CI artifact paths актуалізовані; remote CI не запускали.
- Research `.codex` змінює тільки obsolete additional writable root на `[]`; решта старої policy/network config збережена. Новий app `.codex` містить тільки additional roots `[]`, без network/approval overrides. [TOML та actual mkdir/write/read/delete probes](07-Implementation/repository-migration/config-and-permissions.json) PASS. Локальні configs ignored, не входять у Git. Global config і Windows permissions/ExecutionPolicy не змінювались.

#### Post-migration validation

| Перевірка | Результат |
|---|---|
| App locked Python/npm install | PASS |
| App pip check / Ruff lint+format / strict mypy | PASS |
| App backend/unit/integration/API | **53 pytest PASS** |
| App frontend | **16 Vitest PASS**, strict tsc/Vite build PASS |
| Frontend додаткова статика | `tsc --noEmit --noUnusedLocals --noUnusedParameters` PASS; окремий ESLint не налаштований і не додавався |
| App local launch + DEV-08 | **4 Playwright PASS**, actual loopback/session/import/API/UI;2×1440 slots, DPR1/2, resize/pan/zoom, shared UTC/masks/gaps, stale responses/reload |
| Independent source export | **Той самий full pipeline PASS** поза container, без sibling research; npm ci fresh, source imports тільки з export |
| Primary bytes / old Git refs/config | PASS, receipts вище |
| Git ignore/index/history/links/secrets-pattern | **PASS**:188 portable links,9 optional archive targets available,16 ignore probes, no prohibited paths/large blobs/manifest errors; [receipt](07-Implementation/repository-migration/git-hygiene.json). Staging тільки allowlist; universal secret-detection claim не робиться |

[App commands/stdout](07-Implementation/repository-migration/checks.json), [standalone proof](07-Implementation/repository-migration/standalone.json), [standalone commands/stdout](07-Implementation/repository-migration/standalone-checks.json). Standalone використовував installed locked Python environment та shared browser binary cache як toolchain, не app source чи market/research data. Ні symlink, ні нового продуктового Git repo для цього не створювали.

Command app: `.venv/Scripts/python scripts/check.py --receipt documents/07-Implementation/repository-migration/checks.json`, з окремим `LIQVA_E2E_EVIDENCE`. Скриншоти [Data](07-Implementation/repository-migration/browser/data-catalogue.png), [paired Lab](07-Implementation/repository-migration/browser/paired-lab.png), [1440×2 DPR2](07-Implementation/repository-migration/browser/chart-1600-dpr2.png), [stacked / unknown](07-Implementation/repository-migration/browser/stacked-1000.png). Локальний owned server після smoke завершено; production runtime не розгортали.

#### Відкрити нові workspace

1. У VS Code закрити старий container folder, File → Open Folder → **`D:\projects\liqva screener\app`**. Або вручну `code "D:\projects\liqva screener\app"`. Старі tabs/root paths не використовувати для запису.
2. Відкрити terminal у app: `Get-Location`, `git rev-parse --show-toplevel`, `git status --short`. Очікується app root та migration branch. Користуватися app/.venv, не archived activation scripts. [Локальний запуск](../README.md).
3. Почати нову Codex session; якщо клієнт просить trusted project для local config — PO підтверджує folder у UI. Перевірити фактичний CWD/active permissions. `writable_roots=[]` означає відсутність додаткових grants, не зміни вже запущеної сесії. Project config читання залежить від trust: [офіційна документація](https://learn.chatgpt.com/docs/config-file/config-advanced).
4. У Work відкрити окремо **`D:\projects\liqva screener\research`**, почати нову session та прочитати research/AGENTS.md і README.md. Current product docs читати з app; Work не редагує продукт без нового PO доручення.

Глобальних змін не потрібно для виконаної filesystem migration. Поточна agent session лишається з початковим container CWD та вже виданими permissions; її runtime scope не можна вважати заднім числом звуженим. Reopen/new session — необхідний крок PO для подальшої роботи в правильних workspace, його не симульовано.

#### Залишкові ризики та межі

Backup розміщено на тому самому фізичному диску; Windows power-loss durability не доведена цією міграцією. Archived venvs збережені, але старі absolute launchers не робоча toolchain. Archived path strings у evidence навмисно історичні; mapping обов'язковий при ручному читанні. Native dependency reinstall потребує доступу до package registry/cache; нових market calls не було. Старі dangling Git objects та два installer logs у history не прибиралися і не переписувалися.

Стек/продуктові функції/формули не змінено. Full-day RSS/throughput/p95, reconciliation, product restore/retention, utility/rights та release gates лишаються відкритими. Remote/push/merge/paid/deploy не виконувались. **Далі тільки незалежний Technical Review і окремий Penpot UI Design; DEV-06/09 не починати.**
