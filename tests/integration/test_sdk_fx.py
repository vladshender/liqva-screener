"""Hand-packed quote oracle and reader integrity/lifetime; isolated roots only."""

from dataclasses import replace
from contextlib import closing, nullcontext
from decimal import Decimal
import hashlib
import json
import sqlite3
import struct
from threading import Event, Thread

import duckdb
import pytest

from liqva import fx_store as fx
from liqva.crypto_ingest import Control
from liqva.domain.v2 import TimeRange
from liqva.fx import Limits, QuoteRecord
from liqva.ownership import owner
from liqva.sdk_fx import FXReadLimits, open_fx_reader
from liqva.storage import Store, canonical
from tests.integration.test_fx_store import HOUR, WIRE, ingest, rewrite_manifest, source, verify

POLICY = {"null_time_policy": "include-diagnostics"}


def opened(tmp_path, **kwargs):
    return open_fx_reader(tmp_path / "fx", owner_root=tmp_path / "owner", **kwargs)


def scan(tmp_path, ref, bounds=TimeRange(0, HOUR), **kwargs):
    with opened(tmp_path) as reader:
        stream = reader.iter_batches(ref, bounds, **POLICY, **kwargs)
        rows = tuple(row for batch in stream for row in batch)
        assert stream.status == "complete"
        return rows, stream.summary


def frozen(tmp_path, result, profile):
    with opened(tmp_path) as reader:
        return reader.dataset_ref(revision_id=result["revision_id"], profile=profile)


@pytest.mark.parametrize("symbol", ["EURUSD", "USDJPY"])
@pytest.mark.parametrize("day", [False, True])
def test_exact_hand_oracle_range_quarantine_batches(tmp_path, symbol, day):
    width_ms = 86400000 if day else 3600000
    # Equal duplicate is row-valid; backward is invalid, crossed/NaN retain all bits.
    raw = WIRE * 2 + struct.pack(">IIIII", 0, 100, 101, 0x7FC00001, 0xBF800000)
    raw += struct.pack(">IIIII", width_ms, 0xFFFFFFFF, 1, 0x80000000, 1)
    value = source(tmp_path, raw, symbol=symbol, day=day)
    result = ingest(tmp_path, value, limits=replace(Limits(), batch=2))
    ref = frozen(tmp_path, result, value.profile)
    outputs = [scan(tmp_path, ref, TimeRange(0, 2000), batch_rows=n) for n in (1, 2, 3)]
    assert outputs[0] == outputs[1] == outputs[2]
    rows, summary = outputs[0]
    assert [r[0] for r in rows] == [0, 1, 2, 3]
    assert [r[2] for r in rows] == [1000, 1000, 0, None]
    assert rows[0][3:7] == (123456, 123450, 0x3FC00000, 1)
    assert rows[3][3:7] == (0xFFFFFFFF, 1, 0x80000000, 1)
    assert rows[1][10:12] == (True, ("duplicate", "equal_timestamp"))
    assert rows[2][11] == (
        "crossed_quote",
        "ask_invalid_size",
        "bid_invalid_size",
        "backward_offset",
    )
    assert rows[3][11] == ("offset_outside_object",)
    assert all(r[7] == value.sha256 and r[12] == result["object_id"] for r in rows)
    quote = QuoteRecord(value.profile, 0, value.sha256, 0, 1, 1000, *rows[0][3:7], ())
    assert quote.price("ask") == Decimal("123.456" if symbol == "USDJPY" else "1.23456")
    assert quote.size("ask") == Decimal("1.5")
    assert quote.size("bid") == Decimal(
        "1.40129846432481707092372958328991613128026194187651577175706828388979108268586060148663818836212158203125E-45"
    )
    assert (summary.selected_rows, summary.selected_invalid, summary.selected_null_time) == (
        4,
        2,
        1,
    )
    assert (summary.returned_rows, summary.returned_invalid, summary.returned_null_time) == (
        4,
        2,
        1,
    )
    quality = json.loads(summary.quality_json)[result["object_id"]]
    assert quality["reasons"]["offset_outside_object"] == 1
    assert quality["coverage"] == quality["calendar"] == "unknown"
    # Half-open upper edge excludes both timestamp1000 rows; diagnostic survives.
    edges, _ = scan(tmp_path, ref, TimeRange(0, 1000), columns=("source_ordinal", "time_us"))
    assert edges == ((2, 0), (3, None))
    edges, _ = scan(tmp_path, ref, TimeRange(1000, 1001), columns=("source_ordinal",))
    assert edges == ((0,), (1,), (3,))


def test_frozen_revision_append_restart_identity_and_foreign_root(tmp_path):
    value = source(tmp_path)
    old = ingest(tmp_path, value)
    ref = frozen(tmp_path, old, value.profile)
    before = scan(tmp_path, ref)
    ingest(tmp_path, source(tmp_path, WIRE * 2, origin=HOUR))
    assert scan(tmp_path, ref) == before
    foreign = tmp_path / "foreign"
    foreign.mkdir()
    foreign_value = source(foreign)
    ingest(foreign, foreign_value)
    with opened(foreign) as reader:
        stream = reader.iter_batches(ref, TimeRange(0, HOUR), **POLICY)
        with pytest.raises(ValueError, match="fx_ref_mismatch"):
            next(stream)
        assert stream.status == "failed"
    for bad in (
        replace(ref, manifest_sha256="0" * 64),
        replace(ref, revision_id="0" * 32),
        replace(ref, profile=replace(value.profile, price_scale=3)),
    ):
        with pytest.raises(ValueError):
            scan(tmp_path, bad)
    with opened(tmp_path) as reader:
        for revision in (None, "current", "latest"):
            with pytest.raises(ValueError):
                reader.dataset_ref(revision_id=revision, profile=value.profile)
        with pytest.raises(TypeError):
            reader.dataset_ref(pin_id="named")
    for capability in ("volume", "Delta", "CVD", "Footprint", "bars", "asof", "execution"):
        with pytest.raises(ValueError, match="unsupported_quote_capability"):
            ref.require(capability)


def test_selected_pruning_empty_and_declared_object_order(tmp_path):
    later = source(tmp_path, origin=HOUR)
    ingest(tmp_path, later)
    early = source(tmp_path)
    ingest(tmp_path, early)
    other = source(tmp_path, symbol="USDJPY")
    result = ingest(tmp_path, other)
    manifest = verify(tmp_path)
    ref = frozen(tmp_path, result, early.profile)
    rows, summary = scan(
        tmp_path, ref, TimeRange(0, 2 * HOUR), columns=("origin_us", "source_ordinal")
    )
    assert rows == ((0, 0), (HOUR, 0))
    assert len(summary.selected_objects) == 2
    # Unrelated instrument and nonoverlapping time: malformed bytes never opened.
    for obj in manifest["objects"].values():
        if obj["profile"]["instrument"]["symbol"] == "USDJPY" or obj["origin_us"] == HOUR:
            (tmp_path / "fx" / obj["artifacts"][0]["path"]).write_bytes(b"unselected-corrupt")
    assert scan(tmp_path, ref)[0]
    rows, summary = scan(tmp_path, ref, TimeRange(3 * HOUR, 4 * HOUR))
    assert rows == () and summary.selected_objects == () and summary.coverage == "unknown"
    # No matching timestamps in a selected object is an empty scan too.
    assert scan(tmp_path, ref, TimeRange(2000, 3000))[0] == ()
    with pytest.raises(ValueError, match="invalid_range"):
        TimeRange(0, 0)


@pytest.mark.parametrize("kind", ["missing", "bytes", "schema", "codec", "facts", "quality"])
def test_selected_integrity_before_first_yield(tmp_path, kind):
    value = source(tmp_path, WIRE * 3)
    result = ingest(tmp_path, value, limits=replace(Limits(), batch=1))
    manifest = verify(tmp_path)
    obj = manifest["objects"][result["object_id"]]
    part = obj["artifacts"][-1]
    path = tmp_path / "fx" / part["path"]
    if kind == "missing":
        path.unlink()
    elif kind == "bytes":
        path.write_bytes(b"broken")
    elif kind == "quality":
        obj["quality"]["coverage"] = "complete"
        rewrite_manifest(tmp_path, manifest)
    else:
        with duckdb.connect() as db:
            db.execute("CREATE TABLE replacement AS SELECT * FROM read_parquet(?)", [str(path)])
            if kind == "schema":
                db.execute("ALTER TABLE replacement ALTER ask_units TYPE UBIGINT")
            if kind == "facts":
                db.execute("UPDATE replacement SET time_us=999")
            path.unlink()
            codec = "SNAPPY" if kind == "codec" else "ZSTD"
            db.execute(f"COPY replacement TO ? (FORMAT PARQUET, COMPRESSION {codec})", [str(path)])
        part["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        part["bytes"] = path.stat().st_size
        rewrite_manifest(tmp_path, manifest)
    # Fresh ref deliberately accepts the rewritten manifest; B1 verification must catch semantics.
    ref = frozen(tmp_path, result, value.profile)
    with opened(tmp_path) as reader:
        stream = reader.iter_batches(ref, TimeRange(0, HOUR), batch_rows=1, **POLICY)
        with pytest.raises((ValueError, FileNotFoundError)):
            next(stream)
        assert stream.status == "failed" and stream.summary is None


@pytest.mark.parametrize("change", ["artifact", "manifest"])
def test_mutation_after_yield_never_fake_complete(tmp_path, change):
    value = source(tmp_path, WIRE * 3)
    result = ingest(tmp_path, value)
    manifest = verify(tmp_path)
    ref = frozen(tmp_path, result, value.profile)
    with opened(tmp_path) as reader:
        stream = reader.iter_batches(ref, TimeRange(0, HOUR), batch_rows=1, **POLICY)
        assert next(stream)
        if change == "artifact":
            part = next(iter(manifest["objects"].values()))["artifacts"][0]
            (tmp_path / "fx" / part["path"]).write_bytes(b"changed-after-yield")
        else:
            (tmp_path / "fx" / f"revision-{ref.revision_id}" / "manifest.json").write_text("{}")
        with pytest.raises(ValueError):
            list(stream)
        assert stream.status == "failed"


@pytest.mark.parametrize("mode", ["early", "context", "cancel", "signal", "unstarted"])
def test_terminal_lifetime_and_one_stream(tmp_path, mode):
    value = source(tmp_path, WIRE * 3)
    result = ingest(tmp_path, value)
    ref = frozen(tmp_path, result, value.profile)
    control = Control()
    with opened(tmp_path, control=control) as reader:
        stream = reader.iter_batches(ref, TimeRange(0, HOUR), batch_rows=1, **POLICY)
        if mode != "unstarted":
            next(stream)
        if mode in ("cancel", "signal"):
            control.cancel() if mode == "cancel" else control.request_cancel(2, None)
            with pytest.raises(ValueError, match="ingest_cancelled"):
                next(stream)
            assert stream.status == "failed"
        if mode == "early":
            stream.close()
            assert stream.status == "incomplete"
            assert list(stream) == []
        with pytest.raises(
            ValueError, match="ingest_cancelled" if control.is_cancelled() else "fx_one_stream"
        ):
            reader.iter_batches(ref, TimeRange(0, HOUR), **POLICY)
        with pytest.raises(ValueError, match="owned_by_app"):
            with owner(tmp_path / "owner"):
                pass
    assert control.native is None and reader.closed
    assert stream.status == ("failed" if mode in ("cancel", "signal") else "incomplete")
    with owner(tmp_path / "owner"), owner(tmp_path / "fx"):
        pass


@pytest.mark.parametrize("app_owner", [True, False])
@pytest.mark.parametrize("finish", ["early", "exhausted", "cancel"])
def test_delayed_actual_native_close_holds_app_heavy_and_fx_owner(
    tmp_path, monkeypatch, app_owner, finish
):
    value = source(tmp_path)
    result = ingest(tmp_path, value)
    ref = frozen(tmp_path, result, value.profile)
    entered, release, finished = Event(), Event(), Event()
    original = fx._connect_native
    errors = []

    class Delayed:
        def __init__(self):
            self.native = original()

        def __getattr__(self, key):
            return getattr(self.native, key)

        def close(self):
            entered.set()
            assert release.wait(10)
            self.native.close()

    monkeypatch.setattr(fx, "_connect_native", Delayed)
    with closing(Store(tmp_path / "owner")) if app_owner else nullcontext(None) as store:
        control = Control()

        def worker():
            try:
                options = {"store": store} if app_owner else {"owner_root": tmp_path / "owner"}
                with open_fx_reader(tmp_path / "fx", control=control, **options) as reader:
                    stream = reader.iter_batches(ref, TimeRange(0, HOUR), **POLICY)
                    next(stream)
                    if finish == "exhausted":
                        assert list(stream) == [] and stream.status == "complete"
                    elif finish == "cancel":
                        control.cancel()
                assert (
                    stream.status
                    == {"early": "incomplete", "cancel": "failed", "exhausted": "complete"}[finish]
                )
            except BaseException as exc:
                errors.append(exc)
            finally:
                finished.set()

        thread = Thread(target=worker)
        thread.start()
        try:
            assert entered.wait(10)
            assert not finished.is_set() and control.native is not None
            if app_owner:
                assert not store.heavy.acquire(blocking=False)
            with pytest.raises(ValueError, match="owned_by_app"):
                with owner(tmp_path / "owner"):
                    pass
            with pytest.raises(ValueError, match="owned_by_app"):
                with owner(tmp_path / "fx"):
                    pass
        finally:
            release.set()
            thread.join(15)
        assert not thread.is_alive() and not errors
        assert control.native is None
        if app_owner:
            assert store.heavy.acquire(blocking=False)
            store.heavy.release()


def snapshot(root):
    return {
        str(p.relative_to(root)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in root.rglob("*")
        if p.is_file() and p.name != "writer.lock"
    }


def test_read_only_no_initialization_or_metadata_mutation(tmp_path):
    with pytest.raises(ValueError):
        with opened(tmp_path):
            pass
    assert not (tmp_path / "fx").exists() and not (tmp_path / "owner").exists()
    value = source(tmp_path)
    result = ingest(tmp_path, value)
    ref = frozen(tmp_path, result, value.profile)
    before = snapshot(tmp_path / "fx")
    with opened(tmp_path) as reader:
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            reader.db.execute("DELETE FROM active")
        stream = reader.iter_batches(ref, TimeRange(0, HOUR), **POLICY)
        list(stream)
    assert snapshot(tmp_path / "fx") == before
    foreign_owner = tmp_path / "other-owner"
    with owner(foreign_owner):
        pass
    with pytest.raises(ValueError, match="fx_marker_or_owner_mismatch"):
        with open_fx_reader(tmp_path / "fx", owner_root=foreign_owner):
            pass


def test_bounds_projection_and_payload_limits(tmp_path):
    value = source(tmp_path, WIRE * 3)
    result = ingest(tmp_path, value, limits=replace(Limits(), batch=1))
    ref = frozen(tmp_path, result, value.profile)
    for limits in (FXReadLimits(artifacts=1), FXReadLimits(artifact_bytes=1)):
        with opened(tmp_path, limits=limits) as reader:
            stream = reader.iter_batches(ref, TimeRange(0, HOUR), **POLICY)
            with pytest.raises(ValueError, match="fx_selected"):
                next(stream)
            assert stream.status == "failed"
    with opened(tmp_path) as reader:
        for kwargs in (
            {"columns": ("volume",)},
            {"columns": ()},
            {"columns": ("time_us",) * 2},
            {"batch_rows": True},
            {"batch_rows": 4097},
            {"batch_bytes": 0},
            {"null_time_policy": "drop"},
        ):
            with pytest.raises(ValueError):
                reader.iter_batches(ref, TimeRange(0, HOUR), **(POLICY | kwargs))
        stream = reader.iter_batches(
            ref, TimeRange(0, HOUR), columns=("source_ordinal",), batch_bytes=9, **POLICY
        )
        batches = list(stream)
        assert all(len(canonical(b).encode()) <= 9 for b in batches)
        assert tuple(r for b in batches for r in b) == ((0,), (1,), (2,))
    with opened(tmp_path) as reader:
        stream = reader.iter_batches(ref, TimeRange(0, HOUR), batch_bytes=2, **POLICY)
        with pytest.raises(ValueError, match="fx_batch_byte_limit"):
            next(stream)


def test_reader_log_lifecycle_sanitized_and_bounded(tmp_path, capsys):
    value = source(tmp_path, WIRE * 3)
    result = ingest(tmp_path, value)
    ref = frozen(tmp_path, result, value.profile)
    log = tmp_path / "owner-logs/events.jsonl"
    log.write_text("")
    scan(tmp_path, ref, batch_rows=1)
    with opened(tmp_path) as reader:
        reader.iter_batches(ref, TimeRange(0, HOUR), **POLICY)
    with opened(tmp_path) as reader:
        stream = reader.iter_batches(ref, TimeRange(0, HOUR), **POLICY)
        next(stream)
        reader.control.cancel()
    events = [json.loads(line) for line in log.read_text().splitlines()]
    reader_events = [e for e in events if e["event"].startswith("fx_reader_")]
    assert [e["event"] for e in reader_events] == [
        "fx_reader_started",
        "fx_reader_complete",
        "fx_reader_started",
        "fx_reader_incomplete",
        "fx_reader_started",
        "fx_reader_failed",
    ]
    assert reader_events[-1]["reason"] == "cancelled"
    assert reader_events[0]["operation_id"] == reader_events[1]["operation_id"]
    assert value.sha256 not in log.read_text()  # no raw facts/provenance paths logged
    capsys.readouterr()


@pytest.mark.parametrize("damage", ["lock", "schema", "marker", "manifest"])
def test_missing_or_unsupported_store_is_read_only_failure(tmp_path, damage):
    value = source(tmp_path)
    result = ingest(tmp_path, value)
    if damage == "lock":
        (tmp_path / "fx" / "writer.lock").unlink()
    elif damage == "schema":
        with sqlite3.connect(tmp_path / "fx" / "fx.sqlite3") as db:
            db.execute("PRAGMA user_version=99")
    elif damage == "marker":
        (tmp_path / "fx" / "fx-store.json").write_text("{}")
    else:
        (tmp_path / "fx" / f"revision-{result['revision_id']}" / "manifest.json").unlink()
    before = snapshot(tmp_path / "fx")
    with pytest.raises((ValueError, FileNotFoundError)):
        frozen(tmp_path, result, value.profile)
    assert snapshot(tmp_path / "fx") == before
    if damage == "lock":
        assert not (tmp_path / "fx" / "writer.lock").exists()


def test_empty_source_busy_closed_owner_and_object_limit(tmp_path):
    empty = source(tmp_path, raw=b"")
    result = ingest(tmp_path, empty)
    ref = frozen(tmp_path, result, empty.profile)
    rows, summary = scan(tmp_path, ref)
    assert rows == () and summary.selected_rows == 0
    assert json.loads(summary.quality_json)[result["object_id"]]["source"] == "empty"
    ingest(tmp_path, source(tmp_path, origin=HOUR))
    latest = ingest(tmp_path, source(tmp_path, origin=2 * HOUR))
    ref = frozen(tmp_path, latest, empty.profile)
    with opened(tmp_path, limits=FXReadLimits(objects=1)) as reader:
        stream = reader.iter_batches(ref, TimeRange(0, 3 * HOUR), **POLICY)
        with pytest.raises(ValueError, match="fx_selected_limit"):
            next(stream)
    store = Store(tmp_path / "owner")
    try:
        assert store.heavy.acquire(blocking=False)
        try:
            with pytest.raises(ValueError, match="capacity_busy"):
                with open_fx_reader(tmp_path / "fx", store=store):
                    pass
        finally:
            store.heavy.release()
    finally:
        store.close()
    with pytest.raises(ValueError, match="fx_owner_closed"):
        with open_fx_reader(tmp_path / "fx", store=store):
            pass


def test_contained_artifact_links_and_control_busy(tmp_path, monkeypatch):
    value = source(tmp_path)
    result = ingest(tmp_path, value)
    ref = frozen(tmp_path, result, value.profile)
    control = Control()
    sentinel = object()
    control.native = sentinel
    with pytest.raises(ValueError, match="fx_control_busy"):
        with opened(tmp_path, control=control):
            pass
    assert control.native is sentinel
    with owner(tmp_path / "owner"), owner(tmp_path / "fx"):
        pass
    # Exercise the reused single-link guard without requiring sandbox hardlink creation.
    manifest = verify(tmp_path)
    part = next(iter(manifest["objects"].values()))["artifacts"][0]
    import os
    from types import SimpleNamespace

    original = os.fstat
    artifact_inode = (tmp_path / "fx" / part["path"]).stat().st_ino

    def linked(fd):
        stat = original(fd)
        if stat.st_ino != artifact_inode:
            return stat
        return SimpleNamespace(st_nlink=2, st_size=stat.st_size, st_mode=stat.st_mode)

    with opened(tmp_path) as reader:
        monkeypatch.setattr(os, "fstat", linked)
        with pytest.raises(ValueError):
            list(reader.iter_batches(ref, TimeRange(0, HOUR), **POLICY))
    assert (tmp_path / "fx" / part["path"]).is_file()


def test_manifest_hash_is_exact_wire_and_consumer_error_is_failed(tmp_path):
    value = source(tmp_path, WIRE * 2)
    result = ingest(tmp_path, value)
    ref = frozen(tmp_path, result, value.profile)
    path = tmp_path / "fx" / f"revision-{ref.revision_id}" / "manifest.json"
    wire = path.read_text() + "\n"
    path.write_bytes(wire.encode())
    with sqlite3.connect(tmp_path / "fx" / "fx.sqlite3") as db:
        db.execute(
            "UPDATE revisions SET manifest=?,sha256=? WHERE id=?",
            [wire, hashlib.sha256(wire.encode()).hexdigest(), ref.revision_id],
        )
    with pytest.raises(ValueError, match="fx_ref_mismatch"):
        scan(tmp_path, ref)
    ref = frozen(tmp_path, result, value.profile)
    assert ref.manifest_sha256 == hashlib.sha256(wire.encode()).hexdigest()
    with pytest.raises(RuntimeError, match="sentinel-private"):
        with opened(tmp_path) as reader:
            stream = reader.iter_batches(ref, TimeRange(0, HOUR), batch_rows=1, **POLICY)
            next(stream)
            raise RuntimeError("sentinel-private")
    assert stream.status == "failed" and reader.closed
    assert "sentinel-private" not in (tmp_path / "owner-logs/events.jsonl").read_text()
