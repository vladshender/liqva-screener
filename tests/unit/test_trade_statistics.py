"""Results in R against a plain recount with fractions."""

from collections import Counter
from decimal import Decimal
from fractions import Fraction
from random import Random as Chance

import pytest

from liqva.domain.trade import ENDS
from liqva.domain.trade_statistics import CURRENT, FIRST as OLD, InR, Random, Row, Side, TradeSample
from tests.unit import trade_reference

DAY = 86_400_000_000
FIRST = 20_100  # A Sunday is one of the first days.


def made(seed, days, per_day=(1, 4), unknown=0.1, few=0.1):
    """Entries of different days; the random ones are given as their sum."""
    rng, sample = Chance(seed), TradeSample()
    for day in range(days):
        for _ in range(rng.randint(*per_day)):
            risk = rng.choice([7, 9, 12, 25, 31, 60, 133])
            sides = []
            for _ in range(2):
                end = "unknown" if rng.random() < unknown else rng.choice(ENDS[:-1])
                points = None if end == "unknown" else rng.randint(-risk - 5, 4 * risk)
                sides.append(Side(end, points, rng.random() < 0.1))
            ends = [rng.randint(0, 40) for _ in range(4)]
            ends.append(100 - sum(ends) if sum(ends) <= 100 else 0)
            random = Random(rng.randint(-90 * risk, 90 * risk), tuple(ends))
            sample.rows.append(
                Row(
                    (FIRST + day) * DAY + rng.randrange(DAY),
                    risk,
                    rng.choice([0, 0, 0, 1, 3]),
                    *sides,
                    None if rng.random() < few else random,
                )
            )
    sample.no_trade = Counter(spread=3, no_quote=1)
    sample.entries = len(sample.rows) + 4
    return sample


def near(text, value):
    if value is None:
        assert text is None
    else:
        assert abs(Fraction(Decimal(text)) - value) <= Fraction(1, 10**12)


RULES = {OLD: trade_reference.interval, CURRENT: trade_reference.studentized_interval}


@pytest.mark.parametrize("rules", RULES, ids=["first", "current"])
@pytest.mark.parametrize("weeks", [False, True])
@pytest.mark.parametrize("seed, days", [(1, 45), (2, 230), (3, 3)])
def test_every_number_equals_a_plain_recount(seed, days, weeks, rules):
    sample, pip = made(seed, days), 10
    told = InR(pip, weeks, reasons=("no_quote", "spread", "past_stop"), rules=rules).describe(
        sample, "id"
    )
    assert told["no_trade"] == {"no_quote": 1, "spread": 3, "past_stop": 0}
    assert (told["entries"], told["trades"]) == (len(sample.rows) + 4, len(sample.rows))
    assert told["nights"] == {
        "trades": sum(row.nights > 0 for row in sample.rows),
        "nights": sum(row.nights for row in sample.rows),
    }
    assert told["few_random_candles"] == sum(row.random is None for row in sample.rows)
    for name in ("gross", "net"):
        sides = [(getattr(row, name), row.risk) for row in sample.rows]
        plain = trade_reference.side([(s.end, s.points, r, s.doubtful) for s, r in sides], pip)
        shown = told[name]
        assert (shown["ends"], shown["doubtful"]) == (plain["ends"], plain["doubtful"])
        for key in ("mean_r", "median_r", "mean_win_r", "mean_loss_r", "worst_r"):
            near(shown[key], plain[key])
        near(shown["unknown_as_loss_r"], plain["unknown_as_loss_r"])
        assert shown["without_best"]["removed"] == plain["without_best"][0]
        near(shown["without_best"]["mean_r"], plain["without_best"][1])
        assert shown["profitable"]["numerator"] == plain["profitable"]
        assert [row["pips"] for row in shown["extra_costs"]] == ["0.0", "0.5", "1.0", "1.5"]
        for row, value in zip(shown["extra_costs"], plain["extra_costs"], strict=True):
            near(row["mean_r"], value)
        # So many pips more make the mean zero.
        known = [(side.points, risk) for side, risk in sides if side.points is not None]
        cost = Fraction(Decimal(shown["break_even_pips"])) * pip
        assert abs(sum(Fraction(p, r) - cost / r for p, r in known)) < Fraction(1, 10**8)
        assert sum(row["trades"] for row in shown["quarters"]) == len(sides)
        for row in shown["quarters"]:
            low, high = (Decimal(row[f"{edge}_pips"]) * pip for edge in ("smallest", "largest"))
            own = [side for side in sides if low <= side[1] <= high]
            assert len(own) == row["trades"]
            near(
                row["mean_r"],
                trade_reference.mean(
                    [Fraction(s.points, r) for s, r in own if s.points is not None]
                ),
            )
    means, pairs = [], []
    for row in sample.rows:
        if row.net.points is None:
            continue
        own = Fraction(row.net.points, row.risk)
        means.append((row.bar_us, own))
        if row.random is not None and (count := sum(row.random.ends[:-1])):
            pairs.append((row.bar_us, own - Fraction(row.random.points, count * row.risk)))
    against = told["net"]["against_random"]
    near(against["difference_r"], trade_reference.mean([value for _, value in pairs]))
    assert against["pairs"] == len(pairs)
    for shown, name, values, label in (
        (told["net"], "mean", means, "setup-mean"),
        (against, "difference", pairs, "setup-minus-random"),
    ):
        low, high, groups = RULES[rules](values, "id", label, weeks)
        near(shown[f"{name}_ci_low_r"], low)
        near(shown[f"{name}_ci_high_r"], high)
        assert shown["weeks" if weeks else "days"] == groups
    if rules is OLD:
        assert "reserve" not in told["net"] and "random_at_least" not in told
        assert told["random_per_trade"] == 100
        return
    assert (told["random_per_trade"], told["random_at_least"]) == (1000, 100)
    paid = [
        (row.bar_us, Fraction(row.net.points, row.risk) - Fraction(pip, 2 * row.risk))
        for row in sample.rows
        if row.net.points is not None
    ]
    low, _, _ = trade_reference.studentized_interval(paid, "id", "setup-mean", weeks)
    assert told["net"]["reserve"]["pips"] == "0.5"
    near(told["net"]["reserve"]["mean_ci_low_r"], low)


@pytest.mark.parametrize("weeks", [False, True])
@pytest.mark.parametrize("count", [29, 30])
def test_an_interval_needs_thirty_days_or_weeks(weeks, count):
    sample = TradeSample()
    width = 7 if weeks else 1
    # From a Sunday on; both the first and the last day of every week.
    sunday = next(day for day in range(FIRST, FIRST + 7) if (day + 4) % 7 == 0)
    for number in range(count):
        for day in {sunday + number * width, sunday + number * width + width - 1}:
            side = Side("time", number % 5 - 1, False)
            random = Random(100, (0, 0, 100, 0, 0))
            sample.rows.append(Row(day * DAY, 10, 0, side, side, random))
    sample.entries = len(sample.rows)
    net = InR(10, weeks).describe(sample, "id")["net"]
    unit = "weeks" if weeks else "days"
    for part, name in ((net, "mean"), (net["against_random"], "difference")):
        assert part[unit] == count
        assert (part[f"{name}_ci_low_r"] is None) == (count < 30)
        reason = f"insufficient_{unit}" if count < 30 else None
        assert part[f"{name}_ci_reason"] == reason


def test_without_a_spread_there_is_nothing_after_it():
    told = InR(10, False, spread=False).describe(made(4, 40), "id")
    assert told["net"] is None and told["net_reason"] == "no_spread"
    assert told["gross"]["mean_r"] is not None
    group = InR(10, False, spread=False).group(made(4, 40), "id")
    assert group["net"] is None and group["net_reason"] == "no_spread"


def test_an_empty_run_has_no_numbers():
    told = InR(10, False).describe(TradeSample(), "id")
    assert told["trades"] == 0 and told["net"]["mean_r"] is None
    assert told["net"]["against_random"]["difference_ci_reason"] == "insufficient_days"


def test_groups_are_compared_by_their_distance_from_random():
    measure = InR(10, False)
    whole = made(5, 90, few=0)
    parts = TradeSample(), TradeSample(), TradeSample()
    for number, row in enumerate(whole.rows):
        parts[number % 3].rows.append(row)
        parts[number % 3].entries += 1
    parts[0].entries += 4
    parts[0].no_trade = Counter(whole.no_trade)
    assert measure.adds_up(whole, parts)
    told = measure.contrast(parts[0], parts[1], "id")
    means = [
        Fraction(Decimal(measure.group(part, "id")["net"]["against_random"]["difference_r"]))
        for part in parts
    ]
    assert abs(Fraction(Decimal(told["difference_r"])) - (means[0] - means[1])) < Fraction(
        1, 10**11
    )
    assert told["difference_ci_reason"] is None
    assert Decimal(told["difference_ci_low_r"]) < Decimal(told["difference_ci_high_r"])
    parts[1].rows.append(parts[1].rows[0])
    assert not measure.adds_up(whole, parts)
