"""Fixed offline producer for the streamed Study history acceptance path."""

from collections.abc import Iterator
from decimal import Decimal
from itertools import batched
from pathlib import Path
from typing import Any

from liqva.domain.completed_bars import (
    BarRequest,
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
FIXTURE = "streamed-study-fixture-v1"


def _inputs(size: int) -> tuple[StudyProtocol, BarRequest, QualityPolicy]:
    if type(size) is not int or not 8 <= size <= MAX_BARS:
        raise ValueError("streamed_study_fixture_size")
    bounds = TimeRange(BASE, BASE + size * MINUTE)
    identity = SeriesIdentity(
        Instrument.crypto("BTCUSDT", MarketType.SPOT),
        EventKind.AGG_TRADE,
        FeedType.AGG,
        SourceProfile.FIXTURE,
        TimeProfile.EPOCH_US,
        EXECUTION_NUMERIC,
        FIXTURE,
    )
    dataset = DatasetRef(
        identity.instrument.id,
        identity.id,
        FIXTURE,
        digest(FIXTURE, {"size": size}).split("_", 1)[1],
        canonical(identity.payload()),
        canonical({"source": FIXTURE, "historical_available_at": "missing"}),
    )
    request = BarRequest(bounds, 60, bounds.end_us + 7, BASE, "none", 7)
    quality = QualityPolicy(FIXTURE, (QualitySpan(bounds, "complete", FIXTURE),))
    series = BarSeriesRef.from_request(dataset, request, quality)
    features = FeatureSeriesRef(series, SwingSpec(60, 1, 1, "high"))
    protocol = StudyProtocol(features, bounds, (MINUTE, 2 * MINUTE, 3 * MINUTE), 0, (), "allow")
    return protocol, request, quality


def check_fixture_protocol(payload: dict[str, Any]) -> None:
    # The codec has already validated the payload types and time domain.
    end = int(payload["range"]["end_us"])
    size, remainder = divmod(end - BASE, MINUTE)
    if remainder or payload != _inputs(size)[0].payload():
        raise ValueError("streamed_study_fixture_required")


def write_fixture(stage: Path, *, size: int = 1500) -> dict[str, Any]:
    protocol, request, quality = _inputs(size)

    def records() -> Iterator[BarRecord]:
        facts = (
            (BASE + i * MINUTE + 1, i, Decimal(100 + i % 2 * 20), Decimal(1), False)
            for i in range(size)
        )
        for bar in iter_completed_bars(facts, request, quality, input_scope=FIXTURE):
            yield BarRecord(protocol.series.bars, bar)

    return write_artifact(
        stage, batched(records(), 128), iter_swings(records(), protocol.series), protocol
    )
