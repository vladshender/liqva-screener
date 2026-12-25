"""The two conditions on hand-made candles: every edge that a recount would meet by chance."""

from dataclasses import replace
from decimal import Decimal as D
import json
from types import SimpleNamespace

import pytest

from liqva.domain.conditions import CONDITIONS
from liqva.domain.conditions.base import CONTEXT_TIMEFRAMES, EARLIER, View
from liqva.domain.setups import SETUPS
from liqva.domain.setups.base import CandlePrices
from liqva.domain.setups.long_life import Candle
from liqva.domain.v2 import FX_DAY, FX_MONTH, FX_WEEK, TimeRange
from liqva import fx_m1
from liqva.fx_hours import TradingHours
from liqva.hypothesis_context import look
from liqva.hypothesis_life import Place
from tests.unit.test_fx_m1 import EURUSD, MIN, us

HOUR = 60 * MIN
H4 = 4 * HOUR
DAY_US = 24 * HOUR
WEDNESDAY = us(2025, 1, 15, 22)
HOURS = TradingHours(EURUSD, WEDNESDAY)
LOST = {"n": "not_loaded", "g": "gap", "s": "silent", "c": "closed"}


def made(*rows, start=WEDNESDAY, step=H4, late=0):
    """Candles in a row: a letter for one without prices, a close, or low, high and close."""
    found = []
    for number, row in enumerate(rows):
        at = start + number * step
        prices = None
        if not isinstance(row, str):
            low, high, close = row if isinstance(row, tuple) else (row, row, row)
            prices = CandlePrices(D(close), D(high), D(low), D(close))
        kind = LOST[row] if prices is None else "quoted"
        found.append(Candle(at, at + step, at + step + late, kind, prices))
    return found


def mirrored(rows):
    def turned(p):
        return p and CandlePrices(200 - p.open, 200 - p.low, 200 - p.high, 200 - p.close)

    return [replace(row, prices=turned(row.prices)) for row in rows]


def asked(name, rows, bars, *, price=100, at=None, side="long", tf=14_400):
    price = D(price)
    if side == "short":
        rows, price = mirrored(rows), 200 - price
    decision = rows[-1].available_at_us if at is None else at
    view = View(rows, price, side, tf, bars, decision, HOURS)
    return CONDITIONS[name].state(view)


FORMED = [(98, 99, 99), (99, 104, 104), (101, 105, 104)]  # A zone from 99 to 101.
BEFORE = [
    (98, 99, 99)
] * 3  # They touch the first candle of the formation, so no other zone is there.
SIDES = pytest.mark.parametrize("side", ["long", "short"])


@SIDES
def test_the_edges_of_a_zone_belong_to_it(side):
    rows = made(*BEFORE, *FORMED, 104)
    for price, state in (
        (99, "match"),
        (101, "match"),
        ("98.99999", "other"),
        ("101.00001", "other"),
    ):
        told = asked("fvg_zone", rows, 3, price=price, side=side)
        assert told.state == state
        assert told.reason == ("in_zone" if state == "match" else "outside_zone")
        assert told.candles == tuple(rows[3:6] if side == "long" else mirrored(rows)[3:6])
        assert sorted(told.levels.values()) == [99, 101]


@SIDES
def test_a_zone_lives_to_the_end_of_its_last_candle(side):
    """The candle that ends the life counts whole, its very end included."""
    formed = made(*BEFORE, *FORMED, *[104] * 8)
    end = formed[5].end_us
    for bars in (1, 2, 5):
        for at, state in (
            (end + (bars - 1) * H4 + 1, "match"),  # Inside candle N.
            (end + bars * H4 - 1, "match"),
            (end + bars * H4, "match"),
            (end + bars * H4 + 1, "other"),  # Inside candle N + 1.
            (end + (bars + 1) * H4, "other"),
        ):
            seen = [row for row in formed if row.available_at_us <= at]
            assert asked("fvg_zone", seen, bars, at=at, side=side).state == state, (bars, at - end)


def test_a_life_is_counted_through_a_weekend():
    """A zone formed by the last candle of a week: Sunday evening begins its first candle."""
    friday = us(2025, 1, 17, 22)
    rows = made(*BEFORE, BEFORE[0], *FORMED, start=friday - 7 * H4)
    assert rows[-1].end_us == friday
    rows += made("c", start=friday)
    sunday = us(2025, 1, 19, 22)
    for hours, state in ((1, "match"), (4, "match"), (5, "other")):
        assert asked("fvg_zone", rows, 1, at=sunday + hours * HOUR).state == state


def test_a_close_beyond_the_far_edge_ends_a_zone():
    for close, state in ((99, "match"), ("98.99999", "other")):
        rows = made(*BEFORE, *FORMED, (98, 104, close), 104)
        for side in ("long", "short"):
            assert asked("fvg_zone", rows, 5, side=side).state == state


def test_the_newest_of_two_zones_is_named():
    second = [(100, 100, 100), (100, 108, 108), (103, 109, 108)]
    rows = made(*BEFORE, *FORMED, *second)
    told = asked("fvg_zone", rows, 9, price=101)
    assert (told.state, told.levels) == ("match", {"lower": 100, "upper": 103})
    assert told.candles == tuple(rows[6:9])


@pytest.mark.parametrize(
    "between,tf,joined",
    [("s", 14_400, True), ("g", 14_400, False), ("c", 14_400, False), ("c", FX_DAY, True)]
    + [("g", FX_DAY, False)],
)
def test_candles_join_as_in_the_setup(between, tf, joined):
    day = fx_m1.calendar_edges(us(2025, 1, 13), us(2025, 1, 24), FX_DAY)
    rows = made(*BEFORE, FORMED[0], between, *FORMED[1:])
    if tf == FX_DAY:
        rows = [
            replace(row, start_us=a, end_us=b, available_at_us=b)
            for row, a, b in zip(rows, day, day[1:])
        ]
    told = asked("fvg_zone", rows, 3, tf=tf)
    assert told.state == ("match" if joined else "other")
    # An unusable candle alone never makes the answer unknown.
    assert told.reason == ("in_zone" if joined else "no_zone")


def test_a_hole_hides_a_zone_only_while_it_could_matter():
    # Before the zone: whatever was lost, this zone is there.
    assert asked("fvg_zone", made(*BEFORE, "n", *FORMED), 5).state == "match"
    # After it: the lost candle could have closed beyond the far edge.
    told = asked("fvg_zone", made(*BEFORE, *FORMED, "n", 104), 5)
    assert (told.state, told.reason, told.candles[0].kind) == (
        "unknown",
        "not_loaded",
        "not_loaded",
    )
    # No zone holds the price, but one could have been formed with the lost candle.
    flat = made(*BEFORE, "n", *[98] * 6)
    assert asked("fvg_zone", flat, 4).state == "unknown"  # As its first candle, 4 candles ago.
    assert asked("fvg_zone", flat, 3).state == "other"
    # A gap after the hole breaks every such formation, so only its own life remains.
    broken = made(*BEFORE, "n", "g", *[98] * 5)
    assert asked("fvg_zone", broken, 6).state == "unknown"
    assert asked("fvg_zone", broken, 5).state == "other"


def test_a_short_history_asks_for_more():
    assert asked("fvg_zone", made(90, 90, 90), 5) is EARLIER
    assert asked("trend", made(1, 2, 3), 3) is EARLIER
    assert asked("trend", made(1, 2, 3), 2).state == "match"


@SIDES
def test_equal_closes_are_not_a_movement(side):
    for closes, state, reason in (
        ((100, 105, 101), "match", "with_entry"),
        ((100, 105, 100), "other", "unchanged"),
        ((100, 105, 99), "other", "against_entry"),
    ):
        told = asked("trend", made(*closes), 2, side=side)
        assert (told.state, told.reason) == (state, reason)
        assert [c.start_us for c in told.candles] == [WEDNESDAY, WEDNESDAY + 2 * H4]


def test_a_movement_skips_unusable_candles_and_stops_at_a_hole():
    rows = made(100, "g", 90, "s", 95, "g")
    assert asked("trend", rows, 1).state == "match"  # From 90 to 95.
    assert asked("trend", rows, 2).state == "other"  # From 100 to 95.
    assert asked("trend", made(100, "n", 90, 95), 1).state == "match"
    for hidden in (made(100, "n", 90, 95), made(100, 90, 95, "n")):
        assert asked("trend", hidden, 2).state == "unknown"


def test_declared_values_are_those_of_the_contract():
    zone, trend = CONDITIONS["fvg_zone"], CONDITIONS["trend"]
    assert list(zone.usual.values()) == [48, 48, 24, 24, 24, 20, 12, 6]
    assert list(trend.usual.values()) == [20, 20, 20, 20, 20, 20, 12, 6]
    for item in (zone, trend):
        assert list(item.usual) == list(CONTEXT_TIMEFRAMES)
        most = [item.bars.limit(tf) for tf in CONTEXT_TIMEFRAMES]
        assert most == [500] * 6 + [104, 24] and item.bars.minimum == 1
    setup = SETUPS["fvg-retest-rejection-swing-v2"]
    assert zone.usual == {tf: setup.usual("return_bars", tf, 60) for tf in CONTEXT_TIMEFRAMES}


@pytest.mark.parametrize("tf", CONTEXT_TIMEFRAMES)
@pytest.mark.parametrize("server", ["MetaQuotes-Demo"])
def test_reach_against_a_list_of_trading_candles(tf, server):
    """Across the New Year, both clock changes and weekends."""
    first, last = us(2024, 9, 1, 21), us(2025, 4, 6, 21)
    if tf >= FX_DAY:
        first, last = us(2023, 1, 1), us(2025, 4, 6, 21)
        line = fx_m1.calendar_edges(first, last, tf)
    else:
        if tf < 3_600:
            first = us(2024, 12, 15, 22)
            last = us(2025, 1, 12, 22)
        line = [fx_m1.close_at_or_after(first, tf)]
        while line[-1] < last:
            line.append(fx_m1.close_at_or_after(line[-1] + MIN, tf))
    spans = fx_m1.sessions(EURUSD, TimeRange(line[0], line[-1]))
    grid = [
        (a, b)
        for a, b in zip(line, line[1:])
        if any(s.start_us < b and a < s.end_us for s in spans)
    ]
    ends, hours = [b for _, b in grid], TradingHours(EURUSD, last)
    counts = (1, 7) if tf in (FX_WEEK, FX_MONTH) else (1, 2, 24, 40)
    places = range(len(ends) // 2, len(ends) - 1, max(1, len(ends) // 40))
    for place in places:
        start, end = grid[place]
        for moment in (start + 1, start + (end - start) // 2, end):
            for count in counts:
                assert hours.reach(moment, count, tf) == ends[place - count]
        # In a closure the next candle is the first one that ends later.
        if grid[place + 1][0] > end:
            assert hours.reach(end + 1, 1, tf) == end


class Rows(list):
    """Candles as a layer reads them: with their counts, which are not asked about here."""

    counts = dict.fromkeys(("usable", "silent", "gap", "not_loaded"), 0)


def looked(rows, bars, decisions, *, loaded, begins):
    """What one layer says at each decision, and the moments it was read from."""
    asked_from = []

    def read(_, first_us):
        asked_from.append(first_us)
        return Rows(row for row in rows if row.start_us >= first_us)

    bar = SimpleNamespace(prices=CandlePrices(D(100), D(100), D(100), D(100)))
    events = [
        SimpleNamespace(state="tracking", candidate=str(at), decision_us=at, inputs=[bar])
        for at in decisions
    ]
    result = SimpleNamespace(events=events, spec=SimpleNamespace(direction="long"))
    layer = SimpleNamespace(timeframe_s=14_400, condition="trend", bars=bars)
    place = Place((TimeRange(loaded, rows[-1].end_us),), HOURS)
    context = look(result, [layer], read, place, TimeRange(begins, rows[-1].end_us))
    lines = [json.loads(line)["layers"][0] for line in context.lines]
    return lines, asked_from


@pytest.mark.parametrize("late", [0, 7 * MIN])
def test_a_candle_is_seen_from_the_very_moment_it_is_known(late):
    # Rising, then one fall: until it is known the movement is still up.
    rows = made(*range(100, 160), 90, 91, late=late)
    fall = rows[60]
    known = fall.available_at_us
    moments = [known - 1, known, known + 1, rows[61].available_at_us - 1]
    lines, _ = looked(rows, 1, moments, loaded=rows[0].start_us, begins=rows[50].start_us)
    assert [line["state"] for line in lines] == ["match", "other", "other", "other"]
    assert [int(line["candles"][-1]["end_us"]) for line in lines] == [
        rows[59].end_us,
        *[fall.end_us] * 3,
    ]


def test_more_history_is_read_only_while_there_is_any():
    """Sixty silent candles lie between the two closes; the first reading does not reach them."""
    rows = made(100, 101, *["s"] * 60, 102, 103)
    at, begins = rows[-1].available_at_us, rows[-2].start_us
    lines, asked_from = looked(rows, 2, [at], loaded=rows[0].start_us - 40 * DAY_US, begins=begins)
    assert (lines[0]["state"], lines[0]["reason"]) == ("match", "with_entry")
    named = [int(c["start_us"]) for c in lines[0]["candles"]]
    assert named == [rows[1].start_us, rows[-1].start_us]
    assert len(asked_from) > 1 and asked_from == sorted(asked_from, reverse=True)
    # The same data without anything before them: the start of the history is no answer.
    lines, asked_from = looked(rows, 4, [at], loaded=rows[0].start_us, begins=begins)
    assert (lines[0]["state"], lines[0]["reason"]) == ("unknown", "history_start")
    assert len(asked_from) < 10
