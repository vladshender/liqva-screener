#### UI-R04A — ручне bounded оновлення в Data Hub

30.11.2026. Branch `feat/ui-r04a-manual-sync`, base `17285c9bd8bff574d628a5b459371b27a7aae131` — refreshed origin/main після merged PR #16. Code/test SHA `86bd99164e27ea89604e02a393fa0a206fd11aac`. Required exact-delivery Windows/Linux CI та PR URL фіксуються в PR; цей receipt не є independent PASS або PO visual acceptance.

API-UI-02A independent overall **PASS / F-01 і F-02 CLOSED** на `cf8c2b37e0f67f1fad36305f9efc5c48060d9d8b`: companion `research/operations/api-ui-02a-review-20261130/F02_CLOSURE.md` прочитано; GitHub merge та fetched main перевірено. Старі NEEDS FIX у canonical history superseded цим closure тільки в API-UI-02A scope.

##### Реалізований scope

Окремий strict client для actual `/api/v2/sync/config`, plan, start, list/detail/cancel поверх existing session/CSRF/request/ApiError/AbortSignal. Shared native shape/profile validators; exact strings, current identity/profile versions, config fingerprint та operation ID linkage. HTTP response-model metadata перевіряється за фактичними captured responses; unknown/malformed success не перетворюється на порожній результат. Backend/schema/dependency/owner/publication contracts не змінено.

Data Hub має server config summary, read-only plan по5об’єктів, explicit start одного циклу, known operation reconnect, bounded history/manual selection, cancel-requested та terminal receipt. Config refresh і кожна pre-start revalidation прибирають застарілий план/consent. GET/navigation/reload нічого не запускають. Disabled дозволяє plan; unconfigured пояснює server setup. Результат succeeded не означає весь archive або complete/verified coverage; retry/attention/interrupted не повторюються автоматично. Уже published revisions не обіцяються до rollback. Native metadata оновлюються лише окремою кнопкою після success; legacy import/Inspector і native browsing незалежні.

Перед POST synchronous ref guard блокує duplicate click; bounded `sessionStorage` запис `liqva.manual-sync.v1` містить тільки original UUID key + normalized exact body + nullable known operation ID. Запис і read-back виконуються до POST. Uncertain result повторюється тільки явно з original key/body; malformed success також лишається uncertain. Reload із known ID робить GET; pending intent не робить auto POST. Current operation не виводиться з UUID order історії. Інший config не підміняє старі параметри/cancel target. Polling лише для visible Data/tab, без overlapping polling, 1.5с interval з bounded backoff до15с; abort/current-ID/monotonic-state guards відсікають late responses. Cancel не позначає terminal до actual response/poll.

##### Фактичні checks

| Command | Результат |
|---|---|
| `python -B tests/capture_sync_fixture.py` з `.venv`, `PYTHONPATH=backend;.` | actual isolated TestClient HTTP fixture; FakeHTTP checksum/tiny ZIP, real parser/publication,2offline source calls |
| `npm.cmd run build --prefix frontend` | TypeScript + Vite PASS на final code |
| `npm.cmd test --prefix frontend` |117PASS,9files;39нових validators/intent/outcome cases |
| `.venv/Scripts/python -m pytest -q tests/test_check_harness.py tests/integration/test_sync_operations.py` |36PASS,17.34с; existing deprecation warning; [raw output](ui-r04a/pytest-targeted.txt) |
| Ruff check / format-check `backend scripts tests`; mypy `backend` | PASS,61formatted files/27typed modules |
| `.venv/Scripts/python -B scripts/smoke.py --browser` з `LIQVA_UI_R04A_EVIDENCE` |21Playwright PASS,48.1с +1real offline sync Playwright PASS,5.1с; обидва owned children stopped/reaped; [raw output](ui-r04a/browser-final.txt) |

Real boundary test — окремий temporary-root server із injected `FakeHTTP`, без test-only production endpoints або production HTTP override. Actual cookie/CSRF/admission/idempotency/SQLite/worker/parser/publication: duplicate click, accepted response lost by browser route, explicit same key/body replay after reload, known ID reconnect, real verified publication, explicit new terminal attempt/new key, cancel наступного running cycle, bounded persisted history.3fake source calls; жодної market network операції. Production modules не імпортують harness. Required Windows CI виконує цей boundary через existing smoke; Linux portable за workflow не запускає browser.

Mocked presentation/state coverage походить від actual [captured fixture](../../frontend/src/api/sync.fixture.json), reproducer `tests/capture_sync_fixture.py`; config periods/list sizes/terminal transitions синтетично розширено в E2E. Перевірено unconfigured/disabled/enabled, page5, stale config/plan, malformed mutation, busy без phantom job, original pending body при config change, known ID, late poll/cancel guard, pause поза Data, old config cancel isolation, bounded truncated receipt DOM, honest retry/attention/interrupted, no terminal polling/restart. Existing10browser cases збережено; native mock додатково відповідає unconfigured sync summary, щоб новий незалежний request не звертався до real unauthenticated server.

##### Hosted Windows CI follow-up · 30.11.2026

Initial delivery36e5133: [PR CI46478659152](https://github.com/vladshender/liqva-screener/actions/runs/46478659152) і [push CI46478543342](https://github.com/vladshender/liqva-screener/actions/runs/46478543342) **FAIL у Windows, Linux PASS**. Actual [Windows checks.json](ui-r04a/ci-initial-windows-checks.json):431pytest/117Vitest/build/static/21browser PASS; separate real-sync harness failed before readiness з `sync_owner_root_mismatch`, fake source calls0. Це не успішний integration test. [Artifact metadata](ui-r04a/ci-initial-metadata.json): failed Windows artifact15407256613 ZIP SHA256 `424092d70d4052c4caa82d43512c2ec074ae95991c2cc5ea063049bdc62ad237`; Linux15406048096 `00a19aab4a6d7d74120fc4e61e75da51e2da287aabff3954e99a3f1ea8515b10`. Actual ZIPs downloaded, digests matched; originals у ignored tmp/ui-r04a/ci.

Cause: hosted Windows TEMP містить short8.3alias; Config safe_directory зберігає lexical spelling, Store.resolve() розгортає його. Test fixture тепер canonicalizes scratch.resolve() перед Config. Product owner guard не послаблено, backend/frontend/API/schema/dependencies не змінено. Реальний local Windows GetShortPathNameW alias + actual TestClient lifespan відтворює same mismatch на exact old expression: [red1FAIL/1PASS](ui-r04a/short-path-red.txt) → [green2PASS](ui-r04a/short-path-green.txt), без skip локально. [Actual offline browser після fix](ui-r04a/real-browser-path-fix.txt):1PASS5.3с,3fake source calls, child/owner closed. Linux regression явно skips тільки Windows alias case.

Final test/harness code `ee4acf0123176275fd13b4b0f28a6e6e5d358369`; frontend18-related proof збережений у [source-proof](ui-r04a/source-proof.json), actual frontend Git blobs byte-identical до screenshot code86bd991. Screenshots не перезнімаються, full local runner не повторюється. New required CI виправданий actual test-harness code delta після observed failure, не unchanged rerun. Перед final disposition PR comments прочитано: auto-review initial36e5133 completed без findings, review threads порожні; це не final focused R2/PO acceptance.

##### Збережені failures та виправлення

Initial4Vitest failures + first real-browser failure виявили response-model nullable metadata, які відсутні у direct service projection. Parser виправлено за actual fixture; наступний unit failure був reused consumed Response у mock, виправлено fresh Response per call. TypeScript2test typing errors виправлено без product workaround. Ці ранні локальні помилки не є final PASS.

[Initial mocked browser](ui-r04a/browser-initial-failed.txt):9FAIL/9PASS.8нових presentation tests помилково ділили one-use actual bootstrap token із legacy suite; переведено на explicit captured transport fixtures. Native test отримав extra real401 alert від нового sync request; додано mock unconfigured summary. Assertions збережено. [Real third failure](ui-r04a/real-browser-third-failed.txt): тест очікував success після cancelled object з реальним backoff; фактичний retry outcome правильний. Сценарій виправлено: спочатку release→verified bounded success, потім explicit new cycle→cancel. Backend/backoff не змінено. Earlier raw outputs також збережені в ignored `tmp/ui-r04a/`; full pipeline для маскування failures не повторювався.

##### Screenshots та visual review gate

Final code, Chromium/DPR1, operational viewport height900; full-page captures. Actual rendered UI, **mocked presentation fixture**, не PO Store і не market data. Horizontal overflow assertions PASS на всіх widths. Переглянуто representative plan1440/terminal1024 та source dataJob; Paper tokens/system font fallback успадковані. Немає нового config editor, settings navigation або demo capabilities.

| Стан |1440|1280|1024|
|---|---|---|---|
| Plan / manual page |[PNG](ui-r04a/plan-1440.png)|[PNG](ui-r04a/plan-1280.png)|[PNG](ui-r04a/plan-1024.png)|
| Running |[PNG](ui-r04a/running-1440.png)|[PNG](ui-r04a/running-1280.png)|[PNG](ui-r04a/running-1024.png)|
| Cancel requested |[PNG](ui-r04a/cancel-requested-1440.png)|[PNG](ui-r04a/cancel-requested-1280.png)|[PNG](ui-r04a/cancel-requested-1024.png)|
| Bounded terminal / exact details |[PNG](ui-r04a/terminal-1440.png)|[PNG](ui-r04a/terminal-1280.png)|[PNG](ui-r04a/terminal-1024.png)|

[Source/screenshot SHA256 manifest](ui-r04a/source-proof.json). Screenshots і self-tests не є PO acceptance. Exact-delivery CI results та actual PR review comments потрібно прочитати перед final disposition; не створювати docs-only повтор full runner.

##### Обмеження та наступний gate

Pending intent живе у sessionStorage цієї вкладки: reload/navigation підтримані, закриття/очищення вкладки не є durable server history replacement. При недоступному/пошкодженому storage запуск fail-closed. Невизначена стара спроба іншого config зберігається, її не можна автоматично замінити новою; оператор спочатку має відновити original registration/звірити persisted ledger. Polling не доводить OS worker exit сам по собі; цей lifecycle визначає accepted backend. Coverage/availability лишаються unknown/unprobed.

**STOP для independent focused R2 state/idempotency/config/operation-binding review + R1 presentation і PO visual acceptance. Без merge/deploy/наступного scope.** Решта API-UI-02/UI-R04 operations/settings/pin mutations/backup/task registration deferred. Actual PO config не активовано; PO Store/market downloads/backup/Scheduler не запускались. SDK/engine/FX/rights/resources/production/restore gates open.
