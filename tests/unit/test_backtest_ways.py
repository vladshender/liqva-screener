"""Leading a trade: parts of the profit, breakeven and a stop that follows the price."""

from dataclasses import replace
from decimal import Decimal as D
from fractions import Fraction

import pytest

from liqva.domain.backtest.engine import Desk
from liqva.domain.backtest.ways import WAYS
from liqva.domain.backtest.ways.base import Take
from tests.unit.backtest_market import TOP, M, flat, signal, trades
from tests.unit.backtest_ways import ANY

BOTH = pytest.mark.parametrize("long", [True, False])
HALF = {"first_percent": 50, "first_tenths": 10}  # At 110, for an entry at 100 and a stop at 90.


class Lot(Desk):
    def __init__(self, lots):
        self.lots = D(lots)

    def admit(self, offer, others):
        return self.lots


def led(bars, numbers, long, lots="1", **options):
    found = trades(
        bars, [signal(long=long)], long=long, way=ANY, numbers=numbers, desk=Lot(lots), **options
    )
    (trade,) = found.engine.trades
    turn = 0 if long else TOP
    exits = [(e.kind, e.place, e.price + turn, str(e.lots)) for e in trade.exits]
    return exits, trade.marks, trade.stop + turn


def test_the_product_has_one_way():
    assert list(WAYS) == ["market-one-target-v1"]
    way = WAYS["market-one-target-v1"]
    assert (way.stop, way.parameters, way.through_close) == (None, (), False)


@BOTH
def test_a_part_is_closed_at_its_level(long):
    bars = flat(0, 40) | {3: (100, 112, 99, 105, 0), 7: (100, 120, 99, 105, 0)}
    assert led(bars, HALF, long)[0] == [("partial", 3, 110, "0.50"), ("target", 7, 120, "0.50")]
    # The minute opened beyond the level: still the level, as for a target.
    bars[3] = (114, 115, 99, 105, 0)
    assert led(bars, HALF, long)[0][0] == ("partial", 3, 110, "0.50")
    # A part and the target in one minute, from the nearest.
    bars[3] = (100, 125, 99, 105, 0)
    assert led(bars, HALF, long)[0] == [("partial", 3, 110, "0.50"), ("target", 3, 120, "0.50")]


@BOTH
def test_a_stop_goes_before_a_part_and_closes_everything(long):
    bars = flat(0, 40) | {3: (100, 112, 90, 105, 0)}
    exits, marks, _ = led(bars, HALF, long)
    assert (exits, marks) == ([("stop", 3, 90, "1")], {"both"})


@BOTH
def test_the_rest_ends_as_a_whole_trade_does(long):
    bars = flat(0, 40) | {3: (100, 114, 99, 105, 0), 7: (100, 101, 88, 95, 0)}
    assert led(bars, HALF, long, slippage=2)[0] == [
        ("partial", 3, 114, "0.50"),  # Bought at 102, so the risk is 12.
        ("stop", 7, 88, "0.50"),
    ]
    assert led(flat(0, 40) | {3: bars[3]}, HALF, long)[0][1] == ("time", 20, 100, "0.50")


@BOTH
def test_lots_of_a_part(long):
    bars = flat(0, 40) | {3: (100, 112, 99, 105, 0), 7: (100, 120, 99, 105, 0)}
    exits, _, _ = led(bars, HALF, long, "0.05")
    assert [lots for *_, lots in exits] == ["0.02", "0.03"]
    exits, marks, _ = led(bars, HALF, long, "0.01")
    assert (exits, marks) == ([("target", 7, 120, "0.01")], {"small_part"})
    # Nothing is left after the last part.
    whole = {"first_percent": 100, "first_tenths": 10}
    assert led(bars, whole, long, "0.05")[0] == [("partial", 3, 110, "0.05")]


@BOTH
def test_two_parts_and_a_rest(long):
    numbers = HALF | {"first_percent": 30, "second_percent": 30, "second_tenths": 15}
    bars = flat(0, 40) | {3: (100, 116, 99, 105, 0), 7: (100, 120, 99, 105, 0)}
    assert led(bars, numbers, long)[0] == [
        ("partial", 3, 110, "0.30"),
        ("partial", 3, 115, "0.30"),
        ("target", 7, 120, "0.40"),
    ]


@BOTH
def test_breakeven_works_from_the_next_minute(long):
    """The minute that gave the reason also came back below the entry: that does not count."""
    even = {"even_tenths": 10}
    bars = flat(0, 40, 105) | {0: (100, 101, 99, 100, 0), 3: (105, 110, 95, 106, 0)}
    assert led(bars, even, long)[2] == 100
    assert led(bars, even, long)[0] == [("time", 20, 105, "1")]
    bars[4] = (106, 107, 99, 105, 0)
    assert led(bars, even, long)[0] == [("stop", 4, 100, "1")]
    # One point before the reason nothing moves.
    bars[3] = (105, 109, 95, 106, 0)
    assert led(bars, even, long)[2] == 90


@BOTH
def test_a_trailing_stop_only_goes_up(long):
    behind = {"behind": 6}
    bars = {
        0: (100, 103, 99, 102, 0),  # The stop goes to 97.
        1: (102, 108, 98, 107, 0),  # To 102.
        2: (107, 107, 103, 104, 0),  # Not back.
        3: (104, 105, 102, 103, 0),  # Met.
    } | flat(4, 40)
    assert led(bars, behind, long) == ([("stop", 3, 102, "1")], set(), 102)
    # A stop is never looser than the first one.
    calm = led(flat(0, 40), {"behind": 50}, long)
    assert calm[2] == 90


@BOTH
def test_a_stop_above_the_price_leaves_at_the_next_opening(long):
    """Moved over the last price, it is met at once, by the opening and not by its level."""
    bars = {0: (100, 119, 99, 101, 0), 1: (102, 104, 100, 103, 0)} | flat(2, 40)
    assert led(bars, {"behind": 5}, long)[0] == [("stop", 1, 102, "1")]


@BOTH
def test_the_minute_of_a_limit_order_teaches_only_its_close(long):
    """Its high may be older than the entry, so a trailing stop does not follow it."""
    numbers = {"order": 1, "away": 5, "behind": 4}
    bars = flat(0, 3) | {3: (100, 118, 94, 97, 0), 4: (97, 98, 94, 96, 0)} | flat(5, 40)
    found = trades(bars, [signal(decision=2, long=long)], long=long, way=ANY, numbers=numbers)
    (trade,) = found.engine.trades
    turn = 0 if long else TOP
    assert (trade.place, trade.price + turn) == (3, 95)
    # Followed from 97, not from 118: the stop is at 93, then from 98 at 94.
    assert trade.exits[0].place > 4


@BOTH
def test_a_part_does_not_count_in_the_minute_of_a_limit_order(long):
    numbers = HALF | {"order": 1, "away": 5}
    bars = flat(0, 3) | {3: (100, 118, 94, 97, 0)} | flat(4, 40, 97)
    found = trades(bars, [signal(decision=2, long=long)], long=long, way=ANY, numbers=numbers)
    assert [e.kind for e in found.engine.trades[0].exits] == ["time"]
    assert found.marks == [{"entry_minute"}]


@pytest.mark.parametrize(
    "takes",
    [
        (Take(100, Fraction(1, 2)),),
        (Take(120, Fraction(1, 2)),),
        (Take(110, Fraction(1, 2)), Take(105, Fraction(1, 4))),
        (Take(105, Fraction(1, 2)), Take(110, Fraction(2, 3))),
        (Take(105, Fraction(0)),),
    ],
)
def test_parts_that_make_no_sense_are_an_error_of_the_way(takes):
    way = replace(ANY, takes=lambda entry, numbers: takes)
    with pytest.raises(ValueError, match="backtest_way_takes"):
        trades(flat(0, 40), way=way)


@BOTH
def test_what_a_way_knows_at_the_decision(long):
    seen = []

    def order(idea, numbers):
        seen.append(idea)
        return ANY.order(idea, numbers)

    bars = flat(0, 5) | {5: (100, 101, 90, 97, 3), 6: (55, 56, 54, 55, 0)} | flat(7, 60)
    way = replace(ANY, order=order)
    trades(bars, [signal(decision=d, long=long) for d in (0, 6)], long=long, way=way)
    turn = 0 if long else TOP
    assert [None if s.close is None else s.close + turn for s in seen] == [None, 97]


@BOTH
def test_a_minute_that_has_not_closed_is_not_known(long):
    """A decision inside a minute: its close is the future."""
    seen = []

    def order(idea, numbers):
        seen.append(idea)
        return ANY.order(idea, numbers)

    bars = flat(0, 5) | {5: (100, 119, 99, 118, 0)} | flat(6, 60)
    late = replace(signal(long=long), decision_us=5 * M + M // 2)
    trades(bars, [late], long=long, way=replace(ANY, order=order))
    assert [s.close + (0 if long else TOP) for s in seen] == [100]
