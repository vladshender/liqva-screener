"""The reserved year is closed to ordinary runs and open once to an unchanged variant."""

from datetime import datetime, timezone
from pathlib import Path
from random import Random
import shutil
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from liqva import backup, fx_m1, fx_study, fx_ticks, hypothesis_trials as trials
from liqva.api import ORIGIN, create_app
from liqva.domain.v2 import TimeRange
from liqva.fx_calendar import zone_info
from liqva.hypothesis_history import FILES
from liqva.hypothesis_run import DAY, HypothesisRequest, loaded_data
from liqva.hypothesis_years import compute_any
from liqva.services.hypothesis_jobs import FinalExists, HypothesisJobs
from liqva.storage import Store, StorageError
from tests.integration.saved_hypotheses import in_r, interval, save, saved_value
from tests.integration.test_api import TOKEN, login
from tests.integration.test_hypothesis_jobs import finished
from tests.integration.test_scoped_backup import make, seed
from tests.unit.test_fx_m1 import EURUSD, MIN, us, write

pytest_plugins = ["tests.integration.test_hypothesis_jobs"]

BASE = "/api/v2/research/hypotheses"
SWEEP = "swing-sweep-reclaim-v1"
HOUR = 60 * MIN
# The real year is too long for a test, so its place is taken by one later week.
RESERVED = TimeRange(us(2025, 4, 28), us(2025, 5, 5))
FINAL = TimeRange(RESERVED.start_us, us(2025, 5, 2, 21))


def test_the_reserved_year_is_2026_and_the_check_ends_with_its_market():
    assert trials.HOLDOUT == "fx-holdout-2026-v1"
    assert trials.RESERVED == TimeRange(us(2026, 1, 1), us(2027, 1, 1))
    assert trials.FINAL == TimeRange(us(2026, 1, 1), us(2026, 12, 31, 22))
    last = fx_m1.sessions(EURUSD, trials.RESERVED)[-1]
    assert last.end_us == trials.FINAL.end_us


def spans(*edges):
    return [TimeRange(us(*a), us(*b)) for a, b in edges]


@pytest.mark.parametrize(
    "loaded,enough",
    [
        # Yearly files: the market is closed from 22:00 on 31 December to 22:00 on 1 January.
        (spans(((2026, 1, 1, 22), (2026, 12, 31, 22))), True),
        (
            spans(
                ((2025, 1, 1, 22), (2025, 12, 31, 22)),
                ((2026, 1, 1, 22), (2026, 12, 31, 22)),
            ),
            True,
        ),
        # First and last ticks a few minutes inside the session.
        (spans(((2026, 1, 1, 22, 7), (2026, 12, 31, 21, 58))), True),
        # Files split by a weekend, and by a trading day.
        (
            spans(((2026, 1, 1, 22), (2026, 6, 5, 21)), ((2026, 6, 7, 21), (2026, 12, 31, 22))),
            True,
        ),
        (
            spans(((2026, 1, 1, 22), (2026, 6, 3)), ((2026, 6, 4), (2026, 12, 31, 22))),
            False,
        ),
        (spans(((2025, 1, 1, 22), (2025, 12, 31, 22))), False),
        (spans(((2026, 1, 1, 22), (2026, 12, 31, 21))), False),
        (spans(((2026, 1, 2, 12), (2026, 12, 31, 22))), False),
        ([], False),
    ],
)
def test_data_cover_the_year_when_every_session_is_loaded(loaded, enough):
    assert trials.covers(EURUSD, loaded, trials.FINAL) is enough


def refuse_prices(monkeypatch):
    def opened(*_args, **_kwargs):
        pytest.fail("price data must stay closed")

    for module in (fx_m1, fx_ticks):
        monkeypatch.setattr(module, "reader", opened)
    monkeypatch.setattr(fx_m1, "_connect", opened)
    monkeypatch.setattr(fx_ticks, "_database", opened)


@pytest.mark.parametrize(
    "start,end,step",
    [
        (us(2025, 6, 1), us(2026, 1, 1) + 5 * MIN, 300),
        (us(2025, 6, 1), us(2026, 1, 1) + HOUR, 3600),
        (us(2025, 12, 31), us(2026, 3, 1), 300),
        (trials.FINAL.start_us, trials.FINAL.end_us, 300),
        (us(2026, 12, 31, 22), us(2027, 1, 1), 300),
        (us(2027, 1, 1), us(2027, 2, 1), 300),
        (us(2030, 1, 1), us(2030, 2, 1), 3600),
    ],
)
def test_ordinary_runs_never_reach_the_reserved_year(
    hypothesis_input, monkeypatch, start, end, step
):
    store, req = hypothesis_input
    owner = store.root
    store.close()
    body = {**req.model_dump(), "start_us": str(start), "end_us": str(end), "zone_tf_s": step}
    app = create_app(owner, [], TOKEN)
    with TestClient(app, base_url=ORIGIN) as http:
        headers = login(http)
        refuse_prices(monkeypatch)
        check = http.post(BASE + "/preflight", json=body, headers=headers)
        assert check.json()["data"] == {"available": False, "reason": "reserved_period"}
        answer = http.post(
            BASE + "/jobs", json=body, headers={**headers, "Idempotency-Key": "direct"}
        )
        assert (answer.status_code, answer.json()["error"]["code"]) == (409, "reserved_period")
        with app.state.hypothesis_jobs.store.db() as db:
            assert db.execute("SELECT count(*) FROM hypothesis_jobs").fetchone()[0] == 0
        assert not app.state.hypothesis_jobs.store.heavy.locked()


@pytest.mark.parametrize("step", [300, 3600])
def test_a_period_may_end_exactly_where_the_reserved_year_begins(hypothesis_input, step):
    store, req = hypothesis_input
    jobs = HypothesisJobs(store)
    try:
        edge = req.model_copy(
            update={
                "start_us": str(us(2025, 1, 1)),
                "end_us": str(us(2026, 1, 1)),
                "zone_tf_s": step,
            }
        )
        # Past the rule and into the data, which do not cover the period.
        with pytest.raises(fx_study.CoverageError):
            jobs.start("edge", edge)
    finally:
        jobs.close()


def test_a_direct_calculation_keeps_the_reserved_year_closed(hypothesis_input, monkeypatch):
    """The check of the form and the worker both come here, whatever the service said before."""
    store, req = hypothesis_input
    root, other = store.root / "fx-m1", str(uuid4())
    refuse_prices(monkeypatch)
    whole = {"start_us": str(trials.FINAL.start_us), "end_us": str(trials.FINAL.end_us)}
    part = {"start_us": str(us(2026, 3, 2)), "end_us": str(us(2026, 4, 1))}
    for changes in (
        whole,
        part,
        {**part, "final_of": other},
        {"start_us": str(us(2025, 12, 1)), "end_us": str(us(2026, 1, 1) + HOUR)},
        {"start_us": str(us(2027, 2, 1)), "end_us": str(us(2027, 3, 1))},
        {**whole, "years": [2026]},
        {"years": [2025, 2026], "start_us": str(us(2025, 1, 1)), "end_us": whole["end_us"]},
    ):
        closed = HypothesisRequest.model_validate({**req.model_dump(), **changes})
        with pytest.raises(ValueError, match="^reserved_period$"):
            compute_any(root, closed, None)
    monkeypatch.undo()
    # These two pass the rule and stop at the data, which end long before.
    edge = {"start_us": str(us(2025, 12, 1)), "end_us": str(us(2026, 1, 1))}
    for changes in (edge, {**whole, "final_of": other}):
        allowed = HypothesisRequest.model_validate({**req.model_dump(), **changes})
        with pytest.raises(fx_study.CoverageError):
            compute_any(root, allowed, None)


def test_the_form_closes_the_same_year():
    source = Path(__file__).parents[2] / "frontend/src/api/hypotheses.ts"
    text = source.read_text(encoding="utf-8")
    assert f"RESERVED_START = {trials.RESERVED.start_us:_}n;" in text
    assert f"end_us: '{trials.FINAL.end_us}'" in text


def test_runs_saved_before_the_rule_stay_readable_and_repeatable(hypothesis_input):
    store, req = hypothesis_input
    jobs = HypothesisJobs(store)
    try:
        old = {"start_us": str(us(2025, 6, 1)), "end_us": str(us(2026, 3, 1))}
        value = saved_value(interval("-1.0", "1.0"), **old)
        run = save(store, value, 1, key="old")
        assert jobs.read(run) == value
        request = HypothesisRequest.model_validate(value["request"])
        assert jobs.start("old", request)["run_id"] == run
        with pytest.raises(StorageError, match="reserved_period"):
            jobs.start("new", request)
    finally:
        jobs.close()


def walk(start, end, seed):
    """A synthetic random walk over the trading minutes of the period."""
    rng, price, lines = Random(seed), 110_000, [fx_m1.HEADER]
    for session in fx_m1.sessions(EURUSD, TimeRange(start, end)):
        for minute in range(session.start_us, session.end_us, MIN):
            opening, price = price, price + rng.randint(-9, 9)
            high = max(opening, price) + rng.randrange(4)
            low = min(opening, price) - rng.randrange(4)
            wall = datetime.fromtimestamp(minute // 1_000_000, timezone.utc).astimezone(
                zone_info(EURUSD.zone)
            )
            prices = "\t".join(
                f"{v // 100_000}.{v % 100_000:05d}" for v in (opening, high, low, price)
            )
            lines.append(f"{wall:%Y.%m.%d\t%H:%M}:00\t{prices}\t9\t0\t0")
    return ("\r\n".join(lines) + "\r\n").encode()


@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    """Seven weeks with one saved run, then the import of the reserved week."""
    tmp = tmp_path_factory.mktemp("final")
    store = Store(tmp / "owner")
    root = store.root / "fx-m1"
    start = us(2025, 3, 10)
    fx_m1.ingest(root, write(tmp, "a.csv", walk(start, us(2025, 4, 25, 21), 7)), EURUSD)
    entry = fx_study.list_series(root)[0]
    pinned = ("series_id", "series_family", "revision_id", "manifest_sha256")
    body = {
        **{key: entry[key] for key in pinned},
        "start_us": str(start),
        "end_us": str(RESERVED.start_us),
        "zone_tf_s": 300,
        "direction": "long",
        "setup": SWEEP,
    }
    jobs = HypothesisJobs(store)
    try:
        origin = finished(jobs, "origin", HypothesisRequest.model_validate(body))
        assert origin["state"] == "succeeded", origin
        assert jobs.read(origin["run_id"])["comparison"]["difference_ci_low_pp"] is not None
    finally:
        jobs.close()
    fx_m1.ingest(root, write(tmp, "b.csv", walk(FINAL.start_us, FINAL.end_us, 8)), EURUSD)
    store.close()
    return store.root, body, origin["run_id"]


@pytest.fixture
def scene(prepared, tmp_path, monkeypatch):
    owner, body, origin = prepared
    shutil.copytree(owner, tmp_path / "owner")
    monkeypatch.setattr(trials, "RESERVED", RESERVED)
    monkeypatch.setattr(trials, "FINAL", FINAL)
    store = Store(tmp_path / "owner")
    jobs = HypothesisJobs(store)
    try:
        yield store, jobs, body, origin
    finally:
        jobs.close()
        store.close()


def final_of(jobs, origin, **changes):
    request = jobs.final_check(origin)["request"]
    assert request is not None
    return HypothesisRequest.model_validate({**request, **changes})


def refusal(jobs, req):
    with pytest.raises(StorageError) as caught:
        jobs.admit(req)
    return str(caught.value)


def test_a_variant_is_checked_once_with_the_same_rules_on_a_newer_revision(scene, tmp_path):
    store, jobs, body, origin = scene
    source = jobs.read(origin)
    answer = jobs.final_check(origin)
    assert (answer["holdout"], answer["reason"], answer["run_id"]) == (trials.HOLDOUT, None, None)
    req = final_of(jobs, origin)
    assert req.revision_id != body["revision_id"] and req.series_id == body["series_id"]
    job = finished(jobs, "final", req)
    assert job["state"] == "succeeded", job
    value = jobs.read(job["run_id"])
    assert value["request"]["final_of"] == origin
    assert (value["spec"], value["spec_id"]) == (source["spec"], source["spec_id"])
    assert value["request"]["start_us"] == str(FINAL.start_us)
    assert value["comparison"]["entries"] > 0
    assert jobs.read(origin) == source
    assert "final_rank" not in value

    # The same key is the same run; any other way to the same variant names it.
    assert jobs.start("final", req) == job
    with pytest.raises(FinalExists) as caught:
        jobs.start("another", req)
    assert caught.value.run_id == job["run_id"]
    assert not store.heavy.locked()
    again = jobs.final_check(origin)
    assert (again["reason"], again["run_id"], again["request"]) == (
        "final_exists",
        job["run_id"],
        None,
    )
    assert refusal(jobs, req.model_copy(update={"final_of": job["run_id"]})) == (
        "final_origin_unavailable"
    )
    assert jobs.final_check(job["run_id"])["reason"] == "final_origin_unavailable"

    jobs.close()
    store.close()
    with TestClient(create_app(store.root, [], TOKEN), base_url=ORIGIN) as http:
        headers = login(http)
        rows = {r["id"]: r for r in http.get(BASE + "/history").json()["data"]["runs"]}
        assert rows[job["run_id"]]["final_of"] == origin
        assert "final_of" not in rows[origin]
        assert http.get(f"{BASE}/history/{origin}/final").json()["data"] == again
        assert http.get(f"{BASE}/history/{uuid4()}/final").status_code == 404
        payload = req.model_dump()
        checked = http.post(BASE + "/preflight", json=payload, headers=headers)
        assert checked.json()["data"] == {
            "available": False,
            "reason": "final_exists",
            "run_id": job["run_id"],
        }
        refused = http.post(
            BASE + "/jobs", json=payload, headers={**headers, "Idempotency-Key": "http"}
        )
        assert refused.status_code == 409
        assert refused.json()["error"]["code"] == "final_exists"
        assert refused.json()["error"]["details"] == [{"run_id": job["run_id"]}]
        for wrong in ("x", origin.upper().replace("-", ""), 5):
            bad = http.post(
                BASE + "/preflight", json={**payload, "final_of": wrong}, headers=headers
            )
            assert bad.status_code == 422

    _, market, _, _ = seed(tmp_path / "seed")
    snap = make(store.root, market, tmp_path / "repo")
    backup.restore(tmp_path / "repo", snap["snapshot_id"], tmp_path / "restored")
    other = Store(tmp_path / "restored" / "owner")
    service = HypothesisJobs(other)
    try:
        assert service.read(job["run_id"]) == value
        for name in FILES:
            paths = [r / "hypotheses" / job["run_id"] / name for r in (store.root, other.root)]
            assert paths[0].read_bytes() == paths[1].read_bytes()
        assert service.start("final", req)["run_id"] == job["run_id"]
        with pytest.raises(FinalExists):
            service.admit(req)
    finally:
        service.close()
        other.close()


def test_the_check_of_a_long_life_takes_its_history_from_the_year_before(scene):
    store, jobs, body, _ = scene
    # The evening of Sunday belongs to the week before the reserved one.
    sunday = walk(us(2025, 4, 27, 21), FINAL.start_us, 9)
    fx_m1.ingest(store.root / "fx-m1", write(store.root.parent, "c.csv", sunday), EURUSD)
    [entry] = fx_study.list_series(store.root / "fx-m1")
    newest = {key: entry[key] for key in ("revision_id", "manifest_sha256")}
    long = {**body, **newest, "setup": "swing-sweep-reclaim-v2"}
    origin = finished(jobs, "long", HypothesisRequest.model_validate(long))
    job = finished(jobs, "long-final", final_of(jobs, origin["run_id"]))
    assert job["state"] == "succeeded", job
    value = jobs.read(job["run_id"])
    # The cases that waited over the weekend before the reserved period are its own.
    assert int(value["history"]["start_us"]) < FINAL.start_us
    assert value["history"]["known_from_us"] is None
    assert value["summary"]["carried_in"] > 0
    assert jobs.final_check(origin["run_id"])["reason"] == "final_exists"


def test_the_check_of_a_level_from_hours_keeps_its_hours(scene):
    store, jobs, body, _ = scene
    hours = {"city": "tokyo", "start": "09:00", "end": "16:00"}
    session = {**body, "setup": "session-sweep-reclaim-v1", "level_hours": hours}
    origin = finished(jobs, "session", HypothesisRequest.model_validate(session))
    assert origin["state"] == "succeeded", origin
    value = jobs.read(origin["run_id"])
    # Seven weeks have too few entries for an interval, so the saved one is made up.
    known = {**value["comparison"], "difference_ci_low_pp": "1", "difference_ci_high_pp": "2"}
    run = save(store, {**value, "comparison": known, "events_sha256": empty_sha()}, 30)
    good = final_of(jobs, run)
    assert good.model_dump()["level_hours"] == hours
    other = {"level_hours": {**hours, "end": "17:00"}}
    assert refusal(jobs, final_of(jobs, run, **other)) == "final_mismatch"
    job = finished(jobs, "session-final", good)
    assert job["state"] == "succeeded", job
    checked = jobs.read(job["run_id"])
    assert (checked["request"]["level_hours"], checked["spec"]) == (hours, value["spec"])
    assert checked["summary"]["level_windows"]["total"] == 5  # The days of the reserved week.
    assert jobs.final_check(run)["reason"] == "final_exists"


def test_an_earlier_run_is_checked_with_the_timeframe_the_form_no_longer_shows(scene):
    """Four hours change nothing here but the usual wait, and the check keeps both as they were."""
    store, jobs, body, _ = scene
    old = {
        **body,
        "setup": "session-sweep-reclaim-v1",
        "zone_tf_s": 14_400,
        "plan": {"id": "risk-multiple-v1", "parameters": {"multiple": 2}},
        "level_hours": {"city": "london", "start": "00:00", "end": "08:00"},
    }
    origin = finished(jobs, "old", HypothesisRequest.model_validate(old))
    assert origin["state"] == "succeeded", origin
    value = jobs.read(origin["run_id"])
    # Seven weeks have too few entries for an interval, so the saved one is made up.
    made_up = {**value["trades"], "entries": 0, "evidence_sha256": empty_sha()}
    made_up["net"] = in_r(interval("1.0", "2.0"))["net"]
    run = save(store, {**value, "trades": made_up, "events_sha256": empty_sha()}, 40)
    good = final_of(jobs, run)
    assert good.zone_tf_s == 14_400 and good.model_dump()["parameters"]["reclaim_bars"] is None
    shorter = {"zone_tf_s": 300, "parameters": {"reclaim_bars": 48}}
    assert refusal(jobs, final_of(jobs, run, **shorter)) == "final_mismatch"
    job = finished(jobs, "old-final", good)
    assert job["state"] == "succeeded", job
    checked = jobs.read(job["run_id"])
    assert (checked["spec"], checked["spec_id"]) == (value["spec"], value["spec_id"])
    assert checked["spec"]["reclaim_bars"] == 48 and "trades" in checked
    assert jobs.final_check(run)["reason"] == "final_exists"


def test_every_difference_from_the_saved_run_is_refused(scene, monkeypatch):
    _, jobs, body, origin = scene
    good = final_of(jobs, origin)
    jobs.admit(good)
    # An explicit usual value is the same variant as an absent one.
    named = {**good.model_dump()["parameters"], "reclaim_bars": 3}
    jobs.admit(final_of(jobs, origin, parameters=named))
    for changes in (
        {"setup": None, "parameters": {}},
        {"direction": "short"},
        {"zone_tf_s": 3600},
        {"parameters": {**named, "reclaim_bars": 4}},
        {"parameters": {**named, "target_bars": 95}},
        {"series_id": "s2_" + "1" * 64},
        {"series_family": "fx-ticks-bid-v1"},
    ):
        assert refusal(jobs, final_of(jobs, origin, **changes)) == "final_mismatch", changes
    refuse_prices(monkeypatch)
    period = {"start_us": str(FINAL.start_us), "end_us": str(FINAL.end_us)}
    for changes in (
        {"end_us": str(FINAL.end_us - HOUR)},
        {"end_us": str(FINAL.end_us + HOUR)},
        {"start_us": str(FINAL.start_us + HOUR)},
        {"start_us": body["start_us"], "end_us": body["end_us"]},
    ):
        wrong = good.model_copy(update={**period, **changes})
        assert refusal(jobs, wrong) == "reserved_period", changes


def test_an_older_revision_is_not_the_data_of_the_saved_run(scene):
    store, jobs, body, origin = scene
    newest = final_of(jobs, origin)
    # A saved run on the newest revision cannot be checked on the one before it.
    value = jobs.read(origin)
    request = {**value["request"], "revision_id": newest.revision_id}
    request["manifest_sha256"] = newest.manifest_sha256
    later = save(store, {**value, "request": request, "events_sha256": empty_sha()}, 9)
    older = {key: body[key] for key in ("revision_id", "manifest_sha256")}
    assert refusal(jobs, final_of(jobs, later, **older)) == "final_mismatch"
    assert refusal(jobs, final_of(jobs, origin, **older)) == "final_data_incomplete"
    unknown = {"revision_id": str(uuid4())}
    assert refusal(jobs, final_of(jobs, origin, **unknown)) == "study_unavailable"
    swapped = {"manifest_sha256": body["manifest_sha256"]}
    assert refusal(jobs, final_of(jobs, origin, **swapped)) == "study_unavailable"


def empty_sha():
    return saved_value(None)["events_sha256"]


def test_only_a_whole_saved_run_with_an_interval_opens_the_year(scene):
    store, jobs, _, origin = scene
    good = final_of(jobs, origin)
    value = {**jobs.read(origin), "events_sha256": empty_sha()}
    few = {**value["comparison"], "difference_ci_low_pp": None, "difference_ci_high_pp": None}
    old = {key: item for key, item in value.items() if key != "comparison"}
    for number, saved in enumerate(({**value, "comparison": few}, old)):
        run = save(store, saved, number + 10)
        assert refusal(jobs, good.model_copy(update={"final_of": run})) == "final_no_interval"
        assert jobs.final_check(run)["reason"] == "final_no_interval"
    missing = good.model_copy(update={"final_of": str(uuid4())})
    assert refusal(jobs, missing) == "final_origin_unavailable"
    # Any damaged file of the saved run counts, not only its numbers.
    with (store.root / "hypotheses" / origin / "events.jsonl").open("ab") as out:
        out.write(b"\n")
    assert refusal(jobs, good) == "final_origin_unavailable"


def test_incomplete_data_leave_the_year_closed(scene, monkeypatch):
    store, jobs, _, origin = scene
    good = final_of(jobs, origin)
    monkeypatch.setattr(trials, "FINAL", TimeRange(FINAL.start_us, FINAL.end_us + 3 * DAY))
    late = good.model_copy(update={"end_us": str(FINAL.end_us + 3 * DAY)})
    assert refusal(jobs, late) == "final_data_incomplete"
    answer = jobs.final_check(origin)
    assert (answer["reason"], answer["request"]) == ("final_data_incomplete", None)
    with pytest.raises(StorageError, match="final_data_incomplete"):
        jobs.start("late", late)
    with store.db() as db:
        assert db.execute("SELECT count(*) FROM hypothesis_jobs").fetchone()[0] == 1


def test_only_a_saved_final_check_uses_up_the_variant(scene):
    store, jobs, _, origin = scene
    req = final_of(jobs, origin)
    job = jobs.start("cancelled", req)
    with pytest.raises(StorageError, match="job_busy"):
        jobs.start("meanwhile", req)
    jobs.cancel(job["job_id"])
    jobs.thread.join(30)
    assert jobs.detail(job["job_id"])["state"] == "cancelled"
    jobs.admit(req)
    # Another side is another variant; the same variant on ticks is not.
    saved = {**req.model_dump(), "final_of": origin}
    save(store, saved_value(interval("1.0", "2.0"), **{**saved, "direction": "short"}), 20)
    jobs.admit(req)
    ticks = {"series_family": "fx-ticks-bid-v1", "series_id": "s2_" + "2" * 64}
    run = save(store, saved_value(interval("1.0", "2.0"), **{**saved, **ticks}), 21)
    with pytest.raises(FinalExists) as caught:
        jobs.admit(req)
    assert caught.value.run_id == run


def test_tick_revisions_know_their_order_and_their_minutes(tmp_path):
    from tests.integration.test_fx_ticks import PROFILE, row, source

    root = tmp_path / "store"
    seen = []
    for number, name in enumerate(("a.csv", "b.csv")):
        rows = (row(f"12:0{n}:00.000") for n in range(3 * number, 3 * number + 3))
        fx_ticks.ingest(root, source(tmp_path / name, *rows), PROFILE)
        entry = next(iter(fx_ticks.active_study_series(root)))
        req = HypothesisRequest(
            **{key: entry[key] for key in ("series_id", "revision_id", "manifest_sha256")},
            series_family=entry["series_family"],
            start_us="0",
            end_us=str(DAY),
            direction="long",
            zone_tf_s=300,
        )
        profile, order, loaded = loaded_data(root, req)
        coverage = entry["coverage"]
        assert (profile, str(loaded[0].start_us)) == (PROFILE, coverage["start_us"])
        assert str(loaded[-1].end_us) == coverage["end_us"]
        seen.append(order)
    assert seen == sorted(set(seen))
    for change in ({"revision_id": str(uuid4())}, {"series_id": "s2_" + "3" * 64}):
        with pytest.raises(ValueError, match="mismatch"):
            loaded_data(root, req.model_copy(update=change))


def test_a_setup_of_a_day_is_checked_once_counted_and_restored(scene, tmp_path):
    """The whole life of a saved run: its final check, the counter, a repeat and a backup."""
    store, jobs, body, _ = scene
    sunday = walk(us(2025, 4, 27, 21), FINAL.start_us, 9)
    fx_m1.ingest(store.root / "fx-m1", write(tmp_path, "c.csv", sunday), EURUSD)
    [entry] = fx_study.list_series(store.root / "fx-m1")
    newest = {key: entry[key] for key in ("revision_id", "manifest_sha256")}
    rules = {"setup": "fvg-retest-rejection-swing-v2", "parameters": {"return_bars": 30}}
    day = {**body, **newest, **rules, "zone_tf_s": 86_400, "observation_tf_s": 3600}
    # Seven weeks of days are too few entries for an interval, so the first run is written.
    origin = save(store, saved_value(interval("0.1", "2.0"), **day), 10)
    before = trials.Attempts(store).summary()["total"]
    req = final_of(jobs, origin)
    job = finished(jobs, "day-final", req)
    assert job["state"] == "succeeded", job
    value = jobs.read(job["run_id"])
    assert value["spec"]["window_rule"] == "trading-calendar-release-half-open-v3"
    # The week has five days, and its cases began in the weeks before the reserved one.
    assert value["source"]["grids"][1]["session_bars"] == 5
    assert value["summary"]["carried_in"] > 0
    assert jobs.start("day-final", req) == job
    assert jobs.final_check(origin)["reason"] == "final_exists"
    after = trials.Attempts(store).summary()["total"]
    assert (after["finals"], after["variants"]) == (before["finals"] + 1, before["variants"])
    jobs.close()
    store.close()
    _, market, _, _ = seed(tmp_path / "seed")
    snap = make(store.root, market, tmp_path / "repo")
    backup.restore(tmp_path / "repo", snap["snapshot_id"], tmp_path / "restored")
    other = Store(tmp_path / "restored" / "owner")
    service = HypothesisJobs(other)
    try:
        assert service.read(job["run_id"]) == value
        assert service.start("day-final", req)["run_id"] == job["run_id"]
    finally:
        service.close()
        other.close()
