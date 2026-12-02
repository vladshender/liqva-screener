"""Offline HTTP facade oracles, real parser/publication and OS ownership processes."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from dataclasses import replace
import json
import os
import sqlite3
import subprocess
import sys
from threading import Barrier, Event, Thread
import time
from uuid import uuid4

import duckdb
from fastapi.testclient import TestClient
import pytest

from liqva.api import ORIGIN, create_app
from liqva import historical_sync as hs
from liqva.crypto_ingest import connect, snapshot
from liqva.historical_sync import AppSync
from liqva.services.sync_operations import SyncOperations, TERMINAL
from liqva.storage import Store, StorageError
from tests.integration.test_api import TOKEN, login
from tests.integration.test_historical_sync import FakeHTTP, archive, config

BASE = "/api/v2/sync"


@pytest.fixture(autouse=True)
def offline(monkeypatch):
    def forbidden(*args, **kwargs):
        raise AssertionError("market network forbidden")

    monkeypatch.setattr(hs.HTTP, "get", forbidden)


def config_file(tmp_path, **values):
    tmp_path.mkdir(parents=True, exist_ok=True)
    cfg = replace(config(tmp_path), **values)
    path = tmp_path / "manual.json"
    path.write_text(json.dumps(cfg.payload()), encoding="utf-8")
    return cfg, path


@contextmanager
def client_at(tmp_path, monkeypatch, **values):
    cfg, path = config_file(tmp_path, **values)
    fake = FakeHTTP({"2025-01-01": archive(), "2025-01-02": archive("2025-01-02")})
    monkeypatch.setattr(hs, "HTTP", lambda: fake)
    app = create_app(cfg.owner_root, [], TOKEN, manual_sync_config=path)
    with TestClient(app, base_url=ORIGIN) as client:
        yield client, cfg, fake


def body_for(client):
    cfg = client.get(BASE + "/config").json()["data"]["config"]
    return {
        "config_id": cfg["config_id"],
        "config_version": cfg["version"],
        "config_fingerprint": cfg["fingerprint"],
    }


def start(client, headers, body=None, key="manual-key"):
    return client.post(
        BASE + "/operations",
        json=body or body_for(client),
        headers={**headers, "Idempotency-Key": key},
    )


def wait_job(client, operation_id):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        result = client.get(BASE + "/operations/" + operation_id).json()["data"]
        if result["state"] in TERMINAL:
            # Terminal status never substitutes for actual cleanup/thread exit.
            thread = client.app.state.sync_operations.thread
            if thread:
                thread.join(5)
                assert not thread.is_alive()
            return result
        Event().wait(0.01)
    pytest.fail("bounded operation did not terminate")


def test_unconfigured_and_readonly_disabled_plan(tmp_path, monkeypatch):
    with TestClient(create_app(tmp_path / "owner", [], TOKEN), base_url=ORIGIN) as client:
        headers = login(client)
        assert client.get(BASE + "/config").json()["data"] == {
            "state": "unconfigured",
            "config": None,
        }
        assert client.get(BASE + "/plan", params={"config_id": str(uuid4())}).status_code == 503
        assert (
            start(
                client,
                headers,
                {"config_id": str(uuid4()), "config_version": "v1", "config_fingerprint": "0" * 64},
            ).status_code
            == 503
        )
    with client_at(tmp_path / "disabled", monkeypatch, enabled=False) as (client, cfg, fake):
        headers = login(client)
        body = body_for(client)
        assert client.get(BASE + "/config").json()["data"]["state"] == "disabled"

        def writer_forbidden(*args, **kwargs):
            pytest.fail("dry-run invoked output writer")

        monkeypatch.setattr(hs, "open_progress", writer_forbidden)
        first = client.get(
            BASE + "/plan", params={"config_id": body["config_id"], "limit": 1}
        ).json()["data"]
        second = client.get(
            BASE + "/plan",
            params={"config_id": body["config_id"], "after": first["next_after"], "limit": 1},
        ).json()["data"]
        assert first["total"] == "2" and first["coverage"] == "unknown"
        assert first["items"][0]["period"] == "2025-01-01"
        assert second["items"][0]["period"] == "2025-01-02" and second["next_after"] is None
        assert not cfg.output_root.exists() and not fake.calls
        assert str(cfg.owner_root) not in json.dumps(first)
        assert start(client, headers).json()["error"]["code"] == "sync_disabled"


def test_http_security_validation_and_sanitization(tmp_path, monkeypatch):
    with client_at(tmp_path, monkeypatch) as (client, cfg, fake):
        assert client.get(BASE + "/config").status_code == 401
        headers = login(client)
        body = body_for(client)
        for suffix, params in [
            ("/config", {"path": str(cfg.owner_root)}),
            ("/plan", {"config_id": "bad"}),
            ("/plan", {"config_id": body["config_id"], "limit": 101}),
            ("/plan", {"config_id": body["config_id"], "after": 60001}),
            ("/operations", {"after": "bad"}),
        ]:
            assert client.get(BASE + suffix, params=params).status_code == 422
        assert client.get(BASE + "/config?limit=1&limit=2").status_code == 422
        assert client.get(BASE + "/plan", params={"config_id": str(uuid4())}).status_code == 404
        assert client.get(BASE + "/operations/" + str(uuid4())).status_code == 404
        assert client.get(BASE + "/config", headers={"Host": "localhost:8765"}).status_code == 403
        assert (
            client.get(BASE + "/config", headers={"Origin": "https://evil.invalid"}).status_code
            == 403
        )
        assert (
            client.post(BASE + "/operations", headers={"Origin": ORIGIN}, json=body).status_code
            == 403
        )
        assert client.post(BASE + "/operations", headers=headers, json=body).status_code == 422
        assert start(client, headers, {**body, "url": "https://evil.invalid"}).status_code == 422
        assert start(client, headers, key="bad key").status_code == 422
        assert (
            client.post(
                BASE + "/operations",
                headers=list(headers.items())
                + [("Idempotency-Key", "a"), ("Idempotency-Key", "b")],
                json=body,
            ).status_code
            == 422
        )
        assert (
            start(client, headers, {**body, "config_fingerprint": "0" * 64}).json()["error"]["code"]
            == "sync_config_conflict"
        )
        assert not cfg.output_root.exists() and not fake.calls


def test_concurrent_duplicate_durable_publication_restart_and_key_conflict(tmp_path, monkeypatch):
    with client_at(tmp_path, monkeypatch) as (client, cfg, fake):
        headers, body = login(client), body_for(client)
        barrier = Barrier(6)

        def attempt(_):
            barrier.wait(5)
            return start(client, headers, body)

        with ThreadPoolExecutor(max_workers=6) as pool:
            responses = list(pool.map(attempt, range(6)))
        assert {r.status_code for r in responses} == {202}
        ids = {r.json()["data"]["operation_id"] for r in responses}
        assert len(ids) == 1
        operation_id = ids.pop()
        job = wait_job(client, operation_id)
        assert job["state"] == "succeeded" and job["receipt"]["status"] == "bounded"
        assert job["receipt"]["coverage"] == "unknown"
        published = job["receipt"]["objects"][0]
        assert published["state"] == "verified" and len(fake.calls) == 2
        db = connect(cfg.output_root)
        try:
            manifest = snapshot(db, published["series_id"], published["revision_id"])
            assert manifest["revision_id"] == published["revision_id"]
        finally:
            db.close()
        assert str(cfg.owner_root) not in json.dumps(job) and str(
            cfg.output_root
        ) not in json.dumps(job)
        assert (
            start(client, headers, {**body, "config_version": "different"}).json()["error"]["code"]
            == "idempotency_conflict"
        )
        assert (
            client.post(
                BASE + "/operations/" + operation_id + "/cancel", headers=headers, json={}
            ).json()["data"]
            == job
        )
    # Lost response/new session and app restart reuse the durable ID without another download.
    with client_at(tmp_path, monkeypatch) as (client, cfg, fake):
        headers = login(client)
        replay = start(client, headers, body).json()["data"]
        assert replay == job and not fake.calls
        assert client.get(BASE + "/operations/" + operation_id).json()["data"] == job
        next_job = start(client, headers, key="explicit-new-attempt").json()["data"]
        assert next_job["operation_id"] != operation_id
        wait_job(client, next_job["operation_id"])
        page = client.get(BASE + "/operations?limit=1").json()["data"]
        page2 = client.get(
            BASE + "/operations", params={"after": page["next_after"], "limit": 1}
        ).json()["data"]
        assert len(page["items"]) == len(page2["items"]) == 1
        assert page["items"][0]["operation_id"] != page2["items"][0]["operation_id"]
    # Same registration identity, changed effective config: old key conflicts.
    with client_at(tmp_path, monkeypatch, max_objects=2) as (client, _, fake):
        headers = login(client)
        assert start(client, headers, body).json()["error"]["code"] == "idempotency_conflict"
        assert (
            start(client, headers, body, key="stale").json()["error"]["code"]
            == "sync_config_conflict"
        )
        assert not fake.calls


def test_busy_admission_has_no_phantom_key_and_same_slot_as_automatic_sync(tmp_path, monkeypatch):
    with client_at(tmp_path, monkeypatch) as (client, cfg, fake):
        headers = login(client)
        store = client.app.state.store
        with store.heavy:
            assert start(client, headers).json()["error"]["code"] == "job_busy"
        assert client.get(BASE + "/operations").json()["data"]["items"] == []
        entered, release = Event(), Event()
        original = hs.sync_owned

        def blocked(*args, **kwargs):
            entered.set()
            assert release.wait(5)
            return original(*args, **kwargs)

        monkeypatch.setattr(hs, "sync_owned", blocked)
        operation_id = start(client, headers).json()["data"]["operation_id"]
        try:
            assert entered.wait(5)
            assert AppSync(store, cfg).tick()["status"] == "heavy_busy"
            assert start(client, headers, key="other").json()["error"]["code"] == "job_busy"
            assert not store.heavy.acquire(blocking=False)
            assert not fake.calls
        finally:
            release.set()
        assert wait_job(client, operation_id)["state"] == "succeeded"


@pytest.mark.parametrize(
    "phase,expected", [("transaction", "cancelled"), ("committed", "cancelled")]
)
def test_cancel_at_atomic_publication_preserves_actual_snapshot(
    tmp_path, monkeypatch, phase, expected
):
    with client_at(tmp_path, monkeypatch, max_objects=1) as (client, cfg, fake):
        headers = login(client)
        old_id = start(client, headers, key="old").json()["data"]["operation_id"]
        old = wait_job(client, old_id)["receipt"]["objects"][0]
        # Second date with a different source ID; do not manufacture a cross-day conflict.
        import io
        import zipfile

        buffer = io.BytesIO()
        with (
            zipfile.ZipFile(io.BytesIO(archive("2025-01-02"))) as source,
            zipfile.ZipFile(buffer, "w") as target,
        ):
            target.writestr("trades.csv", source.read("trades.csv").replace(b"17,", b"18,", 1))
        fake.objects["2025-01-02"] = buffer.getvalue()
        entered, release = Event(), Event()
        real = hs.ingest

        def hook(current):
            if current == phase:
                entered.set()
                assert release.wait(5)

        def ingestion(*args, **kwargs):
            result = real(*args, **kwargs, hook=hook)
            if phase == "committed":
                hook("committed")
            return result

        monkeypatch.setattr(hs, "ingest", ingestion)
        operation_id = start(client, headers, key="second").json()["data"]["operation_id"]
        try:
            assert entered.wait(5)
            assert (
                client.post(
                    BASE + "/operations/" + str(uuid4()) + "/cancel", headers=headers, json={}
                ).status_code
                == 404
            )
            job = client.post(
                BASE + "/operations/" + operation_id + "/cancel", headers=headers, json={}
            ).json()["data"]
            assert job["state"] == "running" and job["cancellation_requested"]
            assert not client.app.state.store.heavy.acquire(blocking=False)
        finally:
            release.set()
        final = wait_job(client, operation_id)
        assert final["state"] == expected
        db = connect(cfg.output_root)
        try:
            active = snapshot(db, old["series_id"])
            assert (
                snapshot(db, old["series_id"], old["revision_id"])["revision_id"]
                == old["revision_id"]
            )
            assert (active["revision_id"] == old["revision_id"]) == (phase == "transaction")
            if phase == "committed":
                assert final["receipt"]["objects"][0]["revision_id"] == active["revision_id"]
        finally:
            db.close()


def test_delayed_native_close_holds_slot_cancel_and_shutdown(tmp_path, monkeypatch):
    entered, release, shutdown_done = Event(), Event(), Event()
    cfg, path = config_file(tmp_path)
    fake = FakeHTTP({"2025-01-01": archive()})
    monkeypatch.setattr(hs, "HTTP", lambda: fake)
    original = duckdb.connect

    class SlowClose:
        def __init__(self, *args, **kwargs):
            self.native = original(*args, **kwargs)

        def __getattr__(self, name):
            return getattr(self.native, name)

        def close(self):
            self.native.close()
            entered.set()
            assert release.wait(10)

    monkeypatch.setattr(duckdb, "connect", SlowClose)
    client = TestClient(
        create_app(cfg.owner_root, [], TOKEN, manual_sync_config=path), base_url=ORIGIN
    )
    client.__enter__()
    pool = ThreadPoolExecutor(max_workers=2)
    closing = False
    try:
        headers = login(client)
        operation_id = start(client, headers).json()["data"]["operation_id"]
        assert entered.wait(5)
        store = client.app.state.store
        cancelled = pool.submit(
            client.post, BASE + "/operations/" + operation_id + "/cancel", headers=headers, json={}
        )
        deadline = time.monotonic() + 5
        while not client.app.state.sync_operations.detail(operation_id)["cancellation_requested"]:
            assert time.monotonic() < deadline
            Event().wait(0.01)

        def shutdown():
            client.app.state.sync_operations.close()
            shutdown_done.set()

        stopped = pool.submit(shutdown)
        assert not store.heavy.acquire(blocking=False) and not store.writer.closed
        assert not shutdown_done.is_set() and not cancelled.done()
        # Actual OS owner is held while native close is delayed.
        assert_owner_busy(cfg.owner_root)
        release.set()
        assert cancelled.result(10).status_code == 200
        stopped.result(10)
        assert shutdown_done.is_set() and not store.writer.closed
        client.__exit__(None, None, None)
        closing = True
        assert store.writer.closed
        assert_owner_available(cfg.owner_root)
    finally:
        release.set()
        pool.shutdown(wait=True)
        if not closing:
            client.__exit__(None, None, None)


def child(code, *args, **options):
    return subprocess.Popen(
        [sys.executable, "-B", "-c", code, *map(str, args)],
        env={**os.environ, "PYTHONPATH": "backend"},
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        **options,
    )


def assert_owner_busy(root):
    process = child(
        "from pathlib import Path; import sys; from liqva.ownership import owner\n"
        "try:\n with owner(Path(sys.argv[1])): print('unexpected')\n"
        "except ValueError as e: print(str(e))",
        root,
    )
    out, err = process.communicate(timeout=10)
    assert process.returncode == 0 and out.strip() == "owned_by_app_or_headless", err


@pytest.mark.parametrize("point", ["accepted", "running", "published"])
def test_crash_recovery_only_after_os_owner_and_no_relaunch(tmp_path, monkeypatch, point):
    cfg, path = config_file(tmp_path)
    ready, release = tmp_path / "ready", tmp_path / "release"
    code = """
from pathlib import Path
import sys, os, json, time
from liqva.storage import Store
from liqva import historical_sync as hs
from liqva.services.sync_operations import SyncOperations, VERSION
from tests.integration.test_historical_sync import FakeHTTP, archive
cfg = hs.load_config(Path(sys.argv[1]))
store = Store(cfg.owner_root)
operations = SyncOperations(store, cfg)
real = hs.sync_owned
def blocked(*args):
    receipt = real(*args, FakeHTTP({'2025-01-01': archive()})) if sys.argv[4] == 'published' else None
    Path(sys.argv[2]).write_text(json.dumps(receipt))
    while not Path(sys.argv[3]).exists(): time.sleep(.01)
    os._exit(19)
hs.sync_owned = blocked
if sys.argv[4] == 'accepted':
    operations.run = lambda *_: blocked()
operations.start('crash-key', {'config_id': operations.config_id, 'config_version': VERSION,
                             'config_fingerprint': operations.fingerprint})
operations.thread.join()
"""
    process = child(code, path, ready, release, point)
    try:
        deadline = time.monotonic() + 10
        while not ready.exists():
            assert time.monotonic() < deadline and process.poll() is None
            Event().wait(0.01)
        assert_owner_busy(cfg.owner_root)
        with pytest.raises(StorageError, match="writer_busy"):
            Store(cfg.owner_root)
        release.write_text("exit")
        process.communicate(timeout=10)
        assert process.returncode == 19
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate(timeout=10)
    with client_at(tmp_path, monkeypatch) as (client, _, fake):
        headers = login(client)
        items = client.get(BASE + "/operations").json()["data"]["items"]
        assert len(items) == 1
        assert (
            items[0]["state"] == "interrupted" and items[0]["error_code"] == "process_interrupted"
        )
        assert start(client, headers, key="crash-key").json()["data"] == items[0]
        assert not fake.calls
        if point == "published":
            receipt = json.loads(ready.read_text())
            published = receipt["objects"][0]
            assert published["state"] == "verified"
            db = connect(cfg.output_root)
            try:
                assert (
                    snapshot(db, published["series_id"])["revision_id"] == published["revision_id"]
                )
            finally:
                db.close()
        else:
            assert not cfg.output_root.exists()


def test_registration_owner_binding_guards_and_internal_error(tmp_path, monkeypatch):
    cfg, path = config_file(tmp_path)
    store = Store(tmp_path / "different-owner")
    try:
        with pytest.raises(ValueError, match="sync_owner_root_mismatch"):
            SyncOperations(store, cfg)
    finally:
        store.close()
    # Registration checks existing binding without a progress writer.
    cfg.output_root.mkdir()
    with sqlite3.connect(cfg.output_root / "sync.sqlite3") as db:
        db.execute("CREATE TABLE binding(owner TEXT)")
        db.execute("INSERT INTO binding VALUES(?)", (str(tmp_path / "wrong"),))
    with pytest.raises(ValueError, match="sync_owner_root_mismatch"):
        with TestClient(create_app(cfg.owner_root, [], TOKEN, manual_sync_config=path)):
            pass
    assert_owner_available(cfg.owner_root)
    with client_at(tmp_path / "safe", monkeypatch) as (client, _, _):
        headers = login(client)

        def fail(*args):
            raise ValueError("D:/secret/token=private")

        monkeypatch.setattr(hs, "sync_owned", fail)
        operation_id = start(client, headers).json()["data"]["operation_id"]
        final = wait_job(client, operation_id)
        assert final["error_code"] == "sync_failed" and "secret" not in json.dumps(final)


def assert_owner_available(root):
    store = Store(root)
    store.close()


def test_lost_http_response_keeps_durable_worker_and_id(tmp_path, monkeypatch):
    with client_at(tmp_path, monkeypatch) as (client, _, _):
        headers = login(client)
        body = body_for(client)
        content = json.dumps(body).encode()
        sent = Event()

        async def lose_response():
            scope = {
                "type": "http",
                "asgi": {"version": "3.0"},
                "http_version": "1.1",
                "method": "POST",
                "scheme": "http",
                "path": BASE + "/operations",
                "raw_path": (BASE + "/operations").encode(),
                "query_string": b"",
                "root_path": "",
                "server": ("127.0.0.1", 8765),
                "client": ("127.0.0.1", 1234),
                "headers": [
                    (k.lower().encode(), v.encode())
                    for k, v in {
                        **headers,
                        "Host": "127.0.0.1:8765",
                        "Content-Type": "application/json",
                        "Idempotency-Key": "lost-transport",
                        "Content-Length": str(len(content)),
                        "Cookie": "liqva_session=" + client.cookies.get("liqva_session"),
                    }.items()
                ],
            }
            received = False

            async def receive():
                nonlocal received
                if not received:
                    received = True
                    return {"type": "http.request", "body": content, "more_body": False}
                return {"type": "http.disconnect"}

            async def send(message):
                if message["type"] == "http.response.start":
                    sent.set()
                    raise ConnectionError("synthetic lost response")

            with pytest.raises(ConnectionError, match="synthetic lost response"):
                await client.app(scope, receive, send)

        client.portal.call(lose_response)
        assert sent.is_set()
        items = client.get(BASE + "/operations").json()["data"]["items"]
        assert len(items) == 1
        operation_id = items[0]["operation_id"]
        final = wait_job(client, operation_id)
        assert final["state"] == "succeeded"
        assert start(client, headers, body, key="lost-transport").json()["data"] == final


def test_actual_import_and_headless_contention(tmp_path, monkeypatch):
    from liqva.ingest import catalogue
    from scripts.provision_fixture import provision
    from tests.integration.test_api import import_first
    from liqva.services.jobs import Jobs

    cfg, path = config_file(tmp_path)
    provision(tmp_path / "inbox")
    fake = FakeHTTP({"2025-01-01": archive()})
    monkeypatch.setattr(hs, "HTTP", lambda: fake)
    entered, release = Event(), Event()
    original = Jobs.run

    def hook(phase):
        if phase == "native_ready":
            entered.set()
            assert release.wait(10)

    def run(self, job_id):
        return original(self, job_id, hook=hook)

    monkeypatch.setattr(Jobs, "run", run)
    app = create_app(cfg.owner_root, catalogue(tmp_path / "inbox"), TOKEN, manual_sync_config=path)
    with TestClient(app, base_url=ORIGIN) as client, ThreadPoolExecutor(max_workers=1) as pool:
        headers = login(client)
        importing = pool.submit(import_first, client, headers)
        try:
            assert entered.wait(5)
            assert start(client, headers).json()["error"]["code"] == "job_busy"
            assert client.get(BASE + "/operations").json()["data"]["items"] == []
            assert not fake.calls
            process = child(
                "from pathlib import Path; import sys; from liqva.historical_sync import run,load_config; "
                "print(run(load_config(Path(sys.argv[1])))['status'])",
                path,
            )
            out, err = process.communicate(timeout=10)
            assert process.returncode == 0 and out.strip() == "owned_by_app_or_headless", err
        finally:
            release.set()
        assert importing.result(15)["series_id"]
        operation_id = start(client, headers).json()["data"]["operation_id"]
        assert wait_job(client, operation_id)["state"] == "succeeded"


def test_lifespan_shutdown_waits_actual_worker(tmp_path, monkeypatch):
    entered, observed, release = Event(), Event(), Event()
    original = hs.sync_owned

    def blocked(*args):
        entered.set()
        assert release.wait(10)
        return original(*args)

    with client_at(tmp_path, monkeypatch) as (client, cfg, _):
        monkeypatch.setattr(hs, "sync_owned", blocked)
        operation_id = start(client, login(client)).json()["data"]["operation_id"]
        assert entered.wait(5)
        service = client.app.state.sync_operations
        store = client.app.state.store
        errors = []
        intent_started, allow_intent, intent_committed = Event(), Event(), Event()
        original_persist_cancel = service.persist_cancel

        def persist_cancel(operation_id):
            intent_started.set()
            assert allow_intent.wait(5)
            original_persist_cancel(operation_id)
            intent_committed.set()

        monkeypatch.setattr(service, "persist_cancel", persist_cancel)

        def observe_shutdown():
            try:
                assert intent_started.wait(5) and service.stopping
                # Stopping precedes durable intent; force and verify that exact window.
                assert not service.detail(operation_id)["cancellation_requested"]
                assert not store.writer.closed and not store.heavy.acquire(blocking=False)
                allow_intent.set()
                assert intent_committed.wait(5)
                assert service.detail(operation_id)["cancellation_requested"]
                assert_owner_busy(cfg.owner_root)
                observed.set()
            except BaseException as exc:
                errors.append(exc)
            finally:
                allow_intent.set()
                release.set()

        observer = Thread(target=observe_shutdown)
        observer.start()
    observer.join(10)
    assert not observer.is_alive() and not errors and observed.is_set()
    assert store.writer.closed and not service.thread.is_alive()
    assert_owner_available(cfg.owner_root)


def test_receipt_bounds_and_error_projection(tmp_path, monkeypatch):
    from liqva.services.sync_operations import public_receipt

    receipt = public_receipt(
        {
            "status": "retry",
            "config": {"secret": "private"},
            "objects": [
                {
                    "key": "ETHUSDT/spot/no-header/2025-01-01",
                    "reason": "token_secret",
                    "path": "D:/private",
                }
            ]
            * 101,
        }
    )
    assert receipt["truncated"] and receipt["total_objects"] == "101"
    assert len(receipt["objects"]) == 100
    assert receipt["objects"][0]["reason"] == "sync_failed"
    assert "private" not in json.dumps(receipt) and "token_secret" not in json.dumps(receipt)
    with client_at(tmp_path, monkeypatch) as (client, _, _):
        login(client)
        monkeypatch.setattr(
            client.app.state.sync_operations, "list", lambda *args: {"x": "x" * (4 * 1024**2)}
        )
        assert client.get(BASE + "/operations").json()["error"]["code"] == "sync_response_limit"


def test_cancel_network_work_is_targeted_and_preserves_previous_publication(tmp_path, monkeypatch):
    with client_at(tmp_path, monkeypatch) as (client, cfg, fake):
        headers = login(client)
        old_id = start(client, headers, key="old").json()["data"]["operation_id"]
        old_job = wait_job(client, old_id)
        old = old_job["receipt"]["objects"][0]
        entered = Event()
        original = fake.get

        def blocked(url, target, maximum, config, control, **kwargs):
            if "2025-01-02" in url:
                entered.set()
                assert control.cancelled.wait(10)
                control.check()
            return original(url, target, maximum, config, control, **kwargs)

        monkeypatch.setattr(fake, "get", blocked)
        operation_id = start(client, headers, key="new").json()["data"]["operation_id"]
        try:
            assert entered.wait(5)
            assert (
                client.post(
                    BASE + "/operations/" + old_id + "/cancel", headers=headers, json={}
                ).json()["data"]
                == old_job
            )
            assert not client.app.state.sync_operations.control.is_cancelled()
            assert (
                client.post(
                    BASE + "/operations/" + operation_id + "/cancel", headers=headers, json={}
                ).status_code
                == 200
            )
        finally:
            client.app.state.sync_operations.cancel(operation_id)
        final = wait_job(client, operation_id)
        assert final["state"] == "cancelled" and final["cancellation_requested"]
        db = connect(cfg.output_root)
        try:
            assert snapshot(db, old["series_id"])["revision_id"] == old["revision_id"]
        finally:
            db.close()


@pytest.mark.parametrize("reason", ["rate_limited", "D:/private/token=synthetic"])
def test_failed_cycle_receipt_preserves_published_data(tmp_path, monkeypatch, reason):
    with client_at(tmp_path, monkeypatch) as (client, cfg, fake):
        headers = login(client)
        old_id = start(client, headers, key="old").json()["data"]["operation_id"]
        old = wait_job(client, old_id)["receipt"]["objects"][0]
        fake.objects["2025-01-02"] = hs.Failure(reason)
        operation_id = start(client, headers, key="failed").json()["data"]["operation_id"]
        final = wait_job(client, operation_id)
        assert final["state"] == "failed"
        assert final["error_code"] == (
            "sync_retry" if reason == "rate_limited" else "sync_attention"
        )
        assert final["receipt"]["objects"][0]["reason"] == (
            "rate_limited" if reason == "rate_limited" else "sync_failed"
        )
        assert "private" not in json.dumps(final)
        db = connect(cfg.output_root)
        try:
            assert snapshot(db, old["series_id"])["revision_id"] == old["revision_id"]
        finally:
            db.close()


def test_ledger_write_failure_is_sanitized_and_blocks_further_manual_admission(
    tmp_path, monkeypatch, caplog
):
    from liqva.observability import LOGGER

    monkeypatch.setattr(LOGGER, "handlers", [*LOGGER.handlers, caplog.handler])
    with client_at(tmp_path, monkeypatch) as (client, _, fake):
        headers = login(client)
        service = client.app.state.sync_operations

        def fail(*args):
            raise OSError("D:/private/token=synthetic")

        monkeypatch.setattr(service, "finish", fail)
        response = start(client, headers)
        assert response.status_code == 202
        service.thread.join(5)
        assert not service.thread.is_alive() and service.persistence_failed
        assert "manual_sync_persistence_failed" in caplog.text and "private" not in caplog.text
        assert not fake.calls
        assert start(client, headers, key="blocked").json()["error"]["code"] == "job_busy"
        assert service.store.heavy.acquire(blocking=False)
        service.store.heavy.release()


def test_shutdown_does_not_depend_on_ledger_detail(tmp_path, monkeypatch, request):
    with client_at(tmp_path, monkeypatch) as (client, cfg, _):
        operation_id = start(client, login(client)).json()["data"]["operation_id"]
        assert wait_job(client, operation_id)["state"] == "succeeded"
        service, store, jobs = (
            client.app.state.sync_operations,
            client.app.state.store,
            client.app.state.jobs,
        )

        def unavailable(*args):
            raise OSError("synthetic private ledger detail failure")

        monkeypatch.setattr(service, "detail", unavailable)
        # Record the actual lifespan result before fallback cleanup on a failing baseline.
        original_close = store.close
        closed = Event()

        def close():
            original_close()
            closed.set()

        monkeypatch.setattr(store, "close", close)

        # context exit below must close Store even though detail() is unavailable.
        # A pytest finalizer keeps the red test from leaking the baseline owner.
        def cleanup():
            if not store.writer.closed:
                jobs.close()
                original_close()

        request.addfinalizer(cleanup)
    assert closed.is_set() and store.writer.closed
    assert not service.thread.is_alive()
    assert_owner_available(cfg.owner_root)


@pytest.mark.parametrize("fail_finish", [False, True])
def test_shutdown_ledger_cancel_write_failure_joins_every_worker(
    tmp_path, monkeypatch, caplog, fail_finish
):
    from liqva.observability import LOGGER

    monkeypatch.setattr(LOGGER, "handlers", [*LOGGER.handlers, caplog.handler])
    cfg, path = config_file(tmp_path)
    fake = FakeHTTP({"2025-01-01": archive()})
    monkeypatch.setattr(hs, "HTTP", lambda: fake)
    auto_started, auto_exited = Event(), Event()

    def quiet_loop(self):
        auto_started.set()
        assert self.stop.wait(15)
        auto_exited.set()

    monkeypatch.setattr(AppSync, "loop", quiet_loop)
    ready, interrupted, native_cleanup, release_native = Event(), Event(), Event(), Event()
    failed_intent, jobs_started, jobs_cleanup, release_jobs = Event(), Event(), Event(), Event()
    original_native = duckdb.connect

    class Native:
        def __init__(self, *args, **kwargs):
            self.native = original_native(*args, **kwargs)

        def __getattr__(self, name):
            return getattr(self.native, name)

        def execute(self, *args, **kwargs):
            ready.set()
            assert interrupted.wait(15)
            raise ValueError("ingest_cancelled")

        def interrupt(self):
            self.native.interrupt()
            interrupted.set()

        def close(self):
            self.native.close()
            native_cleanup.set()
            assert release_native.wait(15)

    monkeypatch.setattr(duckdb, "connect", Native)
    order, errors = [], []
    client = TestClient(
        create_app(cfg.owner_root, [], TOKEN, manual_sync_config=path, sync_config=path),
        base_url=ORIGIN,
    )
    client.__enter__()
    service, automatic, jobs, store = (
        client.app.state.sync_operations,
        client.app.state.historical_sync,
        client.app.state.jobs,
        client.app.state.store,
    )
    original_db, original_jobs_close = store.db, jobs.close
    original_auto_close, original_store_close = automatic.close, store.close

    class CancelWriteFailure:
        def __init__(self, db):
            self.db = db

        def __getattr__(self, name):
            return getattr(self.db, name)

        def execute(self, sql, *args):
            if sql.startswith("UPDATE sync_operations SET cancel_requested=1"):
                failed_intent.set()
                raise OSError("D:/private/synthetic-ledger-path")
            if (
                fail_finish
                and failed_intent.is_set()
                and sql.startswith("UPDATE sync_operations SET state=")
            ):
                raise OSError("D:/private/synthetic-terminal-ledger-path")
            return self.db.execute(sql, *args)

    @contextmanager
    def db():
        with original_db() as connection:
            yield CancelWriteFailure(connection)

    def import_work():
        jobs_started.set()
        assert release_jobs.wait(15)

    pending_import = jobs.executor.submit(import_work)

    def auto_close():
        order.append("automatic")
        original_auto_close()
        assert auto_exited.is_set() and not automatic.thread.is_alive()

    def jobs_close():
        order.append("jobs")
        jobs_cleanup.set()
        original_jobs_close()
        assert pending_import.done()

    def store_close():
        assert not service.thread.is_alive() and not automatic.thread.is_alive()
        assert pending_import.done()
        order.append("store")
        original_store_close()

    monkeypatch.setattr(store, "db", db)
    monkeypatch.setattr(automatic, "close", auto_close)
    monkeypatch.setattr(jobs, "close", jobs_close)
    monkeypatch.setattr(store, "close", store_close)
    observer = None
    try:
        operation_id = start(client, login(client)).json()["data"]["operation_id"]
        assert ready.wait(10) and jobs_started.wait(5) and auto_started.wait(5)

        def observe():
            try:
                assert failed_intent.wait(10) and interrupted.wait(10) and native_cleanup.wait(10)
                assert not store.writer.closed and service.thread.is_alive()
                assert not store.heavy.acquire(blocking=False)
                assert not jobs_cleanup.is_set() and not auto_exited.is_set()
                assert_owner_busy(cfg.owner_root)
                release_native.set()
                assert jobs_cleanup.wait(10)
                assert not store.writer.closed and not pending_import.done()
                assert_owner_busy(cfg.owner_root)
            except BaseException as exc:
                errors.append(exc)
            finally:
                release_native.set()
                release_jobs.set()

        observer = Thread(target=observe)
        observer.start()
        client.__exit__(None, None, None)
        observer.join(10)
        assert not observer.is_alive() and not errors
        assert store.writer.closed and order == ["automatic", "jobs", "store"]
        assert_owner_available(cfg.owner_root)
        assert "manual_sync_shutdown_persistence_failed" in caplog.text
        assert "private" not in caplog.text
        # Only the cancel intent failed; actual cancellation outcome was persisted.
        with closing(
            sqlite3.connect((cfg.owner_root / "control.sqlite3").as_uri() + "?mode=ro", uri=True)
        ) as ledger:
            row = ledger.execute(
                "SELECT state,cancel_requested FROM sync_operations WHERE id=?", (operation_id,)
            ).fetchone()
            assert tuple(row) == ("running" if fail_finish else "cancelled", 0)
        calls = list(fake.calls)
        with TestClient(
            create_app(cfg.owner_root, [], TOKEN, manual_sync_config=path), base_url=ORIGIN
        ) as restarted:
            login(restarted)
            actual = restarted.get(BASE + "/operations/" + operation_id).json()["data"]
            assert actual["state"] == ("interrupted" if fail_finish else "cancelled")
            assert actual["error_code"] == ("process_interrupted" if fail_finish else "cancelled")
            assert fake.calls == calls
    finally:
        release_native.set()
        release_jobs.set()
        if observer is not None:
            observer.join(15)
        # Baseline failures must not leave app-owned threads/OS locks alive.
        if not store.writer.closed:
            service.control.cancel()
            service.thread.join(15)
            original_auto_close()
            original_jobs_close()
            original_store_close()


@pytest.mark.parametrize("resource", ["manual", "automatic", "jobs"])
def test_lifespan_attempts_remaining_cleanup_after_close_error(tmp_path, monkeypatch, resource):
    cfg, path = config_file(tmp_path, enabled=False)
    client = TestClient(
        create_app(cfg.owner_root, [], TOKEN, manual_sync_config=path, sync_config=path),
        base_url=ORIGIN,
    )
    client.__enter__()
    store = client.app.state.store
    resources = {
        "manual": client.app.state.sync_operations,
        "automatic": client.app.state.historical_sync,
        "jobs": client.app.state.jobs,
    }
    originals = {name: obj.close for name, obj in resources.items()}
    order = []
    for name, obj in resources.items():

        def close(name=name):
            originals[name]()
            order.append(name)
            if name == resource:
                raise RuntimeError("synthetic_close_failure")

        monkeypatch.setattr(obj, "close", close)
    try:
        with pytest.raises(RuntimeError, match="synthetic_close_failure"):
            client.__exit__(None, None, None)
        assert order == ["manual", "automatic", "jobs"]
        assert store.writer.closed
        assert_owner_available(cfg.owner_root)
    finally:
        if not store.writer.closed:
            for close in originals.values():
                close()
            store.close()


@pytest.mark.parametrize("historical_state", ["retry", "blocked"])
def test_historical_ingest_cancelled_does_not_cancel_new_operation(
    tmp_path, monkeypatch, historical_state
):
    from datetime import date, datetime, timezone
    import io
    import zipfile

    from liqva.dataset_pins import metadata
    from liqva.storage import file_hash

    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            instant = datetime(2026, 11, 30, 12, tzinfo=timezone.utc)
            return instant.astimezone(tz) if tz else instant.replace(tzinfo=None)

    monkeypatch.setattr(hs, "datetime", Clock)
    with client_at(
        tmp_path,
        monkeypatch,
        end=date(2025, 1, 4),
        max_objects=2,
        max_attempts=1 if historical_state == "blocked" else 5,
    ) as (client, cfg, fake):
        # Distinct source event IDs across days preserve the accepted conflict policy.
        for day, event_id in (("2025-01-02", 18), ("2025-01-03", 19)):
            buffer = io.BytesIO()
            with (
                zipfile.ZipFile(io.BytesIO(archive(day))) as source,
                zipfile.ZipFile(buffer, "w") as target,
            ):
                target.writestr(
                    "trades.csv",
                    source.read("trades.csv").replace(b"17,", f"{event_id},".encode(), 1),
                )
            fake.objects[day] = buffer.getvalue()
        entered = Event()
        original = fake.get

        def download(url, target, maximum, config, control, **kwargs):
            if url.endswith("2025-01-02.zip"):
                entered.set()
                assert control.cancelled.wait(10)
                control.check()
            return original(url, target, maximum, config, control, **kwargs)

        monkeypatch.setattr(fake, "get", download)
        headers = login(client)
        first_id = start(client, headers, key="cancel-first").json()["data"]["operation_id"]
        try:
            assert entered.wait(10)
            assert (
                client.post(
                    BASE + "/operations/" + first_id + "/cancel", headers=headers, json={}
                ).status_code
                == 200
            )
        finally:
            client.app.state.sync_operations.cancel(first_id)
        first = wait_job(client, first_id)
        assert first["state"] == "cancelled" and first["cancellation_requested"]
        assert client.app.state.sync_operations.control.is_cancelled()
        historical_key = "ETHUSDT/spot/no-header/2025-01-02"

        def progress_row():
            with closing(
                sqlite3.connect((cfg.output_root / "sync.sqlite3").as_uri() + "?mode=ro", uri=True)
            ) as db:
                db.row_factory = sqlite3.Row
                return dict(
                    db.execute("SELECT * FROM objects WHERE key=?", (historical_key,)).fetchone()
                )

        historical = progress_row()
        assert (
            historical["state"] == historical_state and historical["reason"] == "ingest_cancelled"
        )
        assert historical["next_retry"] > int(Clock.now(timezone.utc).timestamp())
        old = next(o for o in first["receipt"]["objects"] if o["state"] == "verified")
        with metadata(cfg.output_root) as db:
            old_snapshot = snapshot(db, old["series_id"], old["revision_id"])
        old_part = old_snapshot["partitions"]["2025-01-01"]
        assert file_hash(cfg.output_root / old_part["path"]) == old_part["sha256"]
        calls = len(fake.calls)
        expected_status = "attention" if historical_state == "blocked" else "retry"
        for key in ("new-key-with-publication", "new-key-without-publication"):
            operation_id = start(client, headers, key=key).json()["data"]["operation_id"]
            actual = wait_job(client, operation_id)
            assert not actual["cancellation_requested"]
            assert not client.app.state.sync_operations.control.is_cancelled()
            assert actual["receipt"]["status"] == expected_status
            retained = next(o for o in actual["receipt"]["objects"] if o["key"] == historical_key)
            assert (
                retained["state"] == historical_state and retained["reason"] == "ingest_cancelled"
            )
            assert progress_row() == historical  # No erased reason/backoff or forced retry.
            assert actual["state"] == "failed" and actual["error_code"] == "sync_" + expected_status
            if key == "new-key-with-publication":
                published = next(
                    o for o in actual["receipt"]["objects"] if o["state"] == "verified"
                )
                assert published["key"].endswith("2025-01-03")
                with metadata(cfg.output_root) as db:
                    active = snapshot(db, old["series_id"])
                    assert active["revision_id"] == published["revision_id"] != old["revision_id"]
                assert actual["receipt"]["attempted"] == "1"
            else:
                assert actual["receipt"]["attempted"] == "0"
            with metadata(cfg.output_root) as db:
                assert snapshot(db, old["series_id"], old["revision_id"]) == old_snapshot
            assert file_hash(cfg.output_root / old_part["path"]) == old_part["sha256"]
        assert len(fake.calls[calls:]) == 2
        assert all("2025-01-03.zip" in url for url, _ in fake.calls[calls:])


@pytest.mark.parametrize("resource", ["manual", "automatic", "jobs"])
def test_lifespan_close_error_still_joins_active_workers(tmp_path, monkeypatch, resource):
    cfg, path = config_file(tmp_path)
    manual_cleanup, auto_cleanup, jobs_cleanup = Event(), Event(), Event()
    release_manual, release_auto, release_jobs = Event(), Event(), Event()
    started, import_started = Event(), Event()

    def sync_owned(config, control):
        started.set()
        assert control.cancelled.wait(15)
        manual_cleanup.set()
        assert release_manual.wait(15)
        control.check()

    def auto_loop(self):
        assert self.stop.wait(15)
        auto_cleanup.set()
        assert release_auto.wait(15)

    monkeypatch.setattr(hs, "sync_owned", sync_owned)
    monkeypatch.setattr(AppSync, "loop", auto_loop)
    client = TestClient(
        create_app(cfg.owner_root, [], TOKEN, manual_sync_config=path, sync_config=path),
        base_url=ORIGIN,
    )
    client.__enter__()
    service, automatic, jobs, store = (
        client.app.state.sync_operations,
        client.app.state.historical_sync,
        client.app.state.jobs,
        client.app.state.store,
    )
    original_db, original_jobs_close = store.db, jobs.close
    original_manual_cancel, original_auto_cancel = None, automatic.control.cancel
    errors = []
    observer = None

    def import_work():
        import_started.set()
        assert release_jobs.wait(15)

    pending_import = jobs.executor.submit(import_work)

    def jobs_close():
        jobs_cleanup.set()
        original_jobs_close()

    monkeypatch.setattr(jobs, "close", jobs_close)
    try:
        start(client, login(client))
        assert started.wait(5) and import_started.wait(5)
        original_manual_cancel = service.control.cancel
        if resource in {"manual", "automatic"}:
            control = service.control if resource == "manual" else automatic.control
            original = control.cancel

            def cancel():
                original()
                raise RuntimeError("synthetic_close_failure")

            monkeypatch.setattr(control, "cancel", cancel)
        else:

            class ScanFailure:
                def __init__(self, db):
                    self.db = db

                def __getattr__(self, name):
                    return getattr(self.db, name)

                def execute(self, sql, *args):
                    if sql.startswith("SELECT id FROM import_jobs"):
                        raise RuntimeError("synthetic_close_failure")
                    return self.db.execute(sql, *args)

            @contextmanager
            def db():
                with original_db() as connection:
                    yield ScanFailure(connection)

            monkeypatch.setattr(store, "db", db)

        def observe():
            try:
                assert manual_cleanup.wait(10)
                assert not store.writer.closed and service.thread.is_alive()
                assert not store.heavy.acquire(blocking=False)
                release_manual.set()
                assert auto_cleanup.wait(10)
                assert not store.writer.closed and automatic.thread.is_alive()
                release_auto.set()
                assert jobs_cleanup.wait(10)
                assert not store.writer.closed and not pending_import.done()
                assert_owner_busy(cfg.owner_root)
            except BaseException as exc:
                errors.append(exc)
            finally:
                release_manual.set()
                release_auto.set()
                release_jobs.set()

        observer = Thread(target=observe)
        observer.start()
        with pytest.raises(RuntimeError, match="synthetic_close_failure"):
            client.__exit__(None, None, None)
        observer.join(10)
        assert not observer.is_alive() and not errors
        assert not service.thread.is_alive() and not automatic.thread.is_alive()
        assert pending_import.done() and store.writer.closed
        assert_owner_available(cfg.owner_root)
    finally:
        release_manual.set()
        release_auto.set()
        release_jobs.set()
        if observer is not None:
            observer.join(15)
        monkeypatch.setattr(store, "db", original_db)
        if service.control is not None and callable(original_manual_cancel):
            monkeypatch.setattr(service.control, "cancel", original_manual_cancel)
        monkeypatch.setattr(automatic.control, "cancel", original_auto_cancel)
        if not store.writer.closed:
            service.close()
            automatic.close()
            original_jobs_close()
            store.close()
