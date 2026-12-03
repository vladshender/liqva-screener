"""Offline, explicitly synthetic crypto Event Study; prints one exact JSON result."""

import argparse
from decimal import Decimal
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from liqva.domain.completed_bars import (  # noqa: E402
    BarRequest,
    QualityPolicy,
    QualitySpan,
    iter_completed_bars,
)
from liqva.domain.dataset_ref import DatasetRef  # noqa: E402
from liqva.domain.event_study import StudyProtocol, StudyResult, study  # noqa: E402
from liqva.domain.features import (  # noqa: E402
    BarRecord,
    BarSeriesRef,
    FeatureSeriesRef,
    SwingSpec,
    iter_swings,
)
from liqva.domain.v2 import (  # noqa: E402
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


def example_result() -> StudyResult:
    minute, base = 60_000_000, 1735689600000000
    prices = (100, 120, 100, 110, 100, 90, 90)
    identity = SeriesIdentity(
        Instrument.crypto("BTCUSDT", MarketType.SPOT),
        EventKind.AGG_TRADE,
        FeedType.AGG,
        SourceProfile.FIXTURE,
        TimeProfile.EPOCH_US,
        EXECUTION_NUMERIC,
        "synthetic-spec-v1",
    )
    ref = DatasetRef(
        identity.instrument.id,
        identity.id,
        "synthetic-revision-v1",
        digest("fixture", prices).split("_", 1)[1],
        json.dumps(identity.payload(), sort_keys=True),
        '{"source":"explicit-synthetic-hand-fixture","historical_available_at":"missing"}',
    )
    bounds = TimeRange(base, base + len(prices) * minute)
    request = BarRequest(bounds, 60, bounds.end_us + 7, base, "none", 7)
    quality = QualityPolicy(
        "synthetic-evidence-v1",
        (QualitySpan(bounds, "complete", "synthetic-only-not-provider-evidence-v1"),),
    )
    bars = BarSeriesRef.from_request(ref, request, quality)
    features = FeatureSeriesRef(bars, SwingSpec(60, 1, 1, "high"))

    def records():
        facts = (
            (base + i * minute + 1, i, Decimal(p), Decimal(1), False) for i, p in enumerate(prices)
        )
        for bar in iter_completed_bars(facts, request, quality, input_scope="synthetic-example-v1"):
            yield BarRecord(bars, bar)

    protocol = StudyProtocol(
        features,
        TimeRange(base, base + 10 * minute),
        (minute, 2 * minute),
        0,
        (base + 4 * minute + 7, base + 6 * minute + 7),
        "allow",
    )
    return study(((bar,) for bar in records()), iter_swings(records(), features), protocol)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--save-owner-root", type=Path)
    parser.add_argument("--parent-run-id")
    args = parser.parse_args()
    if args.parent_run_id and args.save_owner_root is None:
        parser.error("--parent-run-id requires --save-owner-root")
    if args.save_owner_root is None:
        print(
            json.dumps({"synthetic": True, **example_result().payload()}, sort_keys=True, indent=2)
        )
    else:
        from liqva.crypto_ingest import safe_directory
        from liqva.storage import Store
        from liqva.study_history import StudyHistory, check_owner_paths, example_provenance

        root = safe_directory(args.save_owner_root)
        check_owner_paths(root)
        store = Store(root)
        try:
            result = example_result()
            record = StudyHistory(store).save(
                result, example_provenance(), parent_run_id=args.parent_run_id
            )
            print(json.dumps(record, sort_keys=True))
        finally:
            store.close()


if __name__ == "__main__":
    main()
