#### Liqva pivot — development handoff

27.11.2026. Entry: [Documentation Index](README.md), [Status](00-Project/PROJECT_STATUS.md), [Checkpoint](00-Project/CHECKPOINT.md), [Audit](08-Pivot-20261127/AUDIT.md), [Roadmap](05-Roadmap-Backlog/DEVELOPMENT_BACKLOG.md).

#### Scope / baseline

Personal Trading Research Laboratory, historical-only/local Windows/single-user, cryptoBTC/ETH/SOLSpot+USD-M, Forexmajors, Python Event Study/Backtest/versions/history, real Journal. Perpetual має full Long/Short simulation; це більше, ніж OFsignal source. Live/Replay/SessionCompanion/SaaS/no-code/autooptimizer excluded.

Repo `D:/projects/liqva screener/app`; Work research sibling. Code baseline 53d3d49; старт docs delivery HEAD f0192f1 із feat/ui-01-penpot-m1. Remote main dc518aa/PR2 merged; дерева main та стартового HEAD ідентичні. Нова docs-гілка `docs/product-pivot-delivery` зберігає весь inherited pivot diff. Прямий PO delivery prompt авторизує curated staging/commits/push/PR; merge, deployment і product implementation не авторизовані. Product source/tests/locks і original inputs unchanged; documentation ignore exception described below. Не reset/checkout/stash чужі зміни; docsdelivery окремо від featureimplementation, без force.

#### Ready / not ready

Independent Final Audit: readiness PIV-01 PR01 PASS; F-01 docs remediation — focused review PASS, переданий PO. Після documentation delivery потрібен окремий PO launch тільки PIV-01 PR01. Targetschema/SDK/storage design визначені; actual migration/newcode відсутні. PIV-07engine Pending: Nautilus1.231.0 native funding mismatch/2.xdocsdifferent, no productiondependency approval. FXbenchmark/channel/terms, historicalaux/specs, monthly/multiyear capacity і diskbudget OD-01…11 gate відповідні slices, не всі роботи. Entire MVP не оголошувати Ready.

#### Invariants to preserve

Atomic files→oneSQLitepointer/job transaction, sharedimmutablepartitions/pins; no factsloss/otherdatesdeletion, conflictquarantine; one writer/heavyslot untilactual worker exit. ExactDecimal/stringwire, UTCclosed-open, explicitsourceprecision, instrumentfeednamespaces. Unknown/excluded≠zero; Forexquotes≠Cryptoexecutions; funding/margin assumptions explicit; nofuturefeature/fill. Reproduсibility needs bytes+code+environment, не лишеhash.

#### Evidence / continuing

[Input audit](08-Pivot-20261127/baseline-and-input-verification.json), [probes](08-Pivot-20261127/source-probes.json), [PoC](08-Pivot-20261127/backtest-poc.json), [research limitations](08-Pivot-20261127/RESEARCH.md), [change report](08-Pivot-20261127/RECONCILIATION.md), [final consistency](08-Pivot-20261127/final-consistency.json). Primary raw archive benchmark source/package absent — не називати checksumrawindependentlyverified. Oldtestreceipts unchanged, full pipeline не repeated; testsproduct при новихcode changes per strategy.

Наступний concrete implementation task після gates: PIV-01 PR01 (identity/time/schema/migrationdry-run), AC уroadmap. Не весьdatahub/backtester однимPR. NewForexbenchmark/R4materials доповнюють existingcontracts/qualificationcards ізhashes; весьaudit повторно не проводити. Work залишаєтьсяresearch/docs/review, productimplementation уVSCode. No permission implied forpaidcalls/full historydownload/merge/deploy.

Hash inventory містить68 baseline protected paths;67 unchanged, `.gitignore` — єдиний deliberate exception для narrow documentation allowlist. Не трактувати цей config diff як product implementation. Current generated package не залежить від research sibling для build/tests.

Documentation delivery включає всі **24 нові файли**, а не лише inherited tracked diff. Standard index-based hygiene до staging був FAIL; після curated staging обов’язковий actual PASS. Поточні checks/інвентаризація/provenance — у [delivery report](08-Pivot-20261127/RECONCILIATION.md), локальні before snapshots у ignored `app/tmp/docs-product-pivot-delivery-20261127/`. Byte-preserved history ZIP лишається в research companion, не порушує no-ZIP-in-Git rule.
