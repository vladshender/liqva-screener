"""How deep an account went: from its highest value to the lowest one after it, and by days."""

from bisect import bisect_right
from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass(frozen=True)
class Fall:
    """From a peak to the lowest value after it."""

    peak: Decimal
    peak_us: int
    low: Decimal
    low_us: int

    @property
    def drop(self) -> Decimal:
        return self.peak - self.low


class Drawdown:
    """The largest fall in money and the largest one in percent, which may be another."""

    def __init__(self, value: Decimal, time_us: int) -> None:
        self.peak, self.peak_us = value, time_us
        self.money = self.percent = Fall(value, time_us, value, time_us)

    def add(self, time_us: int, value: Decimal) -> None:
        if value > self.peak:
            self.peak, self.peak_us = value, time_us  # When it was first reached.
            return
        drop = self.peak - value
        if drop > self.money.drop:
            self.money = Fall(self.peak, self.peak_us, value, time_us)
        if drop * self.percent.peak > self.percent.drop * self.peak:
            self.percent = Fall(self.peak, self.peak_us, value, time_us)


@dataclass
class Day:
    """The value of an account when a day began and the lowest one until it ended."""

    start_us: int
    start: Decimal
    low: Decimal

    @property
    def drop(self) -> Decimal:
        return self.start - self.low


@dataclass
class Days:
    """The worst day by value. A day begins at given moments, whatever zone they come from."""

    starts: Sequence[int]
    now: Day
    worst: Day = field(init=False)

    def __post_init__(self) -> None:
        self.worst = self.now
        self.next_us = 0
        self._look(self.now.start_us)

    def _look(self, time_us: int) -> int:
        place = bisect_right(self.starts, time_us)
        self.next_us = self.starts[place] if place < len(self.starts) else 2**63
        return self.starts[place - 1] if place else time_us

    def begin(self, time_us: int, value: Decimal) -> None:
        """A new day, with the value the account had before it."""
        self.now = Day(self._look(time_us), value, value)

    def add(self, value: Decimal) -> None:
        if value < self.now.low:
            self.now.low = value
            if self.now.drop > self.worst.drop:
                self.worst = self.now
