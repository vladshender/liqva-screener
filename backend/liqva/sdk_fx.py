"""Explicit immutable FX revisions; selected integrity, exact quote facts, bounded scans."""

from collections.abc import Generator, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
import json
from pathlib import Path
import sqlite3
import time
from typing import TYPE_CHECKING, Any, Literal
from uuid import uuid4

import duckdb

from liqva import fx_store as fx
from liqva.crypto_ingest import Control
from liqva.domain.v2 import TimeRange
from liqva.fx import BI5Profile, Decoder
from liqva.observability import event, operation_id
from liqva.storage import Store, canonical

if TYPE_CHECKING:
    from liqva.fx_calendar import Calendar
    from liqva.sdk_fx_bars import FXBarRequest, FXCompletedBarStream, FXFixtureQuality

COLUMNS = (*fx.SCHEMA, "object_id")
MAX_BATCH_ROWS = 4096
MAX_BATCH_BYTES = 4 * 1024**2
Fact = tuple[Any, ...]
Status = Literal["pending", "streaming", "complete", "incomplete", "failed"]


@dataclass(frozen=True)
class FXDatasetRef:
    root: str
    profile: BI5Profile
    revision_id: str
    manifest_sha256: str

    def require(self, capability: str) -> None:
        if capability not in ("bid", "ask", "quote_size", "quote_activity"):
            raise ValueError("unsupported_quote_capability")


@dataclass(frozen=True)
class FXReadLimits:
    objects: int = 256
    artifacts: int = 256
    artifact_bytes: int = 128 * 1024**2

    def __post_init__(self) -> None:
        for value, ceiling in zip(
            (self.objects, self.artifacts, self.artifact_bytes),
            (256, 256, 128 * 1024**2),
            strict=True,
        ):
            if type(value) is not int or not 1 <= value <= ceiling:
                raise ValueError("invalid_fx_read_limit")


@dataclass(frozen=True)
class FXRangeSummary:
    range: TimeRange
    selected_objects: tuple[str, ...]
    quality_json: str
    selected_rows: int
    selected_invalid: int
    selected_null_time: int
    returned_rows: int = 0
    returned_invalid: int = 0
    returned_null_time: int = 0
    coverage: str = "unknown"
    calendar: str = "unknown"
    availability: str = "latest-final-not-point-in-time"
    integrity_scope: str = "selected-objects-only"


class FXBatchStream:
    """Batches are provisional until exhaustion. Close does not release the session."""

    def __init__(
        self,
        reader: "FXResearchReader",
        ref: FXDatasetRef,
        bounds: TimeRange,
        columns: tuple[str, ...],
        batch_rows: int,
        batch_bytes: int,
    ) -> None:
        self.reader, self.ref, self.bounds = reader, ref, bounds
        self.columns, self.batch_rows, self.batch_bytes = columns, batch_rows, batch_bytes
        self.status: Status = "pending"
        self.summary: FXRangeSummary | None = None
        self._rows = self._iterate()

    def __iter__(self) -> "FXBatchStream":
        return self

    def __next__(self) -> tuple[Fact, ...]:
        if self.status in ("complete", "incomplete", "failed"):
            raise StopIteration
        try:
            self.reader.check()
            return next(self._rows)
        except StopIteration:
            raise
        except BaseException as exc:
            self.status = "failed"
            self._rows.close()
            self.reader.report("failed", exc)
            raise

    def _iterate(self) -> Generator[tuple[Fact, ...], None, None]:
        manifest = self.reader._manifest(self.ref)
        objects = []
        # Validate declared identity/interval metadata without opening unselected Parquet.
        intervals: dict[str, list[tuple[int, int]]] = {}
        for key, obj in manifest["objects"].items():
            self.reader.check()
            profile = fx.load_profile(obj["profile"])
            origin, end = obj["origin_us"], obj["end_us"]
            Decoder(profile, origin)
            if (
                key != obj["id"]
                or key != fx._identity(profile, origin)
                or end != origin + profile.width_us
            ):
                raise ValueError("fx_object_identity")
            instrument = canonical(obj["profile"]["instrument"])
            spans = intervals.setdefault(instrument, [])
            if any(origin < b and a < end for a, b in spans):
                raise ValueError("fx_object_overlap")
            spans.append((origin, end))
            if (
                profile == self.ref.profile
                and origin < self.bounds.end_us
                and self.bounds.start_us < end
            ):
                objects.append(obj)
        objects.sort(key=lambda obj: (obj["origin_us"], obj["id"]))
        parts = [part for obj in objects for part in obj["artifacts"]]
        limits = self.reader.limits
        if len(objects) > limits.objects or len(parts) > limits.artifacts:
            raise ValueError("fx_selected_limit")
        if (
            any(type(p["bytes"]) is not int or p["bytes"] < 0 for p in parts)
            or sum(p["bytes"] for p in parts) > limits.artifact_bytes
        ):
            raise ValueError("fx_selected_byte_limit")
        # B1 checks full selected objects (including diagnostics) before any yield.
        null_count = 0
        quality: dict[str, Any] = {}
        for obj in objects:
            self.reader.check()
            fx._verify_object(self.reader.root, obj, self.reader.native, self.reader.control)
            reasons: dict[str, int] = {}
            nulls = 0
            for part in obj["artifacts"]:
                for rows in self._read(part):
                    for row in rows:
                        nulls += int(row[2] is None)
                        for reason in json.loads(row[11]):
                            reasons[reason] = reasons.get(reason, 0) + 1
            null_count += nulls
            quality[obj["id"]] = {**obj["quality"], "null_time": nulls, "reasons": reasons}
        base = dict(
            range=self.bounds,
            selected_objects=tuple(obj["id"] for obj in objects),
            quality_json=canonical(quality),
            selected_rows=sum(obj["rows"] for obj in objects),
            selected_invalid=sum(obj["quality"]["invalid"] for obj in objects),
            selected_null_time=null_count,
        )
        self.summary = FXRangeSummary(**base)
        self.status = "streaming"
        count = invalid = nulls = 0
        batch: list[Fact] = []
        size = 2
        for obj in objects:
            for part in obj["artifacts"]:
                self._hash(part)
                for rows in self._read(part):
                    for row in rows:
                        self.reader.check()
                        stamp = row[2]
                        if (
                            stamp is not None
                            and not self.bounds.start_us <= stamp < self.bounds.end_us
                        ):
                            continue
                        values = dict(zip(fx.SCHEMA, row, strict=True))
                        values["reasons"] = tuple(json.loads(values["reasons"]))
                        values["object_id"] = obj["id"]
                        fact = tuple(values[c] for c in self.columns)
                        payload = len(canonical(fact).encode())
                        if payload + 2 > self.batch_bytes:
                            raise ValueError("fx_batch_byte_limit")
                        if batch and (
                            len(batch) == self.batch_rows
                            or size + payload + int(bool(batch)) > self.batch_bytes
                        ):
                            yield tuple(batch)
                            batch, size = [], 2
                        size += payload + int(bool(batch))
                        batch.append(fact)
                        count += 1
                        invalid += int(not row[10])
                        nulls += int(stamp is None)
                self._hash(part)
        if batch:
            yield tuple(batch)
        self.reader.check()
        self.reader._manifest(self.ref)
        for part in parts:
            self._hash(part)
        self.reader.check()
        self.summary = FXRangeSummary(
            **base, returned_rows=count, returned_invalid=invalid, returned_null_time=nulls
        )
        self.status = "complete"
        self.reader.report("complete")

    def _hash(self, part: dict[str, Any]) -> None:
        self.reader.check()
        sha, length = fx._single(
            self.reader.root, part["path"], fx.MAX_FRAGMENT, self.reader.control
        )
        if sha != part["sha256"] or length != part["bytes"]:
            raise ValueError("fx_artifact_corrupt")

    def _read(self, part: dict[str, Any]) -> Iterator[list[Fact]]:
        cursor = self.reader.native.execute(
            "SELECT * FROM read_parquet(?) ORDER BY source_ordinal",
            [str(self.reader.root / part["path"])],
        )
        while rows := cursor.fetchmany(min(self.batch_rows, 256)):
            self.reader.check()
            yield rows

    def close(self) -> None:
        self._rows.close()
        if self.status not in ("complete", "failed"):
            self.status = "failed" if self.reader.control.is_cancelled() else "incomplete"
            self.reader.report(self.status)


class FXResearchReader:
    """Use open_fx_reader on one synchronous thread; one stream per session."""

    def __init__(
        self,
        root: Path,
        db: sqlite3.Connection,
        native: duckdb.DuckDBPyConnection,
        control: Control,
        limits: FXReadLimits,
    ) -> None:
        self.root, self.db, self.native, self.control, self.limits = (
            root,
            db,
            native,
            control,
            limits,
        )
        self.closed = False
        self.stream: FXBatchStream | None = None
        self.derived_stream: FXCompletedBarStream | None = None
        self.operation_id = operation_id.get() or str(uuid4())
        self.started = time.monotonic()
        self.reported = False

    def check(self) -> None:
        if self.closed:
            raise ValueError("fx_reader_closed")
        self.control.check()

    def report(self, status: str, error: BaseException | None = None) -> None:
        if self.reported:
            return
        self.reported = True
        cancelled = self.control.is_cancelled()
        event(
            "fx_reader_complete"
            if status == "complete"
            else "fx_reader_failed"
            if status == "failed"
            else "fx_reader_incomplete",
            operation_id=self.operation_id,
            stage="read",
            reason="cancelled"
            if cancelled
            else "failed"
            if status == "failed"
            else "incomplete"
            if status == "incomplete"
            else None,
            error=None if cancelled else error,
            rows=self.stream.summary.returned_rows if self.stream and self.stream.summary else 0,
            duration_ms=(time.monotonic() - self.started) * 1000,
        )

    def dataset_ref(self, *, revision_id: str, profile: BI5Profile) -> FXDatasetRef:
        self.check()
        fx._revision(revision_id)  # None/current/latest never reach the active resolver.
        if not isinstance(profile, BI5Profile):
            raise ValueError("invalid_fx_profile")
        manifest = fx._snapshot(self.root, self.db, revision_id)
        if not any(fx.load_profile(o["profile"]) == profile for o in manifest["objects"].values()):
            raise ValueError("fx_profile_unavailable")
        return FXDatasetRef(
            str(self.root),
            profile,
            revision_id,
            self.db.execute("SELECT sha256 FROM revisions WHERE id=?", [revision_id]).fetchone()[0],
        )

    def _manifest(self, ref: FXDatasetRef) -> dict[str, Any]:
        if not isinstance(ref, FXDatasetRef) or ref.root != str(self.root):
            raise ValueError("fx_ref_mismatch")
        if self.dataset_ref(revision_id=ref.revision_id, profile=ref.profile) != ref:
            raise ValueError("fx_ref_mismatch")
        return fx._snapshot(self.root, self.db, ref.revision_id)

    def iter_batches(
        self,
        ref: FXDatasetRef,
        range: TimeRange,
        columns: Sequence[str] = COLUMNS,
        *,
        null_time_policy: Literal["include-diagnostics"],
        batch_rows: int = 256,
        batch_bytes: int = MAX_BATCH_BYTES,
    ) -> FXBatchStream:
        self.check()
        columns = tuple(columns)
        if (
            not columns
            or len(set(columns)) != len(columns)
            or any(c not in COLUMNS for c in columns)
        ):
            raise ValueError("invalid_fx_columns")
        if type(batch_rows) is not int or not 1 <= batch_rows <= MAX_BATCH_ROWS:
            raise ValueError("invalid_fx_batch_rows")
        if type(batch_bytes) is not int or not 1 <= batch_bytes <= MAX_BATCH_BYTES:
            raise ValueError("invalid_fx_batch_bytes")
        if not isinstance(range, TimeRange) or null_time_policy != "include-diagnostics":
            raise ValueError("invalid_fx_range_or_diagnostics")
        if self.stream is not None or self.derived_stream is not None:
            raise ValueError("fx_one_stream_per_session")
        self.stream = FXBatchStream(self, ref, range, columns, batch_rows, batch_bytes)
        event("fx_reader_started", operation_id=self.operation_id, stage="read")
        return self.stream

    def iter_bars(
        self,
        ref: FXDatasetRef,
        request: "FXBarRequest",
        *,
        calendar: "Calendar",
        fixture_quality: "FXFixtureQuality | None" = None,
        batch_rows: int = 256,
        input_batch_rows: int = 256,
    ) -> "FXCompletedBarStream":
        from liqva.sdk_fx_bars import FXCompletedBarStream

        self.check()
        if self.stream is not None or self.derived_stream is not None:
            raise ValueError("fx_one_stream_per_session")
        self.derived_stream = FXCompletedBarStream(
            self, ref, request, calendar, fixture_quality, batch_rows, input_batch_rows
        )
        return self.derived_stream


@contextmanager
def open_fx_reader(
    root: Path,
    *,
    store: Store | None = None,
    owner_root: Path | None = None,
    control: Control | None = None,
    limits: FXReadLimits = FXReadLimits(),
) -> Iterator[FXResearchReader]:
    if not isinstance(limits, FXReadLimits):
        raise ValueError("invalid_fx_read_limits")
    control = control or Control()
    token = operation_id.set(str(uuid4()))
    try:
        with fx._session(root, store, owner_root, control, create=False, read_only=True) as (
            root,
            db,
        ):
            control.check()
            with fx._native(control) as native:
                reader = FXResearchReader(root, db, native, control, limits)
                try:
                    yield reader
                except BaseException as exc:
                    if reader.derived_stream is not None and reader.derived_stream.status not in (
                        "complete",
                        "failed",
                    ):
                        reader.derived_stream.status = "failed"
                    if reader.stream is not None and reader.stream.status not in (
                        "complete",
                        "failed",
                    ):
                        reader.stream.status = "failed"
                        reader.report("failed", exc)
                    raise
                finally:
                    try:
                        if reader.derived_stream is not None:
                            reader.derived_stream.close()
                        elif reader.stream is not None:
                            reader.stream.close()
                    finally:
                        reader.closed = True
    finally:
        operation_id.reset(token)
