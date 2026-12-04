"""Single-flight built-in research coordinator. Parent owns all publication and lifetime."""

from collections.abc import Callable
from contextlib import AbstractContextManager
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from threading import Event, Lock, Thread, Timer
import time
from typing import Any
from uuid import uuid4

from liqva.crypto_ingest import Control, safe_directory
from liqva.domain.completed_bars import BarRequest, NATIVE_QUALITY, QualityPolicy
from liqva.domain.dataset_ref import DatasetRef
from liqva.domain.event_study import StudyProtocol, _wire
from liqva.domain.features import BarSeriesRef, FeatureSeriesRef, SwingSpec
from liqva.domain.v2 import TimeRange, digest
from liqva.ingest import contained_open
from liqva.observability import event
from liqva.sdk import ResearchReader, _open_reader_owned
from liqva.storage import Store, StorageError, canonical
from liqva.study_history import StudyHistory, MAX_PAYLOAD, executor_provenance, _output
from liqva.study_job_contract import (
    JOB_DDL as DDL,
    StudyRequest,
    MAX_BARS,
    MAX_INPUT_BYTES,
    MAX_LINE,
    INPUT_VERSION,
)
from liqva.study_lifetime import ChildLifetime
from liqva.source_evidence import synthetic_dataset

ACTIVE = {"queued", "running", "cancel_requested", "committing"}
TERMINAL = {"succeeded", "failed", "cancelled", "interrupted"}
MAX_JOBS = 512
CHILD_SECONDS = 60.0
CANCEL_GRACE = 1.0
STAGE_FILES = {"input.json", "bars.jsonl", "output.json", "receipt.json", "cancel"}


def now() -> int:
    return time.time_ns() // 1000


class StudyJobs:
    def __init__(self, store: Store, native_root: Path | None) -> None:
        self.store, self.native_root = store, native_root
        self.gate = Lock()
        self.stopping = self.persistence_failed = False
        self.thread: Thread | None = None
        self.active_id: str | None = None
        self.control: Control | None = None
        self.child: subprocess.Popen[bytes] | None = None
        self.lifetime: ChildLifetime | None = None
        self.hook: Callable[[str], None] = lambda _: None
        # Existing app owner is already held. Never rerun an interrupted request.
        with store.db() as db:
            from liqva.study_history import DDL as HISTORY_DDL, TRIGGERS

            db.execute("BEGIN IMMEDIATE")
            db.execute(f"CREATE TABLE IF NOT EXISTS study_runs({HISTORY_DDL})")
            for ddl in TRIGGERS.values():
                db.execute(ddl.replace("CREATE TRIGGER ", "CREATE TRIGGER IF NOT EXISTS ", 1))
            from liqva.study_history import has_history

            has_history(db)
            if db.execute("PRAGMA foreign_key_check").fetchone() is not None:
                raise ValueError("study_job_result_link_corrupt")
            db.execute(f"CREATE TABLE IF NOT EXISTS study_jobs({DDL})")
            actual = db.execute("SELECT sql FROM sqlite_master WHERE name='study_jobs'").fetchone()[
                0
            ]
            if (
                re.sub(r"\s+", "", actual).casefold()
                != re.sub(r"\s+", "", f"CREATE TABLE study_jobs({DDL})").casefold()
            ):
                raise ValueError("unsupported_study_job_schema")
            if db.execute("SELECT count(*) FROM study_jobs").fetchone()[0] > MAX_JOBS:
                raise ValueError("study_job_limit")
            db.execute(
                "UPDATE study_jobs SET state='interrupted',stage='interrupted',"
                "error='process_interrupted',updated_us=? WHERE state IN "
                "('queued','running','cancel_requested','committing')",
                (now(),),
            )

    @staticmethod
    def payload(row: dict[str, Any]) -> dict[str, Any]:
        return {
            "job_id": row["id"],
            "state": row["state"],
            "stage": row["stage"],
            "created_us": str(row["created_us"]),
            "updated_us": str(row["updated_us"]),
            "error_code": row["error"],
            "run_id": row["run_id"],
        }

    def detail(self, identifier: str) -> dict[str, Any]:
        try:
            with self.store.db() as db:
                row = db.execute("SELECT * FROM study_jobs WHERE id=?", (identifier,)).fetchone()
                if row is None:
                    raise StorageError("not_found")
                return self.payload(dict(row))
        except sqlite3.Error:
            self.persistence_failed = True
            raise StorageError("study_ledger_unavailable") from None

    def availability(self) -> dict[str, Any]:
        return {
            "available": False,
            "reason": "native_store_unconfigured"
            if self.native_root is None
            else "native_coverage_unknown",
            "executor": "built-in-study-executor-v1",
            "native_research_ready": False,
        }

    def _reader(self, control: Control) -> AbstractContextManager[ResearchReader]:
        if self.native_root is None:
            raise StorageError("study_unavailable")
        return _open_reader_owned(self.native_root, self.store, control)

    @staticmethod
    def _ref(reader: ResearchReader, body: StudyRequest) -> DatasetRef:
        ref: DatasetRef = reader.dataset_ref(series_id=body.series_id, revision_id=body.revision_id)
        if ref.manifest_sha256 != body.manifest_sha256:
            raise StorageError("revision_conflict")
        return ref

    def _inspect(self, body: StudyRequest, control: Control) -> dict[str, Any]:
        if self.native_root is None:
            return self.availability()
        try:
            with self._reader(control) as reader:
                ref = self._ref(reader, body)
                evidence = json.loads(ref.provenance_json)
                fixture = json.loads(ref.identity_json)["source_profile"] == "synthetic_fixture"
                proof = (
                    None
                    if fixture
                    else reader.source_evidence(
                        ref, TimeRange(int(body.start_us), int(body.end_us))
                    )
                )
                complete = (
                    evidence.get("coverage") == "complete"
                    if fixture
                    else (
                        proof is not None
                        and proof.quality.at(int(body.start_us), int(body.end_us))[0] == "complete"
                    )
                )
                quality_hash = proof.quality_sha256 if proof else None
                drift = body.quality_sha256 is not None and body.quality_sha256 != quality_hash
                return {
                    "available": complete and not drift,
                    "reason": "native_evidence_changed"
                    if drift
                    else None
                    if complete
                    else "native_coverage_unknown",
                    "revision_id": ref.revision_id,
                    "manifest_sha256": ref.manifest_sha256,
                    "native_research_ready": False,
                    "quality_sha256": quality_hash,
                    "quality_scope": "published-source-complete" if proof else None,
                }
        except StorageError:
            raise
        except (ValueError, OSError, sqlite3.Error):
            return {
                "available": False,
                "reason": "native_revision_unavailable",
                "native_research_ready": False,
            }

    def preflight(self, body: StudyRequest) -> dict[str, Any]:
        if not self.store.heavy.acquire(blocking=False):
            raise StorageError("job_busy")
        try:
            return self._inspect(body, Control())
        finally:
            self.store.heavy.release()

    def start(self, key: str, body: StudyRequest) -> dict[str, Any]:
        if re.fullmatch(r"[!-~]{1,128}", key) is None:
            raise StorageError("invalid_parameters")
        frozen = canonical(body.model_dump(exclude_unset=True))
        body = StudyRequest.model_validate_json(frozen)
        with self.gate:
            try:
                with self.store.db() as db:
                    row = db.execute(
                        "SELECT * FROM study_jobs WHERE request_key=?", (key,)
                    ).fetchone()
                    if row:
                        if row["body_json"] != frozen:
                            raise StorageError("idempotency_conflict")
                        return self.payload(dict(row))
                    if db.execute("SELECT count(*) FROM study_jobs").fetchone()[0] >= MAX_JOBS:
                        raise StorageError("study_job_limit")
            except sqlite3.Error:
                self.persistence_failed = True
                raise StorageError("study_ledger_unavailable") from None
            if self.stopping or self.persistence_failed:
                raise StorageError("study_ledger_unavailable")
            if not self.store.heavy.acquire(blocking=False):
                raise StorageError("job_busy")
            launched = False
            try:
                control = Control()
                inspected = self._inspect(body, control)
                if (
                    not inspected["available"]
                    or inspected.get("quality_sha256") != body.quality_sha256
                ):
                    raise StorageError("study_unavailable")
                self.store.admit(MAX_INPUT_BYTES + 4 * MAX_PAYLOAD)
                if self.thread is not None:
                    self.thread.join()
                identifier = str(uuid4())
                with self.store.db() as db:
                    db.execute(
                        "INSERT INTO study_jobs VALUES(?,?,?,'queued','queued',?,?,NULL,NULL)",
                        (identifier, key, frozen, now(), now()),
                    )
                thread = Thread(
                    target=self.run,
                    args=(identifier, body, control),
                    name="research-study",
                    daemon=False,
                )
                self.active_id, self.control, self.thread = identifier, control, thread
                try:
                    thread.start()
                except BaseException:
                    self.finish(identifier, "failed", "child_start_failed")
                    self.thread = None
                    raise
                launched = True
                return self.detail(identifier)
            except StorageError as exc:
                if str(exc) == "study_ledger_unavailable":
                    self.persistence_failed = True
                raise
            except sqlite3.Error:
                self.persistence_failed = True
                raise StorageError("study_ledger_unavailable") from None
            finally:
                if not launched:
                    self.store.heavy.release()

    def finish(self, identifier: str, state: str, error: str | None = None) -> None:
        with self.store.db() as db:
            db.execute(
                "UPDATE study_jobs SET state=?,stage=?,error=?,updated_us=? WHERE id=? "
                "AND state IN ('queued','running','cancel_requested','committing')",
                (state, state, error, now(), identifier),
            )

    def progress(self, identifier: str, stage: str) -> None:
        with self.store.db() as db:
            db.execute(
                "UPDATE study_jobs SET stage=?,updated_us=? WHERE id=? AND state='running'",
                (stage, now(), identifier),
            )

    def _stage(self, identifier: str) -> Path:
        base = safe_directory(self.store.root / "research-jobs-v1")
        base.mkdir(exist_ok=True)
        with os.scandir(base) as entries:
            for count, entry in enumerate(entries, 1):
                if count >= MAX_JOBS:
                    raise ValueError("study_stage_limit")
                from liqva.study_history import run_id

                run_id(entry.name)
                safe_directory(Path(entry.path))
        path = base / identifier
        path.mkdir()  # exclusive ownership of this cleanup target
        return path

    def prepare(self, body: StudyRequest, control: Control, directory: Path) -> StudyProtocol:
        bounds = TimeRange(int(body.start_us), int(body.end_us))
        request = BarRequest(bounds, int(body.timeframe_s), bounds.end_us, bounds.start_us, "none")
        with self._reader(control) as reader:
            ref = self._ref(reader, body)
            stream = reader.iter_bars(ref, request, quality_policy=NATIVE_QUALITY)
            # The native stream resolves its own accepted proof. Legacy synthetic
            # adapters retain their explicit fixture policy and original refs.
            quality = getattr(stream, "quality", QualityPolicy(NATIVE_QUALITY))
            effective_ref = getattr(stream, "effective_ref", ref)
            bound = getattr(stream, "source_admission", None)
            if (bound["quality_sha256"] if bound else None) != body.quality_sha256:
                raise ValueError("study_evidence_changed")
            if bound and bound["range"] != {"start_us": body.start_us, "end_us": body.end_us}:
                raise ValueError("study_evidence_changed")
            bars = BarSeriesRef.from_request(effective_ref, request, quality)
            protocol = StudyProtocol(
                FeatureSeriesRef(
                    bars,
                    SwingSpec(int(body.timeframe_s), int(body.left), int(body.right), body.side),
                ),
                bounds,
                tuple(map(int, body.horizons_us)),
                int(body.max_delay_us),
                tuple(map(int, body.controls_us)),
                body.overlap,
            )
            count = total = 0
            with (directory / "bars.jsonl").open("xb") as handle:
                for batch in stream:
                    control.check()
                    for bar in batch:
                        count += 1
                        raw = canonical(_wire(asdict(bar))).encode() + b"\n"
                        total += len(raw)
                        if count > MAX_BARS or len(raw) > MAX_LINE or total > MAX_INPUT_BYTES:
                            raise ValueError("study_input_limit")
                        handle.write(raw)
                if stream.status != "complete":
                    raise ValueError("study_input_incomplete")
        # SDK context closes all DuckDB/stream handles here, while heavy stays held.
        with (directory / "bars.jsonl").open("rb") as handle:
            checksum = hashlib.file_digest(handle, "sha256").hexdigest()
        metadata = {
            "version": INPUT_VERSION,
            "protocol": _wire(asdict(protocol)),
            "bars_sha256": checksum,
        }
        raw = canonical(metadata).encode()
        if len(raw) > MAX_PAYLOAD:
            raise ValueError("study_metadata_limit")
        (directory / "input.json").write_bytes(raw)
        return protocol

    def spawn(self, directory: Path) -> subprocess.Popen[bytes]:
        backend = str(Path(__file__).resolve().parents[2])
        lifetime = ChildLifetime(self.store.root)
        self.lifetime = lifetime
        child = None
        try:
            environment = {**os.environ, "PYTHONPATH": backend}
            executable = sys.executable
            if sys.platform == "win32":
                # Same CPython venv handoff as multiprocessing: avoid a redirector
                # retaining inherited job/lease handles and hiding the actual worker PID.
                base = getattr(sys, "_base_executable", None)
                if not isinstance(base, str):
                    raise RuntimeError("actual_worker_interpreter_required")
                executable = base
                environment["__PYVENV_LAUNCHER__"] = sys.executable
            child = subprocess.Popen(
                [
                    executable,
                    "-B",
                    "-m",
                    "liqva.study_child",
                    str(directory),
                    *lifetime.arguments,
                ],
                cwd=directory,
                env=environment,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                close_fds=True,
                **lifetime.options,
            )
            lifetime.spawned()
            return child
        except BaseException:
            try:
                if child is not None:
                    child.terminate()
                    child.wait()
            finally:
                lifetime.close()
                self.lifetime = None
            raise

    def wait_child(self, child: subprocess.Popen[bytes], directory: Path, control: Control) -> None:
        while True:
            if control.is_cancelled():
                (directory / "cancel").touch(exist_ok=True)
                try:
                    child.wait(timeout=CANCEL_GRACE)
                except subprocess.TimeoutExpired:
                    child.terminate()
                finally:
                    child.wait()  # actual reap before any cleanup/reservation release
                control.check()
            try:
                code = child.wait(timeout=0.05)
                if code:
                    raise ValueError("study_child_crashed")
                return
            except subprocess.TimeoutExpired:
                continue

    @staticmethod
    def read(directory: Path, name: str, limit: int) -> tuple[dict[str, Any], bytes]:
        with contained_open(directory, name) as handle:
            if os.fstat(handle.fileno()).st_nlink != 1:
                raise ValueError("study_stage_link")
            raw = handle.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("study_stage_size")
        value = json.loads(raw)
        if not isinstance(value, dict) or canonical(value).encode() != raw:
            raise ValueError("study_stage_format")
        return value, raw

    def output(self, directory: Path, protocol: StudyProtocol) -> dict[str, Any]:
        receipt, _ = self.read(directory, "receipt.json", 1024)
        output, raw = self.read(directory, "output.json", MAX_PAYLOAD)
        _, original = self.read(directory, "input.json", MAX_PAYLOAD)
        if receipt != {
            "version": INPUT_VERSION,
            "input_sha256": hashlib.sha256(original).hexdigest(),
            "output_sha256": hashlib.sha256(raw).hexdigest(),
        }:
            raise ValueError("study_child_hash")
        _output(output)
        if (
            output["protocol"] != _wire(asdict(protocol))
            or output["protocol_id"] != protocol.protocol_id
            or output["input_ref_id"] != digest("study-input", asdict(protocol.series))
        ):
            raise ValueError("study_child_ref")
        return output

    def run(self, identifier: str, body: StudyRequest, control: Control) -> None:
        directory = None
        child = None
        committing = False
        phase = "preparing"
        timed_out = Event()

        def deadline() -> None:
            timed_out.set()
            control.cancel()

        timer = Timer(CHILD_SECONDS, deadline)
        timer.start()
        started = time.monotonic()
        try:
            with self.gate:
                control.check()
                self.finish(identifier, "running")
            event("study_started", stage="running", operation_id=identifier)
            control.check()
            directory = self._stage(identifier)
            self.progress(identifier, phase)
            self.hook("preparing")
            protocol = self.prepare(body, control, directory)
            self.hook("prepared")
            control.check()
            if not self._inspect(body, control)["available"]:
                raise ValueError("study_evidence_changed")
            metadata, input_raw = self.read(directory, "input.json", MAX_PAYLOAD)
            synthetic = synthetic_dataset(asdict(protocol.series.bars.dataset))
            provenance = executor_provenance(
                synthetic=synthetic,
                input_sha256=hashlib.sha256(input_raw).hexdigest(),
                bars_sha256=metadata["bars_sha256"],
            )
            phase = "worker"
            self.progress(identifier, phase)
            child = self.spawn(directory)
            self.child = child
            self.hook("child_started")
            self.wait_child(child, directory, control)
            self.hook("child_exited")
            control.check()
            phase = "validating"
            self.progress(identifier, phase)
            output = self.output(directory, protocol)
            if (
                executor_provenance(
                    synthetic=synthetic,
                    input_sha256=hashlib.sha256(input_raw).hexdigest(),
                    bars_sha256=metadata["bars_sha256"],
                )
                != provenance
            ):
                raise ValueError("study_executed_source_changed")
            with self.gate:
                control.check()
                self.finish(identifier, "committing")
                committing = True
                phase = "committing"
                timer.cancel()  # deterministic point: cancel/deadline are now advisory
            self.hook("committing")

            def publish(db: sqlite3.Connection, run_id: str) -> None:
                changed = db.execute(
                    "UPDATE study_jobs SET state='succeeded',stage='succeeded',"
                    "run_id=?,error=NULL,updated_us=? WHERE id=? AND state='committing'",
                    (run_id, now(), identifier),
                ).rowcount
                if changed != 1:
                    raise ValueError("study_job_commit_conflict")

            StudyHistory(self.store)._save_owned(
                output, provenance, hook=self.hook, publish_job=publish
            )
            event(
                "study_succeeded",
                stage="succeeded",
                operation_id=identifier,
                duration_ms=(time.monotonic() - started) * 1000,
            )
        except BaseException as exc:
            if child is not None:
                if child.poll() is None:
                    child.terminate()
                child.wait()
            reason = (
                "study_timeout"
                if timed_out.is_set()
                else "cancelled"
                if control.is_cancelled() and not committing
                else "study_child_crashed"
                if phase == "worker" and child is not None and child.returncode not in (None, 0)
                else "study_preparation_failed"
                if phase == "preparing"
                else "study_publication_failed"
                if phase == "committing"
                else "study_validation_failed"
                if phase == "validating"
                else "study_worker_failed"
            )
            event("study_failed", stage=phase, operation_id=identifier, error=exc, reason=reason)
            try:
                # A fault after the shared SQLite commit must retain success and one run.
                if self.detail(identifier)["state"] != "succeeded":
                    state = (
                        "cancelled"
                        if control.is_cancelled() and not timed_out.is_set() and not committing
                        else "failed"
                    )
                    self.finish(identifier, state, reason)
            except BaseException as ledger_error:
                self.persistence_failed = True
                event("study_failed", stage="persist", operation_id=identifier, error=ledger_error)
        finally:
            timer.cancel()
            timer.join()
            try:
                if child is not None:
                    if child.poll() is None:
                        child.terminate()
                    child.wait()
            finally:
                try:
                    if directory is not None:
                        try:
                            self.cleanup(directory)
                        except BaseException as exc:
                            self.persistence_failed = True
                            event(
                                "study_failed", stage="persist", operation_id=identifier, error=exc
                            )
                finally:
                    try:
                        if self.lifetime is not None:
                            self.lifetime.close()
                            self.lifetime = None
                    finally:
                        self.store.heavy.release()

    def cleanup(self, directory: Path) -> None:
        safe_directory(directory)
        if (
            directory.parent != self.store.root / "research-jobs-v1"
            or directory.name != self.active_id
        ):
            raise ValueError("study_cleanup_target")
        for name in STAGE_FILES:
            path = directory / name
            if path.exists():
                with contained_open(directory, name) as handle:
                    if os.fstat(handle.fileno()).st_nlink != 1:
                        raise ValueError("study_cleanup_link")
                path.unlink()
        directory.rmdir()

    def cancel(self, identifier: str) -> dict[str, Any]:
        with self.gate:
            job = self.detail(identifier)
            if job["state"] in {"queued", "running", "cancel_requested"}:
                try:
                    self.finish(identifier, "cancel_requested")
                except BaseException:
                    self.persistence_failed = True
                    raise
                finally:
                    if self.active_id == identifier and self.control is not None:
                        self.control.cancel()
            return self.detail(identifier)

    def close(self) -> None:
        with self.gate:
            self.stopping = True
            control, thread = self.control, self.thread
        # No ledger read/write is necessary to signal and join the actual active worker.
        try:
            if control is not None:
                control.cancel()
        finally:
            if thread is not None:
                thread.join()
