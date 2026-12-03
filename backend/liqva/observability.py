"""Bounded, allowlisted local events. Callers never supply log messages or tracebacks."""

from contextlib import contextmanager, nullcontext
from collections.abc import Iterator
from datetime import datetime, timezone
from contextvars import ContextVar
from functools import wraps
import json
import logging
from logging.handlers import RotatingFileHandler
import math
import os
from pathlib import Path
import re
import stat
import sys
from threading import RLock
import time
from typing import Any, Callable, ParamSpec, TypeVar
from uuid import uuid4

MAX_BYTES = 10 * 1024 * 1024
BACKUPS = 3
EVENTS = {
    "study_started",
    "study_succeeded",
    "study_failed",
    "fx_reader_started",
    "fx_reader_complete",
    "fx_reader_failed",
    "fx_reader_incomplete",
    "app_lifespan_ready",
    "server_failed",
    "server_interrupted",
    "app_stopped",
    "app_failed",
    "http_finished",
    "http_failed",
    "manual_sync_started",
    "manual_sync_stage",
    "manual_sync_finished",
    "manual_sync_failed",
    "manual_sync_persistence_failed",
    "manual_sync_shutdown_persistence_failed",
    "fx_started",
    "fx_stage",
    "fx_succeeded",
    "fx_failed",
    "fx_cancelled",
    "fx_interrupted",
}
STAGES = {
    "preparing",
    "worker",
    "validating",
    "committing",
    "read",
    "startup",
    "shutdown",
    "request",
    "running",
    "persist",
    "ingest",
    "verify",
    "validated",
    "renamed",
    "pre_commit",
    "succeeded",
    "failed",
    "cancelled",
    "interrupted",
}
REASONS = {
    "study_timeout",
    "study_child_crashed",
    "study_preparation_failed",
    "study_publication_failed",
    "study_validation_failed",
    "study_worker_failed",
    "incomplete",
    "server_bind_failed",
    "server_startup_failed",
    "server_error",
    "internal_error",
    "failed",
    "cancelled",
    "interrupted",
    "sync_failed",
    "sync_partial",
    "sync_error",
    "capacity_busy",
    "owned_by_app_or_headless",
    "ingest_cancelled",
    "fx_root_missing",
    "fx_revision_unavailable",
    "fx_entry_limit",
    "fx_disk_admission",
    "fx_metadata_missing",
    "invalid_parameters",
    "not_found",
    "session_required",
    "host_forbidden",
    "origin_forbidden",
    "csrf_forbidden",
    "payload_too_large",
}
LOGGER = logging.getLogger("liqva.events")
LOGGER.propagate = False
_gate = RLock()
_fallback_at = float("-inf")
terminal_reported: ContextVar[bool] = ContextVar("log_terminal", default=False)
operation_id: ContextVar[str | None] = ContextVar("log_operation", default=None)
P = ParamSpec("P")
T = TypeVar("T")


def fallback() -> None:
    """No exception text, recursion or unbounded repeated disk-full diagnostics."""
    global _fallback_at
    now = time.monotonic()
    if now - _fallback_at < 60:
        return
    _fallback_at = now
    try:
        sys.stderr.write("WARNING logging_sink_failed\n")
    except Exception:
        pass


def _check_log_directory(directory: Path) -> None:
    # Inspect lexical ancestors before resolving: resolve() would hide a junction.
    for candidate in (*directory.parents, directory):
        try:
            info = candidate.lstat()
        except FileNotFoundError:
            continue
        if not stat.S_ISDIR(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise OSError("unsafe_log_directory")


def _check_log_sink(directory: Path) -> None:
    _check_log_directory(directory)
    for name in ("events.jsonl", *(f"events.jsonl.{i}" for i in range(1, BACKUPS + 1))):
        try:
            info = (directory / name).lstat()
        except FileNotFoundError:
            continue
        if (
            not stat.S_ISREG(info.st_mode)
            or info.st_nlink != 1
            or getattr(info, "st_file_attributes", 0) & 0x400
        ):
            raise OSError("unsafe_log_file")


class SafeFile(RotatingFileHandler):
    def emit(self, record: logging.LogRecord) -> None:
        try:
            _check_log_sink(Path(self.baseFilename).parent)
            super().emit(record)
        except Exception:
            fallback()

    def handleError(self, record: logging.LogRecord) -> None:
        fallback()


class SafeConsole(logging.StreamHandler[Any]):
    def handleError(self, record: logging.LogRecord) -> None:
        fallback()


def setup(debug: bool = False) -> None:
    with _gate:
        LOGGER.setLevel(logging.DEBUG if debug else logging.INFO)
        consoles = [h for h in LOGGER.handlers if isinstance(h, SafeConsole)]
        if not consoles:
            LOGGER.addHandler(SafeConsole())
        else:
            for handler in consoles:
                handler.stream = sys.stderr


@contextmanager
def owned_file(owner_root: Path) -> Iterator[None]:
    """Only while caller holds the existing owner; close before owner release."""
    handler = None
    try:
        with _gate:
            if ".." in owner_root.parts:
                raise OSError("unsafe_log_directory")
            owner_root = owner_root.absolute()
            _check_log_directory(owner_root)
            directory = owner_root.with_name(owner_root.name + "-logs")
            _check_log_sink(directory)
            directory.mkdir(parents=True, exist_ok=True)
            _check_log_sink(directory)
            path = directory / "events.jsonl"
            if not any(
                isinstance(h, SafeFile) and h.baseFilename == str(path) for h in LOGGER.handlers
            ):
                handler = SafeFile(path, maxBytes=MAX_BYTES, backupCount=BACKUPS, encoding="utf-8")
                LOGGER.addHandler(handler)
    except Exception:
        fallback()
    try:
        yield
    finally:
        if handler is not None:
            try:
                with _gate:
                    LOGGER.removeHandler(handler)
                    handler.close()
            except Exception:
                fallback()


def event(
    name: str, *, error: BaseException | None = None, debug: bool = False, **fields: Any
) -> None:
    """Drop unknown fields/values before either formatter; no messages/locals/URLs."""
    try:
        if not LOGGER.handlers:
            setup()
        level = (
            logging.DEBUG
            if debug
            else logging.ERROR
            if error or name == "server_failed"
            else logging.INFO
        )
        if not LOGGER.isEnabledFor(level):
            return
        payload: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": logging.getLevelName(level),
            "event": name if name in EVENTS else "app_failed",
            "module": "fx_store"
            if name.startswith("fx_")
            else "study_history"
            if name.startswith("study_")
            else "sync_operations"
            if name.startswith("manual_sync_")
            else "api",
            "pid": os.getpid(),
            "version": "0.1.0",
        }
        fields.setdefault("operation_id", operation_id.get())
        for key in ("operation_id", "request_id", "job_id"):
            value = fields.get(key)
            if isinstance(value, str) and re.fullmatch(
                r"[0-9a-f]{32}|[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}", value
            ):
                payload[key] = value
        stage = fields.get("stage")
        if stage in STAGES:
            payload["stage"] = stage
        reason = fields.get("reason")
        if isinstance(reason, str):
            payload["reason"] = reason if reason in REASONS else "failed"
        for key in ("duration_ms", "rows", "bytes", "status"):
            value = fields.get(key)
            if (
                isinstance(value, (int, float))
                and not isinstance(value, bool)
                and math.isfinite(value)
                and 0 <= value <= 1e18
            ):
                payload[key] = value
        if error is not None:
            payload["exception_type"] = (
                type(error).__name__ if type(error).__module__ == "builtins" else "ApplicationError"
            )
            frames = []
            tb = error.__traceback__
            while tb is not None:
                code = tb.tb_frame.f_code
                if "liqva" in Path(code.co_filename).parts:
                    frames.append(
                        {
                            "module": Path(code.co_filename).stem[:64],
                            "function": code.co_name[:64],
                            "line": tb.tb_lineno,
                        }
                    )
                tb = tb.tb_next
            payload["frames"] = frames[-8:]
        wire = json.dumps(payload, ensure_ascii=True, separators=(",", ":"))
        if len(wire) < 4096:
            LOGGER.log(level, wire)
    except Exception:
        fallback()


def failure_reason(error: BaseException) -> str:
    value = error.args[0] if len(error.args) == 1 else None
    return value if isinstance(value, str) and value in REASONS else "failed"


def fx_operation(stage: str) -> Callable[[Callable[P, T]], Callable[P, T]]:
    def decorate(function: Callable[P, T]) -> Callable[P, T]:
        @wraps(function)
        def run(*args: P.args, **kwargs: P.kwargs) -> T:
            token = operation_id.set(str(uuid4()))
            reported = terminal_reported.set(False)
            started = time.monotonic()
            event("fx_started", stage=stage)
            try:
                result = function(*args, **kwargs)
                if not terminal_reported.get():
                    event(
                        "fx_succeeded", stage=stage, duration_ms=(time.monotonic() - started) * 1000
                    )
                return result
            except BaseException as exc:
                if not terminal_reported.get():
                    cancelled = isinstance(exc, ValueError) and exc.args == ("ingest_cancelled",)
                    interrupted = isinstance(exc, KeyboardInterrupt)
                    event(
                        "fx_cancelled"
                        if cancelled
                        else "fx_interrupted"
                        if interrupted
                        else "fx_failed",
                        stage=stage,
                        reason="cancelled"
                        if cancelled
                        else "interrupted"
                        if interrupted
                        else failure_reason(exc),
                        error=None
                        if cancelled or interrupted or failure_reason(exc) != "failed"
                        else exc,
                        duration_ms=(time.monotonic() - started) * 1000,
                    )
                raise
            finally:
                terminal_reported.reset(reported)
                operation_id.reset(token)

        return run

    return decorate


@contextmanager
def fx_boundary(root: Path, disk: bool) -> Iterator[None]:
    with owned_file(root) if disk else nullcontext():
        started = time.monotonic()
        event("fx_stage", stage="running")
        try:
            yield
        except BaseException as exc:
            cancelled = isinstance(exc, ValueError) and exc.args == ("ingest_cancelled",)
            interrupted = isinstance(exc, KeyboardInterrupt)
            event(
                "fx_cancelled" if cancelled else "fx_interrupted" if interrupted else "fx_failed",
                stage="running",
                reason="cancelled"
                if cancelled
                else "interrupted"
                if interrupted
                else failure_reason(exc),
                error=None if cancelled or interrupted or failure_reason(exc) != "failed" else exc,
                duration_ms=(time.monotonic() - started) * 1000,
            )
            terminal_reported.set(True)
            raise
        else:
            event("fx_succeeded", stage="running", duration_ms=(time.monotonic() - started) * 1000)
            terminal_reported.set(True)
