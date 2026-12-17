"""Deterministic tiny checks; capture actual commands and stdout in a review receipt."""

import argparse
import json
import platform
from pathlib import Path
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
STREAM_TRANSPORT_TEST = "tests/integration/test_study_stream_transport.py"


def command_list(portable: bool) -> list[tuple[list[str], Path]]:
    pytest = [sys.executable, "-m", "pytest", "-q"]
    python_tests = [(pytest, ROOT)]
    if portable and sys.platform == "linux":
        # The real worker scale acceptance has its own measured budget and receipt.
        python_tests = [
            ([*pytest, STREAM_TRANSPORT_TEST], ROOT),
            ([*pytest, "--ignore", STREAM_TRANSPORT_TEST], ROOT),
        ]
    commands = [
        ([sys.executable, "-m", "pip", "check"], ROOT),
        ([sys.executable, "-m", "ruff", "check", "backend", "scripts", "tests"], ROOT),
        ([sys.executable, "-m", "ruff", "format", "--check", "backend", "scripts", "tests"], ROOT),
        ([sys.executable, "-m", "mypy", "backend"], ROOT),
        *python_tests,
        (["npm.cmd" if sys.platform == "win32" else "npm", "run", "build"], ROOT / "frontend"),
        (["npm.cmd" if sys.platform == "win32" else "npm", "test"], ROOT / "frontend"),
        ([sys.executable, "scripts/smoke.py", "--browser"], ROOT),
    ]
    return commands[:-1] if portable else commands


def timeout_seconds(command: list[str], platform_name: str) -> int:
    if command[1:3] == ["-m", "pytest"]:
        if platform_name == "win32":
            return 600
        if platform_name == "linux":
            if command[3:] == ["-q", STREAM_TRANSPORT_TEST]:
                # 02B2 adds the real worker, paged reopen and mixed Backup A restore.
                return 150
            if command[3:] == ["-q", "--ignore", STREAM_TRANSPORT_TEST]:
                # CI01 measured 218s for this partition after isolating transport.
                return 240
    return 180


def output_text(value: str | bytes | None) -> str:
    if value is None:
        return ""
    return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else value


def run_checks(commands: list[tuple[list[str], Path]], out: Path) -> bool:
    results = []
    for command, cwd in commands:
        timeout = timeout_seconds(command, sys.platform)
        print(f"Running {command} (timeout={timeout}s)", flush=True)
        started = time.monotonic()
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
        print(f"{command}: {exit_code}" + (" (timeout)" if timed_out else ""), flush=True)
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
    parser.add_argument(
        "--portable", action="store_true", help="Skip platform launcher/browser smoke"
    )
    arguments = parser.parse_args()
    return 0 if run_checks(command_list(arguments.portable), ROOT / arguments.receipt) else 1


if __name__ == "__main__":
    sys.exit(main())
