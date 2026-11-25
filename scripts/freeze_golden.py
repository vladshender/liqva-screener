"""Hash manually reviewed fixtures; never generate numeric expectations."""

import hashlib
import json
from pathlib import Path

root = Path(__file__).resolve().parents[1] / "tests/golden/v1"
files = {
    p.name: hashlib.sha256(p.read_bytes()).hexdigest()
    for p in sorted(root.iterdir())
    if p.name != "manifest.json"
}
(root / "manifest.json").write_text(
    json.dumps(
        {
            "version": "golden-v1",
            "profile": "synthetic_fixture",
            "files": files,
            "review": "manual arithmetic cross-checked independently using Fraction; no product-generated oracle",
        },
        indent=2,
    )
    + "\n",
    encoding="utf-8",
)
