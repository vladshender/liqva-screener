"""Streaming completed crypto bars. Declared evidence is separate from observations."""

from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace
from decimal import Context, Decimal, DivisionByZero, Inexact, InvalidOperation, Overflow, Rounded
from typing import ClassVar, Literal

from liqva.domain import exact_product, integer_value
from liqva.domain.indicators import FACT, Bar, exact_sum
from liqva.domain.v2 import (
    EXECUTION_NUMERIC,
    NATIVE_TIMEFRAMES,
    TimeRange,
    digest,
    utc_us,
    version,
)

ALGORITHM = "completed-agg-bars-v1"
NATIVE_QUALITY = "native-manifest-unknown-v1"


@dataclass(frozen=True)
class BarRequest:
    range: TimeRange
    timeframe_s: int
    as_of_us: int
    anchor_us: int
    warmup: Literal["none", "from-anchor"]
    lag_us: int = 0
    resets_us: tuple[int, ...] = ()

    def __post_init__(self) -> None:
        if not isinstance(self.range, TimeRange):
            raise ValueError("invalid_bar_range")
        if type(self.timeframe_s) is not int or self.timeframe_s not in NATIVE_TIMEFRAMES:
            raise ValueError("unsupported_bar_timeframe")
        utc_us(self.as_of_us, endpoint=True)
        utc_us(self.anchor_us)
        if self.anchor_us % self.step or self.warmup not in ("none", "from-anchor"):
            raise ValueError("invalid_bar_anchor_or_warmup")
        if type(self.lag_us) is not int or self.lag_us < 0:
            raise ValueError("invalid_bar_lag")
        if (
            not isinstance(self.resets_us, tuple)
            or len(self.resets_us) > 1024
            or tuple(sorted(set(self.resets_us))) != self.resets_us
        ):
            raise ValueError("invalid_bar_resets")
        for reset in self.resets_us:
            if utc_us(reset) % self.step:
                raise ValueError("unaligned_bar_reset")

    @property
    def step(self) -> int:
        return self.timeframe_s * 1_000_000

    @property
    def first_us(self) -> int:
        return (self.range.start_us + self.step - 1) // self.step * self.step

    @property
    def end_us(self) -> int:
        return min(self.range.end_us, max(0, self.as_of_us - self.lag_us)) // self.step * self.step

    @property
    def scan_range(self) -> TimeRange | None:
        if self.first_us >= self.end_us:
            return None
        start = (
            min(self.anchor_us, self.first_us) if self.warmup == "from-anchor" else self.first_us
        )
        return TimeRange(start, self.end_us)

    def payload(self) -> dict[str, object]:
        return {
            "range_start_us": str(self.range.start_us),
            "range_end_us": str(self.range.end_us),
            "timeframe_s": str(self.timeframe_s),
            "as_of_us": str(self.as_of_us),
            "anchor_us": str(self.anchor_us),
            "warmup": self.warmup,
            "lag_us": str(self.lag_us),
            "resets_us": [str(r) for r in self.resets_us],
            "boundary_policy": "whole-contained-epoch-aligned-bars-only",
        }


@dataclass(frozen=True)
class QualitySpan:
    range: TimeRange
    coverage: Literal["complete", "unknown", "excluded"]
    evidence_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.range, TimeRange) or self.coverage not in (
            "complete",
            "unknown",
            "excluded",
        ):
            raise ValueError("invalid_bar_quality_span")
        version(self.evidence_id)


@dataclass(frozen=True)
class QualityPolicy:
    """Explicit mathematical input evidence; never an override for native metadata."""

    max_spans: ClassVar[int] = 4096
    profile_id: str
    spans: tuple[QualitySpan, ...] = ()

    def __post_init__(self) -> None:
        version(self.profile_id)
        if (
            not isinstance(self.spans, tuple)
            or len(self.spans) > self.max_spans
            or any(not isinstance(s, QualitySpan) for s in self.spans)
        ):
            raise ValueError("invalid_bar_quality_policy")

    def near(self, start: int, end: int) -> tuple[QualitySpan, ...]:
        """Every span that may touch the interval, and maybe others."""
        return self.spans

    def at(self, start: int, end: int) -> tuple[str, str]:
        spans = sorted(
            (s for s in self.near(start, end) if s.range.start_us < end and start < s.range.end_us),
            key=lambda s: s.range.start_us,
        )
        if any(s.coverage == "excluded" for s in spans):
            return "excluded", "declared_exclusion"
        if any(s.coverage == "unknown" for s in spans):
            return "unknown", "declared_unknown"
        cursor = start
        for span in spans:
            if span.coverage == "complete" and span.range.start_us <= cursor:
                cursor = max(cursor, span.range.end_us)
        return ("complete", "") if cursor >= end else ("unknown", "coverage_not_proven")

    def payload(self) -> dict[str, object]:
        return {
            "profile_id": self.profile_id,
            "spans": [
                {
                    "start_us": str(s.range.start_us),
                    "end_us": str(s.range.end_us),
                    "coverage": s.coverage,
                    "evidence_id": s.evidence_id,
                }
                for s in self.spans
            ],
        }


@dataclass(frozen=True)
class OrderedQuality(QualityPolicy):
    """The same evidence in time order, found by search: a year of minutes has many spans."""

    max_spans: ClassVar[int] = 600_000

    def __post_init__(self) -> None:
        super().__post_init__()
        if any(b.range.start_us < a.range.end_us for a, b in zip(self.spans, self.spans[1:])):
            raise ValueError("invalid_bar_quality_policy")
        object.__setattr__(self, "_starts", [s.range.start_us for s in self.spans])

    def near(self, start: int, end: int) -> tuple[QualitySpan, ...]:
        starts: list[int] = getattr(self, "_starts")
        return self.spans[max(0, bisect_right(starts, start) - 1) : bisect_left(starts, end)]


@dataclass(frozen=True)
class CompletedBar:
    bar: Bar
    cvd_base: Decimal | None
    segment_id: str | None
    segment_start_us: int | None
    anchor_us: int
    partial_start: bool
    algorithm_available_at_us: int
    cvd_unavailable_reason: str | None

    def payload(self) -> dict[str, object]:
        return {
            **self.bar.payload(),
            "cvd_base": format(self.cvd_base, "f") if self.cvd_base is not None else None,
            "segment_id": self.segment_id,
            "segment_start_us": str(self.segment_start_us)
            if self.segment_start_us is not None
            else None,
            "anchor_us": str(self.anchor_us),
            "partial_start": self.partial_start,
            "algorithm_available_at_us": str(self.algorithm_available_at_us),
            "cvd_unavailable_reason": self.cvd_unavailable_reason,
        }


def _empty(start: int, end: int, coverage: str, reasons: str) -> Bar:
    if coverage != "complete":
        return Bar(start, end, coverage, reasons)
    return Bar(
        start,
        end,
        coverage,
        reasons,
        buy_base=exact_sum(()),
        sell_base=exact_sum(()),
        volume_base=exact_sum(()),
        delta_base=exact_sum(()),
        quote_volume=exact_sum((), 16),
        aggregate_event_count=0,
    )


_PRICE_SCALE = EXECUTION_NUMERIC.price_scale
_QTY_SCALE = EXECUTION_NUMERIC.qty_scale or 0
_PRICE_LIMIT = Decimal(10) ** (min(EXECUTION_NUMERIC.precision, 38) - _PRICE_SCALE)
_QTY_LIMIT = Decimal(10) ** (min(EXECUTION_NUMERIC.precision, 38) - _QTY_SCALE)
_BASE_LIMIT = Decimal(10) ** (38 - 8)  # exact_sum(scale=8) bound
_QUOTE_LIMIT = Decimal(10) ** (38 - 16)  # exact_sum(scale=16)/exact_product bound
_MAX_ID = 10**38 - 1
# Arithmetic only; fact validation keeps the caller's context, as before.
_EXACT = Context(prec=100, traps=[InvalidOperation, DivisionByZero, Overflow, Inexact, Rounded])


def _valid_fast(value: Decimal, scale: int, limit: Decimal) -> bool:
    """Sufficient (not necessary) condition for EXECUTION_NUMERIC.value to accept."""
    exponent = value.as_tuple().exponent
    return (
        value.is_finite()
        and isinstance(exponent, int)
        and exponent >= -scale
        and Decimal(0) < value < limit
    )


class _Accumulator:
    """Exact running sums for one bar, normalised once at close.

    Every addend is exact at scale 8 (prices/quantities) or 16 (their products), so raw
    sums under a 100-digit trapped `_EXACT` context equal the old per-fact `exact_sum` chain;
    `decimal_value` quantises to a fixed scale, so the closed values are identical.
    volume >= buy, sell and |delta|, so checking volume and quote after each fact raises
    `decimal_overflow` at the same fact as the per-field chain did.
    """

    __slots__ = ("open", "high", "low", "close", "buy", "sell", "quote", "count")

    def __init__(self) -> None:
        self.open: Decimal | None = None
        self.high: Decimal | None = None
        self.low: Decimal | None = None
        self.close: Decimal | None = None
        self.buy = Decimal(0)
        self.sell = Decimal(0)
        self.quote = Decimal(0)
        self.count = 0

    def add(self, price: Decimal, qty: Decimal, maker: bool) -> None:
        price_exponent, qty_exponent = price.as_tuple().exponent, qty.as_tuple().exponent
        assert isinstance(price_exponent, int) and isinstance(qty_exponent, int)
        # Error order mirrors the per-fact chain: base sums (Rounded, then overflow), then the
        # quote product (Rounded, then overflow), then the quote sum (LQA-R2-03).
        if qty_exponent < -8:
            exact_sum((qty,))  # Raises decimal.Rounded exactly as the per-fact chain did.
        if maker:
            self.sell = _EXACT.add(self.sell, qty)
        else:
            self.buy = _EXACT.add(self.buy, qty)
        if _EXACT.add(self.buy, self.sell) >= _BASE_LIMIT:
            raise ValueError("decimal_overflow")
        if price_exponent + qty_exponent < -16:
            exact_product(price, qty)  # Same: an over-long product exponent is rejected.
        if self.open is None:
            self.open = self.high = self.low = price
        else:
            assert self.high is not None and self.low is not None
            if price > self.high:
                self.high = price
            if price < self.low:
                self.low = price
        self.close = price
        product = _EXACT.multiply(price, qty)
        if product >= _QUOTE_LIMIT:
            raise ValueError("decimal_overflow")
        self.quote = _EXACT.add(self.quote, product)
        if self.quote >= _QUOTE_LIMIT:
            raise ValueError("decimal_overflow")
        self.count += 1

    def bar(self, empty: Bar) -> Bar:
        if not self.count:
            return empty
        buy, sell = exact_sum((self.buy,)), exact_sum((self.sell,))
        return replace(
            empty,
            open=self.open,
            close=self.close,
            high=self.high,
            low=self.low,
            buy_base=buy,
            sell_base=sell,
            volume_base=exact_sum((buy, sell)),
            delta_base=exact_sum((buy, sell.copy_negate())),
            quote_volume=exact_sum((self.quote,), 16),
            aggregate_event_count=integer_value(str(self.count)),
        )


def iter_completed_bars(
    facts: Iterable[FACT],
    request: BarRequest,
    quality: QualityPolicy,
    *,
    input_scope: str,
    check: Callable[[], None] = lambda: None,
) -> Iterator[CompletedBar]:
    """Pure kernel: explicit evidence, one accumulator and one-event lookahead.

    Native adapters must supply their actual quality; this function qualifies no
    provider. Output is provisional until the input owner confirms full exhaustion.
    """
    bounds = request.scan_range
    if bounds is None:
        return
    scope = digest(
        "cvd2",
        {
            "input": input_scope,
            "algorithm": ALGORITHM,
            "timeframe_s": str(request.timeframe_s),
            "anchor_us": str(request.anchor_us),
            "lag_us": str(request.lag_us),
            "resets_us": [str(r) for r in request.resets_us],
            "quality": quality.payload(),
        },
    )
    source = iter(facts)
    previous = (-1, -1)

    def advance() -> FACT | None:
        nonlocal previous
        while True:
            check()
            item = next(source, None)
            if item is None:
                return None
            time_us, event_id, price, qty, maker = item
            utc_us(time_us)
            # No value/quality inference from a suffix unavailable to this request.
            if time_us >= bounds.end_us:
                return None
            if type(event_id) is not int or (time_us, event_id) <= previous:
                raise ValueError("unordered_or_duplicate_bar_fact")
            if not 0 <= event_id <= _MAX_ID:
                integer_value(str(event_id))  # Raises the canonical error code.
            previous = time_us, event_id
            if (
                not isinstance(price, Decimal)
                or not isinstance(qty, Decimal)
                or type(maker) is not bool
            ):
                raise ValueError("invalid_exact_bar_fact")
            if not _valid_fast(price, _PRICE_SCALE, _PRICE_LIMIT):
                EXECUTION_NUMERIC.value(format(price, "f"))
            if not _valid_fast(qty, _QTY_SCALE, _QTY_LIMIT):
                EXECUTION_NUMERIC.value(format(qty, "f"), quantity=True)
            if time_us >= bounds.start_us:
                return item

    current = advance()
    segment: int | None = None
    total = exact_sum(())
    baseline_known = bounds.start_us == request.anchor_us
    for start in range(bounds.start_us, bounds.end_us, request.step):
        check()
        end = start + request.step
        coverage, reasons = quality.at(start, end)
        bar = _empty(start, end, coverage, reasons)
        accumulate = _Accumulator() if bar.eligible else None
        while current is not None and current[0] < end:
            if accumulate is not None:
                _, _, price, qty, maker = current
                accumulate.add(price, qty, maker)
            current = advance()
        if accumulate is not None:
            bar = accumulate.bar(bar)
        if start == request.anchor_us or start in request.resets_us:
            segment, baseline_known = None, True
        cvd: Decimal | None = None
        if not bar.eligible:
            segment, baseline_known = (
                None,
                True,
            )  # next eligible interval starts a new local segment
            reason = reasons
        elif start < request.anchor_us:
            segment = None
            reason = "before_anchor"
        elif not baseline_known:
            reason = "anchor_prefix_not_scanned"
        else:
            if segment is None:
                segment, total = start, exact_sum(())
            assert bar.delta_base is not None
            total = exact_sum((total, bar.delta_base))
            cvd, reason = total, None
        if start >= request.first_us:
            yield CompletedBar(
                bar,
                cvd,
                digest("segment2", {"scope": scope, "start_us": str(segment)})
                if segment is not None
                else None,
                segment,
                request.anchor_us,
                segment != request.anchor_us,
                end + request.lag_us,
                reason,
            )
