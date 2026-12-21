"""MT5 M1 Bid bar exports: strict decoder, append-only store and completed FX bars.

Bars are the broker's Bid OHLC per server minute. Tick counts are not traded volume, so
volume/delta stay unavailable. Server time is converted to UTC through a pinned zone
verified per server; the broker session is checked against New York 17:00.
"""

from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import uuid

from liqva.domain import Coverage
from liqva.domain.indicators import Bar
from liqva.domain.v2 import FX, Instrument, TimeRange
from liqva.fx_calendar import local_us, zone_info
from liqva.ownership import owner

FORMAT = "mt5-m1-bars-csv-v1"
FAMILY = "fx-m1-bid-v1"
STORE = "fx-m1-store-v1"
DATABASE = "fx-m1.sqlite3"
HEADER = "<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\t<VOL>\t<SPREAD>"
# Server clock per MT5 server, verified against data before it is listed here.
SERVER_ZONES = {"MetaQuotes-Demo": "Europe/Athens"}
MINUTE_US = 60_000_000
HOUR_US = 60 * MINUTE_US
MAX_FILE = 32 * 1024**2
MAX_ROWS = 600_000  # > one year of minutes
MAX_OUTPUT_BARS = 20_480
MAX_RANGE_US = 400 * 86_400_000_000
UTC_TIMEFRAMES = (60, 300, 900, 3_600)
SESSION_TIMEFRAMES = (14_400, 86_400)  # anchored to the FX day, New York 17:00
NO_VOLUME = "fx_quote_bars_no_executed_volume"
# MT5 writes no bar for a minute without ticks (rollover, Friday's last minute). A missing
# run up to this length inside the session and inside loaded coverage means "no ticks";
# longer runs are gaps. Tuned on MetaQuotes-Demo EURUSD 2025: quiet runs 1-2 min, holes 55+.
QUIET_MAX_MINUTES = 15
DDL = (
    "CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL) WITHOUT ROWID",
    "CREATE TABLE IF NOT EXISTS series(series_id TEXT PRIMARY KEY, profile_json TEXT NOT NULL)",
    """CREATE TABLE IF NOT EXISTS sources(
        source_order INTEGER PRIMARY KEY,
        series_id TEXT NOT NULL REFERENCES series(series_id),
        sha256 TEXT NOT NULL, size INTEGER NOT NULL, rows INTEGER NOT NULL,
        first_us INTEGER NOT NULL, end_us INTEGER NOT NULL, UNIQUE(series_id, sha256))""",
    """CREATE TABLE IF NOT EXISTS bars(
        series_id TEXT NOT NULL, time_us INTEGER NOT NULL,
        open INTEGER NOT NULL, high INTEGER NOT NULL, low INTEGER NOT NULL,
        close INTEGER NOT NULL, tick_count INTEGER NOT NULL, spread INTEGER NOT NULL,
        source_order INTEGER NOT NULL REFERENCES sources(source_order),
        PRIMARY KEY(series_id, time_us)) WITHOUT ROWID""",
    """CREATE TABLE IF NOT EXISTS revisions(
        revision_id TEXT PRIMARY KEY, series_id TEXT NOT NULL REFERENCES series(series_id),
        source_order INTEGER NOT NULL UNIQUE REFERENCES sources(source_order),
        manifest_sha256 TEXT NOT NULL, rows INTEGER NOT NULL,
        first_us INTEGER, last_us INTEGER)""",
    "CREATE TABLE IF NOT EXISTS active(series_id TEXT PRIMARY KEY, revision_id TEXT NOT NULL)",
    *(
        f"CREATE TRIGGER IF NOT EXISTS {table}_immutable_{op} BEFORE {op} ON {table} "
        "BEGIN SELECT RAISE(ABORT, 'fx_m1_immutable'); END"
        for table in ("series", "sources", "bars", "revisions")
        for op in ("UPDATE", "DELETE")
    ),
)


@dataclass(frozen=True)
class Profile:
    symbol: str
    server: str
    digits: int
    version: str = FORMAT
    basis: str = "bid"

    def __post_init__(self) -> None:
        if (
            self.symbol not in FX
            or self.server not in SERVER_ZONES
            or self.digits != (3 if self.symbol.endswith("JPY") else 5)
            or self.version != FORMAT
            or self.basis != "bid"
        ):
            raise ValueError("unsupported_fx_m1_profile")

    @classmethod
    def mt5(cls, symbol: str, server: str) -> "Profile":
        return cls(symbol, server, 3 if symbol.endswith("JPY") else 5)

    @property
    def zone(self) -> str:
        return SERVER_ZONES[self.server]

    @property
    def instrument(self) -> Instrument:
        return Instrument.forex(self.symbol, "mt5")

    def payload(self) -> dict[str, object]:
        return {
            "family": FAMILY,
            "instrument": self.instrument.payload(),
            "server": self.server,
            "server_zone": self.zone,
            **asdict(self),
        }

    @property
    def series_id(self) -> str:
        return "s2_" + hashlib.sha256(_canonical(self.payload())).hexdigest()


@dataclass(frozen=True)
class M1Bar:
    time_us: int
    open: int
    high: int
    low: int
    close: int
    tick_count: int
    spread: int

    def row(self) -> tuple[int, ...]:
        return astuple_bar(self)


def astuple_bar(bar: M1Bar) -> tuple[int, ...]:
    return (bar.time_us, bar.open, bar.high, bar.low, bar.close, bar.tick_count, bar.spread)


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def _row_pattern(digits: int) -> re.Pattern[str]:
    price = rf"([0-9]{{1,4}}\.[0-9]{{{digits}}})"
    return re.compile(
        r"([0-9]{4})\.([0-9]{2})\.([0-9]{2})\t([0-9]{2}):([0-9]{2}):00"
        rf"\t{price}\t{price}\t{price}\t{price}\t([0-9]{{1,9}})\t0\t([0-9]{{1,6}})",
        re.ASCII,
    )


def decode(data: bytes, profile: Profile) -> tuple[M1Bar, ...]:
    """Whole-file, fail-closed decode of one MT5 'Export Bars' M1 file."""
    if not isinstance(data, bytes) or len(data) > MAX_FILE:
        raise ValueError("mt5_file_limit")
    try:
        text = data.decode("ascii")
    except UnicodeDecodeError:
        raise ValueError("mt5_not_ascii") from None
    newline = "\r\n" if "\r\n" in text else "\n"
    if not text.endswith(newline) or (newline == "\n" and "\r" in text):
        raise ValueError("mt5_line_endings")
    lines = text[: -len(newline)].split(newline)
    if lines[0] != HEADER:
        raise ValueError("mt5_header_mismatch")
    if not 2 <= len(lines) <= MAX_ROWS + 1:
        raise ValueError("mt5_row_limit")
    pattern = _row_pattern(profile.digits)
    bars: list[M1Bar] = []
    previous = -1
    for number, line in enumerate(lines[1:], start=2):
        match = pattern.fullmatch(line)
        if match is None:
            raise ValueError(f"mt5_row_invalid:{number}")
        y, mo, d, h, mi = (int(match.group(i)) for i in range(1, 6))
        try:
            wall = datetime(y, mo, d, h, mi)
            time_us = local_us(wall, profile.zone)
        except ValueError as exc:
            raise ValueError(f"mt5_time_invalid:{number}:{exc}") from None
        o, hi, lo, c = (int(match.group(i).replace(".", "")) for i in range(6, 10))
        ticks, spread = int(match.group(10)), int(match.group(11))
        if not (0 < lo <= min(o, c) and max(o, c) <= hi) or ticks < 1:
            raise ValueError(f"mt5_bar_invalid:{number}")
        if time_us <= previous:
            raise ValueError(f"mt5_time_order:{number}")
        previous = time_us
        bars.append(M1Bar(time_us, o, hi, lo, c, ticks, spread))
    return tuple(bars)


def _utc(value: int) -> datetime:
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=value)


def sessions(profile: Profile, interval: TimeRange) -> tuple[TimeRange, ...]:
    """Broker trading weeks intersecting interval.

    Open is the later of Sunday 17:00 New York and the server's Monday 00:00 (the server
    starts a week at its own midnight, an hour after the market while US and EU summer time
    differ). Close is Friday 17:00 New York. Holidays are not declared: missing data shows
    as a gap.
    """
    ny = zone_info("America/New_York")
    first = _utc(interval.start_us).astimezone(ny).date() - timedelta(days=7)
    sunday = first + timedelta(days=(6 - first.weekday()) % 7)
    result = []
    while True:
        monday = sunday + timedelta(days=1)
        open_us = max(
            local_us(datetime(sunday.year, sunday.month, sunday.day, 17), "America/New_York"),
            local_us(datetime(monday.year, monday.month, monday.day), profile.zone),
        )
        friday = sunday + timedelta(days=5)
        close_us = local_us(datetime(friday.year, friday.month, friday.day, 17), "America/New_York")
        if open_us >= interval.end_us:
            break
        start, end = max(open_us, interval.start_us), min(close_us, interval.end_us)
        if start < end:
            result.append(TimeRange(start, end))
        sunday += timedelta(days=7)
    return tuple(result)


def coverage(profile: Profile, first_us: int, end_us: int) -> tuple[int, int]:
    """Span a source covers: its bars, stretched to a session edge within the quiet limit.

    An export starting at Sunday's open or ending at Friday's close may lack the edge minute
    only because it had no ticks; without this, that minute would stay "not loaded" forever.
    """
    quiet = QUIET_MAX_MINUTES * MINUTE_US
    week = 8 * 86_400_000_000
    around = sessions(profile, TimeRange(max(0, first_us - week), end_us + week))
    for span in around:
        if span.start_us <= first_us < span.end_us and first_us - span.start_us <= quiet:
            first_us = span.start_us
        if span.start_us < end_us <= span.end_us and span.end_us - end_us <= quiet:
            end_us = span.end_us
    return first_us, end_us


def _fx_day_starts(start_us: int, end_us: int) -> list[int]:
    ny = zone_info("America/New_York")
    day: date = _utc(start_us).astimezone(ny).date() - timedelta(days=1)
    result = []
    while True:
        value = local_us(datetime(day.year, day.month, day.day, 17), "America/New_York")
        if value > end_us:
            result.append(value)
            break
        result.append(value)
        day += timedelta(days=1)
    return result


def buckets(interval: TimeRange, timeframe_s: int) -> tuple[TimeRange, ...]:
    """Exact bar grid; the request must start and end on grid boundaries."""
    if interval.end_us - interval.start_us > MAX_RANGE_US or interval.start_us >= interval.end_us:
        raise ValueError("fx_bar_bounds")
    step = timeframe_s * 1_000_000
    if timeframe_s in UTC_TIMEFRAMES:
        if interval.start_us % step or interval.end_us % step:
            raise ValueError("fx_bar_bounds")
        edges = list(range(interval.start_us, interval.end_us + 1, step))
    elif timeframe_s in SESSION_TIMEFRAMES:
        days = _fx_day_starts(interval.start_us, interval.end_us)
        edges = []
        for begin, finish in zip(days, days[1:]):
            edges.extend(range(begin, finish, step) if timeframe_s == 14_400 else [begin])
        edges.append(days[-1])
        edges = [e for e in edges if interval.start_us <= e <= interval.end_us]
        if not edges or edges[0] != interval.start_us or edges[-1] != interval.end_us:
            raise ValueError("fx_bar_bounds")
    else:
        raise ValueError("fx_timeframe")
    result = tuple(TimeRange(a, b) for a, b in zip(edges, edges[1:]))
    if len(result) > MAX_OUTPUT_BARS:
        raise ValueError("fx_bar_limit")
    return result


@dataclass(frozen=True)
class FxBar:
    bar: Bar
    tick_count: int | None
    min_spread_points: int | None
    session_minutes: int
    present_minutes: int


@dataclass(frozen=True)
class Revision:
    series_id: str
    revision_id: str
    manifest_sha256: str
    rows: int
    first_us: int | None
    last_us: int | None
    profile: Profile
    source_order: int


def _database(root: Path) -> Path:
    if not root.is_absolute():
        raise ValueError("absolute_root_required")
    path = root / DATABASE
    if path.exists():
        info = os.lstat(path)
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
            raise ValueError("fx_m1_store_link")
    return path


def _connect(root: Path, *, write: bool) -> sqlite3.Connection:
    path = _database(root)
    if write:
        db = sqlite3.connect(path, isolation_level=None)
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA foreign_keys=ON")
        for statement in DDL:
            db.execute(statement)
        db.execute("INSERT OR IGNORE INTO meta VALUES('format', ?)", [STORE])
    else:
        if not path.exists():
            raise ValueError("fx_m1_store_missing")
        db = sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True, isolation_level=None)
    if db.execute("SELECT value FROM meta WHERE key='format'").fetchone() != (STORE,):
        db.close()
        raise ValueError("fx_m1_store_format")
    return db


def _manifest(db: sqlite3.Connection, profile: Profile, source_order: int) -> tuple[str, int]:
    hasher = hashlib.sha256(_canonical({"store": STORE, "profile": profile.payload()}) + b"\n")
    rows = 0
    for row in db.execute(
        "SELECT time_us,open,high,low,close,tick_count,spread FROM bars "
        "WHERE series_id=? AND source_order<=? ORDER BY time_us",
        [profile.series_id, source_order],
    ):
        hasher.update(",".join(map(str, row)).encode() + b"\n")
        rows += 1
    return hasher.hexdigest(), rows


def _read_source(path: Path) -> bytes:
    with path.open("rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_FILE:
            raise ValueError("mt5_file_link_or_limit")
        data = handle.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise ValueError("mt5_file_limit")
    return data


def ingest(root: Path, file: Path, profile: Profile) -> dict[str, object]:
    """Append one export as a new revision; identical overlap is accepted, changes are not."""
    data = _read_source(file)
    sha = hashlib.sha256(data).hexdigest()
    bars = decode(data, profile)
    root.mkdir(parents=True, exist_ok=True)
    with owner(root), closing(_connect(root, write=True)) as db:
        series_id = profile.series_id
        db.execute("BEGIN IMMEDIATE")
        try:
            known = db.execute(
                "SELECT profile_json FROM series WHERE series_id=?", [series_id]
            ).fetchone()
            payload = _canonical(profile.payload()).decode()
            if known is None:
                db.execute("INSERT INTO series VALUES(?,?)", [series_id, payload])
            elif known[0] != payload:
                raise ValueError("fx_m1_profile_conflict")
            if db.execute(
                "SELECT 1 FROM sources WHERE series_id=? AND sha256=?", [series_id, sha]
            ).fetchone():
                db.execute("ROLLBACK")
                return {"status": "unchanged", "series_id": series_id, "source_sha256": sha}
            order = db.execute("SELECT COALESCE(MAX(source_order),0)+1 FROM sources").fetchone()[0]
            db.execute(
                "INSERT INTO sources VALUES(?,?,?,?,?,?,?)",
                [
                    order,
                    series_id,
                    sha,
                    len(data),
                    len(bars),
                    *coverage(profile, bars[0].time_us, bars[-1].time_us + MINUTE_US),
                ],
            )
            existing = {
                row[0]: row[1:]
                for row in db.execute(
                    "SELECT time_us,open,high,low,close,tick_count,spread FROM bars "
                    "WHERE series_id=? AND time_us BETWEEN ? AND ?",
                    [series_id, bars[0].time_us, bars[-1].time_us],
                )
            }
            added = 0
            for bar in bars:
                row = bar.row()
                if row[0] in existing:
                    if existing[row[0]] != row[1:]:
                        raise ValueError("fx_m1_conflict")
                    continue
                db.execute("INSERT INTO bars VALUES(?,?,?,?,?,?,?,?,?)", [series_id, *row, order])
                added += 1
            manifest, rows = _manifest(db, profile, order)
            bounds = db.execute(
                "SELECT MIN(time_us), MAX(time_us) FROM bars WHERE series_id=? AND source_order<=?",
                [series_id, order],
            ).fetchone()
            revision = str(uuid.uuid4())
            db.execute(
                "INSERT INTO revisions VALUES(?,?,?,?,?,?,?)",
                [revision, series_id, order, manifest, rows, *bounds],
            )
            db.execute("INSERT OR REPLACE INTO active VALUES(?,?)", [series_id, revision])
            db.execute("COMMIT")
        except BaseException:
            if db.in_transaction:
                db.execute("ROLLBACK")
            raise
    return {
        "status": "imported",
        "series_id": series_id,
        "revision_id": revision,
        "manifest_sha256": manifest,
        "source_sha256": sha,
        "source_rows": len(bars),
        "added_rows": added,
        "overlap_rows": len(bars) - added,
        "revision_rows": rows,
    }


class Reader:
    """Read-only access to pinned revisions."""

    def __init__(self, root: Path) -> None:
        self._db = _connect(root, write=False)

    def close(self) -> None:
        self._db.close()

    def series(self) -> list[dict[str, object]]:
        result = []
        for series_id, payload in self._db.execute(
            "SELECT series_id, profile_json FROM series ORDER BY series_id"
        ):
            active = self._db.execute(
                "SELECT revision_id FROM active WHERE series_id=?", [series_id]
            ).fetchone()
            result.append(
                {
                    "series_id": series_id,
                    "profile": json.loads(payload),
                    "revision_id": active[0] if active else None,
                }
            )
        return result

    def revision(self, series_id: str, revision_id: str) -> Revision:
        row = self._db.execute(
            "SELECT r.manifest_sha256, r.rows, r.first_us, r.last_us, r.source_order, "
            "s.profile_json FROM revisions r JOIN series s USING(series_id) "
            "WHERE r.series_id=? AND r.revision_id=?",
            [series_id, revision_id],
        ).fetchone()
        if row is None:
            raise ValueError("fx_m1_revision_unknown")
        payload = json.loads(row[5])
        profile = Profile(
            payload["symbol"], payload["server"], payload["digits"], payload["version"]
        )
        if profile.series_id != series_id or _canonical(profile.payload()).decode() != row[5]:
            raise ValueError("fx_m1_profile_mismatch")
        return Revision(series_id, revision_id, row[0], row[1], row[2], row[3], profile, row[4])

    def minutes(self, revision: Revision, interval: TimeRange) -> Iterator[M1Bar]:
        for row in self._db.execute(
            "SELECT time_us,open,high,low,close,tick_count,spread FROM bars "
            "WHERE series_id=? AND source_order<=? AND time_us>=? AND time_us<? ORDER BY time_us",
            [revision.series_id, revision.source_order, interval.start_us, interval.end_us],
        ):
            yield M1Bar(*row)

    def loaded(self, revision: Revision) -> list[TimeRange]:
        """Union of the source spans pinned by the revision: data outside it is not loaded."""
        spans: list[TimeRange] = []
        for first, end in self._db.execute(
            "SELECT first_us, end_us FROM sources WHERE series_id=? AND source_order<=? "
            "ORDER BY first_us",
            [revision.series_id, revision.source_order],
        ):
            if spans and first <= spans[-1].end_us:
                spans[-1] = TimeRange(spans[-1].start_us, max(spans[-1].end_us, end))
            else:
                spans.append(TimeRange(first, end))
        return spans

    def _statuses(
        self, revision: Revision, interval: TimeRange
    ) -> tuple[dict[int, M1Bar], dict[int, str]]:
        """Per session minute: complete, quiet (no ticks), gap or not_loaded."""
        if interval.start_us % MINUTE_US or interval.end_us % MINUTE_US:
            raise ValueError("fx_bar_bounds")
        present = {bar.time_us: bar for bar in self.minutes(revision, interval)}
        loaded = self.loaded(revision)
        status: dict[int, str] = {}
        for span in sessions(revision.profile, interval):
            run: list[int] = []

            def flush() -> None:
                for minute in run:
                    status[minute] = "quiet" if len(run) <= QUIET_MAX_MINUTES else "gap"
                run.clear()

            for minute in range(span.start_us, span.end_us, MINUTE_US):
                if not any(s.start_us <= minute < s.end_us for s in loaded):
                    flush()
                    status[minute] = "not_loaded"
                elif minute in present:
                    flush()
                    status[minute] = "complete"
                else:
                    run.append(minute)
            flush()
        if set(present) - set(status):
            raise ValueError("fx_m1_minutes_outside_session")
        return present, status

    def quality(self, revision: Revision, interval: TimeRange) -> list[tuple[TimeRange, str]]:
        """Minute spans: complete, quiet, gap, not_loaded or declared_closed."""
        _, status = self._statuses(revision, interval)
        result: list[tuple[TimeRange, str]] = []
        for minute in range(interval.start_us, interval.end_us, MINUTE_US):
            kind = status.get(minute, "declared_closed")
            if result and result[-1][1] == kind and result[-1][0].end_us == minute:
                result[-1] = (TimeRange(result[-1][0].start_us, minute + MINUTE_US), kind)
            else:
                result.append((TimeRange(minute, minute + MINUTE_US), kind))
        return result

    def completed(self, revision: Revision, interval: TimeRange, timeframe_s: int) -> list[FxBar]:
        """Bid bars on the exact grid.

        complete: every session minute traded or quiet (quiet minutes do not move OHLC);
        recovered: only quiet minutes, flat at the session's previous close;
        excluded: closed, or quiet before the session's first tick;
        unknown: a gap or data that is not loaded.
        """
        grid = buckets(interval, timeframe_s)
        scale = Decimal(10) ** revision.profile.digits
        present, status = self._statuses(revision, interval)
        session_of = {}
        for number, span in enumerate(sessions(revision.profile, interval)):
            session_of.update({m: number for m in range(span.start_us, span.end_us, MINUTE_US)})
        last_close: dict[int, int] = {}
        result = []
        for bucket in grid:
            minutes = [m for m in range(bucket.start_us, bucket.end_us, MINUTE_US) if m in status]
            kinds = {status[m] for m in minutes}
            inside = [present[m] for m in minutes if m in present]
            price: tuple[int, int, int, int] | None = None
            if not minutes:
                coverage, reasons = Coverage.EXCLUDED, "declared_closed"
            elif "not_loaded" in kinds:
                coverage, reasons = Coverage.UNKNOWN, "not_loaded"
            elif "gap" in kinds:
                coverage, reasons = Coverage.UNKNOWN, "gap"
            elif inside:
                coverage, reasons = Coverage.COMPLETE, ""
                price = (
                    inside[0].open,
                    max(b.high for b in inside),
                    min(b.low for b in inside),
                    inside[-1].close,
                )
            elif session_of[minutes[0]] in last_close:
                close = last_close[session_of[minutes[0]]]
                coverage, reasons = Coverage.RECOVERED, "no_ticks_flat"
                price = (close, close, close, close)
            else:
                coverage, reasons = Coverage.EXCLUDED, "no_ticks"
            if inside:
                last_close[session_of[inside[-1].time_us]] = inside[-1].close
            bar = Bar(
                bucket.start_us,
                bucket.end_us,
                coverage,
                reasons,
                *((Decimal(v) / scale for v in price) if price else (None,) * 4),
            )
            result.append(
                FxBar(
                    bar,
                    sum(b.tick_count for b in inside) if price else None,
                    min((b.spread for b in inside), default=None) if price else None,
                    len(minutes),
                    len(inside),
                )
            )
        return result


@contextmanager
def reader(root: Path) -> Iterator[Reader]:
    value = Reader(root)
    try:
        yield value
    finally:
        value.close()


def verify(root: Path) -> dict[str, object]:
    """Recompute every revision manifest and re-check stored bar invariants."""
    with closing(_connect(root, write=False)) as db:
        revisions = db.execute(
            "SELECT r.revision_id, r.series_id, r.source_order, r.manifest_sha256, r.rows, "
            "s.profile_json FROM revisions r JOIN series s USING(series_id) ORDER BY source_order"
        ).fetchall()
        failures: list[str] = []
        for revision_id, series_id, order, manifest, rows, payload in revisions:
            data = json.loads(payload)
            profile = Profile(data["symbol"], data["server"], data["digits"], data["version"])
            if profile.series_id != series_id:
                failures.append(f"{revision_id}:series")
                continue
            if _manifest(db, profile, order) != (manifest, rows):
                failures.append(f"{revision_id}:manifest")
        invalid = db.execute(
            "SELECT COUNT(*) FROM bars WHERE NOT (0 < low AND low <= open AND low <= close "
            "AND open <= high AND close <= high AND tick_count >= 1 AND spread >= 0 "
            "AND time_us % ? = 0)",
            [MINUTE_US],
        ).fetchone()[0]
        if invalid:
            failures.append(f"bars:{invalid}")
    return {"pass": not failures, "revisions": len(revisions), "failures": failures}


def summary(bars: Sequence[FxBar]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for item in bars:
        key = "complete" if item.bar.coverage == Coverage.COMPLETE else item.bar.reasons
        counts[key] = counts.get(key, 0) + 1
    return counts


def main(argv: Sequence[str] | None = None) -> None:
    """Operator CLI: import one MT5 export, or verify the store. Prints a JSON receipt."""
    import argparse
    import sys

    parser = argparse.ArgumentParser(prog="fx_m1")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("ingest")
    run.add_argument("--root", type=Path, required=True)
    run.add_argument("--file", type=Path, required=True)
    run.add_argument("--symbol", choices=sorted(FX), required=True)
    run.add_argument("--server", choices=sorted(SERVER_ZONES), required=True)
    check = commands.add_parser("verify")
    check.add_argument("--root", type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.command == "ingest":
            result = ingest(args.root, args.file, Profile.mt5(args.symbol, args.server))
        else:
            result = verify(args.root)
    except (ValueError, OSError, sqlite3.Error) as exc:
        print(json.dumps({"status": "failed", "reason": str(exc)}))
        sys.exit(1)
    print(json.dumps(result, sort_keys=True))
    if result.get("pass") is False:
        sys.exit(1)
