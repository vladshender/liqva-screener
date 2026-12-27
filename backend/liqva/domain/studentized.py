"""The 95% interval of a mean by the studentized bootstrap.

Whole clusters are drawn as in `study_statistics`, but every redrawn mean is measured in its own
standard errors. A few far results make the plain percentiles too short on their side; the errors
of the redrawn samples show how unsure they are. All sums are whole numbers, so every digit of
the answer is the same on any machine.
"""

from collections.abc import Sequence
from fractions import Fraction
from itertools import islice
from math import isqrt
from typing import NamedTuple

from liqva.domain.study_statistics import REPLICATES, SCALE, Cluster, _draws

FINE = 10**12  # Parts of one standard error.
ENDLESS = 10**60  # A redrawn mean that moved although all its results are equal.


class Bounds(NamedTuple):
    """The worst and the best single result, in the units of the clusters."""

    worst: Fraction
    best: Fraction


class _Packed:
    """Several whole numbers of a cluster in one, so that one addition adds them all."""

    def __init__(self, rows: Sequence[tuple[int, ...]]) -> None:
        # None of them is negative, and no sum of a sample is larger than its part.
        largest = [max(column) for column in zip(*rows)]
        self.widths = [(value * len(rows)).bit_length() + 1 for value in largest]
        self.rows = []
        for row in rows:
            packed = 0
            for value, width in zip(row, self.widths, strict=True):
                packed = packed << width | value
            self.rows.append(packed)

    def total(self, draw: Sequence[int] | None = None) -> list[int]:
        packed = sum(self.rows if draw is None else map(self.rows.__getitem__, draw))
        found = []
        for width in reversed(self.widths):
            found.append(packed & (1 << width) - 1)
            packed >>= width
        return found[::-1]


def _root(value: Fraction) -> Fraction:
    """A standard error down to a tiny part of a unit."""
    return Fraction(isqrt(value.numerator * FINE**2 // value.denominator), FINE)


def _studentized(moved: Fraction, variance: Fraction) -> int:
    """How many standard errors of the redrawn sample its mean moved, in fine parts."""
    if not moved:
        return 0
    if not variance:
        return ENDLESS if moved > 0 else -ENDLESS
    square = moved * moved / variance
    size = isqrt(square.numerator * FINE**2 // square.denominator)
    return size if moved > 0 else -size


def _text(value: Fraction) -> str:
    units = round(value)
    whole, rest = divmod(abs(units), SCALE)
    return f"{'-' if units < 0 else ''}{whole}.{rest:012d}"


def _limits(centre: Fraction, error: Fraction, moves: list[int], bounds: Bounds) -> tuple[str, str]:
    moves.sort()
    found = []
    # The far upper moves give the lower limit, and the other way round.
    for percentile in (39, 1):
        i, rest = divmod((len(moves) - 1) * percentile, 40)
        move = Fraction(moves[i] * (40 - rest) + moves[i + 1] * rest, 40 * FINE)
        # A mean lies between the worst and the best result, so its limits do too.
        found.append(min(max(centre - move * error, bounds.worst), bounds.best))
    return _text(found[0]), _text(found[1])


def mean_interval(clusters: Sequence[Cluster], seed: bytes, bounds: Bounds) -> tuple[str, str]:
    """Of all results; every cluster must have some."""
    counts = [cluster.event_count for cluster in clusters]
    # One number added to every result makes all sums non-negative and changes no error.
    shift = max(0, *(-(cluster.event_sum // cluster.event_count) for cluster in clusters))
    sums = [cluster.event_sum + shift * cluster.event_count for cluster in clusters]
    packed = _Packed([(n, s, s * s, s * n, n * n) for s, n in zip(sums, counts, strict=True)])

    def told(draw: Sequence[int] | None) -> tuple[Fraction, Fraction]:
        count, total, squares, products, counted = packed.total(draw)
        # Squares of what the mean leaves in every cluster, times the square of the count.
        left = squares * count**2 - 2 * total * count * products + total**2 * counted
        return Fraction(total, count), Fraction(left, count**4)

    centre, variance = told(None)
    moves = []
    for draw in islice(_draws(seed, len(clusters)), REPLICATES):
        mean, own = told(draw)
        moves.append(_studentized(mean - centre, own))
    return _limits(centre - shift, _root(variance), moves, bounds)
