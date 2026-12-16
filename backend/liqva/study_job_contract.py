"""Exact built-in research request. No executable or physical source registration."""

from dataclasses import asdict, dataclass
import json
import re
import sqlite3
from typing import Annotated, Any, Literal, Self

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


STREAM_JOB = "streamed-study-job-v1"
MAX_JOBS = 512
MAX_JOB_BODY = 16 * 1024
ACTIVE = {"queued", "running", "cancel_requested", "committing"}
TERMINAL = {"succeeded", "failed", "cancelled", "interrupted"}


@dataclass(frozen=True)
class StreamJob:
    size: int
    batch: int
    protocol_id: str
    input_ref_id: str
    source_sha256: str

    @classmethod
    def prepare(cls, size: int, batch: int, source_sha256: str) -> "StreamJob":
        from liqva.study_fixture import transport_inputs
        from liqva.study_stream_transport import batch_size

        protocol, _, _ = transport_inputs(size)
        return cls(
            size, batch_size(batch), protocol.protocol_id, protocol.input_ref_id, source_sha256
        )

    def payload(self) -> dict[str, object]:
        from liqva.study_fixture import TRANSPORT_FIXTURE

        return {"version": STREAM_JOB, "fixture": TRANSPORT_FIXTURE, **asdict(self)}

    @classmethod
    def parse(cls, value: dict[str, Any]) -> "StreamJob":
        sha = value.get("source_sha256")
        if not isinstance(sha, str) or re.fullmatch(r"[0-9a-f]{64}", sha) is None:
            raise ValueError("study_stream_job_source")
        size, batch = value.get("size"), value.get("batch")
        if type(size) is not int or type(batch) is not int:
            raise ValueError("study_stream_job_size_or_batch")
        job = cls.prepare(size, batch, sha)
        if value != job.payload():
            raise ValueError("study_stream_job_version_or_refs")
        return job


def persisted_request(raw: object) -> StreamJob | None:
    from liqva.storage import canonical

    if not isinstance(raw, str) or len(raw) > MAX_JOB_BODY:
        raise ValueError("study_job_body_limit")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("study_job_body")
    if not set(value) & {
        "version",
        "fixture",
        "size",
        "batch",
        "protocol_id",
        "input_ref_id",
        "source_sha256",
    }:
        # Earlier ledgers carry an untagged opaque v1 body. Never migrate it.
        return None
    if canonical(value) != raw:
        raise ValueError("study_stream_job_body")
    return StreamJob.parse(value)


def checked_job(
    raw: object, state: str, stage: str, error: str | None, run_id: str | None, fmt: int | None
) -> StreamJob | None:
    request = persisted_request(raw)
    if state not in ACTIVE | TERMINAL or (state == "succeeded") != (run_id is not None):
        raise ValueError("study_job_state")
    if run_id is not None and fmt != (2 if request else 1):
        raise ValueError("study_job_result_format")
    if request is not None:
        if error is not None and (not isinstance(error, str) or not error):
            raise ValueError("study_stream_job_state")
        stages = {"running", "preparing", "worker", "validating"} if state == "running" else {state}
        if stage not in stages or (error is None) != (state in ACTIVE or state == "succeeded"):
            raise ValueError("study_stream_job_state")
    return request


def streamed_links(db: sqlite3.Connection) -> dict[str, tuple[str, StreamJob, str]]:
    """Validate the bounded ledger and return one expected streamed link per run."""
    links: dict[str, tuple[str, StreamJob, str]] = {}
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='study_jobs'"
    ).fetchone():
        return links
    for count, row in enumerate(
        db.execute(
            "SELECT j.id, CASE WHEN length(CAST(j.body_json AS BLOB)) <= ? THEN j.body_json END,"
            " j.state,j.stage,j.error,j.run_id,r.format,r.manifest_sha256 FROM study_jobs j"
            " LEFT JOIN study_runs r ON r.id=j.run_id",
            (MAX_JOB_BODY,),
        ),
        1,
    ):
        if count > MAX_JOBS:
            raise ValueError("study_job_limit")
        identifier, raw, state, stage, error, run_id, fmt, manifest_hash = row
        request = checked_job(raw, state, stage, error, run_id, fmt)
        if request is not None and run_id is not None:
            if run_id in links:
                raise ValueError("study_stream_job_duplicate_run")
            links[run_id] = (identifier, request, manifest_hash)
    return links
