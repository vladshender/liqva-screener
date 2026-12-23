"""A run on several years as one saved record: start, progress, stop, damage, backup and count."""

import gzip
import hashlib
import shutil
import subprocess
import time
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from liqva import (
    backup,
    fx_m1,
    hypothesis_history as history,
    hypothesis_trials as trials,
)
from liqva.api import ORIGIN, create_app
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_run import DAY, HypothesisRequest
from liqva.services import hypothesis_jobs
from liqva.services.hypothesis_jobs import FinalExists, HypothesisJobs, YearsRefused
from liqva.storage import Store, StorageError
from liqva.study_worker import encoded
from tests.integration import short_years
from tests.integration.saved_hypotheses import interval, save, saved_value
from tests.integration.short_years import WORKER, body, ingest, request, short_year
from tests.integration.test_api import TOKEN, login
from tests.integration.test_hypothesis_backup import alterations
from tests.integration.test_hypothesis_jobs import finished
from tests.integration.test_hypothesis_trials import counts
from tests.integration.test_scoped_backup import make, seed
from tests.unit.test_fx_m1 import EURUSD, us

BASE = "/api/v2/research/hypotheses"
YEARS = [2019, 2021]  # Nothing is loaded for 2020.
SHORT = {2022: 7, 2023: 9}  # Days loaded of the three weeks.
FROM_2019, TO_2020 = str(us(2019, 1, 1)), str(us(2020, 12, 31, 22))
Y2024 = {"start_us": str(us(2024, 1, 1)), "end_us": str(us(2024, 12, 31, 22))}
ABOVE, BELOW = interval("0.1", "2.0"), interval("-2.0", "-0.1")


@pytest.fixture(scope="module")
def prepared(tmp_path_factory):
    """Two whole years, two incomplete ones, the reserved year and one saved run on two years."""
    tmp = tmp_path_factory.mktemp("saved-years")
    store = Store(tmp / "owner")
    root = store.root / "fx-m1"
    parts = [short_year(year) for year in (*YEARS, 2026)]
    for year, days in SHORT.items():
        start = short_year(year).start_us
        parts.append(TimeRange(start, start + days * DAY))
    with pytest.MonkeyPatch.context() as patch:
        short_years.cut(patch)
        ingest(root, tmp, EURUSD, parts)
        jobs = HypothesisJobs(store)
        try:
            job = finished(jobs, "origin", request(root, EURUSD, YEARS))
            assert job["state"] == "succeeded", job
        finally:
            jobs.close()
            store.close()
    return store.root, job["run_id"]


@pytest.fixture
def scene(prepared, tmp_path, monkeypatch):
    owner, origin = prepared
    shutil.copytree(owner, tmp_path / "owner")
    short_years.cut(monkeypatch)
    monkeypatch.setattr(trials, "FINAL", short_year(2026))
    store = Store(tmp_path / "owner")
    jobs = HypothesisJobs(store)
    try:
        yield store, jobs, origin
    finally:
        jobs.close()
        store.close()


def asked(store, years, **changes):
    return request(store.root / "fx-m1", EURUSD, years, **changes)


def nothing_new(store, origin):
    """Only the first run is left: no other row, no folder and no lock."""
    with store.db() as db:
        assert [r[0] for r in db.execute("SELECT id FROM hypothesis_runs")] == [origin]
    assert [p.name for p in (store.root / "hypotheses").iterdir()] == [origin]
    assert not store.heavy.locked()


def test_one_record_with_a_file_for_each_year(scene):
    store, jobs, origin = scene
    detail = jobs.read(origin)
    directory = store.root / "hypotheses" / origin
    assert {p.name for p in directory.iterdir()} == {
        *("request.json", "source.json", "result.json", "manifest.json"),
        *("events-2019.jsonl.gz", "events-2021.jsonl.gz"),
    }
    assert [row["year"] for row in detail["years"]] == detail["request"]["years"] == YEARS
    # The same request again is the same bytes in every file.
    again = finished(jobs, "again", asked(store, YEARS))
    assert again["state"] == "succeeded", again
    for path in directory.iterdir():
        if path.name != "manifest.json":
            other = store.root / "hypotheses" / again["run_id"] / path.name
            assert other.read_bytes() == path.read_bytes(), path.name
    assert jobs.start("again", asked(store, YEARS)) == again
    with pytest.raises(StorageError, match="idempotency_conflict"):
        jobs.start("again", asked(store, [2019]))


def test_http_answers_for_a_run_on_several_years(scene):
    store, jobs, origin = scene
    detail = jobs.read(origin)
    ordinary = saved_value(ABOVE)
    single = save(store, ordinary, 1)
    jobs.close()
    store.close()
    with TestClient(create_app(store.root, [], TOKEN), base_url=ORIGIN) as http:
        assert http.get(BASE + "/years").status_code == 401
        login(http)
        [series] = http.get(BASE + "/years").json()["data"]["series"]
        assert {k: series[k] for k in ("series_id", "revision_id")} == {
            k: detail["request"][k] for k in ("series_id", "revision_id")
        }
        assert series["years"] == [
            {"year": 2019, "whole": True, "reserved": False},
            {"year": 2021, "whole": True, "reserved": False},
            {"year": 2022, "whole": False, "reserved": False},
            {"year": 2023, "whole": False, "reserved": False},
            {"year": 2026, "whole": True, "reserved": True},
        ]
        assert http.get(BASE + "/years?x=1").status_code == 422
        rows = {r["id"]: r for r in http.get(BASE + "/history").json()["data"]["runs"]}
        assert rows[origin]["years"] == YEARS
        assert rows[origin]["candidates"] == detail["summary"]["candidates"]
        assert rows[origin]["comparison"] == {
            key: detail["comparison"][key] for key in rows[origin]["comparison"]
        }
        assert "years" not in rows[single]
        url = f"{BASE}/history/{origin}"
        assert http.get(url).json()["data"] == detail

        for row in detail["years"]:
            path = store.root / "hypotheses" / origin / history.year_file(row["year"])
            lines, found, cursor = gzip.decompress(path.read_bytes()).splitlines(), [], None
            while True:
                extra = {} if cursor is None else {"cursor": cursor}
                page = http.get(url + "/transitions", params={"year": row["year"], **extra})
                value = page.json()["data"]
                assert value["event_count"] == len(lines) and value["offset"] == len(found)
                found += value["rows"]
                cursor = value["next_cursor"]
                if cursor is None:
                    break
            assert [encoded(event) for event in found] == lines
        # A page belongs to its year, and every year has to be named.
        first = http.get(url + "/transitions?year=2019&limit=1").json()["data"]["next_cursor"]
        assert first == f"{origin}:2019:1"
        for wrong, status in (
            ({"year": 2021, "cursor": first}, 400),
            ({"cursor": first}, 422),
            ({}, 422),
            ({"year": 2020}, 422),
            ({"year": "x"}, 422),
        ):
            assert http.get(url + "/transitions", params=wrong).status_code == status, wrong
        plain = f"{BASE}/history/{single}/transitions"
        assert http.get(plain).json()["data"]["rows"] == []
        assert http.get(plain + "?year=2025").status_code == 422


@pytest.mark.parametrize(
    "years,reason,named",
    [
        ([2019, 2026], "reserved_period", [2026]),
        ([2026], "reserved_period", [2026]),
        ([2024, 2026, 2027], "reserved_period", [2026, 2027]),
        ([2019, 2020, 2021], "years_not_loaded", [2020]),
        ([2018, 2019, 2020, 2024], "years_not_loaded", [2018, 2020, 2024]),
    ],
)
def test_a_year_that_cannot_be_used_is_named_and_nothing_starts(
    scene, monkeypatch, years, reason, named
):
    store, jobs, origin = scene
    values = body(store.root / "fx-m1", EURUSD, years)

    def opened(*_args, **_kwargs):
        pytest.fail("price data must stay closed")

    for name in ("minutes", "completed", "check_manifest"):
        monkeypatch.setattr(fx_m1.Reader, name, opened)
    with pytest.raises(YearsRefused) as caught:
        jobs.start("direct", HypothesisRequest.model_validate(values))
    assert (str(caught.value), caught.value.years) == (reason, named)
    nothing_new(store, origin)
    jobs.close()
    store.close()
    with TestClient(create_app(store.root, [], TOKEN), base_url=ORIGIN) as http:
        headers = login(http)
        check = http.post(BASE + "/preflight", json=values, headers=headers).json()["data"]
        assert check == {"available": False, "reason": reason, "years": named}
        answer = http.post(
            BASE + "/jobs", json=values, headers={**headers, "Idempotency-Key": "http"}
        )
        assert answer.status_code == 409
        assert answer.json()["error"]["code"] == reason
        assert answer.json()["error"]["details"] == [{"year": str(year)} for year in named]


def test_all_incomplete_years_are_named_and_nothing_is_saved(scene):
    store, jobs, origin = scene
    job = finished(jobs, "partial", asked(store, [2019, 2022, 2023]))
    assert (job["state"], job["error_code"], job["run_id"]) == (
        "failed",
        "fx_study_insufficient_coverage",
        None,
    )
    assert "2022 (" in job["message"] and "2023 (" in job["message"]
    assert "2019" not in job["message"]
    nothing_new(store, origin)


def worker(action):
    """The worker that does something else instead of calculating the second year."""
    return WORKER.replace(
        "# HERE",
        f"""
import os, pathlib, sys, time
from liqva import hypothesis_years
real, seen = hypothesis_years.calculate, []
def calculate(*args):
    seen.append(args)
    if len(seen) == 2:
        args[-1]("evaluating", 300, 1)
        (pathlib.Path(sys.argv[1]).parents[1] / "second-year").touch()
        {action}
    return real(*args)
hypothesis_years.calculate = calculate
""",
    )


def until_second_year(jobs, identifier):
    limit = time.monotonic() + 60
    while time.monotonic() < limit:
        progress = jobs.detail(identifier)["progress"]
        if progress and progress["year"]["number"] == 2 and progress["stage"] == "evaluating":
            return progress
        time.sleep(0.02)
    pytest.fail("the second year has not started")


def test_cancelled_in_the_second_year_leaves_nothing(scene, monkeypatch):
    store, jobs, origin = scene
    short_years.cut(monkeypatch, worker("time.sleep(300)"))
    job = jobs.start("cancel", asked(store, YEARS))
    progress = until_second_year(jobs, job["job_id"])
    assert progress["year"] == {"step": "computing", "number": 2, "total": 2, "year": 2021}
    stage = store.root / "hypotheses" / (".stage-" + job["job_id"])
    assert (stage / "events-2019.jsonl.gz").stat().st_size > 0
    jobs.cancel(job["job_id"])
    jobs.thread.join(30)
    done = jobs.detail(job["job_id"])
    assert (done["state"], done["run_id"], done["progress"]) == ("cancelled", None, None)
    nothing_new(store, origin)


def test_a_crash_in_the_second_year_leaves_nothing(scene, monkeypatch):
    store, jobs, origin = scene
    short_years.cut(monkeypatch, worker("os._exit(9)"))
    job = finished(jobs, "crash", asked(store, YEARS))
    assert (job["state"], job["error_code"]) == ("failed", "study_unavailable")
    assert (store.root / "second-year").exists()
    nothing_new(store, origin)


def test_the_application_stopped_in_the_second_year_keeps_no_part(scene):
    store, jobs, origin = scene
    jobs.close()
    identifier = str(uuid4())
    with store.db() as db:
        db.execute(
            "INSERT INTO hypothesis_jobs VALUES(?,?,?,'running',1,1,NULL,NULL,NULL)",
            (identifier, "stopped", "0" * 64),
        )
    stage = store.root / "hypotheses" / (".stage-" + identifier)
    stage.mkdir()
    name = "events-2019.jsonl.gz"
    shutil.copy(store.root / "hypotheses" / origin / name, stage / name)
    again = HypothesisJobs(store)
    try:
        assert again.detail(identifier)["state"] == "interrupted"
        nothing_new(store, origin)
    finally:
        again.close()


@pytest.mark.parametrize("seconds,enough", [(50, True), (70, False)])
def test_the_time_limit_is_for_one_year(scene, tmp_path, monkeypatch, seconds, enough):
    """Every step lasts the given time against the limit of 60 seconds."""
    _, jobs, _ = scene
    clock = [0.0]
    steps = [f"{step}-{n:02d}-30-{1990 + n}" for step in (0, 1) for n in range(1, 31)]
    stage = tmp_path / "stage"
    stage.mkdir()

    class Child:
        def wait(self, timeout):
            if not steps:
                return 0
            if clock[0] % seconds == 0:
                (stage / f"progress-{steps.pop(0)}-1-0300-{0:018d}").touch()
            clock[0] += 10
            raise subprocess.TimeoutExpired("worker", timeout)

    assert hypothesis_jobs.CHILD_SECONDS == 60
    monkeypatch.setattr(hypothesis_jobs.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(hypothesis_jobs, "spawn_worker", lambda *_a, **_k: Child())
    monkeypatch.setattr(hypothesis_jobs, "reap_worker", lambda _child: None)
    if enough:
        jobs._child(stage)
        assert clock[0] > 2900
    else:
        with pytest.raises(ValueError, match="study_timeout"):
            jobs._child(stage)
        assert clock[0] < 100


def test_a_damaged_or_missing_year_is_not_opened(scene):
    store, jobs, origin = scene
    detail = jobs.read(origin)
    for case in alterations(store.root / "hypotheses" / origin):
        if case == "extra":
            continue
        with pytest.raises(StorageError, match="study_unavailable"):
            jobs.read(origin)
            pytest.fail(case)
    assert jobs.read(origin) == detail


def test_only_files_that_agree_with_the_result_are_published(tmp_path, monkeypatch):
    lines = b'{"n":1}\n' * 1000
    value = saved_value(ABOVE, years=[2019, 2020], start_us=FROM_2019, end_us=TO_2020)
    for row in value["years"]:
        row.update(event_count=1000, events_sha256=hashlib.sha256(lines).hexdigest())
    value["event_count"] = 2000

    def publish(change=lambda _value: None, second=lines, name="events-2020.jsonl.gz"):
        stage = tmp_path / str(uuid4())
        stage.mkdir()
        result = {**value, "years": [dict(row) for row in value["years"]]}
        change(result)
        history.put(stage / "request.json", encoded(value["request"]))
        history.put(stage / "source.json", b"{}")
        history.put(stage / "result.json", encoded(result))
        history.put(stage / "events-2019.jsonl.gz", gzip.compress(lines, mtime=0))
        history.put(stage / name, gzip.compress(second, mtime=0))
        return history.publish(stage, str(uuid4()))

    assert publish()
    for wrong in (
        {"change": lambda v: v.update(event_count=1999)},
        {"change": lambda v: v["years"].reverse()},
        {"change": lambda v: v["years"].pop()},
        {"change": lambda v: v["summary"]["terminal"].update(reached=1)},
        {"change": lambda v: v["request"].update(direction="short")},
        {"second": lines + b"{}\n"},
        {"name": "events-2021.jsonl.gz"},
    ):
        with pytest.raises((ValueError, OSError)):
            publish(**wrong)
            pytest.fail(str(wrong))
    # A small file may not unpack into more than one period may hold.
    monkeypatch.setitem(history.FILES, "events.jsonl", len(lines) - 1)
    with pytest.raises(ValueError, match="hypothesis_artifact_limit"):
        publish()


def test_backup_keeps_every_year_and_refuses_a_damaged_one(scene, tmp_path):
    store, jobs, origin = scene
    detail = jobs.read(origin)
    jobs.close()
    store.close()
    _, market, _, _ = seed(tmp_path / "seed")
    repo, source = tmp_path / "repo", store.root / "hypotheses" / origin
    for case in alterations(source):
        with pytest.raises((ValueError, OSError)):
            make(store.root, market, repo)
            pytest.fail(case)
        assert not (repo / "snapshots").exists(), case
    snap = make(store.root, market, repo)
    prefix = f"owner/hypotheses/{origin}/"
    names = {p.name for p in source.iterdir()}
    assert {p for p in snap["files"] if p.startswith("owner/hypotheses/")} == {
        prefix + name for name in names
    }
    sid = snap["snapshot_id"]
    stored = repo / "snapshots" / sid / "files/owner/hypotheses" / origin
    restored = tmp_path / "restored"
    for case in alterations(stored):
        for action in (
            lambda: backup.verify_snapshot(repo, sid),
            lambda: backup.restore(repo, sid, restored),
        ):
            with pytest.raises((ValueError, OSError)):
                action()
                pytest.fail(case)
        assert not restored.exists(), case
    assert backup.verify_snapshot(repo, sid)["status"] == "backup_verified"
    backup.restore(repo, sid, restored)
    for name in names:
        copy = restored / "owner/hypotheses" / origin / name
        assert copy.read_bytes() == (source / name).read_bytes()
    other = Store(restored / "owner")
    service = HypothesisJobs(other)
    try:
        assert service.read(origin) == detail
    finally:
        service.close()
        other.close()


def test_a_run_on_several_years_is_one_check(tmp_path):
    store = Store(tmp_path / "owner")
    HypothesisJobs(store).close()

    def years(chosen, comparison, number, **extra):
        edges = {
            "start_us": str(us(chosen[0], 1, 1)),
            "end_us": str(us(chosen[-1], 12, 31, 22)),
        }
        save(store, saved_value(comparison, years=chosen, **edges, **extra), number, number)

    try:
        years([2019, 2020, 2024], BELOW, 1)
        years([2019, 2020, 2024], ABOVE, 2)  # The same check again: the newest one stands.
        years([2019, 2024], BELOW, 3)  # The same edges, other years.
        save(store, saved_value(ABOVE, **Y2024), 4, 4)
        years([2019, 2020, 2024], ABOVE, 5, direction="short")
        total = trials.Attempts(store).summary()["total"]
        assert total == counts(2, 4, above=3, below=1, unreadable=0)
        run = next((store.root / "hypotheses").glob("*-000000000005"))
        (run / "events-2020.jsonl.gz").unlink()
        # The count reads the result only, exactly as with the events of one period.
        assert trials.Attempts(store).summary()["total"] == total
        (run / "result.json").unlink()
        total = trials.Attempts(store).summary()["total"]
        assert total == counts(1, 3, above=2, below=1, unreadable=1)
    finally:
        store.close()


def test_the_final_check_opens_from_a_run_on_several_years(scene):
    store, jobs, origin = scene
    saved = jobs.read(origin)
    answer = jobs.final_check(origin)
    assert (answer["reason"], answer["run_id"]) == (None, None)
    asked_for = answer["request"]
    period = short_year(2026)
    changed = {
        "start_us": str(period.start_us),
        "end_us": str(period.end_us),
        "final_of": origin,
    }
    expected = {key: item for key, item in saved["request"].items() if key != "years"}
    # The final request has no years: it is the one that a single period gives too.
    assert asked_for == {**expected, **changed}
    req = HypothesisRequest.model_validate(asked_for)
    for changes in (
        {"direction": "short"},
        {"zone_tf_s": 3600},
        {"parameters": {"target_bars": 5}},
    ):
        other = HypothesisRequest.model_validate({**asked_for, **changes})
        with pytest.raises(StorageError, match="final_mismatch"):
            jobs.admit(other)
    job = finished(jobs, "final", req)
    assert job["state"] == "succeeded", job
    value = jobs.read(job["run_id"])
    assert value["format"] == "fx-hypothesis-v1" and value["spec_id"] == saved["spec_id"]
    with pytest.raises(FinalExists) as caught:
        jobs.admit(req)
    assert caught.value.run_id == job["run_id"]
    assert jobs.final_check(origin)["reason"] == "final_exists"
    assert trials.Attempts(store).summary()["total"]["finals"] == 1


@pytest.mark.parametrize(
    "loaded,years",
    [
        ([], {}),
        # A yearly export: the market opens at 22:00 on 1 January and closes on 31 December.
        ([((2024, 1, 1, 22), (2024, 12, 31, 22))], {2024: True}),
        ([((2024, 1, 1, 22, 3), (2024, 12, 31, 21, 57))], {2024: True}),
        ([((2022, 1, 2, 22), (2024, 12, 31, 22))], {2022: True, 2023: True, 2024: True}),
        ([((2023, 6, 1), (2024, 3, 1))], {2023: False, 2024: False}),
        # A lost trading week in the middle, then a lost year.
        (
            [((2024, 1, 1, 22), (2024, 5, 3, 21)), ((2024, 5, 12), (2024, 12, 31, 22))],
            {2024: False},
        ),
        ([((2020, 3, 2), (2020, 3, 4)), ((2022, 3, 1), (2022, 3, 3))], {2020: False, 2022: False}),
        # Before the first session of the next year there is nothing to calculate in it.
        ([((2024, 1, 1, 22), (2025, 1, 1, 21))], {2024: True}),
    ],
)
def test_a_year_is_offered_when_any_of_its_sessions_is_loaded(loaded, years):
    spans = [TimeRange(us(*start), us(*end)) for start, end in loaded]
    assert trials.loaded_years(EURUSD, spans) == years
