#### Liqva — Project Status, 27.11.2026

**Product pivot: Personal Trading Research Laboratory.** Historical-only, local Windows, one user, Crypto 6 feeds + Forex, Python Event Study/Backtest, reproducible research history, real Trading Journal. Старий A→B-S roadmap superseded.

**Readiness PIV-01 PR01: PASS за Independent Final Audit; F-01 закрито на рівні документації після Tech Lead focused review PASS, переданого PO.** Documentation delivery виконується окремим PR; запуск PIV-01 PR01 потребує нового прямого launch після delivery. Повний backtesting MVP не ready до реалізації всім обсягом; engine funding/liquidation, FX data/channel, historical specs і resource gates відкриті. Це не повтор старого DEV-01 readiness.

#### Implemented baseline

Старт delivery: HEAD f0192f110bccb271c60a41c789213d4e2344f6b2, попередня гілка feat/ui-01-penpot-m1; product code 53d3d49. Remote main dc518aab96575aa062bf4e341e2bc6f15a938bb7, UI-1/PR2 merged; його дерево ідентичне стартовому HEAD. Окрема гілка документації docs/product-pivot-delivery створена зі стартового HEAD зі збереженням усіх 22 tracked modifications і 24 untracked files. Exact BTC trade ingestion, immutable atomic SQLite/Parquet store,1m/5m/15m bars/Delta/CVD, independent/paired Data/Lab, security/cancel/retry. Previous delivery69 pytest/20 Vitest/7 Playwright та CI success; ці тести не запускались заново заради зміни документації.

Не implemented: multi-symbol/Forexv2, automatic daily sync/backfill, full backup/restore/pins, Python strategy registry/SDK, Event Study/history, simulated trading/accounting, real Journal. Згадки target у документах не змінюють цей status.

#### Виконано в pivot task

Інвентаризація251 tracked docs/evidence і68 protected code/test/runtime/workflow hashes; всі10 input files (prompt+9inputs), повний offline CSV/JSON audit.205.924 GB ZIP та130.244 GB raw forecast підтверджено як різні claims. Нові bounded public auxiliary probes і Windows isolated Nautilus1.231.0 experiment; native FX/cross-market/repeat smoke PASS, funding cashflow mismatch → engine NOT_QUALIFIED. Product source/DB/locks/refs не змінено.

Канонічні PRD/Scope/Architecture/Data/API/SDK/Execution/Statistics/UX/Operations/ADR/Backlog/agent workflow фактично reconciled; originals byte-preserved у90-History. [Audit](../08-Pivot-20261127/AUDIT.md), [research](../08-Pivot-20261127/RESEARCH.md), [change report](../08-Pivot-20261127/RECONCILIATION.md), [final consistency receipt](../08-Pivot-20261127/final-consistency.json).

#### Наступне

Independent Final Audit завершено; поточна дія — documentation PR за прямою PO authorization (гілка, curated staging, commit, push, PR). [Delivery inventory/evidence](../08-Pivot-20261127/RECONCILIATION.md) містить provenance і scope перевірок. Engine/FX/data/channel/rights/resource/restore gates лишаються відкритими. Після delivery — лише окремий launch PIV-01 PR01; у цьому PR реалізацію не розпочато. Не продовжувати старі DEV-06/09 або live features. [Open decisions](../02-Decisions/OPEN_DECISIONS.md) розділяє upstream constraints і downstream gates; Forex benchmark/R4 інтегруються без повтору всього audit. Ручний PO utility лишається acceptance, не автоматично PASS.

Documentation delivery exception: `.gitignore` отримав лише narrow allowlist для чотирьох нових canonical Markdown paths, які старі ignore rules приховували. Product source/tests/dependencies/workflow незмінні; final check розрізняє67 unchanged protected files і цю одну documentation-config зміну.
