"""Completed native crypto bars under the existing SDK reader reservation."""

from collections.abc import Generator, Iterator
from dataclasses import asdict
from typing import TYPE_CHECKING, Literal

from liqva.domain import integer_value
from liqva.domain.completed_bars import (
    ALGORITHM,
    NATIVE_QUALITY,
    BarRequest,
    CompletedBar,
    QualityPolicy,
    iter_completed_bars,
)
from liqva.domain.indicators import FACT
from liqva.domain.v2 import digest
from liqva.sdk import MAX_BATCH_BYTES, MAX_BATCH_ROWS
from liqva.storage import canonical

if TYPE_CHECKING:
    from liqva.sdk import BatchStream, DatasetRef, ResearchReader

BAR_COLUMNS = ("trade_time_us", "source_event_id", "price", "qty_base", "buyer_is_maker")


class CompletedBarStream:
    def __init__(
        self,
        reader: "ResearchReader",
        ref: "DatasetRef",
        request: BarRequest,
        *,
        quality_policy: str,
        batch_rows: int,
        input_batch_rows: int,
    ) -> None:
        if quality_policy != NATIVE_QUALITY:
            raise ValueError("native_bar_quality_override_forbidden")
        if any(
            type(n) is not int or not 1 <= n <= MAX_BATCH_ROWS
            for n in (batch_rows, input_batch_rows)
        ):
            raise ValueError("invalid_bar_batch_rows")
        if not isinstance(request, BarRequest):
            raise ValueError("invalid_bar_request")
        if reader.stream is not None or reader.derived_stream is not None:
            raise ValueError("sdk_one_stream_per_session")
        reader._manifest(ref)
        proof = reader.source_evidence(ref, request.scan_range or request.range)
        self.quality = proof.quality if proof else QualityPolicy(NATIVE_QUALITY)
        self._quality_sha256 = proof.quality_sha256 if proof else None
        self.effective_ref = proof.effective_ref(ref) if proof else ref
        self.source_admission = proof.admission_payload() if proof else None
        self.reader, self.ref, self.request, self.batch_rows = reader, ref, request, batch_rows
        self.status: Literal["pending", "streaming", "complete", "incomplete", "failed"] = "pending"
        self.input: BatchStream | None = None
        if request.scan_range is not None:
            self.input = reader.iter_batches(
                ref, request.scan_range, BAR_COLUMNS, batch_rows=input_batch_rows
            )
        self.provenance_json = canonical(
            {
                "input_ref": asdict(self.effective_ref),
                "algorithm": ALGORITHM,
                "request": request.payload(),
                **({"source_admission": self.source_admission} if proof else {}),
                "quality_policy": self.quality.profile_id,
                "coverage": "published-source-complete" if proof else "unknown",
                "historical_available_at": "missing",
                "availability": "latest-final-not-point-in-time",
                "availability_semantics": "algorithm-close-plus-lag-only",
                "integrity_scope": "selected-artifacts-only",
                "delta_percent_profile": "decimal100-half-even-scale12-v1",
            }
        )
        self._rows = self._iterate()

    def __iter__(self) -> "CompletedBarStream":
        return self

    def __next__(self) -> tuple[CompletedBar, ...]:
        try:
            self.reader.check()
            return next(self._rows)
        except StopIteration:
            raise
        except BaseException:
            self.status = "failed"
            raise

    def _facts(self) -> Iterator[FACT]:
        if self.input is None:
            return
        for batch in self.input:
            for time_us, event_id, price, qty, maker in batch:
                yield time_us, integer_value(format(event_id, "f")), price, qty, maker
        if self.input.status != "complete":
            raise ValueError("incomplete_bar_input")

    def _iterate(self) -> Generator[tuple[CompletedBar, ...], None, None]:
        self.status = "streaming"
        batch: list[CompletedBar] = []
        size = 0
        for bar in iter_completed_bars(
            self._facts(),
            self.request,
            self.quality,
            input_scope=digest("bars-input2", asdict(self.effective_ref)),
            check=self.reader.check,
        ):
            size += len(canonical(bar.payload()).encode())
            if size > MAX_BATCH_BYTES:
                raise ValueError("sdk_bar_batch_byte_limit")
            batch.append(bar)
            if len(batch) == self.batch_rows:
                yield tuple(batch)
                batch, size = [], 0
        if self.input is not None and self.input.status != "complete":
            raise ValueError("incomplete_bar_input")
        self.reader.check()
        proof = self.reader.source_evidence(self.ref, self.request.scan_range or self.request.range)
        if (proof.quality_sha256 if proof else None) != self._quality_sha256:
            raise ValueError("bar_evidence_changed")
        if batch:
            yield tuple(batch)
        self.status = "complete"

    def close(self) -> None:
        self._rows.close()
        if self.status not in ("complete", "failed"):
            self.status = "incomplete"
