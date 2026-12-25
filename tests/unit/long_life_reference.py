"""Slow, literal reading of the long-life rules, from minutes to paths. No production imports.

Prices are oriented so that every case is a Long: a Short arrives with negated prices.
The classes of missing minutes are an input: their rule is older and has its own tests.
"""

from bisect import bisect_left
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo

MIN = 60_000_000
NEW_YORK = ZoneInfo("America/New_York")
DAY, WEEK, MONTH = 86_400, 604_800, 2_592_000


def calendar(tf, first: date, last: date):
    """Every edge of days, weeks or months from one date to another: 17:00 in New York."""
    edges, day = [], first
    while day <= last:
        tomorrow = day + timedelta(days=1)
        if tf == DAY or tf == WEEK and f"{day:%a}" == "Sun" or tf == MONTH and tomorrow.day == 1:
            wall = datetime.combine(day, time(17), NEW_YORK)
            edges.append(int(wall.timestamp()) * 1_000_000)
        day = tomorrow
    return edges


@dataclass(frozen=True)
class Row:
    start: int
    end: int
    release: int
    kind: str
    opening: Decimal | None = None
    high: Decimal | None = None
    low: Decimal | None = None
    close: Decimal | None = None
    gap: int = 0


def read(edges, quotes, status, final, direction, long=False):
    """Candles between grid edges. `quotes` is minute -> (open, high, low, close) as numbers.

    `long` ones are days, weeks and months, which may lose a little.
    """

    def run(minute):
        first = last = minute
        while first - MIN in status and status[first - MIN] in ("quiet", "gap"):
            first -= MIN
        while last + MIN in status and status[last + MIN] in ("quiet", "gap"):
            last += MIN
        return first, last + MIN

    def settled(minute):
        """When the class of a missing minute is certain, and whether it is of a long gap."""
        first, after = run(minute)
        if (after - first) // MIN > 5:
            return final[minute], status[minute] == "gap"
        if after in quotes:
            return after + MIN, False
        return after if after not in status else final[minute], False

    def whole(minutes, end):
        """Look again after every minute: is the verdict the same for the best and worst future?"""
        traded = [i for i, m in enumerate(minutes) if m in quotes]
        if not traded or traded[0] > 15 or len(minutes) - 1 - traded[-1] > 15:
            return "gap", end
        empty = [settled(m) for m in minutes if m not in quotes]
        at = end
        while True:
            sure = sum(is_long for known, is_long in empty if known <= at)
            open_ = sum(known > at for known, _ in empty)
            verdicts = {200 * n <= len(minutes) for n in (sure, sure + open_)}
            if len(verdicts) == 1:
                return ("quoted" if verdicts.pop() else "gap"), at
            at += MIN

    rows, release = [], 0
    for start, end in zip(edges, edges[1:]):
        minutes = [m for m in range(start, end, MIN) if m in status]
        have = [quotes[m] for m in minutes if m in quotes]
        lost, known_long, known, gap = False, [], [end], 0
        for m in minutes:
            if status[m] == "not_loaded":
                lost = True
            elif m not in quotes:
                first, after = run(m)
                if (after - first) // MIN > 5:
                    if status[m] == "gap":
                        gap += 1
                        known_long.append(final[m])
                    else:
                        known.append(final[m])
                elif after in quotes:
                    known.append(after + MIN)  # The minute that ended the silence has closed.
                elif after not in status:
                    known.append(after)  # The market has closed.
                else:
                    known.append(final[m])  # Data ends here: nothing after it proves the end.
        if long and minutes and not lost:
            kind, at = whole(minutes, end)
        elif not minutes:
            kind, at = "closed", end
        elif lost:
            kind, at, gap = "not_loaded", end, 0
        elif gap:
            kind, at = "gap", min(known_long)
        else:
            kind, at = ("quoted" if have else "silent"), max(known)
        release = max(release, end, at)
        prices = ()
        if kind == "quoted":
            o, h, low, c = have[0][0], max(q[1] for q in have), min(q[2] for q in have), have[-1][3]
            prices = (o, h, low, c) if direction == "long" else (-o, -low, -h, -c)
        rows.append(Row(start, end, release, kind, *(prices or (None,) * 4), gap))
    return rows


def windows(rows, size, between=("silent",)):
    """Every `size` quoted candles in a row; silence between them does not count.

    Between days, weeks and months a closure does not count either.
    """
    found, line = [], []
    for row in rows:
        if row.kind == "quoted":
            line.append(row)
            if len(line) >= size:
                found.append(line[-size:])
        elif row.kind not in between:
            line = []
    return found


def swings(rows, left, right):
    return [
        w
        for w in windows(rows, left + right + 1)
        if all(w[left].high > b.high for i, b in enumerate(w) if i != left)
    ]


class Clock:
    def __init__(self, sessions, step):
        self.step = step
        self.slots = sorted(
            {
                m // step * step
                for first, last in sessions
                for m in range(first, last, min(step, 60 * MIN))
            }
        )

    def window(self, at, count):
        first = at + (-at) % self.step
        place = bisect_left(self.slots, first)
        return first, self.slots[place + count - 1] + 2 * self.step


class Reference:
    def __init__(self, rows, zones, sessions, spec, upto):
        self.rows = [r for r in rows if r.release <= upto]
        self.zones = [r for r in zones if r.release <= upto]
        self.spec, self.step = spec, spec.observation_tf_s * 1_000_000
        self.clock = Clock(sessions, self.step)
        self.sessions = sessions
        self.starts = [r.start for r in self.rows]
        self.highs = swings(self.rows, spec.swing_left, spec.swing_right)
        self.lost = [r for r in self.rows if r.kind == "not_loaded"]
        self.events, self.pending, self.met = [], {}, {}

    def formations(self, size):
        long = self.spec.zone_tf_s >= DAY
        return windows(self.zones, size, ("silent", "closed") if long else ("silent",))

    def life(self, at, end, count):
        """The window of a formation that ended at `end` and was known at `at`."""
        if self.spec.zone_tf_s < DAY:
            ratio = self.spec.zone_tf_s // self.spec.observation_tf_s
            return self.clock.window(at, count * ratio)
        first = at + (-at) % self.step
        begins = datetime.fromtimestamp(end // 1_000_000, NEW_YORK).date()
        edges = calendar(self.spec.zone_tf_s, begins, begins + timedelta(days=900))
        for start, close in zip(edges, edges[1:]):
            if any(a < close and start < b for a, b in self.sessions):
                count -= 1
                if count == 0:
                    return first, close + self.step

    def gaps(self, since, until):
        place = bisect_left(self.starts, since)
        total = 0
        for row in self.rows[place:]:
            if row.end > until:
                break
            total += row.gap
        return total

    def target(self, close, at):
        wiped = max((r.start for r in self.lost if r.release <= at), default=-1)
        best = None
        for w in reversed(self.highs):
            pivot, last = w[self.spec.swing_left], w[-1]
            if last.release > at or w[0].start < wiped:
                continue
            if at - last.release > self.spec.target_max_age_us:
                break
            if pivot.high <= close or (best and pivot.high >= best[0]):
                continue
            later = bisect_left(self.starts, pivot.end)
            passed = False
            for row in self.rows[later:]:
                if row.release > at:
                    break
                passed = passed or (row.kind == "quoted" and row.high > pivot.high)
            if not passed:
                best = pivot.high, pivot.start, last.release
        return best

    def trade(self, at, basis, target, stop):
        """The end of an open trade: (row, state, reason) or None."""
        first, deadline = self.clock.window(at, self.spec.target_bars)
        for row in self.rows[bisect_left(self.starts, basis) :]:
            inside = row.start >= first
            if inside and row.release >= deadline:
                return row, "expired", "window_expired"
            if row.kind == "closed":
                return row, "market_closed", "declared_closed"
            if row.kind in ("gap", "not_loaded"):
                return row, "unknown", row.kind
            if row.kind == "silent":
                continue
            broken = row.close < stop
            if row.high >= target:
                if broken:
                    return row, "ambiguous", "target_and_invalidation"
                if inside:
                    return row, "reached", "target_touched"
                late = "target_before_decision" if row.end <= at else "target_in_decision_bar"
                return row, "ambiguous", late
            if broken:
                return row, "invalidated", self.stop_reason
        return None

    def step_rows(self, basis):
        return self.rows[bisect_left(self.starts, basis) :]

    def finish(self, name, at, row, stop, shown, since, leader=None):
        """From a confirmation to the end; `row` is the candle that confirmed."""
        batch = [r for r in self.rows if r.release == at]
        first, deadline = self.clock.window(at, self.spec.target_bars)
        end = batch[-1].end
        for b in batch:
            if b.end <= row.end:
                continue
            why = {
                "closed": ("market_closed", "declared_closed"),
                "not_loaded": ("unknown", "not_loaded"),
            }.get(b.kind)
            if b.kind == "quoted" and b.close < stop:
                why = "invalidated", self.stop_reason
            if why:
                self.add(name, "confirmed", *why, b.start, at, deadline, None, shown)
                self.met[name] = self.gaps(since, b.end)
                return
        last = [b for b in batch if b.kind == "quoted"][-1]
        self.met[name] = met = self.gaps(since, end)
        target = self.target(last.close, at)
        if target is None:
            why = "no_target", "no_qualifying_swing"
            self.add(name, "confirmed", *why, last.start, at, None, None, shown)
            return
        self.add(
            name,
            "confirmed",
            "tracking",
            "swing_frozen",
            last.start,
            at,
            deadline,
            target,
            shown,
            None,
            met,
        )
        ended = self.trade(at, end, target[0], stop)
        if ended is None:
            self.pending[name] = "tracking", deadline
        else:
            b, state, reason = ended
            at = max(at, b.release)
            self.add(name, "tracking", state, reason, b.start, at, deadline, target, shown)

    def add(self, name, previous, state, reason, bar, at, deadline, target=None, stop=None, *rest):
        leader, met = (*rest, None, None)[:2]
        row = (name, previous, state, reason, bar, at, deadline, target, stop, leader, met)
        self.events.append(row)

    def wait(self, name, phase, at, basis, first, deadline, late, match, early):
        """One step before the entry: the row that finished it, or None when the case is over."""
        for row in self.step_rows(basis):
            when = max(at, row.release)
            if row.kind == "closed":
                continue
            if row.start >= first and row.release >= deadline:
                end = "expired", late
            elif row.kind == "not_loaded":
                end = "unknown", "not_loaded"
            elif row.kind != "quoted":
                continue
            else:
                end = (match if row.start >= first else early)(row)
                if end == "next":
                    return row, when
                if end is None:
                    continue
            self.add(name, phase, *end, row.start, when, deadline)
            return row, None
        self.pending[name] = phase, deadline
        return None, None


class Fvg(Reference):
    stop_reason = "close_beyond_far"

    def paths(self):
        spec = self.spec
        for a, pivot, z in self.formations(3):
            if a.high >= z.low:
                continue
            far, near, at, name = a.high, z.low, z.release, pivot.start

            def broken(row):
                return ("invalidated", "close_beyond_far") if row.close < far else None

            def back(row):
                return broken(row) or ("next" if row.low <= near else None)

            def reject(row):
                wick = min(row.opening, row.close) - row.low
                good = (
                    row.low <= near
                    and row.high >= far
                    and row.close > near
                    and row.high > row.low
                    and wick * spec.wick_denominator >= (row.high - row.low) * spec.wick_numerator
                )
                return broken(row) or ("next" if good else None)

            first, deadline = self.life(at, z.end, spec.return_bars)
            self.add(name, None, "await_return", "fvg_formed", name, at, deadline)
            phase, basis = "await_return", z.end
            for count, match, state, why in (
                (spec.rejection_bars, back, "await_rejection", "returned_to_near"),
                (None, reject, "confirmed", "rejection_candle"),
            ):
                row, when = self.wait(
                    name, phase, at, basis, first, deadline, "window_expired", match, broken
                )
                if when is None:
                    self.met[name] = self.gaps(z.end, row.end if row else self.rows[-1].end)
                    break
                self.add(name, phase, state, why, row.start, when, deadline)
                phase, at, basis = state, when, row.end
                if count is None:
                    self.finish(name, at, row, far, None, z.end)
                else:
                    first, deadline = self.clock.window(at, count)
        return self


class Sweep(Reference):
    stop_reason = "close_beyond_sweep"

    def levels(self):
        """Name, level, since when it is known, the end of its last candle, its window, reason."""
        spec = self.spec
        lows = [
            w
            for w in self.formations(spec.swing_left + spec.swing_right + 1)
            if all(w[spec.swing_left].low < b.low for i, b in enumerate(w) if i != spec.swing_left)
        ]
        for w in lows:
            pivot, last = w[spec.swing_left], w[-1]
            life = self.life(last.release, last.end, spec.sweep_bars)
            yield pivot.start, pivot.low, last.release, last.end, life, "swing_confirmed"

    def paths(self):
        spec, together = self.spec, {}
        for name, level, at, formed, (first, deadline), why in self.levels():
            self.add(name, None, "await_sweep", why, name, at, deadline)
            row, when = self.wait(
                name,
                "await_sweep",
                at,
                formed,
                first,
                deadline,
                "not_swept",
                lambda b: "next" if b.low < level else None,
                lambda b: ("invalidated", "taken_before_known") if b.low < level else None,
            )
            if when is None:
                self.met[name] = self.gaps(formed, row.end if row else self.rows[-1].end)
                continue
            self.add(name, "await_sweep", "await_reclaim", "level_swept", row.start, when, deadline)
            first, deadline = self.clock.window(row.end, spec.reclaim_bars)
            lowest, swept = row.low, row
            if row.close > level:
                back, at = row, when
            else:
                back, at = self.wait(
                    name,
                    "await_reclaim",
                    when,
                    row.end,
                    first,
                    deadline,
                    "not_reclaimed",
                    lambda b: "next" if b.close > level else None,
                    lambda b: "next" if b.close > level else None,
                )
                if at is None:
                    self.met[name] = self.gaps(formed, back.end if back else self.rows[-1].end)
                    continue
                span = [b.low for b in self.rows if swept.start <= b.start <= back.start and b.low]
                lowest = min(span)
            why = "confirmed", "closed_back", back.start, at, deadline, None, lowest
            self.add(name, "await_reclaim", *why)
            together.setdefault(at, []).append((name, level, back, lowest, formed))
        for at, cases in together.items():
            level = min(c[1] for c in cases)
            leader = max(c for c in cases if c[1] == level)
            stop = min(c[3] for c in cases)
            batch = [b for b in self.rows if b.release == at]
            quoted = [b for b in batch if b.kind == "quoted"][-1]
            for name, _, _, low, since in cases:
                if name != leader[0]:
                    why = "merged", "entry_shared", quoted.start, at, None, None, low, leader[0]
                    self.add(name, "confirmed", *why)
                    self.met[name] = self.gaps(since, batch[-1].end)
            self.finish(leader[0], at, leader[2], stop, stop, leader[4])
        return self
