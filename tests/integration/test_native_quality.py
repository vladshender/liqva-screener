"""Tiny independent diagnostics oracles, read-only snapshots and actual close barriers."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
import hashlib
import json
import subprocess
import sys
from threading import Event
from uuid import uuid4

import pytest

from liqva import native_quality as nq, sdk
from liqva.crypto_ingest import Control, ingest, writer_root
from liqva.dataset_pins import create_owned, manifest_for, metadata, resolve
from liqva.domain.v2 import DAY_US, MarketType, TimeRange
from liqva.ownership import owner
from liqva.storage import Store, canonical
from tests.integration.test_crypto_ingest import row, source
from tests.integration.test_dataset_pins import replace_manifest, seeded

START = 1735689600000000


def request(root, pin, bounds=None):
    _, manifest = resolve(root, pin["pin_id"])
    return nq.DiagnosticRequest(
        pin["series_id"],
        pin["revision_id"],
        hashlib.sha256(canonical(manifest).encode()).hexdigest(),
        bounds or TimeRange(START, START + DAY_US),
    )


def snapshot_files(root):
    return {
        str(p.relative_to(root)): p.read_bytes()
        for p in root.rglob("*")
        if p.is_file() and p.name != "writer.lock"
    }


@pytest.mark.parametrize("symbol", ["BTCUSDT", "ETHUSDT", "SOLUSDT"])
@pytest.mark.parametrize("market", [MarketType.SPOT, MarketType.PERP])
def test_exact_scope_facts_repeatability_and_read_only(tmp_path, symbol, market):
    item = source(
        tmp_path,
        [row(event_id="3", offset=8, market=market), row(event_id="2", market=market)],
        symbol=symbol,
        market=market,
    )
    root = tmp_path / "v2"
    rev = ingest(item, root)["revision_id"]
    pin = create_owned(root, item.series.id, rev)
    # New active revision and pin must not affect the explicitly requested old one.
    new = ingest(
        source(
            tmp_path,
            [row("2025-01-02", event_id="4", market=market)],
            symbol=symbol,
            market=market,
            period="2025-01-02",
            name="new",
        ),
        root,
    )
    create_owned(root, item.series.id, new["revision_id"])
    body = request(root, pin)
    store = Store(tmp_path / "owner")
    try:
        before = snapshot_files(tmp_path)
        with metadata(root) as db:
            logical = tuple(db.iterdump())
        reports = [nq.diagnose(root, body, store=store, batch_rows=b) for b in (1, 2, 4096)]
        assert reports[0] == reports[1] == reports[2]
        result = reports[0]
        assert result["request"] == body.payload()
        assert result["resolved"]["identity"] == item.series.payload()
        assert result["resolved"]["dataset_ref"]["instrument_id"] == item.series.instrument.id
        assert result["facts"] == {
            "observed_rows": "2",
            "min_time_us": "1735689600007000",
            "max_time_us": "1735689600008000",
            "selected_days": ["2025-01-01"],
            "unobserved_days": [],
            "selected_artifact_bytes": str(
                (root / ("revision-" + rev) / "2025-01-01.parquet").stat().st_size
            ),
        }
        assert result["scan_status"] == "complete"
        assert set(result["checks"].values()) == {"passed"}
        assert result["integrity"]["status"] == "passed"
        assert result["coverage"]["state"] == "unknown"
        assert result["research_eligibility"]["status"] == "unavailable"
        assert snapshot_files(tmp_path) == before
        with metadata(root) as db:
            assert tuple(db.iterdump()) == logical
    finally:
        store.close()


def test_missing_day_partial_boundaries_and_empty_not_zero(tmp_path):
    root, _, _, pin = seeded(tmp_path)
    body = request(root, pin, TimeRange(START + 7001, START + DAY_US + 1))
    result = nq.diagnose(root, body, owner_root=tmp_path / "owner")
    assert result["scan_status"] == "complete"
    assert result["facts"]["observed_rows"] == "0"  # observations, never market volume
    assert result["facts"]["min_time_us"] is None
    assert result["facts"]["max_time_us"] is None
    assert result["facts"]["unobserved_days"] == ["2025-01-02"]
    intervals = result["coverage"]["intervals"]
    assert [(i["day"], i["partial_day"], i["state"], i["reason"]) for i in intervals] == [
        ("2025-01-01", True, "unknown", "coverage_not_proven"),
        ("2025-01-02", True, "unknown", "unobserved_day_not_zero"),
    ]
    assert intervals[0]["start_us"] == "1735689600007001"
    assert intervals[1]["end_us"] == "1735776000000001"
    empty = nq.diagnose(
        root,
        replace(body, range=TimeRange(START + DAY_US, START + DAY_US + 1)),
        owner_root=tmp_path / "owner",
    )
    assert empty["integrity"]["status"] == "not_applicable"
    assert empty["coverage"]["state"] == "unknown"


@pytest.mark.parametrize("declared", ["excluded", "complete", "unsupported"])
def test_unsupported_quality_preserves_scoped_declaration_without_override(tmp_path, declared):
    root, _, rev, pin = seeded(tmp_path)

    def change(manifest):
        part = manifest["partitions"]["2025-01-01"]
        part["coverage"] = declared
        part["reasons"] = ["fixture-declaration-not-qualified"]

    replace_manifest(root, rev, change)
    # This is a deliberate unsupported manifest, not new production quality.
    with metadata(root) as db:
        manifest = manifest_for(db, pin["series_id"], rev)
    wire = canonical(manifest).encode()
    (root / ("revision-" + rev) / "manifest.json").write_bytes(wire)
    body = nq.DiagnosticRequest(
        pin["series_id"], rev, hashlib.sha256(wire).hexdigest(), TimeRange(START, START + DAY_US)
    )
    result = nq.diagnose(root, body, owner_root=tmp_path / "owner")
    assert result["error"] == "unsupported_sdk_provenance"
    assert result["scan_status"] == "failed" and result["facts"] is None
    interval = result["coverage"]["intervals"][0]
    assert interval["declared_coverage"] == declared
    assert interval["declared_reasons"] == ["fixture-declaration-not-qualified"]
    assert interval["state"] == "unknown"
    assert result["resolved"]["identity"]["instrument"]["symbol"] == "BTCUSDT"
    assert result["research_eligibility"]["status"] == "unavailable"
    if declared == "excluded":
        assert "declared_exclusion_not_qualified" in result["research_eligibility"]["reasons"]


@pytest.mark.parametrize("damage", ["hash", "manifest", "series", "revision"])
def test_failure_does_not_publish_facts_or_fallback(tmp_path, damage):
    root, _, _, pin = seeded(tmp_path)
    body = request(root, pin)
    if damage == "hash":
        next(root.glob("revision-*/*.parquet")).write_bytes(b"corrupt")
    elif damage == "manifest":
        body = replace(body, manifest_sha256="0" * 64)
    elif damage == "series":
        body = replace(body, series_id="s2_" + "0" * 64)
    else:
        body = replace(body, revision_id=str(uuid4()))
    result = nq.diagnose(root, body, owner_root=tmp_path / "owner")
    assert result["scan_status"] == "failed"
    assert result["facts"] is None and result["error"]
    assert result["request"] == body.payload()
    assert result["research_eligibility"]["status"] == "unavailable"
    if damage == "hash":
        assert result["error"] == "artifact_corrupt"
        assert result["integrity"]["status"] == "failed"
    if damage == "manifest":
        assert result["error"] == "diagnostic_manifest_mismatch"
        assert result["resolved"] is None


@pytest.mark.parametrize("start,end", [(START, START), (START + 1, START), (-1, START)])
def test_invalid_range_rejected(start, end):
    with pytest.raises(ValueError):
        nq.DiagnosticRequest("s", "r", "0" * 64, TimeRange(start, end))


def test_day_and_resource_bounds_admit_before_verification(tmp_path, monkeypatch):
    root, _, _, pin = seeded(tmp_path)
    body = request(root, pin)
    with pytest.raises(ValueError, match="diagnostic_day_limit"):
        replace(body, range=TimeRange(START, START + 31 * DAY_US + 1))
    verified = []
    monkeypatch.setattr(sdk, "verify_artifact", lambda *a: verified.append(True))
    for name, value, expected in [
        ("MAX_SELECTED_ROWS", 0, "diagnostic_selected_row_limit"),
        ("MAX_SELECTED_BYTES", 0, "diagnostic_selected_byte_limit"),
    ]:
        with monkeypatch.context() as context:
            context.setattr(nq, name, value)
            result = nq.diagnose(root, body, owner_root=tmp_path / "owner")
            assert result["error"] == expected and result["facts"] is None
    assert verified == []


def test_prunes_corrupt_unselected_day_and_unverified_empty_query(tmp_path):
    root, series, _, pin = seeded(tmp_path)
    latest = ingest(
        source(tmp_path, [row("2025-01-02", event_id="2")], period="2025-01-02", name="next"),
        root,
    )
    pin = create_owned(root, series, latest["revision_id"])
    _, manifest = resolve(root, pin["pin_id"])
    (root / manifest["partitions"]["2025-01-02"]["path"]).write_bytes(b"not-selected")
    result = nq.diagnose(root, request(root, pin), owner_root=tmp_path / "owner")
    assert result["scan_status"] == "complete"
    assert result["facts"]["selected_days"] == ["2025-01-01"]
    assert result["integrity"]["scope"] == "selected-artifacts-only"
    broader = nq.diagnose(
        root,
        request(root, pin, TimeRange(START, START + 2 * DAY_US)),
        owner_root=tmp_path / "owner",
    )
    assert broader["error"] == "artifact_corrupt" and broader["facts"] is None


def test_rejects_ref_changed_after_explicit_manifest_binding(tmp_path, monkeypatch):
    root, _, _, pin = seeded(tmp_path)
    body = request(root, pin)
    original = sdk.ResearchReader.dataset_ref

    def changed(reader, **kwargs):
        return replace(original(reader, **kwargs), manifest_sha256="0" * 64)

    monkeypatch.setattr(sdk.ResearchReader, "dataset_ref", changed)
    result = nq.diagnose(root, body, owner_root=tmp_path / "owner")
    assert result["error"] == "diagnostic_ref_mismatch" and result["facts"] is None
    assert result["checks"]["identity_manifest_binding"] == "failed"


def test_missing_quality_evidence_and_output_cap(tmp_path, monkeypatch):
    root, series, rev, pin = seeded(tmp_path)
    body = request(root, pin)
    with monkeypatch.context() as context:
        context.setattr(nq, "MAX_REPORT_BYTES", 4096)
        result = nq.diagnose(root, body, owner_root=tmp_path / "owner")
        assert result["error"] == "diagnostic_report_byte_limit"
        assert result["facts"] is None
        assert len(canonical(result).encode()) <= 4096
    replace_manifest(root, rev, lambda m: m["partitions"]["2025-01-01"].pop("reasons"))
    with metadata(root) as db:
        manifest = manifest_for(db, series, rev)
    wire = canonical(manifest).encode()
    (root / ("revision-" + rev) / "manifest.json").write_bytes(wire)
    result = nq.diagnose(
        root,
        replace(body, manifest_sha256=hashlib.sha256(wire).hexdigest()),
        owner_root=tmp_path / "owner",
    )
    assert result["error"] == "missing_or_unsupported_native_quality_reasons"
    assert result["facts"] is None and result["coverage"]["state"] == "unknown"


@pytest.mark.parametrize("action", ["complete", "cancel", "early"])
def test_actual_native_close_before_report_and_reservation_release(tmp_path, monkeypatch, action):
    root, _, _, pin = seeded(tmp_path)
    body = request(root, pin)
    store = Store(tmp_path / "owner")
    control = Control()
    entered, release = Event(), Event()
    connections = []
    connect, original_next = sdk.duckdb.connect, sdk.BatchStream.__next__

    class DelayedClose:
        def __init__(self, *a, **kw):
            self.native = connect(*a, **kw)
            connections.append(self.native)

        def __getattr__(self, key):
            return getattr(self.native, key)

        def close(self):
            entered.set()
            assert release.wait(10)
            self.native.close()

    seen = []

    def next_batch(stream):
        if seen:
            if action == "cancel":
                control.cancel()
            elif action == "early":
                stream.close()
        batch = original_next(stream)
        seen.append(True)
        return batch

    monkeypatch.setattr(sdk.duckdb, "connect", DelayedClose)
    monkeypatch.setattr(sdk.BatchStream, "__next__", next_batch)
    try:
        with ThreadPoolExecutor(1) as pool:
            future = pool.submit(nq.diagnose, root, body, store=store, control=control)
            try:
                assert entered.wait(10)
                assert not future.done()
                assert store.heavy.locked() and control.native is not None
                with pytest.raises(ValueError, match="capacity_busy"):
                    with sdk.open_reader(root, store=store):
                        pass
                with pytest.raises(ValueError, match="writer_busy"):
                    with writer_root(root):
                        pass
                with pytest.raises(ValueError, match="owned_by_app_or_headless"):
                    with owner(store.root):
                        pass
            finally:
                release.set()
            result = future.result(10)
        assert not store.heavy.locked() and control.native is None
        with pytest.raises(sdk.duckdb.ConnectionException):
            connections[0].execute("SELECT 1")
        with writer_root(root):
            pass
        assert (
            result["scan_status"]
            == {"complete": "complete", "cancel": "cancelled", "early": "failed"}[action]
        )
        if action != "complete":
            assert result["facts"] is None
        if action == "early":
            assert result["error"] == "diagnostic_scan_incomplete"
    finally:
        release.set()
        store.close()
    with owner(store.root):
        pass


def test_cli_stdout_and_cancelled_entry(tmp_path):
    root, _, _, pin = seeded(tmp_path)
    body = request(root, pin)
    args = [
        sys.executable,
        "-B",
        "scripts/native_quality.py",
        "--root",
        str(root),
        "--owner-root",
        str(tmp_path / "owner"),
        "--series-id",
        body.series_id,
        "--revision-id",
        body.revision_id,
        "--manifest-sha256",
        body.manifest_sha256,
        "--start-us",
        str(START),
        "--end-us",
        str(START + DAY_US),
    ]
    run = subprocess.run(args, capture_output=True, text=True, timeout=30)
    assert run.returncode == 0, run.stdout + run.stderr
    result = json.loads(run.stdout)
    assert result["facts"]["observed_rows"] == "1"
    assert result["research_eligibility"]["status"] == "unavailable"
    run = subprocess.run(
        [a if a != body.manifest_sha256 else "0" * 64 for a in args],
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert run.returncode == 1
    assert json.loads(run.stdout)["error"] == "diagnostic_manifest_mismatch"
    control = Control()
    control.cancel()
    cancelled = nq.diagnose(root, body, owner_root=tmp_path / "owner", control=control)
    assert cancelled["scan_status"] == "cancelled" and cancelled["facts"] is None
