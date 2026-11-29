"""Additive metadata-only contract; independent of legacy-facing v2 DTOs."""

from typing import Any, Generic, Literal, TypeVar

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse
from pydantic import Field, ValidationError

from liqva.api.contracts import ErrorResponse, IntegerText, StrictModel
from liqva.api.v2 import V2InstrumentDTO
from liqva.native_metadata import MAX_PAGE, MetadataError


class NativeNumeric(StrictModel):
    id: str
    price_scale: IntegerText
    qty_scale: IntegerText
    precision: IntegerText


class NativeIdentity(StrictModel):
    identity_version: Literal["series-v2"]
    instrument: V2InstrumentDTO
    event_kind: Literal["agg_trade"]
    feed: Literal["agg"]
    source_profile: Literal["vision_archive"]
    source_profile_version: str
    time_profile: str
    numeric_profile: NativeNumeric
    instrument_spec_version: str
    normalizer_version: str
    schema_version: Literal["v2"]


class NativeWriter(StrictModel):
    id: str
    storage_schema: dict[str, str] = Field(alias="schema")
    compression: Literal["ZSTD"]
    level: IntegerText
    row_group_size: IntegerText
    ordering: list[str]


class NativePartition(StrictModel):
    path: str
    sha256: str
    semantic_sha256: str
    rows: IntegerText
    coverage: Literal["unknown"]
    reasons: list[str]


class NativeSource(StrictModel):
    sha256: str
    profile: str
    variant: Literal["header", "no-header"]
    period: str
    range_start_us: IntegerText
    range_end_us: IntegerText
    series_id: str
    qualification: Literal["synthetic-tested-real-source-pending"]


class NativeManifest(StrictModel):
    version: Literal["crypto-snapshot-v2"]
    revision_id: str
    series_id: str
    identity: NativeIdentity
    writer: NativeWriter
    partitions: dict[str, NativePartition]
    sources: dict[str, NativeSource]
    coverage: Literal["unknown"]
    unobserved_days: Literal["unknown-not-zero"]
    availability: Literal["latest-final-not-point-in-time"]
    observed_at_us: IntegerText


class NativeAvailability(StrictModel):
    metadata: Literal["readable"]
    manifest_file: Literal["matches_metadata"]
    artifacts: Literal["not_checked"]
    integrity: Literal["not_checked"]
    rerun: Literal["unknown"]


class NativeDataset(StrictModel):
    instrument_id: str
    manifest_sha256: str
    manifest: NativeManifest
    availability: NativeAvailability
    capabilities: list[Literal["metadata_only"]]


class NativePin(StrictModel):
    version: Literal["dataset-pin-v1"]
    pin_id: str
    series_id: str
    revision_id: str
    manifest_sha256: str
    created_at_us: IntegerText


class NativeResolvedPin(StrictModel):
    pin: NativePin
    dataset: NativeDataset


class NativeStatus(StrictModel):
    state: Literal["unconfigured", "unavailable", "corrupt", "metadata_readable"]
    reason: str


T = TypeVar("T")


class NativePage(StrictModel, Generic[T]):
    items: list[T]
    next_after: str | None


class NativeMeta(StrictModel):
    request_id: str
    truncated: Literal[False]
    contract_version: Literal["native-metadata-v1"]


class NativeEnvelope(StrictModel, Generic[T]):
    data: T
    meta: NativeMeta


def install(application: FastAPI) -> None:
    from liqva.api import envelope, error_response, query_fields

    # Native-only status codes do not alter the frozen v1 OpenAPI responses.
    unavailable_response: dict[int | str, dict[str, Any]] = {503: {"model": ErrorResponse}}

    @application.exception_handler(MetadataError)
    async def metadata_error(request: Request, exc: MetadataError) -> JSONResponse:
        return error_response(request, exc.code, exc.status)

    def reply(request: Request, model: type[T], value: object) -> dict[str, object]:
        # Stored metadata corruption is an explicit error, never an output-validation 500.
        try:
            assert issubclass(model, StrictModel)
            data = model.model_validate(value).model_dump(by_alias=True)
        except ValidationError:
            raise MetadataError("native_metadata_corrupt", 409) from None
        return envelope(request, data, contract_version="native-metadata-v1")

    @application.get("/api/v2/native/status", response_model=NativeEnvelope[NativeStatus])
    def status(request: Request) -> dict[str, object]:
        query_fields(request, set())
        return reply(request, NativeStatus, request.app.state.native_metadata.status())

    @application.get(
        "/api/v2/native/datasets",
        response_model=NativeEnvelope[NativePage[NativeDataset]],
        responses=unavailable_response,
    )
    def datasets(
        request: Request, after: str = "", limit: int = Query(default=20, ge=1, le=MAX_PAGE)
    ) -> dict[str, object]:
        query_fields(request, {"after", "limit"})
        return reply(
            request,
            NativePage[NativeDataset],
            request.app.state.native_metadata.datasets(after, limit),
        )

    @application.get(
        "/api/v2/native/datasets/{series_id}/revisions/{revision_id}",
        response_model=NativeEnvelope[NativeDataset],
        responses=unavailable_response,
    )
    def revision(request: Request, series_id: str, revision_id: str) -> dict[str, object]:
        query_fields(request, set())
        return reply(
            request,
            NativeDataset,
            request.app.state.native_metadata.revision(series_id, revision_id),
        )

    @application.get(
        "/api/v2/native/pins",
        response_model=NativeEnvelope[NativePage[NativePin]],
        responses=unavailable_response,
    )
    def pins(
        request: Request, after: str = "", limit: int = Query(default=20, ge=1, le=MAX_PAGE)
    ) -> dict[str, object]:
        query_fields(request, {"after", "limit"})
        return reply(
            request, NativePage[NativePin], request.app.state.native_metadata.pins(after, limit)
        )

    @application.get(
        "/api/v2/native/pins/{pin_id}",
        response_model=NativeEnvelope[NativeResolvedPin],
        responses=unavailable_response,
    )
    def pin(request: Request, pin_id: str) -> dict[str, object]:
        query_fields(request, set())
        return reply(request, NativeResolvedPin, request.app.state.native_metadata.pin(pin_id))
