"""Versioned explicit closure evidence and pinned IANA session conventions."""

from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
from importlib.resources import files
from zoneinfo import ZoneInfo

import tzdata  # type: ignore[import-untyped]

from liqva.domain.v2 import TimeRange, version

TZ_PROVENANCE = "tzdata-2025.2/IANA-2025b"
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


# Europe/Athens: EET with EU summer-time rules, the MT5 MetaQuotes-Demo server clock
# (verified 21.12.2026 against US release spikes in March and April 2025).
ZONES = ("Europe/London", "America/New_York", "Europe/Athens", "Asia/Tokyo")


@lru_cache(maxsize=len(ZONES))
def zone_info(zone: str) -> ZoneInfo:
    if zone not in ZONES:
        raise ValueError("invalid_session_time")
    if tzdata.__version__ != "2025.2" or tzdata.IANA_VERSION != "2025b":
        raise ValueError("timezone_pin_mismatch")
    with files("tzdata.zoneinfo").joinpath(zone).open("rb") as handle:
        return ZoneInfo.from_file(handle, key=zone)


def local_us(wall: datetime, zone: str, *, fold: int | None = None) -> int:
    if (
        wall.tzinfo is not None
        or zone not in ZONES
        or (fold is not None and (type(fold) is not int or fold not in (0, 1)))
    ):
        raise ValueError("invalid_session_time")
    tz = zone_info(zone)
    candidates = {}
    for choice in (0, 1):
        utc = wall.replace(tzinfo=tz, fold=choice).astimezone(timezone.utc)
        if utc.astimezone(tz).replace(tzinfo=None) == wall:
            delta = utc - EPOCH
            candidates[choice] = (delta.days * 86400 + delta.seconds) * 1000000 + delta.microseconds
    if not candidates:
        raise ValueError("nonexistent_local_time")
    if len(set(candidates.values())) > 1 and fold is None:
        raise ValueError("ambiguous_local_time")
    result = candidates[fold if fold is not None else min(candidates)]
    from liqva.domain.v2 import utc_us

    return utc_us(result)


@dataclass(frozen=True)
class Closure:
    interval: TimeRange
    evidence: str

    def __post_init__(self) -> None:
        if (
            not isinstance(self.interval, TimeRange)
            or not isinstance(self.evidence, str)
            or not 1 <= len(self.evidence) <= 256
        ):
            raise ValueError("invalid_closure_evidence")


@dataclass(frozen=True)
class Calendar:
    rules_version: str
    closures: tuple[Closure, ...] = ()
    convention: str = "explicit-utc-closures-v1"
    timezone_provenance: str = TZ_PROVENANCE

    def __post_init__(self) -> None:
        version(self.rules_version)
        if (
            self.convention != "explicit-utc-closures-v1"
            or self.timezone_provenance != TZ_PROVENANCE
        ):
            raise ValueError("unsupported_calendar")
        if type(self.closures) is not tuple or len(self.closures) > 1024:
            raise ValueError("invalid_closures")
        previous = -1
        for closure in self.closures:
            if not isinstance(closure, Closure) or closure.interval.start_us < previous:
                raise ValueError("overlapping_or_unordered_closures")
            previous = closure.interval.end_us

    def spans(self, interval: TimeRange) -> tuple[tuple[TimeRange, str], ...]:
        cursor = interval.start_us
        result = []
        for closure in self.closures:
            start = max(cursor, closure.interval.start_us)
            end = min(interval.end_us, closure.interval.end_us)
            if start >= end:
                continue
            if cursor < start:
                result.append((TimeRange(cursor, start), "unknown"))
            result.append((TimeRange(start, end), "declared_closed"))
            cursor = end
        if cursor < interval.end_us:
            result.append((TimeRange(cursor, interval.end_us), "unknown"))
        return tuple(result)
