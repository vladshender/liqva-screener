"""Closed registry of causal event detectors consumed generically by Event Study.

A detector declares its typed spec/series/result, the bar window its input refs span and
how one result marks a detected event. Consumers look a detector up by the spec algorithm
instead of branching on concrete types, so a new detector is one domain module plus one
entry here. Registration is explicit Python; nothing is imported or executed dynamically.
"""

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import Field, dataclass
from decimal import Decimal
from typing import Any, ClassVar, Protocol

from liqva.domain.features import (
    SWING_ALGORITHM,
    BarRecord,
    BarRef,
    BarSeriesRef,
    FeatureResult,
    FeatureSeriesRef,
    SwingSpec,
    iter_swings,
)
from liqva.domain.fvg import ALGORITHM as FVG_ALGORITHM
from liqva.domain.fvg import FvgResult, FvgSeriesRef, FvgSpec, FvgZone, iter_fvgs


class EventSpec(Protocol):
    @property
    def algorithm(self) -> str: ...
    @property
    def timeframe_s(self) -> int: ...
    @property
    def config_id(self) -> str: ...


class EventSeries(Protocol):
    # Series are frozen dataclasses: their asdict() is part of protocol and input identity.
    __dataclass_fields__: ClassVar[dict[str, Field[Any]]]

    @property
    def bars(self) -> BarSeriesRef: ...
    @property
    def spec(self) -> EventSpec: ...


class EventResult(Protocol):
    @property
    def series(self) -> EventSeries: ...
    @property
    def value(self) -> object: ...
    @property
    def event_time_us(self) -> int: ...
    @property
    def available_at_us(self) -> int | None: ...
    @property
    def input_refs(self) -> tuple[BarRef, ...]: ...


@dataclass(frozen=True)
class Detector:
    algorithm: str
    series_type: type[Any]
    result_type: type[Any]
    # Bars before/after the event bar that every detected event's input refs span.
    window: Callable[[Any], tuple[int, int]]
    detected: Callable[[object], bool]
    iterate: Callable[..., Iterator[Any]]
    # Builds the spec from wire fields; `uint` is the caller's strict integer parser.
    spec_from_wire: Callable[[Mapping[str, Any], Callable[[object], int]], Any]

    def results(
        self,
        records: Iterable[BarRecord],
        series: EventSeries,
        *,
        check: Callable[[], None] = lambda: None,
    ) -> Iterator[EventResult]:
        return self.iterate(records, series, check=check)

    def series(self, bars: BarSeriesRef, spec: Any) -> EventSeries:
        series: EventSeries = self.series_type(bars, spec)
        return series


SWING = Detector(
    SWING_ALGORITHM,
    FeatureSeriesRef,
    FeatureResult,
    lambda spec: (spec.left, spec.right),
    lambda value: isinstance(value, Decimal),
    iter_swings,
    lambda spec, uint: SwingSpec(
        uint(spec["timeframe_s"]), uint(spec["left"]), uint(spec["right"]), spec["side"]
    ),
)
FVG = Detector(
    FVG_ALGORITHM,
    FvgSeriesRef,
    FvgResult,
    lambda spec: (1, 1),
    lambda value: isinstance(value, FvgZone),
    iter_fvgs,
    lambda spec, uint: FvgSpec(uint(spec["timeframe_s"]), spec["direction"]),
)
DETECTORS: dict[str, Detector] = {d.algorithm: d for d in (SWING, FVG)}


def detector(algorithm: object) -> Detector:
    found = DETECTORS.get(algorithm) if isinstance(algorithm, str) else None
    if found is None:
        raise ValueError("unknown_event_detector")
    return found


def detector_for(series: object) -> Detector:
    """The registered detector owning this series, else ValueError."""
    spec = getattr(series, "spec", None)
    found = detector(getattr(spec, "algorithm", None))
    if not isinstance(series, found.series_type):
        raise ValueError("unknown_event_detector")
    return found
