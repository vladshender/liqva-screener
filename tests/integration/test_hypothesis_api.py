from fastapi.testclient import TestClient

from liqva.api import ORIGIN, create_app
from tests.integration.test_api import TOKEN, login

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
