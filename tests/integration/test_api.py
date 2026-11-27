from collections.abc import Iterator
from contextlib import contextmanager
import json
from pathlib import Path
import time
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from liqva.api import ORIGIN, create_app
from liqva.api.contracts import BarResponse
from liqva.ingest import catalogue
from liqva.services.jobs import TERMINAL
from scripts.provision_fixture import provision

START = "1794873600000000"
END = "1794873900000000"
TOKEN = "synthetic-test-token-only-32-characters"


@contextmanager
def client_at(tmp_path: Path) -> Iterator[TestClient]:
    provision(tmp_path / "inbox")
    app = create_app(tmp_path / "store", catalogue(tmp_path / "inbox"), TOKEN)
    with TestClient(app, base_url=ORIGIN) as client:
        yield client


def login(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/v1/session/bootstrap", headers={"Origin": ORIGIN}, json={"startup_token": TOKEN}
    )
    assert response.status_code == 200, response.text
    assert (
        "HttpOnly" in response.headers["set-cookie"]
        and "SameSite=strict" in response.headers["set-cookie"]
    )
    return {
        "Origin": ORIGIN,
        "X-CSRF-Token": client.get("/api/v1/session").json()["data"]["csrf_token"],
    }


def import_first(client: TestClient, headers: dict[str, str], index: int = 0) -> dict:
    source = client.get("/api/v1/source-files").json()["data"][index]
    response = client.post(
        "/api/v1/imports",
        headers={**headers, "Idempotency-Key": str(uuid4())},
        json={
            "source_file_ids": [source["file_id"]],
            "market": source["market"],
            "feed": source["feed"],
            "normalizer_version": "v1",
        },
    )
    assert response.status_code == 202, response.text
    job = response.json()["data"]
    deadline = time.monotonic() + 10
    while job["state"] not in TERMINAL and time.monotonic() < deadline:
        time.sleep(0.01)
        job = client.get(f"/api/v1/jobs/{job['job_id']}").json()["data"]
    assert job["state"] == "succeeded", job
    series = client.get("/api/v1/series").json()["data"]
    return next(
        s for s in series if s["market"] == source["market"] and s["feed"] == source["feed"]
    )


def test_security_bootstrap_csrf_and_error_hygiene(tmp_path: Path) -> None:
    with client_at(tmp_path) as client:
        assert client.get("/api/v1/health").json() == {"status": "ok"}
        assert client.get("/api/v1/source-files").status_code == 401
        body = {"startup_token": TOKEN}
        for origin in (
            "https://evil.test",
            ORIGIN + ".evil",
            "null",
            "http://localhost:8765",
            "http://127.0.0.1:5173",
        ):
            assert (
                client.post(
                    "/api/v1/session/bootstrap", headers={"Origin": origin}, json=body
                ).status_code
                == 403
            )
        assert client.post("/api/v1/session/bootstrap", json=body).status_code == 403
        assert (
            client.post(
                "/api/v1/session/bootstrap",
                headers={"Origin": ORIGIN},
                json={"startup_token": "ї" * 32},
            ).status_code
            == 401
        )
        assert client.get("/", headers={"Host": "evil.test:8765"}).status_code == 403
        headers = login(client)
        assert (
            client.post("/api/v1/session/bootstrap", headers=headers, json=body).status_code == 401
        )
        assert (
            client.post("/api/v1/session/logout", headers={"Origin": ORIGIN}, json={}).status_code
            == 403
        )
        response = client.get("/api/v1/diagnostics")
        assert "frame-ancestors 'none'" in response.headers["content-security-policy"]
        assert response.headers["cache-control"] == "no-store"
        for secret in (
            TOKEN,
            headers["X-CSRF-Token"],
            str(tmp_path),
            "Traceback",
            "relative",
            "staging",
        ):
            assert secret not in response.text
        assert client.get("/api/v1/source-files?path=C:/secret").status_code == 422
        assert client.get("/openapi.json").status_code == 404
        assert client.get("/api/v1/indicator-configs").status_code == 404
        assert (
            client.post(
                "/api/v1/imports",
                headers={**headers, "Idempotency-Key": "bad"},
                json={"source_file_ids": [123], "url": "https://secret.invalid"},
            ).status_code
            == 422
        )
        large = client.post("/api/v1/session/logout", headers=headers, content=b"x" * (1024**2 + 1))
        assert large.status_code == 422  # JSON Content-Type checked before body exchange
        large = client.post(
            "/api/v1/session/logout",
            headers={**headers, "Content-Type": "application/json"},
            content=b"x" * (1024**2 + 1),
        )
        assert large.status_code == 413
        assert client.post("/api/v1/session/logout", headers=headers, json={}).status_code == 204
        assert client.get("/api/v1/session").status_code == 401


def test_api_exact_contract_cursor_bounds_and_busy(tmp_path: Path) -> None:
    with client_at(tmp_path) as client:
        headers = login(client)
        series = import_first(client, headers)
        route = f"/api/v1/series/{series['series_id']}/bars"
        params = {"from_us": START, "to_us": END, "tf": "1m", "limit": "2"}
        first = client.get(route, params=params)
        assert first.status_code == 200, first.text
        page = first.json()
        assert page["data"][0]["volume_base"] == "0.70000000"
        assert page["data"][0]["delta_percent"] == "42.857142857143"
        assert page["data"][0]["e1"] == {"value": None, "reason": "not_enabled"}
        for bar in page["data"]:
            BarResponse.model_validate(bar)
        cursor = page["meta"]["next_cursor"]
        second = client.get(route, params={**params, "cursor": cursor}).json()
        assert second["data"][0]["quality"]["coverage"] == "unknown"
        assert second["data"][0]["volume_base"] is None
        third = client.get(route, params={**params, "cursor": second["meta"]["next_cursor"]}).json()
        assert third["data"][0]["cvd_base"] == "0.10000000"
        assert third["meta"]["next_cursor"] is None
        for patch, status in [
            ({"cursor": cursor + "x"}, 400),
            ({"cursor": cursor, "limit": "3"}, 400),
            ({"from_us": str(int(START) + 1)}, 422),
            ({"from_us": END, "to_us": START}, 422),
            ({"to_us": str(int(START) + 32 * 86400000000)}, 422),
            ({"limit": "5001"}, 422),
            ({"tf": "1h"}, 422),
            ({"sql": "SELECT *"}, 422),
            ({"config_id": str(uuid4())}, 422),
            ({"from_us": "1e15"}, 422),
            ({"from_us": "999999999999999999999999999999999999999999"}, 422),
        ]:
            response = client.get(route, params={**params, **patch})
            assert response.status_code == status, (patch, response.text)
        app = client.app
        app.state.store.heavy.acquire()
        try:
            response = client.get(route, params=params)
            assert response.status_code == 429 and response.headers["retry-after"] == "1"
            assert client.get("/api/v1/session").status_code == 200
            assert client.get("/api/v1/diagnostics").status_code == 200
        finally:
            app.state.store.heavy.release()
        with app.state.store.db() as db:
            db.execute(
                "UPDATE dataset_revisions SET available=0 WHERE id=?", (series["revision_id"],)
            )
        assert client.get(route, params={**params, "cursor": cursor}).status_code == 410


def test_cursor_restart_and_bootstrap_expiry(tmp_path: Path) -> None:
    from liqva.api.security import Security
    from liqva.storage import StorageError

    old = Security(TOKEN)
    cursor = old.encode({"binding": "test", "last": 1})
    with pytest.raises(StorageError, match="invalid_cursor"):
        Security(TOKEN).decode(cursor)
    old.expires = 0
    with pytest.raises(StorageError, match="session_required"):
        old.bootstrap(TOKEN)


def test_openapi_m1_snapshot() -> None:
    app = create_app()
    expected = {
        "/api/v1/health",
        "/api/v1/session/bootstrap",
        "/api/v1/session",
        "/api/v1/session/logout",
        "/api/v1/source-files",
        "/api/v1/imports",
        "/api/v1/jobs/{job_id}",
        "/api/v1/jobs/{job_id}/cancel",
        "/api/v1/series",
        "/api/v1/series/{series_id}/bars",
        "/api/v1/diagnostics",
    }
    snapshot = app.openapi()
    snapshot["paths"] = {
        path: value for path, value in snapshot["paths"].items() if path.startswith("/api/v1/")
    }
    snapshot["paths"].pop("/api/v1/pairs")  # DEV-07 receipt remains historical.
    assert set(snapshot["paths"]) == expected
    old = json.loads(Path("documents/07-Implementation/dev-07-openapi.json").read_text())
    assert snapshot["paths"] == old["paths"]
    for name, schema in old["components"]["schemas"].items():
        current = snapshot["components"]["schemas"][name]
        if name == "SeriesResponse":
            current = {
                **current,
                "properties": {
                    key: value
                    for key, value in current["properties"].items()
                    if key in schema["properties"]
                },
            }
        assert current == schema
