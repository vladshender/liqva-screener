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


def test_platform_pytest_budgets():
    pytest_command = [sys.executable, "-m", "pytest", "-q"]
    other = [sys.executable, "-m", "mypy", "backend"]
    assert check.timeout_seconds([*pytest_command, check.STREAM_TRANSPORT_TEST], "win32") == 300
    assert (
        check.timeout_seconds([*pytest_command, "--ignore", check.STREAM_TRANSPORT_TEST], "win32")
        == 870
    )
    assert check.timeout_seconds(pytest_command, "linux") == 180
    assert check.timeout_seconds(other, "win32") == 180
    assert check.timeout_seconds([*pytest_command, *check.WINDOWS_PR_TESTS], "win32") == 900
    assert check.timeout_seconds(other, "linux") == 180
    assert check.timeout_seconds([*pytest_command, check.STREAM_TRANSPORT_TEST], "linux") == 240
    assert (
        check.timeout_seconds([*pytest_command, "--ignore", check.STREAM_TRANSPORT_TEST], "linux")
        == 1200
    )


@pytest.mark.parametrize("platform", ["win32", "linux"])
def test_portable_pytest_partition_preserves_suite_and_other_checks(monkeypatch, platform):
    monkeypatch.setattr(check.sys, "platform", platform)
    full = check.command_list(False)
    portable = check.command_list(True)
    plain_pytest = ([sys.executable, "-m", "pytest", "-q"], check.ROOT)
    pytest = plain_pytest[0]
    if platform == "win32":
        pytest = [*pytest[:3], "-vv", "--durations=15", "-o", "faulthandler_timeout=45"]
    full_tests = (
        [plain_pytest]
        if platform == "linux"
        else [
            ([*pytest, check.STREAM_TRANSPORT_TEST], check.ROOT),
            ([*pytest, "--ignore", check.STREAM_TRANSPORT_TEST], check.ROOT),
        ]
    )
    main = pytest
    if platform == "linux":
        main = [*pytest[:3], "-vv", "--durations=15", "-o", "faulthandler_timeout=120"]
    portable_tests = [
        ([*pytest, check.STREAM_TRANSPORT_TEST], check.ROOT),
        ([*main, "--ignore", check.STREAM_TRANSPORT_TEST], check.ROOT),
    ]
    prefix = full[:4]
    build, frontend_tests, browser = full[-3:]
    assert [cmd[0][2] for cmd in prefix] == ["pip", "ruff", "ruff", "mypy"]
    assert build[0][1:] == ["run", "build"]
    assert frontend_tests[0][1:] == ["test"]
    assert browser[0][1:] == ["scripts/smoke.py", "--browser"]
    assert full == [*prefix, *full_tests, build, frontend_tests, browser]
    assert portable == [*prefix, *portable_tests, build, frontend_tests]
    limits = [check.timeout_seconds(command, platform) for command, _ in portable_tests]
    assert limits == ([300, 870] if platform == "win32" else [240, 1200])


def test_windows_pr_keeps_transport_build_and_browser_with_selected_integrations(monkeypatch):
    monkeypatch.setattr(check.sys, "platform", "win32")
    pip_check, transport, integrations, build, smoke = check.command_list(False, windows_pr=True)
    full = check.command_list(False)

    assert pip_check == full[0]
    assert transport == full[4]
    assert integrations == ([*transport[0][:-1], *check.WINDOWS_PR_TESTS], check.ROOT)
    assert check.STREAM_TRANSPORT_TEST not in check.WINDOWS_PR_TESTS
    assert build == full[-3]
    assert smoke == ([*full[-1][0], "--grep", "@smoke"], check.ROOT)


def test_windows_timeout_prints_bounded_diagnostics_and_retains_receipt(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(check.sys, "platform", "win32")
    progress = b"tests/test_example.py::test_stalled"
    noise = b"x" * 7000

    def stopped(command, *, cwd, stdout, stderr, timeout):
        assert timeout == 300
        stdout.write(noise + b"\n" + progress)
        stderr.write(noise + b"\nTimeout (0:00:45)!\n  current frame")
        raise subprocess.TimeoutExpired(command, timeout)

    monkeypatch.setattr(check.subprocess, "run", stopped)
    out = tmp_path / "receipt.json"
    command = check.command_list(False)[4][0]
    assert not check.run_checks([(command, check.ROOT)], out)
    item = read_receipt(out)["results"][0]
    assert item["timed_out"] and item["stdout"].encode() == noise + b"\n" + progress
    assert item["stderr"].encode().startswith(noise)
    console = capsys.readouterr().out
    assert "Last pytest progress: " + progress.decode() in console
    assert "current frame" in console and noise.decode() not in console


@pytest.mark.parametrize("stopped", [False, True])
def test_linux_failure_and_timeout_print_the_end_of_the_output(
    tmp_path, monkeypatch, capsys, stopped
):
    monkeypatch.setattr(check.sys, "platform", "linux")
    noise = b"x" * 7000
    progress = b"tests/test_example.py::test_last"

    def run(command, *, cwd, stdout, stderr, timeout):
        assert timeout == 1200
        stdout.write(noise + b"\n" + progress)
        stderr.write(noise + b"\nTimeout (0:02:00)!\n  current frame")
        if stopped:
            raise subprocess.TimeoutExpired(command, timeout)
        return subprocess.CompletedProcess(command, 1)

    monkeypatch.setattr(check.subprocess, "run", run)
    out = tmp_path / "receipt.json"
    command = check.command_list(True)[5][0]
    assert not check.run_checks([(command, check.ROOT)], out)
    item = read_receipt(out)["results"][0]
    assert item["timed_out"] is stopped and item["exit_code"] == 1
    assert item["stdout"].encode() == noise + b"\n" + progress
    console = capsys.readouterr().out
    assert "Last pytest progress: " + progress.decode() in console
    assert "Pytest stdout tail:" in console and "current frame" in console
    assert noise.decode() not in console
