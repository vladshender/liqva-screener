"""Streaming completed crypto bars. Declared evidence is separate from observations."""

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Literal

from liqva.domain import exact_product, integer_value
from liqva.domain.indicators import FACT, Bar, exact_sum
from liqva.domain.v2 import EXECUTION_NUMERIC, TimeRange, digest, utc_us, version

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
        if type(self.timeframe_s) is not int or self.timeframe_s not in (60, 300, 900):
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

    profile_id: str
    spans: tuple[QualitySpan, ...] = ()

    def __post_init__(self) -> None:
        version(self.profile_id)
        if (
            not isinstance(self.spans, tuple)
            or len(self.spans) > 4096
            or any(not isinstance(s, QualitySpan) for s in self.spans)
        ):
            raise ValueError("invalid_bar_quality_policy")

    def at(self, start: int, end: int) -> tuple[str, str]:
        spans = sorted(
            (s for s in self.spans if s.range.start_us < end and start < s.range.end_us),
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


def _add(bar: Bar, price: Decimal, qty: Decimal, maker: bool) -> Bar:
    assert bar.buy_base is not None and bar.sell_base is not None and bar.quote_volume is not None
    buy = exact_sum((bar.buy_base, Decimal(0) if maker else qty))
    sell = exact_sum((bar.sell_base, qty if maker else Decimal(0)))
    return replace(
        bar,
        open=bar.open if bar.open is not None else price,
        close=price,
        high=max(bar.high if bar.high is not None else price, price),
        low=min(bar.low if bar.low is not None else price, price),
        buy_base=buy,
        sell_base=sell,
        volume_base=exact_sum((buy, sell)),
        delta_base=exact_sum((buy, sell.copy_negate())),
        quote_volume=exact_sum((bar.quote_volume, exact_product(price, qty)), 16),
        aggregate_event_count=integer_value(str((bar.aggregate_event_count or 0) + 1)),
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
            integer_value(str(event_id))
            previous = time_us, event_id
            if (
                not isinstance(price, Decimal)
                or not isinstance(qty, Decimal)
                or type(maker) is not bool
            ):
                raise ValueError("invalid_exact_bar_fact")
            EXECUTION_NUMERIC.value(format(price, "f"))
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
        while current is not None and current[0] < end:
            _, _, price, qty, maker = current
            if bar.eligible:
                bar = _add(bar, price, qty, maker)
            current = advance()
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
