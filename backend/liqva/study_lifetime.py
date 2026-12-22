"""Built-in child OS containment and inherited lease for owner recovery admission."""

import ctypes
import importlib
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
from typing import Any, BinaryIO

LEASE = "research-worker.lock"
MAGIC = b"study-worker-lifetime-v1\n"


class WorkerRecoveryBusy(OSError):
    pass


def windows() -> Any:
    if sys.platform != "win32":
        raise OSError("windows_worker_api_required")
    from ctypes import wintypes as w

    api = ctypes.WinDLL("kernel32", use_last_error=True)
    signatures = {
        "CreateFileW": (
            [w.LPCWSTR, w.DWORD, w.DWORD, w.LPVOID, w.DWORD, w.DWORD, w.HANDLE],
            w.HANDLE,
        ),
        "CreateJobObjectW": ([w.LPVOID, w.LPCWSTR], w.HANDLE),
        "SetInformationJobObject": ([w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD], w.BOOL),
        "AssignProcessToJobObject": ([w.HANDLE, w.HANDLE], w.BOOL),
        "GetCurrentProcess": ([], w.HANDLE),
        "OpenProcess": ([w.DWORD, w.BOOL, w.DWORD], w.HANDLE),
        "WaitForSingleObject": ([w.HANDLE, w.DWORD], w.DWORD),
        "CloseHandle": ([w.HANDLE], w.BOOL),
    }
    for name, (args, result) in signatures.items():
        function = getattr(api, name)
        function.argtypes, function.restype = args, result
    return api


def lease(root: Path) -> BinaryIO:
    """Exclusive file handle/flock survives parent death in the inherited actual worker.

    Never unlink this inode. A fresh owner must acquire it before any Store mutation.
    """
    path = root / LEASE
    existed = path.exists()
    if path.is_symlink() or (
        sys.platform == "win32" and path.exists() and path.lstat().st_file_attributes & 0x400
    ):
        raise WorkerRecoveryBusy("worker_recovery_busy")
    try:
        if sys.platform == "win32":
            import msvcrt

            raw = windows().CreateFileW(
                str(path), 0xC0000000, 0, None, 3 if existed else 1, 0x00200000, None
            )
            if raw == ctypes.c_void_p(-1).value:
                raise OSError("worker_lease_unavailable")
            try:
                fd = msvcrt.open_osfhandle(raw, os.O_RDWR)
            except BaseException:
                windows().CloseHandle(raw)
                raise
        elif sys.platform == "linux":
            flags = os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC
            if not existed:
                flags |= os.O_CREAT | os.O_EXCL
            fd = os.open(path, flags, 0o600)
        else:
            raise OSError("unsupported_worker_platform")
        handle = os.fdopen(fd, "r+b", buffering=0)
        try:
            info = os.fstat(handle.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
                raise OSError("unsafe_worker_lease")
            if sys.platform == "linux":
                native = importlib.import_module("fcntl")
                native.flock(handle, native.LOCK_EX | native.LOCK_NB)
            raw_bytes = handle.read(len(MAGIC) + 1)
            if not existed and info.st_size == 0:
                handle.write(MAGIC)
                os.fsync(handle.fileno())
            elif raw_bytes != MAGIC:
                raise OSError("unsupported_worker_lease")
            return handle
        except BaseException:
            handle.close()
            raise
    except OSError:
        raise WorkerRecoveryBusy("worker_recovery_busy") from None


def job(api: Any) -> int:
    from ctypes import wintypes as w

    class Basic(ctypes.Structure):
        _fields_ = [
            ("process_time", ctypes.c_int64),
            ("job_time", ctypes.c_int64),
            ("flags", w.DWORD),
            ("min_working", ctypes.c_size_t),
            ("max_working", ctypes.c_size_t),
            ("active", w.DWORD),
            ("affinity", ctypes.c_size_t),
            ("priority", w.DWORD),
            ("scheduling", w.DWORD),
        ]

    class Extended(ctypes.Structure):
        _fields_ = [
            ("basic", Basic),
            ("io", ctypes.c_uint64 * 6),
            ("process_memory", ctypes.c_size_t),
            ("job_memory", ctypes.c_size_t),
            ("peak_process", ctypes.c_size_t),
            ("peak_job", ctypes.c_size_t),
        ]

    handle = api.CreateJobObjectW(None, None)
    if not handle:
        raise OSError("worker_job_create_failed")
    limits = Extended()
    limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    if not api.SetInformationJobObject(handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
        api.CloseHandle(handle)
        raise OSError("worker_job_limits_failed")
    return int(handle)


class ChildLifetime:
    """One built-in child; parent keeps resources until actual process exit, never a PID kill."""

    def __init__(self, root: Path) -> None:
        self.lease = lease(root)  # held BEFORE CreateProcess/fork, inherited atomically at spawn
        self.handles: list[int] = []
        self.fds: list[int] = []
        self.arguments: list[str] = []
        self.options: dict[str, Any] = {}
        try:
            if sys.platform == "win32":
                import msvcrt

                api = windows()
                child_job = job(api)
                self.handles.append(child_job)
                parent = api.OpenProcess(0x100000, False, os.getpid())  # exact process object
                if not parent:
                    raise OSError("worker_parent_handle_failed")
                self.handles.append(int(parent))
                lease_handle = msvcrt.get_osfhandle(self.lease.fileno())
                inherited = [lease_handle, child_job, int(parent)]
                for handle in inherited:
                    os.set_handle_inheritable(handle, True)
                info = subprocess.STARTUPINFO()
                info.lpAttributeList = {"handle_list": inherited}
                self.options = {"startupinfo": info}
                self.arguments = ["win32", *map(str, inherited)]
            else:
                reader, writer = os.pipe()
                self.fds.extend([reader, writer])
                os.set_blocking(reader, False)
                self.options = {"pass_fds": (self.lease.fileno(), reader)}
                self.arguments = ["linux", str(self.lease.fileno()), str(reader)]
        except BaseException:
            self.close()
            raise

    def spawned(self) -> None:
        if sys.platform == "win32":
            import msvcrt

            for handle in [msvcrt.get_osfhandle(self.lease.fileno()), *self.handles]:
                os.set_handle_inheritable(handle, False)
        # The parent's Linux pipe writer is intentionally retained until worker exit/death.

    def close(self) -> None:
        try:
            if sys.platform == "win32":
                for handle in self.handles:
                    windows().CloseHandle(handle)
                self.handles.clear()
            for fd in self.fds:
                os.close(fd)
            self.fds.clear()
        finally:
            self.lease.close()


def reap_worker(child: subprocess.Popen[bytes]) -> None:
    try:
        if child.poll() is None:
            child.kill()
    finally:
        child.wait()


def spawn_worker(
    lifetime: ChildLifetime,
    directory: Path,
    *,
    streamed_input_sha256: str | None = None,
    hypothesis: bool = False,
) -> subprocess.Popen[bytes]:
    backend = str(Path(__file__).resolve().parents[1])
    environment = {**os.environ, "PYTHONPATH": backend}
    executable = sys.executable
    if sys.platform == "win32":
        # Bypass CPython's venv redirector so Popen tracks the actual worker.
        base = getattr(sys, "_base_executable", None)
        if not isinstance(base, str):
            raise RuntimeError("actual_worker_interpreter_required")
        executable = base
        environment["__PYVENV_LAUNCHER__"] = sys.executable
    # Keep the streamed imports on the retained source files in the trusted checkout.
    # -B disables cache writes into this fresh stage and -P excludes the stage from sys.path.
    streamed = streamed_input_sha256 is not None
    flags = (
        ["-P", "-s", "-X", "pycache_prefix=" + str(directory / ".pycache")]
        if streamed or hypothesis
        else []
    )
    mode = ["--streamed-v1"] if streamed else []
    binding = [streamed_input_sha256] if streamed_input_sha256 is not None else []
    child = subprocess.Popen(
        [
            executable,
            "-B",
            *flags,
            "-m",
            "liqva.hypothesis_child" if hypothesis else "liqva.study_child",
            *mode,
            str(directory),
            *binding,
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
    try:
        lifetime.spawned()
    except BaseException:
        reap_worker(child)
        raise
    return child


def arm_worker(arguments: list[str]) -> None:
    """Before any kernel/imported worker code. Lease remains open until OS process exit."""
    if sys.platform == "win32" and len(arguments) == 4 and arguments[0] == "win32":
        _, _lease, child_job, parent = arguments
        api = windows()
        try:
            if not api.AssignProcessToJobObject(int(child_job), api.GetCurrentProcess()):
                raise OSError("worker_job_assign_failed")
            if api.WaitForSingleObject(int(parent), 0) != 258:
                os._exit(74)
        finally:
            # After registration ONLY the parent retains a job handle. Parent death closes
            # the last handle and the kernel kills this process, even with the GIL held.
            api.CloseHandle(int(child_job))
            api.CloseHandle(int(parent))
    elif sys.platform == "linux" and len(arguments) == 3 and arguments[0] == "linux":
        _, _lease, parent_pipe = arguments
        native = ctypes.CDLL(None, use_errno=True)
        native.prctl.argtypes = [
            ctypes.c_int,
            ctypes.c_ulong,
            ctypes.c_ulong,
            ctypes.c_ulong,
            ctypes.c_ulong,
        ]
        native.prctl.restype = ctypes.c_int
        if native.prctl(1, signal.SIGKILL, 0, 0, 0) != 0:  # PR_SET_PDEATHSIG
            raise OSError("worker_parent_death_signal_failed")
        try:
            if os.read(int(parent_pipe), 1) == b"":
                os._exit(74)  # parent died before registration; exact inherited pipe, no PID
        except BlockingIOError:
            pass
        os.close(int(parent_pipe))
    else:
        raise ValueError("worker_lifetime_arguments_required")
