import hashlib

from fastapi.testclient import TestClient

from liqva import hypothesis_history as history
from liqva.api import ORIGIN, create_app
from liqva.hypothesis_run import Rules
from liqva.services.hypothesis_jobs import HypothesisJobs
from liqva.study_worker import encoded
from tests.integration.test_api import TOKEN, login
from tests.integration.test_hypothesis_jobs import finished

pytest_plugins = ["tests.integration.test_hypothesis_jobs"]

BASE = "/api/v2/research/hypotheses"


def test_full_http_history_and_bound_pages(hypothesis_input):
    store, req = hypothesis_input
    owner = store.root
    store.close()
    app = create_app(owner, [], TOKEN)
    payload = req.model_dump()
    with TestClient(app, base_url=ORIGIN) as http:
        assert http.get(BASE + "/history").status_code == 401
        headers = login(http)
        assert (
            http.post(BASE + "/preflight", json=payload, headers={"Origin": ORIGIN}).status_code
            == 403
        )
        pre = http.post(BASE + "/preflight", json=payload, headers=headers)
        assert pre.json()["data"]["available"] is True
        job = http.post(
            BASE + "/jobs", json=payload, headers={**headers, "Idempotency-Key": "first"}
        )
        assert job.status_code == 202, job.text
        identifier = job.json()["data"]["job_id"]
        app.state.hypothesis_jobs.thread.join(30)
        assert http.get(BASE + "/jobs/" + identifier).json()["data"]["state"] == "succeeded"
    with TestClient(create_app(owner, [], TOKEN), base_url=ORIGIN) as http:
        login(http)
        rows = http.get(BASE + "/history").json()["data"]
        assert [r["id"] for r in rows["runs"]] == [identifier]
        url = BASE + "/history/" + identifier
        value = http.get(url).json()["data"]
        assert sum(value["summary"]["terminal"].values()) == value["summary"]["candidates"] == 1
        assert value["summary"]["terminal_share"]["censored"] == {"numerator": 1, "denominator": 1}
        page = http.get(url + "/transitions?limit=1").json()["data"]
        assert page["rows"][0]["state"] == "await_return"
        assert (
            http.get(url + "/transitions", params={"cursor": page["next_cursor"]}).json()["data"][
                "rows"
            ][0]["state"]
            == "await_rejection"
        )
        assert http.get(url + "/transitions?cursor=wrong").status_code == 400
        assert http.get(url + "/transitions?limit=101").status_code == 422


def test_history_rows_describe_verified_runs_without_reading_events(hypothesis_input, monkeypatch):
    store, req = hypothesis_input
    owner = store.root
    jobs = HypothesisJobs(store)
    try:
        ids = [
            finished(jobs, key, req.model_copy(update={"direction": side, "parameters": rules}))[
                "run_id"
            ]
            for key, side, rules in (
                ("one", "long", Rules()),
                ("two", "short", Rules(return_bars=60, target_bars=48)),
                ("three", "long", Rules()),
            )
        ]
    finally:
        jobs.close()
        store.close()
    good = {
        "symbol": "EURUSD",
        "series_family": "fx-m1-bid-v1",
        "direction": "long",
        "zone_tf_s": 3600,
        "observation_tf_s": 300,
        "start_us": req.start_us,
        "end_us": req.end_us,
        "parameters": {
            "return_bars": None,
            "rejection_bars": 12,
            "target_bars": 96,
            "swing_left": 2,
            "swing_right": 2,
            "wick_numerator": 1,
            "wick_denominator": 2,
        },
        "candidates": 1,
        "reached": 0,
        # The only candidate never got a target, so there was nothing to compare.
        "comparison": {
            "compared": 0,
            "difference_pp": None,
            "difference_ci_low_pp": None,
            "difference_ci_high_pp": None,
        },
    }
    empty = dict.fromkeys(good)
    opened = []
    original = history.contained_open

    def tracked(root, path):
        opened.append(path.rsplit("/", 1)[1])
        return original(root, path)

    monkeypatch.setattr(history, "contained_open", tracked)

    def fields(http):
        response = http.get(BASE + "/history")
        assert response.status_code == 200, response.text
        rows = {r.pop("id"): r for r in response.json()["data"]["runs"]}
        assert all(r.pop("created_us") for r in rows.values())
        return [rows[i] for i in ids]

    with TestClient(create_app(owner, [], TOKEN), base_url=ORIGIN) as http:
        login(http)
        changed = {**good["parameters"], "return_bars": 60, "target_bars": 48}
        short = {**good, "direction": "short", "parameters": changed, "candidates": 0}
        assert fields(http) == [good, short, good]
        assert sorted(opened) == ["manifest.json"] * 3 + ["result.json"] * 3

        # A plausible edit of an unsigned value is damage, not data.
        result = owner / "hypotheses" / ids[0] / "result.json"
        result.write_bytes(
            result.read_bytes().replace(b'"direction":"long"', b'"direction":"shrt"')
        )
        (owner / "hypotheses" / ids[2] / "manifest.json").write_bytes(b"[" * 4000)
        assert fields(http) == [empty, short, empty]
        (owner / "hypotheses" / ids[1] / "result.json").unlink()
        assert fields(http) == [empty, empty, empty]


def test_history_row_carries_the_verified_comparison_or_null(tmp_path):
    numbers = {
        "compared": 40,
        "difference_pp": "-1.500000000000",
        "difference_ci_low_pp": "-4.000000000000",
        "difference_ci_high_pp": "1.000000000000",
    }
    value = {
        "format": "fx-hypothesis-v1",
        "events_sha256": hashlib.sha256(b"").hexdigest(),
        "request": dict.fromkeys(history.OVERVIEW[1:-3], "x"),
        "source": {"dataset": {"identity_json": '{"instrument":{"symbol":"EURUSD"}}'}},
        "summary": {"candidates": 90, "terminal": {"reached": 90}},
    }

    def row(number, **extra):
        identifier = f"10000000-0000-4000-8000-00000000000{number}"
        stage = tmp_path / "hypotheses" / ".stage"
        stage.mkdir(parents=True)
        history.put(stage / "request.json", encoded(value["request"]))
        history.put(stage / "source.json", b"{}")
        history.put(stage / "events.jsonl", b"")
        history.put(stage / "result.json", encoded({**value, **extra}))
        sha = history.publish(stage, identifier)
        return history.overview(tmp_path, identifier, sha)

    new = row(1, comparison={**numbers, "days": 35, "limits": "x"})
    assert (new["candidates"], new["comparison"]) == (90, numbers)
    old = row(2)
    assert (old["candidates"], old["comparison"]) == (90, None)
    # A comparison without its numbers is damage, not an older result.
    assert row(3, comparison={"compared": 40}) == dict.fromkeys(history.OVERVIEW)


def test_quartiles_from_confirmed_to_reached():
    from dataclasses import replace
    from liqva.hypothesis_run import report
    from tests.unit.test_hypothesis import FORM, RETURN, REJECTION, TARGET, STEP, first, run

    data = run(FORM + [RETURN, REJECTION, TARGET])
    tracking, hit = first(data)[-2:]
    events = tuple(
        e
        for n in (1, 2, 4, 8)
        for e in (
            replace(tracking, candidate=str(n)),
            replace(hit, candidate=str(n), event_time_us=tracking.decision_us + (n - 1) * STEP),
        )
    )
    assert report(replace(data, events=events))["bars_to_target"] == {
        "observations": 4,
        "p25": "1.75",
        "median": "3",
        "p75": "5",
    }
