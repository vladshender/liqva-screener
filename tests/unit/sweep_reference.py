"""Slow, literal reading of the sweep rules over visible rows. No production imports.

Prices are oriented so that every case is a Long: a Short arrives with negated prices.
"""

from tests.unit.hypothesis_reference import scan, target_at


def ceil(value, step):
    return value + (-value) % step


def ended(bar):
    return ("market_closed" if bar.issue == "declared_closed" else "unknown"), bar.issue


def until_reclaim(bars, known, basis_end, level, spec, step):
    """Events (state, reason, bar, decision, deadline of the step) up to the reclaim."""
    first = ceil(known, step)
    deadline = first + (spec.sweep_bars + 1) * step
    swept = None
    expected = first
    for i, b in enumerate(b for b in bars if b.end > basis_end):
        if b.start < first:
            if b.issue:
                return [(*ended(b), b, max(known, b.release), deadline)], None, None
            if b.low < level:
                why = "taken_before_known"
                return [("invalidated", why, b, max(known, b.release), deadline)], None, None
            continue
        if b.start != expected and expected < first + spec.sweep_bars * step:
            return [("unknown", "missing_slot", b, b.release, deadline)], None, None
        if b.release >= deadline:
            return [("expired", "not_swept", b, b.release, deadline)], None, None
        if b.issue:
            return [(*ended(b), b, b.release, deadline)], None, None
        if b.low < level:
            swept = b
            break
        expected += step
    if swept is None:
        return [], ("await_sweep", deadline), None
    events = [("await_reclaim", "level_swept", swept, swept.release, deadline)]
    after = [b for b in bars if b.start >= swept.end]
    deadline = swept.end + (spec.reclaim_bars + 1) * step
    if swept.close > level:
        events.append(("confirmed", "closed_back", swept, swept.release, deadline))
        return events, None, (swept, swept.low)
    for k, b in enumerate(after):
        if k < spec.reclaim_bars and b.start != swept.end + k * step:
            events.append(("unknown", "missing_slot", b, b.release, deadline))
            return events, None, None
        if b.release >= deadline:
            events.append(("expired", "not_reclaimed", b, b.release, deadline))
            return events, None, None
        if b.issue:
            events.append((*ended(b), b, b.release, deadline))
            return events, None, None
        if b.close > level:
            low = min(x.low for x in [swept, *after[: k + 1]])
            events.append(("confirmed", "closed_back", b, b.release, deadline))
            return events, None, (b, low)
    return events, ("await_reclaim", deadline), None


def reference(level_bars, bars, spec):
    """All events and open phases of every level visible in this prefix."""
    step = spec.observation_tf_s * 1_000_000
    left, right = spec.swing_left, spec.swing_right
    events, pending, waiting = [], {}, {}
    for p in range(left, len(level_bars) - right):
        window = level_bars[p - left : p + right + 1]
        pivot = level_bars[p]
        if (
            any(b.issue for b in window)
            or any(a.end != b.start for a, b in zip(window, window[1:]))
            or any(b.low <= pivot.low for b in window if b is not pivot)
        ):
            continue
        known = window[-1].release
        until = ceil(known, step) + (spec.sweep_bars + 1) * step
        rows = [("await_sweep", "swing_confirmed", pivot, known, until)]
        more, open_phase, back = until_reclaim(bars, known, window[-1].end, pivot.low, spec, step)
        previous = None
        for state, reason, b, t, deadline in rows + more:
            stop = back[1] if back and state == "confirmed" else None
            events.append(
                (pivot.start, previous, state, reason, b.start, t, deadline, None, stop, None)
            )
            previous = state
        if open_phase:
            pending[pivot.start] = open_phase
        if back:
            waiting.setdefault(back[0].release, []).append((pivot, *back))
    for t, together in waiting.items():
        lowest = min(pivot.low for pivot, _, _ in together)
        leader, reclaim, _ = max(
            (row for row in together if row[0].low == lowest), key=lambda row: row[0].start
        )
        stop = min(low for _, _, low in together)
        batch = [b for b in bars if b.release == t]
        for pivot, _, low in together:
            if pivot is not leader:
                events.append(
                    (
                        pivot.start,
                        "confirmed",
                        "merged",
                        "entry_shared",
                        batch[-1].start,
                        t,
                        None,
                        None,
                        low,
                        leader.start,
                    )
                )
        until = ceil(t, step) + (spec.target_bars + 1) * step
        tail = [b for b in batch if b.end > reclaim.end]
        blocker = next((b for b in tail if b.issue or b.close < stop), None)
        if blocker:
            state, why = ended(blocker) if blocker.issue else ("invalidated", "close_beyond_sweep")
            events.append(
                (
                    leader.start,
                    "confirmed",
                    state,
                    why,
                    blocker.start,
                    t,
                    until,
                    None,
                    stop,
                    None,
                )
            )
            continue
        state, why, target = target_at(bars, reclaim, left, right, spec.target_max_age_us)
        events.append(
            (
                leader.start,
                "confirmed",
                state,
                why,
                batch[-1].start,
                t,
                until if target else None,
                target,
                stop,
                None,
            )
        )
        if state != "tracking":
            continue

        def outcome(b):
            hit, invalid = b.high >= target[0], b.close < stop
            if hit:
                return (
                    ("ambiguous", "target_and_invalidation")
                    if invalid
                    else ("reached", "target_touched")
                )
            return ("invalidated", "close_beyond_sweep") if invalid else None

        b, state, why, deadline = scan(bars, t, spec.target_bars, step, outcome, reclaim.end)
        if b is None:
            pending[leader.start] = ("tracking", deadline)
        else:
            events.append(
                (
                    leader.start,
                    "tracking",
                    state,
                    why,
                    b.start,
                    max(t, b.release),
                    deadline,
                    target,
                    stop,
                    None,
                )
            )
    return events, pending
