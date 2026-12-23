"""Local, session-protected API for importing MT5 minute bars from the operator folder."""

from typing import Annotated, Self

from fastapi import APIRouter, Header, Request
from pydantic import Field, StrictStr, field_validator, model_validator

from liqva.api import query_fields, require_uuid
from liqva.api.contracts import Empty, StrictModel
from liqva.api.research import result
from liqva.fx_m1 import SERVERS
from liqva.services.fx_m1_import import FxM1Import
from liqva.storage import StorageError

router = APIRouter(prefix="/api/v2/fx/m1-import")


class ImportFiles(StrictModel):
    """Files are named by the ids of the list, never by a path."""

    server: StrictStr
    file_ids: Annotated[
        list[Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]], Field(min_length=1, max_length=1000)
    ]

    @field_validator("server")
    @classmethod
    def known_server(cls, value: str) -> str:
        if value not in SERVERS:
            raise ValueError("unsupported_fx_server")
        return value

    @model_validator(mode="after")
    def once(self) -> Self:
        if len(set(self.file_ids)) != len(self.file_ids):
            raise ValueError("duplicate_file")
        return self


def service(request: Request) -> FxM1Import:
    value: FxM1Import = request.app.state.fx_m1_import
    return value


@router.get("/files")
def files(request: Request) -> dict[str, object]:
    query_fields(request, set())
    return result(request, service(request).listing())


@router.get("/job")
def job(request: Request) -> dict[str, object]:
    query_fields(request, set())
    return result(request, {"job": service(request).current()})


@router.post("/jobs", status_code=202)
def start(
    request: Request,
    body: ImportFiles,
    idempotency_key: str = Header(min_length=1, max_length=128),
) -> dict[str, object]:
    query_fields(request, set())
    if len(request.headers.getlist("idempotency-key")) != 1:
        raise StorageError("invalid_parameters")
    value = service(request).start(idempotency_key, body.server, body.file_ids)
    return result(request, {"job": value})


@router.post("/jobs/{job_id}/cancel")
def cancel(request: Request, job_id: str, body: Empty) -> dict[str, object]:
    query_fields(request, set())
    return result(request, {"job": service(request).cancel(require_uuid(job_id))})
