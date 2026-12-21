"""MT5 quote storage and historical comparison with pinned variant A Bid bars."""

from collections.abc import Iterable, Iterator
from contextlib import ExitStack, closing, contextmanager
from dataclasses import asdict, dataclass
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import stat
from struct import Struct
from typing import Literal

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
FIELDS = "stamp, ordinal, bid, ask, flags"
BATCH = 4096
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


def _file_info(path: Path) -> os.stat_result:
    info = path.lstat()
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
            _file_info(root / name)
        except FileNotFoundError:
            pass
    return root


@contextmanager
def _database(root: Path, *, write: bool = False) -> Iterator[sqlite3.Connection]:
    if not write and not (root / DATABASE).is_file():
        raise ValueError("fx_ticks_store_missing")
    with owner(root):
        path = _root(root) / DATABASE
        uri = f"{path.as_uri()}?mode={'rwc' if write else 'ro'}"
        with closing(sqlite3.connect(uri, uri=True, isolation_level=None)) as db:
            db.execute("PRAGMA foreign_keys=ON")
            if write:
                db.execute("PRAGMA synchronous=FULL")
                db.execute("PRAGMA temp_store=FILE")
            else:
                db.execute("BEGIN")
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


def ingest(root: Path, file: Path, profile: fx_m1.Profile) -> dict[str, object]:
    """Publish all new facts, one immutable manifest and the active pointer atomically."""
    with _database(_root(root), write=True) as db, db:
        db.execute("BEGIN IMMEDIATE")
        for statement in DDL:
            db.execute(statement)
        db.execute("INSERT OR IGNORE INTO meta VALUES(?)", (STORE,))
        _check_format(db)
        sha, size, facts = _stage(db, file, profile)
        start, end = int(facts.first_us), int(facts.last_us)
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
        db.execute(
            "INSERT INTO active VALUES(?,?) ON CONFLICT(series_id) DO UPDATE SET seq=excluded.seq",
            (series, seq),
        )
    return {**manifest, "status": "imported", "revision_id": revision}


def _check_format(db: sqlite3.Connection) -> None:
    if db.execute("SELECT format FROM meta").fetchall() != [(STORE,)]:
        raise ValueError("fx_ticks_store_format")


def _verify_series(
    db: sqlite3.Connection, series: str, profile_wire: str, *, through: int
) -> tuple[fx_m1.Profile, int]:
    try:
        profile_data = json.loads(profile_wire)
        profile = fx_m1.Profile.mt5(profile_data["instrument"]["symbol"], profile_data["server"])
    except (ValueError, KeyError, TypeError):
        raise ValueError("fx_ticks_profile_mismatch") from None
    if series != _series_id(profile) or profile_wire != canonical(_profile_payload(profile)):
        raise ValueError("fx_ticks_profile_mismatch")
    parent = None
    count = 0
    owned_rows = dict(
        db.execute(
            "SELECT seq, COUNT(*) FROM ticks WHERE series_id=? AND seq<=? GROUP BY seq",
            (series, through),
        )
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
        facts = _summarize(
            Tick(*row)
            for row in db.execute(
                f"{SELECT_TICKS} AND seq<=? ORDER BY stamp,ordinal", (series, start, end, seq)
            )
        )
        # Every stored tick must belong to the source span that introduced it.
        added = owned_rows.get(seq, 0)
        in_span = db.execute(
            "SELECT COUNT(*) FROM ticks WHERE seq=? AND stamp BETWEEN ? AND ?", (seq, start, end)
        ).fetchone()[0]
        expected = {
            "store": STORE,
            "series_id": series,
            "parent": parent,
            "source_sha256": raw_sha,
            "source_bytes": size,
            "added_rows": added,
            **asdict(facts),
        }
        if (
            facts.rows < 1
            or facts.first_us != str(start)
            or facts.last_us != str(end)
            or in_span != added
            or canonical(expected) != wire
            or digest("fx_tick_revision", expected) != revision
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
            _, checked = _verify_series(db, series, wire, through=latest.get(series, 0))
            count += checked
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
    def __init__(self, db: sqlite3.Connection, revision: str) -> None:
        self._db = db
        row = db.execute(
            "SELECT seq, series_id, profile FROM revisions JOIN series "
            "ON series_id=series.id WHERE revisions.id=?",
            (revision,),
        ).fetchone()
        if row is None:
            raise ValueError("fx_ticks_revision_missing")
        self._seq, self._series, wire = row
        self.profile, _ = _verify_series(db, self._series, wire, through=self._seq)
        # The selected source can be earlier than its parent, or extend either edge.
        start, end = db.execute(
            "SELECT MIN(first_us), MAX(last_us) FROM revisions WHERE series_id=? AND seq<=?",
            (self._series, self._seq),
        ).fetchone()
        minute = fx_m1.MINUTE_US
        self.bounds = TimeRange(start // minute * minute, (end // minute + 1) * minute)
        self.revision = revision

    def completed_bars(self, request: FXBarRequest) -> Iterator[ObservedBar]:
        bounds = request.scan_range
        if bounds is None:
            return
        step = request.step
        start = max(bounds.start_us, self.bounds.start_us // step * step)
        end = min(bounds.end_us, (self.bounds.end_us + step - 1) // step * step)
        if start >= end:
            return
        facts = (
            (stamp, bid, ask, True)
            for stamp, bid, ask in self._db.execute(
                "SELECT stamp,bid,ask FROM ticks WHERE series_id=? AND stamp>=? AND stamp<? "
                "AND seq<=? ORDER BY stamp,ordinal",
                (self._series, start, end, self._seq),
            )
        )
        scale = self.profile.digits + (request.basis == "mid")
        for bucket, close, slot in fx_quote_slots(
            facts, TimeRange(start, end), request, check=lambda: None, spread=True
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
def reader(root: Path, revision: str) -> Iterator[Reader]:
    """Read one explicit revision under the same OS owner lock as the writer."""
    with _database(_root(root)) as db:
        _check_format(db)
        yield Reader(db, revision)


def reconcile(ticks: Reader, m1: fx_m1.Reader, series: str, revision: str) -> dict[str, object]:
    """Compare the union of observed UTC minutes, reporting exact point deltas."""
    pinned = m1.revision(series, revision)
    if ticks.profile != pinned.profile:
        raise ValueError("fx_ticks_m1_profile_mismatch")
    m1.check_manifest(pinned)
    reference = m1.minutes(pinned, ticks.bounds)
    expected = next(reference, None)
    compared = different = tick_only = m1_only = max_points = nonpositive_minutes = 0
    per_field = dict.fromkeys(("open", "high", "low", "close"), 0)
    request = FXBarRequest(ticks.bounds, 60, "bid", ticks.bounds.end_us)
    unit = 10**ticks.profile.digits
    for bar in ticks.completed_bars(request):
        nonpositive_minutes += bar.nonpositive_spread_count > 0
        while expected is not None and expected.time_us < bar.start_us:
            m1_only += 1
            expected = next(reference, None)
        if expected is None or expected.time_us > bar.start_us:
            tick_only += 1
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
    m1_only += (expected is not None) + sum(1 for _ in reference)
    return {
        "tick_revision": ticks.revision,
        "m1_revision": pinned.revision_id,
        "compared_minutes": compared,
        "matching_minutes": compared - different,
        "different_minutes": different,
        "ticks_only_minutes": tick_only,
        "m1_only_minutes": m1_only,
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
        ticks = stack.enter_context(reader(tick_root, revision))
        if m1_root != tick_root:
            if not (m1_root / fx_m1.DATABASE).is_file():
                raise ValueError("fx_m1_store_missing")
            stack.enter_context(owner(m1_root))
        m1 = stack.enter_context(fx_m1.reader(m1_root))
        return reconcile(ticks, m1, m1_series, m1_revision)
