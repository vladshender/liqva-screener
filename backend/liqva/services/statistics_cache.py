"""Bounded in-process cache for read-time Study statistics.

Statistics are a pure function of the verified rows and summaries, so the key is the
artifact content SHA-256, a digest of the verified summaries (an empty artifact has the
same content hash whatever its horizons) and the statistics profile. A value is stored only after the caller
has fully verified the artifact, and every read verifies again before using the cache.
Kept outside the retained source closure: it changes when a value is computed, not what.
"""

from collections.abc import Callable
import copy
import hashlib
import json
import threading
from typing import Any

from liqva.domain.study_statistics import (
    STATISTICS_PROFILE,
    ReturnObservation,
    summarize_returns,
)

SIZE = 32
Statistics = tuple[list[dict[str, object]], list[dict[str, object]]]
_values: dict[tuple[str, str, str], Statistics] = {}
_lock = threading.Lock()


def summarize(
    summaries: list[dict[str, Any]],
    observations: dict[Any, list[ReturnObservation]],
    checksum: str,
) -> Statistics:
    """`summarize_returns`, memoized by verified content and summaries."""
    shape = json.dumps(summaries, sort_keys=True, separators=(",", ":"), default=str).encode()
    key = (checksum, hashlib.sha256(shape).hexdigest(), STATISTICS_PROFILE)
    return cached(key, lambda: summarize_returns(summaries, observations, checksum))


def cached(key: tuple[str, str, str], compute: Callable[[], Statistics]) -> Statistics:
    with _lock:
        value = _values.pop(key, None)
        if value is not None:
            _values[key] = value  # most recently used last
    if value is None:
        value = compute()
        with _lock:
            _values[key] = value
            while len(_values) > SIZE:
                del _values[next(iter(_values))]
    return copy.deepcopy(value)


def clear() -> None:
    with _lock:
        _values.clear()
