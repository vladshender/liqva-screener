"""Pinned FX input, coverage admission and deterministic hypothesis computation."""

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import asdict, replace
import hashlib
from pathlib import Path
from typing import Annotated, Any, Literal, Self
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

from liqva import fx_m1, fx_study, fx_ticks
from liqva.domain.completed_bars import CompletedBar
from liqva.domain.dataset_ref import DatasetRef
from liqva.domain.features import BarRecord, BarSeriesRef, FX_STUDY_QUALITY, FX_STUDY_RELEASE
from liqva.domain.hypothesis import evaluate
from liqva.domain.hypothesis_types import HypothesisSpec, _wire
from liqva.domain.v2 import TimeRange, digest
from liqva.storage import canonical
from liqva.study_job_contract import FXSeriesFamily
from liqva.study_worker import encoded

DAY = 86_400_000_000
Window = Annotated[int, Field(ge=1, le=2880)]
Stamp = Annotated[str, Field(pattern=r"^(0|[1-9][0-9]{0,17})$")]


class Rules(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    return_bars: Window | None = None
    rejection_bars: Window = 12
    target_bars: Window = 96
    swing_left: Annotated[int, Field(ge=1, le=32)] = 2
    swing_right: Annotated[int, Field(ge=1, le=32)] = 2
    wick_numerator: Annotated[int, Field(ge=0, le=1000)] = 1
    wick_denominator: Annotated[int, Field(ge=1, le=1000)] = 2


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
    parameters: Rules = Rules()

    def spec(self) -> HypothesisSpec:
        return HypothesisSpec(
            direction=self.direction,
            zone_tf_s=self.zone_tf_s,
            **self.parameters.model_dump(exclude_none=True),
        )

    @model_validator(mode="after")
    def validate_bounds(self) -> Self:
        start, end = int(self.start_us), int(self.end_us)
        TimeRange(start, end)
        step = self.zone_tf_s * 1_000_000
        if (
            str(UUID(self.revision_id)) != self.revision_id
            or end - start > 366 * DAY
            or start % step
            or end % step
        ):
            raise ValueError("study_bounds")
        self.spec()
        return self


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
    read: ReadBars, ref: DatasetRef, req: HypothesisRequest, tf: int, chunk_us: int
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


def compute(
    root: Path, req: HypothesisRequest, directory: Path | None, *, chunk_us: int = 28 * DAY
) -> dict[str, Any]:
    with pinned(root, req) as (ref, read):
        grids = {tf: prepare(read, ref, req, tf, chunk_us) for tf in sorted({300, req.zone_tf_s})}
    evidence = {"dataset": asdict(ref), "grids": [g[2] for g in grids.values()]}
    if directory is None:
        return evidence
    obs, bars, _ = grids[300]
    zone, zbars, _ = grids[req.zone_tf_s]
    result = evaluate(
        req.spec(),
        obs,
        (BarRecord(obs, b) for b in bars),
        zone_series=zone if zone != obs else None,
        zone_bars=(BarRecord(zone, b) for b in zbars) if zone != obs else None,
        as_of_us=int(req.end_us) - 1,
    )
    keys = {
        e.candidate
        for e in result.events
        if e.previous is None and e.decision_us >= int(req.start_us)
    }
    result = replace(
        result,
        events=tuple(e for e in result.events if e.candidate in keys),
        censored=tuple(c for c in result.censored if c.candidate in keys),
    )
    checksum = hashlib.sha256()
    with (directory / "events.jsonl").open("xb") as out:
        for event in result.events:
            line = encoded(_wire(asdict(event))) + b"\n"
            if out.tell() + len(line) > 256 * 1024**2:
                raise ValueError("hypothesis_artifact_limit")
            checksum.update(line)
            out.write(line)
    detail = {
        "format": "fx-hypothesis-v1",
        "request": req.model_dump(),
        "spec": asdict(req.spec()),
        "spec_id": req.spec().spec_id,
        "source_id": result.source_id,
        "source": evidence,
        "summary": asdict(result.summary()),
        "censored": _wire([asdict(c) for c in result.censored]),
        "events_sha256": checksum.hexdigest(),
        "event_count": len(result.events),
    }
    (directory / "result.json").write_bytes(encoded(detail))
    return detail
