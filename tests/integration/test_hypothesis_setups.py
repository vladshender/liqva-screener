"""The setup registry seen from the request, the API and the saved history."""

from dataclasses import fields
from datetime import datetime, timezone
import json
from random import Random

from fastapi.testclient import TestClient
import pytest

from liqva import backup, fx_m1, fx_study
from liqva.api import ORIGIN, create_app
from liqva.domain.setups import DEFAULT, SETUPS
from liqva.domain.setups.base import ALL_PAIRS, PAIRS
from liqva.domain.v2 import TimeRange
from liqva.fx_calendar import zone_info
from liqva.hypothesis_history import FILES
from liqva.hypothesis_run import INTERPRETATION, HypothesisRequest, Rules
from liqva.services.hypothesis_jobs import HypothesisJobs
from liqva.storage import Store
from liqva.study_worker import encoded
from tests.integration.test_api import TOKEN, login
from tests.integration.test_hypothesis_jobs import finished
from tests.integration.test_scoped_backup import make, seed
from tests.unit.test_fx_m1 import EURUSD, MIN, us, write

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
    # Hours of a level are not one of the parameters: a request always names them itself.
    body = {**BODY, **({"level_hours": HOURS} if setup.level_hours else {})}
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
        usual = HypothesisRequest(**{**body, "zone_tf_s": tf}, setup=key).spec()
        assert usual == setup.spec(zone_tf_s=tf)
        for item in setup.all_parameters:
            assert item.minimum <= setup.usual(item.name, tf, 300) <= item.maximum
            for edge in (item.minimum, item.maximum):
                if item.name.startswith("wick_"):
                    continue  # The two halves of one fraction limit each other.
                chosen = HypothesisRequest(**body, setup=key, parameters={item.name: edge}).spec()
                assert getattr(chosen, item.name) == edge
            for bad in (item.minimum - 1, item.maximum + 1, "1", True):
                with pytest.raises(ValueError):
                    HypothesisRequest(**body, setup=key, parameters={item.name: bad})


HOURS = {"city": "london", "start": "00:00", "end": "08:00"}
LONG = {"setup": "fvg-retest-rejection-swing-v2"}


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
            assert set(row) == {
                "id",
                "name",
                "description",
                "current",
                "steps",
                "parameters",
                "plans",
                "formation",
                "level_hours",
                "uses",
            }
            assert all(s["name"] and s["note"] for s in row["steps"])
        # Every setup has one current version, under the same name as the earlier one.
        assert [r["current"] for r in rows] == [False, False, True, True, True]
        assert [bool(r["plans"]) for r in rows] == [False, False, True, True, True]
        # With a plan nothing of a setup speaks of its own target.
        assert [r["formation"] is not None for r in rows] == [False, False, True, True, True]
        assert all("Swing з" not in r["formation"]["description"] for r in rows[2:])
        assert [r["name"] for r in rows[:2]] == [r["name"] for r in rows[2:4]]
        # Only the setup whose level is of some hours names them, with the usual ones.
        assert [r["level_hours"] for r in rows] == [None] * 4 + [HOURS]
        assert [p["name"] for p in rows[4]["parameters"]] == [
            *("reclaim_bars", "target_bars", "swing_left", "swing_right")
        ]
        long = {p["name"]: p for r in rows[2:4] for p in r["parameters"]}
        assert [n for n, p in long.items() if p["unit"] == "setup"] == ["return_bars", "sweep_bars"]
        for name, usual in (("return_bars", [48, 48, 48]), ("sweep_bars", [288, 288, 96])):
            assert (long[name]["minimum"], long[name]["maximum"]) == (1, 500)
            found = [set(by.values()) for by in long[name]["default"].values()]
            assert found == [{count} for count in [*usual, 24, 24, 24, 20, 12, 6]]
            assert long[name]["maximum_by_setup"] == {"604800": 104, "2592000": 24}
        window = next(p for p in rows[0]["parameters"] if p["name"] == "return_bars")
        # The first two pairs keep their values; the rest is every pair and nothing else.
        assert window["default"]["300"]["300"] == 48 and window["default"]["3600"]["300"] == 288
        assert window["default"]["14400"] == {"60": 5760, "300": 1152, "900": 384, "3600": 96}
        for row in rows:
            for item in row["parameters"]:
                pairs = [(int(z), int(e)) for z, by in item["default"].items() for e in by]
                assert pairs == list(ALL_PAIRS if row in rows[2:4] else PAIRS)
                assert item["maximum_by_setup"] == {} or item["unit"] == "setup"
                assert "5 хв" not in item["note"]
        assert (window["type"], window["minimum"], window["maximum"]) == ("integer", 1, 20_000)
        for change, field in (
            ({"setup": "unknown-v1"}, "body.setup"),
            ({"parameters": {"return_bars": 0}}, "body.parameters.return_bars"),
            ({"parameters": {"other": 1}}, "body.parameters.other"),
            (
                {**LONG, "parameters": {"return_bars": 501}},
                "body.parameters.return_bars",
            ),
            (
                {**LONG, "zone_tf_s": 604_800, "parameters": {"return_bars": 105}},
                "body.parameters.return_bars",
            ),
            ({**LONG, "zone_tf_s": 86_400, "observation_tf_s": 14_400}, "body.observation_tf_s"),
            # Days, weeks and months are not for the earlier versions.
            ({"zone_tf_s": 86_400}, "body.zone_tf_s"),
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


@pytest.fixture
def walk(tmp_path):
    """Nine trading days of a synthetic random walk: enough random candles for an entry."""
    start, end = us(2025, 3, 11), us(2025, 3, 22)
    rng, price, lines = Random(7), 110_000, [fx_m1.HEADER]
    for session in fx_m1.sessions(EURUSD, TimeRange(start, end)):
        for minute in range(max(start, session.start_us), min(end, session.end_us), MIN):
            opening, price = price, price + rng.randint(-9, 9)
            high, low = (
                max(opening, price) + rng.randrange(4),
                min(opening, price) - rng.randrange(4),
            )
            wall = datetime.fromtimestamp(minute // 1_000_000, timezone.utc).astimezone(
                zone_info(EURUSD.zone)
            )
            prices = "\t".join(
                f"{v // 100_000}.{v % 100_000:05d}" for v in (opening, high, low, price)
            )
            lines.append(f"{wall:%Y.%m.%d\t%H:%M}:00\t{prices}\t9\t0\t0")
    store = Store(tmp_path / "owner")
    data = ("\r\n".join(lines) + "\r\n").encode()
    fx_m1.ingest(store.root / "fx-m1", write(tmp_path, "walk.csv", data), EURUSD)
    entry = fx_study.list_series(store.root / "fx-m1")[0]
    pinned = ("series_id", "series_family", "revision_id", "manifest_sha256")
    body = {
        **{key: entry[key] for key in pinned},
        "start_us": str(start),
        "end_us": str(end),
        "zone_tf_s": 300,
        "direction": "long",
    }
    try:
        yield store, body
    finally:
        store.close()


SWEEP, LONG_FVG = "swing-sweep-reclaim-v1", "fvg-retest-rejection-swing-v2"


def test_second_setup_runs_repeats_and_restores_like_the_first(walk, tmp_path):
    store, body = walk
    jobs = HypothesisJobs(store)
    try:
        req = HypothesisRequest(**body, setup=SWEEP, parameters={"reclaim_bars": 4})
        first, again, fvg, long = (
            finished(jobs, "sweep", req),
            finished(jobs, "again", req),
            finished(jobs, "fvg", HypothesisRequest(**body)),
            finished(jobs, "long", HypothesisRequest(**body, setup=LONG_FVG)),
        )
        assert [j["state"] for j in (first, again, fvg, long)] == ["succeeded"] * 4
        for name in FILES:
            paths = [jobs.base / j["run_id"] / name for j in (first, again)]
            assert paths[0].read_bytes() == paths[1].read_bytes()
        value = jobs.read(first["run_id"])
        assert (value["request"]["setup"], value["spec"]["version"]) == (SWEEP, SWEEP)
        assert value["spec"]["reclaim_bars"] == 4
        assert value["summary"]["terminal"]["merged"] and value["summary"]["terminal"]["reached"]
        assert sum(value["summary"]["terminal"].values()) == value["summary"]["candidates"]
        for job in (first, fvg, long):
            saved = jobs.read(job["run_id"])
            comparison = saved["comparison"]
            tracked = saved["summary"]["reached_state"]["tracking"]
            assert comparison["entries"] == tracked > 0
            left_out = sum(comparison["excluded"].values())
            assert comparison["compared"] == tracked - left_out > 0
            assert comparison["difference_ci_reason"] == "insufficient_days"
            words = json.dumps(comparison, ensure_ascii=False).lower()
            assert not any(word in words for word in ("перевага", "прибуток", "значуще"))
            assert saved["summary"]["interpretation"] == INTERPRETATION
        with_history = jobs.read(long["run_id"])
        # The data begins with the period, so its history is known to be incomplete.
        assert with_history["history"]["known_from_us"] == body["start_us"]
        assert with_history["history"]["start_us"] < body["start_us"]
        assert with_history["summary"]["carried_in"] == 0
        assert with_history["summary"]["long_gaps"] == {"cases": 0, "entries": 0}
        assert not {"history", "handed_over"} & value.keys()
        assert not {"carried_in", "long_gaps"} & value["summary"].keys()
        assert "merged" not in jobs.read(fvg["run_id"])["summary"]["terminal"]
    finally:
        jobs.close()
    store.close()
    with TestClient(create_app(store.root, [], TOKEN), base_url=ORIGIN) as http:
        login(http)
        rows = {r["id"]: r for r in http.get(BASE + "/history").json()["data"]["runs"]}
        assert rows[first["run_id"]]["setup"] == SWEEP
        assert rows[first["run_id"]]["parameters"]["reclaim_bars"] == 4
        assert "setup" not in rows[fvg["run_id"]]
        shown = rows[first["run_id"]]["comparison"]
        assert len(shown) == 4 and shown.items() <= value["comparison"].items()
        page = http.get(f"{BASE}/history/{first['run_id']}/transitions").json()["data"]
        assert "level" in page["rows"][0] and page["rows"][0]["state"] == "await_sweep"
    _, market, _, _ = seed(tmp_path / "seed")
    snap = make(store.root, market, tmp_path / "repo")
    backup.restore(tmp_path / "repo", snap["snapshot_id"], tmp_path / "restored")
    other = Store(tmp_path / "restored" / "owner")
    service = HypothesisJobs(other)
    try:
        assert service.read(first["run_id"]) == value
        assert service.read(long["run_id"]) == with_history
        assert service.start("sweep", req)["run_id"] == first["run_id"]
    finally:
        service.close()
        other.close()
