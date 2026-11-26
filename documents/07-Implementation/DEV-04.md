#### DEV-04 — Atomic immutable snapshots, 26.11.2026

Branch `feat/dev-04-atomic-storage`, parent `7ab0a97`. Локальна реалізація та self-review; remote/PR/merge не виконувались. Implementation commit: `git log --grep='complete DEV-04'`.

Managed ZIP → bounded CSV staging → disk-backed DuckDB semantic dedup/sort → closed/hash-checked immutable Parquet → SQLite snapshot pointer + succeeded job atomic. Series snapshot успадковує незмінені dates. Min/max ID candidate verification охоплює всі active dates та replacement date. Повторний source hash+qualification — no-op; idempotency key/body reservation зберігається в SQLite. Qualification regression/conflict блокує publication. One process writer lock, executor1, pending4, shared heavy slot, disk/spill admission; cancel interrupts DuckDB, release після фактичного close.

| Стан | Наступний стан / умова |
|---|---|
| queued | running / cancelled / interrupted після restart |
| running | validating / failed / cancelled / interrupted |
| validating | committing / failed / cancelled / interrupted |
| committing | succeeded (pointer + job одна transaction) / failed / interrupted |
| succeeded | terminal, cancel не rollback |
| failed/cancelled/interrupted | terminal, нова спроба потребує нового request key |

#### Перевірки й self-review

`.venv\Scripts\python scripts/check.py` PASS: pip check, Ruff lint/format, strict mypy, **38 pytest**, tsc/Vite build, Vitest, browser foundation smoke. [Commands/stdout](dev-04-checks.json), [committed artifact hashes](dev-04-artifacts.json). 11 storage cases: immutable old reader/revision; corrupt artifact unavailable; idempotency; namespace isolation; conflict across chunks/dates; coverage regression; low spill; batch cancel and slot readiness; real native interruption; queue bound; 100002 input rows→100001 deduped; fault injection before/after rename/transaction; actual subprocess exit before/after SQLite commit.

Self-review: AC, precision casts, no Python day-ID set, explicit Parquet paths, safe provenance/error codes, originals untouched. Windows `fsync` uses writable handle; DuckDB COPY uses named parameters. Admission ignores SQLite transient WAL/SHM disappearing during stat. Manifest representation refinement узгоджено в DATA_MODEL/ADR.

Обмеження: це bounded correctness evidence, не full-day RSS/throughput qualification DEV-17A. Power loss/physical disk failure не симульовано. Orphan revisions і interrupted scratch після hard exit зберігаються; retention/restore — DEV-13. UI/API bars ще не реалізовані. Наступна дія DEV-05.
