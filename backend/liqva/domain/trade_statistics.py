"""Results of trades in R, against random entries of the same hour with the same plan.

One R is the distance from the entry to the stop, the same before and after costs. Every result
is a whole number of points over the risk of its trade, so sums stay exact; only the answer is
rounded. Random entries of a trade share its risk.
"""

from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from math import lcm
from typing import Any

from liqva.domain.hypothesis_comparison import DAY, _median, _text
from liqva.domain.studentized import Bounds, mean_interval
from liqva.domain.study_statistics import (
    MIN_EVIDENCE,
    SCALE,
    Cluster,
    _difference_interval,
    _mean_interval,
    _seed,
)
from liqva.domain.trade import ENDS


@dataclass(frozen=True)
class Rules:
    """How a run is counted. A saved run keeps the rules it was counted by, named by its profile."""

    profile: str
    random_most: int  # Random entries of a trade; all of them if fewer are possible.
    # How the intervals of the mean and of the difference from random are found; otherwise they are
    # the plain percentiles of the redrawn means. Two groups or two runs always have percentiles.
    studentized: bool


RANDOM_LEAST = 100  # A trade with fewer possible random entries is not compared.
FIRST = Rules("same-hour-100-possible-r-bootstrap-2000-p2.5-p97.5-min30-v1", 100, False)
CURRENT = Rules("same-hour-1000-possible-r-bootstrap-t-2000-p2.5-p97.5-min30-v2", 1000, True)
PROFILES = {rules.profile: rules for rules in (FIRST, CURRENT)}
DAY_S = 86_400
DIGITS = 12
# A profit is told only if it stays after so many more pips from every trade: a usual slippage.
RESERVE = Fraction(1, 2)
EXTRA_COSTS = (Fraction(0), Fraction(1, 2), Fraction(1), Fraction(3, 2))  # In pips.
NO_SPREAD = "no_spread"
SIDES: tuple[Callable[["Row"], "Side"], ...] = (lambda row: row.gross, lambda row: row.net)


@dataclass(frozen=True, slots=True)
class Random:
    """Random entries of one trade together, after the spread."""

    points: int  # Of those with a known price.
    ends: tuple[int, ...]  # By `ENDS`.

    @property
    def known(self) -> int:
        return sum(self.ends) - self.ends[-1]


@dataclass(frozen=True, slots=True)
class Side:
    """A trade counted one way: before costs or after the spread."""

    end: str
    points: int | None
    doubtful: bool


@dataclass(frozen=True, slots=True)
class Row:
    bar_us: int  # The entry candle: it gives the day.
    risk: int
    nights: int
    gross: Side
    net: Side
    random: Random | None  # None if there were too few possible ones.


@dataclass
class TradeSample:
    """Entries of a period, or of several: trades are added, never averaged."""

    entries: int = 0
    no_trade: Counter[str] = field(default_factory=Counter)
    rows: list[Row] = field(default_factory=list)

    def add(self, other: "TradeSample") -> None:
        self.entries += other.entries
        self.no_trade += other.no_trade
        self.rows += other.rows


def needs_weeks(longest_s: int) -> bool:
    """Whether trades that last so long at most are drawn by weeks: a whole day already is."""
    return longest_s >= DAY_S


class _Sum:
    """An exact sum of fractions: those of one denominator are added as whole numbers."""

    def __init__(self) -> None:
        self.parts: dict[int, int] = {}

    def add(self, numerator: int, denominator: int) -> None:
        self.parts[denominator] = self.parts.get(denominator, 0) + numerator

    def total(self) -> Fraction:
        common = lcm(*self.parts)
        return Fraction(sum(n * (common // d) for d, n in self.parts.items()), common)


def _mean(values: Iterable[tuple[int, int]]) -> Fraction | None:
    total, count = _Sum(), 0
    for numerator, denominator in values:
        total.add(numerator, denominator)
        count += 1
    return total.total() / count if count else None


def _results(seen: Iterable[tuple[Row, Side]]) -> list[tuple[int, int, int]]:
    return [(row.bar_us, points, row.risk) for row, points in _known(seen)]


def _known(rows: Iterable[tuple[Row, Side]]) -> list[tuple[Row, int]]:
    return [(row, side.points) for row, side in rows if side.points is not None]


def _pairs(known: Iterable[tuple[Row, int]]) -> list[tuple[int, int, int]]:
    """The result of a trade minus the mean of its random ones: a numerator over a denominator."""
    return [
        (row.bar_us, points * row.random.known - row.random.points, row.random.known * row.risk)
        for row, points in known
        if row.random is not None and row.random.known
    ]


def _bounds(values: Iterable[tuple[int, int, int]]) -> Bounds:
    """The worst and the best single value, in the units of the clusters."""
    results = {(numerator, denominator) for _, numerator, denominator in values}
    found = [Fraction(numerator * SCALE, denominator) for numerator, denominator in results]
    return Bounds(min(found), max(found))


@dataclass(frozen=True)
class InR:
    """How trades of one run are told: its pip, its span of an interval and its spread."""

    pip: int  # In points.
    weeks: bool  # Whether a trade may last longer than a trading day.
    spread: bool = True  # False if some period of the run has none at all.
    # Reasons in their usual order; a plan may have its own.
    reasons: Sequence[str] = ()
    rules: Rules = CURRENT

    def empty(self) -> TradeSample:
        return TradeSample()

    def span(self, bar_us: int) -> int:
        """The day of an entry, or its week, which begins on Sunday like that of the market."""
        day = bar_us // DAY
        return (day + 4) // 7 if self.weeks else day

    @property
    def unit(self) -> str:
        return "weeks" if self.weeks else "days"

    @property
    def few(self) -> str:
        return f"insufficient_{self.unit}"

    def _interval(
        self, name: str, values: Iterable[tuple[int, int, int]], identity: str, label: str
    ) -> dict[str, Any]:
        """The 95% interval of a mean and how many days or weeks it has."""
        values = list(values)
        clusters = self._clusters(values)
        low = high = None
        if len(clusters) >= MIN_EVIDENCE:
            ordered, seed = [clusters[key] for key in sorted(clusters)], _seed(identity, label, 0)
            if self.rules.studentized:
                low, high = mean_interval(ordered, seed, _bounds(values))
            else:
                low, high = _mean_interval(ordered, seed)
        return {
            f"{name}_ci_low_r": low,
            f"{name}_ci_high_r": high,
            f"{name}_ci_reason": None if low is not None else self.few,
            self.unit: len(clusters),
        }

    def _clusters(self, values: Iterable[tuple[int, int, int]]) -> dict[int, Cluster]:
        """Whole units of 1e-12 R, as the shared bootstrap wants them."""
        clusters: dict[int, Cluster] = {}
        for bar_us, numerator, denominator in values:
            cluster = clusters.setdefault(self.span(bar_us), Cluster())
            cluster.event_sum += round(Fraction(numerator * SCALE, denominator))
            cluster.event_count += 1
        return clusters

    def describe(self, value: TradeSample, identity: str) -> dict[str, Any]:
        """The numbers of a run; `identity` seeds the intervals."""
        rows = value.rows
        gross, net = ([(row, side) for row in rows for side in [pick(row)]] for pick in SIDES)
        return {
            "profile": self.rules.profile,
            "entries": value.entries,
            "trades": len(rows),
            "no_trade": dict.fromkeys([*self.reasons, *sorted(value.no_trade)], 0) | value.no_trade,
            "random_per_trade": self.rules.random_most,
            **({"random_at_least": RANDOM_LEAST} if self.rules.studentized else {}),
            "few_random_candles": sum(row.random is None for row in rows),
            "interval_unit": self.unit,
            "pip_points": self.pip,
            "median_stop_pips": _text(self._pips(_median([row.risk for row in rows])), 4),
            "nights": {
                "trades": sum(row.nights > 0 for row in rows),
                "nights": sum(row.nights for row in rows),
            },
            "gross": self._side(gross),
            "net": {
                **self._side(net),
                **self._interval("mean", _results(net), identity, "setup-mean"),
                **({"reserve": self._reserve(net, identity)} if self.rules.studentized else {}),
                "against_random": self._against(net, identity),
            }
            if self.spread
            else None,
            "net_reason": None if self.spread else NO_SPREAD,
        }

    def _reserve(self, net: Sequence[tuple[Row, Side]], identity: str) -> dict[str, Any]:
        """The lower limit of the mean with a little more cost: the same days, in the same draws."""
        parts, pips = RESERVE.as_integer_ratio()
        paid = [
            (bar_us, points * pips - parts * self.pip, risk * pips)
            for bar_us, points, risk in _results(net)
        ]
        found = self._interval("mean", paid, identity, "setup-mean")
        return {"pips": _text(RESERVE, 1), "mean_ci_low_r": found["mean_ci_low_r"]}

    def group(self, value: TradeSample, identity: str) -> dict[str, Any]:
        """The numbers of a part of the entries."""
        net = [(row, row.net) for row in value.rows]
        return {
            "entries": value.entries,
            "trades": len(net),
            "median_stop_pips": _text(self._pips(_median([row.risk for row, _ in net])), 4),
            "net": {
                "known": len(_known(net)),
                "mean_r": _text(_mean((n, d) for _, n, d in _results(net)), DIGITS),
                "against_random": self._against(net, identity),
            }
            if self.spread
            else None,
            "net_reason": None if self.spread else NO_SPREAD,
        }

    def _pips(self, points: Fraction | int | None) -> Fraction | None:
        return None if points is None else Fraction(points) / self.pip

    def _side(self, seen: Sequence[tuple[Row, Side]]) -> dict[str, Any]:
        known = _known(seen)
        ends = Counter(side.end for _, side in seen)
        size, unknown = len(known), len(seen) - len(known)
        mean = _mean((points, row.risk) for row, points in known)
        ordered = sorted((Fraction(points, row.risk) for row, points in known), reverse=True)
        # At least one: otherwise the mean of a small sample would seem to rest on no trade.
        best = -(-size // 100)
        # What one pip costs on average, in R.
        price = _mean((self.pip, row.risk) for row, _ in known)
        return {
            "ends": {end: ends[end] for end in ENDS},
            "doubtful": sum(side.doubtful for _, side in seen),
            "known": size,
            "mean_r": _text(mean, DIGITS),
            "median_r": _text(_median(ordered), DIGITS),
            "profitable": {
                "numerator": sum(points > 0 for _, points in known),
                "denominator": size,
            },
            "mean_win_r": _text(_mean((p, row.risk) for row, p in known if p > 0), DIGITS),
            "mean_loss_r": _text(_mean((p, row.risk) for row, p in known if p < 0), DIGITS),
            "worst_r": _text(ordered[-1] if ordered else None, DIGITS),
            "without_best": {
                "removed": best,
                "mean_r": _text(_mean(r.as_integer_ratio() for r in ordered[best:]), DIGITS),
            },
            "unknown_as_loss_r": _text(
                ((mean or Fraction()) * size - unknown) / len(seen) if seen else None, DIGITS
            ),
            "quarters": self._quarters(seen),
            "extra_costs": [
                {
                    "pips": _text(extra, 1),
                    "mean_r": _text(
                        None if mean is None or price is None else mean - extra * price, DIGITS
                    ),
                }
                for extra in EXTRA_COSTS
            ],
            "break_even_pips": _text(
                None if mean is None or price is None else mean / price, DIGITS
            ),
        }

    def _quarters(self, seen: Sequence[tuple[Row, Side]]) -> list[dict[str, Any]]:
        """By the size of the stop. Equal stops are together, so quarters may differ in size."""
        if not seen:
            return []
        stops = sorted(row.risk for row, _ in seen)
        # A whole number is above an edge exactly when it is above its whole part.
        cuts = [percent * (len(stops) - 1) // 100 for percent in (25, 50, 75)]
        edges = [
            stops[place]
            + (percent * (len(stops) - 1) % 100) * (stops[place + 1] - stops[place]) // 100
            if place + 1 < len(stops)
            else stops[place]
            for place, percent in zip(cuts, (25, 50, 75))
        ]
        groups: dict[int, list[tuple[Row, Side]]] = {}
        for row, side in seen:
            groups.setdefault(sum(row.risk > edge for edge in edges), []).append((row, side))
        return [
            {
                "quarter": number + 1,
                "smallest_pips": _text(self._pips(min(row.risk for row, _ in group)), 4),
                "largest_pips": _text(self._pips(max(row.risk for row, _ in group)), 4),
                "trades": len(group),
                "known": sum(side.points is not None for _, side in group),
                "mean_r": _text(
                    _mean((s.points, r.risk) for r, s in group if s.points is not None), DIGITS
                ),
            }
            for number, group in sorted(groups.items())
        ]

    def _against(self, net: Sequence[tuple[Row, Side]], identity: str) -> dict[str, Any]:
        """The main number: a trade minus the mean of its random ones, on average."""
        pairs = _pairs(_known(net))
        ends = [row.random.ends for row, _ in net if row.random is not None]
        return {
            "pairs": len(pairs),
            "random_ends": {end: sum(row[i] for row in ends) for i, end in enumerate(ENDS)},
            "random_mean_r": _text(
                _mean(
                    (row.random.points, row.random.known * row.risk)
                    for row, _ in _known(net)
                    if row.random is not None and row.random.known
                ),
                DIGITS,
            ),
            "difference_r": _text(_mean((n, d) for _, n, d in pairs), DIGITS),
            **self._interval("difference", pairs, identity, "setup-minus-random"),
        }

    def contrast(self, match: TradeSample, other: TradeSample, identity: str) -> dict[str, Any]:
        """How much farther from random the first group is than the second, after the spread."""
        first, second = (
            _pairs(_known((row, row.net) for row in part.rows)) for part in (match, other)
        )
        return self.apart(first, second, identity, "match-minus-other")

    def apart(
        self,
        first: Sequence[tuple[int, int, int]],
        second: Sequence[tuple[int, int, int]],
        identity: str,
        label: str,
    ) -> dict[str, Any]:
        """The mean of the first values minus that of the second ones, after the spread.

        A day may have values of both, so days are drawn once for the two together. The other
        order gives the same numbers with the other sign.
        """
        parts = []
        for values in (first, second) if self.spread else ((), ()):
            parts.append((_mean((n, d) for _, n, d in values), self._clusters(values)))
        (mine, ours), (theirs, others) = parts
        low = high = None
        reason: str | None = NO_SPREAD if not self.spread else self.few
        if min(len(ours), len(others)) >= MIN_EVIDENCE:
            nothing = Cluster()
            clusters = [
                Cluster(a.event_sum, a.event_count, b.event_sum, b.event_count)
                for key in sorted({*ours, *others})
                for a, b in [(ours.get(key, nothing), others.get(key, nothing))]
            ]
            # Not studentized by any rules: for far targets that told a false difference more often.
            low, high, reason = _difference_interval(clusters, _seed(identity, label, 0))
        return {
            "difference_r": _text(
                None if mine is None or theirs is None else mine - theirs, DIGITS
            ),
            "difference_ci_low_r": low,
            "difference_ci_high_r": high,
            "difference_ci_reason": reason,
        }

    def adds_up(self, whole: TradeSample, parts: Sequence[TradeSample]) -> bool:
        """Whether every entry of the whole is in exactly one of the parts, with the same trade."""
        total = TradeSample()
        for part in parts:
            total.add(part)
        return (
            total.entries == whole.entries
            and total.no_trade == whole.no_trade
            and Counter(total.rows) == Counter(whole.rows)
        )


def place(low: str | None, high: str | None) -> str:
    """Where an exact 95% interval lies; an edge at zero still includes it."""
    if low is None or high is None:
        return "no_interval"
    if Decimal(low) > 0:
        return "above_zero"
    return "below_zero" if Decimal(high) < 0 else "includes_zero"


def difference(described: dict[str, Any]) -> dict[str, Any]:
    """The main number of a described sample: after the spread, or nothing without it."""
    net = described["net"]
    if net is None:
        return {
            "difference_r": None,
            "difference_ci_low_r": None,
            "difference_ci_high_r": None,
            "difference_ci_reason": described["net_reason"],
        }
    found: dict[str, Any] = net["against_random"]
    return found
