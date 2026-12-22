"""Availability-cut differential checks with a fixed-seed independent reference."""

from random import Random

import pytest

from liqva.domain.hypothesis import evaluate
from liqva.domain.hypothesis_types import HypothesisSpec
from tests.unit.hypothesis_reference import candle, reference
from tests.unit.test_hypothesis import (
    BASE,
    FORM,
    IDLE,
    INVALID,
    REJECTION,
    RETURN,
    STEP,
    TARGET,
    sample,
)


def normalized(result, direction):
    origins = {
        event.candidate: event.event_time_us for event in result.events if event.previous is None
    }
    all_events = []
    for e in result.events:
        t = e.target
        target = (
            (t.price if direction == "long" else -t.price, t.pivot_us, t.available_at_us)
            if t
            else None
        )
        all_events.append(
            (
                origins[e.candidate],
                e.previous,
                e.state,
                e.reason,
                e.event_time_us,
                e.decision_us,
                e.deadline_us,
                target,
            )
        )
    return all_events, {origins[c.candidate]: (c.phase, c.deadline_us) for c in result.censored}


def generated(rng, n):
    candles, price = [], 102
    for _ in range(n):
        price = max(75, min(125, price + rng.randint(-7, 7)))
        close = price + rng.randint(-3, 3)
        candles.append(
            (
                price,
                max(price, close) + rng.randrange(5),
                min(price, close) - rng.randrange(5),
                close,
            )
        )
    return candles


def fixture(seed):
    rng = Random(220_026_122 + seed)
    n = rng.randrange(16, 30)
    candles = generated(rng, n)
    insert = rng.randrange(0, n - 8)
    candles[insert : insert + 6] = FORM + [RETURN, REJECTION, rng.choice([IDLE, TARGET, INVALID])]
    delays = {}
    prev = 0
    late = seed % 4 < 2  # both directions
    if late:
        candles[insert + 5] = rng.choice([TARGET, INVALID, (102, 120, 98, 99)])
    for i in range(n):
        # Monotone releases, exact ties and non-aligned release instants.
        lag = rng.choice([0, 0, 0, STEP // 3, STEP, 2 * STEP])
        if late and i == insert + 4:
            lag = STEP + rng.choice([0, STEP // 3])
        elif late and i == insert + 5:
            # Closed no later than the decision, released with it or after it.
            lag = rng.choice([STEP // 3, STEP, 2 * STEP])
        prev = max(prev, (i + 1) * STEP + lag)
        delays[i] = prev - (i + 1) * STEP
    direction = "short" if seed % 2 else "long"
    series, rows = sample(
        candles,
        direction=direction,
        gaps={rng.randrange(1, n - 1)},
        bad={rng.randrange(1, n - 1)},
        delays=delays,
    )
    spec = HypothesisSpec(
        direction=direction,
        return_bars=rng.randrange(3 if late else 1, 9),
        rejection_bars=rng.randrange(3 if late else 1, 7),
        target_bars=rng.randrange(3 if late else 1, 8),
        swing_left=1 if late else rng.randrange(1, 4),
        swing_right=1 if late else rng.randrange(1, 4),
        target_max_age_us=rng.choice([0, 2 * STEP, 10 * STEP, 86_400_000_000]),
        wick_numerator=rng.randrange(4),
        wick_denominator=3,
    )
    return series, rows, spec


@pytest.mark.parametrize("block", range(16))
def test_slow_asof_oracle_and_every_physical_prefix(block):
    for seed in range(32 * block, 32 * (block + 1)):
        series, rows, spec = fixture(seed)
        full = evaluate(spec, series, rows, as_of_us=rows[-1].available_at_us)
        ref_rows = [candle(row, spec.direction) for row in rows]
        for i, last in enumerate(rows, 1):
            if i < len(rows) and rows[i].available_at_us == last.available_at_us:
                continue
            data = ref_rows[:i]
            expected, pending = reference(data, data, spec)
            partial = evaluate(spec, series, rows[:i], as_of_us=last.available_at_us)
            actual, open_phases = normalized(partial, spec.direction)
            assert sorted(actual, key=lambda e: e[0]) == expected, (seed, i)
            assert open_phases == pending, (seed, i)
            assert partial.events == tuple(
                e for e in full.events if e.decision_us <= last.available_at_us
            ), (seed, i)
        assert all(e.decision_us <= full.as_of_us for e in full.events)


def test_generated_rows_cover_bars_closed_before_the_decision():
    seen = {"long": set(), "short": set()}
    for seed in range(512):
        series, rows, spec = fixture(seed)
        result = evaluate(spec, series, rows, as_of_us=rows[-1].available_at_us)
        tracked = {}
        for e in result.events:
            if e.state == "tracking":
                tracked[e.candidate] = e.decision_us
            elif e.candidate in tracked:
                bar, decision = e.inputs[0], tracked[e.candidate]
                if bar.end_us <= decision:
                    seen[spec.direction].add(e.reason)
                if e.state == "reached":
                    assert bar.start_us >= decision
    for reasons in seen.values():
        assert {"target_before_decision", "target_and_invalidation"} <= reasons


@pytest.mark.parametrize("seed", range(16))
def test_price_reflection_preserves_transitions(seed):
    candles = FORM + [RETURN, REJECTION, TARGET] + generated(Random(seed), 30)
    traces = []
    for direction in ("long", "short"):
        series, rows = sample(candles, direction=direction, delays={3: STEP}, gaps={16}, bad={21})
        spec = HypothesisSpec(direction=direction, swing_left=1, swing_right=1)
        result = evaluate(spec, series, rows, as_of_us=BASE + len(candles) * STEP)
        events, pending = normalized(result, direction)
        traces.append(([(e[:-1], (e[-1][1:] if e[-1] else None)) for e in events], pending))
    assert traces[0] == traces[1]


@pytest.mark.parametrize("seed", range(32))
def test_two_clocks_match_reference_at_every_release(seed):
    rng = Random(22_122_026 + seed)
    direction = "short" if seed % 2 else "long"
    candles = [FORM[i // 12] for i in range(36)] + [RETURN, REJECTION, TARGET] + generated(rng, 21)
    hours = []
    for start in range(0, len(candles), 12):
        group = candles[start : start + 12]
        hours.append(
            (group[0][0], max(b[1] for b in group), min(b[2] for b in group), group[-1][3])
        )
    obs, rows = sample(
        candles,
        direction=direction,
        gaps={rng.randrange(40, 60)},
        bad={rng.randrange(40, 60)},
        delays={36: STEP // 2, 50: STEP},
    )
    zone, zrows = sample(
        hours, direction=direction, tf=3600, delays={2: rng.choice([0, STEP // 3, STEP, 2 * STEP])}
    )
    spec = HypothesisSpec(direction=direction, zone_tf_s=3600, swing_left=1, swing_right=1)
    zr, ob = [candle(r, direction) for r in zrows], [candle(r, direction) for r in rows]
    full = evaluate(
        spec, obs, rows, zone_series=zone, zone_bars=zrows, as_of_us=max(r.release for r in zr + ob)
    )
    for t in sorted({r.release for r in zr + ob}):
        expected, pending = reference(
            [r for r in zr if r.release <= t], [r for r in ob if r.release <= t], spec
        )
        partial = evaluate(spec, obs, rows, zone_series=zone, zone_bars=zrows, as_of_us=t)
        actual, open_phases = normalized(partial, direction)
        assert sorted(actual, key=lambda e: e[0]) == expected
        assert open_phases == pending
        assert partial.events == tuple(e for e in full.events if e.decision_us <= t)
