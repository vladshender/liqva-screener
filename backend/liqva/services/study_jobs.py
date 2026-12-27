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
from threading import Event, Lock, Thread, Timer
import time
from typing import Any
from uuid import uuid4

from liqva.crypto_ingest import Control, safe_directory
from liqva import study_stream_transport as wire
from liqva.services import study_stream as transport
from liqva.domain.completed_bars import NATIVE_QUALITY, QualityPolicy
from liqva.domain.dataset_ref import DatasetRef
from liqva.domain.event_study import StudyProtocol
from liqva.domain.v2 import TimeRange, digest
from liqva.ingest import contained_open
from liqva.observability import event
from liqva.sdk import ResearchReader, _open_reader_owned
from liqva.storage import Store, StorageError, canonical
from liqva.study_history import (
    StudyHistory,
    MAX_PAYLOAD,
    Provenance,
    StreamPublication,
    admit_stream_publication,
    executor_provenance,
    sha,
    verify_job_manifest,
    _output,
)
from liqva.study_job_contract import (
    JOB_DDL as DDL,
    StudyRequest,
    StreamJob,
    NativeStreamJob,
    NativeStudyRequest,
    StreamRequest,
    MAX_NATIVE_BARS,
    checked_job,
    streamed_links,
    ACTIVE as ACTIVE,
    TERMINAL as TERMINAL,
    JOB_RETENTION_US,
    MAX_JOBS,
    PRUNABLE_JOBS,
    MAX_JOB_BODY,
    MAX_BARS,
    MAX_INPUT_BYTES,
    INPUT_VERSION,
)
from liqva.study_lifetime import ChildLifetime, spawn_worker
from liqva.study_worker import BarFile, stage_bars
from liqva.source_evidence import synthetic_dataset

CHILD_SECONDS = 60.0
CANCEL_GRACE = 1.0
STAGE_FILES = transport.LEGACY_STAGE_FILES.keys()
JOB_ROWS = (
    "SELECT j.id,j.state,j.stage,j.created_us,j.updated_us,j.error,j.run_id,"
    " CASE WHEN length(CAST(j.body_json AS BLOB)) <= ? THEN j.body_json END AS body_json,"
    " r.format AS run_format,r.manifest_sha256 AS run_manifest"
    " FROM study_jobs j LEFT JOIN study_runs r ON r.id=j.run_id"
)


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
            for identifier, link in streamed_links(db).items():
                verify_job_manifest(store.root, identifier, link)
            db.execute(
                "UPDATE study_jobs SET state='interrupted',stage='interrupted',"
                "error='process_interrupted',updated_us=? WHERE state IN "
                "('queued','running','cancel_requested','committing')",
                (now(),),
            )

    @staticmethod
    def _ensure_slot(db: sqlite3.Connection) -> None:
        if db.execute("SELECT count(*) FROM study_jobs").fetchone()[0] < MAX_JOBS:
            return
        # Only when full: idempotency replay of old keys survives as long as possible.
        db.execute("DELETE " + PRUNABLE_JOBS, (now() - JOB_RETENTION_US,))
        if db.execute("SELECT count(*) FROM study_jobs").fetchone()[0] >= MAX_JOBS:
            raise StorageError("study_job_limit")

    def capacity(self) -> dict[str, Any]:
        """LQA-03 option D: what is used, what a full ledger may drop, and the limits."""
        from liqva.study_history import MAX_RUNS

        with self.store.db() as db:
            jobs = db.execute("SELECT count(*) FROM study_jobs").fetchone()[0]
            prunable = db.execute(
                "SELECT count(*) " + PRUNABLE_JOBS, (now() - JOB_RETENTION_US,)
            ).fetchone()[0]
            runs = db.execute("SELECT count(*) FROM study_runs").fetchone()[0]
        return {
            "jobs": {"used": str(jobs), "limit": str(MAX_JOBS), "prunable": str(prunable)},
            "runs": {"used": str(runs), "limit": str(MAX_RUNS)},
            "retention_days": str(JOB_RETENTION_US // 86_400_000_000),
        }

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

    def _mode(self, row: sqlite3.Row) -> StreamRequest | None:
        request = checked_job(
            row["body_json"],
            row["state"],
            row["stage"],
            row["error"],
            row["run_id"],
            row["run_format"],
        )
        if request is not None and row["run_id"] is not None:
            verify_job_manifest(
                self.store.root, row["run_id"], (row["id"], request, row["run_manifest"])
            )
        return request

    def _detail(self, identifier: str, *, streamed: bool) -> dict[str, Any]:
        try:
            with self.store.db() as db:
                row = db.execute(JOB_ROWS + " WHERE j.id=?", (MAX_JOB_BODY, identifier)).fetchone()
                mode = self._mode(row) if row is not None else None
                if row is None or (mode is not None) != streamed:
                    raise StorageError("not_found")
                return self._job_payload(row, mode)
        except (sqlite3.Error, ValueError):
            self.persistence_failed = True
            raise StorageError("study_ledger_unavailable") from None

    def _job_payload(self, row: sqlite3.Row, mode: StreamRequest | None) -> dict[str, Any]:
        payload = self.payload(dict(row))
        if mode is not None:
            payload["mode"] = "native" if isinstance(mode, NativeStreamJob) else "synthetic"
        return payload

    def detail(self, identifier: str) -> dict[str, Any]:
        return self._detail(identifier, streamed=False)

    def detail_streamed(self, identifier: str) -> dict[str, Any]:
        return self._detail(identifier, streamed=True)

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
    def _ref(reader: ResearchReader, body: StudyRequest | NativeStudyRequest) -> DatasetRef:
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

    def _inspect_native(
        self, body: NativeStudyRequest, control: Control
    ) -> tuple[dict[str, Any], StudyProtocol | None]:
        if body.fx:
            return self._inspect_fx(body, control)
        if self.native_root is None:
            return {"available": False, "reason": "native_store_unconfigured"}, None
        request = body.bar_request()
        try:
            with self._reader(control) as reader:
                ref = self._ref(reader, body)
                if synthetic_dataset(asdict(ref)):
                    return {"available": False, "reason": "native_provider_source_required"}, None
                proof = reader.source_evidence(ref, request.range)
                if proof is None:
                    return {"available": False, "reason": "native_coverage_unknown"}, None
                if synthetic_dataset(asdict(proof.effective_ref(ref))):
                    return {"available": False, "reason": "native_provider_source_required"}, None
                if proof.quality.at(request.range.start_us, request.range.end_us)[0] != "complete":
                    return {"available": False, "reason": "native_coverage_unknown"}, None
                if body.quality_sha256 is not None and body.quality_sha256 != proof.quality_sha256:
                    return {"available": False, "reason": "native_evidence_changed"}, None
                protocol = body.protocol(proof.effective_ref(ref), proof.quality)
                return {
                    "available": True,
                    "reason": None,
                    "quality_sha256": proof.quality_sha256,
                    "quality_scope": "published-source-complete",
                    "source_record_sha256": proof.record_sha256,
                    "protocol_id": protocol.protocol_id,
                    "input_ref_id": protocol.input_ref_id,
                }, protocol
        except (ValueError, OSError, sqlite3.Error) as exc:
            control.check()
            reason = str(exc)
            if reason not in {"qualified_source_row_limit", "qualified_source_byte_limit"}:
                reason = "native_revision_unavailable"
            return {"available": False, "reason": reason}, None

    @property
    def fx_root(self) -> Path:
        return self.store.root / "fx-m1"

    def _inspect_fx(
        self, body: NativeStudyRequest, control: Control
    ) -> tuple[dict[str, Any], StudyProtocol | None]:
        from liqva import fx_study, hypothesis_trials as trials
        from liqva.fx_m1 import NO_VOLUME

        if trials.reserved(body.bounds.end_us):
            return {
                "available": False,
                "reason": "reserved_period",
                "message": trials.reserved_message(),
            }, None
        try:
            prepared = fx_study.prepare(self.fx_root, body, control.check)
        except fx_study.CoverageError as exc:
            return {"available": False, "reason": str(exc), "message": exc.message}, None
        except (ValueError, OSError, sqlite3.Error) as exc:
            control.check()
            if str(exc) == NO_VOLUME:
                return {
                    "available": False,
                    "reason": NO_VOLUME,
                    "message": "Для котирувань FX немає даних про обсяг угод.",
                }, None
            return {
                "available": False,
                "reason": "fx_m1_revision_unavailable",
                "message": "Ця ревізія даних FX недоступна.",
            }, None
        if body.quality_sha256 not in (None, prepared.quality_sha256):
            return {
                "available": False,
                "reason": "native_evidence_changed",
                "message": "Дані змінилися. Перевірте вибраний період ще раз.",
            }, None
        return {
            "available": True,
            "reason": None,
            "quality_scope": "fx-session-bar-coverage",
            "availability": "fx-completed-bars-with-release-lag",
            "quality_sha256": prepared.quality_sha256,
            "protocol_id": prepared.protocol.protocol_id,
            "input_ref_id": prepared.protocol.input_ref_id,
            "fx_evidence": prepared.evidence,
        }, prepared.protocol

    def preflight_native(self, body: NativeStudyRequest) -> dict[str, Any]:
        if not self.store.heavy.acquire(blocking=False):
            raise StorageError("job_busy")
        try:
            result, _ = self._inspect_native(body, Control())
            return result
        finally:
            self.store.heavy.release()

    def start_native(self, key: str, body: NativeStudyRequest) -> dict[str, Any]:
        return self._start(key, body)

    def start(self, key: str, body: StudyRequest) -> dict[str, Any]:
        raw = canonical(body.model_dump(exclude_unset=True))
        return self._start(key, StudyRequest.model_validate_json(raw))

    def start_streamed_fixture(self, key: str, *, size: int, batch: int) -> dict[str, Any]:
        """Trusted offline entry point. Fixture and all source identities come from the server."""
        from liqva.study_fixture import transport_inputs

        if self.native_root is not None:
            raise StorageError("study_stream_isolated_owner_required")
        transport_inputs(size)
        wire.batch_size(batch)
        return self._start(key, (size, batch))

    def _start(
        self, key: str, body: StudyRequest | NativeStudyRequest | tuple[int, int]
    ) -> dict[str, Any]:
        if re.fullmatch(r"[!-~]{1,128}", key) is None:
            raise StorageError("invalid_parameters")
        native = isinstance(body, NativeStudyRequest)
        streamed = native or isinstance(body, tuple)
        with self.gate:
            try:
                with self.store.db() as db:
                    row = db.execute(
                        JOB_ROWS + " WHERE j.request_key=?", (MAX_JOB_BODY, key)
                    ).fetchone()
                    if row:
                        previous = self._mode(row)
                        if isinstance(body, tuple):
                            matches = (
                                isinstance(previous, StreamJob)
                                and (previous.size, previous.batch) == body
                            )
                        elif native:
                            matches = isinstance(previous, NativeStreamJob) and (
                                previous.study.model_dump(exclude_unset=True)
                                == body.model_dump(exclude_unset=True)
                            )
                        else:
                            matches = previous is None and row["body_json"] == canonical(
                                body.model_dump(exclude_unset=True)
                            )
                        if not matches:
                            raise StorageError("idempotency_conflict")
                        return self._job_payload(row, previous)
                    self._ensure_slot(db)
            except (sqlite3.Error, ValueError):
                self.persistence_failed = True
                raise StorageError("study_ledger_unavailable") from None
            if self.stopping or self.persistence_failed:
                raise StorageError("study_ledger_unavailable")
            if not self.store.heavy.acquire(blocking=False):
                raise StorageError("job_busy")
            launched = False
            try:
                control = Control()
                identifier = str(uuid4())
                if streamed:
                    request: StreamRequest
                    if isinstance(body, NativeStudyRequest):
                        inspected, protocol = self._inspect_native(body, control)
                        if protocol is None or body.quality_sha256 != inspected["quality_sha256"]:
                            if body.fx and inspected.get("message"):
                                from liqva import fx_study

                                raise fx_study.StartError(inspected["reason"], inspected["message"])
                            raise StorageError("study_unavailable")
                        sources = wire.source_evidence(native=True, fx=body.fx)
                        request = NativeStreamJob(
                            body,
                            protocol.protocol_id,
                            protocol.input_ref_id,
                            sha(sources.source_json),
                        )
                    else:
                        assert isinstance(body, tuple)
                        sources = wire.source_evidence()
                        request = StreamJob.prepare(*body, sha(sources.source_json))
                    try:
                        publication = admit_stream_publication(self.store, native=native)
                        transport._admit(
                            self.store,
                            self.store.root / wire.STAGE_ROOT,
                            control.check,
                            publication,
                            native=native,
                        )
                    except ValueError:
                        if not native:
                            raise
                        raise StorageError("study_unavailable") from None
                    frozen = canonical(request.payload())
                    if len(frozen.encode()) > MAX_JOB_BODY:
                        raise StorageError("invalid_parameters")
                    thread = Thread(
                        target=self._run_streamed,
                        args=(identifier, request, frozen, control, sources, publication),
                        name="research-study",
                        daemon=False,
                    )
                else:
                    assert isinstance(body, StudyRequest)
                    inspected = self._inspect(body, control)
                    if (
                        not inspected["available"]
                        or inspected.get("quality_sha256") != body.quality_sha256
                    ):
                        raise StorageError("study_unavailable")
                    self.store.admit(MAX_INPUT_BYTES + 4 * MAX_PAYLOAD)
                    frozen = canonical(body.model_dump(exclude_unset=True))
                    thread = Thread(
                        target=self.run,
                        args=(identifier, body, control),
                        name="research-study",
                        daemon=False,
                    )
                if self.thread is not None:
                    self.thread.join()
                with self.store.db() as db:
                    db.execute(
                        "INSERT INTO study_jobs VALUES(?,?,?,'queued','queued',?,?,NULL,NULL)",
                        (identifier, key, frozen, now(), now()),
                    )
                self.active_id, self.control, self.thread = identifier, control, thread
                try:
                    thread.start()
                except BaseException:
                    self.finish(identifier, "failed", "child_start_failed")
                    self.thread = None
                    raise
                launched = True
                return (self.detail_streamed if streamed else self.detail)(identifier)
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
        request = body.bar_request()
        with self._reader(control) as reader:
            ref = self._ref(reader, body)
            stream = reader.iter_bars(ref, request, quality_policy=NATIVE_QUALITY)
            # Legacy synthetic adapters retain their explicit fixture policy and refs.
            quality = getattr(stream, "quality", QualityPolicy(NATIVE_QUALITY))
            effective_ref = getattr(stream, "effective_ref", ref)
            bound = getattr(stream, "source_admission", None)
            if (bound["quality_sha256"] if bound else None) != body.quality_sha256:
                raise ValueError("study_evidence_changed")
            if bound and bound["range"] != {"start_us": body.start_us, "end_us": body.end_us}:
                raise ValueError("study_evidence_changed")
            protocol = body.protocol(effective_ref, quality)
            stage_bars(
                directory / "bars.jsonl",
                stream,
                control.check,
                max_bars=MAX_BARS,
                max_bytes=MAX_INPUT_BYTES,
            )
            if stream.status != "complete":
                raise ValueError("study_input_incomplete")
        # SDK context closes all DuckDB/stream handles here, while heavy stays held.
        with (directory / "bars.jsonl").open("rb") as handle:
            checksum = hashlib.file_digest(handle, "sha256").hexdigest()
        metadata = {
            "version": INPUT_VERSION,
            "protocol": protocol.payload(),
            "bars_sha256": checksum,
        }
        raw = canonical(metadata).encode()
        if len(raw) > MAX_PAYLOAD:
            raise ValueError("study_metadata_limit")
        (directory / "input.json").write_bytes(raw)
        return protocol

    def spawn(self, directory: Path) -> subprocess.Popen[bytes]:
        lifetime = ChildLifetime(self.store.root)
        self.lifetime = lifetime
        try:
            return spawn_worker(lifetime, directory)
        except BaseException:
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
            output["protocol"] != protocol.payload()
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
                self._publish_job(
                    db, identifier, run_id, canonical(body.model_dump(exclude_unset=True))
                )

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

    @staticmethod
    def _publish_job(db: sqlite3.Connection, identifier: str, run_id: str, frozen: str) -> None:
        changed = db.execute(
            "UPDATE study_jobs SET state='succeeded',stage='succeeded',"
            "run_id=?,error=NULL,updated_us=? WHERE id=? AND state='committing' AND body_json=?",
            (run_id, now(), identifier, frozen),
        ).rowcount
        if changed != 1:
            raise ValueError("study_job_commit_conflict")

    def _prepare_native(
        self, request: NativeStreamJob, control: Control, path: Path, check: Callable[[], None]
    ) -> tuple[StudyProtocol, BarFile]:
        body = request.study
        if body.fx:
            from liqva import fx_study

            prepared = fx_study.prepare(self.fx_root, body, check)
            protocol = prepared.protocol
            if (
                prepared.quality_sha256 != body.quality_sha256
                or protocol.protocol_id != request.protocol_id
                or protocol.input_ref_id != request.input_ref_id
            ):
                raise ValueError("study_evidence_changed")
            bars = stage_bars(
                path,
                (prepared.bars,),
                check,
                max_bars=MAX_NATIVE_BARS,
                max_bytes=wire.MAX_BARS_BYTES,
                sync=True,
            )
            if bars.count != request.size:
                raise ValueError("study_input_incomplete")
            return protocol, bars
        bar_request = body.bar_request()
        with self._reader(control) as reader:
            ref = self._ref(reader, body)
            stream = reader.iter_bars(
                ref, bar_request, quality_policy=NATIVE_QUALITY, batch_rows=request.batch
            )
            bound = stream.source_admission
            protocol = body.protocol(stream.effective_ref, stream.quality)
            if (
                bound is None
                or bound["quality_sha256"] != body.quality_sha256
                or synthetic_dataset(asdict(stream.effective_ref))
                or protocol.protocol_id != request.protocol_id
                or protocol.input_ref_id != request.input_ref_id
            ):
                raise ValueError("study_evidence_changed")
            bars = stage_bars(
                path,
                stream,
                check,
                max_bars=MAX_NATIVE_BARS,
                max_bytes=wire.MAX_BARS_BYTES,
                sync=True,
            )
            if stream.status != "complete" or bars.count != request.size:
                raise ValueError("study_input_incomplete")
        return protocol, bars

    def _run_streamed(
        self,
        identifier: str,
        request: StreamRequest,
        frozen: str,
        control: Control,
        sources: Provenance,
        publication: StreamPublication,
    ) -> None:
        self.child = None
        committing = False
        native = isinstance(request, NativeStreamJob)
        fx = isinstance(request, NativeStreamJob) and request.study.fx
        timed_out = Event()

        def deadline() -> None:
            timed_out.set()
            control.cancel()

        timer = Timer(transport.RUN_SECONDS, deadline) if native else None
        if timer is not None:
            timer.start()

        def launched(process: "subprocess.Popen[bytes]") -> None:
            self.child = process
            self.progress(identifier, "worker")

        def worker_hook(point: str) -> None:
            if point == "child_exited":
                self.progress(identifier, "validating")
            self.hook(point)

        def consume(stage: transport.VerifiedStage) -> None:
            def begin_commit() -> None:
                nonlocal committing
                if isinstance(request, NativeStreamJob):
                    _, current = self._inspect_native(request.study, control)
                    if current is None or current.protocol_id != request.protocol_id:
                        raise ValueError("study_evidence_changed")
                source_now = (
                    wire.source_evidence(native=True, fx=fx) if native else wire.source_evidence()
                )
                if source_now != sources:
                    raise ValueError("study_stream_source_changed")
                with self.gate:
                    stage.check()
                    with self.store.db() as db:
                        changed = db.execute(
                            "UPDATE study_jobs SET state='committing',stage='committing',"
                            "updated_us=? WHERE id=? AND state='running' AND body_json=?",
                            (now(), identifier, frozen),
                        ).rowcount
                        if changed != 1:
                            raise ValueError("study_job_commit_conflict")
                    committing = stage._committing = True
                    if timer is not None:
                        timer.cancel()
                self.hook("committing")

            def publish(db: sqlite3.Connection, run_id: str) -> None:
                self._publish_job(db, identifier, run_id, frozen)

            StudyHistory(self.store)._save_transport_owned(
                stage, publication, identifier, request, self.hook, begin_commit, publish
            )

        try:
            with self.gate:
                control.check()
                self.finish(identifier, "running")
            self.progress(identifier, "preparing")
            self.hook("preparing")
            if isinstance(request, NativeStreamJob):
                transport.run_owned(
                    self.store,
                    control,
                    consume,
                    lambda path, check: self._prepare_native(request, control, path, check),
                    batch=request.batch,
                    launched=launched,
                    publication=publication,
                    expected_sources=sources,
                    hook=worker_hook,
                    native=True,
                    fx=fx,
                )
            else:
                transport.run_fixture_owned(
                    self.store,
                    control,
                    consume,
                    size=request.size,
                    batch=request.batch,
                    launched=launched,
                    publication=publication,
                    expected_sources=sources,
                    hook=worker_hook,
                )
        except BaseException as exc:
            cancelled = control.is_cancelled() and not timed_out.is_set() and not committing
            reason = (
                "cancelled"
                if cancelled
                else "study_timeout"
                if timed_out.is_set() or str(exc) == "study_stream_timeout"
                else "study_child_crashed"
                if str(exc) == "study_stream_child_failed"
                else "study_publication_failed"
                if committing
                else "study_evidence_changed"
                if str(exc)
                in {"study_evidence_changed", "study_stream_source_changed", "revision_conflict"}
                else str(exc)
                if str(exc) in {"study_input_limit", "study_result_limit", "study_pending_limit"}
                else "study_validation_failed"
            )
            event("study_failed", stage="worker", operation_id=identifier, error=exc, reason=reason)
            try:
                if self.detail_streamed(identifier)["state"] != "succeeded":
                    self.finish(identifier, "cancelled" if cancelled else "failed", reason)
            except BaseException as ledger_error:
                self.persistence_failed = True
                event("study_failed", stage="persist", operation_id=identifier, error=ledger_error)
        finally:
            if timer is not None:
                timer.cancel()
                timer.join()
            if self.child is None or self.child.returncode is not None:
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
        return self._cancel(identifier, streamed=False)

    def cancel_streamed(self, identifier: str) -> dict[str, Any]:
        return self._cancel(identifier, streamed=True)

    def _cancel(self, identifier: str, *, streamed: bool) -> dict[str, Any]:
        with self.gate:
            detail = self.detail_streamed if streamed else self.detail
            job = detail(identifier)
            if job["state"] in {"queued", "running", "cancel_requested"}:
                try:
                    self.finish(identifier, "cancel_requested")
                except BaseException:
                    self.persistence_failed = True
                    raise
                finally:
                    if self.active_id == identifier and self.control is not None:
                        self.control.cancel()
            return detail(identifier)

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
