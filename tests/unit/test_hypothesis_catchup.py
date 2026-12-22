import pytest

from liqva.domain.hypothesis_types import HypothesisSpec
from tests.unit.test_hypothesis import FORM, INVALID, REJECTION, RETURN, STEP, TARGET, first, run


@pytest.mark.parametrize("direction", ["long", "short"])
@pytest.mark.parametrize(
    "tail,delay,state", [(TARGET, STEP // 2, "ambiguous"), (INVALID, STEP, "invalidated")]
)
def test_decision_boundary(direction, tail, delay, state):
    events = first(run(FORM + [RETURN, REJECTION, tail], direction=direction, delays={4: delay}))
    assert events[-1].state == state


@pytest.mark.parametrize("direction", ["long", "short"])
def test_formation_catchup_and_equal_touch(direction):
    assert (
        first(run(FORM + [INVALID], direction=direction, delays={2: STEP}))[-1].state
        == "invalidated"
    )
    assert (
        first(run(FORM + [RETURN], direction=direction, delays={2: STEP}, bad={3}))[-1].state
        == "unknown"
    )
    assert (
        first(run(FORM + [RETURN, REJECTION, TARGET], direction=direction, delays={4: STEP}))[
            -1
        ].state
        == "reached"
    )
    assert HypothesisSpec(zone_tf_s=3600).return_bars == 288
    assert HypothesisSpec(zone_tf_s=3600, return_bars=48).return_bars == 48
