"""Strict three-candle FVG formation over caller-owned completed crypto bars."""

from collections import deque
from collections.abc import Callable, Iterable, Iterator
from dataclasses import asdict, dataclass
from decimal import Context, Decimal
from typing import Literal, TypeGuard

from liqva.domain.features import FEATURE_TIMEFRAMES, BarRecord, BarRef, BarSeriesRef
from liqva.domain.v2 import EXECUTION_NUMERIC, digest, utc_us

ALGORITHM: Literal["strict-three-candle-fvg-v1"] = "strict-three-candle-fvg-v1"
FvgDirection = Literal["bullish", "bearish"]


@dataclass(frozen=True)
class FvgSpec:
    timeframe_s: int
    direction: FvgDirection
    algorithm: Literal["strict-three-candle-fvg-v1"] = ALGORITHM

    def __post_init__(self) -> None:
        if (
            type(self.timeframe_s) is not int
            or self.timeframe_s not in FEATURE_TIMEFRAMES
            or self.direction not in ("bullish", "bearish")
            or self.algorithm != ALGORITHM
        ):
            raise ValueError("invalid_fvg_spec")

    @property
    def config_id(self) -> str:
        return digest("fvg-config2", asdict(self))


@dataclass(frozen=True)
class FvgSeriesRef:
    bars: BarSeriesRef
    spec: FvgSpec

    def __post_init__(self) -> None:
        if not isinstance(self.bars, BarSeriesRef) or not isinstance(self.spec, FvgSpec):
            raise ValueError("invalid_fvg_series_ref")
        if self.spec.timeframe_s != self.bars.timeframe_s:
            raise ValueError("feature_timeframe_mismatch")


def _supported_price(price: object) -> TypeGuard[Decimal]:
    if not isinstance(price, Decimal) or not price.is_finite() or price <= 0:
        return False
    digits = price.as_tuple()
    profile = EXECUTION_NUMERIC
    return (
        isinstance(digits.exponent, int)
        and digits.exponent >= -profile.price_scale
        and price.adjusted() < profile.precision - profile.price_scale
    )


@dataclass(frozen=True)
class FvgZone:
    lower: Decimal
    upper: Decimal

    def __post_init__(self) -> None:
        if (
            not _supported_price(self.lower)
            or not _supported_price(self.upper)
            or self.lower >= self.upper
        ):
            raise ValueError("invalid_fvg_zone")

    @property
    def width(self) -> Decimal:
        return Context(prec=100).subtract(self.upper, self.lower)


@dataclass(frozen=True)
class FvgResult:
    series: FvgSeriesRef
    value: FvgZone | Literal[False] | None
    unavailable_reason: str | None
    event_time_us: int
    available_at_us: int | None
    input_refs: tuple[BarRef, ...]

    def __post_init__(self) -> None:
        utc_us(self.event_time_us)
        refs = self.input_refs
        if (
            not isinstance(self.series, FvgSeriesRef)
            or not isinstance(refs, tuple)
            or not 1 <= len(refs) <= 3
            or any(ref.series != self.series.bars for ref in refs)
            or any(a.start_us >= b.start_us for a, b in zip(refs, refs[1:]))
            or (self.value is None) != bool(self.unavailable_reason)
            or (
                self.value is not None
                and self.value is not False
                and not isinstance(self.value, FvgZone)
            )
        ):
            raise ValueError("invalid_fvg_result_or_refs")
        if self.available_at_us is None:
            if (
                self.unavailable_reason != "insufficient_right_history"
                or len(refs) > 2
                or self.event_time_us != refs[-1].start_us
            ):
                raise ValueError("invalid_fvg_tail")
            return
        utc_us(self.available_at_us, endpoint=True)
        if (
            len(refs) < 2
            or self.event_time_us != refs[-2].start_us
            or self.available_at_us != refs[-1].available_at_us
            or self.unavailable_reason == "insufficient_right_history"
            or (len(refs) == 2) != (self.unavailable_reason == "insufficient_left_history")
        ):
            raise ValueError("invalid_fvg_availability")
        if self.value is not None and (
            len(refs) != 3
            or any(ref.coverage != "complete" for ref in refs)
            or any(a.end_us != b.start_us for a, b in zip(refs, refs[1:]))
        ):
            raise ValueError("ineligible_fvg_value")

    @property
    def confirmation_lag_us(self) -> int | None:
        if self.available_at_us is None:
            return None
        if self.series.bars.variable_release:
            return self.available_at_us - self.input_refs[-2].end_us
        return self.available_at_us - self.event_time_us - self.series.bars.step


def _formation(
    window: deque[BarRecord], direction: FvgDirection
) -> tuple[FvgZone | Literal[False] | None, str | None]:
    c1, c2, c3 = window
    if c1.value.bar.end_us != c2.event_time_us or c2.value.bar.end_us != c3.event_time_us:
        return None, "noncontiguous_window"
    for record in window:
        reason = record.unavailable_reason
        if reason is not None:
            return None, reason
        bar = record.value.bar
        if not (
            _supported_price(bar.low)
            and _supported_price(bar.high)
            and _supported_price(bar.open)
            and _supported_price(bar.close)
            and bar.low <= bar.open <= bar.high
            and bar.low <= bar.close <= bar.high
        ):
            return None, "unsupported_ohlc"

    if direction == "bullish":
        lower, upper = c1.value.bar.high, c3.value.bar.low
    else:
        lower, upper = c3.value.bar.high, c1.value.bar.low
    assert lower is not None and upper is not None
    return (FvgZone(lower, upper) if lower < upper else False), None


def iter_fvgs(
    records: Iterable[BarRecord],
    series: FvgSeriesRef,
    *,
    check: Callable[[], None] = lambda: None,
) -> Iterator[FvgResult]:
    """Retain three bars, without filling gaps. The caller gates bar availability.

    Input owners must raise on failed or incomplete scans. Results are provisional
    through successful exhaustion, and only natural exhaustion permits a tail row.
    """
    if not isinstance(series, FvgSeriesRef):
        raise ValueError("invalid_fvg_series_ref")
    window: deque[BarRecord] = deque(maxlen=3)
    reason: str | None
    for record in records:
        check()
        if not isinstance(record, BarRecord) or record.series != series.bars:
            raise ValueError("fvg_input_ref_mismatch")
        if window and record.event_time_us <= window[-1].event_time_us:
            raise ValueError("nonmonotone_fvg_input")
        if (
            series.bars.variable_release
            and window
            and record.available_at_us < window[-1].available_at_us
        ):
            raise ValueError("nonmonotone_fvg_availability")
        window.append(record)
        if len(window) == 1:
            continue
        if len(window) == 2:
            value, reason = None, "insufficient_left_history"
        else:
            value, reason = _formation(window, series.spec.direction)
        yield FvgResult(
            series,
            value,
            reason,
            window[-2].event_time_us,
            record.available_at_us,  # The newest bar also has the latest availability.
            tuple(bar.input_ref for bar in window),
        )

    if window:
        check()
        tail = tuple(window)[-2:]
        yield FvgResult(
            series,
            None,
            "insufficient_right_history",
            tail[-1].event_time_us,
            None,
            tuple(bar.input_ref for bar in tail),
        )
