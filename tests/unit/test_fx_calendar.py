from datetime import datetime

import pytest

from liqva.domain.v2 import TimeRange
from liqva.fx_calendar import Calendar, Closure, local_us


@pytest.mark.parametrize(
    "zone,wall,expected",
    [
        ("America/New_York", "2024-03-08T17:00", 1709935200000000),
        ("America/New_York", "2024-03-11T17:00", 1710190800000000),
        ("America/New_York", "2024-11-01T17:00", 1730494800000000),
        ("America/New_York", "2024-11-04T17:00", 1730757600000000),
        ("Europe/London", "2024-03-11T08:00", 1710144000000000),
        ("Europe/London", "2024-04-01T08:00", 1711954800000000),
        ("Europe/London", "2024-10-25T08:00", 1729839600000000),
        ("Europe/London", "2024-10-28T08:00", 1730102400000000),
    ],
)
def test_literal_utc_sessions_and_mismatched_dst_weeks(zone, wall, expected):
    assert local_us(datetime.fromisoformat(wall), zone) == expected


@pytest.mark.parametrize(
    "zone,wall,first,second",
    [
        ("America/New_York", "2024-11-03T01:30", 1730611800000000, 1730615400000000),
        ("Europe/London", "2024-10-27T01:30", 1729989000000000, 1729992600000000),
    ],
)
def test_ambiguous_requires_fold(zone, wall, first, second):
    value = datetime.fromisoformat(wall)
    with pytest.raises(ValueError, match="ambiguous"):
        local_us(value, zone)
    assert local_us(value, zone, fold=0) == first
    assert local_us(value, zone, fold=1) == second


@pytest.mark.parametrize(
    "zone,wall", [("America/New_York", "2024-03-10T02:30"), ("Europe/London", "2024-03-31T01:30")]
)
def test_nonexistent_rejects(zone, wall):
    for fold in (None, 0, 1):
        with pytest.raises(ValueError, match="nonexistent"):
            local_us(datetime.fromisoformat(wall), zone, fold=fold)


def test_explicit_synthetic_weekend_holiday_unknown_endpoints():
    calendar = Calendar(
        "synthetic-v1",
        (
            Closure(TimeRange(10, 20), "synthetic-weekend"),
            Closure(TimeRange(30, 40), "synthetic-holiday"),
        ),
    )
    assert calendar.spans(TimeRange(5, 45)) == (
        (TimeRange(5, 10), "unknown"),
        (TimeRange(10, 20), "declared_closed"),
        (TimeRange(20, 30), "unknown"),
        (TimeRange(30, 40), "declared_closed"),
        (TimeRange(40, 45), "unknown"),
    )
    assert calendar.spans(TimeRange(20, 30)) == ((TimeRange(20, 30), "unknown"),)
    assert Calendar("no-evidence").spans(TimeRange(10, 20)) == ((TimeRange(10, 20), "unknown"),)


def test_invalid_closures():
    with pytest.raises(ValueError):
        Closure(TimeRange(0, 1), "")
    with pytest.raises(ValueError):
        Calendar("v1", (Closure(TimeRange(0, 3), "a"), Closure(TimeRange(2, 4), "b")))
