"""Immutable completed studies under the existing application owner; no execution runner."""

import argparse
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import sqlite3
import sys
import time
import tomllib
from typing import Any
from uuid import UUID, uuid4

from liqva.crypto_ingest import safe_directory, sync_directory
from liqva.domain.event_study import ALGORITHM, NUMERIC, MAX_RESULTS, StudyResult
from liqva.domain.v2 import digest
from liqva.ingest import contained_open
from liqva.ownership import owner
from liqva.observability import event
from liqva.storage import Store, canonical
from liqva.source_evidence import synthetic_dataset

FORMAT = "completed-study-history-v1"
MAX_PAYLOAD = 1024**2
MAX_SOURCE = 512 * 1024
MAX_RUNS = 512
MAX_ARTIFACTS = 1536
MAX_PAGE = 100
DDL = (
    "id TEXT PRIMARY KEY, format INTEGER NOT NULL CHECK(format=1), "
    "created_us INTEGER NOT NULL, parent_id TEXT REFERENCES study_runs(id), "
    "result_id TEXT NOT NULL, manifest_sha256 TEXT NOT NULL, "
    "output_sha256 TEXT NOT NULL, source_sha256 TEXT NOT NULL"
)
TRIGGERS = {
    "study_runs_no_" + op.lower(): (
        f"CREATE TRIGGER study_runs_no_{op.lower()} BEFORE {op} ON study_runs "
        "BEGIN SELECT RAISE(ABORT,'immutable_study_run'); END"
    )
    for op in ("UPDATE", "DELETE")
}
SOURCE_FILES = (
    "scripts/event_study_example.py",
    "backend/liqva/__init__.py",
    "backend/liqva/domain/__init__.py",
    "backend/liqva/domain/v2.py",
    "backend/liqva/domain/dataset_ref.py",
    "backend/liqva/domain/completed_bars.py",
    "backend/liqva/domain/indicators.py",
    "backend/liqva/domain/features.py",
    "backend/liqva/domain/event_study.py",
    "pyproject.toml",
    "requirements.lock",
)
EXECUTOR_V1_FILES = tuple(p for p in SOURCE_FILES if p != "scripts/event_study_example.py") + (
    "backend/liqva/study_worker.py",
    "backend/liqva/study_history.py",
    "backend/liqva/study_job_contract.py",
    "backend/liqva/services/study_jobs.py",
    "backend/liqva/sdk.py",
    "backend/liqva/sdk_bars.py",
    "backend/liqva/sdk_features.py",
    "backend/liqva/crypto_ingest.py",
    "backend/liqva/dataset_pins.py",
    "backend/liqva/ingest/__init__.py",
    "backend/liqva/storage/__init__.py",
    "backend/liqva/ownership.py",
    "backend/liqva/observability.py",
    "backend/liqva/services/jobs.py",
    "backend/liqva/services/bars.py",
)
EXECUTOR_FILES = EXECUTOR_V1_FILES + (
    "backend/liqva/study_child.py",
    "backend/liqva/study_lifetime.py",
)
QUALIFIED_EXECUTOR_FILES = EXECUTOR_FILES + (
    "backend/liqva/source_evidence.py",
    "backend/liqva/source-qualification-v1.json",
)


def _executor_source(source: dict[str, Any]) -> bool:
    return set(source) in (
        set(EXECUTOR_V1_FILES),
        set(EXECUTOR_FILES),
        set(QUALIFIED_EXECUTOR_FILES),
    )


FILES = {"manifest.json": MAX_PAYLOAD, "output.json": MAX_PAYLOAD, "source.json": MAX_SOURCE}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run_id(value: str) -> str:
    if not isinstance(value, str) or str(UUID(value)) != value:
        raise ValueError("study_run_id_invalid")
    return value


def artifact_paths(row: dict[str, Any]) -> dict[str, str]:
    run_id(row["id"])
    if row["format"] != 1 or type(row["created_us"]) is not int or row["created_us"] <= 0:
        raise ValueError("study_record_format")
    if row["parent_id"] is not None:
        run_id(row["parent_id"])
    if not re.fullmatch(r"study-result_[0-9a-f]{64}", row["result_id"]):
        raise ValueError("study_result_identity")
    result = {}
    for name in FILES:
        checksum = row[name.split(".")[0] + "_sha256"]
        if not isinstance(checksum, str) or not re.fullmatch(r"[0-9a-f]{64}", checksum):
            raise ValueError("study_record_hash")
        result[f"research-v1/{row['id']}/{name}"] = checksum
    return result


def _read(root: Path, path: str, limit: int) -> tuple[dict[str, Any], bytes]:
    with contained_open(safe_directory(root), path) as handle:
        info = os.fstat(handle.fileno())
        if info.st_nlink != 1:
            raise ValueError("study_artifact_link")
        if info.st_size > limit:
            raise ValueError("study_artifact_byte_limit")
        raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("study_artifact_byte_limit")
    value = json.loads(raw)
    if not isinstance(value, dict) or canonical(value).encode() != raw:
        raise ValueError("study_artifact_format")
    return value, raw


@contextmanager
def metadata(root: Path) -> Iterator[sqlite3.Connection]:
    check_owner_paths(root)
    with closing(sqlite3.connect((root / "control.sqlite3").as_uri() + "?mode=ro", uri=True)) as db:
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("PRAGMA user_version").fetchone()[0] != 1:
            raise ValueError("study_database_version")
        yield db


def check_owner_paths(root: Path) -> None:
    """Before offline Store startup as well as reads; never follow linked owner files."""
    safe_directory(root)
    for name in (
        "writer.lock",
        "control.sqlite3",
        "control.sqlite3-wal",
        "control.sqlite3-shm",
        "control.sqlite3-journal",
    ):
        path = safe_directory(root / name)
        if path.exists():
            with contained_open(root, path.name) as handle:
                if os.fstat(handle.fileno()).st_nlink != 1:
                    raise ValueError("study_owner_file_link")


def has_history(db: sqlite3.Connection) -> bool:
    found = db.execute("SELECT sql FROM sqlite_master WHERE name='study_runs'").fetchone()
    if found is None:
        return False
    if (
        re.sub(r"\s+", "", found[0]).casefold()
        != re.sub(r"\s+", "", f"CREATE TABLE study_runs({DDL})").casefold()
    ):
        raise ValueError("study_schema_unsupported")
    triggers = dict(
        db.execute(
            "SELECT name,sql FROM sqlite_master WHERE tbl_name='study_runs' AND type='trigger'"
        )
    )
    if triggers != TRIGGERS:
        raise ValueError("study_schema_unsupported")
    if db.execute("SELECT count(*) FROM study_runs").fetchone()[0] > MAX_RUNS:
        raise ValueError("study_record_limit")
    if db.execute("PRAGMA foreign_key_check(study_runs)").fetchone() is not None:
        raise ValueError("study_lineage_corrupt")
    return True


def list_runs(root: Path, *, after: str | None = None, limit: int = 25) -> list[dict[str, Any]]:
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
        raise ValueError("study_page_limit")
    if after is not None:
        run_id(after)
    with metadata(root) as db:
        if not has_history(db):
            return []
        rows = [
            dict(r)
            for r in db.execute(
                "SELECT * FROM study_runs WHERE id>? ORDER BY id LIMIT ?", (after or "", limit)
            )
        ]
    for row in rows:
        artifact_paths(row)
    return rows


def _output(value: dict[str, Any]) -> None:
    if (
        set(value)
        != {
            "algorithm",
            "numeric_profile",
            "protocol_id",
            "input_ref_id",
            "protocol",
            "availability",
            "interpretation",
            "outcomes",
            "summaries",
            "result_id",
        }
        or value["algorithm"] != ALGORITHM
        or value["numeric_profile"] != NUMERIC
        or value["availability"] != "latest-final-not-point-in-time"
        or not isinstance(value["protocol"], dict)
        or not isinstance(value["outcomes"], list)
        or len(value["outcomes"]) > MAX_RESULTS
        or not isinstance(value["summaries"], list)
        or len(value["summaries"]) > 16
        or value["result_id"]
        != digest("study-result", {k: v for k, v in value.items() if k != "result_id"})
    ):
        raise ValueError("study_output_format_or_identity")


def _verify(root: Path, row: dict[str, Any], *, directory: str | None = None) -> dict[str, Any]:
    artifact_paths(row)
    values = {}
    for name, maximum in FILES.items():
        path = (directory or f"research-v1/{row['id']}") + "/" + name
        value, raw = _read(root, path, maximum)
        if sha(raw) != row[name.split(".")[0] + "_sha256"]:
            raise ValueError("study_" + name.split(".")[0] + "_corrupt")
        values[name] = value
    output, manifest, source = (values[n] for n in ("output.json", "manifest.json", "source.json"))
    _output(output)
    if (set(source) != set(SOURCE_FILES) and not _executor_source(source)) or any(
        not isinstance(v, str) for v in source.values()
    ):
        raise ValueError("study_source_format")
    expected = {
        "format": FORMAT,
        "run_id": row["id"],
        "created_us": str(row["created_us"]),
        "parent_run_id": row["parent_id"],
        "result_id": row["result_id"],
        "output_sha256": row["output_sha256"],
        "source_sha256": row["source_sha256"],
        "algorithm": output["algorithm"],
        "numeric_profile": output["numeric_profile"],
        "protocol_id": output["protocol_id"],
        "input_ref_id": output["input_ref_id"],
        "protocol": output["protocol"],
        "availability": output["availability"],
    }
    if output["result_id"] != row["result_id"] or any(
        manifest.get(k) != v for k, v in expected.items()
    ):
        raise ValueError("study_manifest_mismatch")
    if set(manifest) != set(expected) | {"provenance"}:
        raise ValueError("study_manifest_format")
    _provenance(manifest["provenance"], source)
    if _executor_source(source) and manifest["provenance"]["synthetic"] != synthetic_dataset(
        output["protocol"]["series"]["bars"]["dataset"]
    ):
        raise ValueError("study_input_profile_mismatch")
    return {"record": row, "manifest": manifest, "output": output}


def show(root: Path, identifier: str) -> dict[str, Any]:
    run_id(identifier)
    with metadata(root) as db:
        if not has_history(db):
            raise ValueError("study_not_found")
        row = db.execute("SELECT * FROM study_runs WHERE id=?", (identifier,)).fetchone()
        if row is None:
            raise ValueError("study_not_found")
        return _verify(root, dict(row))


@dataclass(frozen=True)
class Provenance:
    """Trusted caller's retained source evidence; no arbitrary import or plugin execution."""

    source_json: bytes
    profile_json: str


def _provenance(value: Any, source: dict[str, Any]) -> None:
    expected = {
        "synthetic",
        "application_version",
        "kernel_version",
        "python",
        "platform",
        "source_hashes",
        "dependency_lock_sha256",
        "quality_spec",
        "calendar_cost_engine",
        "reproduction",
    }
    if _executor_source(source):
        expected |= {"executor", "prepared_input_sha256", "prepared_bars_sha256"}
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError("study_provenance_format")
    if _executor_source(source) and (
        value["executor"] != "built-in-study-executor-v1"
        or any(
            not isinstance(value[k], str) or re.fullmatch(r"[0-9a-f]{64}", value[k]) is None
            for k in ("prepared_input_sha256", "prepared_bars_sha256")
        )
    ):
        raise ValueError("study_executor_provenance")
    if (
        type(value["synthetic"]) is not bool
        or (set(source) == set(SOURCE_FILES) and value["synthetic"] is not True)
        or value["kernel_version"] != ALGORITHM
        or value["application_version"]
        != tomllib.loads(source["pyproject.toml"])["project"]["version"]
        or value["source_hashes"] != {p: sha(v.encode()) for p, v in source.items()}
        or value["dependency_lock_sha256"] != sha(source["requirements.lock"].encode())
        or value["quality_spec"]
        != (
            "declared-input-refs; synthetic-only, not historical qualification"
            if set(source) == set(SOURCE_FILES)
            else "built-in-study-executor-v1; pinned-input-evidence; latest-final-not-PIT"
        )
        or value["calendar_cost_engine"] != "not-applicable: crypto descriptive price labels"
        or value["reproduction"]
        != "retained-built-in-source-and-lock; environment/data not bundled"
        or not isinstance(value["python"], str)
        or not isinstance(value["platform"], str)
    ):
        raise ValueError("study_provenance_mismatch")


def example_provenance() -> Provenance:
    return _snapshot(SOURCE_FILES, True)


def executor_provenance(*, synthetic: bool, input_sha256: str, bars_sha256: str) -> Provenance:
    snapshot = _snapshot(QUALIFIED_EXECUTOR_FILES, synthetic)
    profile = {
        **json.loads(snapshot.profile_json),
        "executor": "built-in-study-executor-v1",
        "prepared_input_sha256": input_sha256,
        "prepared_bars_sha256": bars_sha256,
    }
    return Provenance(snapshot.source_json, canonical(profile))


def _snapshot(files: tuple[str, ...], synthetic: bool) -> Provenance:
    root = Path(__file__).resolve().parents[2]
    sources = {}
    total = 0
    for path in files:
        with contained_open(root, path) as handle:
            raw = handle.read(MAX_SOURCE + 1)
        total += len(raw)
        if total > MAX_SOURCE:
            raise ValueError("study_source_byte_limit")
        sources[path] = raw.decode("utf-8")
    raw = canonical(sources).encode()
    if len(raw) > MAX_SOURCE:
        raise ValueError("study_source_byte_limit")
    profile = {
        "synthetic": synthetic,
        "application_version": tomllib.loads(sources["pyproject.toml"])["project"]["version"],
        "kernel_version": ALGORITHM,
        "python": sys.version,
        "platform": platform.platform(),
        "source_hashes": {p: sha(v.encode()) for p, v in sources.items()},
        "dependency_lock_sha256": sha(sources["requirements.lock"].encode()),
        "quality_spec": (
            "declared-input-refs; synthetic-only, not historical qualification"
            if files == SOURCE_FILES
            else "built-in-study-executor-v1; pinned-input-evidence; latest-final-not-PIT"
        ),
        "calendar_cost_engine": "not-applicable: crypto descriptive price labels",
        "reproduction": "retained-built-in-source-and-lock; environment/data not bundled",
    }
    return Provenance(raw, canonical(profile))


def _capacity(root: Path) -> None:
    """Count crash orphans too; no recursive unbounded scans or orphan deletion."""
    base = safe_directory(root / "research-v1")
    if not base.exists():
        return
    directories = artifacts = 0
    with os.scandir(base) as entries:
        for entry in entries:
            directories += 1
            if directories >= MAX_RUNS:
                raise ValueError("study_directory_limit")
            run_id(entry.name.removeprefix(".stage-"))
            path = safe_directory(Path(entry.path))
            if not path.is_dir():
                raise ValueError("study_directory_format")
            with os.scandir(path) as children:
                for child in children:
                    artifacts += 1
                    if child.name not in FILES or artifacts > MAX_ARTIFACTS - 3:
                        raise ValueError("study_artifact_limit")
                    with contained_open(root, str(Path(child.path).relative_to(root))) as handle:
                        info = os.fstat(handle.fileno())
                        if info.st_nlink != 1 or info.st_size > FILES[child.name]:
                            raise ValueError("study_artifact_guard")


class StudyHistory:
    def __init__(self, store: Store) -> None:
        self.store = store

    def save(
        self,
        result: StudyResult,
        provenance: Provenance,
        *,
        parent_run_id: str | None = None,
        hook: Callable[[str], None] = lambda _: None,
    ) -> dict[str, Any]:
        store = self.store
        if store.writer.closed:
            raise ValueError("study_owner_closed")
        if not isinstance(result, StudyResult) or not isinstance(provenance, Provenance):
            raise ValueError("typed_study_result_required")
        if not store.heavy.acquire(blocking=False):
            raise ValueError("heavy_busy")
        try:
            if len(result.outcomes) > MAX_RESULTS or len(result.summaries) > 16:
                raise ValueError("study_output_limit")
            return self._save_owned(
                result.payload(), provenance, parent_run_id=parent_run_id, hook=hook
            )
        finally:
            store.heavy.release()

    def _save_owned(
        self,
        output: dict[str, Any],
        provenance: Provenance,
        *,
        parent_run_id: str | None = None,
        hook: Callable[[str], None] = lambda _: None,
        publish_job: Callable[[sqlite3.Connection, str], None] = lambda _db, _id: None,
    ) -> dict[str, Any]:
        """Only the built-in coordinator calls this under its continuous heavy reservation."""
        store = self.store
        if store.writer.closed or not store.heavy.locked():
            raise ValueError("study_owned_reservation_required")
        stage: Path | None = None
        identifier = str(uuid4())
        started = time.monotonic()
        committed = False
        try:
            event("study_started", stage="persist", operation_id=identifier)
            with metadata(store.root) as db:
                exists = has_history(db)
                if (
                    exists
                    and db.execute("SELECT count(*) FROM study_runs").fetchone()[0] >= MAX_RUNS
                ):
                    raise ValueError("study_record_limit")
            if parent_run_id is not None:
                show(store.root, parent_run_id)
            _output(output)
            if (
                len(provenance.source_json) > MAX_SOURCE
                or len(provenance.profile_json) > MAX_PAYLOAD
            ):
                raise ValueError("study_source_byte_limit")
            source = json.loads(provenance.source_json)
            if (
                not isinstance(source, dict)
                or (set(source) != set(SOURCE_FILES) and not _executor_source(source))
                or any(not isinstance(v, str) for v in source.values())
                or canonical(source).encode() != provenance.source_json
            ):
                raise ValueError("study_source_format")
            profile = json.loads(provenance.profile_json)
            _provenance(profile, source)
            blobs = {
                "output.json": canonical(output).encode(),
                "source.json": provenance.source_json,
            }
            row = {
                "id": identifier,
                "format": 1,
                "created_us": time.time_ns() // 1000,
                "parent_id": parent_run_id,
                "result_id": output["result_id"],
                "output_sha256": sha(blobs["output.json"]),
                "source_sha256": sha(blobs["source.json"]),
            }
            manifest = {
                "format": FORMAT,
                "run_id": identifier,
                "created_us": str(row["created_us"]),
                "parent_run_id": parent_run_id,
                "result_id": output["result_id"],
                "output_sha256": row["output_sha256"],
                "source_sha256": row["source_sha256"],
                **{
                    k: output[k]
                    for k in (
                        "algorithm",
                        "numeric_profile",
                        "protocol_id",
                        "input_ref_id",
                        "protocol",
                        "availability",
                    )
                },
                "provenance": profile,
            }
            blobs["manifest.json"] = canonical(manifest).encode()
            row["manifest_sha256"] = sha(blobs["manifest.json"])
            if any(len(raw) > FILES[name] for name, raw in blobs.items()):
                raise ValueError("study_artifact_byte_limit")
            _capacity(store.root)
            store.admit(sum(map(len, blobs.values())) + 1024**2)
            hook("admitted")
            base = safe_directory(store.root / "research-v1")
            base.mkdir(exist_ok=True)
            published = base / identifier
            if published.exists():
                raise ValueError("study_run_exists")
            new_stage = base / (".stage-" + identifier)
            new_stage.mkdir()
            stage = new_stage  # only an exclusively created directory is a cleanup target
            for name, raw in blobs.items():
                with (stage / name).open("xb") as handle:
                    handle.write(raw)
                    handle.flush()
                    os.fsync(handle.fileno())
            _verify(store.root, row, directory=f"research-v1/{stage.name}")
            sync_directory(stage)
            hook("staged")
            stage.rename(published)
            stage = None  # published orphan on precommit failure; never delete published bytes
            sync_directory(base)
            hook("published")
            _verify(store.root, row)
            with store.db() as db:
                db.execute("BEGIN IMMEDIATE")
                db.execute(f"CREATE TABLE IF NOT EXISTS study_runs({DDL})")
                for ddl in TRIGGERS.values():
                    db.execute(ddl.replace("CREATE TRIGGER ", "CREATE TRIGGER IF NOT EXISTS ", 1))
                hook("schema_ready")
                db.execute(
                    "INSERT INTO study_runs VALUES(?,?,?,?,?,?,?,?)",
                    tuple(
                        row[k]
                        for k in (
                            "id",
                            "format",
                            "created_us",
                            "parent_id",
                            "result_id",
                            "manifest_sha256",
                            "output_sha256",
                            "source_sha256",
                        )
                    ),
                )
                publish_job(db, identifier)
                hook("before_commit")
            committed = True
            event(
                "study_succeeded",
                stage="persist",
                operation_id=identifier,
                duration_ms=(time.monotonic() - started) * 1000,
            )
            hook("committed")
            return row
        except BaseException as exc:
            if not committed:
                event(
                    "study_failed",
                    stage="persist",
                    operation_id=identifier,
                    error=exc,
                    reason="failed",
                    duration_ms=(time.monotonic() - started) * 1000,
                )
            raise
        finally:
            if stage is not None:
                safe_directory(stage)
                for name in FILES:
                    path = stage / name
                    if path.exists():
                        with contained_open(
                            store.root, str(path.relative_to(store.root))
                        ) as handle:
                            if os.fstat(handle.fileno()).st_nlink != 1:
                                raise ValueError("study_cleanup_link")
                        path.unlink()
                stage.rmdir()

    def list(self, *, after: str | None = None, limit: int = 25) -> list[dict[str, Any]]:
        return list_runs(self.store.root, after=after, limit=limit)

    def show(self, identifier: str) -> dict[str, Any]:
        return show(self.store.root, identifier)

    def verify(self, identifier: str) -> dict[str, str]:
        return {"run_id": self.show(identifier)["record"]["id"], "status": "verified"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("list", "show", "verify"))
    parser.add_argument("--owner-root", type=Path, required=True)
    parser.add_argument("--run-id")
    parser.add_argument("--after")
    parser.add_argument("--limit", type=int, default=25)
    args = parser.parse_args()
    root = safe_directory(args.owner_root).resolve(strict=True)
    check_owner_paths(root)
    with owner(root):
        if args.action == "list":
            value: object = list_runs(root, after=args.after, limit=args.limit)
        else:
            if args.run_id is None:
                parser.error("--run-id required")
            value = show(root, args.run_id)
            if args.action == "verify":
                value = {"run_id": args.run_id, "status": "verified"}
        print(canonical(value))


if __name__ == "__main__":
    main()
