"""Pinned native crypto SDK v1. Exact facts only; no HTTP or strategy framework."""

from collections.abc import Generator, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date, timedelta
import hashlib
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

import duckdb

from liqva.crypto_ingest import (
    SCHEMA,
    Control,
    safe_directory,
    snapshot,
    verify_artifact,
    writer_root,
)
from liqva.dataset_pins import (
    check_manifest_file,
    check_owner,
    manifest_for,
    metadata,
    resolve,
)
from liqva.domain.v2 import DAY_US, TimeRange, digest
from liqva.domain.dataset_ref import DatasetRef as DatasetRef
from liqva.domain.completed_bars import BarRequest as BarRequest
from liqva.domain.completed_bars import NATIVE_QUALITY as NATIVE_QUALITY
from liqva.domain.features import SwingSpec as SwingSpec
from liqva.ownership import owner
from liqva.storage import Store, canonical

if TYPE_CHECKING:
    from liqva.source_evidence import BoundEvidence
    from liqva.sdk_bars import CompletedBarStream
    from liqva.sdk_features import SwingStream

MAX_BATCH_ROWS = 4096
MAX_BATCH_BYTES = 4 * 1024**2
MAX_ARTIFACT_BYTES = 2 * 1024**3
COLUMNS = tuple(SCHEMA)
Fact = tuple[Any, ...]


def _ref(manifest: dict[str, Any], pin_id: str | None) -> DatasetRef:
    if (
        manifest.get("availability") != "latest-final-not-point-in-time"
        or manifest.get("unobserved_days") != "unknown-not-zero"
        or any(p.get("coverage") != "unknown" for p in manifest["partitions"].values())
    ):
        raise ValueError("unsupported_sdk_provenance")
    identity = manifest["identity"]
    return DatasetRef(
        digest("i2", identity["instrument"]),
        manifest["series_id"],
        manifest["revision_id"],
        hashlib.sha256(canonical(manifest).encode()).hexdigest(),
        canonical(identity),
        canonical(
            {
                "coverage": manifest["coverage"],
                "availability": manifest["availability"],
                "observed_at_us": manifest["observed_at_us"],
                "sources": manifest["sources"],
                "writer": manifest["writer"],
                "quality_profile_evidence": "unversioned-native-coverage-unknown",
                "historical_spec_evidence": "unqualified",
                "calendar_evidence": "missing",
                "available_at_evidence": "missing",
            }
        ),
        pin_id,
    )


@dataclass(frozen=True)
class RangeSummary:
    range: TimeRange
    observed_days: tuple[str, ...]
    unobserved_days: tuple[str, ...]
    quality_json: str
    coverage: str = "unknown"
    integrity_scope: str = "selected-artifacts-only"
    availability: str = "latest-final-not-point-in-time"


class BatchStream:
    """Consume inside reader context; only exhaustion marks a range complete.

    `complete` means the requested scan finished, never complete market coverage.
    A consumer retaining batches owns that memory. One stream per reader session.
    """

    def __init__(
        self,
        reader: "ResearchReader",
        ref: DatasetRef,
        bounds: TimeRange,
        columns: tuple[str, ...],
        batch_rows: int,
    ) -> None:
        self.reader, self.ref, self.columns = reader, ref, columns
        self.bounds, self.batch_rows = bounds, batch_rows
        self.status: Literal["pending", "streaming", "complete", "incomplete", "failed"] = "pending"
        self.summary: RangeSummary | None = None
        self._rows = self._iterate()

    def __iter__(self) -> "BatchStream":
        return self

    def __next__(self) -> tuple[Fact, ...]:
        try:
            self.reader.check()
            return next(self._rows)
        except StopIteration:
            raise
        except BaseException:
            self.status = "failed"
            raise

    def _iterate(self) -> Generator[tuple[Fact, ...], None, None]:
        manifest = self.reader._manifest(self.ref)
        epoch = date(1970, 1, 1)
        first = epoch + timedelta(days=self.bounds.start_us // DAY_US)
        last = epoch + timedelta(days=(self.bounds.end_us - 1) // DAY_US)
        days = tuple(
            (first + timedelta(days=i)).isoformat() for i in range((last - first).days + 1)
        )
        parts = manifest["partitions"]
        selected = tuple(d for d in days if d in parts)
        # Verify every selected file before exposing facts; no integrity claim for other days.
        for day in selected:
            self.reader.check()
            part = parts[day]
            path = self.reader.root / part["path"]
            safe_directory(path)
            if path.stat().st_size > MAX_ARTIFACT_BYTES:
                raise ValueError("sdk_artifact_byte_limit")
            verify_artifact(self.reader.root, part, self.reader.native, self.reader.control)
            origin = part["path"].split("/")[0][9:]
            if origin != manifest["revision_id"]:
                with metadata(self.reader.root) as db:
                    check_manifest_file(self.reader.root, snapshot(db, self.ref.series_id, origin))
        self.summary = RangeSummary(
            self.bounds,
            selected,
            tuple(d for d in days if d not in parts),
            canonical(
                {
                    d: {"coverage": parts[d]["coverage"], "reasons": parts[d]["reasons"]}
                    for d in selected
                }
            ),
        )
        self.status = "streaming"
        for day in selected:
            self.reader.check()
            # Per-day sort avoids a full-history sort; bound native memory and disable spill.
            cursor = self.reader.native.execute(
                "SELECT " + ",".join(self.columns) + " FROM read_parquet(?) "
                "WHERE trade_time_us>=? AND trade_time_us<? ORDER BY trade_time_us,source_event_id",
                [
                    str(self.reader.root / parts[day]["path"]),
                    self.bounds.start_us,
                    self.bounds.end_us,
                ],
            )
            while rows := cursor.fetchmany(self.batch_rows):
                self.reader.check()
                batch = tuple(rows)
                if batch_wire_bytes(batch) > MAX_BATCH_BYTES:
                    raise ValueError("sdk_batch_byte_limit")
                yield batch
        self.reader.check()
        self.status = "complete"

    def close(self) -> None:
        self._rows.close()
        if self.status not in ("complete", "failed"):
            self.status = "incomplete"


def batch_wire_bytes(batch: tuple[tuple[object, ...], ...]) -> int:
    """Sum of `len(canonical([str(v) for v in row]).encode())` over the batch.

    A JSON string of printable ASCII without quote or backslash is the text plus two
    quotes, so a row of n >= 1 such values encodes to 1 + sum(len + 3) bytes and an empty
    row to 2. Anything else takes the canonical encoder.
    """
    texts = [str(value) for row in batch for value in row]
    joined = "".join(texts)
    if joined.isascii() and joined.isprintable() and '"' not in joined and "\\" not in joined:
        return len(joined) + 3 * len(texts) + sum(1 if row else 2 for row in batch)
    return sum(len(canonical([str(v) for v in row]).encode()) for row in batch)


class ResearchReader:
    """Service-owned session. Construct through open_reader, on one synchronous thread."""

    def __init__(self, root: Path, control: Control, native: duckdb.DuckDBPyConnection) -> None:
        self.root, self.control, self.native = root, control, native
        self.closed = False
        self.stream: BatchStream | None = None
        self.derived_stream: CompletedBarStream | SwingStream | None = None

    def check(self) -> None:
        if self.closed:
            raise ValueError("sdk_reader_closed")
        self.control.check()

    def dataset_ref(
        self,
        *,
        pin_id: str | None = None,
        series_id: str | None = None,
        revision_id: str | None = None,
    ) -> DatasetRef:
        self.check()
        if pin_id is not None and series_id is None and revision_id is None:
            _, manifest = resolve(self.root, pin_id)
        elif pin_id is None and series_id is not None and revision_id is not None:
            with metadata(self.root) as db:
                manifest = manifest_for(db, series_id, revision_id)
        else:
            raise ValueError("explicit_pin_or_revision_required")
        check_manifest_file(self.root, manifest)
        return _ref(manifest, pin_id)

    def _manifest(self, ref: DatasetRef) -> dict[str, Any]:
        actual = self.dataset_ref(
            pin_id=ref.pin_id,
            series_id=None if ref.pin_id else ref.series_id,
            revision_id=None if ref.pin_id else ref.revision_id,
        )
        if actual != ref:
            raise ValueError("sdk_ref_mismatch")
        with metadata(self.root) as db:
            return manifest_for(db, ref.series_id, ref.revision_id)

    def iter_batches(
        self,
        ref: DatasetRef,
        range: TimeRange,
        columns: Sequence[str] = COLUMNS,
        *,
        batch_rows: int = MAX_BATCH_ROWS,
    ) -> BatchStream:
        self.check()
        columns = tuple(columns)
        if (
            not columns
            or len(set(columns)) != len(columns)
            or any(c not in COLUMNS for c in columns)
        ):
            raise ValueError("invalid_sdk_columns")
        if type(batch_rows) is not int or not 1 <= batch_rows <= MAX_BATCH_ROWS:
            raise ValueError("invalid_sdk_batch_rows")
        if not isinstance(range, TimeRange):
            raise ValueError("invalid_sdk_range")
        if self.stream is not None or self.derived_stream is not None:
            raise ValueError("sdk_one_stream_per_session")
        self.stream = BatchStream(self, ref, range, columns, batch_rows)
        return self.stream

    def source_evidence(self, ref: DatasetRef, bounds: TimeRange) -> "BoundEvidence | None":
        from liqva.source_evidence import resolve

        manifest = self._manifest(ref)
        return resolve(self.root, manifest, bounds, self.native, self.control)

    def iter_bars(
        self,
        ref: DatasetRef,
        request: "BarRequest",
        *,
        quality_policy: str,
        batch_rows: int = 256,
        input_batch_rows: int = MAX_BATCH_ROWS,
    ) -> "CompletedBarStream":
        from liqva.sdk_bars import CompletedBarStream

        self.check()
        self.derived_stream = CompletedBarStream(
            self,
            ref,
            request,
            quality_policy=quality_policy,
            batch_rows=batch_rows,
            input_batch_rows=input_batch_rows,
        )
        return self.derived_stream

    def iter_swings(
        self,
        ref: DatasetRef,
        request: BarRequest,
        spec: SwingSpec,
        *,
        quality_policy: str,
        batch_rows: int = 256,
        input_batch_rows: int = MAX_BATCH_ROWS,
    ) -> "SwingStream":
        from liqva.sdk_features import SwingStream

        self.check()
        stream = SwingStream(
            self,
            ref,
            request,
            spec,
            quality_policy=quality_policy,
            batch_rows=batch_rows,
            input_batch_rows=input_batch_rows,
        )
        self.derived_stream = stream
        return stream


@contextmanager
def open_reader(
    root: Path,
    *,
    store: Store | None = None,
    owner_root: Path | None = None,
    control: Control | None = None,
) -> Iterator[ResearchReader]:
    """Existing app Store OR offline OS owner, never reacquire an app's owner.

    App lifecycle must retain Store until this context exits. The existing shared
    heavy slot and crypto writer lock survive generator abandonment and native close.
    No store/root initialization, pin creation, caches or publication.
    """
    root = safe_directory(root)
    if (store is None) == (owner_root is None):
        raise ValueError("sdk_owner_mode_required")
    if store is not None:
        if store.writer.closed:
            raise ValueError("sdk_owner_closed")
        with _app_reservation(store):
            with _session(root, store.root, control or Control()) as reader:
                yield reader
    else:
        assert owner_root is not None
        owner_root = safe_directory(owner_root)
        check_owner(root, owner_root)
        with owner(owner_root), _session(root, owner_root, control or Control()) as reader:
            yield reader


@contextmanager
def _open_reader_owned(root: Path, store: Store, control: Control) -> Iterator[ResearchReader]:
    """Private built-in coordinator path; caller owns the continuous shared reservation."""
    if store.writer.closed or not store.heavy.locked():
        raise ValueError("sdk_owned_reservation_required")
    with _session(safe_directory(root), store.root, control) as reader:
        yield reader


@contextmanager
def _app_reservation(store: Store) -> Iterator[None]:
    if not store.heavy.acquire(blocking=False):
        raise ValueError("capacity_busy")
    try:
        yield
    finally:
        store.heavy.release()


@contextmanager
def _session(root: Path, owner_root: Path, control: Control) -> Iterator[ResearchReader]:
    check_owner(root, owner_root)
    with metadata(root):
        pass
    # Existing ingest root lock, never initialize a missing lock via writer_root.
    with (root / "writer.lock").open("rb"):
        pass
    with writer_root(root):
        control.check()
        native = duckdb.connect(
            config={
                "memory_limit": "128MiB",
                "threads": 1,
                "max_temp_directory_size": "0B",
            }
        )
        reader = ResearchReader(root, control, native)
        try:
            with control.lock:
                if control.native is not None:
                    raise ValueError("sdk_control_busy")
                control.native = native
            yield reader
        finally:
            reader.closed = True
            try:
                if reader.derived_stream is not None:
                    reader.derived_stream.close()
                if reader.stream is not None:
                    reader.stream.close()
            finally:
                with control.lock:
                    # Keep the pointer and reservations until close actually returns.
                    native.close()
                    if control.native is native:
                        control.native = None
