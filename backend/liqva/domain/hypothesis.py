"""Causal, historical-only evaluation on completed SDK bars, shared by every setup."""

from bisect import bisect_left, bisect_right, insort
from collections import deque
from collections.abc import Iterable, Iterator
from dataclasses import replace
from decimal import Decimal
from heapq import merge
from itertools import groupby, tee
from operator import itemgetter

from liqva.domain.event_study import checked_endpoint_price
from liqva.domain.features import (
    BarRecord,
    BarSeriesRef,
    FeatureResult,
    FeatureSeriesRef,
    iter_swings,
)
from liqva.domain.hypothesis_types import (
    Candidate,
    CandlePrices,
    Censored,
    HypothesisResult,
    InputBar,
    Level,
    SetupSpec,
    Target,
    Transition,
)
from liqva.domain.fvg import FvgZone
from liqva.domain.setups.base import OriginFact
from liqva.domain.v2 import digest, utc_us

SWING, BAR, ORIGIN = range(3)
Fact = tuple[tuple[int, int, int], BarRecord | OriginFact]


def admitted(
    records: Iterable[BarRecord], series: BarSeriesRef, cutoff: int
) -> Iterator[BarRecord]:
    previous = release = -1
    for row in records:
        if not isinstance(row, BarRecord) or row.series != series:
            raise ValueError("hypothesis_input_ref_mismatch")
        if row.event_time_us <= previous or row.available_at_us < release:
            raise ValueError("nonmonotone_hypothesis_input")
        if row.available_at_us > cutoff:
            return
        previous, release = row.event_time_us, row.available_at_us
        if row.unavailable_reason is None:
            bar = row.value.bar
            try:
                opening, high, low, close = (
                    checked_endpoint_price(x) for x in (bar.open, bar.high, bar.low, bar.close)
                )
                if not (low <= opening <= high and low <= close <= high):
                    raise ValueError("unsupported_ohlc")
            except ValueError:
                empty = replace(
                    bar, open=None, high=None, low=None, close=None, reasons="unsupported_ohlc"
                )
                row = BarRecord(series, replace(row.value, bar=empty))
        yield row


def _ranked(facts: Iterable[BarRecord | OriginFact], kind: int) -> Iterator[Fact]:
    """Order by availability, then the physical close of the last input, then the kind."""
    for fact in facts:
        if isinstance(fact, BarRecord):
            yield (fact.available_at_us, fact.value.bar.end_us, kind), fact
        elif fact.available_at_us is not None:
            yield (fact.available_at_us, fact.input_refs[-1].end_us, kind), fact


def _identity(series: BarSeriesRef) -> tuple[object, ...]:
    ref = series.dataset
    return (
        ref.instrument_id,
        ref.series_id,
        ref.revision_id,
        ref.manifest_sha256,
        ref.identity_json,
        ref.pin_id,
    )


def source_identity(bars: BarSeriesRef, formation: BarSeriesRef) -> str:
    return digest(
        "hypothesis-source",
        [
            _identity(bars),
            bars.quality.profile_id,
            [(s.config_id, s.lag_us, s.algorithm) for s in (formation, bars)],
        ],
    )


class _Machine:
    def __init__(self, spec: SetupSpec, bars: BarSeriesRef, source_id: str) -> None:
        self.spec = spec
        self.bars = bars
        self.namespace = digest("hypothesis-series", [spec.spec_id, source_id])
        self.long = spec.direction == "long"
        self.active: dict[str, Candidate] = {}
        self.confirmed: list[tuple[Candidate, list[BarRecord]]] = []
        self.events: list[Transition] = []
        self.levels: list[Decimal] = []
        self.swings: dict[Decimal, FeatureResult] = {}
        self.latest_swing: FeatureResult | None = None

    def swing(self, fact: FeatureResult) -> None:
        self.latest_swing = fact
        if fact.value is None:
            self.levels.clear()
            self.swings.clear()
        elif isinstance(fact.value, Decimal):
            if fact.value not in self.swings:
                insort(self.levels, fact.value)
            self.swings[fact.value] = fact

    def breached(self, row: BarRecord) -> None:
        if row.unavailable_reason:
            return
        extreme = row.value.bar.high if self.long else row.value.bar.low
        assert extreme is not None
        cut = bisect_left(self.levels, extreme) if self.long else bisect_right(self.levels, extreme)
        gone = slice(None, cut) if self.long else slice(cut, None)
        for price in self.levels[gone]:
            del self.swings[price]
        del self.levels[gone]

    def _select_target(
        self, candidate: Candidate, row: BarRecord, inputs: tuple[InputBar, ...]
    ) -> None:
        close = row.value.bar.close
        assert close is not None
        latest = self.latest_swing
        strict = self.spec.strict_target_selection
        if self.long:
            index = bisect_right(self.levels, close) if strict else bisect_left(self.levels, close)
        else:
            index = (
                bisect_left(self.levels, close) if strict else bisect_right(self.levels, close)
            ) - 1
        while 0 <= index < len(self.levels):
            level = self.swings[self.levels[index]]
            assert level.available_at_us is not None
            if row.available_at_us - level.available_at_us <= self.spec.target_max_age_us:
                break
            del self.swings[self.levels.pop(index)]
            if not self.long:
                index -= 1
        deadline = None
        if latest is None or latest.unavailable_reason:
            state, reason = "unknown", latest.unavailable_reason if latest else "swing_warmup"
            if latest is not None:
                inputs += tuple(InputBar.from_ref(ref) for ref in latest.input_refs)
        elif not 0 <= index < len(self.levels):
            state, reason = "no_target", "no_qualifying_swing"
        else:
            price = self.levels[index]
            swing = self.swings[price]
            assert swing.available_at_us is not None
            refs = tuple(InputBar.from_ref(ref) for ref in swing.input_refs)
            state, reason = "tracking", "swing_frozen"
            candidate.target = Target(price, swing.event_time_us, swing.available_at_us, refs)
            candidate.next_start, deadline = self._window(
                row.available_at_us, self.spec.target_bars
            )
            candidate.phase, candidate.deadline = state, deadline
            # Every bar of this release was already checked for quality and invalidation.
            candidate.basis_end = row.value.bar.end_us
        if state != "tracking":
            del self.active[candidate.key]
        assert reason is not None
        self.events.append(
            Transition(
                candidate.key,
                "confirmed",
                state,
                reason,
                row.event_time_us,
                row.available_at_us,
                deadline,
                inputs,
                target=candidate.target,
                stop=None if isinstance(candidate.origin, FvgZone) else candidate.stop,
            )
        )

    def _bars(self, phase: str) -> int:
        count = getattr(self.spec, self.spec.phases.get(phase, "target_bars"))
        assert type(count) is int
        return count

    def _window(self, decision: int, count: int) -> tuple[int, int]:
        first = self.bars.close_at_or_after(decision)
        # A theoretical deadline may extend beyond the last supported input date.
        # The spec bounds and the entry grid, at most hourly, keep this UTC offset within int64.
        return first, first + (count + 1) * self.bars.step

    def form(self, fact: OriginFact) -> Candidate | None:
        origin, decision = self.spec.origin(fact), fact.available_at_us
        if origin is None or decision is None:
            return None
        if len(self.active) >= self.spec.active_limit:
            raise ValueError("hypothesis_active_limit")
        key = digest(self.spec.origin_kind, [self.namespace, fact.event_time_us])
        phase = next(iter(self.spec.phases))
        first, deadline = self._window(decision, self._bars(phase))
        self.active[key] = Candidate(
            key, origin, phase, first, deadline, fact.input_refs[-1].end_us, decision
        )
        self.events.append(
            Transition(
                key,
                None,
                phase,
                self.spec.formed_reason,
                fact.event_time_us,
                decision,
                deadline,
                tuple(InputBar.from_ref(ref) for ref in fact.input_refs),
                zone=origin if isinstance(origin, FvgZone) else None,
                level=origin if isinstance(origin, Level) else None,
            )
        )
        return self.active[key]

    def observe(
        self,
        candidate: Candidate,
        row: BarRecord,
        last: BarRecord,
        remaining: list[BarRecord],
        decision: int,
    ) -> None:
        if row.value.bar.end_us <= candidate.basis_end or candidate.phase == "confirmed":
            return
        catchup = row.event_time_us < candidate.next_start
        state, reason = self._decision(candidate, row)
        if catchup:
            if state == "confirmed" or state in self.spec.phases:
                if candidate.phase not in self.spec.premature:
                    return
                state, reason = self.spec.premature[candidate.phase]
            if state == "reached":
                # No bar opened before the decision can prove a touch after it.
                state = "ambiguous"
                reason = (
                    "target_in_decision_bar"
                    if row.value.bar.end_us > candidate.decision
                    else "target_before_decision"
                )
        else:
            candidate.next_start = row.value.bar.end_us
        while state is not None:
            self._record(candidate, state, reason, row, decision, candidate.deadline)
            candidate.basis_end, candidate.decision = row.value.bar.end_us, decision
            if state != "confirmed" and state not in self.spec.phases:
                del self.active[candidate.key]
                return
            candidate.phase = state
            same_candle = state in self.spec.same_candle
            candidate.next_start, candidate.deadline = self._window(
                row.value.bar.end_us if same_candle else decision, self._bars(state)
            )
            if state == "confirmed":
                self.confirmed.append((candidate, remaining))
                if not self.spec.one_entry:
                    self.enter(last, decision)
            if not same_candle:
                return
            state, reason = self._decision(candidate, row)

    def _record(
        self,
        candidate: Candidate,
        state: str,
        reason: str,
        row: BarRecord,
        decision: int,
        deadline: int | None,
        merged_into: str | None = None,
    ) -> None:
        self.events.append(
            Transition(
                candidate.key,
                candidate.phase,
                state,
                reason,
                row.event_time_us,
                decision,
                deadline,
                (InputBar.observation(row),),
                target=candidate.target,
                # A zone already names its far edge.
                stop=None if isinstance(candidate.origin, FvgZone) else candidate.stop,
                merged_into=merged_into,
            )
        )

    def enter(self, last: BarRecord, decision: int) -> None:
        """Turn what this decision confirmed into one entry, or drop it."""
        if not self.confirmed:
            return
        together, self.confirmed = self.confirmed, []
        candidate, remaining = together[0]
        if len(together) > 1:
            candidate = self.spec.lead([c for c, _ in together])
            for other, later in together:
                if other is candidate:
                    remaining = later
                else:
                    self._record(
                        other, "merged", "entry_shared", last, decision, None, candidate.key
                    )
                    del self.active[other.key]
        # Quality and invalidation precede target selection over the entire release.
        for later_bar in remaining:
            state, reason = self._decision(candidate, later_bar)
            if state in ("unknown", "invalidated", "market_closed"):
                self._record(candidate, state, reason, later_bar, decision, candidate.deadline)
                del self.active[candidate.key]
                return
        self._select_target(candidate, last, (InputBar.observation(last),))

    def _decision(self, candidate: Candidate, row: BarRecord) -> tuple[str | None, str]:
        if (
            row.event_time_us > candidate.next_start
            and candidate.next_start + self.bars.step < candidate.deadline
        ):
            return "unknown", "missing_slot"
        if row.event_time_us >= candidate.next_start and row.available_at_us >= candidate.deadline:
            return "expired", self.spec.expired_reasons.get(candidate.phase, "window_expired")
        if reason := row.unavailable_reason:
            return (
                "market_closed" if reason == "declared_closed" else "unknown"
            ), row.value.bar.reasons or reason
        bar = row.value.bar
        opening, high, low, close = bar.open, bar.high, bar.low, bar.close
        assert opening is not None and high is not None and low is not None and close is not None
        if candidate.phase in self.spec.phases:
            return self.spec.advance(candidate, CandlePrices(opening, high, low, close))
        assert candidate.stop is not None
        invalid = self.spec.broken(close, candidate.stop)
        if candidate.target is not None:
            price = candidate.target.price
            tip = high if self.long else low
            hit = (tip > price if self.long else tip < price) or (
                self.spec.target_hit_inclusive and tip == price
            )
            if hit:
                return (
                    ("ambiguous", "target_and_invalidation")
                    if invalid
                    else ("reached", "target_touched")
                )
        return ("invalidated", self.spec.stop_reason) if invalid else (None, "")


def evaluate(
    spec: SetupSpec,
    observation_series: BarSeriesRef,
    observations: Iterable[BarRecord],
    *,
    as_of_us: int,
    zone_series: BarSeriesRef | None = None,
    zone_bars: Iterable[BarRecord] | None = None,
) -> HypothesisResult:
    """Consume the entry candles and, on another timeframe, the setup candles of the same data."""
    utc_us(as_of_us, endpoint=True)
    bars = observation_series
    formation = zone_series if zone_series is not None else bars
    if spec.observation_tf_s != bars.timeframe_s or spec.zone_tf_s != formation.timeframe_s:
        raise ValueError("hypothesis_timeframe_mismatch")
    if (zone_series is None) != (zone_bars is None) or (
        zone_bars is not None and bars.timeframe_s == formation.timeframe_s
    ):
        raise ValueError("hypothesis_zone_stream_mismatch")
    if (
        _identity(formation) != _identity(bars)
        or formation.quality.profile_id != bars.quality.profile_id
    ):
        raise ValueError("hypothesis_source_mismatch")
    if any(s.fx and not s.variable_release for s in (bars, formation)):
        raise ValueError("hypothesis_requires_fx_release_schedule")
    source_id = source_identity(bars, formation)
    rows = admitted(observations, bars, as_of_us)
    zone_rows: Iterator[BarRecord]
    if zone_bars is None:
        zone_rows, rows = tee(rows)
    else:
        zone_rows = admitted(zone_bars, formation, as_of_us)
    rows, swing_rows = tee(rows)
    machine = _Machine(spec, bars, source_id)
    streams = (
        _ranked(iter_swings(swing_rows, FeatureSeriesRef(bars, spec.swing_spec())), SWING),
        _ranked(rows, BAR),
        _ranked(spec.detect(zone_rows, formation), ORIGIN),
    )
    recent: deque[BarRecord] = deque()
    for decision, facts in groupby(merge(*streams, key=itemgetter(0)), key=lambda f: f[0][0]):
        group = [(key[2], fact) for key, fact in facts]
        batch = [fact for _, fact in group if isinstance(fact, BarRecord)]
        for kind, fact in group:
            if kind == SWING:
                assert isinstance(fact, FeatureResult)
                machine.swing(fact)
            elif isinstance(fact, BarRecord):
                machine.breached(fact)
        index = 0
        for kind, fact in group:
            if isinstance(fact, BarRecord):
                recent.append(fact)
                index += 1
                for candidate in tuple(machine.active.values()):
                    machine.observe(candidate, fact, batch[-1], batch[index:], decision)
            elif kind == ORIGIN:
                end = fact.input_refs[-1].end_us
                while recent and recent[0].value.bar.end_us <= end:
                    recent.popleft()
                formed = machine.form(fact)
                if formed is not None:
                    for previous in recent:
                        machine.observe(formed, previous, previous, [], decision)
                        if formed.key not in machine.active:
                            break
        if batch:
            machine.enter(batch[-1], decision)
    censored = tuple(Censored(c.key, c.phase, c.deadline) for c in machine.active.values())
    series = (bars,) if zone_series is None else (bars, formation)
    return HypothesisResult(spec, source_id, series, as_of_us, tuple(machine.events), censored)
