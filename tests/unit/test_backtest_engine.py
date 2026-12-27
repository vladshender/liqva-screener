"""The order of events inside a minute and every order, in numbers and for both sides."""

from random import Random

import pytest

from liqva.domain.backtest.engine import Breach, Evening, Rules
from liqva.domain.backtest.orders import Order
from liqva.domain.trade import MINUTE as M
from tests.unit.backtest_market import TOP, Few, flat, market, signal, trades

BOTH = pytest.mark.parametrize("long", [True, False])


def waits(kind, level, expires=None):
    """The same order for every signal; its level is written as for a long trade."""

    def order(idea):
        turn = 0 if idea.stop > 0 else TOP
        return Order(kind, level - turn, None if expires is None else expires * M)

    return order


def only_after(minute, order):
    """The signal decided at a minute enters by the market, later ones by an order."""
    return lambda idea: order(idea) if idea.decision_us > minute * M else Order()


# Orders.


@BOTH
def test_a_market_order_pays_the_spread_and_the_slippage(long):
    found = trades(flat(0, 40, spread=4), long=long, slippage=3)
    # Bought at 100 + 4 + 3; its time is over at minute 20, sold at 100 - 3.
    assert found.trades == [(0, 107, ("time", 20, "open", 97))]


@BOTH
@pytest.mark.parametrize("first, entered", [(5, 1), (6, 0)])
def test_a_market_order_waits_five_minutes(long, first, entered):
    found = trades(flat(first, 60), long=long, candles=10)
    assert len(found.trades) == entered
    assert found.skipped == ([] if entered else [("a", "no_quote")])


@BOTH
@pytest.mark.parametrize(
    "low, filled",
    [(94, False), (92, False), (91, False), (90, True)],
)
def test_a_limit_order_needs_one_point_more_than_a_touch(long, low, filled):
    """The order is at 93 and the Ask is 2 above: a Bid of 91 only touches it."""
    bars = flat(0, 40, spread=2) | {3: (100, 101, low, 99, 2)}
    found = trades(bars, [signal(stop=80, long=long)], long=long, order=waits("limit", 93))
    assert found.trades == ([(3, 93, ("time", 20, "open", 100))] if filled else [])


@BOTH
def test_how_far_a_limit_order_must_be_passed_is_a_number(long):
    bars = flat(0, 40) | {3: (100, 101, 91, 99, 0)}
    for through, filled in ((0, 1), (2, 1), (3, 0)):
        found = trades(
            bars,
            [signal(stop=80, long=long)],
            long=long,
            order=waits("limit", 93),
            through_points=through,
        )
        assert len(found.trades) == filled


@BOTH
def test_a_limit_order_is_filled_better_only_at_the_opening(long):
    bars = flat(0, 40) | {3: (92, 101, 91, 99, 0)}
    found = trades(
        bars, [signal(stop=80, long=long)], long=long, order=waits("limit", 95), slippage=3
    )
    # Neither the order nor a better opening has a slippage; leaving by time has.
    assert found.trades == [(3, 92, ("time", 20, "open", 97))]


@BOTH
@pytest.mark.parametrize(
    "minute, price",
    [
        ((100, 107, 99, 105, 2), None),
        ((100, 108, 99, 105, 2), 110),  # The Ask has touched 110: that is enough.
        ((112, 115, 111, 113, 2), 114),  # Opened beyond it: a worse price.
    ],
)
def test_a_breakout_order(long, minute, price):
    bars = flat(0, 3, spread=2) | {3: minute} | flat(4, 40, spread=2)
    found = trades(
        bars, [signal(target=150, long=long)], long=long, order=waits("stop", 110), slippage=3
    )
    assert found.trades == ([] if price is None else [(3, price + 3, ("time", 20, "open", 97))])


@BOTH
def test_a_stop_is_filled_at_the_worse_price(long):
    touched = flat(0, 40) | {3: (100, 101, 90, 95, 0)}
    assert trades(touched, long=long).trades == [(0, 100, ("stop", 3, "inside", 90))]
    assert trades(touched, long=long, slippage=3).trades == [(0, 103, ("stop", 3, "inside", 87))]
    beyond = flat(0, 40) | {3: (85, 101, 80, 95, 0)}
    assert trades(beyond, long=long, slippage=3).trades == [(0, 103, ("stop", 3, "open", 82))]


@BOTH
def test_a_target_pays_its_level_and_no_more(long):
    for minute in ((100, 120, 95, 110, 0), (100, 150, 95, 110, 0), (130, 150, 125, 140, 0)):
        found = trades(flat(0, 40) | {3: minute}, long=long, slippage=3)
        assert found.trades == [(0, 103, ("target", 3, "inside", 120))]


@BOTH
def test_a_level_is_met_by_the_side_a_trade_leaves_by(long):
    """The Ask of a long trade, or the Bid of a short one, meets nothing."""
    bars = flat(0, 40) | {3: (100, 119, 91, 100, 8)}
    assert trades(bars, long=long).trades == [(0, 100, ("time", 20, "open", 100))]


# The order inside a minute.


@BOTH
def test_a_stop_goes_before_a_target(long):
    found = trades(flat(0, 40) | {3: (100, 120, 90, 110, 0)}, long=long)
    assert found.trades == [(0, 100, ("stop", 3, "inside", 90))]
    assert found.marks == [{"both"}]


@BOTH
def test_the_minute_of_a_limit_order(long):
    """Its stop counts, its target does not: the price may have been there before the entry."""
    order, signals = waits("limit", 95), [signal(long=long)]
    lost = trades(flat(0, 40) | {3: (100, 101, 90, 95, 0)}, signals, long=long, order=order)
    assert lost.trades == [(3, 95, ("stop", 3, "inside", 90))]
    assert lost.marks == [{"entry_minute"}]
    kept = trades(flat(0, 40) | {3: (100, 120, 94, 95, 0)}, signals, long=long, order=order)
    assert kept.trades == [(3, 95, ("time", 20, "open", 100))]
    assert kept.marks == [{"entry_minute"}]
    both = trades(flat(0, 40) | {3: (100, 120, 90, 95, 0)}, signals, long=long, order=order)
    assert both.trades == [(3, 95, ("stop", 3, "inside", 90))]
    assert both.marks == [{"entry_minute", "both"}]
    # Filled at the opening, so the whole minute came after the entry.
    known = trades(flat(0, 40) | {3: (94, 120, 93, 95, 0)}, signals, long=long, order=order)
    assert known.trades == [(3, 94, ("target", 3, "inside", 120))]
    assert known.marks == [set()]


@BOTH
def test_the_minute_of_a_breakout_order(long):
    order, signals = waits("stop", 110), [signal(long=long)]
    lost = trades(flat(0, 40) | {3: (100, 110, 90, 95, 0)}, signals, long=long, order=order)
    assert lost.trades == [(3, 110, ("stop", 3, "inside", 90))]
    assert lost.marks == [{"entry_minute"}]
    won = trades(flat(0, 40) | {3: (100, 120, 91, 95, 0)}, signals, long=long, order=order)
    assert won.trades == [(3, 110, ("target", 3, "inside", 120))]
    assert won.marks == [set()]


@BOTH
def test_an_exit_at_the_opening_frees_the_place_at_once(long):
    signals = [signal("a", 0, long=long), signal("b", 20, long=long)]
    found = trades(flat(0, 60), signals, long=long, desk=Few())
    assert [trade[0] for trade in found.trades] == [0, 20]
    # Also if the stop was already passed when the minute opened.
    signals = [signal("a", 0, long=long), signal("b", 3, stop=70, long=long)]
    found = trades(flat(0, 60) | {3: (85, 86, 84, 85, 0)}, signals, long=long, desk=Few())
    assert [trade[0] for trade in found.trades] == [0, 3]


@BOTH
def test_an_exit_inside_a_minute_frees_the_place_from_the_next_one(long):
    bars = flat(0, 60) | {3: (100, 101, 90, 100, 0)}
    order = only_after(0, waits("limit", 96))
    signals = [signal("a", 0, long=long), signal("b", 1, stop=80, long=long)]
    found = trades(bars, signals, long=long, desk=Few(), order=order)
    assert (len(found.trades), found.skipped) == (1, [("b", "position_open")])
    later = bars | {4: (100, 101, 95, 100, 0)}
    signals = [signal("a", 0, long=long), signal("b", 4, stop=80, long=long)]
    found = trades(later, signals, long=long, desk=Few(), order=order)
    assert [trade[0] for trade in found.trades] == [0, 4]


@BOTH
def test_several_entries_go_by_their_decisions_and_then_by_name(long):
    signals = [
        signal("c", 1, long=long),
        signal("b", 3, long=long),
        signal("a", 3, long=long),
    ]
    bars = flat(4, 60)
    names = [trade.signal.id for trade in trades(bars, signals, long=long).engine.trades]
    assert names == ["c", "a", "b"]
    for mixed in (signals[::-1], [signals[1], signals[0], signals[2]]):
        found = trades(bars, mixed, long=long, desk=Few())
        assert [trade.signal.id for trade in found.engine.trades] == ["c"]
        assert found.skipped == [("a", "position_open"), ("b", "position_open")]


@BOTH
def test_an_entry_at_the_opening_goes_before_an_older_order_met_later(long):
    """At the opening nobody knew that the order would be met inside this minute."""
    bars = flat(0, 60) | {3: (100, 101, 94, 100, 0)}
    limit = waits("limit", 96)
    order = lambda idea: limit(idea) if idea.decision_us == M else Order()  # noqa: E731
    signals = [signal("a", 1, stop=80, long=long), signal("b", 3, stop=80, long=long)]
    found = trades(bars, signals, long=long, desk=Few(), order=order)
    assert [trade.signal.id for trade in found.engine.trades] == ["b"]
    assert found.skipped == [("a", "position_open")]


# Orders that were never filled.


@BOTH
@pytest.mark.parametrize(
    "bars, expires, options, reason",
    [
        (flat(0, 60), 10, {}, "expired"),
        (flat(0, 60), None, {}, "expired"),  # Its trade would be over.
        (flat(0, 60), None, {"spans": ((0, 12), (30, 90))}, "market_closed"),
        (flat(0, 60) | {3: (106, 120, 105, 110, 0)}, None, {}, "target_first"),
        (flat(0, 60) | {3: (125, 126, 124, 125, 0)}, None, {}, "target_first"),
        (flat(0, 60) | {3: (85, 86, 84, 85, 0)}, None, {}, "stop_first"),
        (flat(0, 9), None, {"end": 9}, "data_end"),
    ],
)
def test_why_a_limit_order_was_not_filled(long, bars, expires, options, reason):
    # The market never comes to 95 except by falling through both levels at once.
    found = trades(
        bars, [signal(long=long)], long=long, order=waits("limit", 95, expires), **options
    )
    assert (found.trades, found.skipped) == ([], [("a", reason)])


@BOTH
def test_a_breakout_order_is_gone_after_its_stop(long):
    bars = flat(0, 60) | {3: (95, 96, 90, 95, 0), 5: (100, 115, 100, 100, 0)}
    found = trades(bars, [signal(long=long)], long=long, order=waits("stop", 110))
    assert (found.trades, found.skipped) == ([], [("a", "stop_first")])


@BOTH
def test_an_order_lives_whole_minutes_of_its_term(long):
    """It expires at minute 4: the minute before still counts, the next one does not."""
    for minute, filled in ((3, 1), (4, 0)):
        bars = flat(0, 60) | {minute: (100, 101, 92, 100, 0)}
        found = trades(bars, [signal(long=long)], long=long, order=waits("limit", 95, 4))
        assert len(found.trades) == filled


@BOTH
@pytest.mark.parametrize("level", [90, 120, 85, 130])
def test_an_order_beyond_its_own_levels_is_refused(long, level):
    found = trades(flat(0, 60), long=long, order=waits("limit", level))
    assert found.skipped == [("a", "levels")]


def test_what_research_refuses_is_refused_here_too():
    told = [
        ((85, 86, 84, 85, 0), "past_stop"),
        ((120, 121, 119, 120, 0), "past_target"),
        ((95, 96, 94, 95, 5), "spread"),
    ]
    for minute, reason in told:
        assert trades({0: minute} | flat(1, 40)).skipped == [("a", reason)]
    # By Bid, as in research: a short trade with its Bid 5 points from the stop and a spread of 5.
    bars = {0: (100, 100, 100, 100, 5)} | flat(1, 40)
    assert trades(bars, [signal(stop=100, long=False)], long=False).skipped == [("a", "spread")]
    assert trades(flat(0, 9), [signal(refused="outside_hours")]).skipped == [("a", "outside_hours")]


# The end of a trade.


@BOTH
def test_the_two_modes_end_a_trade_differently(long):
    """The time is over at minute 20: the last price before it, or the first one after it."""
    bars = flat(0, 40) | {19: (100, 104, 99, 103, 0), 20: (107, 108, 106, 107, 0)}
    assert trades(bars, long=long, mode="research").trades == [(0, 100, ("time", 19, "close", 103))]
    assert trades(bars, long=long).trades == [(0, 100, ("time", 20, "open", 107))]
    # Without quotes at once, the account waits for the first of them.
    for minute in (20, 21, 22):
        del bars[minute]
    assert trades(bars, long=long).trades == [(0, 100, ("time", 23, "open", 100))]


@BOTH
def test_a_trade_is_closed_before_the_market(long):
    """The market closes at minute 15; the account decides at minute 10."""
    bars = flat(0, 15) | flat(30, 60)
    spans = {"spans": ((0, 15), (30, 90))}
    assert trades(bars, long=long, mode="research", **spans).trades == [
        (0, 100, ("market_closed", 14, "close", 100))
    ]
    assert trades(bars, long=long, **spans).trades == [(0, 100, ("market_closed", 10, "open", 100))]
    assert trades(bars, long=long, buffer=2, **spans).trades == [
        (0, 100, ("market_closed", 13, "open", 100))
    ]


@BOTH
def test_nobody_enters_when_it_is_already_time_to_leave(long):
    bars, spans = flat(0, 15), {"spans": ((0, 15), (30, 90))}
    assert trades(bars, [signal(decision=9, long=long)], long=long, **spans).trades == [
        (9, 100, ("market_closed", 10, "open", 100))
    ]
    late = trades(bars, [signal(decision=10, long=long)], long=long, **spans)
    assert (late.trades, late.skipped) == ([], [("a", "before_close")])
    late = trades(bars, [signal(decision=10, long=long)], long=long, mode="research", **spans)
    assert len(late.trades) == 1


@BOTH
def test_no_price_before_the_closure_fails_the_run(long):
    """The last quote is at minute 9 and the market closes at 15: nothing is invented later."""
    bars = flat(0, 10) | flat(30, 60)
    signals = [signal("a", 0, long=long), signal("b", 2, long=long), signal("c", 31, long=long)]
    found = trades(bars, signals, long=long, desk=Few(), spans=((0, 15), (30, 90)))
    assert found.engine.failed == Breach(1, 15 * M)
    assert found.trades == [(0, 100)]
    assert [trade.number for trade in found.engine.open] == [1]
    assert sorted(found.skipped) == [("b", "position_open"), ("c", "run_failed")]
    # The same if nothing at all comes after the closure.
    found = trades(flat(0, 10), signals[:1], long=long, spans=((0, 15), (30, 90)), end=15)
    assert found.engine.failed == Breach(1, 15 * M)


@BOTH
def test_a_plan_may_hold_through_a_closure(long):
    bars = flat(0, 10) | flat(30, 60)
    found = trades(bars, long=long, spans=((0, 15), (30, 90)), through=True)
    assert found.trades == [(0, 100, ("time", 35, "open", 100))]


# Missing data.


@BOTH
def test_a_trade_goes_on_after_a_gap(long):
    """The first price after it is beyond the stop: that is what the account gets."""
    bars = flat(0, 5) | {13: (80, 81, 79, 80, 0)} | flat(14, 40)
    gap = {"breaks": ((5, "gap"),)}
    found = trades(bars, long=long, **gap)
    assert found.trades == [(0, 100, ("stop", 13, "open", 80))]
    assert found.marks == [{"gap"}]
    found = trades(bars, long=long, mode="research", **gap)
    assert found.trades == [(0, 100, ("unknown", 4, "close", None))]


@BOTH
def test_an_order_waits_through_a_gap_only_in_an_account(long):
    bars = flat(0, 3) | {13: (100, 101, 94, 100, 0)} | flat(14, 40)
    gap = {"breaks": ((3, "gap"),), "order": waits("limit", 95)}
    found = trades(bars, long=long, **gap)
    assert (found.trades, found.marks) == ([(13, 95, ("time", 20, "open", 100))], [{"gap"}])
    # The decision itself fell into the silence.
    found = trades(bars, [signal(decision=4, long=long)], long=long, **gap)
    assert found.marks == [{"gap"}]
    found = trades(bars, [signal(decision=13, long=long)], long=long, **gap)
    assert found.marks == [set()]
    found = trades(bars, long=long, mode="research", **gap)
    assert (found.trades, found.skipped) == ([], [("a", "data_gap")])


@BOTH
def test_a_trade_is_open_when_the_data_end(long):
    found = trades(flat(0, 9), long=long, end=9)
    assert (found.trades, len(found.engine.open)) == ([(0, 100)], 1)
    # But not through a time that is not loaded: the last known price closes it.
    found = trades(flat(0, 9), long=long, end=9, last=False, slippage=3)
    assert found.trades == [(0, 103, ("data_end", 8, "close", 97))]
    assert (found.engine.open, found.marks) == ([], [{"data_end"}])
    hole = {"breaks": ((9, "not_loaded"),)}
    found = trades(flat(0, 9) | flat(15, 40), long=long, **hole)
    assert found.trades == [(0, 100, ("data_end", 8, "close", 100))]
    found = trades(flat(0, 9) | flat(15, 40), long=long, mode="research", **hole)
    assert found.trades == [(0, 100, ("unknown", 8, "close", None))]


@BOTH
def test_a_missed_closure_is_not_hidden_by_the_end_of_data(long):
    spans, first = ((0, 15), (30, 90)), flat(0, 10)
    for breaks, failed in ((((20, "not_loaded"),), True), (((12, "not_loaded"),), False)):
        for bars in (first, first | flat(40, 60)):
            found = trades(bars, long=long, spans=spans, breaks=breaks, end=90)
            assert (found.engine.failed is not None) == failed


@BOTH
def test_nights_are_those_of_research(long):
    """A night at the minute of the entry is over; at the minute of the exit it counts."""
    evenings = [
        Evening(minute * M, nights) for minute, nights in ((0, 1), (7, 3), (20, 1), (21, 1))
    ]
    found = trades(flat(0, 40), long=long, evenings=evenings)
    (trade,) = found.engine.trades
    assert (trade.nights, trade.swap_nights) == (2, 4)


@pytest.mark.parametrize("wrong", [{"slippage": -1}, {"through": -1}, {"close_buffer_us": -1}])
def test_numbers_of_the_rules_are_checked(wrong):
    with pytest.raises(ValueError, match="backtest_rules"):
        Rules(**wrong)


# Against the rules of research themselves.


@BOTH
def test_research_mode_is_the_trade_of_research(long):
    """Random minutes with silence, gaps, closures and spreads: the same trades to the point."""
    seen = {}
    for seed in range(250):
        rng = Random(seed)
        bars, price, spans = {}, 500, ((0, 170), (200, 400), (500, 900))
        for minute in range(400):
            step = rng.choice((-3, -2, -1, 0, 1, 2, 3))
            opening = price + rng.choice((0, 0, 0, -6, 6))
            price = opening + step
            high = max(opening, price) + rng.randrange(3)
            low = min(opening, price) - rng.randrange(3)
            if minute < 170 or minute >= 200:
                bars[minute] = opening, high, low, price, rng.randrange(4)
        breaks = []
        for _ in range(rng.randrange(4)):
            first, length = rng.randrange(400), rng.choice((2, 5, 6, 30))
            for minute in range(first, first + length):
                bars.pop(minute, None)
            if length > 5:
                breaks.append((first, rng.choice(("gap", "gap", "not_loaded"))))
        options = {"spans": spans, "breaks": breaks, "candles": rng.choice((2, 10, 30))}
        options |= {"through": rng.random() < 0.3, "end": rng.choice((350, 400))}
        bars = {minute: values for minute, values in bars.items() if minute < options["end"]}
        signals = []
        for number in range(12):
            decision = rng.randrange(options["end"])
            near = bars.get(decision, (500,))[0]
            stop, target = near - rng.randrange(1, 30), near + rng.randrange(1, 40)
            signals.append(signal(f"{number:02}", decision, stop, target, long=long))
        found = trades(bars, signals, long=long, mode="research", **options)
        minutes = market(bars, long=long, **options)
        mine = {trade.signal.id: trade for trade in found.engine.trades}
        for value in signals:
            place = minutes.entry(value.decision_us)
            if value.id not in mine:
                reason = dict(found.skipped)[value.id]
                assert (place is None) == (reason == "no_quote")
                continue
            trade = mine[value.id]
            limit = minutes.limit(value.decision_us, place)
            told = minutes.net(place, limit, value.stop, value.target)
            (done,) = trade.exits
            points = None if done.price is None else done.price - trade.price
            assert (trade.place, done.kind, done.place) == (place, told.end, told.minute)
            assert (done.price, points) == (told.price, told.points)
            assert ("both" in trade.marks) == told.doubtful
            seen[told.end] = seen.get(told.end, 0) + 1
    assert set(seen) == {"stop", "target", "time", "market_closed", "unknown"}
    assert min(seen.values()) > 10
