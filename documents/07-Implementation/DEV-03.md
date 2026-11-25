#### DEV-03 — PASS, 25.11.2026

Branch `feat/dev-03-managed-parser`, parent `36e3bb3`. Code/tests/self-review/local review; SHA через `git log --grep=DEV-03`. Без remote/PR/merge.

Managed catalogue читає лише operator `sources.json` під configured root; app startup використовує optional `LIQVA_INBOX`. Entries мають explicit market/feed/profile/date; opaque source_file_id, SHA256, bytes, schema, qualification spans/method/evidence. Qualification має збігатися з hash/schema/market/feed/date; accepted row поза span лишається unknown. Default inbox не сканує research/import/backups.

Прогон: `.venv/Scripts/python scripts/provision_fixture.py` створює лише `data/inbox` synthetic ZIPs/manifest; `$env:PYTHONPATH='backend'; .venv/Scripts/python -m liqva.catalogue data/inbox` показав 3 opaque sources. Parser прийняв **7 Spot raw / 2 Perp raw / 1 Perp agg**, rejected0/conflict deferred DEV-04. Headerless Spot µs, named Perp header ms та agg first/last semantics перевірені; payload Decimal/ID/time/side canonical, provenance Source+ordinal.

Read-only source handle containment включає Windows final handle path, symlink/reparse/ADS/path traversal rejection. ZIP лише один regular flat CSV, no extraction; encrypted/links/unsupported schema rejected, 2GiB ZIP/20GiB actual expanded/ratio200/64KiB line caps, CRC at EOF. Tests включають unsafe paths, symlink ZIP, bomb, oversized line, corruption, changed hash, qualification mismatch, malformed flags/date/scale.

`$env:PYTHONPATH='backend'; .venv/Scripts/python scripts/qualify_parser.py`: **32 rows кожного existing 17.11 raw source PASS**, original before/after SHA unchanged. `dev-03-real-parser.json`: source hashes, CSV ordinal range, precision, accepted/rejected; real rows/архіви поза staging. Bounded early-stop не є full CRC/coverage qualification або full import.

Знайдено реальний contract mismatch: Spot archive flags False/True. DATA_MODEL/ADR уточнені same issue: exact named spellings лише Spot archive, без arbitrary case coercion; synthetic/Perp lower-only. Після уточнення real bounded parser PASS. Повторного research/архівного імпорту не було.

27 pytest, strict mypy, Ruff та full harness: `dev-03-checks.json`. Межі: catalog metadata не доводить market completeness; real-source coverage не активовано. Dedup/conflicts, immutable storage, admission/cancel/restart — DEV-04, API listing/import — DEV-07.
