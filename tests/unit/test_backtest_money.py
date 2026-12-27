"""Money of the backtest in numbers worked out by hand: conversion, lots, costs and the book."""

from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from fractions import Fraction
from random import Random

import pytest

from liqva.domain.backtest.money import (
    SWAP_NIGHTS,
    Book,
    Costs,
    Lots,
    Pair,
    Risk,
    Sizing,
    rounded,
)

D = Decimal
EURUSD = Pair("EURUSD", 5, 10)
USDJPY = Pair("USDJPY", 3, 10)
USDCAD = Pair("USDCAD", 5, 10)


@pytest.mark.parametrize(
    "value, told",
    [
        (Fraction(1, 200), "0.00"),
        (Fraction(3, 200), "0.02"),
        (Fraction(-1, 200), "0.00"),
        (Fraction(-3, 200), "-0.02"),
        (Fraction(5, 200), "0.02"),
        (Fraction(1, 3), "0.33"),
        (Fraction(-2, 3), "-0.67"),
        (7, "7.00"),
    ],
)
def test_a_sum_is_rounded_half_to_even(value, told):
    assert rounded(value) == D(told)
    assert rounded(value).as_tuple().exponent == -2


def test_rounding_is_that_of_decimal_and_ignores_the_context():
    rng = Random(4)
    for _ in range(2_000):
        top, bottom = rng.randrange(-(10**9), 10**9), rng.choice((1, 8, 40, 1000, 157_321))
        exact = Decimal(top) / Decimal(bottom)
        told = exact.quantize(D("0.01"), ROUND_HALF_EVEN)
        with localcontext() as context:
            context.prec = 4
            assert rounded(top, bottom) == told


def test_a_point_of_a_lot():
    """A pip of a lot is 10 USD for EURUSD, and 1000 yen for USDJPY."""
    assert EURUSD.usd(10, D(1), 110_000, 110_002) == D("10.00")
    assert EURUSD.usd(-25, D("0.03"), 110_000, 110_002) == D("-0.75")
    # 1000 yen buy USD at the Ask of 150.020 and are bought for USD at the Bid of 150.000.
    assert USDJPY.usd(10, D(1), 150_000, 150_020) == D("6.67")
    assert USDJPY.usd(-10, D(1), 150_000, 150_020) == D("-6.67")
    assert USDJPY.usd(3_000, D(1), 150_000, 152_000) == D("1973.68")  # 300000 / 152
    assert USDJPY.usd(-3_000, D(1), 150_000, 152_000) == D("-2000.00")  # 300000 / 150


def test_a_position_is_measured_in_usd():
    assert EURUSD.notional(D("0.5"), 110_000) == 55_000
    assert USDJPY.notional(D("0.5"), 150_000) == 50_000


@pytest.mark.parametrize("symbol", ["EURGBP", "GBPJPY", "USD", "XAUUSDX"])
def test_a_pair_without_usd_is_refused(symbol):
    with pytest.raises(ValueError, match="backtest_pair_without_usd"):
        Pair(symbol, 5, 10)


@pytest.mark.parametrize(
    "rules", [("0.01", "0.005", 1), ("0.01", "0.015", 1), (0, 1, 1), (1, 1, "0.1")]
)
def test_lots_that_do_not_fit_together_are_refused(rules):
    with pytest.raises(ValueError, match="backtest_lot_rules"):
        Lots(*map(D, rules))


def test_a_step_is_a_whole_number_of_units():
    with pytest.raises(ValueError, match="backtest_lot_rules"):
        Pair("EURUSD", 5, 10, lots=Lots(D("0.000001"), D("0.000001")))


def test_the_lot_of_one_percent():
    """10 000 USD, a stop 20 pips away: 100 / (200 + 7) = 0.483 of a lot."""
    risk = Risk(200, 109_800)
    lots = Sizing("risk", D(1)).lots(EURUSD, Costs(), D(10_000), risk)
    assert lots == D("0.48")
    # 0.48 * 200 for the price and twice 1.68 of commission.
    assert risk.money(EURUSD, Costs(), lots) == D("99.36")


def test_the_lot_of_a_yen_pair_is_converted_at_the_stop():
    """A stop at 149.800 after 150.000: 20 000 yen of a lot are 133.51 USD there, not 133.33."""
    risk = Risk(200, 149_800)
    assert risk.of_a_lot(USDJPY, Costs()) == Fraction(20_000_000, 149_800) + 7
    lots = Sizing("risk", D(1)).lots(USDJPY, Costs(), D(10_000), risk)
    assert lots == D("0.71")  # 100 / 140.51
    assert risk.money(USDJPY, Costs(), lots) == D("99.75")  # 94.79 + 2 * 2.48


def test_other_ways_of_a_size():
    risk = Risk(200, 109_800)
    assert Sizing("sum", D(50)).lots(EURUSD, Costs(), D(1), risk) == D("0.24")
    assert Sizing("lot", D("0.7")).lots(EURUSD, Costs(), D(1), risk) == D("0.70")
    assert Sizing("risk", D(1)).lots(EURUSD, Costs(), D("-3.00"), risk) == 0


def test_a_lot_never_grows_by_rounding():
    rng = Random(9)
    for _ in range(3_000):
        pair = rng.choice((EURUSD, USDJPY, USDCAD))
        price = rng.randrange(90_000, 170_000)
        costs = Costs(D(rng.randrange(0, 800)) / 100)
        risk = Risk(rng.randrange(1, 2_000), price)
        balance = D(rng.randrange(1, 10**7)) / 100
        lots = Sizing("risk", D(1)).lots(pair, costs, balance, risk)
        assert lots % pair.lots.step == 0
        exact = risk.of_a_lot(pair, costs)
        assert Fraction(lots) * exact <= Fraction(balance) / 100
        assert (
            lots == pair.lots.most
            or Fraction(lots + pair.lots.step) * exact > Fraction(balance) / 100
        )


def test_the_largest_lot_is_a_limit():
    assert Sizing("risk", D(1)).lots(EURUSD, Costs(), D(10**9), Risk(10, 110_000)) == 100


@pytest.mark.parametrize(
    "lots, share, left, told",
    [
        ("0.48", Fraction(1, 2), "0.48", "0.24"),
        ("0.05", Fraction(1, 2), "0.05", "0.02"),  # 0.025 goes down.
        ("0.01", Fraction(1, 2), "0.01", "0"),  # Nothing can be closed.
        ("0.03", Fraction(9, 10), "0.03", "0.02"),
        ("0.10", Fraction(1, 2), "0.05", "0.05"),  # A share of the first size.
        ("0.10", Fraction(1, 2), "0.03", "0.03"),
    ],
)
def test_a_part_of_a_position(lots, share, left, told):
    assert Lots().part(D(lots), share, D(left)) == D(told)


def test_a_rest_below_the_smallest_lot_goes_with_the_part():
    lots = Lots(least=D("0.10"))
    assert lots.part(D("0.25"), Fraction(3, 4), D("0.25")) == D("0.25")  # 0.18 would leave 0.07.
    assert lots.part(D("0.25"), Fraction(1, 3), D("0.25")) == 0  # 0.08 is too small.
    assert lots.part(D("0.25"), Fraction(1, 2), D("0.25")) == D("0.12")


def test_commission_is_rounded_on_each_side():
    assert Costs().fee(D("0.48")) == D("1.68")
    assert Costs().fee(D("0.01")) == D("0.04")  # 0.035 goes to the even cent.
    assert Costs().fee(D("0.03")) == D("0.10")  # 0.105 goes to the even cent.
    assert Costs(D(0)).fee(D(5)) == 0


@pytest.mark.parametrize("wrong", [{"commission": D(-1)}, {"slippage": -1}])
def test_costs_never_pay(wrong):
    with pytest.raises(ValueError, match="backtest_negative_costs"):
        Costs(**wrong)


def test_a_week_of_swaps_is_seven_nights():
    assert sum(SWAP_NIGHTS) == 7
    assert SWAP_NIGHTS[2] == 3


def test_the_book_is_a_sum():
    rng, book = Random(2), Book(D("10000.00"))
    for trade in range(500):
        book.add(trade, trade, "exit", D("0.10"), 110_000, rounded(rng.randrange(-9_999, 9_999), 7))
    assert book.balance == D(10_000) + sum(row.amount for row in book.rows)
    assert book.rows[-1].balance == book.balance


def test_a_balance_is_whole_cents():
    with pytest.raises(ValueError, match="backtest_balance_not_in_cents"):
        Book(D("100.001"))
