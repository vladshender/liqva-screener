"""CI harness receipt and timeout regressions without long-running commands."""

import json
from pathlib import Path
import subprocess
import sys
from unittest.mock import Mock

import pytest

from scripts import check


@pytest.fixture(autouse=True)
def stable_platform(monkeypatch):
    # platform.platform() may itself invoke subprocess on Windows.
    monkeypatch.setattr(check.platform, "platform", lambda: "fixture-platform")


def read_receipt(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def test_success_receipt_and_nonzero_keeps_following_checks(tmp_path, monkeypatch, capsys):
    commands = [(["first"], check.ROOT), (["second"], check.ROOT), (["third"], check.ROOT)]
    runner = Mock(
        side_effect=[
            subprocess.CompletedProcess(commands[0][0], 0, "ok", ""),
            subprocess.CompletedProcess(commands[1][0], 7, "failure", "reason"),
            subprocess.CompletedProcess(commands[2][0], 0, "after", ""),
        ]
    )
    monkeypatch.setattr(check.subprocess, "run", runner)
    out = tmp_path / "receipt.json"
    assert not check.run_checks(commands, out)
    receipt = read_receipt(out)
    assert receipt["pass"] is False
    assert [r["exit_code"] for r in receipt["results"]] == [0, 7, 0]
    assert receipt["results"][1]["stdout"] == "failure"
    assert receipt["results"][1]["stderr"] == "reason"
    assert all(not r["timed_out"] and r["timeout_seconds"] == 180 for r in receipt["results"])
    assert all(r["elapsed_seconds"] >= 0 for r in receipt["results"])
    assert runner.call_count == 3
    assert "Running ['first'] (timeout=180s)" in capsys.readouterr().out


def test_all_success_passes_and_keeps_legacy_keys(tmp_path, monkeypatch):
    commands = [(["first"], check.ROOT)]
    monkeypatch.setattr(
        check.subprocess,
        "run",
        Mock(return_value=subprocess.CompletedProcess(commands[0][0], 0, "ok", "")),
    )
    out = tmp_path / "nested" / "receipt.json"
    assert check.run_checks(commands, out)
    receipt = read_receipt(out)
    assert receipt["pass"] is True
    assert {"python", "platform", "bits", "results", "pass"} <= receipt.keys()
    assert {"command", "cwd", "exit_code", "stdout", "stderr"} <= receipt["results"][0].keys()
    assert receipt["results"][0]["cwd"] == "."


@pytest.mark.parametrize(
    "stdout,stderr", [(b"partial \xff", b"error"), ("partial", "error"), (None, None)]
)
def test_timeout_retains_partial_receipt_and_stops(tmp_path, monkeypatch, stdout, stderr):
    commands = [(["first"], check.ROOT), (["slow"], check.ROOT), (["never"], check.ROOT)]
    runner = Mock(
        side_effect=[
            subprocess.CompletedProcess(commands[0][0], 0, "before", ""),
            subprocess.TimeoutExpired(commands[1][0], 180, output=stdout, stderr=stderr),
        ]
    )
    monkeypatch.setattr(check.subprocess, "run", runner)
    out = tmp_path / "timeout.json"
    assert not check.run_checks(commands, out)
    receipt = read_receipt(out)
    assert receipt["pass"] is False
    assert len(receipt["results"]) == 2 and runner.call_count == 2
    assert receipt["results"][0]["stdout"] == "before"
    timed = receipt["results"][1]
    assert timed["command"] == ["slow"] and timed["timed_out"] is True
    assert timed["exit_code"] != 0 and timed["timeout_seconds"] == 180
    assert timed["stdout"] == check.output_text(stdout)
    assert timed["stderr"] == check.output_text(stderr)
    assert timed["elapsed_seconds"] >= 0


def test_only_windows_pytest_gets_larger_budget():
    pytest_command = [sys.executable, "-m", "pytest", "-q"]
    other = [sys.executable, "-m", "mypy", "backend"]
    assert check.timeout_seconds(pytest_command, "win32") == 600
    assert check.timeout_seconds(pytest_command, "linux") == 180
    assert check.timeout_seconds(other, "win32") == 180
    assert check.timeout_seconds(other, "linux") == 180
    assert len(check.command_list(False)) == len(check.command_list(True)) + 1
