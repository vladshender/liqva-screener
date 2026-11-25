"""Minimal same-origin, loopback-only foundation endpoint."""

from pathlib import Path
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator
import os

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.responses import Response
from liqva.ingest import catalogue


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    root = os.environ.get("LIQVA_INBOX")
    application.state.sources = catalogue(Path(root)) if root else []
    yield


app = FastAPI(docs_url=None, redoc_url=None, lifespan=lifespan)
ORIGIN = "http://127.0.0.1:8765"


@app.middleware("http")
async def local_boundary(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    if request.headers.get("host") != "127.0.0.1:8765":
        return JSONResponse({"error": "invalid_host"}, status_code=403)
    if request.headers.get("origin") not in (None, ORIGIN):
        return JSONResponse({"error": "invalid_origin"}, status_code=403)
    return await call_next(request)


@app.get("/api/v1/health")
def health() -> dict[str, str]:
    return {"status": "ok", "mode": "historical_research", "version": "0.1.0"}


assets = Path(__file__).resolve().parents[3] / "frontend" / "dist"
if assets.is_dir():
    app.mount("/", StaticFiles(directory=assets, html=True), name="ui")
