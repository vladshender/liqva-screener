"""Slow, literal reading of the trade rules, from lines of a file to R. No production imports.

Prices are whole points and are not turned: both sides are written out. Which minutes trade and
which silence is a long gap are inputs: those rules are older and have their own tests.
"""

from bisect import bisect_right
from datetime import datetime
from decimal import Decimal, localcontext
from fractions import Fraction
from statistics import median
from zoneinfo import ZoneInfo

from tests.unit.long_life_reference import DAY, MIN, WEEK, calendar, windows
from tests.unit.test_hypothesis_pooled import below

ENDS = ("target", "stop", "time", "market_closed", "unknown")
AGE = {WEEK: 104, 2_592_000: 24}


def parse(*files, zone="Europe/Athens"):
    """Minute -> open, high, low, close and spread in points."""
    found = {}
    for data in files:
        for line in data.decode().splitlines()[1:]:
            day, clock, *prices, _, _, spread = line.split("\t")
            wall = datetime.strptime(f"{day} {clock}", "%Y.%m.%d %H:%M:%S")
            minute = int(wall.replace(tzinfo=ZoneInfo(zone)).timestamp()) * 1_000_000
            values = (int(price.replace(".", "")) for price in prices)
            found[minute] = (*values, int(spread))
    return found


class Market:
    def __init__(self, quotes, sessions, status, end):
        """`status` says why a trading minute has no quote: quiet, gap or not_loaded."""
        self.quotes, self.sessions, self.status, self.end = quotes, sessions, status, end
        self.opens = [first for first, _ in sessions]
        self.nights = calendar(
            DAY,
            *(datetime.fromtimestamp(s[0] // 10**6).date() for s in (sessions[0], sessions[-1])),
        )
        self.slots = {}

    def session(self, at):
        place = bisect_right(self.opens, at) - 1
        first, last = self.sessions[place]
        return (first, last) if first <= at < last else None

    def deadline(self, decision, bars, step):
        """The end of the last of so many trading candles that begin after the decision."""
        if step not in self.slots:
            self.slots[step] = sorted(
                {m // step * step for a, b in self.sessions for m in range(a, b, MIN)}
            )
        slots = self.slots[step]
        first = bisect_right(slots, decision - 1)
        return slots[first + bars - 1] + step

    def broken(self, minute, limit):
        """Whether a trade cannot be followed through a trading minute without a quote."""
        if self.status[minute] == "not_loaded":
            return "not_loaded"
        first = last = minute
        while self.status.get(first - MIN) in ("quiet", "gap"):
            first -= MIN
        while self.status.get(last + MIN) in ("quiet", "gap"):
            last += MIN
        long = (last - first) // MIN + 1 > 5 and self.status[minute] == "gap"
        return "gap" if long and first + 5 * MIN < limit else None

    def entry(self, decision, bars, step):
        """The first quoted minute within five minutes of the decision and before the deadline."""
        for minute in range(-(-decision // MIN) * MIN, decision + 5 * MIN + 1, MIN):
            if minute in self.quotes and minute < self.end:
                return minute if minute < self.deadline(decision, bars, step) else None
        return None

    def refusal(self, minute, long, stop, target):
        price, spread = self.quotes[minute][0], self.quotes[minute][4]
        if stop >= price if long else stop <= price:
            return "past_stop"
        if target <= price if long else target >= price:
            return "past_target"
        return "spread" if abs(price - stop) <= spread else None

    def follow(self, minute, decision, long, stop, target, bars, step, through=False, costs=True):
        """End, last minute, price, points and doubt of a trade that was entered."""
        limit, end = self.deadline(decision, bars, step), "time"
        if not through and self.session(minute)[1] < limit:
            limit, end = self.session(minute)[1], "market_closed"
        paid = self.quotes[minute][0] + (self.quotes[minute][4] if costs and long else 0)
        last = minute
        while minute < limit:
            if minute >= self.end:
                return "unknown", last, None, None, False
            if minute not in self.quotes:
                if self.session(minute) and self.broken(minute, limit):
                    return "unknown", last, None, None, False
                minute += MIN
                continue
            last = minute
            # A short trade is bought back at the Ask of the same minute.
            more = self.quotes[minute][4] if costs and not long else 0
            opening, high, low, _ = (price + more for price in self.quotes[minute][:4])
            stopped = low <= stop if long else high >= stop
            reached = high >= target if long else low <= target
            if stopped:
                price = min(stop, opening) if long else max(stop, opening)
                return "stop", minute, price, price - paid if long else paid - price, reached
            if reached:
                return "target", minute, target, target - paid if long else paid - target, False
            minute += MIN
        price = self.quotes[last][3] + (self.quotes[last][4] if costs and not long else 0)
        return end, last, price, price - paid if long else paid - price, False

    def slept(self, entered, left):
        return sum(entered < night <= left for night in self.nights)


def swing(rows, decision, tf, spec, close, quotes, long):
    """The nearest unpassed Swing of a timeframe; rows and prices are turned as for a Long."""
    known = [row for row in rows if row.end <= decision and row.kind != "closed"]
    known = [row for row in known[-AGE.get(tf, 500) :] if row.release <= decision]
    for place in range(len(known) - 1, -1, -1):
        if known[place].kind == "not_loaded":
            known = known[place + 1 :]
            break
    if not known:
        return None
    inside = [row for row in rows if known[0].start <= row.start <= known[-1].start]
    left, right = spec["swing_left"], spec["swing_right"]
    skips = ("silent", "closed") if tf >= DAY else ("silent",)
    nearest = None
    for window in windows(inside, left + right + 1, skips):
        pivot = window[left]
        if any(row.high >= pivot.high for row in window if row is not pivot):
            continue
        if pivot.high <= close or nearest is not None and pivot.high >= nearest:
            continue
        since = (m for m in range(pivot.end, decision - MIN + 1, MIN) if m in quotes)
        if all((quotes[m][1] if long else -quotes[m][2]) <= pivot.high for m in since):
            nearest = pivot.high
    return nearest


def drawn(first_day, days, slots, step, usable, own, seed):
    """Candles of the same hour in the order of the shared generator, without end."""
    hour = own // (60 * MIN) % 24
    grid = [
        ((first_day + day) * 1440 + hour * 60) * MIN + slot * step
        for day in range(days)
        for slot in range(slots)
    ]
    seen = set()
    for place in below(len(grid), seed, "random-candle", str(own)):
        if grid[place] in usable and grid[place] != own and grid[place] not in seen:
            seen.add(grid[place])
            yield grid[place]


def interval(values, seed, label, weeks=False):
    """Two thousand means of whole days or weeks. `values` is entry candle -> list of R."""
    groups = {}
    for at, value in values:
        day = at // (1440 * MIN)
        groups.setdefault((day + 4) // 7 if weeks else day, []).append(value)
    if len(groups) < 30:
        return None, None, len(groups)
    rows = [(sum(groups[key]), len(groups[key])) for key in sorted(groups)]
    draw = below(len(rows), seed, label, "0")
    means = []
    for _ in range(2000):
        picked = [rows[next(draw)] for _ in rows]
        means.append(Fraction(sum(s for s, _ in picked), sum(n for _, n in picked)))
    means.sort()
    edges = []
    for place in (Fraction(1999, 40), Fraction(1999 * 39, 40)):
        whole = int(place)
        edges.append(means[whole] + (means[whole + 1] - means[whole]) * (place - whole))
    return *edges, len(groups)


def studentized(told, rows, draw, worst, best):
    """The interval of what `told` says about rows: a number and its standard error.

    Every redrawn number is measured in its own errors. Nothing is packed or rounded: decimals of
    fifty digits.
    """
    with localcontext() as context:
        context.prec = 50
        centre, error = told(rows)
        moves = []
        for _ in range(2000):
            picked = [rows[next(draw)] for _ in rows]
            found = told(picked)
            if found is None:
                return None, None
            moved = found[0] - centre
            endless = Decimal(10) ** 40 * (1 if moved > 0 else -1)
            moves.append(moved / found[1] if found[1] else endless if moved else Decimal(0))
        moves.sort()
        edges = []
        for whole, part in ((1949, Decimal("0.025")), (49, Decimal("0.975"))):
            move = moves[whole] + (moves[whole + 1] - moves[whole]) * part
            edges.append(min(max(centre - move * error, dec(worst)), dec(best)))
        return tuple(Fraction(edge) for edge in edges)


def dec(value):
    return Decimal(value.numerator) / Decimal(value.denominator)


def grouped(values, weeks):
    groups = {}
    for at, value in values:
        day = at // (1440 * MIN)
        groups.setdefault((day + 4) // 7 if weeks else day, []).append(value)
    return groups


def error_of_mean(rows):
    """The mean of results in groups of whole days, and its error from what the groups leave."""
    count = sum(n for _, n in rows)
    middle = sum(s for s, _ in rows) / count
    return middle, sum(((s - middle * n) ** 2 for s, n in rows), Decimal(0)).sqrt() / count


def studentized_interval(values, seed, label, weeks=False):
    groups = grouped(values, weeks)
    if len(groups) < 30:
        return None, None, len(groups)
    with localcontext() as context:
        context.prec = 50
        rows = [(dec(sum(groups[key])), len(groups[key])) for key in sorted(groups)]
    results = [value for _, value in values]
    draw = below(len(rows), seed, label, "0")
    return *studentized(error_of_mean, rows, draw, min(results), max(results)), len(groups)


def mean(values):
    return sum(values, Fraction()) / len(values) if values else None


def side(rows, pip):
    """The numbers of one line of the table; a row is end, points, risk and doubt."""
    known = [Fraction(points, risk) for _, points, risk, _ in rows if points is not None]
    best = -(-len(known) // 100)
    costs = {
        str(extra): mean(
            [Fraction(p, r) - extra * Fraction(pip, r) for _, p, r, _ in rows if p is not None]
        )
        for extra in (Fraction(0), Fraction(1, 2), Fraction(1), Fraction(3, 2))
    }
    return {
        "ends": {end: sum(row[0] == end for row in rows) for end in ENDS},
        "doubtful": sum(row[3] for row in rows),
        "known": len(known),
        "mean_r": mean(known),
        "median_r": median(known) if known else None,
        "profitable": sum(value > 0 for value in known),
        "mean_win_r": mean([value for value in known if value > 0]),
        "mean_loss_r": mean([value for value in known if value < 0]),
        "worst_r": min(known, default=None),
        "without_best": (best, mean(sorted(known)[: len(known) - best])),
        "unknown_as_loss_r": mean(known + [Fraction(-1)] * (len(rows) - len(known))),
        "extra_costs": list(costs.values()),
    }
