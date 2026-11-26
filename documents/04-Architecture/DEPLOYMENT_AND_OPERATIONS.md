#### Deployment & Operations

26.11.2026 · Current runtime root — продуктовий `app/`; paths нижче `<project>/data` означають `<app>/data`. Робочі launch/check commands у [README](../../README.md), стан DEV-08/migration у [CHECKPOINT](../00-Project/CHECKPOINT.md). `LIQVA_INBOX` і `LIQVA_DATA_ROOT` конфігуровані, default runtime `data/runtime` app-owned, original research лише sibling `../research`. `.venv` відтворено з lock у app, browser cache переносний, node_modules відтворено npm ci. Full product backup/restore/retention — ще DEV-13; спеціальний verified migration backup не означає прийняття release restore gate. [Archive mapping](../ARCHIVE_TRACEABILITY.md).

25.11.2026 · Обраний design: local-first single-user monolith. Нових платних сервісів не використовувати. Продуктові launchers/manifests ще не створені: нижче специфікація для Codex, а не інструкція запуску вже наявного застосунку.

#### Локальний режим

Python FastAPI один application process та один writer; React/TypeScript/Vite build як статичні assets того самого origin. DuckDB читає committed immutable Parquet; SQLite зберігає metadata/jobs/config/zones/journal. Один bounded import job; blocking analytical/import роботу не виконувати на event loop. Не запускати кілька Uvicorn workers з writer-процесами.

Вихідний репозиторій не ініціалізований на момент дизайну. DEV-01 створює future layout `backend/liqva/{api,domain,ingest,storage,services}`, `frontend/src/{features,components,api}`, `tests/{golden,integration,e2e,performance}`, `scripts`, dependency lockfiles та `.gitignore`. Дані й runtime state не комітяться. Історичні documents/raw є read-only input; application data root окремий, default `<project>/data` (gitignored, app-owned), не всередині immutable research evidence. Інший root задається конфігурацією в межах доступних permissions; не вимагати запису в D:\ поза дозволеним workspace.

Future `scripts/start-local.ps1` має перевірити lock/runtime/schema compatibility, не встановлювати нічого мовчки, відмовити при зайнятому configured loopback port, відмовити другому writer через process lock, запустити backend з bounded settings, дочекатися health readiness, відкрити URL лише за explicit option. Future `scripts/stop-local.ps1` надсилає graceful stop: перестати брати jobs, закінчити/позначити interrupted поточний job, flush SQLite transaction та manifest state, закрити sockets. Не terminate сторонні процеси за ім'ям.

Для поточного M1 development підтримується build + backend static assets з README. Vite dev server/proxy workflow не налаштований; --dev лише перемикає backend Origin allowlist і не робить цей workflow працездатним. Production local build served backend з одного origin — немає CORS `*`. Невстановлені зависимости/несумісний binary wheel → видима помилка й задача DEV-01, а не fallback до float або SQL coercion. Ніякого Docker Desktop як обов'язкової вимоги Windows.

#### Конфігурація та secrets

Runtime config schema versioned і валідується при старті: data_root, bind_host/port, allowed_origins/hosts, jobs_concurrency=1, memory_limit, temp_space_limit, disk_reserve, query caps, defaults TF/E1/CVD, retention, log_rotation. Defaults — local loopback та offline A; network/live disabled. Невідомі поля/invalid values → fail with actionable error. Зміна indicator settings створює config version; не переписує journal snapshot.

Персональний local access token генерується криптографічно на кожен launch і зберігається тільки у процесі; bootstrap передається через browser fragment/локальний launch flow, після exchange токен не залишається в URL/history/log. Token не API key біржі. Для mutations потрібні exact Origin/Host validation та session/token authorization; safe GET теж не віддає journal іншому origin. Browser localhost не захищає автоматично від malicious web page, DNS rebinding або CSRF. API_SPECIFICATION визначає конкретний transport; implementation security tests обов'язкові.

File API працює з opaque source_file_ids. Ingest читає з локальних configured readonly source roots/managed inbox; ZIP не розпаковується на filesystem. Перевірки byte/row caps та open-handle containment у DATA_MODEL. Заборонити remote URLs, UNC paths та user-supplied SQL. Text notes plain text, no unsafe HTML; exports sanitize CSV formula-leading strings. API keys/ордери/auth exchange поза scope.

#### Artifact lifecycle та відновлення

| Стан | Поведінка |
|---|---|
| Staging | Job пише у власну task directory; результати недоступні queries |
| Verified | Schema/coverage/count/sums/hash перевірені, manifest сформовано |
| Committed | Atomic rename у same-volume immutable artifact directory, потім SQLite metadata transaction посилається на manifest |
| Interrupted | Старі committed artifacts лишаються читабельні; частковий staging не публікується |
| Orphan committed files | Startup reconciliation знаходить no-metadata manifest; не під'єднує мовчки, реєструє resumable/quarantine recovery action |
| Metadata points to missing artifact | Dataset unavailable, explicit integrity error; не нульові значення |

Дві файлові системи/SQLite+Parquet не мають спільної ACID transaction. Reconciliation і idempotent job publish — обов'язкова частина дизайну; rename у same-volume лише одна операція, не магічний distributed commit. Не копіювати активний SQLite file як звичайний файл для backup, особливо WAL.

#### Backup / restore

DEV-13 реалізує consistent backup: призупинити metadata mutations/import publish, SQLite online backup API до snapshot file; зафіксувати список referenced immutable manifests/Parquet та journal snapshots; copy/link без зміни оригіналів; обчислити backup manifest hashes, schema/app versions та created_at; завершити backup marker лише після повної перевірки. Після snapshot window writer можна продовжити, якщо потрібні immutable files pin-нуті до кінця копіювання.

Restore робити лише у порожній new data root при зупиненому app: перевірити marker/hashes/schema compatibility, restore metadata+referenced artifacts, виконати integrity/reconciliation checks, відкрити representative dataset/journal. Не overwrite робочий root автоматично; користувач перемикає config після перевірки. Перша release вимагає успішний restore drill, не лише створення ZIP.

Початкова policy: manual backup після значущого імпорту та журналювання, до 3 останніх локальних copies за наявного місця, зі staged backup і попередньою перевіркою квоти; це не захист від втрати диска. Без окремого носія off-device recovery guarantee немає. Зовнішній upload/service не налаштовується без дозволу; research data rights можуть обмежувати hosting. Власний documents каталог не є backup себе.

#### Retention, ресурси та capacity

Application raw/inbox та normalized artifacts мають explicit cap і reference pinning. Research source originals не видаляються retention worker. Початковий A manual retention через локальний CLI preview/referenced checks; B-S — до 7 календарних днів нормалізованих session data за bounded cap, зі збереженням journal snapshots. Видалення джерел прибирає можливість повного recalculation — UI показує це явно. Потрібні export+verified backup до destructive cleanup.

Початковий application-owned cap 20 GiB (`20*1024^3` bytes), warning 80%, stop new writes 95%; мінімальний free-space reserve 2 GiB (`2*1024^3` bytes). Existing research originals не входять у cap і ніколи не cleanup target. Це configurable safety limits, не достатня гарантія при великих imports. Admission враховує inbox, committed, normalized/derived stages, temp spill і logs під app cap; backup на тому самому volume теж враховує raw free-space guard, навіть якщо має окремий root/cap. Guard резервує budget до старту, перевіряє actual bytes між chunks і перед publish; кілька recovery/staging копій не вважаються безкоштовними. Якщо проєкція перевищує threshold/free reserve — refuse; при runtime write failure job стає failed, committed версія не змінюється. DuckDB memory/temp bounds та 1 job не замінюють RSS benchmark.

Sizing із existing ZIP metadata: найбільший observed day усіх чотирьох raw/agg sources 0.161643 GB ZIP / 1.280189 GB CSV; 30d ZIP scenario ≈4.85 GB, ×3 stress ≈14.55 GB. Derived/index/temp/backup додаткові. Це не 7-day peak і не benchmark live throughput. DEV-04 bounded disk-backed fixture і DEV-17A real-day benchmark записують Parquet size, staging/spill high-water, throughput і RSS; retention не обґрунтовувати одними ZIP sizes.

#### Logging / monitoring

Structured rotating JSON logs з UTC timestamp, level, component, request/job/series/revision ID, elapsed, rows/quarantined/bytes, quality transition та error code. Без tokens, secrets, повних payload/особистих notes. Один local rotating log sink + health/status UI; external log platform, Prometheus server або Grafana не mandatory.

Health live/readiness розділені: alive не дорівнює dataset valid. Readiness перевіряє metadata compatibility, data root writable, writer lock, required artifacts reachable; per-series status показує quality/last successful computation. B-S додає connection state, last event receive age, checkpoint/recovery/backlog size, revision counts. Мінімум log rotate 10 MB ×5 — configurable; disk usage входить у cap. Privacy purge та error redaction мають tests.

#### Майбутній сервер і витрати

Один Linux host із тим самим monolith+static assets; reverse proxy/TLS/auth і durable off-device backup потрібні перед будь-яким remote exposure. Local token схема не є multi-user auth. Рекомендовано optional Docker image тільки після стабільного local vertical slice; systemd — проста альтернатива. Не додавати Kubernetes, brokers, Redis або мікросервіси.

Майбутня infrastructure target ≤$20/місяць — PO ceiling, не підтверджений quote або permission purchase. Якщо actual compute+storage+backup+tax/network/license estimate перевищує ceiling, залишити local mode або звернутися PO; не приховувати license fee як нуль. Поточний local режим: $0 нових обов'язкових сервісів, existing hardware/electricity/time мають opportunity cost. Жодного платного provisioning у цьому циклі.

#### Git / CI / release

DEV-01 ініціалізує локальний Git repository при реалізації. Перед curated staging і offline/remote CI перевірити .gitignore: `data/`, `backups/`, `imports/`, `documents/06-Data-Evidence/Raw/`, `Original-Report-Packages/` всередині evidence, venv/cache/build/dist/.env/local secrets. Full data-dependent checks поза deterministic CI. Git-зміни після прямого launch prompt. Remote/private repository створюється лише якщо це явно входить у дозволений VS Code task. Branch на Issue, короткі коміти, PR/test evidence/self-review, merge без force-push protected branch; production data й secrets у `.gitignore`. Архітектурні відхилення — ADR, не silent workaround.

CI deterministic offline на Linux + Windows dependency/smoke lane для desktop support; lockfile install, lint/type/unit/integration/frontend build, small E2E, security/dependency scan. Release tag після accepted milestone checklist та changelog. Versioned API/schema migrations і backup перед migration; rollback застосунку дозволений тільки при сумісній schema, інакше restore у new root. Release plan та Issue dependencies у DEVELOPMENT_BACKLOG; B-S feature disabled до відповідних rights/live gates.

#### M1 review — недоступна revision та bounded inputs

Hash reconciliation після restart позначає пошкоджені referenced artifacts unavailable; pinned/current read →410, silent fallback відсутній. Повторний import у той самий unavailable store завершується revision_unavailable й не є recovery. Безпечний тимчасовий шлях: зупинити launcher, зберегти старий store без змін, обрати новий порожній LIQVA_DATA_ROOT і повторно імпортувати hash-checked справне managed source. Перевірений synthetic drill та команди — [README](../../README.md#недоступна-revision). Це окремий новий dataset, не restore: старі revision IDs/jobs/history не переносяться; повний rebuild/restore залишається DEV-13. Не редагувати artifacts/SQLite на місці й не видаляти старий store.

Registry JSON та кожний qualification JSON: до256KiB з fstat і bounded read(limit+1) перед json.loads. Registry до100 entries; кожний список spans до1440 перед побудовою Span. ZIP до2GiB на відкритому handle перед hash/ZipFile; directory до64KiB й рівно один central entry. Preflight підтримує single-disk ZIP та fixed ZIP64 end records; prepended/trailing data й extensible ZIP64 end records відхиляються. Worker повторює preflight; streaming expanded-byte/line/ratio, CRC, containment та one-safe-CSV guards збережені. Це bounds input/metadata allocation, не виміряна гарантія RSS або product performance.
