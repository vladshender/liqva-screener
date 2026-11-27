#### UI-1 — затверджений Penpot M1 у React

27.11.2026 · [Issue1](https://github.com/vladshender/liqva-screener/issues/1), branch `feat/ui-01-penpot-m1`, baseline `5800c61dcd22c0e1970525c4a09e92143f113767` із перевіреного `origin/main`. Прямий PO launch затвердив D3.2 та дозволив curated commits/push/PR. Локальний main `c891f479bdbe71bd9e75aca3e3802852b6f24f7c` збережено. Окремий дозвіл PO на merge зафіксовано нижче; public visibility/deployment не авторизовані.

##### Завершення UI-1 — independent PASS, merge authorization, 27.11.2026

PO повідомив результат **focused independent re-review: PASS**. Обидва findings F1/F2 закриті на code **`53d3d49e3ecf0f62857ce7fca366da27d945bbcf`**; перевірений HEAD **`17e58e5219b5a040c52b5381798b22f907c2e6dd`**. Це отриманий independent verdict, не self-review агента. **UI-1 завершено за PO; дозволено merge PR2 через merge commit** після цього doc-only update, без force push/history rewrite.

Preflight: actual local/remote PR HEAD17e58e5, clean working tree; `git diff 53d3d49..17e58e5 -- frontend backend tests scripts .github requirements.in requirements.lock pyproject.toml NOTICE.md` порожній. [PR CI45954048364](https://github.com/vladshender/liqva-screener/actions/runs/45954048364) перевірено live: SUCCESS, Windows full і Linux portable completed/success; remote main5800c61. Нових продуктових змін немає. Commit/push цього етапу — лише receipt/status/checkpoint/backlog/handoff; full local pipeline для документації не повторюється за PO. Фактичні merge status/SHA — у [PR2](https://github.com/vladshender/liqva-screener/pull/2); merge виконується з expected head SHA та методом `merge`.

Історичні findings/checks нижче збережено. UI-1 acceptance не закриває full-day performance/reconciliation, restore, PO utility чи A/B release gates. Deployment/public visibility, DEV-06/09 та інші features не дозволені. Після merge та перевірки remote main — **STOP**; старий локальний main не пересувати.

##### Історія focused review — import recovery / retry, 27.11.2026

Початковий independent review: **NEEDS FIX** за PO. На цьому етапі дозволялося виправити лише recovery та duplicate retry у наявному PR2; baseline `03e269c`. Наступний отриманий PASS зафіксовано вище.

- F1: storage встановлює `state=interrupted`, `error=process_interrupted`; API передає `error_code`. UI помилково перевіряв `interrupted`. Recovery тепер розпізнає фактичний code, пояснює відсутність partial dataset і дає «Нова спроба». Lifecycle E2E містить `process_interrupted` та перевіряє пояснення/новий job ID.
- F2: retry раніше видаляв key при кожному кліку й не мав pending disabled. Тепер synchronous ref guard блокує повторний POST до будь-яких key mutations; кнопка disabled до `finally`. `{key,retryOf}` зберігається для source: новий terminal job отримує новий key один раз; transport retry після невизначеного результату зберігає key і повертає той самий backend job.

Регресія використовує built loopback app: лише початковий interrupted DTO — fault fixture; retry POST приймає чинний backend. Відповідь затримується, подвійна/programmatic/keyboard активація не створює другого pending POST; після втрати відповіді transport retry повертає той самий job, lifecycle доходить до succeeded. [Focused checks](ui-1/import-recovery/checks.json): unit red відтворив retry=false для `process_interrupted`; після fix **20 Vitest, build, strict/noUnused typecheck і7 actual-loopback Playwright PASS**, owned child cleanup PASS. [Actual backend regression](ui-1/import-recovery/regression.json): pending POST1, total POST3 (початковий DTO + accepted retry + transport replay), key/job replay однакові, final succeeded. Збій cp1251 лише при фінальному console print ignored wrapper після запису PASS receipt зафіксовано в checks; child exit0 перевірено окремо через UTF-8, тести через це не дублювалися.

Commands: `npm.cmd test`; `npm.cmd run build`; `node_modules/.bin/tsc.cmd --noEmit --noUnusedLocals --noUnusedParameters --project tsconfig.json` у frontend; `./.venv/Scripts/python.exe scripts/smoke.py --browser` у app із disposable evidence у `tmp/ui-1-import-recovery`. Curated staging/diff check та [Git hygiene](ui-1/import-recovery/git-hygiene.json) PASS; protected scope diff порожній, self-review/source hashes у focused checks. Full backend pipeline локально не повторювався: backend/API не змінювалися.

Fix **`53d3d49e3ecf0f62857ce7fca366da27d945bbcf`** у [PR2](https://github.com/vladshender/liqva-screener/pull/2), push без force. [Actual PR CI45954048364](https://github.com/vladshender/liqva-screener/actions/runs/45954048364) **SUCCESS Windows full + Linux portable**, обидва jobs completed/success; [metadata/steps](ui-1/import-recovery/ci.json). Три перевірені frontend/test файли байт у байт відповідають code commit. Doc-only commit `17e58e5` `[skip ci]` не змінював цей код. Тоді CI PASS не змінював verdict NEEDS FIX і focused re-review очікувався; отриманий наступний independent PASS зафіксовано вище.

Межі remediation: дизайн/CSS/charts, backend, API client/contract, dependencies/locks, fixtures і формули не змінювалися. Наступною дією тоді був focused independent re-review, без merge/deployment/DEV-06/09. Нижчі checks/screenshots/source-match — історія baseline UI-1.

##### Design → implementation → evidence

Penpot file `e7ca6b81-c0d3-8029-8009-003ba4fb8f8e`, page `8f6bbfb6-f3e1-8036-8009-0187f5e53454`, read-only MCP. [Tokens, fonts і geometry](ui-1/design.json). Previews frames10/11/12/13/14/15 прочитані в цій сесії; frame16 handoff прочитано як фактичні texts/layout. Frames00–08 не використовувалися як target.

| Frame | Реалізовано | Evidence |
|---|---|---|
| 11 Lab1440 `8f6bbfb6-f3e1-8036-8009-01b119236eec` | Compact shell/UTC controls, independent panels, actual four-pane charts, paired row | [1440 DPR1](ui-1/ui-1-lab-1440-dpr1.png), [DPR2](ui-1/ui-1-lab-1440-dpr2.png) |
| 12 Data1440 `8f6bbfb6-f3e1-8036-8009-01b119ac269a` | Registered sources/details, import stages/activity/cancel, committed datasets/Open Lab/diagnostics | [Data](ui-1/ui-1-data-1440-dpr1.png), [cancel requested](ui-1/ui-1-import-cancel-requested.png), [committing](ui-1/ui-1-import-committing.png) |
| 13 Lab1024 `8f6bbfb6-f3e1-8036-8009-01b119b4b0f9` | Stacked, усі controls/panes/details доступні зі scroll | [1024 DPR1](ui-1/ui-1-lab-1024-dpr1.png), [DPR2](ui-1/ui-1-lab-1024-dpr2.png) |
| 14 Lab1280 `8f6bbfb6-f3e1-8036-8009-01b119baa649` | Рівні adjacent panels, aligned chart starts/scales | [1280 DPR1](ui-1/ui-1-lab-1280-dpr1.png), [DPR2](ui-1/ui-1-lab-1280-dpr2.png) |
| 15 States `8f6bbfb6-f3e1-8036-8009-01b119c0877d` | Empty/loading/not-selected/zero/unknown/excluded/both; 410/422/429/5xx; import lifecycle/cause-specific retry | [empty](ui-1/ui-1-empty.png), [loading](ui-1/ui-1-loading.png), [zero](ui-1/ui-1-zero.png), [both reasons](ui-1/ui-1-excluded-unknown.png), [422](ui-1/ui-1-numeric-422.png), [5xx](ui-1/ui-1-request-error.png), [410](ui-1/unavailable-recovery-guidance.png) |
| 16 Handoff `8f6bbfb6-f3e1-8036-8009-01b119c7759d`, 10 Anatomy `8f6bbfb6-f3e1-8036-8009-019e5b24fd69` | Collapsed exact/table/source, keyboard copy, source/revision/config/anchor, actual attribution | [expanded1440](ui-1/ui-1-expanded-1440-dpr1.png), [long exact/fallback](ui-1/precision-fallback.png) |

##### Реалізація та self-review

Frontend отримує чинні API DTO; authoritative Volume/Delta/CVD не перераховує. Candle color за Close/Open, neutral Volume зі zero baseline, signed Delta зі zero line, neutral segmented CVD із фізично окремими series/reset markers. Pan/zoom передає UTC-aligned logical range тільки з chart, який отримав gesture; програмні callback не повертаються у feedback loop. Resize не змінює query/prefix/anchor.

Range coverage рахує verified та union unavailable з фактичних slots; overlapping unknown+excluded збережено, display priority excluded. Новий query ховає попередні metrics/pair. Error410 не пропонує ordinary retry; інструкція new-store без restore workflow. Retry429 очікує фактичний Retry-After. Import cancel-requested/committing не дозволяє новий import; terminal cancelled/interrupted та disk recovery мають відповідні дії. Conflict/validation/410 не мають blind retry.

Backend/domain/storage/security/CSP, dependencies/locks і golden fixtures не змінювалися. Runtime datasets/originals/research не імпортувалися й не додавалися в Git. Усі screenshots — disposable synthetic fixtures. Fault-injected transport/DTO/job states перевіряють presentation; це окремо від фактичного import/API path.

##### Фактична перевірка baseline146bf38

`./.venv/Scripts/python.exe scripts/check.py --receipt documents/07-Implementation/ui-1/checks.json` — **PASS**, [actual receipt](ui-1/checks.json): pip check, Ruff check/format, mypy, **69 pytest**, Vite/tsc build, **20 Vitest**, **6 actual-loopback Playwright**, graceful owned-child cleanup. Додатковий `frontend/node_modules/.bin/tsc.cmd --noEmit --noUnusedLocals --noUnusedParameters --project frontend/tsconfig.json` — PASS. [Viewport/keyboard/query identity measurements](ui-1/ui-1-acceptance.json), [1440-slot gesture smoke](ui-1/chart-smoke.json).

Фактично перевірено import golden RAW Spot/Perp та chart fixtures через чинний backend → immutable datasets → API → Lab; TF1m/5m, full-day1440 slots, viewport range, shared cursor/prev-next, independent failed panel, paired true/false/null, exact table/copy/reload.1440/1280/1024×900 при DPR1/2: collapsed/expanded, focus2px, keyboard Enter/copy, input/select arrow isolation, query identity після Kyiv toggle/Open Lab/reload, без horizontal overflow/pageerror. Окремі deterministic route faults перевірили loading без старих metrics,5xx/410/422/429+Retry-After, overlap unknown+excluded, precision fallback і38-digit quote string; import queued/running/validating/cancel-requested/committing/cancelled/interrupted/conflict/validation/disk states. Succeeded path — фактичний import, не mock.

Попередні iterative browser runs виявили asynchronous range feedback і harness races при незавершеному paired request; виправлені gesture ownership та очікування завершення job/query. Sync assertions збережені з допуском0.05 logical slot; old-response, precision і recovery assertions не послаблені. Після першого full PASS visual QA знайшла обрізаний крайній tick у zero-volume pane; штатний `entireTextOnly=true` виправив його. Через цю фактичну visual помилку full pipeline повторено один раз; linked checks/screenshots належать остаточному коду.

Curated `git add --dry-run` → explicit allowlist staging, `git diff --cached --check` — PASS. [Git hygiene](ui-1/git-hygiene.json): portable links/16 ignore probes, manifest/index/history high-confidence secret/prohibited-path scan PASS. [Self-review/source hashes](ui-1/self-review.json): protected backend/tests/scripts/workflow/notices/locks не змінені,16 frontend source/test hashes зафіксовано. Scan має задокументовані межі, не є універсальною гарантією; self-review не є independent review.

##### Git / PR / actual CI baseline146bf38

Implementation **`146bf386255a81a567d842f24b09d58f90510d0d`**, [PR2](https://github.com/vladshender/liqva-screener/pull/2) у `main`, OPEN, не merged. [PR Actions run45903076706](https://github.com/vladshender/liqva-screener/actions/runs/45903076706) — **SUCCESS**, обидва jobs `checks (windows-latest)` і `checks (ubuntu-latest)` завершені success; [actual CI metadata/steps](ui-1/ci.json). Windows: повний чинний pipeline із Playwright/loopback/cleanup; Linux: чинний portable pipeline без browser/launcher.

[Source match](ui-1/source-match.json):16 reviewed frontend source/style/tests відповідали code commit після LF normalization; два незмінені baseline файли `client.test.ts`/`plot.ts` мали лише checkout CRLF, їх не переписували. Історичний documentation/evidence commit **`03e269c`**, `[skip ci]`, не змінював executable source/workflow/locks; CI вище належить code SHA146bf38. Тодішній `git diff 146bf38..03e269c -- frontend backend tests scripts .github requirements.lock` був порожнім. Import recovery remediation вище — наступна авторизована зміна. Локальний main залишився `c891f479bdbe71bd9e75aca3e3802852b6f24f7c`, feature push без force/ref rewrite.

##### Відхилення та відкриті межі

- System font fallback, native datetime/select rendering і фактичний TradingView attribution відрізняються від Penpot. Ринкові ціни/діапазони/ticks не копіювалися з demonstration fixture; synthetic inputs можуть дати пласкі OHLC або іншу scale форму.
- Source DTO не містить explicit original precision/full manifest; показано schema/profile/hash/criterion і canonical µs, оригінальну precision не вигадано. Деталі в [UX notes](../03-PRD/UX_UI_DESIGN.md).
- Critical selected reasons розташовані під chart, щоб незалежні panels зберігали aligned chart starts; за малої висоти дозволено scroll. Exact/paired strings не обрізаються заради frame fit.
- Browser acceptance виконано в Chromium built app. PO manual utility, screen-reader audit/інші browsers, full-day performance/reconciliation, full restore та A/B release gates лишаються OPEN.

**UI-1 завершено за отриманим independent PASS.** Окремо авторизовано merge commit PR2; після його перевірки **STOP**. DEV-06/09+, інші features та deployment не починати.
