"""What a larger timeframe says about one entry, read literally. No production imports.

Rows come from `long_life_reference.read`, oriented so that every entry is a Long. Every answer
starts again from all rows known at the decision, so nothing is remembered between entries.
"""

from bisect import bisect_left
from datetime import date, datetime, timedelta

from tests.unit.long_life_reference import DAY, NEW_YORK, calendar, windows


def edges(tf, first: date, last: date):
    """Own candle edges: by the clock up to an hour, from 17:00 New York above it."""
    if tf >= DAY:
        return calendar(tf, first, last)
    if tf <= 3_600:
        low, high = calendar(DAY, first, last)[0], calendar(DAY, first, last)[-1]
        return list(range(low, high + 1, tf * 1_000_000))
    found = []
    for start, end in zip(calendar(DAY, first, last), calendar(DAY, first, last)[1:]):
        found += range(start, end, tf * 1_000_000)
    return found


class Question:
    def __init__(self, tf, rows, grid, decision, price):
        self.tf, self.price, self.decision, self.grid = tf, price, decision, grid
        self.seen = [row for row in rows if row.release <= decision]

    def lives(self, end, count):
        """Whether the count-th trading candle after a moment has not ended before the decision."""
        place = bisect_left(self.grid, (end, end)) + count - 1
        # The grid ends long after the decision.
        return place >= len(self.grid) or self.decision <= self.grid[place][1]

    def fvg_zone(self, bars):
        between = ("silent", "closed") if self.tf >= DAY else ("silent",)
        holes = [row for row in self.seen if row.kind == "not_loaded"]
        since = max((row.end for row in holes), default=0)
        for a, _, c in reversed(windows(self.seen, 3, between)):
            if not self.lives(c.end, bars):
                break
            if a.start < since or a.high >= c.low:
                continue
            if any(row.close < a.high for row in self.seen if row.start >= c.end and row.close):
                continue
            if a.high <= self.price <= c.low:
                return "match", ((a.start, c.start), (a.high, c.low))
        # A candle that is not loaded might itself have ended, begun or stood inside a formation.
        # No earlier one reaches farther than the last.
        for hole in holes[-1:]:
            if self.lives(hole.end, bars):
                return "unknown", None
            after = 0
            for row in self.seen[self.seen.index(hole) + 1 :]:
                if row.kind in between:
                    continue
                if row.kind not in ("quoted", "not_loaded"):
                    break
                after += 1
                if after > 2:
                    break
                if self.lives(row.end, bars):
                    return "unknown", None
        return "other", None

    def trend(self, bars):
        quoted = [row for row in self.seen if row.kind == "quoted"]
        holes = [row for row in self.seen if row.kind == "not_loaded"]
        if len(quoted) <= bars:
            return "unknown", None
        before, now = quoted[-1 - bars], quoted[-1]
        if any(row.start > before.start for row in holes):
            return "unknown", None
        pair = (before.start, now.start), (before.close, now.close)
        return "match" if now.close > before.close else "other", pair


def trading(tf, first_us, last_us, sessions):
    """Candles that have at least one trading minute."""
    days = [datetime.fromtimestamp(us // 1_000_000, NEW_YORK).date() for us in (first_us, last_us)]
    line = edges(tf, days[0] - timedelta(days=40), days[1] + timedelta(days=40))
    found, place = [], 0
    for start, end in zip(line, line[1:]):
        while place < len(sessions) and sessions[place][1] <= start:
            place += 1
        if place < len(sessions) and sessions[place][0] < end:
            found.append((start, end))
    return found
