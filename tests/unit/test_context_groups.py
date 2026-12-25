"""The difference between two groups of entries against a plain recount."""

from fractions import Fraction
from decimal import Decimal as D
from random import Random

import pytest

from liqva.domain.hypothesis_comparison import DAY, Entry, Sample, adds_up, contrast, describe
from tests.unit.test_hypothesis_pooled import below


def drawn(rng, day, luck):
    """An entry of a day: its own end, how many of its hundred random candles reached."""
    entry = Entry(
        str(rng.random()),
        day * DAY + rng.randrange(24) * 3_600_000_000,
        rng.randrange(1, 90),
        rng.randrange(1, 90),
        "reached" if rng.random() < luck else "invalidated",
    )
    reached = rng.randrange(20, 70)
    return entry, {"reached": reached, "expired": 100 - reached}


def gathered(rows):
    value = Sample()
    for entry, random in rows:
        value.entries += 1
        value.record(entry, random)
    return value


def own(row):
    entry, random = row
    return Fraction(100 * (entry.outcome == "reached") - random["reached"])


def mean(rows):
    return sum(map(own, rows), Fraction(0)) / len(rows)


def recount(match, other, identity):
    """Whole days are drawn, with the entries of both groups in them."""
    days = sorted({row[0].bar_us // DAY for row in match + other})
    by_day = {
        day: [[own(r) for r in rows if r[0].bar_us // DAY == day] for rows in (match, other)]
        for day in days
    }
    draw, found = below(len(days), identity, "match-minus-other", "0"), []
    for _ in range(2000):
        picked = [by_day[days[next(draw)]] for _ in days]
        first, second = ([v for day in picked for v in day[side]] for side in (0, 1))
        found.append(sum(first) / Fraction(len(first)) - sum(second) / Fraction(len(second)))
    found.sort()
    edges = []
    for place in (Fraction(1999, 40), Fraction(1999 * 39, 40)):
        whole = int(place)
        edges.append(found[whole] + (found[whole + 1] - found[whole]) * (place - whole))
    return edges


@pytest.mark.parametrize("seed", range(3))
def test_difference_and_interval_agree_with_a_plain_recount(seed):
    rng = Random(f"groups-{seed}")
    # Some days have entries of both groups, some of one only.
    match = [drawn(rng, rng.randrange(20_000, 20_080), 0.6) for _ in range(150)]
    other = [drawn(rng, rng.randrange(20_030, 20_130), 0.4) for _ in range(220)]
    one, two = gathered(match), gathered(other)
    assert min(len(one.days), len(two.days)) >= 30 and one.days.keys() & two.days.keys()
    value = contrast(one, two, "run")
    exact = mean(match) - mean(other)
    assert D(value["difference_pp"]) == round(D(exact.numerator) / D(exact.denominator), 12)
    for name, edge in zip(("low", "high"), recount(match, other, "run")):
        told = Fraction(D(value[f"difference_ci_{name}_pp"]))
        assert abs(told - edge) <= Fraction(1, 10**12)
    assert value["difference_ci_reason"] is None
    # It is the difference of the two differences on the screen.
    shown = [D(describe(part, "run")["difference_pp"]) for part in (one, two)]
    assert abs(shown[0] - shown[1] - D(value["difference_pp"])) <= D("2e-12")
    # The other way round only the sign changes, but not the days.
    back = contrast(two, one, "run")
    assert D(back["difference_pp"]) == -D(value["difference_pp"])
    assert D(back["difference_ci_low_pp"]) == -D(value["difference_ci_high_pp"])


@pytest.mark.parametrize("days", [(29, 60), (60, 29), (30, 30), (30, 60)])
def test_an_interval_needs_thirty_days_in_each_group(days):
    rng = Random(1)
    # Many entries of one day are still one day.
    parts = [
        gathered([drawn(rng, 20_000 + day, 0.5) for day in range(count) for _ in range(3)])
        for count in days
    ]
    value = contrast(*parts, "run")
    assert value["difference_pp"] is not None
    known = min(days) >= 30
    assert (value["difference_ci_low_pp"] is not None) == known
    assert (value["difference_ci_high_pp"] is not None) == known
    assert value["difference_ci_reason"] == (None if known else "insufficient_days")


def test_a_group_without_entries_has_no_difference():
    rng = Random(2)
    full = gathered([drawn(rng, 20_000 + day, 0.5) for day in range(40)])
    left = Sample(entries=2, no_stop_distance=1, few_random_candles=1)  # None was compared.
    for empty in (Sample(), left):
        for pair in ((full, empty), (empty, full), (empty, empty)):
            assert contrast(*pair, "run") == {
                "difference_pp": None,
                "difference_ci_low_pp": None,
                "difference_ci_high_pp": None,
                "difference_ci_reason": "insufficient_days",
            }


def test_groups_make_up_the_whole_only_with_every_entry_in_one_of_them():
    rng = Random(3)
    rows = [drawn(rng, 20_000 + day % 9, 0.5) for day in range(40)]
    whole = gathered(rows)
    whole.entries += 1
    whole.few_random_candles += 1
    parts = [gathered(rows[::3]), gathered(rows[1::3]), gathered(rows[2::3])]
    assert not adds_up(whole, parts)
    parts[1].entries += 1
    assert not adds_up(whole, parts)
    parts[1].few_random_candles += 1
    assert adds_up(whole, parts) and adds_up(whole, [whole, Sample()])
    assert not adds_up(whole, parts[:2])
    assert not adds_up(whole, [*parts, parts[0]])
    # The same totals with one entry on another day.
    moved = [parts[0], parts[1], gathered([(rows[2][0], rows[2][1]), *rows[5::3]])]
    assert adds_up(whole, moved)
    day = next(iter(moved[2].days.values()))
    day.event_sum += 1
    assert not adds_up(whole, moved)
