"""Native unknown quality and actual pinned reader lifecycle through the feature layer."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import json
from threading import Event

import pytest

from liqva import sdk, sdk_bars, sdk_features
from liqva.crypto_ingest import Control, ingest, writer_root
from liqva.dataset_pins import create_owned
from liqva.domain.asof import AsOfCursor
from liqva.domain.features import SWING_ALGORITHM
from liqva.domain.v2 import MAX_TIME_US, MarketType, TimeRange
from liqva.ownership import owner
from liqva.sdk import NATIVE_QUALITY, BarRequest, SwingSpec, open_reader
from liqva.storage import Store
from tests.integration.test_crypto_ingest import row, source
from tests.integration.test_dataset_pins import immutable_bytes, seeded
from tests.integration.test_sdk import logical_db

B = 1735689600000000
M = 60_000_000


def request(end=B + 8 * M):
    return BarRequest(TimeRange(B, end), 60, end + 7, B, "none", lag_us=7)


@pytest.mark.parametrize("market", [MarketType.SPOT, MarketType.PERP])
@pytest.mark.parametrize("symbol", ["BTCUSDT", "ETHUSDT", "SOLUSDT"])
def test_native_old_pin_batch_quality_identity_and_immutability(tmp_path, market, symbol):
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
            market=market,
            symbol=symbol,
            period="2025-01-02",
            name="new",
        ),
        root,
    )
    before, db_before = immutable_bytes(root), logical_db(root)
    expected = None
    for batch in (1, 2, 3, 4096):
        with open_reader(root, owner_root=own) as reader:
            stream = reader.iter_swings(
                reader.dataset_ref(pin_id=pin["pin_id"]),
                request(),
                SwingSpec(60, 1, 1, "high"),
                quality_policy=NATIVE_QUALITY,
                batch_rows=batch,
                input_batch_rows=batch,
            )
            batches = list(stream)
            assert stream.status == stream.input.status == stream.input.input.status == "complete"
            assert all(len(b) <= batch for b in batches)
            values = [v for b in batches for v in b]
            assert len(values) == 8
            assert all(v.value is None and v.unavailable_reason for v in values)
            assert [v.unavailable_reason for v in values] == ["insufficient_left_history"] + [
                "coverage_not_proven"
            ] * 6 + ["insufficient_right_history"]
            assert all(v.series.bars.dataset.revision_id == revision for v in values)
            assert all(v.series.bars.dataset.series_id == item.series.id for v in values)
            assert all(v.series.bars.dataset.pin_id == pin["pin_id"] for v in values)
            assert all(r.coverage == "unknown" for v in values for r in v.input_refs)
            assert values[1].series.spec.algorithm == SWING_ALGORITHM
            assert json.loads(values[1].series.bars.dataset.identity_json) == item.series.payload()
            assert json.loads(stream.provenance_json)["historical_available_at"] == "missing"
            match = AsOfCursor(values, stream.series, max_age_us=M).lookup(B + 4 * M + 7)
            assert match.record is None and match.unavailable_reason == "coverage_not_proven"
            expected = values if expected is None else expected
            assert values == expected
    assert immutable_bytes(root) == before and logical_db(root) == db_before


@pytest.mark.parametrize("mode", ["failure", "incomplete", "bar-incomplete"])
def test_incomplete_or_failed_input_after_provisional_output(tmp_path, monkeypatch, mode):
    root = tmp_path / "native"
    item = source(tmp_path, [row(event_id=str(i + 1), offset=i * 120000 + 1) for i in range(5)])
    revision = ingest(item, root)["revision_id"]
    cls = sdk_bars.CompletedBarStream if mode == "bar-incomplete" else sdk.BatchStream
    original = cls.__next__
    calls = 0

    def broken(stream):
        nonlocal calls
        calls += 1
        if calls == 4:
            if mode == "failure":
                stream.status = "failed"
                raise RuntimeError("injected_feature_input_failure")
            stream.close()
            raise StopIteration
        return original(stream)

    monkeypatch.setattr(cls, "__next__", broken)
    with open_reader(root, owner_root=tmp_path / "owner") as reader:
        stream = reader.iter_swings(
            reader.dataset_ref(series_id=item.series.id, revision_id=revision),
            request(),
            SwingSpec(60, 1, 1, "high"),
            quality_policy=NATIVE_QUALITY,
            batch_rows=1,
            input_batch_rows=1,
        )
        assert next(stream)[0].event_time_us == B
        with pytest.raises(
            (RuntimeError, ValueError),
            match="injected_feature_input_failure|incomplete_bar_input|incomplete_swing_input",
        ):
            list(stream)
        assert stream.status == "failed"
    assert reader.closed and stream.input.status != "complete"


@pytest.mark.parametrize("action", ["early", "cancel", "error"])
def test_feature_cleanup_retains_actual_owner_heavy_and_native(tmp_path, monkeypatch, action):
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
            stream = reader.iter_swings(
                reader.dataset_ref(pin_id=pin["pin_id"]),
                request(),
                SwingSpec(60, 1, 1, "low"),
                quality_policy=NATIVE_QUALITY,
                batch_rows=1,
                input_batch_rows=1,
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
        assert streams[0].input.status == "incomplete"
    finally:
        release.set()
        store.close()


def test_feature_caps_and_large_missing_range_are_bounded(tmp_path, monkeypatch):
    root, _, _, pin = seeded(tmp_path)
    with open_reader(root, owner_root=tmp_path / "owner") as reader:
        req = BarRequest(TimeRange(0, MAX_TIME_US), 60, MAX_TIME_US, 0, "none")
        stream = reader.iter_swings(
            reader.dataset_ref(pin_id=pin["pin_id"]),
            req,
            SwingSpec(60, 1, 2, "high"),
            quality_policy=NATIVE_QUALITY,
            batch_rows=2,
            input_batch_rows=1,
        )
        values = next(stream)
        assert [v.event_time_us for v in values] == [0, M]
        assert stream.status == "streaming"
    assert stream.status == stream.input.status == "incomplete"
    monkeypatch.setattr(sdk_features, "MAX_BATCH_BYTES", 1)
    with open_reader(root, owner_root=tmp_path / "owner") as reader:
        stream = reader.iter_swings(
            reader.dataset_ref(pin_id=pin["pin_id"]),
            request(),
            SwingSpec(60, 1, 1, "high"),
            quality_policy=NATIVE_QUALITY,
        )
        with pytest.raises(ValueError, match="sdk_feature_batch_byte_limit"):
            next(stream)
        assert stream.status == "failed"


def test_native_overrides_mismatches_and_empty_request(tmp_path):
    root, _, _, pin = seeded(tmp_path)
    with open_reader(root, owner_root=tmp_path / "owner") as reader:
        ref = reader.dataset_ref(pin_id=pin["pin_id"])
        for policy in ("complete", "hand-fixture-v1", "observed-only"):
            with pytest.raises(ValueError, match="native_bar_quality_override_forbidden"):
                reader.iter_swings(
                    ref, request(), SwingSpec(60, 1, 1, "high"), quality_policy=policy
                )
        with pytest.raises(ValueError, match="feature_timeframe_mismatch"):
            reader.iter_swings(
                ref, request(), SwingSpec(300, 1, 1, "high"), quality_policy=NATIVE_QUALITY
            )
        with pytest.raises(ValueError, match="sdk_ref_mismatch"):
            reader.iter_swings(
                replace(ref, manifest_sha256="1" * 64),
                request(),
                SwingSpec(60, 1, 1, "high"),
                quality_policy=NATIVE_QUALITY,
            )
        for n in (0, True, 4097):
            with pytest.raises(ValueError, match="invalid_feature_batch_rows"):
                reader.iter_swings(
                    ref,
                    request(),
                    SwingSpec(60, 1, 1, "high"),
                    quality_policy=NATIVE_QUALITY,
                    batch_rows=n,
                )
        stream = reader.iter_swings(
            ref,
            replace(request(), as_of_us=B + M - 1),
            SwingSpec(60, 1, 1, "high"),
            quality_policy=NATIVE_QUALITY,
        )
        assert list(stream) == [] and stream.status == stream.input.status == "complete"
        with pytest.raises(ValueError, match="sdk_one_stream_per_session"):
            reader.iter_bars(ref, request(), quality_policy=NATIVE_QUALITY)
