"""Local, session-protected API for retained FX hypothesis runs."""

from collections.abc import Callable, Iterable
from contextlib import AbstractContextManager
import json
from pathlib import Path
import sqlite3
from typing import Any

from fastapi import APIRouter, Header, Query, Request

from liqva import fx_study, hypothesis_cases
from starlette.responses import JSONResponse

from liqva.api import error_response, query_fields, require_uuid
from liqva.api.contracts import Empty
from liqva.api.research import result
from liqva.domain.setups import DEFAULT
from liqva.hypothesis_history import artifact_dir, overview, year_events, year_file
from liqva.hypothesis_report import run_report
from liqva.hypothesis_run import HypothesisRequest, catalogue, conditions
from liqva.hypothesis_years import compute_any
from liqva.hypothesis_trades import catalogue as plans
from liqva.hypothesis_trials import Told
from liqva.hypothesis_variants import comparable, comparison
from liqva.ingest import contained_open
from liqva.services.hypothesis_jobs import FinalExists, HypothesisJobs, YearsRefused
from liqva.storage import StorageError
from liqva.study_artifact import MAX_PAGE_BYTES, MAX_PAGE_ROWS

router = APIRouter(prefix="/api/v2/research/hypotheses")


def service(request: Request) -> HypothesisJobs:
    jobs: HypothesisJobs = request.app.state.hypothesis_jobs
    return jobs


@router.get("/setups")
def setups(request: Request) -> dict[str, object]:
    query_fields(request, set())
    found = {"setups": catalogue(), "conditions": conditions(), "plans": plans()}
    return result(request, found)


@router.get("/years")
def years(request: Request) -> dict[str, object]:
    query_fields(request, set())
    return result(request, service(request).years())


@router.post("/preflight")
def preflight(request: Request, body: HypothesisRequest) -> dict[str, object]:
    query_fields(request, set())
    jobs = service(request)
    try:
        jobs.admit(body)
    except FinalExists as exc:
        return result(request, {"available": False, "reason": str(exc), "run_id": exc.run_id})
    except YearsRefused as exc:
        return result(request, {"available": False, "reason": str(exc), "years": exc.years})
    except StorageError as exc:
        return result(request, {"available": False, "reason": str(exc)})
    with jobs.gate:
        if jobs.closed or not jobs.store.heavy.acquire(blocking=False):
            raise StorageError("job_busy")
        try:
            evidence = compute_any(jobs.store.root / "fx-m1", body, None)
            value: dict[str, Any] = {"available": True, "reason": None, "source": evidence}
        except fx_study.CoverageError as exc:
            value = {"available": False, "reason": str(exc), "message": exc.message}
        except (ValueError, OSError, sqlite3.Error):
            value = {"available": False, "reason": "fx_m1_revision_unavailable"}
        finally:
            jobs.store.heavy.release()
    return result(request, value)


@router.post("/jobs", status_code=202, response_model=None)
def start(
    request: Request,
    body: HypothesisRequest,
    idempotency_key: str = Header(min_length=1, max_length=128),
) -> dict[str, object] | JSONResponse:
    query_fields(request, set())
    if len(request.headers.getlist("idempotency-key")) != 1:
        raise StorageError("invalid_parameters")
    try:
        return result(request, service(request).start(idempotency_key, body))
    except fx_study.CoverageError as exc:
        return error_response(request, str(exc), status=409, message=exc.message)
    except FinalExists as exc:
        return error_response(request, str(exc), details=[{"run_id": exc.run_id}])
    except YearsRefused as exc:
        return error_response(request, str(exc), details=[{"year": str(y)} for y in exc.years])
    except StorageError as exc:
        if str(exc) in {"disk_capacity", "disk_free_floor"}:
            return error_response(request, str(exc), status=409)
        raise


@router.get("/jobs/{job_id}")
def job(request: Request, job_id: str) -> dict[str, object]:
    query_fields(request, set())
    return result(request, service(request).detail(require_uuid(job_id)))


@router.post("/jobs/{job_id}/cancel")
def cancel(request: Request, job_id: str, body: Empty) -> dict[str, object]:
    query_fields(request, set())
    return result(request, service(request).cancel(require_uuid(job_id)))


@router.get("/history")
def history(
    request: Request,
    after: str | None = None,
    limit: int = Query(default=25, ge=1, le=100),
    setup: str | None = None,
    symbol: str | None = None,
    told: Told | None = Query(default=None, alias="result"),
) -> dict[str, object]:
    query_fields(request, {"after", "limit", "setup", "symbol", "result"})
    filtered = (setup, symbol, told) != (None, None, None)
    jobs = service(request)
    with jobs.store.db() as db:
        params: tuple[Any, ...] = ()
        where = ""
        if after is not None:
            pivot = db.execute(
                "SELECT created_us,id FROM hypothesis_runs WHERE id=?", (require_uuid(after),)
            ).fetchone()
            if pivot is None:
                raise StorageError("invalid_cursor")
            where = "WHERE (created_us,id) < (?,?)"
            params = tuple(pivot)
        rows = db.execute(
            "SELECT id,created_us,manifest_sha256 FROM hypothesis_runs "
            + where
            + " ORDER BY created_us DESC,id DESC LIMIT ?",
            (*params, -1 if filtered else limit + 1),
        ).fetchall()
    if filtered:
        # Read after the rows, so every one of them is already known here.
        chosen = jobs.attempts.chosen(setup, symbol, told)
        rows = [row for row in rows if row["id"] in chosen][: limit + 1]
    return result(
        request,
        {
            "runs": [
                {
                    "id": row["id"],
                    "created_us": str(row["created_us"]),
                    **overview(jobs.store.root, row["id"], row["manifest_sha256"]),
                }
                for row in rows[:limit]
            ],
            "next_after": rows[limit - 1]["id"] if len(rows) > limit else None,
        },
    )


@router.get("/history-groups")
def history_groups(
    request: Request, setup: str | None = None, symbol: str | None = None
) -> dict[str, object]:
    query_fields(request, {"setup", "symbol"})
    return result(request, service(request).attempts.groups(setup, symbol))


@router.get("/trials")
def trials(request: Request) -> dict[str, object]:
    query_fields(request, set())
    return result(request, service(request).attempts.summary())


@router.get("/history/{run_id}")
def summary(request: Request, run_id: str) -> dict[str, object]:
    query_fields(request, set())
    jobs = service(request)
    data = jobs.read(require_uuid(run_id))
    if "final_of" in data["request"]:
        # Known only while reading: the saved file never holds it.
        rank = jobs.attempts.final_rank(run_id, data["request"].get("setup", DEFAULT))
        data = {**data, "final_rank": rank}
    return result(request, data)


@router.get("/history/{run_id}/final")
def final(request: Request, run_id: str) -> dict[str, object]:
    query_fields(request, set())
    return result(request, service(request).final_check(require_uuid(run_id)))


@router.get("/history/{run_id}/report")
def report(request: Request, run_id: str) -> dict[str, object]:
    query_fields(request, set())
    return result(request, run_report(service(request), require_uuid(run_id)))


@router.get("/history/{run_id}/comparable")
def comparable_runs(request: Request, run_id: str) -> dict[str, object]:
    query_fields(request, set())
    return result(request, comparable(service(request), require_uuid(run_id)))


@router.get("/history/{run_id}/comparison/{other_id}")
def compared_runs(request: Request, run_id: str, other_id: str) -> dict[str, object]:
    query_fields(request, set())
    pair = require_uuid(run_id), require_uuid(other_id)
    return result(request, comparison(service(request), *pair))


@router.get("/history/{run_id}/cases")
def cases(
    request: Request,
    run_id: str,
    group: str | None = None,
    step: str | None = None,
    reason: str | None = None,
    year: int | None = None,
    cursor: str | None = None,
    limit: int = Query(default=hypothesis_cases.PAGE, ge=1, le=hypothesis_cases.PAGE),
    order: hypothesis_cases.Order | None = None,
) -> dict[str, object]:
    query_fields(request, {"group", "step", "reason", "year", "cursor", "limit", "order"})
    jobs, identifier = service(request), require_uuid(run_id)
    asked = group, step, reason, year, cursor, limit, order
    return result(request, hypothesis_cases.page(jobs, identifier, *asked))


@router.get("/history/{run_id}/transitions")
def transitions(
    request: Request,
    run_id: str,
    cursor: str | None = None,
    limit: int = Query(default=MAX_PAGE_ROWS, ge=1, le=MAX_PAGE_ROWS),
    year: int | None = None,
) -> dict[str, object]:
    query_fields(request, {"limit", "cursor", "year"})
    identifier = require_uuid(run_id)
    jobs = service(request)
    data = jobs.read(identifier)
    page, file = identifier, "events.jsonl"
    opened: Callable[[Path, str], AbstractContextManager[Iterable[bytes]]] = contained_open
    if year is not None or "years" in data:
        # A run on several years has a journal for each of them and none for all.
        found = [row for row in data.get("years", ()) if row["year"] == year]
        if not found:
            raise StorageError("invalid_parameters")
        [data] = found
        page, file, opened = f"{identifier}:{year}", year_file(data["year"]), year_events
    offset = 0
    if cursor is not None:
        binding, sep, value = cursor.rpartition(":")
        if (
            not sep
            or binding != page
            or not value.isascii()
            or not value.isdigit()
            or len(value) > 7
            or str(int(value)) != value
            or int(value) >= data["event_count"]
        ):
            raise StorageError("invalid_cursor")
        offset = int(value)
    rows: list[dict[str, Any]] = []
    size = 0
    with opened(jobs.store.root, artifact_dir(identifier) + "/" + file) as handle:
        for index, raw in enumerate(handle):
            if index < offset:
                continue
            if len(rows) == limit or size + len(raw) > MAX_PAGE_BYTES:
                break
            rows.append(json.loads(raw))
            size += len(raw)
    end = offset + len(rows)
    return result(
        request,
        {
            "rows": rows,
            "offset": offset,
            "event_count": data["event_count"],
            "next_cursor": f"{page}:{end}" if end < data["event_count"] else None,
        },
    )
