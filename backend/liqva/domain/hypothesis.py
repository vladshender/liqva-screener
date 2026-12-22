"""Causal, historical-only evaluation on completed SDK bars."""

from bisect import bisect_left, bisect_right, insort
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from decimal import Context, Decimal
from heapq import merge
from itertools import tee

from liqva.domain.event_study import checked_endpoint_price
from liqva.domain.features import (
    BarRecord,
    BarSeriesRef,
    FeatureResult,
    FeatureSeriesRef,
    iter_swings,
)
from liqva.domain.fvg import FvgResult, FvgSeriesRef, FvgZone, iter_fvgs
from liqva.domain.hypothesis_types import (
    Censored,
    HypothesisResult,
    HypothesisSpec,
    InputBar,
    Target,
    Transition,
)
from liqva.domain.v2 import digest, utc_us


@dataclass
class _Candidate:
    key: str
    zone: FvgZone
    phase: str
    next_start: int
    deadline: int
    target: Target | None = None


def _input(records: Iterable[BarRecord], series: BarSeriesRef, cutoff: int) -> Iterator[BarRecord]:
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


def _formations(records: Iterable[BarRecord], series: FvgSeriesRef) -> Iterator[FvgResult]:
    for result in iter_fvgs(records, series):
        if result.available_at_us is not None:
            yield result


def _order(fact: FvgResult | FeatureResult | BarRecord) -> tuple[int, int, int]:
    if isinstance(fact, BarRecord):
        return fact.available_at_us, fact.value.bar.end_us, 1
    assert fact.available_at_us is not None
    return fact.available_at_us, fact.input_refs[-1].end_us, 2 if isinstance(fact, FvgResult) else 0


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


class _Machine:
    def __init__(self, spec: HypothesisSpec, bars: BarSeriesRef, source_id: str) -> None:
        self.spec = spec
        self.bars = bars
        self.namespace = digest("hypothesis-series", [spec.spec_id, source_id])
        self.long = spec.direction == "long"
        self.active: dict[str, _Candidate] = {}
        self.events: list[Transition] = []
        self.math = Context(prec=100)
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

    def _select_target(
        self, candidate: _Candidate, row: BarRecord, inputs: tuple[InputBar, ...]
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
            if row.available_at_us - swing.available_at_us > self.spec.target_max_age_us:
                state, reason = "unknown", "stale_swing"
                inputs += refs
            else:
                state, reason = "tracking", "swing_frozen"
                candidate.target = Target(price, swing.event_time_us, swing.available_at_us, refs)
                candidate.next_start, deadline = self._window(
                    row.available_at_us, self.spec.target_bars
                )
                candidate.phase, candidate.deadline = state, deadline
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
            )
        )

    def _window(self, decision: int, count: int) -> tuple[int, int]:
        first = self.bars.close_at_or_after(decision)
        # A theoretical deadline may extend beyond the last supported input date.
        # The spec bounds and the 5m grid keep this UTC offset within int64.
        return first, first + (count + 1) * self.bars.step

    def form(self, fvg: FvgResult) -> None:
        zone, decision = fvg.value, fvg.available_at_us
        if not isinstance(zone, FvgZone) or decision is None:
            return
        if len(self.active) >= self.spec.active_limit:
            raise ValueError("hypothesis_active_limit")
        key = digest("hypothesis-zone", [self.namespace, fvg.event_time_us])
        first, deadline = self._window(decision, self.spec.return_bars)
        self.active[key] = _Candidate(key, zone, "await_return", first, deadline)
        self.events.append(
            Transition(
                key,
                None,
                "await_return",
                "fvg_formed",
                fvg.event_time_us,
                decision,
                deadline,
                tuple(InputBar.from_ref(ref) for ref in fvg.input_refs),
                zone=zone,
            )
        )

    def observe(self, row: BarRecord) -> None:
        for candidate in tuple(self.active.values()):
            if row.event_time_us < candidate.next_start:
                continue
            state, reason = self._decision(candidate, row)
            candidate.next_start = row.value.bar.end_us
            if state is None:
                continue
            inputs = (InputBar.observation(row),)
            self.events.append(
                Transition(
                    candidate.key,
                    candidate.phase,
                    state,
                    reason,
                    row.event_time_us,
                    row.available_at_us,
                    candidate.deadline,
                    inputs,
                    target=candidate.target,
                )
            )
            if state == "await_rejection":
                candidate.phase = state
                candidate.next_start, candidate.deadline = self._window(
                    row.available_at_us, self.spec.rejection_bars
                )
            elif state == "confirmed":
                self._select_target(candidate, row, inputs)
            else:
                del self.active[candidate.key]

    def _decision(self, candidate: _Candidate, row: BarRecord) -> tuple[str | None, str]:
        if (
            row.event_time_us > candidate.next_start
            and candidate.next_start + self.bars.step < candidate.deadline
        ):
            return "unknown", "missing_slot"
        if row.available_at_us >= candidate.deadline:
            return "expired", "window_expired"
        if reason := row.unavailable_reason:
            return "unknown", row.value.bar.reasons or reason
        bar, spec = row.value.bar, self.spec
        opening, high, low, close = bar.open, bar.high, bar.low, bar.close
        assert opening is not None and high is not None and low is not None and close is not None
        near, far = (
            (candidate.zone.upper, candidate.zone.lower)
            if self.long
            else (candidate.zone.lower, candidate.zone.upper)
        )
        invalid = (close < far if self.long else close > far) or (
            close == far and not spec.strict_invalidation_close
        )
        if candidate.target is not None:
            price = candidate.target.price
            tip = high if self.long else low
            hit = (tip > price if self.long else tip < price) or (
                spec.target_hit_inclusive and tip == price
            )
            if hit and invalid:
                return "ambiguous", "target_and_invalidation"
            if hit:
                return "reached", "target_touched"
            if not invalid:
                return None, ""
        if invalid:
            return "invalidated", "close_beyond_far"
        if candidate.phase == "await_return":
            tip = low if self.long else high
            if (tip < near if self.long else tip > near) or (spec.return_inclusive and tip == near):
                return "await_rejection", "returned_to_near"
        else:
            contact = low <= candidate.zone.upper and high >= candidate.zone.lower
            beyond = (close > near if self.long else close < near) or (
                close == near and not spec.strict_rejection_close
            )
            wick = (
                self.math.subtract(min(opening, close), low)
                if self.long
                else self.math.subtract(high, max(opening, close))
            )
            spread = self.math.subtract(high, low)
            if (
                (contact or not spec.require_zone_contact)
                and beyond
                and high > low
                and self.math.multiply(wick, spec.wick_denominator)
                >= self.math.multiply(spread, spec.wick_numerator)
            ):
                return "confirmed", "rejection_candle"
        return None, ""


def evaluate(
    spec: HypothesisSpec,
    observation_series: BarSeriesRef,
    observations: Iterable[BarRecord],
    *,
    as_of_us: int,
    zone_series: BarSeriesRef | None = None,
    zone_bars: Iterable[BarRecord] | None = None,
) -> HypothesisResult:
    """Consume a single observation stream and, for 1h/5m, its pinned 1h sibling."""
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
    source_id = digest(
        "hypothesis-source",
        [
            _identity(bars),
            bars.quality.profile_id,
            [(s.config_id, s.lag_us, s.algorithm) for s in (formation, bars)],
        ],
    )
    rows = _input(observations, bars, as_of_us)
    zone_rows: Iterator[BarRecord]
    if zone_bars is None:
        zone_rows, rows = tee(rows)
    else:
        zone_rows = _input(zone_bars, formation, as_of_us)
    zones = _formations(zone_rows, FvgSeriesRef(formation, spec.fvg_spec()))
    rows, swing_rows = tee(rows)
    swings = (
        s
        for s in iter_swings(swing_rows, FeatureSeriesRef(bars, spec.swing_spec()))
        if s.available_at_us is not None
    )
    machine = _Machine(spec, bars, source_id)
    streams: tuple[Iterable[BarRecord | FvgResult | FeatureResult], ...] = (rows, zones, swings)
    for fact in merge(*streams, key=_order):
        if isinstance(fact, BarRecord):
            machine.observe(fact)
        elif isinstance(fact, FeatureResult):
            machine.swing(fact)
        else:
            machine.form(fact)
    censored = tuple(Censored(c.key, c.phase, c.deadline) for c in machine.active.values())
    series = (bars,) if zone_series is None else (bars, formation)
    return HypothesisResult(spec, source_id, series, as_of_us, tuple(machine.events), censored)
