"""Exact historical bars and segmented CVD. No database or transport dependencies."""

from collections.abc import Iterable
from dataclasses import asdict, dataclass, replace
from decimal import Decimal, Inexact, ROUND_HALF_EVEN, Rounded, localcontext
from uuid import NAMESPACE_URL, uuid5

from liqva.domain import Coverage, Feed, Market, PERP_EXCLUSION, Span, decimal_value, exact_product

MINUTE = 60_000_000
DAY = 86_400_000_000
ALGORITHM = "bars-v1"
FACT = tuple[int, int, Decimal, Decimal, bool]
FIELDS = (
    "open",
    "high",
    "low",
    "close",
    "buy_base",
    "sell_base",
    "volume_base",
    "delta_base",
    "quote_volume",
    "execution_count",
    "aggregate_event_count",
)


class NumericDomainError(ValueError):
    """Exact cumulative output exceeds the supported decimal(38,8) domain."""


def exact_sum(values: Iterable[Decimal], scale: int = 8) -> Decimal:
    with localcontext() as context:
        context.prec = 100
        context.traps[Inexact] = context.traps[Rounded] = True
        return decimal_value(format(sum(values, Decimal(0)), "f"), scale)


def percent(delta: Decimal, volume: Decimal) -> str | None:
    if volume == 0:
        return None
    with localcontext() as context:
        context.prec = 100
        return format(
            (100 * delta / volume).quantize(Decimal("0.000000000001"), rounding=ROUND_HALF_EVEN),
            "f",
        )


@dataclass(frozen=True)
class Bar:
    start_us: int
    end_us: int
    coverage: str
    reasons: str
    open: Decimal | None = None
    high: Decimal | None = None
    low: Decimal | None = None
    close: Decimal | None = None
    buy_base: Decimal | None = None
    sell_base: Decimal | None = None
    volume_base: Decimal | None = None
    delta_base: Decimal | None = None
    quote_volume: Decimal | None = None
    execution_count: int | None = None
    aggregate_event_count: int | None = None

    @property
    def eligible(self) -> bool:
        return self.coverage in (Coverage.COMPLETE, Coverage.RECOVERED)

    def payload(self) -> dict[str, object]:
        result: dict[str, object] = {}
        for key, value in asdict(self).items():
            result[key] = (
                format(value, "f")
                if isinstance(value, Decimal)
                else (str(value) if type(value) is int else value)
            )
        result["delta_percent"] = (
            percent(self.delta_base, self.volume_base)
            if self.delta_base is not None and self.volume_base is not None
            else None
        )
        result["unavailable_reason"] = (
            self.reasons if not self.eligible else "zero_volume" if self.volume_base == 0 else None
        )
        return result


def covered(span: Span, complete: tuple[Span, ...]) -> bool:
    cursor = span.start_us
    for item in sorted(complete, key=lambda s: s.start_us):
        if item.start_us <= cursor:
            cursor = max(cursor, item.end_us)
    return cursor >= span.end_us


def aggregate_minutes(
    facts: Iterable[FACT],
    day_us: int,
    feed: Feed,
    market: Market,
    complete: tuple[Span, ...],
    excluded: tuple[Span, ...],
) -> list[Bar]:
    if day_us % DAY:
        raise ValueError("unaligned_day")
    # Fixed 1440 accumulators, independent of number of source trades.
    slots = [
        Bar(
            day_us + i * MINUTE,
            day_us + (i + 1) * MINUTE,
            Coverage.COMPLETE,
            "",
            buy_base=Decimal(0),
            sell_base=Decimal(0),
            volume_base=Decimal(0),
            delta_base=Decimal(0),
            quote_volume=Decimal(0),
            execution_count=0 if feed == Feed.RAW else None,
            aggregate_event_count=0 if feed == Feed.AGG else None,
        )
        for i in range(1440)
    ]
    previous = (-1, -1)
    for time_us, event_id, price, qty, maker in facts:
        if (time_us, event_id) < previous or not day_us <= time_us < day_us + DAY:
            raise ValueError("unordered_or_outside_day")
        previous = time_us, event_id
        index = (time_us - day_us) // MINUTE
        old = slots[index]
        assert (
            old.buy_base is not None and old.sell_base is not None and old.quote_volume is not None
        )
        buy = exact_sum((old.buy_base, Decimal(0) if maker else qty))
        sell = exact_sum((old.sell_base, qty if maker else Decimal(0)))
        slots[index] = replace(
            old,
            open=old.open if old.open is not None else price,
            close=price,
            high=max(old.high or price, price),
            low=min(old.low or price, price),
            buy_base=buy,
            sell_base=sell,
            volume_base=exact_sum((buy, sell)),
            delta_base=exact_sum((buy, sell.copy_negate())),
            quote_volume=exact_sum((old.quote_volume, exact_product(price, qty)), 16),
            execution_count=(old.execution_count + 1 if old.execution_count is not None else None),
            aggregate_event_count=(
                old.aggregate_event_count + 1 if old.aggregate_event_count is not None else None
            ),
        )
    masks = excluded + ((Span(*PERP_EXCLUSION),) if market == Market.PERP else ())
    result = []
    for bar in slots:
        span = Span(bar.start_us, bar.end_us)
        reasons = []
        if not covered(span, complete):
            reasons.append("unknown")
        if any(span.overlaps(mask) for mask in masks):
            reasons.append("excluded")
        if reasons:
            bar = Bar(
                bar.start_us,
                bar.end_us,
                Coverage.EXCLUDED if "excluded" in reasons else Coverage.UNKNOWN,
                ",".join(reasons),
            )
        else:
            # Scale-normalize covered empty slots too.
            bar = replace(
                bar,
                buy_base=decimal_value(format(bar.buy_base, "f")),
                sell_base=decimal_value(format(bar.sell_base, "f")),
                volume_base=decimal_value(format(bar.volume_base, "f")),
                delta_base=decimal_value(format(bar.delta_base, "f")),
                quote_volume=decimal_value(format(bar.quote_volume, "f"), 16),
            )
        result.append(bar)
    return result


def resample(minutes: list[Bar], tf: int) -> list[Bar]:
    if tf not in (60, 300, 900) or len(minutes) != 1440:
        raise ValueError("invalid_resample")
    if tf == 60:
        return minutes
    result = []
    step = tf // 60
    for i in range(0, 1440, step):
        children = minutes[i : i + step]
        start, end = children[0].start_us, children[-1].end_us
        if any(not c.eligible for c in children):
            reasons = sorted({r for c in children for r in c.reasons.split(",") if r})
            result.append(
                Bar(
                    start,
                    end,
                    Coverage.EXCLUDED if "excluded" in reasons else Coverage.UNKNOWN,
                    ",".join(reasons),
                )
            )
            continue
        nonempty = [c for c in children if c.open is not None]
        result.append(
            Bar(
                start,
                end,
                Coverage.COMPLETE,
                "",
                open=nonempty[0].open if nonempty else None,
                close=nonempty[-1].close if nonempty else None,
                high=max(c.high for c in nonempty if c.high is not None) if nonempty else None,
                low=min(c.low for c in nonempty if c.low is not None) if nonempty else None,
                buy_base=exact_sum(c.buy_base for c in children if c.buy_base is not None),
                sell_base=exact_sum(c.sell_base for c in children if c.sell_base is not None),
                volume_base=exact_sum(c.volume_base for c in children if c.volume_base is not None),
                delta_base=exact_sum(c.delta_base for c in children if c.delta_base is not None),
                quote_volume=exact_sum(
                    (c.quote_volume for c in children if c.quote_volume is not None), 16
                ),
                execution_count=sum(c.execution_count or 0 for c in children)
                if children[0].execution_count is not None
                else None,
                aggregate_event_count=sum(c.aggregate_event_count or 0 for c in children)
                if children[0].aggregate_event_count is not None
                else None,
            )
        )
    return result


def with_cvd(
    bars: Iterable[Bar], scope: str, anchor_us: int | None = None
) -> list[dict[str, object]]:
    result = []
    segment: int | None = None
    total = Decimal(0)
    previous_end: int | None = None
    for bar in bars:
        reset_anchor = anchor_us if anchor_us is not None else bar.start_us // DAY * DAY
        if bar.start_us < reset_anchor:
            continue
        if previous_end != bar.start_us or bar.start_us == reset_anchor:
            segment = None
        payload = bar.payload()
        if not bar.eligible:
            segment = None
            payload.update(
                cvd_base=None, segment_id=None, anchor_us=str(reset_anchor), partial_start=True
            )
        else:
            if segment is None:
                segment, total = bar.start_us, Decimal(0)
            assert bar.delta_base is not None
            try:
                total = exact_sum((total, bar.delta_base))
            except (ValueError, ArithmeticError) as exc:
                raise NumericDomainError("numeric_out_of_domain") from exc
            payload.update(
                cvd_base=format(total, "f"),
                segment_id=str(uuid5(NAMESPACE_URL, f"{scope}:{segment}")),
                anchor_us=str(reset_anchor),
                partial_start=segment != reset_anchor,
            )
        previous_end = bar.end_us
        result.append(payload)
    return result
