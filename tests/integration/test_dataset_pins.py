"""Tiny isolated v2 roots, independent literal exact facts, actual restart/crash probes."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from threading import Event
from uuid import uuid4

import pytest

from liqva.crypto_ingest import Control, connect, ingest, snapshot, writer_root
from liqva.dataset_pins import (
    create_owned,
    list_pins,
    metadata,
    read_facts,
    resolve,
    show,
    verify_pin,
)
from liqva.ownership import owner
from liqva.domain.v2 import MarketType
from liqva.storage import canonical
from tests.integration.test_crypto_ingest import ID, FIRST, LAST, row, source

FACT = [ID, "1735689600007000", "123.00000001", "0.12345678", False, FIRST, LAST]


def seeded(tmp: Path) -> tuple[Path, str, str, dict]:
    root = tmp / "v2"
    item = source(tmp, [row()])
    result = ingest(item, root)
    return (
        root,
        item.series.id,
        result["revision_id"],
        create_owned(root, item.series.id, result["revision_id"]),
    )


def facts(root: Path, pin: dict, **kwargs: object) -> dict:
    return read_facts(root, pin["pin_id"], "2025-01-01", "2025-01-04", **kwargs)


def immutable_bytes(root: Path) -> dict:
    return {str(p.relative_to(root)): p.read_bytes() for p in root.glob("revision-*/*")}


def cli(root: Path, command: str, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-B", "scripts/dataset_pins.py", command, "--root", str(root), *args],
        capture_output=True,
        text=True,
        timeout=30,
    )


def test_pin_survives_active_change_restart_and_conflict(tmp_path: Path) -> None:
    root, series, revision, pin = seeded(tmp_path)
    before = immutable_bytes(root)
    another = create_owned(root, series, revision)
    assert another["pin_id"] != pin["pin_id"]
    assert before == immutable_bytes(root)  # pins contain no copied manifests or Parquet
    _, manifest_a = resolve(root, pin["pin_id"])
    incoming = source(
        tmp_path,
        [row("2025-01-02", event_id="2", price="124.25", qty="0.2")],
        period="2025-01-02",
        name="second",
    )
    new = ingest(incoming, root)
    with closing(connect(root)) as db:
        manifest_b = snapshot(db, series)
    assert manifest_b["revision_id"] == new["revision_id"] != revision
    assert manifest_b["partitions"]["2025-01-01"] == manifest_a["partitions"]["2025-01-01"]
    assert facts(root, pin)["facts"] == [FACT]
    pin_b = create_owned(root, series, new["revision_id"])
    assert facts(root, pin_b)["facts"] == [
        FACT,
        ["2", "1735776000007000", "124.25000000", "0.20000000", False, FIRST, LAST],
    ]
    assert all(immutable_bytes(root)[k] == v for k, v in before.items())
    restarted = cli(
        root,
        "facts",
        "--pin-id",
        pin["pin_id"],
        "--owner-root",
        str(tmp_path / "owner"),
        "--start",
        "2025-01-01",
        "--end",
        "2025-01-04",
    )
    assert restarted.returncode == 0, restarted.stdout + restarted.stderr
    assert json.loads(restarted.stdout) == facts(root, pin)
    assert json.loads(cli(root, "show", "--pin-id", pin["pin_id"]).stdout) == pin
    assert json.loads(cli(root, "list").stdout)["pins"] == list_pins(root)
    bad = source(tmp_path, [row(price="999")], name="conflict")
    with pytest.raises(ValueError, match="event_fact_conflict"):
        ingest(bad, root)
    assert facts(root, pin)["facts"] == [FACT]
    assert resolve(root, pin["pin_id"])[1] == manifest_a


@pytest.mark.parametrize("target", ["artifact", "manifest-file", "sqlite-manifest"])
@pytest.mark.parametrize("damage", ["missing", "corrupt"])
def test_unavailable_without_fallback(tmp_path: Path, target: str, damage: str) -> None:
    root, series, revision, pin = seeded(tmp_path)
    _, manifest = resolve(root, pin["pin_id"])
    ingest(
        source(tmp_path, [row("2025-01-02", event_id="2")], period="2025-01-02", name="new"), root
    )
    if target == "sqlite-manifest":
        with sqlite3.connect(root / "crypto-v2.sqlite3") as db:
            if damage == "missing":
                db.execute("DELETE FROM revisions WHERE id=?", [revision])
            else:
                db.execute("UPDATE revisions SET manifest='{}' WHERE id=?", [revision])
    else:
        path = root / (
            manifest["partitions"]["2025-01-01"]["path"]
            if target == "artifact"
            else "revision-" + revision + "/manifest.json"
        )
        if damage == "missing":
            path.unlink()
        else:
            path.write_bytes(b"corrupt")
    assert show(root, pin["pin_id"]) == pin  # metadata still exists
    assert verify_pin(root, pin["pin_id"])["status"] == "unavailable"
    assert facts(root, pin)["status"] == "unavailable"
    assert "facts" not in facts(root, pin)
    with pytest.raises((ValueError, OSError)):
        create_owned(root, series, revision)
    assert len(list_pins(root)) == 1


def replace_manifest(root: Path, revision: str, change) -> None:
    with sqlite3.connect(root / "crypto-v2.sqlite3") as db:
        manifest = json.loads(
            db.execute("SELECT manifest FROM revisions WHERE id=?", [revision]).fetchone()[0]
        )
        change(manifest)
        wire = canonical(manifest)
        db.execute(
            "UPDATE revisions SET manifest=?,sha256=? WHERE id=?",
            [wire, hashlib.sha256(wire.encode()).hexdigest(), revision],
        )


@pytest.mark.parametrize(
    "mutation",
    [
        "version",
        "identity",
        "revision",
        "writer",
        "profile",
        "traversal",
        "absolute",
        "backslash",
        "foreign-reference",
    ],
)
def test_manifest_validation_before_publication(tmp_path: Path, mutation: str) -> None:
    root, series, revision, pin = seeded(tmp_path)

    def change(m: dict) -> None:
        part = m["partitions"]["2025-01-01"]
        if mutation == "version":
            m["version"] = "unknown-v999"
        elif mutation == "identity":
            m["series_id"] = "other"
        elif mutation == "revision":
            m["revision_id"] = str(uuid4())
        elif mutation == "writer":
            m["writer"]["id"] = "unknown"
        elif mutation == "profile":
            m["identity"]["normalizer_version"] = "unknown"
        else:
            part["path"] = {
                "traversal": "../outside.parquet",
                "absolute": "/outside.parquet",
                "backslash": "..\\outside.parquet",
                "foreign-reference": "revision-" + str(uuid4()) + "/2025-01-01.parquet",
            }[mutation]

    replace_manifest(root, revision, change)
    with pytest.raises(ValueError):
        create_owned(root, series, revision)
    assert len(list_pins(root)) == 1
    assert facts(root, pin)["status"] == "unavailable"


def test_wrong_series_revision_and_native_owner_cleanup(tmp_path: Path) -> None:
    root, series, revision, pin = seeded(tmp_path)
    other = source(tmp_path, [row()], symbol="ETHUSDT", name="eth")
    other_revision = ingest(other, root)["revision_id"]
    for s, r in [
        (other.series.id, revision),
        (series, other_revision),
        (series, str(uuid4())),
        (series, ""),
    ]:
        with pytest.raises(ValueError):
            create_owned(root, s, r)
    with writer_root(root), pytest.raises(ValueError, match="writer_busy"):
        create_owned(root, series, revision)
    with owner(tmp_path / "owner"):
        result = cli(
            root, "verify", "--pin-id", pin["pin_id"], "--owner-root", str(tmp_path / "owner")
        )
        assert result.returncode == 2
        assert json.loads(result.stdout)["reason"] == "owned_by_app_or_headless"
    control = Control()
    assert verify_pin(root, pin["pin_id"], control=control)["status"] == "integrity_verified_local"
    assert control.native is None
    assert facts(root, pin, control=control)["facts"] == [FACT]
    assert control.native is None
    control.cancel()
    assert facts(root, pin, control=control)["reason"] == "ingest_cancelled"
    with writer_root(root):
        pass


@pytest.mark.parametrize("checkpoint", ["verified", "schema", "inserted"])
@pytest.mark.parametrize("cancel", [False, True])
def test_publication_failure_cancel_atomic(tmp_path: Path, checkpoint: str, cancel: bool) -> None:
    root, series, revision, pin = seeded(tmp_path)
    before = immutable_bytes(root)
    control = Control()

    def hook(point: str) -> None:
        if point == checkpoint:
            if cancel:
                control.cancel()
            else:
                raise OSError("injected")

    with pytest.raises((OSError, ValueError)):
        create_owned(root, series, revision, control=control, hook=hook)
    assert list_pins(root) == [pin]
    assert immutable_bytes(root) == before
    assert control.native is None
    assert facts(root, pin)["facts"] == [FACT]
    assert create_owned(root, series, revision)["pin_id"] != pin["pin_id"]


@pytest.mark.parametrize("checkpoint", ["schema", "inserted", "committed"])
@pytest.mark.parametrize("existing", [False, True])
def test_actual_process_crash_and_additive_migration(
    tmp_path: Path, checkpoint: str, existing: bool
) -> None:
    root, series, revision, pin = seeded(tmp_path)
    if not existing:
        with sqlite3.connect(root / "crypto-v2.sqlite3") as db:
            db.execute("DROP TABLE dataset_pins")
            db.execute("DROP TABLE dataset_pin_schema")
    before = immutable_bytes(root)
    script = """
import os,sys
from pathlib import Path
sys.path.insert(0,'backend')
from liqva.dataset_pins import create_owned
root,series,revision,point=sys.argv[1:]
def hook(p):
    if p==point: os._exit(73)
create_owned(Path(root),series,revision,hook=hook)
"""
    completed = subprocess.run(
        [sys.executable, "-B", "-c", script, str(root), series, revision, checkpoint], timeout=30
    )
    assert completed.returncode == 73
    pins = list_pins(root)
    assert len(pins) == int(existing) + int(checkpoint == "committed")
    assert immutable_bytes(root) == before
    with metadata(root) as db:
        assert snapshot(db, series)["revision_id"] == revision
        assert db.execute("PRAGMA user_version").fetchone() == (2,)
        assert db.execute("SELECT state FROM jobs").fetchall() == [("succeeded",)]
    for p in pins:
        assert facts(root, p)["facts"] == [FACT]
    assert create_owned(root, series, revision)


def test_concurrent_reader_sees_atomic_pin(tmp_path: Path) -> None:
    root, series, revision, pin = seeded(tmp_path)
    inserted, release = Event(), Event()

    def hook(point: str) -> None:
        if point == "inserted":
            inserted.set()
            assert release.wait(10)

    with ThreadPoolExecutor(max_workers=1) as pool:
        pending = pool.submit(create_owned, root, series, revision, hook=hook)
        try:
            assert inserted.wait(10)
            assert list_pins(root) == [pin]
            assert facts(root, pin)["facts"] == [FACT]
        finally:
            release.set()
        new = pending.result(timeout=10)
    assert {p["pin_id"] for p in list_pins(root)} == {pin["pin_id"], new["pin_id"]}


def test_unknown_schema_versions_immutability_and_bounds(tmp_path: Path) -> None:
    root, series, revision, pin = seeded(tmp_path)
    assert facts(root, pin, max_rows=0)["status"] == "unavailable"
    assert (
        read_facts(root, pin["pin_id"], "2025-01-03", "2025-01-04")["reason"]
        == "pinned_range_unobserved"
    )
    assert (
        read_facts(root, pin["pin_id"], "2025-01-01", "2026-01-01")["reason"]
        == "invalid_pin_fact_bounds"
    )
    with pytest.raises(ValueError):
        list_pins(root, limit=1001)
    with sqlite3.connect(root / "crypto-v2.sqlite3") as db:
        for statement in ["UPDATE dataset_pins SET payload='{}'", "DELETE FROM dataset_pins"]:
            with pytest.raises(sqlite3.IntegrityError, match="immutable_dataset_pin"):
                db.execute(statement)
        db.execute("PRAGMA user_version=999")
    with pytest.raises(ValueError, match="unsupported_v2_metadata_version"):
        create_owned(root, series, revision)
    with sqlite3.connect(root / "crypto-v2.sqlite3") as db:
        db.execute("PRAGMA user_version=2")
        db.execute("DROP TABLE dataset_pin_schema")
        db.execute("CREATE TABLE dataset_pin_schema(version INTEGER)")
        db.execute("INSERT INTO dataset_pin_schema VALUES(999)")
    with pytest.raises(ValueError, match="unsupported_pin_metadata_version"):
        create_owned(root, series, revision)
    assert facts(root, pin)["status"] == "unavailable"


@pytest.mark.parametrize("outside", [False, True])
def test_symlink_artifact_refused(tmp_path: Path, outside: bool) -> None:
    root, _, _, pin = seeded(tmp_path)
    _, manifest = resolve(root, pin["pin_id"])
    path = root / manifest["partitions"]["2025-01-01"]["path"]
    target = (tmp_path if outside else root) / "link-target.parquet"
    target.write_bytes(path.read_bytes())
    link = tmp_path / "test-link"
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip("Physical symlinks unavailable for this Windows user")
    path.unlink()
    path.symlink_to(target)
    result = facts(root, pin)
    assert result == {
        "status": "unavailable",
        "reason": "source_outside_root" if outside else "source_link",
    }


def test_cli_does_not_initialize_unmarked_root(tmp_path: Path) -> None:
    root = tmp_path / "uncreated"
    result = cli(
        root,
        "create",
        "--owner-root",
        str(tmp_path / "owner"),
        "--series-id",
        "bad",
        "--revision",
        str(uuid4()),
    )
    assert result.returncode == 2
    assert not root.exists()


@pytest.mark.parametrize("command", ["verify", "facts"])
def test_cli_reads_do_not_initialize_root(tmp_path: Path, command: str) -> None:
    root = tmp_path / "missing"
    result = cli(root, command, "--owner-root", str(tmp_path / "owner"), "--pin-id", str(uuid4()))
    assert result.returncode == 2
    assert not root.exists()


@pytest.mark.parametrize("market", [MarketType.SPOT, MarketType.PERP])
@pytest.mark.parametrize("symbol", ["BTCUSDT", "ETHUSDT", "SOLUSDT"])
def test_supported_identity_profiles(tmp_path: Path, market: MarketType, symbol: str) -> None:
    root = tmp_path / "v2"
    item = source(tmp_path, [row(market=market)], market=market, symbol=symbol)
    revision = ingest(item, root)["revision_id"]
    pin = create_owned(root, item.series.id, revision)
    assert facts(root, pin)["facts"] == [FACT]
    manifest = resolve(root, pin["pin_id"])[1]
    assert manifest["identity"] == item.series.payload()
    assert manifest["identity"]["instrument_spec_version"] == "unqualified-spec-v1"
    assert "calendar_version" not in manifest
    assert manifest["partitions"]["2025-01-01"]["coverage"] == "unknown"


def test_fact_limits_and_list_pagination(tmp_path: Path, monkeypatch) -> None:
    root, series, revision, pin = seeded(tmp_path)
    second = create_owned(root, series, revision)
    pins = list_pins(root, limit=1)
    assert len(pins) == 1
    assert {p["pin_id"] for p in pins + list_pins(root, after=pins[0]["pin_id"], limit=1)} == {
        pin["pin_id"],
        second["pin_id"],
    }
    monkeypatch.setattr("liqva.dataset_pins.MAX_FACT_BYTES", 1)
    assert facts(root, pin) == {"status": "unavailable", "reason": "pinned_fact_byte_limit"}
    monkeypatch.setattr("liqva.dataset_pins.MAX_FACT_BYTES", 64 * 1024**2)
    incoming = source(tmp_path, [row("2025-01-02", event_id="2")], period="2025-01-02", name="new")
    new = ingest(incoming, root)
    new_pin = create_owned(root, series, new["revision_id"])
    assert facts(root, new_pin, max_rows=1) == {
        "status": "unavailable",
        "reason": "pinned_fact_row_limit",
    }


@pytest.mark.parametrize("damage", ["hash", "version"])
def test_pin_metadata_corruption_unknown_version(tmp_path: Path, damage: str) -> None:
    root, _, _, pin = seeded(tmp_path)
    with sqlite3.connect(root / "crypto-v2.sqlite3") as db:
        db.execute("DROP TRIGGER dataset_pins_no_update")
        if damage == "hash":
            db.execute("UPDATE dataset_pins SET sha256=?", ["0" * 64])
        else:
            pin["version"] = "unknown-v999"
            wire = canonical(pin)
            db.execute(
                "UPDATE dataset_pins SET payload=?,sha256=?",
                [wire, hashlib.sha256(wire.encode()).hexdigest()],
            )
    assert facts(root, pin)["reason"] == (
        "pin_metadata_corrupt" if damage == "hash" else "unsupported_pin_version"
    )


def test_sync_binding_and_progress_preserved(tmp_path: Path) -> None:
    root, series, revision, _ = seeded(tmp_path)
    bound_owner = tmp_path / "owner"
    with sqlite3.connect(root / "sync.sqlite3") as db:
        db.execute("CREATE TABLE binding(owner TEXT)")
        db.execute("INSERT INTO binding VALUES(?)", [str(bound_owner)])
        db.execute("CREATE TABLE objects(key TEXT, state TEXT)")
        db.execute("INSERT INTO objects VALUES('synthetic','retry')")
    before = (root / "sync.sqlite3").read_bytes()
    create = ["--series-id", series, "--revision", revision]
    wrong = cli(root, "create", "--owner-root", str(tmp_path / "wrong"), *create)
    assert wrong.returncode == 2
    assert json.loads(wrong.stdout)["reason"] == "sync_owner_root_mismatch"
    correct = cli(root, "create", "--owner-root", str(bound_owner), *create)
    assert correct.returncode == 0, correct.stdout + correct.stderr
    assert (root / "sync.sqlite3").read_bytes() == before


@pytest.mark.parametrize("target", ["artifact", "manifest"])
def test_hard_links_refused(tmp_path: Path, target: str) -> None:
    root, _, revision, pin = seeded(tmp_path)
    _, manifest = resolve(root, pin["pin_id"])
    path = root / (
        manifest["partitions"]["2025-01-01"]["path"]
        if target == "artifact"
        else "revision-" + revision + "/manifest.json"
    )
    os.link(path, tmp_path / "outside-link")
    assert facts(root, pin)["reason"] == (
        "pinned_artifact_link" if target == "artifact" else "pinned_manifest_file_link"
    )
