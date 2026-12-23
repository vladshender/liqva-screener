"""One period of a setup with a long life: the history it needs, its candles and its own cases.

A period owns every decision after its start and up to its end, both by the moment when the
candle became available. So the last candle of a year, closed at its very end, belongs to it,
and neighbouring periods never share a decision nor lose one.
"""

from collections.abc import Callable, Set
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
from liqva.domain.v2 import TimeRange, digest
from liqva.fx_hours import TradingHours

DAY = 86_400_000_000
ReadBars = Callable[[TimeRange, int], list[fx_m1.FxBar]]


@dataclass(frozen=True)
class Place:
    """What is loaded around a period, and when the market trades."""

    loaded: tuple[TimeRange, ...]
    hours: TradingHours


def history_start(spec: LongLife, hours: TradingHours, start_us: int) -> int:
    """The earliest moment that can matter to a period.

    The oldest formation still waiting at the start lived through every step before the entry;
    the oldest target was known the longest allowed time before the first entry. The history
    begins with a whole session, so the quality of its minutes depends on nothing before it.
    """
    step = spec.observation_tf_s * 1_000_000
    late = FX_STUDY_LAG_US // step + 2  # The latest release, and the candle it falls into.
    waits = sum(spec.wait(phase) + late for phase in spec.phases)
    shape = spec.shape[0] * (spec.zone_tf_s // spec.observation_tf_s)
    formation = hours.start_of(start_us, waits + shape, step)
    swing = spec.swing_left + spec.swing_right + 1 + late
    target = hours.start_of(max(0, start_us - spec.target_max_age_us), swing, step)
    return min(start_us, hours.session_start(min(formation, target)))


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


def candles(
    read: ReadBars,
    ref: DatasetRef,
    timeframe_s: int,
    first_us: int,
    period: TimeRange,
    chunk_us: int,
    progress: Callable[[int], None] | None = None,
) -> tuple[BarSeriesRef, list[Candle], dict[str, Any]]:
    """Every whole candle from the history to the end of the period; the rest is not read.

    The share of quoted candles is required of the period alone.
    """
    first = fx_m1.close_at_or_before(first_us, timeframe_s)
    last = fx_m1.close_at_or_before(period.end_us, timeframe_s)
    chunk_us = min(chunk_us, fx_m1.MAX_OUTPUT_BARS * timeframe_s * 1_000_000 // DAY * DAY)
    counts = dict.fromkeys(("session", "usable", "silent", "gap", "not_loaded"), 0)
    rows: list[Candle] = []
    release, left = 0, first
    while left < last:
        right = min(last, fx_m1.close_at_or_after(left + chunk_us, timeframe_s))
        for item in read(TimeRange(left, right), timeframe_s):
            bar = item.bar
            release = max(release, item.available_at_us)
            kind = KINDS[bar.coverage, bar.reasons]
            if kind == "closed" and rows and rows[-1].kind == "closed":
                continue
            prices = None
            if kind == "quoted":
                assert bar.open is not None and bar.high is not None
                assert bar.low is not None and bar.close is not None
                prices = CandlePrices(bar.open, bar.high, bar.low, bar.close)
            gap = item.missing_minutes if kind == "gap" else 0
            rows.append(Candle(bar.start_us, bar.end_us, release, kind, prices, gap))
            if bar.start_us >= period.start_us and kind != "closed":
                counts["session"] += 1
                if release <= period.end_us:
                    counts["usable" if kind == "quoted" else kind] += 1
        left = right
        if progress is not None:
            progress(right if right < last else period.end_us)
    if not counts["session"] or counts["usable"] * 100 < fx_study.MIN_COVERAGE * counts["session"]:
        raise fx_study.CoverageError(counts["usable"], counts["session"])
    fields = {
        "timeframe_s": timeframe_s,
        "profile": FX_STUDY_QUALITY,
        "release_policy": FX_STUDY_RELEASE,
        "bar_rule": fx_m1.QUOTED_BARS,
    }
    proof = {
        **fields,
        **{f"{name}_bars": count for name, count in counts.items()},
        "calendar": fx_m1.MARKET_CALENDAR,
        "gap_rule": fx_m1.GAP_RULE,
    }
    config = digest("bar-config2", fields)
    series = BarSeriesRef(ref, timeframe_s, 0, config, QualityPolicy(FX_STUDY_QUALITY))
    return series, rows, proof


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
