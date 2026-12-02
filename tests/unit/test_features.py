"""Literal prices/indices and time edges, independent of the production detector."""

from dataclasses import FrozenInstanceError, replace
from decimal import Decimal as D, localcontext

import pytest

from liqva.domain.asof import AsOfCursor, iter_asof_join
from liqva.domain.completed_bars import BarRequest, CompletedBar, QualityPolicy, QualitySpan
from liqva.domain.dataset_ref import DatasetRef
from liqva.domain.features import (
    BarRecord,
    BarSeriesRef,
    FeatureSeriesRef,
    SwingSpec,
    iter_swings,
)
from liqva.domain.indicators import Bar
from liqva.domain.v2 import MAX_TIME_US, TimeRange

M = 60_000_000
B = 1735689600000000 - 3 * M  # Cross midnight without a session/day reset.
DATASET = DatasetRef("btc-spot", "spot-series", "revision", "0" * 64, "{}", "{}", "old-pin")


def fixture(highs=(1, 3, 2, 5, 4, 2, 6, 1), lows=None, *, tf=60, lag=7, dataset=DATASET):
    step = tf * 1_000_000
    start = B // step * step
    bounds = TimeRange(start, start + len(highs) * step)
    request = BarRequest(bounds, tf, bounds.end_us + lag, start, "none", lag)
    quality = QualityPolicy("literal-v1", (QualitySpan(bounds, "complete", "hand-v1"),))
    series = BarSeriesRef.from_request(dataset, request, quality)
    lows = lows if lows is not None else [0] * len(highs)
    records = []
    for i, (high, low) in enumerate(zip(highs, lows, strict=True)):
        time = start + i * step
        bar = Bar(time, time + step, "complete", "", D(low), D(high), D(low), D(high))
        records.append(
            BarRecord(
                series,
                CompletedBar(bar, None, None, None, start, False, time + step + lag, "unused"),
            )
        )
    return series, records


def feature_ref(series, left=1, right=1, side="high"):
    return FeatureSeriesRef(series, SwingSpec(series.timeframe_s, left, right, side))


def test_literal_strict_high_low_and_distinct_unavailable_noevent():
    series, records = fixture(lows=(0, -2, -1, -5, -4, -2, -6, 0))
    for side, expected in (
        ("high", [None, D(3), False, D(5), False, False, D(6), None]),
        ("low", [None, D(-2), False, D(-5), False, False, D(-6), None]),
    ):
        values = list(iter_swings(records, feature_ref(series, side=side)))
        assert [v.value for v in values] == expected
        assert values[0].unavailable_reason == "insufficient_left_history"
        assert values[-1].unavailable_reason == "insufficient_right_history"
        assert values[2].unavailable_reason is None and values[2].value is False
        assert values[1].event_time_us == B + M
        assert values[1].available_at_us == B + 3 * M + 7
        assert values[1].confirmation_lag_us == M + 7
        assert values[1].input_refs[1].start_us == values[1].event_time_us
        payload = values[1].payload()
        assert payload["value"] == ("3" if side == "high" else "-2")
        assert payload["availability"] == "latest-final-not-point-in-time"
        assert payload["historical_available_at"] == "missing"
        assert values[1].series.bars.dataset.pin_id == "old-pin"
        with pytest.raises(FrozenInstanceError):
            values[1].value = D(999)


@pytest.mark.parametrize(
    "side,highs,lows", [("high", (1, 3, 3, 1), (0, 0, 0, 0)), ("low", (3, 3, 3, 3), (1, 0, 0, 1))]
)
def test_plateau_equality_never_swing(side, highs, lows):
    series, records = fixture(highs, lows)
    values = list(iter_swings(records, feature_ref(series, side=side)))
    assert [v.value for v in values] == [None, False, False, None]


@pytest.mark.parametrize("tf", [60, 300, 900])
def test_configurable_left_right_and_exact_price_context(tf):
    series, records = fixture((1, 3, 2, "5.00000001", 4, 2, 6, 1), tf=tf)
    with localcontext() as context:
        context.prec = 3
        values = list(iter_swings(records, feature_ref(series, 2, 2)))
    assert [v.value for v in values] == [
        None,
        None,
        False,
        D("5.00000001"),
        False,
        False,
        None,
        None,
    ]
    assert values[3].confirmation_lag_us == 2 * tf * 1_000_000 + 7
    assert [v.event_time_us for v in values] == [r.event_time_us for r in records]


@pytest.mark.parametrize("length", [0, 1, 2, 3])
def test_insufficient_history_is_never_false(length):
    series, records = fixture()
    values = list(iter_swings(records[:length], feature_ref(series, 3, 3)))
    assert len(values) == length
    assert all(v.value is None and v.unavailable_reason for v in values)


@pytest.mark.parametrize("bad", ["unknown", "excluded", "empty", "missing"])
def test_bad_child_invalidates_full_window(bad):
    series, records = fixture((1, 4, 2, 1, 3, 1))
    if bad in ("unknown", "excluded"):
        bounds = TimeRange(B + 2 * M, B + 3 * M)
        quality = replace(
            series.quality, spans=series.quality.spans + (QualitySpan(bounds, bad, "bad-child-v1"),)
        )
        series = replace(series, quality=quality)
        records = [
            BarRecord(series, replace(r.value, bar=replace(r.value.bar, coverage=bad, reasons=bad)))
            if i == 2
            else BarRecord(series, r.value)
            for i, r in enumerate(records)
        ]
    elif bad == "empty":
        records[2] = BarRecord(
            series,
            replace(
                records[2].value,
                bar=replace(records[2].value.bar, open=None, high=None, low=None, close=None),
            ),
        )
    else:
        del records[2]
    values = list(iter_swings(records, feature_ref(series)))
    pivot = next(v for v in values if v.event_time_us == B + M)
    assert pivot.value is None
    assert (
        pivot.unavailable_reason
        == {
            "unknown": "unknown",
            "excluded": "excluded",
            "empty": "empty_ohlc",
            "missing": "noncontiguous_window",
        }[bad]
    )


@pytest.mark.parametrize("tf", [60, 300, 900])
@pytest.mark.parametrize("side", ["high", "low"])
def test_prefix_every_bar_cutoff_and_future_perturbation(tf, side):
    series, records = fixture(tf=tf, lows=(0, -2, -1, -5, -4, -2, -6, 0))
    spec = feature_ref(series, 2, 2, side)
    full = list(iter_swings(records, spec))
    for count in range(1, len(records) + 1):
        cutoff = records[count - 1].available_at_us
        prefix = list(iter_swings(records[:count], spec))
        # Terminal unconfirmed diagnostics describe that request, not an emitted signal.
        stable = [v for v in prefix if v.unavailable_reason != "insufficient_right_history"]
        assert stable == [
            v for v in full if v.available_at_us is not None and v.available_at_us <= cutoff
        ]
        for edge in (cutoff - 1, cutoff, cutoff + 1):
            assert AsOfCursor(prefix, spec, max_age_us=series.step).lookup(edge) == AsOfCursor(
                full, spec, max_age_us=series.step
            ).lookup(edge)
    before = full[3]
    altered = records[:6] + [
        BarRecord(series, replace(r.value, bar=replace(r.value.bar, high=D(999), low=D(-999))))
        for r in records[6:]
    ]
    assert list(iter_swings(altered, spec))[3] == before
    cursor = AsOfCursor(full, spec, max_age_us=M)
    at = before.available_at_us
    assert cursor.lookup(at - 1).candidate_event_time_us != before.event_time_us
    assert cursor.lookup(at).record == before


@pytest.mark.parametrize("sizes", [(1,), (2,), (3, 1, 2), (4096,)])
def test_batch_and_day_carry_literal_semantics(sizes):
    series, records = fixture()

    def batched():
        i = n = 0
        while i < len(records):
            size = sizes[n % len(sizes)]
            yield from records[i : i + size]
            i += size
            n += 1

    values = list(iter_swings(batched(), feature_ref(series)))
    assert [v.value for v in values] == [None, D(3), False, D(5), False, False, D(6), None]


def test_asof_future_nearest_trap_cutoff_max_age_and_missing_slot():
    series, records = fixture()
    at = records[1].available_at_us
    cursor = AsOfCursor(records, series, max_age_us=10)
    assert cursor.lookup(at - 1).unavailable_reason == "stale"
    assert cursor.lookup(at).record == records[1]
    assert cursor.lookup(at + 10).record == records[1]
    assert cursor.lookup(at + 11).unavailable_reason == "stale"
    gap = AsOfCursor([records[0], records[2]], series, max_age_us=10 * M)
    assert gap.lookup(records[1].available_at_us - 1).record == records[0]
    assert gap.lookup(records[1].available_at_us).unavailable_reason == "missing_slot"
    assert gap.lookup(records[2].available_at_us).record == records[2]
    assert (
        AsOfCursor(records, series, max_age_us=0)
        .lookup(records[0].available_at_us - 1)
        .unavailable_reason
        == "no_available_record"
    )


def test_equal_availability_last_event_tie_never_skips_unavailable():
    series, records = fixture((1, 3, 2, 1))
    spec = feature_ref(series)
    values = list(iter_swings(records, spec))
    at = values[1].available_at_us
    delayed = replace(values[0], available_at_us=at, confirmation_lag_us=2 * M + 7)
    match = AsOfCursor([delayed, values[1]], spec, max_age_us=M).lookup(at)
    assert match.record == values[1]  # Last event at equal availability wins.
    latest_unavailable = replace(values[1], value=None, unavailable_reason="declared_unavailable")
    cursor = AsOfCursor([values[0], latest_unavailable], spec, max_age_us=M)
    match = cursor.lookup(at)
    assert match.record is None and match.unavailable_reason == "declared_unavailable"
    assert match.candidate_event_time_us == B + M
    assert values[-1].available_at_us is values[-1].confirmation_lag_us is None
    assert (
        AsOfCursor(values, spec, max_age_us=M).lookup(values[-2].available_at_us).record
        == values[-2]
    )


def test_cross_market_tf_shared_eligibility_preserves_standalone():
    spot, a = fixture()
    perp, b = fixture(
        tf=300, dataset=replace(DATASET, instrument_id="btc-perp", series_id="perp-series")
    )
    cutoff = a[3].available_at_us
    standalone = AsOfCursor(a, spot, max_age_us=M).lookup(cutoff)
    assert standalone.record == a[3]
    join = next(
        iter_asof_join(
            [cutoff], (AsOfCursor(a, spot, max_age_us=M), AsOfCursor(b, perp, max_age_us=0))
        )
    )
    assert not join.eligible and join.records == (None, None)
    assert join.matches[0] == standalone
    assert join.matches[1].unavailable_reason == "stale"
    same_tf, c = fixture(
        dataset=replace(DATASET, instrument_id="btc-perp", series_id="perp-series")
    )
    good = next(
        iter_asof_join(
            [cutoff], (AsOfCursor(a, spot, max_age_us=0), AsOfCursor(c, same_tf, max_age_us=0))
        )
    )
    assert good.eligible and good.records == (a[3], c[3])


def test_feature_bar_join_and_unavailable_tail_is_not_an_available_null():
    series, records = fixture()
    spec = feature_ref(series)
    values = list(iter_swings(records[:3], spec))
    cutoff = records[2].available_at_us
    join = next(
        iter_asof_join(
            [cutoff],
            (AsOfCursor(records, series, max_age_us=0), AsOfCursor(values, spec, max_age_us=0)),
        )
    )
    assert join.eligible and join.records == (records[2], values[1])
    assert values[1].value == D(3) and values[2].value is None
    assert values[2].available_at_us is None
    with pytest.raises(ValueError, match="available_record_after_unconfirmed_tail"):
        AsOfCursor([values[0], values[2], values[1]], spec, max_age_us=M).lookup(cutoff)


@pytest.mark.parametrize("change", ["dataset", "tf", "config", "quality"])
def test_typed_input_ref_mismatch_rejects(change):
    series, records = fixture()
    other = {
        "dataset": replace(series, dataset=replace(DATASET, series_id="foreign")),
        "tf": replace(series, timeframe_s=300),
        "config": replace(series, config_id="bar-config2_other"),
        "quality": replace(series, quality=QualityPolicy("other-v1", series.quality.spans)),
    }[change]
    with pytest.raises(ValueError, match="asof_input_ref_mismatch"):
        AsOfCursor(records, other, max_age_us=M).lookup(B + 10 * M)
    with pytest.raises(ValueError, match="swing_input_ref_mismatch"):
        list(iter_swings(records, feature_ref(other)))
    with pytest.raises(ValueError, match="invalid_feature_result_or_refs"):
        replace(
            list(iter_swings(records, feature_ref(series)))[1],
            input_refs=(
                replace(
                    records[1].input_ref, series=replace(series, config_id="bar-config2_other")
                ),
            ),
        )


def test_ordering_duplicate_keys_cutoff_and_input_failure_are_explicit():
    series, records = fixture()
    for ordered in ([records[1], records[0]], [records[0], records[0]]):
        cursor = AsOfCursor(ordered, series, max_age_us=M)
        with pytest.raises(ValueError, match="nonmonotone_asof_input"):
            cursor.lookup(B + 10 * M)
        with pytest.raises(ValueError, match="failed_asof_cursor"):
            cursor.lookup(B + 10 * M)
        with pytest.raises(ValueError, match="nonmonotone_swing_input"):
            list(iter_swings(ordered, feature_ref(series)))
    cursor = AsOfCursor(records, series, max_age_us=M)
    cursor.lookup(B + M)
    with pytest.raises(ValueError, match="nonmonotone_asof_cutoff"):
        cursor.lookup(B)

    def broken():
        yield from records[:3]
        raise RuntimeError("failed-input")

    values = iter_swings(broken(), feature_ref(series))
    assert next(values).unavailable_reason == "insufficient_left_history"
    assert next(values).value == D(3)
    with pytest.raises(RuntimeError, match="failed-input"):
        next(values)


@pytest.mark.parametrize("age", [-1, True, 1.0, MAX_TIME_US + 1])
def test_invalid_max_age(age):
    series, records = fixture()
    with pytest.raises(ValueError, match="invalid_asof_max_age"):
        AsOfCursor(records, series, max_age_us=age)


@pytest.mark.parametrize(
    "kw",
    [
        {"left": 0},
        {"right": 129},
        {"left": True},
        {"side": "structural"},
        {"tie_policy": "last"},
        {"basis": "close"},
        {"algorithm": "other"},
    ],
)
def test_versioned_config_rejects_unsupported(kw):
    args = {"timeframe_s": 60, "left": 1, "right": 1, "side": "high", **kw}
    with pytest.raises(ValueError, match="invalid_swing_spec"):
        SwingSpec(**args)


def test_lazy_bounds_checks_cancellation_and_quality_non_elevation():
    series, records = fixture()
    used = []

    def endless():
        for i in range(100_000):
            used.append(i)
            yield records[i]  # Should stop far before exhausting tiny fixture.

    cursor = AsOfCursor(endless(), series, max_age_us=0)
    assert cursor.lookup(records[1].available_at_us).record == records[1]
    assert used == [0, 1, 2]
    used.clear()
    detector = iter_swings(endless(), feature_ref(series, right=2))
    next(detector)
    assert used == [0, 1, 2]
    detector.close()
    unknown = replace(series, quality=QualityPolicy("native-manifest-unknown-v1"))
    with pytest.raises(ValueError, match="bar_quality_ref_mismatch"):
        BarRecord(unknown, records[0].value)
    with pytest.raises(ValueError, match="bar_time_or_timeframe_mismatch"):
        BarRecord(series, replace(records[0].value, algorithm_available_at_us=B + M))

    def cancel():
        raise RuntimeError("cancelled")

    with pytest.raises(RuntimeError, match="cancelled"):
        next(iter_swings(records, feature_ref(series), check=cancel))
    with pytest.raises(RuntimeError, match="cancelled"):
        AsOfCursor(records, series, max_age_us=M, check=cancel).lookup(B)
