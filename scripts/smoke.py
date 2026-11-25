"""Start only our child server, probe readiness, stop and wait in finally."""

import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def main() -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 8765))
    process = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "liqva.api:app",
            "--host",
            "127.0.0.1",
            "--port",
            "8765",
            "--no-access-log",
        ],
        cwd=ROOT,
        env={**os.environ, "PYTHONPATH": str(ROOT / "backend")},
        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0,
    )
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
        if "--browser" in sys.argv:
            subprocess.run(
                ["npm.cmd" if os.name == "nt" else "npm", "run", "e2e"],
                cwd=ROOT / "frontend",
                check=True,
                timeout=90,
            )
    finally:
        # Uvicorn owns only this child. A forced child stop is bounded and explicit.
        process.terminate()
        process.wait(timeout=10)
        print("PASS: owned child stopped and reaped")


if __name__ == "__main__":
    main()
