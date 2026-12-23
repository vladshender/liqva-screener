"""MT5 minute bars from one operator folder: the list of its files and one import at a time.

`fx_m1.ingest` alone writes, a file whole or not at all. An import does not take the heavy
slot: the store only appends and a calculation reads the revision its request names, so a run
that has started ends with the same result.
"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
from dataclasses import dataclass
from datetime import datetime
import hashlib
import os
from pathlib import Path
import re
import shutil
import sqlite3
import stat
from threading import Lock, Thread
from typing import Any
from uuid import uuid4

from liqva import fx_m1
from liqva.crypto_ingest import safe_directory
from liqva.domain.v2 import FX
from liqva.hypothesis_trials import RESERVED
from liqva.ingest import contained_open
from liqva.observability import event
from liqva.storage import Store, StorageError, canonical

NAME = re.compile(r"(.+)_M1_([0-9]{12})_([0-9]{12})\.csv", re.ASCII | re.IGNORECASE)
ROW_DATE = re.compile(rb"(?:^|\n)([0-9]{4})\.([0-9]{2})\.([0-9]{2})\t")
CODE = re.compile(r"[a-z][a-z0-9_]{0,63}", re.ASCII)
ROW_ERRORS = {"mt5_row_invalid", "mt5_time_invalid", "mt5_bar_invalid", "mt5_time_order"}
RESERVED_DAYS = tuple(f"{fx_m1._utc(v):%Y%m%d}" for v in (RESERVED.start_us, RESERVED.end_us))
CHUNK = 1024**2
READERS = 4
GROWTH = 4  # Free space asked for a file: its bars, their journal and the temporary copy.
COUNTS = ("added_rows", "overlap_rows", "closed_rows", "volume_rows", "source_rows")
IDENTITIES = ("series_id", "revision_id", "manifest_sha256")


@dataclass(frozen=True)
class Entry:
    """One .csv of the folder; `reason` says why it cannot be imported."""

    name: str
    size: int
    reason: str | None = None
    symbol: str | None = None
    start: str | None = None  # Server time, as the file name gives it.
    end: str | None = None
    sha256: str | None = None
    reserved: bool = False

    @property
    def file_id(self) -> str | None:
        """Names these bytes under this name, so a changed file is another file."""
        if self.sha256 is None:
            return None
        return hashlib.sha256(canonical([self.name, self.sha256]).encode()).hexdigest()


@dataclass
class Row:
    entry: Entry
    state: str = "waiting"
    result: dict[str, Any] | None = None
    error: dict[str, Any] | None = None


@dataclass
class Job:
    id: str
    key: str
    server: str
    file_ids: list[str]
    rows: list[Row]
    state: str = "running"


class FileError(ValueError):
    """The file itself is no longer what the list showed, or cannot be read."""


def _linked(info: os.stat_result) -> bool:
    return (
        stat.S_ISLNK(info.st_mode)
        or bool(getattr(info, "st_file_attributes", 0) & 0x400)
        or (stat.S_ISREG(info.st_mode) and info.st_nlink != 1)
    )


def _failure(exc: Exception) -> dict[str, Any]:
    """A code with the row or the minute it names; never a message, which may hold a path."""
    if isinstance(exc, (OSError, sqlite3.Error)):
        return {"code": "fx_m1_store_unavailable", "row": None, "time_us": None}
    code, _, rest = str(exc).partition(":")
    place = rest.partition(":")[0]
    if not isinstance(exc, (ValueError, StorageError)) or CODE.fullmatch(code) is None:
        event("fx_failed", stage="ingest", error=exc)
        code = place = "internal_error"
    return {
        "code": code,
        "row": int(place) if code in ROW_ERRORS and place.isdigit() else None,
        "time_us": place if code == "fx_m1_quotes_in_closed_session" and place.isdigit() else None,
    }


class FxM1Import:
    def __init__(self, store: Store, inbox: Path | None) -> None:
        self.store = store
        self.inbox = inbox
        self.root = store.root / "fx-m1"
        self.staging = safe_directory(store.root / "fx-m1-import")
        # A copy left by a process that was killed; nothing refers to it.
        shutil.rmtree(self.staging, ignore_errors=True)
        self.gate = Lock()  # One start at a time.
        self.scan = Lock()
        self.lock = Lock()  # The fields of the job.
        self.known: dict[str, tuple[tuple[int, ...], str, tuple[str, ...]]] = {}
        self.job: Job | None = None
        self.thread: Thread | None = None
        self.stop = self.closed = False

    # ---- the folder

    def entries(self) -> list[Entry]:
        """Every .csv at the top of the folder; a folder that cannot be listed is an error."""
        if self.inbox is None:
            raise StorageError("mt5_inbox_unconfigured")
        with self.scan:
            try:
                if not self.inbox.is_absolute():
                    raise NotADirectoryError
                with os.scandir(self.inbox) as found:
                    names = sorted(e.name for e in found if e.name.lower().endswith(".csv"))
            except OSError:
                raise StorageError("mt5_inbox_unavailable") from None
            self.known = {name: self.known[name] for name in names if name in self.known}
            with ThreadPoolExecutor(READERS) as pool:
                return [entry for entry in pool.map(self._entry, names) if entry]

    def _entry(self, name: str) -> Entry | None:
        assert self.inbox is not None
        try:
            info = os.lstat(self.inbox / name)
        except FileNotFoundError:  # Taken away since the folder was listed.
            return None
        except OSError:
            return Entry(_shown(name), 0, "unreadable")
        linked = _linked(info)
        if not linked and not stat.S_ISREG(info.st_mode):
            return None

        def refused(reason: str) -> Entry:
            return Entry(_shown(name), info.st_size, reason)

        match = NAME.fullmatch(name)
        if linked:
            return refused("link")
        if info.st_size > fx_m1.MAX_FILE:
            return refused("size")
        if match is None:
            return refused("name")
        symbol, first, last = match.groups()
        try:
            start, end = (datetime.strptime(value, "%Y%m%d%H%M") for value in (first, last))
        except ValueError:
            return refused("name")
        if start > end:
            return refused("name")
        if symbol not in FX:
            return refused("symbol")
        try:
            sha256, days = self._digest(name, info)
        except (OSError, ValueError):
            return refused("unreadable")
        # The name can be changed by hand, so the first and the last row count too.
        days = (first[:8], last[:8], *days)
        return Entry(
            name,
            info.st_size,
            None,
            symbol,
            start.isoformat(timespec="minutes"),
            end.isoformat(timespec="minutes"),
            sha256,
            min(days) < RESERVED_DAYS[1] and max(days) >= RESERVED_DAYS[0],
        )

    def _digest(self, name: str, info: os.stat_result) -> tuple[str, tuple[str, ...]]:
        """SHA-256 and the days of the edge rows; an unchanged file is not read again.

        Only the list trusts size and time stamps: an import checks the bytes it stores.
        """
        assert self.inbox is not None
        stamp = (info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_ino)
        cached = self.known.get(name)
        if cached and cached[0] == stamp:
            return cached[1:]
        checksum, size, head, tail = hashlib.sha256(), 0, b"", b""
        with contained_open(self.inbox, name) as handle:
            while block := handle.read(CHUNK):
                size += len(block)
                if size > fx_m1.MAX_FILE:
                    raise ValueError("mt5_file_limit")
                checksum.update(block)
                head = head or block
                tail = (tail + block)[-4096:]
        edges = [*ROW_DATE.findall(head)[:1], *ROW_DATE.findall(tail)[-1:]]
        days = tuple(b"".join(parts).decode() for parts in edges)
        self.known[name] = stamp, checksum.hexdigest(), days
        return checksum.hexdigest(), days

    def listing(self) -> dict[str, Any]:
        """The folder without its path, and for which servers each file is already loaded."""
        servers = sorted(fx_m1.SERVERS)
        try:
            entries, folder = self.entries(), "ready"
        except StorageError as exc:
            entries, folder = [], str(exc).removeprefix("mt5_inbox_")
        loaded = self._loaded()

        def known(entry: Entry) -> list[str]:
            if entry.symbol is None:
                return []
            series = {s: fx_m1.Profile.mt5(entry.symbol, s).series_id for s in servers}
            return [s for s in servers if (series[s], entry.sha256) in loaded]

        return {
            "folder": folder,
            "servers": servers,
            "files": [
                {
                    "file_id": entry.file_id,
                    "name": entry.name,
                    "size": str(entry.size),
                    "reason": entry.reason,
                    "symbol": entry.symbol,
                    "start": entry.start,
                    "end": entry.end,
                    "sha256": entry.sha256,
                    "reserved": entry.reserved,
                    "loaded": known(entry),
                }
                for entry in entries
            ],
        }

    def _loaded(self) -> set[tuple[str, str]]:
        try:
            with fx_m1.reader(safe_directory(self.root)) as reader:
                return reader.files()
        except (ValueError, OSError, sqlite3.Error) as exc:
            if str(exc) == "fx_m1_store_missing":
                return set()
            raise StorageError("fx_m1_store_unavailable") from exc

    # ---- the job

    def start(self, key: str, server: str, file_ids: list[str]) -> dict[str, Any]:
        with self.gate:
            job = self.job
            if job is not None and job.key == key:
                if (job.server, job.file_ids) != (server, file_ids):
                    raise StorageError("idempotency_conflict")
                return self._payload(job)
            if self.closed or (job is not None and job.state == "running"):
                raise StorageError("job_busy")
            found = {entry.file_id: entry for entry in self.entries() if entry.file_id}
            if any(file_id not in found for file_id in file_ids):
                raise StorageError("mt5_files_changed")
            chosen = sorted(
                (found[file_id] for file_id in file_ids),
                key=lambda entry: (entry.start or "", entry.symbol or "", entry.name),
            )
            job = Job(str(uuid4()), key, server, file_ids, [Row(entry) for entry in chosen])
            thread = Thread(target=self._run, args=(job,), name="fx-m1-import")
            with self.lock:
                self.stop = False
                self.job = job
            self.thread = thread
            try:
                thread.start()
            except BaseException:
                with self.lock:
                    self.job = None
                raise
            return self._payload(job)

    def current(self) -> dict[str, Any] | None:
        """The last job of this process; after a restart the list shows what was loaded."""
        with self.lock:
            job = self.job
        return None if job is None else self._payload(job)

    def cancel(self, identifier: str) -> dict[str, Any]:
        """Takes effect between files: the one being imported is finished."""
        with self.lock:
            job = self.job
            if job is None or job.id != identifier:
                raise StorageError("not_found")
            if job.state == "running":
                self.stop = True
        return self._payload(job)

    def close(self) -> None:
        with self.gate:
            self.closed = True
            with self.lock:
                self.stop = True
            thread = self.thread
        if thread is not None:
            thread.join()
        shutil.rmtree(self.staging, ignore_errors=True)

    def _payload(self, job: Job) -> dict[str, Any]:
        with self.lock:
            stopping = job.state == "running" and self.stop
            return {
                "job_id": job.id,
                "state": "cancel_requested" if stopping else job.state,
                "server": job.server,
                "files": [
                    {
                        "file_id": row.entry.file_id,
                        "name": row.entry.name,
                        "symbol": row.entry.symbol,
                        "sha256": row.entry.sha256,
                        "state": row.state,
                        "result": row.result,
                        "error": row.error,
                    }
                    for row in job.rows
                ],
            }

    def _run(self, job: Job) -> None:
        try:
            for row in job.rows:
                with self.lock:
                    if self.stop:
                        break
                    row.state = "importing"
                state, result, error = "failed", None, None
                try:
                    receipt = self._import(job.server, row.entry)
                    state = str(receipt["status"])
                    result = {name: receipt.get(name) for name in (*COUNTS, *IDENTITIES)}
                except Exception as exc:  # A refused file never stops the ones after it.
                    error = _failure(exc)
                with self.lock:
                    row.state, row.result, row.error = state, result, error
        finally:
            with self.lock:
                left = [row for row in job.rows if row.state == "waiting"]
                for row in left:
                    row.state = "cancelled"
                job.state = "cancelled" if left else "finished"

    def _import(self, server: str, entry: Entry) -> dict[str, object]:
        data = self._read(entry)
        self.store.admit(GROWTH * len(data))
        # The importer opens a path itself. It gets a copy of the checked bytes, so a file
        # replaced after the check is never the one that is read.
        safe_directory(self.staging).mkdir(exist_ok=True)
        copy = self.staging / f"{uuid4()}.csv"
        try:
            with copy.open("xb") as handle:
                handle.write(data)
            del data
            assert entry.symbol is not None
            profile = fx_m1.Profile.mt5(entry.symbol, server)
            return fx_m1.ingest(safe_directory(self.root), copy, profile)
        finally:
            with suppress(OSError):
                copy.unlink(missing_ok=True)

    def _read(self, entry: Entry) -> bytes:
        """The bytes the list showed, or a refusal."""
        assert self.inbox is not None
        try:
            if _linked(os.lstat(self.inbox / entry.name)):
                raise FileError("mt5_file_changed")
            with contained_open(self.inbox, entry.name) as handle:
                if os.fstat(handle.fileno()).st_nlink != 1:
                    raise FileError("mt5_file_changed")
                data = handle.read(fx_m1.MAX_FILE + 1)
        except (FileNotFoundError, ValueError):
            raise FileError("mt5_file_changed") from None
        except OSError:
            raise FileError("mt5_file_unreadable") from None
        if hashlib.sha256(data).hexdigest() != entry.sha256:
            raise FileError("mt5_file_changed")
        return data


def _shown(name: str) -> str:
    """A name that JSON can hold, even when the file system allows another."""
    return name.encode("utf-8", "backslashreplace").decode()
