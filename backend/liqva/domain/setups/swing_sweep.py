"""A confirmed Swing is taken, the price closes back, the target is the opposite Swing."""

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import ClassVar, Literal

from liqva.domain.features import BarRecord, BarSeriesRef, FeatureSeriesRef, SwingSpec, iter_swings
from liqva.domain.setups.base import (
    MAX_WAIT,
    Candidate,
    CandlePrices,
    Formation,
    Level,
    OriginFact,
    Parameter,
    Setup,
    SetupSpec,
    Step,
    Wait,
    setup_candles,
)
from liqva.domain.setups.long_life import (
    MAX_CALENDAR_WAIT,
    MAX_SETUP_WAIT,
    Candle,
    LongLife,
    SetupWait,
    Wake,
    strict_extreme,
)


def sweep_seconds(zone_tf_s: int) -> int:
    """A day, or 24 setup candles if they last longer. Minute levels are too many for a day."""
    return 288 * 60 if zone_tf_s == 60 else max(86_400, 24 * zone_tf_s)


RECLAIM = setup_candles(3, 1)


@dataclass(frozen=True)
class SweepSpec(SetupSpec):
    sweep_bars: int = Wait(sweep_seconds)
    reclaim_bars: int = RECLAIM
    active_limit: int = 1024  # A level waits a whole day whatever the price does above it.
    version: str = "swing-sweep-reclaim-v1"

    phases: ClassVar = {"await_sweep": "sweep_bars", "await_reclaim": "reclaim_bars"}
    origin_kind: ClassVar[str] = "hypothesis-level"
    formed_reason: ClassVar[str] = "swing_confirmed"
    stop_reason: ClassVar[str] = "close_beyond_sweep"
    same_candle: ClassVar = frozenset({"await_reclaim"})
    premature: ClassVar = {"await_sweep": ("invalidated", "taken_before_known")}
    expired_reasons: ClassVar = {"await_sweep": "not_swept", "await_reclaim": "not_reclaimed"}
    one_entry: ClassVar[bool] = True

    def detect(self, records: Iterable[BarRecord], series: BarSeriesRef) -> Iterator[OriginFact]:
        side: Literal["high", "low"] = "low" if self.direction == "long" else "high"
        spec = SwingSpec(self.zone_tf_s, self.swing_left, self.swing_right, side)
        return iter_swings(records, FeatureSeriesRef(series, spec))

    def origin(self, fact: OriginFact) -> Level | None:
        return Level(fact.value, fact.event_time_us) if isinstance(fact.value, Decimal) else None

    def advance(self, candidate: Candidate, bar: CandlePrices) -> tuple[str | None, str]:
        level, long = candidate.origin.price, self.direction == "long"
        tip = bar.low if long else bar.high
        if candidate.phase == "await_sweep":
            if tip < level if long else tip > level:
                candidate.memo = tip
                return "await_reclaim", "level_swept"
            return None, ""
        candidate.memo = self._farthest((candidate.memo, tip))
        if bar.close > level if long else bar.close < level:
            candidate.stop = candidate.memo
            return "confirmed", "closed_back"
        return None, ""

    def lead(self, together: list[Candidate]) -> Candidate:
        """One move is one entry: the farthest level, stopped beyond the farthest price."""
        price = self._farthest(c.origin.price for c in together)
        # Equal levels: the latest one, as for equal targets.
        winner = max(
            (c for c in together if c.origin.price == price), key=lambda c: c.origin.pivot_us
        )
        winner.stop = self._farthest(c.stop for c in together if c.stop is not None)
        return winner

    def _farthest(self, prices: Iterable[Decimal]) -> Decimal:
        return min(prices) if self.direction == "long" else max(prices)


@dataclass(frozen=True)
class LongSweepSpec(LongLife, SweepSpec):
    """The same level, sweep and return; the level waits through closures and silence."""

    sweep_bars: int = SetupWait(sweep_seconds)
    # As in the first version, but never more than a day.
    reclaim_bars: int = Wait(lambda tf: min(86_400, RECLAIM.seconds(tf)))
    version: str = "swing-sweep-reclaim-v2"

    waits_through_close: ClassVar = frozenset({"await_sweep", "await_reclaim"})
    setup_candle_steps: ClassVar = frozenset({"await_sweep"})

    @property
    def shape(self) -> tuple[int, int]:
        return self.swing_left + self.swing_right + 1, self.swing_left

    def found(self, window: Sequence[Candle]) -> Level | None:
        side: Literal["high", "low"] = "low" if self.direction == "long" else "high"
        price = strict_extreme(window, self.swing_left, side)
        return None if price is None else Level(price, window[self.swing_left].start_us)

    def wakes_at(self, candidate: Candidate) -> Wake | None:
        if candidate.phase != "await_sweep":
            return None
        price = candidate.origin.price
        return Wake(below=price) if self.direction == "long" else Wake(above=price)


SETUP = Setup(
    current=False,
    spec=SweepSpec,
    name="Зняття ліквідності",
    description=(
        "Ціна проходить за підтверджений Swing і закривається назад. Ціль — найближчий свіжий "
        "Swing з протилежного боку. Скасування — закриття за найдальшою ціною зняття."
    ),
    steps=(
        Step("await_sweep", "Рівень Swing", "Swing підтверджено, рівень ще не знято"),
        Step("await_reclaim", "Рівень знято", "Ціна пройшла за рівень"),
        Step("confirmed", "Повернення", "Свічка закрилася назад по інший бік рівня"),
    ),
    parameters=(
        Parameter(
            "sweep_bars",
            "Чекати зняття",
            MAX_WAIT,
            "Скільки свічок {entry} рівень чекає на ціну",
        ),
        Parameter(
            "reclaim_bars",
            "Чекати повернення",
            MAX_WAIT,
            "Скільки свічок {entry} після свічки зняття чекати на закриття назад",
        ),
    ),
)
SWEEP = Parameter(
    "sweep_bars",
    "Чекати зняття",
    MAX_SETUP_WAIT,
    "Скільки свічок {setup} рівень чекає на ціну",
    unit="setup",
    maxima=MAX_CALENDAR_WAIT,
)
LONG_SETUP = replace(
    SETUP,
    spec=LongSweepSpec,
    parameters=(SWEEP, *SETUP.parameters[1:]),
    current=True,
    plans=("nearest-swing-v1", "risk-multiple-v1", "setup-swing-v1"),
    formation=Formation(
        "Зняття ліквідності",
        "Ціна проходить за підтверджений Swing і закривається назад. Стоп — найдальша ціна зняття.",
    ),
)
