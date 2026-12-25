"""One period of a setup with a long life: the history it needs, its candles and its own cases.

A period owns every decision after its start and up to its end, both by the moment when the
candle became available. So the last candle of a year, closed at its very end, belongs to it,
and neighbouring periods never share a decision nor lose one.
"""

from collections.abc import Callable, Iterator, Sequence, Set
from dataclasses import dataclass, replace
from typing import Any

from liqva import fx_m1, fx_study
from liqva.domain.features import (
    FX_STUDY_LAG_US,
    FX_STUDY_QUALITY,
    FX_STUDY_RELEASE,
    BarSeriesRef,
)
from liqva.domain.completed_bars import QualityPolicy
from liqva.domain.dataset_ref import DatasetRef
from liqva.domain.long_life import LongLifeResult
from liqva.domain.setups.base import CandlePrices
from liqva.domain.setups.long_life import KINDS, Candle, LongLife
from liqva.domain.v2 import CALENDAR_TIMEFRAMES, FX_DAY, FX_MONTH, FX_WEEK, TimeRange, digest
from liqva.fx_hours import TradingHours

DAY = 86_400_000_000
ReadBars = Callable[[TimeRange, int], list[fx_m1.FxBar]]


@dataclass(frozen=True)
class Quotes:
    """The candles of a pinned revision, and its minutes for whoever follows a price."""

    bars: ReadBars
    minutes: Callable[[TimeRange], Iterator[fx_m1.M1Bar]]
    followed: Callable[[TimeRange], fx_m1.Followed]

    def __call__(self, bounds: TimeRange, timeframe_s: int) -> list[fx_m1.FxBar]:
        return self.bars(bounds, timeframe_s)


@dataclass(frozen=True)
class Place:
    """What is loaded around a period, and when the market trades."""

    loaded: tuple[TimeRange, ...]
    hours: TradingHours


@dataclass(frozen=True)
class History:
    """The earliest moments that can matter to a period."""

    setup_us: int  # Of the setup candles.
    entry_us: int  # Of the entry candles.

    @property
    def start_us(self) -> int:
        return min(self.setup_us, self.entry_us)


def history(spec: LongLife, hours: TradingHours, start_us: int) -> History:
    """What the oldest formation and the oldest target of a period need.

    The oldest formation still waiting at the start lived through every step before the entry;
    the oldest target was known the longest allowed time before the first entry. The history
    begins with a whole session, so the quality of its minutes depends on nothing before it.
    """
    step = spec.observation_tf_s * 1_000_000
    late = FX_STUDY_LAG_US // step + 2  # The latest release, and the candle it falls into.
    swing = spec.swing_left + spec.swing_right + 1 + late
    target = hours.start_of(max(0, start_us - spec.target_max_age_us), swing, step)
    if not spec.calendar:
        waits = sum(spec.wait(phase) + late for phase in spec.phases)
        shape = spec.shape[0] * (spec.zone_tf_s // spec.observation_tf_s)
        formation = hours.start_of(start_us, waits + shape, step)
        first = min(start_us, hours.session_start(min(formation, target)))
        return History(first, first)
    # Back through the steps: a formation that ended earlier could not wait until the start.
    alive = start_us
    for phase in reversed(tuple(spec.phases)):
        if spec.follows_calendar(phase):
            alive = hours.start_of(alive, late, step) - step  # The wait ends an entry candle late.
            _, alive = hours.candle_back(alive, spec.bars(phase), spec.zone_tf_s)
        else:
            alive = hours.start_of(alive, spec.wait(phase) + late + 1, step)
    # Entry candles before the end of that formation cannot matter, only its setup candles.
    shaped, _ = hours.candle_back(alive - 1, spec.shape[0] - 1, spec.zone_tf_s)
    return History(shaped, min(start_us, hours.session_start(min(alive, target))))


def known_from(place: Place, first_us: int, start_us: int) -> int | None:
    """Since when the history before a period is loaded without a hole; None if all of it is."""
    known = None
    for session in place.hours.between(first_us, start_us):
        cursor = session.start_us
        for span in place.loaded:
            if span.end_us <= cursor:
                continue
            if span.start_us >= session.end_us:
                break
            if span.start_us > cursor:
                known = span.start_us
            cursor = span.end_us
        if cursor < session.end_us:
            later = place.hours.between(session.end_us, start_us)
            known = later[0].start_us if later else start_us
    return known


class SetupCoverageError(fx_study.CoverageError):
    """Not one usable day, week or month closed in the period, or in each of these years."""

    def __init__(self, timeframe_s: int, total: int, years: Sequence[int] = ()) -> None:
        super().__init__(0, total)
        self.timeframe_s, self.years = timeframe_s, tuple(years)

    @property
    def message(self) -> str:
        name = {FX_DAY: "денної", FX_WEEK: "тижневої", FX_MONTH: "місячної"}[self.timeframe_s]
        place, other = "У періоді", "довший період"
        if self.years:
            place, other = f"У роках {', '.join(map(str, self.years))}", "інші роки"
        return (
            f"{place} немає жодної придатної {name} свічки. "
            f"Виберіть {other} або менший таймфрейм сетапу"
        )


class Reading:
    """Every whole candle of one timeframe from a moment to the end of the period, once.

    It is read part by part, so whoever takes the candles decides how many of them to keep.
    `proof` counts those of the period alone and is known when all of them have been read.
    """

    def __init__(
        self,
        read: ReadBars,
        ref: DatasetRef,
        timeframe_s: int,
        first_us: int,
        period: TimeRange,
        chunk_us: int,
        progress: Callable[[int], None] | None = None,
    ) -> None:
        self.read, self.timeframe_s, self.period = read, timeframe_s, period
        self.first = fx_m1.close_at_or_before(first_us, timeframe_s)
        self.last = fx_m1.close_at_or_before(period.end_us, timeframe_s)
        self.chunk, self.progress = chunk_us, progress
        self.calendar = timeframe_s in CALENDAR_TIMEFRAMES
        if not self.calendar:
            most = fx_m1.MAX_OUTPUT_BARS * timeframe_s * 1_000_000
            self.chunk = min(chunk_us, most // DAY * DAY)
        self.counts = dict.fromkeys(("session", "usable", "silent", "gap", "not_loaded"), 0)
        self.fields = {
            "timeframe_s": timeframe_s,
            "profile": FX_STUDY_QUALITY,
            "release_policy": FX_STUDY_RELEASE,
            "bar_rule": fx_m1.CALENDAR_BARS if self.calendar else fx_m1.QUOTED_BARS,
        }
        config = digest("bar-config2", self.fields)
        quality = QualityPolicy(FX_STUDY_QUALITY)
        self.series = BarSeriesRef(ref, timeframe_s, 0, config, quality)

    def __iter__(self) -> Iterator[Candle]:
        release, left, closed = 0, self.first, False
        while left < self.last:
            right = min(self.last, fx_m1.close_at_or_after(left + self.chunk, self.timeframe_s))
            for item in self.read(TimeRange(left, right), self.timeframe_s):
                bar = item.bar
                release = max(release, item.available_at_us)
                kind = KINDS[bar.coverage, bar.reasons]
                if kind == "closed" and closed:
                    continue
                closed = kind == "closed"
                prices = None
                if kind == "quoted":
                    assert bar.open is not None and bar.high is not None
                    assert bar.low is not None and bar.close is not None
                    prices = CandlePrices(bar.open, bar.high, bar.low, bar.close)
                gap = item.missing_minutes if kind == "gap" else 0
                if not closed and self._counted(bar.start_us, bar.end_us):
                    self.counts["session"] += 1
                    if release <= self.period.end_us:
                        self.counts["usable" if kind == "quoted" else kind] += 1
                yield Candle(bar.start_us, bar.end_us, release, kind, prices, gap)
            left = right
            if self.progress is not None:
                self.progress(right if right < self.last else self.period.end_us)

    def _counted(self, start_us: int, end_us: int) -> bool:
        # A month opens before the year it belongs to, so a candle of the calendar counts
        # where it closes, like a decision.
        start = self.period.start_us
        return end_us > start if self.calendar else start_us >= start

    def proof(self) -> dict[str, Any]:
        """The share of quoted candles is required of the period, and of entry candles alone."""
        usable, session = self.counts["usable"], self.counts["session"]
        if self.calendar:
            if not usable:
                raise SetupCoverageError(self.timeframe_s, session)
        elif not session or usable * 100 < fx_study.MIN_COVERAGE * session:
            raise fx_study.CoverageError(usable, session)
        return {
            **self.fields,
            **{f"{name}_bars": count for name, count in self.counts.items()},
            "calendar": fx_m1.MARKET_CALENDAR,
            "gap_rule": fx_m1.GAP_RULE,
        }


class Known:
    """Candles of one timeframe, given out in time order as they become known."""

    def __init__(
        self,
        timeframe_s: int,
        read: Callable[[int, int], Reading],
        place: Place,
        period: TimeRange,
    ) -> None:
        """`read` takes a timeframe and the first moment to read it from."""
        self.timeframe_s, self.read, self.place, self.period = timeframe_s, read, place, period
        self.count = self.first = 0
        self.counts: dict[str, int] = {}

    def load(self, count: int) -> None:
        """Read from `count` trading candles before the period, but not long before any data."""
        tf, hours = self.timeframe_s, self.place.hours
        # The release of the first candles may owe something to those before them: they are left.
        spare = FX_STUDY_LAG_US // (tf * 1_000_000) + 2
        first = hours.reach(self.period.start_us, count + spare, tf)
        if self.place.loaded:
            data = min(self.place.loaded[0].start_us, self.period.start_us)
            first = max(first, hours.reach(data, 1 + spare, tf))
        self.count, self.first = count, first
        reading = self.read(tf, first)
        rows = list(reading)
        edge = rows[0].end_us + FX_STUDY_LAG_US if rows else 0
        self.rows = [row for row in rows if row.end_us > edge]
        self.known: list[Candle] = []
        self.counts = reading.counts

    def rewind(self) -> None:
        """Forget what was given out: other decisions are asked about from the start."""
        self.known = []

    def at(self, decision_us: int) -> Sequence[Candle]:
        """Decisions never go back, so what is known only grows."""
        place = len(self.known)
        while place < len(self.rows) and self.rows[place].available_at_us <= decision_us:
            self.known.append(self.rows[place])
            place += 1
        return self.known


@dataclass(frozen=True)
class Tally:
    """Cases of one period, or of several, that lived long."""

    carried_in: int = 0
    gap_cases: int = 0
    gap_entries: int = 0

    def __add__(self, other: "Tally") -> "Tally":
        return Tally(
            self.carried_in + other.carried_in,
            self.gap_cases + other.gap_cases,
            self.gap_entries + other.gap_entries,
        )

    def fields(self) -> dict[str, Any]:
        return {
            "carried_in": self.carried_in,
            "long_gaps": {"cases": self.gap_cases, "entries": self.gap_entries},
        }


@dataclass(frozen=True)
class Owned:
    """The cases of a period with their whole paths, and who crossed its edges waiting."""

    result: LongLifeResult
    carried: frozenset[str]
    waiting: frozenset[str]

    def tally(self) -> Tally:
        entered = [e.candidate for e in self.result.events if e.gap_minutes]
        return Tally(len(self.carried), len(self.result.gap_minutes), len(entered))

    def without(self, keys: Set[str]) -> "Owned":
        result = self.result
        return Owned(
            replace(
                result,
                events=tuple(e for e in result.events if e.candidate not in keys),
                censored=tuple(c for c in result.censored if c.candidate not in keys),
                gap_minutes={k: v for k, v in result.gap_minutes.items() if k not in keys},
            ),
            self.carried - keys,
            self.waiting - keys,
        )


def owned(result: LongLifeResult, start_us: int) -> Owned:
    """Cases formed inside the period or still waiting for an entry when it began."""
    phases = result.spec.phases
    before = {e.candidate: e.state for e in result.events if e.decision_us <= start_us}
    carried = frozenset(key for key, state in before.items() if state in phases)
    waiting = frozenset(c.candidate for c in result.censored if c.phase in phases)
    return Owned(result, carried, waiting).without(before.keys() - carried)
