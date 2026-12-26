"""What a setup declares, and the immutable evidence every setup leaves behind."""

from abc import ABC, abstractmethod
from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import asdict, dataclass, field, fields
from decimal import Decimal
import json
from typing import Any, ClassVar, Literal

from liqva.domain.features import (
    SWING_ALGORITHM,
    BarRecord,
    BarRef,
    BarSeriesRef,
    FeatureResult,
    SwingSpec,
)
from liqva.domain.fvg import FvgResult, FvgZone
from liqva.domain.level_hours import LevelHours
from liqva.domain.v2 import CALENDAR_TIMEFRAMES, MAX_TIME_US, TimeRange, digest

OriginFact = FvgResult | FeatureResult


SETUP_TIMEFRAMES = (60, 300, 900, 3_600, 14_400, 28_800)
ENTRY_TIMEFRAMES = (60, 300, 900, 3_600)
# Every pair a hypothesis may use: an entry candle is never longer than a setup candle.
PAIRS = tuple(
    (zone, entry) for zone in SETUP_TIMEFRAMES for entry in ENTRY_TIMEFRAMES if entry <= zone
)
# With days, weeks and months, which only setups with a long life may use.
ALL_PAIRS = PAIRS + tuple((z, e) for z in CALENDAR_TIMEFRAMES for e in ENTRY_TIMEFRAMES)
MAX_WAIT = 20_000  # The most entry candles any step may be told to wait.


class Wait(int):
    """A default number of entry candles: a time set by the setup timeframe, one rule for all.

    As a plain number it is the default of the 5-minute setup with 5-minute entries.
    """

    seconds: Callable[[int], int]

    def __new__(cls, seconds: Callable[[int], int]) -> "Wait":
        value = super().__new__(cls, seconds(300) // 300)
        value.seconds = seconds
        return value

    def candles(self, zone_tf_s: int, observation_tf_s: int) -> int:
        return self.seconds(zone_tf_s) // observation_tf_s


def setup_candles(up_to_15_minutes: int, from_an_hour: int) -> Wait:
    return Wait(lambda tf: tf * (from_an_hour if tf >= 3_600 else up_to_15_minutes))


@dataclass
class Candidate:
    """One origin on its way to a terminal state. A setup sets `stop` when it confirms."""

    key: str
    origin: Any
    phase: str
    next_start: int
    deadline: int
    basis_end: int
    decision: int
    stop: Decimal | None = None
    target: "Target | None" = None
    memo: Any = None  # What the setup itself remembers between candles.


@dataclass(frozen=True)
class SetupSpec(ABC):
    """Settings of the shared mechanism. A setup adds its own, its phases and its rules."""

    direction: Literal["long", "short"] = "long"
    zone_tf_s: int = 300
    observation_tf_s: int = 300
    target_bars: int = 96
    swing_left: int = 2
    swing_right: int = 2
    target_max_age_us: int = 86_400_000_000
    active_limit: int = 256
    strict_invalidation_close: bool = True
    strict_target_selection: bool = True
    target_hit_inclusive: bool = True
    version: str = ""
    swing_rule: Literal["strict-window-swing-v1"] = "strict-window-swing-v1"
    window_rule: str = "whole-bar-release-half-open-v1"
    priority_rule: Literal["invalidation-first-ambiguous-target-v1"] = (
        "invalidation-first-ambiguous-target-v1"
    )
    target_rule: Literal["nearest-latest-pivot-freeze-v1"] = "nearest-latest-pivot-freeze-v1"
    quality_rule: str = "unknown-on-gap-reset-swings-v1"
    order_rule: Literal["release-close-swing-bar-zone-v1"] = "release-close-swing-bar-zone-v1"

    pairs: ClassVar[tuple[tuple[int, int], ...]] = PAIRS
    # Steps before the entry, in order: state name -> the field with its number of bars. It is
    # empty for a step that lasts as long as the source of the candidate says.
    phases: ClassVar[Mapping[str, str]]
    origin_kind: ClassVar[str]
    formed_reason: ClassVar[str]
    stop_reason: ClassVar[str]
    # Steps counted from the candle that began them; that same candle may also finish them.
    same_candle: ClassVar[frozenset[str]] = frozenset()
    # The end of a step whose condition was met before the candidate could be known.
    premature: ClassVar[Mapping[str, tuple[str, str]]] = {}
    expired_reasons: ClassVar[Mapping[str, str]] = {}
    # Candidates confirmed by one decision share one entry; the others end as `merged`.
    one_entry: ClassVar[bool] = False

    def __post_init__(self) -> None:
        if (
            self.direction not in ("long", "short")
            or (self.zone_tf_s, self.observation_tf_s) not in self.pairs
            or self.swing_rule != SWING_ALGORITHM
        ):
            raise ValueError("invalid_hypothesis_series")
        for item in fields(self):
            value = getattr(self, item.name)
            if isinstance(value, Wait):
                value = value.candles(self.zone_tf_s, self.observation_tf_s)
                object.__setattr__(self, item.name, value)
        for item in fields(self):
            value, default = getattr(self, item.name), item.default
            if type(value) is not (int if isinstance(default, Wait) else type(default)):
                raise ValueError("invalid_hypothesis_parameter")
            if (item.name.endswith("_rule") or item.name == "version") and (
                value != self.policy(item.name, default)
            ):
                raise ValueError("unsupported_hypothesis_policy")
            if item.name.endswith("_bars") and not 1 <= value <= 1_000_000:
                raise ValueError("invalid_hypothesis_bounds")
        if self.active_limit < 1 or not 0 <= self.target_max_age_us <= MAX_TIME_US:
            raise ValueError("invalid_hypothesis_bounds")
        self.swing_spec()

    @property
    def formation_tf_s(self) -> int:
        """The timeframe of the candles that create the candidates."""
        return self.zone_tf_s

    def policy(self, name: str, default: object) -> object:
        """The only allowed name of a rule; a setup may have another one for some timeframes."""
        return default

    @abstractmethod
    def detect(self, records: Iterable[BarRecord], series: BarSeriesRef) -> Iterator[OriginFact]:
        """Facts that may create a candidate, on the origin timeframe."""

    @abstractmethod
    def origin(self, fact: OriginFact) -> Any | None:
        """The candidate's own data, or None when the fact creates nothing."""

    @abstractmethod
    def advance(self, candidate: Candidate, bar: "CandlePrices") -> tuple[str | None, str]:
        """The next state and its reason for one usable bar before the entry."""

    def lead(self, together: list[Candidate]) -> Candidate:
        """The candidate that takes the entry when `one_entry` is set."""
        raise NotImplementedError

    def broken(self, close: Decimal, level: Decimal) -> bool:
        return (close < level if self.direction == "long" else close > level) or (
            close == level and not self.strict_invalidation_close
        )

    def swing_spec(self) -> SwingSpec:
        return SwingSpec(
            self.observation_tf_s,
            self.swing_left,
            self.swing_right,
            "high" if self.direction == "long" else "low",
            algorithm=self.swing_rule,
        )

    @property
    def spec_id(self) -> str:
        return digest("hypothesis-spec", asdict(self))


@dataclass(frozen=True)
class Step:
    state: str
    name: str
    note: str


@dataclass(frozen=True)
class Parameter:
    """An integer setting; its usual value is the default of the same field in the spec.

    `{entry}` and `{setup}` in the note stand for the timeframes, which only its reader knows.
    """

    name: str
    label: str
    maximum: int
    note: str
    minimum: int = 1
    unit: Literal["entry", "setup"] = "entry"  # The timeframe whose candles it counts.
    # A smaller maximum of some setup timeframes.
    maxima: Mapping[int, int] = field(default_factory=dict)

    def limit(self, zone_tf_s: int) -> int:
        return self.maxima.get(zone_tf_s, self.maximum)


@dataclass(frozen=True)
class Formation:
    """The name and the description of a setup up to its entry, with the stop it gives."""

    name: str
    description: str
    # What the form says in sight: what the price does before an entry, and where the stop is.
    entry_long: str
    entry_short: str
    stop: str  # After «Стоп — ».


@dataclass(frozen=True)
class Uses:
    """Which settings of the shared mechanism can change what declares this, and which cannot.

    A setup speaks of its entries, a plan of its levels, so a run depends on what either of them
    uses. Without a plan the target is a Swing the setup chooses, and the Swing always counts.
    There is no usual answer: `test_declared_uses` proves every one of them on real runs.
    """

    setup_timeframe: bool  # With the same numbers in every parameter.
    swing: bool  # How many candles before and after make a Swing.


@dataclass(frozen=True)
class Setup:
    """Everything the launch, the storage and the API need to know about one setup."""

    spec: type[SetupSpec]
    name: str
    description: str
    steps: tuple[Step, ...]
    parameters: tuple[Parameter, ...]
    uses: Uses  # By its entries.
    current: bool = True  # False once a later version has replaced its rules.
    # The plans of a trade it may be run with, the usual one first; none for the first versions.
    plans: tuple[str, ...] = ()
    # What enters, when a plan and not the setup decides on the target.
    formation: Formation | None = None

    @property
    def id(self) -> str:
        return self.spec.version

    @property
    def all_steps(self) -> tuple[Step, ...]:
        return self.steps + TARGET_STEPS

    @property
    def all_parameters(self) -> tuple[Parameter, ...]:
        return self.parameters + TARGET_PARAMETERS

    @property
    def level_hours(self) -> LevelHours | None:
        """The usual hours of a setup that takes its level from hours."""
        found = getattr(self.spec, "level_hours", None)
        return found if isinstance(found, LevelHours) else None

    def usual(self, name: str, zone_tf_s: int, observation_tf_s: int) -> int:
        value = getattr(self.spec(zone_tf_s=zone_tf_s, observation_tf_s=observation_tf_s), name)
        assert type(value) is int
        return value


TARGET_STEPS = (
    Step("tracking", "Ціль визначено", "Вибрано найближчий свіжий Swing, якого ціна ще не пробила"),
    Step("reached", "Ціль досягнуто", "Ціна дійшла до вибраного Swing"),
)
TARGET_PARAMETERS = (
    Parameter(
        "target_bars", "Чекати цілі", MAX_WAIT, "Скільки свічок {entry} після входу чекати цілі"
    ),
    Parameter(
        "swing_left", "Swing: свічок до", 32, "Скільки свічок перед вершиною чи дном порівнюємо"
    ),
    Parameter(
        "swing_right", "Swing: свічок після", 32, "Скільки свічок після вершини чи дна порівнюємо"
    ),
)


@dataclass(frozen=True, slots=True)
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
class Level:
    price: Decimal
    pivot_us: int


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
    level: Level | None = None
    stop: Decimal | None = None
    merged_into: str | None = None
    gap_minutes: int | None = None  # Of long gaps before the entry, in the event of the entry.
    window: TimeRange | None = None  # The hours that a level is from, in its first event.

    def payload(self) -> dict[str, Any]:
        """Fields of later setups are absent, not null: a saved FVG event keeps its bytes."""
        value = asdict(self)
        for key in ("level", "stop", "merged_into", "gap_minutes", "window"):
            if value[key] is None:
                del value[key]
        return value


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
    spec: SetupSpec
    source_id: str
    # Observation first, followed by the formation series only when distinct.
    series: tuple[BarSeriesRef, ...]
    as_of_us: int
    events: tuple[Transition, ...]
    censored: tuple[Censored, ...]

    def summary(self) -> HypothesisSummary:
        """Each edge in this acyclic graph can be taken once per candidate."""
        active = (*self.spec.phases, "tracking")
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
                *(("merged",) if self.spec.one_entry else ()),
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
        return HypothesisSummary(reached[active[0]], reached, terminal, phases)

    def canonical(self) -> bytes:
        payload = _wire(
            {
                **asdict(self),
                "events": [event.payload() for event in self.events],
                "summary": asdict(self.summary()),
                "spec_id": self.spec.spec_id,
            }
        )
        return json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
