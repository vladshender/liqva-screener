"""Tiny synthetic source/card through the real resolver/SDK/HTTP/worker/backup.

Only the internal shipped-card location/trust anchor is replaced for tests.
No real market study, no _inspect/reader/prepare availability injection.
"""

from contextlib import contextmanager
from datetime import date
import hashlib
import json
from pathlib import Path
from uuid import uuid4

from fastapi.testclient import TestClient
import pytest

from liqva import backup, source_evidence as evidence
from liqva.api import ORIGIN, create_app
from liqva.crypto_ingest import day_us, ingest, verify
from liqva.dataset_pins import create_owned
from liqva.domain.completed_bars import BarRequest, NATIVE_QUALITY
from liqva.domain.v2 import TimeRange
from liqva.sdk import open_reader
from liqva.storage import Store, canonical
from liqva.study_history import StudyHistory, show
from liqva.study_job_contract import StudyRequest
from tests.integration.test_api import TOKEN, login
from tests.integration.test_crypto_ingest import row, source
from tests.integration.test_study_jobs import body, finished, MINUTE, START


def test_shipped_portable_card_has_stable_cross_platform_acceptance_binding():
    raw = evidence._CARD.read_bytes()
    assert b"\r" not in raw  # .gitattributes LF must preserve the trusted digest on CI.
    assert hashlib.sha256(raw).hexdigest() == evidence._CARD_SHA256
    card = json.loads(raw)
    assert card["witness"] == "provider-source"
    assert (
        card["receipt_sha256"] == "00a09cd7fdc404ce4e4170cd01fbb687f9f1c9263bb3738a0e0292a2cbb5a906"
    )
    assert card["binding"]["revision_id"] == "45a6f41b-044e-4c4c-9141-1f9d5582ecc8"
    assert card["source"]["period"] == "2018-07-21"
    assert card["source"]["timestamp_unit"] == "ms"
    assert card["reconciliation"]["decoded"] == 153573


def fixture(tmp, monkeypatch, *, rows=None, day="2025-01-01"):
    start = day_us(date.fromisoformat(day))
    market, owner = tmp / "native", tmp / "owner"
    store = Store(owner)
    store.close()
    item = source(
        tmp,
        rows
        if rows is not None
        else [
            row(day, event_id=str(i), price=str(p), qty="1", offset=i * 60000 + 1)
            for i, p in enumerate((100, 120, 100, 110, 100, 90, 90))
        ],
        period=day,
    )
    outcome = ingest(item, market)
    manifest = verify(market, outcome["series_id"], outcome["revision_id"])
    create_owned(market, outcome["series_id"], outcome["revision_id"])
    card = {
        "version": "accepted-source-qualification-v1",
        "rule": evidence.PROFILE,
        "witness": "synthetic-fixture",
        "acceptance": {"decision": "PASS_OBJECT_ONLY"},
        "binding": {
            k: manifest[k]
            for k in ("series_id", "revision_id", "identity", "partitions", "sources")
        },
        "span": {"start_us": str(start), "end_us": str(start + 10 * MINUTE)},
        "overrides": [],
        "limitations": ["SYNTHETIC TEST ONLY; no provider qualification"],
    }
    card["binding"]["manifest_sha256"] = hashlib.sha256(canonical(manifest).encode()).hexdigest()
    path = tmp / "synthetic-proof.json"

    def register(value=card):
        raw = canonical(value).encode()
        path.write_bytes(raw)
        monkeypatch.setattr(evidence, "_CARD", path)
        monkeypatch.setattr(evidence, "_CARD_SHA256", hashlib.sha256(raw).hexdigest())

    register()
    request = body() | {
        k: card["binding"][k] for k in ("series_id", "revision_id", "manifest_sha256")
    }
    return owner, market, request, card, path, register


@contextmanager
def client(owner, market):
    app = create_app(owner, [], TOKEN, native_metadata_root=market)
    with TestClient(app, base_url=ORIGIN) as http:
        yield http, app.state.study_jobs, login(http)


def test_real_resolver_sdk_exact_empty_scope_and_features(tmp_path, monkeypatch):
    own, root, request, card, path, register = fixture(tmp_path, monkeypatch)
    bounds = TimeRange(START, START + 10 * MINUTE)
    with open_reader(root, owner_root=own) as reader:
        ref = reader.dataset_ref(series_id=request["series_id"], revision_id=request["revision_id"])
        original = ref.provenance_json
        stream = reader.iter_bars(
            ref, BarRequest(bounds, 60, bounds.end_us, START, "none"), quality_policy=NATIVE_QUALITY
        )
        bars = [b for batch in stream for b in batch]
        assert stream.status == "complete" and len(bars) == 10
        assert [b.bar.close for b in bars[:7]] == [100, 120, 100, 110, 100, 90, 90]
        assert all(
            b.bar.coverage == "complete" and b.bar.aggregate_event_count == 0 for b in bars[7:]
        )
        assert stream.quality.profile_id == evidence.PROFILE
        assert ref.provenance_json == original and json.loads(original)["coverage"] == "unknown"
        derived = json.loads(stream.effective_ref.provenance_json)["source_qualification"]
        assert derived["record"]["witness"] == "synthetic-fixture"
    from liqva.domain.features import SwingSpec

    with open_reader(root, owner_root=own) as reader:
        ref = reader.dataset_ref(series_id=request["series_id"], revision_id=request["revision_id"])
        stream = reader.iter_swings(
            ref,
            BarRequest(bounds, 60, bounds.end_us, START, "none"),
            SwingSpec(60, 1, 1, "high"),
            quality_policy=NATIVE_QUALITY,
        )
        outputs = [v for batch in stream for v in batch]
        assert any(v.value == 120 for v in outputs) and stream.status == "complete"
    # Source-covered prefix with no observed records is zero only inside the proof.
    with client(own, root) as (http, jobs, headers):
        assert not http.get("/api/v2/research/availability").json()["data"]["available"]
        bad = request | {"end_us": str(START + 11 * MINUTE)}
        assert not http.post("/api/v2/research/preflight", json=bad, headers=headers).json()[
            "data"
        ]["available"]


@pytest.mark.parametrize(
    "fault", ["missing", "tamper", "revision", "hash", "identity", "unknown", "excluded", "gap"]
)
def test_missing_wrong_scoped_proof_never_spawns(tmp_path, monkeypatch, fault):
    own, root, request, card, path, register = fixture(tmp_path, monkeypatch)
    if fault == "missing":
        path.unlink()
    elif fault == "tamper":
        path.write_bytes(path.read_bytes() + b" ")
    elif fault in ("revision", "hash", "identity"):
        if fault == "revision":
            card["binding"]["revision_id"] = str(uuid4())
        elif fault == "hash":
            card["binding"]["manifest_sha256"] = "a" * 64
        else:
            card["binding"]["identity"] = {}
        register()
    elif fault == "gap":
        card["span"]["start_us"] = str(START + MINUTE)
        register()
    else:
        card["overrides"] = [
            {"start_us": str(START + MINUTE), "end_us": str(START + 2 * MINUTE), "coverage": fault}
        ]
        register()
    with client(own, root) as (http, service, headers):
        monkeypatch.setattr(service, "spawn", lambda *_: pytest.fail("must not spawn"))
        assert not http.post("/api/v2/research/preflight", json=request, headers=headers).json()[
            "data"
        ]["available"]
        assert (
            http.post(
                "/api/v2/research/jobs",
                json=request,
                headers=headers | {"Idempotency-Key": str(uuid4())},
            ).status_code
            == 409
        )
        assert service.thread is None


def test_positive_http_frozen_proof_retry_history_and_A_restore(tmp_path, monkeypatch):
    own, root, request, card, path, register = fixture(tmp_path, monkeypatch)
    with client(own, root) as (http, service, headers):
        preflight = http.post("/api/v2/research/preflight", json=request, headers=headers)
        permit = preflight.json()["data"]
        assert permit["available"] and permit["quality_scope"] == "published-source-complete"
        frozen = request | {"quality_sha256": permit["quality_sha256"]}
        assert (
            http.post(
                "/api/v2/research/jobs",
                json=request,
                headers=headers | {"Idempotency-Key": "missing-proof-key"},
            ).status_code
            == 409
        )
        key = str(uuid4())
        response = http.post(
            "/api/v2/research/jobs", json=frozen, headers=headers | {"Idempotency-Key": key}
        )
        assert response.status_code == 202, response.text
        job = finished(service, response.json()["data"]["job_id"])
        assert job["state"] == "succeeded", job
        result = StudyHistory(service.store).show(job["run_id"])
        retained = result["output"]["protocol"]["series"]["bars"]["dataset"]["provenance_json"]
        stable = json.loads(retained)["source_qualification"]
        assert "quality_sha256" not in stable and "range" not in stable
        assert stable["record_sha256"] == evidence._CARD_SHA256
        assert result["output"]["protocol"]["range"] == {
            "start_us": frozen["start_us"],
            "end_us": frozen["end_us"],
        }
        with service.store.db() as db:
            saved = json.loads(
                db.execute(
                    "SELECT body_json FROM study_jobs WHERE id=?", [job["job_id"]]
                ).fetchone()[0]
            )
        assert saved == frozen  # Query hash persists separately from stable series identity.
        assert result["manifest"]["provenance"]["synthetic"] is True
        path.unlink()
        replay = http.post(
            "/api/v2/research/jobs", json=frozen, headers=headers | {"Idempotency-Key": key}
        )
        assert replay.status_code == 202 and replay.json()["data"]["job_id"] == job["job_id"]
        assert (
            http.post(
                "/api/v2/research/jobs",
                json=frozen | {"quality_sha256": "f" * 64},
                headers=headers | {"Idempotency-Key": key},
            ).status_code
            == 409
        )
        # Emit actual secured backend responses for the strict client fixture test.
        fixture_wire = {
            "label": "SYNTHETIC TEST ONLY / actual resolver + worker responses",
            "body": request,
            "frozen_body": frozen,
            "preflight": preflight.json(),
            "native_manifest": verify(root, request["series_id"], request["revision_id"]),
            "accepted_job": response.json(),
            "terminal_job": {"meta": preflight.json()["meta"], "data": job},
            "result": http.get("/api/v2/research/history/" + job["run_id"]).json(),
        }
        if output := __import__("os").environ.get("NQ_CLIENT_FIXTURE"):
            Path(output).write_text(
                json.dumps(fixture_wire, indent=2), encoding="utf-8", newline="\n"
            )
    register()  # Valid proof is present; absent market bytes alone must block rerun.
    repo, restored = tmp_path / "backup", tmp_path / "restore"
    snapshot = backup.create(own, root, repo, scope="application")
    backup.restore(repo, snapshot["snapshot_id"], restored)
    assert show(restored / "owner", job["run_id"])["output"] == result["output"]
    with client(restored / "owner", restored / "market") as (http, service, headers):
        assert not http.post("/api/v2/research/preflight", json=frozen, headers=headers).json()[
            "data"
        ]["available"]
        assert service.thread is None


@pytest.mark.parametrize("when", ["before-start", "preparing", "prepared"])
def test_evidence_drift_never_spawns(tmp_path, monkeypatch, when):
    own, root, request, card, path, register = fixture(tmp_path, monkeypatch)
    with client(own, root) as (http, service, headers):
        permit = http.post("/api/v2/research/preflight", json=request, headers=headers).json()[
            "data"
        ]
        frozen = request | {"quality_sha256": permit["quality_sha256"]}
        spawns = []

        def forbidden(*_):
            spawns.append(True)
            raise AssertionError("drift must not attempt spawn")

        monkeypatch.setattr(service, "spawn", forbidden)
        if when == "before-start":
            path.unlink()
        else:
            service.hook = lambda stage: path.unlink() if stage == when else None
        response = http.post(
            "/api/v2/research/jobs",
            json=frozen,
            headers=headers | {"Idempotency-Key": str(uuid4())},
        )
        if when == "before-start":
            assert response.status_code == 409
        else:
            result = finished(service, response.json()["data"]["job_id"])
            assert result["state"] == "failed", result
        assert service.child is None
        assert spawns == []


def test_sdk_proof_drift_fails_before_scan_completion(tmp_path, monkeypatch):
    own, root, request, card, path, register = fixture(tmp_path, monkeypatch)
    bounds = TimeRange(START, START + 7 * MINUTE)
    with open_reader(root, owner_root=own) as reader:
        ref = reader.dataset_ref(series_id=request["series_id"], revision_id=request["revision_id"])
        stream = reader.iter_bars(
            ref,
            BarRequest(bounds, 60, bounds.end_us, START, "none"),
            quality_policy=NATIVE_QUALITY,
            batch_rows=1,
        )
        assert next(stream)
        path.unlink()
        with pytest.raises(ValueError, match="bar_evidence_changed"):
            list(stream)
        assert stream.status == "failed"


def test_changed_active_revision_preserves_exact_qualified_selection(tmp_path, monkeypatch):
    own, root, request, card, path, register = fixture(tmp_path, monkeypatch)
    new = ingest(
        source(tmp_path, [row("2025-01-02", event_id="20")], period="2025-01-02", name="later"),
        root,
    )
    with client(own, root) as (http, service, headers):
        selected = http.post("/api/v2/research/preflight", json=request, headers=headers).json()[
            "data"
        ]
        assert selected["available"] and selected["revision_id"] == request["revision_id"]
        latest = verify(root, request["series_id"], new["revision_id"])
        changed = request | {
            "revision_id": new["revision_id"],
            "manifest_sha256": hashlib.sha256(canonical(latest).encode()).hexdigest(),
        }
        assert not http.post("/api/v2/research/preflight", json=changed, headers=headers).json()[
            "data"
        ]["available"]


@pytest.mark.parametrize("coverage", ["unknown", "excluded"])
def test_declarations_only_block_their_own_scope(tmp_path, monkeypatch, coverage):
    own, root, request, card, path, register = fixture(tmp_path, monkeypatch)
    card["overrides"] = [
        {"start_us": str(START + MINUTE), "end_us": str(START + 2 * MINUTE), "coverage": coverage}
    ]
    register()
    clipped = request | {"start_us": str(START + 3 * MINUTE), "controls_us": []}
    with client(own, root) as (http, service, headers):
        assert http.post("/api/v2/research/preflight", json=clipped, headers=headers).json()[
            "data"
        ]["available"]


@pytest.mark.parametrize("failure", ["corrupt-artifact", "row-cap", "byte-cap"])
def test_integrity_and_resource_admission_still_block(tmp_path, monkeypatch, failure):
    own, root, request, card, path, register = fixture(tmp_path, monkeypatch)
    if failure == "corrupt-artifact":
        artifact = root / next(iter(card["binding"]["partitions"].values()))["path"]
        raw = artifact.read_bytes()
        artifact.write_bytes(bytes([raw[0] ^ 1]) + raw[1:])
    else:
        monkeypatch.setattr(evidence, "MAX_ROWS" if failure == "row-cap" else "MAX_BYTES", 1)
    with client(own, root) as (http, service, headers):
        monkeypatch.setattr(service, "spawn", lambda *_: pytest.fail("must not spawn"))
        assert not http.post("/api/v2/research/preflight", json=request, headers=headers).json()[
            "data"
        ]["available"]
        assert service.thread is None


def test_old_body_serialization_unchanged():
    original = body()
    assert StudyRequest(**original).model_dump(exclude_unset=True) == original
