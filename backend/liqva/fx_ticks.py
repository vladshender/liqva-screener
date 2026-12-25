"""MT5 quote storage and historical comparison with pinned variant A Bid bars."""

from collections.abc import Callable, Iterable, Iterator
from contextlib import ExitStack, closing, contextmanager, nullcontext
from dataclasses import asdict, dataclass
from decimal import Decimal
from itertools import chain
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
from struct import Struct
from typing import Literal
from uuid import NAMESPACE_URL, uuid5

from liqva import fx_m1
from liqva.crypto_ingest import safe_directory
from liqva.domain.v2 import TimeRange, digest
from liqva.fx_calendar import TZ_PROVENANCE
from liqva.fx_ticks_csv import FORMAT, MAX_FILE, Tick, decode
from liqva.ingest import contained_open
from liqva.ownership import owner
from liqva.sdk_fx_bars import Basis, FXBarRequest, fx_quote_slots
from liqva.storage import canonical

STORE = "fx-ticks-store-v1"
DATABASE = "fx-ticks.sqlite3"
FAMILY = "fx-ticks-bid-v1"
MINUTE = fx_m1.MINUTE_US
REVISION_PREFIX = "fx_tick_revision_"
FIELDS = "stamp, ordinal, bid, ask, flags"
BATCH = 4096
# Lets a reader outlast the instant another connection takes or drops a file lock.
READ_WAIT_SECONDS = 1.0
ROW = Struct(">qqqqB")
DDL = (
    "CREATE TABLE IF NOT EXISTS meta(format TEXT PRIMARY KEY) STRICT",
    "CREATE TABLE IF NOT EXISTS series(id TEXT PRIMARY KEY, profile TEXT NOT NULL) STRICT",
    """CREATE TABLE IF NOT EXISTS revisions(
        seq INTEGER PRIMARY KEY, id TEXT NOT NULL UNIQUE,
        series_id TEXT NOT NULL REFERENCES series(id),
        source_sha TEXT NOT NULL, first_us INTEGER NOT NULL, last_us INTEGER NOT NULL,
        manifest TEXT NOT NULL, UNIQUE(series_id, source_sha), UNIQUE(series_id, seq)
    ) STRICT""",
    """CREATE TABLE IF NOT EXISTS ticks(
        series_id TEXT NOT NULL, stamp INTEGER NOT NULL, ordinal INTEGER NOT NULL,
        bid INTEGER NOT NULL CHECK(bid > 0), ask INTEGER NOT NULL CHECK(ask > 0),
        flags INTEGER NOT NULL CHECK(flags IN (2,4,6)), seq INTEGER NOT NULL,
        PRIMARY KEY(series_id, stamp, ordinal),
        FOREIGN KEY(series_id, seq) REFERENCES revisions(series_id, seq)
            DEFERRABLE INITIALLY DEFERRED
    ) WITHOUT ROWID, STRICT""",
    "CREATE INDEX IF NOT EXISTS ticks_revision ON ticks(seq)",
    """CREATE TABLE IF NOT EXISTS active(
        series_id TEXT PRIMARY KEY, seq INTEGER NOT NULL,
        FOREIGN KEY(series_id, seq) REFERENCES revisions(series_id, seq)
    ) STRICT""",
    *(
        f"CREATE TRIGGER IF NOT EXISTS {table}_{event} BEFORE {event} ON {table} "
        "BEGIN SELECT RAISE(ABORT, 'fx_ticks_immutable'); END"
        for table in ("meta", "series", "revisions", "ticks")
        for event in ("UPDATE", "DELETE")
    ),
)
MINUTE_FIELDS = "minute,open,high,low,close,changes,spread"
MINUTE_ROW = Struct(">7q")
MINUTE_DDL = (
    """CREATE TABLE minute_bars(
        seq INTEGER NOT NULL REFERENCES revisions(seq), minute INTEGER NOT NULL,
        open INTEGER NOT NULL, high INTEGER NOT NULL, low INTEGER NOT NULL,
        close INTEGER NOT NULL, changes INTEGER NOT NULL, spread INTEGER NOT NULL,
        PRIMARY KEY(seq,minute)
    ) WITHOUT ROWID, STRICT""",
    """CREATE TABLE minute_sets(seq INTEGER PRIMARY KEY REFERENCES revisions(seq),
        closed_stamp INTEGER, sha TEXT NOT NULL) STRICT""",
    "CREATE TABLE minute_pending(seq INTEGER PRIMARY KEY REFERENCES revisions(seq)) STRICT",
    *(
        f"CREATE TRIGGER {table}_{event} BEFORE {event} ON {table} "
        "BEGIN SELECT RAISE(ABORT, 'fx_ticks_immutable'); END"
        for table in ("minute_bars", "minute_sets")
        for event in ("UPDATE", "DELETE")
    ),
)

SELECT_TICKS = f"SELECT {FIELDS} FROM ticks WHERE series_id=? AND stamp BETWEEN ? AND ?"


def _profile_payload(profile: fx_m1.Profile) -> dict[str, object]:
    return {
        "instrument": profile.instrument.payload(),
        "event_kind": "quote",
        "format": FORMAT,
        "server": profile.server,
        "server_profile": asdict(profile.source),
        "timebase": TZ_PROVENANCE,
        "digits": profile.digits,
        "precision": "ms",
        "spread_policy": "retain_mark_nonpositive",
    }


def _series_id(profile: fx_m1.Profile) -> str:
    return digest("fx_tick_series", _profile_payload(profile))


def _file_info(path: Path, *, transient: bool = False) -> os.stat_result:
    info = path.lstat()
    if transient and stat.S_ISREG(info.st_mode) and info.st_nlink == 0:
        # SQLite in another connection removed the file between lookup and stat.
        raise FileNotFoundError(path)
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or getattr(info, "st_file_attributes", 0) & 0x400
    ):
        raise ValueError("fx_ticks_file_or_link")
    return info


def _fingerprint(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
        info.st_nlink,
    )


def _root(path: Path, database: str = DATABASE) -> Path:
    root = safe_directory(path)
    for name in (
        "writer.lock",
        DATABASE,
        f"{DATABASE}-wal",
        f"{DATABASE}-shm",
        f"{DATABASE}-journal",
    ):
        try:
            _file_info(root / name, transient=name.startswith(f"{DATABASE}-"))
        except FileNotFoundError:
            pass
    return root


@contextmanager
def _database(root: Path, *, write: bool = False) -> Iterator[sqlite3.Connection]:
    """One transaction: readers share SQLite's file lock, a writer excludes everyone."""
    if not write and not (root / DATABASE).is_file():
        raise ValueError("fx_ticks_store_missing")
    with owner(root) if write else nullcontext():
        path = _root(root) / DATABASE
        # A reader never changes facts, but after a killed import SQLite has to roll the
        # leftover journal back before the previous revision can be read, so not mode=ro.
        uri = f"{path.as_uri()}?mode={'rwc' if write else 'rw'}"
        wait = 0 if write else READ_WAIT_SECONDS
        with closing(sqlite3.connect(uri, uri=True, isolation_level=None, timeout=wait)) as db:
            try:
                db.execute("PRAGMA foreign_keys=ON")
                if write:
                    db.execute("PRAGMA synchronous=FULL")
                    db.execute("PRAGMA temp_store=FILE")
                    db.execute("BEGIN EXCLUSIVE")
                else:
                    db.execute("PRAGMA query_only=ON")
                    db.execute("BEGIN")
                    # BEGIN alone takes no lock; the first read does and keeps it.
                    db.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
            except sqlite3.OperationalError as exc:
                if exc.sqlite_errorcode & 0xFF != sqlite3.SQLITE_BUSY:
                    raise
                raise ValueError(
                    "fx_ticks_store_being_read" if write else "fx_ticks_import_running"
                ) from None
            yield db


@dataclass(frozen=True)
class FactSummary:
    rows: int
    first_us: str
    last_us: str
    nonpositive_spread_rows: int
    facts_sha256: str


def _summarize(ticks: Iterable[Tick]) -> FactSummary:
    sha = hashlib.sha256()
    rows = nonpositive = 0
    first = last = -1
    for tick in ticks:
        if not rows:
            first = tick.time_us
        rows += 1
        last = tick.time_us
        nonpositive += tick.nonpositive_spread
        sha.update(ROW.pack(*tick))
    return FactSummary(rows, str(first), str(last), nonpositive, sha.hexdigest())


def _stage(
    db: sqlite3.Connection, file: Path, profile: fx_m1.Profile
) -> tuple[str, int, FactSummary]:
    db.execute(
        "CREATE TEMP TABLE incoming(stamp INTEGER, ordinal INTEGER, bid INTEGER, ask INTEGER, "
        "flags INTEGER, PRIMARY KEY(stamp, ordinal)) WITHOUT ROWID"
    )
    parent = safe_directory(file.parent)
    before = _file_info(parent / file.name)
    if before.st_size > MAX_FILE:
        raise ValueError("mt5_ticks_limit")
    raw_sha = hashlib.sha256()
    batch: list[Tick] = []

    def incoming() -> Iterator[Tick]:
        with contained_open(parent, file.name) as handle:
            opened = os.fstat(handle.fileno())
            if not os.path.samestat(before, opened) or opened.st_nlink != 1:
                raise ValueError("fx_ticks_source_changed")
            for tick in decode(handle, profile, on_bytes=raw_sha.update):
                batch.append(tick)
                if len(batch) == BATCH:
                    db.executemany("INSERT INTO incoming VALUES(?,?,?,?,?)", batch)
                    batch.clear()
                yield tick
            final = os.fstat(handle.fileno())
            if (
                _fingerprint(opened) != _fingerprint(final)
                or handle.tell() != before.st_size
                or _fingerprint(before) != _fingerprint(_file_info(parent / file.name))
            ):
                raise ValueError("fx_ticks_source_changed")

    # The temporary table cannot become visible to a store reader. All rows, including
    # the final batch, must parse before the permanent store is updated.
    facts = _summarize(incoming())
    db.executemany("INSERT INTO incoming VALUES(?,?,?,?,?)", batch)
    return raw_sha.hexdigest(), before.st_size, facts


def _check_overlap(db: sqlite3.Connection, series: str, start: int, end: int) -> None:
    spans = db.execute(
        "SELECT first_us,last_us FROM revisions "
        "WHERE series_id=? AND last_us>=? AND first_us<=? ORDER BY first_us",
        (series, start, end),
    )
    incoming = f"SELECT {FIELDS} FROM incoming WHERE stamp BETWEEN ? AND ?"
    # Compare complete sequences (including duplicate ordinal and flags) in both
    # directions. A new tick inside an already observed span is also a conflict.
    stop = start
    for first, last in spans:
        lo, hi = max(stop, first), min(end, last)
        if lo <= hi:
            if (
                db.execute(
                    f"{incoming} EXCEPT {SELECT_TICKS} LIMIT 1", (lo, hi, series, lo, hi)
                ).fetchone()
                or db.execute(
                    f"{SELECT_TICKS} EXCEPT {incoming} LIMIT 1", (series, lo, hi, lo, hi)
                ).fetchone()
            ):
                raise ValueError("fx_ticks_overlap_conflict")
            stop = hi + 1


def _closed_stamp(
    profile: fx_m1.Profile, bounds: TimeRange, first_quote: Callable[[int, int], int | None]
) -> int | None:
    """Check only the closed spans; the callback reads the first quote in a half-open range."""
    cursor = bounds.start_us
    for session in fx_m1.sessions(profile, bounds):
        if (
            cursor < session.start_us
            and (stamp := first_quote(cursor, session.start_us)) is not None
        ):
            return stamp
        cursor = session.end_us
    if cursor < bounds.end_us and (stamp := first_quote(cursor, bounds.end_us)) is not None:
        return stamp
    return None


def _check_sessions(
    profile: fx_m1.Profile, bounds: TimeRange, first_quote: Callable[[int, int], int | None]
) -> None:
    if (stamp := _closed_stamp(profile, bounds, first_quote)) is not None:
        raise ValueError(f"fx_m1_quotes_in_closed_session:{stamp}")


def _first_stamp(db: sqlite3.Connection, query: str, params: tuple[object, ...]) -> int | None:
    row = db.execute(query, params).fetchone()
    return int(row[0]) if row else None


def _facts(
    db: sqlite3.Connection, series: str, seq: int, bounds: TimeRange
) -> Iterator[tuple[int, int, int, bool]]:
    for stamp, bid, ask in db.execute(
        "SELECT stamp,bid,ask FROM ticks WHERE series_id=? AND stamp>=? AND stamp<? "
        "AND seq<=? ORDER BY stamp,ordinal",
        (series, bounds.start_us, bounds.end_us, seq),
    ):
        yield stamp, bid, ask, True


def _tick_minutes(
    db: sqlite3.Connection,
    series: str,
    seq: int,
    spans: list[TimeRange],
    interval: TimeRange,
    check: Callable[[], None],
) -> Iterator[fx_m1.M1Bar]:
    for span in spans:
        start = max(interval.start_us, (span.start_us + MINUTE - 1) // MINUTE * MINUTE)
        end = min(interval.end_us, span.end_us // MINUTE * MINUTE)
        if start >= end:
            continue
        bounds = TimeRange(start, end)
        # A predecessor in the same observed span keeps Bid-change counts stable
        # when the requested start moves. There is no carry across unloaded spans.
        prior = db.execute(
            "SELECT bid FROM ticks WHERE series_id=? AND stamp>=? AND stamp<? AND seq<=? "
            "ORDER BY stamp DESC,ordinal DESC LIMIT 1",
            (series, span.start_us, start, seq),
        ).fetchone()
        request = FXBarRequest(bounds, 60, "bid", end)
        for minute, _, slot in fx_quote_slots(
            _facts(db, series, seq, bounds),
            bounds,
            request,
            check=check,
            spread=True,
            previous_bid=prior[0] if prior else None,
        ):
            if slot.first is not None:
                assert slot.min_spread is not None
                yield fx_m1.M1Bar(
                    minute,
                    slot.first,
                    slot.high,
                    slot.low,
                    slot.last,
                    slot.bid_changes,
                    slot.min_spread,
                )


def _minute_tables(db: sqlite3.Connection) -> bool:
    tables = {
        name
        for (name,) in db.execute(
            "SELECT name FROM sqlite_master WHERE type='table' "
            "AND name IN ('minute_bars','minute_sets','minute_pending')"
        )
    }
    if tables and len(tables) != 3:
        raise ValueError("fx_ticks_minute_schema")
    return bool(tables)


def _install_minutes(db: sqlite3.Connection) -> None:
    if not _minute_tables(db):
        for statement in MINUTE_DDL:
            db.execute(statement)
        db.execute("INSERT INTO minute_pending SELECT seq FROM revisions")


def _minute_digest(revision: str, closed: int | None, rows: Iterable[tuple[int, ...]]) -> str:
    sha = hashlib.sha256(b"fx-tick-minutes-v1\0" + revision.encode("ascii"))
    sha.update(Struct(">q").pack(-1 if closed is None else closed))
    for row in rows:
        sha.update(MINUTE_ROW.pack(*row))
    return sha.hexdigest()


def _stored_minutes(db: sqlite3.Connection, seq: int) -> sqlite3.Cursor:
    return db.execute(
        f"SELECT {MINUTE_FIELDS} FROM minute_bars WHERE seq=? ORDER BY minute", (seq,)
    )


def _minute_set(
    db: sqlite3.Connection, seq: int, *, rebuild: bool = False
) -> tuple[int | None, str] | None:
    if not _minute_tables(db):
        return None
    seal = db.execute("SELECT closed_stamp,sha FROM minute_sets WHERE seq=?", (seq,)).fetchone()
    pending = db.execute("SELECT 1 FROM minute_pending WHERE seq=?", (seq,)).fetchone()
    if seal is not None:
        if pending:
            raise ValueError("fx_ticks_minute_set_missing")
        return seal[0], seal[1]
    # An older version can import a revision without minutes or a pending mark. Only
    # backfill, which has verified the ticks, may treat that revision as not built yet.
    if (
        not (pending or rebuild)
        or db.execute("SELECT 1 FROM minute_bars WHERE seq=? LIMIT 1", (seq,)).fetchone()
    ):
        raise ValueError("fx_ticks_minute_set_missing")
    return None


def _derive_minutes(
    db: sqlite3.Connection,
    profile: fx_m1.Profile,
    series: str,
    seq: int,
    revision: str,
    *,
    publish: bool,
) -> None:
    spans = _source_spans(db, series, seq)
    bounds = TimeRange(spans[0].start_us, spans[-1].end_us)
    closed = _closed_stamp(
        profile,
        bounds,
        lambda lo, hi: _first_stamp(
            db,
            "SELECT stamp FROM ticks WHERE series_id=? AND stamp>=? AND stamp<? "
            "AND seq<=? ORDER BY stamp LIMIT 1",
            (series, lo, hi, seq),
        ),
    )
    bars = _tick_minutes(db, series, seq, spans, bounds, lambda: None)

    def rows() -> Iterator[tuple[int, ...]]:
        for bar in bars:
            row = bar.row()
            if publish:
                db.execute("INSERT INTO minute_bars VALUES(?,?,?,?,?,?,?,?)", (seq, *row))
            yield row

    expected = _minute_digest(revision, closed, rows())
    if publish:
        db.execute("INSERT INTO minute_sets VALUES(?,?,?)", (seq, closed, expected))
        db.execute("DELETE FROM minute_pending WHERE seq=?", (seq,))
    if (
        _minute_set(db, seq) != (closed, expected)
        or _minute_digest(revision, closed, _stored_minutes(db, seq)) != expected
    ):
        raise ValueError("fx_ticks_minute_mismatch")


def ingest(root: Path, file: Path, profile: fx_m1.Profile) -> dict[str, object]:
    """Publish all new facts, one immutable manifest and the active pointer atomically."""
    with _database(_root(root), write=True) as db, db:
        for statement in DDL:
            db.execute(statement)
        db.execute("INSERT OR IGNORE INTO meta VALUES(?)", (STORE,))
        _check_format(db)
        _install_minutes(db)
        sha, size, facts = _stage(db, file, profile)
        start, end = int(facts.first_us), int(facts.last_us)
        _check_sessions(
            profile,
            TimeRange(start, end + 1000),
            lambda lo, hi: _first_stamp(
                db,
                "SELECT stamp FROM incoming WHERE stamp>=? AND stamp<? ORDER BY stamp LIMIT 1",
                (lo, hi),
            ),
        )
        series = _series_id(profile)
        profile_wire = canonical(_profile_payload(profile))
        db.execute("INSERT OR IGNORE INTO series VALUES(?,?)", (series, profile_wire))
        if db.execute("SELECT profile FROM series WHERE id=?", (series,)).fetchone() != (
            profile_wire,
        ):
            raise ValueError("fx_ticks_profile_mismatch")
        parent = db.execute(
            "SELECT seq,id FROM revisions WHERE series_id=? ORDER BY seq DESC LIMIT 1", (series,)
        ).fetchone()
        active = db.execute("SELECT seq FROM active WHERE series_id=?", (series,)).fetchone()
        if active != ((parent[0],) if parent else None):
            raise ValueError("fx_ticks_active_mismatch")

        _check_overlap(db, series, start, end)
        previous = db.execute(
            "SELECT id,manifest FROM revisions WHERE series_id=? AND source_sha=?", (series, sha)
        ).fetchone()
        if previous is not None:
            revision, wire = previous
            manifest = json.loads(wire)
            if digest("fx_tick_revision", manifest) != revision:
                raise ValueError("fx_ticks_manifest_mismatch")
            return {**manifest, "status": "unchanged", "revision_id": revision}

        seq = db.execute("SELECT COALESCE(MAX(seq),0)+1 FROM revisions").fetchone()[0]
        added = db.execute(
            f"INSERT INTO ticks SELECT ?, {FIELDS}, ? FROM incoming WHERE NOT EXISTS "
            "(SELECT 1 FROM ticks WHERE series_id=? AND ticks.stamp=incoming.stamp "
            "AND ticks.ordinal=incoming.ordinal)",
            (series, seq, series),
        ).rowcount
        manifest = {
            "store": STORE,
            "series_id": series,
            "parent": parent[1] if parent else None,
            "source_sha256": sha,
            "source_bytes": size,
            "added_rows": added,
            **asdict(facts),
        }
        revision = digest("fx_tick_revision", manifest)
        db.execute(
            "INSERT INTO revisions VALUES(?,?,?,?,?,?,?)",
            (seq, revision, series, sha, start, end, canonical(manifest)),
        )
        _verify_series(db, series, profile_wire, through=seq)
        _derive_minutes(db, profile, series, seq, revision, publish=True)
        db.execute(
            "INSERT INTO active VALUES(?,?) ON CONFLICT(series_id) DO UPDATE SET seq=excluded.seq",
            (series, seq),
        )
    return {**manifest, "status": "imported", "revision_id": revision}


def _check_format(db: sqlite3.Connection) -> None:
    if db.execute("SELECT format FROM meta").fetchall() != [(STORE,)]:
        raise ValueError("fx_ticks_store_format")


def _load_profile(series: str, profile_wire: str) -> fx_m1.Profile:
    try:
        profile_data = json.loads(profile_wire)
        profile = fx_m1.Profile.mt5(profile_data["instrument"]["symbol"], profile_data["server"])
    except (ValueError, KeyError, TypeError):
        raise ValueError("fx_ticks_profile_mismatch") from None
    if series != _series_id(profile) or profile_wire != canonical(_profile_payload(profile)):
        raise ValueError("fx_ticks_profile_mismatch")
    return profile


def study_profile(profile: fx_m1.Profile) -> dict[str, object]:
    return {**_profile_payload(profile), "family": FAMILY, "symbol": profile.symbol, "basis": "bid"}


def study_series_id(profile: fx_m1.Profile) -> str:
    return digest("s2", study_profile(profile))


def study_revision_id(manifest_sha: str) -> str:
    return str(uuid5(NAMESPACE_URL, f"{FAMILY}:{manifest_sha}"))


def study_revision(root: Path, manifest_sha: str) -> tuple[fx_m1.Profile, int, list[TimeRange]]:
    """The place of a revision among the others and its loaded minutes; no tick is read."""
    with _database(_root(root)) as db:
        _check_format(db)
        row = db.execute(
            "SELECT r.seq, s.id, s.profile FROM revisions r JOIN series s ON s.id=r.series_id "
            "WHERE r.id=?",
            (REVISION_PREFIX + manifest_sha,),
        ).fetchone()
        if row is None:
            raise ValueError("fx_ticks_revision_missing")
        seq, series, wire = row
        spans = _source_spans(db, series, seq)
        return _load_profile(series, wire), seq, _minute_spans(spans, inward=True)


def active_study_series(root: Path) -> Iterator[dict[str, object]]:
    root = _root(root)
    if not (root / DATABASE).is_file():
        return
    with _database(root) as db:
        _check_format(db)
        for series, seq, revision, wire in db.execute(
            "SELECT s.id,a.seq,r.id,s.profile FROM active a "
            "JOIN series s ON s.id=a.series_id JOIN revisions r ON r.seq=a.seq ORDER BY s.id"
        ):
            profile = _load_profile(series, wire)
            loaded = _minute_spans(_source_spans(db, series, seq), inward=True)
            if not loaded:
                continue
            if _minute_set(db, seq) is not None:
                observed = db.execute(
                    "SELECT count(*) FROM minute_bars WHERE seq=?", (seq,)
                ).fetchone()[0]
            else:
                observed = sum(
                    db.execute(
                        "SELECT COUNT(DISTINCT stamp / ?) FROM ticks "
                        "WHERE series_id=? AND stamp>=? AND stamp<? AND seq<=?",
                        (MINUTE, series, span.start_us, span.end_us, seq),
                    ).fetchone()[0]
                    for span in loaded
                )
            manifest = revision.removeprefix(REVISION_PREFIX)
            yield {
                "series_family": FAMILY,
                "series_id": study_series_id(profile),
                "revision_id": study_revision_id(manifest),
                "manifest_sha256": manifest,
                "profile": study_profile(profile),
                "coverage": {
                    "start_us": str(loaded[0].start_us),
                    "end_us": str(loaded[-1].end_us),
                    "loaded_minutes": str(
                        sum((span.end_us - span.start_us) // MINUTE for span in loaded)
                    ),
                    "observed_minutes": str(observed),
                },
                "volume_unavailable_reason": fx_m1.NO_VOLUME,
            }


def _verify_series(
    db: sqlite3.Connection, series: str, profile_wire: str, *, through: int, full: bool = True
) -> tuple[fx_m1.Profile, int]:
    profile = _load_profile(series, profile_wire)
    parent = None
    count = 0
    owned_rows = (
        dict(
            db.execute(
                "SELECT seq, COUNT(*) FROM ticks WHERE series_id=? AND seq<=? GROUP BY seq",
                (series, through),
            )
        )
        if full
        else {}
    )
    for seq, revision, raw_sha, start, end, wire in db.execute(
        "SELECT seq,id,source_sha,first_us,last_us,manifest FROM revisions "
        "WHERE series_id=? AND seq<=? ORDER BY seq",
        (series, through),
    ):
        manifest = json.loads(wire)
        size = manifest.get("source_bytes") if isinstance(manifest, dict) else None
        if type(size) is not int or not 0 < size <= MAX_FILE:
            raise ValueError("fx_ticks_manifest_mismatch")
        metadata = {
            "store": STORE,
            "series_id": series,
            "parent": parent,
            "source_sha256": raw_sha,
            "source_bytes": size,
            "first_us": str(start),
            "last_us": str(end),
        }
        if (
            any(manifest.get(k) != v for k, v in metadata.items())
            or canonical(manifest) != wire
            or digest("fx_tick_revision", manifest) != revision
        ):
            raise ValueError("fx_ticks_manifest_mismatch")
        if full:
            facts = _summarize(
                Tick(*row)
                for row in db.execute(
                    f"{SELECT_TICKS} AND seq<=? ORDER BY stamp,ordinal", (series, start, end, seq)
                )
            )
            # Every stored tick must belong to the source span that introduced it.
            added = owned_rows.get(seq, 0)
            in_span = db.execute(
                "SELECT COUNT(*) FROM ticks WHERE seq=? AND stamp BETWEEN ? AND ?",
                (seq, start, end),
            ).fetchone()[0]
            if (
                facts.rows < 1
                or in_span != added
                or canonical({**metadata, "added_rows": added, **asdict(facts)}) != wire
            ):
                raise ValueError("fx_ticks_manifest_mismatch")
        parent = revision
        count += 1
    if parent is None:
        raise ValueError("fx_ticks_revision_missing")
    return profile, count


def verify(root: Path) -> dict[str, object]:
    """Verify SQLite structure, immutable revision manifests, facts and active pointers."""
    with _database(_root(root)) as db:
        return _verify_database(db, build=False)


def backfill(root: Path) -> dict[str, object]:
    root = _root(root)
    if not (root / DATABASE).is_file():
        raise ValueError("fx_ticks_store_missing")
    with _database(root, write=True) as db, db:
        _check_format(db)
        _install_minutes(db)
        return _verify_database(db, build=True)


def _verify_database(db: sqlite3.Connection, *, build: bool) -> dict[str, object]:
    _check_format(db)
    if (
        db.execute("PRAGMA quick_check").fetchall() != [("ok",)]
        or db.execute("PRAGMA foreign_key_check").fetchone()
    ):
        raise ValueError("fx_ticks_database_integrity")
    active = dict(db.execute("SELECT series_id,seq FROM active"))
    latest = dict(db.execute("SELECT series_id, MAX(seq) FROM revisions GROUP BY series_id"))
    if active != latest:
        raise ValueError("fx_ticks_active_mismatch")
    count = 0
    for series, wire in db.execute("SELECT id,profile FROM series"):
        profile, checked = _verify_series(db, series, wire, through=latest.get(series, 0))
        count += checked
        for seq, revision in db.execute(
            "SELECT seq,id FROM revisions WHERE series_id=? ORDER BY seq", (series,)
        ):
            missing = _minute_set(db, seq, rebuild=build) is None
            if build or not missing:
                _derive_minutes(db, profile, series, seq, revision, publish=missing)
    if not count:
        raise ValueError("fx_ticks_revision_missing")
    return {"pass": True, "revisions": count, "series": len(active)}


@dataclass(frozen=True)
class ObservedBar:
    """Closed time bucket with observed quotes; source coverage stays unknown."""

    start_us: int
    end_us: int
    available_at_us: int
    basis: Basis
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    quote_count: int
    min_spread_points: int
    max_spread_points: int
    nonpositive_spread_count: int
    coverage: Literal["unknown"] = "unknown"


class Reader:
    def __init__(self, db: sqlite3.Connection, revision: str, *, raw: bool = False) -> None:
        self._db = db
        row = db.execute(
            "SELECT seq, series_id, profile FROM revisions JOIN series "
            "ON series_id=series.id WHERE revisions.id=?",
            (revision,),
        ).fetchone()
        if row is None:
            raise ValueError("fx_ticks_revision_missing")
        self._seq, self._series, wire = row
        self._profile_wire = wire
        self._seal = _minute_set(db, self._seq)
        self._ticks_verified = raw or self._seal is None
        self.profile, _ = _verify_series(
            db, self._series, wire, through=self._seq, full=self._ticks_verified
        )
        if self._seal is not None:
            closed, expected = self._seal
            if _minute_digest(revision, closed, _stored_minutes(db, self._seq)) != expected:
                raise ValueError("fx_ticks_minute_mismatch")
        self.spans = _source_spans(db, self._series, self._seq)
        self.observed = _minute_spans(self.spans, inward=False)
        self.loaded = _minute_spans(self.spans, inward=True)
        self.bounds = TimeRange(self.observed[0].start_us, self.observed[-1].end_us)
        self.revision = revision

    def check_sessions(self) -> None:
        # Legacy 02a revisions can contain closed-time quotes. They remain auditable,
        # but never enter the admission rules used by Study.
        if self._seal is not None:
            if self._seal[0] is not None:
                raise ValueError(f"fx_m1_quotes_in_closed_session:{self._seal[0]}")
            return
        for span in self.spans:
            _check_sessions(
                self.profile,
                span,
                lambda lo, hi: _first_stamp(
                    self._db,
                    "SELECT stamp FROM ticks WHERE series_id=? AND stamp>=? AND stamp<? "
                    "AND seq<=? ORDER BY stamp LIMIT 1",
                    (self._series, lo, hi, self._seq),
                ),
            )

    def _minutes(self, interval: TimeRange, check: Callable[[], None]) -> Iterator[fx_m1.M1Bar]:
        if self._seal is None:
            yield from _tick_minutes(self._db, self._series, self._seq, self.spans, interval, check)
            return
        for row in self._db.execute(
            f"SELECT {MINUTE_FIELDS} FROM minute_bars WHERE seq=? AND minute>=? "
            "AND minute<? ORDER BY minute",
            (self._seq, interval.start_us, interval.end_us),
        ):
            check()
            yield fx_m1.M1Bar(*row)

    def quality(self, interval: TimeRange) -> list[tuple[TimeRange, str]]:
        self.check_sessions()
        _, status, _ = fx_m1.minute_statuses(
            self.profile, interval, self.loaded, lambda bounds: self._minutes(bounds, lambda: None)
        )
        return fx_m1.minute_quality(interval, status)

    def completed(
        self,
        interval: TimeRange,
        timeframe_s: int,
        *,
        study: bool = False,
        check: Callable[[], None] = lambda: None,
    ) -> list[fx_m1.FxBar]:
        self.check_sessions()
        return fx_m1.completed_bids(
            self.profile,
            interval,
            timeframe_s,
            *fx_m1.minute_statuses(
                self.profile,
                interval,
                self.loaded,
                lambda bounds: self._minutes(bounds, check),
                stable_release=study,
            ),
            study=study,
        )

    def quoted(self, interval: TimeRange, timeframe_s: int) -> list[fx_m1.FxBar]:
        self.check_sessions()
        return fx_m1.quoted_bids(
            self.profile,
            interval,
            timeframe_s,
            *fx_m1.minute_statuses(
                self.profile,
                interval,
                self.loaded,
                lambda bounds: self._minutes(bounds, lambda: None),
                stable_release=True,
            ),
        )

    def minutes(self, interval: TimeRange) -> Iterator[fx_m1.M1Bar]:
        self.check_sessions()
        return self._minutes(interval, lambda: None)

    def followed(self, interval: TimeRange) -> fx_m1.Followed:
        self.check_sessions()
        return fx_m1.followed_minutes(
            interval,
            *fx_m1.minute_statuses(
                self.profile, interval, self.loaded, self.minutes, stable_release=True
            ),
        )

    def completed_bars(self, request: FXBarRequest) -> Iterator[ObservedBar]:
        if not self._ticks_verified:
            _verify_series(self._db, self._series, self._profile_wire, through=self._seq)
            self._ticks_verified = True
        bounds = request.scan_range
        if bounds is None:
            return
        step = request.step
        start = max(bounds.start_us, self.bounds.start_us // step * step)
        end = min(bounds.end_us, (self.bounds.end_us + step - 1) // step * step)
        if start >= end:
            return
        bounds = TimeRange(start, end)
        facts = _facts(self._db, self._series, self._seq, bounds)
        scale = self.profile.digits + (request.basis == "mid")
        for bucket, close, slot in fx_quote_slots(
            facts, bounds, request, check=lambda: None, spread=True
        ):
            if slot.count:
                assert slot.min_spread is not None and slot.max_spread is not None
                yield ObservedBar(
                    bucket,
                    close,
                    close + request.lag_us,
                    request.basis,
                    *slot.prices(scale),
                    slot.count,
                    slot.min_spread,
                    slot.max_spread,
                    slot.nonpositive_spread_count,
                )


@contextmanager
def reader(root: Path, revision: str, *, raw: bool = False) -> Iterator[Reader]:
    """Read one explicit revision; other readers may run, a writer may not."""
    with _database(_root(root)) as db:
        _check_format(db)
        yield Reader(db, revision, raw=raw)


def _union(spans: Iterable[TimeRange]) -> list[TimeRange]:
    result: list[TimeRange] = []
    for span in spans:
        if result and span.start_us <= result[-1].end_us:
            previous = result.pop()
            span = TimeRange(previous.start_us, max(previous.end_us, span.end_us))
        result.append(span)
    return result


def _source_spans(db: sqlite3.Connection, series: str, seq: int) -> list[TimeRange]:
    return _union(
        TimeRange(start, last + 1000)
        for start, last in db.execute(
            "SELECT first_us,last_us FROM revisions WHERE series_id=? AND seq<=? ORDER BY first_us",
            (series, seq),
        )
    )


def _minute_spans(spans: list[TimeRange], *, inward: bool) -> list[TimeRange]:
    """Study needs a whole observed minute. Reconciliation may diagnose edge minutes."""
    result = []
    for span in spans:
        lo = (span.start_us + (MINUTE - 1 if inward else 0)) // MINUTE * MINUTE
        hi = (span.end_us + (0 if inward else MINUTE - 1)) // MINUTE * MINUTE
        if lo < hi:
            result.append(TimeRange(lo, hi))
    return _union(result)


def _intersection(left: list[TimeRange], right: list[TimeRange]) -> Iterator[TimeRange]:
    a, b = iter(left), iter(right)
    one, two = next(a, None), next(b, None)
    while one and two:
        lo, hi = max(one.start_us, two.start_us), min(one.end_us, two.end_us)
        if lo < hi:
            yield TimeRange(lo, hi)
        if one.end_us <= two.end_us:
            one = next(a, None)
        else:
            two = next(b, None)


def _extend_run(runs: list[TimeRange], minute: int) -> None:
    first = runs.pop().start_us if runs and runs[-1].end_us == minute else minute
    runs.append(TimeRange(first, minute + MINUTE))


def _intervals(runs: list[TimeRange]) -> list[dict[str, str]]:
    return [
        {
            "start_utc": fx_m1._utc(span.start_us).isoformat().replace("+00:00", "Z"),
            "end_utc_exclusive": fx_m1._utc(span.end_us).isoformat().replace("+00:00", "Z"),
        }
        for span in runs
    ]


def reconcile(ticks: Reader, m1: fx_m1.Reader, series: str, revision: str) -> dict[str, object]:
    """Compare observed UTC minutes only where both revisions have loaded source spans."""
    pinned = m1.revision(series, revision)
    if ticks.profile != pinned.profile:
        raise ValueError("fx_ticks_m1_profile_mismatch")
    m1.check_manifest(pinned)
    spans = list(_intersection(ticks.observed, m1.loaded(pinned)))
    reference = chain.from_iterable(m1.minutes(pinned, span) for span in spans)
    observed = chain.from_iterable(
        ticks.completed_bars(FXBarRequest(span, 60, "bid", span.end_us)) for span in spans
    )
    expected = next(reference, None)
    compared = different = tick_only = m1_only = max_points = nonpositive_minutes = 0
    tick_runs: list[TimeRange] = []
    m1_runs: list[TimeRange] = []
    per_field = dict.fromkeys(("open", "high", "low", "close"), 0)
    unit = 10**ticks.profile.digits
    for bar in observed:
        nonpositive_minutes += bar.nonpositive_spread_count > 0
        while expected is not None and expected.time_us < bar.start_us:
            m1_only += 1
            _extend_run(m1_runs, expected.time_us)
            expected = next(reference, None)
        if expected is None or expected.time_us > bar.start_us:
            tick_only += 1
            _extend_run(tick_runs, bar.start_us)
            continue
        compared += 1
        maximum = 0
        for field in per_field:
            numerator, denominator = getattr(bar, field).as_integer_ratio()
            delta = abs(numerator * unit // denominator - getattr(expected, field))
            maximum = max(maximum, delta)
            per_field[field] += delta != 0
        different += maximum != 0
        max_points = max(max_points, maximum)
        expected = next(reference, None)
    for remaining in chain((expected,) if expected is not None else (), reference):
        m1_only += 1
        _extend_run(m1_runs, remaining.time_us)
    return {
        "tick_revision": ticks.revision,
        "m1_revision": pinned.revision_id,
        "compared_minutes": compared,
        "matching_minutes": compared - different,
        "different_minutes": different,
        "ticks_only_minutes": tick_only,
        "m1_only_minutes": m1_only,
        "ticks_only_intervals": _intervals(tick_runs),
        "m1_only_intervals": _intervals(m1_runs),
        "nonpositive_spread_minutes": nonpositive_minutes,
        "max_difference_points": max_points if compared else None,
        "different_ohlc_fields": per_field,
        "coverage": "unknown",
    }


def reconcile_stores(
    root: Path, revision: str, m1_root: Path, m1_series: str, m1_revision: str
) -> dict[str, object]:
    with ExitStack() as stack:
        m1_root = _root(m1_root, fx_m1.DATABASE)
        tick_root = _root(root)
        ticks = stack.enter_context(reader(tick_root, revision, raw=True))
        if m1_root != tick_root and not (m1_root / fx_m1.DATABASE).is_file():
            raise ValueError("fx_m1_store_missing")
        m1 = stack.enter_context(fx_m1.reader(m1_root))
        return reconcile(ticks, m1, m1_series, m1_revision)
