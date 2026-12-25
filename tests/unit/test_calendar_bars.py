"""Edges of days, weeks and months, and when so long a candle may lose some of its minutes."""

from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal
from random import Random

import pytest

from liqva import fx_m1
from liqva.domain.completed_bars import QualityPolicy
from liqva.domain.features import FX_STUDY_QUALITY
from liqva.domain.setups import SETUPS
from liqva.domain.setups.base import ALL_PAIRS, CandlePrices
from liqva.domain.setups.long_life import Candle
from liqva.domain.long_life import evaluate
from liqva.domain.v2 import TimeRange
from liqva.fx_hours import TradingHours
from tests.unit.long_life_reference import DAY, MONTH, WEEK, calendar
from tests.unit.test_features import fixture
from tests.unit.test_fx_m1 import EURUSD, MIN, us

HOUR = 60 * MIN
FVG, SWEEP = "fvg-retest-rejection-swing-v2", "swing-sweep-reclaim-v2"


def told(value):
    return f"{datetime.fromtimestamp(value // 1_000_000, timezone.utc):%Y-%m-%d %H}"


@pytest.mark.parametrize(
    ("tf", "first", "last", "edges"),
    [
        # Summer time of New York begins on Sunday 9 March and ends on Sunday 3 November.
        (
            DAY,
            (2025, 3, 7, 22),
            (2025, 3, 10, 21),
            ["03-07 22", "03-08 22", "03-09 21", "03-10 21"],
        ),
        (DAY, (2024, 11, 1, 21), (2024, 11, 3, 22), ["11-01 21", "11-02 21", "11-03 22"]),
        (WEEK, (2025, 3, 2, 22), (2025, 3, 16, 21), ["03-02 22", "03-09 21", "03-16 21"]),
        # The holidays move nothing.
        (WEEK, (2024, 12, 22, 22), (2025, 1, 5, 22), ["12-22 22", "12-29 22", "01-05 22"]),
        # Both months ended on a Saturday and a Friday; the market was closed at the first edge.
        (MONTH, (2024, 11, 30, 22), (2025, 1, 31, 22), ["11-30 22", "12-31 22", "01-31 22"]),
        (MONTH, (2025, 2, 28, 22), (2025, 4, 30, 21), ["02-28 22", "03-31 21", "04-30 21"]),
    ],
)
def test_edges_written_by_hand(tf, first, last, edges):
    found = fx_m1.buckets(TimeRange(us(*first), us(*last)), tf)
    assert [told(b.start_us)[5:] for b in found] == edges[:-1]
    assert [told(b.end_us)[5:] for b in found] == edges[1:]


@pytest.mark.parametrize("tf", [DAY, WEEK, MONTH])
def test_the_nearest_edges_of_any_moment(tf):
    edges, rng = calendar(tf, date(2023, 1, 1), date(2026, 3, 1)), Random(tf)
    for _ in range(300):
        index = rng.randrange(1, len(edges) - 1)
        at = rng.choice(
            (edges[index], edges[index] + 1, edges[index] - 1, rng.randrange(edges[0], edges[-1]))
        )
        assert fx_m1.close_at_or_before(at, tf) == max(e for e in edges if e <= at)
        assert fx_m1.close_at_or_after(at, tf) == min(e for e in edges if e >= at)


@pytest.mark.parametrize("tf", [DAY, WEEK, MONTH])
def test_trading_candles_are_counted_without_weekends_and_holidays(tf):
    sessions = fx_m1.sessions(EURUSD, TimeRange(us(2023, 6, 1), us(2025, 9, 1)))
    edges = calendar(tf, date(2023, 6, 1), date(2025, 8, 20))
    traded = [
        (a, b)
        for a, b in zip(edges, edges[1:])
        if any(s.start_us < b and a < s.end_us for s in sessions)
    ]
    # Weekends, Christmas and the New Year have no candle of their own.
    assert tf != DAY or us(2024, 12, 24, 22) not in [a for a, _ in traded]
    rng = Random(tf)
    for _ in range(200):
        hours = TradingHours(EURUSD, rng.randrange(us(2024, 1, 1), us(2025, 1, 1)))
        at, count = rng.randrange(us(2024, 6, 1), us(2024, 8, 1)), rng.randint(1, 5)
        after = [b for a, b in traded if a >= at]
        assert hours.candle_end(at, count, tf) == after[count - 1]
        ahead = next(i for i, (_, b) in enumerate(traded) if b > at)
        assert hours.candle_back(at, count, tf) == traded[ahead - count]


def candle(tf, start, end, missing=(), ticks=50, stop=None):
    """One candle of quotes everywhere, except for the minutes that are missing."""
    span = TimeRange(start - 4 * HOUR, min(end + 4 * HOUR, stop or end + 4 * HOUR))
    gone = {m for part in missing for m in part}
    bars = [
        fx_m1.M1Bar(m, 10, 12, 9, 11, ticks, 1)
        for s in fx_m1.sessions(EURUSD, span)
        for m in range(max(s.start_us, span.start_us), min(s.end_us, span.end_us), MIN)
        if m not in gone
    ]
    loaded = [span]
    present, status, final = fx_m1.minute_statuses(
        EURUSD, span, loaded, lambda _: bars, stable_release=True
    )
    [found] = fx_m1.quoted_bids(EURUSD, TimeRange(start, end), tf, present, status, final)
    kinds = {status[m] for m in gone if m in status}
    return found, kinds


def minutes(at, count):
    return range(at, at + count * MIN, MIN)


# Tuesday's day, a week and a month of trading, with the share of minutes each may lose.
SPANS = {
    DAY: (us(2025, 3, 11, 21), us(2025, 3, 12, 21)),
    WEEK: (us(2025, 3, 9, 21), us(2025, 3, 16, 21)),
    MONTH: (us(2025, 3, 31, 21), us(2025, 4, 30, 21)),
}
NOON = us(2025, 4, 8, 12)


@pytest.mark.parametrize("tf", [DAY, WEEK, MONTH])
def test_a_candle_may_lose_one_minute_in_two_hundred(tf):
    start, end = SPANS[tf]
    noon = us(2025, 3, 12, 12) if tf != MONTH else NOON
    whole, _ = candle(tf, start, end)
    assert whole.bar.reasons == "" and whole.available_at_us == end
    allowed = whole.session_minutes // 200
    assert allowed == {DAY: 7, WEEK: 35, MONTH: 158}[tf]
    # Any number of short gaps is not a loss.
    short = [minutes(noon + i * 10 * MIN, 5) for i in range(6)]
    good, kinds = candle(tf, start, end, [minutes(noon - 4 * HOUR, allowed), *short])
    assert kinds == {"gap"} or kinds == {"gap", "quiet"}
    assert (good.bar.reasons, good.missing_minutes) == ("", allowed)
    assert good.available_at_us == end and good.bar.close is not None
    bad, _ = candle(tf, start, end, [minutes(noon - 4 * HOUR, allowed + 1), *short])
    assert (bad.bar.reasons, bad.missing_minutes) == ("gap", allowed + 1)
    assert bad.available_at_us == end and bad.bar.close is None


@pytest.mark.parametrize("ticks", [50, 1])
@pytest.mark.parametrize("tf", [DAY, WEEK, MONTH])
def test_a_candle_begins_and_ends_with_quotes(tf, ticks):
    """Fifteen minutes without a quote are allowed, whether they are silence or a gap."""
    start, end = SPANS[tf]
    sessions = fx_m1.sessions(EURUSD, TimeRange(start, end))
    opened, closed = sessions[0].start_us, sessions[-1].end_us
    for count, usable in ((15, True), (16, False)):
        for part in (minutes(opened, count), minutes(closed - count * MIN, count)):
            found, kinds = candle(tf, start, end, [part], ticks)
            # A day may not lose fifteen minutes to a gap at all, only to silence.
            fits = usable and (tf != DAY or kinds == {"quiet"})
            assert found.bar.reasons == ("" if fits else "gap"), (count, kinds)


def test_a_quiet_end_is_certain_only_after_the_silence():
    start, end = SPANS[DAY]
    last = minutes(end - 4 * MIN, 7)  # Three of them belong to the next day.
    # Four minutes more cannot spoil this day, so nothing has to be waited for.
    free, _ = candle(DAY, start, end, [last])
    assert (free.bar.reasons, free.available_at_us) == ("", end)
    # Seven are lost already: these four decide, and their class needs what comes after them.
    lost = minutes(us(2025, 3, 12, 12), 7)
    decided, kinds = candle(DAY, start, end, [lost, last])
    assert "quiet" in kinds
    assert decided.bar.reasons == "" and decided.available_at_us > end + 3 * MIN
    # A short silence is certain once the next minute has traded.
    short, _ = candle(DAY, start, end, [lost, minutes(end - 2 * MIN, 3)])
    assert (short.bar.reasons, short.available_at_us) == ("", end + 2 * MIN)
    # A day that is spoiled anyway does not wait for them either.
    spoiled, _ = candle(DAY, start, end, [minutes(us(2025, 3, 12, 12), 8), last])
    assert (spoiled.bar.reasons, spoiled.available_at_us) == ("gap", end)


def test_minutes_that_are_not_loaded_are_not_a_gap():
    start, end = SPANS[WEEK]
    found, _ = candle(WEEK, start, end, stop=us(2025, 3, 14, 20, 59))
    assert (found.bar.reasons, found.missing_minutes) == ("not_loaded", 1)
    closed, _ = candle(DAY, us(2025, 3, 14, 21), us(2025, 3, 15, 21))
    assert closed.bar.reasons == "declared_closed"


# ---- formations over closures


def shape(tf, spans, prices):
    """Candles with a closure wherever two of them do not meet."""
    rows = []
    for (start, end), values in zip(spans, prices):
        if rows and rows[-1].end_us < start:
            rows.append(Candle(rows[-1].end_us, start, start, "closed"))
        kind = "quoted" if values else "gap"
        found = CandlePrices(*map(Decimal, values)) if values else None
        rows.append(Candle(start, end, end, kind, found, 0 if values else 60))
    return rows


def formed(name, tf, spans, prices):
    spec = SETUPS[name].spec(
        zone_tf_s=tf, observation_tf_s=3600, swing_left=1, swing_right=1, direction="long"
    )
    zones = shape(tf, spans, prices)
    end = zones[-1].end_us
    first = zones[0].start_us
    high = CandlePrices(*map(Decimal, (50, 51, 49, 50)))
    rows = [Candle(at, at + HOUR, at + HOUR, "quoted", high) for at in range(first, end, HOUR)]
    series = replace(fixture(tf=3600)[0], lag_us=0, quality=QualityPolicy(FX_STUDY_QUALITY))
    result = evaluate(
        spec,
        series,
        rows,
        TradingHours(EURUSD, first),
        as_of_us=end,
        zone_series=replace(series, timeframe_s=tf),
        zone_candles=zones,
    )
    return [e for e in result.events if e.previous is None]


UP = [(10, 11, 9, 10), (11, 16, 10, 15), (15, 17, 13, 16)]
LOW = [(10, 11, 9, 10), (9, 10, 7, 9), (9, 11, 8, 10)]
D = 24 * HOUR
OVER_A_WEEKEND = [us(2025, 1, 16, 22), us(2025, 1, 19, 22), us(2025, 1, 20, 22)]
OVER_CHRISTMAS = [us(2024, 12, 22, 22), us(2024, 12, 23, 22), us(2024, 12, 25, 22)]


@pytest.mark.parametrize("name,prices", [(FVG, UP), (SWEEP, LOW)])
@pytest.mark.parametrize("starts", [OVER_A_WEEKEND, OVER_CHRISTMAS])
def test_days_join_over_a_weekend_and_a_holiday(name, prices, starts):
    spans = [(at, at + D) for at in starts]
    [born] = formed(name, DAY, spans, prices)
    assert born.decision_us == spans[-1][1]
    usual = SETUPS[name].spec(zone_tf_s=DAY, observation_tf_s=3600)
    assert usual.bars(next(iter(usual.phases))) == 20
    # Twenty trading days after it, and one more hour for the last candle of entry.
    assert (
        born.deadline_us == TradingHours(EURUSD, starts[0]).candle_end(spans[-1][1], 20, DAY) + HOUR
    )


@pytest.mark.parametrize("name,prices", [(FVG, UP), (SWEEP, LOW)])
def test_a_day_that_is_not_usable_breaks_a_formation(name, prices):
    spans = [(us(2025, 1, 13 + i, 22), us(2025, 1, 14 + i, 22)) for i in range(4)]
    assert not formed(name, DAY, spans, [prices[0], prices[1], None, prices[2]])
    assert formed(name, DAY, spans[:3], prices)


@pytest.mark.parametrize("name,prices", [(FVG, UP), (SWEEP, LOW)])
def test_eight_hours_do_not_join_over_a_weekend(name, prices):
    friday, sunday = us(2025, 1, 17, 22), us(2025, 1, 19, 22)
    starts = [friday - 16 * HOUR, friday - 8 * HOUR, sunday]
    assert not formed(name, 28_800, [(at, at + 8 * HOUR) for at in starts], prices)
    together = [friday - 24 * HOUR, *starts[:2]]
    assert formed(name, 28_800, [(at, at + 8 * HOUR) for at in together], prices)


def test_every_new_pair_has_its_own_rules():
    ids = set()
    for name in (FVG, SWEEP):
        for zone, entry in ALL_PAIRS:
            spec = SETUPS[name].spec(zone_tf_s=zone, observation_tf_s=entry)
            ids.add(spec.spec_id)
            assert spec.window_rule.endswith("-v3") == (zone >= DAY)
            assert spec.quality_rule.endswith("-v3") == (zone >= DAY)
    assert len(ids) == 60
    for name in (FVG.replace("v2", "v1"), SWEEP.replace("v2", "v1")):
        with pytest.raises(ValueError):
            SETUPS[name].spec(zone_tf_s=DAY, observation_tf_s=3600)
