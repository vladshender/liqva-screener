"""Hours and a required larger timeframe read literally, by the clock on the wall. No production
imports."""

from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from tests.unit.test_hypothesis_pooled import below

MIN = 60_000_000
HOUR = 60 * MIN
ZONES = {"london": ZoneInfo("Europe/London"), "new_york": ZoneInfo("America/New_York")}
EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)


def wall(city, at):
    return (EPOCH + timedelta(microseconds=at)).astimezone(ZONES[city])


def inside(hours, at):
    """Whether the clock of the city shows a time from the start to just before the end."""
    now, start = wall(hours["city"], at).time(), time.fromisoformat(hours["start"])
    end = time.fromisoformat(hours["end"])
    if start < end:
        return start <= now < end
    return not end <= now < start


def refused(hours, decision, states):
    """The first reason in the order of the rules; `states` of the required layers."""
    if hours is not None and not inside(hours, decision):
        return "outside_hours"
    if "other" in states:
        return "condition_not_met"
    return "condition_unknown" if "unknown" in states else None


def hour_of(hours, at):
    return at // HOUR % 24 if hours is None else wall(hours["city"], at).hour


def drawn(hours, period, slots, step, usable, own, seed):
    """Allowed candles of the same hour in the order of the shared generator."""
    wanted = hour_of(hours, own)
    falls_on = {
        at // HOUR % 24
        for at in range(period.start_us // HOUR * HOUR, period.end_us, HOUR)
        if hour_of(hours, at) == wanted
    }
    first, last = period.start_us // (24 * HOUR), (period.end_us - 1) // (24 * HOUR)
    grid = [
        (day * 24 + hour) * HOUR + slot * step
        for day in range(first, last + 1)
        for hour in sorted(falls_on)
        for slot in range(slots)
    ]
    seen = set()
    for place in below(len(grid), seed, "random-candle", str(own)):
        at = grid[place]
        if at in usable and at != own and at not in seen:
            seen.add(at)
            yield at
