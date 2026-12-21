"""E3-pre slice A: path outcomes against an oracle computed from raw facts, not bars."""

from decimal import Decimal
import random

import pytest

from liqva.domain.completed_bars import BarRequest, QualityPolicy, QualitySpan, iter_completed_bars
from liqva.domain.path_outcome import outcome_return
from liqva.domain.indicators import MINUTE as M
from liqva.domain.path_outcome import Barriers, path_outcome
from liqva.domain.v2 import TimeRange

B = 1735689600000000
COMPLETE = QualityPolicy(
    "path-v1", (QualitySpan(TimeRange(B, B + 600 * M), "complete", "path-v1"),)
)


def bars(facts, quality=COMPLETE, minutes=600):
    request = BarRequest(TimeRange(B, B + minutes * M), 60, B + minutes * M, B, "none")
    return [b.bar for b in iter_completed_bars(facts, request, quality, input_scope="path")]


def oracle(facts, start_price, start_us, horizon_us, barriers):
    window = [f for f in facts if start_us <= f[0] < start_us + horizon_us]
    prices = [f[2] for f in window]
    mfe = outcome_return(start_price, max([start_price, *prices]))
    mae = outcome_return(start_price, min([start_price, *prices]))
    upper, lower = barriers.levels(start_price)
    touch, at = ("none" if upper or lower else None), None
    for minute in range(start_us, start_us + horizon_us, M):
        bucket = [f[2] for f in window if minute <= f[0] < minute + M]
        up = upper is not None and any(p >= upper for p in bucket)
        down = lower is not None and any(p <= lower for p in bucket)
        if up or down:
            touch, at = ("ambiguous" if up and down else "upper" if up else "lower"), minute + M
            break
    return mfe, mae, touch, at


@pytest.mark.parametrize("seed", range(8))
def test_matches_raw_fact_oracle(seed):
    rng = random.Random(seed)
    facts, t, price = [], B, Decimal("100")
    for i in range(1500):
        t += rng.randrange(1, 40 * 1_000_000)
        price = max(Decimal("1"), price + Decimal(rng.randrange(-50, 51)) / 100)
        facts.append((t, i + 1, price, Decimal("0.5"), rng.random() < 0.5))
    series = bars(facts)
    for _ in range(25):
        start_us = B + rng.randrange(0, 400) * M
        horizon_us = rng.randrange(1, 120) * M
        start = Decimal(rng.randrange(8000, 12000)) / 100
        barriers = Barriers(rng.choice([None, 10, 50, 200]), rng.choice([None, 10, 50, 200]))
        got = path_outcome(
            start, start_us, horizon_us, [b for b in series if b.start_us >= start_us], barriers
        )
        assert got.reason is None
        assert (got.mfe_ratio, got.mae_ratio, got.touch, got.touch_available_at_us) == oracle(
            facts, start, start_us, horizon_us, barriers
        )
        assert got.mfe_ratio >= 0 >= got.mae_ratio


def test_both_barriers_in_one_bar_are_ambiguous_and_future_bars_are_ignored():
    facts = [
        (B + M + 1, 1, Decimal("101.5"), Decimal("1"), False),
        (B + M + 2, 2, Decimal("98.5"), Decimal("1"), True),
        (B + 3 * M + 1, 3, Decimal("150"), Decimal("1"), False),
    ]
    barriers = Barriers(100, 100)
    near = path_outcome(Decimal("100"), B, 3 * M, bars(facts), barriers)
    assert (near.touch, near.touch_available_at_us) == ("ambiguous", B + 2 * M)
    assert (near.mfe_ratio, near.mae_ratio) == (
        Decimal("0.015000000000"),
        Decimal("-0.015000000000"),
    )
    # The 150 print is after the horizon: no effect, even though later bars are supplied.
    assert near == path_outcome(Decimal("100"), B, 3 * M, bars(facts[:2]), barriers)


def test_unavailable_paths_are_explicit_not_partial():
    facts = [(B + 1, 1, Decimal("100"), Decimal("1"), False)]
    holed = QualityPolicy(
        "hole-v1",
        (
            QualitySpan(TimeRange(B, B + 2 * M), "complete", "hole-v1"),
            QualitySpan(TimeRange(B + 2 * M, B + 3 * M), "unknown", "hole-v1"),
            QualitySpan(TimeRange(B + 3 * M, B + 600 * M), "complete", "hole-v1"),
        ),
    )
    assert path_outcome(Decimal("100"), B, 5 * M, bars(facts, holed)).reason == "bar_not_eligible"
    assert (
        path_outcome(Decimal("100"), B, 5 * M, bars(facts)[:3]).reason == "horizon_not_contiguous"
    )
    assert (
        path_outcome(Decimal("100"), B, 5 * M, bars(facts)[1:]).reason == "horizon_not_contiguous"
    )
    quiet = path_outcome(Decimal("100"), B + 10 * M, 5 * M, bars(facts)[10:], Barriers(1, 1))
    assert (quiet.mfe_ratio, quiet.mae_ratio, quiet.touch) == (
        Decimal("0E-12"),
        Decimal("0E-12"),
        "none",
    )


@pytest.mark.parametrize(
    "upper,lower",
    [(0, None), (None, -1), (100_001, None), (None, 10_000), (1.5, None), (True, None)],
)
def test_invalid_barriers_rejected(upper, lower):
    with pytest.raises(ValueError, match="invalid_barrier_bps"):
        Barriers(upper, lower)


def test_invalid_inputs_rejected():
    for price in (Decimal(0), Decimal("-1"), Decimal("NaN")):
        with pytest.raises(ValueError, match="invalid_start_price"):
            path_outcome(price, B, M, [])
    with pytest.raises(ValueError, match="invalid_path_window"):
        path_outcome(Decimal(1), B, 0, [])


# --- Study wiring (E3-pre A2) ---------------------------------------------------------

from dataclasses import replace as _replace  # noqa: E402

from test_event_study import fixture, protocol, run  # noqa: E402

from liqva import study_artifact  # noqa: E402
from liqva.domain.features import iter_swings  # noqa: E402

PRICES = (100, 120, 100, 110, 100, 90, 95, 104, 101, 99, 100, 100)


def pathed_study(barriers=Barriers(500, 800), lag=7):
    series, records = fixture(PRICES, lag=lag)
    spec = _replace(
        protocol(series, controls=(B + M + lag,), horizons=(M, 4 * M), end=B + 12 * M),
        path_barriers=barriers,
    )
    return spec, records, run(records, spec, features=iter_swings(records, series))


def test_study_path_equals_window_path_and_legacy_protocol_is_untouched():
    spec, records, result = pathed_study()
    legacy = _replace(spec, path_barriers=None)
    assert "path_barriers" not in legacy.payload()
    assert legacy.protocol_id != spec.protocol_id
    assert spec.payload()["path_barriers"] == {"upper_bps": "500", "lower_bps": "800"}
    plain = run(records, legacy, features=iter_swings(records, spec.series))
    assert [o.path for o in plain.outcomes] == [None] * len(plain.outcomes)
    assert [_replace(o, path=None) for o in result.outcomes] == list(plain.outcomes)
    touches = set()
    for outcome in result.outcomes:
        if outcome.reason is not None:
            assert outcome.path.reason == "outcome_unavailable" and outcome.path.mfe_ratio is None
            continue
        start, end = outcome.start, outcome.end
        window = [r.value.bar for r in records if start.bar_end_us <= r.value.bar.start_us]
        expected = path_outcome(
            start.price,
            start.bar_end_us,
            end.bar_end_us - start.bar_end_us,
            window,
            spec.path_barriers,
        )
        lag = start.available_at_us - start.bar_end_us
        if expected.touch_available_at_us is not None:
            expected = _replace(
                expected, touch_available_at_us=expected.touch_available_at_us + lag
            )
        assert outcome.path == expected
        assert outcome.path.mfe_ratio >= outcome.return_ratio >= outcome.path.mae_ratio
        touches.add(outcome.path.touch)
    assert {"upper", "lower", "none"} <= touches


def test_artifact_rows_verify_path_shape_and_invariants():
    spec, _, result = pathed_study()
    assert study_artifact._protocol(spec.payload()) == spec
    rows = [o.payload() for o in result.outcomes]
    for row in rows:
        study_artifact._row(row, spec)
    eligible = next(r for r in rows if r["reason"] is None and r["path"]["touch"] == "upper")
    censored = next(r for r in rows if r["reason"] is not None)
    bad = [
        (eligible, {"mfe_ratio": "-0.100000000000"}),
        (eligible, {"mae_ratio": "0.100000000000"}),
        (eligible, {"mfe_ratio": "0.1"}),
        (eligible, {"touch": "none"}),
        (eligible, {"touch": "sideways"}),
        (eligible, {"touch_available_at_us": eligible["start"]["available_at_us"]}),
        (eligible, {"reason": "outcome_unavailable"}),
        (censored, {"reason": None}),
        # LQA-R2-06: off-grid time, and a touch the excursions do not support.
        (
            eligible,
            {"touch_available_at_us": str(int(eligible["path"]["touch_available_at_us"]) - 1)},
        ),
        (eligible, {"mfe_ratio": "0.000000000000"}),
        (eligible, {"touch": "ambiguous"}),
        (eligible, {"touch": "lower"}),
    ]
    lower = next(r for r in rows if r["reason"] is None and r["path"]["touch"] == "lower")
    quiet = next(r for r in rows if r["reason"] is None and r["path"]["touch"] == "none")
    bad += [
        (lower, {"mae_ratio": "0.000000000000"}),
        (quiet, {"mfe_ratio": "0.050000000001"}),
        (quiet, {"mae_ratio": "-0.080000000001"}),
    ]
    for row, change in bad:
        with pytest.raises(ValueError, match="study_artifact_path"):
            study_artifact._row({**row, "path": {**row["path"], **change}}, spec)
    with pytest.raises(ValueError, match="study_artifact_row_shape"):
        study_artifact._row({k: v for k, v in eligible.items() if k != "path"}, spec)
    upper_only = _replace(spec, path_barriers=Barriers(500, None))
    with pytest.raises(ValueError, match="study_artifact_path"):
        study_artifact._row(lower, upper_only)
    legacy = _replace(spec, path_barriers=None)
    with pytest.raises(ValueError, match="study_artifact_row_shape"):
        study_artifact._row(eligible, legacy)
    no_barrier = _replace(spec, path_barriers=Barriers())
    assert no_barrier.payload()["path_barriers"] == {"upper_bps": None, "lower_bps": None}
    assert study_artifact._protocol(no_barrier.payload()) == no_barrier
