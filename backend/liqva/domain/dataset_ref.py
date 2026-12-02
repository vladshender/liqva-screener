"""Immutable SDK dataset identity, shared by pure kernels and the native reader."""

from dataclasses import dataclass


@dataclass(frozen=True)
class DatasetRef:
    instrument_id: str
    series_id: str
    revision_id: str
    manifest_sha256: str
    identity_json: str
    provenance_json: str
    pin_id: str | None = None
