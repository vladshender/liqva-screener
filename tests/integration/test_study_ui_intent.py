"""A lost HTTP response cannot create a second job when the frozen intent is replayed."""

import json

from tests.integration.test_api import login
from tests.integration.test_study_jobs import BASE, body, client_at, finished


def test_uncertain_browser_intent_replay_after_reload(tmp_path, monkeypatch):
    frozen = json.dumps(body(), sort_keys=True)
    key = "00000000-0000-4000-8000-000000000001"
    with client_at(tmp_path, monkeypatch) as (client, service):
        headers = {**login(client), "Idempotency-Key": key}
        # Transport loses the response after the secured server accepted the POST.
        accepted = client.post(BASE + "/jobs", headers=headers, json=json.loads(frozen))
        assert accepted.status_code == 202
        first_id = accepted.json()["data"]["job_id"]
        assert finished(service, first_id)["state"] == "succeeded"
    with client_at(tmp_path, monkeypatch, qualified=False) as (client, service):
        replay = client.post(
            BASE + "/jobs",
            headers={**login(client), "Idempotency-Key": key},
            json=json.loads(frozen),
        )
        assert replay.status_code == 202
        assert replay.json()["data"]["job_id"] == first_id
        assert service.thread is None
        assert len(client.get(BASE + "/history").json()["data"]) == 1
