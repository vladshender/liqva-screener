"""Bounded offline diagnostics. No native quality registration or eligibility override."""

import argparse
from dataclasses import asdict, dataclass
from datetime import date, timedelta
import hashlib
import json
from pathlib import Path
import re
import sqlite3
from typing import Any

import duckdb

from liqva.crypto_ingest import Control, safe_directory, sigint_cancellation
from liqva.dataset_pins import check_manifest_file, identifier, manifest_for, metadata
from liqva.domain.v2 import DAY_US, TimeRange
from liqva.sdk import MAX_BATCH_ROWS, ResearchReader, open_reader
from liqva.storage import Store, canonical

RULE_VERSION = "native-crypto-diagnostics-v1"
MAX_DAYS = 31
MAX_SELECTED_BYTES = 64 * 1024**2
MAX_SELECTED_ROWS = 250_000
MAX_REPORT_BYTES = 1024**2
LIMITS = {
    "utc_days": str(MAX_DAYS),
    "selected_artifact_bytes": str(MAX_SELECTED_BYTES),
    "selected_artifact_rows": str(MAX_SELECTED_ROWS),
    "batch_rows": str(MAX_BATCH_ROWS),
    "report_bytes": str(MAX_REPORT_BYTES),
    "native_memory": "128MiB",
    "native_threads": "1",
    "native_spill": "disabled",
}


@dataclass(frozen=True)
class DiagnosticRequest:
    series_id: str
    revision_id: str
    manifest_sha256: str
    range: TimeRange

    def __post_init__(self) -> None:
        identifier(self.revision_id)
        if re.fullmatch(r"s2_[0-9a-f]{64}", self.series_id) is None:
            raise ValueError("invalid_diagnostic_series")
        if not isinstance(self.range, TimeRange):
            raise ValueError("invalid_diagnostic_range")
        if re.fullmatch(r"[0-9a-f]{64}", self.manifest_sha256) is None:
            raise ValueError("invalid_manifest_sha256")
        if (self.range.end_us - 1) // DAY_US - self.range.start_us // DAY_US + 1 > MAX_DAYS:
            raise ValueError("diagnostic_day_limit")

    def payload(self) -> dict[str, Any]:
        return {
            "series_id": self.series_id,
            "revision_id": self.revision_id,
            "manifest_sha256": self.manifest_sha256,
            "range": {
                "start_us": str(self.range.start_us),
                "end_us": str(self.range.end_us),
                "semantics": "half-open-utc-us",
            },
        }


def _intervals(manifest: dict[str, Any], bounds: TimeRange) -> list[dict[str, Any]]:
    """Retain declared exclusions under the manifest's full series identity.

    Current SDK cannot consume excluded/complete declarations. They stay visible
    as unsupported evidence, never silently dropped or promoted to native quality.
    No legacy BTC mask is applied to a different feed/profile/instrument.
    """
    intervals = []
    for number in range(bounds.start_us // DAY_US, (bounds.end_us - 1) // DAY_US + 1):
        day = (date(1970, 1, 1) + timedelta(days=number)).isoformat()
        start, end = (
            max(bounds.start_us, number * DAY_US),
            min(bounds.end_us, (number + 1) * DAY_US),
        )
        part = manifest["partitions"].get(day)
        intervals.append(
            {
                "day": day,
                "start_us": str(start),
                "end_us": str(end),
                "partial_day": start != number * DAY_US or end != (number + 1) * DAY_US,
                "state": "unknown",
                "reason": (
                    "unsupported_native_quality_evidence"
                    if part and part.get("coverage") != "unknown"
                    else "coverage_not_proven"
                    if part
                    else "unobserved_day_not_zero"
                ),
                "declared_coverage": part.get("coverage") if part else None,
                "declared_reasons": part.get("reasons") if part else None,
                "artifact": (
                    {k: part[k] for k in ("path", "sha256", "semantic_sha256", "rows")}
                    if part
                    else None
                ),
            }
        )
    return intervals


def _inspect(
    reader: ResearchReader,
    request: DiagnosticRequest,
    report: dict[str, Any],
    batch_rows: int,
) -> None:
    reader.check()
    report["checks"]["identity_manifest_binding"] = "running"
    with metadata(reader.root) as db:
        manifest = manifest_for(db, request.series_id, request.revision_id)
    check_manifest_file(reader.root, manifest)
    actual_hash = hashlib.sha256(canonical(manifest).encode()).hexdigest()
    if actual_hash != request.manifest_sha256:
        raise ValueError("diagnostic_manifest_mismatch")
    report["resolved"] = {
        "identity": manifest["identity"],
        "manifest_sha256": actual_hash,
        "availability": manifest.get("availability"),
    }
    report["checks"]["identity_manifest_binding"] = "passed"
    intervals = _intervals(manifest, request.range)
    report["coverage"]["intervals"] = intervals
    if any(i["declared_coverage"] == "excluded" for i in intervals):
        report["research_eligibility"]["reasons"].append("declared_exclusion_not_qualified")
    report["checks"]["resource_admission"] = "running"
    selected = [i["artifact"] for i in intervals if i["artifact"] is not None]
    if sum(int(p["rows"]) for p in selected) > MAX_SELECTED_ROWS:
        raise ValueError("diagnostic_selected_row_limit")
    total = 0
    for part in selected:
        reader.check()
        total += safe_directory(reader.root / part["path"]).stat().st_size
        if total > MAX_SELECTED_BYTES:
            raise ValueError("diagnostic_selected_byte_limit")
    report["checks"]["resource_admission"] = "passed"
    for interval in intervals:
        reasons = interval["declared_reasons"]
        if interval["artifact"] is not None and (
            not isinstance(reasons, list)
            or not reasons
            or any(not isinstance(reason, str) for reason in reasons)
        ):
            interval["reason"] = "missing_or_unsupported_native_quality_reasons"
            raise ValueError("missing_or_unsupported_native_quality_reasons")
    # DatasetRef enforces the accepted native profile/quality contract. In
    # particular, unsupported coverage declarations cannot bypass the reader.
    ref = reader.dataset_ref(series_id=request.series_id, revision_id=request.revision_id)
    if (ref.series_id, ref.revision_id, ref.manifest_sha256) != (
        request.series_id,
        request.revision_id,
        request.manifest_sha256,
    ):
        report["checks"]["identity_manifest_binding"] = "failed"
        raise ValueError("diagnostic_ref_mismatch")
    report["resolved"]["dataset_ref"] = asdict(ref)
    report["checks"]["selected_integrity"] = "running"
    stream = reader.iter_batches(
        ref, request.range, ("trade_time_us", "source_event_id"), batch_rows=batch_rows
    )
    count = 0
    minimum = maximum = None
    previous = None
    for batch in stream:
        report["checks"]["selected_integrity"] = "passed"
        report["checks"]["range_order"] = "running"
        reader.check()
        for timestamp, event_id in batch:
            current = (timestamp, event_id)
            if not request.range.contains(timestamp) or (
                previous is not None and current <= previous
            ):
                raise ValueError("diagnostic_range_order_mismatch")
            count += 1
            if count > MAX_SELECTED_ROWS:
                raise ValueError("diagnostic_scanned_row_limit")
            minimum = timestamp if minimum is None else minimum
            maximum, previous = timestamp, current
    if stream.status != "complete" or stream.summary is None:
        raise ValueError("diagnostic_scan_incomplete")
    report["scan_status"] = "complete"
    report["checks"].update(
        selected_integrity="passed" if selected else "not_applicable", range_order="passed"
    )
    report["integrity"]["status"] = "passed" if selected else "not_applicable"
    report["facts"] = {
        "observed_rows": str(count),
        "min_time_us": None if minimum is None else str(minimum),
        "max_time_us": None if maximum is None else str(maximum),
        "selected_days": list(stream.summary.observed_days),
        "unobserved_days": list(stream.summary.unobserved_days),
        "selected_artifact_bytes": str(total),
    }


def diagnose(
    root: Path,
    request: DiagnosticRequest,
    *,
    owner_root: Path | None = None,
    store: Store | None = None,
    control: Control | None = None,
    batch_rows: int = MAX_BATCH_ROWS,
) -> dict[str, Any]:
    """Return only after actual reader/native close; failed scans publish no facts.

    Existing Store mode retains shared heavy; offline mode retains the OS owner.
    Lock/lease admission may create lock files, never market/metadata/history data.
    """
    control = control or Control()
    report: dict[str, Any] = {
        "rule_version": RULE_VERSION,
        "request": request.payload(),
        "resolved": None,
        "limits": LIMITS.copy(),
        "scan_status": "not_started",
        "checks": {
            "identity_manifest_binding": "not_run",
            "resource_admission": "not_run",
            "selected_integrity": "not_run",
            "range_order": "not_run",
        },
        "integrity": {
            "scope": "selected-artifacts-only",
            "status": "unknown",
            "checks": ["contained-single-link", "sha256", "schema", "zstd", "semantic-hash-rows"],
        },
        "coverage": {"state": "unknown", "reason": "coverage_not_proven", "intervals": []},
        "facts": None,
        "research_eligibility": {
            "status": "unavailable",
            "reasons": ["native_coverage_unknown", "diagnostics_do_not_enable_studies"],
            "missing_evidence": {
                "range_coverage_and_empty_intervals": "not_proven",
                "versioned_scoped_quality_exclusions": "not_qualified",
                "historical_instrument_spec": "unqualified",
                "historical_available_at": "missing-latest-final-not-point-in-time",
                "source_rights": "not_assessed",
                "representative_runtime_resources": "not_qualified",
                "protocol_specific_requirements": "not_assessed",
            },
        },
        "limits_of_inference": [
            "hash_scan_timestamps_nonempty_and_id_continuity_do_not_prove_completeness",
            "unobserved_or_empty_query_is_not_zero_volume",
            "no_whole_history_integrity_or_point_in_time_claim",
            "no_cross_instrument_feed_profile_legacy_mask_transfer",
            "no_production_quality_or_preflight_effect",
        ],
        "error": None,
    }
    try:
        with open_reader(root, owner_root=owner_root, store=store, control=control) as reader:
            _inspect(reader, request, report, batch_rows)
    except (ValueError, OSError, sqlite3.Error, duckdb.Error) as exc:
        reason = str(exc)
        if re.fullmatch(r"[a-z_]{1,80}", reason) is None:
            reason = type(exc).__name__
        report["error"] = "cancelled" if control.is_cancelled() else reason
        report["scan_status"] = "cancelled" if control.is_cancelled() else "failed"
        report["facts"] = None
        for check, status in report["checks"].items():
            if status == "running":
                report["checks"][check] = "cancelled" if control.is_cancelled() else "failed"
        report["integrity"]["status"] = (
            "failed" if report["checks"]["selected_integrity"] == "failed" else "unknown"
        )
        report["research_eligibility"]["reasons"].append(report["error"])
    if len(canonical(report).encode()) > MAX_REPORT_BYTES:
        report["resolved"] = None
        report["coverage"]["intervals"] = []
        report["facts"] = None
        report["scan_status"] = "failed"
        report["error"] = "diagnostic_report_byte_limit"
        report["research_eligibility"]["reasons"].append("diagnostic_report_byte_limit")
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--owner-root", type=Path, required=True)
    parser.add_argument("--series-id", required=True)
    parser.add_argument("--revision-id", required=True)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--start-us", type=int, required=True)
    parser.add_argument("--end-us", type=int, required=True)
    args = parser.parse_args(argv)
    try:
        request = DiagnosticRequest(
            args.series_id,
            args.revision_id,
            args.manifest_sha256,
            TimeRange(args.start_us, args.end_us),
        )
    except ValueError as exc:
        parser.error(str(exc))
    control = Control()
    with sigint_cancellation(control):
        report = diagnose(args.root, request, owner_root=args.owner_root, control=control)
    print(json.dumps(report, sort_keys=True, separators=(",", ":")))
    return 0 if report["scan_status"] == "complete" else 1


if __name__ == "__main__":
    raise SystemExit(main())
