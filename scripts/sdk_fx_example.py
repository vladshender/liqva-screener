"""Tiny offline FX revision/diagnostic example; machine JSON stdout, OBS stderr."""

from dataclasses import asdict
import hashlib
import json
import lzma
from pathlib import Path
import struct
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from liqva.domain.v2 import Instrument, TimeProfile, TimeRange  # noqa: E402
from liqva.fx import BI5Profile  # noqa: E402
from liqva.fx_store import Source, ingest  # noqa: E402
from liqva.observability import setup  # noqa: E402
from liqva.sdk_fx import open_fx_reader  # noqa: E402


def main() -> None:
    setup()
    with TemporaryDirectory(prefix="liqva-sdk-fx-synthetic-") as directory:
        base = Path(directory).resolve()
        inputs, root, owner = base / "inputs", base / "fx", base / "owner"
        inputs.mkdir()
        raw = bytes.fromhex("00000001 0001e240 0001e23a 3fc00000 00000001")
        raw += struct.pack(">IIIII", 3600000, 100, 101, 0x7FC00001, 0xBF800000)
        wire = lzma.compress(raw, format=lzma.FORMAT_ALONE)
        (inputs / "synthetic.bi5").write_bytes(wire)
        profile = BI5Profile(Instrument.forex("EURUSD"), TimeProfile.BI5_HOUR, 5)
        source = Source(inputs, "synthetic.bi5", hashlib.sha256(wire).hexdigest(), profile, 0)
        first = ingest(source, root, owner_root=owner)
        with open_fx_reader(root, owner_root=owner) as reader:
            ref = reader.dataset_ref(revision_id=first["revision_id"], profile=profile)
        # Append another hour; the frozen old ref still selects the original revision.
        ingest(
            Source(inputs, source.file, source.sha256, profile, 3600000000), root, owner_root=owner
        )
        with open_fx_reader(root, owner_root=owner) as reader:
            stream = reader.iter_batches(
                ref,
                TimeRange(0, 2000),
                columns=(
                    "source_ordinal",
                    "time_us",
                    "ask_units",
                    "ask_size_bits",
                    "valid",
                    "reasons",
                ),
                null_time_policy="include-diagnostics",
                batch_rows=1,
            )
            # This tiny example retains two rows. Real consumers process batches incrementally.
            rows = [row for batch in stream for row in batch]
            assert stream.status == "complete" and stream.summary is not None
            print(
                json.dumps(
                    {
                        "synthetic": True,
                        "revision": ref.revision_id,
                        "price_scale": profile.price_scale,
                        "rows": [
                            [
                                str(v) if isinstance(v, int) and not isinstance(v, bool) else v
                                for v in row
                            ]
                            for row in rows
                        ],
                        "summary": asdict(stream.summary),
                        "limits": "unknown coverage/calendar; null-time diagnostics are not timestamped events; sizes are not executed volume; no persisted FX pin/GC/restore qualification",
                    }
                )
            )


if __name__ == "__main__":
    main()
