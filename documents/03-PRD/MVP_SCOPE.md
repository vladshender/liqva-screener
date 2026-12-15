#### Liqva — scope та поступова поставка v2

Backup scope28.11.2026: [PO-P09](../02-Decisions/2026-11-28_Backup_Policy.md) Approved. M-08/PR06 розрізняють A application/research backup без market bytes і B manual initial/incremental normalized-market snapshot. App restore не прирівнюється до exact rerun без inputs; UI/server→PC transport — окрема задача. Scope не додає майбутні Research/Journal/engine modules заради backup.

27.11.2026. Нова концепція Approved PO. Старі A01–A08/B-S і DEV-06…19 більше не є активним delivery contract. Продуктовий scope відділено від readiness реалізації.

#### Перший usable increment — Research Foundation

PIV-01…05: instrument-aware immutable catalog, crypto historical ingest, pinned versions, backup/restore, shared Python SDK, Event Study та історія результатів. Спершу кваліфікаційний BTC Spot/Perpetual slice і EURUSD samples, потім інші інструменти через той самий contract. Це проміжна дослідницька поставка, **не завершений MVP** і не заміна Perpetual-бектестингу.

Підтримка шести crypto identities не означає завантаження всіх 206 GB ZIP. Первинний backfill — обмежений manifest періодів за дисковим бюджетом; максимальна історія — подальший керований backfill. FX online access залежить від каналу/terms; локальний декодер і lawful operator-provided samples можуть кваліфікуватися незалежно.

Уточнення PO від 15.12.2026. Обсяг виконаних угод, Delta, CVD, Footprint, Volume Profile, imbalance та інша кластерна аналітика доступні лише для кваліфікованих потоків виконаних crypto-угод. FX-дослідження спираються на Bid/Ask/Mid, спред, сесії, волатильність і цінові формації. Активність котирувань не є виконаним обсягом. Проксі через біржові ф’ючерси поза scope. [Рішення PO](../../../research/operations/ui-implementation-plan-20261128/UX_RESET_BRIEF_20261215.md) · [V2 handoff](../../../research/operations/ui-implementation-plan-20261128/UX-D01_V2_CHECKPOINT.md).

#### MVP — Personal Research v1

| Scope | Must для завершеного MVP | Межі |
|---|---|---|
| M-01 Data Hub | Імпорт/backfill/daily sync/catch-up, coverage, revisions, pins, disk guards | Шість crypto feeds у каталозі; FX pilot EURUSD, інші majors за qualification; без масового backfill без бюджету |
| M-02 Analytics / SDK | Exact executed volume/Delta/CVD; completed OHLC; MTF/as-of; extensible concept contracts | FX bid/ask OHLC/activity; Footprint/VP — selective post-MVP plugins |
| M-03 Research Lab | Event Study, forward outcomes, controls, distributions, run history | Python definition, disclosure overlapping events/selection, без оптимізатора |
| M-04 Strategy Library | Trusted Python code snapshots, parameters, requirements, environment pin | Один worker, жодних завантажених з інтернету неперевірених стратегій |
| M-05 Backtest | Spot cash long/flat; Perpetual long/short з funding/fees/isolated margin/liquidation policy; FX long/short за Bid/Ask | Профілі fidelity і assumptions явні; точний історичний cross-margin/queue reconstruction не обіцяється |
| M-06 Results | Trades/cashflows/equity/drawdown, визначені метрики, comparison, CSV/JSON | Жодного обов'язкового графіка кожної угоди |
| M-07 Journal | Ручні реальні угоди, costs, risk, setup/version, notes/screenshots, історія edits | Автоімпорт брокера та автоматичний matching backtest↔reality пізніше |
| M-08 Reliability | Consistent backup/verified restore, reproducibility, cancellation/restart, security, PO workflow | Немає release claim за самим CI PASS |

Перелік реальних trading instruments першого validation campaign: BTCUSDT Spot/Perpetual та EURUSD; ETH/SOL і решта majors не виключені з продукту. Їх включення у відповідний run потребує окремої data/model qualification. Відсутність даних інструмента видно в UI, а не як нуль trades.

#### Post-MVP

Selective Footprint/Volume Profile, повний каталог FX і backfill 20+ років, cross-margin/multi-collateral/hedge-mode лише після qualification, докладні custom Price Action/absorption/imbalance plugins за R4, broker imports і Backtest vs Reality matching. Модулі додаються малими PR, без skeleton screens наперед.

#### Умови приймання

Усі M-01…08 AC у [roadmap](../05-Roadmap-Backlog/DEVELOPMENT_BACKLOG.md), pinned replay/restore, six-scenario engine qualification, missing-data guards, costs/PnL reconciliation, OOS protocol, Windows measured resource bounds та PO utility. Forex benchmark/rights, engine funding/liquidation qualification та дисковий бюджет — відповідні gates; не блокують instrument/schema роботу на tiny fixtures. Default model fees/zero swap без provenance неприпустимі.
