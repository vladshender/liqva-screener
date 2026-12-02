"""Tiny synthetic FX publication/facts/lifetime tests, no PO Store/network."""

from dataclasses import replace
from contextlib import closing
import hashlib
import json
import lzma
from pathlib import Path
import sqlite3
import struct
import subprocess
import sys
from threading import Event, Thread

import duckdb
import pytest

from liqva import fx_store as fx
from liqva.crypto_ingest import Control
from liqva.domain.v2 import Instrument, TimeProfile
from liqva.fx import BI5Profile, Limits
from liqva.ownership import owner
from liqva.storage import Store, canonical

WIRE = bytes.fromhex("00000001 0001e240 0001e23a 3fc00000 00000001")
HOUR = 3600000000


def source(tmp_path, raw=WIRE, *, symbol="EURUSD", origin=0, day=False, encoded=None):
    root = tmp_path / "inputs"
    root.mkdir(exist_ok=True)
    data = encoded if encoded is not None else lzma.compress(raw, format=lzma.FORMAT_ALONE)
    name = hashlib.sha256(data).hexdigest() + ".bi5"
    (root / name).write_bytes(data)
    return fx.Source(
        root,
        name,
        hashlib.sha256(data).hexdigest(),
        BI5Profile(
            Instrument.forex(symbol),
            TimeProfile.BI5_DAY if day else TimeProfile.BI5_HOUR,
            3 if symbol == "USDJPY" else 5,
        ),
        origin,
    )


def ingest(tmp_path, value, **kwargs):
    return fx.ingest(value, tmp_path / "fx", owner_root=tmp_path / "owner", **kwargs)


def verify(tmp_path, revision=None, **kwargs):
    return fx.verify(tmp_path / "fx", revision, owner_root=tmp_path / "owner", **kwargs)


def facts(tmp_path, manifest):
    rows = []
    with duckdb.connect() as db:
        for obj in manifest["objects"].values():
            for part in obj["artifacts"]:
                rows.extend(
                    db.execute(
                        "SELECT * FROM read_parquet(?) ORDER BY source_ordinal",
                        [str(tmp_path / "fx" / part["path"])],
                    ).fetchall()
                )
    return rows


@pytest.mark.parametrize("symbol", ["EURUSD", "USDJPY"])
@pytest.mark.parametrize("day", [False, True])
@pytest.mark.parametrize("batch", [1, 2, 5])
def test_exact_quote_quarantine_source_order(tmp_path, symbol, day, batch):
    bad = struct.pack(">IIIII", 2, 100, 101, 0x7FC00001, 0xBF800000)
    raw = WIRE * 2 + bad + bytes.fromhex("00000000") + WIRE[4:]
    value = source(tmp_path, raw, symbol=symbol, day=day)
    result = ingest(tmp_path, value, limits=replace(Limits(), batch=batch))
    manifest = verify(tmp_path)
    assert manifest["revision_id"] == result["revision_id"]
    obj = manifest["objects"][result["object_id"]]
    assert obj["quality"]["coverage"] == obj["quality"]["calendar"] == "unknown"
    assert obj["rows"] == 4
    rows = facts(tmp_path, manifest)
    assert [r[0] for r in rows] == [0, 1, 2, 3]
    assert [r[1] for r in rows] == [1, 1, 2, 0]
    assert [r[2] for r in rows] == [1000, 1000, 2000, 0]
    assert rows[0][3:7] == (123456, 123450, 0x3FC00000, 1)
    assert rows[2][3:7] == (100, 101, 0x7FC00001, 0xBF800000)
    assert [r[10] for r in rows] == [True, True, False, False]
    assert json.loads(rows[1][11]) == ["duplicate", "equal_timestamp"]
    assert json.loads(rows[2][11]) == ["crossed_quote", "ask_invalid_size", "bid_invalid_size"]
    assert json.loads(rows[3][11]) == ["backward_offset"]
    assert obj["quality"]["order_anomalies"] == 2
    assert obj["profile"]["price_scale"] == (3 if symbol == "USDJPY" else 5)
    expected = hashlib.sha256()
    for row in rows:
        expected.update((canonical(row) + "\n").encode())
    assert obj["semantic_sha256"] == expected.hexdigest()
    assert obj["source_sha256"] == value.sha256
    assert obj["semantic_sha256"] != value.sha256


def test_append_noop_restart_old_revision_and_instruments(tmp_path):
    a = source(tmp_path)
    first = ingest(tmp_path, a)
    before = verify(tmp_path)
    files = {
        p: (tmp_path / "fx" / p).read_bytes()
        for o in before["objects"].values()
        for p in [a["path"] for a in o["artifacts"]]
    }
    assert ingest(tmp_path, a) == {**first, "noop": True}
    second = ingest(tmp_path, source(tmp_path, origin=24 * HOUR))
    assert second["revision_id"] != first["revision_id"]
    assert verify(tmp_path, first["revision_id"]) == before
    assert len(verify(tmp_path)["objects"]) == 2
    ingest(tmp_path, source(tmp_path, symbol="USDJPY"))
    assert len(verify(tmp_path)["objects"]) == 3
    for name, data in files.items():
        assert (tmp_path / "fx" / name).read_bytes() == data


@pytest.mark.parametrize("kind", ["changed", "day_overlap", "scale_overlap"])
def test_conflict_preserves_active(tmp_path, kind):
    ingest(tmp_path, source(tmp_path))
    old = verify(tmp_path)
    value = source(tmp_path, WIRE * 2 if kind == "changed" else WIRE, day=kind == "day_overlap")
    if kind == "scale_overlap":
        value = replace(value, profile=replace(value.profile, price_scale=4))
    with pytest.raises(ValueError, match="fx_object_conflict|fx_object_overlap"):
        ingest(tmp_path, value)
    assert verify(tmp_path) == old


@pytest.mark.parametrize("encoded", [b"", lzma.compress(b"", format=lzma.FORMAT_ALONE)])
def test_empty_explicit_not_closed(tmp_path, encoded):
    ingest(tmp_path, source(tmp_path, encoded=encoded))
    obj = next(iter(verify(tmp_path)["objects"].values()))
    assert obj["rows"] == 0 and obj["artifacts"] == []
    assert obj["quality"]["source"] == "empty"
    assert obj["quality"]["coverage"] == obj["quality"]["calendar"] == "unknown"


@pytest.mark.parametrize("kind", ["missing", "truncated", "checksum", "path"])
def test_bad_input_never_active(tmp_path, kind):
    ingest(tmp_path, source(tmp_path))
    old = verify(tmp_path)
    encoded = lzma.compress(WIRE * 3, format=lzma.FORMAT_ALONE)
    value = source(tmp_path, encoded=encoded[:-1] if kind == "truncated" else encoded, origin=HOUR)
    if kind == "missing":
        (value.root / value.file).unlink()
    elif kind == "checksum":
        value = replace(value, sha256="a" * 64)
    elif kind == "path":
        value = replace(value, file="../escape")
    with pytest.raises((ValueError, FileNotFoundError)):
        ingest(tmp_path, value, limits=replace(Limits(), batch=1))
    assert verify(tmp_path) == old


@pytest.mark.parametrize("point", ["batch_staged", "validated", "renamed", "pre_commit"])
@pytest.mark.parametrize("cancel", [False, True])
def test_failure_cancel_restart_old_or_new(tmp_path, point, cancel):
    ingest(tmp_path, source(tmp_path))
    before = verify(tmp_path)
    control = Control()

    def hook(state):
        if state == point:
            if cancel:
                control.request_cancel(2, None)
            else:
                raise RuntimeError("injected")

    value = source(tmp_path, WIRE * 2, origin=HOUR)
    with pytest.raises((ValueError, RuntimeError)):
        ingest(tmp_path, value, control=control, hook=hook)
    assert control.native is None
    assert verify(tmp_path) == before
    assert ingest(tmp_path, value)["noop"] is False
    assert len(verify(tmp_path)["objects"]) == 2
    assert verify(tmp_path, before["revision_id"]) == before


def test_cancel_after_commit_is_not_retroactive(tmp_path, monkeypatch):
    original = fx._session
    from contextlib import contextmanager

    control = Control()

    @contextmanager
    def session(*args, **kwargs):
        with original(*args, **kwargs) as value:
            yield value
            control.cancel()

    monkeypatch.setattr(fx, "_session", session)
    result = ingest(tmp_path, source(tmp_path), control=control)
    assert result["noop"] is False
    assert verify(tmp_path)["revision_id"] == result["revision_id"]


def test_owner_binding_and_app_heavy(tmp_path):
    value = source(tmp_path)
    with closing(Store(tmp_path / "owner")) as store:
        with owner(tmp_path / "other"):
            pass
        store.heavy.acquire()
        with pytest.raises(ValueError, match="capacity_busy"):
            fx.ingest(value, tmp_path / "fx", store=store)
        store.heavy.release()
        fx.ingest(value, tmp_path / "fx", store=store)
        with pytest.raises(ValueError, match="owned_by_app_or_headless"):
            ingest(tmp_path, value)
    with pytest.raises(ValueError, match="fx_marker_or_owner_mismatch"):
        fx.verify(tmp_path / "fx", owner_root=tmp_path / "wrong")
    assert verify(tmp_path)["objects"]


def test_two_process_owner_contention(tmp_path):
    ingest(tmp_path, source(tmp_path))
    script = "import sys;sys.path.insert(0,'backend');from pathlib import Path;from liqva.fx_store import verify;verify(Path(sys.argv[1]),owner_root=Path(sys.argv[2]))"
    with owner(tmp_path / "owner"):
        completed = subprocess.run(
            [sys.executable, "-c", script, str(tmp_path / "fx"), str(tmp_path / "owner")],
            capture_output=True,
            text=True,
            timeout=15,
        )
    assert completed.returncode != 0
    assert "owned_by_app_or_headless" in completed.stderr
    assert verify(tmp_path)


def test_actual_native_close_retains_owner_and_heavy(tmp_path, monkeypatch):
    entered, release = Event(), Event()
    connect = fx._connect_native

    class Native:
        def __init__(self):
            self.db = connect()

        def __getattr__(self, name):
            return getattr(self.db, name)

        def close(self):
            entered.set()
            assert release.wait(10)
            self.db.close()

    monkeypatch.setattr(fx, "_connect_native", Native)
    errors = []
    value = source(tmp_path)
    with closing(Store(tmp_path / "owner")) as store:

        def work():
            try:
                fx.ingest(value, tmp_path / "fx", store=store)
            except BaseException as error:
                errors.append(error)

        thread = Thread(target=work)
        thread.start()
        try:
            assert entered.wait(10)
            assert not store.heavy.acquire(blocking=False)
            with pytest.raises(ValueError, match="owned_by_app_or_headless"):
                with owner(tmp_path / "owner"):
                    pass
            with pytest.raises(ValueError, match="owned_by_app_or_headless"):
                with owner(tmp_path / "fx"):
                    pass
        finally:
            release.set()
            thread.join(15)
        assert not thread.is_alive() and not errors


@pytest.mark.parametrize(
    "limit",
    [
        "MAX_FRAGMENT",
        "MAX_IMPORT",
        "MAX_FRAGMENTS",
        "MAX_OBJECTS",
        "MAX_REVISIONS",
        "MAX_MANIFEST",
        "MAX_ENTRIES",
        "MAX_ROOT",
        "FREE_FLOOR",
    ],
)
def test_storage_admission_caps(tmp_path, monkeypatch, limit):
    ingest(tmp_path, source(tmp_path))
    old = verify(tmp_path)
    monkeypatch.setattr(fx, limit, 10**18 if limit == "FREE_FLOOR" else 1)
    with pytest.raises((ValueError, sqlite3.Error)):
        ingest(tmp_path, source(tmp_path, WIRE * 2, origin=HOUR), limits=replace(Limits(), batch=1))
    monkeypatch.undo()
    assert verify(tmp_path) == old


def test_artifact_and_manifest_tamper(tmp_path):
    ingest(tmp_path, source(tmp_path))
    manifest = verify(tmp_path)
    obj = next(iter(manifest["objects"].values()))
    path = tmp_path / "fx" / obj["artifacts"][0]["path"]
    path.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="fx_artifact_corrupt"):
        verify(tmp_path)
    with pytest.raises(ValueError, match="fx_artifact_corrupt"):
        ingest(tmp_path, source(tmp_path))


def test_unowned_root_and_roots_overlap_reject(tmp_path):
    value = source(tmp_path)
    root = tmp_path / "fx"
    root.mkdir()
    (root / "unrelated").write_text("preserve")
    with pytest.raises(ValueError, match="explicit_new_fx_root_required"):
        ingest(tmp_path, value)
    assert (root / "unrelated").read_text() == "preserve"
    with pytest.raises(ValueError, match="separate_source_fx_roots_required"):
        fx.ingest(value, value.root, owner_root=tmp_path / "owner")


@pytest.mark.parametrize("point", ["batch_staged", "validated", "renamed", "pre_commit"])
def test_source_tamper_during_import_rolls_back(tmp_path, point):
    ingest(tmp_path, source(tmp_path))
    before = verify(tmp_path)
    value = source(tmp_path, WIRE * 3, origin=HOUR)

    def hook(state):
        if state == point:
            (value.root / value.file).write_bytes(b"tampered")

    with pytest.raises(ValueError, match="source_changed_before_commit"):
        ingest(tmp_path, value, hook=hook)
    assert verify(tmp_path) == before


def rewrite_manifest(tmp_path, manifest):
    revision = manifest["revision_id"]
    wire = canonical(manifest)
    (tmp_path / "fx" / f"revision-{revision}" / "manifest.json").write_text(wire, encoding="utf-8")
    with sqlite3.connect(tmp_path / "fx" / "fx.sqlite3") as db:
        db.execute(
            "UPDATE revisions SET manifest=?,sha256=? WHERE id=?",
            [wire, hashlib.sha256(wire.encode()).hexdigest(), revision],
        )


@pytest.mark.parametrize(
    "kind", ["schema", "codec", "facts", "count", "profile", "path", "quality"]
)
def test_verify_checks_more_than_physical_hash(tmp_path, kind):
    ingest(tmp_path, source(tmp_path))
    manifest = verify(tmp_path)
    obj = next(iter(manifest["objects"].values()))
    part = obj["artifacts"][0]
    path = tmp_path / "fx" / part["path"]
    if kind in ("schema", "codec", "facts"):
        with duckdb.connect() as db:
            db.execute("CREATE TABLE replacement AS SELECT * FROM read_parquet(?)", [str(path)])
            if kind == "schema":
                db.execute("ALTER TABLE replacement ALTER ask_units TYPE UBIGINT")
            if kind == "facts":
                db.execute("UPDATE replacement SET time_us=999")
            path.unlink()
            codec = "SNAPPY" if kind == "codec" else "ZSTD"
            db.execute(f"COPY replacement TO ? (FORMAT PARQUET, COMPRESSION {codec})", [str(path)])
        part["sha256"] = hashlib.sha256(path.read_bytes()).hexdigest()
        part["bytes"] = path.stat().st_size
    elif kind == "count":
        obj["rows"] += 1
    elif kind == "profile":
        obj["profile"]["price_scale"] = 3
    elif kind == "path":
        part["path"] = "../escape.parquet"
    else:
        obj["quality"]["coverage"] = "complete"
    rewrite_manifest(tmp_path, manifest)
    with pytest.raises(ValueError):
        verify(tmp_path)


@pytest.mark.parametrize("point", ["batch_staged", "renamed", "pre_commit"])
def test_real_process_exit_never_activates_partial(tmp_path, point):
    ingest(tmp_path, source(tmp_path))
    old = verify(tmp_path)
    value = source(tmp_path, WIRE * 2, origin=HOUR)
    script = """import sys,os
sys.path.insert(0,'backend')
from pathlib import Path
from liqva.fx_store import Source,ingest
from liqva.fx import BI5Profile
from liqva.domain.v2 import Instrument,TimeProfile
source=Source(Path(sys.argv[1]),sys.argv[2],sys.argv[3],BI5Profile(Instrument.forex('EURUSD'),TimeProfile.BI5_HOUR,5),3600000000)
ingest(source,Path(sys.argv[4]),owner_root=Path(sys.argv[5]),hook=lambda state: os._exit(42) if state==sys.argv[6] else None)
"""
    result = subprocess.run(
        [
            sys.executable,
            "-c",
            script,
            str(value.root),
            value.file,
            value.sha256,
            str(tmp_path / "fx"),
            str(tmp_path / "owner"),
            point,
        ],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 42, result.stderr
    assert verify(tmp_path) == old
    ingest(tmp_path, value)
    assert len(verify(tmp_path)["objects"]) == 2
    assert verify(tmp_path, old["revision_id"]) == old


def test_cli_ingest_verify(tmp_path):
    value = source(tmp_path)
    base = [
        sys.executable,
        "-c",
        "import sys;sys.path.insert(0,'backend');from liqva.fx_store import main;main()",
    ]
    args = ["--root", str(tmp_path / "fx"), "--owner-root", str(tmp_path / "owner")]
    result = subprocess.run(
        base
        + ["ingest"]
        + args
        + [
            "--source-root",
            str(value.root),
            "--file",
            value.file,
            "--sha256",
            value.sha256,
            "--symbol",
            "EURUSD",
            "--time-profile",
            TimeProfile.BI5_HOUR.value,
            "--price-scale",
            "5",
            "--origin-us",
            "0",
        ],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert result.returncode == 0, result.stderr
    revision = json.loads(result.stdout)["revision_id"]
    checked = subprocess.run(
        base + ["verify"] + args + ["--revision", revision],
        capture_output=True,
        text=True,
        timeout=20,
    )
    assert checked.returncode == 0, checked.stderr
    assert json.loads(checked.stdout) == {
        "revision_id": revision,
        "integrity": "verified",
        "coverage": "unknown",
    }


@pytest.mark.parametrize("point", ["validated", "renamed", "pre_commit"])
@pytest.mark.parametrize("target", ["artifact", "manifest"])
def test_tamper_after_validation_does_not_publish(tmp_path, point, target):
    ingest(tmp_path, source(tmp_path))
    before = verify(tmp_path)

    def hook(state):
        if state == point:
            prefix = "stage-" if point == "validated" else "revision-"
            candidates = [
                p
                for p in (tmp_path / "fx").iterdir()
                if p.name.startswith(prefix) and p.name != "revision-" + before["revision_id"]
            ]
            folder = candidates[0]
            path = folder / ("part-0000.parquet" if target == "artifact" else "manifest.json")
            path.write_bytes(b"tampered")

    with pytest.raises(
        ValueError, match="fx_artifact_changed_before_commit|fx_manifest_changed_before_commit"
    ):
        ingest(tmp_path, source(tmp_path, WIRE * 2, origin=HOUR), hook=hook)
    assert verify(tmp_path) == before


def test_malformed_first_import_has_no_active_revision(tmp_path):
    with pytest.raises(ValueError, match="truncated"):
        ingest(
            tmp_path, source(tmp_path, encoded=lzma.compress(WIRE, format=lzma.FORMAT_ALONE)[:-1])
        )
    with pytest.raises(ValueError, match="fx_revision_unavailable"):
        verify(tmp_path)
    ingest(tmp_path, source(tmp_path))
    assert verify(tmp_path)["objects"]


def test_byte_different_same_semantics_is_conflict(tmp_path):
    ingest(tmp_path, source(tmp_path))
    old = verify(tmp_path)
    encoded = lzma.compress(WIRE, format=lzma.FORMAT_ALONE, preset=0)
    alternate = source(tmp_path, encoded=encoded)
    assert alternate.sha256 != next(iter(old["objects"].values()))["source_sha256"]
    with pytest.raises(ValueError, match="fx_object_conflict"):
        ingest(tmp_path, alternate)
    assert verify(tmp_path) == old


def test_cancelled_control_rejects_even_empty_verified_object(tmp_path):
    ingest(tmp_path, source(tmp_path, encoded=b""))
    control = Control()
    control.request_cancel(2, None)
    with pytest.raises(ValueError, match="ingest_cancelled"):
        verify(tmp_path, control=control)


def test_admission_includes_manifest_database_and_rollback_journal(tmp_path, monkeypatch):
    from collections import namedtuple

    usage = namedtuple("Usage", "total used free")
    reservation = fx.MAX_IMPORT + fx.MAX_MANIFEST + 2 * fx.MAX_METADATA
    monkeypatch.setattr(
        fx.shutil, "disk_usage", lambda _: usage(10**10, 0, fx.FREE_FLOOR + reservation - 1)
    )
    with pytest.raises(ValueError, match="fx_disk_admission"):
        ingest(tmp_path, source(tmp_path))
    assert not list((tmp_path / "fx").glob("stage-*"))


def entry_paths(root):
    """Independent filesystem oracle; not the production admission traversal."""
    import os

    return {
        str(Path(folder).relative_to(root) / name)
        for folder, directories, files in os.walk(root)
        for name in directories + files
    }


def fill_entries(root, target):
    padding = root / "synthetic-entry-padding"
    padding.mkdir()
    for index in range(target - len(entry_paths(root))):
        (padding / f"entry-{index}").touch()
    assert len(entry_paths(root)) == target
    return padding


def committed_state(tmp_path, manifest):
    root = tmp_path / "fx"
    names = [f"revision-{manifest['revision_id']}/manifest.json"]
    names += [part["path"] for obj in manifest["objects"].values() for part in obj["artifacts"]]
    with sqlite3.connect(root / "fx.sqlite3") as db:
        active = db.execute("SELECT * FROM active").fetchall()
        revisions = db.execute("SELECT * FROM revisions ORDER BY id").fetchall()
    return active, revisions, {name: (root / name).read_bytes() for name in names}


def test_f01_actual_entry_cap_rejects_empty_and_nonempty_without_mutation(tmp_path):
    ingest(tmp_path, source(tmp_path))
    old = verify(tmp_path)
    root = tmp_path / "fx"
    fill_entries(root, 4096)
    assert fx.MAX_ENTRIES == 4096
    assert verify(tmp_path, old["revision_id"]) == old
    before_entries = entry_paths(root)
    before = committed_state(tmp_path, old)
    for raw in (b"", WIRE * 3):
        value = source(tmp_path, raw, origin=HOUR)
        with pytest.raises(ValueError, match="fx_entry_limit"):
            ingest(tmp_path, value, limits=replace(Limits(), batch=1))
        assert entry_paths(root) == before_entries
        assert committed_state(tmp_path, old) == before
        assert verify(tmp_path, old["revision_id"]) == old


def test_f01_actual_near_cap_declared_reservation_boundary(tmp_path):
    ingest(tmp_path, source(tmp_path))
    old = verify(tmp_path)
    root = tmp_path / "fx"
    # Independent v1 budget: 256 possible fragments + stage + manifest + SQL journal.
    reservation = 256 + 1 + 1 + 1
    assert fx.MAX_ENTRIES == 4096
    padding = fill_entries(root, 4096 - reservation + 1)
    before_entries = entry_paths(root)
    before = committed_state(tmp_path, old)
    value = source(tmp_path, WIRE * 3, origin=HOUR)
    with pytest.raises(ValueError, match="fx_entry_limit"):
        ingest(tmp_path, value, limits=replace(Limits(), batch=1))
    assert entry_paths(root) == before_entries
    assert committed_state(tmp_path, old) == before
    assert verify(tmp_path, old["revision_id"]) == old
    # Remove only our one named synthetic padding entry to reach the exact boundary.
    (padding / "entry-0").unlink()
    assert len(entry_paths(root)) + reservation == 4096
    peaks = []
    result = ingest(
        tmp_path,
        value,
        limits=replace(Limits(), batch=1),
        hook=lambda _: peaks.append(len(entry_paths(root))),
    )
    assert result["noop"] is False
    assert max(peaks) <= 4096
    assert len(entry_paths(root)) <= 4096
    assert verify(tmp_path, old["revision_id"]) == old
    assert len(verify(tmp_path)["objects"]) == 2


@pytest.mark.parametrize("point", ["batch_staged", "validated", "renamed", "pre_commit"])
@pytest.mark.parametrize("cancel", [False, True])
def test_f01_admitted_failure_cancel_retains_entry_headroom(tmp_path, monkeypatch, point, cancel):
    ingest(tmp_path, source(tmp_path))
    old = verify(tmp_path)
    root = tmp_path / "fx"
    before = committed_state(tmp_path, old)
    # Use the full unchanged fragment budget, but a small fixture-specific cap.
    cap = len(entry_paths(root)) + 256 + 1 + 1 + 1
    monkeypatch.setattr(fx, "MAX_ENTRIES", cap)
    control = Control()
    reached = []

    def hook(state):
        assert len(entry_paths(root)) <= cap
        if state == "pre_commit":
            assert (root / "fx.sqlite3-journal").is_file()
        if state == point:
            reached.append(state)
            if cancel:
                control.request_cancel(2, None)
            else:
                raise RuntimeError("injected_f01")

    with pytest.raises((RuntimeError, ValueError), match="injected_f01|ingest_cancelled"):
        ingest(
            tmp_path,
            source(tmp_path, WIRE * 3, origin=HOUR),
            limits=replace(Limits(), batch=1),
            control=control,
            hook=hook,
        )
    assert reached == [point]
    assert len(entry_paths(root)) <= cap
    assert committed_state(tmp_path, old) == before
    assert verify(tmp_path, old["revision_id"]) == old
    # Simulate restart recovery without deleting stages/orphans or rewriting metadata.
    assert verify(tmp_path, old["revision_id"]) == old
