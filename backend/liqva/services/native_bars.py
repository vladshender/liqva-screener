"""Bounded, read-only chart preparation using the pinned native crypto reader."""

from dataclasses import replace
from datetime import date
import json
import os
import sqlite3
from threading import Timer
import time
from typing import Any

import duckdb

from liqva.crypto_ingest import Control, day_us
from liqva.domain.completed_bars import NATIVE_QUALITY, BarRequest
from liqva.domain.v2 import DAY_US, TimeRange
from liqva.ingest import contained_open
from liqva.native_metadata import MetadataError, Reader
from liqva.sdk import open_reader
from liqva.storage import StorageError, Store

MAX_SLOTS = 2_000
MAX_SELECTED_ROWS = 10_000_000
MAX_SELECTED_BYTES = 512 * 1024**2
QUERY_SECONDS = 30
TIMEFRAMES = {"1m": 60, "5m": 300, "15m": 900, "1h": 3_600, "4h": 14_400, "1d": 86_400}


def chart_request(from_us: str, to_us: str, as_of_us: str, tf: str) -> BarRequest:
    try:
        bounds = TimeRange(int(from_us), int(to_us))
        seconds = TIMEFRAMES[tf]
        step = seconds * 1_000_000
        request = BarRequest(bounds, seconds, int(as_of_us), bounds.start_us // step * step, "none")
    except (ValueError, KeyError):
        raise StorageError("invalid_parameters") from None
    if bounds.end_us - bounds.start_us > MAX_SLOTS * step:
        raise MetadataError("native_bar_limit", 413)
    # No prefix read. An empty window has no CVD; keep the legal floored anchor.
    return replace(request, anchor_us=request.first_us) if request.scan_range else request


class ChartControl(Control):
    def __init__(self) -> None:
        super().__init__()
        self.deadline = time.monotonic() + QUERY_SECONDS

    def cancel(self) -> None:
        self.cancelled.set()
        # The SDK also holds this lock through native close. The HTTP loop
        # must be able to report busy while a cancelled read finishes closing.
        if self.lock.acquire(blocking=False):
            try:
                if self.native is not None:
                    self.native.interrupt()
            finally:
                self.lock.release()

    def check(self) -> None:
        if self.is_cancelled() or time.monotonic() >= self.deadline:
            raise StorageError("query_cancelled")


def _check_scan(
    metadata: Reader, dataset: dict[str, Any], bounds: TimeRange | None, control: ChartControl
) -> None:
    if bounds is None:
        return
    assert metadata.root is not None
    # The SDK verifies full daily artifacts even for a sub-day slice. Budget the
    # selected files before opening DuckDB, alongside the independent time/slot cap.
    rows = size = 0
    for day, part in dataset["manifest"]["partitions"].items():
        start = day_us(date.fromisoformat(day))
        if start < bounds.end_us and bounds.start_us < start + DAY_US:
            control.check()
            rows += int(part["rows"])
            with contained_open(metadata.root, part["path"]) as handle:
                size += os.fstat(handle.fileno()).st_size
            if rows > MAX_SELECTED_ROWS or size > MAX_SELECTED_BYTES:
                raise MetadataError("native_bar_limit", 413)


def read_chart(
    metadata: Reader,
    store: Store,
    series_id: str,
    revision_id: str,
    request: BarRequest,
    *,
    control: ChartControl,
) -> dict[str, Any]:
    # The timer can interrupt a running native call. The worker retains the
    # SDK context, including both reservations, through native close.
    timer = Timer(max(0, control.deadline - time.monotonic()), control.cancel)
    timer.start()
    try:
        control.check()
        dataset = metadata.revision(series_id, revision_id)
        scan = request.scan_range
        _check_scan(metadata, dataset, scan, control)
        assert metadata.root is not None  # revision() rejects unconfigured roots.
        with open_reader(metadata.root, store=store, control=control) as reader:
            ref = reader.dataset_ref(series_id=series_id, revision_id=revision_id)
            if ref.manifest_sha256 != dataset["manifest_sha256"]:
                raise StorageError("revision_unavailable")
            stream = reader.iter_bars(ref, request, quality_policy=NATIVE_QUALITY)
            bars = [bar.payload() for batch in stream for bar in batch]
            if stream.status != "complete":
                raise MetadataError("native_bars_read_failed", 409)
            provenance = json.loads(stream.provenance_json)
            data = {
                "dataset": {
                    "instrument_id": ref.instrument_id,
                    "series_id": ref.series_id,
                    "revision_id": ref.revision_id,
                    "manifest_sha256": ref.manifest_sha256,
                    "identity": json.loads(ref.identity_json),
                    "observed_at_us": dataset["manifest"]["observed_at_us"],
                },
                "request": provenance["request"],
                "quality": {
                    "policy": provenance["quality_policy"],
                    "source_admission": stream.source_admission,
                },
                "algorithm": provenance["algorithm"],
                "availability": provenance["availability"],
                "availability_semantics": provenance["availability_semantics"],
                "delta_percent_profile": provenance["delta_percent_profile"],
                "bars": bars,
            }
        control.check()
        return data
    except (ValueError, OSError, sqlite3.Error, duckdb.Error) as exc:
        control.check()
        if isinstance(exc, ValueError):
            if str(exc) in {"capacity_busy", "writer_busy"}:
                raise StorageError("capacity_busy") from None
            if str(exc) == "revision_unavailable_or_corrupt":
                raise StorageError("revision_unavailable") from None
        raise MetadataError("native_bars_read_failed", 409) from None
    finally:
        timer.cancel()
        timer.join()
