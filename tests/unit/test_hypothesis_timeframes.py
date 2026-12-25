"""Setup and entry timeframes: which pairs exist, how long they wait and when they may enter."""

import pytest

from liqva import fx_m1
from liqva.domain.completed_bars import OrderedQuality, QualityPolicy, QualitySpan
from liqva.domain.features import FX_STUDY_LAG_US, FX_STUDY_QUALITY, BarSeriesRef, SwingSpec
from liqva.domain.hypothesis import evaluate
from liqva.domain.hypothesis_comparison import DAY, HOUR, random_candles
from liqva.domain.hypothesis_types import HypothesisSpec
from liqva.domain.setups import SETUPS
from liqva.domain.setups.base import PAIRS
from liqva.domain.setups.swing_sweep import SweepSpec
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_run import HypothesisRequest
from liqva.study_worker import encoded
from tests.unit.test_fx_m1 import MIN, us
from tests.unit.test_hypothesis import FORM, IDLE, REJECTION, RETURN, SOURCE, TARGET, sample
from tests.unit.test_hypothesis_pooled import below

FVG, SWEEP, *_ = SETUPS
REF = {
    "series_family": "fx-m1-bid-v1",
    "series_id": "s2_" + "0" * 64,
    "revision_id": "10000000-0000-4000-8000-000000000000",
    "manifest_sha256": "0" * 64,
    "start_us": "1741564800000000",
    "end_us": "1741579200000000",
    "direction": "long",
}
MINUTES = {60: 1, 300: 5, 900: 15, 3600: 60, 14400: 240, 28800: 480}
# How many minutes every step waits, by the setup timeframe.
RETURN_WAIT = {60: 48, 300: 240, 900: 720, 3600: 1440, 14400: 5760, 28800: 11520}
SWEEP_WAIT = {60: 288, 300: 1440, 900: 1440, 3600: 1440, 14400: 5760, 28800: 11520}
RECLAIM_WAIT = {60: 3, 300: 15, 900: 45, 3600: 60, 14400: 240, 28800: 480}


def asked(zone, entry=None, setup=None, **changes):
    times = {"zone_tf_s": zone, **({} if entry is None else {"observation_tf_s": entry})}
    return HypothesisRequest.model_validate({**REF, **times, "setup": setup, **changes})


def test_the_pairs_are_an_entry_not_longer_than_the_setup():
    entries = {60: 1, 300: 2, 900: 3, 3600: 4, 14400: 4, 28800: 4}
    assert len(PAIRS) == sum(entries.values())
    for zone in MINUTES:
        assert [e for z, e in PAIRS if z == zone] == [60, 300, 900, 3600][: entries[zone]]


@pytest.mark.parametrize("zone,entry", PAIRS)
def test_usual_waits_are_one_time_for_every_entry_timeframe(zone, entry):
    minutes = MINUTES[entry]
    fvg, sweep = asked(zone, entry).spec(), asked(zone, entry, SWEEP).spec()
    assert (fvg.zone_tf_s, fvg.observation_tf_s) == (zone, entry)
    assert fvg.return_bars * minutes == RETURN_WAIT[zone]
    assert sweep.sweep_bars * minutes == SWEEP_WAIT[zone]
    assert sweep.reclaim_bars * minutes == RECLAIM_WAIT[zone]
    assert (fvg.rejection_bars, fvg.target_bars, sweep.target_bars) == (12, 96, 96)
    for spec in (fvg, sweep):
        assert (spec.swing_left, spec.swing_right, spec.target_max_age_us) == (2, 2, DAY)
    for key, spec in ((FVG, fvg), (SWEEP, sweep)):
        for item in SETUPS[key].all_parameters:
            assert SETUPS[key].usual(item.name, zone, entry) == getattr(spec, item.name)
            if item.name.endswith("_bars"):
                assert item.maximum == 20_000
    chosen = asked(zone, entry, SWEEP, parameters={"sweep_bars": 20_000, "reclaim_bars": 7}).spec()
    assert (chosen.sweep_bars, chosen.reclaim_bars) == (20_000, 7)


@pytest.mark.parametrize(
    "zone,spec_id",
    [
        (300, "hypothesis-spec_b8dce672e8105975a01d83ebfb412035af5433a2e7f4a90a833924fe75f308d0"),
        (3600, "hypothesis-spec_1ace2c34e8d4efd3737b2138dd8ffefdec291979ffb30937d092169b8c436a18"),
    ],
)
def test_a_saved_request_of_the_second_setup_keeps_its_bytes(zone, spec_id):
    """Recorded from main at 6aad738, where the wait for the sweep was a plain number."""
    old = (
        b'{"direction":"long","end_us":"1741579200000000","manifest_sha256":"' + b"0" * 64 + b'",'
        b'"observation_tf_s":300,"parameters":{"reclaim_bars":null,"sweep_bars":288,'
        b'"swing_left":2,"swing_right":2,"target_bars":96},'
        b'"revision_id":"10000000-0000-4000-8000-000000000000","series_family":"fx-m1-bid-v1",'
        b'"series_id":"s2_' + b"0" * 64 + b'","setup":"swing-sweep-reclaim-v1",'
        b'"start_us":"1741564800000000","zone_tf_s":' + str(zone).encode() + b"}"
    )
    for request in (asked(zone, None, SWEEP), asked(zone, 300, SWEEP)):
        assert encoded(request.model_dump()) == old
        assert request.spec().spec_id == spec_id
    assert HypothesisRequest.model_validate_json(old) == asked(zone, None, SWEEP)


def test_a_new_pair_names_its_own_wait_and_returns_from_the_same_bytes():
    request = asked(14400, 900, SWEEP)
    assert request.model_dump()["parameters"]["sweep_bars"] == 384
    assert HypothesisRequest.model_validate_json(encoded(request.model_dump())) == request
    hours = {"level_hours": {"city": "tokyo", "start": "09:00", "end": "17:00"}}
    ids = {
        asked(*pair, key, **(hours if setup.level_hours else {})).spec().spec_id
        for pair in PAIRS
        for key, setup in SETUPS.items()
    }
    assert len(ids) == len(PAIRS) * len(SETUPS)


@pytest.mark.parametrize(
    "zone,entry,field",
    [
        (60, None, "observation_tf_s"),  # The entry left out is five minutes.
        (300, 900, "observation_tf_s"),
        (900, 3600, "observation_tf_s"),
        (14400, 14400, "observation_tf_s"),
        (28800, 120, "observation_tf_s"),
        (86400, 3600, "zone_tf_s"),
        (120, 60, "zone_tf_s"),
        (300, "300", "observation_tf_s"),
    ],
)
def test_a_wrong_pair_is_reported_by_its_field(zone, entry, field):
    with pytest.raises(ValueError) as caught:
        asked(zone, entry, SWEEP)
    assert {error["loc"][0] for error in caught.value.errors()} == {field}
    if type(entry) is int:
        with pytest.raises(ValueError, match="invalid_hypothesis_series"):
            SweepSpec(zone_tf_s=zone, observation_tf_s=entry)


@pytest.mark.parametrize(
    "zone,entry,minutes,fits",
    [
        (60, 60, 1, True),
        (900, 60, 1, True),
        (900, 300, 5, True),
        (900, 300, 3, False),
        (900, 900, 5, False),
        (3600, 60, 30, False),
        (14400, 900, 60, True),
        (28800, 60, 15, False),
    ],
)
def test_a_period_follows_the_entry_candle_and_from_an_hour_the_hour(zone, entry, minutes, fits):
    edge = {"start_us": str(int(REF["start_us"]) + minutes * MIN)}
    if fits:
        assert asked(zone, entry, **edge)
    else:
        with pytest.raises(ValueError, match="study_bounds"):
            asked(zone, entry, **edge)


def test_eight_hours_are_three_candles_of_a_trading_day():
    def starts(*days):
        return [us(*day) for day in days]

    def grid(start, end):
        found = fx_m1.buckets(TimeRange(start, end), 28800)
        assert all(a.end_us == b.start_us for a, b in zip(found, found[1:]))
        for item in found:
            assert fx_m1.close_at_or_after(item.start_us, 28800) == item.start_us
            assert fx_m1.close_at_or_after(item.start_us + 1, 28800) == item.end_us
            assert fx_m1.close_at_or_before(item.end_us, 28800) == item.end_us
            assert fx_m1.close_at_or_before(item.end_us - 1, 28800) == item.start_us
        return [item.start_us for item in found]

    winter = grid(us(2025, 1, 6, 22), us(2025, 1, 7, 22))
    assert winter == starts((2025, 1, 6, 22), (2025, 1, 7, 6), (2025, 1, 7, 14))
    # The clock changes on a closed Sunday: the last candle of that day is short.
    spring = grid(us(2025, 3, 8, 22), us(2025, 3, 10, 21))
    assert spring == starts(
        *((2025, 3, d, h) for d, h in ((8, 22), (9, 6), (9, 14), (9, 21), (10, 5), (10, 13)))
    )
    fall = grid(us(2025, 11, 1, 21), us(2025, 11, 3, 6))
    assert fall == starts(
        *((2025, 11, d, h) for d, h in ((1, 21), (2, 5), (2, 13), (2, 21), (2, 22)))
    )
    with pytest.raises(ValueError, match="fx_bar_bounds"):
        fx_m1.buckets(TimeRange(us(2025, 1, 7), us(2025, 1, 7, 8)), 28800)


def test_only_a_series_with_the_fx_release_schedule_has_eight_hours():
    assert SwingSpec(28800, 2, 2, "low")
    good = BarSeriesRef(SOURCE, 28800, 0, "bar-config2_test", QualityPolicy(FX_STUDY_QUALITY))
    assert good.fx
    for lag, profile in ((0, "synthetic-v1"), (41 * MIN, FX_STUDY_QUALITY)):
        with pytest.raises(ValueError, match="invalid_bar_series_ref"):
            BarSeriesRef(SOURCE, 28800, lag, "bar-config2_test", QualityPolicy(profile))


def test_ordered_quality_answers_like_the_plain_one():
    states = ["complete", "complete", None, "excluded", "complete", None, "complete"]
    spans = tuple(
        QualitySpan(TimeRange(i * 10, i * 10 + 10), state, "v1")
        for i, state in enumerate(states)
        if state
    )
    plain, fast = (kind("v1", spans) for kind in (QualityPolicy, OrderedQuality))
    for start in range(0, 75):
        for end in range(start + 1, 80):
            assert plain.at(start, end) == fast.at(start, end)
    many = tuple(QualitySpan(TimeRange(2 * i, 2 * i + 1), "complete", "v1") for i in range(5000))
    assert OrderedQuality("v1", many).at(8000, 8001) == ("complete", "")
    with pytest.raises(ValueError):
        QualityPolicy("v1", many)
    with pytest.raises(ValueError):
        OrderedQuality("v1", spans[::-1])


BASE = us(2025, 1, 5, 22)  # 17:00 in New York: the edge of a candle on every timeframe.


@pytest.mark.parametrize("direction", ["long", "short"])
@pytest.mark.parametrize("late", [0, 1_000_000, None])
@pytest.mark.parametrize(
    "zone,entry", [(60, 60), (900, 300), (3600, 60), (14400, 900), (28800, 3600)]
)
def test_an_entry_candle_opened_before_the_setup_is_known_gives_no_entry(
    zone, entry, late, direction
):
    """Both candles close together, or the setup candle is ready later, by a moment or by the most."""
    step, ratio = entry * 1_000_000, zone // entry
    late = min(step, FX_STUDY_LAG_US) if late is None else late
    # Every entry candle after the zone would be a return to it.
    tail = [RETURN] * 3 + [REJECTION, TARGET, IDLE]
    candles = [bar for bar in FORM for _ in range(ratio)] + tail
    closed = BASE + 3 * zone * 1_000_000
    if zone == entry:
        obs, rows = sample(
            candles, direction=direction, tf=entry, base=BASE, delays={2: late, 3: 0}
        )
        # Releases never go back: the next candle is known at least when this one is.
        assert all(a.available_at_us <= b.available_at_us for a, b in zip(rows, rows[1:]))
        stream = {}
    else:
        obs, rows = sample(candles, direction=direction, tf=entry, base=BASE)
        series, zones = sample(FORM, direction=direction, tf=zone, base=BASE, delays={2: late})
        stream = {"zone_series": series, "zone_bars": zones}
    spec = HypothesisSpec(
        direction=direction, zone_tf_s=zone, observation_tf_s=entry, swing_left=1, swing_right=1
    )

    def at(cut):
        return evaluate(spec, obs, rows, as_of_us=cut, **stream)

    assert not at(closed + late - 1).events
    result = at(rows[-1].available_at_us)
    formed, returned = result.events[:2]
    assert (formed.state, formed.decision_us) == ("await_return", closed + late)
    waited = -(-late // step) * step
    assert (returned.state, returned.event_time_us) == ("await_rejection", closed + waited)
    assert returned.event_time_us >= formed.decision_us
    assert formed.deadline_us == closed + waited + (spec.return_bars + 1) * step
    for cut in {row.available_at_us for row in rows if row.available_at_us >= closed}:
        known = tuple(e for e in result.events if e.decision_us <= cut)
        assert at(cut).events == known


@pytest.mark.parametrize("entry,slots", [(60, 60), (900, 4), (3600, 1)])
def test_random_candles_come_from_every_candle_of_the_hour(entry, slots):
    step, first, days = entry * 1_000_000, us(2024, 1, 1), 140
    period = TimeRange(first, first + days * DAY)
    grid = [first + d * DAY + 9 * HOUR + slot * step for d in range(days) for slot in range(slots)]
    pool = {start: i for i, start in enumerate(grid) if i % 5}
    mine = grid[slots * 70 + slots // 2 + (1 if slots == 1 else 0)]
    found = random_candles("identity", mine, pool, period, step)
    expected = []
    for place in below(len(grid), "identity", "random-candle", str(mine)):
        if grid[place] in pool and grid[place] != mine and place not in expected:
            expected.append(place)
        if len(expected) == 100:
            break
    assert found == expected
