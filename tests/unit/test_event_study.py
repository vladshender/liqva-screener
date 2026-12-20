"""Literal event/price/time oracles, fixed before the label implementation."""

from dataclasses import replace
from decimal import Decimal as D, Inexact, ROUND_UP, localcontext

import pytest

from liqva.domain.completed_bars import BarRequest, CompletedBar, QualityPolicy, QualitySpan
from liqva.domain.dataset_ref import DatasetRef
from liqva.domain.event_study import StudyProtocol, study
from liqva.domain.features import BarRecord, BarSeriesRef, FeatureSeriesRef, SwingSpec, iter_swings
from liqva.domain.indicators import Bar
from liqva.domain.v2 import MAX_TIME_US, TimeRange

M = 60_000_000
B = 1735689600000000


def fixture(prices=(100, 120, 100, 110, 100, 90, 90), *, coverage=None, lag=7, tf=60):
    step = tf * 1_000_000
    bounds = TimeRange(B, B + len(prices) * step)
    spans = tuple(
        QualitySpan(TimeRange(B + i * step, B + (i + 1) * step), c, "synthetic-hand-v1")
        for i, c in enumerate(coverage or ["complete"] * len(prices))
    )
    quality = QualityPolicy("synthetic-hand-v1", spans)
    request = BarRequest(bounds, tf, bounds.end_us + lag, B, "none", lag)
    ref = DatasetRef("btc-spot", "series", "rev", "0" * 64, "{}", "{}", "pin")
    bars = BarSeriesRef.from_request(ref, request, quality)
    records = []
    for i, price in enumerate(prices):
        start = B + i * step
        cov, reason = quality.at(start, start + step)
        p = D(str(price)) if price is not None and cov == "complete" else None
        value = Bar(start, start + step, cov, reason, p, p, p, p)
        records.append(
            BarRecord(
                bars, CompletedBar(value, None, None, None, B, False, start + step + lag, "x")
            )
        )
    return FeatureSeriesRef(bars, SwingSpec(tf, 1, 1, "high")), records


@pytest.mark.parametrize("tf", [60, 300, 900])
@pytest.mark.parametrize("lag", [0, 7, 60_000_007])
def test_completed_close_basis_multiple_timeframes_and_lags(tf, lag):
    step = tf * 1_000_000
    series, records = fixture((100, 120, 100, 110), tf=tf, lag=lag)
    spec = protocol(series, controls=(B + step + lag,), horizons=(step,), end=B + 8 * step)
    result = run(records, spec, features=iter_swings(records, series))
    control, event = result.outcomes
    assert control.return_ratio == D("0.200000000000")
    assert event.return_ratio == D("0.100000000000")
    assert event.start.available_at_us == B + 3 * step + lag


def protocol(series, *, controls=(), horizons=(M,), delay=0, overlap="allow", end=B + 10 * M):
    return StudyProtocol(series, TimeRange(B, end), horizons, delay, controls, overlap)


def run(records, spec, *, features=(), batch=2):
    return study(
        (tuple(records[i : i + batch]) for i in range(0, len(records), batch)), features, spec
    )


def test_confirmed_pivot_availability_and_literal_returns_and_denominators():
    series, records = fixture()
    spec = protocol(series, controls=(B + 4 * M + 7, B + 6 * M + 7), horizons=(M, 2 * M))
    result = run(records, spec, features=iter_swings(records, series))
    # Frozen from the pre-E1 merge base and paired with the literal outcomes below.
    assert spec.protocol_id == (
        "study-protocol_be06963ecf88e02d35a4c5dfa11c7397bb1c96361d7b0bd27f59f2ce84a5b544"
    )
    assert spec.input_ref_id == (
        "study-input_b6d7482eea4aad1bfff454b68c8c555e69a1d7e72f51375b231d5c9d656fd687"
    )
    assert result.payload()["result_id"] == (
        "study-result_514b4c2e411ea0f7e5d5ed401deebe335995fafdf720d720f6118bdb1a4ca8a1"
    )
    events = [r for r in result.outcomes if r.cohort == "event"]
    # Pivot index1 is known only at close index2: start100, then110 and100.
    assert [(r.event_time_us, r.available_at_us) for r in events[:2]] == [
        (B + M, B + 3 * M + 7),
        (B + M, B + 3 * M + 7),
    ]
    assert [r.return_ratio for r in events] == [
        D("0.100000000000"),
        D(0),
        D("-0.100000000000"),
        D("-0.100000000000"),
    ]
    controls = [r for r in result.outcomes if r.cohort == "control"]
    assert [r.return_ratio for r in controls] == [
        D("-0.090909090909"),
        D("-0.181818181818"),
        D(0),
        None,
    ]
    assert controls[-1].reason == "missing_end"
    one = next(s for s in result.summaries if s.cohort == "event" and s.horizon_us == M)
    assert (one.anchors, one.eligible, one.censored, one.mean_return) == (2, 2, 0, D(0))
    two = next(s for s in result.summaries if s.cohort == "control" and s.horizon_us == 2 * M)
    assert (two.anchors, two.eligible, two.censored, two.mean_return) == (
        2,
        1,
        1,
        D("-0.181818181818"),
    )
    assert events[0].start.price == D(100)
    assert events[0].start.available_at_us == B + 3 * M + 7
    assert events[0].end.available_at_us == B + 4 * M + 7


def test_nonexact_sampling_actual_start_horizon_inclusive_delay():
    series, records = fixture((100, 120, 90, 180))
    anchor = B + M + 8  # first availability after anchor is index1, not index0
    spec = protocol(series, controls=(anchor,), horizons=(M + 1,), delay=M - 1)
    row = run(records, spec).outcomes[0]
    # start120 at2M+7, target3M+8, end180 at4M+7 => +0.5
    assert (row.start.price, row.end.price, row.return_ratio) == (
        D(120),
        D(180),
        D("0.500000000000"),
    )
    assert row.start.available_at_us == B + 2 * M + 7
    assert row.end.available_at_us == B + 4 * M + 7
    assert (
        run(records, replace(spec, max_delay_us=M - 2)).outcomes[0].reason == "excess_start_delay"
    )
    exact_start = replace(spec, controls_us=(B + 2 * M + 7,), max_delay_us=M - 2)
    assert run(records, exact_start).outcomes[0].reason == "excess_end_delay"


@pytest.mark.parametrize("kind", ["unknown", "excluded", "empty", "gap", "prefix"])
def test_no_skipping_bad_intermediate_slots(kind):
    coverage = ["complete"] * 5
    prices = [100, 200, 300, 400, 500]
    if kind in ("unknown", "excluded"):
        coverage[1] = kind
    if kind == "empty":
        prices[1] = None
    series, records = fixture(prices, coverage=coverage)
    if kind == "gap":
        del records[1]
    if kind == "prefix":
        del records[0]
    row = run(
        records, protocol(series, controls=(B + M + 7,), horizons=(3 * M,), delay=10 * M)
    ).outcomes[0]
    assert row.return_ratio is None
    assert row.reason == {"empty": "empty_ohlc", "prefix": "missing_prefix"}.get(kind, kind)
    assert row.end is None
    summary = run(
        records, protocol(series, controls=(B + M + 7,), horizons=(3 * M,), delay=10 * M)
    ).summaries[1]
    assert summary.eligible == 0 and summary.censored == 1
    assert summary.excluded == (kind == "excluded")


def test_empty_zero_price_zero_return_and_exclusive_range_end():
    series, records = fixture((100, 100, 100))
    spec = protocol(series, controls=(B + M + 7,))
    assert run([], spec).outcomes[0].reason == "missing_prefix"
    row = run(records, spec).outcomes[0]
    assert row.return_ratio == D(0) and row.reason is None
    bounded = replace(spec, range=TimeRange(B, B + 2 * M + 7))
    assert run(records, bounded).outcomes[0].reason == "horizon_outside_range"
    with pytest.raises(ValueError):
        replace(spec, controls_us=(bounded.range.end_us,), range=bounded.range)
    zero_series, zero = fixture((0, 100))
    with pytest.raises(ValueError, match="price"):
        run(zero, protocol(zero_series, controls=(B + M + 7,)))


def test_overlap_windows_ties_fixed_before_outcomes_and_cohorts_independent():
    series, records = fixture()
    features = [f for f in iter_swings(records, series) if isinstance(f.value, D)]
    a = features[0].available_at_us
    spec = protocol(series, controls=(a, a + M - 1, a + M), overlap="reject")
    result = run(records, spec, features=features)
    controls = [o for o in result.outcomes if o.cohort == "control"]
    assert [r.reason for r in controls] == [None, "overlap_rejected", None]
    assert all(r.reason is None for r in result.outcomes if r.cohort == "event")
    assert next(s for s in result.summaries if s.cohort == "control").overlap_rejected == 1
    # Censoring an earlier anchor must not release its predeclared reservation.
    missing = run([], spec)
    assert [r.reason for r in missing.outcomes] == [
        "missing_prefix",
        "overlap_rejected",
        "missing_prefix",
    ]
    with pytest.raises(ValueError, match="order"):
        run(records, spec, features=features[:1] * 2)


def test_batch_identity_prefix_invariance_and_future_perturbation():
    series, records = fixture()
    spec = protocol(series)
    full_features = list(iter_swings(records, series))
    full = run(records, spec, features=full_features, batch=1)
    for batch in (2, 3, 4096):
        assert (
            run(records, spec, features=iter_swings(records, series), batch=batch).payload()
            == full.payload()
        )
    for cutoff in range(1, len(records) + 1):
        prefix = list(iter_swings(records[:cutoff], series))

        def known(fs):
            return [
                f
                for f in fs
                if f.available_at_us is not None
                and f.available_at_us <= records[cutoff - 1].available_at_us
            ]

        assert known(prefix) == known(full_features)
    altered = records[:4] + [
        replace(
            r,
            value=replace(
                r.value,
                bar=replace(r.value.bar, open=D(777), high=D(777), low=D(777), close=D(777)),
            ),
        )
        for r in records[4:]
    ]
    changed = run(altered, spec, features=iter_swings(altered, series))

    def early(r):
        return next(o for o in r.outcomes if o.event_time_us == B + M)

    assert early(changed) == early(full)  # its horizon ends before perturbed suffix
    changed_price = (
        records[:3]
        + [
            replace(
                records[3],
                value=replace(records[3].value, bar=replace(records[3].value.bar, close=D(150))),
            )
        ]
        + records[4:]
    )
    assert early(run(changed_price, spec, features=full_features)).return_ratio == D(
        "0.500000000000"
    )


def test_native_unknown_no_upgrade_and_reference_mismatch():
    series, records = fixture(coverage=["unknown"] * 7)
    result = run(
        records, protocol(series, controls=(B + M + 7,)), features=iter_swings(records, series)
    )
    assert result.outcomes[0].reason == "unknown"
    assert not [o for o in result.outcomes if o.cohort == "event"]
    for foreign in (
        replace(series.bars, dataset=replace(series.bars.dataset, revision_id="foreign")),
        replace(series.bars, dataset=replace(series.bars.dataset, instrument_id="eth")),
        replace(series.bars, config_id="bar-config2_other"),
        replace(series.bars, quality=QualityPolicy("other")),
    ):
        with pytest.raises(ValueError, match="ref"):
            run([replace(records[0], series=foreign)], protocol(series))


def test_precision_independent_of_ambient_context_and_source_prices_preserved():
    series, records = fixture((3, 1, 1))
    spec = protocol(series, controls=(B + M + 7,))
    with localcontext() as ctx:
        ctx.prec, ctx.rounding, ctx.traps[Inexact] = 2, ROUND_UP, True
        result = run(records, spec)
        assert result.outcomes[0].return_ratio == D("-0.666666666667")
        assert result.outcomes[0].start.price == D(3)
    assert result.payload()["result_id"] == run(records, spec).payload()["result_id"]


@pytest.mark.parametrize("increment,expected", [(1, "0.000000000000"), (3, "0.000000000002")])
def test_half_even_ratio_rounding_ties(increment, expected):
    series, records = fixture((2_000_000_000_000, 2_000_000_000_000 + increment))
    row = run(records, protocol(series, controls=(B + M + 7,))).outcomes[0]
    assert row.return_ratio == D(expected)


def test_boundaries_anchor_pending_result_and_feature_exhaustion(monkeypatch):
    from liqva.domain import event_study

    series, records = fixture()
    # 256 anchors x8 horizons =2048 censored labels, no silent truncation.
    spec = protocol(
        series, controls=tuple(B + M + 8 + i for i in range(256)), horizons=tuple(range(1, 9))
    )
    result = run([], spec)
    assert len(result.outcomes) == 2048
    assert all(o.reason == "excess_start_delay" for o in result.outcomes)
    features = [f for f in iter_swings(records, series) if isinstance(f.value, D)]
    with pytest.raises(ValueError, match="anchor_limit"):
        run([], spec, features=features[:1])
    with pytest.raises(ValueError, match="ref"):
        run(
            records,
            protocol(series),
            features=[
                replace(features[0], series=replace(series, spec=SwingSpec(60, 1, 1, "low")))
            ],
        )

    def broken_features():
        yield features[0]
        raise RuntimeError("feature exhaustion failed")

    with pytest.raises(RuntimeError, match="feature exhaustion"):
        run(records, protocol(series), features=broken_features())
    # Reduced envelope exercises both read counters on the same bounded algorithm.
    monkeypatch.setattr(event_study, "MAX_INPUT", 2)
    with pytest.raises(ValueError, match="observation_limit"):
        run(records, protocol(series))
    with pytest.raises(ValueError, match="feature_limit"):
        run([], protocol(series), features=iter_swings(records, series))
    with pytest.raises(ValueError, match="batch_count_limit"):
        study(((), (), ()), (), protocol(series))


@pytest.mark.parametrize("price", ["NaN", "Infinity", "-1", "0.000000001", "1e30", "1e-999999"])
def test_invalid_endpoint_price_fails_closed(price):
    series, records = fixture((1, 2))
    invalid = replace(
        records[0],
        value=replace(records[0].value, bar=replace(records[0].value.bar, close=D(price))),
    )
    with pytest.raises(ValueError, match="price"):
        run([invalid, records[1]], protocol(series, controls=(B + M + 7,)))


def test_invalid_protocol_order_bounds_and_input_failure_no_success():
    series, records = fixture()
    spec = protocol(series)
    for kwargs in (
        dict(horizons_us=()),
        dict(horizons_us=(M, M)),
        dict(horizons_us=(0,)),
        dict(horizons_us=(M,) * 9),
        dict(max_delay_us=-1),
        dict(controls_us=(B + 2 * M, B + M)),
        dict(controls_us=(B + M,) * 257),
        dict(basis="mid"),
        dict(overlap="future-best"),
    ):
        with pytest.raises(ValueError):
            replace(spec, **kwargs)
    with pytest.raises(ValueError):
        replace(spec, range=TimeRange(0, MAX_TIME_US + 1))
    with pytest.raises(ValueError, match="order"):
        run(records[:1] * 2, spec)
    with pytest.raises(ValueError, match="batch"):
        study((tuple(records[:1] * 4097),), (), spec)
    crowded = replace(
        spec,
        horizons_us=tuple(range(1, 9)),
        max_delay_us=M,
        controls_us=tuple(B + M + 7 + i for i in range(17)),
    )
    with pytest.raises(ValueError, match="pending"):
        run(records, crowded)

    def broken():
        yield tuple(records)
        raise RuntimeError("incomplete input")

    with pytest.raises(RuntimeError, match="incomplete"):
        study(broken(), (), spec)
