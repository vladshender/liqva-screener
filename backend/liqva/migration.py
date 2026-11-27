"""Offline, bounded v1 reader and v2 mapping dry-run. Never activates a dataset."""

import argparse
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
import hashlib
import importlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import sqlite3
import sys
from typing import Any
from uuid import UUID

import duckdb

from liqva.domain import Feed, Identity, Market, PERP_EXCLUSION, Profile, Trade
from liqva.domain.v2 import (
    EXECUTION_NUMERIC,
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
from liqva.storage import canonical, file_hash, series_key

MAX_BYTES = 64 * 1024**2
MAX_ROWS = 10_000


def legacy_identity(identity: Identity) -> SeriesIdentity:
    """v1 was implicitly Binance BTC only. Its IDs and versions are never rewritten."""
    if identity.metadata_version != "fixture-v1" or identity.normalizer_version != "v1":
        raise ValueError("unsupported_legacy_version")
    spot = identity.market == Market.SPOT
    archive = identity.profile == Profile.ARCHIVE
    return SeriesIdentity(
        Instrument.crypto("BTCUSDT", MarketType(identity.market.value)),
        EventKind.TRADE if identity.feed == Feed.RAW else EventKind.AGG_TRADE,
        FeedType(identity.feed.value),
        SourceProfile(identity.profile.value),
        (TimeProfile.SPOT_ARCHIVE if spot else TimeProfile.PERP_ARCHIVE)
        if archive
        else (TimeProfile.EPOCH_US if spot else TimeProfile.EPOCH_MS),
        EXECUTION_NUMERIC,
        identity.metadata_version,
        source_profile_version="legacy-v1",
        normalizer_version=identity.normalizer_version,
    )


def legacy_exclusions(identity: SeriesIdentity) -> tuple[TimeRange, ...]:
    # This is a v1 compatibility mask, not qualification of any new raw/agg profile.
    qualified = {legacy_identity(Identity(Market.PERP, f, p)) for f in Feed for p in Profile}
    return (TimeRange(*PERP_EXCLUSION),) if identity in qualified else ()


def identifier(value: str) -> None:
    if not isinstance(value, str) or str(UUID(value)) != value:
        raise ValueError("invalid_legacy_id")


def artifact(root: Path, relative: str) -> Path:
    if (
        not isinstance(relative, str)
        or not relative
        or "\\" in relative
        or ":" in relative
        or PurePosixPath(relative).is_absolute()
        or any(p in (".", "..") for p in relative.split("/"))
    ):
        raise ValueError("unsafe_legacy_artifact")
    path = (root / relative).resolve()
    if not path.is_relative_to(root) or not path.is_file():
        raise ValueError("legacy_artifact_unavailable")
    return path


@dataclass
class LegacySnapshot:
    root: Path
    manifest: dict[str, Any]
    identity: Identity
    active_id: str | None
    artifacts: dict[str, str]
    _active: bool = field(default=True, init=False, repr=False)

    def verify(self) -> None:
        if not self._active:
            raise ValueError("legacy_reader_closed")
        for relative, expected in self.artifacts.items():
            path = artifact(self.root, relative)
            if path.stat().st_size > MAX_BYTES or file_hash(path) != expected:
                raise ValueError("legacy_artifact_corrupt")

    def trades(self, max_rows: int = MAX_ROWS) -> list[tuple[Trade, str, int, date]]:
        if not self._active:
            raise ValueError("legacy_reader_closed")
        if type(max_rows) is not int or not 1 <= max_rows <= MAX_ROWS:
            raise ValueError("invalid_row_limit")
        count = 0
        result = []
        with duckdb.connect(
            config={"memory_limit": "128MiB", "threads": 1, "max_temp_directory_size": "0B"}
        ) as db:
            for day, part in sorted(self.manifest["partitions"].items()):
                rows = 0
                for item in part["files"]:
                    if item["kind"] != "trades":
                        continue
                    path = str(artifact(self.root, item["path"]))
                    number = db.execute("SELECT count(*) FROM read_parquet(?)", [path]).fetchone()
                    assert number is not None
                    if count + number[0] > max_rows:
                        raise ValueError("dry_run_row_limit")
                    cursor = db.execute(
                        "SELECT source_event_id,trade_time_us,original_timestamp,original_precision,"
                        "price,qty_base,buyer_is_maker,first_trade_id,last_trade_id,record_ordinal "
                        "FROM read_parquet(?) ORDER BY trade_time_us,source_event_id,record_ordinal,"
                        "price,qty_base,buyer_is_maker,first_trade_id,last_trade_id LIMIT ?",
                        [path, max_rows + 1],
                    )
                    expected = [
                        "DECIMAL(38,0)",
                        "BIGINT",
                        "BIGINT",
                        "VARCHAR",
                        "DECIMAL(38,8)",
                        "DECIMAL(38,8)",
                        "BOOLEAN",
                        "DECIMAL(38,0)",
                        "DECIMAL(38,0)",
                        "BIGINT",
                    ]
                    if [str(column[1]) for column in cursor.description] != expected:
                        raise ValueError("unsupported_legacy_trade_schema")
                    while batch := cursor.fetchmany(256):
                        for row in batch:
                            count += 1
                            rows += 1
                            if count > max_rows:
                                raise ValueError("dry_run_row_limit")
                            trade = Trade(
                                self.identity,
                                int(row[0]),
                                row[1],
                                row[2],
                                row[3],
                                row[4],
                                row[5],
                                row[6],
                                int(row[7]) if row[7] is not None else None,
                                int(row[8]) if row[8] is not None else None,
                            )
                            result.append(
                                (trade, part["source_sha256"], row[9], date.fromisoformat(day))
                            )
                if rows != int(part["rows"]):
                    raise ValueError("legacy_row_count_mismatch")
        return result


@contextmanager
def legacy_snapshot(
    root: Path, series_id: str, revision_id: str | None = None
) -> Iterator[LegacySnapshot]:
    """Own the same OS writer lock as Store; refuse active/uncheckpointed roots."""
    root = root.resolve()
    identifier(series_id)
    if revision_id is not None:
        identifier(revision_id)
    with artifact(root, "writer.lock").open("rb") as lock:
        try:
            if sys.platform == "win32":
                import msvcrt

                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                fcntl = importlib.import_module("fcntl")
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            raise ValueError("legacy_writer_busy") from None
        # Closing the handle releases the OS lock only after all reads/native handles close.
        database = artifact(root, "control.sqlite3")
        if any((root / ("control.sqlite3" + s)).exists() for s in ("-wal", "-shm", "-journal")):
            raise ValueError("legacy_root_not_quiescent")
        if not database.is_file() or database.stat().st_size > MAX_BYTES:
            raise ValueError("legacy_database_unavailable_or_large")
        with closing(sqlite3.connect(database.as_uri() + "?mode=ro&immutable=1", uri=True)) as db:
            if db.execute("PRAGMA user_version").fetchone()[0] != 1:
                raise ValueError("unsupported_legacy_schema")
            row = db.execute(
                "SELECT identity_json,active_id FROM series WHERE id=?", (series_id,)
            ).fetchone()
            if row is None:
                raise ValueError("legacy_series_missing")
            raw = json.loads(row[0])
            if not isinstance(raw, dict) or set(raw) != {
                "market",
                "feed",
                "profile",
                "metadata_version",
                "normalizer_version",
            }:
                raise ValueError("unsupported_legacy_identity")
            identity = Identity(
                Market(raw["market"]),
                Feed(raw["feed"]),
                Profile(raw["profile"]),
                raw["metadata_version"],
                raw["normalizer_version"],
            )
            legacy_identity(identity)
            if series_key(identity) != series_id:
                raise ValueError("legacy_identity_mismatch")
            selected = revision_id if revision_id is not None else row[1]
            item = db.execute(
                "SELECT length(CAST(manifest_json AS BLOB)),available FROM dataset_revisions "
                "WHERE series_id=? AND id=?",
                (series_id, selected),
            ).fetchone()
            if item is None or not item[1] or item[0] > 1024**2:
                raise ValueError("legacy_revision_unavailable_or_large")
            record = db.execute(
                "SELECT manifest_json,manifest_hash FROM dataset_revisions WHERE id=?", (selected,)
            ).fetchone()
            assert record is not None
            if hashlib.sha256(record[0].encode()).hexdigest() != record[1]:
                raise ValueError("legacy_manifest_corrupt")
            manifest = json.loads(record[0])
            if (
                manifest["version"] != "snapshot-v1"
                or manifest["series_id"] != series_id
                or manifest["revision_id"] != selected
                or manifest["identity"] != raw
            ):
                raise ValueError("legacy_manifest_identity_mismatch")
        parts = manifest["partitions"]
        if not isinstance(parts, dict) or not 1 <= len(parts) <= 31:
            raise ValueError("dry_run_partition_limit")
        files: dict[str, str] = {}
        for day, part in parts.items():
            date.fromisoformat(day)
            if part["schema_id"] != f"{identity.market.value}-{identity.feed.value}-v1":
                raise ValueError("unsupported_legacy_partition_schema")
            if not isinstance(part["files"], list) or not 1 <= len(part["files"]) <= 4:
                raise ValueError("dry_run_file_limit")
            if not any(f["kind"] == "trades" for f in part["files"]):
                raise ValueError("legacy_trades_missing")
            for f in part["files"]:
                if f["kind"] not in ("trades", "bars"):
                    raise ValueError("unsupported_legacy_artifact")
                if f["path"] in files and files[f["path"]] != f["sha256"]:
                    raise ValueError("legacy_artifact_conflict")
                files[f["path"]] = f["sha256"]
        if sum(artifact(root, p).stat().st_size for p in files) > MAX_BYTES:
            raise ValueError("dry_run_byte_limit")
        snapshot = LegacySnapshot(root, manifest, identity, row[1], files)
        snapshot.verify()
        try:
            yield snapshot
        finally:
            snapshot._active = False


def dry_run(
    root: Path, series_id: str, revision_id: str | None = None, *, max_rows: int = MAX_ROWS
) -> dict[str, Any]:
    report: dict[str, Any] = {
        "report_version": "v1-to-v2-mapping-v1",
        "mode": "dry_run_no_activation",
        "source": {"series_id": series_id, "revision_id": revision_id},
        "target": None,
        "mappings": [],
        "conflicts": [],
        "unsupported": [],
        "validation": "fail",
        "source_unchanged": None,
        "runtime": {
            "python": sys.version,
            "platform": platform.platform(),
            "duckdb": duckdb.__version__,
        },
        "code_hashes": {
            "migration.py": file_hash(Path(__file__)),
            "domain-v2.py": file_hash(Path(__file__).parent / "domain/v2.py"),
            "domain-v1.py": file_hash(Path(__file__).parent / "domain/__init__.py"),
            "storage-v1.py": file_hash(Path(__file__).parent / "storage/__init__.py"),
        },
    }
    try:
        with legacy_snapshot(root, series_id, revision_id) as snapshot:
            database = snapshot.root / "control.sqlite3"
            before = file_hash(database)
            target = legacy_identity(snapshot.identity)
            report["source"].update(
                {
                    "revision_id": snapshot.manifest["revision_id"],
                    "version": "snapshot-v1",
                    "identity": snapshot.manifest["identity"],
                    "active_id": snapshot.active_id,
                    "control_sha256": before,
                    "manifest_sha256": hashlib.sha256(
                        canonical(snapshot.manifest).encode()
                    ).hexdigest(),
                    "artifact_hashes": snapshot.artifacts,
                }
            )
            report["target"] = {
                "series_id": target.id,
                "identity": target.payload(),
                "exclusions": [[str(s.start_us), str(s.end_us)] for s in legacy_exclusions(target)],
            }
            seen: dict[str, tuple[int, Decimal, Decimal, bool, int | None, int | None]] = {}
            for trade, source_hash, ordinal, day in snapshot.trades(max_rows):
                event = Execution(
                    target,
                    Timestamp(str(trade.original_timestamp), target.time_profile, day),
                    trade.event_id,
                    trade.price,
                    trade.qty,
                    trade.buyer_is_maker,
                    source_hash,
                    ordinal,
                    trade.first_trade_id,
                    trade.last_trade_id,
                )
                if event.timestamp.time_us != trade.time_us:
                    raise ValueError("legacy_timestamp_mismatch")
                previous = seen.get(event.key)
                if previous is not None:
                    if previous != trade.semantic_payload():
                        report["conflicts"].append(
                            {"source_event_id": str(trade.event_id), "target_event_key": event.key}
                        )
                    continue
                seen[event.key] = trade.semantic_payload()
                report["mappings"].append(
                    {
                        "source_event_id": str(trade.event_id),
                        "target_event_key": event.key,
                        "timestamp": event.timestamp.payload(),
                        "price": format(event.price, "f"),
                        "qty": format(event.qty, "f"),
                        "buyer_is_maker": event.buyer_is_maker,
                        "source_hash": source_hash,
                        "source_ordinal": str(ordinal),
                        "first_trade_id": str(event.first_trade_id)
                        if event.first_trade_id is not None
                        else None,
                        "last_trade_id": str(event.last_trade_id)
                        if event.last_trade_id is not None
                        else None,
                    }
                )
            snapshot.verify()
            report["source_unchanged"] = file_hash(database) == before
            if not report["source_unchanged"]:
                raise ValueError("legacy_source_changed")
            report["validation"] = "fail" if report["conflicts"] else "pass"
    except (ValueError, KeyError, TypeError, OSError, sqlite3.Error, duckdb.Error) as exc:
        reason = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
        # Never expose raw metadata/SQL/path text from parser exceptions.
        report["unsupported"].append(
            reason
            if re.fullmatch(r"[A-Za-z][A-Za-z0-9_]{0,79}", reason)
            else "invalid_legacy_metadata"
        )
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-root", type=Path, required=True)
    parser.add_argument("--series-id", required=True)
    parser.add_argument("--revision-id")
    parser.add_argument("--max-rows", type=int, default=MAX_ROWS)
    parser.add_argument(
        "--output-root", type=Path, help="New directory outside source; report only"
    )
    args = parser.parse_args()
    if args.output_root is not None:
        output = args.output_root.resolve()
        if output.exists() or output.is_relative_to(args.source_root.resolve()):
            parser.error("output root must be new and outside source")
    report = dry_run(args.source_root, args.series_id, args.revision_id, max_rows=args.max_rows)
    wire = canonical(report) + "\n"
    if args.output_root is not None:
        output.mkdir(parents=True, exist_ok=False)
        stage = output / "report.staging"
        with stage.open("x", encoding="utf-8", newline="\n") as handle:
            handle.write(wire)
            handle.flush()
            os.fsync(handle.fileno())
        stage.rename(output / "mapping-report.json")
    print(wire, end="")
    return 0 if report["validation"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
