"""Trading time by the market calendar alone, so that a wait has a deadline known in advance."""

from bisect import bisect_left, bisect_right

from liqva import fx_m1
from liqva.domain.v2 import CALENDAR_TIMEFRAMES, MAX_TIME_US, TimeRange

WEEK = 7 * 86_400_000_000
SATURDAY = 60 * fx_m1.HOUR_US  # 1970-01-03 12:00: every week the market is closed then.
REACH = 52 * WEEK
FIRST_MONTH = 31 * 86_400_000_000  # The month of the first Saturday began before the epoch.


class TradingHours:
    """Candles of a grid that have at least one trading minute, quoted or not."""

    def __init__(self, profile: fx_m1.Profile, around_us: int) -> None:
        self.profile = profile
        self.low = self.high = max(SATURDAY, SATURDAY + (around_us - SATURDAY) // WEEK * WEEK)
        self.starts: list[int] = []
        self.ends: list[int] = []
        # Of the known sessions: their days, weeks and months, or their edges on a smaller grid.
        self.calendar: dict[int, tuple[list[int], list[int]]] = {}
        self._later()

    def _spans(self, start_us: int, end_us: int) -> tuple[list[int], list[int]]:
        found = fx_m1.sessions(self.profile, TimeRange(start_us, end_us))
        self.calendar.clear()
        return [s.start_us for s in found], [s.end_us for s in found]

    def _later(self) -> None:
        if self.high >= MAX_TIME_US:
            raise ValueError("unsupported_time")
        edge = min(self.high + REACH, MAX_TIME_US)
        starts, ends = self._spans(self.high, edge)
        self.starts, self.ends, self.high = self.starts + starts, self.ends + ends, edge

    def _earlier(self) -> bool:
        edge = max(self.low - REACH, SATURDAY)
        if edge >= self.low:
            return False
        starts, ends = self._spans(edge, self.low)
        self.starts, self.ends, self.low = starts + self.starts, ends + self.ends, edge
        return True

    def end_of(self, first_us: int, count: int, step: int) -> int:
        """The end of the count-th trading candle that starts at or after a grid boundary."""
        while first_us < self.low and self._earlier():
            pass
        index = bisect_right(self.ends, first_us)
        while True:
            while index >= len(self.ends):
                self._later()
            low = max(first_us, self.starts[index] // step * step)
            candles = (-(-self.ends[index] // step) * step - low) // step
            if count <= candles:
                return low + count * step
            count -= candles
            index += 1

    def start_of(self, before_us: int, count: int, step: int) -> int:
        """The start of the count-th trading candle back from the last one closed by a moment."""
        while before_us > self.high:
            self._later()
        left = bisect_left(self.starts, before_us)  # Sessions not yet counted.
        while True:
            while left == 0:
                known = len(self.starts)
                if not self._earlier():
                    return 0
                left = len(self.starts) - known
            left -= 1
            low = self.starts[left] // step * step
            high = min(before_us // step, -(-self.ends[left] // step)) * step
            candles = max(0, high - low) // step
            if count <= candles:
                return high - count * step
            count -= candles

    def _candles(self, timeframe_s: int) -> tuple[list[int], list[int]]:
        """Trading days, weeks or months of the known sessions, each with its own calendar edges."""
        if timeframe_s not in self.calendar:
            starts: list[int] = []
            ends: list[int] = []
            for at, close in zip(self.starts, self.ends):
                at = max(at, ends[-1] if ends else FIRST_MONTH)
                while at < close:
                    start, at = fx_m1.calendar_edges(at, at, timeframe_s)
                    starts.append(start)
                    ends.append(at)
            self.calendar[timeframe_s] = starts, ends
        return self.calendar[timeframe_s]

    def candle_end(self, after_us: int, count: int, timeframe_s: int) -> int:
        """The end of the count-th trading day, week or month that starts at or after a moment."""
        while after_us < self.low and self._earlier():
            pass
        while True:
            starts, ends = self._candles(timeframe_s)
            index = bisect_left(starts, after_us) + count - 1
            if index < len(ends):
                return ends[index]
            self._later()

    def candle_back(self, moment_us: int, count: int, timeframe_s: int) -> tuple[int, int]:
        """The trading day, week or month `count` places before the first one that ends later."""
        while True:
            starts, ends = self._candles(timeframe_s)
            index = bisect_right(ends, moment_us)
            if index == len(ends):
                self._later()
            elif index > count:  # One more before it proves that nothing earlier is left out.
                return starts[index - count], ends[index - count]
            elif not self._earlier():
                return starts[0], ends[0]

    def _edges(self, timeframe_s: int) -> tuple[list[int], list[int]]:
        """The known sessions out to the grid of a timeframe below a day.

        The clock changes only while the market is closed, so inside a session every candle of
        four or eight hours has its whole length.
        """
        if timeframe_s not in self.calendar:
            self.calendar[timeframe_s] = (
                [fx_m1.close_at_or_before(at, timeframe_s) for at in self.starts],
                [fx_m1.close_at_or_after(at, timeframe_s) for at in self.ends],
            )
        return self.calendar[timeframe_s]

    def reach(self, moment_us: int, count: int, timeframe_s: int) -> int:
        """The end of the trading candle `count` places before the first one that ends at or
        after a moment; the end of the first known one if there are not so many."""
        if timeframe_s in CALENDAR_TIMEFRAMES:
            return self.candle_back(moment_us - 1, count, timeframe_s)[1]
        step = timeframe_s * 1_000_000
        while moment_us < self.low and self._earlier():
            pass
        while moment_us > self._edges(timeframe_s)[1][-1]:
            self._later()
        starts, ends = self._edges(timeframe_s)
        index = bisect_left(ends, moment_us)
        # Candles of this session up to the wanted one, that one included.
        left = max(1, -(-(moment_us - starts[index]) // step)) - count
        while left <= 0:
            if index == 0:
                known = len(starts)
                if not self._earlier():
                    return starts[0] + step
                starts, ends = self._edges(timeframe_s)
                index = len(starts) - known
            index -= 1
            left += (ends[index] - starts[index]) // step
        return starts[index] + left * step

    def session_start(self, value_us: int) -> int:
        """The start of the session that trades at a moment, or of the next one."""
        while value_us < self.low and self._earlier():
            pass
        index = bisect_right(self.ends, value_us)
        while index >= len(self.ends):
            self._later()
        return self.starts[index]

    def session_end(self, value_us: int) -> int:
        """The end of the session that trades at a moment, or of the next one."""
        while value_us < self.low and self._earlier():
            pass
        while value_us >= self.ends[-1]:
            self._later()
        return self.ends[bisect_right(self.ends, value_us)]

    def between(self, start_us: int, end_us: int) -> tuple[TimeRange, ...]:
        """Trading spans of an interval, which may be empty."""
        if start_us >= end_us:
            return ()
        return fx_m1.sessions(self.profile, TimeRange(start_us, end_us))
