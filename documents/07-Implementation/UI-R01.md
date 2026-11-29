#### UI-R01 — Paper Research foundation / app shell

28.11.2026 · **Implementation candidate; independent UI/code review pending.** Direct PO launch авторизував implementation/tests/branch/commits/push/PR/required CI. **STOP для independent review; без merge/deployment/UI-R02.**

[PR #10 — actual delivery HEAD та required CI](https://github.com/vladshender/liqva-screener/pull/10). Code `40cd1b1`, docs/evidence commit `8a6dee18be64b0b2b3ef6ee366a72021f7f7c705`; наступний docs-only checkpoint додає цей PR link без executable changes. PR description містить final delivered SHA/CI result; на момент checkpoint CI pending. Відновлення: actual HEAD/checks PR #10 → required CI завершення → independent review STOP; full local runner не повторювати.

##### Scope / source / baseline

CWD/Git root `D:/projects/liqva screener/app`; clean start `feat/piv-03-pr06-scoped-backup` на `889eb54095e3457fc6e66edc24cd52e6bd71a5c9`. GitHub PR #9 confirmed merged, `git fetch origin` повернув actual main **`a20287dc3e9b027264f723b1d87bded59d778a9f`**, tree без additional delta проти reviewed PR06. Branch **`feat/ui-r01-paper-foundation`** створено від цього main. Initial restricted Git writes вимагали дозволеного elevated execution; reset/stash/force/history rewrite не виконувалися, concurrent diff на старті відсутній. Originals/rollback доступні у immutable base commit.

PR06 independent **PASS** на `889eb54` прочитано у companion `research/operations/piv-03-pr06-review-20261128/FINAL_REVIEW.md`; accepted bounded CLI/service scope не означає production backup qualification. [Canonical UI plan](../05-Roadmap-Backlog/UI_IMPLEMENTATION_PLAN.md) містить source ZIP SHA256, accepted version, frame IDs, sequence/AC/API gaps без dependency на workspace-only Markdown links. Source package лишився поза app; Penpot canvas не змінювався. Live MCP не викликався: використані versioned local manifest/PNG Foundations/Data/Inspector, не заявляється MCP read success.

**Code SHA: `40cd1b1af58446a764747aa0418218cee4cd93fe`.** Executable diff: 10 frontend source/test paths. Session/shell/navigation виділені з main, existing React/CSS/Lightweight Charts reused, нових dependencies немає.

##### Поведінка

Paper tokens/light charts/axes/legends/recovery/access states, body/table14, controls40, focus2, radius0–4. Desktop sidebar192px;1024 top navigation, charts stacked, vertical scroll. Primary Дані + context Market Inspector; немає порожніх future меню.

Validated query navigation: `view=lab` alias, `view=inspector` canonical, unknown view→Дані; existing market-specific IDs, independent explicit empty selection, bounded/aligned UTC/TF. Route changes push history; query/selection replace current entry. Popstate/reload restore applied identity. Inspector mounted лише після першого відкриття й лишається mounted між views: selected candle/pan/zoom/details context зберігаються; same-identity navigation не надсилає нові bars/pairs requests. Data не unmount: polling/request keys/cancel/retry продовжують working lifecycle. Async import callback використовує current route, не повертає користувача на застарілий view.

Bootstrap hash очищується синхронно до fetch/render; API session/cookies/CSRF/Host/Origin незмінні. Invalid bootstrap validation має session-specific guidance. Exact strings/table/copy/keyboard, paired masks, independent markets, CVD physical segmentation та panes48/14/18/20 reused. Chart.tsx/plot/API validators/backend/schema/ingestion/pins/sync/backup/security/dependencies не змінювалися.

##### Фактичні перевірки

Pre-delivery `npm.cmd --prefix frontend run build` (включає `tsc --noEmit`) — PASS; `npm.cmd --prefix frontend test` — **49 PASS** (41 existing + 8 route validation cases). Два browser attempts з tiny disposable fixture roots: initial FAIL — charts зміщені39px через wrapping Perpetual header; fixed shared header layout; second **9/9 PASS**. Initial failure summary/screenshots retained у ignored `tmp/ui-r01/`, не підмінений green. Після visual/self-review уточнено bootstrap message, current-route async callback, manifest-only chart color та додано polling/request-count assertions; final full runner перевіряє code SHA вище.

Final local command: `.venv/Scripts/python -B scripts/check.py --receipt tmp/ui-r01/checks-final.json` з `LIQVA_E2E_EVIDENCE=tmp/ui-r01/evidence-final` (actual absolute path задається лише runner environment). Final Windows full **exit0 / PASS**: **368 pytest PASS /5 physical-symlink SKIP,49 Vitest PASS,9 Playwright PASS**, pip/Ruff/format/mypy23modules/build/actual loopback/owned-child stop+reap PASS. [Raw checks](ui-r01/checks.json), [code/input identity](ui-r01/source-identification.json), [acceptance](ui-r01/acceptance.json), [navigation/session](ui-r01/navigation.json), [lost-response retry](ui-r01/import-recovery.json), [bounded chart gesture smoke](ui-r01/chart-smoke.json). Physical symlink SKIPs не названі local qualification; required Windows/Linux CI фіксується у PR delivery на exact delivered HEAD. Full runner після docs/evidence-only changes не повторюється. User Store, actual PO backups/tasks/downloads/deployment не запускалися. `scripts/smoke.py` owns temporary root/loopback child і cleanup до release; не використовує runtime DB PO.

##### Visual / keyboard evidence

Final screenshots належать code SHA вище; [hash/size manifest](ui-r01/screenshots.json), [visual review / sampled text-focus contrast](ui-r01/visual-review.json). Actual final renders Data1024, Inspector1440 та locked state переглянуті, а попередній passing render також Inspector1280/1024: chart surfaces/axes/legends світлі, attribution видима. Матриця:1440/1280/1024×900, DPR1/2, collapsed + exact/table-expanded states; no page horizontal overflow, keyboard Enter/arrow isolation/exact clipboard, skip link/reduced motion/offline fonts. Full-height screenshots містять vertical scroll content;900px — viewport, не total page height. Data import successful path actual backend; deterministic errors/job phases явно test route fixtures.

| Viewport / DPR | Дані | Inspector |
|---|---|---|
| 1440×900 / 1 | [PNG](ui-r01/paper-data-1440-dpr1.png) | [PNG](ui-r01/paper-inspector-1440-dpr1.png) |
| 1440×900 / 2 | [PNG](ui-r01/paper-data-1440-dpr2.png) | [PNG](ui-r01/paper-inspector-1440-dpr2.png) |
| 1280×900 / 1 | [PNG](ui-r01/paper-data-1280-dpr1.png) | [PNG](ui-r01/paper-inspector-1280-dpr1.png) |
| 1280×900 / 2 | [PNG](ui-r01/paper-data-1280-dpr2.png) | [PNG](ui-r01/paper-inspector-1280-dpr2.png) |
| 1024×900 / 1 | [PNG](ui-r01/paper-data-1024-dpr1.png) | [PNG](ui-r01/paper-inspector-1024-dpr1.png) |
| 1024×900 / 2 | [PNG](ui-r01/paper-data-1024-dpr2.png) | [PNG](ui-r01/paper-inspector-1024-dpr2.png) |

[Expanded exact/table1024](ui-r01/paper-expanded-1024-dpr1.png), [expanded1440](ui-r01/paper-expanded-1440-dpr1.png), [session loading](ui-r01/paper-session-loading.png), [locked](ui-r01/paper-session-locked.png), [query loading](ui-r01/ui-1-loading.png), [request error](ui-r01/ui-1-request-error.png), [precision fallback](ui-r01/precision-fallback.png), [zero](ui-r01/ui-1-zero.png), [excluded](ui-r01/ui-1-excluded.png), [cancel requested](ui-r01/ui-1-import-cancel-requested.png), [committing](ui-r01/ui-1-import-committing.png). Prefix ui-1 у деяких filenames — reused assertion harness; файли в цій новій директорії є поточними UI-R01, historical UI-1 untouched.

##### Відхилення та відкриті gates

- Font assets/ліцензії Inter Tight/IBM Plex Mono у supplied package відсутні. Product використовує **Segoe UI / Consolas / system fallback** з Ukrainian glyph support ОС, без CDN або нових font notices/assets. Font-identical rendering не заявляється.
- Native datetime/select/checkbox, chart ticks/TradingView logo та actual fixture OHLC відрізняються від target PNG. Source schema/provenance і literal numbers з working APIs, не design demo. Pane header controls лишаються доступними; повна Data Hub/Inspector hierarchy — UI-R02.
- Перевірено Chromium built app і tiny offline fixtures. Screen-reader/інші browsers, PO utility, production-volume/FPS/full history, rights/resources, full-run reproduction, power-loss/off-device transport/restore та engine/funding/FX gates залишаються OPEN; PIV-03 In Progress.

Self-tests/CI не independent PASS. Наступна дія — **independent UI/code review цього PR**. Rollback — закрити PR/залишити main; no migrations/data mutation, feature commits не merged. UI-R02/API-UI-01/02/SDK не розпочиналися.

Recovery після переривання: code tree на `40cd1b1` підтверджено незмінним; final checks/evidence збережені. Повторено лише interrupted read-only repository hygiene: exit0/PASS, broken links/manifest/prohibited/large/secret/ignore violations=0; raw receipt у ignored `tmp/ui-r01/hygiene-final.json`. Curated docs/evidence staging, cached whitespace і executable diff перевірено; full runner після docs-only changes не повторювався. Exact delivery HEAD/PR/required CI — у PR delivery, pending CI не є PASS.
