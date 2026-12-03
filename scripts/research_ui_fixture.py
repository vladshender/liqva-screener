"""Capture tests-only HTTP read fixtures from an isolated synthetic saved result."""

import json
from pathlib import Path
import sys
import tempfile

from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.event_study_example import example_result  # noqa: E402
from liqva.api import ORIGIN, create_app  # noqa: E402
from liqva.study_history import StudyHistory, example_provenance  # noqa: E402


def capture() -> dict:
    with tempfile.TemporaryDirectory(prefix="liqva-research-ui-") as scratch:
        token = "synthetic-test-only-bootstrap-token"
        app = create_app(Path(scratch) / "owner", [], token)
        with TestClient(app, base_url=ORIGIN) as client:
            response = client.post(
                "/api/v1/session/bootstrap",
                headers={"Origin": ORIGIN},
                json={"startup_token": token},
            )
            assert response.status_code == 200
            empty = client.get("/api/v2/research/history").json()
            history = StudyHistory(app.state.store)
            parent = history.save(example_result(), example_provenance())
            child = history.save(example_result(), example_provenance(), parent_run_id=parent["id"])
            paths = {
                "availability": "/availability",
                "history": "/history",
                "parent": "/history/" + parent["id"],
                "child": "/history/" + child["id"],
            }
            result = {"emptyHistory": empty}
            for name, path in paths.items():
                response = client.get("/api/v2/research" + path)
                assert response.status_code == 200, response.text
                result[name] = response.json()
            return result


if __name__ == "__main__":
    target = Path(__file__).resolve().parents[1] / "frontend/src/api/research.fixture.json"
    target.write_text(json.dumps(capture(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
