"""Deterministic tiny checks; capture actual commands and stdout in a review receipt."""

import argparse
from collections.abc import Sequence
import json
import platform
from pathlib import Path
import re
import struct
import subprocess
import sys
from tempfile import TemporaryFile
import time

ROOT = Path(__file__).resolve().parents[1]
STREAM_TRANSPORT_TEST = "tests/integration/test_study_stream_transport.py"
# Full portable coverage runs on Ubuntu. Windows PRs also exercise the real OS
# boundaries even when those tests live alongside platform-neutral cases.
WINDOWS_PR_TESTS = (
    "tests/test_browser_sync_harness.py",
    "tests/test_check_harness.py",
    "tests/test_observability.py",
    "tests/test_server_logging.py",
    "tests/integration/test_api.py",
    "tests/integration/test_api_lifecycle.py",
    "tests/integration/test_api_v2.py",
    "tests/integration/test_crypto_ingest.py",
    "tests/integration/test_crypto_sigint.py",
    "tests/integration/test_dataset_pins.py",
    "tests/integration/test_foundation.py",
    "tests/integration/test_fx_store.py",
    "tests/integration/test_fx_ticks.py",
    "tests/integration/test_fx_ticks_sharing.py",
    "tests/integration/test_fx_study.py",
    "tests/integration/test_historical_sync.py::test_fair_order_survives_actual_new_processes",
    "tests/integration/test_historical_sync.py::test_actual_sync_process_crash_sigint_and_restart",
    "tests/integration/test_historical_sync.py::test_actual_app_owner_blocks_headless_and_two_headless",
    "tests/integration/test_historical_sync.py::test_app_borrows_actual_heavy_slot_and_waits_for_native_exit",
    "tests/integration/test_historical_sync.py::test_real_app_lifespan_runs_same_service",
    "tests/integration/test_historical_sync.py::test_disabled_and_cli_task_preview_spaces",
    "tests/integration/test_historical_sync.py::test_opt_in_task_apply_is_exact_and_mocked",
    "tests/integration/test_m1_remediation.py",
    "tests/integration/test_migration.py",
    "tests/integration/test_native_bars_api.py",
    "tests/integration/test_native_metadata.py",
    "tests/integration/test_native_quality.py::test_cli_stdout_and_cancelled_entry",
    "tests/integration/test_research_streamed_api.py",
    "tests/integration/test_scoped_backup.py",
    "tests/integration/test_storage.py",
    "tests/integration/test_streamed_study_history.py",
    "tests/integration/test_study_history.py",
    "tests/integration/test_study_jobs.py",
    "tests/integration/test_study_parent_death.py",
    "tests/integration/test_study_ui_intent.py",
    "tests/integration/test_sync_operations.py",
    "tests/unit/test_fx.py::test_hardlink_rejected",
    "tests/unit/test_study_artifact.py::test_physical_file_links_fail_closed",
    "tests/unit/test_study_artifact.py::test_physical_stage_symlink_rejected_on_read_and_create",
    "tests/unit/test_study_artifact.py::test_physical_junction_refused_on_read_and_create",
    "tests/unit/test_study_artifact.py::test_scale_b_ci01_portable_stat_still_rejects_reparse_points",
)
# CI runs the main test set in parts, one machine each. The heaviest files are dealt first so
# that the parts take about the same time. Weights are seconds of one local pass on Windows,
# rounded to 5. A file that is not here gets the light weight; it needs an entry only from
# about 20s. A file that no longer exists must leave the table.
FILE_WEIGHTS: dict[str, int] = {
    "tests/integration/test_calendar_setups.py": 110,
    "tests/integration/test_fx_store.py": 105,
    "tests/integration/test_topdown.py": 95,
    "tests/integration/test_declared_uses.py": 70,
    "tests/integration/test_hypothesis_report.py": 65,
    "tests/integration/test_research_streamed_api.py": 60,
    "tests/integration/test_hypothesis_timeframe_runs.py": 55,
    "tests/integration/test_long_life.py": 55,
    "tests/integration/test_scoped_backup.py": 55,
    "tests/integration/test_entry_conditions.py": 55,
    "tests/integration/test_trades.py": 55,
    "tests/integration/test_streamed_study_history.py": 50,
    "tests/integration/test_hypothesis_cases.py": 45,
    "tests/integration/test_hypothesis_years_saved.py": 45,
    "tests/integration/test_hypothesis_years.py": 40,
    "tests/integration/test_variant_runs.py": 40,
    "tests/integration/test_session_levels.py": 35,
    "tests/integration/test_session_runs.py": 35,
    "tests/integration/test_trade_runs.py": 35,
    "tests/integration/test_fx_study.py": 30,
    "tests/integration/test_hypothesis_final.py": 30,
    "tests/integration/test_study_history.py": 30,
    "tests/integration/test_study_jobs.py": 30,
    "tests/integration/test_sync_operations.py": 30,
    "tests/integration/test_crypto_ingest.py": 25,
    "tests/integration/test_dataset_pins.py": 25,
    "tests/integration/test_entry_conditions_saved.py": 25,
    "tests/unit/test_study_artifact.py": 25,
    "tests/unit/test_swing_sweep.py": 25,
    "tests/integration/test_fx_tick_minutes.py": 20,
    "tests/integration/test_historical_sync.py": 20,
    "tests/integration/test_topdown_saved.py": 20,
}
LIGHT_FILE_WEIGHT = 5
REST = "rest"
# With three parts on Ubuntu the slowest took 433s for PR #89, and PR #90 was stopped at 600s
# about 84% through. Four parts are lighter, and the limit leaves room for a slow machine.
PART_TIMEOUT = 900


def main_test_files() -> list[str]:
    """Every file pytest collects from tests/, except the transport test with its own budget."""
    found = {
        path.relative_to(ROOT).as_posix()
        for pattern in ("test_*.py", "*_test.py")
        for path in (ROOT / "tests").rglob(pattern)
    }
    return sorted(found - {STREAM_TRANSPORT_TEST})


def split_tests(tests: Sequence[str], count: int) -> list[list[str]]:
    """Deal whole files to `count` parts: the same parts on every machine, whatever the order."""
    files: dict[str, list[str]] = {}
    for test in sorted(tests):
        files.setdefault(test.partition("::")[0], []).append(test)
    parts: list[list[str]] = [[] for _ in range(count)]
    loads = [0] * count
    weights = {file: FILE_WEIGHTS.get(file, LIGHT_FILE_WEIGHT) for file in files}
    for file in sorted(files, key=lambda name: (-weights[name], name)):
        lightest = loads.index(min(loads))
        parts[lightest].append(file)
        loads[lightest] += weights[file]
    return [[test for file in sorted(part) for test in files[file]] for part in parts]


def part_tests(tests: Sequence[str], part: str) -> list[str]:
    """Tests of part "K/N"; a part that does not exist or has no files is an error."""
    match = re.fullmatch(r"([1-9][0-9]*)/([1-9][0-9]*)", part)
    if match is None or int(match[1]) > int(match[2]):
        raise ValueError(f"part must be {REST} or K/N with 1 <= K <= N, not {part!r}")
    selected = split_tests(tests, int(match[2]))[int(match[1]) - 1]
    if not selected:
        raise ValueError(f"part {part} has no test files")
    return selected


def command_list(
    portable: bool, *, windows_pr: bool = False, part: str | None = None
) -> list[tuple[list[str], Path]]:
    pytest = [sys.executable, "-m", "pytest", "-q"]
    if sys.platform == "win32":
        pytest = [*pytest[:3], "-vv", "--durations=15", "-o", "faulthandler_timeout=45"]
    main = pytest
    if portable and sys.platform == "linux":
        # Names of tests and stacks of slow ones tell where a stopped run was. 120s is longer
        # than any healthy test may take, also on a slow machine.
        main = [*pytest[:3], "-vv", "--durations=15", "-o", "faulthandler_timeout=120"]
    if part is not None and part != REST:
        tests = WINDOWS_PR_TESTS if windows_pr else main_test_files()
        return [([*main, *part_tests(tests, part)], ROOT)]
    # The real worker scale acceptance has its own measured budget and receipt.
    transport = ([*pytest, STREAM_TRANSPORT_TEST], ROOT)
    python_tests = [(pytest, ROOT)]
    if sys.platform == "win32" or (portable and sys.platform == "linux"):
        python_tests = [transport, ([*main, "--ignore", STREAM_TRANSPORT_TEST], ROOT)]
    if windows_pr:
        python_tests = [transport, ([*main, *WINDOWS_PR_TESTS], ROOT)]
    if part == REST:
        python_tests = [transport]
    npm = "npm.cmd" if sys.platform == "win32" else "npm"
    pip_check = ([sys.executable, "-m", "pip", "check"], ROOT)
    build = ([npm, "run", "build"], ROOT / "frontend")
    smoke = [sys.executable, "scripts/smoke.py", "--browser"]
    if windows_pr:
        return [
            pip_check,
            *python_tests,
            build,
            ([*smoke, "--grep", "@smoke"], ROOT),
        ]
    commands = [
        pip_check,
        ([sys.executable, "-m", "ruff", "check", "backend", "scripts", "tests"], ROOT),
        ([sys.executable, "-m", "ruff", "format", "--check", "backend", "scripts", "tests"], ROOT),
        ([sys.executable, "-m", "mypy", "backend"], ROOT),
        *python_tests,
        build,
        ([npm, "test"], ROOT / "frontend"),
        (smoke, ROOT),
    ]
    return commands[:-1] if portable else commands


def timeout_seconds(command: list[str], platform_name: str) -> int:
    if command[1:3] == ["-m", "pytest"]:
        if platform_name == "win32":
            if command[-len(WINDOWS_PR_TESTS) :] == list(WINDOWS_PR_TESTS):
                # 372s in CI on 19.12.2026, 573s on 23.12.2026 (PR E3-EDGE-01), 496s for PR #81:
                # machines differ by up to 1.7 times, so the limit leaves room for a slow one.
                return 900
            if command[-2:] == ["--ignore", STREAM_TRANSPORT_TEST]:
                return 870
            if command[-1:] == [STREAM_TRANSPORT_TEST]:
                # 135s for PR #80, 109s for PR #81; a slow machine may need 1.7 times more.
                return 300
        if platform_name == "linux":
            if command[-2:] == ["--ignore", STREAM_TRANSPORT_TEST]:
                # 407s for PR #80 (24.12.2026). PR #81 adds ~106s and was stopped at 720s on a
                # machine 1.6-1.7 times slower, where the set needs ~900s.
                return 1200
            if command[-1:] == [STREAM_TRANSPORT_TEST]:
                # 72s for PR #80, 116s for PR #81 on a slow machine.
                return 240
        if platform_name in ("win32", "linux") and command[-1].startswith("tests/"):
            return PART_TIMEOUT
    return 180


def output_text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else value


def run_pytest(command: list[str], cwd: Path, timeout: int) -> tuple[int, str, str, bool]:
    # Files retain partial output even if a surviving descendant inherited stdout/stderr.
    with TemporaryFile() as stdout, TemporaryFile() as stderr:
        try:
            code = subprocess.run(
                command, cwd=cwd, stdout=stdout, stderr=stderr, timeout=timeout
            ).returncode
            timed_out = False
        except subprocess.TimeoutExpired:
            code, timed_out = 1, True
        stdout.seek(0)
        stderr.seek(0)
        return code, output_text(stdout.read()), output_text(stderr.read()), timed_out


def run_checks(commands: list[tuple[list[str], Path]], out: Path) -> bool:
    results = []
    for command, cwd in commands:
        timeout = timeout_seconds(command, sys.platform)
        print(f"Running {command} (timeout={timeout}s)", flush=True)
        started = time.monotonic()
        diagnostic = command[1:3] == ["-m", "pytest"]
        if diagnostic:
            exit_code, stdout, stderr, timed_out = run_pytest(command, cwd, timeout)
        else:
            try:
                result = subprocess.run(
                    command, cwd=cwd, text=True, capture_output=True, timeout=timeout
                )
                exit_code, stdout, stderr, timed_out = (
                    result.returncode,
                    result.stdout,
                    result.stderr,
                    False,
                )
            except subprocess.TimeoutExpired as error:
                # subprocess.run kills and waits for its direct child before raising.
                exit_code, stdout, stderr, timed_out = (
                    1,
                    output_text(error.stdout),
                    output_text(error.stderr),
                    True,
                )
        elapsed = time.monotonic() - started
        print(
            f"{command}: {exit_code} in {elapsed:.2f}s" + (" (timeout)" if timed_out else ""),
            flush=True,
        )
        if diagnostic and not exit_code:
            # How many tests ran: the parts of one CI run must add up to the whole set.
            print("".join(stdout.splitlines()[-1:])[:500], flush=True)
        if diagnostic and exit_code:
            last_test = next(
                (
                    line
                    for line in reversed(stdout.splitlines())
                    if "::" in line and line.startswith("tests/")
                ),
                "(no test started)",
            )
            print(f"Last pytest progress: {last_test[:500]}", flush=True)
            print(f"Pytest stdout tail:\n{stdout[-4000:]}", flush=True)
            print(f"Pytest stderr tail:\n{stderr[-6000:]}", flush=True)
        results.append(
            {
                "command": command,
                "cwd": str(cwd.relative_to(ROOT)),
                "exit_code": exit_code,
                "stdout": stdout,
                "stderr": stderr,
                "timed_out": timed_out,
                "timeout_seconds": timeout,
                "elapsed_seconds": elapsed,
            }
        )
        if timed_out:
            break
    receipt = {
        "python": sys.version,
        "platform": platform.platform(),
        "bits": struct.calcsize("P") * 8,
        "results": results,
        "pass": all(item["exit_code"] == 0 for item in results),
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return receipt["pass"]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--receipt", default="tmp/checks.json")
    profiles = parser.add_mutually_exclusive_group()
    profiles.add_argument(
        "--portable", action="store_true", help="Skip platform launcher/browser smoke"
    )
    profiles.add_argument(
        "--windows-pr", action="store_true", help="Windows integration and browser PR checks"
    )
    parser.add_argument(
        "--part",
        metavar="K/N|rest",
        help="Run only part K of N of the main test set, or everything except that set",
    )
    arguments = parser.parse_args()
    if arguments.windows_pr and sys.platform != "win32":
        parser.error("--windows-pr requires Windows")
    try:
        commands = command_list(
            arguments.portable, windows_pr=arguments.windows_pr, part=arguments.part
        )
    except ValueError as error:
        parser.error(str(error))
    return 0 if run_checks(commands, ROOT / arguments.receipt) else 1


if __name__ == "__main__":
    sys.exit(main())
