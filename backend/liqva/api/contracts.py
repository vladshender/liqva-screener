"""Strict M1 HTTP contracts; exact quantities never use JSON numbers."""

from typing import Annotated, Generic, Literal, TypeVar
from uuid import UUID
from pydantic import BaseModel, ConfigDict, Field, StrictStr

DecimalText = Annotated[str, Field(pattern=r"^-?[0-9]+\.[0-9]+$")]
IntegerText = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]*)$")]


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class Bootstrap(StrictModel):
    startup_token: Annotated[StrictStr, Field(min_length=32, max_length=128)]


class ImportRequest(StrictModel):
    source_file_ids: Annotated[list[StrictStr], Field(min_length=1, max_length=1)]
    market: Literal["spot", "usd_m_perpetual"]
    feed: Literal["raw", "agg"]
    normalizer_version: Literal["v1"]


class Empty(StrictModel):
    pass


class Quality(StrictModel):
    coverage: Literal["complete", "recovered", "unknown", "excluded"]
    lifecycle: Literal["final"] = "final"
    integrity: Literal["ok"] = "ok"
    baseline: Literal["not_enabled"] = "not_enabled"


class E1(StrictModel):
    value: None = None
    reason: Literal["not_enabled"] = "not_enabled"


class BarResponse(StrictModel):
    start_us: IntegerText
    end_us: IntegerText
    open: DecimalText | None
    high: DecimalText | None
    low: DecimalText | None
    close: DecimalText | None
    buy_base: DecimalText | None
    sell_base: DecimalText | None
    volume_base: DecimalText | None
    delta_base: DecimalText | None
    quote_volume: DecimalText | None
    delta_percent: DecimalText | None
    cvd_base: DecimalText | None
    execution_count: IntegerText | None
    aggregate_event_count: IntegerText | None
    segment_id: str | None
    anchor_us: IntegerText
    partial_start: bool
    unavailable_reason: str | None
    quality_reasons: list[str]
    quality: Quality
    e1: E1


class Meta(StrictModel):
    request_id: str
    series_id: str | None = None
    revision_id: str | None = None
    config_hash: str | None = None
    next_cursor: str | None = None
    truncated: bool = False
    quality_summary: dict[str, int] | None = None


T = TypeVar("T")


class Envelope(BaseModel, Generic[T]):
    data: T
    meta: Meta


class JobResponse(StrictModel):
    job_id: str
    state: Literal[
        "queued",
        "running",
        "validating",
        "committing",
        "succeeded",
        "failed",
        "cancelled",
        "interrupted",
    ]
    phase: str
    progress_rows: IntegerText
    total_estimate: None = None
    error_code: str | None
    revision_id: str | None
    created_at_us: IntegerText
    heartbeat_us: IntegerText
    cancellation_requested: bool


class SourceResponse(StrictModel):
    file_id: str
    name: str
    size: IntegerText
    sha256: str
    schema_id: str
    market: Literal["spot", "usd_m_perpetual"]
    feed: Literal["raw", "agg"]
    source_profile: Literal["vision_archive", "synthetic_fixture"]
    date: str
    status: Literal["registered"] = "registered"
    validation_method: str


class SeriesResponse(StrictModel):
    series_id: str
    revision_id: str
    market: Literal["spot", "usd_m_perpetual"]
    feed: Literal["raw", "agg"]
    source_profile: Literal["vision_archive", "synthetic_fixture"]
    metadata_version: str
    normalizer_version: str
    symbol: Literal["BTCUSDT"] = "BTCUSDT"
    base: Literal["BTC"] = "BTC"
    quote: Literal["USDT"] = "USDT"
    from_us: IntegerText
    to_us: IntegerText
    date_count: int
    available: bool
    rights_policy: Literal["research_only"] = "research_only"
    validation_methods: list[str] = Field(default_factory=list)
    observed_at_us: IntegerText | None = None


class ErrorDetail(StrictModel):
    code: str
    message: str
    details: list[dict[str, str]]
    request_id: str


class PairResponse(StrictModel):
    start_us: IntegerText
    end_us: IntegerText
    spot: BarResponse
    perp: BarResponse
    shared_coverage: Literal["complete", "recovered", "unknown", "excluded"]
    opposite_delta: bool | None


class PairMeta(Meta):
    spot_series_id: str
    perp_series_id: str
    spot_revision_id: str
    perp_revision_id: str
    spot_config_hash: str
    perp_config_hash: str
    mask_version: str


class PairEnvelope(StrictModel):
    data: list[PairResponse]
    meta: PairMeta


class ErrorResponse(StrictModel):
    error: ErrorDetail


def opaque(value: str) -> str:
    if str(UUID(value)) != value:
        raise ValueError("invalid_uuid")
    return value
