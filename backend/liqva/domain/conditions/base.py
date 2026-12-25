"""What a condition of a larger timeframe declares, and what it answers about one entry.

A condition is a name, a number of candles and a function of the state. It sees only what was
known when the entry was decided: reading candles, groups of entries and evidence are not its own.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Literal, Protocol

from liqva.domain.setups.base import Parameter
from liqva.domain.setups.long_life import Candle

# From five minutes: the smallest setup candle is a minute, and a layer is always larger.
CONTEXT_TIMEFRAMES = (300, 900, 3_600, 14_400, 28_800, 86_400, 604_800, 2_592_000)
State = Literal["match", "other", "unknown"]


class Calendar(Protocol):
    def reach(self, moment_us: int, count: int, timeframe_s: int) -> int:
        """The end of the trading candle `count` places before the first one that ends at or
        after a moment."""
        ...


@dataclass(frozen=True)
class View:
    """The larger timeframe as it was known at the decision of one entry."""

    candles: Sequence[Candle]  # Every one available by then, oldest first.
    price: Decimal  # Of the entry.
    direction: Literal["long", "short"]
    timeframe_s: int
    bars: int
    decision_us: int
    hours: Calendar


@dataclass(frozen=True)
class Verdict:
    state: State
    reason: str
    candles: tuple[Candle, ...] = ()  # Those that decided, oldest first.
    levels: Mapping[str, Decimal] = field(default_factory=dict)


# The answer depends on candles before the first one given. They are read and the condition is
# asked again; the answer stays only when nothing earlier exists.
EARLIER = Verdict("unknown", "history_start")


def missing(candle: Candle) -> Verdict:
    """A candle that could change the answer is not loaded."""
    return Verdict("unknown", "not_loaded", (candle,))


@dataclass(frozen=True)
class Condition:
    """Everything the request, the calculation, the report and the form need to know about it."""

    id: str
    name: str
    short: str  # After the timeframe: «4 год: у зоні FVG».
    description: str
    bars: Parameter
    usual: Mapping[int, int]  # The number of candles of every timeframe, unless one is named.
    state: Callable[[View], Verdict]
