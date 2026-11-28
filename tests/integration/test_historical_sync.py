"""Tiny offline archives, actual PR03 publication and actual cross-process owners."""

from contextlib import closing
from dataclasses import replace
from datetime import date, datetime, timezone, timedelta
import hashlib
import io
import json
from pathlib import Path
import os
import sqlite3
import subprocess
import sys
from threading import Event, Thread
import zipfile

import pytest
from fastapi.testclient import TestClient

from liqva.api import create_app
from liqva import crypto_ingest, historical_sync as hs
from liqva.crypto_ingest import HEADERS, connect, snapshot, verify
from liqva.storage import Store


def config(tmp: Path, **values) -> hs.Config:
    return hs.Config(
        tmp / "owner with spaces",
        tmp / "v2 with spaces",
        date(2025, 1, 1),
        date(2025, 1, 3),
        (("ETHUSDT", "spot", "no-header"),),
        enabled=True,
        **values,
    )


def archive(day="2025-01-01", price="123.00000001", market="spot", header=False) -> bytes:
    stamp = (date.fromisoformat(day) - date(1970, 1, 1)).days * 86400_000000 + 7000
    row = f"17,{price},0.12345678,21,23,{stamp if market == 'spot' else stamp // 1000},false"
    if market == "spot":
        row += ",True"
    if header:
        row = ",".join(HEADERS[hs.MarketType(market)]) + "\n" + row
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("trades.csv", row + "\n")
    return buffer.getvalue()


class FakeHTTP(hs.HTTP):
    def __init__(self, objects: dict[str, bytes | Exception], *, bad_checksum=False) -> None:
        self.objects, self.calls, self.bad_checksum = objects, [], bad_checksum

    def get(self, url, target, maximum, config, control, *, head=False):
        control.check()
        self.calls.append((url, head))
        period = url.split("-aggTrades-")[1].split(".zip")[0]
        value = self.objects.get(period, hs.Failure("not_published"))
        if isinstance(value, Exception):
            raise value
        if head:
            return ""
        digest = hashlib.sha256(value).hexdigest()
        body = (
            (
                ("0" * 64 if self.bad_checksum else digest)
                + "  "
                + url.rsplit("/", 1)[1].removesuffix(".CHECKSUM")
                + "\n"
            ).encode()
            if url.endswith(".CHECKSUM")
            else value
        )
        assert len(body) <= maximum
        target.write_bytes(body)
        return hashlib.sha256(body).hexdigest()


def progress(cfg: hs.Config) -> list[dict]:
    with closing(sqlite3.connect(cfg.output_root / "sync.sqlite3")) as db:
        db.row_factory = sqlite3.Row
        return [dict(r) for r in db.execute("SELECT * FROM objects ORDER BY key")]


def due(cfg: hs.Config) -> None:
    with closing(sqlite3.connect(cfg.output_root / "sync.sqlite3")) as db, db:
        db.execute("UPDATE objects SET next_retry=0")


@pytest.fixture
def fair_queue(tmp_path, monkeypatch):
    class Clock(datetime):
        instant = datetime(2025, 3, 10, tzinfo=timezone.utc)

        @classmethod
        def now(cls, tz=None):
            return cls.instant.astimezone(tz) if tz else cls.instant.replace(tzinfo=None)

    monkeypatch.setattr(hs, "datetime", Clock)
    cfg = replace(
        config(tmp_path, max_objects=1, retry_seconds=60, refresh_verified=True),
        instruments=(("ETHUSDT", "spot", "no-header"), ("BTCUSDT", "spot", "no-header")),
    )
    objects = {}
    for event_id, day in enumerate(("2025-01-01", "2025-01-02"), 1):
        buffer = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(archive(day))) as source, zipfile.ZipFile(buffer, "w") as z:
            z.writestr(
                "trades.csv", source.read("trades.csv").replace(b"17,", f"{event_id},".encode(), 1)
            )
        objects[day] = buffer.getvalue()
    keys = [
        "ETHUSDT/spot/no-header/2025-01-01",
        "ETHUSDT/spot/no-header/2025-01-02",
        "BTCUSDT/spot/no-header/2025-01-01",
        "BTCUSDT/spot/no-header/2025-01-02",
    ]
    return cfg, Clock, FakeHTTP(objects), keys


@pytest.mark.parametrize("seed_verified", [False, True])
def test_due_queue_fair_across_instruments_periods_and_repeated_runs(fair_queue, seed_verified):
    cfg, clock, http, keys = fair_queue
    if seed_verified:
        seeded = hs.run(replace(cfg, max_objects=4, refresh_verified=False), http=http)
        assert seeded["attempted"] == 4
        assert all(item["state"] == "verified" for item in seeded["objects"])
        http.calls.clear()
        clock.instant += timedelta(seconds=61)
    visited = []
    for _ in range(8):
        result = hs.run(cfg, http=http)
        assert result["attempted"] == 1
        assert result["objects"][0]["state"] == "verified"
        visited.append(result["objects"][0]["key"])
        assert result["objects"][0]["next_retry"] == int(clock.instant.timestamp()) + 60
        clock.instant += timedelta(seconds=61)
    assert visited == keys * 2
    assert len(progress(cfg)) == 4
    # Unchanged refresh visits the whole queue without a second ZIP or ingestion.
    assert sum(url.endswith(".zip") for url, _ in http.calls) == (0 if seed_verified else 4)
    assert sum(url.endswith(".CHECKSUM") for url, _ in http.calls) == 8


@pytest.mark.parametrize("seed_verified", [False, True])
def test_fair_order_survives_actual_new_processes(fair_queue, tmp_path, seed_verified):
    cfg, clock, http, keys = fair_queue
    if seed_verified:
        hs.run(replace(cfg, max_objects=4, refresh_verified=False), http=http)
        clock.instant += timedelta(seconds=61)
    first = hs.run(cfg, http=http)
    assert first["objects"][0]["key"] == keys[0]
    (tmp_path / "fair-config.json").write_text(json.dumps(cfg.payload()))
    for period, body in http.objects.items():
        (tmp_path / (period + ".zip")).write_bytes(body)
    code = """
from datetime import datetime
from pathlib import Path
import hashlib, json, sys
from liqva import historical_sync as hs
class Clock(datetime):
    @classmethod
    def now(cls, tz=None):
        value = datetime.fromisoformat(INSTANT)
        return value.astimezone(tz) if tz else value.replace(tzinfo=None)
hs.datetime = Clock
base = Path(sys.argv[1]).parent
class Local(hs.HTTP):
    def get(self, url, target, maximum, config, control, **kwargs):
        control.check()
        period = url.split('-aggTrades-')[1].split('.zip')[0]
        body = (base / (period + '.zip')).read_bytes()
        value = (hashlib.sha256(body).hexdigest() + '  ' + url.rsplit('/',1)[1].removesuffix('.CHECKSUM')).encode() if url.endswith('.CHECKSUM') else body
        assert len(value) <= maximum
        target.write_bytes(value)
        return hashlib.sha256(value).hexdigest()
print(json.dumps(hs.run(hs.load_config(base / 'fair-config.json'), http=Local())))
"""
    for expected in keys[1:] + keys[:1]:
        clock.instant += timedelta(seconds=61)
        result = child(code.replace("INSTANT", repr(clock.instant.isoformat())), cfg)
        assert result.returncode == 0, result.stderr
        receipt = json.loads(result.stdout)
        assert receipt["attempted"] == 1
        assert receipt["objects"][0]["state"] == "verified"
        assert receipt["objects"][0]["key"] == expected
    clock.instant += timedelta(seconds=61)
    assert hs.run(cfg, http=http)["objects"][0]["key"] == keys[1]


def test_fair_order_preserves_retry_eligibility_blocked_and_cooldown(fair_queue):
    cfg, clock, http, keys = fair_queue
    hs.run(replace(cfg, max_objects=4, refresh_verified=False), http=http)
    clock.instant += timedelta(seconds=61)
    now = int(clock.instant.timestamp())
    with closing(sqlite3.connect(cfg.output_root / "sync.sqlite3")) as db, db:
        db.execute(
            "UPDATE objects SET state='retry',attempts=1,next_retry=? WHERE key=?",
            [now - 10, keys[1]],
        )
        db.execute(
            "UPDATE objects SET state='retry',attempts=1,next_retry=? WHERE key=?",
            [now + 3600, keys[2]],
        )
        db.execute(
            "UPDATE objects SET state='blocked',next_retry=0,reason='unsupported_schema' WHERE key=?",
            [keys[3]],
        )
    original = {r["key"]: r for r in progress(cfg)}
    http.calls.clear()
    first = hs.run(cfg, http=http)
    assert first["attempted"] == 1
    assert [r["key"] for r in first["objects"] if r["state"] == "verified"] == [keys[1]]
    assert all("/ETHUSDT/" in url and "-2025-01-02.zip" in url for url, _ in http.calls)
    clock.instant += timedelta(seconds=61)
    second = hs.run(cfg, http=http)
    assert second["attempted"] == 1
    assert [r["key"] for r in second["objects"] if r["state"] == "verified"] == [keys[0]]
    rows = {r["key"]: r for r in progress(cfg)}
    assert all(rows[key] == original[key] for key in keys[2:])
    # A server pause must prevent requests even when other queue entries are already due.
    http.objects["2025-01-02"] = hs.Failure("rate_limited", 3600)
    clock.instant += timedelta(seconds=61)
    assert hs.run(cfg, http=http)["status"] == "retry"
    calls = len(http.calls)
    clock.instant += timedelta(seconds=61)
    paused = hs.run(cfg, http=http)
    assert paused["reason"] == "server_backoff" and paused["attempted"] == 0
    assert len(http.calls) == calls


def test_planner_month_daily_utc_and_no_future(tmp_path):
    cfg = replace(config(tmp_path), start=date(2025, 1, 1), end=date(2025, 3, 8))
    now = datetime(2025, 3, 2, 0, 30, tzinfo=timezone(timedelta(hours=2)))
    assert [x.period for x in hs.plan(cfg, now)] == ["2025-01", "2025-02"]
    cfg = replace(cfg, start=date(2025, 1, 30), end=date(2025, 2, 3))
    assert [x.period for x in hs.plan(cfg, datetime(2025, 2, 2, tzinfo=timezone.utc))] == [
        "2025-01-30",
        "2025-01-31",
        "2025-02-01",
    ]
    with pytest.raises(ValueError, match="aware"):
        hs.plan(cfg, datetime(2025, 3, 1))


@pytest.mark.parametrize("header", [False, True])
@pytest.mark.parametrize("market", ["spot", "usd_m_perpetual"])
@pytest.mark.parametrize("symbol", ["BTCUSDT", "ETHUSDT", "SOLUSDT"])
def test_six_profiles_headless_reuses_ingestion(tmp_path, market, symbol, header):
    cfg = replace(
        config(tmp_path),
        end=date(2025, 1, 2),
        instruments=((symbol, market, "header" if header else "no-header"),),
    )
    result = hs.run(cfg, http=FakeHTTP({"2025-01-01": archive(market=market, header=header)}))
    item = result["objects"][0]
    assert item["state"] == "verified"
    assert result["coverage"] == "unknown"
    assert (
        verify(cfg.output_root, item["series_id"], item["revision_id"])["revision_id"]
        == item["revision_id"]
    )


def test_catchup_restart_noop_and_range_extension(tmp_path):
    cfg = config(tmp_path)
    http = FakeHTTP({"2025-01-01": archive(), "2025-01-02": archive("2025-01-02")})
    first = hs.run(cfg, http=http)
    assert first["status"] == "bounded"
    assert progress(cfg)[0]["state"] == "verified"
    # Second day must use a distinct source ID to avoid the intentional PR03 conflict policy.
    with zipfile.ZipFile(io.BytesIO(http.objects["2025-01-02"])) as z:
        body = z.read("trades.csv").replace(b"17,", b"18,", 1)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("trades.csv", body)
    http.objects["2025-01-02"] = buf.getvalue()
    assert hs.run(cfg, http=http)["attempted"] == 1
    before = len(http.calls)
    assert hs.run(cfg, http=http)["attempted"] == 0
    assert len(http.calls) == before
    expanded = replace(cfg, end=date(2025, 2, 1))
    result = hs.run(expanded, http=http)
    assert all("-aggTrades-2025-01.zip" not in u for u, _ in http.calls)
    assert result["objects"][0]["key"].endswith("2025-01-03")


def test_monthly_404_daily_fallback_persists_without_double_download(tmp_path):
    cfg = replace(config(tmp_path), end=date(2025, 2, 1))
    http = FakeHTTP({"2025-01-01": archive()})
    assert hs.run(cfg, http=http)["objects"][0]["state"] == "daily_fallback"
    result = hs.run(cfg, http=http)
    assert result["objects"][0]["state"] == "verified"
    assert sum("-2025-01.zip" in u for u, _ in http.calls) == 2  # checksum + HEAD, once
    assert len([u for u, head in http.calls if not head and u.endswith(".zip")]) == 1


@pytest.mark.parametrize(
    "failure",
    [
        hs.Failure("timeout"),
        hs.Failure("offline_or_interrupted_download"),
        hs.Failure("rate_limited", 1200),
    ],
)
def test_network_failure_not_monthly_absence_and_persisted_backoff(tmp_path, failure):
    cfg = replace(config(tmp_path), end=date(2025, 2, 1))
    http = FakeHTTP({"2025-01": failure})
    result = hs.run(cfg, http=http)
    item = result["objects"][0]
    assert item["state"] == "retry" and item["attempts"] == 1
    assert item["next_retry"] >= int(datetime.now(timezone.utc).timestamp()) + (
        1199 if str(failure) == "rate_limited" else 299
    )
    calls = len(http.calls)
    hs.run(cfg, http=http)
    assert len(http.calls) == calls
    assert all("-2025-01.zip" in u for u, _ in http.calls)


def test_rate_limit_cooldown_covers_other_objects_across_restart(tmp_path):
    cfg = config(tmp_path, max_objects=2)
    http = FakeHTTP(
        {"2025-01-01": hs.Failure("rate_limited", 3600), "2025-01-02": archive("2025-01-02")}
    )
    first = hs.run(cfg, http=http)
    assert first["attempted"] == 1
    second = hs.run(cfg, http=http)
    assert second["attempted"] == 0 and second["reason"] == "server_backoff"
    assert len(http.calls) == 1


def test_headless_never_opens_or_migrates_legacy_database(tmp_path):
    cfg = config(tmp_path)
    with closing(Store(cfg.owner_root)):
        pass
    before = {p.name: p.read_bytes() for p in cfg.owner_root.iterdir() if p.is_file()}
    assert (
        hs.run(cfg, http=FakeHTTP({"2025-01-01": archive()}))["objects"][0]["state"] == "verified"
    )
    after = {p.name: p.read_bytes() for p in cfg.owner_root.iterdir() if p.is_file()}
    assert before == after


def test_retry_exhaustion_and_interrupted_restart(tmp_path):
    cfg = config(tmp_path, max_attempts=2)
    http = FakeHTTP({"2025-01-01": hs.Failure("timeout")})
    hs.run(cfg, http=http)
    due(cfg)
    assert hs.run(cfg, http=http)["objects"][0]["state"] == "blocked"
    with closing(sqlite3.connect(cfg.output_root / "sync.sqlite3")) as db, db:
        db.execute("UPDATE objects SET state='running',next_retry=0")
    good = FakeHTTP({"2025-01-01": archive()})
    interrupted = hs.run(cfg, http=good)
    assert interrupted["objects"][0]["state"] == "blocked"
    assert interrupted["objects"][0]["reason"] == "interrupted"
    hs.retry_object(cfg, interrupted["objects"][0]["key"])
    assert hs.run(cfg, http=good)["objects"][0]["state"] == "verified"


def test_explicit_operator_retry_retains_evidence(tmp_path):
    cfg = config(tmp_path, max_attempts=1)
    result = hs.run(cfg, http=FakeHTTP({"2025-01-01": hs.Failure("timeout")}))
    key = result["objects"][0]["key"]
    assert hs.retry_object(cfg, key)["status"] == "retry_scheduled"
    assert progress(cfg)[0]["attempts"] == 0
    assert (
        hs.run(cfg, http=FakeHTTP({"2025-01-01": archive()}))["objects"][0]["state"] == "verified"
    )
    with pytest.raises(ValueError, match="existing_failed"):
        hs.retry_object(cfg, key)


def test_monthly_success_covers_later_narrow_daily_request(tmp_path):
    cfg = replace(config(tmp_path), end=date(2025, 2, 1))
    http = FakeHTTP({"2025-01": archive()})
    first = hs.run(cfg, http=http)
    assert first["objects"][0]["state"] == "verified"
    assert first["coverage"] == "unknown"  # archive integrity never qualifies coverage
    narrowed = replace(cfg, start=date(2025, 1, 2), end=date(2025, 1, 5))
    assert hs.run(narrowed, http=http)["attempted"] == 0
    assert len(http.calls) == 2


def test_unchanged_refresh_verifier_uses_shared_control_and_closes_native(tmp_path, monkeypatch):
    cfg = replace(config(tmp_path), end=date(2025, 1, 2))
    http = FakeHTTP({"2025-01-01": archive()})
    first = hs.run(cfg, http=http)["objects"][0]
    due(cfg)
    held = []
    original = crypto_ingest.semantic_hash

    def interrupted(native, query, control):
        assert control.native is native
        held.append((native, control))
        # Same sticky request used by the production lock-free SIGINT handler.
        with control.lock:
            control.request_cancel(2, None)
        return original(native, query, control)

    monkeypatch.setattr(crypto_ingest, "semantic_hash", interrupted)
    result = hs.run(replace(cfg, refresh_verified=True), http=http)
    assert result["objects"][0]["reason"] == "ingest_cancelled"
    assert held and held[0][1].native is None
    with pytest.raises(Exception, match="closed"):
        held[0][0].execute("SELECT 1")
    assert sum(u.endswith(".zip") for u, _ in http.calls) == 1
    with closing(connect(cfg.output_root)) as db:
        assert snapshot(db, first["series_id"])["revision_id"] == first["revision_id"]


def test_expired_deadline_during_unchanged_refresh_is_safe(tmp_path):
    cfg = replace(config(tmp_path), end=date(2025, 1, 2))
    hs.run(cfg, http=FakeHTTP({"2025-01-01": archive()}))
    due(cfg)

    class Expire(FakeHTTP):
        def get(self, *args, **kwargs):
            result = super().get(*args, **kwargs)
            args[4].deadline = 0
            return result

    result = hs.run(replace(cfg, refresh_verified=True), http=Expire({"2025-01-01": archive()}))
    assert result["objects"][0]["reason"] == "run_deadline"
    assert result["objects"][0]["state"] == "retry"


def test_checksum_publication_lag_is_not_monthly_absence(tmp_path):
    cfg = replace(config(tmp_path), end=date(2025, 2, 1))

    class Lag(FakeHTTP):
        def get(self, url, *args, **kwargs):
            if url.endswith(".CHECKSUM"):
                raise hs.Failure("not_published")
            return super().get(url, *args, **kwargs)

    result = hs.run(cfg, http=Lag({"2025-01": archive()}))
    assert result["objects"][0]["reason"] == "checksum_not_published"
    assert result["objects"][0]["state"] == "retry"


@pytest.mark.parametrize("phase", ["before_ingest", "renamed", "after_ingest", "sigint"])
def test_actual_sync_process_crash_sigint_and_restart(tmp_path, phase):
    cfg = replace(config(tmp_path), end=date(2025, 1, 2))
    original = hs.run(cfg, http=FakeHTTP({"2025-01-01": archive()}))["objects"][0]
    cfg = replace(cfg, refresh_verified=True)
    due(cfg)
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(
            "replacement.csv", "17,123.00000001,0.12345678,21,23,1735689600007000,false,True\n"
        )
    body = buf.getvalue()
    (tmp_path / "corrected.zip").write_bytes(body)
    (tmp_path / "config.json").write_text(json.dumps(cfg.payload()))
    code = """
from pathlib import Path
import hashlib, os, signal, sys, tempfile
from liqva import historical_sync as hs
base = Path(sys.argv[1]).parent
tempfile.tempdir = str(base)
body = (base / 'corrected.zip').read_bytes()
class Local(hs.HTTP):
    def get(self, url, target, maximum, config, control, **kwargs):
        checksum = hashlib.sha256(body).hexdigest()
        value = (checksum + '  ' + url.rsplit('/',1)[1].removesuffix('.CHECKSUM')).encode() if url.endswith('.CHECKSUM') else body
        target.write_bytes(value)
        return hashlib.sha256(value).hexdigest()
hs.HTTP = Local
real = hs.ingest
def ingestion(*args, **kwargs):
    if PHASE == 'before_ingest': os._exit(73)
    def hook(phase):
        if phase == 'renamed' and PHASE == 'renamed': os._exit(73)
        if phase == 'validated' and PHASE == 'sigint':
            with kwargs['control'].lock:
                signal.raise_signal(signal.SIGINT)
    result = real(*args, **kwargs, hook=hook)
    if PHASE == 'after_ingest': os._exit(73)
    return result
hs.ingest = ingestion
sys.argv = ['sync', 'run', '--config', str(base / 'config.json')]
hs.main()
""".replace("PHASE", repr(phase))
    result = child(code, cfg)
    assert result.returncode == (2 if phase == "sigint" else 73), result.stderr
    previous = progress(cfg)[0]
    assert previous["state"] == ("retry" if phase == "sigint" else "running")
    with closing(connect(cfg.output_root)) as db:
        active = snapshot(db, original["series_id"])
    if phase != "after_ingest":
        assert active["revision_id"] == original["revision_id"]
    assert verify(cfg.output_root, original["series_id"], original["revision_id"])
    due(cfg)
    restarted = hs.run(cfg, http=FakeHTTP({"2025-01-01": body}))
    assert restarted["objects"][0]["state"] == "verified"


@pytest.mark.parametrize("kind", ["checksum", "truncated", "schema", "conflict", "cancel"])
def test_failures_preserve_old_active_and_revisions(tmp_path, monkeypatch, kind):
    cfg = replace(config(tmp_path), end=date(2025, 1, 2))
    first = hs.run(cfg, http=FakeHTTP({"2025-01-01": archive()}))["objects"][0]
    root_before = {
        p.relative_to(cfg.output_root): p.read_bytes()
        for p in (cfg.output_root / ("revision-" + first["revision_id"])).rglob("*")
        if p.is_file()
    }
    cfg = replace(cfg, refresh_verified=True)
    due(cfg)
    body = archive(price="124")
    if kind == "truncated":
        body = body[:30]
    if kind == "schema":
        b = io.BytesIO()
        with zipfile.ZipFile(b, "w") as z:
            z.writestr("bad.csv", "unknown,schema\n")
        body = b.getvalue()
    if kind == "cancel":
        real = hs.ingest

        def cancel(*args, **kwargs):
            def hook(phase):
                if phase == "renamed":
                    kwargs["control"].request_cancel(2, None)

            return real(*args, **kwargs, hook=hook)

        monkeypatch.setattr(hs, "ingest", cancel)
        # A new equivalent source must reach publication rather than conflict validation.
        body = archive()
        buf = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(body)) as z, zipfile.ZipFile(buf, "w") as out:
            out.writestr("different.csv", z.read("trades.csv"))
        body = buf.getvalue()
    result = hs.run(cfg, http=FakeHTTP({"2025-01-01": body}, bad_checksum=kind == "checksum"))
    assert result["objects"][0]["state"] in ("blocked", "retry")
    with closing(connect(cfg.output_root)) as db:
        assert snapshot(db, first["series_id"])["revision_id"] == first["revision_id"]
    assert root_before
    assert all((cfg.output_root / path).read_bytes() == data for path, data in root_before.items())
    assert (
        verify(cfg.output_root, first["series_id"], first["revision_id"])["revision_id"]
        == first["revision_id"]
    )


def child(code, cfg):
    return subprocess.run(
        [sys.executable, "-B", "-c", code, str(cfg.owner_root), str(cfg.output_root)],
        env={**os.environ, "PYTHONPATH": str(Path("backend").resolve())},
        capture_output=True,
        text=True,
        timeout=15,
    )


def test_actual_app_owner_blocks_headless_and_two_headless(tmp_path):
    cfg = config(tmp_path)
    script = "from pathlib import Path; import sys; from datetime import date; from liqva.historical_sync import Config,run; c=Config(Path(sys.argv[1]),Path(sys.argv[2]),date(2025,1,1),date(2025,1,2),(('ETHUSDT','spot','no-header'),),enabled=True); print(run(c)['status'])"
    with closing(Store(cfg.owner_root)):
        result = child(script, cfg)
        assert result.returncode == 0, result.stderr
        assert "owned_by_app_or_headless" in result.stdout
        assert not cfg.output_root.exists()
    with hs.owner(cfg.owner_root):
        result = child(script, cfg)
        assert "owned_by_app_or_headless" in result.stdout
        blocked = child(
            "from liqva.storage import Store,StorageError; from pathlib import Path; import sys\ntry: Store(Path(sys.argv[1]))\nexcept StorageError as e: print(e)",
            cfg,
        )
        assert "writer_busy" in blocked.stdout
    # Binding rejects an independent owner root for an already associated v2 root.
    hs.run(cfg, http=FakeHTTP({"2025-01-01": archive()}))
    with pytest.raises(ValueError, match="owner_root_mismatch"):
        hs.run(replace(cfg, owner_root=tmp_path / "other owner"))


def test_app_borrows_actual_heavy_slot_and_waits_for_native_exit(tmp_path, monkeypatch):
    cfg = config(tmp_path)
    entered, leave = Event(), Event()

    def owned(*args):
        entered.set()
        assert leave.wait(10)
        return {"status": "ok"}

    monkeypatch.setattr(hs, "sync_owned", owned)
    with closing(Store(cfg.owner_root)) as store:
        worker = hs.AppSync(store, cfg)
        with store.heavy:
            assert worker.tick()["status"] == "heavy_busy"
        worker.start()
        assert entered.wait(5)
        closing_thread = Thread(target=worker.close)
        closing_thread.start()
        try:
            assert not store.heavy.acquire(blocking=False)
            assert (
                "owned_by_app_or_headless"
                in child(
                    "from liqva.ownership import owner; from pathlib import Path; import sys\ntry:\n with owner(Path(sys.argv[1])): print('BAD')\nexcept ValueError as e: print(e)",
                    cfg,
                ).stdout
            )
        finally:
            leave.set()
            closing_thread.join(10)
        assert not closing_thread.is_alive() and not worker.thread.is_alive()
        assert store.heavy.acquire(blocking=False)
        store.heavy.release()


def test_real_app_lifespan_runs_same_service(tmp_path, monkeypatch):
    cfg = config(tmp_path)
    path = tmp_path / "sync config.json"
    path.write_text(json.dumps(cfg.payload()))
    done = Event()

    class ObservedHTTP(FakeHTTP):
        def get(self, *args, **kwargs):
            result = super().get(*args, **kwargs)
            done.set()
            return result

    fake = ObservedHTTP({"2025-01-01": archive()})
    monkeypatch.setattr(hs, "HTTP", lambda: fake)
    with TestClient(create_app(root=cfg.owner_root, sync_config=path)) as client:
        worker = client.app.state.historical_sync
        assert done.wait(5)
        worker.close()
        assert worker.last_receipt is not None
        assert worker.last_receipt["objects"][0]["state"] in ("verified", "retry")
        assert hs.run(cfg)["status"] == "owned_by_app_or_headless"


@pytest.mark.parametrize(
    "values",
    [
        {"max_objects": 0},
        {"max_seconds": True},
        {"timeout": 31},
        {"max_attempts": 11},
        {"retry_seconds": 1},
        {"enabled": "yes"},
        {"max_download_bytes": hs.MAX_ZIP + 1},
    ],
)
def test_config_rejects_unbounded_or_coerced_values(tmp_path, values):
    with pytest.raises(ValueError):
        replace(config(tmp_path), **values)


def test_disabled_and_cli_task_preview_spaces(tmp_path):
    cfg = replace(config(tmp_path), enabled=False)
    assert hs.run(cfg)["status"] == "disabled"
    assert not cfg.owner_root.exists() and not cfg.output_root.exists()
    path = tmp_path / "config with spaces.json"
    path.write_text(json.dumps(cfg.payload()))
    script = hs.task_script(path, "Liqva-Historical-Test", 6)
    assert "-WorkingDirectory" in script and "historical_sync.py" in script
    assert str(path) in script and "IgnoreNew" in script and "-Force" not in script
    result = subprocess.run(
        [sys.executable, "scripts/historical_sync.py", "task-install", "--config", str(path)],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["status"] == "preview"
    remove = hs.task_script(path, "Liqva-Historical-Test", 6, True)
    assert "Unregister-ScheduledTask" in remove
    assert not cfg.owner_root.exists()


def test_opt_in_task_apply_is_exact_and_mocked(tmp_path, monkeypatch, capsys):
    cfg = config(tmp_path)
    path = tmp_path / "config 'with spaces'.json"
    path.write_text(json.dumps(cfg.payload()))
    calls = []

    def registration(command, **kwargs):
        calls.append(command)
        assert kwargs["timeout"] == 30
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(hs.subprocess, "run", registration)
    monkeypatch.setattr(hs.sys, "platform", "win32")
    for command in ("task-install", "task-remove"):
        monkeypatch.setattr(hs.sys, "argv", ["sync", command, "--config", str(path)])
        hs.main()
        assert json.loads(capsys.readouterr().out)["status"] == "preview"
        assert not calls
    for command in ("task-install", "task-remove"):
        monkeypatch.setattr(hs.sys, "argv", ["sync", command, "--config", str(path), "--apply"])
        hs.main()
        assert json.loads(capsys.readouterr().out)["status"] == "applied"
    assert len(calls) == 2
    assert calls[0][:4] == ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command"]
    assert "Register-ScheduledTask" in calls[0][-1]
    assert "Unregister-ScheduledTask" in calls[1][-1]
    assert not cfg.owner_root.exists()


def test_cli_plan_has_no_environment_or_runtime_dependency(tmp_path):
    cfg = config(tmp_path)
    path = tmp_path / "config with spaces.json"
    path.write_text(json.dumps(cfg.payload()))
    env = dict(os.environ)
    env.pop("PYTHONPATH", None)
    result = subprocess.run(
        [
            sys.executable,
            str(Path("scripts/historical_sync.py").resolve()),
            "plan",
            "--config",
            str(path),
        ],
        cwd=tmp_path,
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert result.returncode == 0, result.stderr
    assert len(json.loads(result.stdout)["objects"]) == 2
    assert not cfg.output_root.exists() and not cfg.owner_root.exists()


@pytest.mark.parametrize(
    "change",
    [
        {"owner_root": "relative"},
        {"mystery": 1},
        {"instruments": [["BTCUSDT", "spot", "guessed"]]},
        {"end": "2024-01-01"},
    ],
)
def test_effective_config_rejects_invalid_operator_json(tmp_path, change):
    values = {**config(tmp_path).payload(), **change}
    path = tmp_path / "bad.json"
    path.write_text(json.dumps(values))
    with pytest.raises((ValueError, TypeError)):
        hs.load_config(path)
    assert not (tmp_path / "owner with spaces").exists()


def test_duplicate_config_key_rejected(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text('{"enabled": true, "enabled": false}')
    with pytest.raises(ValueError, match="duplicate"):
        hs.load_config(path)


@pytest.mark.parametrize(
    "url",
    [
        "https://evil.test/data/x",
        "http://data.binance.vision/data/x",
        "https://data.binance.vision@evil.test/",
        "https://data.binance.vision:443/data/x",
        "https://data.binance.vision/data/../x",
    ],
)
def test_endpoint_allowlist(url):
    with pytest.raises(hs.Failure):
        hs.checked_url(url)


class Response:
    def __init__(self, status=200, body=b"tiny", headers=None):
        self.status, self.body, self.headers = status, io.BytesIO(body), headers or {}

    def getheader(self, key):
        return self.headers.get(key)

    def read1(self, size):
        return self.body.read(size)


@pytest.mark.parametrize(
    "kind,reason",
    [
        ("404", "not_published"),
        ("429", "rate_limited"),
        ("timeout", "timeout"),
        ("offline", "offline_or_interrupted_download"),
        ("redirect", "redirect_or_url_forbidden"),
        ("truncated", "incomplete_download"),
        ("cap", "download_size_limit"),
    ],
)
def test_actual_http_bounded_errors_and_close(tmp_path, monkeypatch, kind, reason):
    closed, requests = [], []

    class Connection:
        def __init__(self, *args, **kwargs):
            assert 0 < kwargs["timeout"] <= 10

        def request(self, *args, **kwargs):
            requests.append(args)
            if kind == "timeout":
                raise TimeoutError()
            if kind == "offline":
                raise OSError()

        def getresponse(self):
            if kind in ("404", "429"):
                return Response(int(kind), headers={"Retry-After": "900"})
            if kind == "redirect":
                return Response(302, headers={"Location": "https://evil.test/archive"})
            return Response(headers={"Content-Length": "999" if kind == "cap" else "10"})

        def close(self):
            closed.append(True)

    monkeypatch.setattr(hs.http.client, "HTTPSConnection", Connection)
    cfg = config(tmp_path)
    url = hs.plan(cfg, datetime.now(timezone.utc))[0].url
    with pytest.raises(hs.Failure, match=reason) as error:
        hs.HTTP().get(url, tmp_path / "download", 100, cfg, hs.SyncControl(30))
    assert len(requests) == len(closed) == 1
    if kind == "429":
        assert error.value.retry_after == 900


def test_actual_http_success_checks_each_redirect_and_complete_bytes(tmp_path, monkeypatch):
    cfg = config(tmp_path)
    item = hs.plan(cfg, datetime.now(timezone.utc))[0]
    responses = [
        Response(302, headers={"Location": item.url}),
        Response(body=b"abcd", headers={"Content-Length": "4"}),
    ]
    closed = []

    class Connection:
        def __init__(self, *args, **kwargs):
            pass

        def request(self, method, path, **kwargs):
            assert method == "GET" and path == hs.checked_url(item.url)

        def getresponse(self):
            return responses.pop(0)

        def close(self):
            closed.append(True)

    monkeypatch.setattr(hs.http.client, "HTTPSConnection", Connection)
    target = tmp_path / "complete.zip"
    digest = hs.HTTP().get(item.url, target, 4, cfg, hs.SyncControl(30))
    assert target.read_bytes() == b"abcd" and digest == hashlib.sha256(b"abcd").hexdigest()
    assert len(closed) == 2
