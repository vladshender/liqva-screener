"""Tiny offline restores: literal facts, WAL, incremental references and failure gates."""

from contextlib import closing, contextmanager
from dataclasses import replace
from datetime import date
import json
import os
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys

import pytest

from liqva import backup as b
from liqva.crypto_ingest import Control, connect, ingest, writer_root
from liqva.dataset_pins import create_owned, read_facts, resolve, show
from liqva.domain.v2 import MarketType
from liqva.historical_sync import Config, open_progress
from liqva.ownership import owner
from liqva.storage import Limits, Store, canonical
from tests.integration.test_crypto_ingest import FIRST, ID, LAST, row, source

FACT = [ID, "1735689600007000", "123.00000001", "0.12345678", False, FIRST, LAST]
SECOND = ["2", "1735776000007000", "124.25000000", "0.20000000", False, FIRST, LAST]


def seed(tmp: Path, symbol="BTCUSDT", market=MarketType.SPOT):
    own = tmp / "owner's стан [A]"
    store = Store(own)
    store.close()
    root = tmp / "market's дані [B]"
    item = source(tmp, [row(market=market)], symbol=symbol, market=market)
    rev = ingest(item, root)["revision_id"]
    pin = create_owned(root, item.series.id, rev)
    return own, root, item.series.id, pin


def append(tmp, root, series, market=MarketType.SPOT, symbol="BTCUSDT"):
    item = source(
        tmp,
        [row("2025-01-02", market=market, event_id="2", price="124.25", qty="0.2")],
        symbol=symbol,
        market=market,
        period="2025-01-02",
        name="second",
    )
    return create_owned(root, series, ingest(item, root)["revision_id"])


def facts(root, pin):
    return read_facts(root, pin["pin_id"], "2025-01-01", "2025-01-03")


def make(own, root, repo, series=None, **kwargs):
    return b.create(
        own,
        root,
        repo,
        scope="market" if series else "application",
        selected_series=[series] if series else None,
        **kwargs,
    )


def mutate_manifest(repo, sid, change):
    path = repo / "snapshots" / sid / "manifest.json"
    value = json.loads(path.read_text())
    change(value)
    path.write_text(canonical(value))
    path.with_name("COMPLETE.json").write_text(
        canonical({"sha256": b.digest(canonical(value).encode())})
    )


def test_application_excludes_market_without_opening_it_and_restores(tmp_path, monkeypatch):
    own, root, series, pin = seed(tmp_path)
    pin_b = append(tmp_path, root, series)
    # No extension-based exclusion: manifest.json is an actual required app artifact.
    # Block every market open, including stat-based full-tree scans of source.
    original = b.opened

    @contextmanager
    def guarded(base, path):
        assert not path.endswith(".parquet"), "A must not read market bytes"
        with original(base, path) as handle:
            yield handle

    monkeypatch.setattr(b, "opened", guarded)
    repo = tmp_path / "app backups"
    snap = make(own, root, repo)
    assert snap["external_market_refs"]
    assert not any(p.endswith(".parquet") for p in snap["files"])
    root.rename(tmp_path / "unavailable source")
    own.rename(tmp_path / "unavailable owner")
    assert b.verify_snapshot(repo, snap["snapshot_id"])["market"] == "excluded"
    restored = tmp_path / "restored app"
    b.restore(repo, snap["snapshot_id"], restored)
    for p in (pin, pin_b):
        assert show(restored / "market", p["pin_id"]) == p
        assert resolve(restored / "market", p["pin_id"])[0] == p
        result = facts(restored / "market", p)
        assert result["status"] == "unavailable" and "facts" not in result
    assert not list(restored.rglob("*.parquet"))
    assert (restored / "owner/control.sqlite3").is_file()
    assert b.retention_preview(repo)["mode"] == "preview_only"


@pytest.mark.parametrize("market", [MarketType.SPOT, MarketType.PERP])
@pytest.mark.parametrize("symbol", ["BTCUSDT", "ETHUSDT", "SOLUSDT"])
def test_market_two_snapshots_new_root_independent_facts(tmp_path, market, symbol):
    own, root, series, pin_a = seed(tmp_path, symbol, market)
    repo = tmp_path / "market backups"
    first = make(own, root, repo, series)
    pin_b = append(tmp_path, root, series, market, symbol)
    second = make(own, root, repo, series, previous=first["snapshot_id"])
    old_parts = {k: v for k, v in first["files"].items() if k.endswith(".parquet")}
    assert len(old_parts) == 1
    for path, item in old_parts.items():
        assert second["files"][path] == item  # original physical storage, no hard link/copy
        assert not (repo / "snapshots" / second["snapshot_id"] / "files" / path).exists()
    added = {k: v for k, v in second["files"].items() if k not in first["files"]}
    assert sum(p.endswith(".parquet") for p in added) == 1
    assert second["statistics"]["reused_files"] >= 3
    assert second["statistics"]["verified_reuse_bytes"] >= sum(
        v["size"] for v in old_parts.values()
    )
    assert len(list(repo.rglob("*.parquet"))) == 2
    original_a, manifest_a = resolve(root, pin_a["pin_id"])
    original_b, manifest_b = resolve(root, pin_b["pin_id"])
    root.rename(tmp_path / "source made unavailable")
    own.rename(tmp_path / "owner made unavailable")
    restored = tmp_path / "restored market"
    b.restore(repo, second["snapshot_id"], restored)
    assert resolve(restored / "market", pin_a["pin_id"]) == (original_a, manifest_a)
    assert resolve(restored / "market", pin_b["pin_id"]) == (original_b, manifest_b)
    assert facts(restored / "market", pin_a)["facts"] == [FACT]
    assert facts(restored / "market", pin_b)["facts"] == [FACT, SECOND]
    with closing(connect(restored / "market")) as db:
        assert db.execute("SELECT active_id FROM series WHERE id=?", [series]).fetchone() == (
            pin_b["revision_id"],
        )
        assert db.execute("SELECT count(*) FROM revisions").fetchone() == (2,)
    # First snapshot is still independently restorable, without second snapshot metadata.
    old_restore = tmp_path / "old snapshot"
    b.restore(repo, first["snapshot_id"], old_restore)
    assert facts(old_restore / "market", pin_a)["facts"] == [FACT]
    assert b.verify_snapshot(repo, second["snapshot_id"])["status"] == "backup_verified"


def test_scope_selection_preserves_other_pin_metadata_as_external(tmp_path):
    own, root, series, pin = seed(tmp_path)
    item = source(tmp_path, [row()], symbol="SOLUSDT", name="sol")
    other = create_owned(root, item.series.id, ingest(item, root)["revision_id"])
    repo = tmp_path / "repo"
    snap = make(own, root, repo, series)
    assert len(snap["external_market_refs"]) == 1
    restored = tmp_path / "restore"
    b.restore(repo, snap["snapshot_id"], restored)
    assert facts(restored / "market", pin)["facts"] == [FACT]
    assert show(restored / "market", other["pin_id"]) == other
    assert facts(restored / "market", other)["status"] == "unavailable"


def test_pair_databases_wal_and_explicit_owner_rebind(tmp_path):
    own, root, series, pin = seed(tmp_path)
    cfg = Config(
        own,
        root,
        date(2025, 1, 1),
        date(2025, 1, 3),
        (("BTCUSDT", "spot", "no-header"),),
        enabled=True,
    )
    settings = tmp_path / "explicit sync settings.json"
    settings.write_text(canonical(cfg.payload()))
    with (
        closing(open_progress(cfg)) as sync,
        closing(sqlite3.connect(own / "control.sqlite3")) as legacy,
        closing(connect(root)) as v2,
    ):
        for db in (sync, legacy, v2):
            db.execute("PRAGMA wal_autocheckpoint=0")
        with sync:
            sync.execute(
                "INSERT INTO objects VALUES('test','running',1,0,NULL,NULL,?,?)",
                [series, pin["revision_id"]],
            )
        with v2:
            v2.execute("INSERT INTO jobs VALUES('job',?,'source','running',NULL,NULL)", [series])
        with legacy:
            legacy.execute("PRAGMA journal_mode=WAL")
            legacy.execute(
                "INSERT INTO import_jobs(id,request_key,body_hash,source_id,state,created_us,heartbeat_us) VALUES('legacy','key','hash','source','running',1,1)"
            )
        repo = tmp_path / "repo"
        snap = make(own, root, repo, settings=settings)
        assert (root / "crypto-v2.sqlite3-wal").stat().st_size > 0
        assert v2.execute("SELECT state FROM jobs WHERE id='job'").fetchone() == ("running",)
    restored = tmp_path / "restored pair"
    b.restore(repo, snap["snapshot_id"], restored)
    for path, query, expected in (
        ("market/crypto-v2.sqlite3", "SELECT state FROM jobs WHERE id='job'", "interrupted"),
        ("owner/control.sqlite3", "SELECT state FROM import_jobs WHERE id='legacy'", "interrupted"),
        ("market/sync.sqlite3", "SELECT state FROM objects WHERE key='test'", "retry"),
        ("market/sync.sqlite3", "SELECT owner FROM binding", str(restored / "owner")),
    ):
        with closing(sqlite3.connect(restored / path)) as db:
            assert db.execute(query).fetchone() == (expected,)
    restored_cfg = json.loads((restored / "sync-config.json").read_text())
    assert restored_cfg["enabled"] is False
    assert restored_cfg["owner_root"] == str(restored / "owner")
    assert show(restored / "market", pin["pin_id"]) == pin
    # Backup retains original binding/job state; restoration did not rewrite snapshot bytes.
    assert b.verify_snapshot(repo, snap["snapshot_id"])["status"] == "backup_verified"


@pytest.mark.parametrize(
    "mode", ["missing", "corrupt", "version", "omission", "external", "path", "marker"]
)
def test_required_corruption_and_manifest_tampering_rejected(tmp_path, mode):
    own, root, _, _ = seed(tmp_path)
    repo = tmp_path / "repo"
    snap = make(own, root, repo)
    sid = snap["snapshot_id"]
    manifest_key = next(k for k in snap["files"] if k.endswith("manifest.json"))
    if mode in ("missing", "corrupt"):
        path = repo / snap["files"][manifest_key]["storage"]
        path.unlink() if mode == "missing" else path.write_bytes(b"corrupt")
    elif mode == "marker":
        (repo / "snapshots" / sid / "manifest.json").write_text("{}")
    else:

        def change(value):
            if mode == "version":
                value["policy"] = "unknown-v99"
            elif mode == "omission":
                del value["files"][manifest_key]
            elif mode == "external":
                value["external_market_refs"] = {}
            else:
                value["files"][manifest_key]["storage"] = "../escape"

        mutate_manifest(repo, sid, change)
    with pytest.raises((ValueError, OSError)):
        b.verify_snapshot(repo, sid)
    dest = tmp_path / "restore"
    with pytest.raises((ValueError, OSError)):
        b.restore(repo, sid, dest)
    assert not dest.exists()


def test_missing_required_source_manifest_and_excluded_market(tmp_path):
    own, root, series, pin = seed(tmp_path)
    _, manifest = resolve(root, pin["pin_id"])
    part = root / next(iter(manifest["partitions"].values()))["path"]
    part.unlink()
    app = make(own, root, tmp_path / "app")
    assert app["claims"]["market"] == "excluded"
    with pytest.raises(FileNotFoundError):
        make(own, root, tmp_path / "market", series)
    (root / ("revision-" + pin["revision_id"]) / "manifest.json").unlink()
    with pytest.raises(FileNotFoundError):
        make(own, root, tmp_path / "missing app")


@pytest.mark.parametrize("failure", ["cancel", "full", "corrupt_reuse", "hook"])
def test_failed_second_snapshot_preserves_first(tmp_path, failure):
    own, root, series, pin = seed(tmp_path)
    repo = tmp_path / "repo"
    first = make(own, root, repo, series)
    before = {p: p.read_bytes() for p in repo.rglob("*") if p.is_file()}
    control = Control()
    options = {}
    broken = None
    if failure == "cancel":
        options["hook"] = lambda point: control.cancel() if point == "verified" else None
    elif failure == "full":
        options["limits"] = replace(Limits(), free_floor=10**30)
    elif failure == "corrupt_reuse":
        # An independent second repository candidate is corrupted; first snapshot remains usable.
        second_repo = tmp_path / "candidate"
        shutil.copytree(repo, second_repo)
        broken = second_repo / next(
            v["storage"] for k, v in first["files"].items() if k.endswith(".parquet")
        )
        raw = broken.read_bytes()
        broken.write_bytes(b"X" * len(raw))
        repo = second_repo
    else:

        def crash(point):
            if point == "before_publish":
                raise OSError("synthetic disk-full")

        options["hook"] = crash
    with pytest.raises((ValueError, OSError)):
        make(own, root, repo, series, previous=first["snapshot_id"], control=control, **options)
    assert len(list((repo / "snapshots").iterdir())) == 1
    assert not list(repo.glob(".stage-*"))
    for path, raw in before.items():
        assert path.read_bytes() == raw
    restored = tmp_path / "still valid"
    b.restore(tmp_path / "repo", first["snapshot_id"], restored)
    assert facts(restored / "market", pin)["facts"] == [FACT]


@pytest.mark.parametrize("point", ["restored_bytes_verified", "before_restore_publish"])
def test_interrupted_restore_and_nonempty_refusal(tmp_path, point):
    own, root, _, _ = seed(tmp_path)
    repo = tmp_path / "repo"
    snap = make(own, root, repo)
    dest = tmp_path / "new"

    def fail(stage):
        if stage == point:
            raise OSError("interrupted")

    with pytest.raises(OSError):
        b.restore(repo, snap["snapshot_id"], dest, hook=fail)
    assert not dest.exists() and not list(tmp_path.glob(".restore-*"))
    dest.mkdir()
    (dest / "original").write_text("keep")
    with pytest.raises(ValueError, match="restore_new_empty_root_required"):
        b.restore(repo, snap["snapshot_id"], dest)
    assert (dest / "original").read_text() == "keep"


def test_busy_actual_owner_and_v2_and_repository(tmp_path):
    own, root, series, _ = seed(tmp_path)
    repo = tmp_path / "repo"
    with owner(own), pytest.raises(ValueError, match="owned_by_app_or_headless"):
        make(own, root, repo, series)
    with writer_root(root), pytest.raises(ValueError, match="writer_busy"):
        make(own, root, repo, series)
    with (
        b.repository(repo, create=True),
        pytest.raises(ValueError, match="owned_by_app_or_headless"),
    ):
        make(own, root, repo, series)
    command = [
        sys.executable,
        "-B",
        "scripts/scoped_backup.py",
        "create",
        "--owner-root",
        str(own),
        "--root",
        str(root),
        "--repository",
        str(repo),
        "--scope",
        "application",
    ]
    with owner(own):
        result = subprocess.run(command, capture_output=True, text=True, timeout=30)
    assert result.returncode == 2 and "owned_by_app_or_headless" in result.stdout


def test_storage_retention_count_unique_and_never_delete(tmp_path):
    own, root, series, _ = seed(tmp_path)
    repo = tmp_path / "repo"
    one = make(own, root, repo, series)
    two = make(own, root, repo, series, previous=one["snapshot_id"])
    three = make(own, root, repo, series, previous=two["snapshot_id"])
    assert three["statistics"]["copied_bytes"] == 0
    (root / "unknown.bin").write_bytes(b"retain")
    before = {p: p.read_bytes() for base in (root, repo) for p in base.rglob("*") if p.is_file()}
    preview = b.retention_preview(repo, keep=2)
    assert preview["older_snapshot_candidates"] == [one["snapshot_id"]]
    assert set(v["storage"] for v in one["files"].values()) <= set(
        preview["protected_shared_files"]
    )
    assert preview["unique_repository_bytes"] == sum(
        p.stat().st_size for p in repo.rglob("*") if p.is_file()
    )
    diag = b.diagnostics(root)
    assert diag["unique_bytes"] == sum(p.stat().st_size for p in root.rglob("*") if p.is_file())
    assert "unknown.bin" in diag["unclassified_protected"]
    assert not diag["deletion_candidates"]
    assert all(p.read_bytes() == raw for p, raw in before.items())


@pytest.mark.parametrize(
    "bad", ["../escape", "/absolute", "C:/escape", "a\\b", "a/../b", "a//b", "a./b"]
)
def test_unsafe_paths_rejected(bad):
    with pytest.raises(ValueError, match="unsafe_backup_path"):
        b.relative(bad)


@pytest.mark.parametrize("kind", ["symlink", "hardlink"])
def test_physical_links_refused(tmp_path, kind):
    own, root, _, pin = seed(tmp_path)
    path = root / ("revision-" + pin["revision_id"]) / "manifest.json"
    original = path.with_name("original.json")
    path.rename(original)
    if kind == "symlink":
        try:
            path.symlink_to(original)
        except OSError:
            pytest.skip("physical symlink creation unavailable for Windows identity")
    else:
        os.link(original, path)
    with pytest.raises(ValueError, match="source_link|backup_file_link"):
        make(own, root, tmp_path / "repo")


@pytest.mark.parametrize("point", ["databases_copied", "verified", "before_publish", "published"])
def test_actual_process_crash_snapshot_atomicity(tmp_path, point):
    own, root, series, pin = seed(tmp_path)
    repo = tmp_path / "repo"
    first = make(own, root, repo, series)
    code = """
import os,sys
from pathlib import Path
from liqva.backup import create
own,root,repo,series,previous,point=sys.argv[1:]
create(Path(own),Path(root),Path(repo),scope='market',selected_series=[series],previous=previous,hook=lambda p: os._exit(71) if p==point else None)
"""
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            code,
            str(own),
            str(root),
            str(repo),
            series,
            first["snapshot_id"],
            point,
        ],
        env={**os.environ, "PYTHONPATH": "backend"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 71, result.stderr
    published = list((repo / "snapshots").iterdir())
    assert len(published) == (2 if point == "published" else 1)
    for path in published:
        b.verify_snapshot(repo, path.name)
    for stage in repo.glob(".stage-*"):
        assert stage.parent == repo  # abandoned stage is never listed as a valid snapshot
    restored = tmp_path / "restore"
    b.restore(repo, first["snapshot_id"], restored)
    assert facts(restored / "market", pin)["facts"] == [FACT]


def test_cli_roundtrip_and_invalid_arguments(tmp_path):
    own, root, _, pin = seed(tmp_path)
    repo = tmp_path / "repo"
    prefix = [sys.executable, "-B", "scripts/scoped_backup.py"]
    result = subprocess.run(
        prefix
        + [
            "create",
            "--root",
            str(root),
            "--owner-root",
            str(own),
            "--repository",
            str(repo),
            "--scope",
            "application",
        ],
        text=True,
        capture_output=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stdout
    sid = json.loads(result.stdout)["snapshot_id"]
    dest = tmp_path / "restored"
    for command, extra in (("verify", []), ("restore", ["--destination", str(dest)])):
        result = subprocess.run(
            prefix + [command, "--repository", str(repo), "--snapshot-id", sid] + extra,
            text=True,
            capture_output=True,
            timeout=30,
        )
        assert result.returncode == 0, result.stdout
    assert show(dest / "market", pin["pin_id"]) == pin
    result = subprocess.run(prefix + ["create"], text=True, capture_output=True, timeout=30)
    assert result.returncode == 2


@pytest.mark.parametrize(
    "case",
    [
        "db_version",
        "schema_type",
        "new_table",
        "missing_origin",
        "db_omission",
        "scope",
        "overlap",
        "unowned_repo",
        "reserve",
    ],
)
def test_schema_completeness_scope_and_destination_admission(tmp_path, case):
    own, root, series, pin = seed(tmp_path)
    repo = tmp_path / "repo"
    if case in ("db_version", "schema_type", "new_table", "missing_origin"):
        pin_b = append(tmp_path, root, series)
        with closing(sqlite3.connect(root / "crypto-v2.sqlite3")) as db, db:
            if case == "db_version":
                db.execute("PRAGMA user_version=99")
            elif case == "schema_type":
                db.execute("ALTER TABLE jobs RENAME TO old_jobs")
                db.execute(
                    "CREATE TABLE jobs(id TEXT PRIMARY KEY,series_id BLOB,source_key TEXT,state TEXT,revision_id TEXT,error TEXT)"
                )
                db.execute("INSERT INTO jobs SELECT * FROM old_jobs")
                db.execute("DROP TABLE old_jobs")
            elif case == "new_table":
                db.execute("CREATE TABLE unknown(value TEXT)")
            else:
                db.execute("DELETE FROM revisions WHERE id=?", [pin["revision_id"]])
                assert pin_b["revision_id"] != pin["revision_id"]
        with pytest.raises(ValueError):
            make(own, root, repo)
    elif case == "db_omission":
        snap = make(own, root, repo)
        mutate_manifest(
            repo, snap["snapshot_id"], lambda m: m["files"].pop("owner/control.sqlite3")
        )
        with pytest.raises(ValueError, match="backup_database_completeness_mismatch"):
            b.verify_snapshot(repo, snap["snapshot_id"])
    elif case == "scope":
        snap = make(own, root, repo, series)
        with pytest.raises(ValueError, match="backup_incremental_scope_mismatch"):
            make(own, root, repo, previous=snap["snapshot_id"])
        with pytest.raises(ValueError, match="explicit_backup_scope_required"):
            b.create(own, root, repo, scope="market")
    elif case == "overlap":
        with pytest.raises(ValueError, match="separate_backup_roots_required"):
            make(own, root, root / "backup")
        snap = make(own, root, repo)
        with pytest.raises(ValueError, match="separate_backup_roots_required"):
            b.restore(repo, snap["snapshot_id"], root / "restore")
    elif case == "unowned_repo":
        repo.mkdir()
        (repo / "original").write_text("retain")
        with pytest.raises(ValueError, match="explicit_new_backup_repository_required"):
            make(own, root, repo)
        assert (repo / "original").read_text() == "retain"
    else:
        snap = make(own, root, repo)
        with pytest.raises(ValueError, match="restore_disk_capacity"):
            b.restore(
                repo,
                snap["snapshot_id"],
                tmp_path / "restore",
                limits=replace(Limits(), free_floor=10**30),
            )
        assert b.verify_snapshot(repo, snap["snapshot_id"])["status"] == "backup_verified"


def test_sigint_handler_keeps_actual_ownership_through_cleanup(tmp_path):
    own, root, series, _ = seed(tmp_path)
    repo = tmp_path / "repo"
    code = """
from pathlib import Path
import signal,sys
from liqva.backup import create
from liqva.crypto_ingest import Control,sigint_cancellation,writer_root
from liqva.ownership import owner
own,root,repo,series=sys.argv[1:]
control=Control()
def hook(point):
    if point=='verified':
        signal.raise_signal(signal.SIGINT)
        for root_path,manager in ((own,owner),(root,writer_root)):
            try:
                with manager(Path(root_path)): pass
            except ValueError: pass
            else: raise AssertionError('owner_released_before_cleanup')
with sigint_cancellation(control):
    try: create(Path(own),Path(root),Path(repo),scope='market',selected_series=[series],control=control,hook=hook)
    except ValueError as exc: assert str(exc)=='ingest_cancelled'
    else: raise AssertionError('cancelled_snapshot_succeeded')
assert not list(Path(repo).glob('.stage-*'))
with owner(Path(own)),writer_root(Path(root)): pass
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", code, str(own), str(root), str(repo), series],
        env={**os.environ, "PYTHONPATH": "backend"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 0, result.stderr
    assert not (repo / "snapshots").exists()


@pytest.mark.parametrize(
    "point", ["restored_bytes_verified", "before_restore_publish", "restore_published"]
)
def test_actual_process_crash_restore_atomicity(tmp_path, point):
    own, root, series, pin = seed(tmp_path)
    repo = tmp_path / "repo"
    snap = make(own, root, repo, series)
    dest = tmp_path / "restore"
    code = """
import os,sys
from pathlib import Path
from liqva.backup import restore
repo,sid,dest,point=sys.argv[1:]
restore(Path(repo),sid,Path(dest),hook=lambda p: os._exit(71) if p==point else None)
"""
    result = subprocess.run(
        [sys.executable, "-B", "-c", code, str(repo), snap["snapshot_id"], str(dest), point],
        env={**os.environ, "PYTHONPATH": "backend"},
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert result.returncode == 71, result.stderr
    assert dest.exists() == (point == "restore_published")
    if dest.exists():
        assert facts(dest / "market", pin)["facts"] == [FACT]
    b.verify_snapshot(repo, snap["snapshot_id"])
