"""Tiny offline synthetic SDK example; creates and removes its own temporary roots."""

from decimal import Decimal
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from liqva.crypto_ingest import ArchiveSource, ingest  # noqa: E402
from liqva.dataset_pins import create_owned  # noqa: E402
from liqva.domain.v2 import MarketType, TimeRange  # noqa: E402
from liqva.domain.completed_bars import (  # noqa: E402
    QualityPolicy,
    QualitySpan,
    iter_completed_bars,
)
from liqva.sdk import NATIVE_QUALITY, BarRequest, open_reader  # noqa: E402
from liqva.storage import canonical, file_hash  # noqa: E402


def main() -> None:
    with TemporaryDirectory(prefix="liqva-sdk-example-") as temporary:
        scratch = Path(temporary).resolve()
        inbox = scratch / "inbox"
        inbox.mkdir()
        archive = inbox / "synthetic.zip"
        with ZipFile(archive, "w") as output:
            output.writestr(
                "trades.csv",
                "9007199254740993,123.00000001,0.12345678,11,12,1735689600000001,false,true\n",
            )
        source = ArchiveSource(
            inbox,
            archive.name,
            file_hash(archive),
            "BTCUSDT",
            MarketType.SPOT,
            "2025-01-01",
            "no-header",
        )
        root, owner_root = scratch / "native", scratch / "owner"
        revision = ingest(source, root)["revision_id"]
        pin = create_owned(root, source.series.id, revision)
        with open_reader(root, owner_root=owner_root) as reader:
            ref = reader.dataset_ref(pin_id=pin["pin_id"])
            batches = reader.iter_batches(
                ref,
                TimeRange(1735689600000000, 1735689600000002),
                ("source_event_id", "trade_time_us", "price", "qty_base"),
                batch_rows=1,
            )
            for batch in batches:
                print(
                    canonical(
                        [
                            [format(v, "f") if isinstance(v, Decimal) else str(v) for v in row]
                            for row in batch
                        ]
                    )
                )
            assert batches.summary is not None
            print(
                canonical(
                    {
                        "scan_status": batches.status,
                        "coverage": batches.summary.coverage,
                        "integrity_scope": batches.summary.integrity_scope,
                        "availability": batches.summary.availability,
                    }
                )
            )
        request = BarRequest(
            TimeRange(1735689600000000, 1735689660000000),
            60,
            1735689660000000,
            1735689600000000,
            "none",
        )
        with open_reader(root, owner_root=owner_root) as reader:
            stream = reader.iter_bars(
                reader.dataset_ref(pin_id=pin["pin_id"]),
                request,
                quality_policy=NATIVE_QUALITY,
            )
            for batch in stream:
                for bar in batch:
                    print(canonical({"kind": "native-unknown", **bar.payload()}))
            assert stream.status == "complete"
        # Separate mathematical evidence, never a coverage override for native bytes.
        quality = QualityPolicy(
            "hand-fixture-v1", (QualitySpan(request.range, "complete", "literal-fixture-v1"),)
        )
        facts = [
            (1735689600000001, 9007199254740993, Decimal("1.25"), Decimal("0.4"), False),
            (1735689600000001, 9007199254740994, Decimal("2.5"), Decimal("0.1"), True),
        ]
        for bar in iter_completed_bars(facts, request, quality, input_scope="literal-hand-fixture"):
            print(canonical({"kind": "declared-hand-fixture", **bar.payload()}))


if __name__ == "__main__":
    main()
