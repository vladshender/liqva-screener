"""Import and verify MT5 quote revisions and compare them with pinned M1 Bid bars."""

import argparse
from collections.abc import Sequence
import json
from pathlib import Path
import sqlite3
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from liqva.domain.v2 import FX  # noqa: E402
from liqva.fx_m1 import Profile, SERVERS  # noqa: E402
from liqva.fx_ticks import backfill, ingest, reconcile_stores, verify  # noqa: E402


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="fx_ticks")
    commands = parser.add_subparsers(dest="command", required=True)
    run = commands.add_parser("ingest")
    run.add_argument("--root", type=Path, required=True)
    run.add_argument("--file", type=Path, required=True)
    run.add_argument("--symbol", choices=sorted(FX), required=True)
    run.add_argument("--server", choices=sorted(SERVERS), required=True)
    check = commands.add_parser("verify")
    check.add_argument("--root", type=Path, required=True)
    fill = commands.add_parser("backfill")
    fill.add_argument("--root", type=Path, required=True)
    compare = commands.add_parser("reconcile")
    compare.add_argument("--root", type=Path, required=True)
    compare.add_argument("--revision", required=True)
    compare.add_argument("--m1-root", type=Path, required=True)
    compare.add_argument("--m1-series", required=True)
    compare.add_argument("--m1-revision", required=True)
    args = parser.parse_args(argv)

    try:
        if args.command == "ingest":
            result = ingest(args.root, args.file, Profile.mt5(args.symbol, args.server))
        elif args.command == "backfill":
            result = backfill(args.root)
        elif args.command == "verify":
            result = verify(args.root)
        else:
            result = reconcile_stores(
                args.root, args.revision, args.m1_root, args.m1_series, args.m1_revision
            )
    except (ValueError, OSError, sqlite3.Error, KeyError, TypeError, OverflowError) as exc:
        reason = str(exc) if type(exc) is ValueError else "fx_ticks_input_or_store_error"
        print(json.dumps({"pass": False, "status": "failed", "reason": reason}))
        return 1
    print(json.dumps(result, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
