"""Groups of entries: the edges between them, equal stops, few entries and entries without a stop."""

from fractions import Fraction

import pytest

from liqva.domain.hypothesis_comparison import DAY, HOUR
from liqva.hypothesis_entries import Entries, percentile, slices
from liqva.hypothesis_report import FEW, Prices, _slices


def made(*rows):
    """Each row is a reward, a risk and, if it matters, how the entry ended and when it began."""
    found = Entries()
    for reward, risk, *rest in rows:
        outcome, start = (*rest, *("reached", 0)[len(rest) :])
        found.start_us.append(start)
        found.reward.append(reward)
        found.risk.append(risk)
        found.outcome.append(outcome)
    return found


def counts(groups):
    return {key: group.entries for key, group in groups.items()}


@pytest.mark.parametrize(
    "edge,below,place", [(1, 0, 1), (2, 1, 2), (3, 2, 3), (5, 3, 4), (8, 4, 4)]
)
def test_a_ratio_on_an_edge_belongs_to_the_upper_group(edge, below, place):
    risk = 10**11  # One unit of such a distance is far below the shown digits.
    assert counts(slices(made((edge * risk, risk))).ratios) == {place: 1}
    assert counts(slices(made((edge * risk - 1, risk))).ratios) == {below: 1}


def test_the_median_ratio_is_exact_and_not_the_ratio_of_medians():
    cut = slices(made((1, 3), (5, 2), (7, 7), (9, 1)))
    assert cut.everything.ratio == (Fraction(1) + Fraction(5, 2)) / 2
    assert cut.everything.stop == Fraction(5, 2)
    # Two ratios that are the same number as floats keep their order.
    big = 10**12
    near = slices(made((big, big - 1), (big + 1, big), (big - 1, big)))
    assert near.everything.ratio == Fraction(big + 1, big)


@pytest.mark.parametrize(
    "stops,sizes,bounds",
    [
        ([5], {0: 1}, {0: (5, 5)}),
        ([5, 9], {0: 1, 3: 1}, {0: (5, 5), 3: (9, 9)}),
        ([5, 9, 7], {0: 1, 1: 1, 3: 1}, {0: (5, 5), 1: (7, 7), 3: (9, 9)}),
        ([4, 1, 3, 2], {0: 1, 1: 1, 2: 1, 3: 1}, {k: (k + 1, k + 1) for k in range(4)}),
        ([7] * 10, {0: 10}, {0: (7, 7)}),
        # Equal stops lie on both sides of the first edge by their number and stay together.
        ([1, 2, 2, 2, 2, 2, 3, 4], {0: 6, 3: 2}, {0: (1, 2), 3: (3, 4)}),
        (list(range(1, 101)), {k: 25 for k in range(4)}, None),
    ],
)
def test_quarters_never_part_equal_stops(stops, sizes, bounds):
    cut = slices(made(*((10, stop) for stop in stops)))
    assert counts(cut.quarters) == sizes
    assert bounds is None or cut.quarter_bounds == bounds
    assert sum(sizes.values()) == len(stops)


def test_an_entry_without_a_positive_stop_is_only_in_the_groups_by_time():
    rows = made((10, 5), (10, 0, "invalidated", HOUR), (10, -3, "reached", 25 * HOUR))
    cut = slices(rows)
    assert (len(rows), cut.without_stop) == (3, 2)
    assert (cut.everything.entries, cut.everything.reached, cut.everything.stopped) == (3, 2, 1)
    assert counts(cut.hours) == {0: 1, 1: 2}
    assert (cut.hours[1].stop, cut.hours[1].ratio) == (None, None)
    for groups in (cut.ratios, cut.quarters):
        assert sum(counts(groups).values()) == 1
    nothing = slices(made((10, 0)))
    assert (nothing.ratios, nothing.quarters, nothing.stops, nothing.targets) == ({}, {}, {}, {})
    assert slices(made()).everything.entries == 0


def test_time_groups_follow_the_utc_calendar():
    # 1 January 1970 was a Thursday; 31 December 1970, 23:59 is the last minute of its month.
    late = 365 * DAY - 60_000_000
    cut = slices(made((1, 1), (1, 1, "expired", 4 * DAY), (1, 1, "unknown", late)))
    assert counts(cut.weekdays) == {0: 1, 3: 2}
    assert counts(cut.months) == {1: 2, 12: 1}
    assert counts(cut.hours) == {0: 2, 23: 1}
    assert (cut.everything.reached, cut.everything.other) == (1, 2)


def test_percentiles_lie_between_the_nearest_values():
    assert percentile([7], 90) == 7
    assert [percentile([10, 20], p) for p in (10, 50, 90)] == [11, 15, 19]
    assert percentile([0, 1, 2, 4], 75) == Fraction(5, 2)


@pytest.mark.parametrize("entries,marked", [(29, True), (30, False)])
def test_a_group_is_marked_as_small_below_thirty_entries(entries, marked):
    assert FEW == 30
    # Every entry is in one group of each kind; the other groups are empty and always marked.
    lines = _slices({}, slices(made(*[(20_000, 10_000)] * entries)), Prices(5))
    groups = [line for line in lines if f"| {entries} | {entries} | 100% |" in line]
    assert len(groups) == 6
    assert all(line.endswith("| мало |") is marked for line in groups)
