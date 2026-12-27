"""Ways that only tests have: a part of the profit, breakeven, a trailing stop and waiting orders."""

from fractions import Fraction

from liqva.domain.backtest.orders import Order
from liqva.domain.backtest.ways.base import Take, Way
from liqva.domain.trade import MINUTE


def enter(idea, numbers):
    """By the market, or so many points better or worse than the last known price."""
    kind = ("market", "limit", "stop")[numbers.get("order", 0)]
    if kind == "market" or idea.close is None:
        return Order()
    away = -numbers["away"] if kind == "limit" else numbers["away"]
    expires = numbers.get("minutes")
    until = None if expires is None else idea.decision_us + expires * MINUTE
    return Order(kind, idea.close + away, until)


def parts(entry, numbers):
    """So many percent at so many risks from the entry, if the target is farther."""
    risk, found = entry.price - entry.stop, []
    for name in ("first", "second"):
        if numbers.get(f"{name}_percent"):
            level = entry.price + risk * numbers[f"{name}_tenths"] // 10
            before = found[-1].level if found else entry.price
            if before < level < entry.target:
                found.append(Take(level, Fraction(numbers[f"{name}_percent"], 100)))
    return tuple(found)


def lead(seen, numbers):
    """To breakeven after so many risks, and so many points behind the farthest price."""
    risk, wanted = seen.entry.price - seen.entry.stop, []
    even = numbers.get("even_tenths")
    if even and 10 * (seen.best - seen.entry.price) >= even * risk:
        wanted.append(seen.breakeven)
    if numbers.get("behind"):
        wanted.append(seen.best - numbers["behind"])
    return max(wanted, default=None)


ANY = Way(
    id="any-test-v1",
    name="Усе одразу",
    description="Спосіб лише для тестів.",
    order=enter,
    takes=parts,
    stop=lead,
)
