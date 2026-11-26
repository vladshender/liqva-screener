"""Versioned control metadata; readers use explicit immutable snapshot manifests."""

from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import importlib
import json
import os
import sys
from pathlib import Path
import shutil
import sqlite3
from threading import Lock
from typing import Any
from uuid import NAMESPACE_URL, uuid5

from liqva.domain import Identity


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def file_hash(path: Path) -> str:
    with path.open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def series_key(identity: Identity) -> str:
    return str(uuid5(NAMESPACE_URL, canonical(identity.__dict__)))


class StorageError(Exception):
    pass


@dataclass(frozen=True)
class Limits:
    memory: str = "768MiB"
    spill_bytes: int = 4 * 1024**3
    cap_bytes: int = 20 * 1024**3
    free_floor: int = 2 * 1024**3
    batch_rows: int = 100000


class Store:
    def __init__(self, root: Path, limits: Limits = Limits()) -> None:
        self.root = root.resolve()
        self.root.mkdir(parents=True, exist_ok=True)
        self.limits = limits
        self.heavy = Lock()
        self.writer = (self.root / "writer.lock").open("a+b")
        self.writer.seek(0)
        self.writer.write(b"0")
        self.writer.flush()
        self.writer.seek(0)
        try:
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(self.writer.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl = importlib.import_module("fcntl")
                fcntl.flock(self.writer, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.writer.close()
            raise StorageError("writer_busy") from None
        try:
            with self.db() as db:
                version = db.execute("PRAGMA user_version").fetchone()[0]
                if version not in (0, 1):
                    raise StorageError("schema_unsupported")
                db.executescript("""
                    CREATE TABLE IF NOT EXISTS series(
                        id TEXT PRIMARY KEY, identity_json TEXT NOT NULL, active_id TEXT);
                    CREATE TABLE IF NOT EXISTS import_jobs(
                        id TEXT PRIMARY KEY, request_key TEXT UNIQUE NOT NULL,
                        body_hash TEXT NOT NULL, source_id TEXT NOT NULL,
                        state TEXT NOT NULL, progress INTEGER NOT NULL DEFAULT 0,
                        error TEXT, revision_id TEXT, cancel_requested INTEGER NOT NULL DEFAULT 0,
                        created_us INTEGER NOT NULL, heartbeat_us INTEGER NOT NULL);
                    CREATE TABLE IF NOT EXISTS dataset_revisions(
                        id TEXT PRIMARY KEY, series_id TEXT NOT NULL REFERENCES series(id),
                        manifest_json TEXT NOT NULL, manifest_hash TEXT NOT NULL,
                        available INTEGER NOT NULL DEFAULT 1);
                    PRAGMA user_version=1;
                """)
                db.execute(
                    "UPDATE import_jobs SET state='interrupted', error='process_interrupted' "
                    "WHERE state IN ('queued','running','validating','committing')"
                )
            self.reconcile()
        except BaseException:
            self.close()
            raise

    @contextmanager
    def db(self) -> Iterator[sqlite3.Connection]:
        db = sqlite3.connect(self.root / "control.sqlite3", timeout=5)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA synchronous=FULL")
        db.execute("PRAGMA foreign_keys=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def close(self) -> None:
        self.writer.close()

    def artifact(self, relative: str) -> Path:
        path = (self.root / relative).resolve()
        if not path.is_relative_to(self.root) or path == self.root:
            raise StorageError("artifact_path_invalid")
        return path

    def reconcile(self) -> None:
        with self.db() as db:
            rows = db.execute("SELECT * FROM dataset_revisions").fetchall()
            for row in rows:
                try:
                    if (
                        hashlib.sha256(row["manifest_json"].encode()).hexdigest()
                        != row["manifest_hash"]
                    ):
                        raise StorageError("manifest_corrupt")
                    manifest = json.loads(row["manifest_json"])
                    for part in manifest["partitions"].values():
                        for item in part["files"]:
                            if file_hash(self.artifact(item["path"])) != item["sha256"]:
                                raise StorageError("artifact_corrupt")
                except (OSError, ValueError, KeyError, StorageError):
                    db.execute("UPDATE dataset_revisions SET available=0 WHERE id=?", (row["id"],))

    def snapshot(self, series_id: str, revision_id: str | None = None) -> dict[str, Any]:
        with self.db() as db:
            if revision_id is None:
                row = db.execute("SELECT active_id FROM series WHERE id=?", (series_id,)).fetchone()
                if row is None or row[0] is None:
                    raise StorageError("not_found")
                revision_id = row[0]
            row = db.execute(
                "SELECT * FROM dataset_revisions WHERE id=? AND series_id=?",
                (revision_id, series_id),
            ).fetchone()
            if row is None or not row["available"]:
                raise StorageError("revision_unavailable")
            return dict(json.loads(row["manifest_json"]))

    def series(self) -> list[dict[str, Any]]:
        with self.db() as db:
            return [
                dict(row)
                for row in db.execute(
                    "SELECT s.*,r.available FROM series s JOIN dataset_revisions r ON r.id=s.active_id"
                )
            ]

    def job(self, job_id: str) -> dict[str, Any]:
        with self.db() as db:
            row = db.execute("SELECT * FROM import_jobs WHERE id=?", (job_id,)).fetchone()
            if row is None:
                raise StorageError("not_found")
            return dict(row)

    def admit(self, projected: int) -> None:
        used = 0
        for path in self.root.rglob("*"):
            try:
                if path.is_file():
                    used += path.stat().st_size
            except FileNotFoundError:
                # SQLite may remove a transient WAL/SHM between enumeration and stat.
                continue
        if (
            self.limits.spill_bytes < projected
            or used + projected > self.limits.cap_bytes * 95 // 100
        ):
            raise StorageError("disk_capacity")
        if shutil.disk_usage(self.root).free - projected < self.limits.free_floor:
            raise StorageError("disk_free_floor")
