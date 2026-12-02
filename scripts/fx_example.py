"""Offline synthetic local BI5 and session example. No market/network access."""

import lzma
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from liqva.domain.v2 import Instrument, TimeProfile  # noqa: E402
from liqva.fx import BI5Profile, Decoder  # noqa: E402


def main() -> None:
    with TemporaryDirectory(prefix="liqva-fx-synthetic-") as directory:
        root = Path(directory).resolve()
        raw = bytes.fromhex("00000001 0001e240 0001e23a 3fc00000 00000000")
        (root / "fixture.bi5").write_bytes(lzma.compress(raw, format=lzma.FORMAT_ALONE))
        decoder = Decoder(BI5Profile(Instrument.forex("EURUSD"), TimeProfile.BI5_HOUR, 5), 0)
        for batch in decoder.batches(root, "fixture.bi5"):
            print("synthetic/provisional", batch[0].price("bid"), batch[0].price("ask"))
        print(decoder.quality)


if __name__ == "__main__":
    main()
