"""Small drawn markets for the backtest. Everything is written as for a long trade.

A minute is open, high, low, close of Bid and the spread. A short trade gets the same picture upside
down with Bid and Ask changed places, so both sides must give the same points.
"""

from types import SimpleNamespace

from liqva.domain.backtest.engine import Desk, Engine, Rules, Signal
from liqva.domain.backtest.ways import WAYS
from liqva.domain.backtest.ways.base import Way
from liqva.domain.trade import MINUTE, Minutes
from tests.unit.test_trade import Hours

M = MINUTE
TOP = 1_000


def flat(first, last, price=100, spread=0):
    return {minute: (price, price + 1, price - 1, price, spread) for minute in range(first, last)}


def bar(minute, values, long, top=TOP):
    opening, high, low, close, spread = values
    if not long:
        opening, high, low, close = (top - v - spread for v in (opening, low, high, close))
    return SimpleNamespace(
        time_us=minute * M, open=opening, high=high, low=low, close=close, spread=spread
    )


def market(
    bars,
    *,
    long=True,
    candles=4,
    step=5,
    spans=((0, 1_000),),
    end=1_000,
    breaks=(),
    through=False,
    top=TOP,
):
    spec = SimpleNamespace(
        target_bars=candles, observation_tf_s=step * 60, direction="long" if long else "short"
    )
    return Minutes(
        spec,
        Hours(spans),
        end * M,
        through,
        [bar(minute, values, long, top) for minute, values in sorted(bars.items())],
        lambda: [(minute * M, kind) for minute, kind in breaks],
    )


def signal(name="a", decision=0, stop=90, target=120, *, long=True, refused=None, top=TOP):
    turn = 0 if long else top
    return Signal(name, decision * M, stop - turn, target - turn, refused)


class Few(Desk):
    """Only so many trades at once, as an account would allow."""

    def __init__(self, places=1):
        self.places = places

    def admit(self, quote, price, stop, busy):
        return super().admit(quote, price, stop, busy) if busy < self.places else "position_open"


def told(trade, turn=0):
    """Entry minute and price, then every exit, as for a long trade."""
    done = [
        (e.kind, e.time_us // M, e.moment, None if e.price is None else e.price + turn)
        for e in trade.exits
    ]
    return (trade.time_us // M, trade.price + turn, *done)


def trades(
    bars,
    signals=None,
    *,
    mode="account",
    desk=None,
    order=None,
    way=WAYS["market-one-target-v1"],
    numbers=None,
    last=True,
    **options,
):
    """The engine after one piece of time, with its trades and skips told as for a long trade.

    `order` stands for a whole way: it only says how to enter.
    """
    long = options.pop("long", True)
    rules = {k: options.pop(k) for k in ("slippage", "through_points", "buffer") if k in options}
    engine = Engine(
        Rules(
            mode,
            rules.get("slippage", 0),
            rules.get("through_points", 1),
            rules.get("buffer", 5) * M,
        ),
        desk or Desk(),
        way if order is None else Way("order-test-v1", "", "", lambda idea, numbers: order(idea)),
        numbers or {},
        options.pop("evenings", ()),
    )
    engine.run(market(bars, long=long, **options), signals or [signal(long=long)], last)
    turn = 0 if long else TOP
    return SimpleNamespace(
        engine=engine,
        trades=[told(trade, turn) for trade in engine.trades],
        marks=[trade.marks for trade in engine.trades],
        skipped=[(s.id, reason) for s, reason in engine.skipped],
    )
