"""Containment bootstrap for the fixed built-in kernel. No Store or SQLite."""

from pathlib import Path
import sys

from liqva.study_lifetime import arm_worker


def main() -> None:
    arm_worker(sys.argv[2:])
    from liqva.study_worker import execute

    execute(Path(sys.argv[1]))


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        sys.exit(1)
