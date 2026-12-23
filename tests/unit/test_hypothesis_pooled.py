"""The total over several periods against a plain recount written without the application's code."""

from collections import Counter
from decimal import Decimal as D
from fractions import Fraction
import hashlib
from itertools import count
import json
from random import Random
from statistics import median

import pytest

from liqva.domain.hypothesis_comparison import (
    OUTCOMES,
    Sample,
    compare,
    describe,
    period_identity,
    sample,
)
from liqva.domain.v2 import TimeRange
from tests.unit.test_hypothesis import BASE, STEP
from tests.unit.test_hypothesis_comparison import chosen, made, market, walk

WINDOW = 96
PROFILE = "same-hour-100-paired-day-bootstrap-2000-p2.5-p97.5-min30-v2"


def numbers(seed):
    """Sixty-four-bit words of the shared generator."""
    for block in count():
        raw = hashlib.sha256(seed + block.to_bytes(8, "big")).digest()
        yield from (int.from_bytes(raw[i : i + 8], "big") for i in range(0, 32, 8))


def below(size, *label):
    words = numbers(hashlib.sha256("|".join(["liqva-bootstrap-v1", *label]).encode()).digest())
    return (word % size for word in words if word < 2**64 - 2**64 % size)


def named(kind, *parts):
    """The identity a draw starts from, written out in full."""
    text = json.dumps(list(parts), separators=(",", ":"))
    return f"{kind}_{hashlib.sha256(text.encode()).hexdigest()}"


def follow(candles, at, reward, risk, sign):
    close = candles[at][3]
    for _, high, low, last in candles[at + 1 : at + 1 + WINDOW]:
        hit = (high if sign > 0 else -low) >= sign * close + reward
        broken = sign * last < sign * close - risk
        if hit or broken:
            return ("ambiguous" if broken else "reached") if hit else "invalidated"
    return "expired" if at + WINDOW < len(candles) - 1 else "censored"


def plain(periods, sign, total_identity):
    """Every entry of every period in one list; then shares, days and the interval."""
    rows, skipped, ends = [], Counter(), {"setup": Counter(), "random": Counter()}
    for shift, candles, picks, identity in periods:
        for at, reward, risk in picks:
            if risk <= 0:
                skipped["stop"] += 1
                continue
            hour = at // 12 % 24
            if len(candles) // 24 - 1 < 100:
                skipped["few"] += 1
                continue
            seen = []
            time = str(BASE + at * STEP)
            for place in below(len(candles) // 24, identity, "random-candle", time):
                there = place // 12 * 288 + hour * 12 + place % 12
                if there != at and there not in seen:
                    seen.append(there)
                if len(seen) == 100:
                    break
            states = [follow(candles, i, reward, risk, sign) for i in seen]
            own = follow(candles, at, reward, risk, sign)
            ends["setup"][own] += 1
            ends["random"].update(states)
            own_share, random_share = own == "reached", Fraction(states.count("reached"), 100)
            rows.append((shift + at // 288, 100 * (own_share - random_share), reward, risk))
    days = {}
    for day, difference, *_ in rows:
        days.setdefault(day, []).append(difference)
    groups = [(sum(days[day]), len(days[day])) for day in sorted(days)]
    draw = below(len(groups), total_identity, "setup-minus-random", "0")
    means = []
    for _ in range(2000):
        picked = [groups[next(draw)] for _ in groups]
        means.append(Fraction(sum(s for s, _ in picked), sum(n for _, n in picked)))
    means.sort()
    edges = []
    for percent in (Fraction(1, 40), Fraction(39, 40)):
        place = 1999 * percent
        whole = int(place)
        edges.append(means[whole] + (means[whole + 1] - means[whole]) * (place - whole))
    return rows, skipped, ends, edges, len(groups)


@pytest.mark.parametrize("direction", ["long", "short"])
@pytest.mark.parametrize("seed", range(3))
def test_total_equals_a_plain_recount(direction, seed):
    rng, sign = Random(f"pooled-{seed}"), 1 if direction == "long" else -1
    total, periods, separate = Sample(), [], []
    for part, days in enumerate((24, 21, 30)):
        candles = walk(rng, days)
        picks = chosen(rng, days)
        picks[3] = (*picks[3][:2], 0)
        series, rows, period = market(candles)
        result = made(series, rows, picks, direction=direction)
        # The synthetic periods share their first date, so later ones are moved to their own days.
        value = sample(result, rows, period)
        first = period.start_us // 86_400_000_000
        value.days = {day - first + 100 * part: cluster for day, cluster in value.days.items()}
        total.add(value)
        identity = named(
            "hypothesis-comparison", PROFILE, "synthetic", 300, period.start_us, period.end_us
        )
        periods.append((100 * part, candles, picks, identity))
        separate.append(compare(result, rows, period))
    answer = describe(total, "the-whole-request")
    rows, skipped, ends, edges, days = plain(periods, sign, "the-whole-request")

    assert answer["entries"] == sum(len(p[2]) for p in periods)
    assert (answer["compared"], answer["days"]) == (len(rows), days)
    assert answer["excluded"] == {
        "no_stop_distance": skipped["stop"],
        "few_random_candles": skipped["few"],
    }
    for group in ("setup", "random"):
        assert answer[group]["terminal"] == {state: ends[group][state] for state in OUTCOMES}
        assert answer[group]["reached_share"]["numerator"] == ends[group]["reached"]
    mean = Fraction(sum(row[1] for row in rows), len(rows))
    assert D(answer["difference_pp"]) == round(D(mean.numerator) / D(mean.denominator), 12)
    for name, edge in zip(("low", "high"), edges):
        assert abs(Fraction(D(answer[f"difference_ci_{name}_pp"])) - edge) <= Fraction(1, 10**12)
    for name, values, digits in (
        ("target_distance", [Fraction(r[2], 10**5) for r in rows], 9),
        ("stop_distance", [Fraction(r[3], 10**5) for r in rows], 9),
        ("target_to_stop", [Fraction(r[2], r[3]) for r in rows], 4),
    ):
        middle = median(values)
        assert abs(Fraction(D(answer["median_" + name])) - middle) <= Fraction(1, 2 * 10**digits)
    # Entries weigh the same whatever their period; the periods themselves are not averaged.
    weighed = sum(Fraction(D(s["difference_pp"])) * s["compared"] for s in separate) / len(rows)
    assert abs(weighed - mean) < Fraction(1, 10**9)
    simple = sum(Fraction(D(s["difference_pp"])) for s in separate) / len(separate)
    assert abs(simple - mean) > Fraction(1, 10**6)


def test_one_period_is_its_own_total():
    rng = Random("one")
    series, rows, period = market(walk(rng, 32))
    result = made(series, rows, chosen(rng, 32))
    total = Sample()
    total.add(sample(result, rows, period))
    alone, same = compare(result, rows, period), describe(total, period_identity(result, period))
    assert json.dumps(same, sort_keys=True) == json.dumps(alone, sort_keys=True)
    other = describe(total, "another request")
    edges = {"difference_ci_low_pp", "difference_ci_high_pp"}
    assert {k for k in alone if alone[k] != other[k]} == edges


def test_a_day_shared_by_two_periods_stays_one_day():
    rng = Random("shared")
    series, rows, period = market(walk(rng, 20))
    result = made(series, rows, chosen(rng, 20))
    total = Sample()
    middle = period.start_us + 10 * 86_400_000_000
    for part in (TimeRange(period.start_us, middle), TimeRange(middle, period.end_us), period):
        total.add(sample(result, rows, part))
    assert len(total.days) == 20
