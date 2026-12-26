"""A confirmed Swing is taken, the price closes back, the target is the opposite Swing."""

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import ClassVar, Literal

from liqva.domain.features import BarRecord, BarSeriesRef, FeatureSeriesRef, SwingSpec, iter_swings
from liqva.domain.setups.base import (
    MAX_WAIT,
    Formation,
    Level,
    OriginFact,
    Parameter,
    Setup,
    Step,
    Uses,
    Wait,
)
from liqva.domain.setups.long_life import (
    MAX_CALENDAR_WAIT,
    MAX_SETUP_WAIT,
    Candle,
    CandleShape,
    SetupWait,
    strict_extreme,
)
from liqva.domain.setups.sweep import (
    LONG_RECLAIM,
    RECLAIM,
    RETURN,
    RETURNED,
    TAKEN,
    LongSweepRules,
    SweepRules,
)


def sweep_seconds(zone_tf_s: int) -> int:
    """A day, or 24 setup candles if they last longer. Minute levels are too many for a day."""
    return 288 * 60 if zone_tf_s == 60 else max(86_400, 24 * zone_tf_s)


@dataclass(frozen=True)
class SweepSpec(SweepRules):
    sweep_bars: int = Wait(sweep_seconds)
    reclaim_bars: int = RECLAIM
    active_limit: int = 1024  # A level waits a whole day whatever the price does above it.
    version: str = "swing-sweep-reclaim-v1"

    phases: ClassVar = {"await_sweep": "sweep_bars", "await_reclaim": "reclaim_bars"}
    origin_kind: ClassVar[str] = "hypothesis-level"
    formed_reason: ClassVar[str] = "swing_confirmed"

    def detect(self, records: Iterable[BarRecord], series: BarSeriesRef) -> Iterator[OriginFact]:
        side: Literal["high", "low"] = "low" if self.direction == "long" else "high"
        spec = SwingSpec(self.zone_tf_s, self.swing_left, self.swing_right, side)
        return iter_swings(records, FeatureSeriesRef(series, spec))

    def origin(self, fact: OriginFact) -> Level | None:
        return Level(fact.value, fact.event_time_us) if isinstance(fact.value, Decimal) else None


@dataclass(frozen=True)
class LongSweepSpec(CandleShape, LongSweepRules, SweepSpec):
    """The same level, sweep and return; the level waits through closures and silence."""

    sweep_bars: int = SetupWait(sweep_seconds)
    reclaim_bars: int = LONG_RECLAIM
    version: str = "swing-sweep-reclaim-v2"

    setup_candle_steps: ClassVar = frozenset({"await_sweep"})

    @property
    def shape(self) -> tuple[int, int]:
        return self.swing_left + self.swing_right + 1, self.swing_left

    def found(self, window: Sequence[Candle]) -> Level | None:
        side: Literal["high", "low"] = "low" if self.direction == "long" else "high"
        price = strict_extreme(window, self.swing_left, side)
        return None if price is None else Level(price, window[self.swing_left].start_us)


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
        TAKEN,
        RETURNED,
    ),
    parameters=(
        Parameter(
            "sweep_bars",
            "Чекати зняття",
            MAX_WAIT,
            "Скільки свічок {entry} рівень чекає на ціну",
        ),
        RETURN,
    ),
    uses=Uses(setup_timeframe=True, swing=True),  # The level itself is a Swing.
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
        "Ціна заходить нижче за Swing (недавнє дно) і закривається назад вище: тоді входимо в "
        "Long.",
        "Ціна заходить вище за Swing (недавня вершина) і закривається назад нижче: тоді входимо в "
        "Short.",
        "найдальша ціна, до якої дійшло зняття.",
    ),
)
