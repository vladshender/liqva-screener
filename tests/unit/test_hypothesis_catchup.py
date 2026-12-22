from dataclasses import replace
from decimal import Decimal as D

import pytest

from liqva.domain.hypothesis import evaluate
from liqva.domain.hypothesis_types import HypothesisSpec
from tests.unit.test_hypothesis import (
    BASE,
    FORM,
    IDLE,
    INVALID,
    REJECTION,
    RETURN,
    STEP,
    TARGET,
    first,
    run,
    sample,
)


@pytest.mark.parametrize("direction", ["long", "short"])
@pytest.mark.parametrize(
    "tail,delay,state", [(TARGET, STEP // 2, "ambiguous"), (INVALID, STEP, "invalidated")]
)
def test_decision_boundary(direction, tail, delay, state):
    events = first(run(FORM + [RETURN, REJECTION, tail], direction=direction, delays={4: delay}))
    assert events[-1].state == state


@pytest.mark.parametrize("direction", ["long", "short"])
def test_formation_catchup_and_default_return_window(direction):
    assert (
        first(run(FORM + [INVALID], direction=direction, delays={2: STEP}))[-1].state
        == "invalidated"
    )
    assert (
        first(run(FORM + [RETURN], direction=direction, delays={2: STEP}, bad={3}))[-1].state
        == "unknown"
    )
    assert HypothesisSpec(zone_tf_s=3600).return_bars == 288
    assert HypothesisSpec(zone_tf_s=3600, return_bars=48).return_bars == 48


@pytest.mark.parametrize("direction", ["long", "short"])
@pytest.mark.parametrize("prefix", [[], [RETURN], [RETURN, REJECTION]])
def test_calendar_close_in_each_active_phase(direction, prefix):
    candles = FORM + prefix + [IDLE]
    series, rows = sample(candles, direction=direction, bad={len(candles) - 1})
    last = rows[-1].value
    rows[-1] = replace(
        rows[-1], value=replace(last, bar=replace(last.bar, reasons="declared_closed"))
    )
    result = evaluate(
        HypothesisSpec(direction=direction, swing_left=1, swing_right=1),
        series,
        rows,
        as_of_us=rows[-1].available_at_us,
    )
    assert first(result)[-1].state == "market_closed"


@pytest.mark.parametrize("direction", ["long", "short"])
def test_latest_equal_unbroken_level(direction):
    floor = (99, 100, 98, 99)
    peak = (111, 113, 109, 112)
    history = [floor, peak, floor, peak, floor]
    formation = [floor, (107, 110, 104, 108), FORM[2]]
    result = run(history + formation + [RETURN, (110, 111, 103, 111)], direction=direction)
    zone = next(
        e.candidate
        for e in result.events
        if e.previous is None and e.event_time_us == BASE + 6 * STEP
    )
    target = next(e.target for e in result.events if e.candidate == zone and e.state == "tracking")
    assert target.pivot_us == BASE + 3 * STEP


@pytest.mark.parametrize("direction", ["long", "short"])
def test_touch_known_at_decision_is_ignored(direction):
    # The next bar closes at T and is released with the rejection. It touches the level equally.
    history = FORM + [RETURN, REJECTION, TARGET]
    pending = run(history, direction=direction, delays={4: STEP})
    assert first(pending)[-1].state == "tracking"
    assert first(pending)[-1].decision_us == BASE + 6 * STEP
    assert pending.censored[0].phase == "tracking"
    # Tracking goes on: only a later touch reaches the target.
    events = first(run(history + [IDLE, TARGET], direction=direction, delays={4: STEP}))
    assert (events[-1].state, events[-1].event_time_us) == ("reached", BASE + 7 * STEP)
    invalid = first(run(history + [INVALID], direction=direction, delays={4: STEP}))
    assert (invalid[-1].state, invalid[-1].event_time_us) == ("invalidated", BASE + 6 * STEP)


@pytest.mark.parametrize("direction", ["long", "short"])
def test_bar_above_level_before_pivot_in_same_release_is_ignored(direction):
    # The pivot (112) follows a higher bar (130) of the same release, so its level is not breached.
    tail = [(110, 130, 105, 108), (106, 107, 104, 106), (108, 112, 105, 108), IDLE]
    release = 9 * STEP
    delays = {i: release - (i + 1) * STEP for i in range(4, 9)}
    events = first(run(FORM + [RETURN, REJECTION] + tail, direction=direction, delays=delays))
    assert events[-1].state == "tracking"
    assert events[-1].target.price == D(112 if direction == "long" else 88)


@pytest.mark.parametrize("direction", ["long", "short"])
@pytest.mark.parametrize(
    "bar,state,reason",
    [
        (TARGET, "ambiguous", "target_before_decision"),
        ((102, 120, 98, 99), "ambiguous", "target_and_invalidation"),
        (INVALID, "invalidated", "close_beyond_far"),
        (IDLE, "tracking", "swing_frozen"),
    ],
)
@pytest.mark.parametrize("early", [0, STEP // 2])
def test_bar_closed_before_decision_and_released_later(direction, bar, state, reason, early):
    # Decision at 6.0 (or 6.5), bar closed at 6.0, released at 7.0.
    result = run(
        FORM + [RETURN, REJECTION, bar], direction=direction, delays={4: STEP + early, 5: STEP}
    )
    event = first(result)[-1]
    assert (event.state, event.reason) == (state, reason)
    if state != "tracking":
        assert event.decision_us == BASE + 7 * STEP
        assert event.event_time_us == BASE + 5 * STEP


@pytest.mark.parametrize("direction", ["long", "short"])
def test_unusable_bar_closed_before_decision_stays_unknown(direction):
    delays = {4: STEP, 5: STEP}
    event = first(
        run(FORM + [RETURN, REJECTION, TARGET], direction=direction, delays=delays, bad={5})
    )[-1]
    assert (event.state, event.reason) == ("unknown", "declared_exclusion")
