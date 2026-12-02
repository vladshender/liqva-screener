"""Bounded backward availability lookup; no skipping nulls or filling missing slots."""

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass

from liqva.domain.features import BarRecord, BarSeriesRef, FeatureResult, FeatureSeriesRef
from liqva.domain.v2 import MAX_TIME_US, utc_us

Record = BarRecord | FeatureResult
SeriesRef = BarSeriesRef | FeatureSeriesRef
ASOF_POLICY = "backward-inclusive-last-event-no-fill-v1"


@dataclass(frozen=True)
class AsOfMatch:
    series: SeriesRef
    record: Record | None
    unavailable_reason: str | None
    candidate_event_time_us: int | None
    candidate_available_at_us: int | None


class AsOfCursor:
    """Input strictly increases by (available_at,event_time); equal availability
    selects the greatest event_time. Exact duplicate keys and backward input reject.
    Cutoff and max_age edges are inclusive. Missing next scheduled slot blocks fill.
    Holds only the candidate and one future record. Caller closes owned input.
    """

    def __init__(
        self,
        records: Iterable[Record],
        series: SeriesRef,
        *,
        max_age_us: int,
        check: Callable[[], None] = lambda: None,
    ) -> None:
        if type(max_age_us) is not int or not 0 <= max_age_us <= MAX_TIME_US:
            raise ValueError("invalid_asof_max_age")
        if not isinstance(series, (BarSeriesRef, FeatureSeriesRef)):
            raise ValueError("invalid_asof_series")
        self.source = iter(records)
        self.series, self.max_age_us, self.check = series, max_age_us, check
        self.latest: Record | None = None
        self.future: Record | None = None
        self.previous_key = (-1, -1)
        self.previous_cutoff = -1
        self.exhausted = False
        self.failed = False
        self.tail_count = 0
        self.tail_event = -1

    def _advance(self) -> None:
        if self.exhausted:
            return
        while True:
            self.check()
            try:
                record = next(self.source)
            except StopIteration:
                self.exhausted = True
                return
            if not isinstance(record, (BarRecord, FeatureResult)) or record.series != self.series:
                raise ValueError("asof_input_ref_mismatch")
            if record.available_at_us is not None:
                if self.tail_count:
                    raise ValueError("available_record_after_unconfirmed_tail")
                break
            # Unconfirmed tails have no availability, so cannot be as-of candidates.
            # They must be a bounded terminal diagnostic suffix, not skipped nulls.
            self.tail_count += 1
            if (
                not isinstance(self.series, FeatureSeriesRef)
                or self.tail_count > self.series.spec.right
                or record.event_time_us <= max(self.tail_event, self.previous_key[1])
            ):
                raise ValueError("invalid_unconfirmed_tail_order")
            self.tail_event = record.event_time_us
        key = (record.available_at_us, record.event_time_us)
        if key <= self.previous_key:
            raise ValueError("nonmonotone_asof_input")
        self.previous_key, self.future = key, record

    def lookup(self, cutoff_us: int) -> AsOfMatch:
        utc_us(cutoff_us, endpoint=True)
        if cutoff_us < self.previous_cutoff:
            raise ValueError("nonmonotone_asof_cutoff")
        if self.failed:
            raise ValueError("failed_asof_cursor")
        self.previous_cutoff = cutoff_us
        try:
            self.check()
            if self.future is None:
                self._advance()
            while self.future is not None:
                assert self.future.available_at_us is not None
                if self.future.available_at_us > cutoff_us:
                    break
                self.latest, self.future = self.future, None
                self._advance()
        except BaseException:
            self.failed = True
            raise
        candidate = self.latest
        reason = "no_available_record"
        if candidate is not None:
            assert candidate.available_at_us is not None
            age = cutoff_us - candidate.available_at_us
            bars = self.series.bars if isinstance(self.series, FeatureSeriesRef) else self.series
            if age > self.max_age_us:
                reason = "stale"
            elif candidate.unavailable_reason is not None:
                reason = candidate.unavailable_reason
            elif age >= bars.step:
                reason = "missing_slot"
            else:
                reason = ""
        return AsOfMatch(
            self.series,
            candidate if not reason else None,
            reason or None,
            candidate.event_time_us if candidate else None,
            candidate.available_at_us if candidate else None,
        )


@dataclass(frozen=True)
class AsOfJoin:
    cutoff_us: int
    matches: tuple[AsOfMatch, ...]
    policy: str = ASOF_POLICY

    @property
    def eligible(self) -> bool:
        return all(m.record is not None for m in self.matches)

    @property
    def records(self) -> tuple[Record | None, ...]:
        # Shared eligibility is explicit, without mutating standalone selections.
        return (
            tuple(m.record for m in self.matches) if self.eligible else (None,) * len(self.matches)
        )


def iter_asof_join(
    cutoffs: Iterable[int],
    cursors: tuple[AsOfCursor, ...],
) -> Iterator[AsOfJoin]:
    if (
        not isinstance(cursors, tuple)
        or not 1 <= len(cursors) <= 16
        or len({c.series for c in cursors}) != len(cursors)
    ):
        raise ValueError("invalid_asof_join_sources")
    for cutoff in cutoffs:
        yield AsOfJoin(cutoff, tuple(c.lookup(cutoff) for c in cursors))
