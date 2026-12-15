"""Completed FX quote bars on the existing pinned, read-only FX reader."""

from collections.abc import Generator, Iterator
from dataclasses import asdict, dataclass
from decimal import Decimal, localcontext
from typing import TYPE_CHECKING, Literal

from liqva.domain.completed_bars import QualityPolicy
from liqva.domain.v2 import TimeRange, utc_us
from liqva.fx_calendar import Calendar
from liqva.sdk_fx import MAX_BATCH_ROWS, FXBatchStream, FXDatasetRef, Status
from liqva.storage import canonical

if TYPE_CHECKING:
    from liqva.sdk_fx import FXResearchReader

Basis = Literal["bid", "ask", "mid"]
BarStatus = Literal[
    "complete",
    "gap",
    "unknown",
    "excluded",
    "quarantined",
    "declared_closed",
    "partial_closure",
    "closure_conflict",
]
_COLUMNS = ("time_us", "bid_units", "ask_units", "valid")


@dataclass(frozen=True)
class FXBarRequest:
    range: TimeRange
    timeframe_s: int
    basis: Basis
    as_of_us: int
    lag_us: int = 0

    def __post_init__(self) -> None:
        if not isinstance(self.range, TimeRange):
            raise ValueError("invalid_fx_bar_range")
        if type(self.timeframe_s) is not int or self.timeframe_s not in (60, 300, 900):
            raise ValueError("unsupported_fx_bar_timeframe")
        if self.basis not in ("bid", "ask", "mid"):
            raise ValueError("unsupported_fx_bar_basis")
        utc_us(self.as_of_us, endpoint=True)
        utc_us(self.lag_us, endpoint=True)

    @property
    def step(self) -> int:
        return self.timeframe_s * 1_000_000

    @property
    def scan_range(self) -> TimeRange | None:
        step = self.step
        first = (self.range.start_us + step - 1) // step * step
        end = min(self.range.end_us, self.as_of_us - self.lag_us) // step * step
        return TimeRange(first, end) if first < end else None


@dataclass(frozen=True)
class FXFixtureQuality:
    """A caller's synthetic coverage declaration for one exact ref."""

    ref: FXDatasetRef
    policy: QualityPolicy

    def __post_init__(self) -> None:
        if not isinstance(self.ref, FXDatasetRef) or not isinstance(self.policy, QualityPolicy):
            raise ValueError("invalid_fx_fixture_quality")


@dataclass(frozen=True)
class FXCompletedBar:
    start_us: int
    end_us: int
    available_at_us: int
    basis: Basis
    status: BarStatus
    reason: str | None
    open: Decimal | None
    high: Decimal | None
    low: Decimal | None
    close: Decimal | None
    quote_count: int | None
    quarantined_count: int

    def payload(self) -> dict[str, str | None]:
        return {
            key: format(value, "f") if isinstance(value, Decimal) else value
            for key, value in {
                "start_us": str(self.start_us),
                "end_us": str(self.end_us),
                "available_at_us": str(self.available_at_us),
                "basis": self.basis,
                "status": self.status,
                "reason": self.reason,
                "open": self.open,
                "high": self.high,
                "low": self.low,
                "close": self.close,
                "quote_count": str(self.quote_count) if self.quote_count is not None else None,
                "quarantined_count": str(self.quarantined_count),
            }.items()
        }


@dataclass
class _Slot:
    first: int | None = None
    high: int = 0
    low: int = 0
    last: int = 0
    last_time_us: int | None = None
    count: int = 0
    quarantined: int = 0

    def add(self, stamp: int, price: int) -> None:
        if self.last_time_us is not None and stamp < self.last_time_us:
            raise ValueError("fx_bar_valid_time_order")
        if self.first is None:
            self.first = self.high = self.low = price
        self.high = max(self.high, price)
        self.low = min(self.low, price)
        self.last, self.last_time_us = price, stamp
        self.count += 1


class FXCompletedBarStream:
    """The reader owns the input lifetime. All yielded bars are provisional."""

    def __init__(
        self,
        reader: "FXResearchReader",
        ref: FXDatasetRef,
        request: FXBarRequest,
        calendar: Calendar,
        fixture_quality: FXFixtureQuality | None,
        batch_rows: int,
        input_batch_rows: int,
    ) -> None:
        if not isinstance(request, FXBarRequest) or not isinstance(calendar, Calendar):
            raise ValueError("invalid_fx_bar_request_or_calendar")
        if fixture_quality is not None and (
            not isinstance(fixture_quality, FXFixtureQuality) or fixture_quality.ref != ref
        ):
            raise ValueError("fx_fixture_ref_mismatch")
        if any(
            type(n) is not int or not 1 <= n <= MAX_BATCH_ROWS
            for n in (batch_rows, input_batch_rows)
        ):
            raise ValueError("invalid_fx_bar_batch_rows")

        reader._manifest(ref)
        self.reader, self.ref, self.request, self.calendar = reader, ref, request, calendar
        self.quality = fixture_quality.policy if fixture_quality else None
        self.batch_rows = batch_rows
        self.bounds = request.scan_range
        self.price_scale = ref.profile.price_scale + int(request.basis == "mid")
        self.status: Status = "pending"
        self.input: FXBatchStream | None = None
        if self.bounds is not None:
            self.input = reader.iter_batches(
                ref,
                self.bounds,
                _COLUMNS,
                null_time_policy="include-diagnostics",
                batch_rows=input_batch_rows,
            )
        self.provenance_json = canonical(
            {
                "input_ref": asdict(ref),
                "algorithm": "fx-completed-quote-bars-v1",
                "request": {
                    "start_us": str(request.range.start_us),
                    "end_us": str(request.range.end_us),
                    "timeframe_s": str(request.timeframe_s),
                    "basis": request.basis,
                    "as_of_us": str(request.as_of_us),
                    "lag_us": str(request.lag_us),
                },
                "calendar": {
                    "rules_version": calendar.rules_version,
                    "convention": calendar.convention,
                    "timezone_provenance": calendar.timezone_provenance,
                    "closures": [
                        {
                            "start_us": str(closure.interval.start_us),
                            "end_us": str(closure.interval.end_us),
                            "evidence": closure.evidence,
                        }
                        for closure in calendar.closures
                    ],
                },
                "quality_scope": "declared-synthetic-fixture" if self.quality else "native-unknown",
                "fixture_quality": self.quality.payload() if self.quality else None,
                "native_coverage": "unknown",
                "availability": "latest-final-not-point-in-time",
                "historical_available_at": "missing",
                "time_policy": "whole-contained-utc-slots-close-plus-lag",
                "numeric_policy": "integer-price-units-exact-midpoint-v1",
                "price_scale": self.price_scale,
                "order_policy": "reader-source-order-within-time",
            }
        )
        self._batches = self._iterate()

    def __iter__(self) -> "FXCompletedBarStream":
        return self

    def __next__(self) -> tuple[FXCompletedBar, ...]:
        if self.status in ("complete", "incomplete", "failed"):
            raise StopIteration
        try:
            self.reader.check()
            return next(self._batches)
        except StopIteration:
            raise
        except BaseException:
            self.status = "failed"
            self.close()
            raise

    def close(self) -> None:
        self._batches.close()
        if self.input is not None:
            self.input.close()
        if self.status not in ("complete", "failed"):
            self.status = "failed" if self.reader.control.is_cancelled() else "incomplete"

    def _facts(self) -> Iterator[tuple[int, int, int, bool]]:
        if self.input is None:
            return
        for batch in self.input:
            for stamp, bid, ask, valid in batch:
                # Untimed diagnostics remain visible on the raw reader summary.
                if stamp is not None:
                    yield stamp, bid, ask, valid
        if self.input.status != "complete":
            raise ValueError("incomplete_fx_bar_input")

    def _bars(self, bounds: TimeRange) -> Iterator[FXCompletedBar]:
        facts = self._facts()
        fact = next(facts, None)
        step = self.request.step
        basis = self.request.basis
        for start in range(bounds.start_us, bounds.end_us, step):
            self.reader.check()
            end = start + step
            slot = _Slot()
            while fact is not None and fact[0] < end:
                stamp, bid, ask, valid = fact
                if stamp < start:
                    raise ValueError("fx_bar_record_in_finalized_slot")
                if valid:
                    price = bid if basis == "bid" else ask if basis == "ask" else (bid + ask) * 5
                    slot.add(stamp, price)
                else:
                    slot.quarantined += 1
                fact = next(facts, None)
            yield self._finish(start, end, slot)

    def _finish(self, start: int, end: int, slot: _Slot) -> FXCompletedBar:
        spans = self.calendar.spans(TimeRange(start, end))
        labels = {label for _, label in spans}
        coverage, reason = (
            self.quality.at(start, end)
            if self.quality
            else (
                "unknown",
                "coverage_not_proven",
            )
        )
        status: BarStatus
        if labels == {"declared_closed"}:
            if slot.count or slot.quarantined:
                status, reason = "closure_conflict", "records_in_declared_closure"
            else:
                status, reason = "declared_closed", "calendar_closure"
        elif slot.quarantined:
            status, reason = "quarantined", "invalid_timed_quotes"
        elif "declared_closed" in labels:
            status, reason = "partial_closure", "slot_intersects_declared_closure"
        elif coverage == "excluded":
            status = "excluded"
        elif coverage != "complete":
            status = "unknown"
        elif slot.first is None:
            status, reason = "gap", "no_quotes_in_declared_fixture_span"
        else:
            status, reason = "complete", ""
        prices: tuple[Decimal | None, Decimal | None, Decimal | None, Decimal | None]
        if status == "complete":
            assert slot.first is not None
            with localcontext() as ctx:
                ctx.prec = 100
                prices = (
                    Decimal(slot.first).scaleb(-self.price_scale),
                    Decimal(slot.high).scaleb(-self.price_scale),
                    Decimal(slot.low).scaleb(-self.price_scale),
                    Decimal(slot.last).scaleb(-self.price_scale),
                )
        else:
            prices = (None, None, None, None)
        return FXCompletedBar(
            start,
            end,
            end + self.request.lag_us,
            self.request.basis,
            status,
            reason or None,
            *prices,
            slot.count if status == "complete" else None,
            slot.quarantined,
        )

    def _iterate(self) -> Generator[tuple[FXCompletedBar, ...], None, None]:
        self.status = "streaming"
        batch: list[FXCompletedBar] = []
        if self.bounds is not None:
            for bar in self._bars(self.bounds):
                batch.append(bar)
                if len(batch) == self.batch_rows:
                    yield tuple(batch)
                    batch.clear()
        self.reader.check()
        if self.input is None:
            self.reader._manifest(self.ref)
        elif self.input.status != "complete":
            raise ValueError("incomplete_fx_bar_input")
        if batch:
            yield tuple(batch)
        self.status = "complete"
