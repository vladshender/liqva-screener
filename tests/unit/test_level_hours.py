"""Hours of a level by the clock of a city, their windows on the calendar, and their request."""

from datetime import date, timedelta
from random import Random

from pydantic import ValidationError
import pytest

from liqva import fx_m1
from liqva.domain.level_hours import LevelHours
from liqva.domain.v2 import TimeRange
from liqva.fx_hours import TradingHours
from liqva.hypothesis_run import HypothesisRequest
from liqva.study_worker import encoded
from tests.unit import session_reference
from tests.unit.test_context_request import SWEEP, body
from tests.unit.test_fx_m1 import EURUSD, MIN, us

HOUR = 60 * MIN
DAY = 24 * HOUR
SESSION = "session-sweep-reclaim-v1"
LONDON = {"city": "london", "start": "00:00", "end": "08:00"}


def clock(minute):
    return f"{minute // 60:02}:{minute % 60:02}"


def told(hours):
    return {"city": hours.city, "start": clock(hours.start), "end": clock(hours.end)}


def days(start_us, count):
    first = session_reference.date_of(start_us)
    return [first + timedelta(days=n) for n in range(count)]


def number(day):
    return (day - date(1970, 1, 1)).days


@pytest.mark.parametrize(
    "start", [us(2025, 3, 3), us(2025, 3, 24), us(2025, 10, 20), us(2025, 7, 7)]
)
def test_windows_follow_the_clock_of_the_city(start):
    """New York changes on 9 March and 2 November 2025, London on 30 March and 26 October."""
    rng, calendar = Random(start), TradingHours(EURUSD, start)
    sessions = [
        (s.start_us, s.end_us)
        for s in fx_m1.sessions(EURUSD, TimeRange(start - 9 * DAY, start + 40 * DAY))
    ]
    for city in session_reference.CLOCKS:
        for _ in range(8):
            begins, length = rng.randrange(0, 1440, 5), rng.randrange(5, 1440, 5)
            hours = LevelHours(city, begins, (begins + length) % 1440)
            for day in days(start, 21):
                edges = session_reference.edges(told(hours), day)
                opened = session_reference.is_open(sessions, *edges)
                if not any(opened):
                    continue  # The clock itself changes on a closed market.
                window = hours.of_day(number(day))
                assert (window.start_us, window.end_us) == edges
                assert hours.whole(window, calendar) == all(opened)
                assert hours.at(edges[0]) == hours.at(edges[1] - 1) == window
                assert hours.at(edges[1]) != window and hours.at(edges[0] - 1) != window
                later = day + timedelta(days=1)
                while not session_reference.whole(
                    sessions, *session_reference.edges(told(hours), later)
                ):
                    later += timedelta(days=1)
                following = hours.following(window, calendar)
                assert (following.start_us, following.end_us) == session_reference.edges(
                    told(hours), later
                )


def test_hours_that_a_clock_skips_are_no_window():
    """On these Sundays the clock jumps over an hour while the market is closed."""
    for city, sunday in (("new_york", date(2025, 3, 9)), ("london", date(2025, 3, 30))):
        friday = us(sunday.year, sunday.month, sunday.day) - 2 * DAY
        calendar = TradingHours(EURUSD, friday)
        for start in range(0, 1440, 5):
            for length in (5, 60, 1435):
                hours = LevelHours(city, start, (start + length) % 1440)
                before = hours.of_day(number(sunday) - 4)
                assert before is not None  # Of Wednesday: the next ones are over the change.
                after = hours.following(before, calendar)
                for _ in range(3):
                    assert hours.whole(after, calendar)
                    assert hours.last_before(after.end_us, calendar) == after
                    before, after = after, hours.following(after, calendar)
                    assert before.end_us < after.end_us and before.start_us < after.start_us
                assert after.start_us > friday + 2 * DAY


def test_the_same_local_hours_in_winter_and_in_summer():
    london, tokyo = LevelHours("london", 0, 480), LevelHours("tokyo", 540, 960)
    winter, summer = number(date(2025, 1, 15)), number(date(2025, 7, 16))
    assert london.of_day(winter) == TimeRange(us(2025, 1, 15), us(2025, 1, 15, 8))
    assert london.of_day(summer) == TimeRange(us(2025, 7, 15, 23), us(2025, 7, 16, 7))
    # Tokyo never changes its clock: 09:00-16:00 there is 00:00-07:00 of London in winter only.
    first, last = LevelHours("london", 0, 420), LevelHours("london", 60, 480)
    assert tokyo.of_day(winter) == first.of_day(winter)
    assert tokyo.of_day(summer) == last.of_day(summer) != first.of_day(summer)


def test_hours_at_the_opening_of_a_week():
    """The market opens at 17:00 in New York: 07:00 in Tokyo in winter, 06:00 in summer."""
    hours = LevelHours("tokyo", 360, 480)
    for day, whole in ((date(2025, 1, 13), False), (date(2025, 7, 14), True)):
        window = hours.of_day(number(day))
        calendar = TradingHours(EURUSD, window.start_us)
        assert hours.whole(window, calendar) is whole
        assert calendar.between(window.start_us, window.end_us) != ()


def test_what_hours_may_be():
    assert LevelHours("london", 23 * 60, 60).minutes == 120
    for wrong in (("paris", 0, 60), ("london", 0, 0), ("london", 0, 1440), ("tokyo", -1, 60)):
        with pytest.raises(ValueError, match="invalid_hypothesis_hours"):
            LevelHours(*wrong)
    assert LevelHours("london", 0, 480).fits(3600)
    assert not LevelHours("london", 30, 480).fits(3600)
    assert not LevelHours("london", 0, 5).fits(900)


# ---- the request


def asked(**changes):
    values = {"setup": SESSION, "level_hours": LONDON, "parameters": {}, **changes}
    return HypothesisRequest.model_validate(body(**values))


def fault(**changes):
    with pytest.raises(ValidationError) as found:
        asked(**changes)
    [error] = found.value.errors()
    return error["loc"], error["msg"]


def test_the_request_names_the_hours_and_returns_from_its_bytes():
    request = asked()
    value = request.model_dump()
    assert value["level_hours"] == LONDON and "sweep_bars" not in value["parameters"]
    assert HypothesisRequest.model_validate_json(encoded(value)) == request
    assert request.spec().level_hours == LevelHours("london", 0, 480)
    other = {**LONDON, "end": "07:00"}
    ids = {
        asked(level_hours=x).spec().spec_id for x in (LONDON, other, {**LONDON, "city": "tokyo"})
    }
    assert len(ids) == 3
    # A request of another setup does not even mention them.
    assert "level_hours" not in HypothesisRequest.model_validate(body(setup=SWEEP)).model_dump()


@pytest.mark.parametrize(
    "changes, where, reason",
    [
        ({"level_hours": None}, ("level_hours",), "level_hours_required"),
        ({"setup": SWEEP}, ("level_hours",), "level_hours_not_used"),
        ({"level_hours": {**LONDON, "end": "00:00"}}, ("level_hours", "end"), "hours_are_equal"),
        (
            {"level_hours": {**LONDON, "end": "08:03"}},
            ("level_hours", "end"),
            "hours_split_a_candle",
        ),
        (
            {"level_hours": {**LONDON, "start": "23:58"}},
            ("level_hours", "start"),
            "hours_split_a_candle",
        ),
        (
            {"level_hours": {**LONDON, "end": "00:15"}, "observation_tf_s": 3600},
            ("level_hours", "end"),
            "hours_shorter_than_entry",
        ),
        ({"level_hours": {**LONDON, "city": "sydney"}}, ("level_hours", "city"), None),
        ({"level_hours": {**LONDON, "end": "24:00"}}, ("level_hours", "end"), None),
        ({"level_hours": {**LONDON, "name": "Asia"}}, ("level_hours", "name"), None),
        ({"level_hours": {"city": "london", "start": "00:00"}}, ("level_hours", "end"), None),
        ({"parameters": {"sweep_bars": 20}}, ("parameters", "sweep_bars"), None),
        ({"zone_tf_s": 86_400}, ("zone_tf_s",), None),
        ({"zone_tf_s": 604_800}, ("zone_tf_s",), None),
        ({"zone_tf_s": 2_592_000}, ("zone_tf_s",), None),
    ],
)
def test_a_wrong_request_is_named_by_its_field(changes, where, reason):
    found, told_reason = fault(**changes)
    assert found[: len(where)] == where
    assert reason is None or reason in told_reason


def test_tokyo_is_not_a_city_of_entry_hours():
    plan = {"id": "risk-multiple-v1", "parameters": {"multiple": 2}}
    where, _ = fault(plan=plan, hours={"city": "tokyo", "start": "09:00", "end": "12:00"})
    assert where[:2] == ("hours", "city")
    assert asked(plan=plan, hours={"city": "london", "start": "09:00", "end": "12:00"})
