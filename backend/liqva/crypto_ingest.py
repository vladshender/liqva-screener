"""Bounded offline aggTrades ingestion into an explicitly separate v2 root.

No HTTP integration, downloads, v1 Store, research pins or garbage collection.
"""

import argparse
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
import csv
from dataclasses import dataclass
from datetime import date, timedelta
import hashlib
import importlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import signal
import sqlite3
import stat
import sys
from threading import Event, Lock, Thread
import time
from types import FrameType
from typing import Any, BinaryIO
from uuid import uuid4
import zipfile

import duckdb

from liqva.domain import integer_value
from liqva.domain.v2 import (
    DAY_US,
    EXECUTION_NUMERIC,
    INT64_MAX,
    EventKind,
    Execution,
    FeedType,
    Instrument,
    MarketType,
    SeriesIdentity,
    SourceProfile,
    TimeProfile,
    TimeRange,
    Timestamp,
)
from liqva.ingest import MAX_EXPANDED, MAX_LINE, MAX_ZIP, contained_open, flag, zip_preflight
from liqva.services.jobs import sync_file
from liqva.storage import Limits, canonical, file_hash

PROFILE = "binance-agg-archive-v1"
WRITER = "crypto-agg-zstd-v1"
SCHEMA = {
    "source_event_id": "DECIMAL(38,0)",
    "trade_time_us": "BIGINT",
    "original_timestamp": "BIGINT",
    "original_precision": "VARCHAR",
    "price": "DECIMAL(38,8)",
    "qty_base": "DECIMAL(38,8)",
    "buyer_is_maker": "BOOLEAN",
    "first_trade_id": "DECIMAL(38,0)",
    "last_trade_id": "DECIMAL(38,0)",
    "source_hash": "VARCHAR",
    "source_ordinal": "BIGINT",
}
FACTS = "source_event_id,trade_time_us,price,qty_base,buyer_is_maker,first_trade_id,last_trade_id"
PAYLOAD = FACTS.split(",")[1:]
HEADERS = {
    MarketType.SPOT: ("a", "p", "q", "f", "l", "T", "m", "M"),
    MarketType.PERP: (
        "agg_trade_id",
        "price",
        "quantity",
        "first_trade_id",
        "last_trade_id",
        "transact_time",
        "is_buyer_maker",
    ),
}
MAX_METADATA = 1024**2
MAX_ROWS = 10_000_000


class Control:
    """Cancellation interrupts native work; owner closes native before releasing OS lock."""

    def __init__(self) -> None:
        self._signal_requested = False
        self.cancelled = Event()
        self.lock = Lock()
        self.native: duckdb.DuckDBPyConnection | None = None

    def request_cancel(self, _signum: int, _frame: FrameType | None) -> None:
        # Python SIGINT context: only a sticky assignment. Event.set() also takes a lock.
        self._signal_requested = True

    def cancel(self) -> None:
        with self.lock:
            self.cancelled.set()
            if self.native is not None:
                self.native.interrupt()

    def is_cancelled(self) -> bool:
        return self._signal_requested or self.cancelled.is_set()

    def check(self) -> None:
        if self.is_cancelled():
            raise ValueError("ingest_cancelled")


@contextmanager
def sigint_cancellation(control: Control) -> Iterator[None]:
    """Dispatch native interruption outside the handler, under the connection lifetime lock."""
    stop = Event()

    def dispatch() -> None:
        while not stop.wait(0.02):
            if control._signal_requested:
                # Repeat until shutdown: an interrupt delivered between queries can be idle.
                control.cancel()

    dispatcher = Thread(target=dispatch, name="crypto-sigint")
    previous = signal.signal(signal.SIGINT, control.request_cancel)
    try:
        dispatcher.start()
        yield
    finally:
        try:
            stop.set()
            if dispatcher.ident is not None:
                dispatcher.join()
        finally:
            signal.signal(signal.SIGINT, previous)


def day_us(day: date) -> int:
    return (day - date(1970, 1, 1)).days * DAY_US


@dataclass(frozen=True)
class ArchiveSource:
    root: Path
    file: str
    sha256: str
    symbol: str
    market: MarketType
    period: str  # YYYY-MM-DD daily or YYYY-MM monthly, never inferred from CSV timestamps
    variant: str  # header / no-header
    profile: str = PROFILE

    def __post_init__(self) -> None:
        self.series  # validate identity before any output root is touched
        self.bounds
        if self.profile != PROFILE or self.variant not in ("header", "no-header"):
            raise ValueError("unsupported_source_profile_or_variant")
        if re.fullmatch(r"[0-9a-f]{64}", self.sha256) is None:
            raise ValueError("invalid_source_checksum")

    @property
    def series(self) -> SeriesIdentity:
        return SeriesIdentity(
            Instrument.crypto(self.symbol, self.market),
            EventKind.AGG_TRADE,
            FeedType.AGG,
            SourceProfile.ARCHIVE,
            TimeProfile.SPOT_ARCHIVE
            if self.market == MarketType.SPOT
            else TimeProfile.PERP_ARCHIVE,
            EXECUTION_NUMERIC,
            "unqualified-spec-v1",
            source_profile_version=PROFILE,
        )

    @property
    def bounds(self) -> TimeRange:
        if re.fullmatch(r"\d{4}-\d{2}(-\d{2})?", self.period) is None:
            raise ValueError("invalid_source_period")
        start = date.fromisoformat(self.period if len(self.period) == 10 else self.period + "-01")
        end = start + timedelta(days=1)
        if len(self.period) == 7:
            end = date(start.year + (start.month == 12), start.month % 12 + 1, 1)
        return TimeRange(day_us(start), day_us(end))

    def payload(self) -> dict[str, Any]:
        return {
            "sha256": self.sha256,
            "profile": self.profile,
            "variant": self.variant,
            "period": self.period,
            "range_start_us": str(self.bounds.start_us),
            "range_end_us": str(self.bounds.end_us),
            "series_id": self.series.id,
            "qualification": "synthetic-tested-real-source-pending",
        }


def hash_source(handle: BinaryIO, control: Control, maximum: int = 20 * 1024**3) -> str:
    handle.seek(0)
    hasher = hashlib.sha256()
    total = 0
    while chunk := handle.read(1024**2):
        control.check()
        total += len(chunk)
        if total > maximum:
            raise ValueError("hash_byte_limit")
        hasher.update(chunk)
    control.check()
    handle.seek(0)
    return hasher.hexdigest()


def member_info(handle: BinaryIO) -> zipfile.ZipInfo:
    zip_preflight(handle)
    with zipfile.ZipFile(handle) as archive:
        member = archive.infolist()[0]
        name = member.filename
        if (
            PurePosixPath(name).name != name
            or name.startswith(("/", "\\"))
            or any(c in name for c in ("\\", ":"))
            or not name.endswith(".csv")
            or member.is_dir()
            or member.flag_bits & 1
            or stat.S_IFMT(member.external_attr >> 16) not in (0, stat.S_IFREG)
        ):
            raise ValueError("unsafe_zip_member")
        if member.file_size > MAX_EXPANDED or member.file_size > max(1, member.compress_size) * 200:
            raise ValueError("zip_expansion_limit")
        return member


def events(handle: BinaryIO, source: ArchiveSource, control: Control) -> Iterator[Execution]:
    member = member_info(handle)
    bounds, series = source.bounds, source.series
    # An object cannot span the explicit Spot unit transition: periods are at most one month.
    source_day = date.fromisoformat(source.period[:7] + "-01")
    with zipfile.ZipFile(handle) as archive, archive.open(member) as stream:
        total = 0
        ordinal = 0
        while line := stream.readline(MAX_LINE + 1):
            control.check()
            total += len(line)
            ordinal += 1
            if len(line) > MAX_LINE or total > MAX_EXPANDED:
                raise ValueError("decompressed_byte_limit")
            row = next(csv.reader([line.decode("utf-8").rstrip("\r\n")], strict=True))
            if ordinal == 1 and source.variant == "header":
                if tuple(row) != HEADERS[source.market]:
                    raise ValueError("source_header_mismatch")
                continue
            if len(row) != len(HEADERS[source.market]):
                raise ValueError("unsupported_schema")
            event_id, price, qty, first, last, timestamp, maker = row[:7]
            raw = integer_value(timestamp, maximum=INT64_MAX)
            unit = (
                1 if source.market == MarketType.SPOT and source_day >= date(2025, 1, 1) else 1000
            )
            time_us = raw * unit
            if not bounds.contains(time_us):
                raise ValueError("timestamp_outside_source_range")
            event_day = date(1970, 1, 1) + timedelta(days=time_us // DAY_US)
            spot = source.market == MarketType.SPOT
            if spot:
                flag(row[7], spot_archive=True)
            yield Execution(
                series,
                Timestamp(timestamp, series.time_profile, event_day),
                integer_value(event_id, maximum=10**38 - 1),
                series.numeric_profile.value(price),
                series.numeric_profile.value(qty, quantity=True),
                flag(maker, spot_archive=spot),
                source.sha256,
                ordinal,
                integer_value(first, maximum=10**38 - 1),
                integer_value(last, maximum=10**38 - 1),
            )
        if total != member.file_size:
            raise ValueError("expanded_size_mismatch")
    control.check()  # ZIP CRC checked at EOF, including before no-op publication


def safe_directory(path: Path) -> Path:
    """Reject links/reparse points, including existing parents, before mkdir/open."""
    path = Path(os.path.abspath(path))
    for candidate in (path, *path.parents):
        if candidate.exists() or candidate.is_symlink():
            info = candidate.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
                raise ValueError("output_link")
    return path


@contextmanager
def writer_root(root: Path) -> Iterator[Path]:
    root = safe_directory(root)
    root.mkdir(parents=True, exist_ok=True)
    marker = root / "crypto-v2.json"
    # Refuse all unowned/nonempty roots (particularly v1), before opening their database.
    if not marker.exists():
        if any(root.iterdir()):
            raise ValueError("explicit_new_v2_root_required")
        with marker.open("x", encoding="utf-8") as handle:
            handle.write(canonical({"format": "crypto-ingest-root-v2"}))
            handle.flush()
            os.fsync(handle.fileno())
    with contained_open(root, "crypto-v2.json") as handle:
        if handle.read(1024) != canonical({"format": "crypto-ingest-root-v2"}).encode():
            raise ValueError("invalid_v2_root_marker")
    lock_path = root / "writer.lock"
    if not lock_path.exists():
        lock_path.open("xb").close()
    with contained_open(root, "writer.lock") as lock:
        try:
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl = importlib.import_module("fcntl")
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError("writer_busy") from None
        yield root


def connect(root: Path) -> sqlite3.Connection:
    path = root / "crypto-v2.sqlite3"
    for suffix in ("", "-wal", "-shm", "-journal"):
        candidate = Path(str(path) + suffix)
        if candidate.exists():
            with contained_open(root, candidate.name):
                pass
    db = sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("PRAGMA synchronous=FULL")
    if db.execute("PRAGMA user_version").fetchone()[0] not in (0, 2):
        db.close()
        raise ValueError("unsupported_v2_metadata_version")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS series(id TEXT PRIMARY KEY, active_id TEXT);
        CREATE TABLE IF NOT EXISTS revisions(
            id TEXT PRIMARY KEY, series_id TEXT NOT NULL, manifest TEXT NOT NULL, sha256 TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS jobs(
            id TEXT PRIMARY KEY, series_id TEXT NOT NULL, source_key TEXT NOT NULL,
            state TEXT NOT NULL, revision_id TEXT, error TEXT);
        PRAGMA user_version=2;
    """)
    with db:
        db.execute("UPDATE jobs SET state='interrupted' WHERE state='running'")
    return db


def snapshot(db: sqlite3.Connection, series_id: str, revision: str | None = None) -> dict[str, Any]:
    if revision is None:
        row = db.execute("SELECT active_id FROM series WHERE id=?", [series_id]).fetchone()
        revision = row[0] if row else None
    if revision is None:
        return {"partitions": {}, "sources": {}}
    size = db.execute(
        "SELECT length(CAST(manifest AS BLOB)) FROM revisions WHERE id=? AND series_id=?",
        [revision, series_id],
    ).fetchone()
    if size is None or size[0] > MAX_METADATA:
        raise ValueError("revision_unavailable_or_corrupt")
    row = db.execute(
        "SELECT manifest,sha256 FROM revisions WHERE id=? AND series_id=?", [revision, series_id]
    ).fetchone()
    if row is None or hashlib.sha256(row[0].encode()).hexdigest() != row[1]:
        raise ValueError("revision_unavailable_or_corrupt")
    return dict(json.loads(row[0]))


def tree_bytes(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def metadata_bytes(root: Path) -> int:
    """Live size of the regular files directly in the root: both SQLite ledgers (ingest and
    historical sync) with their WAL/SHM/journal, locks and markers. They can grow outside
    any stage while a writer runs, e.g. a sync progress write (LQA-R2-01)."""
    total = 0
    with os.scandir(root) as entries:
        for entry in entries:
            try:
                # Same file test as tree_bytes (Path.is_file/stat follow links), so a
                # top-level link is counted live here and never in the cached base.
                if entry.is_file():
                    total += entry.stat().st_size
            except FileNotFoundError:
                pass  # Removed (e.g. a checkpointed -wal) between listing and stat.
    return total


def subtree_bytes(root: Path) -> int:
    """tree_bytes without the root's own top-level files, in one pass: nothing is
    subtracted, so a file that grows during the walk cannot be undercounted."""
    return sum(p.stat().st_size for p in root.rglob("*") if p.parent != root and p.is_file())


def admit(root: Path, projected: int, limits: Limits, *, used: int | None = None) -> None:
    """`used` lets a writer count the whole root once and then only its own stage."""
    used = tree_bytes(root) if used is None else used
    if projected > limits.spill_bytes or used + projected > limits.cap_bytes * 95 // 100:
        raise ValueError("disk_capacity")
    if shutil.disk_usage(root).free - projected < limits.free_floor:
        raise ValueError("disk_free_floor")


def sync_directory(path: Path) -> None:
    # Windows file flushes + atomic same-volume rename; power-loss qualification is separate.
    if sys.platform != "win32":
        descriptor = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(descriptor)
        finally:
            os.close(descriptor)


def semantic_hash(db: duckdb.DuckDBPyConnection, query: str, control: Control) -> tuple[int, str]:
    hasher, count = hashlib.sha256(), 0
    cursor = db.execute(f"SELECT {FACTS} FROM ({query}) ORDER BY trade_time_us,source_event_id")
    while rows := cursor.fetchmany(4096):
        control.check()
        for row in rows:
            wire = [format(v, "f") if hasattr(v, "as_tuple") else v for v in row]
            hasher.update((canonical(wire) + "\n").encode())
            count += 1
    return count, hasher.hexdigest()


def _id_bounds(db: duckdb.DuckDBPyConnection, query: str, params: list[str]) -> tuple[Any, Any]:
    row = db.execute(query, params).fetchone()
    if row is None or row[0] is None or row[1] is None:
        raise ValueError("event_range_unavailable")
    return row[0], row[1]


def incoming_scope(db: duckdb.DuckDBPyConnection) -> tuple[set[str], int, int]:
    days = {
        (date(1970, 1, 1) + timedelta(days=n)).isoformat()
        for (n,) in db.execute(
            f"SELECT DISTINCT trade_time_us // {DAY_US} FROM incoming"
        ).fetchall()
    }
    low, high = _id_bounds(
        db, "SELECT min(source_event_id), max(source_event_id) FROM incoming", []
    )
    return days, int(low), int(high)


def footer_range(
    db: duckdb.DuckDBPyConnection, root: Path, part: dict[str, Any]
) -> tuple[int, int] | None:
    """Exact `source_event_id` bounds from the immutable Parquet footer, or None when any
    row group lacks statistics. The manifest format and API stay unchanged; the bytes are
    covered by the partition sha256 that verify/scrub check."""
    with contained_open(root, part["path"]):
        pass  # Containment/link/regular-file checks before DuckDB opens the path.
    row = db.execute(
        # Count the cast results, not the raw stats: one unusable bound in any row group
        # makes the whole partition a candidate (LQA-R2-02).
        "SELECT count(*), count(TRY_CAST(stats_min_value AS DECIMAL(38,0))), "
        "count(TRY_CAST(stats_max_value AS DECIMAL(38,0))), "
        "min(TRY_CAST(stats_min_value AS DECIMAL(38,0))), "
        "max(TRY_CAST(stats_max_value AS DECIMAL(38,0))) "
        "FROM parquet_metadata(?) WHERE path_in_schema='source_event_id'",
        [str(root / part["path"])],
    ).fetchone()
    if row is None or not row[0] or row[0] != row[1] or row[0] != row[2] or None in row[3:]:
        return None
    return int(row[3]), int(row[4])


def may_conflict(
    day: str, bounds: tuple[int, int] | None, days: set[str], low: int, high: int
) -> bool:
    """A prior partition joins the global event-ID conflict/dedup scan only if it shares a
    day with the archive or its exact ID bounds overlap the archive's: an ID outside a
    partition's [min, max] cannot collide there. Unknown bounds always join."""
    if day in days or bounds is None:
        return True
    return bounds[0] <= high and low <= bounds[1]


def ingest(
    source: ArchiveSource,
    output_root: Path,
    *,
    limits: Limits = Limits(),
    control: Control | None = None,
    hook: Callable[[str], None] = lambda _: None,
) -> dict[str, Any]:
    """One synchronous owner. Failure leaves only unreferenced immutable/staging files."""
    control = control or Control()
    if not 1 <= limits.batch_rows <= 100_000:
        raise ValueError("invalid_batch_rows")
    # Resolve source and checksum before creating the output root. Never open a user Store.
    output_root = safe_directory(output_root)
    source_root = source.root.resolve(strict=True)
    if output_root.is_relative_to(source_root) or source_root.is_relative_to(output_root):
        raise ValueError("source_output_roots_must_be_separate")
    with contained_open(source.root, source.file) as handle:
        member = member_info(handle)
        if hash_source(handle, control, MAX_ZIP) != source.sha256:
            raise ValueError("source_checksum_mismatch")
        with writer_root(output_root) as root, closing(connect(root)) as metadata:
            control.check()
            # Allow merge/sort/output/native scratch; reject rather than raise existing caps.
            previous = snapshot(metadata, source.series.id)
            # Prior facts join the conflict/dedup sort only for candidate partitions, which
            # are admitted once the incoming days and event-ID range are known.
            # Count the root once without its top-level files; every later check adds their
            # live size (both ledgers' WAL frames) and this writer's stage (LQA-R2-01).
            base_used = subtree_bytes(root)

            def used_now(stage: Path | None = None) -> int:
                staged = tree_bytes(stage) if stage is not None else 0
                return base_used + metadata_bytes(root) + staged

            admit(root, max(1024**2, member.file_size * 12), limits, used=used_now())
            source_key = hashlib.sha256(canonical(source.payload()).encode()).hexdigest()
            job, revision = str(uuid4()), str(uuid4())
            with metadata:
                metadata.execute(
                    "INSERT INTO jobs VALUES(?,?,?,'running',NULL,NULL)",
                    [job, source.series.id, source_key],
                )
            stage = root / ("stage-" + job)
            published = root / ("revision-" + revision)
            native: duckdb.DuckDBPyConnection | None = None
            try:
                stage.mkdir()
                native = duckdb.connect(
                    str(stage / "work.duckdb"),
                    config={
                        "memory_limit": limits.memory,
                        "threads": 1,
                        "max_temp_directory_size": str(limits.spill_bytes) + "B",
                        "temp_directory": str(stage / "spill"),
                    },
                )
                with control.lock:
                    control.native = native
                count = 0
                csv_path = stage / "incoming.csv"
                with csv_path.open("x", encoding="ascii", newline="") as spool:
                    writer = csv.writer(spool)
                    writer.writerow(SCHEMA)
                    for event in events(handle, source, control):
                        count += 1
                        if count > MAX_ROWS:
                            raise ValueError("source_row_limit")
                        writer.writerow(
                            [
                                str(event.event_id),
                                event.timestamp.time_us,
                                int(event.timestamp.original),
                                event.timestamp.unit,
                                str(event.price),
                                str(event.qty),
                                event.buyer_is_maker,
                                str(event.first_trade_id),
                                str(event.last_trade_id),
                                event.source_hash,
                                event.source_ordinal,
                            ]
                        )
                        if count % limits.batch_rows == 0:
                            spool.flush()
                            hook("batch")
                            control.check()
                            admit(root, 0, limits, used=used_now(stage))
                if hash_source(handle, control, MAX_ZIP) != source.sha256:
                    raise ValueError("source_changed")
                if not count:
                    raise ValueError("empty_source_coverage_unknown")
                hook("parsed")
                control.check()
                native.execute(
                    "CREATE TABLE incoming AS SELECT * FROM read_csv(?, columns=?, "
                    "header=true, auto_detect=false)",
                    [str(csv_path), SCHEMA],
                )
                incoming_days, low, high = incoming_scope(native)
                candidates = {
                    day: part
                    for day, part in previous["partitions"].items()
                    if day in incoming_days
                    or may_conflict(day, footer_range(native, root, part), incoming_days, low, high)
                }
                admit(
                    root,
                    sum(int(part["rows"]) * 1024 for part in candidates.values()),
                    limits,
                    used=used_now(stage),
                )
                old_files = []
                for part in candidates.values():
                    with contained_open(root, part["path"]) as old:
                        if hash_source(old, control) != part["sha256"]:
                            raise ValueError("prior_artifact_corrupt")
                    old_files.append(str(root / part["path"]))
                if old_files:
                    native.from_parquet(old_files).create_view("old")
                else:
                    native.execute("CREATE VIEW old AS SELECT * FROM incoming WHERE false")
                # Global within-series event IDs: a changed day/time is a conflict too.
                native.execute(
                    "CREATE VIEW candidates AS SELECT *,0 AS priority FROM old "
                    "UNION ALL SELECT *,1 AS priority FROM incoming"
                )
                conflict = " OR ".join(f"min({c}) IS DISTINCT FROM max({c})" for c in PAYLOAD)
                if native.execute(
                    "SELECT source_event_id FROM candidates GROUP BY source_event_id "
                    f"HAVING {conflict} LIMIT 1"
                ).fetchone():
                    raise ValueError("event_fact_conflict")
                native.execute(
                    "CREATE VIEW merged AS SELECT * EXCLUDE(priority,n) FROM ("
                    "SELECT *,row_number() OVER (PARTITION BY source_event_id "
                    "ORDER BY priority,source_hash,source_ordinal) n FROM candidates) "
                    "WHERE n=1"
                )
                partitions = dict(previous["partitions"])
                days = native.execute(
                    f"SELECT DISTINCT trade_time_us // {DAY_US} FROM incoming ORDER BY 1"
                ).fetchall()
                for (day_number,) in days:
                    control.check()
                    day = (date(1970, 1, 1) + timedelta(days=day_number)).isoformat()
                    query = f"SELECT * FROM merged WHERE trade_time_us // {DAY_US} = {day_number}"
                    rows, semantic = semantic_hash(native, query, control)
                    if day in partitions and partitions[day]["semantic_sha256"] == semantic:
                        continue
                    path = stage / (day + ".parquet")
                    native.execute(
                        f"COPY ({query} ORDER BY trade_time_us,source_event_id) "
                        "TO $path (FORMAT PARQUET, COMPRESSION ZSTD, "
                        "COMPRESSION_LEVEL 3, ROW_GROUP_SIZE 122880)",
                        {"path": str(path)},
                    )
                    description = native.execute(
                        "DESCRIBE SELECT * FROM read_parquet(?)", [str(path)]
                    ).fetchall()
                    if {r[0]: r[1] for r in description} != SCHEMA:
                        raise ValueError("physical_schema_mismatch")
                    codecs = native.execute(
                        "SELECT DISTINCT compression FROM parquet_metadata(?)", [str(path)]
                    ).fetchall()
                    if codecs != [("ZSTD",)]:
                        raise ValueError("physical_codec_mismatch")
                    actual = semantic_hash(
                        native,
                        "SELECT * FROM read_parquet(" + "'" + str(path).replace("'", "''") + "')",
                        control,
                    )
                    if actual != (rows, semantic):
                        raise ValueError("artifact_readback_mismatch")
                    sync_file(path)
                    partitions[day] = {
                        "path": published.name + "/" + path.name,
                        "sha256": file_hash(path),
                        "semantic_sha256": semantic,
                        "rows": str(rows),
                        "coverage": "unknown",
                        "reasons": ["observations-do-not-prove-completeness"],
                    }
                    hook("day_staged")
                    admit(root, 0, limits, used=used_now(stage))
                sources = dict(previous["sources"])
                sources[source_key] = source.payload()
                manifest = {
                    "version": "crypto-snapshot-v2",
                    "revision_id": revision,
                    "series_id": source.series.id,
                    "identity": source.series.payload(),
                    "writer": {
                        "id": WRITER,
                        "schema": SCHEMA,
                        "compression": "ZSTD",
                        "level": "3",
                        "row_group_size": "122880",
                        "ordering": ["trade_time_us", "source_event_id"],
                    },
                    "partitions": partitions,
                    "sources": sources,
                    "coverage": "unknown",
                    "unobserved_days": "unknown-not-zero",
                    "availability": "latest-final-not-point-in-time",
                    "observed_at_us": str(time.time_ns() // 1000),
                }
                wire = canonical(manifest)
                if len(wire.encode()) > MAX_METADATA:
                    raise ValueError("manifest_byte_limit")
                control.check()
                if source_key in previous["sources"]:
                    with metadata:
                        metadata.execute(
                            "UPDATE jobs SET state='succeeded',revision_id=? WHERE id=?",
                            [previous["revision_id"], job],
                        )
                    return {
                        "job_id": job,
                        "series_id": source.series.id,
                        "revision_id": previous["revision_id"],
                        "noop": True,
                    }
                with (stage / "manifest.json").open("x", encoding="utf-8", newline="\n") as out:
                    out.write(wire)
                    out.flush()
                    os.fsync(out.fileno())
                # Native data/scratch must close before rename and before releasing heavy ownership.
                with control.lock:
                    control.native = None
                    native.close()
                    native = None
                hook("validated")
                control.check()
                # Keep only immutable outputs. Scratch is never published as dataset data.
                (stage / "work.duckdb").unlink()
                csv_path.unlink()
                spill = stage / "spill"
                if spill.exists():
                    shutil.rmtree(spill)
                os.rename(stage, published)
                sync_directory(published)
                sync_directory(root)
                hook("renamed")
                control.check()
                with metadata:
                    metadata.execute(
                        "INSERT INTO revisions VALUES(?,?,?,?)",
                        [
                            revision,
                            source.series.id,
                            wire,
                            hashlib.sha256(wire.encode()).hexdigest(),
                        ],
                    )
                    metadata.execute(
                        "INSERT INTO series VALUES(?,?) ON CONFLICT(id) DO UPDATE "
                        "SET active_id=excluded.active_id",
                        [source.series.id, revision],
                    )
                    metadata.execute(
                        "UPDATE jobs SET state='succeeded',revision_id=? WHERE id=?",
                        [revision, job],
                    )
                    hook("transaction")
                    control.check()
                return {
                    "job_id": job,
                    "series_id": source.series.id,
                    "revision_id": revision,
                    "noop": False,
                }
            except BaseException as exc:
                state = "cancelled" if control.is_cancelled() else "failed"
                reason = str(exc) if isinstance(exc, ValueError) else ""
                if re.fullmatch(r"[a-z_]{1,80}", reason) is None:
                    reason = type(exc).__name__
                with metadata:
                    metadata.execute(
                        "UPDATE jobs SET state=?,error=? WHERE id=?",
                        [state, reason, job],
                    )
                raise
            finally:
                with control.lock:
                    control.native = None
                    if native is not None:
                        native.close()
                # stage path is our fresh UUID directory, never a user-selected cleanup target.
                if stage.exists():
                    shutil.rmtree(stage)


def verify_artifact(
    root: Path, part: dict[str, Any], native: duckdb.DuckDBPyConnection, control: Control
) -> None:
    """Verify one declared immutable artifact, without scanning unrelated days."""
    control.check()
    with contained_open(root, part["path"]) as handle:
        if os.fstat(handle.fileno()).st_nlink != 1:
            raise ValueError("pinned_artifact_link")
        if hash_source(handle, control) != part["sha256"]:
            raise ValueError("artifact_corrupt")
    path = str(root / part["path"])
    native.from_parquet(path).create_view("verified", replace=True)
    if {r[0]: r[1] for r in native.execute("DESCRIBE verified").fetchall()} != SCHEMA:
        raise ValueError("physical_schema_mismatch")
    if native.execute(
        "SELECT DISTINCT compression FROM parquet_metadata(?)", [path]
    ).fetchall() != [("ZSTD",)]:
        raise ValueError("physical_codec_mismatch")
    if semantic_hash(native, "SELECT * FROM verified", control) != (
        int(part["rows"]),
        part["semantic_sha256"],
    ):
        raise ValueError("artifact_readback_mismatch")


def verify(
    root: Path, series_id: str, revision: str | None = None, *, control: Control | None = None
) -> dict[str, Any]:
    """Verify one pinned v2 snapshot, without initializing/migrating/activating a root."""
    root = safe_directory(root)
    with contained_open(root, "crypto-v2.json") as handle:
        if handle.read(1024) != canonical({"format": "crypto-ingest-root-v2"}).encode():
            raise ValueError("invalid_v2_root_marker")
    with contained_open(root, "crypto-v2.sqlite3"):
        pass
    with closing(
        sqlite3.connect((root / "crypto-v2.sqlite3").as_uri() + "?mode=ro", uri=True)
    ) as db:
        manifest = snapshot(db, series_id, revision)
    if "revision_id" not in manifest:
        raise ValueError("revision_unavailable_or_corrupt")
    control = control or Control()
    control.check()
    native = duckdb.connect(
        config={"memory_limit": "128MiB", "threads": 1, "max_temp_directory_size": "0B"}
    )
    try:
        with control.lock:
            control.native = native
        for part in manifest["partitions"].values():
            verify_artifact(root, part, native, control)
    finally:
        with control.lock:
            control.native = None
            native.close()
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("ingest")
    run.add_argument("--source-root", type=Path, required=True)
    run.add_argument("--file", required=True)
    run.add_argument("--sha256", required=True)
    run.add_argument("--symbol", choices=("BTCUSDT", "ETHUSDT", "SOLUSDT"), required=True)
    run.add_argument("--market", choices=("spot", "usd_m_perpetual"), required=True)
    run.add_argument("--period", required=True)
    run.add_argument("--variant", choices=("header", "no-header"), required=True)
    run.add_argument("--output-root", type=Path, required=True)
    check = commands.add_parser("verify")
    check.add_argument("--root", type=Path, required=True)
    check.add_argument("--series-id", required=True)
    check.add_argument("--revision")
    args = parser.parse_args()
    if args.command == "verify":
        manifest = verify(args.root, args.series_id, args.revision)
        print(
            canonical(
                {
                    "verified_revision": manifest["revision_id"],
                    "partitions": str(len(manifest["partitions"])),
                }
            )
        )
        return
    control = Control()
    source = ArchiveSource(
        args.source_root,
        args.file,
        args.sha256,
        args.symbol,
        MarketType(args.market),
        args.period,
        args.variant,
    )
    with sigint_cancellation(control):
        result = ingest(source, args.output_root, control=control)
    print(canonical(result))


if __name__ == "__main__":
    main()
