"""PO-P09 scoped offline snapshots. No task, transport, activation or deletion.

The owned service caller retains the real application writer/heavy reservation
until return. CLI acquires that same OS owner lock; both use the v2 writer lock.
Implemented metadata, completed studies and optional validated sync settings are
application artifacts. No market files are needed to read retained study outputs.
"""

import argparse
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import sqlite3
import time
from typing import Any, BinaryIO
from uuid import uuid4

import duckdb

from liqva import hypothesis_history as hypotheses
from liqva.crypto_ingest import (
    Control,
    MAX_METADATA,
    SCHEMA,
    safe_directory,
    semantic_hash,
    sigint_cancellation,
    sync_directory,
    writer_root,
)
from liqva.dataset_pins import (
    check_owner,
    identifier,
    load_pin,
    manifest_for,
    metadata,
    pin_schema,
    unavailable,
    verify_manifest,
)
from liqva.historical_sync import load_config
from liqva.ingest import bounded_json, contained_open
from liqva.ownership import owner
from liqva.storage import Limits, canonical
from liqva.study_job_contract import JOB_DDL as STUDY_JOB_DDL, streamed_links
from liqva.study_history import (
    DDL as STUDY_DDL,
    TRIGGERS as STUDY_TRIGGERS,
    artifact_paths as study_artifacts,
    has_history,
    study_file_limit,
    verify_record as verify_study,
)

FORMAT = "liqva-scoped-backup-v1"
POLICY = "implemented-artifacts-v1"
MAX_FILES = 10_000
MAX_MANIFEST = 4 * 1024**2  # Room for the records of MAX_FILES files.
MAX_DB = 64 * 1024**2
TABLES = {
    "crypto-v2.sqlite3": {
        "series": "id TEXT PRIMARY KEY, active_id TEXT",
        "revisions": "id TEXT PRIMARY KEY, series_id TEXT NOT NULL, manifest TEXT NOT NULL, sha256 TEXT NOT NULL",
        "jobs": "id TEXT PRIMARY KEY, series_id TEXT NOT NULL, source_key TEXT NOT NULL, state TEXT NOT NULL, revision_id TEXT, error TEXT",
        "dataset_pin_schema": "version INTEGER NOT NULL CHECK(version=1)",
        "dataset_pins": "id TEXT PRIMARY KEY, payload TEXT NOT NULL, sha256 TEXT NOT NULL",
    },
    "sync.sqlite3": {
        "binding": "owner TEXT NOT NULL",
        "server_retry": "until_epoch INTEGER NOT NULL",
        "objects": "key TEXT PRIMARY KEY, state TEXT NOT NULL, attempts INTEGER NOT NULL, next_retry INTEGER NOT NULL, reason TEXT, sha256 TEXT, series_id TEXT, revision_id TEXT",
    },
    "control.sqlite3": {
        "hypothesis_runs": hypotheses.RUN_DDL,
        "hypothesis_jobs": hypotheses.JOB_DDL,
        "study_runs": STUDY_DDL,
        "study_jobs": STUDY_JOB_DDL,
        "sync_operation_schema": "version INTEGER NOT NULL CHECK(version=1)",
        "sync_operations": (
            "id TEXT PRIMARY KEY, request_key TEXT UNIQUE NOT NULL, body_hash TEXT NOT NULL, "
            "config_id TEXT NOT NULL, config_version TEXT NOT NULL, fingerprint TEXT NOT NULL, "
            "state TEXT NOT NULL, cancel_requested INTEGER NOT NULL DEFAULT 0, "
            "created_us INTEGER NOT NULL, updated_us INTEGER NOT NULL, error TEXT, receipt TEXT"
        ),
        "series": "id TEXT PRIMARY KEY, identity_json TEXT NOT NULL, active_id TEXT",
        "import_jobs": (
            "id TEXT PRIMARY KEY, request_key TEXT UNIQUE NOT NULL, "
            "body_hash TEXT NOT NULL, source_id TEXT NOT NULL, state TEXT NOT NULL, "
            "progress INTEGER NOT NULL DEFAULT 0, error TEXT, revision_id TEXT, "
            "cancel_requested INTEGER NOT NULL DEFAULT 0, created_us INTEGER NOT NULL, "
            "heartbeat_us INTEGER NOT NULL"
        ),
        "dataset_revisions": "id TEXT PRIMARY KEY, series_id TEXT NOT NULL REFERENCES series(id), manifest_json TEXT NOT NULL, manifest_hash TEXT NOT NULL, available INTEGER NOT NULL DEFAULT 1",
    },
}


def relative(value: str) -> str:
    if (
        not isinstance(value, str)
        or not value
        or "\\" in value
        or ":" in value
        or any(c in value for c in ("\x00", "\n", "\r"))
        or PurePosixPath(value).is_absolute()
        or any(p in ("", ".", "..") for p in value.split("/"))
        or any(p.endswith((".", " ")) for p in value.split("/"))
    ):
        raise ValueError("unsafe_backup_path")
    return value


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@contextmanager
def opened(root: Path, path: str) -> Iterator[BinaryIO]:
    with contained_open(root, relative(path)) as handle:
        if os.fstat(handle.fileno()).st_nlink != 1:
            raise ValueError("backup_file_link")
        yield handle


def read_json(root: Path, path: str, limit: int = MAX_METADATA) -> dict[str, Any]:
    with opened(root, path) as handle:
        result = bounded_json(handle, limit)
    if not isinstance(result, dict):
        raise ValueError("invalid_backup_json")
    return result


def write_file(path: Path, data: bytes) -> None:
    safe_directory(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def cleanup_stage(stage: Path, parent: Path) -> None:
    """Only a verified direct child generated by this invocation is a cleanup target."""
    if stage.exists():
        safe_directory(stage)
        if stage.resolve().parent != parent.resolve() or not re.fullmatch(
            r"\.(stage|verify|restore)-[0-9a-f-]{36}", stage.name
        ):
            raise ValueError("unsafe_backup_cleanup")
        identifier(stage.name.split("-", 1)[1])
        shutil.rmtree(stage)


def measure(
    handle: BinaryIO, control: Control, *, limit: int = Limits().cap_bytes
) -> tuple[str, int]:
    if os.fstat(handle.fileno()).st_size > limit:
        raise ValueError("backup_file_size_limit")
    hasher, total = hashlib.sha256(), 0
    while chunk := handle.read(1024**2):
        control.check()
        total += len(chunk)
        if total > limit:
            raise ValueError("backup_file_size_limit")
        hasher.update(chunk)
    control.check()
    return hasher.hexdigest(), total


@contextmanager
def database(root: Path, path: str, *, write: bool = False) -> Iterator[sqlite3.Connection]:
    with opened(root, path) as handle:
        if os.fstat(handle.fileno()).st_size > MAX_DB:
            raise ValueError("backup_metadata_size_limit")
    for suffix in ("-wal", "-shm", "-journal"):
        if (root / (path + suffix)).exists():
            with opened(root, path + suffix):
                pass
    uri = (root / path).as_uri() + ("?mode=rw" if write else "?mode=ro")
    with closing(sqlite3.connect(uri, uri=True, timeout=1)) as db:
        db.execute("PRAGMA trusted_schema=OFF")
        db.execute("PRAGMA synchronous=FULL")
        yield db


def schema(db: sqlite3.Connection, name: str) -> None:
    expected = TABLES[name]
    version = {"crypto-v2.sqlite3": 2, "control.sqlite3": 1, "sync.sqlite3": 0}[name]
    if db.execute("PRAGMA user_version").fetchone()[0] != version:
        raise ValueError("unsupported_backup_database_version")
    tables = {r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    optional = (
        {"dataset_pins", "dataset_pin_schema"}
        if name == "crypto-v2.sqlite3"
        else (
            {
                "study_runs",
                "study_jobs",
                "sync_operation_schema",
                "sync_operations",
                "hypothesis_runs",
                "hypothesis_jobs",
            }
            if name == "control.sqlite3"
            else set()
        )
    )
    if not set(expected) - optional <= tables or tables - set(expected):
        raise ValueError("unsupported_backup_database_schema")
    if name == "control.sqlite3":
        if ("hypothesis_runs" in tables) != ("hypothesis_jobs" in tables):
            raise ValueError("unsupported_backup_database_schema")
        if ("sync_operations" in tables) != ("sync_operation_schema" in tables):
            raise ValueError("unsupported_backup_database_schema")
        if "sync_operation_schema" in tables and db.execute(
            "SELECT version FROM sync_operation_schema"
        ).fetchall() != [(1,)]:
            raise ValueError("unsupported_backup_database_schema")
        if "study_jobs" in tables and "study_runs" not in tables:
            raise ValueError("unsupported_backup_database_schema")
    for table in tables:
        if table == "study_runs":
            continue  # Both exact supported history schemas are checked below.
        ddl = db.execute(
            "SELECT sql FROM sqlite_master WHERE type='table' AND name=?", [table]
        ).fetchone()[0]
        # Fail closed on changed physical types, keys, defaults or constraints as well as names.
        if (
            re.sub(r"\s+", "", ddl).casefold()
            != re.sub(r"\s+", "", f"CREATE TABLE {table}({expected[table]})").casefold()
        ):
            raise ValueError("unsupported_backup_database_schema")
        if db.execute(f'SELECT count(*) FROM "{table}"').fetchone()[0] > MAX_FILES:
            raise ValueError("backup_record_limit")
    triggers = {
        r[0]: r[1] for r in db.execute("SELECT name,sql FROM sqlite_master WHERE type='trigger'")
    }
    wanted = {}
    if "study_runs" in tables:
        wanted.update(STUDY_TRIGGERS)
        has_history(db)
        if db.execute("PRAGMA foreign_key_check").fetchall():
            raise ValueError("study_lineage_corrupt")
        streamed_links(db)
    if "dataset_pins" in tables:
        for operation in ("UPDATE", "DELETE"):
            wanted["dataset_pins_no_" + operation.lower()] = (
                f"CREATE TRIGGER dataset_pins_no_{operation.lower()} BEFORE {operation} "
                "ON dataset_pins BEGIN SELECT RAISE(ABORT,'immutable_dataset_pin'); END"
            )
    if (
        triggers != wanted
        or db.execute("SELECT count(*) FROM sqlite_master WHERE type='view'").fetchone()[0]
    ):
        raise ValueError("unsupported_backup_database_schema")
    if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
        raise ValueError("backup_database_corrupt")
    if name == "crypto-v2.sqlite3":
        pin_schema(db)


def online_copy(root: Path, name: str, target: Path, control: Control) -> None:
    with database(root, name) as source:
        schema(source, name)
        # Real metadata bytes, including committed WAL, while both publishers are quiesced.
        target.parent.mkdir(parents=True, exist_ok=True)
        page_size = source.execute("PRAGMA page_size").fetchone()[0]
        with closing(sqlite3.connect(target)) as out:

            def progress(status: int, remaining: int, total: int) -> None:
                control.check()
                if total * page_size > MAX_DB:
                    raise ValueError("backup_metadata_size_limit")
                if status in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED):
                    raise ValueError("backup_database_busy")

            source.backup(out, pages=128, progress=progress, sleep=0)
            out.execute("PRAGMA journal_mode=DELETE")
            schema(out, name)
    with target.open("r+b") as handle:
        os.fsync(handle.fileno())


def hypothesis_records(db: sqlite3.Connection) -> Iterator[tuple[str, str, str]]:
    if not db.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='hypothesis_runs'"
    ).fetchone():
        return
    runs = dict(db.execute("SELECT id,manifest_sha256 FROM hypothesis_runs"))
    for job_id, state, body_sha, run_id in db.execute(
        "SELECT id,state,body_hash,run_id FROM hypothesis_jobs"
    ):
        identifier(job_id)
        if (
            state
            not in {
                "running",
                "cancel_requested",
                "succeeded",
                "interrupted",
                "failed",
                "cancelled",
            }
            or re.fullmatch(r"[0-9a-f]{64}", body_sha) is None
        ):
            raise ValueError("invalid_hypothesis_job")
        if state == "succeeded":
            if run_id != job_id or run_id not in runs:
                raise ValueError("invalid_hypothesis_link")
            yield job_id, runs.pop(run_id), body_sha
        elif run_id is not None:
            raise ValueError("invalid_hypothesis_link")
    if runs:
        raise ValueError("invalid_hypothesis_link")


def inventory(
    base: Path, selected: list[str], owner_files: Path | None = None
) -> tuple[dict[str, str | None], dict[str, str]]:
    """Derive required closure from bounded DB metadata, without opening market files.

    The files of a hypothesis run are named by its manifest, which the database binds.
    """
    owner_files = owner_files or base / "owner"
    required: dict[str, str | None] = {"market/crypto-v2.json": None}
    external: dict[str, str] = {}

    def add(path: str, sha: str | None, market_series: str | None = None) -> None:
        relative(path)
        if sha is not None and re.fullmatch(r"[0-9a-f]{64}", sha) is None:
            raise ValueError("invalid_backup_reference_hash")
        target = (
            external if market_series is not None and market_series not in selected else required
        )
        if path in target and target[path] != sha:
            raise ValueError("conflicting_backup_reference")
        target[path] = sha  # type: ignore[assignment]
        if len(required) + len(external) > MAX_FILES:
            raise ValueError("backup_reference_limit")

    for directory, name in (
        ("owner", "control.sqlite3"),
        ("market", "crypto-v2.sqlite3"),
        ("market", "sync.sqlite3"),
    ):
        path = directory + "/" + name
        if not (base / path).exists():
            if name == "crypto-v2.sqlite3":
                raise ValueError("required_backup_database_missing")
            continue
        add(path, None)
        with database(base, path) as db:
            schema(db, name)
            if name == "crypto-v2.sqlite3":
                series = {r[0]: r[1] for r in db.execute("SELECT id,active_id FROM series")}
                if not set(selected) <= set(series):
                    raise ValueError("unknown_backup_series")
                for sid, active in series.items():
                    if active is not None:
                        manifest_for(db, sid, active)
                for rev, sid in db.execute("SELECT id,series_id FROM revisions"):
                    if sid not in series:
                        raise ValueError("backup_revision_orphan")
                    manifest = manifest_for(db, sid, rev)
                    add(
                        "market/revision-" + rev + "/manifest.json",
                        digest(canonical(manifest).encode()),
                    )
                    for part in manifest["partitions"].values():
                        add("market/" + part["path"], part["sha256"], sid)
                if pin_schema(db):
                    for (pin_id,) in db.execute("SELECT id FROM dataset_pins"):
                        pin = load_pin(db, pin_id)
                        manifest = manifest_for(db, pin["series_id"], pin["revision_id"])
                        if digest(canonical(manifest).encode()) != pin["manifest_sha256"]:
                            raise ValueError("pinned_manifest_corrupt")
            elif name == "control.sqlite3":
                for run_id, manifest_sha, body_sha in hypothesis_records(db):
                    prefix = "owner/" + hypotheses.artifact_dir(run_id) + "/"
                    add(prefix + hypotheses.MANIFEST, manifest_sha)
                    for file in hypotheses.manifest_hashes(owner_files, run_id, manifest_sha):
                        add(prefix + file, body_sha if file == "request.json" else None)
                if has_history(db):
                    columns = [r[1] for r in db.execute("PRAGMA table_info(study_runs)")]
                    for study_row in db.execute("SELECT * FROM study_runs"):
                        for artifact, checksum in study_artifacts(
                            dict(zip(columns, study_row))
                        ).items():
                            add("owner/" + artifact, checksum)
                revisions = {}
                for rev, sid, wire, sha in db.execute(
                    "SELECT id,series_id,manifest_json,manifest_hash FROM dataset_revisions"
                ):
                    if len(wire.encode()) > MAX_METADATA or digest(wire.encode()) != sha:
                        raise ValueError("legacy_manifest_corrupt")
                    manifest = json.loads(wire)
                    if (
                        manifest.get("version") != "snapshot-v1"
                        or manifest.get("revision_id") != rev
                        or manifest.get("series_id") != sid
                    ):
                        raise ValueError("unsupported_legacy_manifest")
                    identifier(rev)
                    revisions[rev] = sid
                    for part in manifest["partitions"].values():
                        for item in part["files"]:
                            if not re.fullmatch(
                                r"normalized/[0-9a-f-]{36}/\d{4}-\d{2}-\d{2}/[0-9a-f-]{36}/"
                                r"(part-0|bars)\.parquet",
                                item["path"],
                            ):
                                raise ValueError("unsafe_legacy_reference")
                            # Legacy data/cache bytes are deliberately outside PR06 B crypto-v2 scope.
                            add("owner/" + item["path"], item["sha256"], "legacy-external")
                for sid, active in db.execute("SELECT id,active_id FROM series"):
                    if active is not None and revisions.get(active) != sid:
                        raise ValueError("legacy_active_reference_missing")
    if (base / "sync-config.json").exists():
        add("sync-config.json", None)
    return required, external


def separate(*roots: Path) -> None:
    for i, a in enumerate(roots):
        for b in roots[i + 1 :]:
            if a.is_relative_to(b) or b.is_relative_to(a):
                raise ValueError("separate_backup_roots_required")


def tree_files(root: Path) -> list[tuple[str, int]]:
    """Bounded physical accounting; no symlink/reparse/hard-link following."""
    result = []
    for directory, dirs, files in os.walk(root, followlinks=False):
        for name in dirs:
            safe_directory(Path(directory) / name)
        for name in files:
            path = (Path(directory) / name).relative_to(root).as_posix()
            with opened(root, path) as handle:
                result.append((path, os.fstat(handle.fileno()).st_size))
            if len(result) > MAX_FILES:
                raise ValueError("backup_file_count_limit")
    return result


def admission(repo: Path, projected: int, limits: Limits) -> None:
    used = sum(size for _, size in tree_files(repo))
    if projected > limits.spill_bytes or used + projected > limits.cap_bytes * 95 // 100:
        raise ValueError("backup_disk_capacity")
    if shutil.disk_usage(repo).free - projected < limits.free_floor:
        raise ValueError("backup_disk_free_floor")


@contextmanager
def repository(path: Path, *, create: bool = False) -> Iterator[Path]:
    path = safe_directory(path)
    if create and not path.exists():
        path.mkdir(parents=True)
    marker = path / "repository.json"
    if create and not marker.exists():
        if any(path.iterdir()):
            raise ValueError("explicit_new_backup_repository_required")
        write_file(marker, canonical({"format": FORMAT}).encode())
        sync_directory(path)
    if read_json(path, "repository.json") != {"format": FORMAT}:
        raise ValueError("unsupported_backup_repository")
    lock = path / "writer.lock"
    safe_directory(lock)
    if lock.exists():
        with opened(path, lock.name):
            pass
    with owner(path):
        yield path


def snapshot_manifest(repo: Path, sid: str) -> dict[str, Any]:
    identifier(sid)
    directory = "snapshots/" + sid + "/"
    result = read_json(repo, directory + "manifest.json", MAX_MANIFEST)
    if read_json(repo, directory + "COMPLETE.json") != {
        "sha256": digest(canonical(result).encode())
    }:
        raise ValueError("backup_manifest_corrupt")
    if set(result) != {
        "format",
        "policy",
        "snapshot_id",
        "scope",
        "selected_series",
        "source_owner",
        "source_market",
        "created_at_us",
        "files",
        "external_market_refs",
        "statistics",
        "claims",
        "metadata_databases",
        "read_accounting",
    }:
        raise ValueError("unsupported_backup_manifest_fields")
    if (
        result.get("format") != FORMAT
        or result.get("policy") != POLICY
        or result.get("snapshot_id") != sid
        or result.get("scope") not in ("application", "market")
        or type(result.get("files")) is not dict
        or len(result["files"]) > MAX_FILES
    ):
        raise ValueError("unsupported_backup_manifest")
    selected = result.get("selected_series")
    if (
        any(
            not isinstance(result[k], str) or not Path(result[k]).is_absolute()
            for k in ("source_owner", "source_market")
        )
        or not isinstance(result["created_at_us"], str)
        or re.fullmatch(r"[1-9][0-9]{0,19}", result["created_at_us"]) is None
    ):
        raise ValueError("invalid_backup_provenance")
    if (
        not isinstance(selected, list)
        or len(selected) > 6
        or any(
            not isinstance(s, str) or re.fullmatch(r"s2_[0-9a-f]{64}", s) is None for s in selected
        )
        or len(set(selected)) != len(selected)
        or (result["scope"] == "application" and selected)
        or (result["scope"] == "market" and not selected)
    ):
        raise ValueError("invalid_backup_scope")
    for logical, item in result["files"].items():
        relative(logical)
        limit = file_limit(logical)
        storage = relative(item["storage"])
        if not re.fullmatch(r"snapshots/[0-9a-f-]{36}/files/" + re.escape(logical), storage):
            raise ValueError("unsafe_backup_storage")
        identifier(storage.split("/")[1])
        if (
            type(item.get("size")) is not int
            or not 0 <= item["size"] <= limit
            or re.fullmatch(r"[0-9a-f]{64}", item["sha256"]) is None
        ):
            raise ValueError("invalid_backup_file_record")
    expected_claims = {
        "application_backup": "verified",
        "market": "selected_verified" if selected else "excluded",
        "full_strategy_rerun": "not_qualified",
    }
    if result.get("claims") != expected_claims:
        raise ValueError("invalid_backup_claims")
    return result


def file_limit(logical: str) -> int:
    if logical.startswith("owner/hypotheses/"):
        parts = logical.split("/")
        if len(parts) != 4:
            raise ValueError("unsafe_backup_path")
        identifier(parts[2])
        return hypotheses.file_limit(parts[3])
    limit = (
        study_file_limit(logical.removeprefix("owner/")) if logical.startswith("owner/") else None
    )
    return Limits().cap_bytes if limit is None else limit


def refuse_unlisted_hypothesis_files(repo: Path, manifest: dict[str, Any]) -> None:
    """A stored run file outside the manifest means the snapshot was altered."""
    prefix = f"snapshots/{manifest['snapshot_id']}/files/"
    folder = repo / prefix / "owner/hypotheses"
    if not folder.exists():
        return
    listed = {item["storage"] for item in manifest["files"].values()}
    for name, _ in tree_files(safe_directory(folder)):
        if prefix + "owner/hypotheses/" + name not in listed:
            raise ValueError("backup_unexpected_file")


def copy_checked(
    root: Path, source: str, target: Path, sha: str, size: int, control: Control
) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    with opened(root, source) as incoming, target.open("xb") as out:
        hasher, count = hashlib.sha256(), 0
        while chunk := incoming.read(1024**2):
            control.check()
            count += len(chunk)
            if count > size:
                raise ValueError("backup_source_changed")
            out.write(chunk)
            hasher.update(chunk)
        if (hasher.hexdigest(), count) != (sha, size):
            raise ValueError("backup_artifact_corrupt")
        out.flush()
        os.fsync(out.fileno())
    control.check()


def validate_materialized(base: Path, manifest: dict[str, Any], control: Control) -> None:
    required, external = inventory(base, manifest["selected_series"])
    if required.keys() != manifest["files"].keys() or external != manifest["external_market_refs"]:
        raise ValueError("backup_completeness_mismatch")
    if sorted(p for p in required if p.endswith(".sqlite3")) != manifest["metadata_databases"]:
        raise ValueError("backup_database_completeness_mismatch")
    for path, expected in required.items():
        if expected is not None and manifest["files"][path]["sha256"] != expected:
            raise ValueError("backup_reference_hash_mismatch")
    with metadata(base / "market"):
        pass
    if (base / "owner/control.sqlite3").exists():
        with database(base, "owner/control.sqlite3") as db:
            for run_id, manifest_sha, body_sha in hypothesis_records(db):
                control.check()
                hashes = hypotheses.verify(base / "owner", run_id, manifest_sha)
                if hashes["request.json"] != body_sha:
                    raise ValueError("invalid_hypothesis_link")
            if has_history(db):
                links = streamed_links(db)
                db.row_factory = sqlite3.Row
                for row in db.execute("SELECT * FROM study_runs"):
                    control.check()
                    value = verify_study(base / "owner", dict(row))
                    execution = value["manifest"].get("execution")
                    link = links.pop(row["id"], None)
                    if (execution is None) != (link is None) or (
                        link is not None
                        and (
                            execution["job_id"] != link[0]
                            or execution["request"] != link[1].payload()
                        )
                    ):
                        raise ValueError("study_stream_job_run_mismatch")
                if links:
                    raise ValueError("study_stream_job_run_mismatch")
    # Optional sync binding must describe the original owner until explicit restore rebinding.
    if (base / "market/sync.sqlite3").exists():
        with database(base, "market/sync.sqlite3") as db:
            if db.execute("SELECT owner FROM binding").fetchall() != [(manifest["source_owner"],)]:
                raise ValueError("sync_owner_root_mismatch")
    if (base / "sync-config.json").exists():
        config = load_config(base / "sync-config.json")
        if (
            str(config.owner_root) != manifest["source_owner"]
            or str(config.output_root) != manifest["source_market"]
        ):
            raise ValueError("backup_settings_binding_mismatch")
    if manifest["scope"] == "market":
        with metadata(base / "market") as db:
            for rev, series in db.execute("SELECT id,series_id FROM revisions"):
                if series in manifest["selected_series"]:
                    verify_manifest(base / "market", manifest_for(db, series, rev), control)


def create_owned(
    owner_root: Path,
    root: Path,
    destination: Path,
    *,
    scope: str,
    selected_series: list[str] | None = None,
    previous: str | None = None,
    settings: Path | None = None,
    control: Control | None = None,
    limits: Limits = Limits(),
    hook: Callable[[str], None] = lambda _: None,
) -> dict[str, Any]:
    """Caller holds actual app writer/heavy until all native/SQLite/stage cleanup returns."""
    owner_root, root, destination = map(safe_directory, (owner_root, root, destination))
    separate(owner_root, root, destination)
    selected = sorted(selected_series or [])
    if scope not in ("application", "market") or (scope == "market") != bool(selected):
        raise ValueError("explicit_backup_scope_required")
    if len(selected) > 6 or len(set(selected)) != len(selected):
        raise ValueError("invalid_backup_scope")
    control = control or Control()
    with metadata(root):
        pass
    check_owner(root, owner_root)
    with writer_root(root), repository(destination, create=True) as repo:
        old = snapshot_manifest(repo, previous) if previous else None
        if old and (
            old["source_owner"],
            old["source_market"],
            old["scope"],
            old["selected_series"],
        ) != (str(owner_root), str(root), scope, selected):
            raise ValueError("backup_incremental_scope_mismatch")
        sid = str(uuid4())
        stage = repo / (".stage-" + sid)
        stage.mkdir()
        data = stage / "files"
        data.mkdir()
        stats = {
            "scanned_files": 0,
            "artifact_hash_read_bytes": 0,
            "artifact_copy_read_bytes": 0,
            "sqlite_staged_bytes": 0,
            "verified_reuse_bytes": 0,
            "copied_bytes": 0,
            "reused_files": 0,
        }
        try:
            admission(repo, MAX_DB * 3, limits)
            for source, directory, name in (
                (root, "market", "crypto-v2.sqlite3"),
                (root, "market", "sync.sqlite3"),
                (owner_root, "owner", "control.sqlite3"),
            ):
                if (source / name).exists():
                    online_copy(source, name, data / directory / name, control)
                    stats["sqlite_staged_bytes"] += (data / directory / name).stat().st_size
            with opened(root, "crypto-v2.json") as handle:
                write_file(data / "market/crypto-v2.json", handle.read(1024))
            if settings is not None:
                settings = safe_directory(settings)
                with opened(settings.parent, settings.name):
                    pass
                config = load_config(settings)
                if config.owner_root != owner_root or config.output_root != root:
                    raise ValueError("backup_settings_binding_mismatch")
                # Validated public sync settings only; no arbitrary config-directory scan.
                write_file(data / "sync-config.json", canonical(config.payload()).encode())
            hook("databases_copied")
            required, external = inventory(data, selected, owner_root)
            if (data / "owner/control.sqlite3").exists():
                with database(data, "owner/control.sqlite3") as db:
                    for run_id, manifest_sha, _ in hypothesis_records(db):
                        hypotheses.require_exact_files(owner_root, run_id, manifest_sha)
            records: dict[str, dict[str, Any]] = {}
            for logical, expected in sorted(required.items()):
                control.check()
                stats["scanned_files"] += 1
                if (data / logical).exists():
                    source_root, source_path = data, logical
                else:
                    directory, source_path = logical.split("/", 1)
                    source_root = root if directory == "market" else owner_root
                with opened(source_root, source_path) as handle:
                    sha, size = measure(handle, control, limit=file_limit(logical))
                stats["artifact_hash_read_bytes"] += size
                if expected is not None and sha != expected:
                    raise ValueError("backup_required_artifact_corrupt")
                item: dict[str, Any] = {
                    "sha256": sha,
                    "size": size,
                    "storage": f"snapshots/{sid}/files/{logical}",
                }
                candidate = old["files"].get(logical) if old else None
                if candidate and (candidate["sha256"], candidate["size"]) == (sha, size):
                    with opened(repo, candidate["storage"]) as handle:
                        if measure(handle, control, limit=size) != (sha, size):
                            raise ValueError("backup_reuse_corrupt")
                    stats["verified_reuse_bytes"] += size
                    stats["reused_files"] += 1
                    item["storage"] = candidate["storage"]
                    # Already copied DB scratch is not a transfer; it is discarded after verification.
                else:
                    admission(repo, size + MAX_METADATA * 2, limits)
                    if source_root != data:
                        copy_checked(source_root, source_path, data / logical, sha, size, control)
                        stats["artifact_copy_read_bytes"] += size
                    stats["copied_bytes"] += size
                records[logical] = item
            manifest = {
                "format": FORMAT,
                "policy": POLICY,
                "snapshot_id": sid,
                "scope": scope,
                "selected_series": selected,
                "source_owner": str(owner_root),
                "source_market": str(root),
                "created_at_us": str(time.time_ns() // 1000),
                "files": records,
                "external_market_refs": external,
                "statistics": stats,
                "metadata_databases": sorted(p for p in required if p.endswith(".sqlite3")),
                "read_accounting": "hash_and_copy_bytes_only_sqlite_pages_and_native_rereads_unmetered",
                "claims": {
                    "application_backup": "verified",
                    "market": "selected_verified" if selected else "excluded",
                    "full_strategy_rerun": "not_qualified",
                },
            }
            # Read reuse references into a bounded temporary verification tree only for metadata.
            # Market reuse bytes were hashed above and source bytes are present at the declared source.
            for logical, item in records.items():
                if not (data / logical).exists():
                    directory, source_path = logical.split("/", 1)
                    source_root = root if directory == "market" else owner_root
                    # Avoid recopying reused market history merely for native validation below.
                    if logical.endswith(".parquet"):
                        continue
                    admission(repo, item["size"] + MAX_METADATA * 2, limits)
                    copy_checked(
                        source_root,
                        source_path,
                        data / logical,
                        item["sha256"],
                        item["size"],
                        control,
                    )
                    stats["artifact_copy_read_bytes"] += item["size"]
            if scope == "market":
                with metadata(root) as db:
                    for rev, series in db.execute("SELECT id,series_id FROM revisions"):
                        if series in selected:
                            verify_manifest(root, manifest_for(db, series, rev), control)
            # Validate required metadata closure without claiming all market bytes materialized in stage.
            validate_materialized(data, {**manifest, "scope": "application"}, control)
            for logical, item in records.items():
                if (
                    item["storage"] != f"snapshots/{sid}/files/{logical}"
                    and (data / logical).exists()
                ):
                    (data / logical).unlink()
            wire = canonical(manifest).encode()
            if len(wire) > MAX_MANIFEST:
                raise ValueError("backup_manifest_size_limit")
            admission(repo, len(wire) + MAX_METADATA, limits)
            write_file(stage / "manifest.json", wire)
            hook("verified")
            control.check()
            write_file(stage / "COMPLETE.json", canonical({"sha256": digest(wire)}).encode())
            for directory, _, _ in os.walk(stage, topdown=False):
                sync_directory(Path(directory))
            safe_directory(repo / "snapshots").mkdir(exist_ok=True)
            hook("before_publish")
            control.check()
            stage.rename(repo / "snapshots" / sid)
            sync_directory(repo / "snapshots")
            hook("published")
            return manifest
        finally:
            # Only this invocation's generated UUID stage. No old snapshot/source cleanup.
            cleanup_stage(stage, repo)


def create(owner_root: Path, root: Path, destination: Path, **kwargs: Any) -> dict[str, Any]:
    owner_root = safe_directory(owner_root)
    safe_directory(owner_root / "writer.lock")
    if (owner_root / "writer.lock").exists():
        with opened(owner_root, "writer.lock"):
            pass
    with owner(owner_root):
        return create_owned(owner_root, root, destination, **kwargs)


def materialize(repo: Path, manifest: dict[str, Any], destination: Path, control: Control) -> None:
    for logical, item in manifest["files"].items():
        copy_checked(
            repo, item["storage"], destination / logical, item["sha256"], item["size"], control
        )
    validate_materialized(destination, manifest, control)


def verify_market_files(repo: Path, manifest: dict[str, Any], base: Path, control: Control) -> None:
    """Read actual repository references with PR03's physical and semantic oracle."""
    if manifest["scope"] != "market":
        return
    parts: dict[str, dict[str, Any]] = {}
    with metadata(base / "market") as db:
        for rev, series in db.execute("SELECT id,series_id FROM revisions"):
            if series in manifest["selected_series"]:
                for part in manifest_for(db, series, rev)["partitions"].values():
                    parts[part["path"]] = part
    native = duckdb.connect(
        config={"memory_limit": "128MiB", "threads": 1, "max_temp_directory_size": "0B"}
    )
    try:
        with control.lock:
            control.native = native
        for path, part in parts.items():
            control.check()
            stored = manifest["files"]["market/" + path]["storage"]
            native.from_parquet(str(repo / stored)).create_view("verified")
            if {r[0]: r[1] for r in native.execute("DESCRIBE verified").fetchall()} != SCHEMA:
                raise ValueError("backup_physical_schema_mismatch")
            if native.execute(
                "SELECT DISTINCT compression FROM parquet_metadata(?)", [str(repo / stored)]
            ).fetchall() != [("ZSTD",)]:
                raise ValueError("backup_physical_codec_mismatch")
            if semantic_hash(native, "SELECT * FROM verified", control) != (
                int(part["rows"]),
                part["semantic_sha256"],
            ):
                raise ValueError("backup_semantic_mismatch")
    finally:
        with control.lock:
            control.native = None
            native.close()


def verify_snapshot(repo: Path, sid: str, *, control: Control | None = None) -> dict[str, Any]:
    """Verify bytes/closure in place; metadata scratch bounded, market bytes never recopied."""
    control = control or Control()
    with repository(repo) as repo:
        manifest = snapshot_manifest(repo, sid)
        refuse_unlisted_hypothesis_files(repo, manifest)
        admission(
            repo,
            sum(v["size"] for k, v in manifest["files"].items() if not k.endswith(".parquet"))
            + MAX_METADATA * 2,
            Limits(),
        )
        scratch = repo / (".verify-" + str(uuid4()))
        scratch.mkdir()
        try:
            for logical, item in manifest["files"].items():
                with opened(repo, item["storage"]) as handle:
                    if measure(handle, control, limit=item["size"]) != (
                        item["sha256"],
                        item["size"],
                    ):
                        raise ValueError("backup_artifact_corrupt")
                if not logical.endswith(".parquet"):
                    copy_checked(
                        repo,
                        item["storage"],
                        scratch / logical,
                        item["sha256"],
                        item["size"],
                        control,
                    )
            validate_materialized(scratch, {**manifest, "scope": "application"}, control)
            verify_market_files(repo, manifest, scratch, control)
            return {
                "status": "backup_verified",
                "snapshot_id": sid,
                "scope": manifest["scope"],
                "market": manifest["claims"]["market"],
                "full_strategy_rerun": "not_qualified",
            }
        finally:
            cleanup_stage(scratch, repo)


def restore(
    repo: Path,
    sid: str,
    destination: Path,
    *,
    control: Control | None = None,
    limits: Limits = Limits(),
    hook: Callable[[str], None] = lambda _: None,
) -> dict[str, Any]:
    control = control or Control()
    destination, repo = map(safe_directory, (destination, repo))
    separate(destination, repo)
    if destination.exists() and any(destination.iterdir()):
        raise ValueError("restore_new_empty_root_required")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with repository(repo) as repo:
        manifest = snapshot_manifest(repo, sid)
        refuse_unlisted_hypothesis_files(repo, manifest)
        # Never restore over or beneath either original source, even an empty subdirectory.
        separate(
            destination,
            safe_directory(Path(manifest["source_owner"])),
            safe_directory(Path(manifest["source_market"])),
        )
        projected = sum(item["size"] for item in manifest["files"].values())
        if (
            projected > limits.cap_bytes * 95 // 100
            or shutil.disk_usage(destination.parent).free - projected - MAX_DB * 3
            < limits.free_floor
        ):
            raise ValueError("restore_disk_capacity")
        stage = destination.parent / (".restore-" + str(uuid4()))
        stage.mkdir()
        try:
            materialize(repo, manifest, stage, control)
            hook("restored_bytes_verified")
            for directory, name, sql in (
                (
                    "market",
                    "crypto-v2.sqlite3",
                    "UPDATE jobs SET state='interrupted',error='restored_interrupted' WHERE state='running'",
                ),
                (
                    "owner",
                    "control.sqlite3",
                    "UPDATE import_jobs SET state='interrupted',error='restored_interrupted' WHERE state IN ('queued','running','validating','committing')",
                ),
                (
                    "market",
                    "sync.sqlite3",
                    "UPDATE objects SET state='retry',reason='restored_interrupted',next_retry=0 WHERE state='running'",
                ),
            ):
                path = directory + "/" + name
                if (stage / path).exists():
                    with database(stage, path, write=True) as db, db:
                        db.execute(sql)
                        if name == "control.sqlite3":
                            tables = {
                                r[0]
                                for r in db.execute(
                                    "SELECT name FROM sqlite_master WHERE type='table'"
                                )
                            }
                            if "hypothesis_jobs" in tables:
                                db.execute(
                                    "UPDATE hypothesis_jobs SET state='interrupted', error='restored_interrupted', updated_us=? WHERE state IN ('running','cancel_requested')",
                                    (time.time_ns() // 1000,),
                                )
                            if "study_jobs" in tables:
                                db.execute(
                                    "UPDATE study_jobs SET state='interrupted',stage='interrupted',"
                                    "error='restored_interrupted' WHERE state IN "
                                    "('queued','running','cancel_requested','committing')"
                                )
                            if "sync_operations" in tables:
                                db.execute(
                                    "UPDATE sync_operations SET state='interrupted',"
                                    "error='restored_interrupted' WHERE state IN ('accepted','running')"
                                )
                        if name == "sync.sqlite3":
                            db.execute("UPDATE binding SET owner=?", [str(destination / "owner")])
            if (stage / "sync-config.json").exists():
                config = load_config(stage / "sync-config.json").payload()
                config.update(
                    owner_root=str(destination / "owner"),
                    output_root=str(destination / "market"),
                    enabled=False,
                )
                (stage / "sync-config.json").unlink()
                write_file(stage / "sync-config.json", canonical(config).encode())
            result = {
                "format": FORMAT,
                "snapshot_id": sid,
                "scope": manifest["scope"],
                "original_owner": manifest["source_owner"],
                "owner": str(destination / "owner"),
                "activation": "manual_only",
                "market": manifest["claims"]["market"],
                "full_strategy_rerun": "not_qualified",
            }
            write_file(stage / "RESTORE.json", canonical(result).encode())
            for directory, _, files in os.walk(stage, topdown=False):
                for name in files:
                    with (Path(directory) / name).open("r+b") as handle:
                        os.fsync(handle.fileno())
                sync_directory(Path(directory))
            hook("before_restore_publish")
            control.check()
            if destination.exists():
                destination.rmdir()  # atomic refusal if a concurrent actor made it nonempty
            stage.rename(destination)
            sync_directory(destination.parent)
            hook("restore_published")
            return result
        finally:
            cleanup_stage(stage, destination.parent)


def retention_preview(repo: Path, *, keep: int = 3) -> dict[str, Any]:
    if type(keep) is not int or not 2 <= keep <= 1000:
        raise ValueError("invalid_backup_retention")
    with repository(repo) as repo:
        snapshots: list[dict[str, Any]] = []
        for path in (repo / "snapshots").iterdir() if (repo / "snapshots").exists() else []:
            if len(snapshots) >= MAX_FILES:
                raise ValueError("backup_snapshot_limit")
            manifest = snapshot_manifest(repo, path.name)
            snapshots.append(manifest)
        snapshots.sort(key=lambda m: (int(m["created_at_us"]), m["snapshot_id"]), reverse=True)
        retained = snapshots[:keep]
        protected = {item["storage"] for m in retained for item in m["files"].values()}
        physical = tree_files(repo)
        return {
            "mode": "preview_only",
            "snapshot_validation": "manifest_only_not_scrubbed",
            "keep": keep,
            "newest_retained": [m["snapshot_id"] for m in retained],
            "older_snapshot_candidates": [m["snapshot_id"] for m in snapshots[keep:]],
            "protected_shared_files": sorted(protected),
            "unique_repository_bytes": sum(s for _, s in physical),
            "deletion": "not_qualified_unknown_and_in_use_protected",
        }


def diagnostics(root: Path) -> dict[str, Any]:
    root = safe_directory(root)
    with metadata(root):
        pass
    with writer_root(root), metadata(root) as db:
        protected = {"crypto-v2.json", "crypto-v2.sqlite3", "writer.lock", "sync.sqlite3"}
        active = {
            r[0] for r in db.execute("SELECT active_id FROM series WHERE active_id IS NOT NULL")
        }
        pinned = set()
        if pin_schema(db):
            pinned = {
                load_pin(db, r[0])["revision_id"] for r in db.execute("SELECT id FROM dataset_pins")
            }
        # All retained revisions protected, including ancestors and unknown/in-use state.
        for rev, series in db.execute("SELECT id,series_id FROM revisions"):
            manifest = manifest_for(db, series, rev)
            protected.add("revision-" + rev + "/manifest.json")
            protected.update(p["path"] for p in manifest["partitions"].values())
        files = tree_files(root)
        return {
            "mode": "preview_only",
            "unique_bytes": sum(size for _, size in files),
            "referenced_bytes": sum(size for name, size in files if name in protected),
            "active_revisions": sorted(active),
            "pinned_revisions": sorted(pinned),
            "unclassified_protected": [name for name, _ in files if name not in protected],
            "deletion_candidates": [],
            "deletion": "not_qualified",
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("create", "verify", "restore", "storage", "retention"))
    parser.add_argument("--root", type=Path)
    parser.add_argument("--owner-root", type=Path)
    parser.add_argument("--repository", type=Path)
    parser.add_argument("--destination", type=Path)
    parser.add_argument("--scope", choices=("application", "market"))
    parser.add_argument("--series-id", action="append", default=[])
    parser.add_argument("--snapshot-id")
    parser.add_argument("--previous")
    parser.add_argument("--settings", type=Path)
    parser.add_argument("--keep", type=int, default=3)
    args = parser.parse_args()
    try:
        control = Control()
        with sigint_cancellation(control):
            if (
                args.command == "create"
                and args.owner_root
                and args.root
                and args.repository
                and args.scope
            ):
                result = create(
                    args.owner_root,
                    args.root,
                    args.repository,
                    scope=args.scope,
                    selected_series=args.series_id,
                    previous=args.previous,
                    settings=args.settings,
                    control=control,
                )
            elif args.command == "verify" and args.repository and args.snapshot_id:
                result = verify_snapshot(args.repository, args.snapshot_id, control=control)
            elif (
                args.command == "restore"
                and args.repository
                and args.snapshot_id
                and args.destination
            ):
                result = restore(
                    args.repository, args.snapshot_id, args.destination, control=control
                )
            elif args.command == "retention" and args.repository:
                result = retention_preview(args.repository, keep=args.keep)
            elif args.command == "storage" and args.root and args.owner_root:
                with owner(safe_directory(args.owner_root)):
                    check_owner(safe_directory(args.root), safe_directory(args.owner_root))
                    result = diagnostics(args.root)
            else:
                raise ValueError("explicit_backup_arguments_required")
        print(json.dumps(result, ensure_ascii=True, indent=2))
    except Exception as exc:
        print(json.dumps(unavailable(exc)))
        raise SystemExit(2) from None


if __name__ == "__main__":
    main()
