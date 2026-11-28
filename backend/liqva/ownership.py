"""One OS owner lock shared by the legacy app and historical headless command."""

from contextlib import contextmanager
from collections.abc import Iterator
import importlib
from pathlib import Path
import sys
from typing import BinaryIO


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
        return handle
    except BaseException:
        handle.close()
        raise


@contextmanager
def owner(root: Path) -> Iterator[None]:
    try:
        handle = acquire(root)
    except OSError:
        raise ValueError("owned_by_app_or_headless") from None
    try:
        yield
    finally:
        handle.close()
