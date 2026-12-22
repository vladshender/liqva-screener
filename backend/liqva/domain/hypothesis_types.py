"""Candidate defaults and immutable evidence for the E3 research hypothesis."""

from dataclasses import asdict, dataclass, fields
from decimal import Decimal
import json
from typing import Literal

from liqva.domain.features import SWING_ALGORITHM, BarRecord, BarRef, BarSeriesRef, SwingSpec
from liqva.domain.fvg import ALGORITHM as FVG_ALGORITHM
from liqva.domain.fvg import FvgSpec, FvgZone
from liqva.domain.v2 import MAX_TIME_US, digest


class _DefaultWindow(int):
    pass


@dataclass(frozen=True)
class HypothesisSpec:
    """Versioned candidate defaults. Semantic policy names are closed for v1."""

    direction: Literal["long", "short"] = "long"
    zone_tf_s: int = 300
    observation_tf_s: int = 300
    return_bars: int = _DefaultWindow(48)
    rejection_bars: int = 12
    target_bars: int = 96
    swing_left: int = 2
    swing_right: int = 2
    target_max_age_us: int = 86_400_000_000
    wick_numerator: int = 1
    wick_denominator: int = 2
    active_limit: int = 256
    return_inclusive: bool = True
    require_zone_contact: bool = True
    strict_rejection_close: bool = True
    strict_invalidation_close: bool = True
    strict_target_selection: bool = True
    target_hit_inclusive: bool = True
    version: Literal["fvg-retest-rejection-swing-v1"] = "fvg-retest-rejection-swing-v1"
    fvg_rule: Literal["strict-three-candle-fvg-v1"] = FVG_ALGORITHM
    swing_rule: Literal["strict-window-swing-v1"] = "strict-window-swing-v1"
    window_rule: Literal["whole-bar-release-half-open-v1"] = "whole-bar-release-half-open-v1"
    priority_rule: Literal["invalidation-first-ambiguous-target-v1"] = (
        "invalidation-first-ambiguous-target-v1"
    )
    target_rule: Literal["nearest-latest-pivot-freeze-v1"] = "nearest-latest-pivot-freeze-v1"
    quality_rule: Literal["unknown-on-gap-reset-swings-v1"] = "unknown-on-gap-reset-swings-v1"
    order_rule: Literal["release-close-swing-bar-zone-v1"] = "release-close-swing-bar-zone-v1"

    def __post_init__(self) -> None:
        if isinstance(self.return_bars, _DefaultWindow):
            object.__setattr__(self, "return_bars", 288 if self.zone_tf_s == 3600 else 48)
        if (
            self.direction not in ("long", "short")
            or self.observation_tf_s != 300
            or self.zone_tf_s not in (300, 3600)
            or self.swing_rule != SWING_ALGORITHM
        ):
            raise ValueError("invalid_hypothesis_series")
        for field in fields(self):
            value = getattr(self, field.name)
            if type(value) is not (int if field.name == "return_bars" else type(field.default)):
                raise ValueError("invalid_hypothesis_parameter")
            if (field.name.endswith("_rule") or field.name == "version") and value != field.default:
                raise ValueError("unsupported_hypothesis_policy")
        if (
            min(self.return_bars, self.rejection_bars, self.target_bars, self.active_limit) < 1
            or max(self.return_bars, self.rejection_bars, self.target_bars) > 1_000_000
            or not 0 <= self.target_max_age_us <= MAX_TIME_US
            or not 0 <= self.wick_numerator <= self.wick_denominator <= 1_000_000_000
            or self.wick_denominator == 0
        ):
            raise ValueError("invalid_hypothesis_bounds")
        self.swing_spec()

    def swing_spec(self) -> SwingSpec:
        return SwingSpec(
            self.observation_tf_s,
            self.swing_left,
            self.swing_right,
            "high" if self.direction == "long" else "low",
            algorithm=self.swing_rule,
        )

    def fvg_spec(self) -> FvgSpec:
        return FvgSpec(
            self.zone_tf_s, "bullish" if self.direction == "long" else "bearish", self.fvg_rule
        )

    @property
    def spec_id(self) -> str:
        return digest("hypothesis-spec", asdict(self))


@dataclass(frozen=True)
class CandlePrices:
    open: Decimal
    high: Decimal
    low: Decimal
    close: Decimal


@dataclass(frozen=True)
class InputBar:
    start_us: int
    end_us: int
    available_at_us: int
    coverage: str
    reason: str
    prices: CandlePrices | None = None

    @classmethod
    def from_ref(cls, ref: BarRef) -> "InputBar":
        return cls(ref.start_us, ref.end_us, ref.available_at_us, ref.coverage, ref.reasons)

    @classmethod
    def observation(cls, row: BarRecord) -> "InputBar":
        b = row.value.bar
        prices = None
        if row.unavailable_reason is None:
            assert (
                b.open is not None
                and b.high is not None
                and b.low is not None
                and b.close is not None
            )
            prices = CandlePrices(b.open, b.high, b.low, b.close)
        return cls(b.start_us, b.end_us, row.available_at_us, b.coverage, b.reasons, prices)


@dataclass(frozen=True)
class Target:
    price: Decimal
    pivot_us: int
    available_at_us: int
    inputs: tuple[InputBar, ...]


@dataclass(frozen=True)
class Transition:
    candidate: str
    previous: str | None
    state: str
    reason: str
    event_time_us: int
    decision_us: int
    deadline_us: int | None
    inputs: tuple[InputBar, ...]
    zone: FvgZone | None = None
    target: Target | None = None


@dataclass(frozen=True)
class Censored:
    candidate: str
    phase: str
    deadline_us: int
    reason: str = "end_of_input"


def _wire(value: object) -> object:
    if isinstance(value, dict):
        return {key: _wire(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [_wire(item) for item in value]
    if isinstance(value, Decimal):
        return format(value, "f")
    if type(value) is int:
        return str(value)
    return value


@dataclass(frozen=True)
class HypothesisSummary:
    candidates: int
    reached_state: dict[str, int]
    terminal: dict[str, int]
    censored_phase: dict[str, int]


@dataclass(frozen=True)
class HypothesisResult:
    spec: HypothesisSpec
    source_id: str
    # Observation first, followed by the formation series only when distinct.
    series: tuple[BarSeriesRef, ...]
    as_of_us: int
    events: tuple[Transition, ...]
    censored: tuple[Censored, ...]

    def summary(self) -> HypothesisSummary:
        """Each edge in this acyclic graph can be taken once per candidate."""
        active = ("await_return", "await_rejection", "tracking")
        terminal = dict.fromkeys(
            (
                "reached",
                "invalidated",
                "ambiguous",
                "expired",
                "no_target",
                "market_closed",
                "unknown",
                "censored",
            ),
            0,
        )
        reached = dict.fromkeys((*active, "confirmed", *terminal), 0)
        phases = dict.fromkeys(active, 0)
        for event in self.events:
            reached[event.state] += 1
            if event.state in terminal:
                terminal[event.state] += 1
        for pending in self.censored:
            phases[pending.phase] += 1
        terminal["censored"] = reached["censored"] = len(self.censored)
        return HypothesisSummary(reached["await_return"], reached, terminal, phases)

    def canonical(self) -> bytes:
        payload = _wire(
            {**asdict(self), "summary": asdict(self.summary()), "spec_id": self.spec.spec_id}
        )
        return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
