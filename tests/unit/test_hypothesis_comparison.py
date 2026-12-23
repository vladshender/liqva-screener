"""Entries against random candles: a hand-made case, the shared exit rules, null and pattern."""

from collections import Counter
from decimal import Decimal as D
from random import Random

import pytest

from liqva.domain.completed_bars import CompletedBar, QualityPolicy, QualitySpan
from liqva.domain.features import FX_STUDY_QUALITY, BarRecord, BarSeriesRef
from liqva.domain.hypothesis import evaluate
from liqva.domain.hypothesis_comparison import DAY, HOUR, LIMITS, Market, compare, entries
from liqva.domain.hypothesis_types import (
    Censored,
    HypothesisResult,
    HypothesisSpec,
    InputBar,
    Target,
    Transition,
)
from liqva.domain.indicators import Bar
from liqva.domain.setups.swing_sweep import SweepSpec
from liqva.domain.v2 import TimeRange
from tests.unit.test_hypothesis import BASE, FORM, REJECTION, RETURN, SOURCE, STEP, run
from tests.unit.test_hypothesis_oracle import fixture as fvg_fixture
from tests.unit.test_swing_sweep import fixture as sweep_fixture


def market(candles):
    """Complete candles in points of 0.00001, one release per candle."""
    whole = TimeRange(BASE, BASE + len(candles) * STEP)
    quality = QualityPolicy(FX_STUDY_QUALITY, (QualitySpan(whole, "complete", "synthetic-v1"),))
    series = BarSeriesRef(SOURCE, 300, 0, "bar-config2_test", quality)
    rows = []
    for i, prices in enumerate(candles):
        start = BASE + i * STEP
        bar = Bar(start, start + STEP, "complete", "", *(D(p).scaleb(-5) for p in prices))
        value = CompletedBar(bar, None, None, None, BASE, False, start + STEP, None)
        rows.append(BarRecord(series, value))
    return series, rows, whole


def made(series, rows, picks, *, direction="long", target_bars=96, outcomes=None):
    """A result whose entries are chosen by the test; exits follow the shared rules."""
    spec = SweepSpec(direction=direction, target_bars=target_bars)
    sign = 1 if direction == "long" else -1
    empty = HypothesisResult(spec, "source", (series,), rows[-1].available_at_us, (), ())
    follow = Market(empty, rows)
    events, censored = [], []
    for n, (index, reward, risk) in enumerate(picks):
        row, key = rows[index], f"entry-{n}"
        close = row.value.bar.close
        target = Target(close + sign * D(reward).scaleb(-5), 0, 0, ())
        stop = close - sign * D(risk).scaleb(-5)
        common = {"target": target, "stop": stop}
        proof = (InputBar.observation(row),)
        times = (row.event_time_us, row.available_at_us, None)
        events.append(
            Transition(key, "confirmed", "tracking", "swing_frozen", *times, proof, **common)
        )
        state = outcomes[n] if outcomes else follow.outcome(index, reward * 1000, risk * 1000)
        if state == "censored":
            censored.append(Censored(key, "tracking", 0))
        else:
            events.append(Transition(key, "tracking", state, "x", *times, proof, **common))
    return HypothesisResult(
        spec, "source", (series,), empty.as_of_us, tuple(events), tuple(censored)
    )


@pytest.mark.parametrize("direction", ["long", "short"])
def test_known_difference_by_hand(direction):
    # Flat except one candle per day, in a different hour each day, that closes 100 points lower.
    # The next candle returns: the distance of 90 points is covered only from that close.
    days, level = 24, 20_000
    candles, picks = [], []
    for day in range(days):
        at = day * 288 + day * 12 + 5
        while len(candles) < at:
            candles.append((level, level + 10, level - 10, level))
        candles.append((level, level, level - 110, level - 100))
        opening = level - 100
        if day % 4 == 0:  # Every fourth entry breaks its stop and the level stays there.
            level -= 300
        candles.append((opening, max(opening, level), min(opening, level), level))
        picks.append((at, 90, 60 if day % 2 else 120))
    candles += [(level, level + 10, level - 10, level)] * (days * 288 - len(candles))
    picks.append((100, 90, 0))  # No room for a stop.
    if direction == "short":
        candles = [
            (40_000 - o, 40_000 - low, 40_000 - high, 40_000 - c) for o, high, low, c in candles
        ]
    series, rows, period = market(candles)
    value = compare(made(series, rows, picks, direction=direction), rows, period)
    assert (value["entries"], value["compared"], value["days"]) == (25, 24, 24)
    assert value["excluded"] == {"no_stop_distance": 1, "few_random_candles": 0}
    assert value["setup"]["reached_share"] == {"numerator": 18, "denominator": 24}
    assert value["random"]["reached_share"] == {"numerator": 0, "denominator": 2400}
    assert value["difference_pp"] == "75.000000000000"
    assert value["difference_ci_low_pp"] is value["difference_ci_high_pp"] is None
    assert value["difference_ci_reason"] == "insufficient_days"
    assert (value["setup"]["terminal"]["invalidated"], value["limits"]) == (6, LIMITS)
    assert sum(value["random"]["terminal"].values()) == 2400
    assert value["median_target_distance"] == "0.000900000"
    assert value["median_stop_distance"] == "0.000900000"  # Between 0.60 and 1.20.
    assert value["median_target_to_stop"] == "1.1250"  # Between 90/60 and 90/120.


def test_scarce_hours_and_no_entries():
    # Nine days have 108 candles of an hour; an entry needs a hundred besides its own.
    series, rows, period = market([(20_000, 20_010, 19_990, 20_000)] * (9 * 288))
    result = made(series, rows, [(40, 50, 50)])
    for closed, few in ((7, 0), (8, 1)):
        end = TimeRange(period.start_us, period.end_us - DAY + (4 * 12 - closed) * STEP)
        value = compare(result, rows, end)
        assert value["excluded"]["few_random_candles"] == few
        assert value["random"]["reached_share"]["denominator"] == 100 * (1 - few)
    assert value["excluded"]["few_random_candles"] == 1 and value["compared"] == 0
    for key in ("difference_pp", "median_target_distance", "median_target_to_stop"):
        assert value[key] is None
    assert compare(made(series, rows, []), rows, period)["entries"] == 0


def test_fvg_stop_is_the_far_edge_of_its_zone():
    entry = entries(run(FORM + [RETURN, REJECTION]))[0]
    # Entry 106, target 120, far edge 100.
    assert (entry.reward, entry.risk, entry.outcome) == (14 * 10**8, 6 * 10**8, "censored")
    short = entries(run(FORM + [RETURN, REJECTION], direction="short"))[0]
    assert (short.reward, short.risk) == (entry.reward, entry.risk)


@pytest.mark.parametrize("fixture,size", [(fvg_fixture, 512), (sweep_fixture, 384)])
def test_exit_rules_equal_the_mechanism(fixture, size):
    """Gaps, exclusions, late releases and deadlines included: the same entry ends the same."""
    seen = Counter()
    for seed in range(size):
        series, rows, spec = fixture(seed)
        result = evaluate(spec, series, rows, as_of_us=rows[-1].available_at_us)
        follow = Market(result, rows)
        place = {bar[0]: i for i, bar in enumerate(follow.bars)}
        for entry in entries(result):
            state = follow.outcome(place[entry.bar_us], entry.reward, entry.risk)
            assert state == entry.outcome, (seed, entry)
            seen[state] += 1
    assert {"reached", "invalidated", "ambiguous", "expired", "unknown", "censored"} <= set(seen)


def test_closed_market_ends_a_random_entry():
    series, rows, _ = market([(20_000, 20_010, 19_990, 20_000)] * 4)
    follow = Market(made(series, rows, []), rows)
    follow.bars[2] = (*follow.bars[2][:3], "market_closed", 0, 0)
    assert follow.outcome(0, 50_000, 50_000) == "market_closed"


def test_random_candles_share_the_hour_and_the_period():
    candles = [(20_000, 20_010, 19_990, 20_000)] * (3 * 288)
    series, rows, whole = market(candles)
    result = made(series, rows, [])
    period = TimeRange(whole.start_us + DAY, whole.end_us - DAY)
    pools = Market(result, rows).pools(period)
    assert {hour: len(pool) for hour, pool in pools.items()} == dict.fromkeys(range(24), 12)
    for hour, pool in pools.items():
        for start, i in pool.items():
            assert rows[i].event_time_us == start
            assert start // HOUR % 24 == hour
            assert period.start_us <= start < period.end_us


def walk(rng, days, bias=None):
    """A symmetric walk; `bias` gives extra points to the candles after chosen ones."""
    price, candles = 110_000, []
    for i in range(days * 288):
        opening = price
        price += rng.randint(-20, 20) + (bias or {}).get(i, 0)
        candles.append(
            (
                opening,
                max(opening, price) + rng.randrange(5),
                min(opening, price) - rng.randrange(5),
                price,
            )
        )
    return candles


def chosen(rng, days):
    places = sorted(rng.sample(range(10, days * 288 - 110), days * 6))
    return [(i, rng.randrange(30, 90), rng.randrange(30, 60)) for i in places]


def interval(value):
    return D(value["difference_ci_low_pp"]), D(value["difference_ci_high_pp"])


@pytest.mark.parametrize("direction", ["long", "short"])
def test_random_walk_covers_zero_in_most_repeats(direction):
    covered = 0
    for seed in range(10):
        rng = Random(f"null-{direction}-{seed}")
        series, rows, period = market(walk(rng, 32))
        value = compare(made(series, rows, chosen(rng, 32), direction=direction), rows, period)
        low, high = interval(value)
        assert value["compared"] == 192 and low < D(value["difference_pp"]) < high
        covered += low <= 0 <= high
    assert covered >= 8


def test_added_pattern_gives_a_positive_difference_and_repeats_exactly():
    rng = Random("pattern")
    picks = chosen(rng, 32)
    bias = {i + k: 8 for i, _, _ in picks for k in range(1, 7)}
    series, rows, period = market(walk(rng, 32, bias))
    result = made(series, rows, picks)
    value = compare(result, rows, period)
    assert D(value["difference_pp"]) > 10 and interval(value)[0] > 0
    assert compare(result, rows, period) == value
    shares = [value[k]["reached_share"] for k in ("setup", "random")]
    points = [D(100) * s["numerator"] / s["denominator"] for s in shares]
    assert abs(points[0] - points[1] - D(value["difference_pp"])) < D("1e-11")
    # Another period is another draw.
    other = compare(result, rows, TimeRange(period.start_us, period.end_us - DAY))
    assert other["random"] != value["random"]


def test_policies_the_comparison_does_not_follow_are_refused():
    series, rows, period = market([(20_000, 20_010, 19_990, 20_000)] * 4)
    spec = HypothesisSpec(target_hit_inclusive=False)
    result = HypothesisResult(spec, "source", (series,), rows[-1].available_at_us, (), ())
    with pytest.raises(ValueError, match="unsupported_comparison_policy"):
        compare(result, rows, period)
