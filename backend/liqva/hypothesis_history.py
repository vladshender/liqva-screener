"""Immutable FX hypothesis artifacts. SQLite binds each manifest to one published run."""

from collections.abc import Container, Iterator
from contextlib import contextmanager
import gzip
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import re
import stat
from typing import Any
from uuid import UUID

from liqva.crypto_ingest import safe_directory
from liqva.domain.trade_statistics import difference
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
MANIFEST_LIMIT = 4096
FORMAT = "fx-hypothesis-v1"
# A run on several years keeps the events of each year in a compressed file of its own.
YEARS_FORMAT = "fx-hypothesis-years-v1"
YEAR_FILE = re.compile(r"events-([0-9]{4})\.jsonl\.gz", re.ASCII)
YEAR_LIMIT = 32 * 1024**2
# What every entry saw on larger timeframes, only in runs with layers of context: one file for
# all years, because the manifest has no room for another one of each.
CONTEXT_FILE = "context.jsonl.gz"
CONTEXT_LIMIT = 128 * 1024**2
LINE_LIMIT = 1024**2
# How every entry was traded, only in runs with a plan; one file for all years too.
TRADES_FILE = "trades.jsonl.gz"
TRADES_LIMIT = 128 * 1024**2
# What a request asks for, the file it leaves and its size limit.
EVIDENCE = {"context": (CONTEXT_FILE, CONTEXT_LIMIT), "plan": (TRADES_FILE, TRADES_LIMIT)}


def year_file(year: int) -> str:
    return f"events-{year}.jsonl.gz"


def files_of(years: list[int] | None, evidence: Container[str] = ()) -> dict[str, int]:
    """Every file of a run except its manifest, with the size limit of each.

    `evidence` has the parts of a request, or the names of files, that need one more file.
    """
    seen = {
        name: limit
        for part, (name, limit) in EVIDENCE.items()
        if part in evidence or name in evidence
    }
    if years is None:
        return {**FILES, **seen}
    shared = {name: limit for name, limit in FILES.items() if name != "events.jsonl"}
    return {**shared, **seen, **{year_file(year): YEAR_LIMIT for year in years}}


def file_limit(name: str) -> int:
    if name == MANIFEST:
        return MANIFEST_LIMIT
    for file, limit in EVIDENCE.values():
        if name == file:
            return limit
    if name not in FILES and YEAR_FILE.fullmatch(name) is None:
        raise ValueError("invalid_hypothesis_artifact")
    return FILES.get(name, YEAR_LIMIT)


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
        raw = handle.read(MANIFEST_LIMIT + 1)
    # The database binds these bytes; nothing is parsed before the match.
    if len(raw) > MANIFEST_LIMIT or hashlib.sha256(raw).hexdigest() != manifest_sha:
        raise ValueError("invalid_hypothesis_artifact")
    manifest = json.loads(raw)
    if set(manifest) != {"id", "files", "format"} or manifest["id"] != identifier:
        raise ValueError("invalid_hypothesis_artifact")
    found = [YEAR_FILE.fullmatch(name) for name in manifest["files"]]
    years = sorted(int(match[1]) for match in found if match)
    if (manifest["format"], bool(years)) not in ((FORMAT, False), (YEARS_FORMAT, True)) or set(
        manifest["files"]
    ) != set(files_of(years or None, manifest["files"])):
        raise ValueError("invalid_hypothesis_artifact")
    hashes: dict[str, str] = manifest["files"]
    return hashes


def require_exact_files(root: Path, identifier: str, manifest_sha: str) -> None:
    expected = manifest_hashes(root, identifier, manifest_sha)
    directory = safe_directory(root / artifact_dir(identifier))
    names = {p.name for p in directory.iterdir()} if directory.is_dir() else set()
    if names != {*expected, MANIFEST}:
        raise ValueError("hypothesis_artifact_files_mismatch")


def verify(root: Path, identifier: str, manifest_sha: str) -> dict[str, str]:
    prefix = artifact_dir(identifier)
    hashes = manifest_hashes(root, identifier, manifest_sha)
    for file, expected in hashes.items():
        if checksum(root, prefix + "/" + file, file_limit(file)) != expected:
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
# Of a request: absent from its bytes unless it is asked for.
OPTIONAL = (
    "setup",
    "final_of",
    "years",
    "context",
    "plan",
    "hours",
    "context_required",
    "level_hours",
)
TRADES = ("difference_r", "difference_ci_low_r", "difference_ci_high_r")
COUNTED = ("comparison", "trades")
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


def _trades_overview(trades: dict[str, Any]) -> dict[str, Any]:
    """The mean result after the spread, or before costs if the data have none, and the main one."""
    net = trades["net"]
    side = net or trades["gross"]
    main = difference(trades)
    return {
        "trades": trades["trades"],
        "after_spread": net is not None,
        "mean_r": side["mean_r"],
        # As they were saved; without the spread there is no range at all.
        **{name: net and net[name] for name in ("mean_ci_low_r", "mean_ci_high_r")},
        # Whether a profit is told depends on it; runs of the first rules have none.
        **({"reserve_ci_low_r": net["reserve"]["mean_ci_low_r"]} if "reserve" in side else {}),
        **{name: main[name] for name in TRADES},
    }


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
            # With a plan the cases of a setup end by its own trades, not by the first target.
            "reached": None if "trades" in value else summary["terminal"]["reached"],
            "comparison": None if compared is None else {k: compared[k] for k in COMPARISON},
            **({"trades": _trades_overview(value["trades"])} if "trades" in value else {}),
            # Rows of the first setup, saved before there was a choice, do not name it.
            **{key: request[key] for key in OPTIONAL if key in request},
        }
    except (KeyError, OSError, TypeError, ValueError):
        return dict.fromkeys(OVERVIEW)


@contextmanager
def year_events(root: Path, path: str) -> Iterator[gzip.GzipFile]:
    with contained_open(root, path) as raw, gzip.GzipFile(fileobj=raw, mode="rb") as events:
        yield events


def _events_sha256(root: Path, path: str, limit: int) -> str:
    h, size = hashlib.sha256(), 0
    with year_events(root, path) as events:
        while block := events.read(1024**2):
            size += len(block)
            if size > limit:
                raise ValueError("hypothesis_artifact_limit")
            h.update(block)
    return h.hexdigest()


def _evidence_complete(directory: Path, name: str, told: dict[str, Any], entries: int) -> bool:
    """One line of evidence for every entry, and the very lines the result names."""
    checksum, found = hashlib.sha256(), 0
    with year_events(directory, name) as lines:
        while line := lines.readline(LINE_LIMIT):
            checksum.update(line)
            found += line.endswith(b"\n")
    return bool(
        checksum.hexdigest() == told["evidence_sha256"] and found == told["entries"] == entries
    )


def _windows_add_up(result: dict[str, Any], parts: list[dict[str, Any]]) -> bool:
    """Every window of level hours gave a level or has a reason, in each period and in all."""
    told = [part["summary"].get("level_windows") for part in parts]
    if "level_hours" not in result["request"]:
        return not any(told)
    if not all(told):
        return False
    whole, *years = [
        (found["total"], found["levels"], *found["without"].values()) for found in told
    ]
    return all(total == sum(rest) for total, *rest in (whole, *years)) and (
        not years or whole == tuple(map(sum, zip(*years)))
    )


def _complete(directory: Path, result: dict[str, Any], hashes: dict[str, str]) -> bool:
    """Whether the numbers belong to the files next to them."""
    if hashlib.sha256(encoded(result["request"])).hexdigest() != hashes["request.json"]:
        return False
    request = result["request"]
    # A run counts targets or trades, never both.
    if any(name in result and (name == "trades") != ("plan" in request) for name in COUNTED):
        return False
    for part, name in (("context", "context"), ("plan", "trades")):
        if (part in request) != (name in result):
            return False
        if name in result:
            counted = next((result[key] for key in COUNTED if key in result), None)
            file = EVIDENCE[part][0]
            if counted is None or not _evidence_complete(
                directory, file, result[name], counted["entries"]
            ):
                return False
    parts = [result]
    if result["format"] == YEARS_FORMAT:
        rows = result["years"]
        if [row["year"] for row in rows] != result["request"]["years"]:
            return False
        limit = FILES["events.jsonl"]
        for row in rows:
            if _events_sha256(directory, year_file(row["year"]), limit) != row["events_sha256"]:
                return False
        if result["event_count"] != sum(row["event_count"] for row in rows):
            return False
        for state, count in result["summary"]["terminal"].items():
            if state == "censored":
                # A case that waited into the next chosen year is counted in that one only.
                count += result.get("handed_over", 0)
            if count != sum(row["summary"]["terminal"][state] for row in rows):
                return False
        parts += rows
    elif result["events_sha256"] != hashes["events.jsonl"]:
        return False
    if not _windows_add_up(result, parts):
        return False
    return all(
        sum(part["summary"]["terminal"].values()) == part["summary"]["candidates"] for part in parts
    )


def publish(directory: Path, identifier: str) -> str:
    checksum(directory, "result.json", FILES["result.json"])
    with contained_open(directory, "result.json") as f:
        result = json.load(f)
    if result["format"] not in (FORMAT, YEARS_FORMAT):
        raise ValueError("invalid_hypothesis_artifact")
    files = files_of(
        result["request"]["years"] if result["format"] == YEARS_FORMAT else None,
        {part for part in EVIDENCE if part in result["request"]},
    )
    hashes = {f: checksum(directory, f, cap, sync=True) for f, cap in files.items()}
    if not _complete(directory, result, hashes):
        raise ValueError("invalid_hypothesis_artifact")
    raw = encoded({"id": identifier, "format": result["format"], "files": hashes})
    if len(raw) > MANIFEST_LIMIT:
        raise ValueError("hypothesis_artifact_limit")
    put(directory / MANIFEST, raw)
    from liqva.crypto_ingest import sync_directory

    sync_directory(directory)
    directory.rename(safe_directory(directory.parent / identifier))
    sync_directory(directory.parent)
    return hashlib.sha256(raw).hexdigest()
