"""Hours of entries by the clock of a city, the one rule of a refusal, and their request."""

from itertools import islice, product
from random import Random

from pydantic import ValidationError
import pytest

from liqva.domain.entry_hours import CITIES, EntryHours
from liqva.domain.hypothesis_comparison import random_order_of, random_places
from liqva.domain.v2 import TimeRange
from liqva.hypothesis_context import refusal
from liqva.hypothesis_run import HypothesisRequest
from liqva.hypothesis_trades import Chosen
from liqva.study_worker import encoded
from tests.unit import entry_reference
from tests.unit.test_context_request import FVG, body
from tests.unit.test_fx_m1 import MIN, us

HOUR = 60 * MIN
PLAN = {"id": "risk-multiple-v1", "parameters": {"multiple": 2}}
TREND = (86_400, "trend", 3)


def clock(minute):
    return f"{minute // 60:02}:{minute % 60:02}"


def test_the_start_belongs_to_the_window_and_the_end_does_not():
    # 8 January: London is UTC. 8 July: it is an hour ahead.
    morning = EntryHours("london", 480, 660)
    for at in (us(2025, 1, 8, 8), us(2025, 7, 8, 7)):
        assert [morning.allows(at + shift) for shift in (-1, 0, 1)] == [False, True, True]
        end = at + 3 * HOUR
        assert [morning.allows(end + shift) for shift in (-1, 0, 1)] == [True, False, False]
        assert morning.hour(at) == 8 and morning.hour(at - 1) == 7


def test_a_window_may_cross_midnight():
    night = EntryHours("new_york", 19 * 60, 2 * 60)
    assert night.minutes == 7 * 60
    midnight = us(2025, 1, 8, 5)  # In New York.
    assert [night.allows(midnight + h * HOUR) for h in (-6, -5, -1, 0, 1, 2, 3)] == [
        *(False, True, True, True, True, False, False)
    ]
    # Up to midnight itself, and from it.
    assert not EntryHours("new_york", 19 * 60, 0).allows(midnight)
    assert EntryHours("new_york", 19 * 60, 0).allows(midnight - 1)
    assert EntryHours("new_york", 0, 60).allows(midnight)


@pytest.mark.parametrize("day", [us(2025, 3, 3), us(2025, 3, 24), us(2025, 10, 20), us(2025, 7, 7)])
def test_the_weeks_when_only_one_city_has_changed_its_clock(day):
    """The USA changes on 9 March and 2 November 2025, Europe on 30 March and 26 October."""
    rng, seen = Random(day), set()
    for city in CITIES:
        for _ in range(6):
            start, length = rng.randrange(1440), rng.randrange(1, 1440)
            end = (start + length) % 1440
            hours, plain = (
                EntryHours(city, start, end),
                {"city": city, "start": clock(start), "end": clock(end)},
            )
            for at in range(day, day + 21 * 24 * HOUR, 47 * MIN):
                assert hours.allows(at) == entry_reference.inside(plain, at)
                assert hours.hour(at) == entry_reference.wall(city, at).hour
            # The very edges of the window by the wall, on every day.
            for at in range(day, day + 21 * 24 * HOUR, MIN):
                if hours.allows(at) != hours.allows(at - 1):
                    now = entry_reference.wall(city, at)
                    jump = now.utcoffset() != entry_reference.wall(city, at - 1).utcoffset()
                    assert jump or now.hour * 60 + now.minute in (start, end)
        seen.add(tuple(EntryHours(city, 1, 2).utc_hours(8, TimeRange(day, day + 21 * 24 * HOUR))))
    if day == us(2025, 7, 7):
        assert seen == {(7,), (12,)}
    elif day == us(2025, 3, 3):  # Only New York.
        assert seen == {(8,), (12, 13)}


def test_a_local_hour_of_a_year_falls_on_two_hours_of_utc():
    year = TimeRange(us(2025, 1, 1), us(2025, 12, 31, 22))
    hours = EntryHours("new_york", 480, 660)
    assert hours.utc_hours(8, year) == (12, 13)
    assert hours.utc_hours(22, year) == (2, 3)
    assert EntryHours("london", 480, 660).utc_hours(0, year) == (0, 23)
    winter, summer = us(2025, 1, 15, 13), us(2025, 7, 15, 12)
    assert hours.hour(winter) == hours.hour(summer) == 8
    assert hours.allows(winter) and hours.allows(summer)
    assert not hours.allows(us(2025, 1, 15, 12)) and hours.allows(us(2025, 7, 15, 14))


def test_there_is_one_reason_and_the_first_one_wins():
    states = ("match", "other", "unknown")
    hours, inside, outside = EntryHours("london", 480, 660), us(2025, 1, 8, 9), us(2025, 1, 8, 12)
    plain = {"city": "london", "start": "08:00", "end": "11:00"}
    for count in (0, 1, 2):
        for given in product(states, repeat=count):
            assert refusal(hours, outside, given) == "outside_hours"
            for asked, at in ((hours, inside), (None, outside)):
                expected = entry_reference.refused(plain if asked else None, at, given)
                assert refusal(asked, at, given) == expected
    assert refusal(None, 0, ("unknown", "other")) == "condition_not_met"

    def never():
        raise AssertionError("a layer was asked in vain")
        yield

    assert refusal(hours, outside, never()) == "outside_hours"


def model(*layers, **changes):
    return HypothesisRequest.model_validate(body(*layers, **{"plan": PLAN, **changes}))


def fault(*layers, **changes):
    with pytest.raises(ValidationError) as found:
        model(*layers, **changes)
    [error] = found.value.errors()
    return error["loc"], error["msg"]


def window(start="08:00", end="11:00", city="london"):
    return {"city": city, "start": start, "end": end}


def test_absent_conditions_are_not_written_down():
    plain = encoded(model(TREND).model_dump())
    assert (
        plain
        == encoded(model(TREND, hours=None, context_required=None).model_dump())
        == encoded(model(TREND, context_required=False).model_dump())
    )
    assert b"hours" not in plain and b"required" not in plain
    assert model(TREND).chosen == Chosen(model().plan.chosen.plan, {"multiple": 2})
    full = model(TREND, hours=window(), context_required=True)
    told = full.model_dump()
    assert (told["hours"], told["context_required"]) == (window(), True)
    assert HypothesisRequest.model_validate_json(encoded(told)).model_dump() == told
    assert full.chosen.hours == EntryHours("london", 480, 660) and full.chosen.required
    assert full.spec() == model().spec()
    assert full.chosen.reasons[:3] == (
        *("outside_hours", "condition_not_met", "condition_unknown"),
    )


def test_a_wrong_condition_is_named_by_its_field():
    hours = window()
    assert fault(plan=None, hours=hours) == (("hours",), "hours_need_plan")
    assert fault(hours=window(end="08:00")) == (("hours", "end"), "hours_are_equal")
    required = ("context_required",)
    assert fault(context_required=True) == (required, "required_context_missing")
    assert fault(TREND, plan=None, context_required=True) == (
        required,
        "required_context_needs_plan",
    )
    for name, value in (("start", "8:00"), ("start", "24:00"), ("end", "11:60"), ("end", "11")):
        assert fault(hours={**hours, name: value})[0] == ("hours", name)
    assert fault(hours={**hours, "city": "tokyo"})[0] == ("hours", "city")
    assert fault(hours={"city": "london", "start": "08:00"})[0] == ("hours", "end")
    assert fault(TREND, context_required="yes")[0] == required


@pytest.mark.parametrize("entry, zone", [(60, 300), (300, 3600), (900, 3600), (3600, 3600)])
def test_a_window_is_not_shorter_than_an_entry_candle(entry, zone):
    given = {"observation_tf_s": entry, "zone_tf_s": zone}
    for start in (480, 1440 - max(1, entry // 120)):
        end = clock((start + entry // 60) % 1440)
        assert model(hours=window(clock(start), end), **given).hours is not None
        if entry > 60:
            short = clock((start + entry // 60 - 1) % 1440)
            assert fault(hours=window(clock(start), short), **given) == (
                ("hours", "end"),
                "hours_shorter_than_entry",
            )


def test_every_year_has_the_same_conditions():
    from tests.unit.test_hypothesis_years_request import asked

    layers = body(TREND)["context"]
    more = {"plan": PLAN, "hours": window(), "context": layers, "context_required": True}
    whole = HypothesisRequest.model_validate(asked([2019, 2021], setup=FVG, **more))
    assert whole.of_year(2021).chosen == whole.chosen


@pytest.mark.parametrize("hours", [None, EntryHours("london", 480, 660)])
@pytest.mark.parametrize("step", [5 * MIN, 15 * MIN, 60 * MIN])
def test_random_candles_of_a_pool_come_in_the_shared_order(hours, step):
    """Over a change of clocks, with candles that are absent and the entry's own inside or not."""
    period, rng = TimeRange(us(2025, 2, 3), us(2025, 5, 2)), Random(step)
    wanted = hours and {"city": "london", "start": "08:00", "end": "11:00"}
    every = range(period.start_us, period.end_us, step)
    for own in rng.sample(every, 4):
        hour = entry_reference.hour_of(wanted, own)
        same = [at for at in every if entry_reference.hour_of(wanted, at) == hour]
        pool = {at: place for place, at in enumerate(same) if rng.random() < 0.7}
        utc_hours = (own // HOUR % 24,) if hours is None else hours.utc_hours(hour, period)
        for candles in (pool | {own: len(same)}, {k: v for k, v in pool.items() if k != own}):
            places = random_places(candles, period, step, utc_hours)
            found = list(random_order_of("seed", own, places, candles.get(own, -1)))
            many = len(candles) - (own in candles)
            plain = entry_reference.drawn(wanted, period, HOUR // step, step, candles, own, "seed")
            assert found == [candles[at] for at in islice(plain, many)]
    assert list(random_order_of("seed", 0, random_places({}, period, step, (1,)), -1)) == []
