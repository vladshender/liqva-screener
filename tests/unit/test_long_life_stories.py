"""Named stories of the long life, by hand: a weekend, a gap of five minutes and of six."""

from decimal import Decimal

import pytest

from liqva import fx_m1
from liqva.domain.setups import SETUPS
from liqva.domain.setups.base import CandlePrices
from liqva.domain.setups.long_life import Candle
from liqva.domain.long_life import evaluate
from liqva.domain.v2 import TimeRange
from liqva.fx_hours import TradingHours
from tests.unit.test_features import fixture
from tests.unit.test_fx_m1 import EURUSD, MIN, us

HOUR = 60 * MIN
FRIDAY, SUNDAY = us(2025, 1, 17, 12), us(2025, 1, 19, 22)
# Friday 12:00-22:00: a gap between 11 and 13 is formed at 17:00, and nothing happens after it.
ZONE = [(10, 11, 9, 10)] * 3 + [(11, 15, 10, 15), (15, 17, 13, 16)] + [(16, 17, 15, 16)] * 5


def rows(monday):
    def candle(start, prices):
        found = CandlePrices(*map(Decimal, prices)) if prices else None
        kind = "quoted" if prices else "closed"
        return Candle(start, start + HOUR, start + HOUR, kind, found)

    friday = [candle(FRIDAY + i * HOUR, p) for i, p in enumerate(ZONE)]
    closed = Candle(us(2025, 1, 17, 22), SUNDAY, SUNDAY, "closed")
    return [*friday, closed, *(candle(SUNDAY + i * HOUR, p) for i, p in enumerate(monday))]


def lived(monday):
    spec = SETUPS["fvg-retest-rejection-swing-v2"].spec(
        zone_tf_s=3600, observation_tf_s=3600, swing_left=1, swing_right=1
    )
    candles = rows(monday)
    result = evaluate(
        spec,
        fixture(tf=3600)[0],
        candles,
        TradingHours(EURUSD, FRIDAY),
        as_of_us=candles[-1].end_us,
    )
    return [e for e in result.events if e.candidate == result.events[0].candidate]


def test_a_zone_of_friday_gives_an_entry_on_monday():
    events = lived(
        [
            (16, "16.5", 15, 16),
            (16, 18, 14, 14),  # The Swing that becomes the target: known when 00:00 closes.
            (14, 15, "12.5", "13.5"),
            ("13.5", "14.2", 12, "14.1"),
            (14, "18.5", 14, 18),
        ]
    )
    assert [(e.state, (e.decision_us - SUNDAY) // HOUR) for e in events[1:]] == [
        ("await_rejection", 3),
        ("confirmed", 4),
        ("tracking", 4),
        ("reached", 5),
    ]
    assert events[0].decision_us == us(2025, 1, 17, 17)
    # Five candles of Friday, nineteen after the weekend, and one more for the last to close.
    assert events[0].deadline_us == SUNDAY + 20 * HOUR
    assert events[3].target.price == 18 and events[3].gap_minutes == 0


def test_a_monday_opened_beyond_the_zone_ends_the_case():
    events = lived([(9, 10, 8, 9)])
    assert [(e.state, e.reason) for e in events[1:]] == [("invalidated", "close_beyond_far")]
    assert events[1].decision_us == SUNDAY + HOUR


@pytest.mark.parametrize(
    ("missing", "kinds", "known"),
    [
        # The last minute of a five-minute gap is certain only when the next one has traded.
        (range(7, 12), ["", "", ""], [5, 13, 15]),
        (range(5, 10), ["", "no_quotes", ""], [5, 11, 15]),
        # A sixth one asks for the class of the minutes, known sixteen minutes after the first.
        (range(7, 13), ["", "gap", "gap"], [5, 23, 23]),
        (range(5, 11), ["", "gap", "gap"], [5, 21, 21]),
    ],
)
def test_a_gap_of_five_minutes_and_of_six(missing, kinds, known):
    start = us(2025, 3, 11, 12)
    period = TimeRange(start - 12 * HOUR, start + 12 * HOUR)
    bars = [
        fx_m1.M1Bar(m, 10, 12, 9, 11, 50, 1)
        for m in range(period.start_us, period.end_us, MIN)
        if (m - start) // MIN not in missing
    ]
    present, status, final = fx_m1.minute_statuses(
        EURUSD, period, (period,), lambda _: bars, stable_release=True
    )
    read = fx_m1.quoted_bids(
        EURUSD, TimeRange(start, start + 15 * MIN), 300, present, status, final
    )
    assert [b.bar.reasons for b in read] == kinds
    at = [(b.available_at_us - start) // MIN for b in read]
    assert at == known
