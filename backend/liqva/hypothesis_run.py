"""Pinned FX input, coverage admission and deterministic hypothesis computation."""

from collections import deque
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, dataclass, replace
from datetime import date, timedelta
from decimal import Decimal
import hashlib
from pathlib import Path
from typing import Annotated, Any, Literal, Protocol, Self
from uuid import UUID

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializeAsAny,
    SerializerFunctionWrapHandler,
    ValidationError,
    ValidationInfo,
    create_model,
    field_validator,
    model_serializer,
    model_validator,
)
from pydantic_core import InitErrorDetails, PydanticCustomError

from liqva import (
    fx_m1,
    fx_study,
    fx_ticks,
    hypothesis_context,
    hypothesis_life,
    hypothesis_trades,
)
from liqva.domain.completed_bars import CompletedBar, OrderedQuality
from liqva.domain.dataset_ref import DatasetRef
from liqva.domain.features import BarRecord, BarSeriesRef, FX_STUDY_QUALITY, FX_STUDY_RELEASE
from liqva.domain import long_life
from liqva.domain.conditions import CONDITIONS
from liqva.domain.conditions.base import CONTEXT_TIMEFRAMES
from liqva.domain.city_hours import CityHours
from liqva.domain.entry_hours import EntryHours
from liqva.domain.hypothesis import evaluate
from liqva.domain.hypothesis_comparison import (
    LongLifeMarket,
    Sample,
    describe,
    paired,
    period_identity,
    sample,
)
from liqva.domain.hypothesis_types import (
    HypothesisResult,
    HypothesisSummary,
    SetupSpec,
    Transition,
    _wire,
)
from liqva.domain.level_hours import LevelHours
from liqva.domain.plans import PLANS
from liqva.domain.setups import DEFAULT, SETUPS
from liqva.domain.setups.base import ALL_PAIRS, Setup
from liqva.domain.setups.long_life import Candle, LongLife
from liqva.domain.trade_statistics import InR, TradeSample
from liqva.domain.v2 import CALENDAR_TIMEFRAMES, TimeRange, digest
from liqva.fx_hours import TradingHours
from liqva.hypothesis_context import Context, Journal
from liqva.hypothesis_life import Owned, Place, Quotes, ReadBars, Tally
from liqva.hypothesis_history import OPTIONAL, TRADES_FILE, TRADES_LIMIT
from liqva.hypothesis_trades import Chosen, Trades
from liqva.storage import canonical
from liqva.study_job_contract import FXSeriesFamily
from liqva.study_worker import encoded

DAY = 86_400_000_000
MAX_YEARS = 30
CHUNK = 28 * DAY
HOUR_S = 3_600
OLD_PAIRS = ((300, 300), (3_600, 300))  # The only pairs of the runs saved before E3-TF-01.
EVENTS_LIMIT = 256 * 1024**2  # Of one period, before any compression.
# Refusals of a finished check of the data: the calculation itself grew too large.
LIMITS = {
    "hypothesis_active_limit": (
        "Одночасно активних випадків більше, ніж дозволяє розрахунок. "
        "Зменште очікування або виберіть більший таймфрейм сетапу"
    ),
    "hypothesis_artifact_limit": (
        "Подій більше, ніж можна зберегти за один період. "
        "Виберіть коротший період або більший таймфрейм сетапу"
    ),
    "hypothesis_years_mismatch": (
        "Випадки, що перейшли між сусідніми роками, не збіглися, тому підсумок не збережено. "
        "Це помилка розрахунку, а не ваших даних"
    ),
    "hypothesis_windows_mismatch": (
        "Кількість годин рівня не зійшлася з кількістю рівнів, тому запуск не збережено. "
        "Це помилка розрахунку, а не ваших даних"
    ),
    "hypothesis_context_mismatch": (
        "Групи входів за старшим таймфреймом не склалися в загальні числа, тому запуск не "
        "збережено. Це помилка розрахунку, а не ваших даних"
    ),
}
MAX_LAYERS = 2
INTERPRETATION = (
    "Описовий результат: не враховує спред, комісії та виконання угод. Прибуток не обчислюється."
)
TRADES_INTERPRETATION = (
    "Описовий результат: кожна угода рахується окремо, у R. Комісію, прослизання й своп не враховано, "
    "а спред — найменший за хвилину з файлу. Це не рахунок і не прогноз."
)
Stamp = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,17})$")]


def year_range(year: int) -> TimeRange:
    """A calendar year in UTC, up to the hour when the market closes for the New Year."""
    start, end = ((date(y, 1, 1) - date(1970, 1, 1)).days * DAY for y in (year, year + 1))
    return TimeRange(start, end - 2 * fx_m1.HOUR_US)


def _parameters(
    setup: Setup, defaults: tuple[int | None, ...], limits: tuple[int, ...]
) -> type[BaseModel]:
    fields: dict[str, Any] = {}
    for item, usual, limit in zip(setup.all_parameters, defaults, limits, strict=True):
        kind = Annotated[int, Field(ge=item.minimum, le=limit)]
        fields[item.name] = (kind | None if usual is None else kind, usual)
    return create_model("Rules", __config__=ConfigDict(extra="forbid", strict=True), **fields)


def _defaults(setup: Setup, zone: int, entry: int) -> tuple[int | None, ...]:
    """What a request holds for a parameter it does not name.

    None stands for the usual value of its timeframes. Only a parameter that already differed
    between the first two pairs is written so: the others were saved as plain numbers, and
    a request for those pairs must keep its bytes.
    """
    return tuple(
        setup.usual(item.name, zone, entry)
        if len({setup.usual(item.name, *pair) for pair in OLD_PAIRS}) == 1
        else None
        for item in setup.all_parameters
    )


def _all_parameters() -> dict[tuple[str, int, int], type[BaseModel]]:
    """One model for every setup and pair; pairs with the same defaults and limits share it."""
    found, models = {}, {}
    for key, setup in SETUPS.items():
        for pair in setup.spec.pairs:
            defaults = _defaults(setup, *pair)
            limits = tuple(item.limit(pair[0]) for item in setup.all_parameters)
            if (key, defaults, limits) not in models:
                models[key, defaults, limits] = _parameters(setup, defaults, limits)
            found[key, *pair] = models[key, defaults, limits]
    return found


PARAMETERS = _all_parameters()
Rules = PARAMETERS[DEFAULT, 300, 300]


def told_hours(hours: CityHours) -> dict[str, str]:
    """Hours as a request holds them."""
    start, end = (f"{at // 60:02}:{at % 60:02}" for at in (hours.start, hours.end))
    return {"city": hours.city, "start": start, "end": end}


def catalogue() -> list[dict[str, Any]]:
    return [
        {
            "id": key,
            "name": setup.name,
            "description": setup.description,
            # New runs use the current version; an earlier one still opens and repeats its runs.
            "current": setup.current,
            "steps": [asdict(step) for step in setup.all_steps],
            "parameters": [
                {
                    "name": item.name,
                    "label": item.label,
                    "type": "integer",
                    "minimum": item.minimum,
                    "maximum": item.maximum,
                    # A smaller one of some setup timeframes.
                    "maximum_by_setup": {str(zone): most for zone, most in item.maxima.items()},
                    # The usual value of every allowed pair: setup timeframe, then entry timeframe.
                    "default": {
                        str(zone): {
                            str(entry): setup.usual(item.name, zone, entry)
                            for known, entry in setup.spec.pairs
                            if known == zone
                        }
                        for zone in dict.fromkeys(zone for zone, _ in setup.spec.pairs)
                    },
                    "note": item.note,
                    "unit": item.unit,
                }
                for item in setup.all_parameters
            ],
            # What its entries depend on; the plan adds what its levels do.
            "uses": asdict(setup.uses),
            # What a trade may be, the usual one first; the first versions have none.
            "plans": list(setup.plans),
            "formation": None if setup.formation is None else asdict(setup.formation),
            # The usual hours of a setup whose level is their high or low; a request names its own.
            "level_hours": None if setup.level_hours is None else told_hours(setup.level_hours),
        }
        for key, setup in SETUPS.items()
    ]


def conditions() -> list[dict[str, Any]]:
    """What a layer of context may ask of a larger timeframe."""
    return [
        {
            "id": key,
            "name": item.name,
            "short": item.short,
            "description": item.description,
            "bars": {
                "label": item.bars.label,
                "note": item.bars.note,
                "minimum": item.bars.minimum,
                "maximum": {str(tf): item.bars.limit(tf) for tf in CONTEXT_TIMEFRAMES},
                "default": {str(tf): item.usual[tf] for tf in CONTEXT_TIMEFRAMES},
            },
        }
        for key, item in CONDITIONS.items()
    ]


def _usual_bars(known: dict[str, Any]) -> int:
    return CONDITIONS[known["condition"]].usual[known["timeframe_s"]]


class ContextLayer(BaseModel):
    """One question about every entry, asked of a timeframe larger than the setup's."""

    model_config = ConfigDict(extra="forbid", strict=True)
    timeframe_s: Literal[300, 900, 3600, 14400, 28800, 86400, 604800, 2592000]
    condition: str
    # The usual number of the condition is written into the request when none is named.
    bars: int = Field(default_factory=_usual_bars)

    @field_validator("condition")
    @classmethod
    def known_condition(cls, value: str) -> str:
        if value not in CONDITIONS:
            raise ValueError("unknown_hypothesis_condition")
        return value

    @field_validator("bars")
    @classmethod
    def allowed_bars(cls, value: int, info: ValidationInfo) -> int:
        tf, condition = info.data.get("timeframe_s"), info.data.get("condition")
        if tf is None or condition is None:
            return value  # A wrong field is reported by its own name.
        allowed = CONDITIONS[condition].bars
        if not allowed.minimum <= value <= allowed.limit(tf):
            raise ValueError("invalid_hypothesis_bounds")
        return value


class Unknown(BaseModel):
    """The numbers of a plan that does not exist."""


class PlanChoice(BaseModel):
    """A plan of the trade and its numbers, kept apart from the setup that enters."""

    model_config = ConfigDict(extra="forbid", strict=True)
    id: str
    # Every number is written into the request, also one that is not named.
    parameters: SerializeAsAny[BaseModel] = Field(default={}, validate_default=True)

    @field_validator("id")
    @classmethod
    def known_plan(cls, value: str) -> str:
        if value not in PLANS:
            raise ValueError("unknown_hypothesis_plan")
        return value

    @field_validator("parameters", mode="plain")
    @classmethod
    def plan_parameters(cls, value: object, info: ValidationInfo) -> BaseModel:
        known = info.data.get("id")
        if known is None:
            return Unknown()  # A wrong plan is reported by its own name.
        return hypothesis_trades.parameters(PLANS[known]).model_validate(
            value.model_dump() if isinstance(value, BaseModel) else value
        )

    @property
    def chosen(self) -> Chosen:
        return Chosen(PLANS[self.id], self.parameters.model_dump())


LocalTime = Annotated[str, Field(pattern=r"^([01][0-9]|2[0-3]):[0-5][0-9]$")]


def _minute(at: str) -> int:
    """Of the local day."""
    return int(at[:2]) * 60 + int(at[3:])


class HoursChoice(BaseModel):
    """The hours of a city when a trade may be entered: from `start`, before `end`."""

    model_config = ConfigDict(extra="forbid", strict=True)
    city: Literal["london", "new_york"]
    start: LocalTime
    end: LocalTime

    @property
    def window(self) -> EntryHours:
        return EntryHours(self.city, _minute(self.start), _minute(self.end))


class LevelHoursChoice(BaseModel):
    """The hours whose high or low is the level of a setup: from `start`, before `end`."""

    model_config = ConfigDict(extra="forbid", strict=True)
    city: Literal["london", "new_york", "tokyo"]
    start: LocalTime
    end: LocalTime

    @property
    def window(self) -> LevelHours:
        return LevelHours(self.city, _minute(self.start), _minute(self.end))


def _fault(where: tuple[int | str, ...], value: object, reason: str) -> ValidationError:
    detail = InitErrorDetails(
        type=PydanticCustomError("value_error", "{reason}", {"reason": reason}),
        loc=where,
        input=value,
    )
    return ValidationError.from_exception_data("HypothesisRequest", [detail])


class HypothesisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    series_family: FXSeriesFamily
    series_id: Annotated[str, Field(pattern=r"^s2_[0-9a-f]{64}$")]
    revision_id: Annotated[str, Field(min_length=36, max_length=36)]
    manifest_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    start_us: Stamp
    end_us: Stamp
    direction: Literal["long", "short"]
    # From a day, only for setups with a long life. The number of a month is only its name.
    zone_tf_s: Literal[60, 300, 900, 3600, 14400, 28800, 86400, 604800, 2592000]
    observation_tf_s: Annotated[Literal[60, 300, 900, 3600], Field(validate_default=True)] = 300
    # Absent for the first setup, so its saved requests keep their bytes and identity.
    setup: str | None = None
    parameters: SerializeAsAny[BaseModel] = Field(default={}, validate_default=True)
    # The saved run whose rules this one checks on the reserved year; absent for all others.
    final_of: (
        Annotated[str, Field(pattern=r"^[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}$")] | None
    ) = None
    # Each year is a period of its own; absent for one period of up to a year.
    years: (
        Annotated[
            list[Annotated[int, Field(ge=1970, le=2099)]],
            Field(min_length=1, max_length=MAX_YEARS),
        ]
        | None
    ) = None
    # What larger timeframes are asked about every entry, from the largest; absent without them.
    context: Annotated[list[ContextLayer], Field(min_length=1, max_length=MAX_LAYERS)] | None = None

    # Where a trade is stopped and takes its profit; absent for a run that only counts targets.
    plan: PlanChoice | None = None
    # When a trade may be entered; absent for the whole day.
    hours: HoursChoice | None = None
    # Whether an entry needs every layer of context; absent when the layers only divide entries.
    context_required: bool | None = None
    # Which hours give the level; only for a setup that takes its level from hours.
    level_hours: LevelHoursChoice | None = None

    @field_validator("observation_tf_s")
    @classmethod
    def known_pair(cls, value: int, info: ValidationInfo) -> int:
        zone = info.data.get("zone_tf_s")
        if zone is not None and (zone, value) not in ALL_PAIRS:
            raise ValueError("invalid_hypothesis_series")
        return value

    @field_validator("setup")
    @classmethod
    def known_setup(cls, value: str | None) -> str | None:
        if value is not None and value not in SETUPS:
            raise ValueError("unknown_hypothesis_setup")
        return None if value == DEFAULT else value

    @field_validator("context_required")
    @classmethod
    def only_when_required(cls, value: bool | None) -> bool | None:
        return value or None

    @field_validator("parameters", mode="plain")
    @classmethod
    def setup_parameters(cls, value: object, info: ValidationInfo) -> BaseModel:
        # A wrong timeframe is reported by its own field.
        known = info.data
        setup = known.get("setup") or DEFAULT
        pair = known.get("zone_tf_s", 0), known.get("observation_tf_s", 0)
        zone, entry = pair if pair in SETUPS[setup].spec.pairs else (300, 300)
        return PARAMETERS[setup, zone, entry].model_validate(value)

    @model_serializer(mode="wrap")
    def without_later_fields(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        value: dict[str, Any] = handler(self)
        for key in OPTIONAL:
            if value[key] is None:
                del value[key]
        return value

    def spec(self) -> SetupSpec:
        hours: dict[str, Any] = {}
        if self.level_hours is not None:
            hours["level_hours"] = self.level_hours.window
        return SETUPS[self.setup or DEFAULT].spec(
            direction=self.direction,
            zone_tf_s=self.zone_tf_s,
            observation_tf_s=self.observation_tf_s,
            **self.parameters.model_dump(exclude_none=True),
            **hours,
        )

    @property
    def long_life(self) -> bool:
        return issubclass(SETUPS[self.setup or DEFAULT].spec, LongLife)

    @property
    def warmup_us(self) -> int:
        """Candles read before the period, so that its first setups and targets are known."""
        return (7 if self.zone_tf_s > HOUR_S else 2) * DAY

    @property
    def grids(self) -> list[int]:
        """The timeframes whose candles the setup itself is made of."""
        return sorted({self.observation_tf_s, self.spec().formation_tf_s})

    @property
    def chosen(self) -> Chosen | None:
        """The plan with everything else that an entry needs to become a trade."""
        if self.plan is None:
            return None
        hours = None if self.hours is None else self.hours.window
        return replace(self.plan.chosen, hours=hours, required=self.context_required is True)

    def of_year(self, year: int) -> "HypothesisRequest":
        """The ordinary request for the same rules on one of the years."""
        period = year_range(year)
        bounds = {"start_us": str(period.start_us), "end_us": str(period.end_us)}
        return self.model_copy(update={**bounds, "years": None})

    @model_validator(mode="after")
    def setup_has_pair(self) -> Self:
        """The setup is known after its timeframes, so the field at fault is named here."""
        pair = self.zone_tf_s, self.observation_tf_s
        if pair not in SETUPS[self.setup or DEFAULT].spec.pairs:
            raise _fault(("zone_tf_s",), self.zone_tf_s, "invalid_hypothesis_series")
        return self

    @model_validator(mode="after")
    def level_hours_of_setup(self) -> Self:
        """Named when the setup takes its level from hours, and only then."""
        hours, asked = self.level_hours, SETUPS[self.setup or DEFAULT].level_hours is not None
        if hours is None:
            if asked:
                raise _fault(("level_hours",), None, "level_hours_required")
            return self
        if not asked:
            raise _fault(("level_hours",), hours.model_dump(), "level_hours_not_used")
        if hours.start == hours.end:
            raise _fault(("level_hours", "end"), hours.end, "hours_are_equal")
        if hours.window.minutes * 60 < self.observation_tf_s:
            raise _fault(("level_hours", "end"), hours.end, "hours_shorter_than_entry")
        for name, at in (("start", hours.start), ("end", hours.end)):
            if _minute(at) * 60 % self.observation_tf_s:
                raise _fault(("level_hours", name), at, "hours_split_a_candle")
        return self

    @model_validator(mode="after")
    def setup_offers_plan(self) -> Self:
        if self.plan is not None and self.plan.id not in SETUPS[self.setup or DEFAULT].plans:
            raise _fault(("plan", "id"), self.plan.id, "plan_not_offered")
        return self

    @model_validator(mode="after")
    def context_is_larger(self) -> Self:
        """Every layer is larger than the one after it, and the last than the setup's."""
        if self.context is None:
            return self
        if not self.long_life:
            raise _fault(("context",), self.setup, "context_needs_long_life")
        below = [*(layer.timeframe_s for layer in self.context[1:]), self.zone_tf_s]
        for place, (layer, tf) in enumerate(zip(self.context, below, strict=True)):
            if layer.timeframe_s <= tf:
                where = ("context", place, "timeframe_s")
                raise _fault(where, layer.timeframe_s, "invalid_hypothesis_context")
        return self

    @model_validator(mode="after")
    def conditions_of_entry(self) -> Self:
        """They decide which entries are traded, so there must be a plan to trade them."""
        if self.hours is not None:
            if self.plan is None:
                raise _fault(("hours",), self.hours.model_dump(), "hours_need_plan")
            if self.hours.start == self.hours.end:
                raise _fault(("hours", "end"), self.hours.end, "hours_are_equal")
            if self.hours.window.minutes * 60 < self.observation_tf_s:
                raise _fault(("hours", "end"), self.hours.end, "hours_shorter_than_entry")
        if self.context_required:
            if self.context is None:
                raise _fault(("context_required",), True, "required_context_missing")
            if self.plan is None:
                raise _fault(("context_required",), True, "required_context_needs_plan")
        return self

    @model_validator(mode="after")
    def validate_bounds(self) -> Self:
        start, end = int(self.start_us), int(self.end_us)
        TimeRange(start, end)
        if self.years is not None:
            if any(b <= a for a, b in zip(self.years, self.years[1:])):
                raise ValueError("study_years")
            # The final check has one fixed period and its own request.
            if (
                self.final_of is not None
                or str(UUID(self.revision_id)) != self.revision_id
                or start != year_range(self.years[0]).start_us
                or end != year_range(self.years[-1]).end_us
            ):
                raise ValueError("study_bounds")
            self.spec()
            return self
        step = (HOUR_S if self.zone_tf_s >= HOUR_S else self.observation_tf_s) * 1_000_000
        day = date(1970, 1, 1) + timedelta(days=start // DAY)
        try:
            anniversary = day.replace(year=day.year + 1)
        except ValueError:  # February 29 in the starting year
            anniversary = day.replace(year=day.year + 1, day=28)
        if (
            str(UUID(self.revision_id)) != self.revision_id
            or end - start > (anniversary - day).days * DAY
            or start % step
            or end % step
        ):
            raise ValueError("study_bounds")
        self.spec()
        return self


class SeriesPin(Protocol):
    """One revision of one series, as a request names it."""

    @property
    def series_family(self) -> str: ...
    @property
    def series_id(self) -> str: ...
    @property
    def revision_id(self) -> str: ...
    @property
    def manifest_sha256(self) -> str: ...


@dataclass(frozen=True)
class ActiveSeries:
    """The newest revision of a series, as the list of data names it."""

    series_family: str
    series_id: str
    revision_id: str
    manifest_sha256: str


def loaded_data(root: Path, req: SeriesPin) -> tuple[fx_m1.Profile, int, list[TimeRange]]:
    """The place of a revision among the others and what it holds, without opening prices."""
    if req.series_family == fx_m1.FAMILY:
        with fx_m1.reader(root) as reader:
            rev = reader.revision(req.series_id, req.revision_id)
            if rev.manifest_sha256 != req.manifest_sha256:
                raise ValueError("fx_m1_manifest_mismatch")
            return rev.profile, rev.source_order, reader.loaded(rev)
    if req.revision_id != fx_ticks.study_revision_id(req.manifest_sha256):
        raise ValueError("fx_ticks_revision_mismatch")
    profile, order, loaded = fx_ticks.study_revision(root, req.manifest_sha256)
    if req.series_id != fx_ticks.study_series_id(profile):
        raise ValueError("fx_ticks_profile_mismatch")
    return profile, order, loaded


@contextmanager
def pinned(root: Path, req: HypothesisRequest) -> Iterator[tuple[DatasetRef, Quotes]]:
    if req.series_family == fx_m1.FAMILY:
        with fx_m1.reader(root) as reader:
            rev = reader.revision(req.series_id, req.revision_id)
            if rev.manifest_sha256 != req.manifest_sha256:
                raise ValueError("fx_m1_manifest_mismatch")
            reader.check_manifest(rev)
            profile = rev.profile
            yield (
                DatasetRef(
                    profile.instrument.id,
                    req.series_id,
                    req.revision_id,
                    req.manifest_sha256,
                    canonical(profile.payload()),
                    "{}",
                ),
                Quotes(
                    (lambda bounds, tf: reader.quoted(rev, bounds, tf))
                    if req.long_life
                    else (lambda bounds, tf: reader.completed(rev, bounds, tf, study=True)),
                    lambda bounds: reader.minutes(rev, bounds),
                    lambda bounds: reader.followed(rev, bounds),
                ),
            )
    else:
        if req.revision_id != fx_ticks.study_revision_id(req.manifest_sha256):
            raise ValueError("fx_ticks_revision_mismatch")
        with fx_ticks.reader(root, fx_ticks.REVISION_PREFIX + req.manifest_sha256) as ticks:
            profile = ticks.profile
            if req.series_id != fx_ticks.study_series_id(profile):
                raise ValueError("fx_ticks_profile_mismatch")
            yield (
                DatasetRef(
                    profile.instrument.id,
                    req.series_id,
                    req.revision_id,
                    req.manifest_sha256,
                    canonical(fx_ticks.study_profile(profile)),
                    "{}",
                ),
                Quotes(
                    ticks.quoted
                    if req.long_life
                    else (lambda bounds, tf: ticks.completed(bounds, tf, study=True)),
                    ticks.minutes,
                    ticks.followed,
                ),
            )


def prepare(
    read: ReadBars,
    ref: DatasetRef,
    req: HypothesisRequest,
    tf: int,
    chunk_us: int,
    progress: Callable[[int], None] | None = None,
) -> tuple[BarSeriesRef, list[CompletedBar], dict[str, Any]]:
    """Every whole candle of one timeframe from the warm-up to the end of the period.

    Four and eight hours follow New York and periods follow UTC, so candles that cross an
    edge are left out. Parts are cut on the grid and hold no more candles than one reading may.
    """
    start, end = int(req.start_us), int(req.end_us)
    first = fx_m1.close_at_or_after(max(0, start - req.warmup_us), tf)
    last = fx_m1.close_at_or_before(end, tf)
    if first >= last:
        raise fx_study.CoverageError(0, 0)
    bounds = TimeRange(first, end)
    chunk_us = min(chunk_us, fx_m1.MAX_OUTPUT_BARS * tf * 1_000_000 // DAY * DAY)
    release = session = usable = 0
    bars: list[CompletedBar] = []
    left = first
    while left < last:
        right = min(last, fx_m1.close_at_or_after(left + chunk_us, tf))
        for item in read(TimeRange(left, right), tf):
            release = max(release, item.bar.end_us, item.available_at_us)
            bar = fx_study._completed(item, bounds, release)
            bars.append(bar)
            if item.bar.start_us >= start and item.session_minutes:
                session += 1
                usable += bar.bar.coverage == "complete"
        left = right
        if progress is not None:
            progress(right if right < last else end)
    if not session or usable * 100 < fx_study.MIN_COVERAGE * session:
        raise fx_study.CoverageError(usable, session)
    fields = {"timeframe_s": tf, "profile": FX_STUDY_QUALITY, "release_policy": FX_STUDY_RELEASE}
    proof = {
        **fields,
        "session_bars": session,
        "usable_bars": usable,
        "warmup_start_us": str(bounds.start_us),
        "calendar": fx_m1.MARKET_CALENDAR,
        "gap_rule": fx_m1.GAP_RULE,
    }
    quality = fx_study._quality(tuple(bars), OrderedQuality)
    series = BarSeriesRef(ref, tf, 0, digest("bar-config2", fields), quality)
    return series, bars, proof


def place_of(root: Path, req: HypothesisRequest) -> Place | None:
    """Only setups with a long life look before their period further than a fixed warm-up."""
    if not req.long_life:
        return None
    profile, _, loaded = loaded_data(root, req)
    return Place(tuple(loaded), TradingHours(profile, int(req.start_us)))


def checked(
    read: ReadBars,
    ref: DatasetRef,
    req: HypothesisRequest,
    chunk_us: int,
    progress: Callable[[int, int], None] = lambda tf, at: None,
) -> list[dict[str, Any]]:
    """The evidence that a period has enough whole candles, before anything is calculated."""
    period, proofs = TimeRange(int(req.start_us), int(req.end_us)), []
    for tf in req.grids:

        def step(at: int, tf: int = tf) -> None:
            progress(tf, at)

        if req.long_life:
            # A candle of the calendar counts where it closes, so the first may open earlier.
            start = period.start_us
            if tf not in CALENDAR_TIMEFRAMES:
                start = fx_m1.close_at_or_after(start, tf)
            found = hypothesis_life.Reading(read, ref, tf, start, period, chunk_us, step)
            deque(found, maxlen=0)
            proofs.append(found.proof())
        else:
            proofs.append(prepare(read, ref, req, tf, chunk_us, step)[2])
    return proofs


def bars_to_target(result: HypothesisResult) -> list[int]:
    starts: dict[str, int] = {}
    elapsed = []
    step = result.spec.observation_tf_s * 1_000_000
    for event in result.events:
        if event.state == "tracking":
            starts[event.candidate] = -(-event.decision_us // step) * step
        if event.state == "reached":
            elapsed.append((event.event_time_us + step - starts[event.candidate]) // step)
    return elapsed


def add_counts(total: HypothesisSummary, more: HypothesisSummary) -> HypothesisSummary:
    def add(mine: dict[str, int], theirs: dict[str, int]) -> dict[str, int]:
        return {state: count + theirs[state] for state, count in mine.items()}

    return HypothesisSummary(
        total.candidates + more.candidates,
        add(total.reached_state, more.reached_state),
        add(total.terminal, more.terminal),
        add(total.censored_phase, more.censored_phase),
    )


def report(result: HypothesisResult) -> dict[str, Any]:
    return described(result.summary(), bars_to_target(result))


def described(counts: HypothesisSummary, elapsed: list[int]) -> dict[str, Any]:
    elapsed = sorted(elapsed)

    def quartile(k: int) -> str | None:
        if not elapsed:
            return None
        index, rem = divmod(k * (len(elapsed) - 1), 4)
        left = elapsed[index]
        right = elapsed[min(index + 1, len(elapsed) - 1)]
        return format(Decimal(4 * left + rem * (right - left)) / 4, "f")

    def fractions(values: dict[str, int]) -> dict[str, dict[str, int]]:
        return {
            state: {"numerator": count, "denominator": counts.candidates}
            for state, count in values.items()
        }

    return {
        **asdict(counts),
        "reached_share": fractions(counts.reached_state),
        "terminal_share": fractions(counts.terminal),
        "bars_to_target": {
            "observations": len(elapsed),
            "p25": quartile(1),
            "median": quartile(2),
            "p75": quartile(3),
        },
        "interpretation": "Описовий результат без контрольної групи, спреду й моделі виконання. Прибуток не обчислюється.",
    }


@dataclass(frozen=True)
class TradesOutcome:
    """The trades of a period: their sample, how it is told and a line of evidence for each."""

    sample: TradeSample
    measure: InR
    lines: list[bytes]

    def fields(self, identity: str) -> dict[str, Any]:
        return hypothesis_trades.described(self.sample, self.measure, identity)


@dataclass(frozen=True)
class Outcome:
    """One period calculated: its events, its counts and its entries against random ones."""

    result: HypothesisResult
    grids: list[dict[str, Any]]
    counts: HypothesisSummary
    elapsed: list[int]
    sample: Sample
    comparison: dict[str, Any] | None  # None with a plan: its stop is another one.
    owned: Owned | None = None  # Of a setup with a long life, with the history it had.
    history: dict[str, str | None] | None = None
    context: Context | None = None  # Only of a request with layers.
    identity: str = ""  # What the intervals of this period depend on.
    trades: TradesOutcome | None = None  # Only of a request with a plan.

    def total(self, handed_over: bool) -> tuple[HypothesisSummary, Tally]:
        """What a sum of periods takes from this one.

        Cases still waiting at its end are left to the next period, when that one is summed too.
        """
        if self.owned is None:
            return self.counts, Tally()
        kept = self.owned.without(self.owned.waiting) if handed_over else self.owned
        return kept.result.summary(), kept.tally()

    def fields(self, events_sha256: str) -> dict[str, Any]:
        """What is saved about a period, whether it is a whole run or one of its years."""
        return {
            # `report` keeps its first wording: the golden digests bind those bytes.
            "summary": {
                **described(self.counts, self.elapsed),
                "interpretation": INTERPRETATION if self.trades is None else TRADES_INTERPRETATION,
                **({} if self.owned is None else self.owned.tally().fields()),
            },
            **({} if self.history is None else {"history": self.history}),
            **({} if self.comparison is None else {"comparison": self.comparison}),
            **({} if self.trades is None else {"trades": self.trades.fields(self.identity)}),
            **({} if self.context is None else {"context": self.context.fields(self.identity)}),
            "censored": _wire([asdict(c) for c in self.result.censored]),
            "events_sha256": events_sha256,
            "event_count": len(self.result.events),
        }


STAGES = {"reading": 1, "evaluating": 2, "writing": 3}
Progress = Callable[[str, int, int], None]


def calculate(
    read: Quotes,
    ref: DatasetRef,
    req: HypothesisRequest,
    chunk_us: int,
    progress: Progress,
    place: Place | None = None,
) -> Outcome:
    if place is not None:
        return calculate_long_life(read, ref, req, chunk_us, progress, place)
    start, end = int(req.start_us), int(req.end_us)
    grids = {}
    for tf in req.grids:
        grids[tf] = prepare(read, ref, req, tf, chunk_us, lambda at: progress("reading", tf, at))
    obs, bars, _ = grids[req.observation_tf_s]
    zone, zbars, _ = grids[req.zone_tf_s]
    progress("evaluating", req.observation_tf_s, end)
    rows = [BarRecord(obs, b) for b in bars]
    result = evaluate(
        req.spec(),
        obs,
        rows,
        zone_series=zone if zone != obs else None,
        zone_bars=(BarRecord(zone, b) for b in zbars) if zone != obs else None,
        as_of_us=end - 1,
    )
    keys = {e.candidate for e in result.events if e.previous is None and e.decision_us >= start}
    result = replace(
        result,
        events=tuple(e for e in result.events if e.candidate in keys),
        censored=tuple(c for c in result.censored if c.candidate in keys),
    )
    period = TimeRange(start, end)
    entries = sample(result, rows, period)
    return Outcome(
        result,
        [g[2] for g in grids.values()],
        result.summary(),
        bars_to_target(result),
        entries,
        describe(entries, period_identity(result, period)),
    )


def _keeping(rows: Iterable[Candle], start_us: int, kept: list[Candle]) -> Iterator[Candle]:
    for row in rows:
        if row.start_us >= start_us:
            kept.append(row)
        yield row


def calculate_long_life(
    read: Quotes,
    ref: DatasetRef,
    req: HypothesisRequest,
    chunk_us: int,
    progress: Progress,
    place: Place,
) -> Outcome:
    spec, period = req.spec(), TimeRange(int(req.start_us), int(req.end_us))
    assert isinstance(spec, LongLife)
    history = hypothesis_life.history(spec, place.hours, period.start_us)
    known = hypothesis_life.known_from(place, history.start_us, period.start_us)

    def reading(tf: int, first_us: int, stage: str) -> hypothesis_life.Reading:
        return hypothesis_life.Reading(
            read, ref, tf, first_us, period, chunk_us, lambda at: progress(stage, tf, at)
        )

    entry_tf, zone_tf = spec.observation_tf_s, spec.formation_tf_s
    setup, setup_candles = None, None
    kept: list[Candle] = []  # Entry candles of the period: random entries need them again.
    if spec.calendar:
        setup = reading(zone_tf, history.setup_us, "reading")
        setup_candles = list(setup)
        setup.proof()
        # Years of history may not fit in memory, so its candles are evaluated as they are read.
        entry = reading(entry_tf, history.entry_us, "evaluating")
        rows = _keeping(entry, period.start_us, kept)
    else:
        entry = reading(entry_tf, history.entry_us, "reading")
        kept.extend(entry)
        entry.proof()
        if zone_tf != entry_tf:
            setup = reading(zone_tf, history.setup_us, "reading")
            setup_candles = list(setup)
            setup.proof()
        progress("evaluating", entry_tf, period.end_us)
        rows = iter(kept)
    result = long_life.evaluate(
        spec,
        entry.series,
        rows,
        place.hours,
        as_of_us=period.end_us,
        zone_series=setup.series if setup else None,
        zone_candles=setup_candles,
    )
    deque(rows, maxlen=0)  # Candles known after the end of the period are counted too.
    mine = hypothesis_life.owned(result, period.start_us)
    # Asked only after every case is known, so neither a layer nor a plan can change one of them.

    def ask(tf: int, first: int) -> hypothesis_life.Reading:
        return hypothesis_life.Reading(read, ref, tf, first, period, chunk_us)

    entries, trades = Sample(), None
    chosen = req.chosen
    if chosen is None:
        market = LongLifeMarket(mine.result, kept, place.hours, period)
        context = _look(mine.result, req, ask, place, period)
        entries = paired(mine.result, market, period, None if context is None else context.groups)
        if context is not None:
            context.check(entries)
    else:
        followed = Trades(mine.result, chosen, read, ask, place, period, kept, chunk_us)
        states, measure = hypothesis_trades.CONFIRMED, followed.measure
        context = _look(mine.result, req, ask, place, period, states, measure, chosen.required)
        found = followed.follow(context)
        trades = TradesOutcome(found, measure, followed.lines)
        if context is not None:
            context.check(found)
    identity = period_identity(mine.result, period)
    return Outcome(
        mine.result,
        [part.proof() for part in (entry, setup) if part is not None],
        mine.result.summary(),
        bars_to_target(mine.result),
        entries,
        describe(entries, identity) if trades is None else None,
        mine,
        {"start_us": str(history.start_us), "known_from_us": None if known is None else str(known)},
        context,
        identity,
        trades,
    )


def _look(
    result: HypothesisResult,
    req: HypothesisRequest,
    ask: hypothesis_context.Read,
    place: Place,
    period: TimeRange,
    *how: Any,
) -> Context | None:
    if req.context is None:
        return None
    return hypothesis_context.look(result, req.context, ask, place, period, *how)


class Sink(Protocol):
    def write(self, data: bytes, /) -> int: ...


def write_events(events: Iterable[Transition], out: Sink) -> str:
    """The digest of the written lines; the limit counts them before any compression."""
    checksum, size = hashlib.sha256(), 0
    for event in events:
        line = encoded(_wire(event.payload())) + b"\n"
        size += len(line)
        if size > EVENTS_LIMIT:
            raise ValueError("hypothesis_artifact_limit")
        checksum.update(line)
        out.write(line)
    return checksum.hexdigest()


def compute(
    root: Path, req: HypothesisRequest, directory: Path | None, *, chunk_us: int = CHUNK
) -> dict[str, Any]:
    if req.years is not None:
        raise ValueError("study_years")

    def progress(stage: str, tf: int, end: int) -> None:
        if directory is not None:
            # Immutable empty markers allow status reads without sharing open handles on Windows.
            (directory / f"progress-{STAGES[stage]}-{tf:05d}-{end:018d}").touch(exist_ok=False)

    with pinned(root, req) as (ref, read):
        if directory is None:
            return {"dataset": asdict(ref), "grids": checked(read, ref, req, chunk_us)}
        done = calculate(read, ref, req, chunk_us, progress, place_of(root, req))
    progress("writing", req.observation_tf_s, int(req.end_us))
    with (directory / "events.jsonl").open("xb") as out:
        events_sha256 = write_events(done.result.events, out)
    fields = done.fields(events_sha256)
    if done.context is not None:
        with Journal(directory) as journal:
            journal.write(done.context.lines)
        fields["context"] |= journal.fields()
    if done.trades is not None:
        with Journal(directory, TRADES_FILE, TRADES_LIMIT) as journal:
            journal.write(done.trades.lines)
        fields["trades"] |= journal.fields()
    detail = {
        "format": "fx-hypothesis-v1",
        "request": req.model_dump(),
        "spec": asdict(req.spec()),
        "spec_id": req.spec().spec_id,
        "source_id": done.result.source_id,
        "source": {"dataset": asdict(ref), "grids": done.grids},
        **fields,
    }
    (directory / "result.json").write_bytes(encoded(detail))
    for marker in directory.glob("progress-*"):
        marker.unlink()
    return detail
