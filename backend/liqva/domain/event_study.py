"""Bounded descriptive labels over completed crypto bars; no execution or storage."""

from bisect import bisect_left, bisect_right
from collections import Counter
from collections.abc import Callable, Iterable, Iterator
from dataclasses import asdict, dataclass, field
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from functools import cached_property
from heapq import merge
from typing import Literal

from liqva.domain.event_source import EventResult, EventSeries, detector_for
from liqva.domain.features import FX_STUDY_LAG_US, BarRecord, BarRef
from liqva.domain.path_outcome import (
    Barriers,
    PathOutcome,
    PathTracker,
    outcome_return,
    rounded as _rounded,
    unavailable,
)
from liqva.domain.study_baseline import baseline_slots
from liqva.domain.v2 import MAX_TIME_US, TimeRange, digest, utc_us

ALGORITHM = "completed-close-event-study-v1"
NUMERIC = "decimal100-half-even-scale12-mean-of-rounded-v1"
AVAILABILITY = "latest-final-not-point-in-time"
MAX_HORIZONS = 8
MAX_ANCHORS = 256
MAX_PENDING = 128
MAX_RESULTS = 2048
MAX_BATCH = 4096
MAX_INPUT = 100_000
MAX_STREAM_ANCHORS = 1024
MAX_STREAM_RESULTS = 4096
Cohort = Literal["event", "control", "baseline"]
StudyFeature = EventResult


def _wire(value: object) -> object:
    if isinstance(value, Decimal):
        return format(value, "f")
    if type(value) is int:
        return str(value)
    if isinstance(value, dict):
        return {k: _wire(v) for k, v in value.items()}
    if isinstance(value, (tuple, list)):
        return [_wire(v) for v in value]
    return value


@dataclass(frozen=True)
class StudyProtocol:
    series: EventSeries
    range: TimeRange
    horizons_us: tuple[int, ...]
    max_delay_us: int
    controls_us: tuple[int, ...]
    overlap: Literal["allow", "reject"]
    basis: Literal["completed-close"] = "completed-close"
    # E3-pre (LQA-06): opt-in path outcomes. None keeps the protocol id and payload of
    # every protocol created before path outcomes existed.
    path_barriers: Barriers | None = None
    baseline: Literal[True] | None = None
    fx_release_delays: tuple[tuple[int, int], ...] | None = None

    def __post_init__(self) -> None:
        try:
            detector_for(self.series)
        except ValueError:
            raise ValueError("invalid_study_protocol") from None
        if (
            not isinstance(self.range, TimeRange)
            or not isinstance(self.horizons_us, tuple)
            or not 1 <= len(self.horizons_us) <= MAX_HORIZONS
            or any(type(h) is not int or not 0 < h <= MAX_TIME_US for h in self.horizons_us)
            or tuple(sorted(set(self.horizons_us))) != self.horizons_us
            or type(self.max_delay_us) is not int
            or not 0 <= self.max_delay_us <= MAX_TIME_US
            or not isinstance(self.controls_us, tuple)
            or len(self.controls_us) > MAX_ANCHORS
            or any(type(t) is not int or not self.range.contains(t) for t in self.controls_us)
            or tuple(sorted(set(self.controls_us))) != self.controls_us
            or self.overlap not in ("allow", "reject")
            or self.basis != "completed-close"
            or not (self.path_barriers is None or isinstance(self.path_barriers, Barriers))
            or (self.baseline is not None and self.baseline is not True)
        ):
            raise ValueError("invalid_study_protocol")
        if self.series.bars.variable_release != (self.fx_release_delays is not None):
            raise ValueError("study_release_policy")
        if self.fx_release_delays is not None:
            self.release_grid  # Validate the bounded schedule on construction.

    def _fields(self) -> dict[str, object]:
        fields = asdict(self)
        if self.path_barriers is None:
            del fields["path_barriers"]
        if self.baseline is None:
            del fields["baseline"]
        if self.fx_release_delays is None:
            del fields["fx_release_delays"]
        return fields

    @cached_property
    def release_grid(self) -> tuple[tuple[int, ...], tuple[int, ...]]:
        delays = self.fx_release_delays
        if not isinstance(delays, tuple):
            raise ValueError("study_release_policy")
        from liqva.fx_m1 import buckets

        ends = tuple(b.end_us for b in buckets(self.range, self.series.bars.timeframe_s))
        if len(delays) > len(ends):
            raise ValueError("study_release_delay")
        releases = list(ends)
        previous = -1
        for row in delays:
            if not isinstance(row, tuple) or len(row) != 2:
                raise ValueError("study_release_delay")
            index, delay = row
            if (
                type(index) is not int
                or type(delay) is not int
                or not previous < index < len(ends)
                or not 0 < delay <= FX_STUDY_LAG_US
            ):
                raise ValueError("study_release_delay")
            releases[index] += delay
            utc_us(releases[index], endpoint=True)
            previous = index
        if any(a > b for a, b in zip(releases, releases[1:])):
            raise ValueError("study_release_order")
        return ends, tuple(releases)

    def release_at(self, end: int) -> int:
        if self.fx_release_delays is None:
            return end + self.series.bars.lag_us
        ends, releases = self.release_grid
        index = bisect_left(ends, end)
        if index == len(ends) or ends[index] != end:
            raise ValueError("study_release_bar")
        return releases[index]

    @property
    def cohorts(self) -> tuple[Cohort, ...]:
        return ("event", "control", "baseline") if self.baseline else ("event", "control")

    def baseline_times(self) -> tuple[int, ...]:
        if not self.baseline:
            return ()
        bars = self.series.bars
        if bars.fx:
            from liqva.fx_m1 import buckets
            from liqva.domain.study_baseline import spaced_slots

            closed = [span.range for span in bars.quality.spans if span.coverage == "excluded"]
            closes = tuple(
                self.release_at(bucket.end_us)
                for bucket in buckets(self.range, bars.timeframe_s)
                if not any(span.start_us <= bucket.start_us < span.end_us for span in closed)
            )
            return spaced_slots(
                closes,
                self.range.end_us,
                self.horizons_us[-1] + 2 * self.max_delay_us,
                bars.step,
                min(256, MAX_STREAM_RESULTS // (4 * len(self.horizons_us))),
            )
        return baseline_slots(
            self.range,
            bars.step,
            bars.lag_us,
            self.horizons_us[-1] + 2 * self.max_delay_us,
            min(256, MAX_STREAM_RESULTS // (4 * len(self.horizons_us))),
        )

    @property
    def protocol_id(self) -> str:
        return digest(
            "study-protocol", {"algorithm": ALGORITHM, "numeric": NUMERIC, **self._fields()}
        )

    @property
    def input_ref_id(self) -> str:
        return digest("study-input", asdict(self.series))

    def payload(self) -> object:
        return _wire(self._fields())


@dataclass(frozen=True)
class Endpoint:
    bar_start_us: int
    bar_end_us: int
    available_at_us: int
    price: Decimal


@dataclass(frozen=True)
class Anchor:
    cohort: Cohort
    event_time_us: int
    available_at_us: int
    input_refs: tuple[BarRef, ...] = ()


@dataclass(frozen=True)
class Outcome:
    cohort: Cohort
    event_time_us: int
    available_at_us: int
    horizon_us: int
    start: Endpoint | None
    end: Endpoint | None
    return_ratio: Decimal | None
    reason: str | None
    input_refs: tuple[BarRef, ...]
    path: PathOutcome | None = None  # Present only when the protocol has path_barriers.

    def payload(self) -> object:
        # The protocol supplies the common series; do not repeat its quality spans per ref.
        return _wire(
            {
                "cohort": self.cohort,
                "event_time_us": self.event_time_us,
                "available_at_us": self.available_at_us,
                "horizon_us": self.horizon_us,
                "start": asdict(self.start) if self.start else None,
                "end": asdict(self.end) if self.end else None,
                "return_ratio": self.return_ratio,
                "reason": self.reason,
                "input_refs": [
                    {
                        "start_us": r.start_us,
                        "end_us": r.end_us,
                        "available_at_us": r.available_at_us,
                        "coverage": r.coverage,
                        "reasons": r.reasons,
                    }
                    for r in self.input_refs
                ],
                **({"path": self.path.payload()} if self.path is not None else {}),
            }
        )


@dataclass(frozen=True)
class Summary:
    cohort: Cohort
    horizon_us: int
    anchors: int
    eligible: int
    censored: int
    excluded: int
    overlap_rejected: int
    mean_return: Decimal | None
    mean_denominator: int
    censored_reasons: tuple[tuple[str, int], ...]

    def payload(self) -> dict[str, object]:
        return {
            **asdict(self),
            "horizon_us": str(self.horizon_us),
            "mean_return": _wire(self.mean_return),
            "censored_reasons": dict(self.censored_reasons),
        }


@dataclass
class SummaryCounts:
    eligible: int = 0
    total: Decimal = Decimal(0)
    reasons: Counter[str] = field(default_factory=Counter)

    def add(self, ratio: Decimal | None, reason: str | None, numeric: Context) -> None:
        if ratio is None:
            assert reason is not None
            self.reasons[reason] += 1
        else:
            self.eligible += 1
            # Scale-12 returns from DECIMAL(38,8) prices need at most 50 digits.
            # Even summing the full outcome cap is exact in precision 100.
            self.total = numeric.add(self.total, ratio)

    def summary(self, cohort: Cohort, horizon: int) -> Summary:
        censored = self.reasons.total()
        with localcontext(Context(prec=100, rounding=ROUND_HALF_EVEN)):
            mean = _rounded(self.total / self.eligible) if self.eligible else None
        return Summary(
            cohort,
            horizon,
            self.eligible + censored,
            self.eligible,
            censored,
            self.reasons["excluded"],
            self.reasons["overlap_rejected"],
            mean,
            self.eligible,
            tuple(sorted(self.reasons.items())),
        )


@dataclass(frozen=True)
class StudyResult:
    protocol: StudyProtocol
    outcomes: tuple[Outcome, ...]
    summaries: tuple[Summary, ...]

    def payload(self) -> dict[str, object]:
        payload: dict[str, object] = {
            "algorithm": ALGORITHM,
            "numeric_profile": NUMERIC,
            "protocol_id": self.protocol.protocol_id,
            "input_ref_id": self.protocol.input_ref_id,
            "protocol": self.protocol.payload(),
            "availability": AVAILABILITY,
            "interpretation": "descriptive price return, not trade PnL or evidence of edge",
            "outcomes": [o.payload() for o in self.outcomes],
            "summaries": [s.payload() for s in self.summaries],
        }
        return {**payload, "result_id": digest("study-result", payload)}


def _events(features: Iterable[StudyFeature], protocol: StudyProtocol) -> Iterator[Anchor]:
    previous = (-1, -1)
    tail_event, tail_count = -1, 0
    detector = detector_for(protocol.series)
    _, right = detector.window(protocol.series.spec)
    for count, feature in enumerate(features, 1):
        if count > MAX_INPUT:
            raise ValueError("study_feature_limit")
        if not isinstance(feature, detector.result_type) or feature.series != protocol.series:
            raise ValueError("study_feature_ref_mismatch")
        available = feature.available_at_us
        if available is None:
            tail_count += 1
            if tail_count > right or feature.event_time_us <= max(tail_event, previous[1]):
                raise ValueError("study_feature_tail_order")
            tail_event = feature.event_time_us
            continue
        key = (available, feature.event_time_us)
        if tail_count or key <= previous:
            raise ValueError("study_feature_order")
        previous = key
        if detector.detected(feature.value) and protocol.range.contains(available):
            yield Anchor("event", feature.event_time_us, available, feature.input_refs)


def _anchors(features: Iterable[StudyFeature], protocol: StudyProtocol) -> Iterator[Anchor]:
    baseline = protocol.baseline_times()
    yield from merge(
        _events(features, protocol),
        (Anchor("control", time, time) for time in protocol.controls_us),
        (Anchor("baseline", time, time) for time in baseline),
        key=lambda anchor: anchor.available_at_us,
    )


@dataclass
class _Pending:
    anchor: Anchor
    horizon: int
    expected: int
    start: Endpoint | None = None
    end_close: int | None = None  # Physical close of the scheduled exit bar.
    tracker: PathTracker | None = None


def scheduled_close(target: int, protocol: StudyProtocol) -> int:
    bars = protocol.series.bars
    return bars.close_at_or_after(max(1, target - bars.lag_us)) + bars.lag_us


def scheduled_bar(target: int, protocol: StudyProtocol) -> tuple[int, int] | None:
    """Return (physical close, release) of the bar priced for a target.

    Bars can share one FX release. The latest close of the first release at or after
    the target is the current price then; earlier bars of the group are already stale.
    """
    if protocol.fx_release_delays is None:
        release = scheduled_close(target, protocol)
        return release - protocol.series.bars.lag_us, release
    ends, releases = protocol.release_grid
    index = bisect_left(releases, target)
    if index == len(ends) or releases[index] >= protocol.range.end_us:
        return None
    release = releases[index]
    return ends[bisect_right(releases, release) - 1], release


def reserve_anchor(
    protocol: StudyProtocol, available_at_us: int, reserved_until: int
) -> tuple[bool, int]:
    """Return the rejection and next reservation for one anchor in cohort order."""
    if protocol.overlap == "reject" and available_at_us < reserved_until:
        return True, reserved_until
    return False, available_at_us + max(protocol.horizons_us) + 2 * protocol.max_delay_us


def checked_endpoint_price(price: object) -> Decimal:
    # Bound formatting/all arithmetic to the accepted positive DECIMAL(38,8) domain.
    if (
        not isinstance(price, Decimal)
        or not price.is_finite()
        or price <= 0
        or price.adjusted() >= 30
        or not isinstance(price.as_tuple().exponent, int)
        or int(price.as_tuple().exponent) < -8
        or len(price.as_tuple().digits) > 38
    ):
        raise ValueError("invalid_study_endpoint_price")
    return price


def study(
    bar_batches: Iterable[tuple[BarRecord, ...]],
    feature_results: Iterable[StudyFeature],
    protocol: StudyProtocol,
) -> StudyResult:
    """Return only after both caller-owned inputs exhaust; failures return no result.

    Detector inputs are independent of this forward label stage. One lookahead anchor,
    current input batch, <=128 pending horizon states and <=2048 outcomes retained.
    """
    outcomes: list[Outcome] = []
    if isinstance(protocol, StudyProtocol) and protocol.baseline:
        raise ValueError("study_baseline_requires_stream")
    summaries = _run_study(
        bar_batches, feature_results, protocol, outcomes.append, MAX_ANCHORS, MAX_RESULTS
    )
    ordered = tuple(
        sorted(outcomes, key=lambda o: (o.cohort, o.available_at_us, o.event_time_us, o.horizon_us))
    )
    return StudyResult(protocol, ordered, summaries)


def study_stream(
    bar_batches: Iterable[tuple[BarRecord, ...]],
    feature_results: Iterable[StudyFeature],
    protocol: StudyProtocol,
    *,
    on_outcome: Callable[[Outcome], None],
) -> tuple[Summary, ...]:
    """Send provisional outcomes in resolution order, then return summaries on exhaustion.

    Callback and input exceptions propagate. The caller owns resources and discards
    any staged outcomes on failure. This call does not retain emitted outcomes.
    """
    return _run_study(
        bar_batches, feature_results, protocol, on_outcome, MAX_STREAM_ANCHORS, MAX_STREAM_RESULTS
    )


def _run_study(
    bar_batches: Iterable[tuple[BarRecord, ...]],
    feature_results: Iterable[StudyFeature],
    protocol: StudyProtocol,
    emit: Callable[[Outcome], None],
    anchor_limit: int,
    outcome_limit: int,
) -> tuple[Summary, ...]:
    if not isinstance(protocol, StudyProtocol):
        raise ValueError("invalid_study_protocol")
    anchors = iter(_anchors(feature_results, protocol))
    upcoming = next(anchors, None)
    pending: list[_Pending] = []
    summaries = {(c, h): SummaryCounts() for c in protocol.cohorts for h in protocol.horizons_us}
    numeric = Context(prec=100, rounding=ROUND_HALF_EVEN)
    reserved = dict.fromkeys(protocol.cohorts, -1)
    anchor_count = outcome_count = 0

    def finish(state: _Pending, reason: str | None, end: Endpoint | None = None) -> None:
        nonlocal outcome_count
        if outcome_count >= outcome_limit:
            raise ValueError("study_result_limit")
        ratio = None
        if end is not None:
            assert state.start is not None and reason is None
            ratio = outcome_return(state.start.price, end.price)
        a = state.anchor
        path = None
        if protocol.path_barriers is not None:
            path = (
                state.tracker.result()
                if reason is None and state.tracker is not None
                else unavailable("outcome_unavailable")
            )
        outcome = Outcome(
            a.cohort,
            a.event_time_us,
            a.available_at_us,
            state.horizon,
            state.start,
            end,
            ratio,
            reason,
            a.input_refs,
            path,
        )
        summaries[a.cohort, state.horizon].add(ratio, reason, numeric)
        outcome_count += 1
        emit(outcome)

    def add(anchor: Anchor) -> None:
        nonlocal anchor_count
        anchor_count += 1
        if anchor_count > anchor_limit:
            raise ValueError("study_anchor_limit")
        rejected, reserved[anchor.cohort] = reserve_anchor(
            protocol, anchor.available_at_us, reserved[anchor.cohort]
        )
        scheduled = scheduled_bar(anchor.available_at_us, protocol)
        for horizon in protocol.horizons_us:
            state = _Pending(anchor, horizon, scheduled[0] if scheduled else 0)
            if rejected:
                finish(state, "overlap_rejected")
            elif scheduled is None:
                finish(state, "missing_prefix")
            elif scheduled[1] - anchor.available_at_us > protocol.max_delay_us:
                finish(state, "excess_start_delay")
            else:
                if len(pending) >= MAX_PENDING:
                    raise ValueError("study_pending_limit")
                pending.append(state)

    previous_close = previous_release = -1
    observations = 0
    for batch_count, batch in enumerate(bar_batches, 1):
        if batch_count > MAX_INPUT:
            raise ValueError("study_batch_count_limit")
        if not isinstance(batch, tuple) or len(batch) > MAX_BATCH:
            raise ValueError("study_batch_limit_or_type")
        for record in batch:
            observations += 1
            if observations > MAX_INPUT:
                raise ValueError("study_observation_limit")
            if not isinstance(record, BarRecord) or record.series != protocol.series.bars:
                raise ValueError("study_bar_ref_mismatch")
            available = record.available_at_us
            utc_us(available, endpoint=True)
            bar = record.value.bar
            if (
                bar.end_us <= previous_close
                or available < previous_release
                or available != protocol.release_at(bar.end_us)
            ):
                raise ValueError("study_bar_order")
            previous_close, previous_release = bar.end_us, available
            if not protocol.range.contains(available):
                continue
            while upcoming is not None and upcoming.available_at_us <= available:
                add(upcoming)
                upcoming = next(anchors, None)
            remaining = []
            for state in pending:
                if bar.end_us < state.expected:
                    remaining.append(state)
                    continue
                if bar.end_us > state.expected:
                    finish(state, "missing_prefix" if state.start is None else "gap")
                    continue
                reason = bar.coverage if bar.coverage != "complete" else record.unavailable_reason
                if reason:
                    finish(state, "excluded" if protocol.series.bars.fx else reason)
                    continue
                endpoint = Endpoint(
                    bar.start_us, bar.end_us, available, checked_endpoint_price(bar.close)
                )
                if state.start is None:
                    state.start = endpoint
                    if protocol.path_barriers is not None:
                        state.tracker = PathTracker(endpoint.price, protocol.path_barriers)
                    target = available + state.horizon
                    end = scheduled_bar(target, protocol)
                    if end is not None and end[1] - target > protocol.max_delay_us:
                        finish(state, "excess_end_delay")
                        continue
                    state.end_close = end[0] if end is not None else None
                else:
                    if state.tracker is not None:
                        state.tracker.add(bar, available)
                    if bar.end_us == state.end_close:
                        finish(state, None, endpoint)
                        continue
                state.expected = protocol.series.bars.close_at_or_after(bar.end_us + 1)
                remaining.append(state)
            pending = remaining
    # Exhaust and validate the feature stream even when bars are empty/shorter.
    while upcoming is not None:
        add(upcoming)
        upcoming = next(anchors, None)
    for state in pending:
        reason = (
            "missing_prefix"
            if state.start is None
            else (
                "horizon_outside_range"
                if state.start.available_at_us + state.horizon >= protocol.range.end_us
                else "missing_end"
            )
        )
        finish(state, reason)
    return tuple(counts.summary(cohort, horizon) for (cohort, horizon), counts in summaries.items())
