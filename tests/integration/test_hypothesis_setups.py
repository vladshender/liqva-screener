"""The setup registry seen from the request, the API and the saved history."""

from dataclasses import fields

from fastapi.testclient import TestClient
import pytest

from liqva.api import ORIGIN, create_app
from liqva.domain.setups import DEFAULT, SETUPS
from liqva.hypothesis_run import HypothesisRequest, Rules
from liqva.services.hypothesis_jobs import HypothesisJobs
from liqva.study_worker import encoded
from tests.integration.test_api import TOKEN, login
from tests.integration.test_hypothesis_jobs import finished

pytest_plugins = ["tests.integration.test_hypothesis_jobs"]

BASE = "/api/v2/research/hypotheses"
BODY = {
    "series_family": "fx-m1-bid-v1",
    "series_id": "s2_" + "0" * 64,
    "revision_id": "10000000-0000-4000-8000-000000000000",
    "manifest_sha256": "0" * 64,
    "start_us": "1741564800000000",
    "end_us": "1741579200000000",
    "direction": "long",
    "zone_tf_s": 3600,
}
# The bytes main at 3c0bb5b hashed for the same request.
OLD_BYTES = (
    b'{"direction":"long","end_us":"1741579200000000","manifest_sha256":"' + b"0" * 64 + b'",'
    b'"observation_tf_s":300,"parameters":{"rejection_bars":12,"return_bars":null,"swing_left":2,'
    b'"swing_right":2,"target_bars":96,"wick_denominator":2,"wick_numerator":1},'
    b'"revision_id":"10000000-0000-4000-8000-000000000000","series_family":"fx-m1-bid-v1",'
    b'"series_id":"s2_' + b"0" * 64 + b'","start_us":"1741564800000000","zone_tf_s":3600}'
)


@pytest.mark.parametrize(
    "extra", [{}, {"setup": None}, {"setup": DEFAULT}, {"parameters": Rules()}, {"parameters": {}}]
)
def test_first_setup_keeps_the_bytes_of_old_requests(extra):
    request = HypothesisRequest(**BODY, **extra)
    assert encoded(request.model_dump()) == OLD_BYTES
    assert HypothesisRequest.model_validate_json(OLD_BYTES) == request
    assert request.spec().version == DEFAULT


@pytest.mark.parametrize("key", SETUPS)
def test_declared_parameters_match_the_spec(key):
    setup = SETUPS[key]
    names = {f.name for f in fields(setup.spec)}
    declared = [p.name for p in setup.all_parameters]
    assert setup.id == key and len(set(declared)) == len(declared) and set(declared) <= names
    assert [s.state for s in setup.all_steps] == [
        *setup.spec.phases,
        "confirmed",
        "tracking",
        "reached",
    ]
    for tf in (300, 3600):
        usual = HypothesisRequest(**{**BODY, "zone_tf_s": tf}, setup=key).spec()
        assert usual == setup.spec(zone_tf_s=tf)
        for item in setup.all_parameters:
            assert item.minimum <= setup.usual(item.name, tf) <= item.maximum
            for edge in (item.minimum, item.maximum):
                if item.name.startswith("wick_"):
                    continue  # The two halves of one fraction limit each other.
                chosen = HypothesisRequest(**BODY, setup=key, parameters={item.name: edge}).spec()
                assert getattr(chosen, item.name) == edge
            for bad in (item.minimum - 1, item.maximum + 1, "1", True):
                with pytest.raises(ValueError):
                    HypothesisRequest(**BODY, setup=key, parameters={item.name: bad})


def test_catalogue_and_refusals_over_http(hypothesis_input):
    store, req = hypothesis_input
    owner = store.root
    store.close()
    with TestClient(create_app(owner, [], TOKEN), base_url=ORIGIN) as http:
        assert http.get(BASE + "/setups").status_code == 401
        headers = login(http)
        assert http.get(BASE + "/setups?x=1").status_code == 422
        rows = http.get(BASE + "/setups").json()["data"]["setups"]
        assert [r["id"] for r in rows] == list(SETUPS)
        for row in rows:
            assert set(row) == {"id", "name", "description", "steps", "parameters"}
            assert all(s["name"] and s["note"] for s in row["steps"])
        window = next(p for p in rows[0]["parameters"] if p["name"] == "return_bars")
        assert window["default"] == {"300": 48, "3600": 288}
        assert (window["type"], window["minimum"], window["maximum"]) == ("integer", 1, 2880)
        for change, field in (
            ({"setup": "unknown-v1"}, "body.setup"),
            ({"parameters": {"return_bars": 0}}, "body.parameters.return_bars"),
            ({"parameters": {"other": 1}}, "body.parameters.other"),
        ):
            answer = http.post(
                BASE + "/preflight", json={**req.model_dump(), **change}, headers=headers
            )
            assert answer.status_code == 422
            assert answer.json()["error"]["details"][0]["field"] == field


def test_key_of_an_old_request_repeats_the_same_run(hypothesis_input):
    store, req = hypothesis_input
    jobs = HypothesisJobs(store)
    try:
        first = finished(jobs, "one", req)
        named = HypothesisRequest.model_validate({**req.model_dump(), "setup": DEFAULT})
        assert jobs.start("one", named) == first
        assert "setup" not in jobs.read(first["run_id"])["request"]
    finally:
        jobs.close()
