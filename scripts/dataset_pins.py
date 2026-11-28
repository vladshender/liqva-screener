"""Offline pin operator entry, independent of ambient PYTHONPATH."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from liqva.dataset_pins import main  # noqa: E402

if __name__ == "__main__":
    main()
