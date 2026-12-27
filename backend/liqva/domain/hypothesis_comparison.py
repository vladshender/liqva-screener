"""Entries of a setup against random candles of the same hour, under the same exit rules."""

from collections import Counter
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, field, replace
from decimal import Decimal
from fractions import Fraction
from itertools import islice
from typing import Any

from liqva.domain.features import BarRecord
from liqva.domain.hypothesis import admitted
from liqva.domain.hypothesis_types import HypothesisResult, Transition
from liqva.domain.long_life import Hours, LongLifeResult, exit_state, window
from liqva.domain.setups.long_life import Candle, Kind
from liqva.domain.study_statistics import (
    MIN_EVIDENCE,
    SCALE,
    Cluster,
    _difference_interval,
    _indices,
    _mean_interval,
    _seed,
    _words,
)
from liqva.domain.v2 import TimeRange, digest

PROFILE = "same-hour-100-paired-day-bootstrap-2000-p2.5-p97.5-min30-v2"
PER_ENTRY = 100
HOUR = 3_600_000_000
DAY = 24 * HOUR
UNIT = 10**8  # Every admitted price is a whole number of these units.
OUTCOMES = (
    "reached",
    "invalidated",
    "ambiguous",
    "expired",
    "market_closed",
    "unknown",
    "censored",
)
LIMITS = (
    "Порівняння описове: не враховує спред, комісії та виконання. "
    "Випадкові входи підібрано за годиною, а не за волатильністю."
)


@dataclass(frozen=True)
class Entry:
    candidate: str
    bar_us: int
    reward: int  # From the entry to the target, in units.
    risk: int  # From the stop to the entry; not positive when there is no room for one.
    outcome: str


def units(price: Decimal) -> int:
    numerator, denominator = price.as_integer_ratio()
    value, rest = divmod(numerator * UNIT, denominator)
    assert not rest
    return value


def entries(result: HypothesisResult) -> list[Entry]:
    """Every candidate that got a target: the last known close, its target and its stop."""
    sign = 1 if result.spec.direction == "long" else -1
    zones: dict[str, Transition] = {}
    found: dict[str, Transition] = {}
    outcomes = {pending.candidate: "censored" for pending in result.censored}
    for event in result.events:
        if event.zone is not None:
            zones[event.candidate] = event
        if event.state == "tracking":
            found[event.candidate] = event
        elif event.previous == "tracking":
            outcomes[event.candidate] = event.state
    rows = []
    for key, event in found.items():
        prices, stop = event.inputs[0].prices, event.stop
        if stop is None:
            zone = zones[key].zone
            assert zone is not None
            stop = zone.lower if sign > 0 else zone.upper
        assert prices is not None and event.target is not None
        close = units(prices.close)
        rows.append(
            Entry(
                key,
                event.event_time_us,
                sign * (units(event.target.price) - close),
                sign * (close - units(stop)),
                outcomes[key],
            )
        )
    return rows


class Market:
    """Oriented integer prices of the visible entry candles and the shared exit rules."""

    def __init__(self, result: HypothesisResult, rows: Sequence[BarRecord]) -> None:
        spec = result.spec
        if not (spec.strict_invalidation_close and spec.target_hit_inclusive):
            raise ValueError("unsupported_comparison_policy")
        self.series, self.window = result.series[0], spec.target_bars
        long = spec.direction == "long"
        self.bars: list[tuple[int, int, int, str | None, int, int]] = []
        # The same admitted view of the rows as in the evaluation.
        for row in admitted(rows, self.series, result.as_of_us):
            bar, issue = row.value.bar, row.unavailable_reason
            high = close = 0
            if issue is not None:
                issue = "market_closed" if issue == "declared_closed" else "unknown"
            else:
                assert bar.high is not None and bar.low is not None and bar.close is not None
                high = units(bar.high) if long else -units(bar.low)
                close = units(bar.close) if long else -units(bar.close)
            self.bars.append((bar.start_us, bar.end_us, row.available_at_us, issue, high, close))

    def outcome(self, index: int, reward: int, risk: int) -> str:
        """Follow one entry made at the close of a candle that is the last one known then."""
        _, _, decision, _, _, close = self.bars[index]
        target, stop, step = close + reward, close - risk, self.series.step
        first = self.series.close_at_or_after(decision)
        deadline = first + (self.window + 1) * step
        expected = first
        for i in range(index + 1, len(self.bars)):
            start, end, release, issue, high, close = self.bars[i]
            early = start < first
            if not early:
                if start > expected and expected + step < deadline:
                    return "unknown"
                if release >= deadline:
                    return "expired"
                expected = end
            if issue is not None:
                return issue
            if high >= target:
                return "ambiguous" if early or close < stop else "reached"
            if close < stop:
                return "invalidated"
        return "censored"

    def pools(self, period: TimeRange) -> dict[int, dict[int, int]]:
        """Candles that could carry an entry, by UTC hour: usable and last known at release.

        A pool leads from the start of a candle to its place among the bars.
        """
        pools: dict[int, dict[int, int]] = {}
        last = len(self.bars) - 1
        for i, (start, end, release, issue, *_) in enumerate(self.bars):
            if (
                issue is None
                and start >= period.start_us
                and end <= period.end_us
                and (i == last or self.bars[i + 1][2] != release)
            ):
                pools.setdefault(start // HOUR % 24, {})[start] = i
        return pools


class LongLifeMarket:
    """The same for setups with a long life: one rule for an open trade, whoever opened it."""

    def __init__(
        self,
        result: LongLifeResult,
        rows: Sequence[Candle],
        hours: Hours,
        period: TimeRange,
    ) -> None:
        spec = result.spec
        if not (spec.strict_invalidation_close and spec.target_hit_inclusive):
            raise ValueError("unsupported_comparison_policy")
        self.series, self.window, self.hours = result.series[0], spec.target_bars, hours
        long = spec.direction == "long"
        self.bars: list[tuple[int, int, int, Kind, int, int]] = []
        self.candles: list[Candle] = []  # The same ones as they are.
        for row in rows:
            if row.start_us < period.start_us:
                continue
            if row.available_at_us > result.as_of_us:
                break
            high = close = 0
            if row.prices is not None:
                high = units(row.prices.high) if long else -units(row.prices.low)
                close = units(row.prices.close) if long else -units(row.prices.close)
            self.bars.append((row.start_us, row.end_us, row.available_at_us, row.kind, high, close))
            self.candles.append(row)

    def outcome(self, index: int, reward: int, risk: int) -> str:
        """Follow one entry made at the last quoted close of a release."""
        _, _, decision, _, _, close = self.bars[index]
        target, stop = close + reward, close - risk
        first, deadline = window(self.hours, decision, self.window, self.series.step)
        for i in range(index + 1, len(self.bars)):
            start, _, release, kind, high, close = self.bars[i]
            if kind == "quoted" and high < target and close >= stop and release < deadline:
                continue  # Nothing happened: spares most of the calls.
            if release == decision:
                continue  # Known at the entry, so it cannot follow it.
            state = exit_state(kind, start, release, first, deadline, high >= target, close < stop)
            if state is not None:
                return state
        return "censored"

    def pools(self, period: TimeRange) -> dict[int, dict[int, int]]:
        """Candles that could carry an entry, by UTC hour: the last quoted one of a release.

        Like an entry of the setup, it survives silence and a long gap in the same release only.
        """
        pools: dict[int, dict[int, int]] = {}
        after, barred = -1, False  # The later candles of the same release.
        for i in range(len(self.bars) - 1, -1, -1):
            start, end, release, kind, _, _ = self.bars[i]
            if release != after:
                after, barred = release, False
            if kind == "quoted":
                if not barred and end <= period.end_us:
                    pools.setdefault(start // HOUR % 24, {})[start] = i
                barred = True
            elif kind in ("closed", "not_loaded"):
                barred = True
        return pools


def _median(values: Sequence[int | Fraction]) -> Fraction | None:
    if not values:
        return None
    ordered = sorted(values)
    middle = len(ordered) // 2
    pair = ordered[middle], ordered[middle if len(ordered) % 2 else middle - 1]
    return Fraction(pair[0] + pair[1]) / 2


def _text(value: Fraction | None, digits: int) -> str | None:
    if value is None:
        return None
    return format(Decimal(round(value * 10**digits)).scaleb(-digits), "f")


@dataclass
class Sample:
    """Entries with their random candles. Periods of one run are added, never averaged."""

    entries: int = 0
    no_stop_distance: int = 0
    few_random_candles: int = 0
    setup: dict[str, int] = field(default_factory=lambda: dict.fromkeys(OUTCOMES, 0))
    random: dict[str, int] = field(default_factory=lambda: dict.fromkeys(OUTCOMES, 0))
    distances: list[tuple[int, int]] = field(default_factory=list)  # Reward and risk, in units.
    days: dict[int, Cluster] = field(default_factory=dict)

    def record(self, entry: Entry, random: Mapping[str, int]) -> None:
        """One entry with the ends of its random candles."""
        for state, count in random.items():
            self.random[state] += count
        self.setup[entry.outcome] += 1
        self.distances.append((entry.reward, entry.risk))
        day = self.day(entry.bar_us // DAY)
        # Percentage points in the integer scale of the shared bootstrap.
        day.event_sum += (PER_ENTRY * (entry.outcome == "reached") - random.get("reached", 0)) * (
            100 * SCALE // PER_ENTRY
        )
        day.event_count += 1

    def day(self, key: int) -> Cluster:
        return self.days.setdefault(key, Cluster())

    def add(self, other: "Sample") -> None:
        self.entries += other.entries
        self.no_stop_distance += other.no_stop_distance
        self.few_random_candles += other.few_random_candles
        for mine, theirs in ((self.setup, other.setup), (self.random, other.random)):
            for state, count in theirs.items():
                mine[state] += count
        self.distances += other.distances
        for key, cluster in other.days.items():
            day = self.day(key)
            day.event_sum += cluster.event_sum
            day.event_count += cluster.event_count


def period_identity(result: HypothesisResult, period: TimeRange) -> str:
    """What the random choice depends on: neither the revision of the data nor the setup."""
    bars = result.series[0]
    return candles_identity(bars.dataset.instrument_id, bars.timeframe_s, period)


def candles_identity(instrument_id: str, timeframe_s: int, period: TimeRange) -> str:
    return digest(
        "hypothesis-comparison",
        [PROFILE, instrument_id, timeframe_s, period.start_us, period.end_us],
    )


def years_identity(instrument_id: str, timeframe_s: int, years: Sequence[int]) -> str:
    return digest("hypothesis-comparison-years", [PROFILE, instrument_id, timeframe_s, *years])


def random_order(
    identity: str,
    bar_us: int,
    pool: Mapping[int, int],
    period: TimeRange,
    step: int,
) -> Iterator[int]:
    """Different candles of the entry's hour, every one of the pool but the entry's own at last.

    Places are drawn from the calendar, every UTC day of the period by every candle of the hour,
    and a place without a usable candle is drawn again. So a candle that appears or disappears
    changes only the entries that met it.
    """
    hour = bar_us // HOUR % 24
    first, slots = period.start_us // DAY, HOUR // step
    days = (period.end_us - 1) // DAY - first + 1
    left = len(pool) - (bar_us in pool)
    if not left:
        return
    chosen: set[int] = set()
    for place in _indices(_words(_seed(identity, "random-candle", bar_us)), days * slots):
        day, slot = divmod(place, slots)
        start = (first + day) * DAY + hour * HOUR + slot * step
        if start != bar_us and start in pool and start not in chosen:
            chosen.add(start)
            yield pool[start]
            if len(chosen) == left:
                return


def random_places(
    pool: Mapping[int, int], period: TimeRange, step: int, utc_hours: Sequence[int]
) -> list[int]:
    """The candle at every place that an entry draws from, or -1 where there is none.

    The places are those of `random_order`; a local hour is several `utc_hours` over a period.
    """
    first, days = (
        period.start_us // DAY,
        range((period.end_us - 1) // DAY - period.start_us // DAY + 1),
    )
    return [
        pool.get((first + day) * DAY + hour * HOUR + slot * step, -1)
        for day in days
        for hour in utc_hours
        for slot in range(HOUR // step)
    ]


def random_order_of(identity: str, bar_us: int, places: Sequence[int], own: int) -> Iterator[int]:
    """The same order for many entries of one pool; `own` is the candle of the entry or -1.

    Thousands of candles are drawn for an entry, so nothing is counted anew for each of them.
    """
    met = bytearray(len(places))
    left = len(places) - places.count(-1) - (own >= 0)
    if not left:
        return
    for place in _indices(_words(_seed(identity, "random-candle", bar_us)), len(places)):
        index = places[place]
        if index < 0 or index == own or met[place]:
            continue
        met[place] = 1
        yield index
        left -= 1
        if not left:
            return


def random_candles(
    identity: str, bar_us: int, pool: Mapping[int, int], period: TimeRange, step: int
) -> list[int]:
    """The first ones; the pool must have enough besides the entry's own."""
    return list(islice(random_order(identity, bar_us, pool, period, step), PER_ENTRY))


def sample(result: HypothesisResult, rows: Sequence[BarRecord], period: TimeRange) -> Sample:
    return paired(result, Market(result, rows), period)


def paired(
    result: HypothesisResult,
    market: Market | LongLifeMarket,
    period: TimeRange,
    groups: Mapping[str, Sequence[Sample]] | None = None,
) -> Sample:
    """Paired by entry: its own outcome minus the mean of its random candles.

    An entry is also counted, with the same random candles, in every group of its candidate.
    """
    pools = market.pools(period)
    identity = period_identity(result, period)
    value = Sample()
    for entry in entries(result):
        samples = (value, *(groups[entry.candidate] if groups is not None else ()))
        for part in samples:
            part.entries += 1
        if entry.risk <= 0:
            for part in samples:
                part.no_stop_distance += 1
            continue
        pool = pools.get(entry.bar_us // HOUR % 24, {})
        if len(pool) - (entry.bar_us in pool) < PER_ENTRY:
            for part in samples:
                part.few_random_candles += 1
            continue
        random = Counter(
            market.outcome(index, entry.reward, entry.risk)
            for index in random_candles(identity, entry.bar_us, pool, period, market.series.step)
        )
        for part in samples:
            part.record(entry, random)
    return value


def describe(value: Sample, identity: str) -> dict[str, Any]:
    """The numbers of a sample; `identity` seeds the interval."""
    size, days = len(value.distances), value.days
    low = high = None
    if len(days) >= MIN_EVIDENCE:
        clusters = [days[key] for key in sorted(days)]
        low, high = _mean_interval(clusters, _seed(identity, "setup-minus-random", 0))
    difference = (
        Fraction(sum(day.event_sum for day in days.values()), size * SCALE) if size else None
    )
    return {
        "profile": PROFILE,
        "entries": value.entries,
        "compared": size,
        "excluded": {
            "no_stop_distance": value.no_stop_distance,
            "few_random_candles": value.few_random_candles,
        },
        "random_per_entry": PER_ENTRY,
        "setup": {
            "terminal": value.setup,
            "reached_share": {"numerator": value.setup["reached"], "denominator": size},
        },
        "random": {
            "terminal": value.random,
            "reached_share": {
                "numerator": value.random["reached"],
                "denominator": size * PER_ENTRY,
            },
        },
        "difference_pp": _text(difference, 12),
        "difference_ci_low_pp": low,
        "difference_ci_high_pp": high,
        "difference_ci_reason": None if low is not None else "insufficient_days",
        "days": len(days),
        "median_target_distance": _text(_scaled([reward for reward, _ in value.distances]), 9),
        "median_stop_distance": _text(_scaled([risk for _, risk in value.distances]), 9),
        "median_target_to_stop": _text(
            _median([Fraction(reward, risk) for reward, risk in value.distances]), 4
        ),
        "limits": LIMITS,
    }


def contrast(match: Sample, other: Sample, identity: str) -> dict[str, Any]:
    """How much farther from random the first group is than the second.

    A day may have entries of both, so days are drawn once for the two groups together.
    """
    low = high = None
    reason: str | None = "insufficient_days"
    if min(len(match.days), len(other.days)) >= MIN_EVIDENCE:
        nothing = Cluster()
        clusters = []
        for key in sorted({*match.days, *other.days}):
            mine, theirs = match.days.get(key, nothing), other.days.get(key, nothing)
            clusters.append(
                Cluster(mine.event_sum, mine.event_count, theirs.event_sum, theirs.event_count)
            )
        low, high, reason = _difference_interval(clusters, _seed(identity, "match-minus-other", 0))
    means = [
        Fraction(sum(day.event_sum for day in part.days.values()), len(part.distances) * SCALE)
        for part in (match, other)
        if part.distances
    ]
    return {
        "difference_pp": _text(means[0] - means[1], 12) if len(means) == 2 else None,
        "difference_ci_low_pp": low,
        "difference_ci_high_pp": high,
        "difference_ci_reason": reason,
    }


def adds_up(whole: Sample, parts: Sequence[Sample]) -> bool:
    """Whether every entry of the whole is in exactly one of the parts, with the same numbers."""
    total = Sample()
    for part in parts:
        total.add(part)
    total.distances.sort()
    return total == replace(whole, distances=sorted(whole.distances))


def compare(
    result: HypothesisResult, rows: Sequence[BarRecord], period: TimeRange
) -> dict[str, Any]:
    return describe(sample(result, rows, period), period_identity(result, period))


def _scaled(values: list[int]) -> Fraction | None:
    middle = _median(values)
    return None if middle is None else middle / UNIT
