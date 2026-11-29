"""Bounded metadata snapshots of an explicitly configured, existing crypto-v2 root.

No writer/initialization/native analytical connection is opened. SQLite mode=ro
participates in WAL; SQLite may maintain its normal reader sidecars.
"""

from collections.abc import Iterator
from contextlib import contextmanager
import hashlib
import os
from pathlib import Path
import re
import sqlite3
from typing import Any, TypeVar

from liqva.crypto_ingest import safe_directory
from liqva.dataset_pins import (
    check_manifest_file,
    check_owner,
    identifier,
    load_pin,
    manifest_for,
    metadata,
    pin_schema,
)
from liqva.ingest import contained_open
from liqva.domain.v2 import digest
from liqva.storage import canonical

MAX_PAGE = 100
MAX_RESPONSE_BYTES = 4 * 1024**2
T = TypeVar("T")


class MetadataError(Exception):
    def __init__(self, code: str, status: int) -> None:
        self.code, self.status = code, status
        super().__init__(code)


def series_id(value: str) -> str:
    if re.fullmatch(r"s2_[0-9a-f]{64}", value) is None:
        raise MetadataError("invalid_parameters", 422)
    return value


def uuid_id(value: str) -> str:
    try:
        return identifier(value)
    except ValueError:
        raise MetadataError("invalid_parameters", 422) from None


def bounded(value: T) -> T:
    if len(canonical(value).encode()) > MAX_RESPONSE_BYTES:
        raise MetadataError("native_metadata_limit", 413)
    return value


def page_limit(limit: int) -> None:
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
        raise MetadataError("invalid_parameters", 422)


class Reader:
    def __init__(self, root: Path | None, owner_root: Path) -> None:
        if root is not None and not root.is_absolute():
            raise ValueError("absolute_native_metadata_root_required")
        self.root, self.owner_root = root, owner_root

    @contextmanager
    def snapshot(self) -> Iterator[sqlite3.Connection]:
        if self.root is None:
            raise MetadataError("native_store_unconfigured", 503)
        try:
            root = safe_directory(self.root)
            # Reject hard links as well as the existing containment/reparse guards.
            names = ["crypto-v2.json", "crypto-v2.sqlite3"]
            names += [
                prefix + suffix
                for prefix in ("crypto-v2.sqlite3", "sync.sqlite3")
                for suffix in ("", "-wal", "-shm", "-journal")
                if (root / (prefix + suffix)).exists()
            ]
            for name in set(names):
                with contained_open(root, name) as handle:
                    if os.fstat(handle.fileno()).st_nlink != 1:
                        raise ValueError("linked_metadata")
            check_owner(root, safe_directory(self.owner_root))
            with metadata(root) as db:
                db.execute("PRAGMA query_only=ON")
                db.execute("PRAGMA busy_timeout=1000")
                db.execute("BEGIN")
                # First read fixes one WAL snapshot for pointers, revisions and pins.
                if db.execute("PRAGMA user_version").fetchone()[0] != 2:
                    raise ValueError("unsupported_v2_metadata_version")
                db.execute("SELECT id,active_id FROM series LIMIT 0")
                db.execute("SELECT id,series_id,manifest,sha256 FROM revisions LIMIT 0")
                pin_schema(db)
                yield db
        except MetadataError:
            raise
        except (FileNotFoundError, PermissionError, sqlite3.OperationalError) as exc:
            # A malformed SQL schema is corrupt, whereas I/O/busy is unavailable.
            corrupt = isinstance(exc, sqlite3.OperationalError) and (
                "no such table" in str(exc) or "no such column" in str(exc)
            )
            raise MetadataError(
                "native_metadata_corrupt" if corrupt else "native_store_unavailable",
                409 if corrupt else 503,
            ) from None
        except (ValueError, KeyError, TypeError, AttributeError, sqlite3.DatabaseError):
            raise MetadataError("native_metadata_corrupt", 409) from None
        except OSError:
            raise MetadataError("native_store_unavailable", 503) from None

    def status(self) -> dict[str, str]:
        try:
            with self.snapshot():
                return {"state": "metadata_readable", "reason": "metadata_connection_validated"}
        except MetadataError as exc:
            state = {
                "native_store_unconfigured": "unconfigured",
                "native_store_unavailable": "unavailable",
            }.get(exc.code, "corrupt")
            return {"state": state, "reason": exc.code}

    def dataset(self, db: sqlite3.Connection, series: str, revision: str) -> dict[str, Any]:
        if (
            db.execute(
                "SELECT 1 FROM revisions WHERE id=? AND series_id=?", (revision, series)
            ).fetchone()
            is None
        ):
            raise MetadataError("revision_unavailable", 410)
        manifest = manifest_for(db, series, identifier(revision))
        assert self.root is not None
        try:
            check_manifest_file(self.root, manifest)
        except ValueError:
            raise MetadataError("native_manifest_unavailable", 410) from None
        return {
            "instrument_id": digest("i2", manifest["identity"]["instrument"]),
            "manifest_sha256": hashlib.sha256(canonical(manifest).encode()).hexdigest(),
            "manifest": manifest,
            "availability": {
                "metadata": "readable",
                "manifest_file": "matches_metadata",
                "artifacts": "not_checked",
                "integrity": "not_checked",
                "rerun": "unknown",
            },
            "capabilities": [],
        }

    def datasets(self, after: str = "", limit: int = 20) -> dict[str, Any]:
        page_limit(limit)
        if after:
            series_id(after)
        with self.snapshot() as db:
            rows = db.execute(
                "SELECT id,active_id FROM series WHERE id>? ORDER BY id LIMIT ?",
                (after, limit + 1),
            ).fetchall()
            result: list[dict[str, Any]] = []
            for series, revision in rows[:limit]:
                if not isinstance(series, str) or re.fullmatch(r"s2_[0-9a-f]{64}", series) is None:
                    raise ValueError("invalid_stored_series")
                if revision is None:
                    raise MetadataError("revision_unavailable", 410)
                result.append(self.dataset(db, series, revision))
                bounded(result)
            return bounded(
                {
                    "items": result,
                    "next_after": rows[limit - 1][0] if len(rows) > limit else None,
                }
            )

    def revision(self, series: str, revision: str) -> dict[str, Any]:
        series_id(series)
        uuid_id(revision)
        with self.snapshot() as db:
            return bounded(self.dataset(db, series, revision))

    def pins(self, after: str = "", limit: int = 20) -> dict[str, Any]:
        page_limit(limit)
        if after:
            uuid_id(after)
        with self.snapshot() as db:
            rows = (
                db.execute(
                    "SELECT id FROM dataset_pins WHERE id>? ORDER BY id LIMIT ?", (after, limit + 1)
                ).fetchall()
                if pin_schema(db)
                else []
            )
            result = []
            for row in rows[:limit]:
                result.append(load_pin(db, row[0]))
                bounded(result)
            return bounded(
                {"items": result, "next_after": rows[limit - 1][0] if len(rows) > limit else None}
            )

    def pin(self, pin_id: str) -> dict[str, Any]:
        uuid_id(pin_id)
        with self.snapshot() as db:
            if (
                not pin_schema(db)
                or db.execute("SELECT 1 FROM dataset_pins WHERE id=?", (pin_id,)).fetchone() is None
            ):
                raise MetadataError("not_found", 404)
            pin = load_pin(db, pin_id)
            dataset = self.dataset(db, series_id(pin["series_id"]), pin["revision_id"])
            if dataset["manifest_sha256"] != pin["manifest_sha256"]:
                raise MetadataError("native_metadata_corrupt", 409)
            return bounded({"pin": pin, "dataset": dataset})
