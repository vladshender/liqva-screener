"""Independent indexed oracle and resource/failure checks for streaming labels."""

import hashlib
import itertools
import json
from asyncio import CancelledError
from collections import Counter
from dataclasses import replace
from decimal import Decimal, Inexact, ROUND_UP, localcontext
from fractions import Fraction
from weakref import WeakSet, WeakValueDictionary

import pytest

from liqva.domain import event_study
from liqva.domain.completed_bars import BarRequest, CompletedBar, QualityPolicy, QualitySpan
from liqva.domain.dataset_ref import DatasetRef
from liqva.domain.event_study import Outcome, StudyProtocol, study, study_stream
from liqva.domain.features import BarRecord, BarSeriesRef, FeatureSeriesRef, SwingSpec, iter_swings
from liqva.domain.indicators import Bar
from liqva.domain.v2 import TimeRange
from scripts.event_study_example import example_result

BASE = 1735689600000000
STEP = 60_000_000
LAG = 7
SCALE = 10**12
MISSING, UNKNOWN, EXCLUDED, EMPTY = 4802, 6402, 9602, 12802


def available(i):
    return BASE + (i + 1) * STEP + LAG


def source_slot(i, period=32):
    if i in (MISSING, 16000):
        return None, "gap"
    if i == UNKNOWN:
        return None, "unknown"
    if i == EXCLUDED:
        return None, "excluded"
    if i == EMPTY:
        return None, "empty_ohlc"
    return (140 if i % period == period - 1 else 120), None


def close(i):
    return {2: 103, 3: 97, 4: 97, 5: 119}.get(i % 32, 100)


def synthetic(size, period=32, *, changed_after=None):
    bounds = TimeRange(BASE, BASE + size * STEP)
    quality = QualityPolicy(
        "synthetic-stream-only",
        (QualitySpan(bounds, "complete", "synthetic-stream-only"),)
        + tuple(
            QualitySpan(
                TimeRange(BASE + i * STEP, BASE + (i + 1) * STEP), coverage, "synthetic-stream-only"
            )
            for i, coverage in ((UNKNOWN, "unknown"), (EXCLUDED, "excluded"))
            if i < size
        ),
    )
    ref = DatasetRef("btc-spot", "synthetic", "synthetic-stream-revision", "0" * 64, "{}", "{}")
    request = BarRequest(bounds, 60, bounds.end_us + LAG, BASE, "none", LAG)
    bars = BarSeriesRef.from_request(ref, request, quality)
    series = FeatureSeriesRef(bars, SwingSpec(60, 1, 1, "high"))

    def records():
        for i in range(size):
            high, reason = source_slot(i, period)
            if reason == "gap":
                continue
            start = BASE + i * STEP
            coverage, evidence = quality.at(start, start + STEP)
            price = close(i) + (changed_after is not None and i > changed_after)
            p = Decimal(price) if high is not None else None
            bar = Bar(start, start + STEP, coverage, evidence, p, high and Decimal(high), p, p)
            yield BarRecord(
                bars, CompletedBar(bar, None, None, None, BASE, False, available(i), "x")
            )

    return series, records


def make_protocol(series, size, *, horizons=5, controls=(), overlap="allow"):
    return StudyProtocol(
        series,
        TimeRange(BASE, available(size + 1)),
        tuple(i * STEP for i in range(1, horizons + 1)),
        0,
        controls,
        overlap,
    )


def stream(records, spec, batch, sink):
    return study_stream(
        itertools.batched(records(), batch),
        iter_swings(
            itertools.chain.from_iterable(itertools.batched(records(), batch)), spec.series
        ),
        spec,
        on_outcome=sink,
    )


def oracle(size, controls, horizons):
    """Index the synthetic source and use rational arithmetic with integer ties-to-even."""
    source = [source_slot(i) for i in range(size)]
    events = [
        (i + 1, i, (i - 1, i, i + 1))
        for i in range(1, size - 1)
        if all(source[j][1] is None for j in (i - 1, i, i + 1))
        and source[i][0] > max(source[i - 1][0], source[i + 1][0])
    ]
    expected = {}
    for cohort, anchors in (
        ("event", [(available(start), BASE + pivot * STEP, refs) for start, pivot, refs in events]),
        ("control", [(t, t, ()) for t in controls]),
    ):
        reserved_until = -1
        for time, event_time, refs in anchors:
            rejected = time < reserved_until
            if not rejected:
                reserved_until = time + horizons * STEP
            start_slot, remainder = divmod(time - available(0), STEP)
            for horizon in range(1, horizons + 1):
                start = end = ticks = None
                if rejected:
                    reason = "overlap_rejected"
                elif remainder:
                    reason = "excess_start_delay"
                elif start_slot >= size or source[start_slot][1] == "gap":
                    reason = "missing_prefix"
                elif source[start_slot][1] is not None:
                    reason = source[start_slot][1]
                else:
                    start = start_slot
                    target = start + horizon
                    reason = next(
                        (
                            source[j][1]
                            for j in range(start + 1, min(size, target + 1))
                            if source[j][1]
                        ),
                        None,
                    )
                    if reason is None and target >= size:
                        reason = "missing_end" if target < size + 1 else "horizon_outside_range"
                    if reason is None:
                        end = target
                        ticks = round((Fraction(close(end), close(start)) - 1) * SCALE)
                expected[cohort, time, event_time, horizon * STEP] = start, end, ticks, reason, refs
    return expected


def semantic(row):
    def index(endpoint):
        if endpoint is None:
            return None
        i, remainder = divmod(endpoint.bar_start_us - BASE, STEP)
        assert remainder == 0
        assert endpoint.bar_end_us == BASE + (i + 1) * STEP
        assert (endpoint.available_at_us, endpoint.price) == (available(i), close(i))
        return i

    ticks = None
    if row.return_ratio is not None:
        assert row.return_ratio.as_tuple().exponent == -12
        exact = Fraction(row.return_ratio) * SCALE
        assert exact.denominator == 1
        ticks = exact.numerator
    refs = tuple((r.start_us - BASE) // STEP for r in row.input_refs)
    for ref, i in zip(row.input_refs, refs, strict=True):
        assert (ref.start_us, ref.end_us, ref.available_at_us, ref.coverage, ref.reasons) == (
            BASE + i * STEP,
            BASE + (i + 1) * STEP,
            available(i),
            "complete",
            "",
        )
    return index(row.start), index(row.end), ticks, row.reason, refs


def test_large_exact_oracle_and_emission_order():
    size = 20_482
    series, records = synthetic(size)
    controls = (
        available(0),
        available(1),
        available(12) + 1,
        available(MISSING - 2),
        available(UNKNOWN),
        available(UNKNOWN + 1),
        available(12800),
        available(16000),
        available(size - 1),
    )
    spec = make_protocol(series, size, controls=controls, overlap="reject")
    expect = oracle(size, controls, 5)
    assert len(expect) // 5 >= 512 and len(expect) > 2048
    assert {v[3] for v in expect.values()} == {
        None,
        "overlap_rejected",
        "excess_start_delay",
        "missing_prefix",
        "gap",
        "unknown",
        "excluded",
        "empty_ohlc",
        "missing_end",
        "horizon_outside_range",
    }
    assert any(v[2] == 0 for v in expect.values())
    initial_order = None
    for batch in (1, 127, 4096):
        emitted = {}

        def accept(row):
            key = (row.cohort, row.available_at_us, row.event_time_us, row.horizon_us)
            assert key not in emitted and row.input_refs == tuple(
                r for r in row.input_refs if r.series == series.bars
            )
            emitted[key] = semantic(row)

        summaries = stream(records, spec, batch, accept)
        assert emitted == expect
        order = list(emitted)
        if initial_order is None:
            initial_order = order
            assert order != sorted(order)
            # A pivot at 4095 is confirmed in the next 4096-row batch.
            cross_batch = ("event", available(4096), BASE + 4095 * STEP, STEP)
            assert emitted[cross_batch] == (4096, 4097, 0, None, (4094, 4095, 4096))
        assert order == initial_order
        assert [(s.cohort, s.horizon_us) for s in summaries] == [
            (cohort, h) for cohort in ("event", "control") for h in spec.horizons_us
        ]
        for summary in summaries:
            rows = [
                v
                for (c, _, _, h), v in expect.items()
                if (c, h) == (summary.cohort, summary.horizon_us)
            ]
            ticks = [v[2] for v in rows if v[2] is not None]
            reasons = Counter(v[3] for v in rows if v[3] is not None)
            assert summary.anchors == len(rows)
            assert summary.eligible == summary.mean_denominator == len(ticks)
            assert summary.censored == len(rows) - len(ticks)
            assert summary.censored_reasons == tuple(sorted(reasons.items()))
            assert summary.excluded == reasons["excluded"]
            assert summary.overlap_rejected == reasons["overlap_rejected"]
            assert summary.mean_return == Decimal(f"{round(Fraction(sum(ticks), len(ticks)))}e-12")
            assert summary.mean_return.as_tuple().exponent == -12


def test_v1_frozen_payload_and_stream_equivalence_under_ambient_context():
    payload = example_result().payload()
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode()
    assert hashlib.sha256(encoded).hexdigest() == (
        "03a4867fa44ce1c5e0fc7c2229e2e2ee0fc2f5dc3a96b4ee6e081de96b830efb"
    )
    series, records = synthetic(80)
    spec = make_protocol(series, 80, controls=(available(0), available(33), available(79)))
    expected = study(itertools.batched(records(), 3), iter_swings(records(), series), spec)
    rows = []
    with localcontext() as context:
        context.prec, context.rounding, context.traps[Inexact] = 2, ROUND_UP, True
        summaries = stream(records, spec, 1, rows.append)
    assert summaries == expected.summaries
    assert tuple(
        sorted(rows, key=lambda r: (r.cohort, r.available_at_us, r.event_time_us, r.horizon_us))
    ) == (expected.outcomes)
    empty = study_stream((), (), replace(spec, controls_us=()), on_outcome=pytest.fail)
    assert len(empty) == 10
    assert all(s.anchors == s.mean_denominator == 0 and s.mean_return is None for s in empty)


def test_future_perturbation_preserves_already_resolved_prefix():
    cutoff = 128
    series, records = synthetic(200)
    changed_series, changed = synthetic(200, changed_after=cutoff)
    assert series == changed_series
    spec = make_protocol(series, 200)
    original, perturbed = [], []
    stream(records, spec, 127, original.append)
    stream(changed, spec, 127, perturbed.append)

    def early(rows):
        return [r for r in rows if r.end is not None and r.end.available_at_us <= available(cutoff)]

    assert early(original) and early(original) == early(perturbed)
    assert original != perturbed


@pytest.mark.parametrize(
    "prices",
    [
        ("4000000000000", "4000000000002", "4000000000000", "4000000000005"),
        ("0.00000001", "999999999999999999999999999999.99999999", "3", "1"),
    ],
)
def test_mean_of_exact_scale12_returns(prices):
    series, records = synthetic(4)
    spec = make_protocol(series, 4, horizons=1, controls=(available(0), available(2)))
    ticks = [round((Fraction(prices[i + 1]) / Fraction(prices[i]) - 1) * SCALE) for i in (0, 2)]

    def priced():
        for record, price in zip(records(), prices, strict=True):
            bar = replace(record.value.bar, close=Decimal(price))
            yield (replace(record, value=replace(record.value, bar=bar)),)

    rows = []
    with localcontext() as context:
        context.prec, context.rounding, context.traps[Inexact] = 2, ROUND_UP, True
        summaries = study_stream(priced(), (), spec, on_outcome=rows.append)
    assert [r.return_ratio for r in rows] == [Decimal(f"{tick}e-12") for tick in ticks]
    assert summaries[1].mean_return == Decimal(f"{round(Fraction(sum(ticks), 2))}e-12")


@pytest.mark.parametrize("failure", ["bar", "feature", "cancel"])
def test_partial_emission_has_no_success_and_inputs_are_caller_owned(failure):
    series, records = synthetic(70)
    spec = make_protocol(series, 70, horizons=1)
    bars_done = features_done = closed = False
    rows = []

    def bars():
        nonlocal bars_done, closed
        try:
            yield tuple(itertools.islice(records(), 35))
            bars_done = True
            if failure == "bar":
                raise RuntimeError("late bar read")
        finally:
            closed = True

    def features():
        nonlocal features_done
        for feature in iter_swings(records(), series):
            if feature.event_time_us > BASE + 63 * STEP:
                assert rows
                if failure == "feature":
                    assert closed
                    raise RuntimeError("late feature read")
            yield feature
        features_done = True

    def accept(row):
        rows.append(row)
        assert not bars_done and not features_done
        if failure == "cancel":
            raise CancelledError

    bar_input, feature_input = bars(), features()
    try:
        error = CancelledError if failure == "cancel" else RuntimeError
        with pytest.raises(error, match="" if failure == "cancel" else f"late {failure} read"):
            study_stream(bar_input, feature_input, spec, on_outcome=accept)
        assert len(rows) == 1 and rows[0].reason is None
        assert closed == (failure != "cancel")
    finally:
        feature_input.close()
        bar_input.close()
    assert closed and not features_done


def test_success_follows_input_exhaustion_and_final_censoring():
    series, records = synthetic(34)
    spec = make_protocol(series, 34, horizons=2)
    exhausted = set()
    observations = []

    def tracked(name, rows):
        yield from rows
        exhausted.add(name)

    def accept(row):
        observations.append((row.reason, frozenset(exhausted)))

    summaries = study_stream(
        tracked("bars", itertools.batched(records(), 1)),
        tracked("features", iter_swings(records(), series)),
        spec,
        on_outcome=accept,
    )
    assert observations == [
        (None, {"features"}),
        ("missing_end", {"bars", "features"}),
    ]
    assert summaries[1].censored_reasons == (("missing_end", 1),)


@pytest.mark.parametrize(("cap", "horizons", "failure"), [(1024, 1, "anchor"), (512, 8, "result")])
def test_actual_stream_anchor_and_outcome_caps(cap, horizons, failure):
    def run(n):
        size = 2 * n + 1
        series, records = synthetic(size, period=2)
        return stream(records, make_protocol(series, size, horizons=horizons), 127, count)

    emitted = 0

    def count(_):
        nonlocal emitted
        emitted += 1

    run(cap)
    assert emitted == cap * horizons
    emitted = 0
    with pytest.raises(ValueError, match=f"study_{failure}_limit"):
        run(cap + 1)
    if failure == "result":
        assert emitted == 4096


def test_stream_pending_boundary():
    series, records = synthetic(5)
    controls = tuple(BASE + LAG + i for i in range(1, 130))
    spec = replace(make_protocol(series, 5, horizons=1, controls=controls), max_delay_us=STEP)

    def batches():
        return itertools.batched(records(), 1)

    summaries = study_stream(
        batches(), (), replace(spec, controls_us=controls[:-1]), on_outcome=lambda _: None
    )
    assert summaries[1].eligible == 128
    with pytest.raises(ValueError, match="study_pending_limit"):
        study_stream(batches(), (), spec, on_outcome=pytest.fail)


@pytest.mark.parametrize(("end", "expected"), [(27, ()), (28, (17,)), (48, (17, 37))])
def test_baseline_grid_exclusive_end_and_lag(end, expected):
    from liqva.domain.study_baseline import baseline_slots

    assert baseline_slots(TimeRange(0, end), 10, 7, 10, 256) == expected
    assert baseline_slots(TimeRange(0, 76), 10, 7, 23, 256) == (17,)


@pytest.mark.parametrize(("horizons", "cap"), [(1, 256), (4, 256), (8, 128)])
def test_baseline_cap_spans_native_range(horizons, cap):
    series, _ = synthetic(20_480)
    end = BASE + 20_480 * STEP
    spec = replace(
        make_protocol(series, 20_480, horizons=horizons),
        range=TimeRange(BASE, end),
        max_delay_us=STEP // 4,
        baseline=True,
    )
    slots = spec.baseline_times()
    assert len(slots) == cap
    assert slots[0] == available(0)
    assert slots[-1] == end - (horizons + 1) * STEP + LAG
    assert min(b - a for a, b in itertools.pairwise(slots)) >= (horizons + 2) * STEP
    assert all((slot - LAG) % STEP == 0 for slot in slots)


def test_baseline_future_change_preserves_slots_and_closed_outcomes():
    size = 40
    series, records = synthetic(size)
    _, changed = synthetic(size, changed_after=4)
    spec = replace(make_protocol(series, size, horizons=2), baseline=True)

    def baseline(inputs):
        rows = []
        stream(inputs, spec, 3, rows.append)
        return {
            (row.event_time_us, row.horizon_us): row for row in rows if row.cohort == "baseline"
        }

    before, after = baseline(records), baseline(changed)
    assert before.keys() == after.keys()
    assert any(before[key].return_ratio != after[key].return_ratio for key in before)
    for key, row in before.items():
        if row.end is not None and row.end.available_at_us <= available(4):
            assert after[key] == row


@pytest.mark.parametrize("read_bars", [True, False], ids=["shared_close", "eof"])
def test_baseline_pending_cap_across_cohorts(read_bars):
    series, records = synthetic(2)
    first = available(0)
    controls = tuple(range(first - 127, first + 1))
    spec = replace(
        make_protocol(series, 2, horizons=1),
        range=TimeRange(BASE, first + 3 * STEP + 1),
        max_delay_us=STEP,
        baseline=True,
    )
    assert spec.baseline_times() == (first,)

    def run(times):
        return study_stream(
            itertools.batched(records(), 1) if read_bars else (),
            (),
            replace(spec, controls_us=times),
            on_outcome=lambda _: None,
        )

    result = run(controls[1:])
    assert [s.anchors for s in result] == [0, 127, 1]
    assert result[-1].censored == (0 if read_bars else 1)
    with pytest.raises(ValueError, match="study_pending_limit"):
        run(controls)


def test_baseline_counts_towards_actual_result_cap():
    size = 1500
    series, records = synthetic(size, period=2)
    spec = replace(make_protocol(series, size, horizons=8), baseline=True)
    assert len(spec.baseline_times()) == 128

    def run(events):
        return study_stream(
            itertools.batched(records(), 127),
            iter_swings(itertools.islice(records(), 2 * events + 1), series),
            spec,
            on_outcome=lambda _: None,
        )

    assert sum(s.anchors for s in run(384)) == 4096
    with pytest.raises(ValueError, match="study_result_limit"):
        run(385)


def test_stream_input_limits_and_boundaries(monkeypatch):
    series, records = synthetic(4)
    spec = make_protocol(series, 4)
    monkeypatch.setattr(event_study, "MAX_INPUT", 3)
    study_stream(
        itertools.batched(itertools.islice(records(), 3), 1),
        itertools.islice(iter_swings(records(), series), 3),
        spec,
        on_outcome=pytest.fail,
    )
    with pytest.raises(ValueError, match="study_feature_limit"):
        study_stream((), iter_swings(records(), series), spec, on_outcome=pytest.fail)
    with pytest.raises(ValueError, match="study_observation_limit"):
        study_stream((tuple(records()),), (), spec, on_outcome=pytest.fail)
    with pytest.raises(ValueError, match="study_batch_count_limit"):
        study_stream(((), (), (), ()), (), spec, on_outcome=pytest.fail)
    with pytest.raises(ValueError, match="study_batch_limit_or_type"):
        study_stream(((next(records()),) * 4097,), (), spec, on_outcome=pytest.fail)


def test_large_nonretaining_sink_tracks_live_outcomes_and_pending(monkeypatch):
    size = 20_482
    series, records = synthetic(size)
    live_outcomes = WeakSet()
    # Pending objects are mutable and unhashable. Track them by identity.
    live_pending = WeakValueDictionary()
    pending_type = event_study._Pending
    peak_pending = peak_outcomes = emitted = 0

    def pending(*args):
        nonlocal peak_pending
        state = pending_type(*args)
        live_pending[id(state)] = state
        peak_pending = max(peak_pending, len(live_pending))
        return state

    def accept(row: Outcome):
        nonlocal peak_outcomes, emitted
        live_outcomes.add(row)
        peak_outcomes = max(peak_outcomes, len(live_outcomes))
        emitted += 1

    monkeypatch.setattr(event_study, "_Pending", pending)
    summaries = stream(records, make_protocol(series, size), 127, accept)
    assert emitted == sum(s.anchors for s in summaries) > 2048
    assert peak_outcomes == 1
    # The previous bar loop may still reference its last resolved state.
    assert 5 <= peak_pending <= 6
    assert not live_outcomes and not live_pending
