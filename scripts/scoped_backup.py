"""Offline backup operator entry, independent of ambient PYTHONPATH."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from liqva.backup import main  # noqa: E402

if __name__ == "__main__":
    main()
