#### Чинні рішення — 25.11.2026

26.11.2026 · Цей індекс — поточний у app. DEV-01/02/03/04/05/07/08 PASS local; dated readiness записи нижче збережені як provenance, не поточна черга. [Workspace separation authorization](2026-11-26_Workspace_Separation_Authorization.md), [Project Status](../00-Project/PROJECT_STATUS.md), [migration report](../REPOSITORY_MIGRATION_REPORT.md). Frozen copy у research не оновлюється як чинний register.

Це current index; не змінює історичний register. PO source: [Technical authorization](2026-11-25_Technical_Design_Authorization.md), historical constraints: [Working Decisions](2026-11-25_Working_Decisions_Addendum.md).

| ID | Рішення | Статус / джерело |
|---|---|---|
| PO-TD-01…07 | Напрям, defaults, sources для дизайну, local/no paid/$20 future cap, делегований TD, Work без product code | Approved, authorization |
| D-DATA-01 | Ринки/raw/agg isolated; accepted mask 16.11; CVD segments | Approved constraint |
| D-STACK-01 | Python FastAPI, React TS Vite, Lightweight Charts; SQLite metadata+Parquet trades+DuckDB queries | Decided under delegated authority, ADR |
| D-SCOPE-01 | A01–A08 перший release; B-S live окремий milestone; multi-bar footprint/VP enhancements | Decided delegated detail, MVP_SCOPE |
| D-PREC-01 | µs int64 canonical; Decimal checked scale/context100; JSON strings IDs/time_us/numerics | Decided, DATA_MODEL |
| D-OPS-01 | Single writer, immutable revision+atomic manifest, loopback security, consistent restore | Decided, SYSTEM_ARCHITECTURE / operations |
| D-LIVE-01 | Real lifecycle/right gates потрібні перед B-S release | Researching / not validated |
| D-UTILITY-01 | E-Utility реальним користувачем після usable slice | Researching / not executed |
| D-LICENSE-01 | Non-production archive research межа; product live/distribution rights не встановлені | Researching release gate, economics/rights |
| D-DEV-01 | Work документація/PoC; запуск implementation окремо у VS Code direct prompt | Approved boundary |

#### Чинні уточнення за незалежним аудитом

| ID | Рішення | Статус / джерело |
|---|---|---|
| D-AUDIT-01 | Початок DEV-01 можливий; exact Windows wheel/roundtrip є named dependency gate | READY WITH LIMITATIONS, [аудит](../../../research/documents/00-Project/FINAL_PRE_DEVELOPMENT_AUDIT.md) |
| D-AUDIT-02 | DuckDB writer+reader, scoped SQLite control, disk-backed dedup, shared heavy slot, same-transaction pointer/job | Decided, [ADR](../04-Architecture/ADR.md) |
| D-AUDIT-03 | Qualified coverage по source hash; standalone/paired CVD/E1, distinct archive/live profiles, event-time vs observed | Decided, [Data Model](../04-Architecture/DATA_MODEL.md) |
| D-AUDIT-04 | Semantic HTML A05, gated optional chart Footprint/VP, exact DTO tooltip | Decided, [UX](../03-PRD/UX_UI_DESIGN.md) |
| D-AUDIT-05 | DEV-17A/18A/19A та DEV-17B/18B/19B мають окремі результати. Native B capture/release rights перевіряються по mode/channel/host | Decided; validation/rights OPEN, [Backlog](../05-Roadmap-Backlog/DEVELOPMENT_BACKLOG.md) |
| D-AUDIT-06 | Curated local Git bootstrap, no data staging, strict containment/session | Decided, [Operations](../04-Architecture/DEPLOYMENT_AND_OPERATIONS.md) |

Decided означає прийняте делеговане технічне рішення, не експериментально Validated і не створену функцію. Після bootstrap й implementation додаються evidence/status, без ретроспективного переписування PO record.
