"""Deterministic tiny checks; capture actual commands and stdout in a review receipt."""

import json
import argparse
import platform
from pathlib import Path
import struct
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser()
parser.add_argument("--receipt", default="tmp/checks.json")
parser.add_argument("--portable", action="store_true", help="Skip platform launcher/browser smoke")
arguments = parser.parse_args()
commands = [
    ([sys.executable, "-m", "pip", "check"], ROOT),
    ([sys.executable, "-m", "ruff", "check", "backend", "scripts", "tests"], ROOT),
    ([sys.executable, "-m", "ruff", "format", "--check", "backend", "scripts", "tests"], ROOT),
    ([sys.executable, "-m", "mypy", "backend"], ROOT),
    ([sys.executable, "-m", "pytest", "-q"], ROOT),
    (["npm.cmd" if sys.platform == "win32" else "npm", "run", "build"], ROOT / "frontend"),
    (["npm.cmd" if sys.platform == "win32" else "npm", "test"], ROOT / "frontend"),
    ([sys.executable, "scripts/smoke.py", "--browser"], ROOT),
]
if arguments.portable:
    commands = commands[:-1]
results = []
for command, cwd in commands:
    result = subprocess.run(command, cwd=cwd, text=True, capture_output=True, timeout=180)
    print(f"{command}: {result.returncode}", flush=True)
    results.append(
        {
            "command": command,
            "cwd": str(cwd.relative_to(ROOT)),
            "exit_code": result.returncode,
            "stdout": result.stdout,
            "stderr": result.stderr,
        }
    )
receipt = {
    "python": sys.version,
    "platform": platform.platform(),
    "bits": struct.calcsize("P") * 8,
    "results": results,
    "pass": all(item["exit_code"] == 0 for item in results),
}
out = ROOT / arguments.receipt
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(receipt, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
sys.exit(0 if receipt["pass"] else 1)
