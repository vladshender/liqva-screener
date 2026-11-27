"""Controlled synthetic PR03 measurements, exclusively in a fresh operator-specified root."""

import argparse
import ctypes
from datetime import date
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
from threading import Event, Thread
import time
import zipfile

import duckdb

from liqva.crypto_ingest import ArchiveSource, day_us, ingest, verify
from liqva.domain.v2 import MarketType
from liqva.storage import Limits, file_hash


def rss() -> int:
    if sys.platform == "win32":
        from ctypes import wintypes

        class Counters(ctypes.Structure):
            _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
                (name, ctypes.c_size_t)
                for name in (
                    "peak_working",
                    "working",
                    "peak_paged",
                    "paged",
                    "peak_nonpaged",
                    "nonpaged",
                    "pagefile",
                    "peak_pagefile",
                )
            ]

        data = Counters()
        data.cb = ctypes.sizeof(data)
        get_process = ctypes.windll.kernel32.GetCurrentProcess
        get_process.restype = wintypes.HANDLE
        function = ctypes.windll.psapi.GetProcessMemoryInfo
        function.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.DWORD]
        if not function(get_process(), ctypes.byref(data), data.cb):
            raise OSError("RSS measurement failed")
        return int(data.working)
    with Path("/proc/self/status").open() as handle:
        for line in handle:
            if line.startswith("VmRSS:"):
                return int(line.split()[1]) * 1024
    raise RuntimeError("RSS measurement unavailable")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--rows", type=int, choices=(2000, 8000), required=True)
    args = parser.parse_args()
    root = args.root.resolve()
    root.mkdir(parents=True, exist_ok=False)
    inbox = root / "inbox"
    inbox.mkdir()
    path = inbox / "synthetic.zip"
    with zipfile.ZipFile(path, "w") as archive, archive.open("trades.csv", "w") as out:
        for i in range(args.rows):
            day = date(2025, 1, 1 if i % 2 == 0 else 2)
            timestamp = day_us(day) + (i % 1000) * 1000
            out.write(
                f"{i},123.00000001,0.12345678,{i * 3},{i * 3 + 2},{timestamp},false,True\n".encode()
            )
    source_hash = file_hash(path)
    source = ArchiveSource(
        inbox, path.name, source_hash, "ETHUSDT", MarketType.SPOT, "2025-01", "no-header"
    )
    output = root / "v2"
    stop = Event()
    measurements = {
        "rss_sampled_high_water_bytes": rss(),
        "stage_sampled_high_water_bytes": 0,
        "root_sampled_high_water_bytes": 0,
        "samples": 0,
    }

    def sample() -> None:
        while not stop.is_set():
            measurements["rss_sampled_high_water_bytes"] = max(
                measurements["rss_sampled_high_water_bytes"], rss()
            )
            stage_size = total_size = 0
            for p in output.rglob("*"):
                try:
                    if p.is_file():
                        size = p.stat().st_size
                        total_size += size
                        if any(part.startswith("stage-") for part in p.relative_to(output).parts):
                            stage_size += size
                except FileNotFoundError:
                    pass
            measurements["stage_sampled_high_water_bytes"] = max(
                measurements["stage_sampled_high_water_bytes"], stage_size
            )
            measurements["root_sampled_high_water_bytes"] = max(
                measurements["root_sampled_high_water_bytes"], total_size
            )
            measurements["samples"] += 1
            stop.wait(0.02)

    thread = Thread(target=sample)
    thread.start()
    started = time.perf_counter()
    try:
        result = ingest(source, output, limits=Limits(batch_rows=1000))
        elapsed = time.perf_counter() - started
    finally:
        stop.set()
        thread.join(timeout=5)
    if thread.is_alive():
        raise RuntimeError("sampler did not exit")
    manifest = verify(output, source.series.id, result["revision_id"])
    assert sum(int(p["rows"]) for p in manifest["partitions"].values()) == args.rows
    repeat_start = time.perf_counter()
    repeat = ingest(source, output, limits=Limits(batch_rows=1000))
    assert repeat["noop"]
    assert file_hash(path) == source_hash
    project = Path(__file__).resolve().parents[1]
    report = {
        "rows": args.rows,
        "elapsed_s": elapsed,
        "rows_per_s": args.rows / elapsed,
        "repeat_noop_s": time.perf_counter() - repeat_start,
        **measurements,
        "method": "fresh process; 20ms sampler during ingest only; sampled values are not guaranteed peaks",
        "cache": "OS cache uncontrolled; first product import into a fresh v2 root, not cold-cache proof",
        "limits": {
            "memory": "768MiB",
            "spill_bytes": 4 * 1024**3,
            "cap_bytes": 20 * 1024**3,
            "free_floor": 2 * 1024**3,
            "batch_rows": 1000,
        },
        "source": {"sha256": source_hash, "bytes": path.stat().st_size, "kind": "synthetic-only"},
        "runtime": {
            "python": sys.version,
            "duckdb": duckdb.__version__,
            "platform": platform.platform(),
        },
        "head": subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=project, text=True
        ).strip(),
        "code_sha256": {
            p: hashlib.sha256((project / p).read_bytes()).hexdigest()
            for p in (
                "backend/liqva/crypto_ingest.py",
                "scripts/qualify_crypto_ingest.py",
                "tests/integration/test_crypto_ingest.py",
            )
        },
        "result": result,
        "partition_rows": {d: p["rows"] for d, p in manifest["partitions"].items()},
        "limitations": "No full-history, real-source, planner, scheduler, engine or capacity qualification",
    }
    (root / "measurements.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    # Same explicit backend path as repository offline scripts, no dependency installation.
    main()
