"""App-shipped, independently accepted object proof; no operator registration API."""

from dataclasses import asdict, dataclass, replace
import hashlib
import json
from pathlib import Path
from typing import Any

import duckdb

from liqva.crypto_ingest import Control, verify_artifact
from liqva.domain.completed_bars import QualityPolicy, QualitySpan
from liqva.domain.dataset_ref import DatasetRef
from liqva.domain.v2 import TimeRange
from liqva.ingest import contained_open
from liqva.storage import canonical

PROFILE = "published-source-complete-v1"
_CARD = Path(__file__).with_name("source-qualification-v1.json")
# Trust anchor binds the reviewed record, not a self-signed operator assertion.
_CARD_SHA256 = "b0b6bf4ea59f044724fde244c7f4a708e115f28661c8750a04adc49f75e5a07d"
MAX_CARD = 16384
MAX_ROWS = 250_000
MAX_BYTES = 64 * 1024**2


@dataclass(frozen=True)
class BoundEvidence:
    quality: QualityPolicy
    record_json: str
    record_sha256: str
    quality_sha256: str
    range: TimeRange

    def effective_ref(self, ref: DatasetRef) -> DatasetRef:
        # A derived ref is used only by bar/feature/protocol provenance. The raw
        # reader DatasetRef/manifest/pins keep their original identity and bytes.
        provenance = json.loads(ref.provenance_json)
        provenance["source_qualification"] = {
            "scope": "published-source-complete",
            "record": json.loads(self.record_json),
            "record_sha256": self.record_sha256,
        }
        return replace(ref, provenance_json=canonical(provenance))

    def admission_payload(self) -> dict[str, Any]:
        # Query-specific fields must not affect DatasetRef/series/CVD equality.
        return {
            "record_sha256": self.record_sha256,
            "quality_sha256": self.quality_sha256,
            "range": {k: str(v) for k, v in asdict(self.range).items()},
        }


def accepted_quality(card: dict[str, Any], bounds: TimeRange, record_hash: str) -> QualityPolicy:
    span = TimeRange(int(card["span"]["start_us"]), int(card["span"]["end_us"]))
    if not span.start_us <= bounds.start_us < bounds.end_us <= span.end_us:
        raise ValueError("source_evidence_range")
    spans = [QualitySpan(span, "complete", record_hash)]
    for value in card["overrides"]:
        interval = TimeRange(int(value["start_us"]), int(value["end_us"]))
        if value["coverage"] not in ("unknown", "excluded") or not (
            span.start_us <= interval.start_us < interval.end_us <= span.end_us
        ):
            raise ValueError("source_evidence_override")
        spans.append(QualitySpan(interval, value["coverage"], record_hash))
    return QualityPolicy(PROFILE, tuple(spans))


def quality_binding(
    record_hash: str, manifest_hash: str, bounds: TimeRange, quality: QualityPolicy
) -> str:
    return hashlib.sha256(
        canonical(
            {
                "record_sha256": record_hash,
                "manifest_sha256": manifest_hash,
                "range": asdict(bounds),
                "quality": quality.payload(),
            }
        ).encode()
    ).hexdigest()


def resolve(
    root: Path,
    manifest: dict[str, Any],
    bounds: TimeRange,
    native: duckdb.DuckDBPyConnection,
    control: Control,
) -> BoundEvidence | None:
    """Unknown on missing/wrong proof; corrupt market bytes fail existing integrity.

    All external paths/JSON/complete flags are excluded from this interface.
    Proof-covered gaps may be empty; outside the exact span remains unknown.
    """
    control.check()
    try:
        with contained_open(_CARD.parent, _CARD.name) as handle:
            raw = handle.read(MAX_CARD + 1)
        if len(raw) > MAX_CARD or hashlib.sha256(raw).hexdigest() != _CARD_SHA256:
            return None
        card = json.loads(raw)
        binding = card["binding"]
        if (
            card["version"] != "accepted-source-qualification-v1"
            or card["rule"] != PROFILE
            or card["acceptance"]["decision"] != "PASS_OBJECT_ONLY"
            or card["witness"] not in ("provider-source", "synthetic-fixture")
            or hashlib.sha256(canonical(manifest).encode()).hexdigest()
            != binding["manifest_sha256"]
            or any(
                manifest[k] != binding[k]
                for k in ("series_id", "revision_id", "identity", "partitions", "sources")
            )
        ):
            return None
        quality = accepted_quality(card, bounds, _CARD_SHA256)
        # The exact binding includes all declared partition quality/reasons. An
        # unsupported declared exclusion/unknown cannot be overwritten by a card.
        if any(
            p["coverage"] != "unknown" or p["reasons"] != ["observations-do-not-prove-completeness"]
            for p in manifest["partitions"].values()
        ):
            return None
    except (OSError, ValueError, KeyError, TypeError):
        return None
    parts = manifest["partitions"].values()
    if sum(int(p["rows"]) for p in parts) > MAX_ROWS:
        raise ValueError("qualified_source_row_limit")
    total = 0
    for part in manifest["partitions"].values():
        with contained_open(root, part["path"]) as handle:
            handle.seek(0, 2)
            total += handle.tell()
        if total > MAX_BYTES:
            raise ValueError("qualified_source_byte_limit")
        verify_artifact(root, part, native, control)
    identity = quality_binding(_CARD_SHA256, binding["manifest_sha256"], bounds, quality)
    return BoundEvidence(quality, canonical(card), _CARD_SHA256, identity, bounds)


def synthetic_dataset(dataset: dict[str, Any]) -> bool:
    if json.loads(dataset["identity_json"])["source_profile"] == "synthetic_fixture":
        return True
    proof = json.loads(dataset["provenance_json"]).get("source_qualification", {})
    return bool(proof.get("record", {}).get("witness") == "synthetic-fixture")
