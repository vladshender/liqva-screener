"""When a trade may be entered: hours of the day by the local clock of a city.

Only the decision of an entry is asked.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import ClassVar

from liqva.domain.city_hours import CLOCKS, DAY, HOUR, MINUTE, CityHours, local, offset
from liqva.domain.v2 import TimeRange

CITIES = {city: CLOCKS[city] for city in ("london", "new_york")}


@dataclass(frozen=True)
class EntryHours(CityHours):
    cities: ClassVar[Mapping[str, str]] = CITIES

    def allows(self, decision_us: int) -> bool:
        at = local(self.city, decision_us) % DAY
        since, until = at >= self.start * MINUTE, at < self.end * MINUTE
        return since and until if self.start < self.end else since or until

    def hour(self, moment_us: int) -> int:
        """The hour that the local clock shows."""
        return local(self.city, moment_us) // HOUR % 24

    def utc_hours(self, hour: int, period: TimeRange) -> tuple[int, ...]:
        """Every hour of UTC that a local hour falls on in a period, whatever candles it has."""
        moments = [*range(period.start_us, period.end_us, DAY), period.end_us - 1]
        ahead = {offset(self.city, moment // HOUR) // HOUR for moment in moments}
        return tuple(sorted((hour - hours) % 24 for hours in ahead))
