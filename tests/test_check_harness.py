"""CI harness receipt and timeout regressions without long-running commands."""

from fnmatch import fnmatch
import json
import os
from pathlib import Path
import random
import re
import subprocess
import sys
from unittest.mock import Mock

import pytest

from scripts import check

WORKFLOW = (check.ROOT / ".github/workflows/checks.yml").read_text(encoding="utf-8")
# The two lists of parts in the workflow: the manual full Windows run and a pull request.
MANUAL, PULL_REQUEST = (
    json.loads(block) for block in re.findall(r"'(\[\s*\{.*?\])'", WORKFLOW, re.DOTALL)
)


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


def files_pytest_collects() -> list[str]:
    # Independent of check.py: pytest's default file names under its testpaths.
    config = (check.ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'testpaths = ["tests"]' in config and "python_files" not in config
    return [
        (Path(folder) / name).relative_to(check.ROOT).as_posix()
        for folder, _, names in os.walk(check.ROOT / "tests")
        for name in names
        if fnmatch(name, "test_*.py") or fnmatch(name, "*_test.py")
    ]


@pytest.mark.parametrize(
    "jobs,machine,platform,portable,windows_pr",
    [
        (MANUAL, "windows-latest", "win32", False, False),
        (PULL_REQUEST, "windows-latest", "win32", False, True),
        (PULL_REQUEST, "ubuntu-latest", "linux", True, False),
    ],
)
def test_workflow_parts_run_every_check_exactly_once(
    monkeypatch, jobs, machine, platform, portable, windows_pr
):
    monkeypatch.setattr(check.sys, "platform", platform)
    parts = [job["part"] for job in jobs if job["os"] == machine]
    count = len(parts) - 1
    assert count > 1
    assert sorted(parts) == sorted([*(f"{k}/{count}" for k in range(1, count + 1)), "rest"])

    expected = check.WINDOWS_PR_TESTS if windows_pr else files_pytest_collects()
    expected = sorted(set(expected) - {check.STREAM_TRANSPORT_TEST})
    selection = (
        [*check.WINDOWS_PR_TESTS] if windows_pr else ["--ignore", check.STREAM_TRANSPORT_TEST]
    )
    whole = check.command_list(portable, windows_pr=windows_pr)
    [main] = [command for command, _ in whole if command[-len(selection) :] == selection]
    options = main[: -len(selection)]
    assert "--durations=15" in options and "faulthandler_timeout=" in options[-1]

    rest = check.command_list(portable, windows_pr=windows_pr, part="rest")
    assert rest == [item for item in whole if item[0] != main]
    assert [command[-1] for command, _ in rest].count(check.STREAM_TRANSPORT_TEST) == 1

    ran, files = [], []
    for k in range(1, count + 1):
        [(command, cwd)] = check.command_list(portable, windows_pr=windows_pr, part=f"{k}/{count}")
        assert cwd == check.ROOT and command[: len(options)] == options
        assert check.timeout_seconds(command, platform) == 600
        tests = command[len(options) :]
        ran += tests
        files += {test.partition("::")[0] for test in tests}
    # Lists, not sets: a test that runs twice is as wrong as one that never runs.
    assert sorted(ran) == expected
    assert len(files) == len(set(files))


def test_every_machine_deals_the_same_files_and_a_new_one_needs_no_weight():
    new = "tests/unit/test_brand_new.py"
    files = [*check.main_test_files(), new]
    assert new not in check.FILE_WEIGHTS
    parts = check.split_tests(files, 3)
    assert [new in part for part in parts].count(True) == 1
    for seed in range(5):
        shuffled = random.Random(seed).sample(files, len(files))
        assert check.split_tests(shuffled, 3) == parts
    heaviest = sorted(check.FILE_WEIGHTS, key=lambda file: -check.FILE_WEIGHTS[file])[:3]
    assert all(len(set(part) & set(heaviest)) == 1 for part in parts)


def test_files_come_from_the_disk(tmp_path, monkeypatch):
    names = ["test_a.py", "unit/deep/test_b.py", "unit/c_test.py", "unit/reference.py"]
    for name in [*names, "integration/test_study_stream_transport.py"]:
        path = tmp_path / "tests" / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch()
    monkeypatch.setattr(check, "ROOT", tmp_path)
    assert check.main_test_files() == [f"tests/{name}" for name in sorted(names[:3])]


def test_weights_name_existing_files():
    assert [file for file in check.FILE_WEIGHTS if not (check.ROOT / file).is_file()] == []
    assert min(check.FILE_WEIGHTS.values()) > check.LIGHT_FILE_WEIGHT


@pytest.mark.parametrize(
    "part", ["0/3", "4/3", "1/0", "3", "1/3/3", "01/3", "a/b", "-1/3", "", "all", "999/999"]
)
def test_part_that_does_not_exist_is_an_error(monkeypatch, capsys, part):
    runner = Mock()
    monkeypatch.setattr(check, "run_checks", runner)
    monkeypatch.setattr(check.sys, "argv", ["check.py", "--portable", "--part", part])
    with pytest.raises(SystemExit) as stopped:
        check.main()
    assert stopped.value.code == 2 and not runner.called
    assert "part" in capsys.readouterr().err


def test_part_without_tests_fails_and_a_good_one_prints_its_count(tmp_path, monkeypatch, capsys):
    (tmp_path / "test_empty.py").write_text("", encoding="utf-8")
    (tmp_path / "test_one.py").write_text("def test_one():\n    pass\n", encoding="utf-8")
    monkeypatch.setattr(check, "ROOT", tmp_path)
    out = tmp_path / "receipt.json"

    def run(name):
        command = [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", name]
        return check.run_checks([(command, tmp_path)], out)

    assert not run("test_empty.py")
    assert read_receipt(out)["results"][0]["exit_code"] == 5
    capsys.readouterr()
    assert run("test_one.py")
    assert "\n1 passed in " in capsys.readouterr().out


def test_workflow_passes_the_part_and_ends_with_one_strict_result():
    calls = [line for line in WORKFLOW.splitlines() if "scripts/check.py" in line and "$PY" in line]
    assert len(calls) == 3 and all(line.endswith(' --part "$PART"') for line in calls)
    assert "PART: ${{ matrix.part }}" in WORKFLOW and "fail-fast: false" in WORKFLOW
    for jobs in (MANUAL, PULL_REQUEST):
        for job in jobs:
            kind = "rest" if job["part"] == "rest" else "tests-" + job["part"].replace("/", "-of-")
            assert job["artifact"] == kind
        assert len({(job["os"], job["artifact"]) for job in jobs}) == len(jobs)
    result = WORKFLOW[WORKFLOW.index("\n  checks:\n") :]
    assert "if: always()" in result and "needs: parts" in result
    assert "PARTS: ${{ needs.parts.result }}" in result
    assert 'test "$PARTS" = "success"' in result
