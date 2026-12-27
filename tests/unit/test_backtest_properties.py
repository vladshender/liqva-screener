"""What must hold on any market: no future, two equal sides, a book to the cent, honest costs."""

from collections import Counter
from dataclasses import replace
from decimal import Decimal
import importlib.util
from pathlib import Path
from random import Random
import sys

import pytest

from liqva.domain.backtest import engine as product, money, orders
from tests.unit import test_backtest_reference as worlds
from tests.unit.test_backtest_reference import CALENDAR, MIN, SEEDS, compare, drawn, followed

BY_BID = {"past_stop", "past_target", "spread"}  # Refusals research measures by Bid on both sides.


def accounts(count, **changes):
    """Random worlds with an account, not of research."""
    for seed in range(500, 500 + count):
        pair, world = drawn(seed)
        yield pair, replace(world, research=False, **changes)


def before(rows, moment):
    return [row for row in rows if row.time_us < moment]


def test_no_later_price_changes_what_has_happened():
    checked = Counter()
    for number, (pair, world) in enumerate(accounts(40)):
        rng = Random(number)
        minutes = sorted(world.quotes)
        moment = rng.choice(minutes[len(minutes) // 4 :])
        jump = rng.choice((-400, -30, 30, 400))
        changed = {
            at: (*(price + jump for price in values[:4]), rng.choice((0, 4, 30)))
            if at >= moment
            else values
            for at, values in world.quotes.items()
        }
        # Some of the later minutes are not even there.
        changed = {at: v for at, v in changed.items() if at < moment or rng.random() < 0.9}
        one, first = followed(pair, world)
        two, second = followed(pair, replace(world, quotes=changed))
        assert before(first.book.rows, moment) == before(second.book.rows, moment)
        assert [x for x in first.curve if x[0] < moment] == [
            x for x in second.curve if x[0] < moment
        ]
        known = []
        for engine in (one, two):
            started = [trade for trade in engine.trades if trade.time_us < moment]
            known.append(
                [(t.signal, t.time_us, t.price, t.lots, before(t.exits, moment)) for t in started]
            )
        assert known[0] == known[1]
        # The fate of an order is decided by its deadline at the latest.
        reasons = [
            {
                signal: reason
                for signal, reason in engine.skipped
                if signal.decision_us + 5 * MIN < moment
                and CALENDAR.deadline(signal.decision_us, world.candles, world.step) < moment
            }
            for engine in (one, two)
        ]
        assert reasons[0] == reasons[1]
        checked.update(trades=len(known[0]), reasons=len(reasons[0]))
        checked["different"] += one.trades != two.trades
    assert checked["trades"] > 100 and checked["reasons"] > 300 and checked["different"] > 10


def upside_down(world, spread=True):
    """Bid and Ask change places around a level, so a long trade becomes the same short one."""
    top = 2 * next(iter(world.quotes.values()))[0]
    quotes = {}
    for at, (opening, high, low, close, wide) in world.quotes.items():
        wide = wide if spread else 0
        quotes[at] = (*(top - v - wide for v in (opening, low, high, close)), wide)
    signals = [(name, at, top - a, top - b, why) for name, at, a, b, why in world.signals]
    straight = world
    if not spread:
        flat = {at: (*values[:4], 0) for at, values in world.quotes.items()}
        straight = replace(world, quotes=flat)
    return straight, replace(world, long=not world.long, quotes=quotes, signals=signals)


@pytest.mark.parametrize("spread", [False, True])
def test_a_long_on_mirrored_prices_is_a_short(spread):
    """In points, so the pair is one that is quoted in USD and money is the same as well."""
    # Every signal has a place, so one refusal does not move the others.
    free = {"places": 10**6, "leverage": 10**9, "sizing": ("lot", Decimal("0.1")), "swap": None}
    seen = Counter()
    for pair, drawn_world in accounts(40, balance=Decimal(10**8), **free):
        if pair != "EURUSD":
            continue
        straight, mirrored = upside_down(drawn_world, spread)
        (one, first), (two, second) = followed(pair, straight), followed(pair, mirrored)
        reasons = [{s.id: why for s, why in engine.skipped} for engine in (one, two)]
        apart = {
            name
            for name in reasons[0].keys() | reasons[1]
            if reasons[0].get(name) != reasons[1].get(name)
        }
        told = []
        for engine, desk in ((one, first), (two, second)):
            # A long trade pays the spread of its entry and a short one that of its exits.
            paid = {n: replace(m, spread=Decimal(0)) for n, m in desk.money.items()}
            told.append(
                {
                    t.signal.id: (
                        *(t.time_us, t.moment, t.lots, t.left, t.spread, t.nights, t.marks),
                        t.price - t.signal.stop,
                        paid[t.number],
                        [(e.time_us, e.kind, e.lots, e.price - t.price) for e in t.exits],
                    )
                    for t in engine.trades
                    if t.signal.id not in apart
                }
            )
        assert told[0] == told[1]
        if spread:
            assert all(BY_BID & {r.get(name) for r in reasons} for name in apart)
        else:
            assert not apart and first.book.balance == second.book.balance
        assert (one.failed and one.failed[1]) == (two.failed and two.failed[1])
        seen["trades"] += len(told[0])
    assert seen["trades"] > 200


def test_the_book_is_the_account_to_the_cent():
    seen = Counter()
    for pair, world in accounts(60):
        engine, desk = followed(pair, world)
        rows = desk.book.rows
        balance = world.balance
        for row in rows:
            balance += row.amount
            assert row.balance == balance and row.amount == row.amount.quantize(Decimal("0.01"))
        assert balance == desk.book.balance == desk.curve[-1][1]
        for trade in engine.trades:
            own = [row for row in rows if row.trade == trade.number]
            told = desk.money[trade.number]
            assert told.net == sum(row.amount for row in own)
            assert told.commission == -sum(r.amount for r in own if r.kind == "commission")
            assert told.swap == sum(r.amount for r in own if r.kind == "swap")
            closed = sum(row.lots for row in own if row.kind in ("partial", "exit"))
            assert own[0].kind == "entry" and own[0].lots == trade.lots == closed + trade.left
            if pair != "EURUSD" or not trade.closed:
                continue
            # Every cent between the way of Bid and the result has a name.
            first = trade.quote - (trade.spread if world.long else 0)
            way = sum(
                (e.quote + (0 if world.long else e.spread) - first) * e.lots for e in trade.exits
            )
            costs = told.commission + told.spread + told.slippage - told.swap
            assert way == told.net + costs
            seen["named"] += 1
        seen["trades"] += len(engine.trades)
    assert seen["trades"] > 200 and seen["named"] > 50


def test_higher_costs_never_improve_the_same_trade():
    """With a lot that does not follow the balance and one stop with one target."""
    free = {"places": 10**6, "leverage": 10**9, "sizing": ("lot", Decimal("0.1"))}
    cheap = {"commission": Decimal(1), "slippage": 1, "swap": (Decimal(-1), Decimal(-1))}
    dearer = (
        {"commission": Decimal("1.5")},
        {"slippage": 6},
        {"swap": (Decimal("-1.5"), Decimal("-4"))},
        {"commission": Decimal(9), "slippage": 30, "swap": (Decimal(-9), Decimal(-9))},
    )
    seen = Counter()
    for pair, world in accounts(8, balance=Decimal(10**8), way={"order": 0}, **free):
        world = replace(world, **cheap)
        usual = {t.signal.id: d for t, d in results(pair, world)}
        for number, more in enumerate(dearer):
            for trade, result in results(pair, replace(world, **more)):
                less = usual[trade.signal.id]
                assert result <= less
                seen[number] += result < less
    assert all(seen[number] for number in range(len(dearer)))


def results(pair, world):
    engine, desk = followed(pair, world)
    return [(trade, desk.money[trade.number].net) for trade in engine.trades]


def test_the_order_of_signals_in_a_file_changes_nothing():
    traded = 0
    for number, (pair, world) in enumerate(accounts(30)):
        mixed = list(world.signals)
        Random(number).shuffle(mixed)
        (one, first), (two, second) = followed(pair, world), followed(pair, world, mixed)
        assert one.trades == two.trades and one.skipped == two.skipped
        assert first.book.rows == second.book.rows and first.curve == second.curve
        traded += len(one.trades)
    assert traded > 100


def broken(module, old, new):
    """A copy of a module with one line changed; the module itself stays as it is."""
    text = Path(module.__file__).read_text(encoding="utf8")
    assert text.count(old) == 1, (text.count(old), old)
    spec = importlib.util.spec_from_loader(f"{module.__name__}_broken", loader=None)
    copy = importlib.util.module_from_spec(spec)
    copy.__file__ = module.__file__
    sys.modules[copy.__name__] = copy  # A dataclass looks for its own module.
    try:
        exec(compile(text.replace(old, new), f"{module.__file__}:broken", "exec"), copy.__dict__)
    finally:
        del sys.modules[copy.__name__]
    return copy


STOPS = """        for trade in self.open:
            if quote.low <= trade.stop:
"""
BREAKAGES = {
    "stop not met by a touch": ("quote.low <= trade.stop:\n                self._stopped(trade, quote, \"inside\", trade.stop)\n        rest", "quote.low < trade.stop:\n                self._stopped(trade, quote, \"inside\", trade.stop)\n        rest"),
    "target not met by a touch": ("if quote.high >= trade.signal.target:", "if quote.high > trade.signal.target:"),
    "target before the stop": (STOPS, STOPS.replace("if", "if quote.high >= trade.aim:\n                self._take_profit(trade, quote)\n            elif")),
    "a moved stop works at once": ("        self._inside(quote)\n", "        self._move_stops(quote)\n        self._inside(quote)\n"),
    "the spread is paid twice": ("less = 0 if self.long else spread", "less = spread if self.long else 2 * spread"),
    "time is over a minute later": ("quote.time_us >= trade.due_us", "quote.time_us > trade.due_us"),
    "a stop is filled at its level after a gap": ('self._stopped(trade, quote, "open", quote.open)', 'self._stopped(trade, quote, "open", trade.stop)'),
    "no slippage on the way out": ("paid = price - self.rules.slippage", "paid = price"),
    "a place is free inside the minute": ("self.desk.admit(offer, self.open)", "self.desk.admit(offer, [t for t in self.open if t.left])"),
    "a target counts in the minute of a limit order": ("if not trade.closed and not self._met_unseen(trade, quote):", "if not trade.closed:"),
}  # fmt: skip


def noticed(monkeypatch, seeds=SEEDS, **changes):
    """Whether the comparison with the literal recount fails on some world."""
    for name, value in changes.items():
        monkeypatch.setattr(worlds, name, value)
    for seed in seeds:
        try:
            compare(*drawn(seed))
        except AssertionError:
            return True
    return False


@pytest.mark.parametrize("name", BREAKAGES)
def test_a_broken_engine_is_noticed(monkeypatch, name):
    copy = broken(product, *BREAKAGES[name])
    monkeypatch.setattr(copy, "Trade", product.Trade)
    assert noticed(monkeypatch, Engine=copy.Engine)


@pytest.mark.parametrize(
    "old, new",
    [
        # Lots are rounded up, or a loss of another currency is changed by the better side.
        (
            "(steps.numerator // steps.denominator) * self.step",
            "-(-steps.numerator // steps.denominator) * self.step",
        ),
        ("ask if amount > 0 else bid", "bid if amount > 0 else ask"),
        ("if 2 * rest > bottom or (2 * rest == bottom and whole % 2):", "if rest:"),
    ],
)
def test_broken_money_is_noticed(monkeypatch, old, new):
    copy = broken(money, old, new)
    changes = {name: getattr(copy, name) for name in ("Pair", "Lots", "Costs", "Sizing", "Swap")}
    assert noticed(monkeypatch, **changes)


def test_a_limit_order_filled_by_a_touch_is_noticed(monkeypatch):
    copy = broken(
        orders,
        "met = quote.low + quote.spread <= self.level - through",
        "met = quote.low + quote.spread <= self.level",
    )
    monkeypatch.setattr(orders.Order, "inside", copy.Order.inside)
    assert noticed(monkeypatch)


def test_the_worlds_are_equal_when_nothing_is_broken(monkeypatch):
    """The copy itself is not what the tests above notice."""
    copy = broken(
        product, "less = 0 if self.long else spread", "less = 0 if self.long else spread "
    )
    assert not noticed(monkeypatch, SEEDS[:12], Engine=copy.Engine)
