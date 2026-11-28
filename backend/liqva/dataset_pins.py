"""Immutable data pins in the existing crypto-v2 metadata; no run/restore claims.

Native operations are synchronous: the application caller owns its writer/heavy
reservation until return. The offline CLI takes the actual owner and v2 writer locks.
"""

import argparse
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from datetime import date
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import time
from typing import Any
from uuid import UUID, uuid4

import duckdb

from liqva.crypto_ingest import (
    FACTS,
    MAX_METADATA,
    SCHEMA,
    WRITER,
    ArchiveSource,
    Control,
    safe_directory,
    sigint_cancellation,
    snapshot,
    verify,
    writer_root,
)
from liqva.domain.v2 import MarketType
from liqva.ingest import contained_open
from liqva.ownership import owner
from liqva.storage import canonical

FORMAT = "dataset-pin-v1"
MAX_FACT_ROWS = 10_000
MAX_FACT_BYTES = 64 * 1024**2
MAX_FACT_DAYS = 31


def identifier(value: str) -> str:
    if str(UUID(value)) != value:
        raise ValueError("invalid_pin_or_revision_id")
    return value


@contextmanager
def metadata(root: Path, *, write: bool = False) -> Iterator[sqlite3.Connection]:
    """Open existing v2 metadata only, without PR03 job recovery or active changes."""
    root = safe_directory(root)
    with contained_open(root, "crypto-v2.json") as handle:
        if handle.read(1024) != canonical({"format": "crypto-ingest-root-v2"}).encode():
            raise ValueError("invalid_v2_root_marker")
    for suffix in ("", "-wal", "-shm", "-journal"):
        name = "crypto-v2.sqlite3" + suffix
        safe_directory(root / name)
        if not suffix or (root / name).exists():
            with contained_open(root, name):
                pass
    mode = "rw" if write else "ro"
    with closing(
        sqlite3.connect((root / "crypto-v2.sqlite3").as_uri() + "?mode=" + mode, uri=True)
    ) as db:
        if db.execute("PRAGMA user_version").fetchone()[0] != 2:
            raise ValueError("unsupported_v2_metadata_version")
        if write:
            db.execute("PRAGMA synchronous=FULL")
        yield db


def pin_schema(db: sqlite3.Connection, *, create: bool = False) -> bool:
    """Versioned additive extension; DDL and first pin share one transaction."""
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if "dataset_pins" not in tables and "dataset_pin_schema" not in tables:
        if not create:
            return False
        db.execute("CREATE TABLE dataset_pin_schema(version INTEGER NOT NULL CHECK(version=1))")
        db.execute("INSERT INTO dataset_pin_schema VALUES(1)")
        db.execute(
            "CREATE TABLE dataset_pins(id TEXT PRIMARY KEY, payload TEXT NOT NULL, sha256 TEXT NOT NULL)"
        )
        for operation in ("UPDATE", "DELETE"):
            db.execute(
                f"CREATE TRIGGER dataset_pins_no_{operation.lower()} BEFORE {operation} "
                "ON dataset_pins BEGIN SELECT RAISE(ABORT,'immutable_dataset_pin'); END"
            )
        return True
    if not {"dataset_pin_schema", "dataset_pins"} <= tables or db.execute(
        "SELECT version FROM dataset_pin_schema"
    ).fetchall() != [(1,)]:
        raise ValueError("unsupported_pin_metadata_version")
    return True


def manifest_for(db: sqlite3.Connection, series: str, revision: str) -> dict[str, Any]:
    identifier(revision)
    result = snapshot(db, series, revision)
    if result.get("version") != "crypto-snapshot-v2":
        raise ValueError("unsupported_manifest_version")
    if result.get("series_id") != series or result.get("revision_id") != revision:
        raise ValueError("pin_identity_mismatch")
    # Only PR03's qualified identity/profile/schema is supported; never invent missing specs.
    identity = result["identity"]
    instrument = identity["instrument"]
    expected = ArchiveSource(
        Path("."),
        "unused.zip",
        "0" * 64,
        instrument["symbol"],
        MarketType(instrument["market"]),
        "2025-01-01",
        "no-header",
    ).series
    if (
        expected.id != series
        or expected.payload() != identity
        or result["writer"]
        != {
            "id": WRITER,
            "schema": SCHEMA,
            "compression": "ZSTD",
            "level": "3",
            "row_group_size": "122880",
            "ordering": ["trade_time_us", "source_event_id"],
        }
    ):
        raise ValueError("unsupported_pinned_profiles")
    if not result["partitions"] or result.get("coverage") != "unknown":
        raise ValueError("unsupported_pinned_quality")
    origins: dict[str, list[str]] = {}
    for day, part in result["partitions"].items():
        if date.fromisoformat(day).isoformat() != day or not re.fullmatch(
            r"revision-[0-9a-f-]{36}/" + re.escape(day) + r"\.parquet", part["path"]
        ):
            raise ValueError("unsafe_pin_reference")
        origin = identifier(part["path"].split("/")[0][9:])
        origins.setdefault(origin, []).append(day)
        if (
            any(not re.fullmatch(r"[0-9a-f]{64}", part[k]) for k in ("sha256", "semantic_sha256"))
            or not isinstance(part["rows"], str)
            or re.fullmatch(r"[1-9][0-9]*", part["rows"]) is None
        ):
            raise ValueError("invalid_pin_partition")
    # Check each origin once; do not retain all historical manifests in memory.
    for origin, days in origins.items():
        ancestor = result if origin == revision else snapshot(db, series, origin)
        if (
            ancestor.get("series_id") != series
            or ancestor.get("revision_id") != origin
            or any(
                ancestor.get("partitions", {}).get(day) != result["partitions"][day] for day in days
            )
        ):
            raise ValueError("pin_reference_identity_mismatch")
    return result


def load_pin(db: sqlite3.Connection, pin_id: str) -> dict[str, Any]:
    identifier(pin_id)
    if not pin_schema(db):
        raise ValueError("pin_not_found")
    row = db.execute(
        "SELECT payload,sha256 FROM dataset_pins WHERE id=? AND length(CAST(payload AS BLOB))<=?",
        [pin_id, MAX_METADATA],
    ).fetchone()
    if row is None:
        raise ValueError("pin_not_found_or_corrupt")
    if hashlib.sha256(row[0].encode()).hexdigest() != row[1]:
        raise ValueError("pin_metadata_corrupt")
    result: dict[str, Any] = json.loads(row[0])
    if result.get("version") != FORMAT:
        raise ValueError("unsupported_pin_version")
    if result.get("pin_id") != pin_id:
        raise ValueError("pin_identity_mismatch")
    return result


def resolve(root: Path, pin_id: str) -> tuple[dict[str, Any], dict[str, Any]]:
    with metadata(root) as db:
        pin = load_pin(db, pin_id)
        manifest = manifest_for(db, pin["series_id"], pin["revision_id"])
        if hashlib.sha256(canonical(manifest).encode()).hexdigest() != pin["manifest_sha256"]:
            raise ValueError("pinned_manifest_corrupt")
    return pin, manifest


def check_manifest_file(root: Path, manifest: dict[str, Any]) -> None:
    try:
        with contained_open(
            root, "revision-" + manifest["revision_id"] + "/manifest.json"
        ) as handle:
            if os.fstat(handle.fileno()).st_nlink != 1:
                raise ValueError("pinned_manifest_file_link")
            if handle.read(MAX_METADATA + 1) != canonical(manifest).encode():
                raise ValueError("pinned_manifest_file_corrupt")
    except FileNotFoundError:
        raise ValueError("pinned_manifest_file_missing") from None


def verify_manifest(root: Path, manifest: dict[str, Any], control: Control) -> None:
    check_manifest_file(root, manifest)
    try:
        for part in manifest["partitions"].values():
            control.check()
            with contained_open(root, part["path"]) as handle:
                if os.fstat(handle.fileno()).st_nlink != 1:
                    raise ValueError("pinned_artifact_link")
        verify(root, manifest["series_id"], manifest["revision_id"], control=control)
    except FileNotFoundError:
        raise ValueError("pinned_artifact_missing") from None


def create_owned(
    root: Path,
    series: str,
    revision: str,
    *,
    control: Control | None = None,
    hook: Callable[[str], None] = lambda _: None,
) -> dict[str, Any]:
    """Caller owns actual app writer/heavy; retain both until native cleanup returns."""
    control = control or Control()
    identifier(revision)
    # Require existing marked metadata before writer_root can initialize anything.
    with metadata(root):
        pass
    with writer_root(root) as root, metadata(root, write=True) as db:
        manifest = manifest_for(db, series, revision)
        verify_manifest(root, manifest, control)
        control.check()
        result = {
            "version": FORMAT,
            "pin_id": str(uuid4()),
            "series_id": series,
            "revision_id": revision,
            "manifest_sha256": hashlib.sha256(canonical(manifest).encode()).hexdigest(),
            "created_at_us": str(time.time_ns() // 1000),
        }
        wire = canonical(result)
        hook("verified")
        control.check()
        with db:
            db.execute("BEGIN IMMEDIATE")
            pin_schema(db, create=True)
            hook("schema")
            control.check()
            db.execute(
                "INSERT INTO dataset_pins VALUES(?,?,?)",
                [result["pin_id"], wire, hashlib.sha256(wire.encode()).hexdigest()],
            )
            hook("inserted")
            control.check()
        # A crash here may leave a complete pin, which list can discover by its ID.
        hook("committed")
        return result


def show(root: Path, pin_id: str) -> dict[str, Any]:
    """Metadata existence is independent of bytes availability and integrity."""
    with metadata(root) as db:
        return load_pin(db, pin_id)


def list_pins(root: Path, *, after: str = "", limit: int = 100) -> list[dict[str, Any]]:
    if after:
        identifier(after)
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError("invalid_pin_list_limit")
    with metadata(root) as db:
        if not pin_schema(db):
            return []
        return [
            load_pin(db, row[0])
            for row in db.execute(
                "SELECT id FROM dataset_pins WHERE id>? ORDER BY id LIMIT ?", [after, limit]
            ).fetchall()
        ]


def checked(root: Path, pin_id: str, control: Control) -> dict[str, Any]:
    pin, manifest = resolve(root, pin_id)
    verify_manifest(root, manifest, control)
    return manifest


def unavailable(exc: Exception) -> dict[str, Any]:
    # Do not put paths/native SQL/errors in operator output.
    reason = (
        str(exc)
        if isinstance(exc, ValueError) and re.fullmatch(r"[a-z_]{1,80}", str(exc))
        else type(exc).__name__
    )
    return {"status": "unavailable", "reason": reason}


def verify_pin(root: Path, pin_id: str, *, control: Control | None = None) -> dict[str, Any]:
    try:
        manifest = checked(root, pin_id, control or Control())
        return {
            "status": "integrity_verified_local",
            "pin_id": pin_id,
            "revision_id": manifest["revision_id"],
            "coverage": manifest["coverage"],
        }
    except Exception as exc:
        return unavailable(exc)


def read_facts(
    root: Path,
    pin_id: str,
    start: str,
    end: str,
    *,
    max_rows: int = MAX_FACT_ROWS,
    control: Control | None = None,
) -> dict[str, Any]:
    """Bounded [start,end) UTC days; overflow is unavailable, never partial facts."""
    control = control or Control()
    native: duckdb.DuckDBPyConnection | None = None
    try:
        first, last = date.fromisoformat(start), date.fromisoformat(end)
        if (
            first.isoformat() != start
            or last.isoformat() != end
            or not 1 <= (last - first).days <= MAX_FACT_DAYS
            or type(max_rows) is not int
            or not 1 <= max_rows <= MAX_FACT_ROWS
        ):
            raise ValueError("invalid_pin_fact_bounds")
        manifest = checked(root, pin_id, control)
        parts = [p for d, p in sorted(manifest["partitions"].items()) if start <= d < end]
        if not parts:
            raise ValueError("pinned_range_unobserved")
        if sum(int(p["rows"]) for p in parts) > max_rows:
            raise ValueError("pinned_fact_row_limit")
        paths = [str(root / p["path"]) for p in parts]
        if sum(Path(p).stat().st_size for p in paths) > MAX_FACT_BYTES:
            raise ValueError("pinned_fact_byte_limit")
        native = duckdb.connect(
            config={"memory_limit": "128MiB", "threads": 1, "max_temp_directory_size": "0B"}
        )
        with control.lock:
            control.native = native
        control.check()
        rows = native.execute(
            f"SELECT {FACTS} FROM read_parquet(?) ORDER BY trade_time_us,source_event_id LIMIT ?",
            [paths, max_rows + 1],
        ).fetchall()
        if len(rows) > max_rows:
            raise ValueError("pinned_fact_row_limit")
        control.check()
        return {
            "status": "integrity_verified_local",
            "pin_id": pin_id,
            "revision_id": manifest["revision_id"],
            "coverage": "unknown",
            "columns": FACTS.split(","),
            "facts": [
                [
                    format(v, "f") if isinstance(v, Decimal) else str(v) if type(v) is int else v
                    for v in row
                ]
                for row in rows
            ],
        }
    except Exception as exc:
        return unavailable(exc)
    finally:
        with control.lock:
            control.native = None
            if native is not None:
                native.close()


def check_owner(root: Path, owner_root: Path) -> None:
    if root == owner_root or root.is_relative_to(owner_root) or owner_root.is_relative_to(root):
        raise ValueError("separate_owner_and_v2_roots_required")
    if (root / "sync.sqlite3").exists():
        for suffix in ("", "-wal", "-shm", "-journal"):
            name = "sync.sqlite3" + suffix
            safe_directory(root / name)
            if not suffix or (root / name).exists():
                with contained_open(root, name):
                    pass
        with closing(
            sqlite3.connect((root / "sync.sqlite3").as_uri() + "?mode=ro", uri=True)
        ) as db:
            if db.execute("SELECT owner FROM binding").fetchall() != [(str(owner_root),)]:
                raise ValueError("sync_owner_root_mismatch")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("create", "show", "list", "verify", "facts"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--owner-root", type=Path)
    parser.add_argument("--series-id")
    parser.add_argument("--revision")
    parser.add_argument("--pin-id")
    parser.add_argument("--start")
    parser.add_argument("--end")
    parser.add_argument("--after", default="")
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument("--max-rows", type=int, default=MAX_FACT_ROWS)
    args = parser.parse_args()
    try:
        root = safe_directory(args.root)
        if args.command == "list":
            result: Any = {"pins": list_pins(root, after=args.after, limit=args.limit)}
        elif args.command == "show":
            result = show(root, args.pin_id or "")
        else:
            if args.owner_root is None:
                raise ValueError("actual_owner_root_required")
            with metadata(root):
                pass
            owner_root = safe_directory(args.owner_root)
            check_owner(root, owner_root)
            control = Control()
            with owner(owner_root), sigint_cancellation(control):
                if args.command == "create":
                    result = create_owned(
                        root, args.series_id or "", args.revision or "", control=control
                    )
                else:
                    with writer_root(root):
                        result = (
                            verify_pin(root, args.pin_id or "", control=control)
                            if args.command == "verify"
                            else read_facts(
                                root,
                                args.pin_id or "",
                                args.start or "",
                                args.end or "",
                                max_rows=args.max_rows,
                                control=control,
                            )
                        )
        print(json.dumps(result, ensure_ascii=True, indent=2))
        if result.get("status") == "unavailable":
            raise SystemExit(2)
    except Exception as exc:
        print(json.dumps(unavailable(exc)))
        raise SystemExit(2) from None


if __name__ == "__main__":
    main()
