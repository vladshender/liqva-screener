#### Open decisions / pending evidence

#### Qualification follow-up · 29.11.2026

OD-02/03: FX-Q2 channel documentation встановлена, але права/account/cost/inventory unresolved; S3-first — investigation order, FX-Q3 plan після layout inventory; OD-02 PARTIAL, OD-03 OPEN. OD-04/05/06: окремо перевірити settlement mark coverage, versioned funding schedule/exposure та dated tier effective intervals і oracle cases. Немає нового mandatory L2/vendor dependency або network PASS. [Source context](../04-Architecture/DATA_SOURCES.md), [testing](../04-Architecture/TESTING_AND_VALIDATION.md).

27.11.2026. Не всі open items потребують PO рішення. Технічні qualification виконує агент; PO потрібен для бюджету/платного каналу або власних торгових правил. Незалежні milestones продовжуються.

| ID | Питання / evidence | Owner / що закриває | Що блокує |
|---|---|---|---|
| OD-01 | Data root/free reserve, первинний bounded backfill, retention/off-device backup; D≈207.9 GB free | PO storage budget/destination; агент measured admission + restore evidence | Full-history download / durable research release; не tiny schema tests |
| OD-02 | PARTIAL: Forex benchmark отримано;56daily/1344hourly records звірені, але53partialdays/583errors/96crossedquotes. Format/raw verification, acquisition reliability і actual per-pair10–20y coverage OPEN | [FX qualification checkpoints](../08-Pivot-20261127/FOREX_BENCHMARK_INTEGRATION.md); complete samples і bounded permitted-channel diagnostic, product-runtime sizing; report-declared raw-file hashes не видані за незалежний byte proof | Full FX backfill/sync та scale/coverage claims; не PIV-01/API/synthetic decoder/SDK work |
| OD-03 | Dukascopy allowed automation channel, website/S3 terms, AWS costs | Source rights/channel confirmation; PO лише якщо paid/budget | Online bulk/daily FX sync; не lawful local samples |
| OD-04 | Funding/mark/index full coverage, empty early mark, rate interval history | Агент bounded content inventory + source cards, explicit gaps | Strict Perp runs відповідних періодів |
| OD-05 | Historical ticks/lots/fees/MMR brackets і liquidation model accuracy | Агент evidence/spec profiles; assumed scenario clearly labeled | Historical-verified margin/fees profile; не assumptions-based exploratory after model tests |
| OD-06 | Production engine version / extension | PIV-07 six-scenario + margin/funding/streaming qualification; latest2 vs installed1 mismatch | PIV-08…10 engine integration; не PIV-01…05 |
| OD-07 | Multi-year/monthly import/query RSS/temp/time, schema scales/codecs | Агент PIV-02/12 on actual runtime, cold/warm, representative months | Full-scale budget/performance sign-off |
| OD-08 | R4 swing/BOS/SMS/sweep/OTE/absorption definitions та перша стратегія | PO methodology inputs + агент parameterized formalization | Конкретний strategy plugin / utility; не neutral SDK |
| OD-09 | Account currency, fee tier, slippage/margin, FX overnight policy першого реального study | Registered execution profile; PO обирає research scenario | Повноцінне інтерпретування результатів конкретної стратегії |
| OD-10 | E2E capacity_busy after reload: race expectation vs real slot lifecycle | Агент targeted harness trace/quiescence; без довільних sleep/retry | Test reliability борг; не підстава переписувати locks |
| OD-11 | Files/manifest cache scalability, старі source originals доступність, correction authorization | PIV-03 pin/restore/integrity tests, source recovery policy | Full historical reproducibility claim |
| OD-12 | CLOSED: Independent Final Audit — readiness PIV-01 PR01 PASS; F-01 docs-only focused review PASS переданий PO | Provenance/hashes у [delivery report](../08-Pivot-20261127/RECONCILIATION.md); engine/MVP NOT QUALIFIED | Audit gate закритий; documentation delivery та новий direct PO launch PIV-01 PR01 лишаються окремими кроками |

Explicit unknowns не заповнюються нулями чи invented dates/prices. Нові результати додаються як нові qualification records із hashes/observed_at, змінюють лише відповідні gate/status/contract; весь pivot audit повторювати не потрібно. Paid/full-history downloads, actual trader credentials, автоматичне видалення originals не погоджені. Final Audit завершено незалежно від downstream gates OD-01…11; вони не знижують readiness нейтрального PIV-01 PR01, але зберігають свої обмеження.
