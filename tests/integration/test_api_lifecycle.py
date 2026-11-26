from pathlib import Path
from threading import Event, Thread
import time

import duckdb
import pytest

from liqva.services.bars import Bars, QueryControl
from liqva.storage import StorageError
from tests.integration.test_api import START, END, client_at, import_first, login
from tests.integration.test_api import TOKEN


def test_chunked_body_limit_and_idempotency(tmp_path: Path) -> None:
    with client_at(tmp_path) as client:
        headers = login(client)
        response = client.post(
            "/api/v1/session/logout",
            headers={**headers, "Content-Type": "application/json"},
            content=iter([b"x" * (512 * 1024), b"y" * (512 * 1024 + 1)]),
        )
        assert response.status_code == 413
        source = client.get("/api/v1/source-files").json()["data"][0]
        body = {
            "source_file_ids": [source["file_id"]],
            "market": "spot",
            "feed": "raw",
            "normalizer_version": "v1",
        }
        headers["Idempotency-Key"] = "replay-safe"
        first = client.post("/api/v1/imports", headers=headers, json=body)
        second = client.post("/api/v1/imports", headers=headers, json=body)
        assert first.status_code == second.status_code == 202
        assert first.json()["data"]["job_id"] == second.json()["data"]["job_id"]
        other = client.get("/api/v1/source-files").json()["data"][1]
        assert (
            client.post(
                "/api/v1/imports",
                headers=headers,
                json={**body, "source_file_ids": [other["file_id"]], "market": other["market"]},
            ).status_code
            == 409
        )


def test_query_native_cancel_retains_slot(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    with client_at(tmp_path) as client:
        headers = login(client)
        series = import_first(client, headers)
        store = client.app.state.store
        with store.heavy:
            pass
        entered, interrupted, release = Event(), Event(), Event()
        original = duckdb.connect

        class SlowConnection:
            def __init__(self, *args: object, **kwargs: object) -> None:
                self.native = original(*args, **kwargs)

            def execute(self, *args: object) -> object:
                entered.set()
                try:
                    self.native.execute(
                        "SELECT sum(a.i*b.i) FROM range(1000000) a(i), range(1000000) b(i)"
                    )
                finally:
                    interrupted.set()
                    assert release.wait(5)
                return self.native.execute(*args)

            def interrupt(self) -> None:
                self.native.interrupt()

            def close(self) -> None:
                self.native.close()

        monkeypatch.setattr(duckdb, "connect", SlowConnection)
        control = QueryControl()
        errors = []

        def worker() -> None:
            try:
                Bars(store).read(series["series_id"], int(START), int(END), 60, control=control)
            except StorageError as exc:
                errors.append(str(exc))

        thread = Thread(target=worker)
        thread.start()
        assert entered.wait(5)
        time.sleep(0.05)
        control.cancel()
        assert interrupted.wait(5)
        assert not store.heavy.acquire(blocking=False)
        release.set()
        thread.join(5)
        assert not thread.is_alive()
        assert errors == ["query_cancelled"]
        assert store.heavy.acquire(blocking=False)
        store.heavy.release()


def test_bootstrap_is_one_use_under_concurrent_requests() -> None:
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from liqva.api.security import Security

    security = Security(TOKEN)
    barrier = Barrier(8)

    def attempt(_: int) -> bool:
        barrier.wait(timeout=5)
        try:
            security.bootstrap(TOKEN)
            return True
        except StorageError as exc:
            assert str(exc) == "session_required"
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(attempt, range(8))) == 1
    assert len(security.sessions) == 1
