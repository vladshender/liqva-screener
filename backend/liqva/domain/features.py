"""Versioned strict swing baseline. No source quality or historical PIT inference."""

from collections import deque
from collections.abc import Callable, Iterable, Iterator
from dataclasses import asdict, dataclass
from decimal import Decimal
from typing import Literal

from liqva.domain.completed_bars import ALGORITHM, BarRequest, CompletedBar, QualityPolicy
from liqva.domain.dataset_ref import DatasetRef
from liqva.domain.v2 import FX_MONTH, FX_WEEK, NATIVE_TIMEFRAMES, digest, utc_us

SWING_ALGORITHM = "strict-window-swing-v1"
FX_STUDY_QUALITY = "fx-study-bar-admission-v1"
# Original fixed lag retained for archived FX protocols.
FX_STUDY_LAG_US = 41 * 60_000_000
FX_STUDY_RELEASE = "fx-monotone-bar-release-v1"
MAX_SIDE = 128
# Three candles of an FX trading day. Only series with the FX release schedule may have it,
# or a week, or a month.
EIGHT_HOURS = 28_800
FEATURE_TIMEFRAMES = (*NATIVE_TIMEFRAMES, EIGHT_HOURS, FX_WEEK, FX_MONTH)


@dataclass(frozen=True)
class BarSeriesRef:
    dataset: DatasetRef
    timeframe_s: int
    lag_us: int
    config_id: str
    quality: QualityPolicy
    algorithm: Literal["completed-agg-bars-v1"] = "completed-agg-bars-v1"

    def __post_init__(self) -> None:
        if (
            not isinstance(self.dataset, DatasetRef)
            or type(self.timeframe_s) is not int
            or type(self.lag_us) is not int
            or self.lag_us < 0
            or not isinstance(self.quality, QualityPolicy)
            or self.timeframe_s
            not in (FEATURE_TIMEFRAMES if self.variable_release else NATIVE_TIMEFRAMES)
            or (self.fx and self.lag_us not in (0, FX_STUDY_LAG_US))
            or self.algorithm != ALGORITHM
            or not isinstance(self.config_id, str)
            or not self.config_id.startswith("bar-config2_")
        ):
            raise ValueError("invalid_bar_series_ref")

    @classmethod
    def from_request(
        cls, dataset: DatasetRef, request: BarRequest, quality: QualityPolicy
    ) -> "BarSeriesRef":
        # Range/cutoff are query bounds, not a new algorithm identity per prefix.
        config = request.payload()
        for key in ("range_start_us", "range_end_us", "as_of_us"):
            del config[key]
        return cls(
            dataset, request.timeframe_s, request.lag_us, digest("bar-config2", config), quality
        )

    @property
    def step(self) -> int:
        return self.timeframe_s * 1_000_000

    @property
    def fx(self) -> bool:
        return self.quality.profile_id == FX_STUDY_QUALITY

    @property
    def variable_release(self) -> bool:
        return self.fx and self.lag_us == 0

    def valid_availability(self, end: int, available: int) -> bool:
        if self.variable_release:
            return 0 <= available - end <= FX_STUDY_LAG_US
        return available == end + self.lag_us

    def close_at_or_after(self, value: int) -> int:
        if self.fx:
            from liqva.fx_m1 import close_at_or_after

            return close_at_or_after(value, self.timeframe_s)
        return max(1, (value + self.step - 1) // self.step) * self.step

    def valid_bounds(self, start: int, end: int) -> bool:
        if self.fx:
            return (
                self.close_at_or_after(start) == start and self.close_at_or_after(start + 1) == end
            )
        return start % self.step == 0 and end == start + self.step


@dataclass(frozen=True)
class BarRef:
    series: BarSeriesRef
    start_us: int
    end_us: int
    available_at_us: int
    coverage: str
    reasons: str

    def __post_init__(self) -> None:
        utc_us(self.start_us)
        utc_us(self.end_us, endpoint=True)
        utc_us(self.available_at_us, endpoint=True)
        if not self.series.valid_bounds(
            self.start_us, self.end_us
        ) or not self.series.valid_availability(self.end_us, self.available_at_us):
            raise ValueError("bar_time_or_timeframe_mismatch")


@dataclass(frozen=True)
class BarRecord:
    series: BarSeriesRef
    value: CompletedBar

    def __post_init__(self) -> None:
        self.input_ref  # Validate at the typed boundary, before lookup/window use.
        expected, _ = self.series.quality.at(self.value.bar.start_us, self.value.bar.end_us)
        if self.value.bar.coverage != expected:
            raise ValueError("bar_quality_ref_mismatch")

    @property
    def input_ref(self) -> BarRef:
        bar = self.value.bar
        return BarRef(
            self.series,
            bar.start_us,
            bar.end_us,
            self.value.algorithm_available_at_us,
            bar.coverage,
            bar.reasons,
        )

    @property
    def event_time_us(self) -> int:
        return self.value.bar.start_us

    @property
    def available_at_us(self) -> int:
        return self.value.algorithm_available_at_us

    @property
    def unavailable_reason(self) -> str | None:
        bar = self.value.bar
        if not bar.eligible:
            return bar.reasons or "coverage_not_proven"
        if any(v is None for v in (bar.open, bar.high, bar.low, bar.close)):
            return "empty_ohlc"
        return None


@dataclass(frozen=True)
class SwingSpec:
    timeframe_s: int
    left: int
    right: int
    side: Literal["high", "low"]
    basis: Literal["high-low"] = "high-low"
    tie_policy: Literal["strict"] = "strict"
    algorithm: Literal["strict-window-swing-v1"] = "strict-window-swing-v1"

    def __post_init__(self) -> None:
        if (
            type(self.timeframe_s) is not int
            or self.timeframe_s not in FEATURE_TIMEFRAMES
            or any(type(n) is not int or not 1 <= n <= MAX_SIDE for n in (self.left, self.right))
            or self.side not in ("high", "low")
            or self.basis != "high-low"
            or self.tie_policy != "strict"
            or self.algorithm != SWING_ALGORITHM
        ):
            raise ValueError("invalid_swing_spec")

    @property
    def config_id(self) -> str:
        return digest("swing-config2", asdict(self))


@dataclass(frozen=True)
class FeatureSeriesRef:
    bars: BarSeriesRef
    spec: SwingSpec

    def __post_init__(self) -> None:
        if self.spec.timeframe_s != self.bars.timeframe_s:
            raise ValueError("feature_timeframe_mismatch")


@dataclass(frozen=True)
class FeatureResult:
    series: FeatureSeriesRef
    value: Decimal | Literal[False] | None
    unavailable_reason: str | None
    event_time_us: int
    available_at_us: int | None
    confirmation_lag_us: int | None
    input_refs: tuple[BarRef, ...]

    def __post_init__(self) -> None:
        utc_us(self.event_time_us)
        if (
            not isinstance(self.input_refs, tuple)
            or not self.input_refs
            or len(self.input_refs) > 2 * MAX_SIDE + 1
            or any(r.series != self.series.bars for r in self.input_refs)
            or not any(r.start_us == self.event_time_us for r in self.input_refs)
            or (self.value is None) != bool(self.unavailable_reason)
            or (
                self.value is not None
                and self.value is not False
                and not isinstance(self.value, Decimal)
            )
            or (isinstance(self.value, Decimal) and not self.value.is_finite())
        ):
            raise ValueError("invalid_feature_result_or_refs")
        if self.available_at_us is None:
            if (
                self.unavailable_reason != "insufficient_right_history"
                or self.confirmation_lag_us is not None
            ):
                raise ValueError("invalid_unconfirmed_feature")
        else:
            utc_us(self.available_at_us, endpoint=True)
            if (
                self.unavailable_reason == "insufficient_right_history"
                or self.available_at_us < max(r.available_at_us for r in self.input_refs)
                or type(self.confirmation_lag_us) is not int
                or self.confirmation_lag_us
                != self.available_at_us
                - next(r.end_us for r in self.input_refs if r.start_us == self.event_time_us)
            ):
                raise ValueError("invalid_feature_availability")
        if self.value is not None and (
            len(self.input_refs) != self.series.spec.left + self.series.spec.right + 1
            or self.input_refs[self.series.spec.left].start_us != self.event_time_us
            or any(r.coverage != "complete" for r in self.input_refs)
            or any(b.start_us != a.end_us for a, b in zip(self.input_refs, self.input_refs[1:]))
            or self.available_at_us != self.input_refs[-1].available_at_us
        ):
            raise ValueError("ineligible_feature_value")

    def payload(self) -> dict[str, object]:
        return {
            "feature": "swing-" + self.series.spec.side,
            "algorithm": self.series.spec.algorithm,
            "config_id": self.series.spec.config_id,
            "series": asdict(self.series),
            "value": format(self.value, "f") if isinstance(self.value, Decimal) else self.value,
            "unavailable_reason": self.unavailable_reason,
            "event_time_us": str(self.event_time_us),
            "available_at_us": str(self.available_at_us)
            if self.available_at_us is not None
            else None,
            "confirmation_lag_us": str(self.confirmation_lag_us)
            if self.confirmation_lag_us is not None
            else None,
            # Parent series supplies the same dataset/config/quality for every input.
            "input_refs": [
                {
                    "start_us": str(r.start_us),
                    "end_us": str(r.end_us),
                    "available_at_us": str(r.available_at_us),
                    "coverage": r.coverage,
                    "reasons": r.reasons,
                }
                for r in self.input_refs
            ],
            "availability": "latest-final-not-point-in-time",
            "historical_available_at": "missing",
        }


def iter_swings(
    records: Iterable[BarRecord],
    series: FeatureSeriesRef,
    *,
    check: Callable[[], None] = lambda: None,
) -> Iterator[FeatureResult]:
    """One result per supplied pivot; terminal tails are explicit unavailable records.

    Up to left+right+1 bars retained, without compressing a discontinuous window.
    Tail diagnostics only follow successful input exhaustion; all output is provisional
    until its input owner and consumer exhaust successfully.
    """
    spec = series.spec
    window: deque[BarRecord] = deque(maxlen=spec.left + spec.right + 1)
    previous = -1
    count = 0

    def result(pivot: BarRecord, reason: str | None = None) -> FeatureResult:
        refs = tuple(r.input_ref for r in window)
        if reason is None and any(b.start_us != a.end_us for a, b in zip(refs, refs[1:])):
            reason = "noncontiguous_window"
        if reason is None:
            reason = next((r.unavailable_reason for r in window if r.unavailable_reason), None)
        value: Decimal | Literal[False] | None = None
        if reason is None:
            price = getattr(pivot.value.bar, spec.side)
            assert isinstance(price, Decimal)
            others = [getattr(r.value.bar, spec.side) for r in window if r is not pivot]
            is_swing = all(price > v if spec.side == "high" else price < v for v in others)
            value = price if is_swing else False
        available = (
            None
            if reason == "insufficient_right_history"
            else max(r.available_at_us for r in window)
        )
        return FeatureResult(
            series,
            value,
            reason,
            pivot.event_time_us,
            available,
            available - pivot.value.bar.end_us if available is not None else None,
            refs,
        )

    for record in records:
        check()
        if record.series != series.bars:
            raise ValueError("swing_input_ref_mismatch")
        if record.event_time_us <= previous:
            raise ValueError("nonmonotone_swing_input")
        if (
            series.bars.variable_release
            and window
            and record.available_at_us < window[-1].available_at_us
        ):
            raise ValueError("nonmonotone_swing_availability")
        previous = record.event_time_us
        window.append(record)
        count += 1
        if count > spec.right:
            pivot = window[-spec.right - 1]
            yield result(
                pivot, "insufficient_left_history" if count <= spec.left + spec.right else None
            )
    # A failure/incomplete owner raises before here; never synthesize successful tails.
    for pivot in list(window)[-min(count, spec.right) :] if count else ():
        check()
        yield result(pivot, "insufficient_right_history")
