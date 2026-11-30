"""Bounded archive planner/acquisition; PR03 remains the sole ingestion pipeline."""

import argparse
from collections.abc import Iterator
from contextlib import closing
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from threading import Event, Thread
import time
from typing import Any
from urllib.parse import urljoin, urlsplit

from liqva.crypto_ingest import (
    ArchiveSource,
    Control,
    admit,
    ingest,
    safe_directory,
    sigint_cancellation,
    verify,
    writer_root,
)
from liqva.domain.v2 import MarketType
from liqva.ingest import MAX_ZIP, contained_open
from liqva.ownership import owner
from liqva.storage import Limits, Store

BASE = "https://data.binance.vision"
PATH = re.compile(
    r"/data/(spot|futures/um)/(daily|monthly)/aggTrades/"
    r"(BTCUSDT|ETHUSDT|SOLUSDT)/\3-aggTrades-\d{4}-\d{2}(-\d{2})?\.zip(\.CHECKSUM)?"
)


@dataclass(frozen=True)
class Config:
    owner_root: Path
    output_root: Path
    start: date
    end: date  # exclusive UTC date, never an implicit earliest available date
    instruments: tuple[tuple[str, str, str], ...]  # symbol, market, explicit CSV variant
    enabled: bool = False
    max_objects: int = 1
    max_seconds: int = 300
    timeout: int = 10
    max_download_bytes: int = 64 * 1024**2
    max_attempts: int = 5
    retry_seconds: int = 300
    refresh_verified: bool = False

    def __post_init__(self) -> None:
        for field, low, high in (
            ("max_objects", 1, 100),
            ("max_seconds", 1, 3600),
            ("timeout", 1, 30),
            ("max_download_bytes", 1, MAX_ZIP),
            ("max_attempts", 1, 10),
            ("retry_seconds", 60, 86400),
        ):
            value = getattr(self, field)
            if type(value) is not int or not low <= value <= high:
                raise ValueError("invalid_" + field)
        if type(self.enabled) is not bool or type(self.refresh_verified) is not bool:
            raise ValueError("invalid_sync_boolean")
        if not 0 < (self.end - self.start).days <= 10000:
            raise ValueError("explicit_bounded_date_range_required")
        if not 1 <= len(self.instruments) <= 6 or len({i[:2] for i in self.instruments}) != len(
            self.instruments
        ):
            raise ValueError("invalid_instruments")
        for symbol, market, variant in self.instruments:
            ArchiveSource(
                Path("."), "validate.zip", "0" * 64, symbol, MarketType(market), "2025-01", variant
            )
        a, b = safe_directory(self.owner_root), safe_directory(self.output_root)
        if a.is_relative_to(b) or b.is_relative_to(a):
            raise ValueError("separate_owner_and_v2_roots_required")
        object.__setattr__(self, "owner_root", a)
        object.__setattr__(self, "output_root", b)

    def payload(self) -> dict[str, Any]:
        result = asdict(self)
        for name in ("owner_root", "output_root", "start", "end"):
            result[name] = str(getattr(self, name))
        return result


def load_config(path: Path) -> Config:
    if path.stat().st_size > 65536:
        raise ValueError("config_size_limit")

    def unique(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("duplicate_config_key")
            result[key] = value
        return result

    value = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique)
    if not isinstance(value, dict):
        raise ValueError("invalid_config")
    for key in ("owner_root", "output_root"):
        value[key] = Path(value[key])
        if not value[key].is_absolute():
            raise ValueError("absolute_roots_required")
    for key in ("start", "end"):
        value[key] = date.fromisoformat(value[key])
    value["instruments"] = tuple(tuple(item) for item in value["instruments"])
    return Config(**value)


@dataclass(frozen=True)
class Object:
    symbol: str
    market: str
    variant: str
    period: str

    @property
    def key(self) -> str:
        return "/".join((self.symbol, self.market, self.variant, self.period))

    @property
    def url(self) -> str:
        route = "spot" if self.market == "spot" else "futures/um"
        interval = "monthly" if len(self.period) == 7 else "daily"
        return f"{BASE}/data/{route}/{interval}/aggTrades/{self.symbol}/{self.symbol}-aggTrades-{self.period}.zip"

    def days(self) -> Iterator["Object"]:
        current = date.fromisoformat(self.period + "-01")
        end = next_month(current)
        while current < end:
            yield Object(self.symbol, self.market, self.variant, current.isoformat())
            current += timedelta(days=1)


def next_month(day: date) -> date:
    return date(day.year + (day.month == 12), day.month % 12 + 1, 1)


def plan(config: Config, now: datetime) -> list[Object]:
    if now.tzinfo is None:
        raise ValueError("utc_aware_clock_required")
    end = min(config.end, now.astimezone(timezone.utc).date())
    result = []
    for symbol, market, variant in config.instruments:
        day = config.start
        while day < end:
            monthly = day.day == 1 and next_month(day) <= end
            result.append(
                Object(
                    symbol, market, variant, day.strftime("%Y-%m") if monthly else day.isoformat()
                )
            )
            day = next_month(day) if monthly else day + timedelta(days=1)
    return result


class Failure(ValueError):
    def __init__(self, reason: str, retry_after: int = 0) -> None:
        super().__init__(reason)
        self.retry_after = retry_after


class SyncControl(Control):
    def __init__(self, seconds: int) -> None:
        super().__init__()
        self.deadline = time.monotonic() + seconds

    def check(self) -> None:
        super().check()
        if time.monotonic() >= self.deadline:
            raise Failure("run_deadline")


def checked_url(url: str) -> str:
    parts = urlsplit(url)
    if (
        parts.scheme != "https"
        or parts.netloc != "data.binance.vision"
        or parts.query
        or parts.fragment
        or not PATH.fullmatch(parts.path)
    ):
        raise Failure("redirect_or_url_forbidden")
    return parts.path


def retry_after(value: str | None) -> int:
    try:
        seconds = int(value or "0")
    except ValueError:
        try:
            seconds = int(
                (parsedate_to_datetime(value or "") - datetime.now(timezone.utc)).total_seconds()
            )
        except (ValueError, TypeError, OverflowError):
            seconds = 0
    return max(0, min(86400, seconds))


class HTTP:
    """No ambient proxies, credentials, automatic redirects, or unbounded reads/retries."""

    def get(
        self,
        url: str,
        target: Path,
        maximum: int,
        config: Config,
        control: SyncControl,
        *,
        head: bool = False,
    ) -> str:
        original = url
        for redirect in range(4):
            path = checked_url(url)
            control.check()
            connection = http.client.HTTPSConnection(
                "data.binance.vision",
                timeout=min(config.timeout, max(0.1, control.deadline - time.monotonic())),
            )
            try:
                connection.request(
                    "HEAD" if head else "GET",
                    path,
                    headers={
                        "User-Agent": "Liqva-Historical-Sync/1",
                        "Accept-Encoding": "identity",
                    },
                )
                response = connection.getresponse()
                if response.status in (301, 302, 303, 307, 308):
                    destination = urljoin(url, response.getheader("Location") or "")
                    checked_url(destination)
                    # Redirects must preserve the exact requested archive/checksum identity.
                    if urlsplit(destination).path != urlsplit(original).path or redirect == 3:
                        raise Failure("redirect_or_url_forbidden")
                    url = destination
                    continue
                if response.status == 404:
                    raise Failure("not_published")
                if response.status in (429, 503):
                    raise Failure(
                        "rate_limited" if response.status == 429 else "http_503",
                        retry_after(response.getheader("Retry-After")),
                    )
                if response.status != 200:
                    raise Failure("http_" + str(response.status))
                if head:
                    return ""
                length = response.getheader("Content-Length")
                if length is not None and (not length.isdecimal() or int(length) > maximum):
                    raise Failure("download_size_limit")
                total, digest = 0, hashlib.sha256()
                with target.open("xb") as handle:
                    while True:
                        control.check()
                        chunk = response.read1(min(65536, maximum - total + 1))
                        if not chunk:
                            break
                        total += len(chunk)
                        if total > maximum:
                            raise Failure("download_size_limit")
                        handle.write(chunk)
                        digest.update(chunk)
                    if length is not None and total != int(length):
                        raise Failure("incomplete_download")
                    handle.flush()
                    os.fsync(handle.fileno())
                return digest.hexdigest()
            except TimeoutError:
                raise Failure("timeout") from None
            except (OSError, http.client.HTTPException):
                raise Failure("offline_or_interrupted_download") from None
            finally:
                connection.close()
        raise Failure("redirect_limit")


def open_progress(config: Config) -> sqlite3.Connection:
    # PR03 marker/refusal policy before any metadata open; no legacy Store migration.
    with writer_root(config.output_root):
        for suffix in ("", "-wal", "-shm", "-journal"):
            name = "sync.sqlite3" + suffix
            if (config.output_root / name).exists():
                with contained_open(config.output_root, name):
                    pass
        db = sqlite3.connect(config.output_root / "sync.sqlite3")
        try:
            db.row_factory = sqlite3.Row
            db.execute("PRAGMA journal_mode=WAL")
            db.execute("PRAGMA synchronous=FULL")
            db.executescript("""
                CREATE TABLE IF NOT EXISTS binding(owner TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS server_retry(until_epoch INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS objects(
                    key TEXT PRIMARY KEY, state TEXT NOT NULL, attempts INTEGER NOT NULL,
                    next_retry INTEGER NOT NULL, reason TEXT, sha256 TEXT,
                    series_id TEXT, revision_id TEXT);
            """)
            with db:
                binding = db.execute("SELECT owner FROM binding").fetchone()
                if binding and binding[0] != str(config.owner_root):
                    raise ValueError("sync_owner_root_mismatch")
                if not binding:
                    db.execute("INSERT INTO binding VALUES(?)", [str(config.owner_root)])
                db.execute(
                    "UPDATE objects SET state=CASE WHEN attempts>=? THEN 'blocked' ELSE 'retry' END,reason='interrupted',next_retry=0 WHERE state='running'",
                    [config.max_attempts],
                )
            return db
        except BaseException:
            db.close()
            raise


def state(db: sqlite3.Connection, item: Object) -> dict[str, Any]:
    row = db.execute("SELECT * FROM objects WHERE key=?", [item.key]).fetchone()
    return dict(row) if row else {"state": "pending", "attempts": 0, "next_retry": 0}


def save(db: sqlite3.Connection, item: Object, **values: Any) -> dict[str, Any]:
    result = {
        "reason": None,
        "sha256": None,
        "series_id": None,
        "revision_id": None,
        **state(db, item),
        **values,
        "key": item.key,
    }
    with db:
        db.execute(
            "INSERT OR REPLACE INTO objects VALUES(:key,:state,:attempts,:next_retry,:reason,:sha256,:series_id,:revision_id)",
            result,
        )
    return result


def sync_owned(config: Config, control: SyncControl, http: HTTP | None = None) -> dict[str, Any]:
    """Caller owns the actual app writer and (in app) Store.heavy until this returns."""
    http = http or HTTP()
    now = datetime.now(timezone.utc)
    receipt: dict[str, Any] = {
        "format": "historical-sync-v1",
        "config": config.payload(),
        "status": "ok",
        "coverage": "unknown",
        "objects": [],
        "observed_at": now.isoformat(),
    }
    if not config.enabled:
        return {**receipt, "status": "disabled"}
    candidates = plan(config, now)
    with closing(open_progress(config)) as db:
        cooldown = db.execute("SELECT max(until_epoch) FROM server_retry").fetchone()[0]
        if cooldown is not None and cooldown > int(now.timestamp()):
            return {
                **receipt,
                "status": "retry",
                "reason": "server_backoff",
                "next_retry": cooldown,
                "attempted": 0,
            }
        # Once daily bytes have been selected, retain that choice across range/clock changes.
        selected: list[Object] = []
        for item in candidates:
            if len(item.period) == 10:
                month = Object(item.symbol, item.market, item.variant, item.period[:7])
                if state(db, month)["state"] == "verified":
                    continue
            daily_started = (
                len(item.period) == 7
                and db.execute(
                    "SELECT 1 FROM objects WHERE key LIKE ? LIMIT 1", [item.key + "-%"]
                ).fetchone()
            )
            selected.extend(
                item.days()
                if len(item.period) == 7
                and (state(db, item)["state"] == "daily_fallback" or daily_started)
                else [item]
            )
        # Oldest persisted due time first; stable ties keep the explicit plan order.
        # Every attempt reschedules next_retry, so refresh cannot monopolize later runs.
        selected.sort(key=lambda item: state(db, item)["next_retry"])
        attempts = 0
        index = 0
        while index < len(selected):
            if control.is_cancelled() or time.monotonic() >= control.deadline:
                receipt["status"] = "retry"
                receipt["reason"] = "cancelled_or_deadline"
                break
            item = selected[index]
            index += 1
            old = state(db, item)
            if old["state"] == "verified" and not config.refresh_verified:
                continue
            if old["state"] == "blocked" or old["next_retry"] > int(now.timestamp()):
                receipt["objects"].append({"key": item.key, **old})
                if old["state"] != "verified":
                    receipt["status"] = "attention" if old["state"] == "blocked" else "retry"
                continue
            if attempts >= config.max_objects:
                if receipt["status"] == "ok":
                    receipt["status"] = "bounded"
                break
            attempts += 1
            count = old["attempts"] + 1
            save(db, item, state="running", attempts=count, reason=None)
            try:
                # Include temporary ZIP admission; PR03 independently admits expanded/native work.
                admit(config.output_root, config.max_download_bytes + 4096, Limits())
                with tempfile.TemporaryDirectory(prefix="liqva-sync-") as temporary:
                    inbox = Path(temporary)
                    if (
                        shutil.disk_usage(inbox).free
                        < config.max_download_bytes + Limits().free_floor
                    ):
                        raise Failure("temporary_disk_limit")
                    checksum_path, archive = inbox / "checksum", inbox / "archive.zip"
                    try:
                        http.get(item.url + ".CHECKSUM", checksum_path, 4096, config, control)
                    except Failure as exc:
                        if str(exc) != "not_published":
                            raise
                        # A missing checksum alone does not prove the ZIP is absent.
                        http.get(
                            item.url, archive, config.max_download_bytes, config, control, head=True
                        )
                        raise Failure("checksum_not_published") from None
                    text = checksum_path.read_text(encoding="ascii")
                    match = re.fullmatch(r"([0-9a-fA-F]{64})[ \t]+\*?([^\s]+)\s*", text)
                    if match is None or match[2] != item.url.rsplit("/", 1)[1]:
                        raise Failure("invalid_checksum_document")
                    checksum = match[1].lower()
                    if old["state"] == "verified" and old["sha256"] == checksum:
                        verify(
                            config.output_root,
                            old["series_id"],
                            old["revision_id"],
                            control=control,
                        )
                        control.check()
                        result = save(
                            db,
                            item,
                            state="verified",
                            attempts=0,
                            reason="unchanged",
                            next_retry=int(now.timestamp()) + config.retry_seconds,
                        )
                    else:
                        actual = http.get(
                            item.url, archive, config.max_download_bytes, config, control
                        )
                        if actual != checksum:
                            raise Failure("source_checksum_mismatch")
                        source = ArchiveSource(
                            inbox,
                            archive.name,
                            checksum,
                            item.symbol,
                            MarketType(item.market),
                            item.period,
                            item.variant,
                        )
                        result = ingest(source, config.output_root, control=control)
                        # Persist success only after PR03 returned from actual native cleanup/commit.
                        result = save(
                            db,
                            item,
                            state="verified",
                            attempts=0,
                            next_retry=int(now.timestamp()) + config.retry_seconds,
                            sha256=checksum,
                            series_id=result["series_id"],
                            revision_id=result["revision_id"],
                            reason=None,
                        )
                receipt["objects"].append(result)
            except Exception as exc:
                reason = str(exc) if isinstance(exc, ValueError) else type(exc).__name__
                delay = min(86400, config.retry_seconds * 2 ** min(count - 1, 10))
                delay = max(delay, exc.retry_after if isinstance(exc, Failure) else 0)
                fallback = reason == "not_published" and len(item.period) == 7
                retryable = reason in {
                    "not_published",
                    "checksum_not_published",
                    "rate_limited",
                    "http_503",
                    "timeout",
                    "offline_or_interrupted_download",
                    "incomplete_download",
                    "run_deadline",
                    "ingest_cancelled",
                    "writer_busy",
                }
                terminal = (
                    "daily_fallback"
                    if fallback
                    else "retry"
                    if retryable and count < config.max_attempts
                    else "blocked"
                )
                result = save(
                    db,
                    item,
                    state=terminal,
                    next_retry=int(datetime.now(timezone.utc).timestamp()) + delay,
                    reason=reason,
                )
                if reason in {"rate_limited", "http_503"}:
                    with db:
                        db.execute("DELETE FROM server_retry")
                        db.execute("INSERT INTO server_retry VALUES(?)", [result["next_retry"]])
                receipt["objects"].append(result)
                if fallback:
                    selected[index:index] = list(item.days())
                else:
                    receipt["status"] = "attention" if terminal == "blocked" else "retry"
                if reason in {
                    "rate_limited",
                    "http_503",
                    "offline_or_interrupted_download",
                    "timeout",
                    "run_deadline",
                    "ingest_cancelled",
                }:
                    break
        receipt["attempted"] = attempts
        receipt["states"] = dict(
            db.execute("SELECT state,count(*) FROM objects GROUP BY state").fetchall()
        )
    return receipt


def run(
    config: Config, control: SyncControl | None = None, http: HTTP | None = None
) -> dict[str, Any]:
    if not config.enabled:
        return {
            "format": "historical-sync-v1",
            "status": "disabled",
            "config": config.payload(),
            "coverage": "unknown",
        }

    try:
        with owner(config.owner_root):
            return sync_owned(config, control or SyncControl(config.max_seconds), http)
    except ValueError as exc:
        if str(exc) != "owned_by_app_or_headless":
            raise
        return {
            "format": "historical-sync-v1",
            "status": str(exc),
            "retry_after_seconds": config.retry_seconds,
            "coverage": "unknown",
        }


def retry_object(config: Config, key: str) -> dict[str, Any]:
    """Explicit operator recovery; retain hashes/revisions and never edit active facts."""
    with owner(config.owner_root), closing(open_progress(config)) as db:
        row = db.execute("SELECT state FROM objects WHERE key=?", [key]).fetchone()
        if row is None or row[0] not in ("retry", "blocked"):
            raise ValueError("retry_requires_existing_failed_object")
        with db:
            db.execute(
                "UPDATE objects SET state='retry',attempts=0,next_retry=0,reason='operator_retry' WHERE key=?",
                [key],
            )
    return {"status": "retry_scheduled", "key": key, "coverage": "unknown"}


class AppSync:
    """App lifetime owns writer; this worker borrows exactly its shared native slot."""

    def __init__(self, store: Store, config: Config) -> None:
        if store.root != config.owner_root:
            raise ValueError("sync_owner_root_mismatch")
        self.store, self.config = store, config
        self.stop = Event()
        self.control = SyncControl(config.max_seconds)
        self.last_receipt: dict[str, Any] | None = None
        self.thread = Thread(target=self.loop, name="historical-sync")

    def start(self) -> None:
        if self.config.enabled:
            self.thread.start()

    def tick(self) -> dict[str, Any]:
        if not self.store.heavy.acquire(blocking=False):
            return {"status": "heavy_busy", "retry_after_seconds": self.config.retry_seconds}
        try:
            self.control = SyncControl(self.config.max_seconds)
            if self.stop.is_set():
                return {"status": "stopped"}
            return sync_owned(self.config, self.control)
        finally:
            self.store.heavy.release()

    def loop(self) -> None:
        while not self.stop.is_set():
            try:
                self.last_receipt = self.tick()
            except Exception as exc:
                self.last_receipt = {"status": "failed", "reason": type(exc).__name__}
            self.stop.wait(self.config.retry_seconds)

    def close(self) -> None:
        self.stop.set()
        try:
            self.control.cancel()
        finally:
            if self.thread.ident is not None:
                self.thread.join()  # Never release Store owner/heavy before actual cleanup.


def task_script(config_path: Path, name: str, hour: int, remove: bool = False) -> str:
    if not re.fullmatch(r"Liqva-Historical-[A-Za-z0-9_-]{1,40}", name) or not 0 <= hour <= 23:
        raise ValueError("invalid_task_name_or_hour")

    def quote(value: str) -> str:
        return "'" + value.replace("'", "''") + "'"

    name_arg = quote(name)
    if remove:
        return f"Unregister-ScheduledTask -TaskName {name_arg} -Confirm:$false -ErrorAction Stop"
    project = Path(__file__).resolve().parents[2]
    # list2cmdline uses Windows CreateProcess quoting, including spaces and trailing slashes.
    args = subprocess.list2cmdline(
        [
            "-B",
            str(project / "scripts" / "historical_sync.py"),
            "run",
            "--config",
            str(config_path.resolve()),
        ]
    )
    return "\n".join(
        [
            "$ErrorActionPreference = 'Stop'",
            f"$a = New-ScheduledTaskAction -Execute {quote(sys.executable)} -Argument {quote(args)} -WorkingDirectory {quote(str(project))}",
            f"$t = @((New-ScheduledTaskTrigger -AtLogOn), (New-ScheduledTaskTrigger -Daily -At '{hour:02}:00'))",
            "$s = New-ScheduledTaskSettingsSet -StartWhenAvailable -MultipleInstances IgnoreNew",
            f"Register-ScheduledTask -TaskName {name_arg} -Action $a -Trigger $t -Settings $s -ErrorAction Stop | Out-Null",
        ]
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("plan", "run", "retry", "task-install", "task-remove"))
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument(
        "--apply", action="store_true", help="Explicitly register/remove task; default preview only"
    )
    parser.add_argument("--task-name", default="Liqva-Historical-Sync")
    parser.add_argument("--hour", type=int, default=6)
    parser.add_argument("--object-key", help="Explicit failed object for retry")
    args = parser.parse_args()
    try:
        config = load_config(args.config)
        if args.command == "plan":
            result: dict[str, Any] = {
                "config": config.payload(),
                "coverage": "unknown",
                "availability": "unprobed",
                "objects": [
                    {"key": i.key, "url": i.url} for i in plan(config, datetime.now(timezone.utc))
                ],
            }
        elif args.command == "retry":
            if not args.object_key:
                raise ValueError("object_key_required")
            result = retry_object(config, args.object_key)
        elif args.command == "run":
            control = SyncControl(config.max_seconds)
            with sigint_cancellation(control):
                result = run(config, control)
        else:
            script = task_script(
                args.config, args.task_name, args.hour, args.command == "task-remove"
            )
            result = {"status": "preview", "powershell": script}
            if args.apply:
                if sys.platform != "win32" or (
                    args.command == "task-install" and not config.enabled
                ):
                    raise ValueError("enabled_windows_opt_in_required")
                completed = subprocess.run(
                    ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
                    capture_output=True,
                    timeout=30,
                )
                if completed.returncode:
                    raise ValueError("task_operation_failed")
                result["status"] = "applied"
        print(json.dumps(result, indent=2, ensure_ascii=True))
        if result.get("status") in ("attention", "failed", "owned_by_app_or_headless", "retry"):
            raise SystemExit(2)
    except Exception as exc:
        print(
            json.dumps(
                {
                    "status": "failed",
                    "reason": str(exc) if isinstance(exc, ValueError) else type(exc).__name__,
                }
            )
        )
        raise SystemExit(2) from None


if __name__ == "__main__":
    main()
