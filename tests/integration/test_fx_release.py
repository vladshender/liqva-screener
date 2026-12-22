"""Causal FX release schedules, history verification and the shared grid vector."""

from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
import json
from pathlib import Path

import pytest

from liqva import fx_m1, fx_study, study_artifact
from liqva.domain.event_source import detector_for
from liqva.domain.event_study import study_stream
from liqva.domain.features import BarRecord
from liqva.domain.v2 import NATIVE_TIMEFRAMES, TimeRange
from liqva.study_job_contract import FvgStudyRequest, StreamedStudyRequest
from tests.integration.test_fx_study import payload
from tests.unit.test_fx_m1 import EURUSD, MIN, WEEK, at, csv, us, write


def test_rollover_release_matches_independent_oracle(tmp_path):
    root = tmp_path / "fx"
    body = payload(tmp_path, root, count=3 * 1440, skip=range(1430, 1470))
    request = StreamedStudyRequest.model_validate(body)
    prepared = fx_study.prepare(root, request, lambda: None)
    # A missing minute at 16:50 NY can first be classified as quiet after
    # the 17:30 minute ends. Later bars cannot overtake that release.
    expected = [at(1471) if 1431 <= end <= 1471 else at(end) for end in range(1, 4321)]
    actual = [bar.algorithm_available_at_us for bar in prepared.bars]
    assert actual == expected
    assert actual[1430] - prepared.bars[1430].bar.end_us == 40 * MIN
    assert actual[-1] == prepared.protocol.range.end_us


@pytest.mark.parametrize("detector", ["swing", "fvg"])
def test_release_preserves_the_common_prefix(tmp_path, detector):
    before, after = [], []
    cut = at(1430 + 8)
    for i, length in enumerate((80, 90)):
        root = tmp_path / str(i) / "fx"
        body = payload(tmp_path / str(i), root, count=1560, skip=range(1430, 1430 + length))
        if detector == "fvg":
            for key in ("left", "right", "side"):
                del body[key]
            body.update(rule="strict-three-candle-fvg-v1", direction="bearish")
            request = FvgStudyRequest.model_validate(body)
        else:
            request = StreamedStudyRequest.model_validate(body)
        prepared = fx_study.prepare(root, request, lambda: None)
        series = prepared.protocol.series
        records = (BarRecord(series.bars, bar) for bar in prepared.bars)
        before.append([bar for bar in prepared.bars if bar.algorithm_available_at_us <= cut])
        after.append(
            [
                (
                    result.event_time_us,
                    result.available_at_us,
                    result.value,
                    result.unavailable_reason,
                )
                for result in detector_for(series).results(records, series, check=lambda: None)
                if result.available_at_us is not None and result.available_at_us <= cut
            ]
        )
    assert before[0] and before[0] == before[1]
    assert any(item[2] not in (False, None) for item in after[0])
    assert after[0] == after[1]


def test_pending_quality_and_exclusive_last_close(tmp_path):
    root = tmp_path / "fx"
    body = payload(tmp_path, root, count=140, skip={119})
    body.update(end_us=str(at(120)), controls_us=[str(at(119))])
    request = StreamedStudyRequest.model_validate(body)
    prepared = fx_study.prepare(root, request, lambda: None)
    tail = prepared.bars[-1]
    assert tail.algorithm_available_at_us == at(130)
    assert tail.bar.reasons == "fx_coverage_pending" and tail.bar.close is None
    rows, _ = _outcomes(prepared.protocol, prepared.bars)
    assert {row["reason"] for row in rows if row["cohort"] == "control"} == {
        "horizon_outside_range"
    }
    assert all(int(row["available_at_us"]) < at(120) for row in rows)


def test_study_does_not_release_gap_classification_at_a_source_boundary(tmp_path):
    root = tmp_path / "fx"
    body = payload(tmp_path, root, count=120, skip={118}, ticks=1)
    later = fx_m1.ingest(
        root,
        write(tmp_path, "later.csv", csv(WEEK + timedelta(minutes=120), 20, ticks=100)),
        EURUSD,
    )
    bounds = TimeRange(at(60), at(120))
    releases, completed = [], []
    with fx_m1.reader(root) as reader:
        for version in (body, later):
            revision = reader.revision(EURUSD.series_id, version["revision_id"])
            raw = reader.completed(revision, bounds, 3600, study=True)
            releases.append(raw[0].available_at_us)
            (bar,), _ = fx_study._release_bars(raw, bounds)
            completed.append(bar)
    # The last missing minute ends at 119. Its ten-minute lookahead ends at 129,
    # even though the initial export contains just one of those minutes.
    assert releases == [at(129), at(129)]
    assert completed[0] == completed[1]
    assert completed[0].bar.reasons == "fx_coverage_pending"


def test_study_waits_for_a_terminal_rollover_gap_without_a_confirming_minute():
    bounds = TimeRange(at(1430), at(1434))
    quote = fx_m1.M1Bar(at(1430), 100_000, 100_000, 100_000, 100_000, 1, 0)
    _, _, final = fx_m1.minute_statuses(
        EURUSD, bounds, (bounds,), lambda _: iter((quote,)), stable_release=True
    )
    assert [final[at(i)] for i in (1431, 1432, 1433)] == [at(1471)] * 3


def _outcomes(protocol, bars):
    series = protocol.series
    records = tuple(BarRecord(series.bars, bar) for bar in bars)
    features = detector_for(series).results(records, series, check=lambda: None)
    rows = []
    summaries = study_stream(
        (records,), features, protocol, on_outcome=lambda o: rows.append(o.payload())
    )
    return rows, summaries


@pytest.mark.parametrize("fvg", [False, True])
def test_fixed_41_minute_schedule_is_differentially_identical(tmp_path, fvg):
    root = tmp_path / "fx"
    body = payload(tmp_path, root, skip={12, 29})
    body.update(max_delay_us=str(MIN), controls_us=[str(at(60)), str(at(119))])
    if fvg:
        for key in ("left", "right", "side"):
            del body[key]
        body.update(rule="strict-three-candle-fvg-v1", direction="bearish")
        request = FvgStudyRequest.model_validate(body)
    else:
        request = StreamedStudyRequest.model_validate(body)
    with fx_m1.reader(root) as reader:
        stored = reader.revision(EURUSD.series_id, body["revision_id"])
        source = reader.completed(stored, request.bounds, 60, study=True)
    prepared = fx_study.prepare(root, request, lambda: None)
    ref = prepared.protocol.series.bars.dataset
    legacy = tuple(
        replace(bar, algorithm_available_at_us=bar.bar.end_us + 41 * MIN) for bar in prepared.bars
    )
    supplied = [replace(bar, available_at_us=bar.bar.end_us + 41 * MIN) for bar in source]
    variable, delays = fx_study._release_bars(supplied, request.bounds)
    old = request.protocol(ref, fx_study._quality(legacy))
    new = request.protocol(ref, fx_study._quality(variable), delays)
    assert old.protocol_id != new.protocol_id
    old_rows, old_summary = _outcomes(old, legacy)
    new_rows, new_summary = _outcomes(new, variable)
    assert old_rows == new_rows and old_summary == new_summary
    assert {row["cohort"] for row in new_rows if row["return_ratio"] is not None} == {
        "event",
        "control",
        "baseline",
    }


def test_tied_releases_have_ordered_prices_and_artifact_checks(tmp_path):
    root = tmp_path / "fx"
    body = payload(tmp_path, root, count=16)
    body["controls_us"] = [str(at(4))]
    request = StreamedStudyRequest.model_validate(body)
    prepared = fx_study.prepare(root, request, lambda: None)
    bars = list(prepared.bars)
    for index in (1, 2):
        bars[index] = replace(bars[index], algorithm_available_at_us=at(4))
    # Bars 1-3 are released together. Bar 3 is the entry, so the older closes and
    # the barrier reached by bar 2 belong to the time before it (R2-01).
    flat = Decimal("1.0")
    bars[1] = replace(bars[1], bar=replace(bars[1].bar, open=flat, high=flat, low=flat, close=flat))
    bars[2] = replace(bars[2], bar=replace(bars[2].bar, high=Decimal("1.5")))
    protocol = replace(prepared.protocol, fx_release_delays=((1, 2 * MIN), (2, MIN)))
    with pytest.raises(ValueError, match="study_release_policy"):
        replace(prepared.protocol, fx_release_delays=[(1, 2 * MIN), (2, MIN)])
    rows, _ = _outcomes(protocol, tuple(bars))
    row = next(r for r in rows if r["cohort"] == "control" and r["horizon_us"] == str(MIN))
    assert row["start"]["bar_end_us"] == str(at(4))
    assert row["end"]["bar_end_us"] == str(at(5))
    assert row["path"]["touch"] == "none" and row["path"]["touch_available_at_us"] is None
    study_artifact._row(row, protocol)
    for endpoint in (
        {"available_at_us": str(at(1))},
        {"bar_end_us": str(at(3))},
        {"bar_start_us": str(at(1)), "bar_end_us": str(at(2))},
        {"bar_start_us": str(at(2)), "bar_end_us": str(at(3))},
    ):
        with pytest.raises(ValueError):
            study_artifact._row({**row, "start": {**row["start"], **endpoint}}, protocol)
    for delays in ([["1", "120000000"]], [["1", "0"]], [["1", "-1"]]):
        with pytest.raises(ValueError, match="study_artifact_protocol"):
            study_artifact._protocol({**protocol.payload(), "fx_release_delays": delays})
    with pytest.raises(ValueError, match="study_artifact_protocol"):
        study_artifact._protocol({**protocol.payload(), "fx_release_policy": "foreign-v1"})


def grid_vectors():
    vectors = []
    for transition, switch, day_open, day_close in (
        ("spring", us(2025, 3, 9, 7), us(2025, 3, 8, 22), us(2025, 3, 9, 21)),
        ("fall", us(2025, 11, 2, 6), us(2025, 11, 1, 21), us(2025, 11, 2, 22)),
    ):
        for timeframe in NATIVE_TIMEFRAMES:
            step = timeframe * 1_000_000
            bounds = (
                TimeRange(switch - step, switch + 2 * step)
                if timeframe < 14_400
                else TimeRange(day_open, day_close)
            )
            buckets = fx_m1.buckets(bounds, timeframe)
            recorded = [r.end_us + (90_000_000 if i == 0 else 0) for i, r in enumerate(buckets)]
            ends = [r.end_us for r in buckets]
            releases = [max(recorded[: i + 1]) for i in range(len(buckets))]
            vectors.append(
                {
                    "transition": transition,
                    "timeframe": str(timeframe),
                    "start": str(bounds.start_us),
                    "end": str(bounds.end_us),
                    "edges": list(map(str, [bounds.start_us, *ends])),
                    "release_delays": [
                        [str(i), str(release - end)]
                        for i, (end, release) in enumerate(zip(ends, releases))
                        if release > end
                    ],
                    "releases": list(map(str, releases)),
                }
            )
    return vectors


GRID_VECTOR = Path("frontend/src/api/fixtures/fx-study/release-grid.json")


def test_shared_grid_vector_matches_backend():
    assert json.loads(GRID_VECTOR.read_text(encoding="utf-8")) == grid_vectors()
