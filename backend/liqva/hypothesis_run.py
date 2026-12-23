"""Pinned FX input, coverage admission and deterministic hypothesis computation."""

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
    ValidationInfo,
    create_model,
    field_validator,
    model_serializer,
    model_validator,
)

from liqva import fx_m1, fx_study, fx_ticks
from liqva.domain.completed_bars import CompletedBar
from liqva.domain.dataset_ref import DatasetRef
from liqva.domain.features import BarRecord, BarSeriesRef, FX_STUDY_QUALITY, FX_STUDY_RELEASE
from liqva.domain.hypothesis import evaluate
from liqva.domain.hypothesis_comparison import Sample, describe, period_identity, sample
from liqva.domain.hypothesis_types import (
    HypothesisResult,
    HypothesisSummary,
    SetupSpec,
    Transition,
    _wire,
)
from liqva.domain.setups import DEFAULT, SETUPS
from liqva.domain.setups.base import Setup
from liqva.domain.v2 import TimeRange, digest
from liqva.storage import canonical
from liqva.study_job_contract import FXSeriesFamily
from liqva.study_worker import encoded

DAY = 86_400_000_000
MAX_YEARS = 30
EVENTS_LIMIT = 256 * 1024**2  # Of one period, before any compression.
INTERPRETATION = (
    "Описовий результат: не враховує спред, комісії та виконання угод. Прибуток не обчислюється."
)
Stamp = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,17})$")]


def year_range(year: int) -> TimeRange:
    """A calendar year in UTC, up to the hour when the market closes for the New Year."""
    start, end = ((date(y, 1, 1) - date(1970, 1, 1)).days * DAY for y in (year, year + 1))
    return TimeRange(start, end - 2 * fx_m1.HOUR_US)


def _parameters(setup: Setup) -> type[BaseModel]:
    """None stands for a usual value that depends on the timeframe of the origin."""
    fields: dict[str, Any] = {}
    for item in setup.all_parameters:
        usual = {setup.usual(item.name, tf) for tf in (300, 3600)}
        kind = Annotated[int, Field(ge=item.minimum, le=item.maximum)]
        fields[item.name] = (kind, usual.pop()) if len(usual) == 1 else (kind | None, None)
    return create_model("Rules", __config__=ConfigDict(extra="forbid", strict=True), **fields)


PARAMETERS = {key: _parameters(setup) for key, setup in SETUPS.items()}
Rules = PARAMETERS[DEFAULT]


def catalogue() -> list[dict[str, Any]]:
    return [
        {
            "id": key,
            "name": setup.name,
            "description": setup.description,
            "steps": [asdict(step) for step in setup.all_steps],
            "parameters": [
                {
                    "name": item.name,
                    "label": item.label,
                    "type": "integer",
                    "minimum": item.minimum,
                    "maximum": item.maximum,
                    # The usual value for each timeframe the origin can be found on.
                    "default": {str(tf): setup.usual(item.name, tf) for tf in (300, 3600)},
                    "note": item.note,
                }
                for item in setup.all_parameters
            ],
        }
        for key, setup in SETUPS.items()
    ]


class HypothesisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    series_family: FXSeriesFamily
    series_id: Annotated[str, Field(pattern=r"^s2_[0-9a-f]{64}$")]
    revision_id: Annotated[str, Field(min_length=36, max_length=36)]
    manifest_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    start_us: Stamp
    end_us: Stamp
    direction: Literal["long", "short"]
    zone_tf_s: Literal[300, 3600]
    observation_tf_s: Literal[300] = 300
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

    @field_validator("setup")
    @classmethod
    def known_setup(cls, value: str | None) -> str | None:
        if value is not None and value not in SETUPS:
            raise ValueError("unknown_hypothesis_setup")
        return None if value == DEFAULT else value

    @field_validator("parameters", mode="plain")
    @classmethod
    def setup_parameters(cls, value: object, info: ValidationInfo) -> BaseModel:
        return PARAMETERS[info.data.get("setup") or DEFAULT].model_validate(value)

    @model_serializer(mode="wrap")
    def without_later_fields(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        value: dict[str, Any] = handler(self)
        for key in ("setup", "final_of", "years"):
            if value[key] is None:
                del value[key]
        return value

    def spec(self) -> SetupSpec:
        return SETUPS[self.setup or DEFAULT].spec(
            direction=self.direction,
            zone_tf_s=self.zone_tf_s,
            **self.parameters.model_dump(exclude_none=True),
        )

    def of_year(self, year: int) -> "HypothesisRequest":
        """The ordinary request for the same rules on one of the years."""
        period = year_range(year)
        bounds = {"start_us": str(period.start_us), "end_us": str(period.end_us)}
        return self.model_copy(update={**bounds, "years": None})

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
        step = self.zone_tf_s * 1_000_000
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


ReadBars = Callable[[TimeRange, int], list[fx_m1.FxBar]]


@contextmanager
def pinned(root: Path, req: HypothesisRequest) -> Iterator[tuple[DatasetRef, ReadBars]]:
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
                (lambda bounds, tf: reader.completed(rev, bounds, tf, study=True)),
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
                (lambda bounds, tf: ticks.completed(bounds, tf, study=True)),
            )


def prepare(
    read: ReadBars,
    ref: DatasetRef,
    req: HypothesisRequest,
    tf: int,
    chunk_us: int,
    progress: Callable[[int], None] | None = None,
) -> tuple[BarSeriesRef, list[CompletedBar], dict[str, Any]]:
    start, end = int(req.start_us), int(req.end_us)
    bounds = TimeRange(max(0, start - 2 * DAY), end)
    release = session = usable = 0
    bars = []
    for left in range(bounds.start_us, end, chunk_us):
        for item in read(TimeRange(left, min(end, left + chunk_us)), tf):
            release = max(release, item.bar.end_us, item.available_at_us)
            bar = fx_study._completed(item, bounds, release)
            bars.append(bar)
            if item.bar.start_us >= start and item.session_minutes:
                session += 1
                usable += bar.bar.coverage == "complete"
        if progress is not None:
            progress(min(end, left + chunk_us))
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
    series = BarSeriesRef(ref, tf, 0, digest("bar-config2", fields), fx_study._quality(tuple(bars)))
    return series, bars, proof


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
class Outcome:
    """One period calculated: its events, its counts and its entries against random ones."""

    result: HypothesisResult
    grids: list[dict[str, Any]]
    counts: HypothesisSummary
    elapsed: list[int]
    sample: Sample
    comparison: dict[str, Any]

    def fields(self, events_sha256: str) -> dict[str, Any]:
        """What is saved about a period, whether it is a whole run or one of its years."""
        return {
            # `report` keeps its first wording: the golden digests bind those bytes.
            "summary": {
                **described(self.counts, self.elapsed),
                "interpretation": INTERPRETATION,
            },
            "comparison": self.comparison,
            "censored": _wire([asdict(c) for c in self.result.censored]),
            "events_sha256": events_sha256,
            "event_count": len(self.result.events),
        }


STAGES = {"reading": 1, "evaluating": 2, "writing": 3}
Progress = Callable[[str, int, int], None]


def calculate(
    read: ReadBars, ref: DatasetRef, req: HypothesisRequest, chunk_us: int, progress: Progress
) -> Outcome:
    start, end = int(req.start_us), int(req.end_us)
    grids = {}
    for tf in sorted({300, req.zone_tf_s}):
        grids[tf] = prepare(read, ref, req, tf, chunk_us, lambda at: progress("reading", tf, at))
    obs, bars, _ = grids[300]
    zone, zbars, _ = grids[req.zone_tf_s]
    progress("evaluating", 300, end)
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
    root: Path, req: HypothesisRequest, directory: Path | None, *, chunk_us: int = 28 * DAY
) -> dict[str, Any]:
    if req.years is not None:
        raise ValueError("study_years")

    def progress(stage: str, tf: int, end: int) -> None:
        if directory is not None:
            # Immutable empty markers allow status reads without sharing open handles on Windows.
            (directory / f"progress-{STAGES[stage]}-{tf:04d}-{end:018d}").touch(exist_ok=False)

    with pinned(root, req) as (ref, read):
        if directory is None:
            grids = [
                prepare(read, ref, req, tf, chunk_us)[2] for tf in sorted({300, req.zone_tf_s})
            ]
            return {"dataset": asdict(ref), "grids": grids}
        done = calculate(read, ref, req, chunk_us, progress)
    progress("writing", 300, int(req.end_us))
    with (directory / "events.jsonl").open("xb") as out:
        events_sha256 = write_events(done.result.events, out)
    detail = {
        "format": "fx-hypothesis-v1",
        "request": req.model_dump(),
        "spec": asdict(req.spec()),
        "spec_id": req.spec().spec_id,
        "source_id": done.result.source_id,
        "source": {"dataset": asdict(ref), "grids": done.grids},
        **done.fields(events_sha256),
    }
    (directory / "result.json").write_bytes(encoded(detail))
    for marker in directory.glob("progress-*"):
        marker.unlink()
    return detail
