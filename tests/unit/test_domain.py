import csv
from dataclasses import replace
from decimal import Decimal, Inexact
from fractions import Fraction
import hashlib
import json
from pathlib import Path

import pytest

from liqva.domain import (
    MAX_TIME_US,
    PERP_EXCLUSION,
    Feed,
    Identity,
    Market,
    Profile,
    Span,
    Trade,
    decimal_value,
    epoch_us,
    integer_value,
)

GOLDEN = Path(__file__).resolve().parents[1] / "golden/v1"


def trade() -> Trade:
    return Trade(
        Identity(Market.SPOT, Feed.RAW, Profile.FIXTURE),
        9007199254740993,
        1794873600000000,
        1794873600000000,
        "us",
        Decimal("100"),
        Decimal("0.1"),
        False,
    )


def test_canonical_types_and_isolation() -> None:
    buy = trade()
    assert buy.side == "buy"
    assert replace(buy, buyer_is_maker=True).side == "sell"
    assert replace(buy, price=Decimal("0.00000001")).price == Decimal("1e-8")
    identities = {Identity(market, feed, Profile.FIXTURE) for market in Market for feed in Feed}
    assert len(identities) == 4
    agg = replace(
        buy,
        identity=Identity(Market.PERP, Feed.AGG, Profile.FIXTURE),
        first_trade_id=10,
        last_trade_id=20,
    )
    assert agg.event_id == buy.event_id and agg.identity != buy.identity
    assert (
        replace(
            buy,
            time_us=buy.time_us + 86400000000,
            original_timestamp=buy.original_timestamp + 86400000000,
        ).semantic_payload()
        != buy.semantic_payload()
    )


@pytest.mark.parametrize(
    "changes",
    [
        {"buyer_is_maker": "false"},
        {"price": 1.0},
        {"qty": Decimal("0")},
        {"price": Decimal("NaN")},
        {"event_id": True},
        {"event_id": -1},
        {"event_id": 10**38},
        {"original_precision": "auto"},
        {"time_us": 1794873600000001},
        {"first_trade_id": 1},
        {"identity": "spot"},
    ],
)
def test_malformed_trade_rejected(changes: dict[str, object]) -> None:
    with pytest.raises((ValueError, Inexact)):
        replace(trade(), **changes)


def test_precision_time_and_half_open() -> None:
    assert integer_value("9007199254740993") == 9007199254740993
    assert epoch_us("1794873600123", "ms") == 1794873600123000
    assert epoch_us("1794873600123456", "us") == 1794873600123456
    assert epoch_us(str(MAX_TIME_US), "us", endpoint=True) == MAX_TIME_US
    with pytest.raises(ValueError):
        epoch_us(str(MAX_TIME_US), "us")
    with pytest.raises(Inexact):
        decimal_value("0.000000001")
    with pytest.raises(ValueError):
        decimal_value("1000000000000000000000000000000")
    for value in [1, True, "-1", "01", "1.0", "1e2"]:
        with pytest.raises(ValueError):
            integer_value(value)  # type: ignore[arg-type]
    span = Span(1794873600000000, 1794873660000000)
    assert span.contains(span.start_us)
    assert not span.contains(span.end_us)
    assert not span.overlaps(Span(span.end_us, span.end_us + 60000000))
    exclusion = Span(*PERP_EXCLUSION)
    assert exclusion.contains(1794841979999999)
    assert not exclusion.contains(1794841980000000)


def test_golden_hashes_and_independent_arithmetic_review() -> None:
    manifest = json.loads((GOLDEN / "manifest.json").read_text())
    for name, digest in manifest["files"].items():
        assert hashlib.sha256((GOLDEN / name).read_bytes()).hexdigest() == digest
    with (GOLDEN / "source_spot_raw.csv").open() as source:
        rows = list(csv.reader(source))
    # Fraction is independent from the production Decimal helpers and future engine.
    first = rows[:3]
    buy = sum((Fraction(row[2]) for row in first if row[5] == "false"), Fraction(0))
    sell = sum((Fraction(row[2]) for row in first if row[5] == "true"), Fraction(0))
    quote = sum((Fraction(row[1]) * Fraction(row[2]) for row in first), Fraction(0))
    expected = json.loads((GOLDEN / "expected_bars.json").read_text())["spot"][0]
    assert buy == Fraction(expected["buy"]) == Fraction(1, 2)
    assert sell == Fraction(expected["sell"]) == Fraction(1, 5)
    assert quote == Fraction(expected["quote"]) == 71
    assert Fraction(expected["delta"]) == Fraction(3, 10)
    assert Fraction(expected["volume"]) == Fraction(7, 10)
    assert abs(Fraction(expected["delta_percent"]) - Fraction(300, 7)) <= Fraction(1, 2 * 10**12)
    assert int(rows[-1][4]) == 1794873900000000  # exclusive five-minute right boundary
    e1 = json.loads((GOLDEN / "expected_e1.json").read_text())
    assert e1["expected"] == [None, None, True, True]
    assert Fraction(e1["thresholds"][2]) == 4  # equality accepted; hand median (1+3)/2
    quality = json.loads((GOLDEN / "expected_quality.json").read_text())
    assert quality["pair_cases"][1]["opposite_delta"] is False
    assert quality["pair_cases"][2]["opposite_delta"] is None
