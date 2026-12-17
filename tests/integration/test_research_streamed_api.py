"""Offline native/HTTP boundary tests using an isolated trust anchor and real worker."""

from dataclasses import replace
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
from threading import Event

from pytest import MonkeyPatch

from liqva import source_evidence
from liqva.storage import canonical
from liqva.study_history import StudyHistory, example_provenance, prepare_streamed_fixture
from liqva.study_job_contract import MAX_NATIVE_BARS
from scripts.event_study_example import example_result
from tests.integration.test_crypto_ingest import row
from tests.integration.test_source_evidence import client, fixture
from tests.integration.test_study_jobs import MINUTE, START

BASE = "/api/v2/research/streamed"
LEGACY = "/api/v2/research"


def test_native_streamed_http_in_isolated_checkout(tmp_path):
    # Both processes must read the same proof card and source bundle. Give this
    # test its own package tree rather than altering the actual shipped trust anchor.
    root = Path(__file__).resolve().parents[2]
    checkout = tmp_path / "src"
    shutil.copytree(
        root / "backend", checkout / "backend", ignore=shutil.ignore_patterns("__pycache__")
    )
    for name in ("requirements.lock", "pyproject.toml"):
        shutil.copyfile(root / name, checkout / name)
    (checkout / "scripts").mkdir()
    shutil.copyfile(
        root / "scripts/event_study_example.py", checkout / "scripts/event_study_example.py"
    )
    env = {**os.environ, "PYTHONPATH": os.pathsep.join(map(str, (checkout / "backend", root)))}
    result = subprocess.run(
        [sys.executable, "-B", "-P", __file__, str(tmp_path)],
        cwd=checkout,
        env=env,
        capture_output=True,
        text=True,
        timeout=90,
    )
    assert result.returncode == 0, result.stdout + result.stderr


def read(http, url, **kwargs):
    response = http.get(url, **kwargs)
    assert response.status_code == 200, response.text
    return response.json()["data"]


def finish(jobs, http, identifier, state):
    jobs.thread.join(30)
    assert not jobs.thread.is_alive() and not jobs.store.heavy.locked()
    assert jobs.child.poll() is not None
    job = read(http, BASE + "/jobs/" + identifier)
    assert job["state"] == state and job["mode"] == "native", job
    return job


def scenario(tmp, patch):
    owner, market, request, card, _, _ = fixture(
        tmp,
        patch,
        rows=[
            row(event_id=str(i), price=str(100 + i % 2), qty="1", offset=i * 60_000 + 1)
            for i in range(120)
        ],
    )
    request["end_us"] = str(START + 120 * MINUTE)
    card["span"]["end_us"] = request["end_us"]
    path = Path(source_evidence.__file__).with_name("source-qualification-v1.json")
    resolver = path.with_name("source_evidence.py")

    def card_bytes():
        return canonical(card).encode()

    def anchor(previous):
        raw = card_bytes()
        current = hashlib.sha256(raw).hexdigest()
        shipped = resolver.read_text()
        resolver.write_text(shipped.replace(previous, current))
        path.write_bytes(raw)
        patch.setattr(source_evidence, "_CARD", path)
        patch.setattr(source_evidence, "_CARD_SHA256", current)

    original_anchor = hashlib.sha256(path.read_bytes()).hexdigest()
    patch.setattr(source_evidence, "_CARD", path)
    with client(owner, market) as (http, jobs, headers):
        legacy_row = StudyHistory(jobs.store).save(example_result(), example_provenance())
        staged = prepare_streamed_fixture(tmp / "fixture", size=16)
        synthetic = StudyHistory(jobs.store).save_streamed_fixture(staged)
        preflight = BASE + "/preflight"
        post_job = BASE + "/jobs"
        locked = {**headers, "Idempotency-Key": "native"}
        assert not http.post(preflight, json=request, headers=headers).json()["data"]["available"]
        assert (
            http.post(preflight, json=request, headers={"Origin": headers["Origin"]}).status_code
            == 403
        )
        assert http.post(post_job, json={"size": 16, "batch": 8}, headers=locked).status_code == 422
        oversized = request | {"end_us": str(START + (MAX_NATIVE_BARS + 1) * MINUTE)}
        assert http.post(preflight, json=oversized, headers=headers).status_code == 422
        anchor(original_anchor)
        assert (
            http.post(preflight, json=request, headers=headers).json()["data"]["reason"]
            == "native_provider_source_required"
        )

        # Only this disposable copy simulates an accepted provider proof with generated rows.
        card["witness"] = "provider-source"
        anchor(source_evidence._CARD_SHA256)
        proof = http.post(preflight, json=request, headers=headers).json()["data"]
        assert proof["available"], proof
        bad = request | {"manifest_sha256": "0" * 64}
        assert http.post(preflight, json=bad, headers=headers).status_code == 409
        stale = request | {"quality_sha256": "0" * 64}
        assert not http.post(preflight, json=stale, headers=headers).json()["data"]["available"]
        assert http.post(post_job, json=stale, headers=locked).status_code == 409
        assert http.post(post_job, json=request, headers=locked).status_code == 409
        request["quality_sha256"] = proof["quality_sha256"]
        with MonkeyPatch.context() as limits:
            limits.setattr(jobs.store, "limits", replace(jobs.store.limits, spill_bytes=1))
            response = http.post(post_job, json=request, headers=locked)
            assert response.status_code == 409 and "disk_capacity" in response.text

        ready, resume = Event(), Event()

        def at_worker(point):
            if point == "child_started":
                ready.set()
                assert resume.wait(10)

        jobs.hook = at_worker
        cancel_headers = {**headers, "Idempotency-Key": "cancel"}
        response = http.post(post_job, json=request, headers=cancel_headers)
        assert response.status_code == 202, response.text
        identifier = response.json()["data"]["job_id"]
        try:
            assert ready.wait(20)
            assert http.post(preflight, json=request, headers=headers).status_code == 409
            stopped = http.post(post_job + "/" + identifier + "/cancel", json={}, headers=headers)
            assert stopped.json()["data"]["state"] == "cancel_requested"
        finally:
            resume.set()
        assert finish(jobs, http, identifier, "cancelled")["run_id"] is None
        trusted = source_evidence._CARD_SHA256

        def invalidate_proof(point):
            if point == "child_exited":
                patch.setattr(source_evidence, "_CARD_SHA256", "0" * 64)

        jobs.hook = invalidate_proof
        drift = http.post(post_job, json=request, headers={**headers, "Idempotency-Key": "drift"})
        assert drift.status_code == 202, drift.text
        drift_job = finish(jobs, http, drift.json()["data"]["job_id"], "failed")
        assert drift_job["run_id"] is None and drift_job["error_code"] == "study_evidence_changed"
        patch.setattr(source_evidence, "_CARD_SHA256", trusted)
        jobs.hook = lambda _: None
        response = http.post(post_job, json=request, headers=locked)
        assert response.status_code == 202, response.text
        identifier = response.json()["data"]["job_id"]
        terminal = finish(jobs, http, identifier, "succeeded")
        path = BASE + "/history/" + terminal["run_id"]
        outcomes = path + "/outcomes"
        detail = read(http, path)
        assert (
            detail["record"]["mode"] == "native" and detail["protocol_id"] == proof["protocol_id"]
        )
        assert detail["outcome_count"] > 100 and "parquet" not in canonical(detail)
        page = read(http, outcomes)
        assert len(page["rows"]) == 100 and page["content_bytes"] <= 256 * 1024
        assert page["content_bytes"] == sum(
            len(canonical(row).encode()) + 1 for row in page["rows"]
        )
        assert read(http, outcomes, params={"cursor": page["next_cursor"]})["offset"] == 100
        assert http.get(outcomes, params={"limit": 101}).status_code == 422
        foreign = BASE + f"/history/{synthetic['id']}"
        assert read(http, foreign)["record"]["mode"] == "synthetic"
        assert (
            http.get(foreign + "/outcomes", params={"cursor": page["next_cursor"]}).status_code
            == 400
        )
        assert (
            read(http, LEGACY + "/history/" + legacy_row["id"])["output"]
            == example_result().payload()
        )
        assert http.get(LEGACY + "/history/" + terminal["run_id"]).status_code == 404
        assert http.get(LEGACY + "/jobs/" + identifier).status_code == 404
        assert (
            http.post(post_job, json=request | {"side": "low"}, headers=locked).status_code == 409
        )

    with client(owner, None) as (http, _, headers):
        assert read(http, path) == detail
        assert read(http, outcomes) == page
        assert (
            http.post(
                post_job, json=request, headers={**headers, "Idempotency-Key": "native"}
            ).json()["data"]
            == terminal
        )
        modes = {run["mode"] for run in read(http, BASE + "/history")["runs"]}
        assert modes == {"native", "synthetic"}
        assert (
            http.post(preflight, json=request, headers=headers).json()["data"]["reason"]
            == "native_store_unconfigured"
        )


if __name__ == "__main__":
    with MonkeyPatch.context() as patch:
        scenario(Path(sys.argv[1]), patch)
