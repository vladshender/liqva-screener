"""Execute the public offline example and inspect its hand-computable JSON boundary."""

import json
from pathlib import Path
import subprocess
import sys


def test_offline_example_exact_reproducible_synthetic_result():
    root = Path(__file__).resolve().parents[2]
    command = [sys.executable, "-B", "scripts/event_study_example.py"]
    first = subprocess.run(command, cwd=root, capture_output=True, check=True, timeout=15)
    second = subprocess.run(command, cwd=root, capture_output=True, check=True, timeout=15)
    assert first.stdout == second.stdout
    assert first.stderr == b""
    payload = json.loads(first.stdout)
    assert payload["synthetic"] is True
    assert payload["availability"] == "latest-final-not-point-in-time"
    assert len(payload["outcomes"]) == 8
    events = [o for o in payload["outcomes"] if o["cohort"] == "event"]
    assert [o["return_ratio"] for o in events] == [
        "0.100000000000",
        "0.000000000000",
        "-0.100000000000",
        "-0.100000000000",
    ]
    assert events[0]["start"]["price"] == "100"
    assert events[0]["event_time_us"] == "1735689660000000"
    assert events[0]["available_at_us"] == "1735689780000007"
    assert [r["coverage"] for r in events[0]["input_refs"]] == ["complete"] * 3
    censored = [o for o in payload["outcomes"] if o["reason"]]
    assert len(censored) == 1 and censored[0]["reason"] == "missing_end"
    assert censored[0]["return_ratio"] is None
    assert sum(s["anchors"] for s in payload["summaries"]) == 8
    assert sum(s["eligible"] for s in payload["summaries"]) == 7
    assert sum(s["censored"] for s in payload["summaries"]) == 1
