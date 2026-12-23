"""FVG, a return to it, a rejection candle, then the nearest fresh Swing as the target."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from decimal import Context
from typing import ClassVar, Literal

from liqva.domain.features import BarRecord, BarSeriesRef
from liqva.domain.fvg import ALGORITHM as FVG_ALGORITHM
from liqva.domain.fvg import FvgResult, FvgSeriesRef, FvgSpec, FvgZone, iter_fvgs
from liqva.domain.setups.base import (
    MAX_WAIT,
    Candidate,
    CandlePrices,
    OriginFact,
    Parameter,
    Setup,
    SetupSpec,
    Step,
    setup_candles,
)

MATH = Context(prec=100)


@dataclass(frozen=True)
class HypothesisSpec(SetupSpec):
    """Versioned candidate defaults. Semantic policy names are closed for v1."""

    return_bars: int = setup_candles(48, 24)
    rejection_bars: int = 12
    wick_numerator: int = 1
    wick_denominator: int = 2
    return_inclusive: bool = True
    require_zone_contact: bool = True
    strict_rejection_close: bool = True
    version: Literal["fvg-retest-rejection-swing-v1"] = "fvg-retest-rejection-swing-v1"
    fvg_rule: Literal["strict-three-candle-fvg-v1"] = FVG_ALGORITHM

    phases: ClassVar = {"await_return": "return_bars", "await_rejection": "rejection_bars"}
    origin_kind: ClassVar[str] = "hypothesis-zone"
    formed_reason: ClassVar[str] = "fvg_formed"
    stop_reason: ClassVar[str] = "close_beyond_far"

    def __post_init__(self) -> None:
        super().__post_init__()
        if (
            not 0 <= self.wick_numerator <= self.wick_denominator <= 1_000_000_000
            or self.wick_denominator == 0
        ):
            raise ValueError("invalid_hypothesis_bounds")

    def fvg_spec(self) -> FvgSpec:
        return FvgSpec(
            self.zone_tf_s, "bullish" if self.direction == "long" else "bearish", self.fvg_rule
        )

    def detect(self, records: Iterable[BarRecord], series: BarSeriesRef) -> Iterator[OriginFact]:
        return iter_fvgs(records, FvgSeriesRef(series, self.fvg_spec()))

    def origin(self, fact: OriginFact) -> FvgZone | None:
        assert isinstance(fact, FvgResult)
        return fact.value if isinstance(fact.value, FvgZone) else None

    def advance(self, candidate: Candidate, bar: CandlePrices) -> tuple[str | None, str]:
        zone, long = candidate.origin, self.direction == "long"
        near, far = (zone.upper, zone.lower) if long else (zone.lower, zone.upper)
        if self.broken(bar.close, far):
            return "invalidated", self.stop_reason
        if candidate.phase == "await_return":
            tip = bar.low if long else bar.high
            if (tip < near if long else tip > near) or (self.return_inclusive and tip == near):
                return "await_rejection", "returned_to_near"
            return None, ""
        contact = bar.low <= zone.upper and bar.high >= zone.lower
        beyond = (bar.close > near if long else bar.close < near) or (
            bar.close == near and not self.strict_rejection_close
        )
        wick = (
            MATH.subtract(min(bar.open, bar.close), bar.low)
            if long
            else MATH.subtract(bar.high, max(bar.open, bar.close))
        )
        spread = MATH.subtract(bar.high, bar.low)
        if (
            (contact or not self.require_zone_contact)
            and beyond
            and bar.high > bar.low
            and MATH.multiply(wick, self.wick_denominator)
            >= MATH.multiply(spread, self.wick_numerator)
        ):
            candidate.stop = far
            return "confirmed", "rejection_candle"
        return None, ""


SETUP = Setup(
    spec=HypothesisSpec,
    name="FVG → повернення → відбиття → Swing",
    description=(
        "Ціна залишає розрив між трьома свічками (FVG), повертається до нього й відбивається "
        "свічкою з довгою тінню. Ціль — найближчий свіжий Swing. "
        "Скасування — закриття за дальньою межею зони."
    ),
    steps=(
        Step("await_return", "Зона FVG", "Утворився розрив між першою і третьою свічкою"),
        Step("await_rejection", "Повернення до зони", "Ціна торкнулася ближньої межі зони"),
        Step("confirmed", "Відбиття", "Свічка з довгою тінню закрилася за ближньою межею"),
    ),
    parameters=(
        Parameter(
            "return_bars",
            "Чекати повернення",
            MAX_WAIT,
            "Скільки свічок {entry} зона чекає на повернення ціни",
        ),
        Parameter(
            "rejection_bars",
            "Чекати відбиття",
            MAX_WAIT,
            "Скільки свічок {entry} після повернення чекати на свічку відбиття",
        ),
        Parameter("wick_numerator", "Тінь: чисельник", 1000, "Частка тіні у свічці відбиття", 0),
        Parameter("wick_denominator", "Тінь: знаменник", 1000, "Частка тіні у свічці відбиття"),
    ),
)
