"""The shared mechanism of setups that wait through closures, silence and long gaps.

A case is evaluated candle by candle, only on what was available at each moment:

- a wait is counted in entry candles that have trading minutes, so its deadline is known;
- a formation of days, weeks or months lives for whole ones by the calendar, and joins over
  closures;
- before the entry a silent candle, a long gap and, if the setup says so, a closure are
  skipped; a long gap is remembered as minutes. Data that is not loaded ends the case;
- after the entry a silent candle is skipped; a long gap, a closure and data that is not
  loaded end the case. A random entry follows the very same `exit_state`.
"""

from bisect import bisect_left, bisect_right, insort
from collections import deque
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from heapq import heappop, heappush
from math import inf
from typing import Any, Protocol

from liqva.domain.features import BarSeriesRef
from liqva.domain.fvg import FvgZone
from liqva.domain.hypothesis import source_identity
from liqva.domain.level_hours import LevelWindow, Refusal
from liqva.domain.setups.base import (
    Candidate,
    Censored,
    HypothesisResult,
    Level,
    Target,
    Transition,
)
from liqva.domain.setups.long_life import (
    Candle,
    CandleShape,
    HoursLevel,
    Kind,
    LongLife,
    Wake,
    strict_extreme,
)
from liqva.domain.v2 import TimeRange, digest, utc_us


class Hours(Protocol):
    def end_of(self, first_us: int, count: int, step: int) -> int: ...

    def candle_end(self, after_us: int, count: int, timeframe_s: int) -> int: ...

    def between(self, start_us: int, end_us: int) -> tuple[TimeRange, ...]: ...


def window(hours: Hours, decision: int, count: int, step: int) -> tuple[int, int]:
    """The first candle opened after a decision, and the deadline of `count` trading candles.

    As in the first version, the last candle must be available before the next one closes.
    """
    first = -(-decision // step) * step
    return first, hours.end_of(first, count, step) + step


def exit_state(
    kind: Kind,
    start_us: int,
    available_at_us: int,
    first_us: int,
    deadline_us: int,
    hit: bool,
    broken: bool,
) -> str | None:
    """What one candle does to an open trade: the only rules, for a setup and for random entries."""
    early = start_us < first_us  # Opened before the entry: its touch may be older than the entry.
    if not early and available_at_us >= deadline_us:
        return "expired"
    if kind == "closed":
        return "market_closed"
    if kind == "silent":
        return None
    if kind != "quoted":
        return "unknown"
    if hit:
        return "ambiguous" if early or broken else "reached"
    return "invalidated" if broken else None


@dataclass
class Case(Candidate):
    """A candidate with its place in the order of formation. `next_start` opens its window."""

    ordinal: int = 0
    formed_end: int = 0
    stamp: int = 0  # Changes whenever the case is observed: older price alarms are void.
    until_us: int = 0  # The end of a step that lasts as long as the source of the case says.


@dataclass(frozen=True)
class Formed:
    """A formation from whatever source, at the moment when its last candle is known."""

    origin: Any
    name_us: int  # Its place in time, which no other formation has.
    end_us: int  # Candles that ended later may already move the case.
    inputs: tuple[Candle, ...]
    until_us: int = 0
    window: TimeRange | None = None


@dataclass(frozen=True)
class LongLifeResult(HypothesisResult):
    # Minutes of long gaps that each case met before its entry or its end; zeros are left out.
    gap_minutes: Mapping[str, int] = field(default_factory=dict)
    # Every window of hours that was decided, only when the levels come from hours.
    windows: tuple[LevelWindow, ...] | None = None


class _Quoted:
    """Quoted candles in a row: what may be skipped between them is, anything else starts over."""

    def __init__(self, size: int, skips: frozenset[Kind] = frozenset({"silent"})) -> None:
        self.rows: deque[Candle] = deque(maxlen=size)
        self.skips = skips

    def add(self, row: Candle) -> tuple[Candle, ...] | None:
        if row.kind in self.skips:
            return None
        if row.kind != "quoted":
            self.rows.clear()
            return None
        self.rows.append(row)
        return tuple(self.rows) if len(self.rows) == self.rows.maxlen else None


class _Shapes:
    """Formations of a number of candles in a row."""

    windows: list[LevelWindow] | None = None

    def __init__(self, spec: CandleShape) -> None:
        self.spec = spec
        self.quoted = _Quoted(spec.shape[0], spec.formation_skips)

    def add(self, row: Candle) -> Formed | None:
        rows = self.quoted.add(row)
        origin = None if rows is None else self.spec.found(rows)
        if rows is None or origin is None:
            return None
        return Formed(origin, rows[self.spec.shape[1]].start_us, rows[-1].end_us, rows)


class _HoursLevels:
    """The lowest or the highest price of some hours, once all of their candles are known."""

    windows: list[LevelWindow] | None

    def __init__(self, spec: HoursLevel, hours: Hours) -> None:
        self.clock, self.hours, self.long = spec.level_hours, hours, spec.direction == "long"
        self.windows = []
        self.window: TimeRange | None = None

    def _begin(self, window: TimeRange, row: Candle) -> None:
        trading = self.hours.between(window.start_us, window.end_us)
        self.window, self.last_us = window, trading[-1].end_us
        self.whole = trading == (window,)
        # Candles are read from some moment: a window begun before it is not known.
        self.known = row.start_us == trading[0].start_us
        self.kinds: set[Kind] = set()
        self.tip: tuple[Decimal, Candle] | None = None

    def add(self, row: Candle) -> Formed | None:
        if row.kind == "closed":  # Only the first candle of a closure is ever seen.
            return None
        if self.window is None or row.start_us >= self.window.end_us:
            self.window = None
            window = self.clock.at(row.start_us)
            if window is None:
                return None
            self._begin(window, row)
        self.kinds.add(row.kind)
        if row.prices is not None:
            price = row.prices.low if self.long else row.prices.high
            # Of equal prices the first.
            if self.tip is None or (price < self.tip[0] if self.long else price > self.tip[0]):
                self.tip = price, row
        return self._end(row) if row.end_us == self.last_us and self.known else None

    def _end(self, row: Candle) -> Formed | None:
        assert self.window is not None and self.windows is not None
        refused: Refusal | None = None
        if not self.whole:
            refused = "closed"
        elif "not_loaded" in self.kinds:
            refused = "not_loaded"
        elif "gap" in self.kinds:
            refused = "gap"
        elif self.tip is None:
            refused = "no_quotes"
        window = self.window
        self.windows.append(
            LevelWindow(window.start_us, window.end_us, row.available_at_us, refused)
        )
        if refused is not None or self.tip is None:
            return None
        price, farthest = self.tip
        return Formed(
            Level(price, farthest.start_us),
            farthest.start_us,
            row.end_us,
            (farthest,) if farthest is row else (farthest, row),
            self.clock.following(window, self.hours).end_us,
            window,
        )


def _source(spec: LongLife, hours: Hours) -> _Shapes | _HoursLevels:
    if isinstance(spec, HoursLevel):
        return _HoursLevels(spec, hours)
    assert isinstance(spec, CandleShape)
    return _Shapes(spec)


class _Targets:
    """Swings of the entry timeframe that no price has passed since."""

    def __init__(self, spec: LongLife) -> None:
        self.spec, self.long = spec, spec.direction == "long"
        self.quoted = _Quoted(spec.swing_left + spec.swing_right + 1)
        self.prices: list[Decimal] = []
        self.swings: dict[Decimal, tuple[Candle, ...]] = {}

    def learn(self, row: Candle) -> None:
        if row.kind == "not_loaded":
            self.prices.clear()
            self.swings.clear()
        found = self.quoted.add(row)
        if found is not None:
            price = strict_extreme(found, self.spec.swing_left, "high" if self.long else "low")
            if price is not None:
                if price not in self.swings:
                    insort(self.prices, price)
                self.swings[price] = found  # Of equal ones the latest.
        if row.prices is not None:
            prices, passed = self.prices, slice(0)
            if self.long:
                passed = slice(bisect_left(prices, row.prices.high))
            else:
                passed = slice(bisect_right(prices, row.prices.low), None)
            for price in prices[passed]:
                del self.swings[price]
            del prices[passed]

    def nearest(self, close: Decimal, decision: int) -> Target | None:
        strict = self.spec.strict_target_selection
        prices = self.prices
        if self.long:
            index = (bisect_right if strict else bisect_left)(prices, close)
        else:
            index = (bisect_left if strict else bisect_right)(prices, close) - 1
        while 0 <= index < len(prices):
            price = prices[index]
            found = self.swings[price]
            known = found[-1].available_at_us
            if decision - known <= self.spec.target_max_age_us:
                inputs = tuple(row.input(prices=False) for row in found)
                return Target(price, found[self.spec.swing_left].start_us, known, inputs)
            del self.swings[prices.pop(index)]  # It only gets older.
            index -= not self.long
        return None


class _Machine:
    def __init__(self, spec: LongLife, step: int, source_id: str, hours: Hours) -> None:
        self.spec, self.step, self.hours = spec, step, hours
        self.namespace = digest("hypothesis-series", [spec.spec_id, source_id])
        self.long = spec.direction == "long"
        self.targets = _Targets(spec)
        self.recent: deque[Candle] = deque()  # Observed rows that a later formation may need.
        self.formed = 0
        self.active: dict[int, Case] = {}
        self.confirmed: list[tuple[Case, int]] = []
        self.events: list[Transition] = []
        self.marks: dict[str, int] = {}
        self.gap_ends: list[int] = []
        self.gap_sums: list[int] = [0]
        # Cases that every quoted candle may change, and prices that wake the others up.
        self.awake: dict[int, Case] = {}
        self.below: list[tuple[Decimal, float, int]] = []
        self.above: list[tuple[Decimal, float, int]] = []
        self.deadlines: list[tuple[int, int]] = []

    # ---- one release: everything that became available at one moment

    def release(
        self,
        decision: int,
        batch: Sequence[Candle],
        found: list[Formed],
        formed_from: float,
    ) -> None:
        """No formation of this release or of a later one ends before `formed_from`."""
        while self.recent and self.recent[0].end_us <= formed_from:
            self.recent.popleft()
        for row in batch:
            self.targets.learn(row)
            if row.gap_minutes:
                self.gap_ends.append(row.end_us)
                self.gap_sums.append(self.gap_sums[-1] + row.gap_minutes)
        waiting = deque(found)
        for row in batch:
            while waiting and waiting[0].end_us < row.end_us:
                self._form(waiting.popleft(), decision)
            for case in self._due(row):
                self._observe(case, row, batch, decision)
                self._rest(case, row.available_at_us)
            if row.end_us > formed_from:
                self.recent.append(row)
        for formation in waiting:
            self._form(formation, decision)
        if self.confirmed:
            self._enter(batch, decision)

    def _due(self, row: Candle) -> list[Case]:
        """The cases that a candle may change, in the order of formation."""
        due: dict[int, Case] = {}
        if row.kind == "not_loaded":
            due = self.active
        elif row.kind in ("closed", "gap"):
            due = {
                k: c
                for k, c in self.active.items()
                if row.kind == "closed"
                and c.phase not in self.spec.waits_through_close
                or c.phase == "tracking"
            }
        elif row.prices is not None:
            due.update(self.awake)
            low = bisect_left(self.below, (row.prices.low, -inf, 0))
            high = bisect_right(self.above, (row.prices.high, inf, 0))
            for _, ordinal, stamp in self.below[low:] + self.above[:high]:
                case = self.active.get(int(ordinal))
                if case is not None and case.stamp == stamp:
                    due[case.ordinal] = case
            del self.below[low:], self.above[:high]
        if row.kind != "closed":  # A wait never runs out while the market is closed.
            while self.deadlines and self.deadlines[0][0] <= row.available_at_us:
                deadline, ordinal = heappop(self.deadlines)
                case = self.active.get(ordinal)
                if case is not None and case.deadline == deadline:
                    due[ordinal] = case
        return [due[ordinal] for ordinal in sorted(due)]

    def _rest(self, case: Case, now: int) -> None:
        """Leave a case until something can happen to it."""
        self.awake.pop(case.ordinal, None)
        if case.ordinal not in self.active or case.phase == "confirmed":
            return
        case.stamp += 1
        if case.phase == "tracking":
            assert case.target is not None and case.stop is not None
            prices = (case.stop, case.target.price)
            wake: Wake | None = Wake(*(prices if self.long else prices[::-1]))
        else:
            wake = self.spec.wakes_at(case)
        if case.deadline <= now:
            # The candle that took the deadline from the queue opened too early to end the wait:
            # the next one of an open market must see the case, even a silent one.
            heappush(self.deadlines, (case.deadline, case.ordinal))
            return
        if wake is None:
            self.awake[case.ordinal] = case
            return
        for price, alarms in ((wake.below, self.below), (wake.above, self.above)):
            if price is not None:
                insort(alarms, (price, case.ordinal, case.stamp))

    # ---- the life of one case

    def _open(self, case: Case, decision: int, step: str) -> None:
        """Start the window of a step."""
        if self.spec.follows_calendar(step):
            # Whole setup candles after the one that began the step, whenever it became known.
            case.next_start = -(-decision // self.step) * self.step
            last = self.hours.candle_end(case.basis_end, self.spec.bars(step), self.spec.zone_tf_s)
            case.deadline = last + self.step
        elif self.spec.until_source(step):
            case.next_start = -(-decision // self.step) * self.step
            case.deadline = case.until_us + self.step
        else:
            case.next_start, case.deadline = window(
                self.hours, decision, self.spec.wait(step), self.step
            )
        heappush(self.deadlines, (case.deadline, case.ordinal))

    def _form(self, formation: Formed, decision: int) -> None:
        if len(self.active) >= self.spec.active_limit:
            raise ValueError("hypothesis_active_limit")
        self.formed += 1
        origin, name, end = formation.origin, formation.name_us, formation.end_us
        key = digest(self.spec.origin_kind, [self.namespace, name])
        phase = next(iter(self.spec.phases))
        case = Case(key, origin, phase, 0, 0, end, decision, ordinal=self.formed, formed_end=end)
        case.until_us = formation.until_us
        self._open(case, decision, phase)
        self.active[case.ordinal] = case
        self.events.append(
            Transition(
                key,
                None,
                phase,
                self.spec.formed_reason,
                name,
                decision,
                case.deadline,
                tuple(row.input(prices=False) for row in formation.inputs),
                zone=origin if isinstance(origin, FvgZone) else None,
                level=origin if isinstance(origin, Level) else None,
                window=formation.window,
            )
        )
        # Entry candles closed after the formation but available no later than it.
        for row in self.recent:
            if row.end_us <= end:
                continue
            self._observe(case, row, (row,), decision)
            if case.ordinal not in self.active:
                return
        self._rest(case, decision)

    def _observe(self, case: Case, row: Candle, batch: Sequence[Candle], decision: int) -> None:
        if row.end_us <= case.basis_end or case.phase == "confirmed":
            return
        state, reason = self._decide(case, row)
        if row.start_us < case.next_start and (state == "confirmed" or state in self.spec.phases):
            # No candle opened before a step could be known may finish it.
            if case.phase not in self.spec.premature:
                return
            state, reason = self.spec.premature[case.phase]
        while state is not None:
            self._record(case, state, reason, row, decision, case.deadline)
            case.basis_end, case.decision = row.end_us, decision
            if state != "confirmed" and state not in self.spec.phases:
                self._end(case, row.end_us)
                return
            case.phase = state
            same_candle = state in self.spec.same_candle
            self._open(case, row.end_us if same_candle else decision, state)
            if state == "confirmed":
                self.confirmed.append((case, row.end_us))
                if not self.spec.one_entry:
                    self._enter(batch, decision)
            if not same_candle:
                return
            state, reason = self._decide(case, row)

    def _decide(self, case: Case, row: Candle) -> tuple[str | None, str]:
        if case.phase == "tracking":
            return self._track(case, row)
        late = row.start_us >= case.next_start and row.available_at_us >= case.deadline
        if row.kind == "closed" and case.phase in self.spec.waits_through_close:
            return None, ""
        if late:
            return "expired", self.spec.expired_reasons.get(case.phase, "window_expired")
        if row.kind == "closed":
            return "market_closed", "declared_closed"
        if row.kind == "not_loaded":
            return "unknown", row.kind
        if row.prices is None:
            return None, ""
        return self.spec.advance(case, row.prices)

    def _track(self, case: Case, row: Candle) -> tuple[str | None, str]:
        assert case.stop is not None and case.target is not None
        hit = broken = False
        if row.prices is not None:
            tip, price = row.prices.high if self.long else row.prices.low, case.target.price
            hit = (tip > price if self.long else tip < price) or (
                self.spec.target_hit_inclusive and tip == price
            )
            broken = self.spec.broken(row.prices.close, case.stop)
        state = exit_state(
            row.kind,
            row.start_us,
            row.available_at_us,
            case.next_start,
            case.deadline,
            hit,
            broken,
        )
        if state == "ambiguous":
            if broken:
                return state, "target_and_invalidation"
            inside = row.end_us > case.decision
            return state, "target_in_decision_bar" if inside else "target_before_decision"
        reasons = {
            "expired": self.spec.expired_reasons.get("tracking", "window_expired"),
            "market_closed": "declared_closed",
            "unknown": row.kind,
            "reached": "target_touched",
            "invalidated": self.spec.stop_reason,
        }
        return (None, "") if state is None else (state, reasons[state])

    def _enter(self, batch: Sequence[Candle], decision: int) -> None:
        """Turn what this release confirmed into one entry at its last quoted close, or drop it."""
        together, self.confirmed = self.confirmed, []
        last = next(row for row in reversed(batch) if row.kind == "quoted")
        case, confirmed_end = together[0]
        if len(together) > 1:
            leader = self.spec.lead([c for c, _ in together])
            for other, end in together:
                if other is leader:
                    case, confirmed_end = other, end
                else:
                    self._record(other, "merged", "entry_shared", last, decision, None, leader.key)
                    self._end(other, batch[-1].end_us)
        for row in batch:
            if row.end_us <= confirmed_end or row.kind in ("silent", "gap"):
                continue
            if row.kind == "not_loaded":
                state, reason = "unknown", "not_loaded"
            elif row.kind == "closed":
                state, reason = "market_closed", "declared_closed"
            else:
                assert row.prices is not None and case.stop is not None
                if not self.spec.broken(row.prices.close, case.stop):
                    continue
                state, reason = "invalidated", self.spec.stop_reason
            self._record(case, state, reason, row, decision, case.deadline)
            self._end(case, row.end_us)
            return
        assert last.prices is not None
        case.target = self.targets.nearest(last.prices.close, decision)
        met = self._gap_minutes(case, batch[-1].end_us)
        if case.target is None:
            self._record(case, "no_target", "no_qualifying_swing", last, decision, None)
            self._end(case, batch[-1].end_us)
            return
        self._record(
            case, "tracking", "swing_frozen", last, decision, case.deadline, gap_minutes=met
        )
        self._mark(case, met)
        case.phase, case.basis_end = "tracking", batch[-1].end_us
        self._rest(case, decision)

    def _record(
        self,
        case: Case,
        state: str,
        reason: str,
        row: Candle,
        decision: int,
        deadline: int | None,
        merged_into: str | None = None,
        gap_minutes: int | None = None,
    ) -> None:
        self.events.append(
            Transition(
                case.key,
                case.phase,
                state,
                reason,
                row.start_us,
                decision,
                deadline,
                (row.input(),),
                target=case.target,
                # A zone already names its far edge.
                stop=None if isinstance(case.origin, FvgZone) else case.stop,
                merged_into=merged_into,
                gap_minutes=gap_minutes,
            )
        )

    def _gap_minutes(self, case: Case, end_us: int) -> int:
        first = bisect_right(self.gap_ends, case.formed_end)
        return self.gap_sums[bisect_right(self.gap_ends, end_us)] - self.gap_sums[first]

    def _mark(self, case: Case, minutes: int) -> None:
        if minutes:
            self.marks[case.key] = minutes

    def _end(self, case: Case, end_us: int) -> None:
        if case.phase != "tracking":
            self._mark(case, self._gap_minutes(case, end_us))
        del self.active[case.ordinal]

    def censored(self) -> Iterator[Censored]:
        for case in self.active.values():
            if case.phase != "tracking" and self.gap_ends:
                self._mark(case, self._gap_minutes(case, self.gap_ends[-1]))
            yield Censored(case.key, case.phase, case.deadline)


def _in_order(rows: Iterable[Candle]) -> Iterator[Candle]:
    last = None
    for row in rows:
        if last is not None and (
            row.available_at_us < last.available_at_us
            or row.start_us < last.end_us
            or (row.start_us > last.end_us and last.kind != "closed")
        ):
            raise ValueError("nonmonotone_hypothesis_input")
        last = row
        yield row


def evaluate(
    spec: LongLife,
    series: BarSeriesRef,
    candles: Iterable[Candle],
    hours: Hours,
    *,
    as_of_us: int,
    zone_series: BarSeriesRef | None = None,
    zone_candles: Iterable[Candle] | None = None,
) -> LongLifeResult:
    """Entry candles and, when another timeframe makes the formations, its candles of the same
    data, in time order.

    Both are read once and not kept, so a long history may come part by part.
    """
    utc_us(as_of_us, endpoint=True)
    formation = zone_series if zone_series is not None else series
    if spec.observation_tf_s != series.timeframe_s or spec.formation_tf_s != formation.timeframe_s:
        raise ValueError("hypothesis_timeframe_mismatch")
    if (zone_series is None) != (zone_candles is None) or (
        zone_candles is not None and spec.formation_tf_s == spec.observation_tf_s
    ):
        raise ValueError("hypothesis_zone_stream_mismatch")
    source_id = source_identity(series, formation)
    machine = _Machine(spec, series.step, source_id, hours)
    source = _source(spec, hours)
    rows, zones = _in_order(candles), _in_order(zone_candles or ())
    row, zone = next(rows, None), next(zones, None)
    while row is not None or zone is not None:
        decision = min(c.available_at_us for c in (row, zone) if c is not None)
        if decision > as_of_us:
            break
        # A formation of the entry candles themselves is found before the next one is observed.
        formed_from = inf if zone is None else zone.end_us
        batch: list[Candle] = []
        while row is not None and row.available_at_us == decision:
            batch.append(row)
            row = next(rows, None)
        parts = batch if zone_candles is None else []
        while zone is not None and zone.available_at_us == decision:
            parts.append(zone)
            zone = next(zones, None)
        found = [formed for part in parts if (formed := source.add(part)) is not None]
        machine.release(decision, batch, found, formed_from)
    censored = tuple(machine.censored())
    used = (series,) if zone_series is None else (series, formation)
    return LongLifeResult(
        spec,
        source_id,
        used,
        as_of_us,
        tuple(machine.events),
        censored,
        machine.marks,
        None if source.windows is None else tuple(source.windows),
    )
