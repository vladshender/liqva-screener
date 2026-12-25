"""One trade minute by minute: the only rules, for a setup and for random entries.

Prices are whole points. Everything is turned towards the target: for a short trade prices change
their sign, so a stop is always below and a target always above. The file has Bid prices; the Ask
of a minute is its Bid with the spread of that minute.
"""

from array import array
from bisect import bisect_left
from collections.abc import Callable, Iterable, Sequence
from typing import Literal, NamedTuple, Protocol

from liqva.domain.setups.base import SetupSpec

RULES = "next-minute-open-touch-stop-first-bid-ask-v1"
MINUTE = 60_000_000
QUOTE_WAIT = 5 * MINUTE  # An entry needs a price no later than this after the decision.
LONG_GAP = 5 * MINUTE  # A trade stands a silence that is not longer.
End = Literal["target", "stop", "time", "market_closed", "unknown"]
ENDS: tuple[End, ...] = ("target", "stop", "time", "market_closed", "unknown")
Break = Literal["gap", "not_loaded", "period_end"]
# Why an entry is not a trade, whatever its plan is.
REASONS = {
    "no_quote": "Немає котирування протягом 5 хв після сигналу або до кінця строку угоди",
    "past_stop": "Перша ціна вже на стопі або за ним",
    "past_target": "Перша ціна вже на цілі або за нею",
    "spread": "Стоп не більший за спред",
}
SHIFT = 4  # Sixteen minutes to a block, sixteen blocks to a large one.
SMALL, LARGE = (1 << SHIFT) - 1, (1 << 2 * SHIFT) - 1


class Bar(Protocol):
    @property
    def time_us(self) -> int: ...
    @property
    def open(self) -> int: ...
    @property
    def high(self) -> int: ...
    @property
    def low(self) -> int: ...
    @property
    def close(self) -> int: ...
    @property
    def spread(self) -> int: ...


class Calendar(Protocol):
    def end_of(self, first_us: int, count: int, step: int) -> int: ...

    def session_end(self, value_us: int) -> int: ...


def _blocks(values: Sequence[int], best: Callable[[Sequence[int]], int]) -> "array[int]":
    size = 1 << SHIFT
    return array("q", (best(values[i : i + size]) for i in range(0, len(values), size)))


class Prices:
    """The price at which a trade is closed, minute by minute, with extremes of whole blocks."""

    def __init__(self) -> None:
        self.opens, self.highs, self.lows, self.closes = (array("q") for _ in range(4))

    def add(self, opening: int, high: int, low: int, close: int) -> None:
        self.opens.append(opening)
        self.highs.append(high)
        self.lows.append(low)
        self.closes.append(close)

    def seal(self) -> None:
        self.high_blocks = _blocks(self.highs, max)
        self.low_blocks = _blocks(self.lows, min)
        self.high_large = _blocks(self.high_blocks, max)
        self.low_large = _blocks(self.low_blocks, min)

    def touch(self, first: int, end: int, stop: int, target: int) -> int:
        """The first minute that reached a level, or `end`. Blocks only spare the reading."""
        highs, lows = self.highs, self.lows
        i = first
        while i < end:
            if not i & SMALL:
                if not i & LARGE:
                    k = i >> 2 * SHIFT
                    if self.high_large[k] < target and self.low_large[k] > stop:
                        i += LARGE + 1
                        continue
                k = i >> SHIFT
                if self.high_blocks[k] < target and self.low_blocks[k] > stop:
                    i += SMALL + 1
                    continue
            if highs[i] >= target or lows[i] <= stop:
                return i
            i += 1
        return end


class Result(NamedTuple):
    """How a trade ended. Without a known price there are no points."""

    end: End
    minute: int  # The place of the last minute it saw.
    price: int | None
    points: int | None
    doubtful: bool = False  # The stop and the target were met in one minute.
    cause: Break | None = None


class Limit(NamedTuple):
    """Where a trade ends if its price meets no level."""

    place: int  # The first minute that is no longer its own.
    end: End
    cause: Break | None = None


class Minutes:
    """The quoted minutes of a period, where they are broken, and trades on them."""

    def __init__(
        self,
        spec: SetupSpec,
        hours: Calendar,
        end_us: int,
        through_close: bool,
        bars: Iterable[Bar],
        breaks: Callable[[], Iterable[tuple[int, Break]]],
    ) -> None:
        """`breaks` is asked after the bars, which may be read together with it."""
        self.hours, self.end_us, self.through_close = hours, end_us, through_close
        self.count, self.step = spec.target_bars, spec.observation_tf_s * 1_000_000
        self.sign = 1 if spec.direction == "long" else -1
        self.times, self.spreads = array("q"), array("q")
        self.bid = Prices()
        # A long trade is closed by Bid, which has no spread; a short one by Ask.
        self.closing = self.bid if self.sign > 0 else Prices()
        for bar in bars:
            # Ticks may cross for a moment; a spread never pays for a trade.
            spread = max(0, bar.spread)
            self.times.append(bar.time_us)
            self.spreads.append(spread)
            if self.sign > 0:
                self.bid.add(bar.open, bar.high, bar.low, bar.close)
            else:
                self.bid.add(-bar.open, -bar.low, -bar.high, -bar.close)
                self.closing.add(
                    -bar.open - spread, -bar.low - spread, -bar.high - spread, -bar.close - spread
                )
        self.bid.seal()
        self.closing.seal()
        self.breaks = sorted(breaks())
        self.has_spread = any(self.spreads)

    def entry(self, decision_us: int) -> int | None:
        """The place of the first quoted minute after a decision, if it came in time."""
        place = bisect_left(self.times, decision_us)
        if place == len(self.times) or self.times[place] > decision_us + QUOTE_WAIT:
            return None
        # A trade must begin before its own deadline, which is never earlier than its candles.
        waited = self.times[place] - decision_us
        if waited >= self.count * self.step and self.times[place] >= self.deadline(decision_us):
            return None
        return place

    def deadline(self, decision_us: int) -> int:
        """The end of the last entry candle of a trade, counted from its decision."""
        return self.hours.end_of(-(-decision_us // self.step) * self.step, self.count, self.step)

    def limit(self, decision_us: int, place: int) -> Limit:
        """The deadline, the closure of the market or the end of what is known, by the earliest."""
        start = self.times[place]
        at = self.deadline(decision_us)
        end: End = "time"
        cause: Break | None = None
        if not self.through_close and (closure := self.hours.session_end(start)) < at:
            at, end = closure, "market_closed"
        if self.end_us < at:
            at, end, cause = self.end_us, "unknown", "period_end"
        for i in range(bisect_left(self.breaks, (start,)), len(self.breaks)):
            broken, kind = self.breaks[i]
            if broken >= at:
                break
            # A silence that began just before the end was still a short one for the trade.
            if kind != "gap" or broken + LONG_GAP < at:
                at, end, cause = broken, "unknown", kind
                break
        return Limit(bisect_left(self.times, at), end, cause)

    def gross(self, place: int, limit: Limit, stop: int, target: int) -> Result:
        """Entered and left by Bid."""
        return self._follow(self.bid, place, limit, stop, target)

    def net(self, place: int, limit: Limit, stop: int, target: int) -> Result:
        """Bought by Ask and sold by Bid, whichever of the two comes first."""
        found = self._follow(self.closing, place, limit, stop, target)
        if self.sign < 0 or found.points is None:
            return found
        return found._replace(points=found.points - self.spreads[place])

    def _follow(self, prices: Prices, place: int, limit: Limit, stop: int, target: int) -> Result:
        paid = self.bid.opens[place]
        at = prices.touch(place, limit.place, stop, target)
        if at < limit.place:
            hit = prices.highs[at] >= target
            if prices.lows[at] <= stop:  # Both in one minute: the worst is assumed.
                price = min(stop, prices.opens[at])
                return Result("stop", at, price, price - paid, hit)
            return Result("target", at, target, target - paid)
        last = limit.place - 1
        if limit.end == "unknown":
            return Result("unknown", last, None, None, cause=limit.cause)
        price = prices.closes[last]
        return Result(limit.end, last, price, price - paid)


class Tips:
    """The farthest prices towards the target over any span of minutes."""

    def __init__(self, sign: int, bars: Iterable[Bar]) -> None:
        self.times, self.values = array("q"), array("q")
        for bar in bars:
            self.times.append(bar.time_us)
            self.values.append(bar.high if sign > 0 else -bar.low)
        self.blocks = _blocks(self.values, max)

    def between(self, start_us: int, end_us: int) -> int | None:
        """Of the minutes that began at or after the start and closed by the end."""
        i = bisect_left(self.times, start_us)
        end = bisect_left(self.times, end_us - MINUTE + 1)
        if i >= end:
            return None
        found = self.values[i]
        while i < end:
            if not i & SMALL and i + SMALL < end:
                found = max(found, self.blocks[i >> SHIFT])
                i += SMALL + 1
            else:
                found = max(found, self.values[i])
                i += 1
        return found
