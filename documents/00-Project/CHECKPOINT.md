#### Контрольна точка — незалежний аудит, 25.11.2026

**READY WITH LIMITATIONS для початку DEV-01.** Audit → evidence → remediation → re-validation виконано в Work. [Аудит](FINAL_PRE_DEVELOPMENT_AUDIT.md), [receipt](FINAL_PRE_DEVELOPMENT_AUDIT_ARTIFACTS.json), [чинна черга](TASK_QUEUE.md), [handoff](../DEVELOPMENT_HANDOFF.md).

Перший крок у VS Code — [CODEX_START_PROMPT](../CODEX_START_PROMPT.md). Branch/commit відсутні; Work не ініціалізував git. Почати DEV-01: curated Git, Windows Python3.13 x64/Node24 LTS, pinned dependencies, exact DuckDB Parquet DECIMAL й int64 roundtrip, minimal health/UI build і licence notices. Локальний pypi.org DNS failure залишає roundtrip open до фактичного bootstrap. Невдача блокує залежні issues, дозволений compatible fallback через ADR amendment.

Package fixes: qualified coverage, cross-date disk-backed dedup, shared heavy slot, consistent SQLite job/pointer commit, exact data/API/causality, pair-specific masks, bounded HTML price table й gated optional Canvas, незалежні A/B tasks 17–19. Рішення PO щодо маски та local/no paid/future $20 збережено.

Наступний slice після DEV-01 PASS: DEV-02→03→04→05→07→08. A release gates і B-S rights/perf/evidence відкриті. Немає продуктового коду/мережевого capture/фонових задач у Work.
