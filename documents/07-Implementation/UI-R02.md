#### UI-R02 — Data Hub / Market Inspector

29.11.2026 · Branch `feat/ui-r02-data-inspector` від verified main `9c9147044ff96d9928bb46690e847a8a16d7ec2a` (PR #10 independent PASS/merged). Code `f81a6630c9603bf25559906c2bf5f22bb9e676ec`; [UI plan](../05-Roadmap-Backlog/UI_IMPLEMENTATION_PLAN.md), [operating policy](../00-Project/DEVELOPMENT_OPERATING_POLICY.md). **R1 candidate; focused visual/state review після PR/required CI; без merge/UI-R03.**

##### Scope та provenance

Прийнятий Paper Research v1.1, Penpot file `e7ca6b81-c0d3-8029-8009-003ba4fb8f8e`; Data `7339e546-090b-808c-8009-03950594fdaa`, Inspector `7339e546-090b-808c-8009-0395cd7d629a`. Використано versioned local manifest/PNG Data/Inspector/state-data/dataRunning/dataCancel; live MCP не викликано. Fixture values у screenshots — tiny synthetic imports, не PO data.

Data Hub показує imported datasets перед джерелами, actual availability і вибір Inspector по кожному market; primary action поруч із серією, provenance і каталог у disclosures. Registered sources/import, job/cancel/retry та diagnostics reuse чинну logic. Inspector групує UTC/TF controls, незалежні selectors, paired/sync/cursor і chart cards; exact values/table та quality лишаються progressive disclosures. 1024 stacked/scroll, 1280/1440 adjacent. Existing chart engine/physical CVD gaps/48:14:18:20, точні strings/copy, standalone panels і selected cursor збережені.

D0 інтегрує risk-based policy, точний `.gitignore` allowlist для неї, PR #10 PASS/merge та вузький FX/Perp follow-up в existing contracts/OD/benchmark/testing/backlog. S3-first — investigation order, права/access/cost/content відкриті. Backend/API/schema/validators/session/chart engine/dependencies/ownership/backup не змінювалися; native reader/operations bridge/UI-R03 не реалізовані.

##### Перевірки та докази

Targeted `npm --prefix frontend run build` та `npm --prefix frontend test` — PASS, 49 Vitest. `scripts/smoke.py --browser` — 9 Playwright PASS до останньої текстової правки status label; ізольовані synthetic inputs і owned loopback child, child stopped/reaped. Додано assertions про порядок datasets/sources, selected datasets та page overflow на Data; existing keyboard/clipboard, history, retry/idempotency, unknown/excluded/zero, stale response та independent markets не послаблено. Фінальний `.venv/Scripts/python -B scripts/check.py --receipt tmp/ui-r02/checks-final.json` на code SHA вище — exit0: **368 pytest PASS /5 physical-symlink SKIP,49 Vitest,9 Playwright**, pip/Ruff/format/mypy23modules/typecheck/build і loopback child stop/reap PASS. [Actual checks](ui-r02/checks.json), [viewport/keyboard acceptance](ui-r02/acceptance.json), [source/screenshot hashes](ui-r02/manifest.json). Physical-link skips — local limitation; required Windows/Linux CI фіксується у PR delivery. Финальний code fingerprint дорівнює committed blobs після LF normalization.

| Viewport / DPR | Дані | Inspector |
|---|---|---|
| 1440×900 / 1 | [PNG](ui-r02/ui-r02-data-1440-dpr1.png) | [PNG](ui-r02/ui-r02-inspector-1440-dpr1.png) |
| 1440×900 / 2 | [PNG](ui-r02/ui-r02-data-1440-dpr2.png) | [PNG](ui-r02/ui-r02-inspector-1440-dpr2.png) |
| 1280×900 / 1 | [PNG](ui-r02/ui-r02-data-1280-dpr1.png) | [PNG](ui-r02/ui-r02-inspector-1280-dpr1.png) |
| 1280×900 / 2 | [PNG](ui-r02/ui-r02-data-1280-dpr2.png) | [PNG](ui-r02/ui-r02-inspector-1280-dpr2.png) |
| 1024×900 / 1 | [PNG](ui-r02/ui-r02-data-1024-dpr1.png) | [PNG](ui-r02/ui-r02-inspector-1024-dpr1.png) |
| 1024×900 / 2 | [PNG](ui-r02/ui-r02-data-1024-dpr2.png) | [PNG](ui-r02/ui-r02-inspector-1024-dpr2.png) |

[Expanded 1024](ui-r02/ui-r02-expanded-1024-dpr1.png), [expanded 1440](ui-r02/ui-r02-expanded-1440-dpr1.png). Final Data1440, Inspector1280/1024 переглянуто: світлі charts, attribution, controls і vertical scroll; no page horizontal overflow перевірено у matrix. Full-page PNG з viewport height900; synthetic evidence не performance qualification.

##### Межі

Segoe UI/Consolas/system fallback UI-R01 лишається; native controls і TradingView attribution відрізняються від Penpot. Макет демонструє future pins/sync/counters, яких current HTTP bridge не надає: ці controls/значення не показуються як working capability. Evidence на fixtures не підтверджує production volume/FPS/utility, screen-reader або інші browsers. FX/engine/rights/resource/restore gates відкриті; PIV-03 не позначено complete.
