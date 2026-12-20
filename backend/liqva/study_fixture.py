"""Fixed offline producer for the streamed Study history acceptance path."""

from collections.abc import Generator, Iterator
from decimal import Decimal
from itertools import batched
from pathlib import Path
from typing import Any

from liqva.domain.completed_bars import (
    BarRequest,
    CompletedBar,
    QualityPolicy,
    QualitySpan,
    iter_completed_bars,
)
from liqva.domain.dataset_ref import DatasetRef
from liqva.domain.event_study import MAX_STREAM_ANCHORS, StudyProtocol
from liqva.domain.features import BarRecord, BarSeriesRef, FeatureSeriesRef, SwingSpec, iter_swings
from liqva.domain.v2 import (
    EXECUTION_NUMERIC,
    EventKind,
    FeedType,
    Instrument,
    MarketType,
    SeriesIdentity,
    SourceProfile,
    TimeProfile,
    TimeRange,
    digest,
)
from liqva.storage import canonical
from liqva.study_artifact import write_artifact

BASE = 1_735_689_600_000_000
MINUTE = 60_000_000
MAX_BARS = 2 * MAX_STREAM_ANCHORS + 1
MAX_TRANSPORT_BARS = 24576
FIXTURE = "streamed-study-fixture-v1"
TRANSPORT_FIXTURE = "streamed-worker-fixture-v1"


def _inputs(size: int) -> tuple[StudyProtocol, BarRequest, QualityPolicy]:
    if type(size) is not int or not 8 <= size <= MAX_BARS:
        raise ValueError("streamed_study_fixture_size")
    return _fixture_inputs(size, FIXTURE, 3)


def _fixture_inputs(
    size: int, profile: str, horizons: int
) -> tuple[StudyProtocol, BarRequest, QualityPolicy]:
    bounds = TimeRange(BASE, BASE + size * MINUTE)
    identity = SeriesIdentity(
        Instrument.crypto("BTCUSDT", MarketType.SPOT),
        EventKind.AGG_TRADE,
        FeedType.AGG,
        SourceProfile.FIXTURE,
        TimeProfile.EPOCH_US,
        EXECUTION_NUMERIC,
        profile,
    )
    dataset = DatasetRef(
        identity.instrument.id,
        identity.id,
        profile,
        digest(profile, {"size": size}).split("_", 1)[1],
        canonical(identity.payload()),
        canonical({"source": profile, "historical_available_at": "missing"}),
    )
    request = BarRequest(bounds, 60, bounds.end_us + 7, BASE, "none", 7)
    quality = QualityPolicy(profile, (QualitySpan(bounds, "complete", profile),))
    series = BarSeriesRef.from_request(dataset, request, quality)
    features = FeatureSeriesRef(series, SwingSpec(60, 1, 1, "high"))
    protocol = StudyProtocol(
        features, bounds, tuple(i * MINUTE for i in range(1, horizons + 1)), 0, (), "allow"
    )
    return protocol, request, quality


def check_fixture_protocol(payload: dict[str, Any]) -> None:
    # The codec has already validated the payload types and time domain.
    end = int(payload["range"]["end_us"])
    size, remainder = divmod(end - BASE, MINUTE)
    if remainder or payload != _inputs(size)[0].payload():
        raise ValueError("streamed_study_fixture_required")


def write_fixture(stage: Path, *, size: int = 1500) -> dict[str, Any]:
    protocol, request, quality = _inputs(size)
    series = protocol.series
    assert isinstance(series, FeatureSeriesRef)

    def records() -> Iterator[BarRecord]:
        facts = (
            (BASE + i * MINUTE + 1, i, Decimal(100 + i % 2 * 20), Decimal(1), False)
            for i in range(size)
        )
        for bar in iter_completed_bars(facts, request, quality, input_scope=FIXTURE):
            yield BarRecord(series.bars, bar)

    return write_artifact(stage, batched(records(), 128), iter_swings(records(), series), protocol)


def transport_inputs(size: int) -> tuple[StudyProtocol, BarRequest, QualityPolicy]:
    if type(size) is not int or not 8 <= size <= MAX_TRANSPORT_BARS:
        raise ValueError("streamed_worker_fixture_size")
    return _fixture_inputs(size, TRANSPORT_FIXTURE, 5)


def transport_bars(
    size: int, request: BarRequest, quality: QualityPolicy
) -> Generator[CompletedBar]:
    facts = (
        (
            BASE + i * MINUTE + 1,
            i,
            Decimal(120 if i % 32 == 15 else 100 + (i % 32 // 2) % 2),
            Decimal(1),
            False,
        )
        for i in range(size)
    )
    yield from iter_completed_bars(facts, request, quality, input_scope=TRANSPORT_FIXTURE)
