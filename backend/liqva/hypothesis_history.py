"""Immutable FX hypothesis artifacts. SQLite binds each manifest to one published run."""

import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import stat
from typing import Any
from uuid import UUID

from liqva.crypto_ingest import safe_directory
from liqva.ingest import contained_open
from liqva.storage import StorageError
from liqva.study_worker import encoded

RUN_DDL = "id TEXT PRIMARY KEY, manifest_sha256 TEXT NOT NULL, created_us INTEGER NOT NULL"
JOB_DDL = (
    "id TEXT PRIMARY KEY, request_key TEXT UNIQUE NOT NULL, body_hash TEXT NOT NULL, "
    "state TEXT NOT NULL, created_us INTEGER NOT NULL, updated_us INTEGER NOT NULL, "
    "error TEXT, message TEXT, run_id TEXT UNIQUE REFERENCES hypothesis_runs(id), "
    "CHECK((state='succeeded')=(run_id IS NOT NULL))"
)
FILES = {
    "request.json": 16384,
    "source.json": 4 * 1024**2,
    "result.json": 2 * 1024**2,
    "events.jsonl": 256 * 1024**2,
}
MANIFEST = "manifest.json"
# A run on several years keeps the events of each year in a compressed file of its own.
YEARS_FORMAT = "fx-hypothesis-years-v1"
YEAR_LIMIT = 32 * 1024**2


def year_file(year: int) -> str:
    return f"events-{year}.jsonl.gz"


def source_bytes() -> bytes:
    root = Path(__file__).resolve().parents[2]
    paths = sorted((root / "backend" / "liqva").rglob("*.py"))
    paths.extend([root / "requirements.lock", root / "pyproject.toml"])
    return encoded(
        {
            "files": {p.relative_to(root).as_posix(): p.read_text(encoding="utf8") for p in paths},
            "python": platform.python_version(),
            "platform": platform.system(),
            "machine": platform.machine(),
            "packages": {
                p: metadata.version(p) for p in ("duckdb", "pydantic", "tzdata", "fastapi")
            },
        }
    )


def put(path: Path, data: bytes) -> None:
    with path.open("xb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())


def checksum(root: Path, path: str, limit: int, *, sync: bool = False) -> str:
    with contained_open(root, path) as handle:
        info = os.fstat(handle.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > limit:
            raise ValueError("hypothesis_artifact_limit")
        h = hashlib.sha256()
        while block := handle.read(1024**2):
            h.update(block)
    if sync:
        with (root / path).open("r+b") as out:
            out.flush()
            os.fsync(out.fileno())
    return h.hexdigest()


def artifact_dir(identifier: str) -> str:
    if str(UUID(identifier)) != identifier:
        raise ValueError("invalid_hypothesis_id")
    return "hypotheses/" + identifier


def manifest_hashes(root: Path, identifier: str, manifest_sha: str) -> dict[str, str]:
    with contained_open(root, artifact_dir(identifier) + "/" + MANIFEST) as handle:
        raw = handle.read(4097)
    # The database binds these bytes; nothing is parsed before the match.
    if len(raw) > 4096 or hashlib.sha256(raw).hexdigest() != manifest_sha:
        raise ValueError("invalid_hypothesis_artifact")
    manifest = json.loads(raw)
    if (
        set(manifest) != {"id", "files", "format"}
        or manifest["id"] != identifier
        or manifest["format"] != "fx-hypothesis-v1"
        or set(manifest["files"]) != set(FILES)
    ):
        raise ValueError("invalid_hypothesis_artifact")
    hashes: dict[str, str] = manifest["files"]
    return hashes


def require_exact_files(root: Path, identifier: str) -> None:
    directory = safe_directory(root / artifact_dir(identifier))
    names = {p.name for p in directory.iterdir()} if directory.is_dir() else set()
    if names != {*FILES, MANIFEST}:
        raise ValueError("hypothesis_artifact_files_mismatch")


def verify(root: Path, identifier: str, manifest_sha: str) -> dict[str, str]:
    prefix = artifact_dir(identifier)
    hashes = manifest_hashes(root, identifier, manifest_sha)
    for file, limit in FILES.items():
        if checksum(root, prefix + "/" + file, limit) != hashes[file]:
            raise ValueError("hypothesis_artifact_corrupt")
    return hashes


def verified_result(root: Path, identifier: str, sha: str) -> dict[str, Any]:
    try:
        verify(root, identifier, sha)
        with contained_open(root, artifact_dir(identifier) + "/result.json") as handle:
            value: dict[str, Any] = json.load(handle)
            return value
    except (KeyError, OSError, TypeError, ValueError):
        raise StorageError("study_unavailable") from None


OVERVIEW = (
    "symbol",
    "series_family",
    "direction",
    "zone_tf_s",
    "observation_tf_s",
    "start_us",
    "end_us",
    "parameters",
    "candidates",
    "reached",
    "comparison",
)
COMPARISON = ("compared", "difference_pp", "difference_ci_low_pp", "difference_ci_high_pp")


def saved_result(root: Path, identifier: str, manifest_sha: str) -> dict[str, Any]:
    """The result checked against the verified manifest only; events are never opened."""
    expected = manifest_hashes(root, identifier, manifest_sha)["result.json"]
    limit = FILES["result.json"]
    with contained_open(root, artifact_dir(identifier) + "/result.json") as handle:
        raw = handle.read(limit + 1)
    if len(raw) > limit or hashlib.sha256(raw).hexdigest() != expected:
        raise ValueError("hypothesis_artifact_corrupt")
    value: dict[str, Any] = json.loads(raw)
    return value


def instrument_symbol(value: dict[str, Any]) -> str:
    symbol: str = json.loads(value["source"]["dataset"]["identity_json"])["instrument"]["symbol"]
    return symbol


def overview(root: Path, identifier: str, manifest_sha: str) -> dict[str, Any]:
    try:
        value = saved_result(root, identifier, manifest_sha)
        request = value["request"]
        summary = value["summary"]
        # Results saved before entries were compared with random ones have no such key.
        compared = value.get("comparison")
        return {
            "symbol": instrument_symbol(value),
            **{key: request[key] for key in OVERVIEW[1:-3]},
            "candidates": summary["candidates"],
            "reached": summary["terminal"]["reached"],
            "comparison": None if compared is None else {k: compared[k] for k in COMPARISON},
            # Rows of the first setup, saved before there was a choice, do not name it.
            **{key: request[key] for key in ("setup", "final_of") if key in request},
        }
    except (KeyError, OSError, TypeError, ValueError):
        return dict.fromkeys(OVERVIEW)


def publish(directory: Path, identifier: str) -> str:
    hashes = {f: checksum(directory, f, cap, sync=True) for f, cap in FILES.items()}
    with contained_open(directory, "result.json") as f:
        result = json.load(f)
    if (
        result["format"] != "fx-hypothesis-v1"
        or result["events_sha256"] != hashes["events.jsonl"]
        or hashlib.sha256(encoded(result["request"])).hexdigest() != hashes["request.json"]
        or sum(result["summary"]["terminal"].values()) != result["summary"]["candidates"]
    ):
        raise ValueError("invalid_hypothesis_artifact")
    raw = encoded({"id": identifier, "format": "fx-hypothesis-v1", "files": hashes})
    put(directory / MANIFEST, raw)
    from liqva.crypto_ingest import sync_directory

    sync_directory(directory)
    directory.rename(safe_directory(directory.parent / identifier))
    sync_directory(directory.parent)
    return hashlib.sha256(raw).hexdigest()
