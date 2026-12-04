"""Secured, synchronous thread-pool routes for built-in study jobs and retained results."""

from typing import Any, Literal

from fastapi import APIRouter, Header, Query, Request

from liqva.api import envelope, query_fields, require_uuid
from liqva.api.contracts import Empty, Envelope, ErrorResponse, IntegerText, StrictModel
from liqva.services.study_jobs import StudyJobs
from liqva.storage import StorageError, canonical
from liqva.study_history import StudyHistory
from liqva.study_job_contract import StudyRequest

router = APIRouter(prefix="/api/v2/research", responses={503: {"model": ErrorResponse}})


class Job(StrictModel):
    job_id: str
    state: Literal[
        "queued",
        "running",
        "cancel_requested",
        "committing",
        "succeeded",
        "failed",
        "cancelled",
        "interrupted",
    ]
    stage: str
    created_us: IntegerText
    updated_us: IntegerText
    error_code: str | None
    run_id: str | None


class Preflight(StrictModel):
    available: bool
    reason: str | None
    native_research_ready: Literal[False]
    revision_id: str | None = None
    manifest_sha256: str | None = None
    executor: str | None = None
    quality_sha256: str | None = None
    quality_scope: Literal["published-source-complete"] | None = None


def service(request: Request) -> StudyJobs:
    result: StudyJobs = request.app.state.study_jobs
    return result


def result(request: Request, value: Any) -> dict[str, object]:
    if len(canonical(value).encode()) > 4 * 1024**2:
        raise StorageError("payload_too_large")
    return envelope(request, value)


@router.get("/availability", response_model=Envelope[Preflight])
def availability(request: Request) -> dict[str, object]:
    query_fields(request, set())
    return result(request, service(request).availability())


@router.post("/preflight", response_model=Envelope[Preflight])
def preflight(request: Request, body: StudyRequest) -> dict[str, object]:
    query_fields(request, set())
    return result(request, service(request).preflight(body))


@router.post("/jobs", status_code=202, response_model=Envelope[Job])
def start(
    request: Request,
    body: StudyRequest,
    idempotency_key: str = Header(min_length=1, max_length=128),
) -> dict[str, object]:
    query_fields(request, set())
    if len(request.headers.getlist("idempotency-key")) != 1:
        raise StorageError("invalid_parameters")
    return result(request, service(request).start(idempotency_key, body))


@router.get("/jobs/{job_id}", response_model=Envelope[Job])
def job(request: Request, job_id: str) -> dict[str, object]:
    query_fields(request, set())
    return result(request, service(request).detail(require_uuid(job_id)))


@router.post("/jobs/{job_id}/cancel", response_model=Envelope[Job])
def cancel(request: Request, job_id: str, body: Empty) -> dict[str, object]:
    query_fields(request, set())
    return result(request, service(request).cancel(require_uuid(job_id)))


@router.get("/history", response_model=Envelope[list[dict[str, Any]]])
def history(
    request: Request, after: str | None = None, limit: int = Query(default=25, ge=1, le=100)
) -> dict[str, object]:
    query_fields(request, {"after", "limit"})
    rows = StudyHistory(service(request).store).list(
        after=require_uuid(after) if after else None, limit=limit
    )
    return result(
        request, [{k: str(v) if type(v) is int else v for k, v in row.items()} for row in rows]
    )


@router.get("/history/{run_id}", response_model=Envelope[dict[str, Any]])
def show(request: Request, run_id: str) -> dict[str, object]:
    query_fields(request, set())
    try:
        value = StudyHistory(service(request).store).show(require_uuid(run_id))
    except ValueError as exc:
        raise StorageError(
            "not_found" if str(exc) == "study_not_found" else "study_unavailable"
        ) from None
    value["record"] = {k: str(v) if type(v) is int else v for k, v in value["record"].items()}
    return result(request, value)
