"""Actual startup regression for hosted Windows TEMP short-path aliases."""

import ctypes
import json
from pathlib import Path
import sys

from fastapi.testclient import TestClient
import pytest

from liqva.api import create_app, ORIGIN
from liqva import historical_sync as hs
from tests.browser_sync import fixture_config
from tests.integration.test_api import TOKEN, login


@pytest.mark.parametrize("short_path", [False, True])
def test_offline_browser_owner_registration_uses_store_resolved_path(
    tmp_path, monkeypatch, short_path
):
    scratch = tmp_path / "long offline browser temporary directory"
    scratch.mkdir()
    alias = scratch
    if short_path:
        if sys.platform != "win32":
            pytest.skip("Windows short path alias regression")
        buffer = ctypes.create_unicode_buffer(32768)
        size = ctypes.windll.kernel32.GetShortPathNameW(str(scratch), buffer, len(buffer))
        assert 0 < size < len(buffer)
        alias = Path(buffer.value)
        if alias == scratch:
            pytest.skip("filesystem has 8.3 aliases disabled")
        assert alias.resolve() == scratch.resolve()

    def forbidden(*args, **kwargs):
        pytest.fail("browser startup must not use market network")

    monkeypatch.setattr(hs.HTTP, "get", forbidden)
    cfg = fixture_config(alias)
    path = scratch / "manual.json"
    path.write_text(json.dumps(cfg.payload()), encoding="utf-8")
    with TestClient(
        create_app(cfg.owner_root, [], TOKEN, manual_sync_config=path), base_url=ORIGIN
    ) as client:
        login(client)
        assert cfg.owner_root == (scratch.resolve() / "owner with spaces")
        assert client.get("/api/v2/sync/config").json()["data"]["state"] == "enabled"
        assert client.app.state.store.root == cfg.owner_root
    assert not cfg.output_root.exists()
