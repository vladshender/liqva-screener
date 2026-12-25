"""When a trade may be entered: hours of the day by the local clock of a city.

Only the decision of an entry is asked. The clock changes with the season, so an hour of a city
is not one hour of UTC.
"""

from dataclasses import dataclass
from datetime import timedelta
from functools import lru_cache

from liqva.domain.v2 import TimeRange
from liqva.fx_calendar import EPOCH, zone_info

CITIES = {"london": "Europe/London", "new_york": "America/New_York"}
MINUTE = 60_000_000
HOUR = 60 * MINUTE
DAY = 24 * HOUR
DAY_MINUTES = 1_440


@lru_cache(maxsize=1 << 17)
def _offset(city: str, utc_hour: int) -> int:
    """How far the clock is ahead of UTC. Both cities change it on a whole hour of UTC."""
    moment = EPOCH + timedelta(hours=utc_hour)
    ahead = moment.astimezone(zone_info(CITIES[city])).utcoffset()
    assert ahead is not None
    return ahead // timedelta(microseconds=1)


def _local(city: str, moment_us: int) -> int:
    return moment_us + _offset(city, moment_us // HOUR)


@dataclass(frozen=True)
class EntryHours:
    """From one minute of the local day, inclusive, to another, exclusive; maybe over midnight."""

    city: str
    start: int
    end: int

    def __post_init__(self) -> None:
        if (
            self.city not in CITIES
            or not 0 <= self.start < DAY_MINUTES
            or not 0 <= self.end < DAY_MINUTES
            or self.start == self.end
        ):
            raise ValueError("invalid_hypothesis_hours")

    @property
    def minutes(self) -> int:
        return (self.end - self.start) % DAY_MINUTES

    def allows(self, decision_us: int) -> bool:
        at = _local(self.city, decision_us) % DAY
        since, until = at >= self.start * MINUTE, at < self.end * MINUTE
        return since and until if self.start < self.end else since or until

    def hour(self, moment_us: int) -> int:
        """The hour that the local clock shows."""
        return _local(self.city, moment_us) // HOUR % 24

    def utc_hours(self, hour: int, period: TimeRange) -> tuple[int, ...]:
        """Every hour of UTC that a local hour falls on in a period, whatever candles it has."""
        moments = [*range(period.start_us, period.end_us, DAY), period.end_us - 1]
        ahead = {_offset(self.city, moment // HOUR) // HOUR for moment in moments}
        return tuple(sorted((hour - offset) % 24 for offset in ahead))
