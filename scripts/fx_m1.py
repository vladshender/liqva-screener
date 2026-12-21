"""Import MT5 M1 exports into the FX M1 store, independent of ambient PYTHONPATH."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from liqva.fx_m1 import main  # noqa: E402

if __name__ == "__main__":
    main()
