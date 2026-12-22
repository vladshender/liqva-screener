"""E3 on both actual FX release grids from a synthetic pinned MT5 import."""

from dataclasses import replace
from datetime import datetime, timezone

import pytest

from liqva import fx_m1, fx_study
from liqva.domain.features import BarRecord
from liqva.domain.hypothesis import evaluate
from liqva.domain.hypothesis_types import HypothesisSpec
from liqva.domain.v2 import TimeRange
from liqva.fx_calendar import zone_info
from liqva.study_job_contract import FvgStudyRequest
from tests.unit.test_fx_m1 import EURUSD, MIN, us, write


def prepared_inputs(tmp_path, base, end, *, delay):
    bounds = TimeRange(base, end)
    lines = [fx_m1.HEADER]
    for session in fx_m1.sessions(EURUSD, bounds):
        for minute in range(session.start_us, session.end_us, MIN):
            i = (minute - base) // MIN
            if delay and i == 176:
                continue
            # Three separated synthetic hourly ranges, then repeated touches.
            price = ("1.00000", "1.00200", "1.00100")[min(2, i // 60)]
            wall = datetime.fromtimestamp(minute // 1_000_000, timezone.utc).astimezone(
                zone_info(EURUSD.zone)
            )
            lines.append(f"{wall:%Y.%m.%d\t%H:%M}:00\t" + "\t".join([price] * 4 + ["1", "0", "0"]))
    root = tmp_path / "store"
    revision = fx_m1.ingest(
        root, write(tmp_path, "synthetic.csv", ("\r\n".join(lines) + "\r\n").encode()), EURUSD
    )
    pairs = []
    for tf in (300, 3600):
        req = FvgStudyRequest.model_validate(
            {
                "series_family": fx_m1.FAMILY,
                "series_id": EURUSD.series_id,
                "revision_id": revision["revision_id"],
                "manifest_sha256": revision["manifest_sha256"],
                "start_us": str(base),
                "end_us": str(end),
                "timeframe_s": str(tf),
                "horizons_us": [str(tf * 1_000_000)],
                "max_delay_us": "0",
                "controls_us": [],
                "overlap": "allow",
                "rule": "strict-three-candle-fvg-v1",
                "direction": "bullish",
            }
        )
        prepared = fx_study.prepare(root, req, lambda: None)
        series = prepared.protocol.series.bars
        pairs.append((series, [BarRecord(series, bar) for bar in prepared.bars]))
    return pairs


@pytest.mark.parametrize("base", [us(2025, 3, 10, 4), us(2025, 11, 3, 4)])
def test_hour_zone_inside_five_minute_bar_on_pinned_fx(tmp_path, base):
    end = base + 240 * MIN
    (obs, bars), (hour, zones) = prepared_inputs(tmp_path, base, end, delay=True)
    assert zones[2].available_at_us == base + 187 * MIN
    spec = HypothesisSpec(zone_tf_s=3600)

    def at(cut):
        return evaluate(spec, obs, bars, zone_series=hour, zone_bars=zones, as_of_us=cut)

    assert not at(base + 186 * MIN).events
    final = at(end)
    formed, returned = final.events[:2]
    assert (formed.state, formed.decision_us) == ("await_return", base + 187 * MIN)
    assert (returned.state, returned.event_time_us, returned.decision_us) == (
        "await_rejection",
        base + 190 * MIN,
        base + 195 * MIN,
    )
    for cut in sorted({r.available_at_us for r in bars + zones}):
        assert at(cut).events == tuple(e for e in final.events if e.decision_us <= cut)
    with pytest.raises(ValueError, match="source_mismatch"):
        at_foreign = replace(hour, dataset=replace(hour.dataset, series_id="other"))
        evaluate(spec, obs, bars, zone_series=at_foreign, zone_bars=zones, as_of_us=end)


@pytest.mark.parametrize(
    "close,switch",
    [
        (us(2025, 3, 7, 22), us(2025, 3, 9, 7)),
        (us(2025, 10, 31, 21), us(2025, 11, 2, 6)),
    ],
)
def test_weekend_across_dst_terminates_existing_zone(tmp_path, close, switch):
    base, end = close - 180 * MIN, switch + 60 * MIN
    (obs, bars), (hour, zones) = prepared_inputs(tmp_path, base, end, delay=False)
    assert any(
        r.event_time_us == switch and r.unavailable_reason == "declared_closed" for r in bars
    )
    result = evaluate(
        HypothesisSpec(zone_tf_s=3600), obs, bars, zone_series=hour, zone_bars=zones, as_of_us=end
    )
    assert [(e.state, e.decision_us) for e in result.events] == [
        ("await_return", close),
        ("market_closed", close + 5 * MIN),
    ]
    assert result.events[-1].reason == "declared_closed"
