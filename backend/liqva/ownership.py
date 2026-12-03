"""One OS owner lock shared by the legacy app and historical headless command."""

from contextlib import contextmanager
from collections.abc import Iterator
import importlib
from pathlib import Path
import sqlite3
import sys
from typing import BinaryIO

from liqva.study_lifetime import LEASE, WorkerRecoveryBusy, lease


def worker_admission(root: Path) -> None:
    if not (root / LEASE).exists() and (root / "control.sqlite3").exists():
        # A pre-containment active job has no transferable proof of worker death.
        # Do not mark it interrupted or create an adoption marker on a failed attempt.
        try:
            db = sqlite3.connect(
                (root / "control.sqlite3").as_uri() + "?mode=ro", uri=True, timeout=1
            )
            try:
                if db.execute(
                    "SELECT 1 FROM sqlite_master WHERE type='table' AND name='study_jobs'"
                ).fetchone():
                    if db.execute(
                        "SELECT 1 FROM study_jobs WHERE state IN "
                        "('queued','running','cancel_requested','committing') LIMIT 1"
                    ).fetchone():
                        raise WorkerRecoveryBusy("worker_recovery_unproven")
            finally:
                db.close()
        except sqlite3.Error:
            raise WorkerRecoveryBusy("worker_recovery_unproven") from None
    # Inherited actual-child handle/flock, not PID/state, is the admission barrier.
    with lease(root):
        pass


def acquire(root: Path) -> BinaryIO:
    root.mkdir(parents=True, exist_ok=True)
    handle = (root / "writer.lock").open("a+b")
    try:
        # The byte may be locked beyond EOF. Never write through another owner's lock.
        handle.seek(0)
        if sys.platform == "win32":
            import msvcrt

            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            fcntl = importlib.import_module("fcntl")
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        worker_admission(root)
        return handle
    except BaseException:
        handle.close()
        raise


@contextmanager
def owner(root: Path) -> Iterator[None]:
    try:
        handle = acquire(root)
    except WorkerRecoveryBusy as exc:
        raise ValueError(str(exc)) from None
    except OSError:
        raise ValueError("owned_by_app_or_headless") from None
    try:
        yield
    finally:
        handle.close()
