"""Real spawned kernel/secured HTTP, synthetic evidence only; lifecycle and commit faults."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import replace
from decimal import Decimal
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from threading import Barrier, Event, Thread
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from liqva import backup
from liqva.api import ORIGIN, create_app
from liqva.domain.completed_bars import QualityPolicy, QualitySpan, iter_completed_bars
from liqva.sdk import open_reader
from liqva.services import study_jobs as jobs
from liqva.services.sync_operations import SyncOperations
from liqva.storage import Store, StorageError, canonical
from liqva.study_history import StudyHistory, example_provenance
from liqva.study_job_contract import StudyRequest
from scripts.event_study_example import example_result
from tests.integration.test_api import TOKEN, login
from tests.integration.test_scoped_backup import seed

BASE = "/api/v2/research"
MINUTE = 60_000_000
START = 1735689600000000
REVISION = "00000000-0000-4000-8000-000000000001"
SERIES = "s2_" + "a" * 64
HASH = "b" * 64
PRICES = (100, 120, 100, 110, 100, 90, 90)


def body():
    return dict(
        series_id=SERIES,
        revision_id=REVISION,
        manifest_sha256=HASH,
        start_us=str(START),
        end_us=str(START + 7 * MINUTE),
        timeframe_s="60",
        left="1",
        right="1",
        side="high",
        horizons_us=[str(MINUTE), str(2 * MINUTE)],
        max_delay_us="0",
        controls_us=[str(START + 4 * MINUTE), str(START + 6 * MINUTE)],
        overlap="allow",
    )


class FixtureReader:
    def __init__(self, control):
        self.control = control

    def dataset_ref(self, *, series_id, revision_id):
        if (series_id, revision_id) != (SERIES, REVISION):
            raise ValueError("fixture_ref_unknown")
        return replace(
            example_result().protocol.series.bars.dataset,
            series_id=SERIES,
            revision_id=REVISION,
            manifest_sha256=HASH,
            provenance_json=canonical({"coverage": "complete", "synthetic": True}),
        )

    def iter_bars(self, ref, request, *, quality_policy):
        reader = self

        class Stream:
            status = "pending"
            quality = QualityPolicy(
                "synthetic-evidence-v1",
                (QualitySpan(request.range, "complete", "synthetic-only-v1"),),
            )

            def __iter__(self):
                facts = (
                    (START + i * MINUTE + 1, i, Decimal(p), Decimal(1), False)
                    for i, p in enumerate(PRICES)
                )
                for bar in iter_completed_bars(
                    facts, request, self.quality, input_scope="fixture-v1"
                ):
                    reader.control.check()
                    yield (bar,)
                self.status = "complete"

        return Stream()


def fixture_reader(monkeypatch):
    @contextmanager
    def opened(root, store, control):
        assert store.heavy.locked() and not store.writer.closed
        try:
            yield FixtureReader(control)
        finally:
            assert store.heavy.locked() and not store.writer.closed

    monkeypatch.setattr(jobs, "_open_reader_owned", opened)


@contextmanager
def client_at(tmp, monkeypatch, *, qualified=True):
    if qualified:
        fixture_reader(monkeypatch)
    app = create_app(tmp / "owner", [], TOKEN, native_metadata_root=tmp / "market")
    with TestClient(app, base_url=ORIGIN) as client:
        yield client, app.state.study_jobs


def post(client, headers, value=None, key="study-key"):
    return client.post(
        BASE + "/jobs", json=value or body(), headers={**headers, "Idempotency-Key": key}
    )


def finished(service, identifier):
    assert service.thread is not None
    service.thread.join(15)
    assert not service.thread.is_alive()
    assert not service.store.heavy.locked()
    if service.child is not None:
        assert service.child.poll() is not None
    return service.detail(identifier)


def test_real_child_http_restart_exact_history_and_retry(tmp_path, monkeypatch):
    with client_at(tmp_path, monkeypatch) as (client, service):
        headers = login(client)
        assert client.post(BASE + "/preflight", json=body(), headers=headers).json()["data"][
            "available"
        ]
        response = post(client, headers)
        assert response.status_code == 202, response.text
        identifier = response.json()["data"]["job_id"]
        job = finished(service, identifier)
        assert job["state"] == "succeeded", job
        assert service.child.pid != __import__("os").getpid()
        output = client.get(BASE + "/history/" + job["run_id"]).json()["data"]
        first = next(o for o in output["output"]["outcomes"] if o["cohort"] == "event")
        assert first["return_ratio"] == "0.100000000000"
        assert output["manifest"]["provenance"]["synthetic"] is True
        assert "study_worker.py" in " ".join(output["manifest"]["provenance"]["source_hashes"])
        assert client.get(BASE + "/jobs/" + identifier).json()["data"] == job
        assert len(client.get(BASE + "/history").json()["data"]) == 1
        assert post(client, headers).json()["data"]["job_id"] == identifier
        changed = {**body(), "overlap": "reject"}
        assert post(client, headers, changed).status_code == 409
    # No fixture source/market needed to read committed results and original intent.
    with client_at(tmp_path, monkeypatch, qualified=False) as (client, service):
        headers = login(client)
        assert post(client, headers).json()["data"]["job_id"] == identifier
        assert service.thread is None
        assert client.get(BASE + "/history/" + job["run_id"]).json()["data"] == output


def test_concurrent_same_key_and_shared_heavy(tmp_path, monkeypatch):
    fixture_reader(monkeypatch)
    store = Store(tmp_path / "owner")
    service = jobs.StudyJobs(store, tmp_path / "market")
    entered, release = Event(), Event()

    def hook(stage):
        if stage == "preparing":
            entered.set()
            assert release.wait(10)

    service.hook = hook
    barrier = Barrier(3)

    def launch():
        barrier.wait(5)
        return service.start("same-key", StudyRequest(**body()))

    try:
        with ThreadPoolExecutor(2) as executor:
            futures = [executor.submit(launch) for _ in range(2)]
            barrier.wait(5)
            responses = [f.result(10) for f in futures]
        identifier = responses[0]["job_id"]
        assert responses[1]["job_id"] == identifier
        assert entered.wait(5)
        with pytest.raises(StorageError, match="job_busy"):
            service.start("other", StudyRequest(**body()))
        with pytest.raises(ValueError, match="heavy_busy"):
            StudyHistory(store).save(example_result(), example_provenance())
        with pytest.raises(ValueError, match="capacity_busy"):
            with open_reader(tmp_path / "market", store=store):
                pass
        release.set()
        assert finished(service, identifier)["state"] == "succeeded"
    finally:
        release.set()
        service.close()
        store.close()


@pytest.mark.parametrize("stage", ["preparing", "prepared", "child_started", "committing"])
def test_cancel_boundaries_and_slot_lifetime(tmp_path, monkeypatch, stage):
    with client_at(tmp_path, monkeypatch) as (client, service):
        headers = login(client)
        entered, release = Event(), Event()

        def hook(value):
            if value == stage:
                entered.set()
                assert release.wait(10)

        service.hook = hook
        identifier = post(client, headers).json()["data"]["job_id"]
        try:
            assert entered.wait(10)
            cancelled = client.post(BASE + f"/jobs/{identifier}/cancel", headers=headers, json={})
            assert cancelled.status_code == 200, cancelled.text
            assert service.store.heavy.locked()
            with pytest.raises(StorageError, match="writer_busy"):
                Store(service.store.root)
        finally:
            release.set()
        job = finished(service, identifier)
        assert job["state"] == ("succeeded" if stage == "committing" else "cancelled")
        assert len(StudyHistory(service.store).list()) == (1 if stage == "committing" else 0)


@pytest.mark.parametrize(
    "stage", ["staged", "published", "schema_ready", "before_commit", "committed"]
)
def test_atomic_job_result_fault_boundaries(tmp_path, monkeypatch, stage):
    with client_at(tmp_path, monkeypatch) as (client, service):
        headers = login(client)

        def hook(value):
            if value == stage:
                raise OSError("sentinel-private-path-not-public")

        service.hook = hook
        identifier = post(client, headers).json()["data"]["job_id"]
        job = finished(service, identifier)
        assert job["state"] == ("succeeded" if stage == "committed" else "failed")
        assert len(StudyHistory(service.store).list()) == (1 if stage == "committed" else 0)
        assert post(client, headers).json()["data"]["job_id"] == identifier
        assert "sentinel" not in canonical(job)


@pytest.mark.parametrize("failure", ["crash", "timeout", "hash", "foreign_protocol", "oversize"])
def test_child_failure_and_output_validation(tmp_path, monkeypatch, failure):
    with client_at(tmp_path, monkeypatch) as (client, service):
        headers = login(client)
        if failure in {"crash", "timeout"}:
            script = "raise SystemExit(7)" if failure == "crash" else "import time; time.sleep(30)"
            monkeypatch.setattr(
                service,
                "spawn",
                lambda directory: subprocess.Popen(
                    [sys.executable, "-c", script],
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                ),
            )
            if failure == "timeout":
                monkeypatch.setattr(jobs, "CHILD_SECONDS", 0.3)
        else:

            def hook(stage):
                if stage == "child_exited":
                    directory = service.store.root / "research-jobs-v1" / service.active_id
                    if failure == "oversize":
                        (directory / "output.json").write_bytes(b"x" * (1024**2 + 1))
                    else:
                        value = json.loads((directory / "output.json").read_bytes())
                        value["protocol"]["overlap"] = "reject"
                        if failure == "foreign_protocol":
                            from liqva.domain.v2 import digest

                            value["result_id"] = digest(
                                "study-result", {k: v for k, v in value.items() if k != "result_id"}
                            )
                        raw = canonical(value).encode()
                        (directory / "output.json").write_bytes(raw)
                        if failure == "foreign_protocol":
                            import hashlib

                            receipt = json.loads((directory / "receipt.json").read_bytes())
                            receipt["output_sha256"] = hashlib.sha256(raw).hexdigest()
                            (directory / "receipt.json").write_text(canonical(receipt))

            service.hook = hook
        identifier = post(client, headers).json()["data"]["job_id"]
        job = finished(service, identifier)
        assert job["state"] == "failed", job
        assert job["error_code"] == (
            "study_timeout"
            if failure == "timeout"
            else "study_child_crashed"
            if failure == "crash"
            else "study_validation_failed"
        )
        assert StudyHistory(service.store).list() == []


def test_shutdown_ledger_fault_still_joins_and_blocks_new_launches(tmp_path, monkeypatch):
    with client_at(tmp_path, monkeypatch) as (client, service):
        headers = login(client)
        entered, release, closed = Event(), Event(), Event()

        def hook(stage):
            if stage == "child_started":
                entered.set()
                assert release.wait(10)

        service.hook = hook
        identifier = post(client, headers).json()["data"]["job_id"]
        assert entered.wait(10)
        original = service.store.db

        @contextmanager
        def broken():
            raise sqlite3.OperationalError("ledger unavailable")
            yield

        monkeypatch.setattr(service.store, "db", broken)
        closer = Thread(target=lambda: (service.close(), closed.set()))
        closer.start()
        try:
            assert service.control.cancelled.wait(5)
            assert not closed.is_set() and service.store.heavy.locked()
        finally:
            release.set()
            closer.join(10)
            monkeypatch.setattr(service.store, "db", original)
        assert closed.is_set() and service.persistence_failed
        assert not service.store.heavy.locked()
        assert service.child.poll() is not None
        with pytest.raises(StorageError, match="study_ledger_unavailable"):
            service.start("new", StudyRequest(**body()))
        assert service.detail(identifier)["state"] in jobs.ACTIVE
    with client_at(tmp_path, monkeypatch) as (_, service):
        assert service.detail(identifier)["state"] == "interrupted"
        assert service.start("study-key", StudyRequest(**body()))["job_id"] == identifier
        assert service.thread is None


def test_native_unknown_stale_foreign_and_unconfigured_never_spawn(tmp_path, monkeypatch):
    own, root, series, pin = seed(tmp_path)
    app = create_app(own, [], TOKEN, native_metadata_root=root)
    with TestClient(app, base_url=ORIGIN) as client:
        headers = login(client)
        service = app.state.study_jobs

        def forbidden(*args):
            raise AssertionError("preflight must not spawn")

        monkeypatch.setattr(service, "spawn", forbidden)
        request = {
            **body(),
            "series_id": series,
            "revision_id": pin["revision_id"],
            "manifest_sha256": pin["manifest_sha256"],
        }
        response = client.post(BASE + "/preflight", headers=headers, json=request)
        assert response.json()["data"]["reason"] == "native_coverage_unknown", response.text
        assert post(client, headers, request).status_code == 409
        assert post(client, headers, {**request, "manifest_sha256": HASH}).status_code == 409
        assert post(client, headers, {**request, "revision_id": str(uuid4())}).status_code == 409
        assert service.thread is None
        with service.store.db() as db:
            assert db.execute("SELECT count(*) FROM study_jobs").fetchone()[0] == 0
    app = create_app(tmp_path / "unconfigured", [], TOKEN)
    with TestClient(app, base_url=ORIGIN) as client:
        headers = login(client)
        assert (
            client.post(BASE + "/preflight", headers=headers, json=body()).json()["data"]["reason"]
            == "native_store_unconfigured"
        )


def test_http_security_strict_inputs_and_queries(tmp_path, monkeypatch):
    with client_at(tmp_path, monkeypatch) as (client, service):
        assert client.get(BASE + "/availability").status_code == 401
        headers = login(client)
        assert post(client, {}).status_code == 403
        assert post(client, {**headers, "Host": "evil.example"}).status_code == 403
        assert post(client, {**headers, "Origin": "https://evil.example"}).status_code == 403
        for extra in ("path", "root", "source", "command", "sql", "code", "quality", "output"):
            assert (
                post(client, headers, {**body(), extra: "private-code-or-path"}).status_code == 422
            )
        for patch in (
            {"left": 1},
            {"left": "0"},
            {"timeframe_s": "1"},
            {"horizons_us": ["0"]},
            {"start_us": "01"},
            {"revision_id": "../"},
        ):
            assert post(client, headers, {**body(), **patch}).status_code == 422
        assert client.get(BASE + "/history?limit=101").status_code == 422
        assert client.get(BASE + "/availability?root=private").status_code == 422
        assert client.get(BASE + "/history/" + str(uuid4())).status_code == 404
        assert service.thread is None


def test_full_app_schema_backup_a_new_root_restore(tmp_path, monkeypatch):
    own, root, _, _ = seed(tmp_path)
    fixture_reader(monkeypatch)
    app = create_app(own, [], TOKEN, native_metadata_root=root)
    with TestClient(app, base_url=ORIGIN) as client:
        headers = login(client)
        service = app.state.study_jobs
        identifier = post(client, headers).json()["data"]["job_id"]
        job = finished(service, identifier)
        assert job["state"] == "succeeded"
        saved = StudyHistory(service.store).show(job["run_id"])
        # Emulate a restored snapshot captured at an active ledger state.
        active_id = str(uuid4())
        with service.store.db() as db:
            db.execute(
                "INSERT INTO study_jobs VALUES(?,?,?,'running','running',1,1,NULL,NULL)",
                (active_id, "interrupted-key", canonical(body())),
            )
        assert isinstance(app.state.sync_operations, SyncOperations)
    repo = tmp_path / "backup"
    snap = backup.create(own, root, repo, scope="application")
    assert not any(name.endswith(".parquet") for name in snap["files"])
    own.rename(tmp_path / "hidden-owner")
    root.rename(tmp_path / "hidden-market")
    restored = tmp_path / "restored"
    backup.restore(repo, snap["snapshot_id"], restored)
    store = Store(restored / "owner")
    service = jobs.StudyJobs(store, None)
    try:
        assert service.detail(identifier)["run_id"] == job["run_id"]
        assert service.detail(active_id)["state"] == "interrupted"
        assert StudyHistory(store).show(job["run_id"]) == saved
        assert service.start("study-key", StudyRequest(**body()))["job_id"] == identifier
        assert service.thread is None
    finally:
        service.close()
        store.close()


def test_delayed_native_close_retains_heavy_owner_through_shutdown(tmp_path, monkeypatch):
    fixture_reader(monkeypatch)
    store = Store(tmp_path / "owner")
    service = jobs.StudyJobs(store, tmp_path / "market")
    entered, release, closed = Event(), Event(), Event()
    calls = 0

    @contextmanager
    def reader(root, owned_store, control):
        nonlocal calls
        calls += 1
        try:
            yield FixtureReader(control)
        finally:
            if calls == 2:  # preparation reader's actual native-close boundary
                entered.set()
                assert release.wait(10)
                assert owned_store.heavy.locked() and not owned_store.writer.closed

    monkeypatch.setattr(jobs, "_open_reader_owned", reader)
    closer = None
    try:
        identifier = service.start("native-close", StudyRequest(**body()))["job_id"]
        assert entered.wait(5)
        closer = Thread(target=lambda: (service.close(), closed.set()))
        closer.start()
        assert service.control.cancelled.wait(5)
        assert not closed.is_set() and store.heavy.locked()
        with pytest.raises(StorageError, match="writer_busy"):
            Store(store.root)
        release.set()
        closer.join(10)
        assert closed.is_set()
        assert finished(service, identifier)["state"] == "cancelled"
        assert service.child is None
    finally:
        release.set()
        if closer:
            closer.join(10)
        service.close()
        store.close()


def test_cancel_ledger_write_failure_still_signals_current_control(tmp_path, monkeypatch):
    with client_at(tmp_path, monkeypatch) as (client, service):
        entered, release = Event(), Event()

        def hook(stage):
            if stage == "prepared":
                entered.set()
                assert release.wait(10)

        service.hook = hook
        identifier = post(client, login(client)).json()["data"]["job_id"]
        assert entered.wait(5)
        original = service.finish

        def failing(identifier, state, error=None):
            if state == "cancel_requested":
                raise sqlite3.OperationalError("write failure")
            return original(identifier, state, error)

        monkeypatch.setattr(service, "finish", failing)
        try:
            with pytest.raises(sqlite3.OperationalError):
                service.cancel(identifier)
            assert service.control.is_cancelled() and service.persistence_failed
        finally:
            release.set()
        assert finished(service, identifier)["state"] == "cancelled"
        assert service.child is None


def test_uncertain_post_retry_retains_one_run(tmp_path, monkeypatch):
    with client_at(tmp_path, monkeypatch) as (client, service):
        headers = login(client)
        original = service.detail
        failed = False

        def uncertain(identifier):
            nonlocal failed
            if not failed:
                failed = True
                raise sqlite3.OperationalError("lost receipt after launch")
            return original(identifier)

        monkeypatch.setattr(service, "detail", uncertain)
        response = post(client, headers)
        assert response.status_code == 503
        retry = post(client, headers)
        assert retry.status_code == 202, retry.text
        identifier = retry.json()["data"]["job_id"]
        assert finished(service, identifier)["state"] == "succeeded"
        assert len(StudyHistory(service.store).list()) == 1


def test_lifespan_closes_other_services_when_research_close_raises(tmp_path, monkeypatch):
    from liqva.services.jobs import Jobs

    closed = []
    original_sync = SyncOperations.close
    original_import = Jobs.close
    original_research = jobs.StudyJobs.close

    def research_close(service):
        original_research(service)
        closed.append("research")
        raise OSError("research close failed")

    def sync_close(service):
        original_sync(service)
        closed.append("sync")

    def import_close(service):
        original_import(service)
        closed.append("import")

    monkeypatch.setattr(jobs.StudyJobs, "close", research_close)
    monkeypatch.setattr(SyncOperations, "close", sync_close)
    monkeypatch.setattr(Jobs, "close", import_close)
    app = create_app(tmp_path / "owner", [], TOKEN)
    with pytest.raises(OSError, match="research close failed"):
        with TestClient(app, base_url=ORIGIN):
            pass
    assert closed == ["research", "sync", "import"]
    assert app.state.store.writer.closed


@pytest.mark.parametrize("point", ["before_commit", "committed"])
def test_actual_parent_crash_reconciles_without_duplicate(tmp_path, point):
    script = """
from contextlib import contextmanager
from pathlib import Path
import os, sys
from liqva.services import study_jobs as jobs
from liqva.storage import Store
from liqva.study_job_contract import StudyRequest
from tests.integration.test_study_jobs import FixtureReader, body
@contextmanager
def opened(root, store, control):
    yield FixtureReader(control)
jobs._open_reader_owned = opened
store = Store(Path(sys.argv[1]))
service = jobs.StudyJobs(store, Path(sys.argv[1]).parent / 'market')
def crash(stage):
    if stage == sys.argv[2]:
        os._exit(23)
service.hook = crash
service.start('crash-key', StudyRequest(**body()))
service.thread.join(15)
os._exit(24)
"""
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, "-c", script, str(tmp_path / "owner"), point],
        cwd=root,
        env={**os.environ, "PYTHONPATH": os.pathsep.join([str(root / "backend"), str(root)])},
        capture_output=True,
        timeout=20,
    )
    assert result.returncode == 23, result.stderr.decode(errors="replace")
    store = Store(tmp_path / "owner")
    service = jobs.StudyJobs(store, None)
    try:
        recovered = service.start("crash-key", StudyRequest(**body()))
        assert recovered["state"] == ("succeeded" if point == "committed" else "interrupted")
        assert service.thread is None
        assert len(StudyHistory(store).list()) == (1 if point == "committed" else 0)
        if point == "committed":
            assert StudyHistory(store).show(recovered["run_id"])["output"]["result_id"]
    finally:
        service.close()
        store.close()


def test_research_contends_with_real_import_sync_and_analytics(tmp_path, monkeypatch):
    from liqva.ingest import catalogue
    from liqva.services.bars import Bars
    from liqva.services.jobs import Jobs
    from scripts.provision_fixture import provision
    from tests.integration.test_historical_sync import config

    fixture_reader(monkeypatch)
    store = Store(tmp_path / "owner")
    service = jobs.StudyJobs(store, tmp_path / "market")
    entered, release, import_attempted = Event(), Event(), Event()
    provision(tmp_path / "inbox")
    sources = catalogue(tmp_path / "inbox")
    importer = Jobs(store, sources)
    sync = SyncOperations(store, replace(config(tmp_path), owner_root=store.root))
    original_run = importer.run

    def importing(identifier):
        import_attempted.set()
        return original_run(identifier)

    monkeypatch.setattr(importer, "run", importing)

    def hook(stage):
        if stage == "prepared":
            entered.set()
            assert release.wait(10)

    service.hook = hook
    try:
        identifier = service.start("research", StudyRequest(**body()))["job_id"]
        assert entered.wait(5)
        imported = importer.enqueue(sources[0].source_file_id, "import", {})
        assert import_attempted.wait(5)
        assert store.job(imported["id"])["state"] == "queued"
        with pytest.raises(StorageError, match="capacity_busy"):
            Bars(store).read("unused", START, START + MINUTE, 60)
        with pytest.raises(StorageError, match="job_busy"):
            sync.start(
                "sync",
                {
                    "config_id": sync.config_id,
                    "config_version": "historical-sync-config-v1",
                    "config_fingerprint": sync.fingerprint,
                },
            )
        release.set()
        service.thread.join(15)
        assert not service.thread.is_alive()
        assert service.detail(identifier)["state"] == "succeeded"
        importer.executor.submit(lambda: None).result(15)
        assert store.job(imported["id"])["state"] == "succeeded"
    finally:
        release.set()
        service.close()
        sync.close()
        importer.close()
        store.close()


def test_noncooperative_child_cancel_terminates_and_reaps(tmp_path, monkeypatch):
    with client_at(tmp_path, monkeypatch) as (client, service):
        entered, release = Event(), Event()
        monkeypatch.setattr(jobs, "CANCEL_GRACE", 0.05)
        monkeypatch.setattr(
            service,
            "spawn",
            lambda directory: subprocess.Popen(
                [sys.executable, "-c", "from threading import Event; Event().wait(30)"],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            ),
        )

        def hook(stage):
            if stage == "child_started":
                entered.set()
                assert release.wait(10)

        service.hook = hook
        identifier = post(client, login(client)).json()["data"]["job_id"]
        try:
            assert entered.wait(5)
            assert service.child.poll() is None
            assert service.cancel(identifier)["state"] == "cancel_requested"
            assert service.store.heavy.locked()
        finally:
            release.set()
        assert finished(service, identifier)["state"] == "cancelled"
        assert service.child.returncode != 0
        assert StudyHistory(service.store).list() == []


def test_cancelled_lifespan_startup_joins_initialization_before_owner_release(
    tmp_path, monkeypatch
):
    import asyncio

    entered, release = Event(), Event()
    original = jobs.StudyJobs.__init__

    def initialize(service, store, root):
        original(service, store, root)
        entered.set()
        assert release.wait(10)
        assert not store.writer.closed

    monkeypatch.setattr(jobs.StudyJobs, "__init__", initialize)
    app = create_app(tmp_path / "owner", [], TOKEN)

    async def scenario():
        manager = app.router.lifespan_context(app)
        task = asyncio.create_task(manager.__aenter__())
        try:
            assert await asyncio.to_thread(entered.wait, 5)
            task.cancel()
            assert not app.state.store.writer.closed
        finally:
            release.set()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert app.state.store.writer.closed

    asyncio.run(scenario())


def test_full_ledger_prunes_only_old_terminal_jobs_without_runs(tmp_path, monkeypatch):
    """LQA-03 option A/D: runs' lineage stays; old failed attempts free the ledger."""
    from liqva.study_job_contract import JOB_RETENTION_US, MAX_JOBS

    with client_at(tmp_path, monkeypatch) as (client, service):
        headers = login(client)
        old, recent = jobs.now() - JOB_RETENTION_US - 1, jobs.now() - 1_000_000
        states = ["failed", "cancelled", "interrupted"]
        rows = [
            (
                str(uuid4()),
                f"k{i}",
                "{}",
                states[i % 3],
                states[i % 3],
                old,
                old if i < 30 else recent,
            )
            for i in range(MAX_JOBS)
        ]
        with service.store.db() as db:
            db.executemany(
                "INSERT INTO study_jobs VALUES(?,?,?,?,?,?,?,NULL,NULL)",
                [(i, k, b, s, st, c, u) for i, k, b, s, st, c, u in rows],
            )
        capacity = client.get(BASE + "/streamed/capacity", headers=headers)
        assert capacity.status_code == 200, capacity.text
        assert capacity.json()["data"] == {
            "jobs": {"used": str(MAX_JOBS), "limit": str(MAX_JOBS), "prunable": "30"},
            "runs": {"used": "0", "limit": "512"},
            "retention_days": "30",
        }
        with service.store.db() as db:
            service._ensure_slot(db)
            kept = {r[0] for r in db.execute("SELECT request_key FROM study_jobs")}
        assert kept == {f"k{i}" for i in range(30, MAX_JOBS)}
        assert service.capacity()["jobs"] == {
            "used": str(MAX_JOBS - 30),
            "limit": str(MAX_JOBS),
            "prunable": "0",
        }
        # Recent failures are never dropped: a full ledger of them still refuses new jobs.
        with service.store.db() as db:
            db.executemany(
                "INSERT INTO study_jobs VALUES(?,?,?,'failed','failed',?,?,NULL,NULL)",
                [(str(uuid4()), f"n{i}", "{}", recent, recent) for i in range(30)],
            )
            with pytest.raises(StorageError, match="study_job_limit"):
                service._ensure_slot(db)
        assert client.get(BASE + "/streamed/capacity?x=1", headers=headers).status_code == 422
