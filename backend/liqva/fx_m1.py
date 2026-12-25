"""MT5 M1 Bid bar exports: strict decoder, append-only store and completed FX bars.

Bars are the broker's Bid OHLC per server minute. Tick counts are not traded volume, so
volume/delta stay unavailable. Server time is converted to UTC through a pinned zone
verified per server; the broker session is checked against New York 17:00.
"""

from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from bisect import bisect_left
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
from typing import Literal
import uuid

from liqva.domain import Coverage
from liqva.domain.indicators import Bar
from liqva.domain.v2 import CALENDAR_TIMEFRAMES, FX, FX_MONTH, FX_WEEK, Instrument, TimeRange
from liqva.fx_calendar import local_us, zone_info
from liqva.ownership import owner

FORMAT = "mt5-m1-bars-csv-v1"
FAMILY = "fx-m1-bid-v1"
STORE = "fx-m1-store-v1"
DATABASE = "fx-m1.sqlite3"
HEADER = "<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\t<VOL>\t<SPREAD>"
# Data quality is read-time and versioned: changing a rule never rewrites stored bars.
GAP_RULE = "fx-gap-rule-v1"
MARKET_CALENDAR = "fx-market-calendar-v1"
MINUTE_US = 60_000_000
HOUR_US = 60 * MINUTE_US
MAX_FILE = 32 * 1024**2
MAX_ROWS = 600_000  # > one year of minutes
MAX_OUTPUT_BARS = 20_480
MAX_RANGE_US = 400 * 86_400_000_000
UTC_TIMEFRAMES = (60, 300, 900, 3_600)
# Parts of the FX day, from New York 17:00. Eight hours are offered to hypotheses only.
SESSION_TIMEFRAMES = (14_400, 28_800)
NO_VOLUME = "fx_quote_bars_no_executed_volume"
# Market layer (any provider): daily rollover around 17:00 New York, when liquidity
# providers pause and minutes without ticks are normal; full market closures, as the FX day
# that ends 17:00 New York on these dates.
ROLLOVER_WINDOW_MINUTES = (-10, 30)
CLOSED_FX_DAYS = ((12, 25), (1, 1))
# Outside rollover a missing run is "no ticks" only if that is plausible at the local tick
# rate: expected ticks lambda*k <= ln(10^6), i.e. P(no tick) >= 1e-6. Exact: 13.8155.
PLAUSIBLE_TICKS = Fraction(138_155, 10_000)
# Every observed minute has at least one tick. Longer runs cannot pass plausibility.
MAX_PLAUSIBLE_MINUTES = int(PLAUSIBLE_TICKS)
NEIGHBOUR_MINUTES = 10
# A source covers the session edge if its first/last bar is this close to it.
EDGE_TOLERANCE_MINUTES = 30
# Import skips a server's stray quotes in a holiday closure; more than this in one closure
# looks like a wrong server time zone, so the file is refused.
MAX_CLOSURE_ROWS = 120
# A setup with a long life looks through missing quotes this long; a longer gap is unusable.
SHORT_GAP_MINUTES = 5
QUOTED_BARS = "fx-quoted-bars-v1"
# A day, a week or a month of such a setup may lose this share of its trading minutes to
# longer gaps, and this many minutes before its first quote and after its last one.
CALENDAR_LOSS = 200
CALENDAR_EDGE_MINUTES = 15
CALENDAR_BARS = "fx-calendar-bars-v1"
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
class Server:
    """Provider layer: one record per server, verified on its data before it is listed."""

    zone: str
    week_open: str  # "server_midnight": the later of market open and server Monday 00:00
    tick_counts: bool  # whether bars carry tick counts for the plausibility test
    verified: str  # receipt of the time-zone, week-edge and holiday check

    def __post_init__(self) -> None:
        if self.week_open not in ("market", "server_midnight") or not self.verified:
            raise ValueError("unsupported_fx_server")


SERVERS = {
    "MetaQuotes-Demo": Server(
        "Europe/Athens",
        "server_midnight",
        True,
        "documents/07-Implementation/FX-M1-01A.md",
    ),
}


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
            or self.server not in SERVERS
            or self.digits != (3 if self.symbol.endswith("JPY") else 5)
            or self.version != FORMAT
            or self.basis != "bid"
        ):
            raise ValueError("unsupported_fx_m1_profile")

    @classmethod
    def mt5(cls, symbol: str, server: str) -> "Profile":
        return cls(symbol, server, 3 if symbol.endswith("JPY") else 5)

    @property
    def source(self) -> Server:
        return SERVERS[self.server]

    @property
    def zone(self) -> str:
        return self.source.zone

    @property
    def instrument(self) -> Instrument:
        return Instrument.forex(self.symbol, "mt5")

    @property
    def pip_points(self) -> int:
        """Whole points of the price in one pip."""
        points = self.instrument.pip.scaleb(self.digits)
        assert points == int(points) > 0
        return int(points)

    def payload(self) -> dict[str, object]:
        return {
            "family": FAMILY,
            "instrument": self.instrument.payload(),
            "server_profile": asdict(self.source),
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


Broken = Literal["gap", "not_loaded"]
Followed = tuple[list[M1Bar], list[tuple[int, Broken]]]


def astuple_bar(bar: M1Bar) -> tuple[int, ...]:
    return (bar.time_us, bar.open, bar.high, bar.low, bar.close, bar.tick_count, bar.spread)


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def _row_pattern(digits: int) -> re.Pattern[str]:
    price = rf"([0-9]{{1,4}}\.[0-9]{{{digits}}})"
    return re.compile(
        r"([0-9]{4})\.([0-9]{2})\.([0-9]{2})\t([0-9]{2}):([0-9]{2}):00"
        rf"\t{price}\t{price}\t{price}\t{price}\t([0-9]{{1,9}})\t([0-9]{{1,18}})\t([0-9]{{1,6}})",
        re.ASCII,
    )


def decode(data: bytes, profile: Profile) -> tuple[M1Bar, ...]:
    """Whole-file, fail-closed decode of one MT5 'Export Bars' M1 file."""
    return _decode(data, profile)[0]


def _decode(data: bytes, profile: Profile) -> tuple[tuple[M1Bar, ...], int]:
    """Bars and the number of rows with a nonzero <VOL>, whose value is checked and dropped."""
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
    volume_rows = 0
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
        ticks, spread = int(match.group(10)), int(match.group(12))
        if not (0 < lo <= min(o, c) and max(o, c) <= hi) or ticks < 1:
            raise ValueError(f"mt5_bar_invalid:{number}")
        if time_us <= previous:
            raise ValueError(f"mt5_time_order:{number}")
        previous = time_us
        volume_rows += int(match.group(11)) != 0
        bars.append(M1Bar(time_us, o, hi, lo, c, ticks, spread))
    return tuple(bars), volume_rows


def _utc(value: int) -> datetime:
    return datetime(1970, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=value)


def _ny(day: date, hour: int = 17) -> int:
    return local_us(datetime(day.year, day.month, day.day, hour), "America/New_York")


def _closures(interval: TimeRange) -> list[TimeRange]:
    years = range(_utc(interval.start_us).year - 1, _utc(interval.end_us).year + 2)
    return [
        TimeRange(_ny(date(year, month, day) - timedelta(days=1)), _ny(date(year, month, day)))
        for year in years
        for month, day in CLOSED_FX_DAYS
    ]


def sessions(profile: Profile, interval: TimeRange) -> tuple[TimeRange, ...]:
    """Broker trading spans intersecting interval.

    The week closes Friday 17:00 New York and opens Sunday 17:00 New York; a server with
    week_open "server_midnight" opens at the later of that and its own Monday 00:00 (an
    hour after the market while US and EU summer time differ). Market closures are cut out.
    """
    first = _utc(interval.start_us).astimezone(zone_info("America/New_York")).date()
    first -= timedelta(days=7)
    sunday = first + timedelta(days=(6 - first.weekday()) % 7)
    weeks = []
    while True:
        open_us = _ny(sunday)
        if profile.source.week_open == "server_midnight":
            monday = sunday + timedelta(days=1)
            open_us = max(
                open_us, local_us(datetime(monday.year, monday.month, monday.day), profile.zone)
            )
        if open_us >= interval.end_us:
            break
        weeks.append(TimeRange(open_us, _ny(sunday + timedelta(days=5))))
        sunday += timedelta(days=7)
    closures = _closures(interval)
    result = []
    for week in weeks:
        pieces = [(week.start_us, week.end_us)]
        for closed in closures:
            pieces = [
                piece
                for start, end in pieces
                for piece in (
                    (start, min(end, closed.start_us)),
                    (max(start, closed.end_us), end),
                )
                if piece[0] < piece[1]
            ]
        for start, end in pieces:
            start, end = max(start, interval.start_us), min(end, interval.end_us)
            if start < end:
                result.append(TimeRange(start, end))
    return tuple(result)


def _context(profile: Profile, interval: TimeRange) -> tuple[TimeRange, ...]:
    """Whole sessions touching interval: quality never depends on where a request starts."""
    week = 8 * 86_400_000_000
    around = sessions(profile, TimeRange(max(0, interval.start_us - week), interval.end_us + week))
    return tuple(s for s in around if s.start_us < interval.end_us and interval.start_us < s.end_us)


def coverage(profile: Profile, first_us: int, end_us: int) -> tuple[int, int]:
    """Span a source covers: its bars, stretched to a session edge it nearly reaches.

    An export starting at the week's open or ending at its close may lack edge minutes only
    because they had no ticks; the stretched minutes are still classified like any other.
    """
    tolerance = EDGE_TOLERANCE_MINUTES * MINUTE_US
    for span in _context(profile, TimeRange(first_us, end_us)):
        if span.start_us <= first_us < span.end_us and first_us - span.start_us <= tolerance:
            first_us = span.start_us
        if span.start_us < end_us <= span.end_us and span.end_us - end_us <= tolerance:
            end_us = span.end_us
    return first_us, end_us


def _rollover_limit(start_us: int) -> int:
    """Latest possible quiet rollover end, or start_us outside the window."""
    day = _utc(start_us).astimezone(zone_info("America/New_York")).date()
    low, high = ROLLOVER_WINDOW_MINUTES
    for offset in (-1, 0, 1):
        anchor = _ny(day + timedelta(days=offset))
        limit = anchor + high * MINUTE_US
        if anchor + low * MINUTE_US <= start_us < limit:
            return limit
    return start_us


def _plausible(profile: Profile, run: list[int], neighbours: list[list[M1Bar]]) -> bool:
    """Is a run of k missing minutes plausible as "no ticks" at the local tick rate?

    The rate is the higher mean tick count of the neighbour minutes before and after the run
    (when in doubt, a gap),
    within its session and loaded data. Without tick counts or neighbours: not plausible.
    """
    if not profile.source.tick_counts:
        return False
    sides = [side for side in neighbours if side]
    if not sides:
        return False
    rate = max(Fraction(sum(b.tick_count for b in side), len(side)) for side in sides)
    return rate * len(run) <= PLAUSIBLE_TICKS


def day_starts(start_us: int, end_us: int) -> list[int]:
    """Every 17:00 New York from the day before a moment to the first one after the end."""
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


def _begins(day: date, timeframe_s: int) -> bool:
    """Whether a candle of the calendar begins at 17:00 New York of this date."""
    if timeframe_s == FX_WEEK:
        return day.weekday() == 6
    # A month has the FX days that close in it, so it begins on the last date before it.
    return timeframe_s != FX_MONTH or (day + timedelta(days=1)).day == 1


def calendar_edges(start_us: int, end_us: int, timeframe_s: int) -> list[int]:
    """Edges of days, weeks or months: from the last one at or before start to the first after end.

    They are New York 17:00 whatever the server, the season and the holidays are.
    """
    day = _utc(start_us).astimezone(zone_info("America/New_York")).date()
    while not _begins(day, timeframe_s) or _ny(day) > start_us:
        day -= timedelta(days=1)
    edges = [_ny(day)]
    while edges[-1] <= end_us:
        day += timedelta(days=1)
        if _begins(day, timeframe_s):
            edges.append(_ny(day))
    return edges


def buckets(interval: TimeRange, timeframe_s: int) -> tuple[TimeRange, ...]:
    """Exact bar grid; the request must start and end on grid boundaries."""
    if interval.end_us - interval.start_us > MAX_RANGE_US or interval.start_us >= interval.end_us:
        raise ValueError("fx_bar_bounds")
    step = timeframe_s * 1_000_000
    if timeframe_s in UTC_TIMEFRAMES:
        if interval.start_us % step or interval.end_us % step:
            raise ValueError("fx_bar_bounds")
        if (interval.end_us - interval.start_us) // step > MAX_OUTPUT_BARS:
            raise ValueError("fx_bar_limit")
        edges = list(range(interval.start_us, interval.end_us + 1, step))
    elif timeframe_s in SESSION_TIMEFRAMES or timeframe_s in CALENDAR_TIMEFRAMES:
        if timeframe_s in CALENDAR_TIMEFRAMES:
            edges = calendar_edges(interval.start_us, interval.end_us, timeframe_s)
        else:
            days = day_starts(interval.start_us, interval.end_us)
            edges = [e for begin, end in zip(days, days[1:]) for e in range(begin, end, step)]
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


def close_at_or_after(value: int, timeframe_s: int) -> int:
    """First grid boundary at or after value, including New York DST transitions."""
    step = timeframe_s * 1_000_000
    if timeframe_s in UTC_TIMEFRAMES:
        return (value + step - 1) // step * step
    if timeframe_s in CALENDAR_TIMEFRAMES:
        previous, following = calendar_edges(value, value, timeframe_s)
        return previous if value == previous else following
    previous, following = day_starts(value, value)[-2:]
    return min(previous + (value - previous + step - 1) // step * step, following)


def close_at_or_before(value: int, timeframe_s: int) -> int:
    """Last grid boundary at or before value; the last candle of a clock-change day is short."""
    step = timeframe_s * 1_000_000
    if timeframe_s in UTC_TIMEFRAMES:
        return value // step * step
    if timeframe_s in CALENDAR_TIMEFRAMES:
        return calendar_edges(value, value, timeframe_s)[0]
    previous = day_starts(value, value)[-2]
    return previous + (value - previous) // step * step


@dataclass(frozen=True)
class FxBar:
    bar: Bar
    tick_count: int | None
    min_spread_points: int | None
    session_minutes: int
    present_minutes: int
    missing_minutes: int  # gap or not loaded: input for the consumer's tolerance policy
    # When the bar's coverage became final. Classifying a missing run needs its end and the
    # tick rate after it, which can lie past end_us: causal consumers must not use the bar
    # before this time.
    available_at_us: int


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
    # Source spans define what is loaded, so they are part of what a revision pins.
    for row in db.execute(
        "SELECT source_order,sha256,first_us,end_us FROM sources "
        "WHERE series_id=? AND source_order<=? ORDER BY source_order",
        [profile.series_id, source_order],
    ):
        hasher.update(("source," + ",".join(map(str, row))).encode() + b"\n")
    return hasher.hexdigest(), rows


def _outside_sessions(profile: Profile, times: Sequence[int]) -> list[int]:
    """Minutes with quotes where the market calendar or the server says it is closed."""
    if not times:
        return []
    spans = sessions(profile, TimeRange(min(times), max(times) + MINUTE_US))
    starts = [span.start_us for span in spans]
    result = []
    for value in times:
        index = bisect_left(starts, value + 1) - 1
        if index < 0 or not spans[index].start_us <= value < spans[index].end_us:
            result.append(value)
    return result


def _price(value: int, digits: int) -> Decimal:
    """Exact Decimal of an integer price in points, independent of the ambient context."""
    return Decimal((0, tuple(int(c) for c in str(value)), -digits))


def _read_source(path: Path) -> bytes:
    with path.open("rb") as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > MAX_FILE:
            raise ValueError("mt5_file_link_or_limit")
        data = handle.read(MAX_FILE + 1)
    if len(data) > MAX_FILE:
        raise ValueError("mt5_file_limit")
    return data


def _drop_holiday_quotes(profile: Profile, bars: tuple[M1Bar, ...]) -> tuple[M1Bar, ...]:
    """Bars without stray quotes in holiday closures; any other closed minute refuses the file.

    A closure is one FX day. Its minutes that the week leaves closed anyway (a weekend, or
    before the server's week opens) are not the holiday's.
    """
    outside = _outside_sessions(profile, [bar.time_us for bar in bars])
    if not outside:
        return bars
    holiday: set[int] = set()
    for closed in _closures(TimeRange(outside[0], outside[-1] + MINUTE_US)):
        day = _utc(closed.end_us).astimezone(zone_info("America/New_York")).date()
        if day.weekday() > 4:
            continue
        start_us = closed.start_us
        if day.weekday() == 0 and profile.source.week_open == "server_midnight":
            midnight = local_us(datetime(day.year, day.month, day.day), profile.zone)
            start_us = max(start_us, midnight)
        rows = [value for value in outside if start_us <= value < closed.end_us]
        if len(rows) > MAX_CLOSURE_ROWS:
            raise ValueError(f"fx_m1_quotes_in_closed_session:{rows[0]}")
        holiday.update(rows)
    refused = [value for value in outside if value not in holiday]
    kept = tuple(bar for bar in bars if bar.time_us not in holiday)
    if refused or not kept:
        raise ValueError(f"fx_m1_quotes_in_closed_session:{(refused or outside)[0]}")
    return kept


def ingest(root: Path, file: Path, profile: Profile) -> dict[str, object]:
    """Append one export as a new revision; identical overlap is accepted, changes are not.

    Stray quotes in holiday closures are counted in closed_rows and not stored.
    Volume is never stored; volume_rows counts the file's rows where it was not zero.
    """
    data = _read_source(file)
    sha = hashlib.sha256(data).hexdigest()
    decoded, volume_rows = _decode(data, profile)
    bars = _drop_holiday_quotes(profile, decoded)
    closed_rows = len(decoded) - len(bars)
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
                return {
                    "status": "unchanged",
                    "series_id": series_id,
                    "source_sha256": sha,
                    "closed_rows": closed_rows,
                    "volume_rows": volume_rows,
                }
            order = db.execute("SELECT COALESCE(MAX(source_order),0)+1 FROM sources").fetchone()[0]
            db.execute(
                "INSERT INTO sources VALUES(?,?,?,?,?,?,?)",
                [
                    order,
                    series_id,
                    sha,
                    len(data),
                    len(decoded),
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
        "source_rows": len(decoded),
        "closed_rows": closed_rows,
        "volume_rows": volume_rows,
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

    def files(self) -> set[tuple[str, str]]:
        """The series and the SHA-256 of every imported file."""
        return set(self._db.execute("SELECT series_id, sha256 FROM sources"))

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

    def check_manifest(self, revision: Revision) -> None:
        if _manifest(self._db, revision.profile, revision.source_order) != (
            revision.manifest_sha256,
            revision.rows,
        ):
            raise ValueError("fx_m1_manifest_mismatch")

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

    def quality(self, revision: Revision, interval: TimeRange) -> list[tuple[TimeRange, str]]:
        _, status, _ = minute_statuses(
            revision.profile,
            interval,
            self.loaded(revision),
            lambda bounds: self.minutes(revision, bounds),
        )
        return minute_quality(interval, status)

    def completed(
        self, revision: Revision, interval: TimeRange, timeframe_s: int, *, study: bool = False
    ) -> list[FxBar]:
        return completed_bids(
            revision.profile,
            interval,
            timeframe_s,
            *minute_statuses(
                revision.profile,
                interval,
                self.loaded(revision),
                lambda bounds: self.minutes(revision, bounds),
                stable_release=study,
            ),
            study=study,
        )

    def quoted(self, revision: Revision, interval: TimeRange, timeframe_s: int) -> list[FxBar]:
        return quoted_bids(
            revision.profile,
            interval,
            timeframe_s,
            *minute_statuses(
                revision.profile,
                interval,
                self.loaded(revision),
                lambda bounds: self.minutes(revision, bounds),
                stable_release=True,
            ),
        )

    def followed(self, revision: Revision, interval: TimeRange) -> Followed:
        return followed_minutes(
            interval,
            *minute_statuses(
                revision.profile,
                interval,
                self.loaded(revision),
                lambda bounds: self.minutes(revision, bounds),
                stable_release=True,
            ),
        )


def minute_statuses(
    profile: Profile,
    interval: TimeRange,
    loaded: Sequence[TimeRange],
    load_minutes: Callable[[TimeRange], Iterator[M1Bar]],
    *,
    stable_release: bool = False,
) -> tuple[dict[int, M1Bar], dict[int, str], dict[int, int]]:
    """Per session minute of the whole sessions touching interval (GAP_RULE).

    complete: bar present; not_loaded: outside imported sources; quiet: missing inside
    the rollover window, or plausible as no ticks at the local rate; gap: otherwise.
    Also returns, per missing minute, when its status became final.
    Study waits through the observation window even at the end of a source piece.
    """
    if (
        interval.start_us % MINUTE_US
        or interval.end_us % MINUTE_US
        or not 0 < interval.end_us - interval.start_us <= MAX_RANGE_US
    ):
        raise ValueError("fx_bar_bounds")
    context = _context(profile, interval)
    low = min([interval.start_us, *(s.start_us for s in context)])
    high = max([interval.end_us, *(s.end_us for s in context)])
    present = {bar.time_us: bar for bar in load_minutes(TimeRange(low, high))}
    final: dict[int, int] = {}
    status: dict[int, str] = {}
    for span in context:
        pieces = [
            TimeRange(max(s.start_us, span.start_us), min(s.end_us, span.end_us))
            for s in loaded
            if s.start_us < span.end_us and span.start_us < s.end_us
        ]
        for minute in range(span.start_us, span.end_us, MINUTE_US):
            status[minute] = "not_loaded"
        for piece in pieces:
            minutes = range(piece.start_us, piece.end_us, MINUTE_US)
            run: list[int] = []
            for minute in [*minutes, piece.end_us]:
                if minute < piece.end_us and minute not in present:
                    run.append(minute)
                    continue
                if minute < piece.end_us:
                    status[minute] = "complete"
                if not run:
                    continue
                start = run[0]
                end = run[-1] + MINUTE_US
                rollover_limit = _rollover_limit(start)
                last_quiet_end = max(rollover_limit, start + MAX_PLAUSIBLE_MINUTES * MINUTE_US)
                if end <= rollover_limit:
                    quiet = True
                    known = min(piece.end_us, end + MINUTE_US)
                elif end > last_quiet_end:
                    # This missing minute rules out both paths to quiet, even if the
                    # outage continues. No subsequent tick rate can change the result.
                    quiet = False
                    known = last_quiet_end + MINUTE_US
                else:
                    before = [
                        present[m]
                        for m in range(start - NEIGHBOUR_MINUTES * MINUTE_US, start, MINUTE_US)
                        if m >= piece.start_us and m in present
                    ]
                    after = [
                        present[m]
                        for m in range(end, end + NEIGHBOUR_MINUTES * MINUTE_US, MINUTE_US)
                        if m < piece.end_us and m in present
                    ]
                    quiet = _plausible(profile, run, [before, after])
                    limit = span.end_us if stable_release else piece.end_us
                    known = min(limit, end + NEIGHBOUR_MINUTES * MINUTE_US)
                if (
                    stable_release
                    and end < span.end_us
                    and minute == piece.end_us
                    and end <= last_quiet_end
                ):
                    # No following minute confirmed the end of this run. Wait
                    # through the latest possible quiet decision in this session.
                    latest = max(
                        rollover_limit + MINUTE_US,
                        start + (MAX_PLAUSIBLE_MINUTES + NEIGHBOUR_MINUTES) * MINUTE_US,
                    )
                    known = min(span.end_us, latest)
                for missing in run:
                    status[missing] = "quiet" if quiet else "gap"
                    final[missing] = known
                run = []
    if set(present) - set(status):
        raise ValueError("fx_m1_quotes_in_closed_session")
    return present, status, final


def minute_quality(interval: TimeRange, status: dict[int, str]) -> list[tuple[TimeRange, str]]:
    """Retrospective minute spans: complete, quiet, gap, not_loaded or declared_closed."""
    result: list[tuple[TimeRange, str]] = []
    for minute in range(interval.start_us, interval.end_us, MINUTE_US):
        kind = status.get(minute, "declared_closed")
        if result and result[-1][1] == kind and result[-1][0].end_us == minute:
            result[-1] = (TimeRange(result[-1][0].start_us, minute + MINUTE_US), kind)
        else:
            result.append((TimeRange(minute, minute + MINUTE_US), kind))
    return result


def completed_bids(
    profile: Profile,
    interval: TimeRange,
    timeframe_s: int,
    present: dict[int, M1Bar],
    status: dict[int, str],
    final: dict[int, int],
    *,
    study: bool = False,
) -> list[FxBar]:
    """Bid bars on the exact grid.

    complete: every session minute traded or quiet (quiet minutes do not move OHLC);
    recovered: only quiet minutes, flat at the session's previous close;
    excluded: closed, or quiet before the session's first tick;
    unknown: a gap or data that is not loaded.
    Study permits small interior gaps. Both modes use the same causal availability.
    """
    grid = buckets(interval, timeframe_s)
    digits = profile.digits
    context = _context(profile, interval)
    times = sorted(present)
    result = []
    for bucket in grid:
        minutes = [m for m in range(bucket.start_us, bucket.end_us, MINUTE_US) if m in status]
        kinds = {status[m] for m in minutes}
        inside = [present[m] for m in minutes if m in present]
        missing = sum(status[m] in ("gap", "not_loaded") for m in minutes)
        partial = (
            study
            and 0 < missing <= len(minutes) // 200
            and minutes[0] in present
            and minutes[-1] in present
            and "not_loaded" not in kinds
        )
        price: tuple[int, int, int, int] | None = None
        if not minutes:
            coverage, reasons = Coverage.EXCLUDED, "declared_closed"
        elif "not_loaded" in kinds:
            coverage, reasons = Coverage.UNKNOWN, "not_loaded"
        elif "gap" in kinds and not partial:
            coverage, reasons = Coverage.UNKNOWN, "gap"
        elif inside:
            coverage = Coverage.COMPLETE
            reasons = "fx_partial_observed_extrema" if partial else ""
            price = (
                inside[0].open,
                max(b.high for b in inside),
                min(b.low for b in inside),
                inside[-1].close,
            )
        elif (close := _previous_close(context, times, present, minutes[0])) is not None:
            coverage, reasons = Coverage.RECOVERED, "no_ticks_flat"
            price = (close, close, close, close)
        else:
            coverage, reasons = Coverage.EXCLUDED, "no_ticks"
        bar = Bar(
            bucket.start_us,
            bucket.end_us,
            coverage,
            reasons,
            *((_price(v, digits) for v in price) if price else (None,) * 4),
        )
        result.append(
            FxBar(
                bar,
                sum(b.tick_count for b in inside) if price else None,
                min((b.spread for b in inside), default=None) if price else None,
                len(minutes),
                len(inside),
                missing,
                max([bucket.end_us, *(final.get(m, 0) for m in minutes)]),
            )
        )
    return result


def _missing_runs(
    present: dict[int, M1Bar], status: dict[int, str], final: dict[int, int]
) -> dict[int, tuple[int, bool]]:
    """Per missing minute: when what it does to its bar is known, and whether its gap is long.

    A run of missing minutes is measured whole and ends with its session. Up to the short
    limit it does not matter whether it is quiet or a gap, so its end is enough to know;
    a longer one waits for the class given by GAP_RULE.
    """
    found: dict[int, tuple[int, bool]] = {}
    for start in final:
        if start in found:
            continue
        end = start + MINUTE_US
        while end in final:
            end += MINUTE_US
        known, long_gap = final[start], False
        if end - start > SHORT_GAP_MINUTES * MINUTE_US:
            long_gap = status[start] == "gap"
        elif end in present:
            known = end + MINUTE_US
        elif end not in status:
            known = end
        found.update(dict.fromkeys(range(start, end, MINUTE_US), (known, long_gap)))
    return found


def followed_minutes(
    interval: TimeRange,
    present: dict[int, M1Bar],
    status: dict[int, str],
    final: dict[int, int],
) -> Followed:
    """Quoted minutes of an interval, and where long gaps and data that is not loaded begin."""
    runs = _missing_runs(present, status, final)
    breaks: list[tuple[int, Broken]] = []
    before: tuple[int, Broken | None] = -1, None
    for minute, state in status.items():
        if not interval.start_us <= minute < interval.end_us:
            continue
        kind: Broken | None = None
        if state == "not_loaded":
            kind = "not_loaded"
        elif minute in runs and runs[minute][1]:
            kind = "gap"
        if kind is not None and before != (minute, kind):
            breaks.append((minute, kind))
        before = minute + MINUTE_US, kind
    bars = [bar for at, bar in present.items() if interval.start_us <= at < interval.end_us]
    return bars, breaks


def _quoted_bar(
    profile: Profile,
    bucket: TimeRange,
    minutes: Sequence[int],
    inside: Sequence[M1Bar],
    coverage: Coverage,
    reasons: str,
    missing: int,
    known_us: int,
) -> FxBar:
    """A bar of the quotes there are; only a complete one has prices."""
    price: tuple[int, int, int, int] | None = None
    if coverage == Coverage.COMPLETE:
        price = (
            inside[0].open,
            max(b.high for b in inside),
            min(b.low for b in inside),
            inside[-1].close,
        )
    return FxBar(
        Bar(
            bucket.start_us,
            bucket.end_us,
            coverage,
            reasons,
            *((_price(v, profile.digits) for v in price) if price else (None,) * 4),
        ),
        sum(b.tick_count for b in inside) if price else None,
        min(b.spread for b in inside) if price else None,
        len(minutes),
        len(inside),
        missing,
        max(bucket.end_us, known_us),
    )


def quoted_bids(
    profile: Profile,
    interval: TimeRange,
    timeframe_s: int,
    present: dict[int, M1Bar],
    status: dict[int, str],
    final: dict[int, int],
) -> list[FxBar]:
    """Bid bars of whatever was quoted, for setups that wait through silence.

    complete: at least one quote and no minute of a long gap;
    excluded: closed, or no quote at all, only quiet minutes and short gaps;
    unknown: a minute of a long gap or of data that is not loaded.
    Here missing_minutes are the minutes that made the bar unknown. A bar is available when
    its kind can no longer change, whatever comes next.
    Days, weeks and months have a rule of their own: see `_calendar_bar`.
    """
    runs = _missing_runs(present, status, final)
    result = []
    for bucket in buckets(interval, timeframe_s):
        minutes = [m for m in range(bucket.start_us, bucket.end_us, MINUTE_US) if m in status]
        if timeframe_s in CALENDAR_TIMEFRAMES:
            result.append(_calendar_bar(profile, bucket, minutes, present, runs))
            continue
        inside = [present[m] for m in minutes if m in present]
        missing = [runs[m] for m in minutes if m in runs]
        absent = len(minutes) - len(inside) - len(missing)
        gaps = [known for known, long_gap in missing if long_gap]
        known = bucket.end_us
        if not minutes:
            coverage, reasons = Coverage.EXCLUDED, "declared_closed"
        elif absent:
            coverage, reasons = Coverage.UNKNOWN, "not_loaded"
        elif gaps:
            coverage, reasons, known = Coverage.UNKNOWN, "gap", min(gaps)
        else:
            known = max((known for known, _ in missing), default=known)
            coverage, reasons = Coverage.EXCLUDED, "no_quotes"
            if inside:
                coverage, reasons = Coverage.COMPLETE, ""
        lost = absent or len(gaps)
        result.append(_quoted_bar(profile, bucket, minutes, inside, coverage, reasons, lost, known))
    return result


def _calendar_bar(
    profile: Profile,
    bucket: TimeRange,
    minutes: Sequence[int],
    present: Mapping[int, M1Bar],
    runs: Mapping[int, tuple[int, bool]],
) -> FxBar:
    """A day, a week or a month: a few lost minutes do not spoil so long a candle.

    complete: long gaps take no more than the allowed share of its trading minutes, and
    trading began and ended with quotes, whatever the class of the minutes without them;
    excluded: closed; unknown: a minute that is not loaded, or anything else.
    """
    quoted = [m for m in minutes if m in present]
    inside = [present[m] for m in quoted]
    missing = Counter(runs[m] for m in minutes if m in runs)
    absent = len(minutes) - len(quoted) - missing.total()
    coverage, reasons, lost, known = Coverage.UNKNOWN, "gap", 0, bucket.end_us
    if not minutes:
        coverage, reasons = Coverage.EXCLUDED, "declared_closed"
    elif absent:
        reasons, lost = "not_loaded", absent
    elif (
        quoted
        and bisect_left(minutes, quoted[0]) <= CALENDAR_EDGE_MINUTES
        and len(minutes) - 1 - bisect_left(minutes, quoted[-1]) <= CALENDAR_EDGE_MINUTES
    ):
        allowed = len(minutes) // CALENDAR_LOSS
        lost, known = _settled(bucket.end_us, allowed, missing)
        if lost <= allowed:
            coverage, reasons = Coverage.COMPLETE, ""
    return _quoted_bar(profile, bucket, minutes, inside, coverage, reasons, lost, known)


def _settled(end_us: int, allowed: int, missing: Mapping[tuple[int, bool], int]) -> tuple[int, int]:
    """Minutes of long gaps known by the moment when no later minute can change the verdict."""
    at, certain, pending = end_us, 0, sum(missing.values())
    for (known, long_gap), minutes in sorted(missing.items()):
        if known > at and (certain > allowed or certain + pending <= allowed):
            break
        at = max(at, known)
        pending -= minutes
        certain += minutes * long_gap
    return certain, at


def _previous_close(
    context: Sequence[TimeRange], times: list[int], present: dict[int, M1Bar], minute: int
) -> int | None:
    """Close of the last traded minute before minute in the same session, if any."""
    index = bisect_left(times, minute) - 1
    if index < 0:
        return None
    for span in context:
        if span.start_us <= minute < span.end_us:
            return present[times[index]].close if times[index] >= span.start_us else None
    return None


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
        for series_id, payload in db.execute("SELECT series_id, profile_json FROM series"):
            data = json.loads(payload)
            profile = Profile(data["symbol"], data["server"], data["digits"], data["version"])
            times = [
                row[0]
                for row in db.execute("SELECT time_us FROM bars WHERE series_id=?", [series_id])
            ]
            closed = _outside_sessions(profile, times)
            if closed:
                failures.append(f"{series_id}:quotes_in_closed_session:{len(closed)}")
        invalid = db.execute(
            "SELECT COUNT(*) FROM bars WHERE NOT (0 < low AND low <= open AND low <= close "
            "AND open <= high AND close <= high AND tick_count >= 1 AND spread >= 0 "
            "AND time_us % ? = 0)",
            [MINUTE_US],
        ).fetchone()[0]
        if invalid:
            failures.append(f"bars:{invalid}")
    return {
        "pass": not failures,
        "revisions": len(revisions),
        "failures": failures,
        "quality_rules": [GAP_RULE, MARKET_CALENDAR],
    }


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
    run.add_argument("--server", choices=sorted(SERVERS), required=True)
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
