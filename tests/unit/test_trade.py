"""The rules of one trade in numbers: every edge once, for both sides."""

from types import SimpleNamespace

import pytest

from liqva.domain.trade import LONG_GAP, MINUTE, Minutes, Tips
from tests.unit.trade_reference import Market

M = MINUTE
STEP = 5  # Minutes in an entry candle.
TOP = 1_000


class Hours:
    """Trading spans in minutes."""

    def __init__(self, spans):
        self.spans = [(first * M, last * M) for first, last in spans]

    def end_of(self, first_us, count, step):
        starts = [at for a, b in self.spans for at in range(a, b, step) if at >= first_us]
        return starts[count - 1] + step

    def session_end(self, value_us):
        return next(last for _, last in self.spans if last > value_us)


def bar(minute, values, long):
    """Written for a Long; a Short gets the same picture upside down, still with its own spread."""
    opening, high, low, close, spread = values
    if not long:
        opening, high, low, close = (TOP - v for v in (opening, low, high, close))
    return SimpleNamespace(
        time_us=minute * M, open=opening, high=high, low=low, close=close, spread=spread
    )


def trade(
    bars,
    *,
    long=True,
    decision=0,
    stop=90,
    target=120,
    candles=4,
    step=STEP,
    spans=((0, 1_000),),
    through=False,
    end=1_000,
    breaks=(),
):
    """Before costs and after the spread: end, minute, price as for a Long, points and doubt."""
    spec = SimpleNamespace(
        target_bars=candles, observation_tf_s=step * 60, direction="long" if long else "short"
    )
    minutes = Minutes(
        spec,
        Hours(spans),
        end * M,
        through,
        [bar(minute, values, long) for minute, values in sorted(bars.items())],
        lambda: [(minute * M, kind) for minute, kind in breaks],
    )
    place = minutes.entry(decision * M)
    if place is None:
        return None
    if not long:
        stop, target = stop - TOP, target - TOP
    limit = minutes.limit(decision * M, place)
    found = []
    for way in (minutes.gross, minutes.net):
        got = way(place, limit, stop, target)
        price = got.price if long or got.price is None else TOP + got.price
        found.append((got.end, minutes.times[got.minute] // M, price, got.points, got.doubtful))
    return found


def flat(first, last, price=100, spread=0):
    return {minute: (price, price + 1, price - 1, price, spread) for minute in range(first, last)}


BOTH = pytest.mark.parametrize("long", [True, False])


@BOTH
@pytest.mark.parametrize(
    "minute, told",
    [
        # Exactly the price of a level is enough, a point before it is not.
        ((100, 120, 95, 110, 0), ("target", 3, 120, 20, False)),
        ((100, 119, 91, 100, 0), ("time", 19, 100, 0, False)),
        ((100, 105, 90, 100, 0), ("stop", 3, 90, -10, False)),
        # The price went farther than the target, or opened beyond it: the target is paid.
        ((100, 140, 95, 130, 0), ("target", 3, 120, 20, False)),
        ((130, 140, 125, 130, 0), ("target", 3, 120, 20, False)),
        # Opened beyond the stop: the loss is larger than the risk.
        ((85, 88, 80, 87, 0), ("stop", 3, 85, -15, False)),
        ((90, 95, 90, 91, 0), ("stop", 3, 90, -10, False)),
        # Both in one minute: a loss, and it is counted as doubtful.
        ((100, 120, 90, 110, 0), ("stop", 3, 90, -10, True)),
        ((85, 125, 80, 110, 0), ("stop", 3, 85, -15, True)),
        ((125, 126, 80, 110, 0), ("stop", 3, 90, -10, True)),
    ],
)
def test_levels(long, minute, told):
    assert trade(flat(0, 40) | {3: minute}, long=long) == [told, told]


@BOTH
def test_the_first_minute_already_counts(long):
    bars = flat(0, 40) | {0: (100, 120, 99, 100, 0)}
    assert trade(bars, long=long)[0] == ("target", 0, 120, 20, False)


def test_spread_of_a_long_is_paid_once_and_moves_no_level():
    """Bought at 104, sold by Bid: the levels are met in the same minutes as before costs."""
    won = flat(0, 40, spread=4) | {3: (100, 120, 95, 110, 30)}
    assert trade(won) == [("target", 3, 120, 20, False), ("target", 3, 120, 16, False)]
    lost = flat(0, 40, spread=4) | {3: (100, 101, 90, 95, 30)}
    assert trade(lost) == [("stop", 3, 90, -10, False), ("stop", 3, 90, -14, False)]
    assert trade(flat(0, 40, spread=4))[1] == ("time", 19, 100, -4, False)


def test_spread_of_a_short_brings_the_stop_nearer_and_the_target_farther():
    """In the picture of a Long the Ask is lower than the Bid by the spread of the same minute."""
    near = flat(0, 40, spread=4) | {3: (100, 120, 95, 110, 1), 5: (100, 121, 95, 110, 1)}
    assert trade(near, long=False) == [
        ("target", 3, 120, 20, False),
        ("target", 5, 120, 20, False),
    ]
    # The Ask touches the stop while the Bid stays four points away from it.
    close = flat(0, 40, spread=4) | {3: (100, 101, 94, 99, 4)}
    assert trade(close, long=False) == [("time", 19, 100, 0, False), ("stop", 3, 90, -10, False)]
    # The Ask opened beyond the stop because the spread of that minute is wide.
    wide = flat(0, 40, spread=4) | {3: (100, 101, 99, 99, 15)}
    assert trade(wide, long=False)[1] == ("stop", 3, 85, -15, False)
    assert trade(flat(0, 40, spread=4), long=False)[1] == ("time", 19, 96, -4, False)


def test_crossed_ticks_never_pay_for_a_trade():
    assert trade(flat(0, 40, spread=-3))[1] == ("time", 19, 100, 0, False)


@BOTH
def test_the_wait_for_the_first_price(long):
    assert trade(flat(5, 40), long=long)[0][:2] == ("time", 19)
    assert trade(flat(6, 40), long=long) is None
    assert trade(flat(0, 40), long=long, decision=40) is None
    # A price of the past is not taken.
    assert trade({0: (90, 90, 90, 90, 0), 7: (100, 120, 99, 100, 0)}, long=long, decision=1) is None


@BOTH
def test_the_deadline_is_the_end_of_the_last_candle(long):
    """Four candles after the decision: the last minute counts, the next one does not."""
    last = flat(0, 40) | {19: (100, 120, 99, 100, 0)}
    assert trade(last, long=long)[0] == ("target", 19, 120, 20, False)
    after = flat(0, 40) | {20: (100, 120, 99, 100, 0)}
    assert trade(after, long=long)[0] == ("time", 19, 100, 0, False)
    # A decision inside a candle waits for the next one; a late first price moves nothing.
    assert trade(flat(0, 40), long=long, decision=2)[0][:2] == ("time", 24)
    assert trade(flat(4, 40), long=long)[0][:2] == ("time", 19)


@BOTH
@pytest.mark.parametrize("step, candles", [(1, 1), (1, 3), (5, 1)])
def test_an_entry_needs_a_price_before_the_deadline(long, step, candles):
    """A price exactly at the deadline is already late: a trade never ends before it begins."""
    end = 10 + step * candles
    before = flat(0, 10, 91)  # What stood before the decision is never the price of an exit.
    told = trade(before | flat(end - 1, 40), long=long, decision=10, step=step, candles=candles)
    assert told == [("time", end - 1, 100, 0, False)] * 2
    for first in (end, end + 1):
        late = before | flat(first, 40)
        assert trade(late, long=long, decision=10, step=step, candles=candles) is None


@BOTH
def test_a_closure_moves_the_deadline_of_an_entry(long):
    """Trading minutes alone are counted: 10, 11 and, after the closure, 13 and 14."""
    rules = {"long": long, "decision": 10, "step": 1, "candles": 4, "spans": ((0, 12), (13, 200))}
    assert trade(flat(0, 10) | flat(14, 40), **rules)[0] == ("time", 14, 100, 0, False)
    assert trade(flat(0, 10) | flat(15, 40), **rules) is None


@BOTH
def test_the_market_closes(long):
    spans = ((0, 12), (60, 200))
    bars = flat(0, 11) | {11: (100, 101, 95, 97, 0)} | flat(60, 80, 150)
    assert trade(bars, long=long, spans=spans)[0] == ("market_closed", 11, 97, -3, False)
    # The last minute before the closure has no quote: the last known price is used.
    del bars[11]
    assert trade(bars, long=long, spans=spans)[0] == ("market_closed", 10, 100, 0, False)
    # A plan that holds meets the first price after the closure, beyond its target or its stop.
    held = {"long": long, "spans": spans, "through": True}
    assert trade(bars, **held)[0] == ("target", 60, 120, 20, False)
    assert trade(flat(0, 12) | flat(60, 80, 70), **held)[0] == ("stop", 60, 70, -30, False)
    # Trading candles alone are counted: the third begins with the session, the fourth ends at 65.
    assert trade(flat(0, 12) | flat(60, 80), **held)[0] == ("time", 64, 100, 0, False)
    # The deadline and the closure in one moment: the time was up.
    assert trade(flat(0, 40), long=long, spans=((0, 20), (60, 200)))[0][:2] == ("time", 19)


@BOTH
def test_what_is_not_known_has_no_price(long):
    unknown = ("unknown", 7, None, None, False)
    bars = {m: v for m, v in flat(0, 40).items() if not 8 <= m < 14}
    # A short silence is stood; a long one is not.
    assert trade(bars, long=long)[0] == ("time", 19, 100, 0, False)
    assert trade(bars, long=long, breaks=[(8, "gap")]) == [unknown, unknown]
    assert trade(bars, long=long, breaks=[(8, "not_loaded")]) == [unknown, unknown]
    # What ended before the gap stays; what follows it is never read.
    bars[7] = 100, 120, 99, 100, 0
    assert trade(bars, long=long, breaks=[(8, "gap")])[0] == ("target", 7, 120, 20, False)
    bars[7], bars[14] = (100, 101, 99, 100, 0), (100, 120, 99, 100, 0)
    assert trade(bars, long=long, breaks=[(8, "gap")])[0] == unknown
    # The end of the period is the end of what is known.
    assert trade(flat(0, 8), long=long, end=8)[0] == unknown
    assert trade(flat(0, 20), long=long, end=20)[0] == ("time", 19, 100, 0, False)


@BOTH
def test_minutes_after_the_deadline_do_not_make_a_silence_long(long):
    """Five minutes without a price before the end are a short silence, whatever follows."""
    assert LONG_GAP == 5 * M
    for start, end in ((15, "time"), (14, "unknown")):
        bars = {m: v for m, v in flat(0, 60).items() if not start <= m < 40}
        assert trade(bars, long=long, breaks=[(start, "gap")])[0][0] == end


def test_blocks_only_spare_the_reading():
    """Long quiet stretches are skipped by blocks; levels sit at and around their edges."""
    for place in (15, 16, 17, 255, 256, 257, 511, 512, 700):
        for values in ((100, 120, 99, 100, 0), (100, 101, 90, 100, 0)):
            bars = flat(0, 900) | {place: values}
            [gross, net] = trade(bars, candles=175)
            assert gross == net and gross[:2] == ("target" if values[1] == 120 else "stop", place)
    assert trade(flat(0, 900), candles=175)[0][:2] == ("time", 874)


@pytest.mark.parametrize("long", [True, False])
@pytest.mark.parametrize(
    "stop, target, spread, reason",
    [
        (90, 120, 0, None),
        (90, 120, 9, None),
        (90, 120, 10, "spread"),
        (90, 120, 11, "spread"),
        (100, 120, 0, "past_stop"),
        (101, 120, 0, "past_stop"),
        (90, 100, 0, "past_target"),
        (90, 99, 0, "past_target"),
        (100, 100, 0, "past_stop"),
    ],
)
def test_reasons_of_the_recount(long, stop, target, spread, reason):
    """The recount that every run is compared with says the same in numbers."""
    if not long:
        stop, target = 200 - stop, 200 - target
    book = Market({0: (100, 101, 99, 100, spread)}, [(0, M)], {}, M)
    assert book.refusal(0, long, stop, target) == reason


@BOTH
def test_farthest_prices(long):
    bars = {minute: (100, 100 + minute * 7 % 60, 90, 100, 0) for minute in range(0, 90, 1)}
    sign = 1 if long else -1
    tips = Tips(sign, [bar(minute, values, long) for minute, values in bars.items()])
    for first in range(0, 90, 7):
        for end in range(first, 95, 5):
            seen = [bars[m][1] for m in range(first, min(end, 90))]
            wanted = None if not seen else max(seen) if long else max(seen) - TOP
            assert tips.between(first * M, end * M) == wanted
            # A minute that is not over is not known.
            assert tips.between(first * M, end * M + M - 1) == wanted
