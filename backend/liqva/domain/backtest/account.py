"""One account in USD: how large a trade is, whether it can be paid for, and what it has brought.

The engine tells what happened and in which order; here it becomes money. Every minute of an open
trade is valued along the worst way its prices allow: the highest value first, then the lowest.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction

from liqva.domain.backtest.engine import Desk, Evening, Exit, Offer, Trade
from liqva.domain.backtest.money import Book, Costs, Kind, Pair, Risk, Sizing, rounded
from liqva.domain.backtest.orders import Quote
from liqva.domain.backtest.valuation import Day, Days, Drawdown

ZERO = Decimal("0.00")


@dataclass(frozen=True)
class Terms:
    """What an account is allowed and what it pays."""

    balance: Decimal
    sizing: Sizing
    costs: Costs
    places: int | None = 1  # Trades at once; None for as many as there are signals.
    leverage: int | None = 100  # None if a position needs no money of its own.

    def __post_init__(self) -> None:
        if self.balance <= 0 or any(n is not None and n < 1 for n in (self.places, self.leverage)):
            raise ValueError("backtest_terms")


@dataclass
class Money:
    """What one trade has cost and brought. The spread and the slippage are inside its prices."""

    risk: Decimal  # 1R: the loss if the stop is filled exactly at its price.
    net: Decimal = ZERO  # Every movement of the book for this trade.
    commission: Decimal = ZERO
    swap: Decimal = ZERO
    spread: Decimal = ZERO
    slippage: Decimal = ZERO


@dataclass
class Account(Desk):
    pair: Pair
    terms: Terms
    long: bool
    start_us: int
    days_from: Sequence[int] = ()  # The moments a day of this account begins at.
    money: dict[int, Money] = field(default_factory=dict)
    curve: list[tuple[int, Decimal]] = field(default_factory=list)  # The balance after each event.
    stopped_us: int | None = None

    def __post_init__(self) -> None:
        value = self.terms.balance
        self.book = Book(value)
        self.known = value  # The balance when the minute has opened.
        self.by_balance = Drawdown(value, self.start_us)
        self.by_value = Drawdown(value, self.start_us)
        self.days = Days(self.days_from, Day(self.start_us, value, value))
        self.curve.append((self.start_us, value))
        self.moved = 0  # How many lines the book had when the account was last valued.

    # Prices of a trade are turned; money needs them as they were quoted.

    def _sides(self, leaving: int, spread: int) -> tuple[int, int]:
        """Bid and Ask, if a trade would leave at a price."""
        return (leaving, leaving + spread) if self.long else (-leaving - spread, -leaving)

    def _worth(self, trade: Trade, price: int, spread: int) -> Decimal:
        """What the open part of a trade would bring at a price, without a commission."""
        return self.pair.usd(price - trade.price, trade.left, *self._sides(price, spread))

    def worth(self, trade: Trade, quote: Quote) -> Decimal:
        """An open trade by the last price of a minute; leaving would cost a commission more."""
        return self._worth(trade, quote.close, quote.spread)

    def _value(self, trades: Sequence[Trade], price: int, spread: int) -> Decimal:
        return sum((self._worth(t, price, spread) for t in trades if t.left), self.book.balance)

    # Whether there is a trade, and how large.

    def admit(self, offer: Offer, others: Sequence[Trade]) -> Decimal | str:
        quote, terms = offer.quote, self.terms
        # What was closed inside this minute is not known to be there yet; a loss already counts.
        balance = (
            min(self.known, self.book.balance) if offer.moment == "inside" else self.book.balance
        )
        if self.stopped_us is not None or balance <= 0:
            return "account_stopped"
        if terms.places is not None and len(others) >= terms.places:
            return "position_open"
        risk = self._risk(offer.price, offer.stop, quote.spread)
        lots = terms.sizing.lots(self.pair, terms.costs, balance, risk)
        if lots < self.pair.lots.least:
            return "lot_too_small"
        if terms.leverage is not None:
            now = quote.open if offer.moment == "open" else quote.low
            floating = (self._worth(trade, now, quote.spread) for trade in others if trade.left)
            free = balance + sum(floating, ZERO) - sum(map(self._margin, others), ZERO)
            if self._deposit(lots, offer.paid) + terms.costs.fee(lots) > free:
                return "margin"
        return lots

    def _risk(self, price: int, stop: int, spread: int) -> Risk:
        """By the prices of the entry and of the stop; the slippage is not a part of it."""
        return Risk(price - stop, self._sides(stop, spread)[0])

    def _deposit(self, lots: Decimal, price: int) -> Decimal:
        """The money of the account a position holds while it is open."""
        leverage = self.terms.leverage
        return ZERO if leverage is None else rounded(self.pair.notional(lots, abs(price)), leverage)

    def _margin(self, trade: Trade) -> Decimal:
        # One closed inside this minute still holds what it held.
        return self._deposit(trade.left or trade.exits[-1].lots, trade.price)

    def part(self, trade: Trade, share: Fraction) -> Decimal:
        return self.pair.lots.part(trade.lots, share, trade.left)

    def breakeven(self, trade: Trade, spread: int) -> int:
        """The nearest price that brings nothing and costs nothing, to the cent."""
        fees = 2 * self.terms.costs.fee(trade.left)
        per_lot = 2 * Fraction(self.terms.costs.commission) / self.pair.contract
        scale = 10**self.pair.digits if self.pair.quoted_in_usd else abs(trade.price)
        price = trade.price + int(per_lot * scale) - 2
        while self._worth(trade, price, spread) < fees:
            price += 1
        return price

    # What has happened.

    def _event(self, time_us: int) -> None:
        self.curve.append((time_us, self.book.balance))
        self.by_balance.add(time_us, self.book.balance)

    def _fee(self, trade: Trade, time_us: int, lots: Decimal) -> None:
        money = self.money[trade.number]
        fee = -self.terms.costs.fee(lots)
        money.net += self.book.add(time_us, trade.number, "commission", lots, None, fee)
        money.commission -= fee

    def _lost(self, points: int, lots: Decimal, leaving: int, spread: int) -> Decimal:
        """What a spread or a slippage has taken; the prices of a trade have it already."""
        return -self.pair.usd(-points, lots, *self._sides(leaving, spread))

    def entered(self, trade: Trade) -> None:
        leaving, lots = trade.price - trade.spread, trade.lots
        risk = self._risk(trade.quote, trade.signal.stop, trade.spread)
        money = Money(risk.money(self.pair, self.terms.costs, lots))
        self.money[trade.number] = money
        self.book.add(trade.time_us, trade.number, "entry", lots, abs(trade.price))
        self._fee(trade, trade.time_us, lots)
        if self.long:
            money.spread += self._lost(trade.spread, lots, leaving, trade.spread)
        money.slippage += self._lost(trade.price - trade.quote, lots, leaving, trade.spread)
        if lots == self.pair.lots.most and self.terms.sizing.kind != "lot":
            trade.marks.add("largest_lot")
        self._event(trade.time_us)

    def left(self, trade: Trade, done: Exit) -> None:
        money, lots = self.money[trade.number], done.lots
        if done.price is None or done.quote is None:
            self.book.add(done.time_us, trade.number, "unknown", lots, None)
            return
        kind: Kind = "partial" if trade.left else "exit"
        brought = self.pair.usd(
            done.price - trade.price, lots, *self._sides(done.price, done.spread)
        )
        money.net += self.book.add(done.time_us, trade.number, kind, lots, abs(done.price), brought)
        self._fee(trade, done.time_us, lots)
        if not self.long:
            money.spread += self._lost(done.spread, lots, done.price, done.spread)
        money.slippage += self._lost(done.quote - done.price, lots, done.price, done.spread)
        self._event(done.time_us)

    def evening(self, evening: Evening, before: Quote, trades: Sequence[Trade]) -> None:
        self.day(evening.time_us, before, trades)
        swap = self.terms.costs.swap
        if swap is None or not evening.nights:
            return
        points = Fraction(swap.long if self.long else swap.short) * evening.nights
        for trade in trades:
            amount = self.pair.usd(points, trade.left, *self._sides(before.close, before.spread))
            money = self.money[trade.number]
            money.net += self.book.add(
                evening.time_us, trade.number, "swap", trade.left, None, amount
            )
            money.swap += amount
            self._event(evening.time_us)
        self._valued(evening.time_us, self._value(trades, before.close, before.spread))

    # What the account is worth, minute by minute.

    def _valued(self, time_us: int, value: Decimal) -> None:
        self.by_value.add(time_us, value)
        self.days.add(value)
        self.moved = len(self.book.rows)

    def day(self, time_us: int, before: Quote | None, trades: Sequence[Trade]) -> None:
        if time_us >= self.days.next_us:
            value = self.book.balance
            if before is not None and trades:
                value = self._value(trades, before.close, before.spread)
            self.days.begin(time_us, value)

    def opened(self, quote: Quote, trades: Sequence[Trade]) -> None:
        self.known = self.book.balance
        self._high(quote, trades)

    def _high(self, quote: Quote, trades: Sequence[Trade]) -> None:
        """The best price of the minute, but no farther than where a profit would be taken."""
        value = self.book.balance
        for trade in trades:
            if trade.left:
                value += self._worth(trade, min(quote.high, trade.aim), quote.spread)
        self._valued(quote.time_us, value)

    def worst(self, quote: Quote, trades: Sequence[Trade]) -> bool:
        if any(trade.place == quote.place and trade.moment == "inside" for trade in trades):
            self._high(quote, trades)
        value = self._value(trades, quote.low, quote.spread)
        self._valued(quote.time_us, value)
        if value <= 0 and self.stopped_us is None:
            self.stopped_us = quote.time_us
        return self.stopped_us is not None

    def closed(self, quote: Quote, trades: Sequence[Trade]) -> None:
        if self.moved == len(self.book.rows):
            return
        self._high(quote, trades)
        for price in (quote.low, quote.close):
            self._valued(quote.time_us, self._value(trades, price, quote.spread))
