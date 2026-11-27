#### Liqva pivot — development handoff

27.11.2026. Entry: [Documentation Index](README.md), [Status](00-Project/PROJECT_STATUS.md), [Checkpoint](00-Project/CHECKPOINT.md), [Audit](08-Pivot-20261127/AUDIT.md), [Roadmap](05-Roadmap-Backlog/DEVELOPMENT_BACKLOG.md).

#### PIV-02 PR03 — поточне продовження

Direct PO launch PR03 дозволяє implementation/tests/branch/commits/push/PR, без merge/deploy/backfill/PR04. Verified actual origin/main `c2bb1f8b44199889d46034c29bcf2e7f12aafb82` містить merge PR5; independent PR02 PASS на `67e995fe842897cdc627c36814699addc2c26617` прочитано. PIV-01 accepted лише як types/mapping/API compatibility, без multi-symbol ingestion/persistent research pins/restore.

Branch `feat/piv-02-pr03-crypto-ingest`; streaming offline daily/monthly aggTrades parser для6identities, exact v2 ZSTD daily artifacts, narrow SQLite publication metadata у новому root та CLI ingest/verify. HTTP reader лишається legacy-only; v1 originals/schema/IDs/pointers та dependencies unchanged. [PR03 implementation receipt](07-Implementation/piv-02-pr03/README.md) — актуальні profiles/commands/evidence/limits. Next gate: independent code review PR03. PIV-02 лишається In Progress; PR04 planner/headless scheduler потребує окремого launch. Старі записи нижче — historical gates.

#### PIV-01 PR01 delivery — 27.11.2026

Current continuation: PR01 independent review PASS на87b53ff, PR4 merged d275776; direct PO launch PR02 виконано на branch `feat/piv-01-pr02-api-client`. Additive `/api/v2` compatibility реально використовується Data/Lab; [PR02 receipt](07-Implementation/piv-01-pr02/README.md). Inherited FX delta — окремий b23b760 commit із byte-preserved before evidence. Наступний gate — independent code review PR02; без merge/deploy/PIV-02. Попередні paragraphs нижче — історія PR01 scope, не поточна черга. Весь PIV-01 Completed не заявлено.

Documentation PR3 merged (`7a9680d75226119dc1a944dc9cd5f0e7335c4903`), окремий direct PO launch PR01 отримано. Поточна feature-гілка `feat/piv-01-pr01-identity-mapping` від актуального origin/main. Additive v2 types і bounded read-only mapping/dry-run реалізовані; [receipt/CLI/limits](07-Implementation/piv-01-pr01/README.md). V1 code/data/DTO/routes/UI та dependency stack unchanged; повний PIV-01 не закрито, PR02 не запускається автоматично. Next gate — independent code review PR01, без merge/deploy/next milestones. Розділи нижче зберігають pivot/delivery baseline свого етапу.

#### Scope / baseline

Personal Trading Research Laboratory, historical-only/local Windows/single-user, cryptoBTC/ETH/SOLSpot+USD-M, Forexmajors, Python Event Study/Backtest/versions/history, real Journal. Perpetual має full Long/Short simulation; це більше, ніж OFsignal source. Live/Replay/SessionCompanion/SaaS/no-code/autooptimizer excluded.

Repo `D:/projects/liqva screener/app`; Work research sibling. Code baseline 53d3d49; старт docs delivery HEAD f0192f1 із feat/ui-01-penpot-m1. Remote main dc518aa/PR2 merged; дерева main та стартового HEAD ідентичні. Нова docs-гілка `docs/product-pivot-delivery` зберігає весь inherited pivot diff. Прямий PO delivery prompt авторизує curated staging/commits/push/PR; merge, deployment і product implementation не авторизовані. Product source/tests/locks і original inputs unchanged; documentation ignore exception described below. Не reset/checkout/stash чужі зміни; docsdelivery окремо від featureimplementation, без force.

#### Ready / not ready

Independent Final Audit: readiness PIV-01 PR01 PASS; F-01 docs remediation — focused review PASS, переданий PO. Documentation delivery merged; direct PO launch PR01 отримано, additive types/read-only mapping candidate реалізовано. SDK/storage design лишається target; v2 store activation та user-data migration відсутні. PIV-07engine Pending: Nautilus1.231.0 native funding mismatch/2.xdocsdifferent, no productiondependency approval. FXbenchmark/channel/terms, historicalaux/specs, monthly/multiyear capacity і diskbudget OD-01…11 gate відповідні slices, не всі роботи. Entire MVP не оголошувати Ready.

#### Invariants to preserve

Atomic files→oneSQLitepointer/job transaction, sharedimmutablepartitions/pins; no factsloss/otherdatesdeletion, conflictquarantine; one writer/heavyslot untilactual worker exit. ExactDecimal/stringwire, UTCclosed-open, explicitsourceprecision, instrumentfeednamespaces. Unknown/excluded≠zero; Forexquotes≠Cryptoexecutions; funding/margin assumptions explicit; nofuturefeature/fill. Reproduсibility needs bytes+code+environment, не лишеhash.

#### Evidence / continuing

[Input audit](08-Pivot-20261127/baseline-and-input-verification.json), [probes](08-Pivot-20261127/source-probes.json), [PoC](08-Pivot-20261127/backtest-poc.json), [research limitations](08-Pivot-20261127/RESEARCH.md), [change report](08-Pivot-20261127/RECONCILIATION.md), [final consistency](08-Pivot-20261127/final-consistency.json). Primary raw archive benchmark source/package absent — не називати checksumrawindependentlyverified. Oldtestreceipts unchanged, full pipeline не repeated; testsproduct при новихcode changes per strategy.

Наступний concrete implementation task після gates: PIV-01 PR01 (identity/time/schema/migrationdry-run), AC уroadmap. Не весьdatahub/backtester однимPR. NewForexbenchmark/R4materials доповнюють existingcontracts/qualificationcards ізhashes; весьaudit повторно не проводити. Work залишаєтьсяresearch/docs/review, productimplementation уVSCode. No permission implied forpaidcalls/full historydownload/merge/deploy.

Hash inventory містить68 baseline protected paths;67 unchanged, `.gitignore` — єдиний deliberate exception для narrow documentation allowlist. Не трактувати цей config diff як product implementation. Current generated package не залежить від research sibling для build/tests.

Documentation delivery включає всі **24 нові файли**, а не лише inherited tracked diff. Standard index-based hygiene до staging був FAIL; після curated staging обов’язковий actual PASS. Поточні checks/інвентаризація/provenance — у [delivery report](08-Pivot-20261127/RECONCILIATION.md), локальні before snapshots у ignored `app/tmp/docs-product-pivot-delivery-20261127/`. Byte-preserved history ZIP лишається в research companion, не порушує no-ZIP-in-Git rule.
