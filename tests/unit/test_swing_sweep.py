"""Sweep setup: hand-made candles for every rule, then a literal reference on random rows."""

from collections import Counter
from dataclasses import replace
from decimal import Decimal as D
import json
from random import Random

import pytest

from liqva.domain.hypothesis import evaluate
from liqva.domain.hypothesis_types import _wire
from liqva.domain.setups.swing_sweep import SweepSpec
from tests.unit.hypothesis_reference import candle
from tests.unit.sweep_reference import reference
from tests.unit.test_hypothesis import BASE, STEP, sample
from tests.unit.test_hypothesis_oracle import generated

# Swing low 100 at bar 3 (Swing 1/1), known at the close of bar 4. Swing high 120 at bar 1; once
# a sweep follows, bar 4 becomes a nearer one at 108.
LEVEL = [
    (108, 110, 106, 108),
    (110, 120, 108, 112),
    (110, 112, 104, 106),
    (104, 106, 100, 104),
    (104, 108, 102, 106),
]
IDLE = (105, 107, 103, 105)
SWEEP = (101, 102, 98, 99)
BACK = (99, 104, 97, 102)
BELOW = (99, 100, 98, 99)
HIT = (104, 120, 103, 118)
STATES = ["await_sweep", "await_reclaim", "confirmed", "tracking"]


def run(tail, *, direction="long", options=None, before=LEVEL, **kwargs):
    series, rows = sample([*before, *tail], direction=direction, **kwargs)
    spec = SweepSpec(direction=direction, **({"swing_left": 1, "swing_right": 1} | (options or {})))
    return evaluate(spec, series, rows, as_of_us=rows[-1].available_at_us)


def of(result, pivot=3):
    """The events of the level formed at one bar."""
    key = next(
        e.candidate
        for e in result.events
        if e.previous is None and e.event_time_us == BASE + pivot * STEP
    )
    return [e for e in result.events if e.candidate == key]


def bar(event):
    return (event.event_time_us - BASE) // STEP


def oriented(direction, price):
    return D(str(price)) if direction == "long" else D(200) - D(str(price))


both = pytest.mark.parametrize("direction", ["long", "short"])


@both
@pytest.mark.parametrize(
    "tail,expected",
    [
        ([], STATES[:1]),
        ([IDLE], STATES[:1]),
        ([(104, 106, 100, 104)], STATES[:1]),  # A touch of the level is not a sweep.
        ([SWEEP], STATES[:2]),
        ([(101, 102, 98, 100)], STATES[:2]),  # A close at the level is not a return.
        ([(101, 106, "99.99999999", "100.00000001")], STATES),  # One candle does both.
        ([SWEEP, BACK], STATES),
        ([SWEEP, BELOW, BELOW, BACK], STATES),  # The third candle after the sweep.
        ([SWEEP, BELOW, BELOW, BELOW, BACK], [*STATES[:2], "expired"]),
        ([SWEEP, (99, 100, 60, 61)], STATES[:2]),  # Before the return only time ends it.
        ([SWEEP, BACK, HIT], [*STATES, "reached"]),
        ([SWEEP, BACK, (100, 103, 96, 97)], STATES),  # A close at the stop holds.
        ([SWEEP, BACK, (100, 103, 96, "96.99999999")], [*STATES, "invalidated"]),
        ([SWEEP, BACK, (100, 120, 95, 96)], [*STATES, "ambiguous"]),
    ],
)
def test_every_rule_by_hand(direction, tail, expected):
    events = of(run(tail, direction=direction))
    assert [e.state for e in events] == expected
    reason = {"expired": "not_reclaimed", "invalidated": "close_beyond_sweep"}
    if expected[-1] in reason:
        assert events[-1].reason == reason[expected[-1]]


@both
def test_evidence_names_the_level_the_stop_and_the_target(direction):
    # The deepest price between the sweep and the return is on the middle candle.
    result = run([SWEEP, (99, 100, 90, 95), BACK, HIT], direction=direction)
    formed, swept, back, tracking, reached = of(result)
    assert formed.level.price == oriented(direction, 100)
    assert formed.level.pivot_us == formed.event_time_us == BASE + 3 * STEP
    assert (formed.reason, formed.decision_us) == ("swing_confirmed", BASE + 5 * STEP)
    assert formed.zone is None and formed.stop is None and swept.stop is None
    assert [bar(e) for e in (swept, back, tracking, reached)] == [5, 7, 7, 8]
    assert back.stop == tracking.stop == reached.stop == oriented(direction, 90)
    assert tracking.target.price == reached.target.price == oriented(direction, 108)
    assert tracking.inputs[0].prices.close == oriented(direction, 102)
    # Fields of this setup are written only where they exist.
    wire = [json.loads(json.dumps(_wire(e.payload()))) for e in of(result)]
    assert ["level" in e for e in wire] == [True, False, False, False, False]
    assert ["stop" in e for e in wire] == [False, False, True, True, True]
    assert not any("merged_into" in e for e in wire)


@both
def test_sweep_window_last_candle_and_deadline(direction):
    options = {"sweep_bars": 2}
    assert of(run([IDLE, SWEEP], direction=direction, options=options))[-1].state == STATES[1]
    late = of(run([IDLE, IDLE, SWEEP], direction=direction, options=options))[-1]
    assert (late.state, late.reason, bar(late)) == ("expired", "not_swept", 7)
    assert late.decision_us == late.deadline_us
    # The last allowed candle released at the deadline is late as well.
    slow = run([IDLE, SWEEP], direction=direction, options=options, delays={6: STEP})
    assert of(slow)[-1].reason == "not_swept"


def test_usual_windows_depend_on_the_level_timeframe():
    five, hour = SweepSpec(), SweepSpec(zone_tf_s=3600)
    assert (five.sweep_bars, five.reclaim_bars, five.target_bars) == (288, 3, 96)
    assert (hour.sweep_bars, hour.reclaim_bars, hour.target_bars) == (288, 12, 96)
    assert SweepSpec(zone_tf_s=3600, reclaim_bars=3).reclaim_bars == 3
    for bad in (
        {"sweep_bars": 0},
        {"reclaim_bars": True},
        {"version": "swing-sweep-reclaim-v2"},
        {"zone_tf_s": 86400},
        {"observation_tf_s": 900},
    ):
        with pytest.raises(ValueError):
            SweepSpec(**bad)


@both
def test_return_is_counted_from_the_sweep_candle_when_it_arrives_late(direction):
    # The sweep (5) is known in the middle of candle 6, which already closes back.
    delays = {5: STEP // 5}
    events = of(run([SWEEP, BACK, HIT], direction=direction, delays=delays))
    assert [(e.state, bar(e)) for e in events[1:]] == [
        ("await_reclaim", 5),
        ("confirmed", 6),
        ("tracking", 6),
        ("reached", 7),
    ]
    assert events[1].decision_us == BASE + 6 * STEP + STEP // 5
    # The window did not move: the fourth candle after the sweep is still too late.
    tail = [SWEEP, BELOW, BELOW, BELOW, BACK]
    assert of(run(tail, direction=direction, delays=delays))[-1].reason == "not_reclaimed"


@both
@pytest.mark.parametrize(
    "delay,touch,state",
    [
        (0, SWEEP, "await_reclaim"),
        (STEP // 5, SWEEP, "invalidated"),  # Known in the middle of the candle that takes it.
        (STEP, SWEEP, "invalidated"),  # Taken by a candle released together with the level.
        (STEP // 5, (101, 104, 98, 103), "invalidated"),  # The close back does not matter.
        (STEP // 5, (104, 106, 100, 104), "await_sweep"),
    ],
)
def test_level_taken_before_it_was_known(direction, delay, touch, state):
    event = of(run([touch], direction=direction, delays={4: delay}))[-1]
    assert event.state == state
    if state == "invalidated":
        assert event.reason == "taken_before_known" and event.stop is None


@both
def test_entry_uses_the_last_close_known_at_the_decision(direction):
    # The return (6) and the next candle (7) are released together.
    events = of(
        run([SWEEP, BACK, (102, 118, 101, 117), IDLE], direction=direction, delays={6: STEP})
    )
    tracking = events[-1]
    assert (tracking.state, bar(tracking)) == ("tracking", 7)
    assert tracking.inputs[0].prices.close == oriented(direction, 117)
    # A close beyond the stop in the same release leaves no entry.
    broken = of(run([SWEEP, BACK, (102, 103, 90, 91)], direction=direction, delays={6: STEP}))[-1]
    assert (broken.previous, broken.state) == ("confirmed", "invalidated")


@both
def test_target_touched_before_the_decision_is_not_a_result(direction):
    # The return (6) is known at 8.0; candle 7 closes then and is released at 9.0.
    delays = {6: STEP, 7: STEP}
    event = of(run([SWEEP, BACK, HIT], direction=direction, delays=delays))[-1]
    assert (event.state, event.reason) == ("ambiguous", "target_before_decision")


# A second, higher level: Swing low 101 at bar 6, known at the close of bar 7.
SECOND = [(106, 109, 103, 108), (103, 105, 101, 104), (104, 109, 103, 107)]


@both
def test_levels_returned_by_one_decision_share_one_entry(direction):
    tail = [*SECOND, (102, 103, "100.5", "100.8"), (100, 101, 96, 99), BACK, HIT]
    result = run(tail, direction=direction)
    low, high = of(result), of(result, 6)
    # The higher level was taken one candle earlier; both return on candle 10.
    assert [bar(e) for e in low[1:3]] == [9, 10] and [bar(e) for e in high[1:3]] == [8, 10]
    assert [e.state for e in low] == [*STATES, "reached"]
    assert [e.state for e in high] == [*STATES[:3], "merged"]
    assert high[-1].merged_into == low[0].candidate and high[-1].reason == "entry_shared"
    assert high[-1].decision_us == low[3].decision_us
    assert low[3].stop == oriented(direction, 96)
    summary = result.summary()
    assert (summary.reached_state["tracking"], summary.terminal["merged"]) == (1, 1)
    assert sum(summary.terminal.values()) == summary.candidates


@both
def test_shared_stop_is_the_farthest_of_all_and_equal_levels_prefer_the_latest(direction):
    equal = [(106, 109, 103, 108), (103, 105, 100, 104), (104, 109, 103, 107)]
    result = run([*equal, (101, 103, 98, 102)], direction=direction)
    assert of(result, 6)[-1].state == "tracking" and of(result)[-1].state == "merged"
    # Released together: the higher level returns first, the lower one dips deeper later.
    tail = [*SECOND, ("101.5", 104, "100.5", 103), (101, 104, 94, 102), IDLE]
    result = run(tail, direction=direction, delays={8: STEP})
    low, high = of(result), of(result, 6)
    assert [bar(e) for e in (low[2], high[2])] == [9, 8]
    assert (low[3].state, high[3].state) == ("tracking", "merged")
    assert (low[3].stop, high[3].stop) == (oriented(direction, 94), oriented(direction, "100.5"))


@both
def test_separate_decisions_keep_separate_entries(direction):
    tail = [*SECOND, (102, 104, "100.5", 103), (101, 104, 98, 102)]
    result = run(tail, direction=direction)
    assert [of(result)[-1].state, of(result, 6)[-1].state] == ["tracking", "tracking"]


@both
@pytest.mark.parametrize("prefix", [[], [SWEEP], [SWEEP, BACK]])
def test_gap_exclusion_and_closure_in_every_step(direction, prefix):
    at = len(LEVEL) + len(prefix)
    gap = of(run([*prefix, IDLE, IDLE], direction=direction, gaps={at}))[-1]
    assert (gap.state, gap.reason) == ("unknown", "missing_slot")
    out = of(run([*prefix, IDLE], direction=direction, bad={at}))[-1]
    assert (out.state, out.reason) == ("unknown", "declared_exclusion")
    series, rows = sample([*LEVEL, *prefix, IDLE], direction=direction, bad={at})
    closed = replace(rows[-1].value.bar, reasons="declared_closed")
    rows[-1] = replace(rows[-1], value=replace(rows[-1].value, bar=closed))
    spec = SweepSpec(direction=direction, swing_left=1, swing_right=1)
    result = evaluate(spec, series, rows, as_of_us=rows[-1].available_at_us)
    assert of(result)[-1].state == "market_closed"


def test_no_target_and_target_deadline():
    # The only Swing high is already broken by the candle that returns.
    broken = of(run([SWEEP, (99, 121, 97, 102)]))[-1]
    assert (broken.state, broken.reason) == ("no_target", "no_qualifying_swing")
    late = of(run([SWEEP, BACK, IDLE, IDLE, HIT], options={"target_bars": 2}))[-1]
    assert (late.state, late.reason) == ("expired", "window_expired")


# ---- a literal reference on random rows


def normalized(result, direction):
    origins = {e.candidate: e.event_time_us for e in result.events if e.previous is None}

    def price(value):
        return value if value is None or direction == "long" else -value

    events = [
        (
            origins[e.candidate],
            e.previous,
            e.state,
            e.reason,
            e.event_time_us,
            e.decision_us,
            e.deadline_us,
            (price(e.target.price), e.target.pivot_us, e.target.available_at_us)
            if e.target
            else None,
            price(e.stop),
            origins[e.merged_into] if e.merged_into else None,
        )
        for e in result.events
    ]
    return events, {origins[c.candidate]: (c.phase, c.deadline_us) for c in result.censored}


def ordered(events):
    rank = {state: i for i, state in enumerate(STATES)}
    return sorted(events, key=lambda e: (e[0], e[5], rank.get(e[2], 9)))


def fixture(seed):
    rng = Random(22_122_600 + seed)
    n = rng.randrange(24, 44)
    candles = generated(rng, n)
    delays, previous = {}, 0
    for i in range(n):
        lag = rng.choice([0, 0, 0, STEP // 5, STEP, 2 * STEP]) if seed % 3 else 0
        previous = max(previous, (i + 1) * STEP + lag)
        delays[i] = previous - (i + 1) * STEP
    direction = "short" if seed % 2 else "long"
    trouble = [{rng.randrange(1, n - 1)}, {rng.randrange(1, n - 1)}] if seed % 4 else [set(), set()]
    series, rows = sample(
        candles, direction=direction, delays=delays, gaps=trouble[0], bad=trouble[1]
    )
    spec = SweepSpec(
        direction=direction,
        sweep_bars=rng.randrange(1, 16),
        reclaim_bars=rng.randrange(1, 6),
        target_bars=rng.randrange(1, 12),
        swing_left=rng.randrange(1, 3),
        swing_right=rng.randrange(1, 3),
        target_max_age_us=rng.choice([0, 4 * STEP, 86_400_000_000]),
    )
    return series, rows, spec


@pytest.mark.parametrize("block", range(8))
def test_reference_at_every_release_and_no_rewritten_past(block):
    for seed in range(24 * block, 24 * (block + 1)):
        series, rows, spec = fixture(seed)
        full = evaluate(spec, series, rows, as_of_us=rows[-1].available_at_us)
        data = [candle(row, spec.direction) for row in rows]
        for i, last in enumerate(rows, 1):
            if i < len(rows) and rows[i].available_at_us == last.available_at_us:
                continue
            expected, pending = reference(data[:i], data[:i], spec)
            partial = evaluate(spec, series, rows[:i], as_of_us=last.available_at_us)
            actual, phases = normalized(partial, spec.direction)
            assert ordered(actual) == ordered(expected), (seed, i)
            assert phases == pending, (seed, i)
            # Later candles, whatever they are, do not change what was already decided.
            assert partial.events == tuple(
                e for e in full.events if e.decision_us <= last.available_at_us
            ), (seed, i)


def test_random_rows_reach_every_state_and_reason():
    seen = Counter()
    for seed in range(384):
        series, rows, spec = fixture(seed)
        result = evaluate(spec, series, rows, as_of_us=rows[-1].available_at_us)
        seen.update((spec.direction, e.state) for e in result.events)
        seen.update((spec.direction, e.reason) for e in result.events)
        assert sum(result.summary().terminal.values()) == result.summary().candidates
    for direction in ("long", "short"):
        for name in (
            "merged",
            "reached",
            "ambiguous",
            "no_target",
            "taken_before_known",
            "not_swept",
            "not_reclaimed",
            "close_beyond_sweep",
            "window_expired",
            "missing_slot",
        ):
            assert seen[direction, name], (direction, name)


@pytest.mark.parametrize("seed", range(24))
def test_price_reflection_mirrors_every_event(seed):
    rng = Random(seed)
    candles = generated(rng, 60)
    traces = []
    for direction in ("long", "short"):
        series, rows = sample(candles, direction=direction, delays={9: STEP}, gaps={33}, bad={47})
        spec = SweepSpec(direction=direction, swing_left=1, swing_right=1)
        result = evaluate(spec, series, rows, as_of_us=rows[-1].available_at_us)
        events, pending = normalized(result, direction)
        traces.append(([(*e[:7], e[7] and e[7][1:], e[9]) for e in events], pending))
    assert traces[0] == traces[1]


@pytest.mark.parametrize("seed", range(24))
def test_hourly_levels_match_the_reference_at_every_release(seed):
    rng = Random(9_000 + seed)
    direction = "short" if seed % 2 else "long"
    candles = generated(rng, 144)
    hours = []
    for start in range(0, len(candles), 12):
        group = candles[start : start + 12]
        hours.append(
            (group[0][0], max(b[1] for b in group), min(b[2] for b in group), group[-1][3])
        )
    obs, rows = sample(candles, direction=direction, gaps={130}, delays={50: STEP // 2, 90: STEP})
    lags = {i: rng.choice([0, 0, STEP // 5, STEP]) for i in range(len(hours))}
    zone, zrows = sample(hours, direction=direction, tf=3600, delays=lags)
    spec = SweepSpec(direction=direction, zone_tf_s=3600, swing_left=1, swing_right=1)
    levels, bars = [candle(r, direction) for r in zrows], [candle(r, direction) for r in rows]
    stream = {"zone_series": zone, "zone_bars": zrows}
    end = max(r.release for r in levels + bars)
    full = evaluate(spec, obs, rows, as_of_us=end, **stream)
    for t in sorted({r.release for r in levels + bars}):
        expected, pending = reference(
            [r for r in levels if r.release <= t], [r for r in bars if r.release <= t], spec
        )
        partial = evaluate(spec, obs, rows, as_of_us=t, **stream)
        actual, phases = normalized(partial, direction)
        assert ordered(actual) == ordered(expected), t
        assert phases == pending
        assert partial.events == tuple(e for e in full.events if e.decision_us <= t)
