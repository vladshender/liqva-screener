"""Explicit operator provisioning for tiny synthetic inputs; no research scan/import."""

from datetime import datetime, timedelta
import hashlib
import json
from pathlib import Path
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def provision(target: Path) -> None:
    target.mkdir(parents=True, exist_ok=True)
    quality = json.loads((ROOT / "tests/golden/v1/expected_quality.json").read_text())
    entries = []
    for name, market, feed in [
        ("source_spot_raw", "spot", "raw"),
        ("source_perp_raw", "usd_m_perpetual", "raw"),
        ("source_perp_agg", "usd_m_perpetual", "agg"),
    ]:
        path = target / f"{name}.zip"
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
            info = zipfile.ZipInfo(f"{name}.csv", date_time=(2026, 11, 17, 0, 0, 0))
            archive.writestr(info, (ROOT / f"tests/golden/v1/{name}.csv").read_bytes())
        qualification = {
            "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "schema_id": f"{market}-{feed}-v1",
            "mode": "historical_research",
            "market": market,
            "feed": feed,
            "date": "2026-11-17",
            "complete_spans": quality["complete_spans"],
            "excluded_spans": [],
            "validation_method": "hand-reviewed-synthetic-v1",
            "evidence_ref": "tests/golden/v1/manifest.json",
        }
        (target / f"{name}.json").write_text(json.dumps(qualification, indent=2), encoding="utf-8")
        entries.append(
            {
                "file": path.name,
                "market": market,
                "feed": feed,
                "profile": "synthetic_fixture",
                "date": "2026-11-17",
                "qualification": f"{name}.json",
            }
        )
    (target / "sources.json").write_text(json.dumps(entries, indent=2), encoding="utf-8")


def provision_chart(target: Path) -> None:
    """1440-row/market synthetic UI stress inputs; never market-network data."""
    entries = json.loads((target / "sources.json").read_text())
    start, minute, day = 1794960000000000, 60000000, 86400000000
    for market in ("spot", "usd_m_perpetual"):
        name = "chart_spot_raw" if market == "spot" else "chart_perp_raw"
        rows = []
        for i in range(1440):
            timestamp = start + i * minute + 123000
            if market != "spot":
                timestamp //= 1000
            price = f"{50000 + i % 20}.{i % 100:02d}000000"
            qty = "0.00100000"
            # quoteQty is provenance only; valid positive value deliberately differs from p*q.
            row = f"{100000 + i},{price},{qty},1,{timestamp},{str(i % 3 == 0).lower()}"
            rows.append(row + (",true" if market == "spot" else ""))
        path = target / f"{name}.zip"
        with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_STORED) as archive:
            info = zipfile.ZipInfo(name + ".csv", date_time=(2026, 11, 18, 0, 0, 0))
            archive.writestr(info, "\n".join(rows) + "\n")
        qualification = {
            "source_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "schema_id": f"{market}-raw-v1",
            "mode": "historical_research",
            "market": market,
            "feed": "raw",
            "date": "2026-11-18",
            "complete_spans": [[str(start), str(start + day)]],
            "excluded_spans": [],
            "validation_method": "synthetic-chart-v1",
            "evidence_ref": "scripts/provision_fixture.py",
        }
        if market != "spot":
            qualification["complete_spans"] = [
                [str(start), str(start + 720 * minute)],
                [str(start + 721 * minute), str(start + day)],
            ]
            qualification["excluded_spans"] = [
                [str(start + 1100 * minute), str(start + 1101 * minute)]
            ]
        (target / f"{name}.json").write_text(json.dumps(qualification), encoding="utf-8")
        entries.append(
            {
                "file": path.name,
                "market": market,
                "feed": "raw",
                "profile": "synthetic_fixture",
                "date": "2026-11-18",
                "qualification": name + ".json",
            }
        )
    (target / "sources.json").write_text(json.dumps(entries, indent=2), encoding="utf-8")


def provision_mt5(target: Path) -> None:
    """Two hours of made-up EURUSD minute bars in each of three years, and one unknown pair."""
    target.mkdir(parents=True, exist_ok=True)
    header = "<DATE>\t<TIME>\t<OPEN>\t<HIGH>\t<LOW>\t<CLOSE>\t<TICKVOL>\t<VOL>\t<SPREAD>"
    for symbol, *day in (
        ("EURUSD", 2024, 2, 5),
        ("EURUSD", 2025, 2, 3),
        ("EURUSD", 2026, 2, 2),
        ("XAUUSD", 2025, 2, 3),
    ):
        start = datetime(*day, 9)
        rows = [header]
        for i in range(120):
            wall, price = start + timedelta(minutes=i), 110_000 + i % 7
            prices = "\t".join(f"1.{v - 100_000:05d}" for v in (price, price + 3, price - 3, price))
            rows.append(f"{wall:%Y.%m.%d\t%H:%M}:00\t{prices}\t9\t0\t10")
        last = start + timedelta(minutes=119)
        path = target / f"{symbol}_M1_{start:%Y%m%d%H%M}_{last:%Y%m%d%H%M}.csv"
        path.write_bytes(("\r\n".join(rows) + "\r\n").encode())


if __name__ == "__main__":
    provision(Path(sys.argv[1]) if len(sys.argv) == 2 else ROOT / "data/inbox")
    print("Provisioned synthetic fixture catalogue; originals untouched")
