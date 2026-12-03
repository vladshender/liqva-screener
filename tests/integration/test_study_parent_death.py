"""F-01: actual owner death with a live worker, exact OS handles and IPC barriers."""

import ctypes
import json
import os
from pathlib import Path
import select
import signal
import socket
import subprocess
import sys

import pytest

from liqva.ownership import owner
from liqva.services.study_jobs import StudyJobs
from liqva.storage import Store, StorageError

ROOT = Path(__file__).resolve().parents[2]

CHILD = r"""
import ctypes, json, os, signal, socket, sys, time
from pathlib import Path
directory = Path(sys.argv[1])
channel = socket.create_connection(('127.0.0.1', int(os.environ['TEST_CHILD_PORT'])), 5)
channel.settimeout(15)
point = os.environ['TEST_DEATH_POINT']
if point == 'early':
    channel.sendall((json.dumps({'pid': os.getpid(), 'point': point})+'\n').encode())
    assert channel.recv(1) == b'G'
if len(sys.argv) > 2:
    from liqva.study_lifetime import arm_worker
    arm_worker(sys.argv[2:])
import liqva.study_worker as worker
original = worker.study
def noncooperative(*args, **kwargs):
    channel.sendall((json.dumps({'pid': os.getpid(), 'point': point, 'args': sys.argv[2:]})+'\n').encode())
    # Hold the Python GIL inside native code: a Python watcher cannot implement this boundary.
    if sys.platform == 'win32':
        native = ctypes.PyDLL('kernel32')
        native.Sleep.argtypes = [ctypes.c_ulong]
        native.Sleep(20000)
    else:
        native = ctypes.PyDLL(None)
        native.sleep.argtypes = [ctypes.c_uint]
        native.sleep(20)
    return original(*args, **kwargs)
worker.study = noncooperative
worker.execute(directory)
"""

PARENT = r"""
from contextlib import contextmanager
from pathlib import Path
import json, os, socket, sys
from threading import Event
from liqva.services import study_jobs as jobs
from liqva.storage import Store
from liqva.study_job_contract import StudyRequest
from tests.integration.test_study_jobs import FixtureReader, body
@contextmanager
def opened(root, store, control):
    yield FixtureReader(control)
jobs._open_reader_owned = opened
original = jobs.subprocess.Popen
bootstrap = Path(sys.argv[1]).read_text(encoding='utf-8')
def instrumented(command, **kwargs):
    if not isinstance(command, list) or command[2:4] not in (
        ['-m', 'liqva.study_worker'], ['-m', 'liqva.study_child']):
        return original(command, **kwargs)
    return original([command[0], '-B', '-c', bootstrap, command[4], *command[5:]], **kwargs)
jobs.subprocess.Popen = instrumented
store = Store(Path(sys.argv[2]))
service = jobs.StudyJobs(store, Path(sys.argv[2]).parent / 'market')
spawned = Event()
service.hook = lambda stage: spawned.set() if stage == 'child_started' else None
service.start('parent-death', StudyRequest(**body()))
assert spawned.wait(10)
channel = socket.create_connection(('127.0.0.1', int(os.environ['TEST_CHILD_PORT'])), 5)
channel.settimeout(12)
channel.sendall((json.dumps({'parent_pid': os.getpid(), 'child_pid': service.child.pid})+'\n').encode())
if os.environ['TEST_PARENT_DEATH'] == 'exit':
    assert channel.recv(1) == b'X'
    os._exit(75)
service.thread.join(30)
os._exit(79)
"""


class ProcessHandle:
    """Capture the specific child while the parent and child are both alive; never signal a PID."""

    def __init__(self, pid):
        if sys.platform == "win32":
            from ctypes import wintypes

            self.api = ctypes.WinDLL("kernel32", use_last_error=True)
            self.api.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
            self.api.OpenProcess.restype = wintypes.HANDLE
            self.api.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
            self.api.WaitForSingleObject.restype = wintypes.DWORD
            self.api.TerminateProcess.argtypes = [wintypes.HANDLE, wintypes.UINT]
            self.api.CloseHandle.argtypes = [wintypes.HANDLE]
            self.handle = self.api.OpenProcess(0x100001, False, pid)
            assert self.handle, ctypes.get_last_error()
        else:
            self.handle = os.pidfd_open(pid)

    def exited(self, seconds=0):
        if sys.platform == "win32":
            result = self.api.WaitForSingleObject(self.handle, int(seconds * 1000))
            assert result in (0, 258)
            return result == 0
        return bool(select.select([self.handle], [], [], seconds)[0])

    def close(self):
        diagnostic = None
        try:
            if not self.exited():
                if sys.platform == "win32":
                    if not self.api.TerminateProcess(self.handle, 91):
                        diagnostic = {
                            "operation": "TerminateProcess",
                            "last_error": ctypes.get_last_error(),
                        }
                else:
                    try:
                        signal.pidfd_send_signal(self.handle, signal.SIGKILL)
                    except OSError as exc:
                        diagnostic = {"operation": "pidfd_send_signal", "errno": exc.errno}
                assert self.exited(5), f"test-created worker did not exit: {diagnostic}"
        finally:
            if sys.platform == "win32":
                self.api.CloseHandle(self.handle)
            else:
                os.close(self.handle)
        return diagnostic


def cleanup_processes(parent, child, channels, listener, original=None):
    def reap_parent():
        try:
            if parent.poll() is None:
                parent.kill()
        finally:
            parent.wait(5)

    actions = [reap_parent]
    if child is not None:
        actions.append(child.close)
    actions.extend(connection.close for connection in channels)
    actions.append(listener.close)
    errors = []
    for action in actions:
        try:
            diagnostic = action()
            if isinstance(diagnostic, dict) and original is not None:
                original.add_note(f"Process cleanup OS diagnostic: {diagnostic}")
        except BaseException as exc:
            errors.append(exc)
    if errors:
        raise BaseExceptionGroup(
            "parent-death test cleanup failed",
            ([original] if original is not None else []) + errors,
        ) from None


def packet(channel):
    data = b""
    while not data.endswith(b"\n"):
        chunk = channel.recv(1)
        assert chunk, data
        data += chunk
        assert len(data) <= 1024
    return json.loads(data)


@pytest.mark.parametrize("point", ["live", "early"])
@pytest.mark.parametrize("death", ["kill", "exit"])
def test_parent_death_blocks_admission_until_actual_worker_exit(tmp_path, point, death):
    bootstrap = tmp_path / "child.py"
    bootstrap.write_text(CHILD, encoding="utf-8")
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(2)
    listener.settimeout(12)
    env = {
        **os.environ,
        "PYTHONPATH": os.pathsep.join([str(ROOT / "backend"), str(ROOT)]),
        "TEST_CHILD_PORT": str(listener.getsockname()[1]),
        "TEST_DEATH_POINT": point,
        "TEST_PARENT_DEATH": death,
    }
    executable = sys.executable
    if sys.platform == "win32":
        executable = sys._base_executable
        env["__PYVENV_LAUNCHER__"] = sys.executable
    parent = subprocess.Popen(
        [executable, "-B", "-c", PARENT, str(bootstrap), str(tmp_path / "owner")],
        cwd=ROOT,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    child = channel = parent_channel = None
    channels = []
    try:
        for _ in range(2):
            incoming, _ = listener.accept()
            channels.append(incoming)
            incoming.settimeout(8)
            ready = packet(incoming)
            if "parent_pid" in ready:
                parent_channel, parent_info = incoming, ready
            else:
                channel, worker_info = incoming, ready
                child = ProcessHandle(ready["pid"])
        ready = worker_info
        assert parent_info["parent_pid"] == parent.pid
        assert parent_info["child_pid"] == ready["pid"], "Popen must target the actual interpreter"
        assert not child.exited(), "barrier must hold a genuinely live worker"
        if death == "kill":
            parent.kill()
        else:
            parent_channel.sendall(b"X")
        parent.wait(5)
        # Immediate restart must not admit ANY heavy operation while that OS process lives.
        try:
            recovered = Store(tmp_path / "owner")
        except StorageError as exc:
            assert str(exc) == "worker_recovery_busy"
        else:
            try:
                assert child.exited(), "F-01: new owner/heavy admission overlaps a live old worker"
            finally:
                recovered.close()
        if point == "early":
            assert not child.exited(), "early registration barrier is still parked"
            with pytest.raises(StorageError, match="worker_recovery_busy"):
                Store(tmp_path / "owner")
            with pytest.raises(ValueError, match="worker_recovery_busy"):
                with owner(tmp_path / "owner"):
                    pass
            channel.sendall(b"G")
        assert child.exited(5), (
            f"OS containment must kill independently of kernel records/GIL: {ready}"
        )
        store = Store(tmp_path / "owner")
        service = StudyJobs(store, None)
        try:
            with store.db() as db:
                rows = db.execute("SELECT * FROM study_jobs").fetchall()
                assert len(rows) == 1 and rows[0]["state"] == "interrupted"
                assert db.execute("SELECT count(*) FROM study_runs").fetchone()[0] == 0
            assert service.thread is None
            assert store.heavy.acquire(False)
            store.heavy.release()
            assert not list((store.root / "research-jobs-v1").glob("*/output.json"))
        finally:
            service.close()
            store.close()
    finally:
        cleanup_processes(parent, child, channels, listener, original=sys.exception())


def test_legacy_active_root_blocks_before_reconciliation_or_adoption(tmp_path):
    import sqlite3
    from uuid import uuid4

    from liqva.study_lifetime import LEASE

    store = Store(tmp_path / "owner")
    service = StudyJobs(store, None)
    with store.db() as db:
        db.execute(
            "INSERT INTO study_jobs VALUES(?,?,?,'running','worker',1,1,NULL,NULL)",
            (str(uuid4()), "legacy", "{}"),
        )
    service.close()
    store.close()
    marker = store.root / LEASE
    marker.unlink()  # fixture emulates the old, uncontained pre-F01 version
    for _ in range(2):
        with pytest.raises(StorageError, match="worker_recovery_unproven"):
            Store(store.root)
        assert not marker.exists(), "a failed attempt must not accidentally adopt unsafe state"
    with sqlite3.connect(store.root / "control.sqlite3") as db:
        assert db.execute("SELECT state FROM study_jobs").fetchone()[0] == "running"


def test_spawn_handoff_failure_reaps_and_releases_lease(tmp_path, monkeypatch):
    from liqva.study_job_contract import StudyRequest
    from liqva.study_lifetime import ChildLifetime, lease
    from tests.integration.test_study_jobs import body, finished, fixture_reader

    fixture_reader(monkeypatch)
    store = Store(tmp_path / "owner")
    service = StudyJobs(store, tmp_path / "market")
    original = ChildLifetime.spawned

    def failed(_lifetime):
        raise OSError("handoff fault")

    monkeypatch.setattr(ChildLifetime, "spawned", failed)
    try:
        identifier = service.start("handoff-failed", StudyRequest(**body()))["job_id"]
        assert finished(service, identifier)["state"] == "failed"
        assert service.lifetime is None
        with lease(store.root):
            pass
        monkeypatch.setattr(ChildLifetime, "spawned", original)
        second = service.start("next", StudyRequest(**body()))["job_id"]
        assert finished(service, second)["state"] == "succeeded"
    finally:
        service.close()
        store.close()


def test_pre_f01_committed_executor_source_remains_readable(tmp_path):
    from liqva import study_history as h
    from liqva.storage import canonical
    from scripts.event_study_example import example_result

    current = h.executor_provenance(synthetic=True, input_sha256="0" * 64, bars_sha256="1" * 64)
    source = json.loads(current.source_json)
    source = {k: source[k] for k in h.EXECUTOR_V1_FILES}
    profile = json.loads(current.profile_json)
    profile["source_hashes"] = {p: h.sha(v.encode()) for p, v in source.items()}
    evidence = h.Provenance(canonical(source).encode(), canonical(profile))
    store = Store(tmp_path / "owner")
    try:
        record = h.StudyHistory(store).save(example_result(), evidence)
        before = h.StudyHistory(store).show(record["id"])
    finally:
        store.close()
    store = Store(tmp_path / "owner")
    service = StudyJobs(store, None)
    try:
        assert h.StudyHistory(store).show(record["id"]) == before
    finally:
        service.close()
        store.close()


@pytest.mark.parametrize("raw", [b"", b"unknown-worker-protocol"])
def test_uncertain_lease_version_fails_closed_before_metadata(tmp_path, raw):
    from liqva.study_lifetime import LEASE

    root = tmp_path / "owner"
    root.mkdir()
    (root / LEASE).write_bytes(raw)
    with pytest.raises(StorageError, match="worker_recovery_busy"):
        Store(root)
    assert not (root / "control.sqlite3").exists()
    assert (root / LEASE).read_bytes() == raw


def test_live_final_admission_observes_bounded_process_wait(tmp_path, monkeypatch):
    module = sys.modules[__name__]
    actual_store, actual_exited = Store, ProcessHandle.exited
    waits = []
    admissions = 0

    def observed_exit(handle, seconds=0):
        if seconds:
            waits.append(seconds)
        return actual_exited(handle, seconds)

    def observed_store(root):
        nonlocal admissions
        admissions += 1
        if admissions == 2:
            assert waits, "final admission must follow a bounded process-handle wait"
        return actual_store(root)

    monkeypatch.setattr(ProcessHandle, "exited", observed_exit)
    monkeypatch.setattr(module, "Store", observed_store)
    test_parent_death_blocks_admission_until_actual_worker_exit(tmp_path, "live", "kill")
    assert admissions == 2


@pytest.mark.parametrize(
    "initially_exited,finally_exited", [(False, True), (False, False), (True, True)]
)
def test_windows_cleanup_termination_race_uses_final_signal(
    monkeypatch, initially_exited, finally_exited
):
    from types import SimpleNamespace

    module = sys.modules[__name__]
    monkeypatch.setattr(module, "sys", SimpleNamespace(platform="win32"))
    monkeypatch.setattr(ctypes, "get_last_error", lambda: 5, raising=False)

    class Native:
        attempted = False
        closed = False
        waits = []

        def WaitForSingleObject(self, handle, milliseconds):
            self.waits.append(milliseconds)
            return 0 if initially_exited or (self.attempted and finally_exited) else 258

        def TerminateProcess(self, handle, code):
            self.attempted = True
            return False  # exits between the initial wait and TerminateProcess

        def CloseHandle(self, handle):
            self.closed = True
            return True

    child = ProcessHandle.__new__(ProcessHandle)
    child.handle, child.api = 123, Native()
    if finally_exited:
        diagnostic = child.close()
        assert diagnostic == (
            None if initially_exited else {"operation": "TerminateProcess", "last_error": 5}
        )
    else:
        with pytest.raises(AssertionError, match="TerminateProcess.*last_error.*5"):
            child.close()
    assert child.api.closed
    assert child.api.waits == ([0] if initially_exited else [0, 5000])
    assert child.api.attempted is not initially_exited


@pytest.mark.parametrize("cleanup_fails", [True, False])
def test_cleanup_preserves_original_failure_and_closes_sockets(cleanup_fails):
    from types import SimpleNamespace

    closed = []
    original = AssertionError("original admission failure")
    cleanup_error = AssertionError("worker did not exit")

    def failed_child():
        closed.append("child")
        if cleanup_fails:
            raise cleanup_error
        return {"operation": "TerminateProcess", "last_error": 5}

    parent = SimpleNamespace(poll=lambda: 0, wait=lambda timeout: closed.append("parent"))
    child = SimpleNamespace(close=failed_child)
    channel = SimpleNamespace(close=lambda: closed.append("channel"))
    listener = SimpleNamespace(close=lambda: closed.append("listener"))
    if cleanup_fails:
        with pytest.raises(ExceptionGroup) as captured:
            cleanup_processes(parent, child, [channel], listener, original=original)
        assert captured.value.exceptions == (original, cleanup_error)
    else:
        cleanup_processes(parent, child, [channel], listener, original=original)
        assert "TerminateProcess" in original.__notes__[0] and "5" in original.__notes__[0]
    assert closed == ["parent", "child", "channel", "listener"]
