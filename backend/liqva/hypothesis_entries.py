"""Entries of a saved run, read back from its journal and checked against its saved counts.

The journal of a year may be large, so it is read line by line. Of every entry only four values
are kept: when its candle began, both distances in whole units and how it ended.
"""

from array import array
from collections import Counter
from collections.abc import Callable, Iterable, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction
import hashlib
import json
from pathlib import Path
from typing import Any

from liqva.domain.hypothesis_comparison import DAY, HOUR, units
from liqva.hypothesis_history import artifact_dir, year_events, year_file
from liqva.ingest import contained_open
from liqva.storage import StorageError

MISMATCH = "hypothesis_report_mismatch"
# Ratios of two distances below 2**40 units differ by more than 2**-80, so this order is exact.
RATIO_BITS = 80
RATIO_EDGES = (1, 2, 3, 5)


@dataclass
class Entries:
    """Columns of equal length, in the order of the journals."""

    start_us: "array[int]" = field(default_factory=lambda: array("q"))
    reward: "array[int]" = field(default_factory=lambda: array("q"))  # Entry to target, in units.
    risk: "array[int]" = field(default_factory=lambda: array("q"))  # Stop to entry, in units.
    outcome: list[str] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.outcome)


def require(fact: bool) -> None:
    """No report is better than a report whose numbers disagree with the saved ones."""
    if not fact:
        raise StorageError(MISMATCH)


def _read(lines: Iterable[bytes], part: dict[str, Any], sign: int, found: Entries) -> str:
    """Add the entries of one period and check them; the digest of the lines is returned."""
    summary = part["summary"]
    ends, states = summary["terminal"], Counter[str]()
    zones: dict[str, dict[str, str]] = {}  # Of the cases that may still enter.
    tracked: dict[str, int] = {}  # Open entries and their places.
    first, checksum = len(found), hashlib.sha256()
    for raw in lines:
        checksum.update(raw)
        event = json.loads(raw)
        key, state = event["candidate"], event["state"]
        states[state] += 1
        if event.get("zone") is not None:
            zones[key] = event["zone"]
        if state == "tracking":
            # The rule of `entries` in the comparison: the last known close, its target, its stop.
            close, stop = units(Decimal(event["inputs"][0]["prices"]["close"])), event.get("stop")
            if stop is None:
                stop = zones[key]["lower" if sign > 0 else "upper"]
            tracked[key] = len(found)
            found.start_us.append(int(event["event_time_us"]))
            found.reward.append(sign * (units(Decimal(event["target"]["price"])) - close))
            found.risk.append(sign * (close - units(Decimal(stop))))
            found.outcome.append("censored")
        elif event["previous"] == "tracking":
            require(key in tracked)
            found.outcome[tracked.pop(key)] = state
        if state == "tracking" or state in ends:
            zones.pop(key, None)
    require(states.total() == part["event_count"])
    known = {k: n for k, n in summary["reached_state"].items() if n and k != "censored"}
    require(states == known and len(tracked) == summary["censored_phase"]["tracking"])
    comparison = part.get("comparison")
    if comparison is not None:
        _check(comparison, found, first)
    return checksum.hexdigest()


def _check(comparison: dict[str, Any], found: Entries, first: int) -> None:
    """The entries from a place on are the ones the comparison counted.

    The journal does not tell which entries had too few random candles, only the comparison
    tells how many. All others must have ended exactly as it says.
    """
    excluded, compared = comparison["excluded"], comparison["setup"]["terminal"]
    ended = Counter(
        state
        for state, risk in zip(found.outcome[first:], found.risk[first:], strict=True)
        if risk > 0
    )
    entries = len(found) - first
    require(entries == comparison["entries"])
    require(entries - ended.total() == excluded["no_stop_distance"])
    left = {state: ended[state] - compared.get(state, 0) for state in {*ended, *compared}}
    require(min(left.values(), default=0) >= 0)
    require(sum(left.values()) == excluded["few_random_candles"])


def journal(root: Path, identifier: str, value: dict[str, Any]) -> Entries:
    """Every entry of a run. A case that waited into the next year entered in that year only."""
    sign = 1 if value["request"]["direction"] == "long" else -1
    prefix, found = artifact_dir(identifier) + "/", Entries()
    parts: list[tuple[AbstractContextManager[Iterable[bytes]], dict[str, Any]]]
    if "years" in value:
        parts = [
            (year_events(root, prefix + year_file(row["year"])), row) for row in value["years"]
        ]
    else:
        parts = [(contained_open(root, prefix + "events.jsonl"), value)]
    try:
        for opened, part in parts:
            with opened as lines:
                require(_read(lines, part, sign, found) == part["events_sha256"])
    except (KeyError, OSError, TypeError, ValueError):
        raise StorageError("study_unavailable") from None
    if "years" in value:
        _check(value["comparison"], found, 0)
    require(len(found) == value["summary"]["reached_state"]["tracking"])
    require(found.outcome.count("reached") == value["summary"]["terminal"]["reached"])
    return found


# ---- slices of the entries


@dataclass(frozen=True)
class Group:
    entries: int
    reached: int
    stopped: int
    # Of the entries with a positive stop; None without them.
    stop: Fraction | None
    ratio: Fraction | None

    @property
    def other(self) -> int:
        return self.entries - self.reached - self.stopped


@dataclass(frozen=True)
class Slices:
    everything: Group
    hours: dict[int, Group]
    weekdays: dict[int, Group]  # Monday is 0.
    months: dict[int, Group]
    # Groups by distance have fixed places; a place without entries is absent.
    ratios: dict[int, Group]
    quarters: dict[int, Group]
    quarter_bounds: dict[int, tuple[int, int]]  # The smallest and the largest stop, in units.
    stops: dict[int, Fraction]  # Percentiles, in units.
    targets: dict[int, Fraction]
    without_stop: int


PERCENTILES = (10, 25, 50, 75, 90)


def percentile(ordered: Sequence[int], percent: int) -> Fraction:
    """Between the two nearest values, as for the candles to the target; 50 is the median."""
    place, rest = divmod(percent * (len(ordered) - 1), 100)
    left, right = ordered[place], ordered[min(place + 1, len(ordered) - 1)]
    return left + Fraction(rest * (right - left), 100)


def slices(found: Entries) -> Slices:
    start, reward, risk, outcome = found.start_us, found.reward, found.risk, found.outcome
    placed = [i for i in range(len(found)) if risk[i] > 0]
    # Every group takes its values from these two orders, so none of them is sorted again.
    by_stop = sorted(placed, key=risk.__getitem__)
    by_ratio = sorted(placed, key=lambda i: (reward[i] << RATIO_BITS) // risk[i])

    def grouped(places: Iterable[int], key: Callable[[int], int]) -> dict[int, Group]:
        ended: dict[int, Counter[str]] = {}
        for i in places:
            ended.setdefault(key(i), Counter())[outcome[i]] += 1
        stops: dict[int, list[int]] = {}
        for i in by_stop:
            stops.setdefault(key(i), []).append(risk[i])
        ratios: dict[int, list[int]] = {}
        for i in by_ratio:
            ratios.setdefault(key(i), []).append(i)

        def ratio(name: int) -> Fraction | None:
            if name not in ratios:
                return None
            ordered = ratios[name]
            pair = ordered[(len(ordered) - 1) // 2], ordered[len(ordered) // 2]
            return sum((Fraction(reward[i], risk[i]) for i in pair), Fraction()) / 2

        return {
            name: Group(
                states.total(),
                states["reached"],
                states["invalidated"],
                percentile(stops[name], 50) if name in stops else None,
                ratio(name),
            )
            for name, states in sorted(ended.items())
        }

    everyone = range(len(found))
    stop_values = [risk[i] for i in by_stop]
    stop_edges = {p: percentile(stop_values, p) for p in PERCENTILES} if placed else {}
    target_values = sorted(reward[i] for i in placed)
    # A whole number is above an edge exactly when it is above its whole part.
    cuts = [int(stop_edges[p]) for p in (25, 50, 75)] if placed else []

    def quarter(i: int) -> int:
        """By the value alone, so equal stops are always together."""
        return sum(risk[i] > cut for cut in cuts)

    bounds: dict[int, tuple[int, int]] = {}
    for i in by_stop:
        smallest, _ = bounds.setdefault(quarter(i), (risk[i], risk[i]))
        bounds[quarter(i)] = smallest, risk[i]
    value = Slices(
        grouped(everyone, lambda i: 0).get(0, Group(0, 0, 0, None, None)),
        grouped(everyone, lambda i: start[i] // HOUR % 24),
        grouped(everyone, lambda i: (start[i] // DAY + 3) % 7),  # 1 January 1970 was a Thursday.
        grouped(
            everyone, lambda i: datetime.fromtimestamp(start[i] // 1_000_000, timezone.utc).month
        ),
        grouped(placed, lambda i: sum(reward[i] >= edge * risk[i] for edge in RATIO_EDGES)),
        grouped(placed, quarter),
        bounds,
        stop_edges,
        {p: percentile(target_values, p) for p in PERCENTILES} if placed else {},
        len(found) - len(placed),
    )
    for groups in (value.hours, value.weekdays, value.months):
        _whole(groups, len(found), value.everything.reached)
    reached = sum(outcome[i] == "reached" for i in placed)
    for groups in (value.ratios, value.quarters):
        _whole(groups, len(placed), reached)
    return value


def _whole(groups: dict[int, Group], entries: int, reached: int) -> None:
    require(sum(group.entries for group in groups.values()) == entries)
    require(sum(group.reached for group in groups.values()) == reached)
