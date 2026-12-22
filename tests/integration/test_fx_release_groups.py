"""R2-01: entries and exits when several FX bars become available at one moment.

Expected bars come from plain scans of the schedule, never from `scheduled_bar`.
"""

from collections import Counter
from dataclasses import dataclass, replace
from decimal import Decimal
import random

import pytest

from liqva import fx_m1, fx_study, study_artifact
from liqva.domain import Coverage, event_study
from liqva.domain.event_source import detector_for
from liqva.domain.event_study import study_stream
from liqva.domain.features import BarRecord
from liqva.domain.indicators import Bar
from liqva.domain.v2 import TimeRange
from liqva.study_job_contract import FvgStudyRequest, StreamedStudyRequest
from tests.integration.test_fx_study import payload
from tests.unit.test_fx_m1 import MIN, at

FVG = {"rule": "strict-three-candle-fvg-v1", "direction": "bullish"}
SWING = {"left": "1", "right": "1", "side": "low"}


@dataclass(frozen=True)
class Spec:
    close: str
    release: int  # Minute at which the bar is recorded as available.
    low: str | None = None
    high: str | None = None
    usable: bool = True


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    tmp_path = tmp_path_factory.mktemp("release-groups")
    body = payload(tmp_path, tmp_path / "fx", count=16)
    request = StreamedStudyRequest.model_validate(body)
    return body, fx_study.prepare(tmp_path / "fx", request, lambda: None)


def scenario(base, specs, rule, **changes):
    """Bars of one minute from the week open; bar i closes at minute i + 1."""
    body, prepared = base
    body = {key: value for key, value in body.items() if key not in {*SWING, "baseline"}}
    body.update(rule, end_us=str(at(len(specs))), **changes)
    model = FvgStudyRequest if "rule" in rule else StreamedStudyRequest
    request = model.model_validate(body)
    source = []
    for i, spec in enumerate(specs):
        close = Decimal(spec.close)
        prices = (
            (close, Decimal(spec.high or close), Decimal(spec.low or close), close)
            if spec.usable
            else ()
        )
        coverage = Coverage.COMPLETE if spec.usable else Coverage.UNKNOWN
        bar = Bar(at(i), at(i + 1), coverage, "" if spec.usable else "fx_gap", *prices)
        source.append(fx_m1.FxBar(bar, 1, 0, 1, 1, 0, at(spec.release)))
    bounds = TimeRange(at(0), at(len(specs)))
    bars, delays = fx_study._release_bars(source, bounds)
    ref = prepared.protocol.series.bars.dataset
    return request.protocol(ref, fx_study._quality(bars), delays), bars


def inputs(protocol, bars):
    series = protocol.series
    records = tuple(BarRecord(series.bars, bar) for bar in bars)
    return (records,), detector_for(series).results(iter(records), series, check=lambda: None)


def run(protocol, bars):
    rows = []
    study_stream(*inputs(protocol, bars), protocol, on_outcome=lambda o: rows.append(o.payload()))
    for row in rows:
        study_artifact._row(row, protocol)
    return rows


def flat(count, release=lambda i: i + 1, **special):
    """Flat 1.0000 bars; `b3=Spec(...)` replaces bar 3."""
    specs = [Spec("1.0000", release(i)) for i in range(count)]
    for name, spec in special.items():
        specs[int(name[1:])] = spec
    return specs


def control(protocol, bars):
    (row,) = [row for row in run(protocol, bars) if row["cohort"] == "control"]
    return row


# Three rising bars released together at minute 6; the third confirms the event.
RISING = {
    "fvg": (
        FVG,
        [Spec("1.0000", 6), Spec("1.0010", 6), Spec("1.0020", 6, low="1.0015")],
    ),
    "swing": (
        SWING,
        [
            Spec("1.0000", 6, low="0.9995"),
            Spec("1.0010", 6, low="0.9990"),
            Spec("1.0020", 6, low="0.9995"),
        ],
    ),
}


def rising(base, name, **changes):
    rule, group = RISING[name]
    # Flat at 1.0020 after the event: any return comes from before its confirmation.
    tail = [Spec("1.0020", i + 1) for i in range(6, 12)]
    lead = [Spec("1.0000", 1), Spec("1.0000", 2), Spec("1.0000", 3)]
    return scenario(base, [*lead, *group, *tail], rule, horizons_us=[str(MIN)], **changes)


@pytest.mark.parametrize("name", RISING)
def test_entry_is_not_priced_before_the_event_that_confirmed_it(base, name):
    protocol, bars = rising(base, name)
    row = next(r for r in run(protocol, bars) if r["input_refs"][-1]["end_us"] == str(at(6)))
    assert row["cohort"] == "event" and row["available_at_us"] == str(at(6))
    assert int(row["start"]["bar_end_us"]) >= int(row["input_refs"][-1]["end_us"])
    assert row["start"]["price"] == "1.0020"
    assert row["return_ratio"] == "0.000000000000"
    assert row["path"]["touch"] == "none"


def first_released_bar(target, protocol):
    """The candidate's rule before R2-01."""
    ends, releases = protocol.release_grid
    for end, release in zip(ends, releases):
        if release >= target:
            return (end, release) if release < protocol.range.end_us else None
    return None


@pytest.mark.parametrize("name", RISING)
def test_artifact_with_the_old_entry_is_rejected(base, tmp_path, monkeypatch, name):
    # Without barriers the entry and exit are the only values that can be wrong.
    protocol, bars = rising(base, name, path=None)
    with monkeypatch.context() as patch:
        for module in (event_study, study_artifact):
            patch.setattr(module, "scheduled_bar", first_released_bar)
        study_artifact.write_artifact(tmp_path / "old", *inputs(protocol, bars), protocol)
    text = (tmp_path / "old" / study_artifact.OUTCOMES).read_text()
    assert '"return_ratio":"0.002000000000"' in text  # The invented +20 bps.
    with pytest.raises(ValueError, match="study_artifact_start"):
        study_artifact.verify_artifact(tmp_path / "old")
    study_artifact.write_artifact(tmp_path / "new", *inputs(protocol, bars), protocol)
    study_artifact.verify_artifact(tmp_path / "new")


def test_exit_uses_the_last_bar_of_its_release_group(base):
    specs = flat(
        10, b5=Spec("1.0001", 8), b6=Spec("1.0002", 8), b7=Spec("1.0003", 8, high="1.0004")
    )
    protocol, bars = scenario(
        base, specs, SWING, controls_us=[str(at(4))], horizons_us=[str(4 * MIN)]
    )
    row = control(protocol, bars)
    assert (row["start"]["bar_end_us"], row["end"]["bar_end_us"]) == (str(at(4)), str(at(8)))
    assert row["end"]["price"] == "1.0003" and row["return_ratio"] == "0.000300000000"
    # The path includes the end bar and every earlier bar of its group.
    assert row["path"]["mfe_ratio"] == "0.000400000000"
    with pytest.raises(ValueError, match="study_artifact_eligible"):
        early = {**row["end"], "bar_start_us": str(at(5)), "bar_end_us": str(at(6))}
        study_artifact._row({**row, "end": early}, protocol)


@pytest.mark.parametrize("last,reason", [(9, None), (10, "missing"), (11, "missing")])
def test_release_group_at_the_exclusive_range_end(base, last, reason):
    # Bars 7 and 8 share a release just before, at or after the end of the range.
    specs = flat(10, b7=Spec("1.0001", last), b8=Spec("1.0002", last), b9=Spec("1.0002", last + 1))
    entry = control(
        *scenario(base, specs, SWING, controls_us=[str(at(8))], horizons_us=[str(5 * MIN)])
    )
    exit_ = control(
        *scenario(base, specs, SWING, controls_us=[str(at(4))], horizons_us=[str(5 * MIN)])
    )
    if reason is None:
        # The entry waits one minute over max_delay_us=0, so only the exit is evaluated.
        assert entry["reason"] == "excess_start_delay" and entry["start"] is None
        assert exit_["reason"] is None and exit_["end"]["bar_end_us"] == str(at(9))
    else:
        assert entry["reason"] == "missing_prefix" and entry["start"] is None
        assert exit_["reason"] == "missing_end" and exit_["end"] is None


@pytest.mark.parametrize("bad,reason", [(3, None), (4, None), (5, "excluded")])
def test_only_the_last_bar_decides_whether_an_entry_group_is_usable(base, bad, reason):
    specs = flat(10, b3=Spec("1.0001", 6), b4=Spec("1.0002", 6), b5=Spec("1.0003", 6))
    specs[bad] = replace(specs[bad], usable=False)
    row = control(
        *scenario(base, specs, SWING, controls_us=[str(at(6))], horizons_us=[str(2 * MIN)])
    )
    assert row["reason"] == reason
    assert (row["start"] and row["start"]["bar_end_us"]) == (None if reason else str(at(6)))


@pytest.mark.parametrize("bad", [5, 6, 7])
def test_any_unusable_bar_of_an_exit_group_excludes_the_outcome(base, bad):
    specs = flat(10, b5=Spec("1.0001", 8), b6=Spec("1.0002", 8), b7=Spec("1.0003", 8))
    specs[bad] = replace(specs[bad], usable=False)
    row = control(
        *scenario(base, specs, SWING, controls_us=[str(at(4))], horizons_us=[str(4 * MIN)])
    )
    assert row["start"]["bar_end_us"] == str(at(4))
    assert row["reason"] == "excluded" and row["end"] is None and row["return_ratio"] is None


def test_barrier_touches_before_the_entry_close_are_not_counted(base):
    # Every bar of the entry group reaches both 5 bps barriers, the entry bar included.
    wide = {"low": "0.9000", "high": "1.1000"}
    group = {f"b{i}": Spec("1.0000", 6, **wide) for i in (3, 4, 5)}
    quiet = flat(10, **group)
    request = {"controls_us": [str(at(6))], "horizons_us": [str(2 * MIN)]}
    protocol, bars = scenario(base, quiet, SWING, **request)
    row = control(protocol, bars)
    assert row["path"] == {
        "mfe_ratio": "0.000000000000",
        "mae_ratio": "0.000000000000",
        "touch": "none",
        "touch_available_at_us": None,
        "reason": None,
    }
    touched = {**row["path"], "mfe_ratio": "0.100000000000", "touch": "upper"}
    for minute, valid in ((6, False), (7, True), (8, True), (9, False)):
        forged = {**row, "path": {**touched, "touch_available_at_us": str(at(minute))}}
        if valid:
            study_artifact._row(forged, protocol)
        else:
            with pytest.raises(ValueError, match="study_artifact_path"):
                study_artifact._row(forged, protocol)
    later = flat(10, **group, b6=Spec("1.0000", 7, high="1.0005"))
    row = control(*scenario(base, later, SWING, **request))
    assert row["path"]["touch"] == "upper" and row["path"]["touch_available_at_us"] == str(at(7))


def expected_outcome(bars, target, horizon, end_us, delay):
    """Full scans over every bar: (start index, end index, reason)."""

    def released(goal):
        moments = [b.algorithm_available_at_us for b in bars if b.algorithm_available_at_us >= goal]
        if not moments or min(moments) >= end_us:
            return None, None
        moment = min(moments)
        same = [i for i, b in enumerate(bars) if b.algorithm_available_at_us == moment]
        return max(same, key=lambda i: bars[i].bar.end_us), moment

    def usable(i):
        return bars[i].bar.close is not None

    start, moment = released(target)
    if start is None:
        return None, None, "missing_prefix"
    if moment - target > delay:
        return None, None, "excess_start_delay"
    if not usable(start):
        return None, None, "excluded"
    goal = moment + horizon
    end, moment = released(goal)
    if end is not None and moment - goal > delay:
        return start, None, "excess_end_delay"
    seen = [i for i, b in enumerate(bars) if i > start and b.algorithm_available_at_us < end_us]
    if any(not usable(i) for i in seen if end is None or i <= end):
        return start, None, "excluded"
    if end is None:
        return start, None, "horizon_outside_range" if goal >= end_us else "missing_end"
    return start, end, None


def random_specs(rng):
    count = rng.randint(14, 32)
    specs, price = [], 10_000
    for i in range(count):
        price += rng.randint(-6, 6)
        low, high = price - rng.randint(0, 4), price + rng.randint(0, 4)
        close, low, high = (str(Decimal(v).scaleb(-4)) for v in (price, low, high))
        hold = rng.randint(1, 6) if rng.random() < 0.3 else 0
        specs.append(Spec(close, i + 1 + hold, low, high, rng.random() > 0.05))
    return specs


def test_generated_release_groups_match_a_full_scan(base):
    seen = Counter()
    for seed in range(400):
        rng = random.Random(seed)
        specs = random_specs(rng)
        horizons = sorted(rng.sample(range(1, 7), 2))
        protocol, bars = scenario(
            base,
            specs,
            rng.choice((FVG, SWING)),
            controls_us=[str(at(i)) for i in sorted(rng.sample(range(1, len(specs)), 4))],
            horizons_us=[str(h * MIN) for h in horizons],
            baseline=True,
            max_delay_us=str(rng.choice((0, MIN))),
        )
        shared = Counter(b.algorithm_available_at_us for b in bars)
        for row in run(protocol, bars):
            target, horizon = int(row["available_at_us"]), int(row["horizon_us"])
            start, end, reason = expected_outcome(
                bars, target, horizon, protocol.range.end_us, protocol.max_delay_us
            )
            context = (seed, row)
            assert row["reason"] == reason, context
            for point, index in ((row["start"], start), (row["end"], end)):
                assert (point is None) == (index is None), context
                if point is not None:
                    assert point["bar_end_us"] == str(bars[index].bar.end_us), context
                    assert point["price"] == format(bars[index].bar.close, "f"), context
            seen[row["cohort"], reason] += 1
            if row["start"] is None:
                continue
            opened = row["start"]
            if row["cohort"] == "event":
                assert int(opened["bar_end_us"]) >= int(row["input_refs"][-1]["end_us"]), context
            seen["entry group", row["cohort"]] += shared[int(opened["available_at_us"])] > 1
            if row["end"] is None:
                continue
            assert int(row["end"]["bar_start_us"]) >= int(opened["bar_end_us"]), context
            assert int(row["end"]["available_at_us"]) > int(opened["available_at_us"]), context
            seen["exit group"] += shared[int(row["end"]["available_at_us"])] > 1
            price = bars[start].bar.close
            path = bars[start + 1 : end + 1]
            high = max([price, *(b.bar.high for b in path)])
            low = min([price, *(b.bar.low for b in path)])
            quantum = Decimal("0.000000000001")
            assert Decimal(row["path"]["mfe_ratio"]) == (high / price - 1).quantize(quantum)
            assert Decimal(row["path"]["mae_ratio"]) == (low / price - 1).quantize(quantum)
            hits = [
                b.algorithm_available_at_us
                for b in path
                if b.bar.high >= price * Decimal("1.0005") or b.bar.low <= price * Decimal("0.9995")
            ]
            assert row["path"]["touch_available_at_us"] == (str(hits[0]) if hits else None), context
            seen["touch"] += bool(hits)
    # The generator must actually reach the cases this test is about.
    assert all(seen["entry group", c] >= 20 for c in ("event", "control", "baseline")), seen
    assert seen["exit group"] >= 100 and seen["touch"] >= 100, seen
    reasons = {key[1] for key in seen if key[0] == "event"}
    assert {None, "excluded", "excess_end_delay", "horizon_outside_range"} <= reasons, seen
