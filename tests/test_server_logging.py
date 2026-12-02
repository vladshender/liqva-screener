"""OBS-F01: actual occupied ephemeral bind and sanitized framework boundary."""

import json
import logging
import os
from pathlib import Path
import subprocess
import sys

import pytest

from liqva import __main__ as launcher
from liqva import observability as obs
from liqva.ownership import owner

SECRET = "sentinel-bootstrap-cookie-query-config"
CHILD = """
import os,runpy,socket,sys,threading
import uvicorn
class NoBrowser:
    def __init__(self,*args,**kwargs): pass
    def start(self): pass
threading.Timer=NoBrowser
occupied=socket.socket()
occupied.bind(('127.0.0.1',0))
occupied.listen(1)
port=occupied.getsockname()[1]
original=uvicorn.run
def run(*args,**kwargs):
    kwargs['port']=port
    if os.environ.get('OBS_PROBE_NORMAL') == '1':
        occupied.close()
        class StopAfterListening(uvicorn.Server):
            async def startup(self, sockets=None):
                await super().startup(sockets)
                assert self.started
            async def main_loop(self):
                self.should_exit=True
                await super().main_loop()
        return StopAfterListening(uvicorn.Config(*args,**kwargs)).run()
    return original(*args,**kwargs)
uvicorn.run=run
sys.argv=['liqva','--open']
runpy.run_module('liqva',run_name='__main__')
"""


def test_actual_occupied_ephemeral_bind_is_diagnosed_before_cleanup(tmp_path):
    root = tmp_path / "owner"
    result = subprocess.run(
        [sys.executable, "-B", "-c", CHILD],
        env={
            **os.environ,
            "PYTHONPATH": str(Path("backend").resolve()),
            "LIQVA_DATA_ROOT": str(root),
        },
        capture_output=True,
        text=True,
        timeout=25,
    )
    assert result.returncode == 1 and not result.stdout
    disk = [
        json.loads(line) for line in (tmp_path / "owner-logs/events.jsonl").read_text().splitlines()
    ]
    failed = [r for r in disk if r.get("reason") == "server_bind_failed"]
    assert len(failed) == 1 and failed[0]["level"] == "ERROR"
    assert failed[0]["stage"] == "startup"
    events = [r["event"] for r in disk]
    assert events.index("server_failed") < events.index("app_stopped")
    assert "app_started" not in events and "server_started" not in events
    assert "server_bind_failed" in result.stderr and "Traceback" not in result.stderr
    with owner(root):
        pass  # Actual child cleanup released the existing owner.


def test_actual_normal_server_shutdown_has_no_false_failure(tmp_path):
    root = tmp_path / "owner"
    result = subprocess.run(
        [sys.executable, "-B", "-c", CHILD],
        env={
            **os.environ,
            "PYTHONPATH": str(Path("backend").resolve()),
            "LIQVA_DATA_ROOT": str(root),
            "OBS_PROBE_NORMAL": "1",
        },
        capture_output=True,
        text=True,
        timeout=25,
    )
    assert result.returncode == 0, result.stderr
    records = [
        json.loads(line) for line in (tmp_path / "owner-logs/events.jsonl").read_text().splitlines()
    ]
    assert [r["event"] for r in records] == ["app_lifespan_ready", "app_stopped"]
    assert "failed" not in result.stderr and not result.stdout
    with owner(root):
        pass


@pytest.mark.parametrize("outcome", [None, 0, 1, SECRET, "interrupt"])
def test_server_boundary_preserves_exit_classification(tmp_path, monkeypatch, capsys, outcome):
    obs.setup()

    def run(*args, **kwargs):
        if outcome == "interrupt":
            raise KeyboardInterrupt(SECRET)
        if outcome is not None:
            raise SystemExit(outcome)

    monkeypatch.setattr(launcher.uvicorn, "run", run)
    logger = logging.getLogger("uvicorn.error")
    before = (logger.disabled, logger.propagate, logger.level, logger.handlers[:])
    with obs.owned_file(tmp_path / "owner"):
        if outcome == "interrupt":
            with pytest.raises(KeyboardInterrupt):
                launcher.run_server(object())
        elif outcome is not None:
            with pytest.raises(SystemExit) as caught:
                launcher.run_server(object())
            assert caught.value.code == (1 if outcome == SECRET else outcome)
        else:
            launcher.run_server(object())
    assert (logger.disabled, logger.propagate, logger.level, logger.handlers) == before
    wire = (tmp_path / "owner-logs/events.jsonl").read_text() + capsys.readouterr().err
    assert SECRET not in wire
    assert ("server_failed" in wire) == (outcome in (1, SECRET))
    assert ("server_interrupted" in wire) == (outcome == "interrupt")


@pytest.mark.parametrize("bind", [False, True])
def test_framework_error_payload_never_formatted(tmp_path, monkeypatch, capsys, bind):
    obs.setup()

    def run(*args, **kwargs):
        if bind:
            logging.getLogger("uvicorn.error").error(OSError(98, SECRET), extra={"cookie": SECRET})
        else:
            logging.getLogger("uvicorn.error").error("%s", SECRET, extra={"cookie": SECRET})
        raise SystemExit(1)

    monkeypatch.setattr(launcher.uvicorn, "run", run)
    with obs.owned_file(tmp_path / "owner"):
        with pytest.raises(SystemExit) as caught:
            launcher.run_server(object())
    assert caught.value.code == 1
    wire = (tmp_path / "owner-logs/events.jsonl").read_text() + capsys.readouterr().err
    assert ("server_bind_failed" if bind else "server_error") in wire and SECRET not in wire


def test_help_exit_does_not_start_server(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["liqva", "--help"])
    with pytest.raises(SystemExit) as caught:
        launcher.main()
    assert caught.value.code == 0
    assert "server_failed" not in capsys.readouterr().err
