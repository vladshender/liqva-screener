"""Containment bootstrap for the fixed built-in kernel. No Store or SQLite."""

from pathlib import Path
import sys

from liqva.study_lifetime import arm_worker


def main() -> None:
    if sys.argv[1] == "--streamed-v1":
        arm_worker(sys.argv[4:])
        from liqva.study_stream_transport import execute_stream

        execute_stream(Path(sys.argv[2]), sys.argv[3])
        return
    arm_worker(sys.argv[2:])
    from liqva.study_worker import execute

    execute(Path(sys.argv[1]))


if __name__ == "__main__":
    try:
        main()
    except BaseException:
        sys.exit(1)
