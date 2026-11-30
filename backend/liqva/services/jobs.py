"""One bounded import executor and one shared native analytical slot."""

from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import os
from pathlib import Path
import shutil
from threading import Lock
import time
from typing import Any
from uuid import uuid4
import zipfile

import duckdb

from liqva.ingest import Source, contained_open, digest, zip_preflight
from liqva.storage import Store, StorageError, canonical, file_hash, series_key
from liqva.services.bars import materialize
from liqva.domain.indicators import ALGORITHM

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
    "record_ordinal": "BIGINT",
}
SEMANTIC = (
    "source_event_id,trade_time_us,price,qty_base,buyer_is_maker,first_trade_id,last_trade_id"
)
PAYLOAD = SEMANTIC.split(",")[1:]
TERMINAL = {"succeeded", "failed", "cancelled", "interrupted"}


def now_us() -> int:
    return time.time_ns() // 1000


def sync_file(path: Path) -> None:
    with path.open("r+b") as handle:
        os.fsync(handle.fileno())


class Jobs:
    def __init__(self, store: Store, sources: list[Source]) -> None:
        self.store, self.sources = store, {s.source_file_id: s for s in sources}
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="liqva-import")
        self.gate = Lock()
        self.native_gate = Lock()
        self.native: duckdb.DuckDBPyConnection | None = None
        self.active_job: str | None = None
        self.stopping = False

    def close(self) -> None:
        self.stopping = True
        try:
            with self.store.db() as db:
                ids = [
                    r[0]
                    for r in db.execute(
                        "SELECT id FROM import_jobs WHERE state NOT IN "
                        "('succeeded','failed','cancelled','interrupted')"
                    )
                ]
            for job_id in ids:
                self.cancel(job_id)
        finally:
            self.executor.shutdown(wait=True)

    def enqueue(self, source_id: str, key: str, body: object) -> dict[str, Any]:
        if source_id not in self.sources:
            raise StorageError("not_found")
        body_hash = hashlib.sha256(canonical(body).encode()).hexdigest()
        with self.gate, self.store.db() as db:
            row = db.execute("SELECT * FROM import_jobs WHERE request_key=?", (key,)).fetchone()
            if row:
                if row["body_hash"] != body_hash:
                    raise StorageError("idempotency_conflict")
                return dict(row)
            if (
                db.execute(
                    "SELECT count(*) FROM import_jobs WHERE state NOT IN "
                    "('succeeded','failed','cancelled','interrupted')"
                ).fetchone()[0]
                >= 5
            ):
                raise StorageError("job_busy")
            if self.stopping:
                raise StorageError("job_busy")
            job_id = str(uuid4())
            db.execute(
                "INSERT INTO import_jobs(id,request_key,body_hash,source_id,state,"
                "created_us,heartbeat_us) VALUES(?,?,?,?,'queued',?,?)",
                (job_id, key, body_hash, source_id, now_us(), now_us()),
            )
        self.executor.submit(self.run, job_id)
        return self.store.job(job_id)

    def update(self, job_id: str, state: str, progress: int = 0, error: str | None = None) -> None:
        with self.store.db() as db:
            db.execute(
                "UPDATE import_jobs SET state=?,progress=?,error=?,heartbeat_us=? WHERE id=?",
                (state, progress, error, now_us(), job_id),
            )

    def cancel(self, job_id: str) -> dict[str, Any]:
        with self.native_gate, self.store.db() as db:
            row = db.execute("SELECT state FROM import_jobs WHERE id=?", (job_id,)).fetchone()
            if row is None:
                raise StorageError("not_found")
            if row[0] not in TERMINAL | {"committing"}:
                db.execute("UPDATE import_jobs SET cancel_requested=1 WHERE id=?", (job_id,))
                # Persist cancellation before the native worker can observe its interrupt.
                db.commit()
                if self.native is not None and self.active_job == job_id:
                    self.native.interrupt()
        return self.store.job(job_id)

    def check_cancel(self, job_id: str) -> None:
        if self.stopping or self.store.job(job_id)["cancel_requested"]:
            raise StorageError("cancelled")

    def run(self, job_id: str, hook: Callable[[str], None] = lambda phase: None) -> None:
        progress = 0
        connection = None
        # A reader also holds this slot until its native connection has actually closed.
        with self.store.heavy:
            try:
                self.check_cancel(job_id)
                source = self.sources[self.store.job(job_id)["source_id"]]
                self.update(job_id, "running")
                with contained_open(source.root, source.relative) as handle:
                    zip_preflight(handle)
                    if digest(handle) != source.sha256:
                        raise StorageError("source_changed")
                    with zipfile.ZipFile(handle) as z:
                        projected = max(1024**2, sum(i.file_size for i in z.infolist()) * 8)
                self.store.admit(projected)
                series_id = series_key(source.identity)
                try:
                    previous = self.store.snapshot(series_id)
                except StorageError as exc:
                    if str(exc) != "not_found":
                        raise
                    previous = {"partitions": {}}
                qualification = {
                    "complete": [[str(s.start_us), str(s.end_us)] for s in source.complete],
                    "excluded": [[str(s.start_us), str(s.end_us)] for s in source.excluded],
                    "method": source.validation_method,
                    "evidence_ref": source.evidence_ref,
                }
                old_part = previous["partitions"].get(source.day)
                if (
                    old_part
                    and old_part["source_sha256"] == source.sha256
                    and old_part["quality"] == qualification
                    and old_part.get("bar_algorithm") == ALGORITHM
                ):
                    self.publish_success(job_id, previous["revision_id"])
                    return
                if old_part:
                    for a, b in old_part["quality"]["complete"]:
                        cursor = int(a)
                        for x, y in sorted((s.start_us, s.end_us) for s in source.complete):
                            if x <= cursor:
                                cursor = max(cursor, y)
                        if cursor < int(b):
                            raise StorageError("coverage_regression")
                    if any(
                        int(a) < s.end_us and s.start_us < int(b)
                        for a, b in old_part["quality"]["complete"]
                        for s in source.excluded
                    ):
                        raise StorageError("coverage_regression")
                partition_id, revision_id = str(uuid4()), str(uuid4())
                stage = self.store.root / "staging" / job_id
                stage.mkdir(parents=True, exist_ok=False)
                csv_path = stage / "input.csv"
                with csv_path.open("w", newline="", encoding="ascii") as csv_handle:
                    writer = csv.writer(csv_handle)
                    writer.writerow(SCHEMA)
                    for ordinal, trade in source.trades():
                        writer.writerow(
                            [
                                trade.event_id,
                                trade.time_us,
                                trade.original_timestamp,
                                trade.original_precision,
                                format(trade.price, "f"),
                                format(trade.qty, "f"),
                                str(trade.buyer_is_maker).lower(),
                                trade.first_trade_id,
                                trade.last_trade_id,
                                ordinal,
                            ]
                        )
                        progress += 1
                        if progress % self.store.limits.batch_rows == 0:
                            self.update(job_id, "running", progress)
                            hook("batch")
                            self.check_cancel(job_id)
                            self.store.admit(projected)
                self.check_cancel(job_id)
                self.update(job_id, "validating", progress)
                connection = duckdb.connect(
                    str(stage / "work.duckdb"),
                    config={
                        "memory_limit": self.store.limits.memory,
                        "threads": 2,
                        "max_temp_directory_size": str(self.store.limits.spill_bytes) + "B",
                        "temp_directory": str(stage / "spill"),
                    },
                )
                with self.native_gate:
                    self.native, self.active_job = connection, job_id
                hook("native_ready")
                connection.execute(
                    "CREATE TABLE incoming AS SELECT * FROM read_csv(?, columns=?, "
                    "header=true, auto_detect=false)",
                    [str(csv_path), SCHEMA],
                )
                # Disk-backed GROUP BY; Python never holds a day-sized ID set or dataframe.
                connection.execute(
                    f"CREATE TABLE semantic AS SELECT {SEMANTIC}, "
                    "min(original_timestamp) original_timestamp, "
                    "min(original_precision) original_precision, "
                    "min(record_ordinal) record_ordinal FROM incoming "
                    f"GROUP BY {SEMANTIC}"
                )
                conflict = connection.execute(
                    "SELECT 1 FROM semantic GROUP BY source_event_id HAVING count(*)>1 LIMIT 1"
                ).fetchone()
                if conflict:
                    raise StorageError("identity_conflict")
                summary = connection.execute(
                    "SELECT count(*), min(source_event_id), max(source_event_id) FROM semantic"
                ).fetchone()
                assert summary is not None
                count, minimum, maximum = summary
                if not count:
                    raise StorageError("empty_source")
                for part in previous["partitions"].values():
                    if int(part["min_id"]) <= int(maximum) and int(part["max_id"]) >= int(minimum):
                        paths = [
                            str(self.store.artifact(f["path"]))
                            for f in part["files"]
                            if f.get("kind", "trades") == "trades"
                        ]
                        comparison = " OR ".join(f"n.{c} IS DISTINCT FROM p.{c}" for c in PAYLOAD)
                        if connection.execute(
                            "SELECT 1 FROM semantic n JOIN read_parquet(?) p "
                            "USING(source_event_id) WHERE " + comparison + " LIMIT 1",
                            [paths],
                        ).fetchone():
                            raise StorageError("identity_conflict")
                if old_part:
                    paths = [
                        str(self.store.artifact(f["path"]))
                        for f in old_part["files"]
                        if f.get("kind", "trades") == "trades"
                    ]
                    # Disk-backed anti-join, one bounded qualification interval at a time.
                    # All semantic fields participate; provenance/ordinal may legitimately differ.
                    for a, b in old_part["quality"]["complete"]:
                        self.check_cancel(job_id)
                        if connection.execute(
                            "SELECT 1 FROM read_parquet(?) p WHERE trade_time_us>=? "
                            "AND trade_time_us<? AND NOT EXISTS (SELECT 1 FROM semantic n WHERE "
                            + " AND ".join(
                                f"n.{c} IS NOT DISTINCT FROM p.{c}" for c in SEMANTIC.split(",")
                            )
                            + ") LIMIT 1",
                            [paths, int(a), int(b)],
                        ).fetchone():
                            raise StorageError("facts_regression")
                output = stage / "part-0.parquet"
                connection.execute(
                    "COPY (SELECT $series AS series_id, $partition AS partition_revision_id, "
                    "$source AS source_file_id, *, NULL::BIGINT exchange_event_us, "
                    "NULL::BIGINT received_wall_us FROM semantic "
                    "ORDER BY trade_time_us,source_event_id) TO $output "
                    "(FORMAT PARQUET, ROW_GROUP_SIZE 100000)",
                    {
                        "series": series_id,
                        "partition": partition_id,
                        "source": source.source_file_id,
                        "output": str(output),
                    },
                )
                bar_output = materialize(
                    connection, source, stage, lambda: self.check_cancel(job_id)
                )
                with self.native_gate:
                    self.native, self.active_job = None, None
                    connection.close()
                    connection = None
                self.check_cancel(job_id)
                # Only final artifacts are renamed. Scratch remains isolated under staging.
                publish_dir = stage / "publish"
                publish_dir.mkdir()
                output.rename(publish_dir / output.name)
                bar_output.rename(publish_dir / bar_output.name)
                relative = f"normalized/{series_id}/{source.day}/{partition_id}"
                part = {
                    "partition_id": partition_id,
                    "source_id": source.source_file_id,
                    "source_sha256": source.sha256,
                    "bar_algorithm": ALGORITHM,
                    "schema_id": source.schema_id,
                    "quality": qualification,
                    "rows": str(count),
                    "input_rows": str(progress),
                    "duplicates": str(progress - count),
                    "min_id": str(minimum),
                    "max_id": str(maximum),
                    "files": [
                        {
                            "kind": "trades",
                            "path": relative + "/part-0.parquet",
                            "sha256": file_hash(publish_dir / "part-0.parquet"),
                        },
                        {
                            "kind": "bars",
                            "path": relative + "/bars.parquet",
                            "sha256": file_hash(publish_dir / "bars.parquet"),
                        },
                    ],
                }
                manifest = {
                    "version": "snapshot-v1",
                    "revision_id": revision_id,
                    "series_id": series_id,
                    "identity": source.identity.__dict__,
                    "observed_at_us": str(now_us()),
                    "partitions": {**previous["partitions"], source.day: part},
                }
                manifest_text = canonical(manifest)
                (publish_dir / "manifest.json").write_text(manifest_text, encoding="utf-8")
                for path in publish_dir.iterdir():
                    sync_file(path)
                # cancel() and entry to committing are serialized; cancel is now advisory only.
                with self.native_gate:
                    self.check_cancel(job_id)
                    self.update(job_id, "committing", progress)
                hook("before_rename")
                destination = self.store.artifact(relative)
                destination.parent.mkdir(parents=True, exist_ok=True)
                publish_dir.rename(destination)
                hook("after_rename")
                with self.store.db() as db:
                    db.execute(
                        "INSERT OR IGNORE INTO series(id,identity_json) VALUES(?,?)",
                        (series_id, canonical(source.identity.__dict__)),
                    )
                    db.execute(
                        "INSERT INTO dataset_revisions(id,series_id,manifest_json,manifest_hash) "
                        "VALUES(?,?,?,?)",
                        (
                            revision_id,
                            series_id,
                            manifest_text,
                            hashlib.sha256(manifest_text.encode()).hexdigest(),
                        ),
                    )
                    db.execute("UPDATE series SET active_id=? WHERE id=?", (revision_id, series_id))
                    db.execute(
                        "UPDATE import_jobs SET state='succeeded',revision_id=?,heartbeat_us=? "
                        "WHERE id=?",
                        (revision_id, now_us(), job_id),
                    )
                    hook("before_commit")
                hook("after_commit")
            except Exception as exc:
                if self.store.job(job_id)["state"] != "succeeded":
                    cancelled = (
                        bool(self.store.job(job_id)["cancel_requested"]) or str(exc) == "cancelled"
                    )
                    code = (
                        str(exc)
                        if isinstance(exc, StorageError)
                        else ("disk_io" if isinstance(exc, OSError) else "validation_failed")
                    )
                    self.update(
                        job_id,
                        "cancelled" if cancelled else "failed",
                        progress,
                        "cancelled" if cancelled else code,
                    )
            finally:
                with self.native_gate:
                    self.native, self.active_job = None, None
                    if connection is not None:
                        connection.close()
                scratch = self.store.artifact(f"staging/{job_id}")
                if scratch.is_dir():
                    shutil.rmtree(scratch)

    def publish_success(self, job_id: str, revision_id: str) -> None:
        with self.store.db() as db:
            db.execute(
                "UPDATE import_jobs SET state='succeeded',revision_id=?,heartbeat_us=? WHERE id=?",
                (revision_id, now_us(), job_id),
            )
