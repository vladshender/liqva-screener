"""A confirmed Swing is taken, the price closes back, the target is the opposite Swing."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from decimal import Decimal
from typing import ClassVar, Literal

from liqva.domain.features import BarRecord, BarSeriesRef, FeatureSeriesRef, SwingSpec, iter_swings
from liqva.domain.setups.base import (
    ByTimeframe,
    Candidate,
    CandlePrices,
    Level,
    OriginFact,
    Parameter,
    Setup,
    SetupSpec,
    Step,
)


@dataclass(frozen=True)
class SweepSpec(SetupSpec):
    sweep_bars: int = 288
    reclaim_bars: int = ByTimeframe(3, 12)
    active_limit: int = 1024  # A level waits a whole day whatever the price does above it.
    version: Literal["swing-sweep-reclaim-v1"] = "swing-sweep-reclaim-v1"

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


SETUP = Setup(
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
        Parameter("sweep_bars", "Чекати зняття", 2880, "Скільки свічок 5 хв рівень чекає на ціну"),
        Parameter(
            "reclaim_bars",
            "Чекати повернення",
            288,
            "Скільки свічок 5 хв після свічки зняття чекати на закриття назад",
        ),
    ),
)
