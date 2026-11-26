from dataclasses import replace
import json
import os
from pathlib import Path
import subprocess
import sys
from threading import Event, Thread
import time
from uuid import uuid4
import zipfile

import duckdb
import pytest

from liqva.domain import Span
from liqva.ingest import Source, catalogue
from liqva.services.jobs import Jobs, TERMINAL, now_us
from liqva.storage import Limits, StorageError, Store, series_key
from scripts.provision_fixture import provision


def setup(tmp_path: Path) -> tuple[Store, list[Source], Jobs]:
    provision(tmp_path / "inbox")
    sources = catalogue(tmp_path / "inbox")
    store = Store(tmp_path / "store")
    return store, sources, Jobs(store, sources)


def wait(jobs: Jobs, job_id: str) -> dict:
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        result = jobs.store.job(job_id)
        if result["state"] in TERMINAL:
            # Wait until the worker releases native state, not merely the SQLite success.
            with jobs.store.heavy:
                return result
        time.sleep(0.01)
    raise AssertionError("job did not finish")


def run(jobs: Jobs, source: Source, key: str | None = None) -> dict:
    return wait(jobs, jobs.enqueue(source.source_file_id, key or str(uuid4()), {})["id"])


def reserve(jobs: Jobs, source: Source) -> str:
    job_id = str(uuid4())
    with jobs.store.db() as db:
        db.execute(
            "INSERT INTO import_jobs(id,request_key,body_hash,source_id,state,created_us,heartbeat_us) "
            "VALUES(?,?,?,?,'queued',?,?)",
            (job_id, job_id, "hash", source.source_file_id, now_us(), now_us()),
        )
    return job_id


def changed(source: Source, rows: str, *, day: str | None = None) -> Source:
    from liqva.storage import file_hash

    path = source.root / (str(uuid4()) + ".zip")
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("input.csv", rows)
    return replace(
        source,
        relative=path.name,
        sha256=file_hash(path),
        size=path.stat().st_size,
        source_file_id=str(uuid4()),
        day=day or source.day,
    )


def test_snapshot_idempotency_isolation_and_corruption(tmp_path: Path) -> None:
    store, sources, jobs = setup(tmp_path)
    try:
        first = run(jobs, sources[0], "same")
        assert first["state"] == "succeeded", first
        assert jobs.enqueue(sources[0].source_file_id, "same", {})["id"] == first["id"]
        with pytest.raises(StorageError, match="idempotency_conflict"):
            jobs.enqueue(sources[0].source_file_id, "same", {"different": True})
        assert run(jobs, sources[0])["revision_id"] == first["revision_id"]
        for source in sources[1:]:
            assert run(jobs, source)["state"] == "succeeded"
        assert len(store.series()) == 3
        snap = store.snapshot(series_key(sources[0].identity))
        part = snap["partitions"]["2026-11-17"]
        assert part["rows"] == "7" and part["duplicates"] == "0"
        path = store.artifact(part["files"][0]["path"])
        with duckdb.connect() as db:
            assert (
                db.execute(
                    "SELECT source_event_id FROM read_parquet(?) LIMIT 1", [str(path)]
                ).fetchone()[0]
                == 9007199254740993
            )
        with pytest.raises(StorageError, match="writer_busy"):
            Store(store.root)
        path.write_bytes(b"corrupt")
    finally:
        jobs.close()
        store.close()
    reopened = Store(tmp_path / "store")
    try:
        with pytest.raises(StorageError, match="revision_unavailable"):
            reopened.snapshot(series_key(sources[0].identity))
    finally:
        reopened.close()


@pytest.mark.parametrize(
    "phase", ["before_rename", "after_rename", "before_commit", "after_commit"]
)
def test_restart_publication_boundaries(tmp_path: Path, phase: str) -> None:
    store, sources, jobs = setup(tmp_path)
    first = run(jobs, sources[0])
    assert first["state"] == "succeeded", first
    # Add a different date to create a new series snapshot which inherits the old partition.
    new = changed(sources[0], "999,100,0.1,10,1794960000000000,false,true\n", day="2026-11-18")
    new = replace(new, complete=(), excluded=())
    jobs.sources[new.source_file_id] = new
    job_id = reserve(jobs, new)

    class Crash(BaseException):
        pass

    def crash(point: str) -> None:
        if point == phase:
            raise Crash()

    with pytest.raises(Crash):
        jobs.run(job_id, crash)
    jobs.close()
    store.close()
    store = Store(tmp_path / "store")
    try:
        snap = store.snapshot(series_key(new.identity))
        assert (
            store.snapshot(series_key(new.identity), first["revision_id"])["revision_id"]
            == first["revision_id"]
        )
        if phase == "after_commit":
            assert store.job(job_id)["state"] == "succeeded"
            assert len(snap["partitions"]) == 2
        else:
            assert store.job(job_id)["state"] == "interrupted"
            assert snap["revision_id"] == first["revision_id"]
    finally:
        store.close()


def test_cross_chunk_date_conflicts_and_coverage_regression(tmp_path: Path) -> None:
    store, sources, jobs = setup(tmp_path)
    try:
        assert run(jobs, sources[0])["state"] == "succeeded"
        original = store.snapshot(series_key(sources[0].identity))
        bad = changed(
            sources[0],
            "9007199254740993,101,0.1,10.1,1794960000000000,false,true\n",
            day="2026-11-18",
        )
        bad = replace(bad, complete=(), excluded=())
        jobs.sources[bad.source_file_id] = bad
        assert run(jobs, bad)["error"] == "identity_conflict"
        bad = changed(
            sources[0],
            "1,100,1,100,1794873600000000,false,true\n1,101,1,101,1794873600000000,false,true\n",
        )
        jobs.sources[bad.source_file_id] = bad
        store.limits = replace(store.limits, batch_rows=1)
        assert run(jobs, bad)["error"] == "identity_conflict"
        regressed = replace(
            bad, source_file_id=str(uuid4()), complete=(Span(1794873600000000, 1794873660000000),)
        )
        jobs.sources[regressed.source_file_id] = regressed
        assert run(jobs, regressed)["error"] == "coverage_regression"
        assert store.snapshot(series_key(bad.identity)) == original
    finally:
        jobs.close()
        store.close()


def test_disk_cancel_and_slot_readiness(tmp_path: Path) -> None:
    store, sources, jobs = setup(tmp_path)
    try:
        store.limits = Limits(spill_bytes=100)
        assert run(jobs, sources[0])["error"] == "disk_capacity"
        store.limits = Limits(batch_rows=1)
        entered, release = Event(), Event()
        job_id = reserve(jobs, sources[0])

        def pause(phase: str) -> None:
            if phase == "batch":
                entered.set()
                assert release.wait(5)

        thread = Thread(target=jobs.run, args=(job_id, pause))
        thread.start()
        assert entered.wait(5)
        jobs.cancel(job_id)
        assert not store.heavy.acquire(blocking=False)
        release.set()
        thread.join(5)
        assert not thread.is_alive()
        assert store.job(job_id)["state"] == "cancelled"
        assert store.heavy.acquire(blocking=False)
        store.heavy.release()
        assert not store.series()
    finally:
        jobs.close()
        store.close()


def test_bounded_100k_dedup(tmp_path: Path) -> None:
    store, sources, jobs = setup(tmp_path)
    try:
        # A repeated ID on opposite sides of the 100k batch boundary, no day-sized Python set.
        rows = "".join(f"{i},100,0.1,10,1794873600000000,false,true\n" for i in range(100001))
        large = changed(sources[0], rows + "0,100,0.1,10,1794873600000000,false,true\n")
        jobs.sources[large.source_file_id] = large
        result = run(jobs, large)
        assert result["state"] == "succeeded", result
        part = store.snapshot(series_key(large.identity))["partitions"][large.day]
        assert part["rows"] == "100001" and part["duplicates"] == "1"
        assert not list((store.root / "staging").iterdir())
        assert (
            json.loads((sources[0].root / "sources.json").read_text())[0]["file"]
            == sources[0].relative
        )
    finally:
        jobs.close()
        store.close()


@pytest.mark.parametrize("phase", ["before_commit", "after_commit"])
def test_actual_process_exit(tmp_path: Path, phase: str) -> None:
    store, sources, jobs = setup(tmp_path)
    first = run(jobs, sources[0])
    assert first["state"] == "succeeded", first
    jobs.close()
    job_id = reserve(jobs, sources[1])
    store.close()
    script = """
import os,sys
from pathlib import Path
from liqva.storage import Store
from liqva.ingest import catalogue
from liqva.services.jobs import Jobs
s=Store(Path(sys.argv[1])/'store')
j=Jobs(s,catalogue(Path(sys.argv[1])/'inbox'))
j.run(sys.argv[2],lambda phase: os._exit(77) if phase==sys.argv[3] else None)
"""
    result = subprocess.run(
        [sys.executable, "-c", script, str(tmp_path), job_id, phase],
        env={**os.environ, "PYTHONPATH": "backend"},
        timeout=15,
    )
    assert result.returncode == 77
    store = Store(tmp_path / "store")
    try:
        assert store.job(job_id)["state"] == (
            "succeeded" if phase == "after_commit" else "interrupted"
        )
        assert (
            store.snapshot(series_key(sources[0].identity))["revision_id"] == first["revision_id"]
        )
        assert len(store.series()) == (2 if phase == "after_commit" else 1)
    finally:
        store.close()


def test_running_native_interrupt_and_queue_capacity(tmp_path: Path) -> None:
    store, sources, jobs = setup(tmp_path)
    entered = Event()
    try:
        job_id = reserve(jobs, sources[0])

        def native_work(phase: str) -> None:
            if phase == "native_ready":
                entered.set()
                jobs.native.execute(
                    "SELECT sum(a.i*b.i) FROM range(1000000) a(i), range(1000000) b(i)"
                )

        thread = Thread(target=jobs.run, args=(job_id, native_work))
        thread.start()
        assert entered.wait(5)
        time.sleep(0.05)
        jobs.cancel(job_id)
        thread.join(5)
        assert not thread.is_alive()
        assert store.job(job_id)["state"] == "cancelled"
        assert store.heavy.acquire(blocking=False)
        queued = [jobs.enqueue(sources[0].source_file_id, str(uuid4()), {}) for _ in range(5)]
        with pytest.raises(StorageError, match="job_busy"):
            jobs.enqueue(sources[0].source_file_id, str(uuid4()), {})
        for job in queued:
            jobs.cancel(job["id"])
        store.heavy.release()
        for job in queued:
            assert wait(jobs, job["id"])["state"] == "cancelled"
    finally:
        jobs.close()
        store.close()
