"""Two runs side by side against a literal recount."""

from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
import json
from random import Random as Chance

import pytest

from liqva.domain.trade_statistics import CURRENT, FIRST as OLD, InR, Random, Row, Side, TradeSample
from liqva.domain.trade_variants import Variant, compare
from tests.unit import variant_reference
from tests.unit.test_trade_statistics import DAY, FIRST, made, near

DAILY, WEEKLY = InR(10, False), InR(10, True)
SUNDAY = next(day for day in range(FIRST, FIRST + 7) if (day + 4) % 7 == 0)


def variant(sample, measure=DAILY, keys=None, years=None):
    """Without named keys every trade has one of its own candle and risk."""
    if keys is None:
        keys = [(row.bar_us, Decimal(row.risk)) for row in sample.rows]
    return Variant(sample, keys, measure, years)


def plain(value, way="net"):
    trades = []
    for key, row in zip(value.keys, value.sample.rows, strict=True):
        points, random = getattr(row, way).points, row.random
        own = None if points is None else Fraction(points, row.risk)
        count = sum(random.ends[:-1]) if random else 0
        more = (
            own - Fraction(random.points, count * row.risk) if own is not None and count else None
        )
        trades.append({"at": row.bar_us, "key": key, "r": own, "more": more})
    return trades


def check(told, was, became, weeks=False, seed="id"):
    unit = "weeks" if weeks else "days"
    first, second = plain(was), plain(became)
    for part, name, label in (
        ("difference", "r", "variant-mean"),
        ("against_random", "more", "variant-minus-random"),
    ):
        whole, low, high, before, after = variant_reference.apart(
            first, second, name, seed, label, weeks
        )
        shown = told[part]
        near(shown["difference_r"], whole)
        near(shown["difference_ci_low_r"], low)
        near(shown["difference_ci_high_r"], high)
        assert (shown[f"was_{unit}"], shown[f"became_{unit}"]) == (before, after)
        assert shown["difference_ci_reason"] == (
            None if low is not None else f"insufficient_{unit}"
        )
    groups = variant_reference.groups(first, second)
    assert told["groups"]["common"]["trades"] == groups["common"][0]
    near(told["groups"]["common"]["was_mean_r"], groups["common"][1])
    near(told["groups"]["common"]["became_mean_r"], groups["common"][2])
    for name in ("removed", "added"):
        assert told["groups"][name]["trades"] == groups[name][0]
        near(told["groups"][name]["mean_r"], groups[name][1])
    # The groups make up the trades with a known result of each run.
    for rows, other in ((first, "removed"), (second, "added")):
        known = [trade["r"] for trade in rows if trade["r"] is not None]
        assert told["groups"]["common"]["trades"] + told["groups"][other]["trades"] == len(known)
        near(
            told["sum_r"]["was" if other == "removed" else "became"], sum(known) if known else None
        )
    low, high = (told["difference"][f"difference_ci_{edge}_r"] for edge in ("low", "high"))
    if low is None:
        assert told["verdict"] == "not_enough"
    else:
        better, worse = Decimal(low) > 0, Decimal(high) < 0
        assert told["verdict"] == ("better" if better else "worse" if worse else "no_difference")


def other_target(sample, seed):
    """The same entries, closed elsewhere."""
    rng, rows = Chance(seed), []
    for row in sample.rows:
        points = None if rng.random() < 0.05 else rng.randint(-row.risk, 5 * row.risk)
        rows.append(replace(row, net=Side("unknown" if points is None else "time", points, False)))
    return TradeSample(sample.entries, sample.no_trade, rows)


def part_of(sample, keep):
    rows = [row for number, row in enumerate(sample.rows) if keep(number)]
    return TradeSample(len(rows), rows=rows)


def stretched(sample):
    """Three times as many days, so that there are enough weeks."""
    rows = [replace(r, bar_us=r.bar_us + 2 * (r.bar_us // DAY - FIRST) * DAY) for r in sample.rows]
    return TradeSample(sample.entries, sample.no_trade, rows)


WHOLE = made(11, 160)
PAIRS = {
    "another target": (WHOLE, other_target(WHOLE, 1)),
    "entries refused": (WHOLE, part_of(WHOLE, lambda n: n % 4)),
    "entries added": (part_of(WHOLE, lambda n: n % 5 > 1), WHOLE),
    "refused and added": (part_of(WHOLE, lambda n: n % 3), part_of(WHOLE, lambda n: n % 4)),
    "nothing in common": (WHOLE, made(12, 90)),
}


@pytest.mark.parametrize("weeks", [False, True])
@pytest.mark.parametrize("name", PAIRS)
@pytest.mark.parametrize("first, second", [(OLD, OLD), (OLD, CURRENT), (CURRENT, CURRENT)])
def test_every_number_equals_a_plain_recount(name, weeks, first, second):
    """Whatever rules the runs have: the way to compare two of them is the same."""
    pair = [stretched(sample) if weeks else sample for sample in PAIRS[name]]
    was, became = (
        variant(sample, replace(WEEKLY if weeks else DAILY, rules=rules))
        for sample, rules in zip(pair, (first, second), strict=True)
    )
    told = compare(was, became, "id")
    assert told["interval_unit"] == ("weeks" if weeks else "days")
    assert told["difference"]["difference_ci_low_r"] is not None
    check(told, was, became, weeks)


def test_trades_of_a_day_are_weeks_only_by_the_current_rules():
    sample, day = stretched(WHOLE), 86_400
    old, new = replace(DAILY, rules=OLD), WEEKLY
    first = replace(variant(sample, old), longest_s=day)
    assert compare(first, first, "id")["interval_unit"] == "days"
    # By itself neither of these two is counted by weeks, only the term of the earlier run is.
    short = replace(variant(sample, DAILY), longest_s=day - 1)
    assert compare(first, short, "id")["interval_unit"] == "weeks"
    assert compare(short, short, "id")["interval_unit"] == "days"
    assert (
        compare(first, replace(variant(sample, new), longest_s=day), "id")["interval_unit"]
        == "weeks"
    )


def test_equal_common_trades_do_not_hide_what_was_refused():
    """The setup refuses only bad entries: common trades are equal, the runs are not."""
    rows = [
        Row((FIRST + day) * DAY + n, 10, 0, side, side, Random(0, (0, 0, 100, 0, 0)))
        for day in range(60)
        for n, side in enumerate([Side("target", 10 + day % 3, False), Side("stop", -10, False)])
    ]
    was = variant(TradeSample(120, rows=rows))
    became = variant(TradeSample(60, rows=rows[::2]))
    told = compare(was, became, "id")
    common = told["groups"]["common"]
    assert common["was_mean_r"] == common["became_mean_r"]
    assert told["groups"]["removed"] == {"trades": 60, "mean_r": "-1.000000000000"}
    assert told["verdict"] == "better"
    assert compare(became, was, "id")["verdict"] == "worse"


def negative(text):
    return (
        text if text is None or not Decimal(text) else (text[1:] if text[0] == "-" else f"-{text}")
    )


@pytest.mark.parametrize("name", PAIRS)
def test_the_other_order_is_a_mirror_and_a_repeat_the_same_bytes(name):
    years = [{2020 + n: part_of(s, lambda i, n=n: i % 2 == n) for n in (0, 1)} for s in PAIRS[name]]
    was, became = (variant(s, years=y) for s, y in zip(PAIRS[name], years))
    told, turned = compare(was, became, "id"), compare(became, was, "id")
    assert json.dumps(told) == json.dumps(compare(was, became, "id"))
    for part in ("difference", "against_random"):
        assert turned[part] == {
            "difference_r": negative(told[part]["difference_r"]),
            "difference_ci_low_r": negative(told[part]["difference_ci_high_r"]),
            "difference_ci_high_r": negative(told[part]["difference_ci_low_r"]),
            "difference_ci_reason": None,
            "was_days": told[part]["became_days"],
            "became_days": told[part]["was_days"],
        }
    assert turned["groups"] == {
        "common": {
            "trades": told["groups"]["common"]["trades"],
            "was_mean_r": told["groups"]["common"]["became_mean_r"],
            "became_mean_r": told["groups"]["common"]["was_mean_r"],
        },
        "removed": told["groups"]["added"],
        "added": told["groups"]["removed"],
    }
    for ours, theirs in zip(told["years"]["rows"], turned["years"]["rows"], strict=True):
        assert (ours["was"], ours["became"]) == (theirs["became"], theirs["was"])
        assert ours["difference_r"] == negative(theirs["difference_r"])


def test_the_same_trades_give_exactly_zero():
    told = compare(variant(WHOLE), variant(WHOLE, keys=range(len(WHOLE.rows))), "id")
    zero = "0.000000000000"
    for part in ("difference", "against_random"):
        assert {told[part][f"difference_{x}r"] for x in ("", "ci_low_", "ci_high_")} == {zero}
    assert told["verdict"] == "no_difference"
    # The names of the entries differ here, so nothing is common; the main number does not care.
    assert told["groups"]["common"]["trades"] == 0


UNKNOWN = Side("unknown", None, False)


def three(*nets, gross=None, risks=(10, 10, 10), keys=(1, 2, 3)):
    """Trades with these results after the spread; before it they are the same unless told."""
    rows = [
        Row(FIRST * DAY + n, risk, 0, before, net, None)
        for n, (net, before, risk) in enumerate(zip(nets, gross or nets, risks, strict=True))
    ]
    return Variant(TradeSample(len(rows), rows=rows), [(k, Decimal("1.10")) for k in keys], DAILY)


def closed(points):
    return Side("time", points, False)


def test_unchanged_is_said_of_every_trade_and_not_of_the_mean():
    results = closed(5), closed(-5), UNKNOWN
    was = three(*results)

    def told(became):
        answer = compare(was, became, "id")["unchanged"]
        assert compare(became, was, "id")["unchanged"] == answer
        return answer

    assert told(three(*results)) is True
    # Entries of one moment have no order of their own.
    assert told(three(*results[::-1], keys=(3, 2, 1))) is True
    # The mean is the same, but the trades are not.
    assert (
        compare(was, three(closed(-5), closed(5), UNKNOWN), "id")["difference"]["difference_r"]
        == "0.000000000000"
    )
    assert told(three(closed(-5), closed(5), UNKNOWN)) is False
    assert told(three(Side("target", 5, False), *results[1:])) is False
    assert told(three(*results, gross=(closed(6), *results[1:]))) is False
    # Only a trade with an unknown end differs, and nothing that is known.
    assert told(three(closed(5), closed(-5), UNKNOWN, keys=(1, 2, 4))) is False
    assert told(three(*results, risks=(10, 10, 11))) is False
    assert told(three(*results, gross=(*results[:2], closed(3)))) is False
    # One trade was refused, a known or an unknown one.
    for gone in (0, 2):
        left = [n for n in range(3) if n != gone]
        part = TradeSample(2, rows=[was.sample.rows[n] for n in left])
        assert told(Variant(part, [was.keys[n] for n in left], DAILY)) is False


def test_two_runs_without_trades_are_not_called_unchanged():
    nothing = variant(TradeSample(4))
    assert compare(nothing, nothing, "id")["unchanged"] is False


def steady(days, measure=DAILY, points=lambda n: n % 5 - 1, at=0):
    rows = [
        Row(day * DAY + at, 10, 0, side, side, Random(100, (0, 0, 100, 0, 0)))
        for number, day in enumerate(days)
        for side in [Side("time", points(number), False)]
    ]
    return variant(TradeSample(len(rows), rows=rows), measure)


@pytest.mark.parametrize("weeks", [False, True])
@pytest.mark.parametrize("before, after", [(30, 30), (29, 30), (30, 29), (29, 200)])
def test_each_run_needs_thirty_days_or_weeks(weeks, before, after):
    width, measure = (7, WEEKLY) if weeks else (1, DAILY)
    # The two runs are never open on the same days, so together they would have enough.
    was = steady([SUNDAY + n * width for n in range(before)], measure)
    became = steady([SUNDAY + (n + 300) * width + width - 1 for n in range(after)], measure)
    told = compare(was, became, "id")
    check(told, was, became, weeks)
    assert (told["verdict"] == "not_enough") == (min(before, after) < 30)
    assert told["difference"]["difference_r"] is not None


def test_weeks_of_one_run_are_weeks_of_both():
    days = [SUNDAY + n for n in range(210)]
    was, became = steady(days), steady(days, WEEKLY, lambda n: n % 7 - 1)
    for pair in ((was, became), (became, was)):
        told = compare(*pair, "id")
        assert told["interval_unit"] == "weeks" and told["difference"]["was_weeks"] == 30
        check(told, *pair, weeks=True)
    short = steady(days[:203], WEEKLY)
    assert compare(was, short, "id")["verdict"] == "not_enough"
    assert compare(was, steady(days[:203]), "id")["verdict"] != "not_enough"


def test_the_day_of_an_entry_ends_at_midnight():
    days = range(SUNDAY, SUNDAY + 29)
    base = steady([*days, SUNDAY + 40])
    for at, enough in ((DAY - 1, False), (DAY, True)):
        # The thirtieth day begins with its first microsecond.
        last = steady([*days, SUNDAY + 28], at=0)
        last.sample.rows[-1] = replace(last.sample.rows[-1], bar_us=(SUNDAY + 28) * DAY + at)
        told = compare(base, last, "id")
        assert (told["verdict"] != "not_enough") == enough
        assert told["difference"]["became_days"] == 29 + enough


@pytest.mark.parametrize("bare", ["was", "became", "both"])
def test_without_a_spread_only_numbers_before_costs_are_left(bare):
    nothing = replace(DAILY, spread=False)
    was = variant(PAIRS["another target"][0], nothing if bare != "became" else DAILY)
    became = variant(PAIRS["entries refused"][1], nothing if bare != "was" else DAILY)
    told = compare(was, became, "id")
    assert (told["after_spread"], told["reason"], told["verdict"]) == (False, "no_spread", None)
    for part in ("difference", "against_random"):
        assert told[part] == {
            "difference_r": None,
            "difference_ci_low_r": None,
            "difference_ci_high_r": None,
            "difference_ci_reason": "no_spread",
            "was_days": 0,
            "became_days": 0,
        }
    groups = variant_reference.groups(plain(was, "gross"), plain(became, "gross"))
    near(told["groups"]["common"]["became_mean_r"], groups["common"][2])
    near(told["groups"]["removed"]["mean_r"], groups["removed"][1])


def test_a_trade_with_an_unknown_end_belongs_to_the_run_that_knows_it():
    known, unknown = Side("time", 5, False), Side("unknown", None, False)
    rows = [Row(FIRST * DAY + n, 10, 0, known, known, None) for n in range(3)]
    hidden = [rows[0], replace(rows[1], net=unknown), rows[2]]
    keys = [(n, Decimal(1)) for n in range(3)]
    was = Variant(TradeSample(3, rows=rows), keys, DAILY)
    became = Variant(TradeSample(3, rows=hidden), keys, DAILY)
    told = compare(was, became, "id")
    counts = {name: group["trades"] for name, group in told["groups"].items()}
    assert counts == {"common": 2, "removed": 1, "added": 0}
    check(told, was, became)


def test_entries_of_one_moment_and_stop_are_matched_one_to_one_in_order():
    def run(*results):
        rows = [
            Row(FIRST * DAY, 10, 0, side, side, None)
            for r in results
            for side in [Side("time", 10 * r, False)]
        ]
        return Variant(TradeSample(len(rows), rows=rows), [(1, Decimal("1.10"))] * len(rows), DAILY)

    was, became = run(1, 2, 3), run(4, 5)
    # The same level with another number of digits is the same level.
    became = replace(became, keys=[(1, Decimal("1.100"))] * 2)
    told = compare(was, became, "id")["groups"]
    assert told["common"]["trades"] == 2
    near(told["common"]["was_mean_r"], Fraction(3, 2))
    near(told["common"]["became_mean_r"], Fraction(9, 2))
    assert told["removed"] == {"trades": 1, "mean_r": "3.000000000000"}
    other = replace(became, keys=[(1, Decimal("1.101")), (2, Decimal("1.10"))])
    assert compare(was, other, "id")["groups"]["common"]["trades"] == 0


@pytest.mark.parametrize("empty", ["was", "became", "both"])
def test_a_run_without_trades(empty):
    nothing = variant(TradeSample(4))
    was = nothing if empty != "became" else variant(WHOLE)
    became = nothing if empty != "was" else variant(WHOLE)
    told = compare(was, became, "id")
    check(told, was, became)
    assert told["verdict"] == "not_enough" and told["difference"]["difference_r"] is None


def test_years_are_told_one_by_one():
    was = {2020: part_of(WHOLE, lambda n: n < 50), 2021: part_of(WHOLE, lambda n: n >= 50)}
    became = {2020: other_target(was[2020], 3), 2021: TradeSample()}
    total = TradeSample()
    for part in became.values():
        total.add(part)
    told = compare(variant(WHOLE, years=was), variant(total, years=became), "id")["years"]
    first, second = told["rows"]
    means = [
        sum((x["r"] for x in plain(variant(s)) if x["r"] is not None), Fraction())
        / sum(x["r"] is not None for x in plain(variant(s)))
        for s in (was[2020], became[2020])
    ]
    near(first["was"]["mean_r"], means[0])
    near(first["became"]["mean_r"], means[1])
    near(first["difference_r"], means[1] - means[0])
    assert second["became"] == {"known": 0, "mean_r": None} and second["difference_r"] is None
    assert (told["compared"], told["better"]) == (1, means[1] > means[0])
    assert compare(variant(WHOLE), variant(total, years=became), "id")["years"] is None
