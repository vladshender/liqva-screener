"""Immutable completed studies under the existing application owner; no execution runner."""

import argparse
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from decimal import Decimal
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
from typing import Any, TYPE_CHECKING
from uuid import UUID, uuid4

from liqva import study_artifact as codec
from liqva.crypto_ingest import safe_directory, sync_directory
from liqva.domain.event_study import (
    ALGORITHM,
    NUMERIC,
    MAX_RESULTS,
    Cohort,
    StudyProtocol,
    StudyResult,
)
from liqva.domain.study_statistics import ReturnObservation, summarize_returns
from liqva.domain.v2 import digest
from liqva.ingest import contained_open
from liqva.ownership import owner
from liqva.observability import event
from liqva.storage import StorageError, Store, canonical
from liqva.source_evidence import PROFILE, accepted_quality, quality_binding, synthetic_dataset
from liqva.study_fixture import check_fixture_protocol, transport_inputs, write_fixture
from liqva.study_job_contract import (
    FvgStudyRequest,
    MAX_JOB_BODY,
    NativeStreamJob,
    StreamRequest,
    checked_job,
    request_rule,
    parse_stream_request,
    streamed_links,
)

if TYPE_CHECKING:
    from liqva.services.study_stream import VerifiedStage

FORMAT = "completed-study-history-v2"
STREAM_FORMAT = "completed-streamed-study-history-v2"
STREAM_DIRECTORY = "research-v2"
MAX_PAYLOAD = 1024**2
MAX_SOURCE = 1024**2
MAX_SOURCE_V1 = 512 * 1024
SOURCE_LIMITS = {"completed-study-history-v1": MAX_SOURCE_V1, FORMAT: MAX_SOURCE}
STREAM_SOURCE_LIMITS = {
    "completed-streamed-study-history-v1": MAX_SOURCE_V1,
    STREAM_FORMAT: MAX_SOURCE,
}
MAX_RUNS = 512
MAX_ARTIFACTS = 1536
MAX_PAGE = 100
DDL = (
    "id TEXT PRIMARY KEY, format INTEGER NOT NULL CHECK(format=1), "
    "created_us INTEGER NOT NULL, parent_id TEXT REFERENCES study_runs(id), "
    "result_id TEXT NOT NULL, manifest_sha256 TEXT NOT NULL, "
    "output_sha256 TEXT NOT NULL, source_sha256 TEXT NOT NULL"
)
STREAM_DDL = (
    "id TEXT PRIMARY KEY, format INTEGER NOT NULL CHECK(format IN (1,2)), "
    "created_us INTEGER NOT NULL, parent_id TEXT REFERENCES study_runs(id), "
    "result_id TEXT, manifest_sha256 TEXT NOT NULL, output_sha256 TEXT, "
    "source_sha256 TEXT NOT NULL, artifact_id TEXT, artifact_manifest_sha256 TEXT, "
    "artifact_content_sha256 TEXT, "
    "CHECK((format=1 AND result_id IS NOT NULL AND output_sha256 IS NOT NULL "
    "AND artifact_id IS NULL AND artifact_manifest_sha256 IS NULL "
    "AND artifact_content_sha256 IS NULL) OR "
    "(format=2 AND result_id IS NULL AND output_sha256 IS NULL "
    "AND artifact_id IS NOT NULL AND artifact_manifest_sha256 IS NOT NULL "
    "AND artifact_content_sha256 IS NOT NULL))"
)
LEGACY_COLUMNS = (
    "id,format,created_us,parent_id,result_id,manifest_sha256,output_sha256,source_sha256"
)
STREAM_COLUMNS = LEGACY_COLUMNS + ",artifact_id,artifact_manifest_sha256,artifact_content_sha256"
TRIGGERS = {
    "study_runs_no_" + op.lower(): (
        f"CREATE TRIGGER study_runs_no_{op.lower()} BEFORE {op} ON study_runs "
        "BEGIN SELECT RAISE(ABORT,'immutable_study_run'); END"
    )
    for op in ("UPDATE", "DELETE")
}
FVG_SOURCE = "backend/liqva/domain/fvg.py"
EVENT_SOURCE = "backend/liqva/domain/event_source.py"
PATH_SOURCE = "backend/liqva/domain/path_outcome.py"
BASELINE_SOURCE = "backend/liqva/domain/study_baseline.py"
# Files added to the retained source closure, oldest first. A run written before one
# existed lacks it and every later file; no other subset is accepted.
SOURCE_GENERATIONS = (FVG_SOURCE, EVENT_SOURCE, PATH_SOURCE, BASELINE_SOURCE)
SOURCE_FILES = (
    "scripts/event_study_example.py",
    "backend/liqva/__init__.py",
    "backend/liqva/domain/__init__.py",
    "backend/liqva/domain/v2.py",
    "backend/liqva/domain/dataset_ref.py",
    "backend/liqva/domain/completed_bars.py",
    "backend/liqva/domain/indicators.py",
    "backend/liqva/domain/features.py",
    FVG_SOURCE,
    EVENT_SOURCE,
    PATH_SOURCE,
    BASELINE_SOURCE,
    "backend/liqva/domain/event_study.py",
    "pyproject.toml",
    "requirements.lock",
)
STREAM_SOURCE_FILES = SOURCE_FILES[1:] + (
    "backend/liqva/crypto_ingest.py",
    "backend/liqva/ingest/__init__.py",
    "backend/liqva/storage/__init__.py",
    "backend/liqva/ownership.py",
    "backend/liqva/study_lifetime.py",
    "backend/liqva/observability.py",
    "backend/liqva/services/jobs.py",
    "backend/liqva/study_artifact.py",
    "backend/liqva/study_fixture.py",
    "backend/liqva/study_history.py",
)
NATIVE_STREAM_EXECUTOR = "built-in-native-streamed-study-executor-v1"
NATIVE_STREAM_QUALITY = "pinned-source-only; latest-final-not-PIT"
FX_STREAM_QUALITY = "pinned-fx-m1; completed-bar-release-lag"
FX_STREAM_CALENDAR = "fx-market-calendar-v1; descriptive Bid prices"
FIXTURE_QUALITY = "declared-input-refs; synthetic-only, not historical qualification"
EXECUTOR_QUALITY = "built-in-study-executor-v1; pinned-input-evidence; latest-final-not-PIT"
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


def _required_sources(request: NativeStreamJob) -> tuple[str, ...]:
    """Require retained sources for the rule and requested options."""
    path = (PATH_SOURCE,) if request.study.path is not None else ()
    baseline = (BASELINE_SOURCE,) if request.study.baseline else ()
    return (*request_rule(request.study).source_files, *path, *baseline)


def _source_files_match(
    source: dict[str, Any], expected: tuple[str, ...], required: tuple[str, ...] = ()
) -> bool:
    """Current closure or an exact earlier generation that still holds `required`."""
    paths = set(source)
    current = set(expected)
    return set(required) <= paths and any(
        paths == current - set(SOURCE_GENERATIONS[i:]) for i in range(len(SOURCE_GENERATIONS) + 1)
    )


def _executor_source(source: dict[str, Any]) -> bool:
    return any(
        _source_files_match(source, expected)
        for expected in (EXECUTOR_V1_FILES, EXECUTOR_FILES, QUALIFIED_EXECUTOR_FILES)
    )


FILES = {"manifest.json": MAX_PAYLOAD, "output.json": MAX_PAYLOAD, "source.json": MAX_SOURCE}
CODEC_FILES = {
    codec.OUTCOMES: codec.MAX_CONTENT_BYTES,
    codec.MANIFEST: codec.MAX_MANIFEST_BYTES,
    codec.COMPLETE: 0,
}
STREAM_FILES = {
    "run.json": MAX_PAYLOAD,
    "source.json": MAX_SOURCE,
    **{f"artifact/{name}": limit for name, limit in CODEC_FILES.items()},
}


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def run_id(value: str) -> str:
    if not isinstance(value, str) or str(UUID(value)) != value:
        raise ValueError("study_run_id_invalid")
    return value


def artifact_paths(row: dict[str, Any]) -> dict[str, str]:
    run_id(row["id"])
    if type(row["created_us"]) is not int or row["created_us"] <= 0:
        raise ValueError("study_record_format")
    if row["parent_id"] is not None:
        run_id(row["parent_id"])
    if row["format"] == 1:
        if not _matches(row["result_id"], "study-result_[0-9a-f]{64}"):
            raise ValueError("study_result_identity")
        directory = "research-v1"
        files = {name: row[name.split(".")[0] + "_sha256"] for name in FILES}
    elif row["format"] == 2:
        if not _matches(row["artifact_id"], codec.FORMAT + "_[0-9a-f]{64}"):
            raise ValueError("study_artifact_identity")
        directory = STREAM_DIRECTORY
        files = {
            "run.json": row["manifest_sha256"],
            "source.json": row["source_sha256"],
            f"artifact/{codec.MANIFEST}": row["artifact_manifest_sha256"],
            f"artifact/{codec.OUTCOMES}": row["artifact_content_sha256"],
            f"artifact/{codec.COMPLETE}": sha(b""),
        }
    else:
        raise ValueError("study_record_format")
    result = {}
    for name, checksum in files.items():
        if not _matches(checksum, "[0-9a-f]{64}"):
            raise ValueError("study_record_hash")
        result[f"{directory}/{row['id']}/{name}"] = checksum
    return result


def _matches(value: object, pattern: str) -> bool:
    return isinstance(value, str) and re.fullmatch(pattern, value) is not None


def study_file_limit(path: str) -> int | None:
    """Physical upper bound for backup paths; verified manifests select the versioned cap."""
    folder, _, rest = path.partition("/")
    if folder not in ("research-v1", STREAM_DIRECTORY):
        return None
    identifier, _, name = rest.partition("/")
    run_id(identifier)
    files = FILES if folder == "research-v1" else STREAM_FILES
    if name not in files:
        raise ValueError("study_artifact_entry")
    return files[name]


def _source_limit(version: object, limits: dict[str, int], error: str) -> int:
    if not isinstance(version, str) or version not in limits:
        raise ValueError(error)
    return limits[version]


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


SIDECAR_ATTEMPTS = 5


def check_owner_paths(root: Path) -> None:
    """Before offline Store startup as well as reads; never follow linked owner files."""
    safe_directory(root)
    for name in ("writer.lock", "control.sqlite3"):
        _check_owner_file(root, name)
    # SQLite removes these when its last connection closes and creates them again for the next
    # one, at any point of the check. A handle to a removed file fails its checks, while the
    # name may already belong to a new file, so an existing file is checked again. A file that
    # fails every attempt is a real error.
    for name in ("control.sqlite3-wal", "control.sqlite3-shm", "control.sqlite3-journal"):
        for attempt in range(1, SIDECAR_ATTEMPTS + 1):
            try:
                _check_owner_file(root, name)
                break
            except FileNotFoundError:
                break
            except (OSError, ValueError):
                if not os.path.lexists(root / name):
                    break
                if attempt == SIDECAR_ATTEMPTS:
                    raise


def _check_owner_file(root: Path, name: str) -> None:
    path = safe_directory(root / name)
    if path.exists():
        with contained_open(root, path.name) as handle:
            if os.fstat(handle.fileno()).st_nlink != 1:
                raise ValueError("study_owner_file_link")


def history_schema(db: sqlite3.Connection) -> int:
    found = db.execute("SELECT type,sql FROM sqlite_master WHERE name='study_runs'").fetchone()
    if found is None:
        return 0
    schemas = {
        re.sub(r"\s+", "", f"CREATE TABLE study_runs({ddl})").casefold(): version
        for version, ddl in enumerate((DDL, STREAM_DDL), 1)
    }
    version = schemas.get(re.sub(r"\s+", "", found[1] or "").casefold())
    if found[0] != "table" or version is None:
        raise ValueError("study_schema_unsupported")
    triggers = dict(
        db.execute(
            "SELECT name,sql FROM sqlite_master WHERE tbl_name='study_runs' AND type='trigger'"
        )
    )
    if (
        triggers != TRIGGERS
        or db.execute(
            "SELECT 1 FROM sqlite_master WHERE tbl_name='study_runs' AND type='index' AND sql IS NOT NULL"
        ).fetchone()
    ):
        raise ValueError("study_schema_unsupported")
    if db.execute("SELECT count(*) FROM study_runs").fetchone()[0] > MAX_RUNS:
        raise ValueError("study_record_limit")
    if db.execute("PRAGMA foreign_key_check(study_runs)").fetchone() is not None:
        raise ValueError("study_lineage_corrupt")
    return version


def has_history(db: sqlite3.Connection) -> bool:
    return bool(history_schema(db))


def list_runs(root: Path, *, after: str | None = None, limit: int = 25) -> list[dict[str, Any]]:
    return _list_runs(root, 1, after, limit)


def _list_runs(
    root: Path, version: int, after: str | None, limit: int, *, include_mode: bool = False
) -> list[dict[str, Any]]:
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE:
        raise ValueError("study_page_limit")
    if after is not None:
        run_id(after)
    with metadata(root) as db:
        db.execute("BEGIN")
        schema = history_schema(db)
        known = bool(schema) and version <= schema
        condition, values = "format=?", [version]
        if after is not None:
            # The cursor names the last row shown; its saved time places it in the order.
            cursor = (
                known
                and db.execute(
                    "SELECT created_us,id FROM study_runs WHERE format=? AND id=?", (version, after)
                ).fetchone()
            )
            if not cursor:
                raise StorageError("invalid_cursor")
            condition += " AND (created_us,id)<(?,?)"
            values += tuple(cursor)
        if not known:
            return []
        columns = LEGACY_COLUMNS if version == 1 else STREAM_COLUMNS
        rows = [
            dict(r)
            for r in db.execute(
                f"SELECT {columns} FROM study_runs WHERE {condition} "
                "ORDER BY created_us DESC,id DESC LIMIT ?",
                (*values, limit),
            )
        ]
        links = streamed_links(db) if include_mode else {}
    for row in rows:
        paths = artifact_paths(row)
        if include_mode:
            link = links.get(row["id"])
            request = link[1] if link else None
            row["mode"] = "native" if isinstance(request, NativeStreamJob) else "synthetic"
            row["summary"] = None
            if isinstance(request, NativeStreamJob):
                path = next(path for path in paths if path.endswith("/run.json"))
                try:
                    manifest, raw = _read(root, path, STREAM_FILES["run.json"])
                    execution = manifest.get("execution")
                    if (
                        sha(raw) == row["manifest_sha256"]
                        and isinstance(execution, dict)
                        and execution.get("request") == request.payload()
                    ):
                        row["summary"] = _stream_summary(request, manifest)
                except (OSError, ValueError, RecursionError):
                    # Listing reports only what can be read safely from this manifest.
                    pass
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
        or "baseline" in value["protocol"]
        or not isinstance(value["outcomes"], list)
        or len(value["outcomes"]) > MAX_RESULTS
        or not isinstance(value["summaries"], list)
        or len(value["summaries"]) > 16
        or value["result_id"]
        != digest("study-result", {k: v for k, v in value.items() if k != "result_id"})
    ):
        raise ValueError("study_output_format_or_identity")


def _verify(root: Path, row: dict[str, Any], *, directory: str | None = None) -> dict[str, Any]:
    if row["format"] != 1:
        raise ValueError("study_record_format")
    artifact_paths(row)
    values: dict[str, dict[str, Any]] = {}
    for name, maximum in FILES.items():
        # The manifest is hash-checked before its version selects a source cap.
        if name == "source.json":
            maximum = _source_limit(
                values["manifest.json"].get("format"), SOURCE_LIMITS, "study_manifest_mismatch"
            )
        path = (directory or f"research-v1/{row['id']}") + "/" + name
        value, raw = _read(root, path, maximum)
        if sha(raw) != row[name.split(".")[0] + "_sha256"]:
            raise ValueError("study_" + name.split(".")[0] + "_corrupt")
        values[name] = value
    output, manifest, source = (values[n] for n in ("output.json", "manifest.json", "source.json"))
    _output(output)
    if (not _source_files_match(source, SOURCE_FILES) and not _executor_source(source)) or any(
        not isinstance(v, str) for v in source.values()
    ):
        raise ValueError("study_source_format")
    expected = {
        "format": manifest["format"],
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
    return _verify(root, _load_run(root, identifier, version=1))


def _load_run(root: Path, identifier: str, *, version: int | None = None) -> dict[str, Any]:
    run_id(identifier)
    with metadata(root) as db:
        if not has_history(db):
            raise ValueError("study_not_found")
        row = db.execute("SELECT * FROM study_runs WHERE id=?", (identifier,)).fetchone()
        if row is None or (version is not None and row["format"] != version):
            raise ValueError("study_not_found")
        if row["format"] == 1:
            return {name: row[name] for name in LEGACY_COLUMNS.split(",")}
        return dict(row)


def _trial_snapshot(root: Path, identifier: str) -> tuple[int, int, int]:
    with metadata(root) as db:
        db.execute("BEGIN")
        if history_schema(db) != 2:
            raise ValueError("study_stream_job_run_mismatch")
        links = streamed_links(db)
        current = links.get(identifier)
        if current is None or not isinstance(current[1], NativeStreamJob):
            raise ValueError("study_stream_job_run_mismatch")
        study = current[1].study
        revision = study.series_id, study.revision_id
        rule = request_rule(study).algorithm
        family = on_revision = rank = 0
        for (run,) in db.execute("SELECT id FROM study_runs WHERE format=2 ORDER BY created_us,id"):
            link = links.get(run)
            if link is None or not isinstance(link[1], NativeStreamJob):
                continue
            candidate = link[1].study
            if (candidate.series_id, candidate.revision_id) != revision:
                continue
            on_revision += 1
            if request_rule(candidate).algorithm == rule:
                family += 1
                if run == identifier:
                    rank = family
    return family, rank, on_revision


@dataclass(frozen=True)
class Provenance:
    """Trusted caller's retained source evidence; no arbitrary import or plugin execution."""

    source_json: bytes
    profile_json: str


@dataclass(frozen=True)
class _StreamedFixture:
    directory: Path
    artifact_id: str
    provenance: Provenance


def prepare_streamed_fixture(directory: Path, *, size: int = 1500) -> _StreamedFixture:
    """Stage the built-in producer and retain its source closure at generation time."""
    provenance = _snapshot(STREAM_SOURCE_FILES, True)
    directory = codec._stage(directory)
    artifact = write_fixture(directory, size=size)
    if _snapshot(STREAM_SOURCE_FILES, True) != provenance:
        raise ValueError("study_fixture_source_changed")
    return _StreamedFixture(directory, artifact["artifact_id"], provenance)


def _provenance(
    value: Any,
    source: dict[str, Any],
    *,
    transported: bool = False,
    native: bool = False,
    fx: bool = False,
) -> dict[str, Any]:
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
    if transported:
        expected.add("executor")
    if not isinstance(value, dict) or set(value) != expected:
        raise ValueError("study_provenance_format")
    if transported and value["executor"] != (
        NATIVE_STREAM_EXECUTOR if native else "built-in-streamed-study-executor-v1"
    ):
        raise ValueError("study_stream_executor_provenance")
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
        or (not _executor_source(source) and value["synthetic"] is native)
        or value["kernel_version"] != ALGORITHM
        or value["application_version"]
        != tomllib.loads(source["pyproject.toml"])["project"]["version"]
        or value["source_hashes"] != {p: sha(v.encode()) for p, v in source.items()}
        or value["dependency_lock_sha256"] != sha(source["requirements.lock"].encode())
        or value["quality_spec"]
        != (
            FX_STREAM_QUALITY
            if fx
            else NATIVE_STREAM_QUALITY
            if native
            else EXECUTOR_QUALITY
            if _executor_source(source)
            else FIXTURE_QUALITY
        )
        or value["calendar_cost_engine"]
        != (FX_STREAM_CALENDAR if fx else "not-applicable: crypto descriptive price labels")
        or value["reproduction"]
        != "retained-built-in-source-and-lock; environment/data not bundled"
        or not isinstance(value["python"], str)
        or not isinstance(value["platform"], str)
    ):
        raise ValueError("study_provenance_mismatch")
    return value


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
            if os.fstat(handle.fileno()).st_nlink != 1:
                raise ValueError("study_source_link")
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
        "quality_spec": FIXTURE_QUALITY
        if synthetic and files in (SOURCE_FILES, STREAM_SOURCE_FILES)
        else EXECUTOR_QUALITY,
        "calendar_cost_engine": "not-applicable: crypto descriptive price labels",
        "reproduction": "retained-built-in-source-and-lock; environment/data not bundled",
    }
    return Provenance(raw, canonical(profile))


def _capacity(
    root: Path, *, streamed: bool = False, committed: set[str] | None = None
) -> tuple[int, int]:
    """Count crash orphans too; no recursive unbounded scans or orphan deletion."""
    runs, artifacts = 1, len(STREAM_FILES if streamed else FILES)
    entries = runs + artifacts + int(streamed)
    total = orphan_bytes = 0

    def count_files(path: Path, files: dict[str, int], *, allow_codec: bool, orphan: bool) -> None:
        nonlocal entries, artifacts, total, orphan_bytes
        with os.scandir(safe_directory(path)) as children:
            for child in children:
                entries += 1
                if entries > MAX_RUNS + MAX_ARTIFACTS:
                    raise ValueError("study_artifact_limit")
                if allow_codec and child.name == "artifact":
                    count_files(Path(child.path), CODEC_FILES, allow_codec=False, orphan=orphan)
                    continue
                artifacts += 1
                if child.name not in files or artifacts > MAX_ARTIFACTS:
                    raise ValueError("study_artifact_limit")
                with contained_open(root, str(Path(child.path).relative_to(root))) as handle:
                    info = os.fstat(handle.fileno())
                    if info.st_nlink != 1 or info.st_size > files[child.name]:
                        raise ValueError("study_artifact_guard")
                    total += info.st_size
                    if orphan:
                        orphan_bytes += info.st_size

    for directory, files in (
        ("research-v1", FILES),
        (STREAM_DIRECTORY, {"run.json": MAX_PAYLOAD, "source.json": MAX_SOURCE}),
    ):
        base = safe_directory(root / directory)
        if not base.exists():
            continue
        with os.scandir(base) as children:
            for child in children:
                runs += 1
                entries += 1
                if runs > MAX_RUNS:
                    raise ValueError("study_directory_limit")
                if entries > MAX_RUNS + MAX_ARTIFACTS:
                    raise ValueError("study_artifact_limit")
                run_id(child.name.removeprefix(".stage-"))
                path = safe_directory(Path(child.path))
                if not path.is_dir():
                    raise ValueError("study_directory_format")
                orphan = committed is not None and f"{directory}/{child.name}" not in committed
                count_files(path, files, allow_codec=directory == STREAM_DIRECTORY, orphan=orphan)
    if artifacts > MAX_ARTIFACTS:
        raise ValueError("study_artifact_limit")
    return total, orphan_bytes


def _stream_record(row: dict[str, Any]) -> dict[str, Any]:
    return {key: value for key, value in row.items() if key not in {"result_id", "output_sha256"}}


def _stream_summary(
    request: StreamRequest | None, manifest: dict[str, Any]
) -> dict[str, Any] | None:
    if not isinstance(request, NativeStreamJob):
        return None
    try:
        dataset = manifest["artifact"]["protocol"]["series"]["bars"]["dataset"]
        instrument = json.loads(dataset["identity_json"])["instrument"]
        symbol, instrument_market = instrument["symbol"], instrument["market"]
    except (KeyError, TypeError, ValueError, RecursionError):
        return None
    if not _matches(symbol, "[A-Z]{6,12}") or instrument_market not in (
        "forex",
        "spot",
        "usd_m_perpetual",
    ):
        return None
    study = request.study
    family = study.series_family
    if (family is not None) != (instrument_market == "forex"):
        return None
    return {
        "market": "fx" if family is not None else "crypto",
        "symbol": symbol,
        "instrument_market": instrument_market,
        "timeframe_s": study.timeframe_s,
        "series_family": family,
        "rule": study.direction if isinstance(study, FvgStudyRequest) else study.side,
        "start_us": study.start_us,
        "end_us": study.end_us,
        "horizons_us": study.horizons_us,
    }


def _stream_checksums(artifact: dict[str, Any]) -> dict[str, str]:
    return {
        codec.MANIFEST: sha(canonical(artifact).encode()),
        codec.OUTCOMES: artifact["content_sha256"],
        codec.COMPLETE: sha(b""),
    }


def _stream_manifest(
    row: dict[str, Any],
    artifact: dict[str, Any],
    profile: dict[str, Any],
    execution: dict[str, Any] | None = None,
    *,
    version: str,
) -> dict[str, Any]:
    if execution is None:
        check_fixture_protocol(artifact["protocol"])
    checksums = _stream_checksums(artifact)
    if (
        artifact["artifact_id"] != row["artifact_id"]
        or checksums[codec.MANIFEST] != row["artifact_manifest_sha256"]
        or checksums[codec.OUTCOMES] != row["artifact_content_sha256"]
    ):
        raise ValueError("study_stream_identity_mismatch")
    return {
        "format": version,
        "run_id": row["id"],
        "created_us": str(row["created_us"]),
        "parent_run_id": row["parent_id"],
        "artifact": artifact,
        "codec_sha256": checksums,
        "source_sha256": row["source_sha256"],
        "provenance": profile,
        **({"execution": execution} if execution is not None else {}),
    }


def _native_execution_protocol(
    artifact: dict[str, Any], request: NativeStreamJob, source: dict[str, Any]
) -> StudyProtocol:
    protocol = codec._protocol(artifact["protocol"])
    if request.study.fx:
        from liqva.fx_study import verify_protocol

        try:
            verify_protocol(request.study, protocol)
        except (KeyError, TypeError, ValueError):
            raise ValueError("fx_study_execution_proof") from None
        return protocol
    series = protocol.series.bars
    ref = series.dataset
    proof = json.loads(ref.provenance_json).get("source_qualification", {})
    card_raw = source["backend/liqva/source-qualification-v1.json"]
    card = json.loads(card_raw)
    record_hash = sha(card_raw.encode())
    identity = json.loads(ref.identity_json)
    binding = card["binding"]
    body = request.study
    if (
        card["version"] != "accepted-source-qualification-v1"
        or card["rule"] != PROFILE
        or card["witness"] != "provider-source"
        or card["acceptance"]["decision"] != "PASS_OBJECT_ONLY"
        or proof
        != {"scope": "published-source-complete", "record": card, "record_sha256": record_hash}
        or binding["identity"] != identity
        or ref.instrument_id != digest("i2", identity["instrument"])
        or ref.series_id != binding["series_id"]
        or ref.series_id != body.series_id
        or ref.revision_id != binding["revision_id"]
        or ref.revision_id != body.revision_id
        or ref.manifest_sha256 != binding["manifest_sha256"]
        or ref.manifest_sha256 != body.manifest_sha256
        or ref.pin_id is not None
        or protocol != body.protocol(ref, series.quality)
        or series.quality.at(protocol.range.start_us, protocol.range.end_us)[0] != "complete"
        or series.quality != accepted_quality(card, protocol.range, record_hash)
        or body.quality_sha256
        != quality_binding(record_hash, ref.manifest_sha256, protocol.range, series.quality)
    ):
        raise ValueError("study_native_execution_proof")
    return protocol


def _transport_execution(execution: Any, artifact: dict[str, Any], provenance: Provenance) -> None:
    from liqva import study_stream_transport as wire
    from liqva.study_worker import BarFile

    if (
        not isinstance(execution, dict)
        or set(execution) != {"job_id", "request", "prepared_input_sha256", "bars"}
        or not isinstance(execution["request"], dict)
    ):
        raise ValueError("study_stream_execution_format")
    run_id(execution["job_id"])
    request = parse_stream_request(execution["request"])
    native = isinstance(request, NativeStreamJob)
    if isinstance(request, NativeStreamJob):
        source = codec._decode(provenance.source_json)
        if not set(_required_sources(request)) <= set(source):
            raise ValueError("study_source_format")
        protocol = _native_execution_protocol(artifact, request, source)
    else:
        protocol, _, _ = transport_inputs(request.size)
    bars = execution["bars"]
    if (
        not isinstance(bars, dict)
        or set(bars) != {"count", "size", "sha256"}
        or type(bars["count"]) is not int
        or bars["count"] != request.size
        or type(bars["size"]) is not int
        or not request.size <= bars["size"] <= wire.MAX_BARS_BYTES
        or not _matches(bars["sha256"], r"[0-9a-f]{64}")
        or request.source_sha256 != sha(provenance.source_json)
        or artifact["protocol"] != protocol.payload()
        or artifact["protocol_id"] != request.protocol_id
        or artifact["input_ref_id"] != request.input_ref_id
    ):
        raise ValueError("study_stream_execution_identity")
    prepared = wire.input_bytes(protocol, BarFile(**bars), request.batch, provenance, native=native)
    if execution["prepared_input_sha256"] != sha(prepared):
        raise ValueError("study_stream_execution_input")


def verify_job_manifest(root: Path, identifier: str, link: tuple[str, StreamRequest, str]) -> None:
    job_id, request, checksum = link
    run_id(identifier)
    manifest, raw = _read(root, f"{STREAM_DIRECTORY}/{identifier}/run.json", MAX_PAYLOAD)
    execution = manifest.get("execution")
    artifact = manifest.get("artifact")
    if (
        sha(raw) != checksum
        or manifest.get("run_id") != identifier
        or not isinstance(execution, dict)
        or execution.get("job_id") != job_id
        or canonical(execution.get("request")) != canonical(request.payload())
        or manifest.get("source_sha256") != request.source_sha256
        or not isinstance(artifact, dict)
        or artifact.get("protocol_id") != request.protocol_id
        or artifact.get("input_ref_id") != request.input_ref_id
    ):
        raise ValueError("study_stream_job_run_mismatch")
    _source_limit(manifest.get("format"), STREAM_SOURCE_LIMITS, "study_stream_job_run_mismatch")


def _verify_stream(
    root: Path,
    row: dict[str, Any],
    *,
    directory: str | None = None,
    limit: int | None = None,
    cursor: codec.PageCursor | None = None,
    check: Callable[[], None] = lambda: None,
    collect: codec.ReturnCollector | None = None,
) -> tuple[dict[str, Any], codec.ArtifactPage | None]:
    if row["format"] != 2:
        raise ValueError("study_record_format")
    artifact_paths(row)
    base = directory or f"{STREAM_DIRECTORY}/{row['id']}"
    with os.scandir(safe_directory(root / base)) as entries:
        if any(entry.name not in {"artifact", "run.json", "source.json"} for entry in entries):
            raise ValueError("study_artifact_entry")
    manifest, raw = _read(root, base + "/run.json", MAX_PAYLOAD)
    if sha(raw) != row["manifest_sha256"]:
        raise ValueError("study_stream_manifest_or_source_corrupt")
    source_limit = _source_limit(
        manifest.get("format"), STREAM_SOURCE_LIMITS, "study_stream_manifest_mismatch"
    )
    source, raw_source = _read(root, base + "/source.json", source_limit)
    if sha(raw_source) != row["source_sha256"]:
        raise ValueError("study_stream_manifest_or_source_corrupt")
    execution = manifest.get("execution")
    transported = "execution" in manifest
    native = False
    fx = False
    legacy_fx: tuple[str, ...] = ()
    expected: tuple[str, ...] = STREAM_SOURCE_FILES
    required: tuple[str, ...] = ()
    if transported:
        from liqva import study_stream_transport as wire

        if not isinstance(execution, dict) or not isinstance(execution.get("request"), dict):
            raise ValueError("study_stream_execution_format")
        request = parse_stream_request(execution["request"])
        native = isinstance(request, NativeStreamJob)
        expected = wire.NATIVE_SOURCE_FILES if native else wire.SOURCE_FILES
        if isinstance(request, NativeStreamJob):
            required = _required_sources(request)
            fx = request.study.fx
            if fx:
                expected = wire.FX_SOURCE_FILES
                required += wire.FX_ONLY_FILES
                if request.study.series_family == "fx-ticks-bid-v1":
                    required += wire.FX_TICK_SOURCE_FILES
                else:
                    legacy_fx = wire.FX_LEGACY_SOURCE_FILES
    valid_source = _source_files_match(source, expected, required) or (
        bool(legacy_fx) and _source_files_match(source, legacy_fx, required)
    )
    if not valid_source or any(not isinstance(v, str) for v in source.values()):
        raise ValueError("study_source_format")
    profile = _provenance(
        manifest.get("provenance"), source, transported=transported, native=native, fx=fx
    )
    stage = root / base / "artifact"
    if limit is None:
        artifact, page = codec.verify_artifact(stage, check=check, collect=collect), None
    else:
        artifact, page = codec._verified_page(stage, limit=limit, cursor=cursor, check=check)
    if not native and "baseline" in artifact["protocol"]:
        raise ValueError("study_baseline_requires_native")
    if transported:
        _transport_execution(execution, artifact, Provenance(raw_source, canonical(profile)))
    if manifest != _stream_manifest(row, artifact, profile, execution, version=manifest["format"]):
        raise ValueError("study_stream_manifest_mismatch")
    return {"record": _stream_record(row), "manifest": manifest}, page


def verify_record(root: Path, row: dict[str, Any]) -> dict[str, Any]:
    """Verify one record from an already schema-checked history inventory."""
    if row["format"] == 1:
        return _verify(root, {name: row[name] for name in LEGACY_COLUMNS.split(",")})
    return _verify_stream(root, row)[0]


def _check_save(db: sqlite3.Connection, identifier: str) -> int:
    version = history_schema(db)
    if version:
        if db.execute("SELECT 1 FROM study_runs WHERE id=?", (identifier,)).fetchone():
            raise ValueError("study_run_exists")
        if db.execute("SELECT count(*) FROM study_runs").fetchone()[0] >= MAX_RUNS:
            raise ValueError("study_record_limit")
    return version


def _check_publication_path(root: Path, identifier: str) -> None:
    for directory in ("research-v1", STREAM_DIRECTORY):
        if safe_directory(root / directory / identifier).exists():
            raise ValueError("study_run_exists")


def _stream_admission(db: sqlite3.Connection, identifier: str) -> tuple[int, int]:
    # Use the same strict control-DB schema as Backup A before rebuilding a legacy table.
    from liqva.backup import MAX_DB, schema

    db.row_factory = None
    version = _check_save(db, identifier)
    size = (
        db.execute("PRAGMA page_count").fetchone()[0] * db.execute("PRAGMA page_size").fetchone()[0]
    )
    scratch = 2 * MAX_PAYLOAD
    if size + scratch > MAX_DB:
        raise ValueError("study_database_size_limit")
    schema(db, "control.sqlite3")
    if version == 1:
        db.row_factory = sqlite3.Row
        for row in db.execute("SELECT * FROM study_runs"):
            artifact_paths(dict(row))
    # Reserve for the new table/index, changed legacy pages and WAL before staging files.
    return version, scratch + (2 * size if version == 1 else 0)


def _insert_stream(
    store: Store,
    row: dict[str, Any],
    version: int,
    hook: Callable[[str], None],
    publish_job: Callable[[sqlite3.Connection, str], None] | None = None,
) -> None:
    with store.db() as db:
        if version == 1:
            # SQLite cannot replace a referenced table with FK enforcement active.
            # This connection is private, and the complete FK graph is checked before COMMIT.
            db.execute("PRAGMA foreign_keys=OFF")
            db.execute("PRAGMA temp_store=MEMORY")
        db.execute("BEGIN IMMEDIATE")
        if _check_save(db, row["id"]) != version:
            raise ValueError("study_schema_changed")
        if version == 1:
            db.execute(
                f"CREATE TEMP TABLE legacy_study_runs AS SELECT {LEGACY_COLUMNS} FROM study_runs"
            )
            db.execute("DROP TABLE study_runs")
        if version < 2:
            db.execute(f"CREATE TABLE study_runs({STREAM_DDL})")
            if version == 1:
                db.execute(
                    f"INSERT INTO study_runs({LEGACY_COLUMNS}) SELECT {LEGACY_COLUMNS} FROM legacy_study_runs"
                )
                db.execute("DROP TABLE legacy_study_runs")
            for ddl in TRIGGERS.values():
                db.execute(ddl)
        hook("schema_ready")
        columns = STREAM_COLUMNS.split(",")
        db.execute(
            f"INSERT INTO study_runs({STREAM_COLUMNS}) VALUES ({','.join('?' for _ in columns)})",
            tuple(row[k] for k in columns),
        )
        if publish_job is not None:
            publish_job(db, row["id"])
            link = streamed_links(db).get(row["id"])
            if link is None:
                raise ValueError("study_stream_job_run_mismatch")
            verify_job_manifest(store.root, row["id"], link)
        if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
            raise ValueError("study_lineage_corrupt")
        hook("before_commit")
    hook("committed")


def _copy_codec(
    source: Path,
    target: Path,
    sizes: dict[str, int],
    hashes: dict[str, str],
    check: Callable[[], None] = lambda: None,
) -> None:
    for name, size in sizes.items():
        with (
            codec._open(source, name, size) as (incoming, actual),
            (target / name).open("xb") as out,
        ):
            if actual != size:
                raise ValueError("study_artifact_changed")
            hasher, copied = hashlib.sha256(), 0
            while chunk := incoming.read(1024**2):
                check()
                copied += len(chunk)
                if copied > size:
                    raise ValueError("study_artifact_changed")
                hasher.update(chunk)
                out.write(chunk)
            if copied != size or hasher.hexdigest() != hashes[name]:
                raise ValueError("study_artifact_changed")
            codec._flush(out)


def _clean_stream_stage(root: Path, stage: Path, identity: tuple[int, int]) -> None:
    codec._owned_stage(stage, identity)
    for name in STREAM_FILES:
        path = safe_directory(stage / name)
        if path.exists():
            with contained_open(root, str(path.relative_to(root))) as handle:
                if os.fstat(handle.fileno()).st_nlink != 1:
                    raise ValueError("study_cleanup_link")
            path.unlink()
    if (stage / "artifact").exists():
        (stage / "artifact").rmdir()
    stage.rmdir()


@dataclass(frozen=True)
class StreamPublication:
    identifier: str
    schema: int
    sqlite_bytes: int
    history_bytes: int
    orphan_bytes: int

    @property
    def peak_bytes(self) -> int:
        return sum(STREAM_FILES.values()) + self.sqlite_bytes


def admit_stream_publication(store: Store, *, native: bool = False) -> StreamPublication:
    identifier = str(uuid4())
    with metadata(store.root) as db:
        version, sqlite_bytes = _stream_admission(db, identifier)
        if not native and any(
            db.execute(f"SELECT 1 FROM {table} LIMIT 1").fetchone()
            for table in ("series", "dataset_revisions", "import_jobs")
        ):
            raise ValueError("study_stream_isolated_owner_required")
        committed = {
            ("research-v1" if fmt == 1 else STREAM_DIRECTORY) + "/" + run_id(rid)
            for rid, fmt in db.execute("SELECT id,format FROM study_runs")
        }
    _check_publication_path(store.root, identifier)
    history_bytes, orphan_bytes = _capacity(store.root, streamed=True, committed=committed)
    return StreamPublication(identifier, version, sqlite_bytes, history_bytes, orphan_bytes)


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
                _check_save(db, identifier)
            if parent_run_id is not None:
                verify_record(store.root, _load_run(store.root, parent_run_id))
            _output(output)
            if (
                len(provenance.source_json) > MAX_SOURCE
                or len(provenance.profile_json) > MAX_PAYLOAD
            ):
                raise ValueError("study_source_byte_limit")
            source = json.loads(provenance.source_json)
            if (
                not isinstance(source, dict)
                or (not _source_files_match(source, SOURCE_FILES) and not _executor_source(source))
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
            _check_publication_path(store.root, identifier)
            base = safe_directory(store.root / "research-v1")
            base.mkdir(exist_ok=True)
            published = base / identifier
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
            _check_publication_path(store.root, identifier)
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
                    f"INSERT INTO study_runs({LEGACY_COLUMNS}) VALUES(?,?,?,?,?,?,?,?)",
                    tuple(row[k] for k in LEGACY_COLUMNS.split(",")),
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

    def save_streamed_fixture(
        self,
        fixture: _StreamedFixture,
        *,
        parent_run_id: str | None = None,
        hook: Callable[[str], None] = lambda _: None,
    ) -> dict[str, Any]:
        """Internal publication entry point for the trusted built-in synthetic producer."""
        store = self.store
        if store.writer.closed:
            raise ValueError("study_owner_closed")
        if not isinstance(fixture, _StreamedFixture):
            raise ValueError("streamed_study_fixture_required")
        if not store.heavy.acquire(blocking=False):
            raise ValueError("heavy_busy")
        try:
            return self._save_streamed_fixture(fixture, parent_run_id, hook)
        finally:
            store.heavy.release()

    def _save_streamed_fixture(
        self, fixture: _StreamedFixture, parent: str | None, hook: Callable[[str], None]
    ) -> dict[str, Any]:
        root = self.store.root
        identifier = str(uuid4())
        with metadata(root) as db:
            version, sqlite_bytes = _stream_admission(db, identifier)
        if parent is not None:
            verify_record(root, _load_run(root, parent))
        source = codec._stage(fixture.directory)
        if source.is_relative_to(root):
            raise ValueError("study_fixture_source_inside_owner")
        artifact = codec.verify_artifact(source)
        if artifact["artifact_id"] != fixture.artifact_id:
            raise ValueError("study_fixture_artifact_changed")
        return self._publish_stream(
            source,
            artifact,
            fixture.provenance,
            identifier,
            version,
            parent,
            hook,
            sqlite_bytes=sqlite_bytes,
        )

    def _save_transport_owned(
        self,
        stage: "VerifiedStage",
        admission: StreamPublication,
        job_id: str,
        request: StreamRequest,
        hook: Callable[[str], None],
        begin_commit: Callable[[], None],
        publish_job: Callable[[sqlite3.Connection, str], None],
    ) -> dict[str, Any]:
        from dataclasses import asdict
        from liqva.services.study_stream import VerifiedStage
        from liqva.study_stream_transport import STAGE_ROOT, ARTIFACT

        if not isinstance(stage, VerifiedStage) or stage._store is not self.store:
            raise ValueError("study_stream_owned_stage_required")
        stage.check()
        source = codec._stage(stage._path)
        if source.parent.parent != self.store.root / STAGE_ROOT or source.name != ARTIFACT:
            raise ValueError("study_stream_owned_stage_required")
        artifact = codec._decode(stage.manifest_json)
        if artifact["artifact_id"] != stage.artifact_id or stage.batch != request.batch:
            raise ValueError("study_stream_owned_stage_identity")
        execution = {
            "job_id": job_id,
            "request": request.payload(),
            "prepared_input_sha256": stage.input_sha256,
            "bars": asdict(stage.bars),
        }
        _transport_execution(execution, artifact, stage.provenance)
        return self._publish_stream(
            source,
            artifact,
            stage.provenance,
            admission.identifier,
            admission.schema,
            None,
            hook,
            sqlite_bytes=admission.sqlite_bytes,
            execution=execution,
            check=stage.check,
            begin_commit=begin_commit,
            publish_job=publish_job,
        )

    def _publish_stream(
        self,
        source: Path,
        artifact: dict[str, Any],
        provenance: Provenance,
        identifier: str,
        version: int,
        parent: str | None,
        hook: Callable[[str], None],
        *,
        sqlite_bytes: int,
        execution: dict[str, Any] | None = None,
        check: Callable[[], None] = lambda: None,
        begin_commit: Callable[[], None] = lambda: None,
        publish_job: Callable[[sqlite3.Connection, str], None] | None = None,
    ) -> dict[str, Any]:
        root = self.store.root
        hashes = _stream_checksums(artifact)
        sizes = {
            codec.MANIFEST: len(canonical(artifact).encode()),
            codec.OUTCOMES: artifact["byte_count"],
            codec.COMPLETE: 0,
        }
        row = {
            "id": identifier,
            "format": 2,
            "created_us": time.time_ns() // 1000,
            "parent_id": parent,
            "result_id": None,
            "output_sha256": None,
            "artifact_id": artifact["artifact_id"],
            "artifact_manifest_sha256": hashes[codec.MANIFEST],
            "artifact_content_sha256": hashes[codec.OUTCOMES],
            "source_sha256": sha(provenance.source_json),
        }
        manifest = _stream_manifest(
            row, artifact, json.loads(provenance.profile_json), execution, version=STREAM_FORMAT
        )
        blobs = {"run.json": canonical(manifest).encode(), "source.json": provenance.source_json}
        row["manifest_sha256"] = sha(blobs["run.json"])
        if len(blobs["run.json"]) > MAX_PAYLOAD or len(blobs["source.json"]) > MAX_SOURCE:
            raise ValueError("study_artifact_byte_limit")
        if execution is None:
            _capacity(root, streamed=True)
            self.store.admit(sum(sizes.values()) + sum(map(len, blobs.values())) + sqlite_bytes)
        check()
        hook("admitted")
        _check_publication_path(root, identifier)
        base = safe_directory(root / STREAM_DIRECTORY)
        base.mkdir(exist_ok=True)
        published = base / identifier
        stage = base / (".stage-" + identifier)
        stage.mkdir(mode=0o700)
        identity = codec._file_id(stage.lstat())
        renamed = False
        try:
            codec_dir = stage / "artifact"
            codec_dir.mkdir(mode=0o700)
            _copy_codec(source, codec_dir, sizes, hashes, check)
            for name, raw in blobs.items():
                with (stage / name).open("xb") as out:
                    out.write(raw)
                    codec._flush(out)
            _verify_stream(root, row, directory=f"{STREAM_DIRECTORY}/{stage.name}", check=check)
            sync_directory(codec_dir)
            sync_directory(stage)
            hook("staged")
            check()
            codec._owned_stage(stage, identity)
            _check_publication_path(root, identifier)
            stage.rename(published)
            renamed = True
            sync_directory(base)
            sync_directory(root)
            hook("published")
            _verify_stream(root, row, check=check)
            begin_commit()
            _insert_stream(self.store, row, version, hook, publish_job)
        finally:
            if not renamed:
                _clean_stream_stage(root, stage, identity)
        return _stream_record(row)

    def list_streamed(
        self, *, after: str | None = None, limit: int = 25, include_mode: bool = False
    ) -> list[dict[str, Any]]:
        """Catalog committed runs; public rows include a bounded manifest summary."""
        return [
            _stream_record(row)
            for row in _list_runs(self.store.root, 2, after, limit, include_mode=include_mode)
        ]

    def show_streamed(self, identifier: str, *, include_summary: bool = False) -> dict[str, Any]:
        return self._read_streamed(identifier, include_summary=include_summary)

    def _read_streamed(
        self,
        identifier: str,
        *,
        collect: codec.ReturnCollector | None = None,
        include_summary: bool = False,
    ) -> dict[str, Any]:
        row = _load_run(self.store.root, identifier, version=2)
        result, _ = _verify_stream(self.store.root, row, collect=collect)
        request = self._check_streamed_link(identifier, result["manifest"])
        if include_summary:
            result["record"]["summary"] = _stream_summary(request, result["manifest"])
        return result

    def statistics_streamed(
        self, identifier: str, *, summarize: Callable[..., Any] = summarize_returns
    ) -> dict[str, Any]:
        # Provisional observations stay local until the artifact and job binding verify.
        observations: dict[tuple[Cohort, int], list[ReturnObservation]] = {}

        def collect(
            key: tuple[Cohort, int, int], horizon: int, start: int, end: int, ratio: Decimal
        ) -> None:
            observations.setdefault((key[0], horizon), []).append(
                ReturnObservation(key, start, end, ratio)
            )

        value = self._read_streamed(identifier, collect=collect, include_summary=True)
        artifact = value["manifest"]["artifact"]
        executor = value["manifest"]["provenance"].get("executor")
        family, rank, on_revision = (
            _trial_snapshot(self.store.root, identifier)
            if executor == NATIVE_STREAM_EXECUTOR
            else (None, None, None)
        )
        cells, comparisons = summarize(
            artifact["summaries"], observations, artifact["content_sha256"]
        )
        return {
            "record": value["record"],
            "executor": executor,
            "outcome_count": artifact["row_count"],
            "cells": cells,
            "comparisons": comparisons,
            "trials_in_snapshot": family,
            "trial_rank": rank,
            "trials_on_revision": on_revision,
        }

    def _check_streamed_link(
        self, identifier: str, manifest: dict[str, Any]
    ) -> StreamRequest | None:
        execution = manifest.get("execution")
        if execution is None:
            return None
        with metadata(self.store.root) as db:
            if not db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='study_jobs'"
            ).fetchone():
                raise ValueError("study_stream_job_run_mismatch")
            row = db.execute(
                "SELECT CASE WHEN length(CAST(body_json AS BLOB)) <= ? THEN body_json END,"
                " state,stage,error,run_id FROM study_jobs WHERE id=?",
                (MAX_JOB_BODY, execution["job_id"]),
            ).fetchone()
            if row is None or row[1] != "succeeded" or row[4] != identifier:
                raise ValueError("study_stream_job_run_mismatch")
            request = checked_job(row[0], row[1], row[2], row[3], row[4], 2)
            if request is None or request.payload() != execution["request"]:
                raise ValueError("study_stream_job_run_mismatch")
            return request

    def verify_streamed(self, identifier: str) -> dict[str, str]:
        self.show_streamed(identifier)
        return {"run_id": identifier, "status": "verified"}

    def page_streamed(
        self,
        identifier: str,
        *,
        limit: int = codec.MAX_PAGE_ROWS,
        cursor: codec.PageCursor | None = None,
    ) -> codec.ArtifactPage:
        row = _load_run(self.store.root, identifier, version=2)
        result, page = _verify_stream(self.store.root, row, limit=limit, cursor=cursor)
        self._check_streamed_link(identifier, result["manifest"])
        assert page is not None
        return page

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
