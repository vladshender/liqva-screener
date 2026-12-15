"""Independent hand-packed FX bar oracles on isolated pinned reader paths."""

from dataclasses import replace
from datetime import datetime
from decimal import Decimal, localcontext
import json
import struct

import pytest

from liqva.crypto_ingest import Control
from liqva.domain.completed_bars import QualityPolicy, QualitySpan
from liqva.domain.v2 import TimeRange
from liqva.fx import Limits
from liqva.fx_calendar import Calendar, Closure, local_us
from liqva.sdk_fx_bars import FXBarRequest, _COLUMNS, _aggregate_bars, _timed_facts
from tests.integration.test_fx_store import ingest, source, verify
from tests.integration.test_sdk_fx import frozen, opened

MINUTE = 60_000_000
ORIGIN = 1_705_320_000_000_000  # 2024-01-15 12:00 UTC
NO_CLOSURES = Calendar("fixture-calendar-v1")


def packed(*rows):
    return b"".join(struct.pack(">IIIff", ms, ask, bid, 1.0, 2.0) for ms, bid, ask in rows)


PREFIX = packed(
    (0, 100000, 100009),
    (1000, 100003, 100007),
    (59000, 100002, 100011),
    (59000, 100001, 100004),
    (60000, 100005, 100008),
)


def install(root, raw=PREFIX, *, origin=0, symbol="EURUSD"):
    value = source(root, raw, origin=origin, symbol=symbol, day=(symbol == "USDJPY"))
    outcome = ingest(root, value, limits=replace(Limits(), batch=3))
    return frozen(root, outcome, value.profile)


def fixture_policy(bounds):
    return QualityPolicy(
        "fixture-fx-v1", (QualitySpan(bounds, "complete", "independent-packed-case-v1"),)
    )


def fixture_bars(root, ref, request, quality, *, calendar=NO_CLOSURES, input_batch_rows=256):
    bounds = request.scan_range
    assert bounds is not None
    with opened(root) as reader:
        stream = reader.iter_batches(
            ref,
            bounds,
            _COLUMNS,
            null_time_policy="include-diagnostics",
            batch_rows=input_batch_rows,
        )
        bars = tuple(
            _aggregate_bars(
                _timed_facts(stream),
                bounds,
                request,
                calendar,
                ref.profile.price_scale + int(request.basis == "mid"),
                check=reader.check,
                quality=quality,
            )
        )
        assert stream.status == "complete"
        return bars, stream.summary


def scan(root, ref, request, *, calendar=NO_CLOSURES, **batch_options):
    with opened(root) as reader:
        stream = reader.iter_bars(ref, request, calendar=calendar, **batch_options)
        result = tuple(bar for batch in stream for bar in batch)
        assert stream.status == "complete"
        return (
            result,
            stream.input.summary if stream.input else None,
            json.loads(stream.provenance_json),
        )


def test_native_bi5_ref_cannot_take_fixture_coverage(tmp_path):
    ref = install(tmp_path)
    bounds = TimeRange(0, MINUTE)
    request = FXBarRequest(bounds, 60, "mid", MINUTE)
    (native,), summary, provenance = scan(tmp_path, ref, request)
    assert summary.returned_rows == 4 and summary.coverage == "unknown"
    assert provenance["native_coverage"] == "unknown"
    assert native.status == "unknown"
    assert (native.open, native.high, native.low, native.close, native.quote_count) == (None,) * 5

    with opened(tmp_path) as reader:
        with pytest.raises(TypeError, match="fixture_quality"):
            reader.iter_bars(
                ref, request, calendar=NO_CLOSURES, fixture_quality=fixture_policy(bounds)
            )
        assert reader.stream is None and reader.derived_stream is None


@pytest.mark.parametrize(
    ("basis", "expected"),
    [
        ("bid", ("1.00000", "1.00003", "1.00000", "1.00001")),
        ("ask", ("1.00009", "1.00011", "1.00004", "1.00004")),
        ("mid", ("1.000045", "1.000065", "1.000025", "1.000025")),
    ],
)
def test_exact_hand_oracle_equal_time_minute_boundary_and_batch_equivalence(
    tmp_path, basis, expected
):
    ref = install(tmp_path)
    bounds = TimeRange(0, 2 * MINUTE)
    request = FXBarRequest(bounds, 60, basis, 2 * MINUTE + 17, lag_us=17)
    quality = fixture_policy(bounds)
    # Expose accidental dependence on the ambient Decimal precision.
    with localcontext() as ctx:
        ctx.prec = 2
        outputs = [
            fixture_bars(tmp_path, ref, request, quality, input_batch_rows=inp)
            for inp in (1, 2, 256)
        ]
    assert outputs[0] == outputs[1] == outputs[2]
    (first, second), summary = outputs[0]
    assert first.status == second.status == "complete"
    assert (first.open, first.high, first.low, first.close) == tuple(map(Decimal, expected))
    assert tuple(first.payload()[col] for col in ("open", "high", "low", "close")) == expected
    assert (first.quote_count, second.quote_count) == (4, 1)
    assert (first.start_us, first.end_us, first.available_at_us) == (0, MINUTE, MINUTE + 17)
    assert (second.start_us, second.end_us, second.available_at_us) == (
        MINUTE,
        2 * MINUTE,
        2 * MINUTE + 17,
    )
    if basis == "mid":
        # Averaging the independent extrema would instead give 1.00007 / 1.00002.
        assert (second.open, second.close) == (Decimal("1.000065"), Decimal("1.000065"))
    assert summary.coverage == "unknown" and summary.returned_rows == 5
    native_outputs = [
        scan(tmp_path, ref, request, batch_rows=out, input_batch_rows=inp)
        for inp, out in ((1, 1), (2, 3), (256, 2))
    ]
    assert native_outputs[0] == native_outputs[1] == native_outputs[2]
    native_bars, native_summary, provenance = native_outputs[0]
    assert native_summary == summary
    assert all(bar.status == "unknown" and bar.close is None for bar in native_bars)
    assert provenance["input_ref"]["manifest_sha256"] == ref.manifest_sha256
    assert provenance["input_ref"]["revision_id"] == ref.revision_id
    assert provenance["native_coverage"] == "unknown"
    assert provenance["request"]["basis"] == basis


def test_prefix_as_of_and_partial_edges(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    ref_a = install(a, PREFIX + packed((120000, 100000, 100004)))
    ref_b = install(b, PREFIX + packed((120000, 300000, 300008), (180000, 200000, 200004)))
    bounds = TimeRange(1, 3 * MINUTE + 1)
    request = FXBarRequest(bounds, 60, "mid", 2 * MINUTE + 4, lag_us=4)
    outputs = [
        fixture_bars(root, ref, request, fixture_policy(bounds))
        for root, ref in ((a, ref_a), (b, ref_b))
    ]
    assert outputs[0][0] == outputs[1][0]
    (only,), summary = outputs[0]
    assert (only.start_us, only.end_us, only.quote_count) == (MINUTE, 2 * MINUTE, 1)
    assert summary.range == TimeRange(MINUTE, 2 * MINUTE) and summary.returned_rows == 1
    too_early = replace(request, as_of_us=request.as_of_us - 1)
    assert scan(a, ref_a, too_early)[:2] == ((), None)
    partial_end = replace(request, as_of_us=4 * MINUTE, range=TimeRange(1, 2 * MINUTE - 1))
    assert scan(a, ref_a, partial_end)[:2] == ((), None)


@pytest.mark.parametrize("tf", [300, 900])
def test_wider_slots_exact_jpy_scale_and_half_tick(tmp_path, tf):
    ref = install(
        tmp_path, packed((0, 155001, 155002), (tf * 1000, 155006, 155007)), symbol="USDJPY"
    )
    step = tf * 1_000_000
    bounds = TimeRange(0, 2 * step)
    bars, _ = fixture_bars(
        tmp_path, ref, FXBarRequest(bounds, tf, "mid", bounds.end_us), fixture_policy(bounds)
    )
    assert [bar.payload()["open"] for bar in bars] == ["155.0015", "155.0065"]
    assert [bar.quote_count for bar in bars] == [1, 1]
    assert [bar.end_us for bar in bars] == [step, 2 * step]


def test_calendar_early_close_unknown_fixture_gap_and_quarantine(tmp_path):
    ref = install(
        tmp_path,
        packed(
            (0, 100000, 100009),
            (120000, 100007, 100003),
            (180000, 100005, 100008),
            (420000, 100005, 100008),
            (3600000, 100000, 100001),
        ),
        origin=ORIGIN,
    )
    bounds = TimeRange(ORIGIN, ORIGIN + 8 * MINUTE)
    # Synthetic early close at 07:04:30 New York; bars remain UTC aligned.
    close = local_us(datetime(2024, 1, 15, 7, 4, 30), "America/New_York")
    assert close == ORIGIN + 270_000_000
    calendar = Calendar(
        "fixture-early-close-v1",
        (
            Closure(TimeRange(close, ORIGIN + 6 * MINUTE), "synthetic early close, first part"),
            Closure(
                TimeRange(ORIGIN + 6 * MINUTE, bounds.end_us), "synthetic early close, continuation"
            ),
        ),
    )
    request = FXBarRequest(bounds, 60, "bid", bounds.end_us)
    record_bars, summary = fixture_bars(
        tmp_path,
        ref,
        request,
        fixture_policy(bounds),
        calendar=calendar,
        input_batch_rows=1,
    )
    assert [bar.status for bar in record_bars] == [
        "complete",
        "gap",
        "quarantined",
        "complete",
        "partial_closure",
        "declared_closed",
        "declared_closed",
        "closure_conflict",
    ]
    assert [bar.quote_count for bar in record_bars] == [1, None, None, 1, None, None, None, None]
    assert record_bars[2].quarantined_count == 1
    assert all(bar.open is None for bar in record_bars if bar.status != "complete")
    assert (summary.returned_invalid, summary.returned_null_time) == (2, 1)
    native, native_summary, provenance = scan(
        tmp_path, ref, request, calendar=calendar, batch_rows=2, input_batch_rows=1
    )
    assert native_summary == summary
    assert provenance["calendar"]["rules_version"] == "fixture-early-close-v1"
    assert provenance["calendar"]["timezone_provenance"] == "tzdata-2025.2/IANA-2025b"
    assert provenance["calendar"]["closures"][0]["evidence"] == "synthetic early close, first part"
    assert provenance["calendar"]["closures"][0]["start_us"] == str(close)
    assert [bar.status for bar in native[:4]] == ["unknown", "unknown", "quarantined", "unknown"]
    assert all(bar.open is None and bar.quote_count is None for bar in native)
    assert [bar.status for bar in native[4:]] == [bar.status for bar in record_bars[4:]]


def test_backward_in_finalized_slot_invalidates_provisional_output(tmp_path):
    ref = install(
        tmp_path, packed((1000, 100000, 100003), (60000, 100000, 100004), (2000, 100000, 100005))
    )
    bounds = TimeRange(0, 2 * MINUTE)
    with opened(tmp_path) as reader:
        stream = reader.iter_bars(
            ref,
            FXBarRequest(bounds, 60, "mid", bounds.end_us),
            calendar=NO_CLOSURES,
            batch_rows=1,
        )
        assert next(stream)[0].status == "unknown"
        assert stream.status == "streaming"
        with pytest.raises(ValueError, match="fx_bar_record_in_finalized_slot"):
            next(stream)
        assert stream.status == "failed" and list(stream) == []


@pytest.mark.parametrize("mode", ["explicit_close", "context_exit", "cancel", "mutation"])
def test_provisional_lifetime_and_raw_integrity(tmp_path, mode):
    ref = install(tmp_path, PREFIX + packed((120000, 100000, 100004)))
    bounds = TimeRange(0, 3 * MINUTE)
    request = FXBarRequest(bounds, 60, "mid", bounds.end_us)
    control = Control()
    manifest = verify(tmp_path)
    with opened(tmp_path, control=control) as reader:
        stream = reader.iter_bars(
            ref,
            request,
            calendar=NO_CLOSURES,
            batch_rows=1,
            input_batch_rows=1,
        )
        assert next(stream)[0].status == "unknown"
        assert stream.status == "streaming" and stream.input.status == "streaming"
        with pytest.raises(ValueError, match="fx_one_stream_per_session"):
            reader.iter_bars(ref, request, calendar=NO_CLOSURES)
        if mode == "explicit_close":
            stream.close()
            assert stream.status == "incomplete" and list(stream) == []
        if mode == "cancel":
            control.cancel()
            with pytest.raises(ValueError, match="ingest_cancelled"):
                next(stream)
        if mode == "mutation":
            part = next(iter(manifest["objects"].values()))["artifacts"][0]
            (tmp_path / "fx" / part["path"]).write_bytes(b"changed-after-provisional-yield")
            with pytest.raises(ValueError, match="fx_artifact_corrupt"):
                list(stream)
    assert stream.status == ("failed" if mode in ("cancel", "mutation") else "incomplete")
    assert control.native is None and reader.closed


def test_pinning_and_single_stream_even_without_slots(tmp_path):
    ref = install(tmp_path)
    bounds = TimeRange(1, MINUTE)
    request = FXBarRequest(bounds, 60, "mid", MINUTE)
    other_ref = replace(ref, manifest_sha256="0" * 64)
    with opened(tmp_path) as reader:
        with pytest.raises(ValueError, match="fx_ref_mismatch"):
            reader.iter_bars(other_ref, request, calendar=NO_CLOSURES)
        stream = reader.iter_bars(ref, request, calendar=NO_CLOSURES)
        assert stream.input is None and stream.status == "pending"
        with pytest.raises(ValueError, match="fx_one_stream_per_session"):
            reader.iter_batches(ref, bounds, null_time_policy="include-diagnostics")
        assert list(stream) == [] and stream.status == "complete"


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"basis": "last"}, "unsupported_fx_bar_basis"),
        ({"timeframe_s": 120}, "unsupported_fx_bar_timeframe"),
        ({"as_of_us": True}, "unsupported_time"),
        ({"lag_us": -1}, "unsupported_time"),
    ],
)
def test_explicit_request_validation(change, error):
    request = FXBarRequest(TimeRange(0, MINUTE), 60, "mid", MINUTE)
    with pytest.raises(ValueError, match=error):
        replace(request, **change)


def test_excluded_fixture_slot_and_closed_input(tmp_path):
    ref = install(tmp_path)
    bounds = TimeRange(0, 2 * MINUTE)
    request = FXBarRequest(bounds, 60, "mid", bounds.end_us)
    quality = QualityPolicy(
        "fixture-with-exclusion-v1",
        (
            QualitySpan(bounds, "complete", "packed-fixture"),
            QualitySpan(TimeRange(1, 2), "excluded", "fixture-exclusion"),
        ),
    )
    bars, _ = fixture_bars(tmp_path, ref, request, quality)
    assert [bar.status for bar in bars] == ["excluded", "complete"]
    assert bars[0].open is None and bars[0].quote_count is None
    with opened(tmp_path) as reader:
        stream = reader.iter_bars(ref, request, calendar=NO_CLOSURES)
        stream.input.close()
        with pytest.raises(ValueError, match="incomplete_fx_bar_input"):
            next(stream)
        assert stream.status == "failed"
