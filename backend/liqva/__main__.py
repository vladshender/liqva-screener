"""Interactive local research entry point; no token is written to disk or logs."""

import argparse
import logging
import secrets
from pathlib import Path
import sys
from threading import Timer
import webbrowser

import uvicorn
from liqva.api import ORIGIN, create_app
from liqva.observability import event


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--open", action="store_true", help="Open local session in browser")
    parser.add_argument("--sync-config", type=Path, help="Opt-in historical sync configuration")
    parser.add_argument(
        "--manual-sync-config",
        type=Path,
        help="Register manual historical sync only; no scheduling or startup download",
    )
    parser.add_argument(
        "--native-metadata-root",
        type=Path,
        help="Read-only existing crypto-v2 root; no sync startup",
    )
    parser.add_argument(
        "--dev",
        action="store_true",
        help="Allow exact development origin only; no Vite proxy is configured",
    )
    args = parser.parse_args()
    token = secrets.token_urlsafe(32)
    url = f"{ORIGIN}/bootstrap#token={token}"
    if args.open:
        Timer(1, lambda: webbrowser.open(url)).start()
    elif sys.stdout.isatty():
        print(url, flush=True)  # Interactive operator only, never captured service stdout.
    else:
        parser.error("Use an interactive terminal or --open for local session bootstrap")
    logging.getLogger("uvicorn.error").disabled = True
    uvicorn.run(
        create_app(
            startup_token=token,
            dev=args.dev,
            sync_config=args.sync_config,
            manual_sync_config=args.manual_sync_config,
            native_metadata_root=args.native_metadata_root,
        ),
        host="127.0.0.1",
        port=8765,
        access_log=False,
        log_level="warning",
        log_config=None,
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        event("app_failed", stage="startup", error=exc)
        raise SystemExit(1) from None
