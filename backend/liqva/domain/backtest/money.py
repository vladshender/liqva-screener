"""What a movement of a price is worth in USD: the contract, lots, costs and the book of an account.

Nothing here reads data or knows time zones. Money is `Decimal` in whole cents, and every movement is
rounded once, half to even. Prices are whole points as they are quoted, never turned.
"""

from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from typing import Literal, NamedTuple

ACCOUNT = "USD"
CONTRACT = 100_000  # Units of the first currency in one lot.
# Nights of a swap by the weekday of 17:00 New York, from Monday: Wednesday pays for the weekend.
SWAP_NIGHTS = (1, 1, 3, 1, 1, 0, 0)


def rounded(value: Fraction | int, over: int = 1) -> Decimal:
    """A sum of money to the cent, half to even, whatever the decimal context is."""
    top, bottom = value.numerator * 100, value.denominator * over
    if bottom < 0:
        top, bottom = -top, -bottom
    whole, rest = divmod(top, bottom)
    if 2 * rest > bottom or (2 * rest == bottom and whole % 2):
        whole += 1
    return Decimal(f"{whole}e-2")  # The constructor is exact; arithmetic would follow the context.


@dataclass(frozen=True)
class Lots:
    """Which sizes a position may have."""

    step: Decimal = Decimal("0.01")
    least: Decimal = Decimal("0.01")
    most: Decimal = Decimal(100)

    def __post_init__(self) -> None:
        if not 0 < self.step <= self.least <= self.most or (
            self.least % self.step or self.most % self.step
        ):
            raise ValueError("backtest_lot_rules")

    def whole(self, lots: Fraction | Decimal) -> Decimal:
        """Down to the step, and never more than the largest lot."""
        steps = Fraction(lots) / Fraction(self.step)
        return min(self.most, (steps.numerator // steps.denominator) * self.step)

    def part(self, lots: Decimal, share: Fraction, left: Decimal) -> Decimal:
        """How much of a position a partial close takes: a share of its first size.

        A part below the smallest lot cannot be closed at all; a rest below it goes with the part.
        """
        part = min(left, self.whole(Fraction(lots) * share))
        if part < self.least:
            return Decimal(0)
        return left if left - part < self.least else part


@dataclass(frozen=True)
class Pair:
    """A pair with USD on one side; the account can convert it by its own price."""

    symbol: str
    digits: int
    pip_points: int
    contract: int = CONTRACT
    lots: Lots = Lots()

    def __post_init__(self) -> None:
        if len(self.symbol) != 6 or ACCOUNT not in (self.symbol[:3], self.symbol[3:]):
            raise ValueError("backtest_pair_without_usd")
        if (self.contract * self.lots.step) % 1:
            raise ValueError("backtest_lot_rules")

    @property
    def quoted_in_usd(self) -> bool:
        return self.symbol[3:] == ACCOUNT

    def units(self, lots: Decimal) -> int:
        return int(lots * self.contract)

    def usd(self, points: Fraction | int, lots: Decimal, bid: int, ask: int) -> Decimal:
        """A result in points as money, by the prices of its own moment.

        A profit in another currency buys USD by Ask and a loss sells them by Bid: both ways are the
        worse ones for the account.
        """
        amount = points * self.units(lots)
        if self.quoted_in_usd:
            return rounded(amount, 10**self.digits)
        return rounded(amount, ask if amount > 0 else bid)

    def notional(self, lots: Decimal, price: int) -> Fraction:
        """The size of a position in USD."""
        units = self.units(lots)
        return Fraction(units * price, 10**self.digits) if self.quoted_in_usd else Fraction(units)


class Swap(NamedTuple):
    """Points of one night for a lot; what is received is above zero."""

    long: Decimal
    short: Decimal


@dataclass(frozen=True)
class Costs:
    commission: Decimal = Decimal("3.5")  # USD for a lot, on each side.
    slippage: int = 3  # Points against the account on every order that is not a limit.
    swap: Swap | None = None  # Unknown swaps are told as unknown, not as zero.

    def __post_init__(self) -> None:
        if self.commission < 0 or self.slippage < 0:
            raise ValueError("backtest_negative_costs")

    def fee(self, lots: Decimal) -> Decimal:
        """The commission of one side."""
        return rounded(Fraction(self.commission) * Fraction(lots))


@dataclass(frozen=True)
class Sizing:
    """How many lots: a percent of the balance or a sum at risk, or always the same lot."""

    kind: Literal["risk", "sum", "lot"] = "risk"
    value: Decimal = Decimal(1)

    def __post_init__(self) -> None:
        if self.value <= 0:
            raise ValueError("backtest_sizing")

    def lots(self, pair: Pair, costs: Costs, balance: Decimal, risk: "Risk") -> Decimal:
        """Rounded down; zero or less than the smallest lot means there is no trade."""
        if self.kind == "lot":
            return pair.lots.whole(self.value)
        money = Fraction(self.value)
        if self.kind == "risk":
            money = money * Fraction(balance) / 100
        return pair.lots.whole(money / risk.of_a_lot(pair, costs)) if money > 0 else Decimal(0)


class Risk(NamedTuple):
    """What is lost if a stop is filled exactly at its price: the prices and the commission."""

    points: int  # Between the two executions, above zero.
    bid: int  # At the stop: a loss in another currency is converted by it.

    def of_a_lot(self, pair: Pair, costs: Costs) -> Fraction:
        per = 10**pair.digits if pair.quoted_in_usd else self.bid
        return Fraction(self.points * pair.contract, per) + 2 * Fraction(costs.commission)

    def money(self, pair: Pair, costs: Costs, lots: Decimal) -> Decimal:
        """1R of a trade, rounded as its movements would be."""
        return 2 * costs.fee(lots) - pair.usd(-self.points, lots, self.bid, self.bid)


Kind = Literal["entry", "partial", "exit", "commission", "swap", "unknown"]


class Movement(NamedTuple):
    """One line of the book. An entry moves no money and is there with a zero."""

    time_us: int
    trade: int
    kind: Kind
    lots: Decimal
    price: int | None
    amount: Decimal
    balance: Decimal


@dataclass
class Book:
    """Every movement of an account, in their order; the balance is always their sum."""

    balance: Decimal
    rows: list[Movement] = field(default_factory=list)

    def __post_init__(self) -> None:
        if self.balance != self.balance.quantize(Decimal("0.01")):
            raise ValueError("backtest_balance_not_in_cents")

    def add(
        self,
        time_us: int,
        trade: int,
        kind: Kind,
        lots: Decimal,
        price: int | None,
        amount: Decimal = Decimal("0.00"),
    ) -> Decimal:
        self.balance += amount
        self.rows.append(Movement(time_us, trade, kind, lots, price, amount, self.balance))
        return amount
