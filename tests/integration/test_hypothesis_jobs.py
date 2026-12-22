import pytest

from liqva import fx_study
from liqva.hypothesis_run import HypothesisRequest, compute, DAY
from liqva.services.hypothesis_jobs import HypothesisJobs
from liqva.storage import Store, StorageError
from tests.integration.test_hypothesis_fx import prepared_inputs
from tests.unit.test_fx_m1 import MIN, us


@pytest.fixture
def hypothesis_input(tmp_path):
    start = us(2025, 3, 10, 4)
    end = start + 240 * MIN
    prepared_inputs(tmp_path, start, end, delay=True)
    store = Store(tmp_path / "owner")
    root = store.root / "fx-m1"
    (tmp_path / "store").rename(root)
    entry = fx_study.list_series(root)[0]
    req = HypothesisRequest(
        **{k: entry[k] for k in ("series_id", "series_family", "revision_id", "manifest_sha256")},
        start_us=str(start),
        end_us=str(end),
        zone_tf_s=3600,
        direction="long",
    )
    try:
        yield store, req
    finally:
        store.close()


def test_chunk_boundary_and_coverage(hypothesis_input, tmp_path):
    store, req = hypothesis_input
    root = store.root / "fx-m1"
    for name, chunk in (("a", 28 * DAY), ("b", 60 * MIN)):
        out = tmp_path / name
        out.mkdir()
        result = compute(root, req, out, chunk_us=chunk)
        assert result["summary"]["candidates"] == 1
    for file in ("result.json", "events.jsonl"):
        assert (tmp_path / "a" / file).read_bytes() == (tmp_path / "b" / file).read_bytes()
    with pytest.raises(fx_study.CoverageError):
        compute(root, req.model_copy(update={"end_us": str(int(req.end_us) + DAY)}), None)


def finished(jobs, key, req):
    job = jobs.start(key, req)
    jobs.thread.join(30)
    assert not jobs.thread.is_alive()
    return jobs.detail(job["job_id"])


def test_owned_child_restart_idempotency_replay_and_corruption(hypothesis_input):
    store, req = hypothesis_input
    jobs = HypothesisJobs(store)
    try:
        first = finished(jobs, "one", req)
        assert first["state"] == "succeeded", first
        assert jobs.start("one", req) == first
        with pytest.raises(StorageError, match="idempotency_conflict"):
            jobs.start("one", req.model_copy(update={"direction": "short"}))
        repeat = finished(jobs, "two", req)
        assert repeat["state"] == "succeeded"
        p, q = (jobs.base / v["run_id"] for v in (first, repeat))
        for file in ("source.json", "result.json", "events.jsonl", "request.json"):
            assert (p / file).read_bytes() == (q / file).read_bytes()
    finally:
        jobs.close()
    again = HypothesisJobs(store)
    try:
        assert again.read(first["run_id"])["summary"]["candidates"] == 1
        (p / "source.json").write_bytes(b"{}")
        with pytest.raises(StorageError, match="study_unavailable"):
            again.read(first["run_id"])
    finally:
        again.close()


def test_cancellation_and_heavy_owner(hypothesis_input):
    store, req = hypothesis_input
    jobs = HypothesisJobs(store)
    try:
        store.heavy.acquire()
        try:
            with pytest.raises(StorageError, match="job_busy"):
                jobs.start("one", req)
        finally:
            store.heavy.release()
        job = jobs.start("two", req)
        jobs.cancel(job["job_id"])
        jobs.thread.join(30)
        assert jobs.detail(job["job_id"])["state"] == "cancelled"
        assert not store.heavy.locked()
        assert not list(jobs.base.iterdir())
    finally:
        jobs.close()


def test_period_bounded_by_utc_anniversary(hypothesis_input):
    _, req = hypothesis_input

    def period(year, days):
        start = us(year, 1, 1, 0)
        return {**req.model_dump(), "start_us": str(start), "end_us": str(start + days * DAY)}

    assert HypothesisRequest.model_validate(period(2024, 366))
    with pytest.raises(ValueError, match="study_bounds"):
        HypothesisRequest.model_validate(period(2025, 366))
