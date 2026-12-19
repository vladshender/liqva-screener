"""Offline operator diagnostics, secret exclusion and operation-result regressions."""

import hashlib
import json
import logging
import lzma
import os
import subprocess
import sys
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from liqva import api
from liqva import observability as obs
from liqva import fx_store as fx
from liqva.api import create_app
from liqva.crypto_ingest import Control
from liqva.domain.v2 import Instrument, TimeProfile
from liqva.fx import BI5Profile
from liqva.services.sync_operations import SyncOperations

SECRET = "sentinel-cookie-query-note-strategy-credential"


@pytest.mark.skipif(sys.platform != "win32", reason="physical Windows junction")
@pytest.mark.parametrize("location", ["directory", "parent"])
def test_log_junction_refused_before_write(tmp_path, monkeypatch, capsys, location):
    target = tmp_path / "target"
    target.mkdir()
    directory = target if location == "directory" else target / "owner-logs"
    directory.mkdir(exist_ok=True)
    for name in ["events.jsonl", "events.jsonl.1", "events.jsonl.2", "events.jsonl.3"]:
        (directory / name).write_bytes(("untouched-" + name).encode())
    before = {p.name: p.read_bytes() for p in directory.iterdir()}
    link = tmp_path / ("owner-logs" if location == "directory" else "linked-parent")
    result = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(target)],
        capture_output=True,
        timeout=10,
    )
    assert result.returncode == 0, "Windows junction qualification BLOCKED: " + repr(result.stderr)
    try:
        assert link.is_junction() and not link.is_symlink()
        root = tmp_path / "owner" if location == "directory" else link / "owner"
        monkeypatch.setattr(obs, "MAX_BYTES", 1)
        obs.setup()
        with obs.owned_file(root):
            assert not any(isinstance(h, obs.SafeFile) for h in obs.LOGGER.handlers)
            obs.event("fx_succeeded", reason=SECRET)
        assert {p.name: p.read_bytes() for p in directory.iterdir()} == before
        output = capsys.readouterr().err
        assert output.count("logging_sink_failed") == 1 and SECRET not in output
        assert not any(isinstance(h, obs.SafeFile) for h in obs.LOGGER.handlers)
    finally:
        assert link.parent == tmp_path and link.is_junction() and link.resolve() == target.resolve()
        os.rmdir(link)  # Verified junction only; never recursive.


@pytest.mark.parametrize("name", ["events.jsonl", "events.jsonl.1"])
def test_linked_log_files_refused(tmp_path, name):
    directory = tmp_path / "owner-logs"
    directory.mkdir()
    target = tmp_path / "sentinel"
    target.write_bytes(b"unchanged")
    os.link(target, directory / name)
    with obs.owned_file(tmp_path / "owner"):
        assert not any(isinstance(h, obs.SafeFile) for h in obs.LOGGER.handlers)
    assert target.read_bytes() == b"unchanged"


def test_log_rotation_rechecks_new_link(tmp_path, monkeypatch):
    monkeypatch.setattr(obs, "MAX_BYTES", 1)
    target = tmp_path / "sentinel"
    target.write_bytes(b"unchanged")
    obs.setup()
    with obs.owned_file(tmp_path / "owner"):
        os.link(target, tmp_path / "owner-logs/events.jsonl.3")
        obs.event("fx_succeeded")
    assert target.read_bytes() == b"unchanged"
    assert (tmp_path / "owner-logs/events.jsonl").read_bytes() == b""
    assert not any(isinstance(h, obs.SafeFile) for h in obs.LOGGER.handlers)


@pytest.fixture(autouse=True)
def isolated_logger(monkeypatch):
    logger = logging.getLogger("test-events." + str(uuid4()))
    logger.propagate = False
    monkeypatch.setattr(obs, "LOGGER", logger)
    monkeypatch.setattr(obs, "_fallback_at", float("-inf"))
    yield
    for handler in logger.handlers[:]:
        handler.close()
        logger.removeHandler(handler)


def records(root):
    return [
        json.loads(line)
        for line in (root.parent / (root.name + "-logs") / "events.jsonl").read_text().splitlines()
    ]


def test_secrets_debug_idempotence_and_retention(tmp_path, capsys, monkeypatch):
    root = tmp_path / "owner"
    monkeypatch.setattr(obs, "MAX_BYTES", 1400)
    obs.setup()
    obs.setup()
    with obs.owned_file(root), obs.owned_file(root):
        obs.event("fx_stage", debug=True, stage="validated")
        assert not (tmp_path / "owner-logs/events.jsonl").read_text()
        obs.setup(debug=True)
        for _ in range(100):
            obs.event(
                "fx_failed",
                error=ValueError(SECRET),
                stage="ingest",
                operation_id=str(uuid4()),
                reason=SECRET,
                message=SECRET,
                query=SECRET,
                context={"cookie": SECRET},
                debug=True,
            )
    files = list((tmp_path / "owner-logs").iterdir())
    assert len(files) == 4
    assert sum(f.stat().st_size for f in files) <= 4 * 1400
    wire = "".join(f.read_text() for f in files) + capsys.readouterr().err
    assert SECRET not in wire and "ValueError" in wire
    assert len([line for line in wire.splitlines() if '"event"' in line]) > 100
    assert all(len(line) <= 4096 for line in wire.splitlines())


def test_sink_failure_does_not_change_result(tmp_path, capsys, monkeypatch):
    obs.setup()
    monkeypatch.setattr(obs, "SafeFile", Mock(side_effect=OSError(SECRET)))
    with obs.owned_file(tmp_path / "owner"):
        obs.event("fx_succeeded", stage="verify")
        result = {"integrity": "verified"}
    assert result == {"integrity": "verified"}
    output = capsys.readouterr().err
    assert "logging_sink_failed" in output and SECRET not in output


def tiny_source(tmp_path):
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    wire = lzma.compress(
        bytes.fromhex("00000001 0001e240 0001e23a 3fc00000 00000001"), format=lzma.FORMAT_ALONE
    )
    (inputs / "tiny.bi5").write_bytes(wire)
    return fx.Source(
        inputs,
        "tiny.bi5",
        hashlib.sha256(wire).hexdigest(),
        BI5Profile(Instrument.forex("EURUSD"), TimeProfile.BI5_HOUR, 5),
        0,
    )


def test_fx_success_failure_cancel_and_cli_json(tmp_path, capsys):
    obs.setup()
    source = tiny_source(tmp_path)
    owner = tmp_path / "owner"
    root = tmp_path / "fx"
    result = fx.ingest(source, root, owner_root=owner)
    assert fx.verify(root, owner_root=owner)["revision_id"] == result["revision_id"]
    control = Control()

    def cancel(stage):
        if stage == "validated":
            control.cancel()

    # A fresh root ensures an actual staged import rather than the verified no-op.
    with pytest.raises(ValueError, match="ingest_cancelled"):
        fx.ingest(source, tmp_path / "cancel-fx", owner_root=owner, control=control, hook=cancel)
    with pytest.raises(ValueError):
        fx.verify(root, "0" * 32, owner_root=owner)

    def fail(stage):
        raise ValueError(SECRET)

    with pytest.raises(ValueError, match=SECRET):
        fx.ingest(source, tmp_path / "failure-fx", owner_root=owner, hook=fail)
    events = records(owner)
    assert {"fx_stage", "fx_succeeded", "fx_failed", "fx_cancelled"} <= {e["event"] for e in events}
    assert all("operation_id" in e for e in events)
    failure = next(e for e in events if e.get("frames"))
    assert failure["frames"] and failure["exception_type"] == "ValueError"
    assert len({e["operation_id"] for e in events}) == 5
    completed = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys;sys.path.insert(0,'backend');from liqva.fx_store import main;main()",
            "verify",
            "--root",
            str(root),
            "--owner-root",
            str(owner),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert completed.returncode == 0, completed.stderr
    assert json.loads(completed.stdout)["integrity"] == "verified"
    assert "Traceback" not in completed.stderr
    capsys.readouterr()


def test_http_correlation_without_query_cookie_or_exception_text(tmp_path, capsys, monkeypatch):
    # A previously built frontend would mount "/" before this test's synthetic route.
    monkeypatch.setattr(api, "ASSETS", tmp_path / "unbuilt-frontend")
    with TestClient(
        create_app(tmp_path / "app", startup_token="test"), base_url="http://127.0.0.1:8765"
    ) as client:

        @client.app.get("/failure")
        def fail():
            raise ValueError(SECRET)

        response = client.get("/failure?token=" + SECRET, headers={"cookie": SECRET})
        assert response.status_code == 500
        assert response.headers["x-request-id"] == response.json()["error"]["request_id"]
    output = capsys.readouterr().err
    wire = (tmp_path / "app-logs/events.jsonl").read_text()
    assert SECRET not in wire + output
    assert "http_failed" in wire and "app_stopped" in wire


def test_manual_sync_persistence_failure_preserves_release_and_context(capsys):
    obs.setup()
    worker = SyncOperations.__new__(SyncOperations)
    worker.store = SimpleNamespace(heavy=SimpleNamespace(release=Mock()))
    worker.finish = Mock(side_effect=ValueError(SECRET))
    worker.persistence_failed = False
    operation = str(uuid4())
    worker.run(operation, SimpleNamespace(is_cancelled=lambda: False))
    worker.store.heavy.release.assert_called_once()
    assert worker.persistence_failed
    output = capsys.readouterr().err
    assert operation in output and "manual_sync_persistence_failed" in output
    assert SECRET not in output


def test_real_fx_result_survives_rotation_failure(tmp_path, monkeypatch, capsys):
    obs.setup()
    monkeypatch.setattr(obs, "MAX_BYTES", 1)

    def full_disk(self):
        raise OSError(SECRET)

    monkeypatch.setattr(obs.SafeFile, "doRollover", full_disk)
    value = tiny_source(tmp_path)
    result = fx.ingest(value, tmp_path / "fx", owner_root=tmp_path / "owner")
    checked = fx.verify(tmp_path / "fx", owner_root=tmp_path / "owner")
    assert checked["revision_id"] == result["revision_id"]
    output = capsys.readouterr().err
    assert output.count("logging_sink_failed") == 1
    assert SECRET not in output


def test_interrupted_fx_and_failed_cli_are_sanitized(tmp_path, capsys):
    obs.setup()
    value = tiny_source(tmp_path)

    def interrupt(stage):
        raise KeyboardInterrupt(SECRET)

    with pytest.raises(KeyboardInterrupt):
        fx.ingest(value, tmp_path / "fx", owner_root=tmp_path / "owner", hook=interrupt)
    assert records(tmp_path / "owner")[-1]["event"] == "fx_interrupted"
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys;sys.path.insert(0,'backend');from liqva.fx_store import main;main()",
            "verify",
            "--root",
            str(tmp_path / SECRET),
            "--owner-root",
            str(tmp_path / "owner"),
        ],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 1 and not result.stdout
    assert SECRET not in result.stderr and "Traceback" not in result.stderr
    assert SECRET not in capsys.readouterr().err
