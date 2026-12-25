"""What a setup declares to wait through closures and silence, and the candles it waits on.

The rules themselves live in `liqva.domain.long_life` and are the same for every setup.
"""

from abc import abstractmethod
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, ClassVar, Literal, NamedTuple

from liqva.domain.features import BarRecord, BarSeriesRef
from liqva.domain.level_hours import LevelHours
from liqva.domain.setups.base import (
    ALL_PAIRS,
    Candidate,
    CandlePrices,
    InputBar,
    OriginFact,
    PAIRS,
    SetupSpec,
    Wait,
)
from liqva.domain.v2 import CALENDAR_TIMEFRAMES, FX_DAY, FX_MONTH, FX_WEEK

MAX_SETUP_WAIT = 500  # The most setup candles a formation may live.
MAX_CALENDAR_WAIT = {FX_WEEK: 104, FX_MONTH: 24}
# The usual life of a formation, chosen before any result was seen.
CALENDAR_WAIT = {FX_DAY: 20, FX_WEEK: 12, FX_MONTH: 6}
# Days, weeks and months follow the calendar, join over closures and forgive small losses.
CALENDAR_RULES = {
    "window_rule": "trading-calendar-release-half-open-v3",
    "quality_rule": "join-closures-tolerate-gaps-v3",
}
# In place of the field with the length of a step.
BY_SOURCE = ""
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
    """A default number of setup candles: up to 8 hours, the time of the first version."""

    def candles(self, zone_tf_s: int, observation_tf_s: int) -> int:
        return CALENDAR_WAIT.get(zone_tf_s) or self.seconds(zone_tf_s) // zone_tf_s


class Wake(NamedTuple):
    """Nothing can happen to a case until a candle trades at or beyond one of these prices."""

    below: Decimal | None = None
    above: Decimal | None = None


@dataclass(frozen=True)
class LongLife(SetupSpec):
    """A setup whose formations wait in trading time, through closures and missing quotes.

    It declares which steps wait through a closure and which are counted in setup candles. After
    an entry a closure ends the case for every setup. Where its formations come from is the
    business of the two classes below.
    """

    active_limit: int = 4096
    window_rule: str = "trading-bar-release-half-open-v2"
    quality_rule: str = "skip-silence-mark-long-gaps-v2"

    pairs: ClassVar = ALL_PAIRS
    waits_through_close: ClassVar[frozenset[str]]
    setup_candle_steps: ClassVar[frozenset[str]] = frozenset()

    def __post_init__(self) -> None:
        if self.calendar:
            for name, rule in CALENDAR_RULES.items():
                if getattr(self, name) == getattr(LongLife, name):
                    object.__setattr__(self, name, rule)
        super().__post_init__()

    def policy(self, name: str, default: object) -> object:
        return CALENDAR_RULES.get(name, default) if self.calendar else default

    @property
    def calendar(self) -> bool:
        """Whether the setup candles are days, weeks or months."""
        return self.zone_tf_s in CALENDAR_TIMEFRAMES

    @property
    def formation_skips(self) -> frozenset[Kind]:
        """What may lie between setup candles in a row; anything else breaks it."""
        return frozenset({"silent", "closed"} if self.calendar else {"silent"})

    def wakes_at(self, candidate: Candidate) -> Wake | None:
        """Only to look less often: None means that every candle matters to this step."""
        return None

    def until_source(self, step: str) -> bool:
        """Whether the source of the formation, and not a number, says when a step ends."""
        return self.phases.get(step) == BY_SOURCE

    def bars(self, step: str) -> int:
        count = getattr(self, self.phases.get(step, "target_bars"))
        assert type(count) is int
        return count

    def follows_calendar(self, step: str) -> bool:
        """Whether a step lasts for whole days, weeks or months, whose length is not a number."""
        return self.calendar and step in self.setup_candle_steps

    def wait(self, step: str) -> int:
        """The length of a step in entry candles, unless it has another end."""
        assert not self.follows_calendar(step) and not self.until_source(step)
        if step in self.setup_candle_steps:
            return self.bars(step) * (self.zone_tf_s // self.observation_tf_s)
        return self.bars(step)

    def detect(self, records: Iterable[BarRecord], series: BarSeriesRef) -> Iterator[OriginFact]:
        raise NotImplementedError("the mechanism collects the candles itself")

    def origin(self, fact: OriginFact) -> Any | None:
        raise NotImplementedError("the mechanism collects the candles itself")


@dataclass(frozen=True)
class CandleShape(LongLife):
    """Formations of some setup candles in a row."""

    @property
    @abstractmethod
    def shape(self) -> tuple[int, int]:
        """How many quoted candles make a formation, and the place of the one that names it."""

    @abstractmethod
    def found(self, window: Sequence[Candle]) -> Any | None:
        """The candidate's own data if these quoted candles are a formation."""


@dataclass(frozen=True)
class HoursLevel(LongLife):
    """Formations of the entry candles of some hours: a Long has their low, a Short their high.

    The setup candles have no part in it. A step declared as `BY_SOURCE` lasts until the end of
    the next whole window of the same hours. The hours here are the usual ones, for the form: a
    request always names its own.
    """

    level_hours: LevelHours = LevelHours("london", 0, 8 * 60)

    pairs: ClassVar = PAIRS  # A day has one level, whatever the candles of a setup are.
    origin_kind: ClassVar[str] = "hypothesis-level"
    formed_reason: ClassVar[str] = "hours_ended"

    def __post_init__(self) -> None:
        super().__post_init__()
        if not self.level_hours.fits(self.observation_tf_s):
            raise ValueError("invalid_hypothesis_hours")

    @property
    def formation_tf_s(self) -> int:
        return self.observation_tf_s


def strict_extreme(
    window: Sequence[Candle], place: int, side: Literal["high", "low"]
) -> Decimal | None:
    """The price of a Swing: strictly beyond every other candle of its window."""
    prices: list[Decimal] = [getattr(candle.prices, side) for candle in window]
    price = prices.pop(place)
    if all(price > other if side == "high" else price < other for other in prices):
        return price
    return None
