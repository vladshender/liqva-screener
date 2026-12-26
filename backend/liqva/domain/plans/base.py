"""What a plan of a trade declares, and what it may know about one entry.

A plan is a name, its numbers and a function of the levels. It says where a trade is stopped and
where it takes its profit, or why there is no trade. The entry, the way of the price and the
result are the same for every plan and are not its own.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import NamedTuple, Protocol

from liqva.domain.setups.base import SetupSpec, Uses
from liqva.domain.setups.long_life import Candle

NO_TARGET = "no_target"


class Past(Protocol):
    """What was known when one entry was decided, and nothing later."""

    def candles(self, timeframe_s: int, count: int) -> Sequence[Candle]:
        """Those known among the last `count` trading candles, oldest first."""
        ...

    def farthest(self, since_us: int) -> int | None:
        """The farthest price towards the target since a moment, by every closed minute."""
        ...


@dataclass(frozen=True)
class Opening:
    """One entry. Prices are whole points of the instrument, by Bid."""

    spec: SetupSpec
    price: int  # The first one after the decision: the entry itself.
    close: int  # The last one known at the decision.
    stop: int  # The level of the setup.
    target: int | None  # The Swing the setup has chosen, if there was one.
    points: Callable[[Decimal], int]
    past: Past

    @property
    def sign(self) -> int:
        return 1 if self.spec.direction == "long" else -1


class Levels(NamedTuple):
    stop: int
    target: int


@dataclass(frozen=True)
class PlanParameter:
    name: str
    label: str
    note: str
    usual: int
    minimum: int
    maximum: int
    words: tuple[str, ...] = ()  # In a sentence, one for each value from the least to the most.


@dataclass(frozen=True)
class Plan:
    """Everything the request, the calculation, the report and the form need to know about it."""

    id: str  # Ends with the version: a changed rule is a new plan.
    name: str
    short: str  # After the name of the setup; `{name of a parameter}` stands for its value.
    choice: str  # In the list of targets, with the same places for values.
    description: str
    # Where the target is, in one sentence; `{name of a parameter}` stands for the words of its value.
    target_long: str
    target_short: str
    levels: Callable[[Opening, Mapping[str, int]], Levels | str]
    uses: Uses  # By its levels, whatever the setup is.
    parameters: tuple[PlanParameter, ...] = ()
    # Why there may be no trade, besides the reasons that are the same for every plan.
    reasons: Mapping[str, str] = field(default_factory=dict)
    through_close: bool = False  # Whether a trade is held while the market is closed.
