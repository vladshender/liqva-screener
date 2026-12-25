"""Secured loopback-only M1 API. Analytical work runs outside the event loop."""

from collections import Counter
import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import date
import hashlib
import hmac
import json
import os
import shutil
import time
from pathlib import Path
from typing import Any, Literal
from uuid import uuid4

from fastapi import FastAPI, Header, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.exceptions import HTTPException
from starlette.responses import Response

from liqva.api.contracts import (
    BarResponse,
    Bootstrap,
    Empty,
    Envelope,
    ErrorResponse,
    ImportRequest,
    JobResponse,
    SeriesResponse,
    SourceResponse,
    opaque,
)
from liqva.observability import event, owned_file, setup
from liqva.api.security import Security
from liqva.api.contracts import PairEnvelope
from liqva.crypto_ingest import Control
from liqva.domain import epoch_us
from liqva.domain.indicators import ALGORITHM, DAY
from liqva.ingest import Source, catalogue
from liqva.services.bars import Bars, QueryControl
from liqva.services.jobs import Jobs
from liqva.services.pairs import read_pairs
from liqva.storage import Store, StorageError, canonical

ORIGIN = "http://127.0.0.1:8765"
COOKIE = "liqva_session"
ASSETS = Path(__file__).resolve().parents[3] / "frontend/dist"
ERRORS = {
    400: {"invalid_cursor"},
    401: {"session_required"},
    403: {"origin_forbidden", "host_forbidden", "csrf_forbidden"},
    404: {"not_found"},
    409: {
        "job_busy",
        "idempotency_conflict",
        "revision_conflict",
        "query_cancelled",
        "sync_disabled",
        "sync_config_conflict",
        "study_unavailable",
        "study_job_limit",
        "reserved_period",
        "years_not_loaded",
        "final_origin_unavailable",
        "final_mismatch",
        "final_no_interval",
        "final_exists",
        "final_data_incomplete",
        "hypothesis_report_mismatch",
        "hypothesis_variants_mismatch",
        "worker_recovery_busy",
        "worker_recovery_unproven",
        "mt5_inbox_unconfigured",
        "mt5_inbox_unavailable",
        "mt5_files_changed",
        "fx_m1_store_unavailable",
    },
    410: {"revision_unavailable"},
    413: {"payload_too_large", "sync_response_limit"},
    422: {
        "invalid_parameters",
        "unsupported_query",
        "unsupported_config",
        "invalid_anchor",
        "numeric_out_of_domain",
    },
    429: {"capacity_busy"},
    503: {"sync_unconfigured", "study_ledger_unavailable"},
}


def error_response(
    request: Request,
    code: str,
    status: int | None = None,
    details: list[dict[str, str]] | None = None,
    *,
    message: str | None = None,
) -> JSONResponse:
    status = status or next((s for s, codes in ERRORS.items() if code in codes), 500)
    assert status is not None
    if status == 500:
        code = "internal_error"
    return JSONResponse(
        {
            "error": {
                "code": code,
                "message": message or code.replace("_", " "),
                "details": details or [],
                "request_id": request.state.request_id,
            }
        },
        status_code=status,
        headers={"Retry-After": "1"} if status == 429 else None,
    )


def envelope(request: Request, data: object, **meta: object) -> dict[str, object]:
    return {
        "data": data,
        "meta": {"request_id": request.state.request_id, "truncated": False, **meta},
    }


def require_uuid(value: str) -> str:
    try:
        return opaque(value)
    except ValueError:
        raise StorageError("invalid_parameters") from None


def query_fields(request: Request, allowed: set[str]) -> None:
    if set(request.query_params) - allowed or any(
        len(request.query_params.getlist(k)) != 1 for k in request.query_params
    ):
        raise StorageError("unsupported_query")


def job_payload(job: dict[str, Any]) -> dict[str, object]:
    return {
        "job_id": job["id"],
        "state": job["state"],
        "phase": job["state"],
        "progress_rows": str(job["progress"]),
        "total_estimate": None,
        "error_code": job["error"],
        "revision_id": job["revision_id"],
        "created_at_us": str(job["created_us"]),
        "heartbeat_us": str(job["heartbeat_us"]),
        "cancellation_requested": bool(job["cancel_requested"]),
    }


def bar_payload(row: dict[str, object]) -> dict[str, object]:
    result = dict(row)
    coverage, reasons = result.pop("coverage"), result.pop("reasons")
    result.update(
        quality={
            "coverage": coverage,
            "lifecycle": "final",
            "integrity": "ok",
            "baseline": "not_enabled",
        },
        quality_reasons=str(reasons).split(",") if reasons else [],
        e1={"value": None, "reason": "not_enabled"},
    )
    return result


def config_hash(tf: str) -> str:
    return hashlib.sha256(
        canonical(
            {"tf": tf, "cvd": {"reset": "utc_day"}, "e1": "not_enabled", "algorithm": ALGORITHM}
        ).encode()
    ).hexdigest()


async def run_query(
    request: Request,
    function: Callable[..., Any],
    *args: Any,
    control: QueryControl | Control | None = None,
    owned_reads: set[asyncio.Task[Any]] | None = None,
) -> Any:
    control = control if control is not None else QueryControl()
    task = asyncio.create_task(asyncio.to_thread(function, *args, control=control))
    task.add_done_callback(lambda done: done.exception() if not done.cancelled() else None)
    if owned_reads is not None:
        owned_reads.add(task)
        task.add_done_callback(owned_reads.discard)
    disconnected = (
        request.state.client_disconnected if owned_reads is not None else request.is_disconnected
    )
    try:
        while not task.done():
            await asyncio.wait({task}, timeout=0.05)
            if await disconnected():
                control.cancel()
        return await asyncio.shield(task)
    finally:
        if not task.done():
            # Native worker owns slot/connection until it exits, even if HTTP is cancelled.
            control.cancel()


def create_app(
    root: Path | None = None,
    sources: list[Source] | None = None,
    startup_token: str | None = None,
    dev: bool = False,
    sync_config: Path | None = None,
    native_metadata_root: Path | None = None,
    manual_sync_config: Path | None = None,
) -> FastAPI:
    if native_metadata_root is not None and not native_metadata_root.is_absolute():
        raise ValueError("absolute_native_metadata_root_required")

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        inbox = os.environ.get("LIQVA_INBOX")
        application.state.sources = (
            sources if sources is not None else catalogue(Path(inbox)) if inbox else []
        )
        mt5_inbox = os.environ.get("LIQVA_MT5_INBOX")
        application.state.security = Security(startup_token)
        try:
            store = Store(root or Path(os.environ.get("LIQVA_DATA_ROOT", "data/runtime")))
        except Exception as exc:
            event("app_failed", stage="startup", error=exc)
            raise
        setup(debug=os.environ.get("LIQVA_LOG_LEVEL") == "DEBUG")
        phase = "startup"
        diagnosed = False
        try:
            with owned_file(store.root):
                application.state.store = store
                application.state.jobs = Jobs(store, application.state.sources)
                sync_worker = None
                manual_worker = None
                research_worker = None
                hypothesis_worker = None
                import_worker = None
                native_reads: set[asyncio.Task[Any]] = set()
                application.state.native_reads = native_reads

                async def research_io(function: Callable[[], None]) -> None:
                    # Cancellation cannot detach startup/close from the owned Store lifetime.
                    task = asyncio.create_task(asyncio.to_thread(function))
                    cancelled = False
                    while True:
                        try:
                            await asyncio.shield(task)
                            break
                        except asyncio.CancelledError:
                            if task.done():
                                task.result()
                            cancelled = True
                    if cancelled:
                        raise asyncio.CancelledError

                try:
                    from liqva.native_metadata import Reader

                    application.state.native_metadata = Reader(native_metadata_root, store.root)
                    from liqva.historical_sync import load_config
                    from liqva.services.sync_operations import SyncOperations

                    manual_worker = SyncOperations(
                        store,
                        load_config(manual_sync_config) if manual_sync_config is not None else None,
                    )
                    application.state.sync_operations = manual_worker
                    from liqva.services.study_jobs import StudyJobs

                    def start_research() -> None:
                        from liqva.services.fx_m1_import import FxM1Import
                        from liqva.services.hypothesis_jobs import HypothesisJobs

                        nonlocal research_worker, hypothesis_worker, import_worker
                        research_worker = StudyJobs(store, native_metadata_root)
                        hypothesis_worker = HypothesisJobs(store)
                        import_worker = FxM1Import(store, Path(mt5_inbox) if mt5_inbox else None)

                    await research_io(start_research)
                    application.state.study_jobs = research_worker
                    application.state.hypothesis_jobs = hypothesis_worker
                    application.state.fx_m1_import = import_worker
                    if sync_config is not None:
                        from liqva.historical_sync import AppSync, load_config

                        sync_worker = AppSync(store, load_config(sync_config))
                        application.state.historical_sync = sync_worker
                        sync_worker.start()
                    event("app_lifespan_ready", stage="startup")
                    phase = "running"
                    yield
                except BaseException as exc:
                    event("app_failed", stage=phase, error=exc)
                    diagnosed = True
                    raise
                finally:
                    phase = "shutdown"
                    # Each close joins its workers even when bookkeeping/interruption raises.
                    # Attempt every cleanup, in order, before releasing the actual OS owner.
                    try:
                        try:
                            try:
                                try:
                                    if import_worker is not None:
                                        await research_io(import_worker.close)
                                finally:
                                    if hypothesis_worker is not None:
                                        await research_io(hypothesis_worker.close)
                            finally:
                                if research_worker is not None:
                                    await research_io(research_worker.close)
                        finally:
                            if manual_worker is not None:
                                manual_worker.close()
                    finally:
                        try:
                            if sync_worker is not None:
                                sync_worker.close()
                        finally:
                            try:
                                application.state.jobs.close()
                            finally:
                                # A cancelled HTTP request can leave a read cleaning up.
                                cancelled = False
                                while native_reads:
                                    try:
                                        await asyncio.wait(tuple(native_reads))
                                    except asyncio.CancelledError:
                                        cancelled = True
                                if cancelled:
                                    raise asyncio.CancelledError
                    event("app_stopped", stage="shutdown")
        except BaseException as exc:
            if not diagnosed:
                event("app_failed", stage=phase, error=exc)
            raise
        finally:
            store.close()

    application = FastAPI(
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
        # New feature availability errors are declared only on its own router;
        # preserve the historical v1 OpenAPI response contract.
        responses={s: {"model": ErrorResponse} for s in (*ERRORS, 500) if s != 503},
    )
    from liqva.api.sync import router as sync_router

    application.include_router(sync_router)
    from liqva.api.research import router as research_router

    from liqva.api.research_streamed import router as streamed_research_router

    from liqva.api.hypotheses import router as hypothesis_router

    from liqva.api.fx_import import router as fx_import_router

    application.include_router(fx_import_router)
    application.include_router(hypothesis_router)
    application.include_router(research_router)
    application.include_router(streamed_research_router)
    allowed_origins = {ORIGIN, "http://127.0.0.1:5173"} if dev else {ORIGIN}

    @application.middleware("http")
    async def boundary(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        request.state.request_id = str(uuid4())
        started = time.monotonic()
        try:
            if request.headers.get("host") != "127.0.0.1:8765":
                raise StorageError("host_forbidden")
            if (
                len(request.headers.getlist("host")) != 1
                or len(request.headers.getlist("origin")) > 1
            ):
                raise StorageError("origin_forbidden")
            origin = request.headers.get("origin")
            if origin is not None and origin not in allowed_origins:
                raise StorageError("origin_forbidden")
            if request.headers.get("sec-fetch-site") == "cross-site":
                raise StorageError("origin_forbidden")
            if request.method not in ("GET", "HEAD", "OPTIONS"):
                if origin not in allowed_origins:
                    raise StorageError("origin_forbidden")
                if request.headers.get("content-type", "").split(";")[0] != "application/json":
                    raise StorageError("invalid_parameters")
            length = request.headers.get("content-length")
            if length and (
                not length.isascii()
                or not length.isdigit()
                or len(length) > 10
                or int(length) > 1024**2
            ):
                raise StorageError("payload_too_large")
            chunks = bytearray()
            async for chunk in request.stream():
                if len(chunks) + len(chunk) > 1024**2:
                    raise StorageError("payload_too_large")
                chunks.extend(chunk)
            request._body = bytes(chunks)
            # The native read's disconnect probe uses the ASGI receive after
            # the body is drained. BaseHTTPMiddleware wraps the inner receive.
            request.state.client_disconnected = request.is_disconnected
            if request.url.path.startswith("/api/") and request.url.path not in (
                "/api/v1/health",
                "/api/v1/session/bootstrap",
            ):
                csrf = request.app.state.security.csrf(request.cookies.get(COOKIE))
                if request.method not in ("GET", "HEAD", "OPTIONS") and not hmac.compare_digest(
                    request.headers.get("x-csrf-token", "").encode(), csrf.encode()
                ):
                    raise StorageError("csrf_forbidden")
            response = await call_next(request)
        except StorageError as exc:
            response = error_response(request, str(exc))
        except Exception as exc:
            event("http_failed", request_id=request.state.request_id, stage="request", error=exc)
            response = error_response(request, "internal_error")
        event(
            "http_finished",
            request_id=request.state.request_id,
            stage="request",
            status=response.status_code,
            duration_ms=(time.monotonic() - started) * 1000,
        )
        response.headers["X-Request-ID"] = request.state.request_id
        response.headers.update(
            {
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "X-Content-Type-Options": "nosniff",
                "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
                "img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'",
            }
        )
        return response

    @application.exception_handler(StorageError)
    async def storage_error(request: Request, exc: StorageError) -> JSONResponse:
        return error_response(request, str(exc))

    @application.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {"field": ".".join(str(p) for p in e["loc"]), "reason": e["type"]}
            for e in exc.errors()[:20]
        ]
        return error_response(request, "invalid_parameters", details=details)

    @application.exception_handler(HTTPException)
    async def http_error(request: Request, exc: HTTPException) -> JSONResponse:
        return error_response(
            request,
            "not_found" if exc.status_code == 404 else "invalid_parameters",
            status=exc.status_code,
        )

    @application.get("/api/v1/health")
    def health() -> dict[str, str]:
        return {"status": "ok"}

    @application.post("/api/v1/session/bootstrap", response_model=Envelope[dict[str, str]])
    def bootstrap(request: Request, body: Bootstrap, response: Response) -> dict[str, object]:
        query_fields(request, set())
        session = request.app.state.security.bootstrap(body.startup_token)
        response.set_cookie(
            COOKIE, session, httponly=True, samesite="strict", path="/", max_age=43200
        )
        return envelope(request, {"mode": "historical_research"})

    @application.get("/api/v1/session", response_model=Envelope[dict[str, str]])
    def session(request: Request) -> dict[str, object]:
        query_fields(request, set())
        return envelope(
            request,
            {
                "csrf_token": request.app.state.security.csrf(request.cookies.get(COOKIE)),
                "mode": "historical_research",
            },
        )

    @application.post("/api/v1/session/logout", status_code=204)
    def logout(request: Request, body: Empty) -> Response:
        query_fields(request, set())
        request.app.state.security.logout(request.cookies.get(COOKIE))
        response = Response(status_code=204)
        response.delete_cookie(COOKIE, path="/")
        return response

    @application.get("/api/v1/source-files", response_model=Envelope[list[SourceResponse]])
    def source_files(
        request: Request,
        market: Literal["spot", "usd_m_perpetual"] | None = None,
        feed: Literal["raw", "agg"] | None = None,
    ) -> dict[str, object]:
        query_fields(request, {"market", "feed"})
        return envelope(
            request,
            [
                {
                    "file_id": s.source_file_id,
                    "name": Path(s.relative).name,
                    "size": str(s.size),
                    "sha256": s.sha256,
                    "schema_id": s.schema_id,
                    "market": s.identity.market.value,
                    "feed": s.identity.feed.value,
                    "source_profile": s.identity.profile.value,
                    "date": s.day,
                    "validation_method": s.validation_method,
                }
                for s in request.app.state.sources
                if (market is None or market == s.identity.market)
                and (feed is None or feed == s.identity.feed)
            ],
        )

    @application.post("/api/v1/imports", status_code=202, response_model=Envelope[JobResponse])
    def imports(
        request: Request,
        body: ImportRequest,
        idempotency_key: str = Header(min_length=1, max_length=128),
    ) -> dict[str, object]:
        query_fields(request, set())
        source_id = require_uuid(body.source_file_ids[0])
        source = request.app.state.jobs.sources.get(source_id)
        if source is None:
            raise StorageError("not_found")
        if source.identity.market != body.market or source.identity.feed != body.feed:
            raise StorageError("invalid_parameters")
        job = request.app.state.jobs.enqueue(source_id, idempotency_key, body.model_dump())
        return envelope(request, job_payload(job))

    @application.get("/api/v1/jobs/{job_id}", response_model=Envelope[JobResponse])
    def job(request: Request, job_id: str) -> dict[str, object]:
        query_fields(request, set())
        return envelope(request, job_payload(request.app.state.store.job(require_uuid(job_id))))

    @application.post(
        "/api/v1/jobs/{job_id}/cancel", status_code=202, response_model=Envelope[JobResponse]
    )
    def cancel(request: Request, job_id: str, body: Empty) -> dict[str, object]:
        query_fields(request, set())
        return envelope(request, job_payload(request.app.state.jobs.cancel(require_uuid(job_id))))

    @application.get("/api/v1/series", response_model=Envelope[list[SeriesResponse]])
    def series(
        request: Request,
        market: Literal["spot", "usd_m_perpetual"] | None = None,
        feed: Literal["raw", "agg"] | None = None,
    ) -> dict[str, object]:
        query_fields(request, {"market", "feed"})
        store = request.app.state.store
        result = []
        for row in store.series():
            identity = json.loads(row["identity_json"])
            if (market and market != identity["market"]) or (feed and feed != identity["feed"]):
                continue
            with store.db() as db:
                raw = db.execute(
                    "SELECT manifest_json FROM dataset_revisions WHERE id=?", (row["active_id"],)
                ).fetchone()
            manifest = json.loads(raw[0])
            dates = sorted(manifest["partitions"])
            first = (date.fromisoformat(dates[0]) - date(1970, 1, 1)).days * DAY
            last = (date.fromisoformat(dates[-1]) - date(1970, 1, 1)).days * DAY + DAY
            result.append(
                {
                    "series_id": row["id"],
                    "revision_id": row["active_id"],
                    "market": identity["market"],
                    "feed": identity["feed"],
                    "source_profile": identity["profile"],
                    "metadata_version": identity["metadata_version"],
                    "normalizer_version": identity["normalizer_version"],
                    "from_us": str(first),
                    "to_us": str(last),
                    "date_count": len(dates),
                    "available": bool(row["available"]),
                    "validation_methods": sorted(
                        {p["quality"]["method"] for p in manifest["partitions"].values()}
                    ),
                    "observed_at_us": manifest["observed_at_us"],
                }
            )
        return envelope(request, result)

    @application.get("/api/v1/series/{series_id}/bars", response_model=Envelope[list[BarResponse]])
    async def bars(
        request: Request,
        series_id: str,
        from_us: str,
        to_us: str,
        tf: Literal["1m", "5m", "15m"] = "1m",
        revision_id: str | None = None,
        config_id: str | None = None,
        cursor: str | None = None,
        limit: int = Query(default=2000, ge=1, le=5000),
    ) -> dict[str, object]:
        query_fields(
            request, {"from_us", "to_us", "tf", "revision_id", "config_id", "cursor", "limit"}
        )
        require_uuid(series_id)
        if config_id is not None:
            raise StorageError("unsupported_config")
        try:
            start, end = epoch_us(from_us, "us"), epoch_us(to_us, "us", endpoint=True)
        except ValueError:
            raise StorageError("invalid_parameters") from None
        effective_hash = config_hash(tf)
        binding = {
            "endpoint": "bars",
            "series_id": series_id,
            "from_us": from_us,
            "to_us": to_us,
            "tf": tf,
            "config_hash": effective_hash,
            "mask": "standalone-v1",
            "limit": limit,
        }
        decoded = request.app.state.security.decode(cursor) if cursor else None
        if decoded:
            if decoded.get("binding") != binding or (
                revision_id and decoded.get("revision_id") != revision_id
            ):
                raise StorageError("invalid_cursor")
            revision_id = decoded["revision_id"]
        if revision_id:
            require_uuid(revision_id)
        snapshot, rows = await run_query(
            request,
            Bars(request.app.state.store).read,
            series_id,
            start,
            end,
            {"1m": 60, "5m": 300, "15m": 900}[tf],
            revision_id,
        )
        summary = dict(Counter(str(r["coverage"]) for r in rows))
        if decoded:
            rows = [r for r in rows if int(str(r["start_us"])) > int(decoded["last"])]
        page = rows[:limit]
        next_cursor = (
            request.app.state.security.encode(
                {
                    "binding": binding,
                    "revision_id": snapshot["revision_id"],
                    "last": str(page[-1]["start_us"]),
                }
            )
            if len(rows) > limit
            else None
        )
        return envelope(
            request,
            [bar_payload(r) for r in page],
            series_id=series_id,
            revision_id=snapshot["revision_id"],
            config_hash=effective_hash,
            quality_summary=summary,
            next_cursor=next_cursor,
        )

    @application.get("/api/v1/pairs", response_model=PairEnvelope)
    async def pairs(
        request: Request,
        spot_series_id: str,
        perp_series_id: str,
        from_us: str,
        to_us: str,
        tf: Literal["1m", "5m", "15m"] = "1m",
        spot_revision_id: str | None = None,
        perp_revision_id: str | None = None,
        spot_config_id: str | None = None,
        perp_config_id: str | None = None,
    ) -> dict[str, object]:
        query_fields(
            request,
            {
                "spot_series_id",
                "perp_series_id",
                "from_us",
                "to_us",
                "tf",
                "spot_revision_id",
                "perp_revision_id",
                "spot_config_id",
                "perp_config_id",
            },
        )
        for value in (spot_series_id, perp_series_id, spot_revision_id, perp_revision_id):
            if value is not None:
                require_uuid(value)
        if spot_config_id is not None or perp_config_id is not None:
            raise StorageError("unsupported_config")
        try:
            start, end = epoch_us(from_us, "us"), epoch_us(to_us, "us", endpoint=True)
        except ValueError:
            raise StorageError("invalid_parameters") from None
        metadata, rows = await run_query(
            request,
            read_pairs,
            Bars(request.app.state.store),
            spot_series_id,
            perp_series_id,
            start,
            end,
            {"1m": 60, "5m": 300, "15m": 900}[tf],
            spot_revision_id,
            perp_revision_id,
        )
        for row in rows:
            row["spot"] = bar_payload(row["spot"])
            row["perp"] = bar_payload(row["perp"])
        return envelope(
            request,
            rows,
            **metadata,
            spot_config_hash=config_hash(tf),
            perp_config_hash=config_hash(tf),
            quality_summary=dict(Counter(str(r["shared_coverage"]) for r in rows)),
        )

    @application.get("/api/v1/diagnostics", response_model=Envelope[dict[str, Any]])
    def diagnostics(request: Request) -> dict[str, object]:
        query_fields(request, set())
        store = request.app.state.store
        with store.db() as db:
            states = dict(
                db.execute("SELECT state,count(*) FROM import_jobs GROUP BY state").fetchall()
            )
        return envelope(
            request,
            {
                "mode": "historical_research",
                "schema_version": 1,
                "jobs": states,
                "heavy_busy": store.heavy.locked(),
                "series_count": len(store.series()),
                "unavailable_revisions": sum(not bool(s["available"]) for s in store.series()),
                "disk_free_bytes": str(shutil.disk_usage(store.root).free),
                "cache_bytes": "0",
                "effective_limits": {
                    "memory": store.limits.memory,
                    "spill_bytes": str(store.limits.spill_bytes),
                    "cap_bytes": str(store.limits.cap_bytes),
                    "batch_rows": store.limits.batch_rows,
                },
                "readiness": "research_only",
                "rights_policy": "research_only",
            },
        )

    from liqva.api.v2 import install

    install(application)

    from liqva.api.native import install as install_native

    install_native(application)

    @application.get("/bootstrap", include_in_schema=False)
    def bootstrap_page() -> FileResponse:
        return FileResponse(ASSETS / "index.html")

    if ASSETS.is_dir():
        application.mount("/", StaticFiles(directory=ASSETS, html=True), name="ui")
    return application


app = create_app()
