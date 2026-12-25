"""The high or the low of some hours of a day as a level: which hours, and which days have it.

There is a city and two moments of its clock, no names of sessions. A window is one such day of
hours. It is whole when the market is open all through it by the calendar, so whether it is whole
and when the next whole one ends is known in advance.
"""

from dataclasses import dataclass
from typing import Literal, Protocol, get_args

from liqva.domain.city_hours import DAY, HOUR, MINUTE, CityHours, local, offset
from liqva.domain.v2 import TimeRange

# Why a window gives no level: a part of it is closed, a long gap, data that is not loaded, or it
# was open and loaded but nothing was quoted. If there are several, the closure comes first, and
# data that is not loaded before a gap, as in a single candle.
Refusal = Literal["closed", "gap", "not_loaded", "no_quotes"]
REFUSALS: tuple[Refusal, ...] = get_args(Refusal)
MAX_CLOSED_DAYS = 60  # No market is closed for so long: a guard, not a rule.


class Sessions(Protocol):
    def between(self, start_us: int, end_us: int) -> tuple[TimeRange, ...]: ...


@dataclass(frozen=True)
class LevelWindow:
    """One window with trading: its level or the reason why it has none, and since when it is
    known. That moment decides which period owns the window, as it does for a case."""

    start_us: int
    end_us: int
    known_us: int
    refused: Refusal | None


@dataclass(frozen=True)
class LevelHours(CityHours):
    """The hours of every day whose highest or lowest price is a level."""

    def fits(self, timeframe_s: int) -> bool:
        """Whether every window is made of whole candles."""
        step = timeframe_s // 60
        return self.start % step == 0 and self.end % step == 0 and self.minutes >= step

    def _moment(self, wall_us: int) -> int:
        """When the clock shows a time. The hour that a change of the clock repeats or leaves out
        falls on a closed market, so there it only has to be one definite moment."""
        near = wall_us - offset(self.city, wall_us // HOUR)
        return wall_us - offset(self.city, near // HOUR)

    def _day(self, moment_us: int) -> int:
        return local(self.city, moment_us) // DAY

    def of_day(self, day: int) -> TimeRange | None:
        """The window that begins on a local day, counted from 1970.

        None if the clock skips these hours on that day, always while the market is closed.
        """
        wall = day * DAY + self.start * MINUTE
        start, end = self._moment(wall), self._moment(wall + self.minutes * MINUTE)
        return TimeRange(start, end) if start < end else None

    def at(self, moment_us: int) -> TimeRange | None:
        """The window that a moment is in."""
        wall = local(self.city, moment_us)
        passed = (wall - self.start * MINUTE) % DAY
        if passed >= self.minutes * MINUTE:
            return None
        return self.of_day((wall - passed) // DAY)

    @staticmethod
    def whole(window: TimeRange, hours: Sessions) -> bool:
        return hours.between(window.start_us, window.end_us) == (window,)

    def following(self, window: TimeRange, hours: Sessions) -> TimeRange:
        """The next whole window: at its end the level of this one expires."""
        first = self._day(window.start_us) + 1
        for day in range(first, first + MAX_CLOSED_DAYS):
            found = self.of_day(day)
            if found is not None and self.whole(found, hours):
                return found
        raise ValueError("invalid_hypothesis_hours")

    def last_before(self, moment_us: int, hours: Sessions) -> TimeRange | None:
        """The last whole window that ended by a moment."""
        last = self._day(moment_us)
        for day in range(last, max(1, last - MAX_CLOSED_DAYS), -1):
            found = self.of_day(day)
            if found and found.end_us <= moment_us and self.whole(found, hours):
                return found
        return None
