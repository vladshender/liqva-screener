"""Local immutable FX objects. No reader SDK, acquisition, corrections or GC."""

import argparse
import os
from collections.abc import Callable, Generator, Iterator
from contextlib import closing, contextmanager, nullcontext
from dataclasses import asdict, dataclass
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import re
import shutil
import sqlite3
import struct
from typing import Any, Never, cast
from uuid import uuid4

import duckdb

from liqva.crypto_ingest import (
    Control,
    hash_source,
    safe_directory,
    sigint_cancellation,
    sync_directory,
)
from liqva.domain.v2 import Instrument, TimeProfile, digest
from liqva.fx import BI5Profile, Decoder, Limits, Quality, QuoteRecord
from liqva.ingest import contained_open
from liqva.observability import event, fx_boundary, fx_operation, owned_file, setup
from liqva.ownership import owner
from liqva.services.jobs import sync_file
from liqva.storage import Store, canonical

FORMAT = "fx-store-v1"
WRITER = "fx-quotes-zstd-v1"
MAX_MANIFEST = 1024**2
MAX_METADATA = 32 * 1024**2
MAX_OBJECTS = 256
MAX_REVISIONS = 512
MAX_FRAGMENTS = 256
MAX_FRAGMENT = 8 * 1024**2
MAX_IMPORT = 32 * 1024**2
MAX_ROOT = 256 * 1024**2
MAX_ENTRIES = 4096
FREE_FLOOR = 64 * 1024**2
SCHEMA = {
    "source_ordinal": "BIGINT",
    "offset_ms": "UINTEGER",
    "time_us": "BIGINT",
    "ask_units": "UINTEGER",
    "bid_units": "UINTEGER",
    "ask_size_bits": "UINTEGER",
    "bid_size_bits": "UINTEGER",
    "source_hash": "VARCHAR",
    "profile_id": "VARCHAR",
    "origin_us": "BIGINT",
    "valid": "BOOLEAN",
    "reasons": "VARCHAR",
}


def profile_payload(profile: BI5Profile) -> dict[str, Any]:
    return asdict(profile)


def load_profile(payload: dict[str, Any]) -> BI5Profile:
    data = dict(payload)
    data["instrument"] = Instrument.forex(data["instrument"]["symbol"])
    data["time_profile"] = TimeProfile(data["time_profile"])
    profile = BI5Profile(**data)
    if canonical(profile_payload(profile)) != canonical(payload):
        raise ValueError("fx_profile_mismatch")
    return profile


@dataclass(frozen=True)
class Source:
    root: Path
    file: str
    sha256: str
    profile: BI5Profile
    origin_us: int

    def __post_init__(self) -> None:
        Decoder(self.profile, self.origin_us)
        if not isinstance(self.sha256, str) or re.fullmatch(r"[0-9a-f]{64}", self.sha256) is None:
            raise ValueError("invalid_source_checksum")


def _identity(profile: BI5Profile, origin: int) -> str:
    return digest("fxobj1", {"profile": profile_payload(profile), "origin_us": origin})


def _single(root: Path, relative: str, maximum: int, control: Control) -> tuple[str, int]:
    with contained_open(root, relative) as handle:
        info = os.fstat(handle.fileno())
        if info.st_nlink != 1 or info.st_size > maximum:
            raise ValueError("fx_file_link_or_limit")
        return hash_source(handle, control, maximum), info.st_size


def _lock_check(root: Path) -> None:
    # Windows byte-range ownership also rejects reads beyond EOF. Validate the handle
    # without reading the lock byte; the OS lock acquisition reports contention.
    with contained_open(root, "writer.lock") as handle:
        if os.fstat(handle.fileno()).st_nlink != 1:
            raise ValueError("fx_lock_link")


def _admit(root: Path, projected: int, control: Control, *, projected_entries: int = 0) -> None:
    """Bound traversal as well as bytes, including all retained orphan/stage files."""
    if projected_entries > MAX_ENTRIES:
        raise ValueError("fx_entry_limit")
    total = entries = 0
    stack = [root]
    while stack:
        control.check()
        for path in stack.pop().iterdir():
            entries += 1
            if entries + projected_entries > MAX_ENTRIES:
                raise ValueError("fx_entry_limit")
            safe_directory(path)
            if path.is_dir():
                stack.append(path)
            else:
                if path.stat().st_nlink != 1:
                    raise ValueError("fx_file_link_or_limit")
                total += path.stat().st_size
    if total + projected > MAX_ROOT or shutil.disk_usage(root).free - projected < FREE_FLOOR:
        raise ValueError("fx_disk_admission")


def _revision(value: str) -> None:
    if not isinstance(value, str) or re.fullmatch(r"[0-9a-f]{32}", value) is None:
        raise ValueError("invalid_fx_revision")


@contextmanager
def _reservation(
    store: Store | None, owner_root: Path | None, *, existing: bool = False
) -> Iterator[Path]:
    if (store is None) == (owner_root is None):
        raise ValueError("fx_owner_mode_required")
    if store is not None:
        if store.writer.closed:
            raise ValueError("fx_owner_closed")
        if not store.heavy.acquire(blocking=False):
            raise ValueError("capacity_busy")
        try:
            with nullcontext() if existing else fx_boundary(store.root, False):
                yield safe_directory(store.root).resolve()
        finally:
            store.heavy.release()
    else:
        assert owner_root is not None
        shared = safe_directory(owner_root)
        if existing:
            if not shared.is_dir() or not (shared / "writer.lock").is_file():
                raise ValueError("fx_owner_missing")
        else:
            shared.mkdir(parents=True, exist_ok=True)
        if (shared / "writer.lock").exists():
            _lock_check(shared)
        with owner(shared):
            with owned_file(shared) if existing else fx_boundary(shared, True):
                yield shared.resolve()


@contextmanager
def _session(
    root: Path,
    store: Store | None,
    owner_root: Path | None,
    control: Control,
    *,
    create: bool,
    read_only: bool = False,
) -> Iterator[tuple[Path, sqlite3.Connection]]:
    if read_only and create:
        raise ValueError("fx_read_only_initialization")
    root = safe_directory(root).resolve()
    with _reservation(store, owner_root, existing=read_only) as shared:
        if root == shared or root.is_relative_to(shared) or shared.is_relative_to(root):
            raise ValueError("separate_fx_owner_root_required")
        if create:
            root.mkdir(parents=True, exist_ok=True)
        if not root.is_dir():
            raise ValueError("fx_root_missing")
        marker = root / "fx-store.json"
        if not marker.exists():
            if not create or any(root.iterdir()):
                raise ValueError("explicit_new_fx_root_required")
        if (root / "writer.lock").exists():
            _lock_check(root)
        else:
            if read_only:
                raise ValueError("fx_lock_missing")
            _admit(root, 0, control, projected_entries=1)
        with owner(root):
            expected = canonical({"format": FORMAT, "owner_root": str(shared)})
            if not marker.exists():
                _admit(root, 0, control, projected_entries=1)
                with marker.open("x", encoding="utf-8") as handle:
                    handle.write(expected)
                    handle.flush()
                    os.fsync(handle.fileno())
                sync_directory(root)
            with contained_open(root, marker.name) as handle:
                if (
                    os.fstat(handle.fileno()).st_nlink != 1
                    or handle.read(4097) != expected.encode()
                ):
                    raise ValueError("fx_marker_or_owner_mismatch")
            control.check()
            # Include manifest, possible SQLite growth and rollback journal, not only
            # Parquet bytes. Both database and journal are bounded by MAX_METADATA.
            path = root / "fx.sqlite3"
            metadata_entries = (
                int(not path.exists()) + int(not (root / "fx.sqlite3-journal").exists())
                if create
                else 0
            )
            _admit(
                root,
                MAX_IMPORT + MAX_MANIFEST + 2 * MAX_METADATA if create else 0,
                control,
                projected_entries=metadata_entries,
            )
            for suffix in ("", "-wal", "-shm", "-journal"):
                name = path.name + suffix
                if (root / name).exists():
                    _single(root, name, MAX_METADATA, control)
            if not create and not path.exists():
                raise ValueError("fx_metadata_missing")
            target = path.as_uri() + "?mode=ro" if read_only else str(path)
            with closing(sqlite3.connect(target, uri=read_only)) as db:
                if not read_only:
                    db.execute("PRAGMA synchronous=FULL")
                if db.execute("PRAGMA user_version").fetchone()[0] not in (
                    (0, 1) if create else (1,)
                ):
                    raise ValueError("unsupported_fx_metadata")
                page_size = db.execute("PRAGMA page_size").fetchone()[0]
                if not read_only:
                    db.execute(f"PRAGMA max_page_count={MAX_METADATA // page_size}")
                if create:
                    db.executescript("""
                        CREATE TABLE IF NOT EXISTS revisions(
                            id TEXT PRIMARY KEY, manifest TEXT NOT NULL, sha256 TEXT NOT NULL);
                        CREATE TABLE IF NOT EXISTS active(
                            singleton INTEGER PRIMARY KEY CHECK(singleton=1), revision TEXT NOT NULL);
                        PRAGMA user_version=1;
                    """)
                if db.execute("SELECT count(*) FROM revisions").fetchone()[0] > MAX_REVISIONS:
                    raise ValueError("fx_revision_limit")
                yield root, db


def _connect_native() -> duckdb.DuckDBPyConnection:
    return duckdb.connect(
        config={"memory_limit": "64MiB", "threads": 1, "max_temp_directory_size": "0B"}
    )


@contextmanager
def _native(control: Control) -> Iterator[duckdb.DuckDBPyConnection]:
    with control.lock:
        if control.native is not None:
            raise ValueError("fx_control_busy")
        native = _connect_native()
        control.native = native
    try:
        yield native
    finally:
        with control.lock:
            native.close()  # owner/reservation stays held until actual close returns
            control.native = None


def _snapshot(root: Path, db: sqlite3.Connection, revision: str | None) -> dict[str, Any]:
    if revision is None:
        row = db.execute("SELECT revision FROM active WHERE singleton=1").fetchone()
        if row is None:
            return {"objects": {}}
        revision = row[0]
    _revision(revision)
    row = db.execute(
        "SELECT length(CAST(manifest AS BLOB)) FROM revisions WHERE id=?", [revision]
    ).fetchone()
    if row is None or row[0] > MAX_MANIFEST:
        raise ValueError("fx_revision_unavailable")
    wire, sha = db.execute(
        "SELECT manifest,sha256 FROM revisions WHERE id=?", [revision]
    ).fetchone()
    if hashlib.sha256(wire.encode()).hexdigest() != sha:
        raise ValueError("fx_manifest_corrupt")
    with contained_open(root, f"revision-{revision}/manifest.json") as handle:
        if (
            os.fstat(handle.fileno()).st_nlink != 1
            or handle.read(MAX_MANIFEST + 1) != wire.encode()
        ):
            raise ValueError("fx_manifest_corrupt")
    result: dict[str, Any] = json.loads(wire)
    if (
        result.get("version") != "fx-snapshot-v1"
        or result.get("writer") != WRITER
        or result.get("schema") != SCHEMA
        or result.get("revision_id") != revision
        or result.get("coverage") != "unknown"
        or result.get("calendar") != "unknown"
        or result.get("availability") != "latest-final-not-point-in-time"
        or not isinstance(result.get("objects"), dict)
        or len(result["objects"]) > MAX_OBJECTS
    ):
        raise ValueError("fx_manifest_contract")
    return result


def _wire(record: QuoteRecord) -> tuple[Any, ...]:
    return (
        record.source_ordinal,
        record.offset_ms,
        record.time_us,
        record.ask_units,
        record.bid_units,
        record.ask_size_bits,
        record.bid_size_bits,
        record.source_hash,
        digest("fxprofile1", profile_payload(record.profile)),
        record.origin_us,
        record.valid,
        canonical(record.reasons),
    )


def _update(hasher: Any, row: tuple[Any, ...]) -> None:
    hasher.update((canonical(row) + "\n").encode())


def _verify_object(
    root: Path,
    obj: dict[str, Any],
    native: duckdb.DuckDBPyConnection,
    control: Control,
    *,
    stage: Path | None = None,
) -> None:
    profile = load_profile(obj["profile"])
    origin = obj["origin_us"]
    Decoder(profile, origin)
    if obj["id"] != _identity(profile, origin) or obj["end_us"] != origin + profile.width_us:
        raise ValueError("fx_object_identity")
    source_hash = obj["source_sha256"]
    if not isinstance(source_hash, str) or re.fullmatch(r"[0-9a-f]{64}", source_hash) is None:
        raise ValueError("fx_source_provenance")
    if not isinstance(obj["artifacts"], list) or len(obj["artifacts"]) > MAX_FRAGMENTS:
        raise ValueError("fx_fragment_limit")
    count = size = valid = crossed = duplicates = anomalies = 0
    semantic = hashlib.sha256()
    seen: set[bytes] = set()
    previous = None
    for part in obj["artifacts"]:
        control.check()
        if type(part["rows"]) is not int or not 1 <= part["rows"] <= 4096:
            raise ValueError("fx_fragment_row_limit")
        name = part["path"]
        if (
            not isinstance(name, str)
            or re.fullmatch(r"revision-[0-9a-f]{32}/part-[0-9]{4}\.parquet", name) is None
        ):
            raise ValueError("fx_artifact_path")
        artifact_root = stage if stage is not None else root
        artifact_name = Path(name).name if stage is not None else name
        sha, length = _single(artifact_root, artifact_name, MAX_FRAGMENT, control)
        size += length
        if sha != part["sha256"] or length != part["bytes"] or size > MAX_IMPORT:
            raise ValueError("fx_artifact_corrupt")
        path = str(artifact_root / artifact_name)
        native.from_parquet(path).create_view("checked", replace=True)
        if {r[0]: r[1] for r in native.execute("DESCRIBE checked").fetchall()} != SCHEMA:
            raise ValueError("fx_artifact_schema")
        if native.execute(
            "SELECT DISTINCT compression FROM parquet_metadata(?)", [path]
        ).fetchall() != [("ZSTD",)]:
            raise ValueError("fx_artifact_codec")
        cursor = native.execute("SELECT * FROM checked ORDER BY source_ordinal")
        part_hash = hashlib.sha256()
        part_count = 0
        while rows := cursor.fetchmany(256):
            control.check()
            for row in rows:
                (
                    ordinal,
                    offset,
                    stamp,
                    ask,
                    bid,
                    ask_bits,
                    bid_bits,
                    sha,
                    pid,
                    row_origin,
                    row_valid,
                    reasons,
                ) = row
                if (
                    count >= Limits().records
                    or ordinal != count
                    or sha != source_hash
                    or row_origin != origin
                    or pid != digest("fxprofile1", profile_payload(profile))
                ):
                    raise ValueError("fx_record_provenance")
                raw = struct.pack(">IIIII", offset, ask, bid, ask_bits, bid_bits)
                expected = []
                expected_stamp = (
                    origin + offset * 1000 if offset * 1000 < profile.width_us else None
                )
                if expected_stamp is None:
                    expected.append("offset_outside_object")
                if not ask or not bid:
                    expected.append("nonpositive_price")
                if bid > ask:
                    expected.append("crossed_quote")
                    crossed += 1
                for side, bits in (("ask", ask_bits), ("bid", bid_bits)):
                    value = Decimal.from_float(struct.unpack(">f", struct.pack(">I", bits))[0])
                    if not value.is_finite() or value < 0:
                        expected.append(side + "_invalid_size")
                if raw in seen:
                    expected.append("duplicate")
                    duplicates += 1
                seen.add(raw)
                if previous is not None and offset <= previous:
                    expected.append("backward_offset" if offset < previous else "equal_timestamp")
                    anomalies += 1
                previous = offset
                record = QuoteRecord(
                    profile,
                    origin,
                    source_hash,
                    ordinal,
                    offset,
                    stamp,
                    ask,
                    bid,
                    ask_bits,
                    bid_bits,
                    tuple(expected),
                )
                if (
                    stamp != expected_stamp
                    or reasons != canonical(expected)
                    or row_valid != record.valid
                ):
                    raise ValueError("fx_record_facts")
                valid += int(record.valid)
                count += 1
                part_count += 1
                _update(semantic, row)
                _update(part_hash, row)
        if part_count != part["rows"] or part_hash.hexdigest() != part["semantic_sha256"]:
            raise ValueError("fx_fragment_semantics")
    quality = obj["quality"]
    if (
        count != obj["rows"]
        or semantic.hexdigest() != obj["semantic_sha256"]
        or quality
        != asdict(
            Quality(
                "complete",
                "present" if count else "empty",
                source_hash,
                count,
                valid,
                count - valid,
                crossed,
                duplicates,
                anomalies,
            )
        )
    ):
        raise ValueError("fx_object_quality_or_semantics")


def _verify_snapshot(
    root: Path, manifest: dict[str, Any], native: duckdb.DuckDBPyConnection, control: Control
) -> None:
    objects = manifest["objects"]
    intervals: dict[str, list[tuple[int, int]]] = {}
    for key, obj in objects.items():
        control.check()
        if key != obj["id"]:
            raise ValueError("fx_object_identity")
        _verify_object(root, obj, native, control)
        instrument = canonical(obj["profile"]["instrument"])
        for start, end in intervals.setdefault(instrument, []):
            if obj["origin_us"] < end and start < obj["end_us"]:
                raise ValueError("fx_object_overlap")
        intervals[instrument].append((obj["origin_us"], obj["end_us"]))


@fx_operation("ingest")
def ingest(
    source: Source,
    root: Path,
    *,
    store: Store | None = None,
    owner_root: Path | None = None,
    control: Control | None = None,
    limits: Limits = Limits(),
    hook: Callable[[str], None] = lambda _: None,
) -> dict[str, Any]:
    control = control or Control()
    root = safe_directory(root).resolve()
    source_root = source.root.resolve(strict=True)
    if root.is_relative_to(source_root) or source_root.is_relative_to(root):
        raise ValueError("separate_source_fx_roots_required")
    shared_path = store.root if store is not None else owner_root
    shared = safe_directory(shared_path).resolve() if shared_path is not None else None
    if shared is not None and (
        shared.is_relative_to(source_root) or source_root.is_relative_to(shared)
    ):
        raise ValueError("separate_source_owner_roots_required")
    with _session(root, store, owner_root, control, create=True) as (root, db):
        sha, _ = _single(source_root, source.file, limits.compressed, control)
        if sha != source.sha256:
            raise ValueError("source_checksum_mismatch")
        previous = _snapshot(root, db, None)
        key = _identity(source.profile, source.origin_us)
        with _native(control) as native:
            _verify_snapshot(root, previous, native, control)
            if key in previous["objects"]:
                if previous["objects"][key]["source_sha256"] != sha:
                    raise ValueError("fx_object_conflict")
                control.check()
                return {"revision_id": previous["revision_id"], "object_id": key, "noop": True}
            for obj in previous["objects"].values():
                if (
                    obj["profile"]["instrument"] == profile_payload(source.profile)["instrument"]
                    and source.origin_us < obj["end_us"]
                    and obj["origin_us"] < source.origin_us + source.profile.width_us
                ):
                    raise ValueError("fx_object_overlap")
            if (
                len(previous["objects"]) >= MAX_OBJECTS
                or db.execute("SELECT count(*) FROM revisions").fetchone()[0] >= MAX_REVISIONS
            ):
                raise ValueError("fx_metadata_history_limit")
            revision = uuid4().hex
            stage = root / ("stage-" + revision)
            published = root / ("revision-" + revision)
            # Retained failures may keep every fragment and manifest; leave one more
            # entry for SQLite's rollback journal even when publication is interrupted.
            _admit(
                root,
                MAX_IMPORT + MAX_MANIFEST + 2 * MAX_METADATA,
                control,
                projected_entries=MAX_FRAGMENTS + 3,
            )
            stage.mkdir()
            decoder = Decoder(source.profile, source.origin_us, limits)
            semantic = hashlib.sha256()
            artifacts: list[dict[str, Any]] = []
            size = count = 0
            native.execute(
                "CREATE TABLE batch(" + ",".join(f"{k} {v}" for k, v in SCHEMA.items()) + ")"
            )
            with closing(
                cast(
                    Generator[tuple[QuoteRecord, ...], None, None],
                    decoder.batches(source_root, source.file),
                )
            ) as stream:
                for batch in stream:
                    control.check()
                    if len(artifacts) >= MAX_FRAGMENTS:
                        raise ValueError("fx_fragment_limit")
                    rows = [_wire(record) for record in batch]
                    native.execute("DELETE FROM batch")
                    native.executemany(
                        "INSERT INTO batch VALUES(" + ",".join("?" for _ in SCHEMA) + ")", rows
                    )
                    name = f"part-{len(artifacts):04d}.parquet"
                    path = stage / name
                    native.execute(
                        "COPY batch TO ? (FORMAT PARQUET, COMPRESSION ZSTD)", [str(path)]
                    )
                    part_hash = hashlib.sha256()
                    for row in rows:
                        _update(part_hash, row)
                        _update(semantic, row)
                    sha, length = _single(stage, name, MAX_FRAGMENT, control)
                    size += length
                    if size > MAX_IMPORT:
                        raise ValueError("fx_import_byte_limit")
                    artifacts.append(
                        {
                            "path": published.name + "/" + name,
                            "rows": len(rows),
                            "sha256": sha,
                            "bytes": length,
                            "semantic_sha256": part_hash.hexdigest(),
                        }
                    )
                    sync_file(path)
                    count += len(rows)
                    hook("batch_staged")
            if decoder.quality.status != "complete" or decoder.quality.source_hash != source.sha256:
                raise ValueError("fx_decoder_incomplete_or_changed")
            obj = {
                "id": key,
                "profile": profile_payload(source.profile),
                "origin_us": source.origin_us,
                "end_us": source.origin_us + source.profile.width_us,
                "source_sha256": source.sha256,
                "rows": count,
                "quality": asdict(decoder.quality),
                "artifacts": artifacts,
                "semantic_sha256": semantic.hexdigest(),
            }
            _verify_object(root, obj, native, control, stage=stage)
            objects = dict(previous["objects"])
            objects[key] = obj
            manifest = {
                "version": "fx-snapshot-v1",
                "writer": WRITER,
                "schema": SCHEMA,
                "revision_id": revision,
                "parent": previous.get("revision_id"),
                "coverage": "unknown",
                "calendar": "unknown",
                "availability": "latest-final-not-point-in-time",
                "objects": objects,
            }
            wire = canonical(manifest)
            if len(wire.encode()) > MAX_MANIFEST:
                raise ValueError("fx_manifest_byte_limit")
            with (stage / "manifest.json").open("x", encoding="utf-8", newline="\n") as out:
                out.write(wire)
                out.flush()
                os.fsync(out.fileno())
            event("fx_stage", stage="validated", rows=count)
            hook("validated")
        control.check()  # native actually closed before rename/publication
        _admit(
            root,
            2 * MAX_METADATA,
            control,
            projected_entries=int(not (root / "fx.sqlite3-journal").exists()),
        )
        os.rename(stage, published)
        sync_directory(published)
        sync_directory(root)
        event("fx_stage", stage="renamed")
        hook("renamed")
        control.check()
        with db:
            db.execute(
                "INSERT INTO revisions VALUES(?,?,?)",
                [revision, wire, hashlib.sha256(wire.encode()).hexdigest()],
            )
            db.execute(
                "INSERT INTO active VALUES(1,?) ON CONFLICT(singleton) DO UPDATE SET revision=excluded.revision",
                [revision],
            )
            event("fx_stage", stage="pre_commit")
            hook("pre_commit")
            if _single(source_root, source.file, limits.compressed, control)[0] != source.sha256:
                raise ValueError("source_changed_before_commit")
            if (
                _single(root, published.name + "/manifest.json", MAX_MANIFEST, control)[0]
                != hashlib.sha256(wire.encode()).hexdigest()
            ):
                raise ValueError("fx_manifest_changed_before_commit")
            for item in objects.values():
                for part in item["artifacts"]:
                    if _single(root, part["path"], MAX_FRAGMENT, control) != (
                        part["sha256"],
                        part["bytes"],
                    ):
                        raise ValueError("fx_artifact_changed_before_commit")
            control.check()
        # Commit is linearization: no cancellation check after successful publication.
        return {"revision_id": revision, "object_id": key, "noop": False}


@fx_operation("verify")
def verify(
    root: Path,
    revision: str | None = None,
    *,
    store: Store | None = None,
    owner_root: Path | None = None,
    control: Control | None = None,
) -> dict[str, Any]:
    control = control or Control()
    with _session(root, store, owner_root, control, create=False) as (root, db):
        manifest = _snapshot(root, db, revision)
        if "revision_id" not in manifest:
            raise ValueError("fx_revision_unavailable")
        with _native(control) as native:
            _verify_snapshot(root, manifest, native, control)
        control.check()
        return manifest


class SafeParser(argparse.ArgumentParser):
    def error(self, message: str) -> Never:
        event("fx_failed", stage="ingest", reason="invalid_parameters")
        raise SystemExit(2)


def _main() -> None:
    parser = SafeParser(description=__doc__)
    parser.add_argument("command", choices=("ingest", "verify"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--owner-root", type=Path, required=True)
    parser.add_argument("--source-root", type=Path)
    parser.add_argument("--file")
    parser.add_argument("--sha256")
    parser.add_argument("--symbol")
    parser.add_argument(
        "--time-profile", choices=(TimeProfile.BI5_HOUR.value, TimeProfile.BI5_DAY.value)
    )
    parser.add_argument("--price-scale", type=int)
    parser.add_argument("--origin-us", type=int)
    parser.add_argument("--revision")
    args = parser.parse_args()
    control = Control()
    with sigint_cancellation(control):
        if args.command == "verify":
            result = verify(args.root, args.revision, owner_root=args.owner_root, control=control)
            print(
                canonical(
                    {
                        "revision_id": result["revision_id"],
                        "integrity": "verified",
                        "coverage": "unknown",
                    }
                )
            )
        else:
            source = Source(
                args.source_root,
                args.file,
                args.sha256,
                BI5Profile(
                    Instrument.forex(args.symbol), TimeProfile(args.time_profile), args.price_scale
                ),
                args.origin_us,
            )
            print(canonical(ingest(source, args.root, owner_root=args.owner_root, control=control)))


def main() -> None:
    setup(debug=os.environ.get("LIQVA_LOG_LEVEL") == "DEBUG")
    try:
        _main()
    except KeyboardInterrupt:
        event("fx_interrupted", stage="ingest", reason="interrupted")
        raise SystemExit(130) from None
    except Exception as exc:
        event("fx_failed", stage="ingest", error=exc, reason="failed")
        raise SystemExit(1) from None


if __name__ == "__main__":
    main()
