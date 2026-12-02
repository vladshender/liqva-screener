"""Interactive local research entry point; no token is written to disk or logs."""

import argparse
import logging
import secrets
from pathlib import Path
import sys
from threading import Timer
from typing import Any
import webbrowser

import uvicorn
from liqva.api import ORIGIN, create_app
from liqva.observability import event


class ServerDiagnostics(logging.Handler):
    """Translate framework errors without formatting their message/args/traceback."""

    def __init__(self) -> None:
        super().__init__(logging.ERROR)
        self.failed = False

    def emit(self, record: logging.LogRecord) -> None:
        self.failed = True
        bind = isinstance(record.msg, OSError)
        event(
            "server_failed",
            stage="startup",
            reason="server_bind_failed" if bind else "server_error",
        )


def run_server(app: Any, **options: Any) -> None:
    logger = logging.getLogger("uvicorn.error")
    previous = logger.disabled, logger.propagate, logger.level, logger.handlers[:]
    bridge = ServerDiagnostics()
    logger.disabled, logger.propagate = False, False
    logger.handlers = [bridge]
    try:
        uvicorn.run(app, log_config=None, **options)
    except SystemExit as exc:
        if exc.code not in (None, 0) and not bridge.failed:
            event("server_failed", stage="startup", reason="server_startup_failed")
        if exc.code is not None and not isinstance(exc.code, int):
            # Python prints a noninteger SystemExit value; preserve its OS status1,
            # not an arbitrary framework payload on stderr.
            raise SystemExit(1) from None
        raise
    except KeyboardInterrupt:
        event("server_interrupted", stage="shutdown", reason="interrupted")
        raise
    except Exception as exc:
        if not bridge.failed:
            event("server_failed", stage="startup", reason="server_error", error=exc)
        raise
    finally:
        logger.disabled, logger.propagate, level, logger.handlers = previous
        logger.setLevel(level)
        bridge.close()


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
    run_server(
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
    )


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        event("app_failed", stage="startup", error=exc)
        raise SystemExit(1) from None
