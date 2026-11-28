#### Current decisions — Liqva pivot 27.11.2026

Єдиний поточний register. Джерело PO — новий `research/change_concept/prompt.txt` (hash у [input verification](../08-Pivot-20261127/baseline-and-input-verification.json)) і R2. Старі dated authorizations збережено як history; вони не повертають live roadmap. Повні формулювання вимог — [PRD](../03-PRD/PRD.md), scope — [MVP_SCOPE](../03-PRD/MVP_SCOPE.md), технічні рішення — [ADR](../04-Architecture/ADR.md).

| ID | Рішення | Статус |
|---|---|---|
| PO-P01 | Personal local Windows single-user research laboratory | Approved PO |
| PO-P02 | Historical-only, daily sync/catch-up, без Live Trading/Replay/Screener/SaaS | Approved PO |
| PO-P03 | BTCUSDT/ETHUSDT/SOLUSDT Spot і USD-M, Forex majors candidate catalog | Approved PO |
| PO-P04 | Максимальна crypto history, FX10–20+ років за можливості джерела | Approved PO; dataset coverage Pending evidence |
| PO-P05 | Python strategies, Event Study окремо від автоматичного Backtest, manual params | Approved PO |
| PO-P06 | Perpetual full Long/Short position simulation; не лише OF source | Approved PO, overrides older alternatives |
| PO-P07 | Full research/strategy history, reproducibility, results tables/charts, реальний Journal | Approved PO |
| PO-P08 | Docs/audit/research/isolated PoC автономно; продукт не змінювати | Approved current task boundary |
| PO-P09 | [Два backup scopes](2026-11-28_Backup_Policy.md): основний application/research без market bytes; окремий manual initial/incremental normalized-market snapshot на ПК/filesystem destination; exact rerun conditional on inputs | Approved PO28.11.2026; implementation/restore qualification Pending |
| TECH-P01 | Existing monolith/stack/exactness/security reuse | Accepted ADR-P01 |
| TECH-P02 | Instrument/event aware v2; immutable shared artifacts, pins | Accepted ADR-P02 |
| TECH-P03 | ZSTD new profile, bounded sync, no full-copy runs | Accepted ADR-P03; product version benchmark Pending |
| TECH-P04 | Engine adapter ABI; Nautilus experimental, production selection gated | Accepted boundary, engine Pending ADR-P04 |
| TECH-P05 | Causal SDK/fidelity axes/strategy version snapshots | Accepted ADR-P05 |
| TECH-P06 | Trusted code child worker, не sandbox | Accepted ADR-P06 |
| TECH-P07 | Results-first UX, reuse M1 foundation | Accepted ADR-P07 |
| TECH-P08 | Minimal OOS/trials/cost/uncertainty protocol | Accepted ADR-P08 |

Legacy invariants kept: atomic active pointer+job commit; single writer/heavy slot until native worker exit; Decimal exact/string wire; no unknown/excluded=zero; raw/agg/markets separate; BTC source-qualified exclusion retained with **narrower explicit scope**; immutable originals/pins. Вони не означають, що v1 identity вже підтримує ETH/SOL/Forex.

Implementation baseline: code 53d3d49, початковий documentation HEAD f0192f1, PR2 merged confirmed via GitHub. Прямий PO delivery prompt 27.11.2026 авторизує лише окрему docs-гілку/stage/commit/push/PR; merge та product launch не авторизовані. Readiness нового scope — [Status](../00-Project/PROJECT_STATUS.md). Старий READY WITH LIMITATIONS стосувався DEV-01 у попередній концепції, не нового backtester.
