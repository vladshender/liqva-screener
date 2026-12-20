"""Path outcomes for Event Study (E3-pre slice A, LQA-06): MFE/MAE and first touch.

Pure and exact. Not wired into the Study protocol or artifacts yet: that needs a new
protocol/artifact version so saved runs keep verifying (see the E3-pre launch prompt).

Decisions (PO delegated to Tech Lead, 20.12.2026):
- barriers are basis points of the start price (triple-barrier: upper, lower, horizon);
- a bar that reaches both barriers is `ambiguous`, never a win or a loss;
- labels are descriptive; the start price is not a fill price (LQA-16).
"""

from collections.abc import Iterable
from dataclasses import dataclass
from decimal import Context, Decimal, ROUND_HALF_EVEN, localcontext
from typing import Literal

from liqva.domain.event_study import outcome_return
from liqva.domain.indicators import Bar

MAX_BARRIER_BPS = 100_000  # 1000 %; the lower barrier must stay above zero.
Touch = Literal["upper", "lower", "ambiguous", "none"]
Unavailable = Literal["horizon_not_contiguous", "bar_not_eligible", "price_unavailable"]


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


def _unavailable(reason: Unavailable) -> PathOutcome:
    return PathOutcome(None, None, None, None, reason)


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
    if not isinstance(start_price, Decimal) or not start_price.is_finite() or start_price <= 0:
        raise ValueError("invalid_start_price")
    if type(start_us) is not int or type(horizon_us) is not int or horizon_us <= 0:
        raise ValueError("invalid_path_window")
    end_us = start_us + horizon_us
    upper, lower = barriers.levels(start_price)
    high: Decimal | None = None
    low: Decimal | None = None
    touch: Touch | None = None
    touch_at: int | None = None
    cursor = start_us
    for bar in bars:
        if bar.end_us > end_us:
            break
        if bar.start_us != cursor:
            return _unavailable("horizon_not_contiguous")
        cursor = bar.end_us
        if not bar.eligible:
            return _unavailable("bar_not_eligible")
        if bar.aggregate_event_count == 0:
            continue  # An eligible bar without trades moves no price.
        if bar.high is None or bar.low is None:
            return _unavailable("price_unavailable")
        high = bar.high if high is None or bar.high > high else high
        low = bar.low if low is None or bar.low < low else low
        if touch is None:
            hit_upper = upper is not None and bar.high >= upper
            hit_lower = lower is not None and bar.low <= lower
            if hit_upper or hit_lower:
                touch = (
                    "ambiguous" if hit_upper and hit_lower else "upper" if hit_upper else "lower"
                )
                touch_at = bar.end_us
    if cursor != end_us:
        return _unavailable("horizon_not_contiguous")
    if high is None or low is None:
        # No trade in the whole window: no excursion, and no barrier was reached.
        return PathOutcome(
            outcome_return(start_price, start_price),
            outcome_return(start_price, start_price),
            "none" if upper is not None or lower is not None else None,
            None,
            None,
        )
    return PathOutcome(
        outcome_return(start_price, max(high, start_price)),
        outcome_return(start_price, min(low, start_price)),
        touch if touch is not None else "none" if upper is not None or lower is not None else None,
        touch_at,
        None,
    )
