"""Pinned FX Bid input and the Study consumer's coverage policy."""

from collections.abc import Callable
from dataclasses import dataclass, replace
import hashlib
import json
from pathlib import Path
from typing import Any, Literal

from liqva import fx_m1, fx_ticks
from liqva.crypto_ingest import safe_directory
from liqva.domain import Coverage
from liqva.domain.completed_bars import CompletedBar, QualityPolicy, QualitySpan
from liqva.domain.dataset_ref import DatasetRef
from liqva.domain.event_source import detector_for
from liqva.domain.event_study import StudyProtocol
from liqva.domain.features import FX_STUDY_LAG_US, FX_STUDY_QUALITY, FX_STUDY_RELEASE
from liqva.domain.indicators import Bar
from liqva.domain.v2 import TimeRange
from liqva.storage import StorageError, canonical
from liqva.study_job_contract import NativeStudyRequest

MIN_COVERAGE = 90


class CoverageError(ValueError):
    def __init__(self, usable: int, total: int) -> None:
        super().__init__("fx_study_insufficient_coverage")
        self.percentage = 100 * usable // total if total else 0

    @property
    def message(self) -> str:
        return (
            f"Недостатньо повних даних за період ({self.percentage}% з потрібних {MIN_COVERAGE}%)"
        )


class StartError(StorageError):
    def __init__(self, reason: str, message: str) -> None:
        super().__init__(reason)
        self.message = message


@dataclass(frozen=True)
class Prepared:
    protocol: StudyProtocol
    bars: tuple[CompletedBar, ...]
    evidence: dict[str, Any]
    quality_sha256: str


def list_series(root: Path) -> list[dict[str, Any]]:
    result = list(fx_ticks.active_study_series(root))
    try:
        result.extend(_list_m1(root))
    except ValueError as exc:
        if str(exc) != "fx_m1_store_missing":
            raise
    return result


def _list_m1(root: Path) -> list[dict[str, Any]]:
    with fx_m1.reader(safe_directory(root)) as reader:
        result = []
        for entry in reader.series():
            series_id, revision_id = entry["series_id"], entry["revision_id"]
            if not isinstance(series_id, str) or not isinstance(revision_id, str):
                continue
            revision = reader.revision(series_id, revision_id)
            spans = reader.loaded(revision)
            if not spans:
                raise ValueError("fx_m1_revision_unavailable")
            result.append(
                {
                    **entry,
                    "series_family": fx_m1.FAMILY,
                    "manifest_sha256": revision.manifest_sha256,
                    "coverage": {
                        "start_us": str(spans[0].start_us),
                        "end_us": str(spans[-1].end_us),
                        "loaded_minutes": str(
                            sum((span.end_us - span.start_us) // fx_m1.MINUTE_US for span in spans)
                        ),
                        "observed_minutes": str(revision.rows),
                    },
                    "volume_unavailable_reason": fx_m1.NO_VOLUME,
                }
            )
        return result


def _completed(item: fx_m1.FxBar, bounds: TimeRange, release: int) -> CompletedBar:
    bar = item.bar
    cutoff = min(release, bounds.end_us)
    if item.session_minutes and (
        release > bounds.end_us
        or item.available_at_us > cutoff
        or bar.coverage != Coverage.COMPLETE
    ):
        reason = (
            "fx_coverage_pending"
            if release > bounds.end_us or item.available_at_us > cutoff
            else bar.reasons
        )
        bar = Bar(bar.start_us, bar.end_us, Coverage.UNKNOWN, reason)
    return CompletedBar(bar, None, None, None, bounds.start_us, False, release, fx_m1.NO_VOLUME)


def _release_bars(
    source: list[fx_m1.FxBar],
    bounds: TimeRange,
) -> tuple[tuple[CompletedBar, ...], tuple[tuple[int, int], ...]]:
    release = 0
    bars, delays = [], []
    for index, item in enumerate(source):
        close = item.bar.end_us
        release = max(release, close, item.available_at_us)
        bars.append(_completed(item, bounds, release))
        if release != close:
            delays.append((index, release - close))
    return tuple(bars), tuple(delays)


def _quality(
    bars: tuple[CompletedBar, ...], policy: type[QualityPolicy] = QualityPolicy
) -> QualityPolicy:
    spans: list[QualitySpan] = []
    for item in bars:
        bar = item.bar
        if bar.coverage == Coverage.UNKNOWN:
            continue
        coverage: Literal["complete", "excluded"] = (
            "complete" if bar.coverage == Coverage.COMPLETE else "excluded"
        )
        start = bar.start_us
        if spans and spans[-1].coverage == coverage and spans[-1].range.end_us == start:
            start = spans.pop().range.start_us
        spans.append(QualitySpan(TimeRange(start, bar.end_us), coverage, FX_STUDY_QUALITY))
    return policy(FX_STUDY_QUALITY, tuple(spans))


def _identity(body: NativeStudyRequest, *, variable: bool) -> dict[str, object]:
    return {
        "family": body.series_family,
        "gap_rule": fx_m1.GAP_RULE,
        "market_calendar": fx_m1.MARKET_CALENDAR,
        "study_policy": FX_STUDY_QUALITY,
        "series_id": body.series_id,
        "revision_id": body.revision_id,
        "manifest_sha256": body.manifest_sha256,
        "start_us": body.start_us,
        "end_us": body.end_us,
        "timeframe_s": body.timeframe_s,
        **(
            {"release_policy": FX_STUDY_RELEASE}
            if variable
            else {"release_lag_us": str(FX_STUDY_LAG_US)}
        ),
    }


def _binding(
    evidence: dict[str, Any],
    quality: QualityPolicy,
    delays: tuple[tuple[int, int], ...] | None,
) -> str:
    fields: dict[str, object] = {"evidence": evidence, "quality": quality.payload()}
    if delays is not None:
        fields["fx_release_delays"] = delays
    return hashlib.sha256(canonical(fields).encode()).hexdigest()


def prepare(root: Path, body: NativeStudyRequest, check: Callable[[], None]) -> Prepared:
    if body.required_features:
        raise ValueError(fx_m1.NO_VOLUME)
    bounds = body.bounds
    if body.series_family == fx_ticks.FAMILY:
        if body.revision_id != fx_ticks.study_revision_id(body.manifest_sha256):
            raise ValueError("fx_ticks_revision_mismatch")
        with fx_ticks.reader(root, fx_ticks.REVISION_PREFIX + body.manifest_sha256) as ticks:
            profile = ticks.profile
            if body.series_id != fx_ticks.study_series_id(profile):
                raise ValueError("fx_ticks_profile_mismatch")
            identity = fx_ticks.study_profile(profile)
            check()
            source = ticks.completed(bounds, int(body.timeframe_s), study=True, check=check)
    else:
        with fx_m1.reader(safe_directory(root)) as reader:
            revision = reader.revision(body.series_id, body.revision_id)
            if revision.manifest_sha256 != body.manifest_sha256:
                raise ValueError("fx_m1_manifest_mismatch")
            profile = revision.profile
            identity = profile.payload()
            reader.check_manifest(revision)
            check()
            source = reader.completed(revision, bounds, int(body.timeframe_s), study=True)
    check()
    bars, delays = _release_bars(source, bounds)
    session = sum(item.session_minutes > 0 for item in source)
    usable = sum(item.bar.coverage == Coverage.COMPLETE for item in bars)
    if not session or 100 * usable < MIN_COVERAGE * session:
        raise CoverageError(usable, session)
    quality = _quality(bars)
    evidence: dict[str, Any] = {
        **_identity(body, variable=True),
        "profile": identity,
        "session_bars": session,
        "usable_bars": usable,
        "partial_bars": sum(item.bar.reasons == "fx_partial_observed_extrema" for item in bars),
        "gap_affected_detection_windows": 0,
    }
    ref = DatasetRef(
        profile.instrument.id,
        body.series_id,
        body.revision_id,
        body.manifest_sha256,
        canonical(identity),
        canonical({"fx_study": evidence}),
    )
    series = body.protocol(ref, quality, delays).series
    left, right = detector_for(series).window(series.spec)
    unknown = [0]
    for item in bars:
        unknown.append(unknown[-1] + (item.bar.coverage == Coverage.UNKNOWN))
    evidence["gap_affected_detection_windows"] = sum(
        unknown[i + right + 1] > unknown[i - left]
        for i in range(left, len(bars) - right)
        if bars[i + right].algorithm_available_at_us < bounds.end_us
    )
    ref = replace(ref, provenance_json=canonical({"fx_study": evidence}))
    return Prepared(
        body.protocol(ref, quality, delays), bars, evidence, _binding(evidence, quality, delays)
    )


def verify_protocol(body: NativeStudyRequest, protocol: StudyProtocol) -> None:
    """Verify archived evidence independently of the active FX store."""
    series = protocol.series.bars
    ref, quality = series.dataset, series.quality
    identity = json.loads(ref.identity_json)
    proof = json.loads(ref.provenance_json)["fx_study"]
    profile = fx_m1.Profile(identity["symbol"], identity["server"], identity["digits"])
    if body.series_family == fx_ticks.FAMILY:
        expected_profile = fx_ticks.study_profile(profile)
        expected_series = fx_ticks.study_series_id(profile)
        if body.revision_id != fx_ticks.study_revision_id(body.manifest_sha256):
            raise ValueError("fx_study_execution_proof")
    else:
        expected_profile = profile.payload()
        expected_series = profile.series_id
    counts = ("session_bars", "usable_bars", "partial_bars", "gap_affected_detection_windows")
    size = body.bar_count()
    delays = protocol.fx_release_delays
    expected = _identity(body, variable=delays is not None)
    if (
        not body.fx
        or body.required_features
        or not series.fx
        or any(proof.get(key) != value for key, value in expected.items())
        or set(proof) != {*expected, "profile", *counts}
        or any(type(proof[key]) is not int or not 0 <= proof[key] <= size for key in counts)
        or not 0 < proof["session_bars"]
        or not proof["partial_bars"] <= proof["usable_bars"] <= proof["session_bars"]
        or 100 * proof["usable_bars"] < MIN_COVERAGE * proof["session_bars"]
        or proof["profile"] != identity
        or expected_profile != identity
        or expected_series != body.series_id
        or ref.series_id != body.series_id
        or ref.instrument_id != profile.instrument.id
        or ref.revision_id != body.revision_id
        or ref.manifest_sha256 != body.manifest_sha256
        or ref.pin_id is not None
        or protocol != body.protocol(ref, quality, delays)
        or _binding(proof, quality, delays) != body.quality_sha256
    ):
        raise ValueError("fx_study_execution_proof")
