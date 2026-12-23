"""Deliberately slow per-zone searches over visible rows. No production imports."""

from dataclasses import dataclass
from decimal import Decimal


@dataclass(frozen=True)
class Candle:
    start: int
    end: int
    release: int
    opening: Decimal
    high: Decimal
    low: Decimal
    close: Decimal
    issue: str | None


def candle(record, direction):
    b = record.value.bar
    # Work in one orientation; mirrored short prices are negative in the oracle.
    opening, high, low, close = b.open, b.high, b.low, b.close
    if direction == "short" and opening is not None:
        opening, high, low, close = -opening, -low, -high, -close
    return Candle(
        b.start_us,
        b.end_us,
        record.available_at_us,
        opening,
        high,
        low,
        close,
        b.reasons if b.coverage != "complete" else None,
    )


def target_at(observations, decision_bar, left, right, max_age):
    prefix = [b for b in observations if b.release <= decision_bar.release]
    candidates = []
    issue = "swing_warmup"
    for p in range(len(prefix) - right):
        if p < left:
            issue = "insufficient_left_history"
            continue
        window = prefix[p - left : p + right + 1]
        issue = next((b.issue for b in window if b.issue), None)
        if any(a.end != b.start for a, b in zip(window, window[1:])):
            issue = "noncontiguous_window"
        if issue:
            candidates.clear()
        elif all(prefix[p].high > b.high for b in window if b.start != prefix[p].start):
            candidates.append((prefix[p].high, prefix[p].start, window[-1].release))
    if issue:
        return "unknown", issue, None
    eligible = [
        s
        for s in candidates
        if s[0] > prefix[-1].close
        and decision_bar.release - s[2] <= max_age
        and not any(b.high > s[0] for b in prefix if b.start > s[1])
    ]
    if not eligible:
        return "no_target", "no_qualifying_swing", None
    level = min(eligible, key=lambda s: (s[0], -s[1]))
    return "tracking", "swing_frozen", level


def scan(bars, t, length, step, match, basis_end):
    # Independently construct the allowed physical slots for this phase.
    first = t + (-t) % step
    starts = range(first, first + length * step, step)
    deadline = starts.stop + step
    visible = [b for b in bars if b.start >= first]
    for b in bars:
        if b.end <= basis_end or b.start >= first:
            continue
        if b.issue:
            return (
                b,
                "market_closed" if b.issue == "declared_closed" else "unknown",
                b.issue,
                deadline,
            )
        result = match(b)
        if result and result[0] in ("ambiguous", "reached", "invalidated"):
            if result[0] == "reached":
                if b.release <= t:
                    continue  # already visible when the target was chosen
                why = "target_before_decision" if b.end <= t else "target_in_decision_bar"
                return b, "ambiguous", why, deadline
            return b, *result, deadline
    for ordinal, b in enumerate(visible):
        if ordinal < len(starts) and b.start != starts[ordinal]:
            return b, "unknown", "missing_slot", deadline
        if b.release >= deadline:
            return b, "expired", "window_expired", deadline
        if b.issue:
            return (
                b,
                "market_closed" if b.issue == "declared_closed" else "unknown",
                b.issue,
                deadline,
            )
        if outcome := match(b):
            return b, *outcome, deadline
    return None, "censored", "end_of_input", deadline


def reference(zone_bars, bars, spec):
    """Rebuild each entire candidate path independently using this prefix only."""
    events, pending = [], {}
    step = spec.observation_tf_s * 1_000_000
    for i in range(2, len(zone_bars)):
        a, pivot, z = zone_bars[i - 2 : i + 1]
        if (
            any(b.issue for b in (a, pivot, z))
            or a.end != pivot.start
            or pivot.end != z.start
            or a.high >= z.low
        ):
            continue
        far, near, t = a.high, z.low, z.release

        def enter(b):
            if b.close < far:
                return "invalidated", "close_beyond_far"
            if b.low <= near:
                return "await_rejection", "returned_to_near"

        def reject(b):
            if b.close < far:
                return "invalidated", "close_beyond_far"
            wick = min(b.opening, b.close) - b.low
            if (
                b.low <= near
                and far <= b.high
                and near < b.close
                and b.high != b.low
                and wick * spec.wick_denominator >= (b.high - b.low) * spec.wick_numerator
            ):
                return "confirmed", "rejection_candle"

        def outcome(b):
            hit, invalid = b.high >= target[0], b.close < far
            return {
                (True, True): ("ambiguous", "target_and_invalidation"),
                (True, False): ("reached", "target_touched"),
                (False, True): ("invalidated", "close_beyond_far"),
            }.get((hit, invalid))

        formed_deadline = t + (-t) % step + (spec.return_bars + 1) * step
        phase, target = "await_return", None
        events.append(
            (pivot.start, None, phase, "fvg_formed", pivot.start, t, formed_deadline, None)
        )
        basis_end = z.end
        for length, match in [
            (spec.return_bars, enter),
            (spec.rejection_bars, reject),
            (spec.target_bars, outcome),
        ]:
            b, state, reason, deadline = scan(bars, t, length, step, match, basis_end)
            if b is None:
                pending[pivot.start] = (phase, deadline)
                break
            t = max(t, b.release)
            events.append((pivot.start, phase, state, reason, b.start, t, deadline, target))
            phase, basis_end = state, b.end
            if state == "confirmed":
                batch_tail = [later for later in bars if later.release == t and later.end > b.end]
                blocker = next((x for x in batch_tail if x.issue or x.close < far), None)
                if blocker:
                    why = blocker.issue or "close_beyond_far"
                    stop = (
                        "market_closed"
                        if blocker.issue == "declared_closed"
                        else "unknown"
                        if blocker.issue
                        else "invalidated"
                    )
                    until = t + (-t) % step + (spec.target_bars + 1) * step
                    events.append((pivot.start, phase, stop, why, blocker.start, t, until, None))
                    break
                phase, why, target = target_at(
                    bars, b, spec.swing_left, spec.swing_right, spec.target_max_age_us
                )
                until = t + (-t) % step + (spec.target_bars + 1) * step if target else None
                events.append(
                    (
                        pivot.start,
                        state,
                        phase,
                        why,
                        (batch_tail or [b])[-1].start,
                        t,
                        until,
                        target,
                    )
                )
            if phase not in ("await_rejection", "tracking"):
                break
    return events, pending
