"""Slow, literal reading of the rules of a backtest, from candles to the cent. No production imports.

Prices are as they were quoted, so every rule is written out for a long and for a short trade. It
walks through every minute of the calendar, also through those where nothing can happen.
"""

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from fractions import Fraction
from zoneinfo import ZoneInfo

MIN = 60_000_000
HOUR = 60 * MIN
NEW_YORK = ZoneInfo("America/New_York")
CENT = Decimal("0.01")
NIGHTS = {"Mon": 1, "Tue": 1, "Wed": 3, "Thu": 1, "Fri": 1, "Sat": 0, "Sun": 0}


def moment(value):
    return datetime.fromtimestamp(value // 1_000_000, timezone.utc)


class Calendar:
    """The market is open from Sunday to Friday, 17:00 New York; two holidays; a server's Monday."""

    def __init__(self, server="Europe/Athens"):
        self.server, self.hours = ZoneInfo(server), {}

    def trades(self, at):
        hour = at // HOUR
        if hour not in self.hours:
            local = moment(at).astimezone(NEW_YORK)
            day = local.date() + timedelta(days=local.hour >= 17)  # The day that ends at 17:00.
            is_open = day.weekday() < 5 and (day.month, day.day) not in ((12, 25), (1, 1))
            if day.weekday() == 0:
                is_open = is_open and moment(at).astimezone(self.server).date() >= day
            self.hours[hour] = is_open
        return self.hours[hour]

    def closes(self, at):
        """The end of the trading that goes on at a moment, or of the next one."""
        hour = at // HOUR * HOUR
        while not self.trades(hour):
            hour += HOUR
        while self.trades(hour):
            hour += HOUR
        return hour

    def deadline(self, decision, candles, step):
        """The end of the last of so many candles that begin at or after the decision."""
        start = -(-decision // step) * step
        while True:
            if self.trades(start):
                candles -= 1
                if not candles:
                    return start + step
            start += step


def cents(value):
    """A fraction to the cent, half to even."""
    with localcontext() as context:
        context.prec = 80
        exact = Decimal(value.numerator) / Decimal(value.denominator)
        return exact.quantize(CENT, rounding=ROUND_HALF_EVEN)


@dataclass
class World:
    """Everything that is given."""

    long: bool
    digits: int
    usd_first: bool  # USDJPY and not EURUSD.
    pieces: list  # Start and end.
    quotes: dict  # Minute -> open, high, low, close of Bid and the spread.
    holes: list  # Start and end of what is not loaded.
    signals: list  # Name, decision, stop, target, reason of a refusal.
    candles: int
    step: int
    through_close: bool
    way: dict
    research: bool = False
    slippage: int = 0
    through: int = 1
    buffer: int = 10 * MIN
    balance: Decimal = Decimal(10_000)
    sizing: tuple = ("risk", Decimal(1))
    places: int = 1
    leverage: int = 100
    commission: Decimal = Decimal("3.5")
    swap: tuple | None = None  # Points of a night for Long and for Short.
    least: Decimal = CENT
    most: Decimal = Decimal(100)
    contract: int = 100_000


@dataclass
class Position:
    number: int
    name: str
    order: str
    minute: int
    inside: bool
    asked: int  # The price of the entry before the slippage.
    paid: int
    spread: int
    stop: int
    target: int
    lots: Decimal
    left: Decimal
    first_stop: int
    due: int = 0
    why: str = ""
    closes: int | None = None
    parts: list = field(default_factory=list)  # Level and share.
    best: int = 0
    marks: set = field(default_factory=set)
    exits: list = field(default_factory=list)
    nights: int = 0
    swap_nights: int = 0
    risk: Decimal = Decimal(0)


@dataclass
class Resting:
    name: str
    decision: int
    stop: int
    target: int
    kind: str
    level: int
    until: int
    why: str
    marks: set = field(default_factory=set)


class Backtest:
    def __init__(self, world, calendar=None):
        self.w, self.calendar = world, calendar or Calendar()
        self.positions, self.done, self.resting = [], [], []
        self.reasons, self.book = {}, []
        self.balance = Decimal(world.balance)
        self.values, self.balances = [], []  # In the order they were seen.
        self.days = [[world.pieces[0][0], self.balance, self.balance]]
        self.stopped = self.failed = None
        self.number = 0
        self.changed = False
        self.seen = world.pieces[0][0]  # The last minute with a price.
        self.see_balance(world.pieces[0][0])
        self.values.append((world.pieces[0][0], self.balance))

    # Prices of one side.

    def leave_prices(self, minute):
        """Open, worst, best and close of the side a trade is closed by."""
        opening, high, low, close, spread = self.w.quotes[minute]
        if self.w.long:  # Sold by Bid.
            return opening, low, high, close
        return opening + spread, high + spread, low + spread, close + spread  # Bought by Ask.

    def enter_prices(self, minute):
        """Open, cheapest and dearest of the side a trade is entered by, for its own direction."""
        opening, high, low, _, spread = self.w.quotes[minute]
        if self.w.long:  # Bought by Ask.
            return opening + spread, low + spread, high + spread
        return opening, high, low  # Sold by Bid: the best price for it is the high.

    def at_or_beyond_stop(self, price, stop):
        return price <= stop if self.w.long else price >= stop

    def at_or_beyond_target(self, price, target):
        return price >= target if self.w.long else price <= target

    def worse(self, price):
        """An order that is not a limit is filled a slippage worse; here for an exit."""
        return price - self.w.slippage if self.w.long else price + self.w.slippage

    def gain(self, position, price):
        return price - position.paid if self.w.long else position.paid - price

    # Money.

    def usd(self, points, lots, price_of_leaving, spread):
        """Of a result in points at a price of the leaving side."""
        units = lots * self.w.contract
        assert units == int(units)
        amount = Fraction(points) * int(units)
        if not self.w.usd_first:
            return cents(amount / 10**self.w.digits)
        # In yen: USD are bought by Ask, and a loss is paid by selling USD by Bid.
        bid = price_of_leaving if self.w.long else price_of_leaving - spread
        return cents(amount / (bid + spread if amount > 0 else bid))

    def fee(self, lots):
        return cents(Fraction(self.w.commission) * Fraction(lots))

    def move(self, at, number, kind, amount):
        self.balance += amount
        self.book.append((at, number, kind, amount))
        self.changed = True

    def see_balance(self, at):
        self.balances.append((at, self.balance))

    def worth(self, position, price, spread):
        return self.usd(self.gain(position, price), position.left, price, spread)

    def see_value(self, at, price_of, spread):
        value = self.balance + sum(
            (self.worth(p, price_of(p), spread) for p in self.positions if p.left), Decimal(0)
        )
        self.values.append((at, value))
        self.days[-1][2] = min(self.days[-1][2], value)
        self.changed = False
        return value

    def aim(self, position):
        return position.parts[0][0] if position.parts else position.target

    def see_best(self, minute):
        """No farther than the level where the next profit is taken."""
        _, _, best, _ = self.leave_prices(minute)

        def price(position):
            aim = self.aim(position)
            return min(best, aim) if self.w.long else max(best, aim)

        self.see_value(minute, price, self.w.quotes[minute][4])

    def see(self, minute, which):
        price = self.leave_prices(minute)[which]
        return self.see_value(minute, lambda _: price, self.w.quotes[minute][4])

    # A trade.

    def lots_of(self, asked, stop, spread, balance):
        kind, value = self.w.sizing
        if kind == "lot":
            return min(value, self.w.most)
        money = Fraction(value) if kind == "sum" else Fraction(balance) * Fraction(value) / 100
        # The loss of one lot if the stop is filled at its price; for a short one the stop is an Ask.
        loss = Fraction(abs(asked - stop) * self.w.contract)
        loss /= (stop if self.w.long else stop - spread) if self.w.usd_first else 10**self.w.digits
        loss += 2 * Fraction(self.w.commission)
        steps = money / loss / Fraction(CENT)
        return min(CENT * (steps.numerator // steps.denominator), self.w.most)

    def deposit(self, lots, price):
        units = Fraction(lots) * self.w.contract
        size = units if self.w.usd_first else units * price / 10**self.w.digits
        return cents(size / self.w.leverage)

    def enter(self, order, minute, inside, asked):
        """A trade, or the reason why there is none."""
        w = self.w
        name, decision, stop, target = order.name, order.decision, order.stop, order.target
        spread = w.quotes[minute][4]
        bid = asked - spread if w.long else asked
        if self.at_or_beyond_stop(bid, stop):
            self.reasons[name] = "past_stop"
            return None
        if self.at_or_beyond_target(bid, target):
            self.reasons[name] = "past_target"
            return None
        if abs(bid - stop) <= spread:
            self.reasons[name] = "spread"
            return None
        closes = None if w.through_close else self.calendar.closes(minute)
        if not w.research and closes is not None and minute >= closes - w.buffer:
            self.reasons[name] = "before_close"
            return None
        slip = 0 if order.kind == "limit" else w.slippage
        paid = asked + slip if w.long else asked - slip
        lots = Decimal(1)
        if not w.research:
            balance = min(self.balance, self.at_opening) if inside else self.balance
            if self.stopped is not None or balance <= 0:
                self.reasons[name] = "account_stopped"
                return None
            if len(self.positions) >= w.places:
                self.reasons[name] = "position_open"
                return None
            lots = self.lots_of(asked, stop, spread, balance)
            if lots < w.least:
                self.reasons[name] = "lot_too_small"
                return None
            now = self.leave_prices(minute)[1 if inside else 0]
            free = balance
            for other in self.positions:
                if other.left:
                    free += self.worth(other, now, spread)
                free -= self.deposit(other.left or other.exits[-1][3], other.paid)
            if self.deposit(lots, paid) + self.fee(lots) > free:
                self.reasons[name] = "margin"
                return None
        self.number += 1
        position = Position(
            self.number, name, order.kind, minute, inside, asked, paid, spread, stop, target,
            lots, lots, stop, marks=order.marks,
        )  # fmt: skip
        position.best = asked - spread if w.long else asked + spread
        position.closes = closes
        position.due = self.calendar.deadline(decision, w.candles, w.step)
        position.why = "time"
        early = None if closes is None else closes - (0 if w.research else w.buffer)
        if early is not None and early < position.due:
            position.due, position.why = early, "market_closed"
        self.parts_of(position)
        self.positions.append(position)
        self.done.append(position)
        if not w.research:
            loss = self.usd(-abs(asked - stop), lots, stop, spread)
            position.risk = 2 * self.fee(lots) - loss
            self.move(minute, position.number, "entry", Decimal(0))
            self.move(minute, position.number, "commission", -self.fee(lots))
            if lots == w.most and w.sizing[0] != "lot":
                position.marks.add("largest_lot")
            self.see_balance(minute)
        return position

    def parts_of(self, position):
        """The way of the tests: a share of the lots at so many tenths of the risk."""
        way, risk = self.w.way, abs(position.paid - position.stop)
        last, whole = 0, self.gain(position, position.target)  # Below zero after a large slippage.
        for name in ("first", "second"):
            share = way.get(f"{name}_percent")
            if share:
                far = risk * way[f"{name}_tenths"] // 10
                if last < far < whole:
                    level = position.paid + far if self.w.long else position.paid - far
                    position.parts.append((level, share))
                    last = far

    def leave(self, position, minute, kind, price, lots=None, exact=False):
        """`price` is before the slippage; nothing if the end is not known."""
        lots = position.left if lots is None else lots
        spread = self.w.quotes[minute][4]
        paid = price if exact or price is None else self.worse(price)
        position.left -= lots
        position.exits.append((minute, kind, paid, lots))
        if self.w.research:
            return
        amount = self.usd(self.gain(position, paid), lots, paid, spread)
        name = "exit" if not position.left else "partial"
        self.move(minute, position.number, name, amount)
        self.move(minute, position.number, "commission", -self.fee(lots))
        self.see_balance(minute)

    def stop_out(self, position, minute, price):
        if self.at_or_beyond_target(self.leave_prices(minute)[2], self.aim(position)):
            position.marks.add("both")
        self.leave(position, minute, "stop", price)

    # The course of time.

    def run(self):
        for number, (start, end) in enumerate(self.w.pieces, 1):
            waiting = sorted(
                (s for s in self.w.signals if self.piece(s[1]) == number), key=self.key
            )
            before = hole = None
            gap, missing = False, 0
            for minute in range(start, end, MIN):
                if not self.calendar.trades(minute):
                    missing = 0
                    continue
                if any(first <= minute < to for first, to in self.w.holes):
                    hole = minute if hole is None else hole
                    missing = 0
                    continue
                if minute not in self.w.quotes:
                    missing += 1
                    gap = gap or missing > 5
                    continue
                missing = 0
                fresh = [s for s in waiting if s[1] <= minute]
                waiting = waiting[len(fresh) :]
                self.minute(minute, before, fresh, gap, hole)
                before, gap, hole = minute, False, None
            last = number == len(self.w.pieces)
            self.finish(end if hole is None else hole, before, waiting, last)
        return self

    def piece(self, decision):
        return sum(start <= decision for start, _ in self.w.pieces)

    @staticmethod
    def key(signal):
        return signal[1], signal[0]

    def order(self, signal, before):
        """What the way of the tests asks for, from the last price known at the decision."""
        name, decision, stop, target, refused = signal
        if refused is not None:
            self.reasons[name] = refused
            return None
        way = self.w.way
        kind = ("market", "limit", "stop")[way.get("order", 0)]
        if before is not None and before + MIN > decision:
            # Decided inside this minute, which has not closed yet: an earlier one is the last known.
            start = max(first for first, _ in self.w.pieces if first <= decision)
            earlier = range(before - MIN, start - 1, -MIN)
            before = next((minute for minute in earlier if minute in self.w.quotes), None)
        if before is None:
            kind = "market"
        order = Resting(name, decision, stop, target, kind, 0, 0, "")
        if kind == "market":
            return order
        close = self.leave_prices(before)[3]
        up = way["away"] if (kind == "stop") == self.w.long else -way["away"]
        order.level = close + up
        order.until, order.why = (
            self.calendar.deadline(decision, self.w.candles, self.w.step),
            "expired",
        )
        if way.get("minutes") is not None:
            order.until = min(order.until, decision + way["minutes"] * MIN)
        closes = self.calendar.closes(decision)
        if not self.w.research and not self.w.through_close:
            closes -= self.w.buffer
        if closes < order.until:
            order.until, order.why = closes, "market_closed"
        return order

    def minute(self, minute, before, fresh, gap, hole):
        w = self.w
        orders = [order for order in (self.order(s, before) for s in fresh) if order is not None]
        if self.failed is not None:
            for order in orders:
                late = order.kind == "market" and not self.in_time(order, minute)
                self.reasons[order.name] = "no_quote" if late else "run_failed"
            return
        market = []
        for order in orders:
            if order.kind != "market":
                low, high = sorted((order.stop, order.target))
                if low < order.level < high:
                    self.resting.append(order)
                else:
                    self.reasons[order.name] = "levels"
            elif self.in_time(order, minute):
                market.append(order)
            else:
                self.reasons[order.name] = "no_quote"
        older = [order for order in self.resting if order.decision < minute]
        if w.research:
            if gap or hole is not None:
                for order in older:
                    self.reasons[order.name] = "data_gap"
                    self.resting.remove(order)
        elif hole is not None:
            self.no_more_data(hole, before, older)
        elif gap:
            for one in (*self.positions, *older):
                one.marks.add("gap")
        if self.failed is None:
            self.pass_time(minute, before)
            self.leave_at_open(minute)
        if self.failed is not None:
            for order in (*market, *self.resting):
                self.reasons[order.name] = "run_failed"
            self.resting = []
            return
        self.enter_at_open(minute, market)
        self.at_opening = self.balance
        if not w.research:
            self.see_best(minute)
        self.inside(minute)
        if w.research:
            self.last_minute(minute)
        elif self.changed:
            self.see_best(minute)
            self.see(minute, 1)
            self.see(minute, 3)
        self.positions = [position for position in self.positions if position.left]
        for position in self.positions:
            self.move_stop(position, minute)

    def in_time(self, order, minute):
        """A market order needs a price within five minutes and before its own deadline."""
        deadline = self.calendar.deadline(order.decision, self.w.candles, self.w.step)
        return minute - order.decision <= 5 * MIN and minute < deadline

    def no_more_data(self, known, before, older, goes_on=True):
        for position in self.positions:
            if position.closes is not None and position.closes <= known:
                self.failed = position.number, position.closes
                return
        for order in older:
            self.reasons[order.name] = order.why if order.until <= known else "data_end"
            self.resting.remove(order)
        if goes_on:
            for position in self.positions:
                position.marks.add("data_end")
                self.leave(position, before, "data_end", self.leave_prices(before)[3])
            closed, self.positions = self.positions, []
            if closed:
                self.see(before, 3)

    def pass_time(self, minute, before):
        """Evenings since the last minute, and a new day of the account at each of them."""
        since, self.seen = self.seen, minute
        day = moment(since).astimezone(NEW_YORK).date() - timedelta(days=1)
        while True:
            wall = datetime(day.year, day.month, day.day, 17, tzinfo=NEW_YORK)
            evening = int(wall.timestamp()) * 1_000_000
            if evening > minute:
                return
            if evening > since:
                self.evening(evening, before, NIGHTS[wall.strftime("%a")])
            day += timedelta(days=1)

    def evening(self, evening, before, nights):
        for position in self.positions:
            position.nights += 1
            position.swap_nights += nights
        if self.w.research:
            return
        value = self.balance
        if self.positions:
            price, spread = self.leave_prices(before)[3], self.w.quotes[before][4]
            value += sum(self.worth(position, price, spread) for position in self.positions)
        self.days.append([evening, value, value])
        if self.w.swap is None or not nights or not self.positions:
            return
        points = Fraction(self.w.swap[0 if self.w.long else 1]) * nights
        for position in self.positions:
            amount = self.usd(points, position.left, price, spread)
            self.move(evening, position.number, "swap", amount)
            self.see_balance(evening)
        self.see_value(evening, lambda _: price, spread)

    def leave_at_open(self, minute):
        opening = self.leave_prices(minute)[0]
        for position in self.positions:
            if not self.w.research and minute >= position.due:
                if position.closes is not None and minute >= position.closes:
                    self.failed = position.number, position.closes
                    break
                self.leave(position, minute, position.why, opening)
            elif self.at_or_beyond_stop(opening, position.stop):
                self.stop_out(position, minute, opening)
        self.positions = [position for position in self.positions if position.left]

    def enter_at_open(self, minute, ready):
        opening, (asked, _, _) = self.leave_prices(minute)[0], self.enter_prices(minute)
        ready = [(order, asked) for order in ready]
        for order in list(self.resting):
            reason = None
            if minute + MIN > order.until:
                reason = order.why
            elif self.at_or_beyond_stop(opening, order.stop):
                reason = "stop_first"
            elif self.at_or_beyond_target(opening, order.target):
                reason = "target_first"
            elif self.met(order, asked):
                ready.append((order, asked))
            else:
                continue
            self.resting.remove(order)
            if reason is not None:
                self.reasons[order.name] = reason
        for order, price in sorted(ready, key=lambda item: (item[0].decision, item[0].name)):
            self.enter(order, minute, False, price)

    def met(self, order, price):
        """Whether a price of the entering side fills an order that waits."""
        far = self.w.through
        if order.kind == "limit":  # Better than the level by so many points.
            return price <= order.level - far if self.w.long else price >= order.level + far
        return price >= order.level if self.w.long else price <= order.level

    def inside(self, minute):
        _, worst, best, _ = self.leave_prices(minute)
        _, cheap, dear = self.enter_prices(minute)
        for position in self.positions:
            if self.at_or_beyond_stop(worst, position.stop):
                self.stop_out(position, minute, position.stop)
        for order in sorted(self.resting, key=lambda order: (order.decision, order.name)):
            if self.met(order, cheap if order.kind == "limit" else dear):
                self.resting.remove(order)
                position = self.enter(order, minute, True, order.level)
                if position is None:
                    continue
                if self.at_or_beyond_stop(worst, position.stop):
                    position.marks.add("entry_minute")
                    self.stop_out(position, minute, position.stop)
                elif order.kind == "limit" and self.at_or_beyond_target(best, self.aim(position)):
                    position.marks.add("entry_minute")
            elif self.at_or_beyond_stop(worst, order.stop):
                self.reasons[order.name] = "stop_first"
                self.resting.remove(order)
            elif self.at_or_beyond_target(best, order.target):
                self.reasons[order.name] = "target_first"
                self.resting.remove(order)
        if not self.w.research:
            if any(p.minute == minute and p.inside for p in self.positions):
                self.see_best(minute)
            if self.see(minute, 1) <= 0 and self.stopped is None:
                self.stopped = minute
            if self.stopped is not None:
                for position in self.positions:
                    if position.left:
                        self.leave(position, minute, "account_stopped", worst)
                for order in self.resting:
                    self.reasons[order.name] = "account_stopped"
                self.resting = []
                return
        for position in self.positions:
            if position.left and not self.unseen(position, minute):
                self.take(position, minute, best)

    @staticmethod
    def unseen(position, minute):
        """The best price of the minute of a limit order may be older than the trade."""
        return position.order == "limit" and position.inside and position.minute == minute

    def take(self, position, minute, best):
        while position.parts and self.at_or_beyond_target(best, position.parts[0][0]):
            level, share = position.parts.pop(0)
            steps = position.lots * share / 100 / CENT
            lots = min(int(steps) * CENT, position.left)
            if lots < self.w.least:
                position.marks.add("small_part")
                continue
            if position.left - lots < self.w.least:
                lots = position.left
            self.leave(position, minute, "partial", level, lots, exact=True)
            if not position.left:
                return
        if self.at_or_beyond_target(best, position.target):
            self.leave(position, minute, "target", position.target, exact=True)

    def move_stop(self, position, minute):
        """By the closed minute, for the next one, and never away from the target."""
        way, spread = self.w.way, self.w.quotes[minute][4]
        _, _, best, close = self.leave_prices(minute)
        if self.unseen(position, minute):
            best = close
        farther = max if self.w.long else min
        position.best = farther(position.best, best)
        risk = abs(position.paid - position.first_stop)
        wanted = []
        if (
            way.get("even_tenths")
            and 10 * self.gain(position, position.best) >= way["even_tenths"] * risk
        ):
            price = position.paid
            if not self.w.research:
                while self.worth(position, price, spread) < 2 * self.fee(position.left):
                    price += 1 if self.w.long else -1
            wanted.append(price)
        if way.get("behind"):
            wanted.append(
                position.best - way["behind"] if self.w.long else position.best + way["behind"]
            )
        for price in wanted:
            position.stop = farther(position.stop, price)

    def last_minute(self, minute):
        """Research ends a trade with the last price it can know."""
        for position in self.positions:
            if not position.left:
                continue
            last, known = self.last_known(position, minute)
            if last:
                close = self.leave_prices(minute)[3] if known else None
                self.leave(position, minute, position.why if known else "unknown", close)

    def last_known(self, position, minute):
        """Whether no other minute of the trade is quoted, and whether its end is known."""
        piece = self.piece(minute) - 1
        end = self.w.pieces[piece][1]
        at, missing, first = minute + MIN, 0, None
        while at < position.due:
            if at >= end:
                return True, False
            if not self.calendar.trades(at):
                missing = 0
            elif any(low <= at < high for low, high in self.w.holes):
                return True, False
            elif at in self.w.quotes:
                return False, True
            else:
                first = at if not missing else first
                missing += 1
                if missing > 5 and first + 5 * MIN < position.due:
                    return True, False
            at += MIN
        return True, True

    def finish(self, known, before, waiting, is_last):
        for signal in waiting:
            order = self.order(signal, before)
            if order is not None:
                self.reasons[order.name] = "no_quote" if order.kind == "market" else "data_end"
        if self.failed is None:
            self.no_more_data(
                known, before, list(self.resting), not is_last and not self.w.research
            )
        if self.failed is not None:
            for order in self.resting:
                self.reasons[order.name] = "run_failed"
            self.resting = []

    # What is told in the end.

    @staticmethod
    def falls(values):
        """The largest fall in money and the largest in percent: peak, its time, low, its time."""
        found = []
        for share in (False, True):
            best, chosen = 0, None
            peak, peak_at = None, None
            for at, value in values:
                if peak is None or value > peak:
                    peak, peak_at = value, at
                size = Fraction(peak - value) / (Fraction(peak) if share else 1)
                if size > best:
                    best, chosen = size, (peak, peak_at, value, at)
            found.append(chosen)
        return found

    def worst_day(self):
        worst = None
        for start, value, low in self.days:
            if value - low > 0 and (worst is None or value - low > worst[1] - worst[2]):
                worst = start, value, low
        return worst
