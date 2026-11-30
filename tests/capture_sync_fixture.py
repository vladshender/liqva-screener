"""Explicit fixture capture; never imported by product or ordinary tests."""

from dataclasses import replace
import json
from pathlib import Path
import tempfile
from unittest.mock import patch

from fastapi.testclient import TestClient

from liqva.api import create_app, ORIGIN
from liqva import historical_sync as hs
from tests.integration.test_api import TOKEN, login
from tests.integration.test_historical_sync import FakeHTTP, archive
from tests.integration.test_sync_operations import config_file, wait_job


def main() -> None:
    captured = {
        "provenance": "Actual isolated TestClient HTTP; FakeHTTP tiny ZIP/checksum; real parser/publication. tests/capture_sync_fixture.py"
    }
    with tempfile.TemporaryDirectory(prefix="liqva-sync-capture-") as tmp:
        root = Path(tmp)
        cfg, path = config_file(root)
        fake = FakeHTTP({"2025-01-01": archive(), "2025-01-02": archive("2025-01-02")})
        with patch.object(hs, "HTTP", lambda: fake):
            with TestClient(
                create_app(cfg.owner_root, [], TOKEN, manual_sync_config=path), base_url=ORIGIN
            ) as client:
                headers = login(client)
                captured["config"] = client.get("/api/v2/sync/config").json()
                c = captured["config"]["data"]["config"]
                for offset in (0, 1):
                    captured[f"plan{offset}"] = client.get(
                        "/api/v2/sync/plan",
                        params={"config_id": c["config_id"], "limit": 1, "after": offset},
                    ).json()
                body = {
                    "config_id": c["config_id"],
                    "config_version": c["version"],
                    "config_fingerprint": c["fingerprint"],
                }
                response = client.post(
                    "/api/v2/sync/operations",
                    json=body,
                    headers={**headers, "Idempotency-Key": "capture-offline-only"},
                )
                operation_id = response.json()["data"]["operation_id"]
                wait_job(client, operation_id)
                captured["succeeded"] = client.get("/api/v2/sync/operations/" + operation_id).json()
                captured["history"] = client.get("/api/v2/sync/operations?limit=5").json()
        assert len(fake.calls) == 2
        # Disabled/unconfigured are actual reads from separate app lifespans, never fake responses.
        disabled = root / "disabled.json"
        disabled.write_text(json.dumps(replace(cfg, enabled=False).payload()), encoding="utf-8")
        for name, config_path in (("disabled", disabled), ("unconfigured", None)):
            with TestClient(
                create_app(cfg.owner_root, [], TOKEN, manual_sync_config=config_path),
                base_url=ORIGIN,
            ) as client:
                login(client)
                captured[name] = client.get("/api/v2/sync/config").json()
    out = Path(__file__).resolve().parents[1] / "frontend/src/api/sync.fixture.json"
    out.write_text(json.dumps(captured, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("PASS: actual offline sync fixture captured")


if __name__ == "__main__":
    main()
