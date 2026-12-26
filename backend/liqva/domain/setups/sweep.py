"""A level is taken and the price closes back: the rules, wherever the level comes from."""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Decimal
from typing import ClassVar

from liqva.domain.setups.base import (
    MAX_WAIT,
    Candidate,
    CandlePrices,
    Parameter,
    SetupSpec,
    Step,
    Wait,
    setup_candles,
)
from liqva.domain.setups.long_life import LongLife, Wake

RECLAIM = setup_candles(3, 1)
# As in the first version, but never more than a day.
LONG_RECLAIM = Wait(lambda tf: min(86_400, RECLAIM.seconds(tf)))


@dataclass(frozen=True)
class SweepRules(SetupSpec):
    stop_reason: ClassVar[str] = "close_beyond_sweep"
    same_candle: ClassVar = frozenset({"await_reclaim"})
    premature: ClassVar = {"await_sweep": ("invalidated", "taken_before_known")}
    expired_reasons: ClassVar = {"await_sweep": "not_swept", "await_reclaim": "not_reclaimed"}
    one_entry: ClassVar[bool] = True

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
class LongSweepRules(LongLife, SweepRules):
    """The same through closures and silence."""

    waits_through_close: ClassVar = frozenset({"await_sweep", "await_reclaim"})

    def wakes_at(self, candidate: Candidate) -> Wake | None:
        if candidate.phase != "await_sweep":
            return None
        price = candidate.origin.price
        return Wake(below=price) if self.direction == "long" else Wake(above=price)


TAKEN = Step("await_reclaim", "Рівень знято", "Ціна заходила за рівень")
RETURNED = Step("confirmed", "Повернення", "Свічка закрилася назад по інший бік рівня")
RETURN = Parameter(
    "reclaim_bars",
    "Чекати повернення",
    MAX_WAIT,
    "Скільки свічок {entry} після свічки зняття чекати на закриття назад",
)
