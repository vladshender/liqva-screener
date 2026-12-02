"""Durable manual facade over the accepted historical sync engine, under app ownership."""

from datetime import datetime, timedelta, timezone
import hashlib
import json
import time
from pathlib import Path
import re
from threading import Lock, Thread
from typing import Any
from uuid import NAMESPACE_URL, uuid4, uuid5

from liqva.observability import event
from liqva.crypto_ingest import ArchiveSource, safe_directory
from liqva.dataset_pins import check_owner
from liqva.domain.v2 import MarketType
from liqva import historical_sync as hs
from liqva.services.jobs import now_us
from liqva.storage import Store, StorageError, canonical

VERSION = "historical-sync-config-v1"
TERMINAL = {"succeeded", "failed", "cancelled", "interrupted"}
# An exception's text is never itself a public reason, even if it looks like a code.
REASONS = {
    "server_backoff",
    "cancelled_or_deadline",
    "unchanged",
    "not_published",
    "checksum_not_published",
    "rate_limited",
    "http_503",
    "timeout",
    "offline_or_interrupted_download",
    "incomplete_download",
    "run_deadline",
    "ingest_cancelled",
    "writer_busy",
    "source_checksum_mismatch",
    "invalid_checksum_document",
    "identity_conflict",
    "facts_regression",
    "coverage_regression",
    "disk_capacity",
    "disk_free_floor",
    "temporary_disk_limit",
    "download_size_limit",
    "redirect_or_url_forbidden",
    "redirect_limit",
    "interrupted",
    "operator_retry",
}


def safe_reason(value: Any) -> str | None:
    return (
        None
        if value is None
        else value
        if isinstance(value, str) and value in REASONS
        else "sync_failed"
    )


def public_receipt(receipt: dict[str, Any]) -> dict[str, Any]:
    objects = receipt.get("objects", [])
    fields = {"key", "state", "attempts", "next_retry", "sha256", "series_id", "revision_id"}
    return {
        "status": receipt["status"],
        "coverage": "unknown",
        "reason": safe_reason(receipt.get("reason")),
        "attempted": str(receipt.get("attempted", 0)),
        "states": {k: str(v) for k, v in receipt.get("states", {}).items()},
        "objects": [
            {
                **{k: str(v) if type(v) is int else v for k, v in item.items() if k in fields},
                "reason": safe_reason(item.get("reason")),
            }
            for item in objects[:100]
        ],
        "total_objects": str(len(objects)),
        "truncated": len(objects) > 100,
    }


class SyncOperations:
    def __init__(self, store: Store, config: hs.Config | None = None) -> None:
        self.store, self.config = store, config
        self.gate = Lock()
        self.stopping = False
        self.persistence_failed = False
        self.thread: Thread | None = None
        self.active_id: str | None = None
        self.control: hs.SyncControl | None = None
        self.config_id: str | None = None
        self.fingerprint: str | None = None
        if config is not None:
            self.validate_config()
            # Stable registration identity; every effective config field is fingerprinted.
            self.config_id = str(
                uuid5(
                    NAMESPACE_URL,
                    canonical(["manual-sync-v1", str(config.owner_root), str(config.output_root)]),
                )
            )
            self.fingerprint = hashlib.sha256(canonical(config.payload()).encode()).hexdigest()
        # Store acquired the cross-process owner before this extension/recovery runs.
        with store.db() as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS sync_operation_schema(version INTEGER NOT NULL CHECK(version=1))"
            )
            versions = db.execute("SELECT version FROM sync_operation_schema").fetchall()
            if not versions:
                db.execute("INSERT INTO sync_operation_schema VALUES(1)")
            elif [tuple(r) for r in versions] != [(1,)]:
                raise ValueError("unsupported_sync_operation_schema")
            db.execute("""CREATE TABLE IF NOT EXISTS sync_operations(
                id TEXT PRIMARY KEY, request_key TEXT UNIQUE NOT NULL, body_hash TEXT NOT NULL,
                config_id TEXT NOT NULL, config_version TEXT NOT NULL, fingerprint TEXT NOT NULL,
                state TEXT NOT NULL, cancel_requested INTEGER NOT NULL DEFAULT 0,
                created_us INTEGER NOT NULL, updated_us INTEGER NOT NULL,
                error TEXT, receipt TEXT)""")
            recovered = db.execute(
                "UPDATE sync_operations SET state='interrupted',error='process_interrupted',"
                "updated_us=? WHERE state IN ('accepted','running')",
                (now_us(),),
            ).rowcount
        if recovered:
            event("manual_sync_finished", stage="interrupted", reason="interrupted", rows=recovered)

    def validate_config(self) -> None:
        config = self.config
        assert config is not None
        if safe_directory(self.store.root) != config.owner_root or self.store.writer.closed:
            raise ValueError("sync_owner_root_mismatch")
        root = safe_directory(config.output_root)
        check_owner(root, config.owner_root)  # Existing binding read-only, never open_progress.
        for symbol, market, variant in config.instruments:
            for day in (config.start, config.end - timedelta(days=1)):
                ArchiveSource(
                    Path("."),
                    "unused.zip",
                    "0" * 64,
                    symbol,
                    MarketType(market),
                    day.isoformat(),
                    variant,
                ).bounds

    def registered(self, config_id: str) -> hs.Config:
        if self.config is None:
            raise StorageError("sync_unconfigured")
        if config_id != self.config_id:
            raise StorageError("not_found")
        return self.config

    def summary(self) -> dict[str, Any]:
        config = self.config
        if config is None:
            return {"state": "unconfigured", "config": None}
        identities = [
            {
                "symbol": symbol,
                "market": market,
                "variant": variant,
                "identity": ArchiveSource(
                    Path("."),
                    "unused.zip",
                    "0" * 64,
                    symbol,
                    MarketType(market),
                    config.start.isoformat(),
                    variant,
                ).series.payload(),
            }
            for symbol, market, variant in config.instruments
        ]
        return {
            "state": "enabled" if config.enabled else "disabled",
            "config": {
                "config_id": self.config_id,
                "version": VERSION,
                "fingerprint": self.fingerprint,
                "start": config.start.isoformat(),
                "end": config.end.isoformat(),
                "instruments": identities,
                "coverage": "unknown",
                "limits": {
                    k: str(v)
                    for k, v in config.payload().items()
                    if k.startswith("max_") or k in {"timeout", "retry_seconds"}
                },
                "refresh_verified": config.refresh_verified,
            },
        }

    def plan(self, config_id: str, after: int, limit: int) -> dict[str, Any]:
        config = self.registered(config_id)
        items = hs.plan(config, datetime.now(timezone.utc))
        return {
            "config_id": config_id,
            "config_fingerprint": self.fingerprint,
            "coverage": "unknown",
            "availability": "unprobed",
            "total": str(len(items)),
            "items": [
                {
                    "key": i.key,
                    "symbol": i.symbol,
                    "market": i.market,
                    "variant": i.variant,
                    "period": i.period,
                }
                for i in items[after : after + limit]
            ],
            "next_after": str(after + limit) if after + limit < len(items) else None,
        }

    @staticmethod
    def payload(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "operation_id": row["id"],
            "config_id": row["config_id"],
            "config_version": row["config_version"],
            "config_fingerprint": row["fingerprint"],
            "state": row["state"],
            "cancellation_requested": bool(row["cancel_requested"]),
            "created_at_us": str(row["created_us"]),
            "updated_at_us": str(row["updated_us"]),
            "error_code": row["error"],
            "receipt": json.loads(row["receipt"]) if row["receipt"] else None,
        }

    def detail(self, operation_id: str) -> dict[str, Any]:
        with self.store.db() as db:
            row = db.execute("SELECT * FROM sync_operations WHERE id=?", (operation_id,)).fetchone()
            if row is None:
                raise StorageError("not_found")
            return self.payload(dict(row))

    def list(self, after: str, limit: int) -> dict[str, Any]:
        with self.store.db() as db:
            rows = db.execute(
                "SELECT * FROM sync_operations WHERE id>? ORDER BY id LIMIT ?", (after, limit + 1)
            ).fetchall()
            return {
                "items": [self.payload(dict(r)) for r in rows[:limit]],
                "next_after": rows[limit - 1]["id"] if len(rows) > limit else None,
            }

    def start(self, key: str, body: dict[str, str]) -> dict[str, Any]:
        if re.fullmatch(r"[!-~]{1,128}", key) is None:
            raise StorageError("invalid_parameters")
        body_hash = hashlib.sha256(canonical(body).encode()).hexdigest()
        with self.gate:
            with self.store.db() as db:
                row = db.execute(
                    "SELECT * FROM sync_operations WHERE request_key=?", (key,)
                ).fetchone()
                if row:
                    if row["body_hash"] != body_hash or (
                        self.config is not None
                        and (
                            self.config_id != row["config_id"]
                            or self.fingerprint != row["fingerprint"]
                        )
                    ):
                        raise StorageError("idempotency_conflict")
                    return self.payload(dict(row))
            config = self.registered(body["config_id"])
            if body["config_version"] != VERSION or body["config_fingerprint"] != self.fingerprint:
                raise StorageError("sync_config_conflict")
            if not config.enabled:
                raise StorageError("sync_disabled")
            if (
                self.stopping
                or self.persistence_failed
                or not self.store.heavy.acquire(blocking=False)
            ):
                raise StorageError("job_busy")
            launched = False
            try:
                self.validate_config()
                # Join a previously finished worker before replacing its lifecycle handle.
                if self.thread is not None:
                    self.thread.join()
                operation_id = str(uuid4())
                control = hs.SyncControl(config.max_seconds)
                thread = Thread(
                    target=self.run, args=(operation_id, control), name="manual-sync", daemon=False
                )
                with self.store.db() as db:
                    db.execute(
                        "INSERT INTO sync_operations(id,request_key,body_hash,config_id,config_version,"
                        "fingerprint,state,created_us,updated_us) VALUES(?,?,?,?,?,?,'accepted',?,?)",
                        (
                            operation_id,
                            key,
                            body_hash,
                            self.config_id,
                            VERSION,
                            self.fingerprint,
                            now_us(),
                            now_us(),
                        ),
                    )
                self.active_id, self.control, self.thread = operation_id, control, thread
                try:
                    thread.start()
                except BaseException:
                    self.finish(operation_id, "failed", "sync_failed", None)
                    self.thread = None
                    raise
                launched = True
                return self.detail(operation_id)
            finally:
                if not launched:
                    self.store.heavy.release()

    def finish(
        self, operation_id: str, state: str, error: str | None, receipt: dict[str, Any] | None
    ) -> None:
        with self.store.db() as db:
            db.execute(
                "UPDATE sync_operations SET state=?,error=?,receipt=?,updated_us=? WHERE id=?",
                (state, error, canonical(receipt) if receipt else None, now_us(), operation_id),
            )

    def run(self, operation_id: str, control: hs.SyncControl) -> None:
        started = time.monotonic()
        event("manual_sync_started", operation_id=operation_id, stage="running")
        try:
            self.finish(operation_id, "running", None, None)
            event("manual_sync_stage", operation_id=operation_id, stage="running")
            assert self.config is not None
            actual = hs.sync_owned(self.config, control)
            receipt = public_receipt(actual)
            # Deferred objects may retain cancellation reasons from an earlier cycle.
            cancelled = control.is_cancelled() and (
                actual.get("reason") == "cancelled_or_deadline"
                or any(i.get("reason") == "ingest_cancelled" for i in actual.get("objects", []))
            )
            state = (
                "cancelled"
                if cancelled
                else "succeeded"
                if receipt["status"] in {"ok", "bounded"}
                else "failed"
            )
            error = (
                None
                if state == "succeeded"
                else "cancelled"
                if cancelled
                else "sync_" + receipt["status"]
            )
            self.finish(operation_id, state, error, receipt)
            event(
                "manual_sync_finished",
                operation_id=operation_id,
                stage=state,
                reason=error,
                duration_ms=(time.monotonic() - started) * 1000,
            )
        except Exception as exc:
            event("manual_sync_failed", operation_id=operation_id, stage="persist", error=exc)
            try:
                self.finish(
                    operation_id,
                    "cancelled" if control.is_cancelled() else "failed",
                    "cancelled" if control.is_cancelled() else "sync_failed",
                    None,
                )
                event(
                    "manual_sync_finished",
                    operation_id=operation_id,
                    stage="cancelled" if control.is_cancelled() else "failed",
                    duration_ms=(time.monotonic() - started) * 1000,
                )
            except Exception as exc:
                # Keep uncertain persisted state for owned restart reconciliation. Do not
                # launch more manual work or leak a native/SQLite exception via Thread.run.
                self.persistence_failed = True
                event(
                    "manual_sync_persistence_failed",
                    operation_id=operation_id,
                    stage="persist",
                    error=exc,
                )
        finally:
            # sync_owned has closed native, progress DB and temporary files before returning.
            self.store.heavy.release()

    def cancel(self, operation_id: str) -> dict[str, Any]:
        with self.gate:
            job = self.detail(operation_id)
            if job["state"] not in TERMINAL:
                self.persist_cancel(operation_id)
                if self.active_id == operation_id and self.control is not None:
                    self.control.cancel()
            return self.detail(operation_id)

    def persist_cancel(self, operation_id: str) -> None:
        with self.store.db() as db:
            db.execute(
                "UPDATE sync_operations SET cancel_requested=1,updated_us=? WHERE id=? "
                "AND state IN ('accepted','running')",
                (now_us(), operation_id),
            )

    def close(self) -> None:
        with self.gate:
            self.stopping = True
            active_id = self.active_id
            control = self.control
            thread = self.thread
        try:
            if active_id is not None:
                # Shutdown does not depend on detail reads or a successful ledger write.
                self.persist_cancel(active_id)
        except Exception as exc:
            self.persistence_failed = True
            event(
                "manual_sync_shutdown_persistence_failed",
                operation_id=active_id,
                stage="shutdown",
                error=exc,
            )
        finally:
            try:
                if control is not None:
                    control.cancel()
            finally:
                if thread is not None:
                    thread.join()
