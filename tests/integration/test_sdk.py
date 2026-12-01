"""Independent tiny exact oracle, observed file accesses and native lifetime probes."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import sqlite3
from threading import Event

import pytest

from liqva import crypto_ingest, sdk
from liqva.crypto_ingest import Control, ingest, writer_root
from liqva.dataset_pins import create_owned, metadata, resolve
from liqva.domain.v2 import DAY_US, MAX_TIME_US, MarketType, TimeRange
from liqva.ownership import owner
from liqva.sdk import open_reader
from liqva.storage import Store, canonical
from tests.integration.test_crypto_ingest import FIRST, ID, LAST, row, source
from tests.integration.test_dataset_pins import immutable_bytes, replace_manifest, seeded

START = 1735689600000000
BOUNDS = TimeRange(START, START + DAY_US * 3)
COLS = ("source_event_id", "trade_time_us", "price", "qty_base", "first_trade_id", "last_trade_id")
EXPECTED = [
    (
        Decimal(2),
        START + 7000,
        Decimal("124.25000000"),
        Decimal("0.20000000"),
        Decimal(FIRST),
        Decimal(LAST),
    ),
    (
        Decimal(ID),
        START + 7000,
        Decimal("123.00000001"),
        Decimal("0.12345678"),
        Decimal(FIRST),
        Decimal(LAST),
    ),
    (
        Decimal(3),
        START + 8000,
        Decimal("123.00000001"),
        Decimal("0.12345678"),
        Decimal(FIRST),
        Decimal(LAST),
    ),
]


def scan(root, owner_root, pin, bounds=BOUNDS, cols=COLS, batch=1):
    with open_reader(root, owner_root=owner_root) as reader:
        ref = reader.dataset_ref(pin_id=pin["pin_id"])
        stream = reader.iter_batches(ref, bounds, cols, batch_rows=batch)
        batches = list(stream)
        assert stream.status == "complete"
        assert all(len(b) <= batch for b in batches)
        return [r for b in batches for r in b], stream, ref


def logical_db(root):
    with metadata(root) as db:
        return tuple(db.iterdump())


@pytest.mark.parametrize("market", [MarketType.SPOT, MarketType.PERP])
@pytest.mark.parametrize("symbol", ["BTCUSDT", "ETHUSDT", "SOLUSDT"])
def test_six_exact_identities_old_pin_order_batches_no_mutation(tmp_path, symbol, market):
    item = source(
        tmp_path,
        [
            row(market=market, event_id="3", offset=8),
            row(market=market),
            row(market=market, event_id="2", price="124.25", qty="0.2"),
        ],
        symbol=symbol,
        market=market,
    )
    root, owner_root = tmp_path / "v2", tmp_path / "owner"
    revision = ingest(item, root)["revision_id"]
    pin = create_owned(root, item.series.id, revision)
    ingest(
        source(
            tmp_path,
            [row("2025-01-02", market=market, event_id="99")],
            symbol=symbol,
            market=market,
            period="2025-01-02",
            name="new",
        ),
        root,
    )
    before, db_before = immutable_bytes(root), logical_db(root)
    for batch in [1, 2, 4096]:
        facts, stream, ref = scan(root, owner_root, pin, batch=batch)
        assert facts == EXPECTED
        assert ref.series_id == item.series.id and ref.revision_id == revision
        assert ref.instrument_id == item.series.instrument.id
        assert json.loads(ref.identity_json) == item.series.payload()
        provenance = json.loads(ref.provenance_json)
        assert provenance["available_at_evidence"] == "missing"
        assert provenance["historical_spec_evidence"] == "unqualified"
        assert stream.summary.observed_days == ("2025-01-01",)
        assert stream.summary.unobserved_days == ("2025-01-02", "2025-01-03")
        assert stream.summary.coverage == "unknown"
        assert stream.summary.integrity_scope == "selected-artifacts-only"
        assert json.loads(stream.summary.quality_json) == {
            "2025-01-01": {
                "coverage": "unknown",
                "reasons": ["observations-do-not-prove-completeness"],
            }
        }
    assert immutable_bytes(root) == before and logical_db(root) == db_before
    with open_reader(root, owner_root=owner_root) as reader:
        explicit = reader.dataset_ref(series_id=item.series.id, revision_id=revision)
        assert replace(explicit, pin_id=pin["pin_id"]) == ref


def test_microsecond_projection_empty_observed_and_unobserved(tmp_path):
    root, _, _, pin = seeded(tmp_path)
    own = tmp_path / "owner"
    assert scan(root, own, pin, TimeRange(START + 7000, START + 7001), ("price",))[0] == [
        (Decimal("123.00000001"),)
    ]
    for bounds in [TimeRange(START + 6999, START + 7000), TimeRange(START + 7001, START + 7002)]:
        facts, stream, _ = scan(root, own, pin, bounds)
        assert facts == [] and stream.summary.observed_days == ("2025-01-01",)
        assert stream.summary.coverage == "unknown"  # observed does not mean complete
    facts, stream, _ = scan(root, own, pin, TimeRange(0, 1))
    assert facts == [] and stream.summary.unobserved_days == ("1970-01-01",)
    assert scan(root, own, pin, TimeRange(MAX_TIME_US - 1, MAX_TIME_US))[0] == []


def test_pruning_observed_accesses_and_shared_origin(tmp_path, monkeypatch):
    root, series, _, pin = seeded(tmp_path)
    new = ingest(
        source(tmp_path, [row("2025-01-02", event_id="2")], period="2025-01-02", name="new"), root
    )
    pin = create_owned(root, series, new["revision_id"])
    _, manifest = resolve(root, pin["pin_id"])
    excluded = root / manifest["partitions"]["2025-01-02"]["path"]
    excluded.write_bytes(b"unrelated-corrupt-file")
    accesses = []
    native_accesses = []
    original = crypto_ingest.contained_open
    connect = sdk.duckdb.connect

    class TracedNative:
        def __init__(self, *args, **kwargs):
            self.native = connect(*args, **kwargs)

        def __getattr__(self, key):
            return getattr(self.native, key)

        def from_parquet(self, path):
            native_accesses.append(path)
            return self.native.from_parquet(path)

        def execute(self, query, params=None):
            if "read_parquet(?)" in query or "parquet_metadata(?)" in query:
                native_accesses.append(params[0])
            return self.native.execute(query, params)

    def observed(root, path):
        accesses.append(path)
        return original(root, path)

    monkeypatch.setattr(crypto_ingest, "contained_open", observed)
    monkeypatch.setattr(sdk.duckdb, "connect", TracedNative)
    facts, _, _ = scan(root, tmp_path / "owner", pin, TimeRange(START, START + DAY_US))
    assert facts == [EXPECTED[1]]
    assert [p for p in accesses if p.endswith(".parquet")] == [
        manifest["partitions"]["2025-01-01"]["path"]
    ]
    assert len(native_accesses) == 3  # schema/semantic view, codec, projected scan
    assert {Path(p) for p in native_accesses} == {
        root / manifest["partitions"]["2025-01-01"]["path"]
    }
    with pytest.raises(ValueError, match="artifact_corrupt"):
        scan(root, tmp_path / "owner", pin)


@pytest.mark.parametrize("damage", ["missing", "corrupt", "hardlink"])
def test_selected_artifact_failure_no_fallback(tmp_path, damage):
    root, _, _, pin = seeded(tmp_path)
    _, manifest = resolve(root, pin["pin_id"])
    path = root / manifest["partitions"]["2025-01-01"]["path"]
    if damage == "missing":
        path.unlink()
    elif damage == "corrupt":
        path.write_bytes(b"corrupt")
    else:
        (tmp_path / "linked").hardlink_to(path)
    with open_reader(root, owner_root=tmp_path / "owner") as reader:
        ref = reader.dataset_ref(pin_id=pin["pin_id"])
        stream = reader.iter_batches(ref, BOUNDS)
        with pytest.raises((OSError, ValueError)):
            next(stream)
        assert stream.status == "failed" and stream.summary is None


@pytest.mark.parametrize("damage", ["unsafe", "cross-series", "missing-origin", "missing-manifest"])
def test_declared_reference_failures(tmp_path, damage):
    root, series, revision, pin = seeded(tmp_path)
    if damage == "missing-manifest":
        (root / ("revision-" + revision) / "manifest.json").unlink()
    else:
        foreign = ingest(source(tmp_path, [row()], symbol="ETHUSDT", name="foreign"), root)[
            "revision_id"
        ]

        def change(m):
            m["partitions"]["2025-01-01"]["path"] = (
                "../outside.parquet"
                if damage == "unsafe"
                else "revision-" + foreign + "/2025-01-01.parquet"
            )

        replace_manifest(root, revision, change)
        if damage == "missing-origin":
            with sqlite3.connect(root / "crypto-v2.sqlite3") as db:
                db.execute("DELETE FROM revisions WHERE id=?", [foreign])
    with pytest.raises((ValueError, OSError)):
        with open_reader(root, owner_root=tmp_path / "owner") as reader:
            reader.dataset_ref(series_id=series, revision_id=revision)


def test_ref_immutable_and_checked_against_pin(tmp_path):
    root, _, _, pin = seeded(tmp_path)
    with open_reader(root, owner_root=tmp_path / "owner") as reader:
        ref = reader.dataset_ref(pin_id=pin["pin_id"])
        with pytest.raises(ValueError, match="sdk_ref_mismatch"):
            list(reader.iter_batches(replace(ref, manifest_sha256="0" * 64), BOUNDS))


@pytest.mark.parametrize("action", ["early", "cancel", "error", "exhaust"])
def test_actual_close_holds_shared_heavy_and_os_owner(tmp_path, monkeypatch, action):
    root, _, _, pin = seeded(tmp_path)
    store = Store(tmp_path / "owner")
    control = Control()
    close_entered, release_close = Event(), Event()
    connect = sdk.duckdb.connect

    class DelayedClose:
        def __init__(self, *a, **kw):
            self.native = connect(*a, **kw)

        def __getattr__(self, key):
            return getattr(self.native, key)

        def close(self):
            close_entered.set()
            assert release_close.wait(10)
            self.native.close()

    monkeypatch.setattr(sdk.duckdb, "connect", DelayedClose)
    holder = []

    def run():
        with open_reader(root, store=store, control=control) as reader:
            stream = reader.iter_batches(reader.dataset_ref(pin_id=pin["pin_id"]), BOUNDS)
            holder.append(stream)
            next(stream)
            if action == "cancel":
                control.cancel()
                with pytest.raises(ValueError, match="ingest_cancelled"):
                    next(stream)
            elif action == "error":
                raise RuntimeError("consumer_error")
            elif action == "exhaust":
                assert list(stream) == []

    try:
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(run)
            try:
                assert close_entered.wait(10)
                assert store.heavy.locked() and control.native is not None
                with pytest.raises(ValueError, match="capacity_busy"):
                    with open_reader(root, store=store):
                        pass
                with pytest.raises(ValueError, match="owned_by_app_or_headless"):
                    with owner(store.root):
                        pass
                with pytest.raises(ValueError, match="writer_busy"):
                    with writer_root(root):
                        pass
            finally:
                release_close.set()
            if action == "error":
                with pytest.raises(RuntimeError, match="consumer_error"):
                    future.result(10)
            else:
                future.result(10)
        assert not store.heavy.locked() and control.native is None
        assert (
            holder[0].status
            == {
                "early": "incomplete",
                "cancel": "failed",
                "error": "incomplete",
                "exhaust": "complete",
            }[action]
        )
    finally:
        release_close.set()
        store.close()
    with owner(store.root), writer_root(root):
        pass


def test_midstream_native_exception_is_failed(tmp_path, monkeypatch):
    root, _, _, pin = seeded(tmp_path)
    connect = sdk.duckdb.connect

    class BrokenCursor:
        def __init__(self, native):
            self.native, self.fetched = native, False

        def fetchmany(self, count):
            if self.fetched:
                raise sdk.duckdb.IOException("injected_native_fetch_failure")
            self.fetched = True
            return self.native.fetchmany(count)

    class BrokenNative:
        def __init__(self, *args, **kwargs):
            self.native = connect(*args, **kwargs)

        def __getattr__(self, key):
            return getattr(self.native, key)

        def execute(self, query, params=None):
            result = self.native.execute(query, params)
            return BrokenCursor(result) if "WHERE trade_time_us>=?" in query else result

    monkeypatch.setattr(sdk.duckdb, "connect", BrokenNative)
    with open_reader(root, owner_root=tmp_path / "owner") as reader:
        stream = reader.iter_batches(reader.dataset_ref(pin_id=pin["pin_id"]), BOUNDS)
        assert next(stream)
        with pytest.raises(sdk.duckdb.IOException, match="injected_native_fetch_failure"):
            next(stream)
        assert stream.status == "failed"


@pytest.mark.parametrize(
    "day,market,unit,original",
    [
        ("2024-12-31", MarketType.SPOT, "ms", 1735603200007),
        ("2025-01-01", MarketType.SPOT, "us", 1735689600007000),
        ("2025-01-01", MarketType.PERP, "ms", 1735689600007),
    ],
)
def test_native_source_precision_is_preserved(tmp_path, day, market, unit, original):
    root = tmp_path / "native"
    item = source(tmp_path, [row(day, market=market)], market=market, period=day)
    revision = ingest(item, root)["revision_id"]
    with open_reader(root, owner_root=tmp_path / "owner") as reader:
        ref = reader.dataset_ref(series_id=item.series.id, revision_id=revision)
        values = [r for b in reader.iter_batches(ref, TimeRange(0, MAX_TIME_US)) for r in b]
    assert len(values) == 1
    value = dict(zip(sdk.COLUMNS, values[0], strict=True))
    assert value["original_timestamp"] == original
    assert value["original_precision"] == unit
    assert value["source_hash"] == item.sha256
    assert value["source_ordinal"] == 1
    assert value["trade_time_us"] == original * (1000 if unit == "ms" else 1)


def test_offline_owner_held_until_actual_close(tmp_path, monkeypatch):
    root, _, _, pin = seeded(tmp_path)
    own = tmp_path / "owner"
    entered, release = Event(), Event()
    connect = sdk.duckdb.connect

    class DelayedNative:
        def __init__(self, *args, **kwargs):
            self.native = connect(*args, **kwargs)

        def __getattr__(self, key):
            return getattr(self.native, key)

        def close(self):
            entered.set()
            assert release.wait(10)
            self.native.close()

    monkeypatch.setattr(sdk.duckdb, "connect", DelayedNative)

    def run():
        with open_reader(root, owner_root=own) as reader:
            stream = reader.iter_batches(reader.dataset_ref(pin_id=pin["pin_id"]), BOUNDS)
            next(stream)
        return stream.status

    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(run)
        try:
            assert entered.wait(10)
            with pytest.raises(ValueError, match="owned_by_app_or_headless"):
                with owner(own):
                    pass
        finally:
            release.set()
        assert future.result(10) == "incomplete"
    with owner(own):
        pass


def test_offline_owner_busy_and_invalid_inputs(tmp_path):
    root, _, _, pin = seeded(tmp_path)
    own = tmp_path / "owner"
    with owner(own), pytest.raises(ValueError, match="owned_by_app_or_headless"):
        with open_reader(root, owner_root=own):
            pass
    with open_reader(root, owner_root=own) as reader:
        ref = reader.dataset_ref(pin_id=pin["pin_id"])
        for cols, batch in [
            ((), 1),
            (("price;DROP",), 1),
            (("price", "price"), 1),
            (("price",), 0),
            (("price",), True),
        ]:
            with pytest.raises(ValueError):
                reader.iter_batches(ref, BOUNDS, cols, batch_rows=batch)
        with pytest.raises(ValueError, match="explicit_pin_or_revision"):
            reader.dataset_ref()
    with pytest.raises(ValueError, match="sdk_reader_closed"):
        reader.dataset_ref(pin_id=pin["pin_id"])


@pytest.mark.parametrize("limit", ["MAX_ARTIFACT_BYTES", "MAX_BATCH_BYTES"])
def test_explicit_byte_limits_fail_closed(tmp_path, monkeypatch, limit):
    root, _, _, pin = seeded(tmp_path)
    monkeypatch.setattr(sdk, limit, 1)
    with open_reader(root, owner_root=tmp_path / "owner") as reader:
        stream = reader.iter_batches(reader.dataset_ref(pin_id=pin["pin_id"]), BOUNDS)
        with pytest.raises(ValueError, match="sdk_.*byte_limit"):
            next(stream)
        assert stream.status == "failed"


def test_physical_schema_mismatch_even_with_updated_hash(tmp_path):
    root, series, revision, _ = seeded(tmp_path)
    _, manifest = resolve(root, create_owned(root, series, revision)["pin_id"])
    path = root / manifest["partitions"]["2025-01-01"]["path"]
    with sdk.duckdb.connect() as db:
        db.execute("COPY (SELECT 1 AS wrong) TO ? (FORMAT PARQUET, COMPRESSION ZSTD)", [str(path)])

    def change(m):
        m["partitions"]["2025-01-01"]["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()

    replace_manifest(root, revision, change)
    with metadata(root) as db:
        wire = db.execute("SELECT manifest FROM revisions WHERE id=?", [revision]).fetchone()[0]
    (path.parent / "manifest.json").write_text(canonical(json.loads(wire)), encoding="utf-8")
    with open_reader(root, owner_root=tmp_path / "owner") as reader:
        ref = reader.dataset_ref(series_id=series, revision_id=revision)
        with pytest.raises(ValueError, match="physical_schema_mismatch"):
            list(reader.iter_batches(ref, BOUNDS))
