"""Versioned local Research API for streamed studies and verified outcome pages."""

import json
import re
import sqlite3
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Header, Query, Request
from pydantic import Field
from starlette.responses import JSONResponse

from liqva import fx_study
from liqva.api import error_response, query_fields, require_uuid
from liqva.api.contracts import Empty, Envelope, ErrorResponse, IntegerText, StrictModel
from liqva.api.research import Job, result, service
from liqva.domain.event_study import MAX_HORIZONS, MAX_STREAM_ANCHORS, MAX_STREAM_RESULTS
from liqva.domain.study_statistics import STATISTICS_PROFILE
from liqva.services import statistics_cache
from liqva.storage import StorageError
from liqva.study_artifact import FORMAT, MAX_PAGE_BYTES, MAX_PAGE_ROWS, PageCursor
from liqva.study_history import MAX_RUNS, NATIVE_STREAM_EXECUTOR, StudyHistory
from liqva.study_job_contract import FXSeriesFamily, MAX_NATIVE_BARS, NativeStudyRequest

router = APIRouter(prefix="/api/v2/research/streamed", responses={503: {"model": ErrorResponse}})
Mode = Literal["native", "synthetic"]
CURSOR = re.compile(rf"({FORMAT}_[0-9a-f]{{64}}):(0|[1-9][0-9]{{0,3}})")


class StreamedJob(Job):
    mode: Mode


class StreamedPreflight(StrictModel):
    available: bool
    reason: str | None
    quality_sha256: str | None = None
    source_record_sha256: str | None = None
    protocol_id: str | None = None
    input_ref_id: str | None = None
    mode: Literal["native"] = "native"
    quality_scope: Literal["published-source-complete", "fx-session-bar-coverage"] | None = None
    availability: Literal[
        "latest-final-not-point-in-time", "fx-completed-bars-with-release-lag"
    ] = "latest-final-not-point-in-time"
    max_bars: int = MAX_NATIVE_BARS
    message: str | None = None
    fx_evidence: dict[str, Any] | None = None


class FxCoverage(StrictModel):
    start_us: IntegerText
    end_us: IntegerText
    loaded_minutes: IntegerText
    observed_minutes: IntegerText


class FxSeries(StrictModel):
    series_family: FXSeriesFamily
    series_id: str
    revision_id: str
    manifest_sha256: str
    profile: dict[str, Any]
    coverage: FxCoverage
    volume_unavailable_reason: Literal["fx_quote_bars_no_executed_volume"]


class FxSeriesList(StrictModel):
    series: list[FxSeries]


class RunSummary(StrictModel):
    market: Literal["fx", "crypto"]
    symbol: Annotated[str, Field(pattern=r"^[A-Z]{6,12}$")]
    instrument_market: Literal["forex", "spot", "usd_m_perpetual"]
    timeframe_s: IntegerText
    series_family: FXSeriesFamily | None
    rule: Literal["high", "low", "bullish", "bearish"]
    start_us: IntegerText
    end_us: IntegerText
    horizons_us: Annotated[list[IntegerText], Field(min_length=1, max_length=MAX_HORIZONS)]


class Run(StrictModel):
    id: str
    created_us: str
    parent_id: str | None
    mode: Mode
    artifact_id: str
    artifact_manifest_sha256: str
    artifact_content_sha256: str
    summary: RunSummary | None


class Runs(StrictModel):
    runs: list[Run]
    next_after: str | None


class Detail(StrictModel):
    record: Run
    protocol: dict[str, Any]
    protocol_id: str
    input_ref_id: str
    outcome_count: int
    summaries: list[dict[str, Any]]
    algorithm: str
    numeric_profile: str
    availability: str
    interpretation: Literal["descriptive-price-return"] = "descriptive-price-return"
    executor: str | None
    quality_scope: str
    source_record_sha256: str | None
    prepared_bars_sha256: str | None
    fx_evidence: dict[str, Any] | None = None


class Page(StrictModel):
    artifact_id: str
    outcome_count: int
    offset: int
    rows: list[dict[str, Any]]
    next_cursor: str | None
    content_bytes: int


RatioText = Annotated[str, Field(pattern=r"^-?(0|[1-9][0-9]{0,37})\.[0-9]{12}$")]
ShareText = Annotated[str, Field(pattern=r"^(0\.[0-9]{12}|1\.000000000000)$")]
CellCount = Annotated[int, Field(ge=0, le=MAX_STREAM_ANCHORS)]
SampleSize = Annotated[int, Field(ge=1, le=MAX_STREAM_ANCHORS)]
TrialCount = Annotated[int, Field(ge=1, le=MAX_RUNS)]


class SignShare(StrictModel):
    count: CellCount
    share: ShareText | None


class StatisticsCell(StrictModel):
    cohort: Literal["event", "control", "baseline"]
    horizon_us: IntegerText
    anchors: CellCount
    eligible: CellCount
    censored: CellCount
    excluded: CellCount
    overlap_rejected: CellCount
    positive: SignShare
    negative: SignShare
    zero: SignShare
    mean_return: RatioText | None
    minimum_return: RatioText | None
    p25_return: RatioText | None
    median_return: RatioText | None
    p75_return: RatioText | None
    maximum_return: RatioText | None
    independent_clusters: CellCount
    mean_ci_low: RatioText | None
    mean_ci_high: RatioText | None
    insufficient_evidence: bool


class StatisticsDifference(StrictModel):
    horizon_us: IntegerText
    event_eligible: SampleSize
    mean_difference: RatioText
    difference_ci_low: RatioText | None
    difference_ci_high: RatioText | None
    difference_ci_reason: Literal["insufficient_clusters", "resample_missing_cohort"] | None
    insufficient_evidence: bool


class StatisticsComparison(StatisticsDifference):
    control_eligible: SampleSize


class BaselineComparison(StatisticsDifference):
    comparison_cohort: Literal["baseline"]
    baseline_eligible: SampleSize


class Statistics(StrictModel):
    record: Run
    profile: Literal["streamed-study-descriptive-v1"]
    statistics_profile: Literal["cluster-bootstrap-2000-p2.5-p97.5-min30-v1"]
    trial_status: Literal["exploratory"]
    trials_in_snapshot: TrialCount | None
    trial_rank: TrialCount | None
    trials_on_revision: TrialCount | None
    outcome_count: Annotated[int, Field(ge=0, le=MAX_STREAM_RESULTS)]
    cells: Annotated[list[StatisticsCell], Field(max_length=3 * MAX_HORIZONS)]
    comparisons: Annotated[
        list[StatisticsComparison | BaselineComparison], Field(max_length=2 * MAX_HORIZONS)
    ]


def run_record(row: dict[str, Any], mode: Mode) -> dict[str, Any]:
    return {
        "id": row["id"],
        "created_us": str(row["created_us"]),
        "parent_id": row["parent_id"],
        "mode": mode,
        "artifact_id": row["artifact_id"],
        "artifact_manifest_sha256": row["artifact_manifest_sha256"],
        "artifact_content_sha256": row["artifact_content_sha256"],
        "summary": row["summary"],
    }


def history_error(exc: Exception) -> StorageError:
    code = str(exc)
    return StorageError(
        "not_found"
        if code == "study_not_found"
        else "invalid_cursor"
        if code == "study_artifact_cursor"
        else "study_unavailable"
    )


@router.get("/fx-series", response_model=Envelope[FxSeriesList])
def fx_series(request: Request) -> dict[str, object]:
    query_fields(request, set())
    try:
        series = fx_study.list_series(service(request).fx_root)
    except (ValueError, OSError, sqlite3.Error) as exc:
        if str(exc) != "fx_m1_store_missing":
            raise StorageError("study_unavailable") from None
        series = []
    return result(request, {"series": series})


@router.post("/preflight", response_model=Envelope[StreamedPreflight])
def preflight(request: Request, body: NativeStudyRequest) -> dict[str, object]:
    query_fields(request, set())
    return result(request, service(request).preflight_native(body))


@router.post("/jobs", status_code=202, response_model=Envelope[StreamedJob])
def start(
    request: Request,
    body: NativeStudyRequest,
    idempotency_key: str = Header(min_length=1, max_length=128),
) -> dict[str, object] | JSONResponse:
    query_fields(request, set())
    if len(request.headers.getlist("idempotency-key")) != 1:
        raise StorageError("invalid_parameters")
    try:
        return result(request, service(request).start_native(idempotency_key, body))
    except fx_study.StartError as exc:
        return error_response(request, str(exc), status=409, message=exc.message)
    except StorageError as exc:
        if str(exc) in {"disk_capacity", "disk_free_floor"}:
            return error_response(request, str(exc), status=409)
        raise


@router.get("/jobs/{job_id}", response_model=Envelope[StreamedJob])
def job(request: Request, job_id: str) -> dict[str, object]:
    query_fields(request, set())
    return result(request, service(request).detail_streamed(require_uuid(job_id)))


@router.post("/jobs/{job_id}/cancel", response_model=Envelope[StreamedJob])
def cancel(request: Request, job_id: str, body: Empty) -> dict[str, object]:
    query_fields(request, set())
    return result(request, service(request).cancel_streamed(require_uuid(job_id)))


class JobCapacity(StrictModel):
    used: IntegerText
    limit: IntegerText
    prunable: IntegerText


class RunCapacity(StrictModel):
    used: IntegerText
    limit: IntegerText


class Capacity(StrictModel):
    jobs: JobCapacity
    runs: RunCapacity
    retention_days: IntegerText


@router.get("/capacity", response_model=Envelope[Capacity])
def capacity(request: Request) -> dict[str, object]:
    """Study ledger usage (LQA-03); read-only, no pruning."""
    query_fields(request, set())
    try:
        return result(request, service(request).capacity())
    except (ValueError, sqlite3.Error):
        raise StorageError("study_unavailable") from None


@router.get("/history", response_model=Envelope[Runs])
def history(
    request: Request, after: str | None = None, limit: int = Query(default=25, ge=1, le=100)
) -> dict[str, object]:
    query_fields(request, {"after", "limit"})
    after = require_uuid(after) if after is not None else None
    try:
        rows = StudyHistory(service(request).store).list_streamed(
            after=after, limit=limit, include_mode=True
        )
    except (ValueError, OSError, sqlite3.Error) as exc:
        raise history_error(exc) from None
    return result(
        request,
        {
            "runs": [run_record(row, row["mode"]) for row in rows],
            "next_after": rows[-1]["id"] if len(rows) == limit else None,
        },
    )


@router.get("/history/{run_id}", response_model=Envelope[Detail])
def show(request: Request, run_id: str) -> dict[str, object]:
    query_fields(request, set())
    try:
        value = StudyHistory(service(request).store).show_streamed(
            require_uuid(run_id), include_summary=True
        )
    except (ValueError, OSError, sqlite3.Error) as exc:
        raise history_error(exc) from None
    manifest = value["manifest"]
    artifact = manifest["artifact"]
    protocol = artifact["protocol"]
    dataset = protocol["series"]["bars"]["dataset"]
    executor = manifest["provenance"].get("executor")
    mode: Mode = "native" if executor == NATIVE_STREAM_EXECUTOR else "synthetic"
    provenance = json.loads(dataset["provenance_json"])
    fx_evidence = provenance.get("fx_study") if mode == "native" else None
    source_record = (
        provenance["source_qualification"]["record_sha256"]
        if mode == "native" and fx_evidence is None
        else None
    )
    # Crypto provenance includes local partition paths.
    identity = json.loads(dataset.pop("identity_json"))
    del dataset["provenance_json"]
    instrument = identity.get("instrument", {})
    dataset["instrument"] = {
        key: instrument[key] for key in ("symbol", "venue", "market") if key in instrument
    }
    return result(
        request,
        {
            "record": run_record(value["record"], mode),
            "protocol": protocol,
            "protocol_id": artifact["protocol_id"],
            "input_ref_id": artifact["input_ref_id"],
            "outcome_count": artifact["row_count"],
            "summaries": artifact["summaries"],
            "algorithm": artifact["algorithm"],
            "numeric_profile": artifact["numeric_profile"],
            "availability": "fx-completed-bars-with-release-lag"
            if fx_evidence is not None
            else "latest-final-not-point-in-time"
            if mode == "native"
            else "synthetic",
            "executor": executor,
            "quality_scope": "fx-session-bar-coverage"
            if fx_evidence is not None
            else "published-source-complete"
            if mode == "native"
            else "synthetic-fixture",
            "source_record_sha256": source_record,
            "prepared_bars_sha256": manifest.get("execution", {}).get("bars", {}).get("sha256"),
            "fx_evidence": fx_evidence,
        },
    )


@router.get("/history/{run_id}/statistics", response_model=Envelope[Statistics])
def statistics(request: Request, run_id: str) -> dict[str, object]:
    query_fields(request, set())
    try:
        value = StudyHistory(service(request).store).statistics_streamed(
            require_uuid(run_id), summarize=statistics_cache.summarize
        )
    except (ValueError, OSError, sqlite3.Error) as exc:
        raise history_error(exc) from None
    mode: Mode = "native" if value["executor"] == NATIVE_STREAM_EXECUTOR else "synthetic"
    return result(
        request,
        {
            "record": run_record(value["record"], mode),
            "profile": "streamed-study-descriptive-v1",
            "statistics_profile": STATISTICS_PROFILE,
            "trial_status": "exploratory",
            "trials_in_snapshot": value["trials_in_snapshot"],
            "trial_rank": value["trial_rank"],
            "trials_on_revision": value["trials_on_revision"],
            "outcome_count": value["outcome_count"],
            "cells": value["cells"],
            "comparisons": value["comparisons"],
        },
    )


@router.get("/history/{run_id}/outcomes", response_model=Envelope[Page])
def outcomes(
    request: Request,
    run_id: str,
    limit: int = Query(default=MAX_PAGE_ROWS, ge=1, le=MAX_PAGE_ROWS),
    cursor: str | None = Query(default=None, max_length=128),
) -> dict[str, object]:
    query_fields(request, {"limit", "cursor"})
    position = None
    if cursor is not None:
        match = CURSOR.fullmatch(cursor)
        if not match:
            raise StorageError("invalid_cursor")
        position = PageCursor(match[1], int(match[2]))
    try:
        page = StudyHistory(service(request).store).page_streamed(
            require_uuid(run_id),
            limit=limit,
            cursor=position,
        )
    except (ValueError, OSError, sqlite3.Error) as exc:
        raise history_error(exc) from None
    size = sum(map(len, page.rows))
    assert size <= MAX_PAGE_BYTES
    following = page.next_cursor
    return result(
        request,
        {
            "artifact_id": page.artifact_id,
            "outcome_count": page.row_count,
            "offset": page.offset,
            "rows": [json.loads(row) for row in page.rows],
            "next_cursor": f"{following.artifact_id}:{following.offset}" if following else None,
            "content_bytes": size,
        },
    )
