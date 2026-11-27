"""Read-only project/input audit; writes only its own evidence directory."""
from __future__ import annotations

import csv
import hashlib
import json
import math
import re
import statistics
import subprocess
from collections import Counter
from datetime import date, timedelta, datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
INPUT = HERE.parent
APP = INPUT.parent.parent / "app"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git(*args: str) -> str:
    return subprocess.check_output(["git", "-C", str(APP), *args], text=True, encoding="utf-8").strip()


def main() -> None:
    files = sorted(p for p in INPUT.iterdir() if p.is_file())
    inputs = {p.name: {"bytes": p.stat().st_size, "sha256": sha(p)} for p in files}
    objects = list(csv.DictReader((INPUT / "objects.csv").open(encoding="utf-8-sig", newline="")))
    by_key = {r["key"]: r for r in objects}
    assert len(objects) == len(by_key), "duplicate inventory keys"
    feeds = []
    exceptions = []
    for market in ("spot", "um"):
        for symbol in ("BTCUSDT", "ETHUSDT", "SOLUSDT"):
            group = [r for r in objects if r["market"] == market and r["symbol"] == symbol]
            monthly, daily = {}, {}
            for row in group:
                name = row["key"].rsplit("/", 1)[-1]
                if not name.endswith(".zip"):
                    continue
                match = re.fullmatch(rf"{symbol}-aggTrades-(\d{{4}}-\d{{2}})(-\d{{2}})?\.zip", name)
                if not match or (row["cadence"] == "monthly") != (match[2] is None):
                    exceptions.append({"key": row["key"], "bytes": int(row["bytes"])})
                    continue
                (daily if match[2] else monthly)[match[1] + (match[2] or "")] = row
            chosen = list(monthly.values()) + [v for d, v in daily.items() if d[:7] not in monthly]
            days = sorted(daily)
            missing = []
            cursor = date.fromisoformat(days[0])
            while cursor <= date.fromisoformat(days[-1]):
                if cursor.isoformat() not in daily:
                    missing.append(cursor.isoformat())
                cursor += timedelta(days=1)
            feeds.append({"market": market, "symbol": symbol, "first_daily": days[0], "last_daily": days[-1],
                          "monthly": len(monthly), "daily": len(daily), "selected": len(chosen),
                          "zip_bytes": sum(int(r["bytes"]) for r in chosen), "missing_daily_names": missing,
                          "selected_missing_checksum_name": [r["key"] for r in chosen if r["key"] + ".CHECKSUM" not in by_key]})
    benchmark = json.loads((INPUT / "benchmark.json").read_text(encoding="utf-8-sig"))
    rows = benchmark["results"]
    csv_rows = list(csv.DictReader((INPUT / "benchmark.csv").open(encoding="utf-8-sig", newline="")))
    assert len(csv_rows) == len(rows) == 30
    mismatches = []
    for number, (a, b) in enumerate(zip(rows, csv_rows)):
        assert a["key"] in by_key and int(by_key[a["key"]]["bytes"]) == a["zip_bytes"]
        for key, value in b.items():
            expected = a.get(key)
            if isinstance(expected, bool):
                ok = value == str(expected)
            elif isinstance(expected, float):
                ok = math.isclose(float(value), expected, rel_tol=1e-12, abs_tol=1e-12)
            else:
                ok = value == str(expected)
            if not ok:
                mismatches.append([number, key, value, expected])
    assert not mismatches, mismatches
    metrics = ("rows", "zip_bytes", "csv_bytes", "snappy_bytes", "zstd_bytes", "minute_bytes", "cluster_bytes", "cluster_rows")
    totals = {key: sum(r[key] for r in rows) for key in metrics}
    projected = []
    for feed in feeds:
        sample = [r for r in rows if (r["market"], r["symbol"]) == (feed["market"], feed["symbol"])]
        zips = sum(r["zip_bytes"] for r in sample)
        projected.append({"market": feed["market"], "symbol": feed["symbol"], "samples": len(sample),
                          "zstd_est_bytes": feed["zip_bytes"] * sum(r["zstd_bytes"] for r in sample) / zips,
                          "cluster_est_bytes": feed["zip_bytes"] * sum(r["cluster_bytes"] for r in sample) / zips,
                          "minute_est_bytes": feed["daily"] * statistics.mean(r["minute_bytes"] for r in sample),
                          "zstd_min_est_bytes": feed["zip_bytes"] * min(r["zstd_bytes"] / r["zip_bytes"] for r in sample),
                          "zstd_max_est_bytes": feed["zip_bytes"] * max(r["zstd_bytes"] / r["zip_bytes"] for r in sample)})
    tracked = git("ls-files").splitlines()
    protected = [p for p in tracked if p.startswith(("backend/", "frontend/", "tests/", "scripts/", ".github/")) or p in ("pyproject.toml", "requirements.in", "requirements.lock", ".gitignore")]
    document_paths = [p for p in tracked if p.startswith("documents/")]
    result = {
        "observed_utc": datetime.now(timezone.utc).isoformat(), "branch": git("branch", "--show-current"),
        "head": git("rev-parse", "HEAD"), "working_tree": git("status", "--porcelain"),
        "inputs": inputs, "inventory": {"unique_objects": len(objects), "feeds": feeds, "exceptions": exceptions,
            "selected_zip_bytes": sum(f["zip_bytes"] for f in feeds), "selected_zips": sum(f["selected"] for f in feeds),
            "scope": "Metadata filenames/sizes only; checksums and data coverage not independently downloaded"},
        "benchmark": {"csv_json_parity": True, "status_counts": dict(Counter(r["status"] for r in rows)),
            "totals": totals, "timestamp_units": dict(Counter(r["source_timestamp_unit"] for r in rows)),
            "headers_by_market": {m: dict(Counter(str(r["csv_header"]) for r in rows if r["market"] == m)) for m in ("spot", "um")},
            "all_codec_verifications_reported": all(r["snappy_verified"] and r["zstd_verified"] for r in rows),
            "peak_rss_sampled_bytes": max(r["peak_rss_sampled_bytes"] for r in rows),
            "peak_workdir_sampled_bytes": max(r["peak_workdir_sampled_bytes"] for r in rows),
            "zstd_write_s": sum(r["zstd_write_s"] for r in rows),
            "snappy_write_s": sum(r["snappy_write_s"] for r in rows),
            "zstd_1m_median_ms": statistics.median(r["zstd_query_1m_s"] for r in rows)*1000,
            "zstd_1m_max_ms": max(r["zstd_query_1m_s"] for r in rows)*1000,
            "projections": projected,
            "scope": "Recomputed from supplied receipts; sample ZIPs, benchmark script and manifest absent; no raw revalidation"},
        "documents": [{"path": p, "bytes": (APP/p).stat().st_size, "sha256": sha(APP/p)} for p in document_paths],
        "protected_files": {p: sha(APP/p) for p in protected},
    }
    target = HERE / "baseline-and-input-verification.json"
    if target.exists():
        raise RuntimeError("Existing baseline evidence must not be overwritten")
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(json.dumps({"baseline": result["head"], "documents": len(document_paths), "protected_files": len(protected),
                      "inventory": result["inventory"], "benchmark_totals": totals,
                      "raw_zstd_est_GB": sum(p["zstd_est_bytes"] for p in projected)/1e9,
                      "input_hashes": {k:v["sha256"] for k,v in inputs.items()}}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
