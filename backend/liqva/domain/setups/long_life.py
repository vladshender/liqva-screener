"""What a setup declares to wait through closures and silence, and the candles it waits on.

The rules themselves live in `liqva.domain.long_life` and are the same for every setup.
"""

from abc import abstractmethod
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, ClassVar, Literal, NamedTuple

from liqva.domain.features import BarRecord, BarSeriesRef
from liqva.domain.setups.base import (
    Candidate,
    CandlePrices,
    InputBar,
    OriginFact,
    SetupSpec,
    Wait,
)

MAX_SETUP_WAIT = 500  # The most setup candles a formation may live.
Kind = Literal["quoted", "silent", "gap", "not_loaded", "closed"]
EVIDENCE: dict[Kind, tuple[str, str]] = {
    "quoted": ("complete", ""),
    "silent": ("excluded", "no_quotes"),
    "gap": ("unknown", "gap"),
    "not_loaded": ("unknown", "not_loaded"),
    "closed": ("excluded", "declared_closed"),
}
KINDS: dict[tuple[str, str], Kind] = {evidence: kind for kind, evidence in EVIDENCE.items()}


@dataclass(frozen=True, slots=True)
class Candle:
    """One candle of a grid. Only a quoted one has prices; a closure has only its first candle."""

    start_us: int
    end_us: int
    available_at_us: int  # Since when its kind can no longer change.
    kind: Kind
    prices: CandlePrices | None = None
    gap_minutes: int = 0  # Its minutes that belong to long gaps.

    def input(self, *, prices: bool = True) -> InputBar:
        return InputBar(
            self.start_us,
            self.end_us,
            self.available_at_us,
            *EVIDENCE[self.kind],
            self.prices if prices else None,
        )


class SetupWait(Wait):
    """A default number of setup candles, with the time of the first version of the setup."""

    def candles(self, zone_tf_s: int, observation_tf_s: int) -> int:
        return self.seconds(zone_tf_s) // zone_tf_s


class Wake(NamedTuple):
    """Nothing can happen to a case until a candle trades at or beyond one of these prices."""

    below: Decimal | None = None
    above: Decimal | None = None


@dataclass(frozen=True)
class LongLife(SetupSpec):
    """A setup whose formations wait in trading time, through closures and missing quotes.

    It declares the shape of its formation, which steps wait through a closure and which are
    counted in setup candles. After an entry a closure ends the case for every setup.
    """

    active_limit: int = 4096
    window_rule: str = "trading-bar-release-half-open-v2"
    quality_rule: str = "skip-silence-mark-long-gaps-v2"

    waits_through_close: ClassVar[frozenset[str]]
    setup_candle_steps: ClassVar[frozenset[str]] = frozenset()

    @property
    @abstractmethod
    def shape(self) -> tuple[int, int]:
        """How many quoted candles make a formation, and the place of the one that names it."""

    @abstractmethod
    def found(self, window: Sequence[Candle]) -> Any | None:
        """The candidate's own data if these quoted candles are a formation."""

    def wakes_at(self, candidate: Candidate) -> Wake | None:
        """Only to look less often: None means that every candle matters to this step."""
        return None

    def wait(self, step: str) -> int:
        """The length of a step in entry candles."""
        count = getattr(self, self.phases.get(step, "target_bars"))
        assert type(count) is int
        if step in self.setup_candle_steps:
            count *= self.zone_tf_s // self.observation_tf_s
        return count

    def detect(self, records: Iterable[BarRecord], series: BarSeriesRef) -> Iterator[OriginFact]:
        raise NotImplementedError("the mechanism collects the candles for `found`")

    def origin(self, fact: OriginFact) -> Any | None:
        raise NotImplementedError("the mechanism collects the candles for `found`")


def strict_extreme(
    window: Sequence[Candle], place: int, side: Literal["high", "low"]
) -> Decimal | None:
    """The price of a Swing: strictly beyond every other candle of its window."""
    prices: list[Decimal] = [getattr(candle.prices, side) for candle in window]
    price = prices.pop(place)
    if all(price > other if side == "high" else price < other for other in prices):
        return price
    return None
