"""Exact built-in research request. No executable or physical source registration."""

from dataclasses import asdict, dataclass
import json
import re
import sqlite3
from typing import Annotated, Any, ClassVar, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

from liqva.domain.completed_bars import BarRequest, QualityPolicy
from liqva.domain.dataset_ref import DatasetRef
from liqva.domain.event_study import StudyProtocol
from liqva.domain.features import (
    FX_STUDY_LAG_US,
    FX_STUDY_QUALITY,
    FX_STUDY_RELEASE,
    SWING_ALGORITHM,
    BarSeriesRef,
    FeatureSeriesRef,
    SwingSpec,
)
from liqva.domain.fvg import ALGORITHM as FVG_ALGORITHM, FvgDirection, FvgSeriesRef, FvgSpec
from liqva.domain.path_outcome import Barriers
from liqva.domain.v2 import BASE_TIMEFRAMES, NATIVE_TIMEFRAMES, TimeRange, digest

JOB_DDL = (
    "id TEXT PRIMARY KEY, request_key TEXT UNIQUE NOT NULL, body_json TEXT NOT NULL, "
    "state TEXT NOT NULL CHECK(state IN ('queued','running','cancel_requested','committing',"
    "'succeeded','failed','cancelled','interrupted')), stage TEXT NOT NULL, created_us INTEGER NOT NULL, "
    "updated_us INTEGER NOT NULL, error TEXT, run_id TEXT REFERENCES study_runs(id), "
    "CHECK((state='succeeded')=(run_id IS NOT NULL))"
)

MAX_BARS = 4096
MAX_NATIVE_BARS = 20_480
MAX_INPUT_BYTES = 8 * 1024**2
MAX_LINE = 16384
INPUT_VERSION = "study-worker-input-v1"


FXSeriesFamily = Literal["fx-m1-bid-v1", "fx-ticks-bid-v1"]
IntegerText = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]*)$")]


class PathParameters(BaseModel):
    """E3-pre: opt-in path outcomes; barriers in basis points of the start price."""

    model_config = ConfigDict(extra="forbid", strict=True)
    upper_bps: Annotated[IntegerText, Field(max_length=6)] | None = None
    lower_bps: Annotated[IntegerText, Field(max_length=6)] | None = None

    def barriers(self) -> Barriers:
        return Barriers(
            None if self.upper_bps is None else int(self.upper_bps),
            None if self.lower_bps is None else int(self.lower_bps),
        )


class StudyParameters(BaseModel):
    max_bars: ClassVar[int] = MAX_BARS
    path_outcomes: ClassVar[bool] = False
    # Synthetic/legacy bars stay on base widths; native crypto requests widen this.
    timeframes: ClassVar[tuple[int, ...]] = BASE_TIMEFRAMES
    model_config = ConfigDict(extra="forbid", strict=True)
    series_id: Annotated[str, Field(pattern=r"^s2_[0-9a-f]{64}$")]
    revision_id: Annotated[str, Field(pattern=r"^[0-9a-f-]{36}$")]
    manifest_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    start_us: IntegerText
    end_us: IntegerText
    timeframe_s: Literal["60", "300", "900", "3600", "14400", "86400"]
    horizons_us: Annotated[list[IntegerText], Field(min_length=1, max_length=8)]
    max_delay_us: IntegerText
    controls_us: Annotated[list[IntegerText], Field(max_length=256)]
    overlap: Literal["allow", "reject"]
    quality_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")] | None = None
    path: PathParameters | None = None
    baseline: StrictBool | None = None
    series_family: FXSeriesFamily | None = None
    required_features: (
        Annotated[list[Literal["volume", "delta", "cvd"]], Field(max_length=3)] | None
    ) = None

    @property
    def fx(self) -> bool:
        return self.series_family is not None

    @property
    def bounds(self) -> TimeRange:
        return TimeRange(int(self.start_us), int(self.end_us))

    def bar_count(self) -> int:
        if self.fx:
            from liqva.fx_m1 import buckets

            return len(buckets(self.bounds, int(self.timeframe_s)))
        return (self.bounds.end_us - self.bounds.start_us) // (int(self.timeframe_s) * 1_000_000)

    @model_validator(mode="after")
    def bounded(self) -> Self:
        from uuid import UUID

        if str(UUID(self.revision_id)) != self.revision_id:
            raise ValueError("revision_uuid")
        bounds = self.bounds
        if int(self.timeframe_s) not in self.timeframes:
            raise ValueError("study_timeframe")
        if "path" in self.model_fields_set and not self.path_outcomes:
            raise ValueError("study_path_unsupported")
        if "baseline" in self.model_fields_set and (
            not self.path_outcomes or self.baseline is not True
        ):
            raise ValueError("study_baseline_unsupported")
        if self.path is not None:
            self.path.barriers()  # invalid_barrier_bps
        step = int(self.timeframe_s) * 1_000_000
        if (self.fx and not self.path_outcomes) or (self.required_features and not self.fx):
            raise ValueError("study_feature_unsupported")
        if (not self.fx and (bounds.start_us % step or bounds.end_us % step)) or (
            self.bar_count() > self.max_bars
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

    def bar_request(self) -> BarRequest:
        bounds = self.bounds
        return BarRequest(bounds, int(self.timeframe_s), bounds.end_us, bounds.start_us, "none")

    def _bars(self, ref: DatasetRef, quality: QualityPolicy, variable: bool) -> BarSeriesRef:
        if self.fx:
            timeframe = int(self.timeframe_s)
            fields: dict[str, object] = {"profile": FX_STUDY_QUALITY, "timeframe_s": timeframe}
            if variable:
                fields["release_policy"] = FX_STUDY_RELEASE
            return BarSeriesRef(
                ref,
                timeframe,
                0 if variable else FX_STUDY_LAG_US,
                digest("bar-config2", fields),
                quality,
            )
        return BarSeriesRef.from_request(ref, self.bar_request(), quality)

    def _protocol(
        self,
        series: FeatureSeriesRef | FvgSeriesRef,
        bounds: TimeRange,
        fx_release_delays: tuple[tuple[int, int], ...] | None,
    ) -> StudyProtocol:
        return StudyProtocol(
            series,
            bounds,
            tuple(map(int, self.horizons_us)),
            int(self.max_delay_us),
            tuple(map(int, self.controls_us)),
            self.overlap,
            path_barriers=self.path.barriers() if self.path is not None else None,
            baseline=True if self.baseline else None,
            fx_release_delays=fx_release_delays,
        )


class StudyRequest(StudyParameters):
    left: Annotated[IntegerText, Field(max_length=3)]
    right: Annotated[IntegerText, Field(max_length=3)]
    side: Literal["high", "low"]

    @model_validator(mode="after")
    def swing_window(self) -> Self:
        if not 1 <= int(self.left) <= 128 or not 1 <= int(self.right) <= 128:
            raise ValueError("study_bounds")
        return self

    def protocol(
        self,
        ref: DatasetRef,
        quality: QualityPolicy,
        fx_release_delays: tuple[tuple[int, int], ...] | None = None,
    ) -> StudyProtocol:
        return self._protocol(
            FeatureSeriesRef(
                self._bars(ref, quality, fx_release_delays is not None),
                SwingSpec(int(self.timeframe_s), int(self.left), int(self.right), self.side),
            ),
            self.bounds,
            fx_release_delays,
        )


class StreamedStudyRequest(StudyRequest):
    max_bars: ClassVar[int] = MAX_NATIVE_BARS
    path_outcomes: ClassVar[bool] = True
    timeframes: ClassVar[tuple[int, ...]] = NATIVE_TIMEFRAMES


class FvgStudyRequest(StudyParameters):
    max_bars: ClassVar[int] = MAX_NATIVE_BARS
    path_outcomes: ClassVar[bool] = True
    timeframes: ClassVar[tuple[int, ...]] = NATIVE_TIMEFRAMES
    rule: Literal["strict-three-candle-fvg-v1"]
    direction: FvgDirection

    def protocol(
        self,
        ref: DatasetRef,
        quality: QualityPolicy,
        fx_release_delays: tuple[tuple[int, int], ...] | None = None,
    ) -> StudyProtocol:
        return self._protocol(
            FvgSeriesRef(
                self._bars(ref, quality, fx_release_delays is not None),
                FvgSpec(int(self.timeframe_s), self.direction, self.rule),
            ),
            self.bounds,
            fx_release_delays,
        )


# The HTTP body union is static for OpenAPI; add a new rule's request model here too.
NativeStudyRequest = StreamedStudyRequest | FvgStudyRequest
NATIVE_STREAM_JOB = "native-streamed-study-job-v1"
NATIVE_FVG_STREAM_JOB = "native-fvg-streamed-study-job-v1"
NATIVE_INPUT_VERSION = "native-study-stream-worker-input-v1"
NATIVE_FVG_INPUT_VERSION = "native-fvg-study-stream-worker-input-v1"


@dataclass(frozen=True)
class StudyRule:
    """Frozen wire identities of one native streamed detector rule.

    Version strings bind persisted jobs and staged worker inputs to the rule; they never
    change for an existing rule. `source_files` must be in every run's retained source.
    """

    algorithm: str
    request: type[StreamedStudyRequest] | type[FvgStudyRequest]
    job_version: str
    input_version: str
    source_files: tuple[str, ...] = ()


STUDY_RULES = (
    StudyRule(SWING_ALGORITHM, StreamedStudyRequest, NATIVE_STREAM_JOB, NATIVE_INPUT_VERSION),
    StudyRule(
        FVG_ALGORITHM,
        FvgStudyRequest,
        NATIVE_FVG_STREAM_JOB,
        NATIVE_FVG_INPUT_VERSION,
        ("backend/liqva/domain/fvg.py",),
    ),
)


def study_rule(
    *, algorithm: object = None, job_version: object = None, input_version: object = None
) -> StudyRule:
    """Exactly one selector; an unregistered value raises ValueError."""
    for rule in STUDY_RULES:
        if (algorithm, job_version, input_version) in (
            (rule.algorithm, None, None),
            (None, rule.job_version, None),
            (None, None, rule.input_version),
        ):
            return rule
    raise ValueError("unknown_study_rule")


def request_rule(study: NativeStudyRequest) -> StudyRule:
    return next(rule for rule in STUDY_RULES if type(study) is rule.request)


STREAM_JOB = "streamed-study-job-v1"
MAX_JOBS = 512
# LQA-03 (PO 20.12.2026, option A): a full ledger first drops terminal jobs that never
# produced a run and are older than this; jobs with runs are lineage and always stay.
JOB_RETENTION_US = 30 * 86_400_000_000
PRUNABLE_JOBS = (
    "FROM study_jobs WHERE run_id IS NULL AND state IN ('failed','cancelled','interrupted') "
    "AND updated_us < ?"
)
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


@dataclass(frozen=True)
class NativeStreamJob:
    study: NativeStudyRequest
    protocol_id: str
    input_ref_id: str
    source_sha256: str
    batch: ClassVar[int] = 256

    def payload(self) -> dict[str, object]:
        return {
            "version": request_rule(self.study).job_version,
            "study": self.study.model_dump(exclude_unset=True),
            "protocol_id": self.protocol_id,
            "input_ref_id": self.input_ref_id,
            "source_sha256": self.source_sha256,
        }

    @classmethod
    def parse(cls, value: dict[str, Any]) -> "NativeStreamJob":
        if set(value) != {"version", "study", "protocol_id", "input_ref_id", "source_sha256"}:
            raise ValueError("study_native_job_format")
        try:
            rule = study_rule(job_version=value["version"])
        except ValueError:
            raise ValueError("study_native_job_format") from None
        study: NativeStudyRequest = rule.request.model_validate(value["study"])
        if study.quality_sha256 is None or any(
            not isinstance(value[k], str) or re.fullmatch(pattern, value[k]) is None
            for k, pattern in (
                ("protocol_id", r"study-protocol_[0-9a-f]{64}"),
                ("input_ref_id", r"study-input_[0-9a-f]{64}"),
                ("source_sha256", r"[0-9a-f]{64}"),
            )
        ):
            raise ValueError("study_native_job_refs")
        return cls(study, value["protocol_id"], value["input_ref_id"], value["source_sha256"])

    @property
    def size(self) -> int:
        return self.study.bar_count()


StreamRequest = StreamJob | NativeStreamJob


def parse_stream_request(value: dict[str, Any]) -> StreamRequest:
    version = value.get("version")
    if version is not None and not isinstance(version, str):
        raise ValueError("study_stream_job_version")  # LQA-R2-07: never an unhashable TypeError.
    if version in {rule.job_version for rule in STUDY_RULES}:
        return NativeStreamJob.parse(value)
    return StreamJob.parse(value)


def persisted_request(raw: object) -> StreamRequest | None:
    from liqva.storage import canonical

    if not isinstance(raw, str) or len(raw) > MAX_JOB_BODY:
        raise ValueError("study_job_body_limit")
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("study_job_body")
    if not set(value) & {
        "version",
        "fixture",
        "study",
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
    return parse_stream_request(value)


def checked_job(
    raw: object, state: str, stage: str, error: str | None, run_id: str | None, fmt: int | None
) -> StreamRequest | None:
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


def streamed_links(db: sqlite3.Connection) -> dict[str, tuple[str, StreamRequest, str]]:
    """Validate the bounded ledger and return one expected streamed link per run."""
    links: dict[str, tuple[str, StreamRequest, str]] = {}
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
