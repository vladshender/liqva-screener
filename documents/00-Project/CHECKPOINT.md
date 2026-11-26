#### ?????????? ????? ? DEV-05 PASS local, 26.11.2026

`feat/dev-05-exact-bars`, parent DEV-04 `bef01eb`; SHA: `git log --grep="complete DEV-05"`. [Receipt](../07-Implementation/DEV-05.md), [42 pytest ? full checks](../07-Implementation/dev-05-checks.json), [exact fields](../07-Implementation/dev-05-bars.json). Immutable 1m/5m/15m exact bars, qualification/Perp exclusion, segmented CVD ? pinned prefix/pagination PASS. Self-review ????????, remote/PR/merge ????????. Full-day reference/performance, restore ?? release gates ????????. ???????? ??? DEV-07 ? DEV-08, ????? STOP ??? ??????????? Technical Review.

#### ?????????? ????? ? DEV-04 PASS local, 26.11.2026

`feat/dev-04-atomic-storage`, parent `7ab0a97`; implementation SHA: `git log --grep="complete DEV-04"`. [Receipt](../07-Implementation/DEV-04.md), [checks](../07-Implementation/dev-04-checks.json), [artifact hashes](../07-Implementation/dev-04-artifacts.json). Atomic immutable snapshot/job, bounded dedup, cross-date conflicts, disk/cancel/restart PASS. 38 pytest + Ruff/mypy + frontend build/Vitest/browser smoke PASS. ????????? self-review; remote/PR/merge ????????. Originals/documents/imports/backups/.codex ?? ??????????????. ?????????: full-day performance, retention/restore ? release gates ????????. ???????? ?????? DEV-05 ? DEV-07 ? DEV-08; ????? DEV-08 ??????? ??? ??????????? Technical Review.

#### Контрольна точка — Repository Structure & Git Hygiene Review

`chore/repository-hygiene`, parent DEV-03 `b2492d2`. [Review](../07-Implementation/REPOSITORY_STRUCTURE_AND_GIT_HYGIENE.md), [Git audit](../07-Implementation/repository-hygiene.json), [structure regression](../07-Implementation/repository-structure-checks.json). Package/test layout узгоджено, paths/manifests/locks перевірені, primary research/runtime/secrets поза index/history. Два зайві DEV-01 installer logs прибрані з index зі збереженням локальних файлів і історії. DEV-01–03 не перевиконувались. Наступна ready — DEV-04; продуктових змін DEV-04 ще немає. Review commit: `07aab41` (07aab41b2d5f1e8adeae13dfa15b21d146170681); checkpoint фіксація окремим commit. Git hygiene PASS: 16 ignore probes, 40 portable links, manifests/locks, index/history.

#### Попередня контрольна точка — DEV-03 PASS, 25.11.2026

`feat/dev-03-managed-parser`, parent `36e3bb3`; [receipt](../07-Implementation/DEV-03.md). Catalogue і bounded parser, qualification spans, safety guards; real32×2 parser без import. Spot archive boolean mismatch узгоджено DATA_MODEL/ADR. Наступна ready DEV-04. SHA через `git log --grep=DEV-03`.

#### Попередня контрольна точка — DEV-02

DEV-02: `feat/dev-02-canonical-golden`, parent `e4f730d`, [receipt](../07-Implementation/DEV-02.md). Canonical exact types і hashed independent fixtures; 18 pytest PASS, strict mypy PASS. Наступна ready DEV-03. Implementation SHA через `git log --grep=DEV-02`. Gates M1/API/release ще відкриті.

#### Попередня контрольна точка — DEV-01

DEV-01 завершено локально на `feat/dev-01-foundation`; curated base `c891f47`, implementation commit у `git log --grep=DEV-01`. [Виміряний receipt](../07-Implementation/DEV-01.md), [fresh checks](../07-Implementation/dev-01-fresh-checks.json), [versions](../07-Implementation/versions.json). Exact DuckDB roundtrip PASS; Python 3.13 x64/Node24, locks/notices, health/build/browser smoke PASS. Remote/PR/merge відсутні. Наступна ready — DEV-02; прямий PO запит авторизує послідовний M1 slice після gates. Попередній audit нижче — історія.

#### Попередня контрольна точка — незалежний аудит

**READY WITH LIMITATIONS для початку DEV-01.** Audit → evidence → remediation → re-validation виконано в Work. Аудит (локальне джерело поза Git: `FINAL_PRE_DEVELOPMENT_AUDIT.md`), receipt (локальне джерело поза Git: `FINAL_PRE_DEVELOPMENT_AUDIT_ARTIFACTS.json`), [чинна черга](TASK_QUEUE.md), [handoff](../DEVELOPMENT_HANDOFF.md).

Перший крок у VS Code — [CODEX_START_PROMPT](../CODEX_START_PROMPT.md). Branch/commit відсутні; Work не ініціалізував git. Почати DEV-01: curated Git, Windows Python3.13 x64/Node24 LTS, pinned dependencies, exact DuckDB Parquet DECIMAL й int64 roundtrip, minimal health/UI build і licence notices. Локальний pypi.org DNS failure залишає roundtrip open до фактичного bootstrap. Невдача блокує залежні issues, дозволений compatible fallback через ADR amendment.

Package fixes: qualified coverage, cross-date disk-backed dedup, shared heavy slot, consistent SQLite job/pointer commit, exact data/API/causality, pair-specific masks, bounded HTML price table й gated optional Canvas, незалежні A/B tasks 17–19. Рішення PO щодо маски та local/no paid/future $20 збережено.

Наступний slice після DEV-01 PASS: DEV-02→03→04→05→07→08. A release gates і B-S rights/perf/evidence відкриті. Немає продуктового коду/мережевого capture/фонових задач у Work.
