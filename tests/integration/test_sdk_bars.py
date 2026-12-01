"""Native pins retain unknown quality; completion, cleanup and batching are observed."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from threading import Event

import pytest

from liqva import sdk, sdk_bars
from liqva.crypto_ingest import Control, ingest, writer_root
from liqva.dataset_pins import create_owned
from liqva.domain.completed_bars import ALGORITHM
from liqva.domain.indicators import MINUTE as M
from liqva.domain.v2 import MAX_TIME_US, MarketType, TimeRange
from liqva.ownership import owner
from liqva.sdk import NATIVE_QUALITY, BarRequest, open_reader
from liqva.storage import Store
from tests.integration.test_crypto_ingest import row, source
from tests.integration.test_dataset_pins import immutable_bytes, seeded
from tests.integration.test_sdk import logical_db

B = 1735689600000000


def req(tf=60, end=B + 5 * M, **kw):
    return BarRequest(TimeRange(B, end), tf, end, B, "none", **kw)


def scan(root, own, pin, request=None, batch=1, input_batch=1):
    with open_reader(root, owner_root=own) as reader:
        stream = reader.iter_bars(
            reader.dataset_ref(pin_id=pin["pin_id"]),
            request or req(),
            quality_policy=NATIVE_QUALITY,
            batch_rows=batch,
            input_batch_rows=input_batch,
        )
        batches = list(stream)
        assert stream.status == "complete" and stream.input.status == "complete"
        assert all(len(b) <= batch for b in batches)
        return [v for b in batches for v in b], stream


@pytest.mark.parametrize("market", [MarketType.SPOT, MarketType.PERP])
@pytest.mark.parametrize("symbol", ["BTCUSDT", "ETHUSDT", "SOLUSDT"])
def test_native_six_identities_unknown_batched_old_pin_unchanged(tmp_path, market, symbol):
    item = source(
        tmp_path,
        [row(market=market), row(market=market, event_id="2", offset=180001)],
        market=market,
        symbol=symbol,
    )
    root, own = tmp_path / "native", tmp_path / "owner"
    revision = ingest(item, root)["revision_id"]
    pin = create_owned(root, item.series.id, revision)
    ingest(
        source(
            tmp_path,
            [row("2025-01-02", market=market, event_id="3")],
            period="2025-01-02",
            market=market,
            symbol=symbol,
            name="new",
        ),
        root,
    )
    before, db_before = immutable_bytes(root), logical_db(root)
    expected = None
    for batch in (1, 2, 3, 4096):
        bars, stream = scan(root, own, pin, batch=batch, input_batch=batch)
        assert len(bars) == 5
        if expected is None:
            expected = bars
        assert bars == expected
        provenance = json.loads(stream.provenance_json)
        assert provenance["input_ref"]["revision_id"] == revision
        assert provenance["input_ref"]["series_id"] == item.series.id
        assert json.loads(provenance["input_ref"]["identity_json"]) == item.series.payload()
        assert provenance["availability"] == "latest-final-not-point-in-time"
        assert provenance["historical_available_at"] == "missing"
        assert provenance["algorithm"] == ALGORITHM
        assert stream.input.summary.coverage == "unknown"
        for value in bars:
            p = value.payload()
            assert p["coverage"] == "unknown" and p["unavailable_reason"] == "coverage_not_proven"
            assert all(
                p[k] is None
                for k in (
                    "open",
                    "high",
                    "low",
                    "close",
                    "buy_base",
                    "sell_base",
                    "volume_base",
                    "delta_base",
                    "delta_percent",
                    "quote_volume",
                    "aggregate_event_count",
                    "execution_count",
                    "cvd_base",
                    "segment_id",
                )
            )
    assert immutable_bytes(root) == before and logical_db(root) == db_before


@pytest.mark.parametrize("tf", [60, 300, 900])
def test_native_completed_boundaries_and_no_historical_known_at(tmp_path, tf):
    root, _, _, pin = seeded(tmp_path)
    step = tf * 1_000_000
    request = req(tf, end=B + 2 * step)
    with open_reader(root, owner_root=tmp_path / "owner") as reader:
        stream = reader.iter_bars(
            reader.dataset_ref(pin_id=pin["pin_id"]),
            replace(request, as_of_us=B + step),
            quality_policy=NATIVE_QUALITY,
        )
        bars = [v for b in stream for v in b]
        assert len(bars) == 1 and bars[0].algorithm_available_at_us == B + step
        assert stream.status == "complete"
    with open_reader(root, owner_root=tmp_path / "owner") as reader:
        stream = reader.iter_bars(
            reader.dataset_ref(pin_id=pin["pin_id"]),
            replace(request, as_of_us=B + step - 1),
            quality_policy=NATIVE_QUALITY,
        )
        assert list(stream) == [] and stream.status == "complete" and stream.input is None
        with pytest.raises(ValueError, match="sdk_one_stream_per_session"):
            reader.iter_batches(stream.ref, TimeRange(B, B + step))


@pytest.mark.parametrize("mode", ["failure", "incomplete"])
def test_failed_input_after_provisional_outputs_never_completes(tmp_path, monkeypatch, mode):
    root = tmp_path / "native"
    item = source(tmp_path, [row(), row(event_id="2", offset=180001)])
    revision = ingest(item, root)["revision_id"]
    original = sdk.BatchStream.__next__
    calls = 0

    def broken(stream):
        nonlocal calls
        calls += 1
        if calls == 3:
            if mode == "failure":
                stream.status = "failed"
                raise RuntimeError("injected_fetch_failure")
            stream.close()
            raise StopIteration
        return original(stream)

    monkeypatch.setattr(sdk.BatchStream, "__next__", broken)
    with open_reader(root, owner_root=tmp_path / "owner") as reader:
        stream = reader.iter_bars(
            reader.dataset_ref(series_id=item.series.id, revision_id=revision),
            req(),
            quality_policy=NATIVE_QUALITY,
            batch_rows=1,
            input_batch_rows=1,
        )
        assert next(stream)[0].bar.start_us == B
        with pytest.raises(
            (RuntimeError, ValueError), match="injected_fetch_failure|incomplete_bar_input"
        ):
            list(stream)
        assert stream.status == "failed" and stream.input.status != "complete"
    assert reader.closed


@pytest.mark.parametrize("action", ["early", "cancel", "error"])
def test_derived_cleanup_holds_native_owner_heavy_until_close(tmp_path, monkeypatch, action):
    root, _, _, pin = seeded(tmp_path)
    store = Store(tmp_path / "owner")
    control = Control()
    entered, release = Event(), Event()
    connect = sdk.duckdb.connect
    streams = []

    class DelayedNative:
        def __init__(self, *args, **kw):
            self.native = connect(*args, **kw)

        def __getattr__(self, key):
            return getattr(self.native, key)

        def close(self):
            entered.set()
            assert release.wait(10)
            self.native.close()

    monkeypatch.setattr(sdk.duckdb, "connect", DelayedNative)

    def work():
        with open_reader(root, store=store, control=control) as reader:
            stream = reader.iter_bars(
                reader.dataset_ref(pin_id=pin["pin_id"]),
                req(),
                quality_policy=NATIVE_QUALITY,
                batch_rows=1,
            )
            streams.append(stream)
            assert next(stream)
            if action == "cancel":
                control.cancel()
                with pytest.raises(ValueError, match="ingest_cancelled"):
                    next(stream)
            elif action == "error":
                raise RuntimeError("consumer_error")

    try:
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(work)
            try:
                assert entered.wait(10)
                assert store.heavy.locked() and control.native is not None
                with pytest.raises(ValueError, match="owned_by_app_or_headless"):
                    with owner(store.root):
                        pass
                with pytest.raises(ValueError, match="writer_busy"):
                    with writer_root(root):
                        pass
            finally:
                release.set()
            if action == "error":
                with pytest.raises(RuntimeError, match="consumer_error"):
                    future.result(10)
            else:
                future.result(10)
        assert not store.heavy.locked() and control.native is None
        assert streams[0].status == ("failed" if action == "cancel" else "incomplete")
    finally:
        release.set()
        store.close()


def test_large_missing_range_is_lazy_and_byte_limits_fail_closed(tmp_path, monkeypatch):
    root, _, _, pin = seeded(tmp_path)
    with open_reader(root, owner_root=tmp_path / "owner") as reader:
        request = BarRequest(TimeRange(0, MAX_TIME_US), 60, MAX_TIME_US, 0, "none")
        stream = reader.iter_bars(
            reader.dataset_ref(pin_id=pin["pin_id"]),
            request,
            quality_policy=NATIVE_QUALITY,
            batch_rows=2,
        )
        values = next(stream)
        assert [v.bar.start_us for v in values] == [0, M]
        assert stream.status == "streaming"
    assert stream.status == "incomplete"
    monkeypatch.setattr(sdk_bars, "MAX_BATCH_BYTES", 1)
    with pytest.raises(ValueError, match="sdk_bar_batch_byte_limit"):
        scan(root, tmp_path / "owner", pin)


def test_native_quality_cannot_be_elevated_and_invalid_limits_rejected(tmp_path):
    root, _, _, pin = seeded(tmp_path)
    with open_reader(root, owner_root=tmp_path / "owner") as reader:
        ref = reader.dataset_ref(pin_id=pin["pin_id"])
        for policy in ("complete", "observed-only", "hand-fixture-v1"):
            with pytest.raises(ValueError, match="native_bar_quality_override_forbidden"):
                reader.iter_bars(ref, req(), quality_policy=policy)
        for n in (0, True, 4097):
            with pytest.raises(ValueError, match="invalid_bar_batch_rows"):
                reader.iter_bars(ref, req(), quality_policy=NATIVE_QUALITY, batch_rows=n)


def test_midnight_native_unknown_has_no_legacy_exclusion(tmp_path):
    # Native ETH/SOL do not inherit the legacy BTC Perp exclusion at this date.
    root = tmp_path / "native"
    item = source(
        tmp_path,
        [row("2026-11-16", market=MarketType.PERP)],
        symbol="ETHUSDT",
        market=MarketType.PERP,
        period="2026-11-16",
    )
    revision = ingest(item, root)["revision_id"]
    start = 1794840600000000
    with open_reader(root, owner_root=tmp_path / "owner") as reader:
        request = BarRequest(TimeRange(start, start + M), 60, start + M, start, "none")
        stream = reader.iter_bars(
            reader.dataset_ref(series_id=item.series.id, revision_id=revision),
            request,
            quality_policy=NATIVE_QUALITY,
        )
        bars = [v for b in stream for v in b]
        assert bars[0].bar.coverage == "unknown" and bars[0].bar.reasons == "coverage_not_proven"
