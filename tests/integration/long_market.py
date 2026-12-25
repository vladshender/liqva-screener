"""Six synthetic weeks around the New Year with everything a long wait can meet on its way."""

from dataclasses import replace
from datetime import datetime, timezone
from random import Random
from unittest.mock import patch
from uuid import UUID

from liqva import fx_m1, hypothesis_life
from liqva.domain import long_life
from liqva.domain.setups import SETUPS
from liqva.domain.v2 import TimeRange
from liqva.fx_calendar import zone_info
from liqva.fx_hours import TradingHours
from liqva.hypothesis_run import DAY, HypothesisRequest, pinned
from tests.integration.short_years import pin
from tests.unit import long_life_reference
from tests.unit.test_fx_m1 import EURUSD, MIN, us, write

_, _, FVG, SWEEP, *_ = SETUPS
START, END = us(2024, 12, 8, 22), us(2025, 1, 17, 22)
HOUR = 60 * MIN
# Not loaded: from Tuesday night to Wednesday morning.
HOLE = TimeRange(us(2024, 12, 17, 23, 40), us(2024, 12, 18, 6, 20))
CALM = us(2025, 1, 12, 22)  # A last week without long gaps: a period needs its coverage.


def busy(minute):
    """By day a missing minute is a gap; at night up to thirteen of them are silence."""
    return 6 <= minute // HOUR % 24 < 20


def missing():
    rng, gone = Random(20261223), set()
    # Gaps of five and six minutes, and long ones, at any place of a candle.
    for length, count in ((1, 60), (5, 40), (6, 25), (40, 4), (130, 2)):
        for _ in range(count):
            day = START + rng.randrange((END - START) // DAY) * DAY
            at = day + rng.randrange(9 * HOUR, 20 * HOUR, MIN)
            if length > 5 and at > CALM:
                continue
            gone |= set(range(at, at + length * MIN, MIN))
    for _ in range(120):  # Silence at night, in the rollover and at the edges of a session.
        at = START + rng.randrange((END - START) // DAY) * DAY + rng.randrange(0, 7 * HOUR, MIN)
        gone |= set(range(at, at + rng.randrange(1, 14) * MIN, MIN))
    for friday in (us(2024, 12, 13, 21, 57), us(2025, 1, 10, 21, 40)):
        gone |= set(range(friday, us(*_day(friday), 22), MIN))
    return gone


def _day(value):
    day = datetime.fromtimestamp(value // 1_000_000, timezone.utc)
    return day.year, day.month, day.day


def export(period, seed=1, skip=frozenset(), start=110_000, drift=lambda minute: 0):
    """One MT5 file of a random walk: few ticks at night, many by day."""
    rng, price, lines = Random(seed), start, [fx_m1.HEADER]
    for session in fx_m1.sessions(EURUSD, period):
        price += rng.randint(-60, 60)  # The market may open away from its last close.
        for minute in range(session.start_us, session.end_us, MIN):
            opening, price = price, price + rng.randint(-9, 9) + drift(minute)
            high = max(opening, price) + rng.randrange(4)
            low = min(opening, price) - rng.randrange(4)
            if minute in skip:
                continue
            values = "\t".join(
                f"{v // 100_000}.{v % 100_000:05d}" for v in (opening, high, low, price)
            )
            ticks = 50 if busy(minute) else 1
            lines.append(f"{wall(minute).decode()}:00\t{values}\t{ticks}\t0\t0")
    return ("\r\n".join(lines) + "\r\n").encode()


def store(tmp, *files):
    """Every revision has a known id, so the same files always give the same bytes of a run."""
    root = tmp / "fx-m1"
    for number, data in enumerate(files):
        with patch.object(fx_m1.uuid, "uuid4", return_value=UUID(int=number + 1)):
            fx_m1.ingest(root, write(tmp, f"{number}.csv", data), EURUSD)
    return root


def wall(value):
    """The time as an exported line begins."""
    moment = datetime.fromtimestamp(value // 1_000_000, timezone.utc)
    return f"{moment.astimezone(zone_info(EURUSD.zone)):%Y.%m.%d\t%H:%M}".encode()


def two_files(first_end=HOLE.start_us):
    """The whole period as two exports, usually with a hole between them."""
    skip = missing()
    lines = export(TimeRange(START, END), skip=skip).split(b"\r\n")
    header, rows = lines[0], [line for line in lines[1:] if line]

    parts = (
        [r for r in rows if r[:16] < wall(first_end)],
        [r for r in rows if r[:16] >= wall(HOLE.end_us)],
    )
    return [b"\r\n".join([header, *part]) + b"\r\n" for part in parts]


def request(root, zone, entry, start, end, **changes):
    values = {
        **pin(root, EURUSD),
        "start_us": str(start),
        "end_us": str(end),
        "direction": "long",
        "zone_tf_s": zone,
        "observation_tf_s": entry,
        **changes,
    }
    return HypothesisRequest.model_validate(values)


def candles(root, req, first):
    """Every candle of each timeframe from a moment to the end of the request."""
    end, grids = int(req.end_us), {}
    period = TimeRange(max(first, end - 4 * DAY), end)
    with pinned(root, req) as (ref, read):
        for tf in req.grids:
            part = hypothesis_life.Reading(read, ref, tf, first, period, 28 * DAY)
            grids[tf] = part.series, list(part)
    return grids


def evaluated(root, req, first, spec=None):
    """The mechanism on everything from a moment to the end of the request, and its input."""
    spec = spec or req.spec()
    hours = TradingHours(EURUSD, first)
    grids = candles(root, req, first)
    (series, rows), (zone_series, zones) = (
        grids[tf] for tf in (req.observation_tf_s, spec.formation_tf_s)
    )
    split = series is not zone_series

    def at(moment):
        return long_life.evaluate(
            spec,
            series,
            rows,
            hours,
            as_of_us=moment,
            zone_series=zone_series if split else None,
            zone_candles=zones if split else None,
        )

    return at, rows


def reference_rows(root, req, first):
    """The reference reads the same minutes itself."""
    end, grids = int(req.end_us), []
    with fx_m1.reader(root) as reader:
        revision = reader.revision(req.series_id, req.revision_id)
        span = TimeRange(first, end)
        present, status, final = fx_m1.minute_statuses(
            EURUSD,
            span,
            reader.loaded(revision),
            lambda bounds: reader.minutes(revision, bounds),
            stable_release=True,
        )
    quotes = {m: (b.open, b.high, b.low, b.close) for m, b in present.items()}
    for tf in (req.observation_tf_s, req.zone_tf_s):
        grid = TimeRange(fx_m1.close_at_or_before(first, tf), fx_m1.close_at_or_before(end, tf))
        if tf >= long_life_reference.DAY:
            days = (
                datetime.fromtimestamp(v // 1_000_000, timezone.utc).date() for v in (first, end)
            )
            edges = [e for e in long_life_reference.calendar(tf, *days) if first <= e <= end]
        elif tf <= 3600:
            edges = list(range(grid.start_us, grid.end_us + 1, tf * 1_000_000))
        else:
            edges = [grid.start_us, *(b.end_us for b in fx_m1.buckets(grid, tf))]
        long = tf >= long_life_reference.DAY
        grids.append(long_life_reference.read(edges, quotes, status, final, req.direction, long))
    return grids


def reference(rows, zones, spec, upto):
    ahead = [
        (s.start_us, s.end_us)
        for s in fx_m1.sessions(EURUSD, TimeRange(rows[0].start, rows[-1].end + 400 * DAY))
    ]
    kind = (
        long_life_reference.Fvg
        if spec.origin_kind == "hypothesis-zone"
        else (long_life_reference.Sweep)
    )
    return kind(rows, zones, ahead, spec, upto).paths()


def normalized(result, direction):
    """Events in the terms of the reference: integer points, Long, names by the pivot candle."""
    names = {e.candidate: e.event_time_us for e in result.events if e.previous is None}

    def points(price):
        value = int(price.scaleb(5))
        return value if direction == "long" else -value

    events = [
        (
            names[e.candidate],
            e.previous,
            e.state,
            e.reason,
            e.event_time_us,
            e.decision_us,
            e.deadline_us,
            None
            if e.target is None
            else (points(e.target.price), e.target.pivot_us, e.target.available_at_us),
            None if e.stop is None else points(e.stop),
            names.get(e.merged_into),
            e.gap_minutes,
        )
        for e in result.events
    ]
    pending = {names[c.candidate]: (c.phase, c.deadline_us) for c in result.censored}
    met = {names[key]: minutes for key, minutes in result.gap_minutes.items()}
    return events, pending, met


def tuned(spec):
    """More entries, and longer ones: narrower Swings, a shorter wick, a farther deadline."""
    spec = replace(spec, swing_left=1, swing_right=1, target_bars=300)
    return replace(spec, wick_denominator=50) if hasattr(spec, "wick_denominator") else spec
