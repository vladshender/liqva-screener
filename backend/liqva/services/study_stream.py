"""Parent-owned transport for the fixed offline Study fixture."""

from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass
import os
from pathlib import Path
import shutil
import stat
import subprocess
import time
from typing import Any, TypeVar
from uuid import uuid4

from liqva import study_artifact as codec
from liqva import study_stream_transport as wire
from liqva.crypto_ingest import Control
from liqva.domain.event_study import StudyProtocol
from liqva.storage import StorageError, Store
from liqva.study_fixture import MAX_TRANSPORT_BARS, transport_bars, transport_inputs
from liqva.study_history import (
    MAX_PAYLOAD,
    STREAM_DIRECTORY,
    Provenance,
    StreamPublication,
    run_id,
    sha,
)
from liqva.study_lifetime import LEASE, ChildLifetime, reap_worker, spawn_worker
from liqva.study_worker import BarFile, stage_bars
from liqva.study_job_contract import MAX_INPUT_BYTES, MAX_JOBS

MAX_STAGES = 4  # includes incomplete stages left by a crashed parent
MAX_STAGE_POOL = 128 * 1024**2
FILE_ALLOWANCE = 128 * 1024
PEAK_BYTES = sum(wire.STAGE_FILES.values()) + sum(wire.ARTIFACT_FILES.values()) + FILE_ALLOWANCE
RUN_SECONDS = 60.0
CANCEL_GRACE = 1.0
OWNER_FILES = frozenset(
    ("writer.lock", LEASE, "control.sqlite3", "control.sqlite3-wal", "control.sqlite3-shm")
)
LEGACY_STAGE_ROOT = "research-jobs-v1"
LEGACY_STAGE_FILES = {
    wire.INPUT: MAX_PAYLOAD,
    wire.BARS: MAX_INPUT_BYTES,
    "output.json": MAX_PAYLOAD,
    wire.RECEIPT: 1024,
    wire.CANCEL: 0,
}
T = TypeVar("T")


def _directory_id(path: Path) -> tuple[int, int]:
    info = codec._stage(path).lstat()
    if not stat.S_ISDIR(info.st_mode):
        raise ValueError("study_stream_stage_directory")
    return codec._file_id(info)


def _file_size(path: Path, limit: int | None, *, bounded: bool) -> int:
    if limit is None:
        raise ValueError("study_stream_stage_entry")
    info = path.lstat()
    codec._regular(info)
    if bounded and info.st_size > limit:
        raise ValueError("study_stream_stage_size")
    return info.st_size


def _stage_files(stage: Path, *, bounded: bool = True) -> tuple[list[Path], list[Path], int]:
    _directory_id(stage)
    files = []
    artifact_files: list[Path] = []
    used = 0
    with os.scandir(stage) as entries:
        for entry in entries:
            path = Path(entry.path)
            if entry.name == wire.ARTIFACT:
                _directory_id(path)
                with os.scandir(path) as outputs:
                    for output in outputs:
                        file = Path(output.path)
                        used += _file_size(
                            file, wire.ARTIFACT_FILES.get(output.name), bounded=bounded
                        )
                        artifact_files.append(file)
                continue
            used += _file_size(path, wire.STAGE_FILES.get(entry.name), bounded=bounded)
            files.append(path)
    return files, artifact_files, used


def _legacy_orphans(base: Path, check: Callable[[], None]) -> int:
    used = 0
    _directory_id(base)
    with os.scandir(base) as entries:
        for count, entry in enumerate(entries, 1):
            check()
            if count > MAX_JOBS:
                raise ValueError("study_stage_limit")
            run_id(entry.name)
            path = Path(entry.path)
            _directory_id(path)
            with os.scandir(path) as stage_files:
                for file in stage_files:
                    used += _file_size(
                        Path(file.path), LEGACY_STAGE_FILES.get(file.name), bounded=True
                    )
            used += FILE_ALLOWANCE
    return used


def _admit(
    store: Store,
    base: Path,
    check: Callable[[], None],
    publication: StreamPublication | None = None,
    *,
    native: bool = False,
) -> None:
    # Fixtures require an isolated owner. Native jobs use the ordinary Store budget.
    owner_bytes = stage_bytes = legacy_orphans = 0
    _directory_id(store.root)
    with os.scandir(store.root) as entries:
        for entry in entries:
            check()
            if entry.name == wire.STAGE_ROOT:
                _directory_id(base)
                with os.scandir(base) as stages:
                    for count, orphan in enumerate(stages, 1):
                        check()
                        if count >= MAX_STAGES:
                            raise ValueError("study_stream_stage_limit")
                        run_id(orphan.name)
                        _, _, used = _stage_files(Path(orphan.path))
                        stage_bytes += used + FILE_ALLOWANCE
                continue
            if publication is not None:
                if entry.name in {"research-v1", STREAM_DIRECTORY}:
                    # Validated and counted by the shared history inventory.
                    continue
                if entry.name == LEGACY_STAGE_ROOT:
                    legacy_orphans = _legacy_orphans(Path(entry.path), check)
                    continue
            if entry.name not in OWNER_FILES:
                if native:
                    continue
                raise ValueError("study_stream_isolated_owner_required")
            try:
                info = Path(entry.path).lstat()
            except FileNotFoundError:
                # SQLite can close its transient WAL/SHM before stat.
                if entry.name not in {"control.sqlite3-wal", "control.sqlite3-shm"}:
                    raise
                continue
            codec._regular(info)
            owner_bytes += info.st_size
    worker_pool = stage_bytes + PEAK_BYTES
    peak = PEAK_BYTES
    history_orphans = 0
    if publication is not None:
        peak += publication.peak_bytes + FILE_ALLOWANCE
        owner_bytes += publication.history_bytes + legacy_orphans
        history_orphans = publication.orphan_bytes
    if (
        worker_pool > MAX_STAGE_POOL
        or stage_bytes + peak + legacy_orphans + history_orphans > store.limits.spill_bytes
        or (not native and owner_bytes + stage_bytes + peak > store.limits.cap_bytes * 95 // 100)
    ):
        raise StorageError("disk_capacity")
    if native:
        store.admit(peak)
    elif shutil.disk_usage(store.root).free - peak < store.limits.free_floor:
        raise StorageError("disk_free_floor")


def _cleanup(base: Path, base_id: tuple[int, int], stage: Path, stage_id: tuple[int, int]) -> None:
    def check_stage() -> None:
        if _directory_id(base) != base_id or _directory_id(stage) != stage_id:
            raise ValueError("study_stream_stage_changed")

    check_stage()
    files, artifact_files, _ = _stage_files(stage, bounded=False)
    artifact = stage / wire.ARTIFACT
    try:
        artifact_id = _directory_id(artifact)
    except FileNotFoundError:
        artifact_id = None
    if artifact_id is not None:
        for path in artifact_files:
            check_stage()
            if _directory_id(artifact) != artifact_id:
                raise ValueError("study_stream_stage_changed")
            codec._regular(path.lstat())
            path.unlink()
        check_stage()
        if _directory_id(artifact) != artifact_id:
            raise ValueError("study_stream_stage_changed")
        artifact.rmdir()
    for path in files:
        check_stage()
        codec._regular(path.lstat())
        path.unlink()
    check_stage()
    stage.rmdir()


@dataclass
class VerifiedStage:
    """Borrowed by a synchronous trusted consumer under the same owner and heavy slot."""

    bars: BarFile
    input_sha256: str
    batch: int
    provenance: Provenance
    artifact_id: str
    manifest_json: bytes
    _path: Path
    _store: Store
    _check: Callable[[], None]
    _active: bool = True
    _committing: bool = False

    def check(self) -> None:
        if not self._active or self._store.writer.closed or not self._store.heavy.locked():
            raise ValueError("study_stream_stage_closed")
        if not self._committing:
            self._check()

    def page(
        self, *, limit: int = codec.MAX_PAGE_ROWS, cursor: codec.PageCursor | None = None
    ) -> codec.ArtifactPage:
        self.check()
        _, page = codec._verified_page(self._path, limit=limit, cursor=cursor, check=self.check)
        if page.artifact_id != self.artifact_id:
            raise ValueError("study_stream_artifact_changed")
        return page


def _verify_completed(
    stage: Path,
    raw: bytes,
    protocol: StudyProtocol,
    bars: BarFile,
    sources: Provenance,
    check: Callable[[], None],
    *,
    native: bool = False,
) -> dict[str, Any]:
    receipt = wire.read_bytes(stage, wire.RECEIPT, wire.MAX_RECEIPT)
    if wire.read_bytes(stage, wire.INPUT, wire.MAX_METADATA) != raw:
        raise ValueError("study_stream_input_changed")
    wire.verify_bars(stage, bars, check)
    artifact = codec.verify_artifact(stage / wire.ARTIFACT, check=check)
    if (
        artifact["protocol"] != protocol.payload()
        or artifact["protocol_id"] != protocol.protocol_id
        or artifact["input_ref_id"] != protocol.input_ref_id
    ):
        raise ValueError("study_stream_artifact_ref")
    if receipt != wire.receipt_bytes(raw, artifact):
        raise ValueError("study_stream_receipt_mismatch")
    current = (
        wire.source_evidence(native=True, fx=protocol.series.bars.fx)
        if native
        else wire.source_evidence()
    )
    if current != sources:
        raise ValueError("study_stream_source_changed")
    check()
    return artifact


def _wait(
    child: subprocess.Popen[bytes],
    stage: Path,
    check: Callable[[], None],
    stage_id: tuple[int, int],
) -> None:
    while True:
        try:
            check()
        except ValueError:
            if _directory_id(stage) != stage_id:
                raise ValueError("study_stream_stage_changed") from None
            # Exclusive sentinel creation never writes through an existing path.
            with (stage / wire.CANCEL).open("xb"):
                pass
            try:
                child.wait(timeout=CANCEL_GRACE)
            except subprocess.TimeoutExpired:
                reap_worker(child)
            raise
        try:
            code = child.wait(timeout=0.05)
            if code == wire.OUTPUT_LIMIT_EXIT:
                raise ValueError("study_result_limit")
            if code == wire.PENDING_LIMIT_EXIT:
                raise ValueError("study_pending_limit")
            if code != 0:
                raise ValueError("study_stream_child_failed")
            return
        except subprocess.TimeoutExpired:
            continue


def run_fixture(
    store: Store, control: Control, consume: Callable[[VerifiedStage], T], *, size: int, batch: int
) -> T:
    """Execute the built-in offline fixture under a caller-held isolated Store owner."""
    transport_inputs(size)
    wire.batch_size(batch)
    if store.writer.closed or not store.heavy.acquire(blocking=False):
        raise StorageError("job_busy")
    child = None

    def launched(process: "subprocess.Popen[bytes]") -> None:
        nonlocal child
        child = process

    try:
        return run_fixture_owned(store, control, consume, size=size, batch=batch, launched=launched)
    finally:
        if child is None or child.returncode is not None:
            store.heavy.release()


def run_fixture_owned(
    store: Store,
    control: Control,
    consume: Callable[[VerifiedStage], T],
    *,
    size: int,
    batch: int,
    launched: Callable[[subprocess.Popen[bytes]], None],
    publication: StreamPublication | None = None,
    expected_sources: Provenance | None = None,
    hook: Callable[[str], None] = lambda _: None,
) -> T:
    """Borrow a held reservation. The caller retains it until actual reap and cleanup."""
    protocol, request, quality = transport_inputs(size)

    def prepare(path: Path, check: Callable[[], None]) -> tuple[StudyProtocol, BarFile]:
        with closing(transport_bars(size, request, quality)) as records:
            bars = stage_bars(
                path,
                (records,),
                check,
                max_bars=MAX_TRANSPORT_BARS,
                max_bytes=wire.MAX_BARS_BYTES,
                sync=True,
            )
        if bars.count != size:
            raise ValueError("study_stream_fixture_incomplete")
        return protocol, bars

    return run_owned(
        store,
        control,
        consume,
        prepare,
        batch=batch,
        launched=launched,
        publication=publication,
        expected_sources=expected_sources,
        hook=hook,
    )


def run_owned(
    store: Store,
    control: Control,
    consume: Callable[[VerifiedStage], T],
    prepare: Callable[[Path, Callable[[], None]], tuple[StudyProtocol, BarFile]],
    *,
    batch: int,
    launched: Callable[[subprocess.Popen[bytes]], None],
    publication: StreamPublication | None = None,
    expected_sources: Provenance | None = None,
    hook: Callable[[str], None] = lambda _: None,
    native: bool = False,
    fx: bool = False,
) -> T:
    batch = wire.batch_size(batch)
    if store.writer.closed or not store.heavy.locked():
        raise StorageError("study_stream_owner_required")
    deadline = time.monotonic() + RUN_SECONDS

    def check() -> None:
        control.check()
        if time.monotonic() >= deadline:
            raise ValueError("study_stream_timeout")

    base = store.root / wire.STAGE_ROOT
    if publication is None:
        _admit(store, base, check)
    check()
    base.mkdir(exist_ok=True)
    base_id = _directory_id(base)
    stage = base / str(uuid4())
    stage.mkdir()  # only a successful exclusive mkdir owns this cleanup target
    stage_id = _directory_id(stage)
    lifetime = None
    child = None
    try:
        sources = wire.source_evidence(native=True, fx=fx) if native else wire.source_evidence()
        if expected_sources is not None and sources != expected_sources:
            raise ValueError("study_stream_source_changed")
        protocol, bars = prepare(stage / wire.BARS, check)
        raw = wire.input_bytes(protocol, bars, batch, sources, native=native)
        input_sha256 = sha(raw)
        wire.write_bytes(stage, wire.INPUT, raw)
        wire.verify_bars(stage, bars, check)
        hook("prepared")
        check()
        lifetime = ChildLifetime(store.root)
        child = spawn_worker(lifetime, stage, streamed_input_sha256=input_sha256)
        launched(child)
        hook("child_started")
        _wait(child, stage, check, stage_id)
        hook("child_exited")
        if _directory_id(base) != base_id or _directory_id(stage) != stage_id:
            raise ValueError("study_stream_stage_changed")
        _stage_files(stage)
        artifact = _verify_completed(stage, raw, protocol, bars, sources, check, native=native)
        verified = VerifiedStage(
            bars,
            input_sha256,
            batch,
            sources,
            artifact["artifact_id"],
            codec._encoded(artifact),
            stage / wire.ARTIFACT,
            store,
            check,
        )
        try:
            result = consume(verified)
            verified.check()
            return result
        finally:
            verified._active = False
    finally:
        if child is not None and child.returncode is None:
            reap_worker(child)
        try:
            _cleanup(base, base_id, stage, stage_id)
        finally:
            if lifetime is not None:
                lifetime.close()
