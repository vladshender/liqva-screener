"""Hand-derived formation geometry and time oracles for E1-A."""

from dataclasses import replace
from decimal import Decimal as D, localcontext
from itertools import chain

import pytest

from liqva.domain.completed_bars import (
    BarRequest,
    CompletedBar,
    QualityPolicy,
    QualitySpan,
    iter_completed_bars,
)
from liqva.domain.dataset_ref import DatasetRef
from liqva.domain.features import BarRecord, BarSeriesRef, SwingSpec
from liqva.domain.fvg import FvgSeriesRef, FvgSpec, FvgZone, iter_fvgs
from liqva.domain.indicators import Bar
from liqva.domain.v2 import TimeRange

MIDNIGHT = 1_735_689_600_000_000
M = 60_000_000
START = MIDNIGHT - 2 * M
LAG = 7
BULL = ((98, 100, 97, 99), (110, 111, 109, 110), (106, 108, 103, 107))
BEAR = ((107, 110, 105, 108), (93, 95, 92, 94), (99, 101, 97, 98))
DATASET = DatasetRef("btc-spot", "series", "rev", "0" * 64, "{}", "{}", "pin")


def fixture(candles=BULL, *, start=START, coverage=None, lag=LAG):
    bounds = TimeRange(start, start + len(candles) * M)
    if coverage is None:
        spans = (QualitySpan(bounds, "complete", "hand-v1"),)
    else:
        spans = tuple(
            QualitySpan(TimeRange(start + i * M, start + (i + 1) * M), kind, "hand-v1")
            for i, kind in enumerate(coverage)
        )
    quality = QualityPolicy("hand-v1", spans)
    request = BarRequest(bounds, 60, bounds.end_us + lag, start, "none", lag)
    bars = BarSeriesRef.from_request(DATASET, request, quality)
    records = []
    for i, ohlc in enumerate(candles):
        slot = start + i * M
        cov, reason = quality.at(slot, slot + M)
        bar = Bar(
            slot, slot + M, cov, reason, *(D(str(x)) if x is not None else None for x in ohlc)
        )
        records.append(
            BarRecord(bars, CompletedBar(bar, None, None, None, start, False, slot + M + lag, "x"))
        )
    return bars, records


def detect(bars, records, direction="bullish", **options):
    return iter_fvgs(records, FvgSeriesRef(bars, FvgSpec(bars.timeframe_s, direction)), **options)


@pytest.mark.parametrize(
    "direction,candles,bounds",
    [
        ("bullish", BULL, ("100", "103", "3")),
        ("bearish", BEAR, ("101", "105", "4")),
        ("bearish", BULL, None),
        ("bullish", BEAR, None),
        ("bullish", (BULL[0], BULL[1], (106, 108, 100, 107)), None),  # wick touch
        ("bullish", (BULL[0], BULL[1], (106, 108, 99, 107)), None),  # bodies still gap
        ("bearish", (BEAR[0], BEAR[1], (99, 105, 97, 98)), None),
        ("bearish", (BEAR[0], BEAR[1], (99, 106, 97, 98)), None),
        (
            "bullish",
            (
                ("999999999999999999999999999999.99999998",) * 4,
                BULL[1],
                ("999999999999999999999999999999.99999999",) * 4,
            ),
            (
                "999999999999999999999999999999.99999998",
                "999999999999999999999999999999.99999999",
                "0.00000001",
            ),
        ),
    ],
)
def test_exact_wick_geometry_or_proven_false(direction, candles, bounds):
    bars, records = fixture(candles)
    with localcontext() as ctx:
        ctx.prec = 3
        ctx.Emax = 9
        first, center, tail = detect(bars, records, direction)
        if bounds is None:
            assert center.value is False
        else:
            zone = center.value
            assert isinstance(zone, FvgZone)
            assert (zone.lower, zone.upper, zone.width) == tuple(map(D, bounds))
    assert first.value is tail.value is None
    assert first.unavailable_reason == "insufficient_left_history"
    assert first.available_at_us == MIDNIGHT + LAG
    assert tail.unavailable_reason == "insufficient_right_history"
    assert tail.available_at_us is tail.confirmation_lag_us is None
    assert center.unavailable_reason is None
    assert center.event_time_us == MIDNIGHT - M
    assert center.available_at_us == MIDNIGHT + M + LAG
    assert center.confirmation_lag_us == M + LAG
    assert [ref.start_us for ref in center.input_refs] == [START, START + M, MIDNIGHT]
    assert [ref.available_at_us for ref in center.input_refs] == [
        START + M + LAG,
        MIDNIGHT + LAG,
        MIDNIGHT + M + LAG,
    ]
    assert all(ref.series == bars and ref.coverage == "complete" for ref in center.input_refs)


@pytest.mark.parametrize(
    "candle,coverage,reason",
    [
        ((None,) * 4, "complete", "empty_ohlc"),
        ((110, None, 109, 110), "complete", "empty_ohlc"),
        (BULL[1], "unknown", "declared_unknown"),
        (BULL[1], "excluded", "declared_exclusion"),
        ((110, "NaN", 109, 110), "complete", "unsupported_ohlc"),
        ((110, 111, "109.000000001", 110), "complete", "unsupported_ohlc"),
        ((110, 111, 109, 112), "complete", "unsupported_ohlc"),
        ((110, 111, 0, 110), "complete", "unsupported_ohlc"),
    ],
)
def test_middle_candle_must_also_be_eligible(candle, coverage, reason):
    bars, records = fixture((BULL[0], candle, BULL[2]), coverage=["complete", coverage, "complete"])
    row = list(detect(bars, records))[1]
    assert row.value is None
    assert row.unavailable_reason == reason
    assert row.available_at_us == MIDNIGHT + M + LAG


@pytest.mark.parametrize("missing", [1, 2])
def test_missing_slots_stay_unavailable_on_either_join(missing):
    bars, records = fixture((*BULL, (112, 114, 111, 113)))
    del records[missing]
    row = list(detect(bars, records))[1]
    assert row.value is None
    assert row.unavailable_reason == "noncontiguous_window"
    assert row.event_time_us == (MIDNIGHT if missing == 1 else MIDNIGHT - M)
    assert row.available_at_us == MIDNIGHT + 2 * M + LAG


@pytest.mark.parametrize(
    "count,reasons",
    [
        (0, ()),
        (1, ("insufficient_right_history",)),
        (2, ("insufficient_left_history", "insufficient_right_history")),
    ],
)
def test_unavailable_history_edges(count, reasons):
    bars, records = fixture()
    rows = list(detect(bars, records[:count]))
    assert tuple(r.unavailable_reason for r in rows) == reasons
    assert all(r.value is None for r in rows)
    if rows:
        assert rows[-1].available_at_us is rows[-1].confirmation_lag_us is None


@pytest.mark.parametrize("tf", [60, 300, 900])
@pytest.mark.parametrize("direction,candles", [("bullish", BULL), ("bearish", BEAR)])
@pytest.mark.parametrize("lag", [0, LAG])
def test_every_cutoff_uses_only_available_completed_bars(tf, direction, candles, lag):
    step = tf * 1_000_000
    start = MIDNIGHT - 2 * step
    bounds = TimeRange(start, start + 5 * step)
    quality = QualityPolicy("hand-v1", (QualitySpan(bounds, "complete", "literal-v1"),))
    source = (*candles, (106, 114, 99, 110), (111, 112, 110, 112))
    facts = [
        (start + i * step + j, i * 4 + j, D(price), D(1), False)
        for i, ohlc in enumerate(source)
        for j, price in enumerate(ohlc)
    ]

    def scan(cutoff, input_facts=facts):
        request = BarRequest(bounds, tf, cutoff, start, "none", lag)
        bars = BarSeriesRef.from_request(DATASET, request, quality)
        records = (
            BarRecord(bars, bar)
            for bar in iter_completed_bars(input_facts, request, quality, input_scope="hand")
        )
        return list(detect(bars, records, direction))

    full = scan(bounds.end_us + lag)
    confirm = start + 3 * step + lag
    zone = full[1].value
    assert isinstance(zone, FvgZone)
    assert (zone.lower, zone.upper, zone.width) == (
        (D(100), D(103), D(3)) if direction == "bullish" else (D(101), D(105), D(4))
    )
    assert full[1].event_time_us == start + step
    assert full[1].available_at_us == confirm
    assert full[1].confirmation_lag_us == step + lag
    # Check both boundaries of each slot, also when close precedes availability.
    for close in range(start, bounds.end_us + step, step):
        for cutoff in {close - 1, close, close + lag - 1, close + lag, close + lag + 1}:
            prefix = [r for r in scan(cutoff) if r.available_at_us is not None]
            assert prefix == [
                r for r in full if r.available_at_us is not None and r.available_at_us <= cutoff
            ]
    assert scan(start + 3 * step - 1)[-1].unavailable_reason == "insufficient_right_history"
    assert scan(confirm - 1)[-1].available_at_us is None
    assert scan(confirm)[1] == full[1]
    altered = [(*f[:2], D(1), *f[3:]) for f in facts[12:]]
    assert scan(bounds.end_us + lag, facts[:12] + altered)[:2] == full[:2]


@pytest.mark.parametrize("split", [1, 2, 3, 4096])
def test_same_witnesses_across_bar_partitions_and_midnight(split):
    bars, records = fixture((*BULL, *BEAR))
    batches = (records[i : i + split] for i in range(0, len(records), split))
    rows = list(detect(bars, chain.from_iterable(batches)))
    assert rows == list(detect(bars, records))
    assert [row.value for row in rows] == [
        None,
        FvgZone(D(100), D(103)),
        False,
        False,
        False,
        None,
    ]


@pytest.mark.parametrize("indices", [(0, 0), (1, 0), (0, 1, 2, 1)])
def test_duplicate_and_backward_input_fail_explicitly(indices):
    bars, records = fixture()
    with pytest.raises(ValueError, match="nonmonotone_fvg_input"):
        list(detect(bars, (records[i] for i in indices)))


@pytest.mark.parametrize("failure", ["cancel", "upstream"])
def test_bounded_reads_and_no_tail_after_failure(failure):
    bars, records = fixture()
    used = []

    def source():
        for record in records:
            used.append(record.event_time_us)
            yield record
        if failure == "upstream":
            raise RuntimeError("upstream")

    cancelled = False

    def check():
        if cancelled:
            raise RuntimeError("cancel")

    rows = detect(bars, source(), check=check)
    assert next(rows).unavailable_reason == "insufficient_left_history"
    assert used == [START, START + M]
    assert next(rows).value == FvgZone(D(100), D(103))
    assert used == [START, START + M, MIDNIGHT]
    cancelled = failure == "cancel"
    with pytest.raises(RuntimeError, match=failure):
        next(rows)


@pytest.mark.parametrize(
    "changes",
    [{"timeframe_s": 120}, {"timeframe_s": 60.0}, {"direction": "high"}, {"algorithm": "v2"}],
)
def test_spec_rejects_incompatible_configuration(changes):
    with pytest.raises(ValueError, match="invalid_fvg_spec"):
        FvgSpec(**{"timeframe_s": 60, "direction": "bullish", **changes})
    with pytest.raises(TypeError, match="left"):
        FvgSpec(60, "bullish", left=1)


@pytest.mark.parametrize("change", ["revision", "pin", "config", "quality", "lag"])
def test_foreign_inputs_rejected_before_use(change):
    bars, records = fixture()
    other = {
        "revision": replace(bars, dataset=replace(DATASET, revision_id="foreign")),
        "pin": replace(bars, dataset=replace(DATASET, pin_id="other")),
        "config": replace(bars, config_id="bar-config2_other"),
        "quality": replace(bars, quality=replace(bars.quality, profile_id="other-v1")),
        "lag": replace(bars, lag_us=LAG + 1),
    }[change]
    with pytest.raises(ValueError, match="fvg_input_ref_mismatch"):
        list(detect(other, records))


def test_feature_identity_and_swing_config_ids():
    bars, records = fixture()
    bull = FvgSpec(60, "bullish")
    bear = FvgSpec(60, "bearish")
    high = SwingSpec(60, 1, 1, "high")
    low = SwingSpec(60, 1, 1, "low")
    assert (
        high.config_id
        == "swing-config2_a3450729bb4952389e516e89928ec35bc7a21f49fa753f300008d4d9c72b2638"
    )
    assert (
        low.config_id
        == "swing-config2_818ed6dea292581d04bb17770ade67037a237f885c9462fc3c2506dd4d429413"
    )
    assert bull.algorithm == bear.algorithm == "strict-three-candle-fvg-v1"
    assert (
        len(
            {
                bull.config_id,
                bear.config_id,
                FvgSpec(300, "bullish").config_id,
                high.config_id,
                low.config_id,
            }
        )
        == 5
    )
    assert list(detect(bars, records))[1].series == FvgSeriesRef(bars, bull)
    with pytest.raises(ValueError, match="feature_timeframe_mismatch"):
        FvgSeriesRef(bars, FvgSpec(300, "bullish"))
    with pytest.raises(ValueError, match="invalid_fvg_series_ref"):
        FvgSeriesRef(bars, high)


def test_typed_result_rejects_early_confirmation_and_ineligible_refs():
    bars, records = fixture()
    row = list(detect(bars, records))[1]
    with pytest.raises(ValueError, match="invalid_fvg_availability"):
        replace(row, available_at_us=row.available_at_us - 1)
    with pytest.raises(ValueError, match="ineligible_fvg_value"):
        replace(
            row, input_refs=(replace(row.input_refs[0], coverage="unknown"), *row.input_refs[1:])
        )
