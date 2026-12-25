"""Hours of the day by the local clock of a city, whatever they are used for.

The clock of a city may change with the season, so an hour of a city is not one hour of UTC.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import timedelta
from functools import lru_cache
from typing import ClassVar

from liqva.fx_calendar import EPOCH, zone_info

CLOCKS = {"london": "Europe/London", "new_york": "America/New_York", "tokyo": "Asia/Tokyo"}
MINUTE = 60_000_000
HOUR = 60 * MINUTE
DAY = 24 * HOUR
DAY_MINUTES = 1_440


@lru_cache(maxsize=1 << 17)
def offset(city: str, utc_hour: int) -> int:
    """How far the clock is ahead of UTC. A city changes it, if at all, on a whole hour of UTC."""
    moment = EPOCH + timedelta(hours=utc_hour)
    ahead = moment.astimezone(zone_info(CLOCKS[city])).utcoffset()
    assert ahead is not None
    return ahead // timedelta(microseconds=1)


def local(city: str, moment_us: int) -> int:
    """What the clock of a city shows, as microseconds since its own 1970."""
    return moment_us + offset(city, moment_us // HOUR)


@dataclass(frozen=True)
class CityHours:
    """From one minute of the local day, inclusive, to another, exclusive; maybe over midnight."""

    city: str
    start: int
    end: int

    cities: ClassVar[Mapping[str, str]] = CLOCKS

    def __post_init__(self) -> None:
        if (
            self.city not in self.cities
            or not 0 <= self.start < DAY_MINUTES
            or not 0 <= self.end < DAY_MINUTES
            or self.start == self.end
        ):
            raise ValueError("invalid_hypothesis_hours")

    @property
    def minutes(self) -> int:
        return (self.end - self.start) % DAY_MINUTES
