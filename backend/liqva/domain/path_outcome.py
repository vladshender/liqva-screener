"""Path outcomes for Event Study (E3-pre slice A, LQA-06): MFE/MAE and first touch.

Pure and exact. A Study opts in through `StudyProtocol.path_barriers`; protocols without
it keep their identity and artifacts byte for byte.

Decisions (PO delegated to Tech Lead, 20.12.2026):
- barriers are basis points of the start price (triple-barrier: upper, lower, horizon);
- a bar that reaches both barriers is `ambiguous`, never a win or a loss;
- the path is the bars after the start close up to and including the end close, the
  same bars as `return_ratio`;
- labels are descriptive; the start price is not a fill price (LQA-16).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from typing import Literal

from liqva.domain.indicators import Bar

QUANTUM = Decimal("0.000000000001")
MAX_BARRIER_BPS = 100_000  # 1000 %; the lower barrier must stay above zero.
Touch = Literal["upper", "lower", "ambiguous", "none"]
Unavailable = Literal[
    "horizon_not_contiguous", "bar_not_eligible", "price_unavailable", "outcome_unavailable"
]
TOUCHES = ("upper", "lower", "ambiguous", "none")
UNAVAILABLE = (
    "horizon_not_contiguous",
    "bar_not_eligible",
    "price_unavailable",
    "outcome_unavailable",
)


def rounded(value: Decimal) -> Decimal:
    result = value.quantize(QUANTUM)
    return abs(result) if result == 0 else result


def outcome_return(start: Decimal, end: Decimal) -> Decimal:
    with localcontext(Context(prec=100, rounding=ROUND_HALF_EVEN)):
        return rounded(end / start - 1)


@dataclass(frozen=True)
class Barriers:
    upper_bps: int | None = None
    lower_bps: int | None = None

    def __post_init__(self) -> None:
        for value in (self.upper_bps, self.lower_bps):
            if value is not None and (type(value) is not int or not 0 < value <= MAX_BARRIER_BPS):
                raise ValueError("invalid_barrier_bps")
        if self.lower_bps is not None and self.lower_bps >= 10_000:
            raise ValueError("invalid_barrier_bps")

    @property
    def any(self) -> bool:
        return self.upper_bps is not None or self.lower_bps is not None

    def levels(self, start: Decimal) -> tuple[Decimal | None, Decimal | None]:
        with localcontext(Context(prec=100, rounding=ROUND_HALF_EVEN)):
            upper = start * (10_000 + self.upper_bps) / 10_000 if self.upper_bps else None
            lower = start * (10_000 - self.lower_bps) / 10_000 if self.lower_bps else None
        return upper, lower


@dataclass(frozen=True)
class PathOutcome:
    mfe_ratio: Decimal | None
    mae_ratio: Decimal | None
    touch: Touch | None
    touch_available_at_us: int | None
    reason: Unavailable | None

    def payload(self) -> dict[str, object]:
        return {
            "mfe_ratio": format(self.mfe_ratio, "f") if self.mfe_ratio is not None else None,
            "mae_ratio": format(self.mae_ratio, "f") if self.mae_ratio is not None else None,
            "touch": self.touch,
            "touch_available_at_us": str(self.touch_available_at_us)
            if self.touch_available_at_us is not None
            else None,
            "reason": self.reason,
        }


def unavailable(reason: Unavailable) -> PathOutcome:
    return PathOutcome(None, None, None, None, reason)


class PathTracker:
    """Incremental path over contiguous eligible bars that follow the start close."""

    def __init__(self, start_price: Decimal, barriers: Barriers) -> None:
        if not isinstance(start_price, Decimal) or not start_price.is_finite() or start_price <= 0:
            raise ValueError("invalid_start_price")
        self.start, self.barriers = start_price, barriers
        self.upper, self.lower = barriers.levels(start_price)
        self.high = self.low = start_price
        self.touch: Touch | None = None
        self.touch_at: int | None = None

    def add(self, bar: Bar, available_at_us: int | None = None) -> None:
        """`available_at_us` defaults to the bar end; Study passes the series lag-aware time."""
        if not bar.eligible:
            raise ValueError("path_bar_not_eligible")
        if bar.aggregate_event_count == 0:
            return  # An eligible bar without trades moves no price.
        if bar.high is None or bar.low is None:
            raise ValueError("path_price_unavailable")
        if bar.high > self.high:
            self.high = bar.high
        if bar.low < self.low:
            self.low = bar.low
        if self.touch is None:
            up = self.upper is not None and bar.high >= self.upper
            down = self.lower is not None and bar.low <= self.lower
            if up or down:
                self.touch = "ambiguous" if up and down else "upper" if up else "lower"
                self.touch_at = bar.end_us if available_at_us is None else available_at_us

    def result(self) -> PathOutcome:
        touch = self.touch if self.touch is not None else "none" if self.barriers.any else None
        return PathOutcome(
            outcome_return(self.start, self.high),
            outcome_return(self.start, self.low),
            touch,
            self.touch_at,
            None,
        )


def path_outcome(
    start_price: Decimal,
    start_us: int,
    horizon_us: int,
    bars: Iterable[Bar],
    barriers: Barriers = Barriers(),
) -> PathOutcome:
    """Excursions and first touch over the bars that make up `[start_us, start_us+horizon)`.

    `bars` must be the completed bars from `start_us` on, in order; only those wholly inside
    the horizon window are read, so later bars cannot change the result (causality). The
    window must be covered by contiguous eligible bars, otherwise the outcome is unavailable
    rather than computed on a partial path.
    """
    tracker = PathTracker(start_price, barriers)
    if type(start_us) is not int or type(horizon_us) is not int or horizon_us <= 0:
        raise ValueError("invalid_path_window")
    end_us = start_us + horizon_us
    cursor = start_us
    for bar in bars:
        if bar.end_us > end_us:
            break
        if bar.start_us != cursor:
            return unavailable("horizon_not_contiguous")
        cursor = bar.end_us
        if not bar.eligible:
            return unavailable("bar_not_eligible")
        if bar.aggregate_event_count and (bar.high is None or bar.low is None):
            return unavailable("price_unavailable")
        tracker.add(bar)
    if cursor != end_us:
        return unavailable("horizon_not_contiguous")
    return tracker.result()
