"""Persistence/ownership/restore oracles; the accepted PR09A math is not repeated."""

from dataclasses import replace
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import threading
import time
from uuid import uuid4

import pytest

from liqva import backup
from liqva import study_history as h
from liqva.storage import Limits, Store, canonical
from scripts.event_study_example import example_result
from tests.integration.test_scoped_backup import seed

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def owned(tmp_path):
    store = Store(tmp_path / "owner")
    try:
        yield store, h.StudyHistory(store)
    finally:
        store.close()


@pytest.fixture
def evidence():
    return h.example_provenance()


def cli(root, action, *args):
    env = {**os.environ, "PYTHONPATH": str(ROOT / "backend")}
    return subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "liqva.study_history",
            action,
            "--owner-root",
            str(root),
            *args,
        ],
        cwd=ROOT,
        env=env,
        capture_output=True,
        timeout=15,
    )


def files(root):
    base = root / "research-v1"
    return {str(p.relative_to(base)): p.read_bytes() for p in base.rglob("*.json")}


def test_exact_duplicate_semantics_lineage_and_sql_immutability(owned, evidence):
    store, history = owned
    result = example_result()
    first = history.save(result, evidence)
    before = files(store.root)
    second = history.save(example_result(), evidence, parent_run_id=first["id"])
    assert first["id"] != second["id"]
    assert first["result_id"] == second["result_id"] == result.payload()["result_id"]
    assert first["output_sha256"] == second["output_sha256"]
    assert second["parent_id"] == first["id"]
    for name, raw in before.items():
        assert files(store.root)[name] == raw
    output = history.show(second["id"])["output"]
    assert output == result.payload()
    event = next(o for o in output["outcomes"] if o["cohort"] == "event")
    assert event["return_ratio"] == "0.100000000000"
    assert isinstance(output["outcomes"][0]["start"]["price"], str)
    assert len(history.list()) == 2
    with store.db() as db:
        for sql in ("UPDATE study_runs SET result_id='oops'", "DELETE FROM study_runs"):
            with pytest.raises(sqlite3.IntegrityError, match="immutable_study_run"):
                db.execute(sql)
    assert history.verify(first["id"])["status"] == "verified"


def test_real_separate_demo_and_read_processes_no_recomputation(tmp_path):
    own = tmp_path / "new owner"
    command = [
        sys.executable,
        "-B",
        "scripts/event_study_example.py",
        "--save-owner-root",
        str(own),
    ]
    first = json.loads(
        subprocess.run(command, cwd=ROOT, capture_output=True, check=True, timeout=15).stdout
    )
    second = json.loads(
        subprocess.run(
            [*command, "--parent-run-id", first["id"]],
            cwd=ROOT,
            capture_output=True,
            check=True,
            timeout=15,
        ).stdout
    )
    assert first["result_id"] == second["result_id"] and first["id"] != second["id"]
    assert len(json.loads(cli(own, "list").stdout)) == 2
    # Read entry point never imports the demo or calls study(), even after a restart.
    env = {**os.environ, "PYTHONPATH": str(ROOT / "backend")}
    script = (
        "import sys; import liqva.domain.event_study as k; "
        "k.study=lambda *a, **kw: (_ for _ in ()).throw(AssertionError('recomputed')); "
        "from liqva.study_history import main; main()"
    )
    read = subprocess.run(
        [
            sys.executable,
            "-B",
            "-c",
            script,
            "show",
            "--owner-root",
            str(own),
            "--run-id",
            second["id"],
        ],
        env=env,
        cwd=ROOT,
        capture_output=True,
        check=True,
        timeout=15,
    )
    value = json.loads(read.stdout)
    assert value["output"] == example_result().payload()
    assert value["record"]["parent_id"] == first["id"]
    assert json.loads(cli(own, "verify", "--run-id", first["id"]).stdout)["status"] == "verified"


def test_old_store_empty_history_and_missing_parent_before_files(owned, evidence):
    store, history = owned
    assert history.list() == []
    with pytest.raises(ValueError, match="study_not_found"):
        history.save(example_result(), evidence, parent_run_id=str(uuid4()))
    assert not (store.root / "research-v1").exists()
    with store.db() as db:
        assert db.execute("PRAGMA user_version").fetchone()[0] == 1
        assert not db.execute("SELECT name FROM sqlite_master WHERE name='study_runs'").fetchall()


@pytest.mark.parametrize("action", ["list", "show", "verify"])
def test_real_owner_contention_and_closed_owner(owned, evidence, action):
    store, history = owned
    row = history.save(example_result(), evidence)
    result = cli(store.root, action, "--run-id", row["id"])
    assert result.returncode != 0 and b"owned_by_app_or_headless" in result.stderr
    store.close()
    assert cli(store.root, action, "--run-id", row["id"]).returncode == 0
    with pytest.raises(ValueError, match="study_owner_closed"):
        history.save(example_result(), evidence)


def test_heavy_busy_no_files_and_same_owner_service(owned, evidence):
    store, history = owned
    with store.heavy:
        with pytest.raises(ValueError, match="heavy_busy"):
            history.save(example_result(), evidence)
    assert not (store.root / "research-v1").exists()
    history.save(example_result(), evidence)  # no second OS owner acquisition


@pytest.mark.parametrize(
    "point", ["admitted", "staged", "published", "schema_ready", "before_commit", "committed"]
)
def test_failures_preserve_existing_results_and_release_heavy(owned, evidence, point):
    store, history = owned
    old = history.save(example_result(), evidence)
    before = files(store.root)

    def fail(stage):
        if stage == point:
            raise RuntimeError("injected")

    with pytest.raises(RuntimeError, match="injected"):
        history.save(example_result(), evidence, hook=fail)
    assert history.show(old["id"])["output"] == example_result().payload()
    assert all(files(store.root)[k] == v for k, v in before.items())
    assert len(history.list()) == (2 if point == "committed" else 1)
    assert not list((store.root / "research-v1").glob(".stage-*"))
    assert store.heavy.acquire(False)
    store.heavy.release()
    history.save(example_result(), evidence)


@pytest.mark.parametrize("point", ["staged", "published", "before_commit", "committed"])
def test_actual_process_crash_restart_commit_boundary(tmp_path, point):
    own = tmp_path / "owner"
    store = Store(own)
    old = h.StudyHistory(store).save(example_result(), h.example_provenance())
    before = files(own)
    store.close()
    script = """
import os, sys
from pathlib import Path
from scripts.event_study_example import example_result
from liqva.storage import Store
from liqva.study_history import StudyHistory, example_provenance
s=Store(Path(sys.argv[1]))
def hook(stage):
    if stage == sys.argv[2]: os._exit(73)
StudyHistory(s).save(example_result(), example_provenance(), hook=hook)
"""
    process = subprocess.run(
        [sys.executable, "-B", "-c", script, str(own), point],
        cwd=ROOT,
        capture_output=True,
        timeout=15,
    )
    assert process.returncode == 73, process.stderr
    store = Store(own)
    try:
        history = h.StudyHistory(store)
        rows = history.list()
        assert len(rows) == (2 if point == "committed" else 1)
        assert history.show(old["id"])["output"] == example_result().payload()
        assert all(files(own)[k] == v for k, v in before.items())
        for row in rows:
            assert history.verify(row["id"])["status"] == "verified"
        history.save(example_result(), h.example_provenance())
    finally:
        store.close()


@pytest.mark.parametrize("name", ["output.json", "manifest.json", "source.json"])
@pytest.mark.parametrize("damage", ["missing", "bytes", "format", "hardlink"])
def test_tampering_missing_format_and_file_links(owned, evidence, tmp_path, name, damage):
    store, history = owned
    row = history.save(example_result(), evidence)
    path = store.root / "research-v1" / row["id"] / name
    if damage == "missing":
        path.unlink()
        error = FileNotFoundError
    elif damage == "bytes":
        path.write_bytes(path.read_bytes().replace(b"study", b"STUDY", 1))
        error = ValueError
    elif damage == "format":
        path.write_bytes(b"[]")
        error = ValueError
    else:
        try:
            os.link(path, tmp_path / "alias")
        except PermissionError:
            pytest.skip("physical hardlinks unavailable in restricted Windows context")
        error = ValueError
    with pytest.raises(error):
        history.show(row["id"])
    with pytest.raises(error):
        history.verify(row["id"])


def test_manifest_binding_even_with_metadata_hash_updated(owned, evidence):
    store, history = owned
    row = history.save(example_result(), evidence)
    path = store.root / "research-v1" / row["id"] / "manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest["protocol_id"] = "different"
    path.write_bytes(canonical(manifest).encode())
    with store.db() as db:
        db.execute("DROP TRIGGER study_runs_no_update")
        db.execute("UPDATE study_runs SET manifest_sha256=?", (h.sha(path.read_bytes()),))
        db.execute(h.TRIGGERS["study_runs_no_update"])
    with pytest.raises(ValueError, match="study_manifest_mismatch"):
        history.show(row["id"])


@pytest.mark.parametrize(
    "identifier", ["../escape", "A" * 36, "00000000-0000-0000-0000-000000000000/../x"]
)
def test_paths_rejected(owned, identifier):
    store, history = owned
    with pytest.raises(ValueError):
        history.show(identifier)
    with pytest.raises(ValueError):
        history.list(after=identifier)
    assert not (store.root / "research-v1").exists()


@pytest.mark.parametrize("limit", [0, 101, True])
def test_page_limits_before_query(owned, limit):
    with pytest.raises(ValueError, match="study_page_limit"):
        owned[1].list(limit=limit)


def test_page_keyset_and_source_provenance(owned, evidence):
    store, history = owned
    rows = [history.save(example_result(), evidence) for _ in range(2)]
    first = history.list(limit=1)
    second = history.list(limit=1, after=first[0]["id"])
    assert sorted([first[0]["id"], second[0]["id"]]) == sorted(r["id"] for r in rows)
    assert history.list(after=second[0]["id"]) == []
    value = history.show(rows[0]["id"])
    profile = value["manifest"]["provenance"]
    assert profile["synthetic"] is True
    assert "not historical qualification" in profile["quality_spec"]
    assert set(profile["source_hashes"]) == set(h.SOURCE_FILES)
    assert value["manifest"]["availability"] == "latest-final-not-point-in-time"
    assert value["output"]["result_id"] != rows[0]["output_sha256"]


def test_payload_snapshot_disk_and_count_admission_before_files(owned, evidence, monkeypatch):
    store, history = owned
    for bad in (
        replace(evidence, source_json=b"x" * (h.MAX_SOURCE + 1)),
        replace(evidence, source_json=b"{}"),
    ):
        with pytest.raises(ValueError):
            history.save(example_result(), bad)
        assert not (store.root / "research-v1").exists()
    store.limits = Limits(cap_bytes=1)
    with pytest.raises(Exception, match="disk_capacity"):
        history.save(example_result(), evidence)
    assert not (store.root / "research-v1").exists()
    store.limits = Limits()
    row = history.save(example_result(), evidence)
    monkeypatch.setattr(h, "MAX_RUNS", 1)
    with pytest.raises(ValueError, match="study_record_limit"):
        history.save(example_result(), evidence)
    assert len(history.list()) == 1 and history.verify(row["id"])["status"] == "verified"


def test_partial_crash_stage_counts_toward_admission_without_becoming_result(
    owned, evidence, monkeypatch
):
    store, history = owned
    orphan = store.root / "research-v1" / (".stage-" + str(uuid4()))
    orphan.mkdir(parents=True)
    (orphan / "output.json").write_bytes(b'{"partial":')
    history.save(example_result(), evidence)
    assert len(history.list()) == 1 and orphan.exists()
    before = files(store.root)
    monkeypatch.setattr(h, "MAX_RUNS", 2)
    with pytest.raises(ValueError, match="study_directory_limit"):
        history.save(example_result(), evidence)
    assert files(store.root) == before


def test_artifact_count_and_payload_bounds(owned, evidence, monkeypatch):
    store, history = owned
    history.save(example_result(), evidence)
    before = files(store.root)
    monkeypatch.setattr(h, "MAX_ARTIFACTS", 3)
    with pytest.raises(ValueError, match="study_artifact_limit"):
        history.save(example_result(), evidence)
    assert files(store.root) == before
    monkeypatch.setitem(h.FILES, "output.json", 10)
    with pytest.raises(ValueError, match="study_artifact_byte_limit"):
        history.save(example_result(), evidence)
    assert files(store.root) == before


def test_directory_symlink_refused(owned, evidence, tmp_path):
    store, history = owned
    target = tmp_path / "elsewhere"
    target.mkdir()
    try:
        (store.root / "research-v1").symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("physical directory symlinks unavailable")
    with pytest.raises(ValueError, match="output_link"):
        history.save(example_result(), evidence)
    assert not list(target.iterdir())


def test_backup_a_restore_history_lineage_after_original_roots_hidden(tmp_path, monkeypatch):
    own, market, _, _ = seed(tmp_path)
    store = Store(own)
    history = h.StudyHistory(store)
    first = history.save(example_result(), h.example_provenance())
    second = history.save(example_result(), h.example_provenance(), parent_run_id=first["id"])
    expected = history.show(second["id"])
    original = backup.opened

    from contextlib import contextmanager

    @contextmanager
    def no_market(root, path):
        assert not path.endswith(".parquet")
        with original(root, path) as handle:
            yield handle

    monkeypatch.setattr(backup, "opened", no_market)
    repo = tmp_path / "backups"
    with store.heavy:
        snap = backup.create_owned(own, market, repo, scope="application")
    store.close()
    assert len([p for p in snap["files"] if "/research-v1/" in p]) == 6
    assert not any(p.endswith(".parquet") for p in snap["files"])
    own.rename(tmp_path / "hidden owner")
    market.rename(tmp_path / "hidden market")
    assert backup.verify_snapshot(repo, snap["snapshot_id"])["status"] == "backup_verified"
    restored = tmp_path / "restored"
    backup.restore(repo, snap["snapshot_id"], restored)
    assert h.show(restored / "owner", second["id"]) == expected
    assert len(h.list_runs(restored / "owner")) == 2
    assert cli(restored / "owner", "verify", "--run-id", first["id"]).returncode == 0
    assert not list(restored.rglob("*.parquet"))


def test_backup_strict_schema_not_broadened(tmp_path):
    own, market, _, _ = seed(tmp_path)
    store = Store(own)
    h.StudyHistory(store).save(example_result(), h.example_provenance())
    store.close()
    with sqlite3.connect(own / "control.sqlite3") as db:
        db.execute("CREATE TABLE arbitrary(path TEXT)")
    with pytest.raises(ValueError, match="unsupported_backup_database_schema"):
        backup.create(own, market, tmp_path / "backups", scope="application")


def test_first_schema_extension_crash_is_transactional(tmp_path):
    own = tmp_path / "owner"
    store = Store(own)
    store.close()
    script = """
import os, sys
from pathlib import Path
from scripts.event_study_example import example_result
from liqva.storage import Store
from liqva.study_history import StudyHistory, example_provenance
s=Store(Path(sys.argv[1]))
def hook(stage):
    if stage == 'schema_ready': os._exit(74)
StudyHistory(s).save(example_result(), example_provenance(), hook=hook)
"""
    process = subprocess.run(
        [sys.executable, "-B", "-c", script, str(own)], cwd=ROOT, capture_output=True, timeout=15
    )
    assert process.returncode == 74
    with sqlite3.connect(own / "control.sqlite3") as db:
        assert not db.execute("SELECT name FROM sqlite_master WHERE name='study_runs'").fetchall()
    store = Store(own)
    try:
        history = h.StudyHistory(store)
        assert history.list() == []
        history.save(example_result(), h.example_provenance())
        assert len(history.list()) == 1
    finally:
        store.close()


def test_logging_never_includes_provenance_payload_or_exception_string(owned, evidence):
    import logging
    from liqva.observability import LOGGER

    captured = []

    class Capture(logging.Handler):
        def emit(self, record):
            captured.append(record.getMessage())

    handler = Capture()
    LOGGER.addHandler(handler)
    before = LOGGER.level
    LOGGER.setLevel(logging.INFO)
    try:

        def fail(stage):
            raise RuntimeError("sentinel-secret-source")

        with pytest.raises(RuntimeError):
            owned[1].save(example_result(), evidence, hook=fail)
        assert "sentinel-secret-source" not in "".join(captured)
        assert [json.loads(w)["event"] for w in captured] == ["study_started", "study_failed"]
        assert json.loads(captured[1])["operation_id"] == json.loads(captured[0])["operation_id"]
    finally:
        LOGGER.removeHandler(handler)
        LOGGER.setLevel(before)


@pytest.mark.parametrize("name", ["control.sqlite3", "writer.lock"])
def test_owner_hardlinks_rejected_before_offline_startup(owned, tmp_path, name):
    store, _ = owned
    store.close()
    path = store.root / name
    try:
        os.link(path, tmp_path / "alias")
    except PermissionError:
        pytest.skip("physical hardlinks unavailable in restricted Windows context")
    before = path.read_bytes()
    result = subprocess.run(
        [
            sys.executable,
            "-B",
            "scripts/event_study_example.py",
            "--save-owner-root",
            str(store.root),
        ],
        cwd=ROOT,
        capture_output=True,
        timeout=15,
    )
    assert result.returncode != 0 and b"study_owner_file_link" in result.stderr
    assert cli(store.root, "list").returncode != 0
    assert path.read_bytes() == before
    assert not (store.root / "research-v1").exists()


def test_untyped_result_and_false_provenance_refused_before_files(owned, evidence):
    store, history = owned
    with pytest.raises(ValueError, match="typed_study_result_required"):
        history.save(example_result().payload(), evidence)
    profile = json.loads(evidence.profile_json)
    profile["dependency_lock_sha256"] = "0" * 64
    with pytest.raises(ValueError, match="study_provenance_mismatch"):
        history.save(example_result(), replace(evidence, profile_json=canonical(profile)))
    assert not (store.root / "research-v1").exists()


def test_unknown_schema_and_manifest_versions_fail_closed(owned, evidence):
    store, history = owned
    row = history.save(example_result(), evidence)
    path = store.root / "research-v1" / row["id"] / "manifest.json"
    value = json.loads(path.read_bytes())
    value["format"] = "future-v2"
    path.write_bytes(canonical(value).encode())
    with store.db() as db:
        db.execute("DROP TRIGGER study_runs_no_update")
        db.execute("UPDATE study_runs SET manifest_sha256=?", (h.sha(path.read_bytes()),))
        db.execute(h.TRIGGERS["study_runs_no_update"])
    with pytest.raises(ValueError, match="study_manifest_mismatch"):
        history.show(row["id"])
    with store.db() as db:
        db.execute("ALTER TABLE study_runs ADD COLUMN extra TEXT")
    with pytest.raises(ValueError, match="study_schema_unsupported"):
        history.list()


def test_corrupt_required_research_backup_preserves_previous_snapshot(tmp_path):
    own, market, _, _ = seed(tmp_path)
    store = Store(own)
    row = h.StudyHistory(store).save(example_result(), h.example_provenance())
    store.close()
    repo = tmp_path / "backups"
    first = backup.create(own, market, repo, scope="application")
    path = own / "research-v1" / row["id"] / "output.json"
    path.unlink()
    with pytest.raises(FileNotFoundError):
        backup.create(own, market, repo, scope="application", previous=first["snapshot_id"])
    own.rename(tmp_path / "hidden owner")
    market.rename(tmp_path / "hidden market")
    assert backup.verify_snapshot(repo, first["snapshot_id"])["status"] == "backup_verified"
    backup.restore(repo, first["snapshot_id"], tmp_path / "restored")
    assert h.show(tmp_path / "restored/owner", row["id"])["output"] == example_result().payload()


@pytest.mark.parametrize("directory", [".stage-", ""])
def test_uuid_collision_never_cleans_or_overwrites_preexisting_directory(
    owned, evidence, monkeypatch, directory
):
    store, history = owned
    identifier = uuid4()
    path = store.root / "research-v1" / (directory + str(identifier))
    path.mkdir(parents=True)
    sentinel = path / "output.json"
    sentinel.write_bytes(b"original-orphan-bytes")
    monkeypatch.setattr(h, "uuid4", lambda: identifier)
    with pytest.raises((ValueError, FileExistsError)):
        history.save(example_result(), evidence)
    assert sentinel.read_bytes() == b"original-orphan-bytes"
    assert history.list() == []


SIDECARS = ("control.sqlite3-wal", "control.sqlite3-shm", "control.sqlite3-journal")


@pytest.mark.parametrize("name", SIDECARS)
@pytest.mark.parametrize("step", ["lstat", "open"])
def test_sidecar_removed_between_check_and_open_is_not_damage(tmp_path, monkeypatch, name, step):
    for file in ("writer.lock", "control.sqlite3", name):
        (tmp_path / file).write_bytes(b"")
    removed = []
    if step == "open":
        original = h.contained_open

        def vanish(root, relative):
            if relative == name:
                (root / relative).unlink()
                removed.append(relative)
            return original(root, relative)

        monkeypatch.setattr(h, "contained_open", vanish)
    else:
        lstat = Path.lstat

        def vanish_lstat(self):
            if self.name == name and not removed:
                self.unlink()
                removed.append(name)
            return lstat(self)

        monkeypatch.setattr(Path, "lstat", vanish_lstat)
    h.check_owner_paths(tmp_path)
    assert removed == [name]


@pytest.mark.parametrize("name", ["writer.lock", "control.sqlite3"])
def test_main_owner_file_removed_between_check_and_open_still_fails(tmp_path, monkeypatch, name):
    for file in ("writer.lock", "control.sqlite3"):
        (tmp_path / file).write_bytes(b"")
    original = h.contained_open

    def vanish(root, relative):
        if relative == name:
            (root / relative).unlink()
        return original(root, relative)

    monkeypatch.setattr(h, "contained_open", vanish)
    with pytest.raises(FileNotFoundError):
        h.check_owner_paths(tmp_path)


@pytest.mark.parametrize("name", SIDECARS)
def test_sidecar_errors_other_than_absence_are_reported(tmp_path, monkeypatch, name):
    for file in ("writer.lock", "control.sqlite3", name):
        (tmp_path / file).write_bytes(b"")
    original = h.contained_open

    def denied(root, relative):
        if relative == name:
            raise PermissionError(13, "denied")
        return original(root, relative)

    monkeypatch.setattr(h, "contained_open", denied)
    with pytest.raises(PermissionError):
        h.check_owner_paths(tmp_path)


def failing_checks(monkeypatch, root, name, code, failures):
    """Fail the first checks of one existing owner file and list every check of it."""
    for file in {"writer.lock", "control.sqlite3", name}:
        (root / file).write_bytes(b"")
    original, checks = h.contained_open, []

    def check(base, relative):
        if relative == name:
            checks.append(relative)
            if len(checks) <= failures:
                raise ValueError(code)
        return original(base, relative)

    monkeypatch.setattr(h, "contained_open", check)
    return checks


@pytest.mark.parametrize("name", SIDECARS)
@pytest.mark.parametrize("code", ["study_owner_file_link", "source_handle_outside_root"])
@pytest.mark.parametrize("failures", [1, 4])
def test_sidecar_replaced_during_check_is_not_damage(tmp_path, monkeypatch, name, code, failures):
    checks = failing_checks(monkeypatch, tmp_path, name, code, failures)
    h.check_owner_paths(tmp_path)
    assert len(checks) == failures + 1


@pytest.mark.parametrize("name", SIDECARS)
@pytest.mark.parametrize("code", ["study_owner_file_link", "source_handle_outside_root"])
def test_sidecar_failing_every_check_is_reported(tmp_path, monkeypatch, name, code):
    checks = failing_checks(monkeypatch, tmp_path, name, code, failures=100)
    with pytest.raises(ValueError, match=code):
        h.check_owner_paths(tmp_path)
    assert len(checks) == 5


@pytest.mark.parametrize("name", ["writer.lock", "control.sqlite3"])
@pytest.mark.parametrize("code", ["study_owner_file_link", "source_handle_outside_root"])
def test_main_owner_file_is_checked_once(tmp_path, monkeypatch, name, code):
    checks = failing_checks(monkeypatch, tmp_path, name, code, failures=1)
    with pytest.raises(ValueError, match=code):
        h.check_owner_paths(tmp_path)
    assert len(checks) == 1


@pytest.mark.parametrize("name", SIDECARS)
def test_hardlinked_sidecar_is_refused(tmp_path, name):
    root = tmp_path / "owner"
    root.mkdir()
    for file in ("writer.lock", "control.sqlite3"):
        (root / file).write_bytes(b"")
    outside = tmp_path / "outside"
    outside.write_bytes(b"")
    try:
        os.link(outside, root / name)
    except OSError:
        pytest.skip("physical hardlinks unavailable in restricted Windows context")
    with pytest.raises(ValueError, match="study_owner_file_link"):
        h.check_owner_paths(root)


@pytest.mark.parametrize("name", SIDECARS)
def test_redirected_sidecar_is_refused(tmp_path, name):
    root = tmp_path / "owner"
    root.mkdir()
    for file in ("writer.lock", "control.sqlite3"):
        (root / file).write_bytes(b"")
    outside = tmp_path / "outside"
    outside.mkdir()
    if sys.platform == "win32":
        import _winapi

        # A junction is a reparse point that needs no symlink privilege.
        _winapi.CreateJunction(str(outside), str(root / name))
    else:
        (root / name).symlink_to(outside)
    with pytest.raises(ValueError, match="output_link"):
        h.check_owner_paths(root)


def test_history_reads_during_writes_report_no_damage(owned, evidence):
    """Connections closing in the writer make SQLite create and drop its sidecar files."""
    store, history = owned
    saved = history.save(example_result(), evidence)["id"]
    stop = threading.Event()
    failures, writes = [], []

    def write():
        try:
            while not stop.is_set():
                with store.db() as db:
                    db.execute("CREATE TABLE IF NOT EXISTS stress(n INTEGER)")
                    db.execute("INSERT INTO stress VALUES (1)")
                writes.append(1)
        except Exception as exc:
            failures.append(exc)

    writer = threading.Thread(target=write)
    writer.start()
    # At least 4s, and on a slow disk until both have done enough, but never over a minute.
    reads, started = 0, time.monotonic()
    try:
        while not failures and (elapsed := time.monotonic() - started) < 60:
            if elapsed >= 4 and reads > 20 and len(writes) > 20:
                break
            assert [row["id"] for row in history.list()] == [saved]
            reads += 1
    finally:
        stop.set()
        writer.join()
    assert not failures
    assert reads > 20 and len(writes) > 20
