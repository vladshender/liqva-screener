"""Start only our child server, probe readiness, stop and wait in finally."""

import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import secrets
import tempfile
import time
from urllib.request import urlopen

if __package__:
    from .provision_fixture import provision, provision_chart, provision_mt5
else:
    from provision_fixture import provision, provision_chart, provision_mt5

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--browser", action="store_true")
    parser.add_argument("--grep", help="Filter the primary Playwright suite")
    args = parser.parse_args()
    if args.grep and not args.browser:
        parser.error("--grep requires --browser")
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 8765))
    scratch = tempfile.TemporaryDirectory(prefix="liqva-e2e-")
    fixture = Path(scratch.name) / "inbox"
    provision(fixture)
    provision_chart(fixture)
    provision_mt5(Path(scratch.name) / "mt5")
    token = secrets.token_urlsafe(32)
    runner = (
        "import sys,threading,uvicorn; from liqva.api import create_app; "
        "server=uvicorn.Server(uvicorn.Config(create_app(startup_token=sys.stdin.readline().strip()),"
        "host='127.0.0.1',port=8765,access_log=False,log_level='warning')); "
        "threading.Thread(target=lambda: (sys.stdin.read(),setattr(server,'should_exit',True)),"
        "daemon=True).start(); server.run()"
    )
    process = subprocess.Popen(
        [sys.executable, "-c", runner],
        cwd=ROOT,
        env={
            **os.environ,
            "PYTHONPATH": str(ROOT / "backend"),
            "LIQVA_INBOX": str(fixture),
            "LIQVA_MT5_INBOX": str(Path(scratch.name) / "mt5"),
            "LIQVA_DATA_ROOT": str(Path(scratch.name) / "store"),
        },
        stdin=subprocess.PIPE,
        text=True,
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
    )
    assert process.stdin is not None
    process.stdin.write(token + "\n")
    process.stdin.flush()
    try:
        deadline = time.monotonic() + 15
        while True:
            if process.poll() is not None:
                raise RuntimeError("server exited before readiness")
            try:
                with urlopen("http://127.0.0.1:8765/api/v1/health", timeout=1) as response:
                    assert json.load(response)["status"] == "ok"
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise
                time.sleep(0.1)
        with urlopen("http://127.0.0.1:8765/", timeout=2) as response:
            assert "Liqva Screener" in response.read().decode()
        print("PASS: actual loopback health + built UI")
        if args.browser:
            command = ["npm.cmd" if os.name == "nt" else "npm", "run", "e2e"]
            if args.grep:
                command.extend(["--", "--grep", args.grep])
            subprocess.run(
                command,
                cwd=ROOT / "frontend",
                check=True,
                timeout=180,
                env={**os.environ, "LIQVA_E2E_TOKEN": token},
            )
    finally:
        # EOF reaches the real server even through the Windows venv launcher.
        # Wait for lifespan/locks to close before removing the owned scratch directory.
        process.stdin.close()
        try:
            process.wait(timeout=15)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait(timeout=10)
            raise RuntimeError("owned server did not stop gracefully") from None
        scratch.cleanup()
        print("PASS: owned child stopped and reaped")
    if args.browser:
        subprocess.run(
            [sys.executable, "tests/browser_sync.py"],
            cwd=ROOT,
            env={**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT / "backend"), str(ROOT)])},
            check=True,
            timeout=120,
        )


if __name__ == "__main__":
    main()
