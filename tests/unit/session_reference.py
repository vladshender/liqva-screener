"""The high or the low of some hours, read literally: the clock on the wall and every minute.

No production imports. Prices are oriented as in `long_life_reference`: every case is a Long.
"""

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from tests.unit.long_life_reference import MIN, Sweep

CLOCKS = {
    "london": ZoneInfo("Europe/London"),
    "new_york": ZoneInfo("America/New_York"),
    "tokyo": ZoneInfo("Asia/Tokyo"),
}


@dataclass(frozen=True)
class Window:
    start: int
    end: int
    known: int
    reason: str | None
    level: int | None = None
    candle: int | None = None  # The first candle that touched the level.
    until: int | None = None


def stamp(clock, day, at):
    return int(datetime.combine(day, at, clock).timestamp()) * 1_000_000


def edges(hours, day):
    """The window that begins on a day of the city."""
    clock = CLOCKS[hours["city"]]
    start, end = time.fromisoformat(hours["start"]), time.fromisoformat(hours["end"])
    last = day if start < end else day + timedelta(days=1)
    return stamp(clock, day, start), stamp(clock, last, end)


def date_of(at) -> date:
    return datetime.fromtimestamp(at // 1_000_000, timezone.utc).date()


def is_open(sessions, start, end):
    """For every minute, whether the market trades by the calendar."""
    near = [(a, b) for a, b in sessions if a < end and start < b]
    return [any(a <= m < b for a, b in near) for m in range(start, end, MIN)]


def whole(sessions, start, end):
    """Some hours, and the market trades all through them."""
    opened = is_open(sessions, start, end)
    return any(opened) and all(opened)


def windows(hours, quotes, status, sessions, rows, direction, first, last):
    """Every window with trading between two moments that became known by the second one."""
    found, day, step = [], date_of(first) - timedelta(days=2), rows[0].end - rows[0].start
    releases = {row.end: row.release for row in rows}
    while day <= date_of(last) + timedelta(days=1):  # Tokyo is ahead of UTC.
        start, end = edges(hours, day)
        day += timedelta(days=1)
        traded = is_open(sessions, start, end)
        minutes = [m for m, opened in zip(range(start, end, MIN), traded) if opened]
        if not minutes or minutes[0] < first:
            continue
        # The last candle with trading is the last one that can tell anything about the window.
        known = releases.get(minutes[-1] // step * step + step)
        if known is None or known > last:
            continue

        def in_long_gap(minute):
            if status[minute] != "gap":
                return False
            left = right = minute
            while status.get(left - MIN) in ("gap", "quiet"):
                left -= MIN
            while status.get(right + MIN) in ("gap", "quiet"):
                right += MIN
            return (right - left) // MIN + 1 > 5

        reason = None
        if not all(traded):
            reason = "closed"
        elif any(status[m] == "not_loaded" for m in minutes):
            reason = "not_loaded"
        elif any(in_long_gap(m) for m in minutes):
            reason = "gap"
        elif not any(m in quotes for m in minutes):
            reason = "no_quotes"
        if reason:
            found.append(Window(start, end, known, reason))
            continue
        side = 2 if direction == "long" else 1
        prices = {m: quotes[m][side] for m in minutes if m in quotes}
        level = (min if direction == "long" else max)(prices.values())
        touched = min(m for m, price in prices.items() if price == level)
        later = day
        while not whole(sessions, *edges(hours, later)):
            later += timedelta(days=1)
        found.append(
            Window(
                start,
                end,
                known,
                None,
                level if direction == "long" else -level,
                touched // step * step,
                edges(hours, later)[1],
            )
        )
    return found


class SessionSweep(Sweep):
    """The rules of a taken Swing on other levels."""

    def __init__(self, rows, sessions, spec, upto, found):
        super().__init__(rows, [], sessions, spec, upto)
        self.found = [w for w in found if w.reason is None and w.known <= upto]

    def levels(self):
        for w in self.found:
            first = w.known + (-w.known) % self.step
            last = max(r.end for r in self.rows if r.end <= w.end)
            life = first, w.until + self.step
            yield w.candle, w.level, w.known, last, life, "hours_ended"
