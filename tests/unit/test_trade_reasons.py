"""The trades whose endings the screen explains: every number is made by the rules of a trade.

The texts for the same file are in `hypothesisReason.test.ts`. After a change of the rules or of
the list below print it again with `python -m tests.unit.test_trade_reasons`.
"""

from datetime import UTC, datetime, timedelta
from fractions import Fraction
import json
from pathlib import Path

import pytest

from liqva.domain.hypothesis_comparison import _text
from liqva.domain.trade import MINUTE
from tests.unit.test_trade import TOP, flat, trade

VECTOR = Path("frontend/src/api/fixtures/hypothesis/reasons.json")
START = datetime(2024, 3, 21, 12, 0, tzinfo=UTC)
ENTRY, STOP, TARGET, PIP = 100, 90, 120, 10


def one(minute, *values, spread, **more):
    """A quiet market with one minute of its own."""
    return {"bars": flat(0, 40, ENTRY, spread) | {minute: (*values, spread)}, **more}


def alike(spread):
    """What happens to a Long and to a Short in the same way."""
    return {
        "beyond the stop": one(3, 85, 88, 80, 87, spread=spread),
        "beyond the stop, and the target": one(3, 85, 125, 80, 110, spread=spread),
        "stop and target": one(3, 100, 125, 90, 110, spread=spread),
        "stop": one(3, 98, 99, 90, 97, spread=spread),
        "target": one(3, 100, 125, 99, 120, spread=spread),
        "time": {"bars": flat(0, 40, ENTRY, spread)},
        "market closed": {"bars": flat(0, 12, ENTRY, spread), "spans": ((0, 12), (60, 99))},
        "unknown": {"bars": flat(0, 40, ENTRY, spread), "breaks": [(8, "gap")]},
    }


NEAR = (95, 96, 92, 95)  # Ask is three points nearer to the stop of a Short than the chart.
CASES = {
    **{(name, side, 3): how for side in ("long", "short") for name, how in alike(3).items()},
    **{(name, side, None): how for side in ("long", "short") for name, how in alike(0).items()},
    # A minute without a spread in a file that has one.
    ("stop", "long", 0): alike(0)["stop"],
    ("target", "long", 0): alike(0)["target"],
    # Only the spread of a Short met the stop.
    ("target without the spread", "short", 3): {
        "bars": one(3, *NEAR, spread=3)["bars"] | {6: (100, 125, 99, 120, 3)}
    },
    ("stop without the spread, later", "short", 3): {
        "bars": one(3, *NEAR, spread=3)["bars"] | {6: (98, 99, 90, 97, 3)}
    },
    ("time without the spread", "short", 3): one(3, *NEAR, spread=3),
    ("unknown without the spread", "short", 3): one(3, *NEAR, spread=3, breaks=[(8, "gap")]),
    # The chart opened before the stop, and Ask beyond it.
    ("beyond the stop by Ask alone", "short", 3): one(3, 92, 96, 91, 95, spread=3),
    ("beyond the stop by Ask, the chart touched it", "short", 3): one(3, 92, 96, 90, 95, spread=3),
    ("beyond the stop by Ask, the chart touched it later", "short", 3): {
        "bars": one(3, 92, 96, 91, 95, spread=3)["bars"] | {6: (98, 99, 90, 97, 3)}
    },
    # The spread kept a Short from its target.
    ("target met later", "short", 3): {
        "bars": one(3, 100, 121, 99, 110, spread=3)["bars"] | {6: (100, 125, 99, 120, 3)}
    },
    ("time in place of the target", "short", 3): one(3, 100, 121, 99, 110, spread=3),
}


def moment(minute):
    at = START + timedelta(minutes=minute)
    us = (at - datetime(1970, 1, 1, tzinfo=UTC)) // timedelta(microseconds=1)
    return {"us": str(us), "server": f"{at + timedelta(hours=2):%Y-%m-%dT%H:%M:%S}"}


def told(side, spread, how):
    """The trade as the list of cases gives it; `spread` is None when the file has none."""
    long = side == "long"

    def price(value):
        """The rules are asked as for a Long: a Short has the same picture upside down."""
        points = 127_000 + (value if long else TOP - value)
        return f"{points // 100_000}.{points % 100_000:05}"

    def ending(result):
        end, minute, at, points, doubtful = result
        r = None if points is None else _text(Fraction(points, ENTRY - STOP), 12)
        shown = None if at is None else price(at)
        return {"end": end, "at": moment(minute), "price": shown, "r": r, "doubtful": doubtful}

    gross, net = trade(long=long, stop=STOP, target=TARGET, **how)
    entry = {
        "at": moment(0),
        "price": price(ENTRY),
        "stop": price(STOP),
        "target": price(TARGET),
        "stop_pips": _text(Fraction(ENTRY - STOP, PIP), 4),
        "spread_pips": None if spread is None else _text(Fraction(spread, PIP), 4),
    }
    without = spread is None
    return {
        "entry": entry,
        "trade": {
            "gross": ending(gross),
            "net": None if without else ending(net),
            "nights": 0,
        },
    }


def vector():
    return [
        {"name": name, "direction": side, "row": told(side, spread, how)}
        for (name, side, spread), how in CASES.items()
    ]


def test_the_examples_of_the_screen_are_trades_of_the_rules():
    assert json.loads(VECTOR.read_text(encoding="utf-8")) == vector()


@pytest.mark.parametrize("name, end", [("target", "target"), ("stop", "stop"), ("time", "time")])
def test_what_only_the_spread_of_a_short_changed(name, end):
    """The examples are what they are called."""
    of = {(case["name"], case["direction"]): case["row"]["trade"] for case in vector()}
    if name == "stop":
        name = "stop without the spread, later"
    else:
        name = f"{name} without the spread"
    found = of[name, "short"]
    assert (found["net"]["end"], found["gross"]["end"]) == ("stop", end)
    assert int(found["gross"]["at"]["us"]) > int(found["net"]["at"]["us"]) + MINUTE


if __name__ == "__main__":
    print(json.dumps(vector(), indent=1))
