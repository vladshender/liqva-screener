#### PIV-01 PR02 — API/client compatibility

27.11.2026. Direct PO launch після merged PR4 `d27577642c38f99ea7abf372b051ccb3ed65a917`; independent PR01 review PASS на `87b53ff191841fed10a8e153c274ce558b52c406` прочитано з supplied local review. Branch `feat/piv-01-pr02-api-client`. Реалізація, commits/push/PR авторизовані; merge/deployment/наступні milestones — ні. **PR02 candidate; STOP для independent code review. Весь PIV-01 Completed не заявлено.**

#### Baseline та успадкований FX delta

CWD `D:/projects/liqva screener/app`; початковий HEAD `87b53ff191841fed10a8e153c274ce558b52c406`, попередня branch `feat/piv-01-pr01-identity-mapping`. Fetch підтвердив actual origin/main із merge PR4. Нова branch створена від `d275776…`; усі 9 inherited docs files byte-identical після switch. Before copies/SHA256/точний binary diff — ignored `tmp/piv-01-pr02-api-client-20261127/before/`, `before.json`, `before.diff`. Reset/clean/stash/force не застосовувалися.

Окремий FX docs commit **`b23b760a19afae85caa2b8ec5609a94d8ffc2de0`**, 9 explicit paths. Standard hygiene після staging фактично exit0/pass=true:358tracked/268portable links, broken/manifest/ignore/prohibited/secret violations=0; `git diff --cached --check` exit0. Повторного benchmark/research/Final Audit немає. Original review reports і historical receipts не змінені.

#### Реалізація та сумісність

[HTTP contract](../../04-Architecture/API_SPECIFICATION.md) — canonical routes/DTO: GET instruments, datasets, pinned revision metadata, bounded bars та compatible pairs у `/api/v2`. [Backend](../../../backend/liqva/api/v2.py) використовує pure PR01 identity mapping та already-owned Store/Bars/read_pairs; offline migration CLI/reader із HTTP не запускається. Без schema/ID/revision/active-pointer changes.

Catalog13types не створює imported datasets: окремі availability/reason, data/model/rights qualification і конкретні reader capabilities. FX catalog має quotes, без executed volume/Delta/CVD. Legacy datasets — тільки mapped BTC з full identity/profile/currency/scales; pinned UUID references окремі від i2/s2. Catalog1970–2100, legacy reader2025–2100 і actual dataset coverage — різні bounds. Невідоме/виключене покриття не перетворюється на zero; BTC scoped mask збережена.

[Typed client/runtime validation](../../../frontend/src/api/v2.ts) реально підключений до App/Data/Lab refresh/import/selection/reload та standalone/paired reads. Canonical SHA256 i2/s2 і UUIDv5 legacy mapping перевіряються на TS boundary; exact strings/BigInt, response identity/pin/profile/capability consistency. V1 source/import/job/cancel/session — явний adapter зі старими retry/idempotency semantics. UI selection URLs лишають legacy UUIDs; v2 read передає i2/s2+revision. Existing layout/tokens/charts/navigation без редизайну; лише functional catalog unavailable states, units/profile labels. Несумісні feed/profile pair відхиляються, standalone panels незалежні.

#### Перевірки та evidence

[API tests](../../../tests/integration/test_api_v2.py) мають v1 exact-facts/quality oracle, old pinned revision після active advance, mapping/security/query bounds/cursor/timeout/busy/capability negatives. Existing v1 OpenAPI snapshot tests порівнюють незмінні v1 paths/schemas; historical JSON не перегенеровано.

| Actual command / claim | Результат / evidence |
|---|---|
| `.venv/Scripts/python -B scripts/check.py --receipt tmp/piv-01-pr02-api-client-20261127/checks-final.json` | exit0/PASS: pip check, Ruff check/format38files, strict mypy18modules,137pytest PASS/2SKIP,41Vitest, frontend build,7actual-loopback Playwright; owned child stopped/reaped. [Actual stdout/stderr](checks.json) |
| `.venv/Scripts/python -B scripts/smoke.py --browser` після додавання конкретного v2 workflow regression | exit0,8/8Playwright PASS, owned child stopped/reaped. [Actual network-path/capability receipt](client-workflow.json): v2 instruments/datasets/bars/pairs,0v1read requests, incompatible RAW/AGG pair blocked; independent panels retained |
| `python -m pytest -q tests/integration/test_api_v2.py --basetemp=tmp/piv-01-pr02-api-client-20261127/pytest-evidence-final` + Ruff check/format | exit0,5PASS; додаткові source/DB/schema/pointer hash assertions після full run також PASS |
| Direct invocation `test_exact_equivalence_pins_and_no_mutation(Path('tmp/piv-01-pr02-api-client-20261127/acceptance'))` із PYTHONPATH=backend | exit0;5exact fact/quality rows equal; pinned1b38de99… ≠ activef26b255f…;11source/inbox files та7store files (включно control.sqlite3) byte-identical. Schema version1/schema/table/active pointers unchanged. [Hashes/refs](legacy-equivalence.json) |
| Source/input/runtime identification | [Exact hashes](source-identification.json): changed code/tests, reused PR01 mapping, Store/read services, golden inputs, dependency locks/workflow; Python/Node/package runtime. Full pipeline product source після PASS не змінювався; пізніше додані лише тест/evidence assertions |

Windows2SKIP — тільки physical symlink creation privilege; Linux CI має виконати обидва cases. Inherited Starlette/httpx deprecation warning лишається; dependencies не змінено. Screenshots actual browser у ignored `frontend/test-results/evidence/`; Data screenshot1440/DPR1 візуально переглянуто, це не PO utility або окремий design approval. Додатковий browser прогін потрібен через новий targeted workflow test; full pipeline без product code change не повторювався.

Initial full runner в ignored `tmp/piv-01-pr02-api-client-20261127/checks-initial.json`:2snapshot expectation failures через additive routes/schema-name collision та1browser harness timeout через s2 замість UUID у existing selector; решта134pytest PASS/2SKIP. V2 schema names відокремлено, v1 snapshots scoped без послаблення v1 comparisons; selector/interceptor refs виправлено. Цільовий rerun7PASS. Повтор full runner обґрунтований виправленнями, initial evidence збережена.

#### Межі та наступний gate

Self-review staged diff:24paths лише code/tests/current docs/new receipt;18protected domain/PR01 mapping/Store/ingest/read services/jobs/v1 contracts/security/dependencies/workflow/style/chart blobs byte-identical origin/main. Source/input fingerprints збігаються з tested files. Перевірено explicit namespace+pin binding, signed cursor, query/body guards, no unknown→zero, source profile/capability consistency, unavailable metadata та no fallback; inherited FX docs commit лишається окремим. Standard post-staging hygiene exit0/PASS:367tracked/283portable links, broken/manifest/ignore errors0. Final `git diff --cached --check` і `git diff --check` exit0.

Implementation commit `4d38537` і наступний documentation identification commit містять той самий product/test tree, що local qualification вище. Exact delivered SHA, PR URL та фактичні Windows full/Linux portable CI runs фіксуються у PR delivery; до завершення CI цей receipt не заявляє remote PASS. Подальший local full pipeline без product change не запускається.

#### CI finding та targeted browser correction

[PR5](https://github.com/vladshender/liqva-screener/pull/5), initial head `c1ee986aa27d973f4a6e0dd88945dc5efa285a9b`, PR workflow46048212202: Linux portable SUCCESS,139pytest/41Vitest без skips; ZIP artifact15222208861 SHA256 `c862a027b7b6ec7bd060ea2595dbd946eaec400ddaf5de4c6bc8e667419fdac0` фактично завантажено/перевірено. Windows pytest/build/Vitest PASS, browser6PASS/1FAIL/1notrun: new incompatible-feed test отримав capacity_busy у standalone panels. Artifact15222509708 SHA256 `23fc9f6dfe78eb96826b33b8e2fc1e896dad7878801de78d31aac9f4ad8c9ed6` завантажено/перевірено, original ZIP/checks лишаються у ignored `tmp/piv-01-pr02-api-client-20261127/ci-windows-initial/`.

Harness `importFile` раніше чекав будь-який попередній «Імпорт завершено». Correction: await exact new POST response/job ID, terminal success, refreshed dataset revision і actual heavy_busy=false до наступного read. Це test ordering fix; product busy/cancellation/slot guard не послаблено. Власний initial correction probe спершу не бачив revision у closed details через innerText; виправлено на textContent, невдалий receipt збережено. Повторюється лише affected browser suite та required exact-head CI, без повторного research/benchmark або product changes. Final results — PR delivery.

Local correction qualification: affected actual-loopback browser suite8/8PASS; final helper із додатковим explicit native-exit wait — focused actual-import1/1PASS. Обидва owned child stopped/reaped; [actual commands/stdout/stderr](browser-correction.json). Source-identification оновлено лише для changed E2E harness; product source fingerprint незмінний. Test/docs correction self-review не змінює assertions/busy guard чи workflow; required final-head CI має підтвердити весь delivery tree.

Тільки offline/synthetic fixtures та isolated data roots. Без user DB access, engine install, market calls/downloads/FX benchmarks, v2 activation, ingestion/sync, FX decoder/execution, durable store/pins/restore, research runs/Journal або deployment. Dependencies/locks/workflows не змінено. Green CI не означає real-data/source rights, FX reliability/storage, engine/funding/margin, capacity/restore або utility qualification.

PIV-01: PR01 types/mapping reviewed+merged; PR02 API/client compatibility candidate перед independent review. PIV-02 та всі downstream milestones залишають свої gates. Merge лише за окремим рішенням PO.
