"""Hand-calculated candidate transitions on small synthetic bid candles."""

from dataclasses import replace
from decimal import Decimal as D, localcontext
import json

import pytest

from liqva.domain.completed_bars import CompletedBar, QualityPolicy, QualitySpan
from liqva.domain.dataset_ref import DatasetRef
from liqva.domain.features import FX_STUDY_QUALITY, BarRecord, BarSeriesRef
from liqva.domain.hypothesis import evaluate
from liqva.domain.hypothesis_types import HypothesisSpec
from liqva.domain.indicators import Bar
from liqva.domain.v2 import MAX_TIME_US, TimeRange

STEP = 300_000_000
BASE = 1_735_689_600_000_000
SOURCE = DatasetRef("synthetic", "bid", "rev", "0" * 64, "{}", "{}", "pin")
FORM = [(99, 100, 98, 99), (109, 120, 104, 110), (107, 109, 103, 108)]
RETURN = (104, 105, 103, 104)
REJECTION = (105, 107, 103, 106)
IDLE = (105, 106, 104, 105)
TARGET = (110, 120, 105, 110)
INVALID = (103, 106, 98, 99)


def sample(candles, *, direction="long", tf=300, base=BASE, delays=None, gaps=(), bad=()):
    step = tf * 1_000_000
    quality = QualityPolicy(
        FX_STUDY_QUALITY,
        tuple(
            QualitySpan(
                TimeRange(base + i * step, base + (i + 1) * step),
                "excluded" if i in bad else "complete",
                "synthetic-v1",
            )
            for i in range(len(candles))
        ),
    )
    series = BarSeriesRef(SOURCE, tf, 0, "bar-config2_test", quality)
    rows = []
    for i, candle in enumerate(candles):
        if i in gaps:
            continue
        start = base + i * step
        end = start + step
        coverage, reason = quality.at(start, end)
        opening, high, low, close = map(lambda x: D(str(x)), candle)
        if direction == "short":
            opening, high, low, close = (
                D(200) - opening,
                D(200) - low,
                D(200) - high,
                D(200) - close,
            )
        bar = Bar(start, end, coverage, reason, opening, high, low, close)
        value = CompletedBar(
            bar, None, None, None, base, False, end + (delays or {}).get(i, 0), None
        )
        rows.append(BarRecord(series, value))
    return series, rows


def run(candles, *, direction="long", options=None, cutoff=None, **kwargs):
    series, rows = sample(candles, direction=direction, **kwargs)
    spec = HypothesisSpec(
        direction=direction, **({"swing_left": 1, "swing_right": 1} | (options or {}))
    )
    return evaluate(
        spec, series, rows, as_of_us=cutoff if cutoff is not None else rows[-1].available_at_us
    )


def first(result):
    return [event for event in result.events if event.candidate == result.events[0].candidate]


@pytest.mark.parametrize("direction", ["long", "short"])
@pytest.mark.parametrize(
    "tail,expected",
    [
        ([], ["await_return"]),
        ([IDLE], ["await_return"]),
        ([RETURN], ["await_return", "await_rejection"]),
        ([INVALID], ["await_return", "invalidated"]),
        ([RETURN, INVALID], ["await_return", "await_rejection", "invalidated"]),
        ([RETURN, (103, 103, 100, 103)], ["await_return", "await_rejection"]),  # close = near
        ([(101, 105, 99, 100)], ["await_return", "await_rejection"]),  # close = far
        ([RETURN, (104, 104, 104, 104)], ["await_return", "await_rejection"]),
        ([RETURN, (105, 108, 103, 106)], ["await_return", "await_rejection"]),  # wick < half
        ([RETURN, (107, 108, 104, 107)], ["await_return", "await_rejection"]),  # no contact
        ([RETURN, REJECTION], ["await_return", "await_rejection", "confirmed"]),
    ],
)
def test_hand_transitions(direction, tail, expected):
    events = first(run(FORM + tail, direction=direction))
    assert [e.state for e in events][: len(expected)] == expected
    if expected[-1] != "confirmed":
        assert len(events) == len(expected)


@pytest.mark.parametrize("direction", ["long", "short"])
def test_window_half_open_late_release_and_missing(direction):
    options = {"return_bars": 2}
    for tail, state in (([IDLE, RETURN], "await_rejection"), ([IDLE, IDLE, RETURN], "expired")):
        assert first(run(FORM + tail, direction=direction, options=options))[-1].state == state
    at_deadline = first(
        run(FORM + [IDLE, RETURN], direction=direction, options=options, delays={4: STEP})
    )[-1]
    assert at_deadline.state == "expired" and at_deadline.decision_us == at_deadline.deadline_us
    absent = first(run(FORM + [IDLE, RETURN], direction=direction, gaps={3}))[-1]
    assert (absent.state, absent.reason) == ("unknown", "missing_slot")
    unusable = first(run(FORM + [RETURN], direction=direction, bad={3}))[-1]
    assert (unusable.state, unusable.reason) == ("unknown", "declared_exclusion")


def test_release_mid_bar_and_tied_releases_do_not_reuse_touches():
    candles = FORM + [RETURN, REJECTION, RETURN, REJECTION]
    events = first(run(candles, delays={2: STEP, 3: 0, 4: STEP // 2}))
    assert [(e.state, (e.event_time_us - BASE) // STEP) for e in events[:3]] == [
        ("await_return", 1),
        ("await_rejection", 4),
        ("confirmed", 6),
    ]
    assert events[0].decision_us == BASE + 4 * STEP


def test_exact_wick_does_not_depend_on_ambient_context():
    bars, rows = sample(FORM + [RETURN, (105, "107.00000001", 103, 106), REJECTION])
    with localcontext() as ctx:
        ctx.prec = 2
        result = evaluate(HypothesisSpec(), bars, rows, as_of_us=rows[-1].available_at_us)
    assert first(result)[2].event_time_us == BASE + 5 * STEP


def test_limit_and_canonical_repeat():
    ladder = [(100 + i, 101 + i, 100 + i, 101 + i) for i in range(8)]
    with pytest.raises(ValueError, match="active_limit"):
        run(ladder, options={"active_limit": 1})
    a, b = run(ladder), run(ladder)
    assert a.canonical() == b.canonical()
    assert len(a.censored) == 6 and len({e.candidate for e in a.censored}) == 6
    assert all(e.reason == "end_of_input" for e in a.censored)
    assert replace(a.spec, return_inclusive=False).spec_id != a.spec.spec_id


@pytest.mark.parametrize("direction", ["long", "short"])
@pytest.mark.parametrize(
    "tail,state",
    [
        ([TARGET], "reached"),
        ([INVALID], "invalidated"),
        ([(102, 120, 98, 99)], "ambiguous"),
        ([IDLE, IDLE, TARGET], "expired"),
        ([], "tracking"),
    ],
)
def test_frozen_target_outcomes(direction, tail, state):
    result = run(FORM + [RETURN, REJECTION] + tail, direction=direction, options={"target_bars": 2})
    events = first(result)
    assert [e.state for e in events[:4]] == [
        "await_return",
        "await_rejection",
        "confirmed",
        "tracking",
    ]
    target = events[3].target
    assert target.price == D(120 if direction == "long" else 80)
    assert (target.pivot_us, target.available_at_us) == (BASE + STEP, BASE + 3 * STEP)
    assert len(target.inputs) == 3
    assert events[-1].state == state and events[-1].target == target
    if state == "tracking":
        assert result.censored[0].phase == state


@pytest.mark.parametrize("direction", ["long", "short"])
def test_later_closer_swing_cannot_move_target(direction):
    later = [(110, 114, 108, 111), IDLE, (109, 114, 108, 109), TARGET]
    events = first(run(FORM + [RETURN, REJECTION] + later, direction=direction))
    assert events[-1].state == "reached"
    assert events[-1].event_time_us == BASE + 8 * STEP
    assert events[-1].target == events[3].target


@pytest.mark.parametrize("direction", ["long", "short"])
def test_equal_swing_close_no_target_and_stale_age(direction):
    # Only the middle pivot qualifies as a swing. The rejection closes exactly at its level.
    candles = FORM + [RETURN, (120, 120, 103, 120)]
    assert first(run(candles, direction=direction))[-1].state == "no_target"
    allowed = first(run(candles, direction=direction, options={"strict_target_selection": False}))
    assert allowed[-1].state == "tracking"
    for age, state in ((2 * STEP, "tracking"), (2 * STEP - 1, "unknown")):
        event = first(
            run(FORM + [RETURN, REJECTION], direction=direction, options={"target_max_age_us": age})
        )[-1]
        assert event.state == state
        if state == "unknown":
            assert event.reason == "stale_swing"


@pytest.mark.parametrize("direction", ["long", "short"])
def test_target_selects_nearest_and_latest_equal_pivot(direction):
    history = [
        (99, 100, 98, 99),
        (111, 113, 109, 112),
        (99, 100, 98, 99),
        (111, 113, 109, 112),
        (99, 100, 98, 99),
    ]
    result = run(history + FORM + [RETURN, REJECTION], direction=direction)
    zone = next(
        e for e in result.events if e.state == "await_return" and e.event_time_us == BASE + 6 * STEP
    )
    selected = next(
        e.target for e in result.events if e.candidate == zone.candidate and e.state == "tracking"
    )
    assert selected.price == D(113 if direction == "long" else 87)
    assert selected.pivot_us == BASE + 3 * STEP


def test_warmup_is_unknown_and_incomplete_target_is_censored():
    event = first(run(FORM + [RETURN, REJECTION], options={"swing_left": 10}))[-1]
    assert (event.state, event.reason) == ("unknown", "insufficient_left_history")
    missing = first(run(FORM + [RETURN, REJECTION, IDLE, TARGET], gaps={5}))[-1]
    assert (missing.state, missing.reason) == ("unknown", "missing_slot")
    unusable = first(run(FORM + [RETURN, REJECTION, TARGET], bad={5}))[-1]
    assert (unusable.state, unusable.reason) == ("unknown", "declared_exclusion")


@pytest.mark.parametrize("direction", ["long", "short"])
def test_rejection_window_last_close_and_deadline(direction):
    options = {"rejection_bars": 2}
    allowed = first(run(FORM + [RETURN, IDLE, REJECTION], direction=direction, options=options))
    assert allowed[2].state == "confirmed"
    late = first(run(FORM + [RETURN, IDLE, IDLE, REJECTION], direction=direction, options=options))
    assert late[-1].state == "expired" and late[-1].decision_us == late[-1].deadline_us


def test_denominators_are_candidates_including_unknown_and_censored():
    for candles, kwargs in [
        (FORM + [RETURN, REJECTION, TARGET], {}),
        ([(100 + i, 101 + i, 100 + i, 101 + i) for i in range(15)], {}),
        (FORM + [IDLE, RETURN], {"bad": {3}}),
        ([IDLE] * 5, {}),
    ]:
        result = run(candles, **kwargs)
        summary = result.summary()
        keys = {e.candidate for e in result.events}
        assert len(keys) == sum(summary.terminal.values()) == summary.candidates
        assert (
            summary.terminal["censored"]
            == sum(summary.censored_phase.values())
            == len(result.censored)
        )
        for state, count in summary.reached_state.items():
            if state != "censored":
                assert count == len({e.candidate for e in result.events if e.state == state})
        assert summary.terminal["unknown"] == (1 if kwargs else 0)


def test_equal_release_later_physical_close_cannot_supply_a_closer_target():
    result = run(FORM + [RETURN, REJECTION, IDLE, TARGET, TARGET], delays={4: 2 * STEP, 5: STEP})
    events = first(result)
    # The high of the rejection candle itself only becomes a swing on the next
    # physical close, in the same batch. Nor can either overlapping bar hit the target.
    assert events[3].target.price == D(120)
    assert events[3].decision_us == BASE + 7 * STEP
    assert events[-1].state == "reached" and events[-1].event_time_us == BASE + 7 * STEP
    payload = json.loads(result.canonical())
    assert payload["series"][0]["dataset"]["series_id"] == SOURCE.series_id
    assert payload["events"][0]["decision_us"] == str(BASE + 3 * STEP)
    proof = next(e for e in payload["events"] if e["state"] == "confirmed")["inputs"][0]
    assert proof["prices"] == {"open": "105", "high": "107", "low": "103", "close": "106"}


@pytest.mark.parametrize("direction", ["long", "short"])
def test_swing_released_on_the_decision_bar_is_visible(direction):
    events = first(
        run(
            FORM + [(104, 115, 103, 104), REJECTION],
            direction=direction,
            options={"target_max_age_us": 0},
        )
    )
    target = events[-1].target
    assert events[-1].state == "tracking" and target.available_at_us == events[-1].decision_us
    assert target.pivot_us == BASE + 3 * STEP and target.price == D(
        115 if direction == "long" else 85
    )


def test_censor_at_last_supported_input_without_shortening_deadline():
    bars, rows = sample(FORM, base=MAX_TIME_US - 3 * STEP)
    result = evaluate(HypothesisSpec(), bars, rows, as_of_us=MAX_TIME_US)
    assert result.censored[0].deadline_us > MAX_TIME_US


@pytest.mark.parametrize("direction", ["long", "short"])
def test_flat_cannot_confirm_even_with_optional_contact_disabled(direction):
    events = first(
        run(
            FORM + [RETURN, (104, 104, 104, 104)],
            direction=direction,
            options={"require_zone_contact": False, "wick_numerator": 0},
        )
    )
    assert [e.state for e in events] == ["await_return", "await_rejection"]


@pytest.mark.parametrize(
    "bad_ohlc",
    [
        ("nan", 106, 103, 104),
        (104, 103, 100, 104),
        (104, 106, 0, 104),
        (104, 106, "103.000000001", 104),
    ],
)
def test_unsupported_observation_marks_zone_unknown(bad_ohlc):
    events = first(run(FORM + [bad_ohlc]))
    assert (events[-1].state, events[-1].reason) == ("unknown", "unsupported_ohlc")
    assert events[-1].inputs[0].prices is None


def test_mismatched_revision_duplicate_and_backward_release_rejected():
    series, rows = sample(FORM, delays={0: 2 * STEP, 1: STEP})
    spec = HypothesisSpec()
    args = {"as_of_us": BASE + 10 * STEP}
    with pytest.raises(ValueError, match="input_ref_mismatch"):
        evaluate(
            spec,
            replace(series, dataset=replace(series.dataset, revision_id="foreign")),
            rows,
            **args,
        )
    with pytest.raises(ValueError, match="nonmonotone"):
        evaluate(spec, series, [rows[0], rows[0]], **args)
    backwards = replace(
        rows[1], value=replace(rows[1].value, algorithm_available_at_us=BASE + 2 * STEP)
    )
    with pytest.raises(ValueError, match="nonmonotone"):
        evaluate(spec, series, [rows[0], backwards], **args)


@pytest.mark.parametrize(
    "param,value",
    [
        ("direction", "short"),
        ("zone_tf_s", 3600),
        ("return_bars", 1),
        ("rejection_bars", 1),
        ("target_bars", 1),
        ("swing_left", 1),
        ("swing_right", 1),
        ("target_max_age_us", 0),
        ("wick_numerator", 0),
        ("wick_denominator", 3),
        ("active_limit", 1),
        ("return_inclusive", False),
        ("require_zone_contact", False),
        ("strict_rejection_close", False),
        ("strict_invalidation_close", False),
        ("strict_target_selection", False),
        ("target_hit_inclusive", False),
    ],
)
def test_candidate_parameters_bind_identity(param, value):
    spec = HypothesisSpec()
    assert replace(spec, **{param: value}).spec_id != spec.spec_id


@pytest.mark.parametrize(
    "param,value",
    [
        ("version", "v0"),
        ("fvg_rule", "custom"),
        ("window_rule", "inclusive"),
        ("priority_rule", "first_hit"),
        ("target_rule", "moving"),
        ("quality_rule", "fill"),
        ("order_rule", "pivot"),
        ("swing_rule", "future"),
        ("return_bars", True),
        ("target_bars", 0),
        ("return_inclusive", 1),
        ("wick_denominator", 0),
        ("wick_numerator", 3),
        ("target_max_age_us", -1),
        ("swing_left", 0),
        ("active_limit", 0),
    ],
)
def test_unknown_policies_and_invalid_numbers_rejected(param, value):
    with pytest.raises(ValueError):
        HypothesisSpec(**{param: value})
