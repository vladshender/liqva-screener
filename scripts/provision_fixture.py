"""Explicit operator provisioning for tiny synthetic inputs; no research scan/import."""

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


if __name__ == "__main__":
    provision(Path(sys.argv[1]) if len(sys.argv) == 2 else ROOT / "data/inbox")
    print("Provisioned synthetic fixture catalogue; originals untouched")
