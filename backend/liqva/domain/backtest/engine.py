"""Trades minute by minute: what happens first, at which price and until when.

One engine with two modes. `research` ends a trade as the research of a setup does, so both can be
compared; `account` ends it as an account could: a decision first, then the first price after it.
Whoever has the money is a desk: it says how many lots a trade gets, or why there is none.

The order of one minute:

1. nights that have passed; exits due at this opening, and stops the minute has opened beyond;
2. entries at the opening: market orders and waiting orders the minute has opened beyond;
3. inside the minute: stops, then orders met inside it, then parts of the profit and targets;
4. in `research`, the last price of a trade whose time is over;
5. a stop is moved by the closed minute and works from the next one.

Prices are turned as `orders` tells. What a closed trade frees inside a minute is free from the next.
"""

from bisect import bisect_left, bisect_right
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from fractions import Fraction
from typing import Literal, NamedTuple

from liqva.domain.backtest.money import Lots
from liqva.domain.backtest.orders import MARKET, Order, OrderKind, Quote
from liqva.domain.backtest.ways.base import Entry, Idea, Numbers, Seen, Take, Way
from liqva.domain.trade import MINUTE, REASONS, Limit, Minutes

Mode = Literal["research", "account"]
Moment = Literal["open", "inside", "close"]
ExitKind = Literal[
    "stop",
    "target",
    "partial",
    "time",
    "market_closed",
    "data_end",
    "account_stopped",
    "unknown",
]
# Why a signal did not become a trade, besides the reasons its plan has.
SKIPPED = {
    **REASONS,
    "levels": "Рівень входу не між стопом і ціллю",
    "before_close": "До закриття ринку лишалося менше, ніж потрібно на вихід",
    "expired": "Строк ордера минув",
    "market_closed": "Ринок закрився до виконання ордера",
    "stop_first": "Ціна дійшла до стопа раніше, ніж до ордера",
    "target_first": "Ціна дійшла до цілі раніше, ніж до ордера",
    "data_gap": "Пропуск даних, поки ордер чекав",
    "data_end": "Дані закінчилися, поки ордер чекав",
    "position_open": "Позиція вже відкрита",
    "lot_too_small": "Лот за цим ризиком менший за найменший",
    "margin": "Бракує вільних коштів за цього плеча",
    "account_stopped": "На рахунку не лишилося грошей, торгівлю зупинено",
    "run_failed": "Запуск зупинено раніше: позицію не вдалося закрити до закриття ринку",
}
# What is worth knowing about a trade before its result is believed.
MARKS = {
    "both": "Стоп і ціль в одній хвилині: зараховано стоп",
    "entry_minute": "Рівня торкнулися в хвилину входу за ордером: порядок невідомий",
    "gap": "Під час угоди або очікування був пропуск даних понад 5 хв",
    "data_end": "Закрито останньою відомою ціною: далі даних немає",
    "small_part": "Частина менша за найменший лот: на рівні нічого не закрито",
    "largest_lot": "Лот обмежено найбільшим дозволеним, ризик менший за заданий",
}


@dataclass(frozen=True)
class Rules:
    """The numbers of the mechanism; an account may change them, the order of events never."""

    mode: Mode = "account"
    slippage: int = 0  # Points, on every order that is not a limit or a target.
    through: int = 1  # How far a price must pass a limit order, points.
    close_buffer_us: int = 10 * MINUTE  # From the decision to leave to the closure of the market.

    def __post_init__(self) -> None:
        if self.slippage < 0 or self.through < 0 or self.close_buffer_us < 0:
            raise ValueError("backtest_rules")


@dataclass(frozen=True)
class Signal:
    """One entry of a setup. The levels are turned; a refused one has no trade and only a reason."""

    id: str
    decision_us: int
    stop: int = 0
    target: int = 0
    refused: str | None = None


class Evening(NamedTuple):
    """17:00 New York, and for how many nights a swap is paid then."""

    time_us: int
    nights: int


class Exit(NamedTuple):
    place: int
    time_us: int
    moment: Moment
    kind: ExitKind
    lots: Decimal
    quote: int | None  # Before the slippage; nothing if the end is unknown.
    price: int | None
    spread: int


@dataclass
class Trade:
    """A position from its entry to its last exit."""

    number: int
    signal: Signal
    order: OrderKind
    place: int
    time_us: int
    moment: Moment
    quote: int  # Before the slippage, by the side it entered by.
    price: int
    spread: int
    stop: int  # Where it is now; the first one is that of the signal.
    lots: Decimal
    left: Decimal
    best: int = 0  # The farthest price since the entry, for a way that moves its stop.
    takes: list[Take] = field(default_factory=list)  # Parts that are not closed yet.
    limit: Limit | None = None  # Only in `research`.
    due_us: int = 0  # Only in `account`: from when it is to be closed, and as what.
    due: ExitKind = "time"
    closure_us: int | None = None  # When the market closes; None if a trade is held through it.
    nights: int = 0
    swap_nights: int = 0
    marks: set[str] = field(default_factory=set)
    exits: list[Exit] = field(default_factory=list)

    @property
    def closed(self) -> bool:
        return not self.left

    @property
    def aim(self) -> int:
        """The nearest level that takes a profit."""
        return self.takes[0].level if self.takes else self.signal.target


@dataclass
class Waiting:
    """An order that is not filled yet."""

    signal: Signal
    order: Order
    until_us: int = 0  # Not of a market order: it is filled in the minute it comes.
    why: str = ""  # The reason when that moment comes.
    marks: set[str] = field(default_factory=set)


class Breach(NamedTuple):
    """An intraday trade that had no price to be closed at before the market closed."""

    trade: int
    closure_us: int


class Offer(NamedTuple):
    """A trade that could begin now."""

    quote: Quote
    moment: Moment
    price: int  # By the side it enters by, before the slippage.
    paid: int
    stop: int


class Desk:
    """Trades every signal with one lot: whoever wants to see the trades without an account.

    The engine calls it in the order of events. `trades` are those that hold a place now; one that
    was closed inside this minute still does.
    """

    def admit(self, offer: Offer, others: Sequence[Trade]) -> Decimal | str:
        """Lots of a trade, or the reason to skip it."""
        return Decimal(1)

    def part(self, trade: Trade, share: Fraction) -> Decimal:
        """Lots of a partial close; zero if they are too few to be closed."""
        return Lots().part(trade.lots, share, trade.left)

    def breakeven(self, trade: Trade, spread: int) -> int:
        """The price that returns the spread and the commission; here nobody takes one."""
        return trade.price

    def entered(self, trade: Trade) -> None:
        """A trade has begun."""

    def left(self, trade: Trade, done: Exit) -> None:
        """The whole trade or a part of it is closed."""

    def day(self, time_us: int, before: Quote | None, trades: Sequence[Trade]) -> None:
        """A minute is coming; `before` is the last one that was followed."""

    def evening(self, evening: Evening, before: Quote, trades: Sequence[Trade]) -> None:
        """Trades are held over 17:00 New York."""

    def opened(self, quote: Quote, trades: Sequence[Trade]) -> None:
        """Everything that happens at the opening has happened."""

    def worst(self, quote: Quote, trades: Sequence[Trade]) -> bool:
        """Stops and entries inside the minute are done, profits are not: is the money gone?"""
        return False

    def closed(self, quote: Quote, trades: Sequence[Trade]) -> None:
        """The minute is over."""


def order_by_decision(value: "Signal | Waiting") -> tuple[int, str]:
    """Of several entries at one moment: the earlier decision, then the name that never changes."""
    signal = value.signal if isinstance(value, Waiting) else value
    return signal.decision_us, signal.id


class Engine:
    """Follows signals through one or several pieces of known time, one after another."""

    def __init__(
        self,
        rules: Rules,
        desk: Desk,
        way: Way,
        numbers: Numbers,
        evenings: Sequence[Evening] = (),
    ) -> None:
        self.rules, self.desk, self.way, self.numbers = rules, desk, way, numbers
        self.evenings = evenings
        self.evening = 0  # The place of the first one that has not come yet.
        self.trades: list[Trade] = []
        self.open: list[Trade] = []
        self.waiting: list[Waiting] = []
        self.skipped: list[tuple[Signal, str]] = []
        self.failed: Breach | None = None
        self.before: Quote | None = None

    def run(self, minutes: Minutes, signals: Iterable[Signal], last: bool = True) -> None:
        """One piece of time. After the last one a trade may stay open; before it none does."""
        self.minutes = minutes
        self.long = minutes.sign > 0
        self.account = self.rules.mode == "account"
        times = minutes.times
        places: list[tuple[int, Signal, Order]] = []
        for signal in sorted(signals, key=order_by_decision):
            order = MARKET if signal.refused else self._order(signal)
            place = (
                minutes.entry(signal.decision_us)
                if order.kind == "market"
                else bisect_left(times, signal.decision_us)
            )
            if signal.refused is not None:
                self._skip(signal, signal.refused)
            elif place is None:
                self._skip(signal, "no_quote")
            elif place == len(times):
                self._skip(signal, "data_end")
            elif self.failed is not None:
                self._skip(signal, "run_failed")
            else:
                places.append((place, signal, order))
        places.sort(key=lambda item: item[0])  # Stable: equal places keep the order of decisions.
        self.gaps = {bisect_left(times, at) for at, kind in minutes.breaks if kind == "gap"}
        holes = [(bisect_left(times, at), at) for at, kind in minutes.breaks if kind != "gap"]
        self.holes = dict(reversed(holes))  # Of several at one place, the first is where data end.
        next_one, i = 0, 0
        while self.failed is None:
            if not self.open and not self.waiting:
                if next_one == len(places):
                    break
                i = places[next_one][0]
            if i == len(times):
                break
            first = next_one
            while next_one < len(places) and places[next_one][0] == i:
                next_one += 1
            self._minute(i, [item[1:] for item in places[first:next_one]])
            i += 1
        for _, signal, _ in places[next_one:]:
            self._skip(signal, "run_failed")
        self._finish(last)

    def _order(self, signal: Signal) -> Order:
        # The last minute that has closed by then: the close of a later one is the future.
        known = bisect_right(self.minutes.times, signal.decision_us - MINUTE) - 1
        close = self._quote(known).close if known >= 0 else None
        idea = Idea(signal.decision_us, signal.stop, signal.target, close)
        return self.way.order(idea, self.numbers)

    def _quote(self, i: int) -> Quote:
        bid, spread = self.minutes.bid, self.minutes.spreads[i]
        less = 0 if self.long else spread
        return Quote(
            i,
            self.minutes.times[i],
            bid.opens[i] - less,
            bid.highs[i] - less,
            bid.lows[i] - less,
            bid.closes[i] - less,
            spread,
        )

    def _skip(self, signal: Signal, reason: str) -> None:
        self.skipped.append((signal, reason))

    def _minute(self, i: int, come: Sequence[tuple[Signal, Order]]) -> None:
        quote = self._quote(i)
        market = [Waiting(*item) for item in come if item[1].kind == "market"]
        orders = [item for item in come if item[1].kind != "market"]
        self._place(item for item in orders if item[0].decision_us < quote.time_us)
        if i in self.holes and self.account:
            self._data_end(self.holes[i], goes_on=True)
        elif i in self.gaps or i in self.holes:
            self._silence()
        if self.failed is None:
            self._nights(quote)
            self.desk.day(quote.time_us, self.before, self.open)
            self._leave_at_open(quote)
        self._place(item for item in orders if item[0].decision_us >= quote.time_us)
        if self.failed is not None:
            for waiting in market:
                self._skip(waiting.signal, "run_failed")
            return
        self._enter_at_open(quote, market)
        self.desk.opened(quote, self.open)
        self._inside(quote)
        if not self.account:
            self._time_is_over(quote)
        self.desk.closed(quote, self.open)
        self.open = [trade for trade in self.open if not trade.closed]
        if self.way.stop is not None:
            self._move_stops(quote)
        self.before = quote

    # Before the opening.

    def _place(self, come: Iterable[tuple[Signal, Order]]) -> None:
        """Orders that wait: each is gone with its deadline or with the market."""
        for signal, order in come:
            if not signal.stop < order.level < signal.target:
                self._skip(signal, "levels")
                continue
            until, why = self.minutes.deadline(signal.decision_us), "expired"
            if order.expires_us is not None:
                until = min(until, order.expires_us)
            closure = self.minutes.hours.session_end(signal.decision_us)
            if self.account and not self.minutes.through_close:
                closure -= self.rules.close_buffer_us
            if closure < until:
                until, why = closure, "market_closed"
            self.waiting.append(Waiting(signal, order, until, why))

    def _silence(self) -> None:
        """Data were missing until this minute."""
        if self.account:
            for trade in self.open:
                trade.marks.add("gap")
            for waiting in self.waiting:
                waiting.marks.add("gap")
        else:
            # Nobody knows whether the price has met the order. A trade has its own limit for it.
            for waiting in self.waiting:
                self._skip(waiting.signal, "data_gap")
            self.waiting = []

    def _data_end(self, known_us: int, goes_on: bool) -> None:
        """Nothing is loaded from a moment; if data go on later, nothing is held until then."""
        for trade in self.open:
            if trade.closure_us is not None and trade.closure_us <= known_us:
                self.failed = Breach(trade.number, trade.closure_us)
                return
        for waiting in self.waiting:
            self._skip(waiting.signal, waiting.why if waiting.until_us <= known_us else "data_end")
        self.waiting = []
        if goes_on and self.before is not None:
            for trade in self.open:
                trade.marks.add("data_end")
                self._leave(trade, self.before, "close", "data_end", self.before.close)
            self.open = []
            self.desk.closed(self.before, self.open)

    def _nights(self, quote: Quote) -> None:
        evenings = self.evenings
        while self.evening < len(evenings) and evenings[self.evening].time_us <= quote.time_us:
            now = evenings[self.evening]
            for trade in self.open:
                trade.nights += 1
                trade.swap_nights += now.nights
            if self.open:
                assert self.before is not None
                self.desk.evening(now, self.before, self.open)
            self.evening += 1

    # At the opening.

    def _leave_at_open(self, quote: Quote) -> None:
        for trade in self.open:
            if self.account and quote.time_us >= trade.due_us:
                if trade.closure_us is not None and quote.time_us >= trade.closure_us:
                    self.failed = Breach(trade.number, trade.closure_us)
                    break
                self._leave(trade, quote, "open", trade.due, quote.open)
            elif quote.open <= trade.stop:
                self._stopped(trade, quote, "open", quote.open)
        self.open = [trade for trade in self.open if not trade.closed]

    def _enter_at_open(self, quote: Quote, ready: list[Waiting]) -> None:
        """Market orders of this minute and orders it has opened beyond, by their decisions."""
        rest = []
        for waiting in self.waiting:
            signal = waiting.signal
            if quote.time_us + MINUTE > waiting.until_us:
                self._skip(signal, waiting.why)
            elif quote.open <= signal.stop:
                self._skip(signal, "stop_first")
            elif quote.open >= signal.target:
                self._skip(signal, "target_first")
            elif waiting.order.at_open(quote, self.rules.through) is not None:
                ready.append(waiting)
            else:
                rest.append(waiting)
        self.waiting = rest
        for waiting in sorted(ready, key=order_by_decision):
            price = waiting.order.at_open(quote, self.rules.through)
            assert price is not None
            self._enter(waiting, quote, "open", price)

    def _enter(self, waiting: Waiting, quote: Quote, moment: Moment, price: int) -> Trade | None:
        """A trade at a price of the side it enters by, or one more signal that was skipped."""
        signal, minutes = waiting.signal, self.minutes
        # As in research, a trade is measured by Bid: that is the lower side of a long one.
        bid = price - quote.spread if self.long else price
        closure = None
        if not minutes.through_close:
            closure = minutes.hours.session_end(quote.time_us)
        kind = waiting.order.kind
        paid = price if kind == "limit" else price + self.rules.slippage
        reason: Decimal | str
        if bid <= signal.stop:
            reason = "past_stop"
        elif bid >= signal.target:
            reason = "past_target"
        elif bid - signal.stop <= quote.spread:
            reason = "spread"
        elif (
            self.account
            and closure is not None
            and quote.time_us >= closure - self.rules.close_buffer_us
        ):
            reason = "before_close"
        else:
            offer = Offer(quote, moment, price, paid, signal.stop)
            reason = self.desk.admit(offer, self.open)
        if isinstance(reason, str):
            self._skip(signal, reason)
            return None
        trade = Trade(
            len(self.trades) + 1,
            signal,
            kind,
            quote.place,
            quote.time_us,
            moment,
            price,
            paid,
            quote.spread,
            signal.stop,
            reason,
            reason,
            marks=waiting.marks,
        )
        if self.account:
            trade.closure_us, trade.due_us = closure, minutes.deadline(signal.decision_us)
            if closure is not None and closure - self.rules.close_buffer_us < trade.due_us:
                trade.due_us, trade.due = closure - self.rules.close_buffer_us, "market_closed"
        else:
            trade.limit = minutes.limit(signal.decision_us, quote.place)
        trade.takes, trade.best = self._takes(trade), price - quote.spread
        self.trades.append(trade)
        self.open.append(trade)
        self.desk.entered(trade)
        return trade

    def _takes(self, trade: Trade) -> list[Take]:
        """The parts a way wants to close, from the nearest; they lie before the target."""
        signal = trade.signal
        takes = self.way.takes(Entry(trade.price, signal.stop, signal.target), self.numbers)
        edges = [trade.price, *(take.level for take in takes), signal.target]
        if takes and (
            any(b <= a for a, b in zip(edges, edges[1:]))
            or any(take.share <= 0 for take in takes)
            or sum(take.share for take in takes) > 1
        ):
            raise ValueError("backtest_way_takes")
        return list(takes)

    # Inside the minute.

    def _inside(self, quote: Quote) -> None:
        for trade in self.open:
            if quote.low <= trade.stop:
                self._stopped(trade, quote, "inside", trade.stop)
        rest = []
        for waiting in sorted(self.waiting, key=order_by_decision):
            price = waiting.order.inside(quote, self.rules.through)
            if price is not None:
                entered = self._enter(waiting, quote, "inside", price)
                if entered is not None:
                    self._entry_minute(entered, quote)
            elif quote.low <= waiting.signal.stop:
                self._skip(waiting.signal, "stop_first")
            elif quote.high >= waiting.signal.target:
                self._skip(waiting.signal, "target_first")
            else:
                rest.append(waiting)
        self.waiting = rest
        if self.desk.worst(quote, self.open):
            self._stop_trading(quote)
            return
        for trade in self.open:
            # In the minute of a limit order a level may have been met before the entry.
            if not trade.closed and not self._met_unseen(trade, quote):
                self._take_profit(trade, quote)

    def _stop_trading(self, quote: Quote) -> None:
        """Everything is closed at the worst price of the minute that took the last money."""
        for trade in self.open:
            if not trade.closed:
                self._leave(trade, quote, "inside", "account_stopped", quote.low)
        for waiting in self.waiting:
            self._skip(waiting.signal, "account_stopped")
        self.waiting = []

    @staticmethod
    def _met_unseen(trade: Trade, quote: Quote) -> bool:
        """Whether the high of this minute may be older than the trade."""
        return trade.order == "limit" and trade.moment == "inside" and trade.place == quote.place

    def _take_profit(self, trade: Trade, quote: Quote) -> None:
        while trade.takes and quote.high >= trade.takes[0].level:
            take = trade.takes.pop(0)
            lots = self.desk.part(trade, take.share)
            if lots:
                self._leave(trade, quote, "inside", "partial", take.level, lots)
            else:
                trade.marks.add("small_part")
            if trade.closed:
                return
        if quote.high >= trade.signal.target:
            self._leave(trade, quote, "inside", "target", trade.signal.target)

    def _entry_minute(self, trade: Trade, quote: Quote) -> None:
        """An order was filled inside this minute, so what came before it is not known."""
        if quote.low <= trade.stop:
            trade.marks.add("entry_minute")
            self._stopped(trade, quote, "inside", trade.stop)
        elif trade.order == "limit" and quote.high >= trade.aim:
            trade.marks.add("entry_minute")

    def _stopped(self, trade: Trade, quote: Quote, moment: Moment, price: int) -> None:
        if quote.high >= trade.aim:
            trade.marks.add("both")
        self._leave(trade, quote, moment, "stop", price)

    def _leave(
        self,
        trade: Trade,
        quote: Quote,
        moment: Moment,
        kind: ExitKind,
        price: int | None,
        lots: Decimal | None = None,
    ) -> None:
        """The whole rest is closed, or only some lots of it."""
        paid = price
        if price is not None and kind not in ("target", "partial"):
            paid = price - self.rules.slippage
        lots = trade.left if lots is None else lots
        done = Exit(quote.place, quote.time_us, moment, kind, lots, price, paid, quote.spread)
        trade.left -= lots
        trade.exits.append(done)
        self.desk.left(trade, done)

    def _move_stops(self, quote: Quote) -> None:
        """By what is known when the minute has closed; a stop never moves away from the target."""
        assert self.way.stop is not None
        for trade in self.open:
            high = quote.close if self._met_unseen(trade, quote) else quote.high
            trade.best = max(trade.best, high)
            entry = Entry(trade.price, trade.signal.stop, trade.signal.target)
            breakeven = self.desk.breakeven(trade, quote.spread)
            seen = Seen(entry, trade.stop, trade.best, quote.close, breakeven)
            wanted = self.way.stop(seen, self.numbers)
            if wanted is not None:
                trade.stop = max(trade.stop, wanted)

    def _time_is_over(self, quote: Quote) -> None:
        """The last minute of a trade by the rules of research, which look at its last price."""
        for trade in self.open:
            limit = trade.limit
            if trade.closed or limit is None or quote.place < limit.place - 1:
                continue
            known = limit.end != "unknown"
            self._leave(trade, quote, "close", limit.end, quote.close if known else None)

    # After the last minute.

    def _finish(self, last: bool) -> None:
        """What is still open or waiting when a piece of known time is over."""
        if self.failed is None:
            known = self.holes.get(len(self.minutes.times), self.minutes.end_us)
            self._data_end(known, goes_on=not last)
        if self.failed is not None:
            for waiting in self.waiting:
                self._skip(waiting.signal, "run_failed")
            self.waiting = []
