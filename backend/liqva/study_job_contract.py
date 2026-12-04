"""Exact built-in research request. No executable or physical source registration."""

from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

from liqva.domain.v2 import TimeRange

JOB_DDL = (
    "id TEXT PRIMARY KEY, request_key TEXT UNIQUE NOT NULL, body_json TEXT NOT NULL, "
    "state TEXT NOT NULL CHECK(state IN ('queued','running','cancel_requested','committing',"
    "'succeeded','failed','cancelled','interrupted')), stage TEXT NOT NULL, created_us INTEGER NOT NULL, "
    "updated_us INTEGER NOT NULL, error TEXT, run_id TEXT REFERENCES study_runs(id), "
    "CHECK((state='succeeded')=(run_id IS NOT NULL))"
)

MAX_BARS = 4096
MAX_INPUT_BYTES = 8 * 1024**2
MAX_LINE = 16384
INPUT_VERSION = "study-worker-input-v1"


IntegerText = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]*)$")]


class StudyRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    series_id: Annotated[str, Field(pattern=r"^s2_[0-9a-f]{64}$")]
    revision_id: Annotated[str, Field(pattern=r"^[0-9a-f-]{36}$")]
    manifest_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    start_us: IntegerText
    end_us: IntegerText
    timeframe_s: Literal["60", "300", "900"]
    left: Annotated[IntegerText, Field(max_length=3)]
    right: Annotated[IntegerText, Field(max_length=3)]
    side: Literal["high", "low"]
    horizons_us: Annotated[list[IntegerText], Field(min_length=1, max_length=8)]
    max_delay_us: IntegerText
    controls_us: Annotated[list[IntegerText], Field(max_length=256)]
    overlap: Literal["allow", "reject"]
    quality_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None = None

    @model_validator(mode="after")
    def bounded(self) -> Self:
        from uuid import UUID

        if str(UUID(self.revision_id)) != self.revision_id:
            raise ValueError("revision_uuid")
        bounds = TimeRange(int(self.start_us), int(self.end_us))
        step = int(self.timeframe_s) * 1_000_000
        if (
            bounds.start_us % step
            or bounds.end_us % step
            or (bounds.end_us - bounds.start_us) // step > MAX_BARS
            or not 1 <= int(self.left) <= 128
            or not 1 <= int(self.right) <= 128
        ):
            raise ValueError("study_bounds")
        horizons = tuple(map(int, self.horizons_us))
        controls = tuple(map(int, self.controls_us))
        if (
            tuple(sorted(set(horizons))) != horizons
            or any(not 0 < h <= bounds.end_us - bounds.start_us for h in horizons)
            or not 0 <= int(self.max_delay_us) <= step
            or tuple(sorted(set(controls))) != controls
            or any(not bounds.contains(t) for t in controls)
        ):
            raise ValueError("study_protocol_bounds")
        return self
