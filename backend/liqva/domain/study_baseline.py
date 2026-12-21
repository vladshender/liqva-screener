"""Systematic baseline slots on the completed-close availability grid."""

from liqva.domain.v2 import TimeRange


def baseline_slots(
    bounds: TimeRange, step: int, lag: int, window: int, capacity: int
) -> tuple[int, ...]:
    # The first full bar must open inside the input range. The last outcome
    # must fit before the exclusive end, including both delay allowances.
    first = ((bounds.start_us + step - 1) // step + 1) * step + lag
    last = (bounds.end_us - 1 - window - lag) // step * step + lag
    if last < first:
        return ()
    spacing = (window + step - 1) // step + 1
    steps = (last - first) // step
    count = min(capacity, 1 + steps // spacing)
    if count == 1:
        return (first,)
    return tuple(first + (i * steps // (count - 1)) * step for i in range(count))


def spaced_slots(
    closes: tuple[int, ...], end: int, window: int, step: int, capacity: int
) -> tuple[int, ...]:
    """Space FX baseline starts on real closes with non-overlapping outcome windows."""
    slots: list[int] = []
    for close in closes:
        if close + window >= end:
            break
        if not slots or close >= slots[-1] + window + step:
            slots.append(close)
    if len(slots) <= capacity:
        return tuple(slots)
    return tuple(slots[i * (len(slots) - 1) // (capacity - 1)] for i in range(capacity))
