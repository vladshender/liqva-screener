"""NQ02B-F01: actual qualified SDK prefixes, never an availability/reader stub."""

from dataclasses import replace
import hashlib
import json

import pytest

from liqva.crypto_ingest import ingest, verify
from liqva.domain.asof import AsOfCursor
from liqva.domain.completed_bars import BarRequest, NATIVE_QUALITY
from liqva.domain.features import BarRecord, BarSeriesRef, SwingSpec
from liqva.domain.v2 import TimeRange
from liqva.sdk import open_reader
from liqva.storage import canonical
from tests.integration.test_crypto_ingest import row, source
from tests.integration.test_source_evidence import client, fixture
from tests.integration.test_study_jobs import START, MINUTE


def query(end=7, cutoff=10):
    return BarRequest(
        TimeRange(START, START + end * MINUTE), 60, START + cutoff * MINUTE, START, "none"
    )


def bars(owner, market, body, request):
    with open_reader(market, owner_root=owner) as reader:
        ref = reader.dataset_ref(series_id=body["series_id"], revision_id=body["revision_id"])
        proof = reader.source_evidence(ref, request.scan_range)
        stream = reader.iter_bars(ref, request, quality_policy=NATIVE_QUALITY, batch_rows=1)
        series = BarSeriesRef.from_request(stream.effective_ref, request, stream.quality)
        values = [v for batch in stream for v in batch]
        assert stream.status == "complete"
        return ref, series, values, proof, json.loads(stream.provenance_json)


def features(owner, market, body, request):
    with open_reader(market, owner_root=owner) as reader:
        ref = reader.dataset_ref(series_id=body["series_id"], revision_id=body["revision_id"])
        stream = reader.iter_swings(
            ref, request, SwingSpec(60, 1, 1, "high"), quality_policy=NATIVE_QUALITY, batch_rows=1
        )
        values = [v for batch in stream for v in batch]
        assert stream.status == stream.input.status == "complete"
        return stream.series, values


@pytest.mark.parametrize(
    "short,long",
    [(query(cutoff=3), query(cutoff=5)), (query(end=5), query(end=7))],
    ids=["cutoff-only", "range-end-only"],
)
def test_qualified_shared_prefix_has_stable_series_cvd_and_asof(tmp_path, monkeypatch, short, long):
    owner, market, body, _, _, _ = fixture(tmp_path, monkeypatch)
    raw_a, series_a, a, proof_a, provenance_a = bars(owner, market, body, short)
    raw_b, series_b, b, proof_b, provenance_b = bars(owner, market, body, long)
    assert raw_a == raw_b
    assert series_a == series_b  # RED on db0340e: range leaked through effective DatasetRef.
    assert a == b[: len(a)]  # Exact OHLC/qty/quality/available_at/CVD and segment IDs.
    assert [v.cvd_base for v in a] == list(range(1, len(a) + 1))
    assert a[0].bar.close == 100 and a[0].segment_id is not None
    match = AsOfCursor([BarRecord(series_a, v) for v in a], series_b, max_age_us=MINUTE).lookup(
        a[-1].algorithm_available_at_us
    )
    assert match.record == BarRecord(series_a, a[-1])
    assert proof_a.quality_sha256 != proof_b.quality_sha256  # Query admission remains distinct.
    assert provenance_a["request"] != provenance_b["request"]
    assert provenance_a["source_admission"] == proof_a.admission_payload()
    assert provenance_b["source_admission"] == proof_b.admission_payload()
    stable = json.loads(series_a.dataset.provenance_json)["source_qualification"]
    assert "range" not in stable and "quality_sha256" not in stable

    feature_a, results_a = features(owner, market, body, short)
    feature_b, results_b = features(owner, market, body, long)
    assert feature_a == feature_b
    cutoff = short.end_us
    confirmed_a = [
        v for v in results_a if v.available_at_us is not None and v.available_at_us <= cutoff
    ]
    confirmed_b = [
        v for v in results_b if v.available_at_us is not None and v.available_at_us <= cutoff
    ]
    assert confirmed_a == confirmed_b and any(v.value == 120 for v in confirmed_a)
    feature_match = AsOfCursor(confirmed_a, feature_b, max_age_us=MINUTE).lookup(START + 3 * MINUTE)
    assert feature_match.record is not None and feature_match.record.value == 120


@pytest.mark.parametrize("difference", ["proof", "quality", "revision", "anchor", "timeframe"])
def test_real_different_series_still_reject_foreign_prefix(tmp_path, monkeypatch, difference):
    owner, market, body, card, _, register = fixture(tmp_path, monkeypatch)
    request = query()
    _, original, values, _, _ = bars(owner, market, body, request)
    if difference == "proof":
        card["limitations"].append("Distinct synthetic proof revision")
        register()
    elif difference == "quality":
        card["overrides"] = [
            {
                "start_us": str(START + MINUTE),
                "end_us": str(START + 2 * MINUTE),
                "coverage": "unknown",
            }
        ]
        register()
    elif difference == "revision":
        new = ingest(
            source(
                tmp_path,
                [row("2025-01-02", event_id="20")],
                period="2025-01-02",
                name="next-revision",
            ),
            market,
        )
        manifest = verify(market, body["series_id"], new["revision_id"])
        card["binding"] = {
            k: manifest[k]
            for k in ("series_id", "revision_id", "identity", "partitions", "sources")
        }
        card["binding"]["manifest_sha256"] = hashlib.sha256(
            canonical(manifest).encode()
        ).hexdigest()
        register()
        body = body | {"revision_id": new["revision_id"]}
    elif difference == "anchor":
        request = replace(request, anchor_us=START - MINUTE)
    else:
        request = replace(request, timeframe_s=300)
    _, other, _, _, _ = bars(owner, market, body, request)
    assert original != other
    with pytest.raises(ValueError, match="asof_input_ref_mismatch"):
        AsOfCursor([BarRecord(original, values[0])], other, max_age_us=MINUTE).lookup(
            START + MINUTE
        )


@pytest.mark.parametrize(
    "changed",
    [{"start_us": str(START + MINUTE)}, {"end_us": str(START + 6 * MINUTE)}],
    ids=["changed-start", "changed-end"],
)
def test_frozen_query_hash_cannot_admit_another_range(tmp_path, monkeypatch, changed):
    owner, market, body, _, _, _ = fixture(tmp_path, monkeypatch)
    body = body | {"controls_us": []}
    with client(owner, market) as (http, service, headers):
        permit = http.post("/api/v2/research/preflight", json=body, headers=headers).json()["data"]
        assert permit["available"]
        altered = body | {"quality_sha256": permit["quality_sha256"]} | changed
        negative = http.post("/api/v2/research/preflight", json=altered, headers=headers)
        assert negative.json()["data"]["reason"] == "native_evidence_changed"
        response = http.post(
            "/api/v2/research/jobs",
            json=altered,
            headers=headers | {"Idempotency-Key": "frozen-range"},
        )
        assert response.status_code == 409
        assert service.thread is None and service.child is None
        with service.store.db() as db:
            assert db.execute("SELECT count(*) FROM study_jobs").fetchone()[0] == 0
