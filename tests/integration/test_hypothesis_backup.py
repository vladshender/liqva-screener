"""Hypothesis runs inside scoped backups: restore, interruption and refusal of altered files."""

import shutil
from uuid import uuid4

import pytest

from liqva import backup
from liqva.hypothesis_history import FILES, MANIFEST
from liqva.services.hypothesis_jobs import HypothesisJobs
from liqva.storage import Store
from tests.integration.test_hypothesis_jobs import finished
from tests.integration.test_scoped_backup import make, mutate_manifest, seed

pytest_plugins = ["tests.integration.test_hypothesis_jobs"]


def completed(store, req):
    jobs = HypothesisJobs(store)
    try:
        job = finished(jobs, "one", req)
        assert job["state"] == "succeeded", job
        return job, jobs.read(job["run_id"])
    finally:
        jobs.close()


def test_restored_run_reads_and_repeats_and_active_jobs_are_interrupted(hypothesis_input, tmp_path):
    store, req = hypothesis_input
    job, detail = completed(store, req)
    states = ("running", "cancel_requested", "failed", "cancelled", "interrupted")
    others = {state: str(uuid4()) for state in states}
    with store.db() as db:
        for state, identifier in others.items():
            db.execute(
                "INSERT INTO hypothesis_jobs VALUES(?,?,?,?,1,1,NULL,NULL,NULL)",
                (identifier, state, "0" * 64, state),
            )
    store.close()
    _, market, _, _ = seed(tmp_path / "seed")
    repo = tmp_path / "repo"
    snap = make(store.root, market, repo)
    prefix = f"owner/hypotheses/{job['run_id']}/"
    assert {p for p in snap["files"] if p.startswith("owner/hypotheses/")} == {
        prefix + name for name in (*FILES, MANIFEST)
    }
    assert backup.verify_snapshot(repo, snap["snapshot_id"])["status"] == "backup_verified"
    restored = tmp_path / "restored"
    backup.restore(repo, snap["snapshot_id"], restored)
    other = Store(restored / "owner")
    try:
        # Before the service starts: its own startup would also interrupt active jobs.
        with other.db() as db:
            rows = {r["id"]: r for r in db.execute("SELECT * FROM hypothesis_jobs")}
        for state, identifier in others.items():
            row = rows[identifier]
            if state in ("running", "cancel_requested"):
                assert (row["state"], row["error"]) == ("interrupted", "restored_interrupted")
            else:
                assert (row["state"], row["error"]) == (state, None)
        shutil.copytree(store.root / "fx-m1", other.root / "fx-m1")
        service = HypothesisJobs(other)
        try:
            assert service.read(job["run_id"]) == detail
            assert service.start("one", req)["run_id"] == job["run_id"]
            again = finished(service, "again", req)
            assert again["state"] == "succeeded"
            for name in FILES:
                assert (service.base / again["run_id"] / name).read_bytes() == (
                    store.root / "hypotheses" / job["run_id"] / name
                ).read_bytes()
        finally:
            service.close()
    finally:
        other.close()


def test_old_copy_without_tables_restores_and_later_copies_reuse_runs(hypothesis_input, tmp_path):
    store, req = hypothesis_input
    with store.db() as db:
        assert not db.execute(
            "SELECT 1 FROM sqlite_master WHERE name LIKE 'hypothesis%'"
        ).fetchall()
    store.close()  # the backup takes the owner lock itself
    _, market, _, _ = seed(tmp_path / "seed")
    repo = tmp_path / "repo"
    old = make(store.root, market, repo)
    reopened = Store(store.root)
    try:
        job, detail = completed(reopened, req)
    finally:
        reopened.close()
    second = make(store.root, market, repo, previous=old["snapshot_id"])
    third = make(store.root, market, repo, previous=second["snapshot_id"])
    events = f"owner/hypotheses/{job['run_id']}/events.jsonl"
    assert third["files"][events] == second["files"][events]
    for number, snap in enumerate((old, second, third)):
        assert backup.verify_snapshot(repo, snap["snapshot_id"])["status"] == "backup_verified"
        restored = tmp_path / f"restored-{number}"
        backup.restore(repo, snap["snapshot_id"], restored)
        other = Store(restored / "owner")
        try:
            service = HypothesisJobs(other)
            if snap is old:
                with other.db() as db:
                    assert db.execute("SELECT count(*) FROM hypothesis_runs").fetchone()[0] == 0
            else:
                assert service.read(job["run_id"]) == detail
            service.close()
        finally:
            other.close()


def alterations(directory):
    """Damage, remove and add every kind of run file, putting the original back each time."""
    for path in sorted(directory.iterdir()):
        name = path.name
        data = path.read_bytes()
        path.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
        yield "damaged " + name
        path.unlink()
        yield "missing " + name
        path.write_bytes(data)
    extra = directory / "extra.json"
    extra.write_bytes(b"{}")
    yield "extra"
    extra.unlink()


def test_damaged_missing_or_extra_run_file_is_refused(hypothesis_input, tmp_path):
    store, req = hypothesis_input
    job, _ = completed(store, req)
    store.close()
    _, market, _, _ = seed(tmp_path / "seed")
    repo = tmp_path / "repo"
    source = store.root / "hypotheses" / job["run_id"]
    for case in alterations(source):
        with pytest.raises((ValueError, OSError)):
            make(store.root, market, repo)
            pytest.fail(case)
        assert not (repo / "snapshots").exists(), case
    snap = make(store.root, market, repo)
    sid = snap["snapshot_id"]
    stored = repo / "snapshots" / sid / "files/owner/hypotheses" / job["run_id"]
    restored = tmp_path / "restored"
    for case in alterations(stored):
        for action in (
            lambda: backup.verify_snapshot(repo, sid),
            lambda: backup.restore(repo, sid, restored),
        ):
            with pytest.raises((ValueError, OSError)):
                action()
                pytest.fail(case)
        assert not restored.exists(), case
    assert backup.verify_snapshot(repo, sid)["status"] == "backup_verified"

    prefix = f"owner/hypotheses/{job['run_id']}/"
    foreign = f"owner/hypotheses/{uuid4()}/result.json"

    def drop(value):
        del value["files"][prefix + "events.jsonl"]

    def add(value):
        value["files"][foreign] = {
            **value["files"][prefix + "result.json"],
            "storage": f"snapshots/{sid}/files/{foreign}",
        }

    path = repo / "snapshots" / sid / "manifest.json"
    original = [(p, p.read_bytes()) for p in (path, path.with_name("COMPLETE.json"))]
    for change in (drop, add):
        mutate_manifest(repo, sid, change)
        with pytest.raises((ValueError, OSError)):
            backup.restore(repo, sid, restored)
        assert not restored.exists()
        for file, data in original:
            file.write_bytes(data)


def test_job_run_link_is_verified(hypothesis_input, tmp_path):
    store, req = hypothesis_input
    completed(store, req)
    _, market, _, _ = seed(tmp_path / "seed")
    with store.db() as db:
        db.execute("UPDATE hypothesis_jobs SET body_hash=?", ("0" * 64,))
    store.close()
    with pytest.raises(ValueError, match="backup_required_artifact_corrupt"):
        make(store.root, market, tmp_path / "repo")
    reopened = Store(store.root)
    try:
        with reopened.db() as db:
            db.execute("DELETE FROM hypothesis_jobs")
    finally:
        reopened.close()
    with pytest.raises(ValueError, match="invalid_hypothesis_link"):
        make(store.root, market, tmp_path / "repo")
