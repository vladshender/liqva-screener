"""Read-time statistics over eligible outcomes from a verified artifact."""

from array import array
from collections.abc import Iterator
from dataclasses import dataclass
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from fractions import Fraction
from functools import lru_cache
from hashlib import sha256
from itertools import count, islice
from struct import Struct
import sys
from typing import Any

from liqva.domain.event_study import Cohort
from liqva.domain.path_outcome import rounded as _rounded

STATISTICS_PROFILE = "cluster-bootstrap-2000-p2.5-p97.5-min30-v1"
REPLICATES = 2000
MIN_EVIDENCE = 30
SCALE = 10**12
WORD_LIMIT = 1 << 64
WORDS = Struct(">4Q")
BLOCK = 4096  # Digests that are read at once.
COUNTS = 1 << 40  # A sum and a number of rows in one integer: far above any number of rows.


@dataclass(frozen=True)
class ReturnObservation:
    key: tuple[Cohort, int, int]
    start: int
    end: int
    ratio: Decimal


@dataclass
class Cluster:
    event_sum: int = 0
    event_count: int = 0
    control_sum: int = 0
    control_count: int = 0


def _clusters(values: list[ReturnObservation]) -> list[Cluster]:
    clusters: list[Cluster] = []
    end = 0
    for row in sorted(values, key=lambda row: (row.start, row.end, row.key)):
        if not clusters or row.start >= end:
            clusters.append(Cluster())
            end = row.end
        else:
            end = max(end, row.end)
        cluster = clusters[-1]
        numerator, denominator = row.ratio.as_integer_ratio()
        units = numerator * SCALE // denominator
        if row.key[0] == "event":
            cluster.event_sum += units
            cluster.event_count += 1
        else:
            cluster.control_sum += units
            cluster.control_count += 1
    return clusters


def _seed(checksum: str, label: str, horizon: int) -> bytes:
    return sha256(f"liqva-bootstrap-v1|{checksum}|{label}|{horizon}".encode("ascii")).digest()


def _words(seed: bytes) -> Iterator[int]:
    for counter in count():
        yield from WORDS.unpack(sha256(seed + counter.to_bytes(8, "big")).digest())


def _indices(words: Iterator[int], size: int) -> Iterator[int]:
    limit = WORD_LIMIT - WORD_LIMIT % size
    for word in words:
        if word < limit:
            yield word % size


@lru_cache(maxsize=1280)
def _block(seed: bytes, number: int) -> "array[int]":
    """A part of the words of a seed. Intervals of one seed read the same ones, whatever
    their sizes are; the limit is 160 MB, enough for one seed and thirty years of days."""
    first = number * BLOCK
    digests = (
        sha256(seed + counter.to_bytes(8, "big")).digest()
        for counter in range(first, first + BLOCK)
    )
    words = array("Q", b"".join(digests))
    if sys.byteorder == "little":
        words.byteswap()
    return words


def _draws(seed: bytes, size: int) -> Iterator[list[int]]:
    """The indices of `_indices(_words(seed), size)`, by `size` of them."""
    limit = WORD_LIMIT - WORD_LIMIT % size
    left: list[int] = []
    for number in count():
        left += [word % size for word in _block(seed, number) if word < limit]
        whole = len(left) // size * size
        for start in range(0, whole, size):
            yield left[start : start + size]
        del left[:whole]


def _interval(replicas: list[Fraction]) -> tuple[str, str]:
    replicas.sort()
    bounds = []
    for percentile in (1, 39):
        i, remainder = divmod((len(replicas) - 1) * percentile, 40)
        exact = (replicas[i] * (40 - remainder) + replicas[i + 1] * remainder) / 40
        units = round(exact)
        whole, fraction = divmod(abs(units), SCALE)
        bounds.append(f"{'-' if units < 0 else ''}{whole}.{fraction:012d}")
    return bounds[0], bounds[1]


def _mean_interval(clusters: list[Cluster], seed: bytes) -> tuple[str, str] | tuple[None, None]:
    size = len(clusters)
    if size < 2:
        return None, None
    totals = [
        (c.event_sum + c.control_sum) * COUNTS + c.event_count + c.control_count for c in clusters
    ]
    replicas = []
    for draw in islice(_draws(seed, size), REPLICATES):
        total, rows = divmod(sum(map(totals.__getitem__, draw)), COUNTS)
        replicas.append(Fraction(total, rows))
    return _interval(replicas)


def _difference_interval(
    clusters: list[Cluster], seed: bytes
) -> tuple[str, str, None] | tuple[None, None, str]:
    size = len(clusters)
    if size < 2:
        return None, None, "insufficient_clusters"
    events = [cluster.event_sum * COUNTS + cluster.event_count for cluster in clusters]
    controls = [cluster.control_sum * COUNTS + cluster.control_count for cluster in clusters]
    replicas = []
    for draw in islice(_draws(seed, size), REPLICATES):
        event_sum, event_rows = divmod(sum(map(events.__getitem__, draw)), COUNTS)
        control_sum, control_rows = divmod(sum(map(controls.__getitem__, draw)), COUNTS)
        if not event_rows or not control_rows:
            return None, None, "resample_missing_cohort"
        replicas.append(Fraction(event_sum, event_rows) - Fraction(control_sum, control_rows))
    return (*_interval(replicas), None)


def summarize_returns(
    summaries: list[dict[str, Any]],
    observations: dict[tuple[Cohort, int], list[ReturnObservation]],
    checksum: str,
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    ratios = {key: [row.ratio for row in rows] for key, rows in observations.items()}
    cells, comparisons = describe_returns(summaries, ratios)
    insufficient = {}
    for cell, summary in zip(cells, summaries, strict=True):
        cohort: Cohort = summary["cohort"]
        horizon = int(summary["horizon_us"])
        rows = observations.get((cohort, horizon), [])
        clusters = _clusters(rows)
        low, high = _mean_interval(clusters, _seed(checksum, cohort, horizon))
        insufficient[cohort, horizon] = len(clusters) < MIN_EVIDENCE or len(rows) < MIN_EVIDENCE
        cell.update(
            independent_clusters=len(clusters),
            mean_ci_low=low,
            mean_ci_high=high,
            insufficient_evidence=insufficient[cohort, horizon],
        )
    for comparison in comparisons:
        horizon_text = comparison["horizon_us"]
        assert isinstance(horizon_text, str)
        horizon = int(horizon_text)
        reference: Cohort = "baseline" if "baseline_eligible" in comparison else "control"
        joint = observations["event", horizon] + observations[reference, horizon]
        clusters = _clusters(joint)
        low, high, reason = _difference_interval(
            clusters, _seed(checksum, f"event-minus-{reference}", horizon)
        )
        comparison.update(
            difference_ci_low=low,
            difference_ci_high=high,
            difference_ci_reason=reason,
            insufficient_evidence=insufficient["event", horizon]
            or insufficient[reference, horizon],
        )
    return cells, comparisons


def _quartile(sorted_ratios: list[Decimal], quarter: int) -> Decimal:
    index, remainder = divmod((len(sorted_ratios) - 1) * quarter, 4)
    lower = sorted_ratios[index]
    if remainder == 0:
        return lower
    return _rounded(lower + (sorted_ratios[index + 1] - lower) * remainder / 4)


def _distribution(ratios: list[Decimal]) -> dict[str, object]:
    ratios.sort()
    size = len(ratios)
    positive = sum(ratio > 0 for ratio in ratios)
    negative = sum(ratio < 0 for ratio in ratios)
    signs = {
        sign: {
            "count": count,
            "share": format(_rounded(Decimal(count) / size), "f") if size else None,
        }
        for sign, count in (
            ("positive", positive),
            ("negative", negative),
            ("zero", size - positive - negative),
        )
    }
    return {
        **signs,
        "minimum_return": format(ratios[0], "f") if size else None,
        "p25_return": format(_quartile(ratios, 1), "f") if size else None,
        "median_return": format(_quartile(ratios, 2), "f") if size else None,
        "p75_return": format(_quartile(ratios, 3), "f") if size else None,
        "maximum_return": format(ratios[-1], "f") if size else None,
    }


def describe_returns(
    summaries: list[dict[str, Any]], ratios: dict[tuple[Cohort, int], list[Decimal]]
) -> tuple[list[dict[str, object]], list[dict[str, object]]]:
    cells: list[dict[str, object]] = []
    comparisons: list[dict[str, object]] = []
    by_key = {(s["cohort"], s["horizon_us"]): s for s in summaries}
    with localcontext(Context(prec=100, rounding=ROUND_HALF_EVEN)):
        for summary in summaries:
            cohort, horizon = summary["cohort"], summary["horizon_us"]
            values = ratios.get((cohort, int(horizon)), [])
            cells.append(
                {
                    **{
                        key: summary[key]
                        for key in (
                            "cohort",
                            "horizon_us",
                            "anchors",
                            "eligible",
                            "censored",
                            "excluded",
                            "overlap_rejected",
                            "mean_return",
                        )
                    },
                    **_distribution(values),
                }
            )
            if cohort != "event":
                event = by_key["event", horizon]
                if event["eligible"] and summary["eligible"]:
                    difference = Decimal(event["mean_return"]) - Decimal(summary["mean_return"])
                    comparisons.append(
                        {
                            "horizon_us": horizon,
                            "event_eligible": event["eligible"],
                            f"{cohort}_eligible": summary["eligible"],
                            **({"comparison_cohort": "baseline"} if cohort == "baseline" else {}),
                            "mean_difference": format(_rounded(difference), "f"),
                        }
                    )
    return cells, comparisons
