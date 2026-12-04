"""Strict swing stream composed under the existing native reader lifetime."""

from collections.abc import Generator, Iterator
from dataclasses import asdict
import json
from typing import TYPE_CHECKING, Literal

from liqva.domain.completed_bars import BarRequest
from liqva.domain.features import (
    BarRecord,
    BarSeriesRef,
    FeatureResult,
    FeatureSeriesRef,
    SwingSpec,
    iter_swings,
)
from liqva.sdk import MAX_BATCH_BYTES, MAX_BATCH_ROWS
from liqva.storage import canonical

if TYPE_CHECKING:
    from liqva.sdk import DatasetRef, ResearchReader


class SwingStream:
    def __init__(
        self,
        reader: "ResearchReader",
        ref: "DatasetRef",
        request: BarRequest,
        spec: SwingSpec,
        *,
        quality_policy: str,
        batch_rows: int,
        input_batch_rows: int,
    ) -> None:
        if not isinstance(spec, SwingSpec) or not isinstance(request, BarRequest):
            raise ValueError("invalid_swing_request")
        if spec.timeframe_s != request.timeframe_s:
            raise ValueError("feature_timeframe_mismatch")
        if type(batch_rows) is not int or not 1 <= batch_rows <= MAX_BATCH_ROWS:
            raise ValueError("invalid_feature_batch_rows")
        self.reader, self.batch_rows = reader, batch_rows
        self.status: Literal["pending", "streaming", "complete", "incomplete", "failed"] = "pending"
        self.input = reader.iter_bars(
            ref,
            request,
            quality_policy=quality_policy,
            batch_rows=input_batch_rows,
            input_batch_rows=input_batch_rows,
        )
        self.series = FeatureSeriesRef(
            BarSeriesRef.from_request(self.input.effective_ref, request, self.input.quality), spec
        )
        provenance = json.loads(self.input.provenance_json)
        provenance["bar_algorithm"] = provenance["algorithm"]
        provenance["algorithm"] = spec.algorithm
        provenance["feature_config_id"] = spec.config_id
        provenance["feature_spec"] = asdict(spec)
        self.provenance_json = canonical(provenance)
        self._rows = self._iterate()

    def __iter__(self) -> "SwingStream":
        return self

    def __next__(self) -> tuple[FeatureResult, ...]:
        try:
            self.reader.check()
            return next(self._rows)
        except StopIteration:
            raise
        except BaseException:
            self.status = "failed"
            raise

    def _bars(self) -> Iterator[BarRecord]:
        for batch in self.input:
            for bar in batch:
                yield BarRecord(self.series.bars, bar)
        if self.input.status != "complete":
            raise ValueError("incomplete_swing_input")

    def _iterate(self) -> Generator[tuple[FeatureResult, ...], None, None]:
        self.status = "streaming"
        batch: list[FeatureResult] = []
        size = 0
        for result in iter_swings(self._bars(), self.series, check=self.reader.check):
            row_size = len(canonical(result.payload()).encode())
            if row_size > MAX_BATCH_BYTES:
                raise ValueError("sdk_feature_batch_byte_limit")
            if batch and size + row_size > MAX_BATCH_BYTES:
                yield tuple(batch)
                batch, size = [], 0
            batch.append(result)
            size += row_size
            if len(batch) == self.batch_rows:
                yield tuple(batch)
                batch, size = [], 0
        if self.input.status != "complete":
            raise ValueError("incomplete_swing_input")
        self.reader.check()
        if batch:
            yield tuple(batch)
        self.status = "complete"

    def close(self) -> None:
        try:
            self._rows.close()
        finally:
            self.input.close()
            if self.status not in ("complete", "failed"):
                self.status = "incomplete"
