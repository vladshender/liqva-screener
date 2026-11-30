"""Owned offline browser harness: real HTTP/CSRF/ledger/parser, no production test endpoint."""

from dataclasses import replace
import json
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import tempfile
from threading import Event, Thread
import time
from urllib.request import urlopen

import uvicorn

from liqva.api import create_app
from liqva import historical_sync as hs
from tests.integration.test_historical_sync import FakeHTTP, archive, config

ROOT = Path(__file__).resolve().parents[1]


def fixture_config(scratch: Path) -> hs.Config:
    # Hosted Windows TEMP may contain RUNNER~1. Match Store's canonical owner path.
    return replace(config(scratch.resolve()), max_objects=1)


def serve(scratch: Path) -> None:
    cfg = fixture_config(scratch)
    config_path = scratch / "manual.json"
    config_path.write_text(json.dumps(cfg.payload()), encoding="utf-8")
    release = scratch / "release"

    class OfflineHTTP(FakeHTTP):
        def get(self, url, target, maximum, config, control, *, head=False):
            if url.endswith(".zip") and not head:
                deadline = time.monotonic() + 40
                while not release.exists():
                    if control.is_cancelled():
                        raise hs.Failure("ingest_cancelled")
                    if time.monotonic() >= deadline:
                        raise AssertionError("offline source gate timed out")
                    Event().wait(0.02)
            return super().get(url, target, maximum, config, control, head=head)

    fake = OfflineHTTP({"2025-01-01": archive(), "2025-01-02": archive("2025-01-02")})
    hs.HTTP = lambda: fake  # type: ignore[misc,assignment]
    token = sys.stdin.readline().strip()
    server = uvicorn.Server(
        uvicorn.Config(
            create_app(cfg.owner_root, [], token, manual_sync_config=config_path),
            host="127.0.0.1",
            port=8765,
            access_log=False,
            log_level="warning",
        )
    )
    Thread(
        target=lambda: (sys.stdin.read(), setattr(server, "should_exit", True)), daemon=True
    ).start()
    server.run()
    assert all("data.binance.vision" in url for url, _ in fake.calls)
    # These URLs were interpreted solely by FakeHTTP: no network transport is constructed.
    print(f"PASS: injected offline source calls={len(fake.calls)}, owner closed", flush=True)


def main() -> None:
    if len(sys.argv) > 1 and sys.argv[1] == "serve":
        serve(Path(sys.argv[2]))
        return
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 8765))
    with tempfile.TemporaryDirectory(prefix="liqva-sync-ui-") as tmp:
        scratch = Path(tmp)
        token = secrets.token_urlsafe(32)
        process = subprocess.Popen(
            [sys.executable, str(Path(__file__).resolve()), "serve", str(scratch)],
            cwd=ROOT,
            env={**os.environ, "PYTHONPATH": os.pathsep.join([str(ROOT / "backend"), str(ROOT)])},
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
                    raise RuntimeError("owned sync server exited before readiness")
                try:
                    with urlopen("http://127.0.0.1:8765/api/v1/health", timeout=1) as response:
                        assert json.load(response)["status"] == "ok"
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise
                    Event().wait(0.1)
            subprocess.run(
                ["npm.cmd" if os.name == "nt" else "npm", "run", "e2e"],
                cwd=ROOT / "frontend",
                check=True,
                timeout=90,
                env={
                    **os.environ,
                    "LIQVA_SYNC_REAL": "1",
                    "LIQVA_E2E_TOKEN": token,
                    "LIQVA_SYNC_RELEASE": str(scratch / "release"),
                },
            )
        finally:
            process.stdin.close()
            try:
                process.wait(timeout=15)
            except subprocess.TimeoutExpired:
                process.terminate()
                process.wait(timeout=10)
                raise RuntimeError("owned sync server did not stop gracefully") from None
            print("PASS: owned sync child stopped and reaped")


if __name__ == "__main__":
    main()
