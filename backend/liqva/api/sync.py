"""Session-protected, bounded manual sync routes; registration remains server-only."""

from typing import Annotated, Any

from fastapi import APIRouter, Header, Query, Request
from pydantic import Field, StrictStr

from liqva.api import envelope, query_fields, require_uuid
from liqva.api.contracts import Empty, Envelope, ErrorResponse, StrictModel
from liqva.services.sync_operations import SyncOperations
from liqva.storage import StorageError
from liqva.storage import canonical

router = APIRouter(prefix="/api/v2/sync", responses={503: {"model": ErrorResponse}})


def result(request: Request, data: object) -> dict[str, object]:
    if len(canonical(data).encode()) > 4 * 1024**2:
        raise StorageError("sync_response_limit")
    return envelope(request, data)


class StartSync(StrictModel):
    config_id: Annotated[StrictStr, Field(min_length=36, max_length=36)]
    config_version: Annotated[StrictStr, Field(min_length=1, max_length=64)]
    config_fingerprint: Annotated[StrictStr, Field(pattern=r"^[0-9a-f]{64}$")]


def service(request: Request) -> SyncOperations:
    result: SyncOperations = request.app.state.sync_operations
    return result


@router.get("/config", response_model=Envelope[dict[str, Any]])
def config(request: Request) -> dict[str, object]:
    query_fields(request, set())
    return result(request, service(request).summary())


@router.get("/plan", response_model=Envelope[dict[str, Any]])
def plan(
    request: Request,
    config_id: str,
    after: int = Query(default=0, ge=0, le=60000),
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, object]:
    query_fields(request, {"config_id", "after", "limit"})
    return result(request, service(request).plan(require_uuid(config_id), after, limit))


@router.post("/operations", status_code=202, response_model=Envelope[dict[str, Any]])
def start(
    request: Request,
    body: StartSync,
    idempotency_key: str = Header(min_length=1, max_length=128),
) -> dict[str, object]:
    query_fields(request, set())
    if len(request.headers.getlist("idempotency-key")) != 1:
        raise StorageError("invalid_parameters")
    require_uuid(body.config_id)
    return result(request, service(request).start(idempotency_key, body.model_dump()))


@router.get("/operations", response_model=Envelope[dict[str, Any]])
def operations(
    request: Request,
    after: str = "",
    limit: int = Query(default=20, ge=1, le=100),
) -> dict[str, object]:
    query_fields(request, {"after", "limit"})
    if after:
        require_uuid(after)
    return result(request, service(request).list(after, limit))


@router.get("/operations/{operation_id}", response_model=Envelope[dict[str, Any]])
def operation(request: Request, operation_id: str) -> dict[str, object]:
    query_fields(request, set())
    return result(request, service(request).detail(require_uuid(operation_id)))


@router.post("/operations/{operation_id}/cancel", response_model=Envelope[dict[str, Any]])
def cancel(request: Request, operation_id: str, body: Empty) -> dict[str, object]:
    query_fields(request, set())
    return result(request, service(request).cancel(require_uuid(operation_id)))
