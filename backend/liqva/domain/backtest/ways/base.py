"""What a way to lead a trade declares, and what it may know.

A setup gives a direction, a stop and a target. A way says how to enter, where to take a part of the
profit and where to move the stop. It is written once, as for a long trade: all prices are turned
towards the target, as `liqva.domain.backtest.orders` tells. The engine fills the orders, keeps the
order of events and never lets a stop move away; it does not know what a way is called.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from fractions import Fraction
from typing import NamedTuple

from liqva.domain.backtest.orders import Order
from liqva.domain.plans.base import PlanParameter

Numbers = Mapping[str, int]


class Idea(NamedTuple):
    """A signal at its decision."""

    decision_us: int
    stop: int
    target: int
    close: int | None  # The last price known then, by the side a trade leaves by.


class Entry(NamedTuple):
    """A trade that has just begun."""

    price: int  # As it was paid.
    stop: int
    target: int


class Take(NamedTuple):
    """A part of the first size closed at a level, before the target closes the rest."""

    level: int
    share: Fraction


class Seen(NamedTuple):
    """An open trade when a minute has closed."""

    entry: Entry
    stop: int  # Where it is now.
    best: int  # The farthest price since the entry, by the side the trade leaves by.
    close: int
    breakeven: int  # Leaving at this price returns the spread and the commission.


def no_takes(entry: Entry, numbers: Numbers) -> tuple[Take, ...]:
    return ()


@dataclass(frozen=True)
class Way:
    id: str  # Ends with the version.
    name: str
    description: str
    order: Callable[[Idea, Numbers], Order]
    takes: Callable[[Entry, Numbers], tuple[Take, ...]] = no_takes  # From the nearest.
    # Where the stop should be from the next minute on; None leaves it where it is.
    stop: Callable[[Seen, Numbers], int | None] | None = None
    parameters: tuple[PlanParameter, ...] = ()
    through_close: bool = False  # Whether a trade is held while the market is closed.
