"""One bounded existing-source parser check; no import, research replay or coverage claim."""

import json
import argparse
from pathlib import Path

from liqva.domain import Feed, Identity, Market, Profile
from liqva.ingest import contained_open, digest, zip_trades

ROOT = Path(__file__).resolve().parents[1]
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--research-root", type=Path, required=True)
parser.add_argument("--receipt", type=Path, default=ROOT / "tmp/parser-qualification.json")
arguments = parser.parse_args()
research_root = arguments.research_root.resolve(strict=True)
rows = []
for directory, market in [("Spot", Market.SPOT), ("USD-M-Perpetual", Market.PERP)]:
    root = research_root / f"documents/06-Data-Evidence/Raw/Binance/{directory}/BTCUSDT/2026-11-17"
    relative = "BTCUSDT-trades-2026-11-17.zip"
    with contained_open(root, relative) as handle:
        sha = digest(handle)
        iterator = zip_trades(handle, Identity(market, Feed.RAW, Profile.ARCHIVE), "2026-11-17")
        observed = [next(iterator) for _ in range(32)]
        iterator.close()
        assert digest(handle) == sha
    rows.append(
        {
            "source": str((root / relative).relative_to(research_root)),
            "sha256": sha,
            "csv_ordinal_first": observed[0][0],
            "csv_ordinal_last": observed[-1][0],
            "accepted": len(observed),
            "rejected": 0,
            "conflict": "DEV-04",
            "precision": observed[0][1].original_precision,
            "coverage": "unknown; bounded parser check is not qualification",
        }
    )
arguments.receipt.parent.mkdir(parents=True, exist_ok=True)
arguments.receipt.write_text(json.dumps(rows, indent=2) + "\n", encoding="utf-8")
print("PASS: 32 canonical raw rows per market; original hashes unchanged; no import")
