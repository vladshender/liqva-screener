"""Layers of context in a request: which are a request at all and what is written down."""

import json

from pydantic import ValidationError
import pytest

from liqva.domain.conditions import CONDITIONS
from liqva.domain.conditions.base import CONTEXT_TIMEFRAMES
from liqva.domain.setups import SETUPS
from liqva.hypothesis_run import DAY, HypothesisRequest, conditions
from liqva.study_worker import encoded
from tests.unit.test_hypothesis_years_request import REF, asked

_, SHORT_LIFE, FVG, SWEEP, *_ = SETUPS
WEEK_TF, MONTH_TF = 604_800, 2_592_000


def body(*layers, **changes):
    value = {**REF, "setup": FVG, "start_us": "0", "end_us": str(DAY), **changes}
    rows = [dict(zip(("timeframe_s", "condition", "bars"), layer)) for layer in layers]
    return {**value, "context": rows} if rows else value


def test_a_request_without_layers_keeps_its_bytes():
    given = body(observation_tf_s=300, parameters={"return_bars": 24})
    expected = {**given, "parameters": {"return_bars": 24, "target_bars": None}}
    for value in (given, {**given, "context": None}):
        wire = encoded(HypothesisRequest.model_validate(value).model_dump())
        assert b"context" not in wire
        assert json.loads(wire).keys() == expected.keys()
        assert wire == encoded(HypothesisRequest.model_validate_json(wire).model_dump())


def test_the_usual_number_of_candles_is_written_down():
    req = HypothesisRequest.model_validate(
        body((MONTH_TF, "fvg_zone"), (WEEK_TF, "trend"), zone_tf_s=86_400, observation_tf_s=3600)
    )
    assert req.model_dump()["context"] == [
        {"timeframe_s": MONTH_TF, "condition": "fvg_zone", "bars": 6},
        {"timeframe_s": WEEK_TF, "condition": "trend", "bars": 12},
    ]
    named = body((MONTH_TF, "fvg_zone", 6), (WEEK_TF, "trend", 12))
    named |= {"zone_tf_s": 86_400, "observation_tf_s": 3600}
    assert encoded(HypothesisRequest.model_validate(named).model_dump()) == encoded(
        req.model_dump()
    )
    assert HypothesisRequest.model_validate_json(encoded(req.model_dump())) == req
    # The rules of the setup know nothing of the layers.
    assert (
        req.spec()
        == HypothesisRequest.model_validate(body(zone_tf_s=86_400, observation_tf_s=3600)).spec()
    )


def test_every_year_asks_the_same_layers():
    layers = body((86_400, "trend"))["context"]
    whole = HypothesisRequest.model_validate(asked([2019, 2021], setup=SWEEP, context=layers))
    assert whole.of_year(2021).context == whole.context


@pytest.mark.parametrize(
    "where,layers,changes",
    [
        (("context",), [], {"context": []}),
        (("context",), [(MONTH_TF, "trend"), (WEEK_TF, "trend"), (86_400, "trend")], {}),
        # The earlier versions of the setups have no layers.
        (("context",), [(86_400, "trend")], {"setup": SHORT_LIFE}),
        (("context",), [(86_400, "trend")], {"setup": None}),
        # Not larger than the setup, or not smaller than the layer before.
        (("context", 0, "timeframe_s"), [(3600, "trend")], {}),
        (("context", 0, "timeframe_s"), [(900, "trend")], {}),
        (("context", 0, "timeframe_s"), [(14_400, "trend"), (86_400, "trend")], {}),
        (("context", 0, "timeframe_s"), [(86_400, "trend"), (86_400, "fvg_zone")], {}),
        (("context", 1, "timeframe_s"), [(86_400, "trend"), (3600, "trend")], {}),
        # Not a timeframe of a layer at all.
        (("context", 0, "timeframe_s"), [(60, "trend")], {"zone_tf_s": 60, "observation_tf_s": 60}),
        (("context", 0, "timeframe_s"), [(7200, "trend")], {}),
        (("context", 0, "timeframe_s"), [("86400", "trend")], {}),
        (("context", 0, "condition"), [(86_400, "unknown")], {}),
        (("context", 0, "bars"), [(86_400, "trend", 0)], {}),
        (("context", 0, "bars"), [(86_400, "fvg_zone", 501)], {}),
        (("context", 0, "bars"), [(WEEK_TF, "fvg_zone", 105)], {}),
        (("context", 0, "bars"), [(MONTH_TF, "trend", 25)], {}),
        (("context", 0, "bars"), [(86_400, "trend", None)], {}),
        (("context", 0, "bars"), [(86_400, "trend", True)], {}),
        (
            ("context", 0, "note"),
            [],
            {"context": [{"timeframe_s": 86_400, "condition": "trend", "note": "x"}]},
        ),
    ],
)
def test_a_wrong_layer_is_named(where, layers, changes):
    with pytest.raises(ValidationError) as caught:
        HypothesisRequest.model_validate(body(*layers, **changes))
    assert caught.value.errors()[0]["loc"] == where


def test_the_catalogue_says_everything_the_form_needs():
    rows = conditions()
    assert [row["id"] for row in rows] == list(CONDITIONS) == ["fvg_zone", "trend"]
    keys = [str(tf) for tf in CONTEXT_TIMEFRAMES]
    for row in rows:
        assert row["name"] and row["short"] and row["description"]
        bars = row["bars"]
        assert list(bars["maximum"]) == list(bars["default"]) == keys
        assert bars["minimum"] == 1
        assert [bars["maximum"][key] for key in keys] == [500] * 6 + [104, 24]
        assert "{layer}" in bars["note"]
        for tf in CONTEXT_TIMEFRAMES:
            layer = {"timeframe_s": tf, "condition": row["id"], "bars": bars["maximum"][str(tf)]}
            smaller = {"zone_tf_s": 60, "observation_tf_s": 60}
            assert HypothesisRequest.model_validate(body(**smaller, context=[layer])).context
