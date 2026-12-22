"""Owned streamed publication, compatibility and Backup A, with offline inputs."""

from dataclasses import replace
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
from time import perf_counter
from uuid import uuid4

import pytest

from liqva import backup, study_artifact as codec, study_fixture, study_history as h
from liqva.services.study_jobs import StudyJobs
from liqva.storage import Limits, StorageError, Store, canonical
from liqva.study_job_contract import StudyRequest
from scripts.event_study_example import example_result
from tests.integration.test_scoped_backup import seed
from tests.integration.test_study_jobs import BASE, body, client_at, finished, fixture_reader, login

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture
def small(tmp_path):
    source = h.prepare_streamed_fixture(tmp_path / "staged-input", size=24)
    store = Store(tmp_path / "owner")
    try:
        yield source, store, h.StudyHistory(store)
    finally:
        store.close()


def child(code, *args):
    return subprocess.run(
        [sys.executable, "-B", "-c", code, *map(str, args)],
        env={**os.environ, "PYTHONPATH": os.pathsep.join((str(ROOT / "backend"), str(ROOT)))},
        cwd=ROOT,
        capture_output=True,
        timeout=60,
    )


def concatenate(history, identifier):
    cursor, offset, pages = None, 0, 0
    digest = hashlib.sha256()
    while True:
        page = history.page_streamed(identifier, cursor=cursor)
        assert page.offset == offset and page.rows
        assert len(page.rows) <= codec.MAX_PAGE_ROWS
        assert sum(map(len, page.rows)) <= codec.MAX_PAGE_BYTES
        digest.update(b"".join(page.rows))
        pages += 1
        offset += len(page.rows)
        cursor = page.next_cursor
        if cursor is None:
            assert offset == page.row_count
            return pages, digest.hexdigest()


def sizes(root):
    files = [p for p in root.rglob("*") if p.is_file()]
    return {"files": len(files), "bytes": sum(p.stat().st_size for p in files)}


@pytest.mark.parametrize("streamed", [False, True], ids=["legacy-layout", "streamed-layout"])
def test_source_limit_is_versioned_and_retains_exact_bytes(small, monkeypatch, streamed):
    fixture, store, history = small
    layout = h.STREAM_DIRECTORY if streamed else "research-v1"
    stem = "completed-streamed-study-history" if streamed else "completed-study-history"
    evidence = fixture.provenance if streamed else h.example_provenance()
    result = example_result()
    show = history.show_streamed if streamed else history.show

    def save(provenance, *, parent=None):
        if streamed:
            return history.save_streamed_fixture(
                replace(fixture, provenance=provenance), parent_run_id=parent
            )
        return history.save(result, provenance, parent_run_id=parent)

    def sized(limit):
        sources = json.loads(evidence.source_json)
        profile = json.loads(evidence.profile_json)
        source_file = "backend/liqva/__init__.py"
        sources[source_file] += "\n# "
        sources[source_file] += "x" * (limit - len(canonical(sources).encode()))
        profile["source_hashes"][source_file] = h.sha(sources[source_file].encode())
        source_json = canonical(sources).encode()
        assert len(source_json) == limit
        return h.Provenance(source_json, canonical(profile))

    with monkeypatch.context() as patch:
        patch.setattr(h, "STREAM_FORMAT" if streamed else "FORMAT", stem + "-v1")
        old = save(sized(512 * 1024))
        with pytest.raises(ValueError, match="study_artifact_byte_limit"):
            save(sized(512 * 1024 + 1))
    old_dir = store.root / layout / old["id"]
    old_bytes = {p: p.read_bytes() for p in old_dir.rglob("*") if p.is_file()}
    assert show(old["id"])["manifest"]["format"] == stem + "-v1"

    limit = 1024**2
    expanded = sized(limit)
    new = save(expanded, parent=old["id"])
    new_dir = store.root / layout / new["id"]
    assert show(new["id"])["manifest"]["format"] == stem + "-v2"
    assert (new_dir / "source.json").read_bytes() == expanded.source_json
    assert {p: p.read_bytes() for p in old_bytes} == old_bytes
    assert show(old["id"])["manifest"]["format"] == stem + "-v1"
    if streamed:
        assert concatenate(history, old["id"]) == concatenate(history, new["id"])
        assert (new_dir / "artifact" / codec.OUTCOMES).read_bytes() == (
            fixture.directory / codec.OUTCOMES
        ).read_bytes()
    else:
        assert (new_dir / "output.json").read_bytes() == canonical(result.payload()).encode()
        assert (old_dir / "output.json").read_bytes() == (new_dir / "output.json").read_bytes()

    before = sorted((store.root / layout).iterdir())
    with pytest.raises(ValueError, match="study_(source|artifact)_byte_limit"):
        save(sized(limit + 1))
    assert sorted((store.root / layout).iterdir()) == before
    assert not store.heavy.locked()
    (new_dir / "source.json").write_bytes(sized(limit + 1).source_json)
    with pytest.raises(ValueError, match="study_artifact_byte_limit"):
        show(new["id"])


def test_large_mixed_backup_a_reopens_and_restores_without_market_bytes(tmp_path):
    source = tmp_path / "staged-input"
    start = perf_counter()
    fixture = h.prepare_streamed_fixture(source)
    codec_seconds = round(perf_counter() - start, 3)
    expected = codec.verify_artifact(source)
    assert expected["row_count"] > 2048 and expected["byte_count"] > 1024**2
    own, market, _, _ = seed(tmp_path)
    repo = tmp_path / "repo"
    metrics = {"codec_seconds": codec_seconds, "codec": sizes(source)}
    store = Store(own)
    try:
        history = h.StudyHistory(store)
        legacy = history.save(example_result(), h.example_provenance())
        expected_legacy = history.show(legacy["id"])
        with store.heavy:
            old = backup.create_owned(own, market, repo, scope="application")
        orphan = own / h.STREAM_DIRECTORY / (".stage-" + str(uuid4()))
        orphan.mkdir(parents=True)
        (orphan / "source.json").write_bytes(b"partial")
        admitted = store.admit

        def record_admission(projected):
            metrics["reserved_stage_and_sqlite_bytes"] = projected
            admitted(projected)

        store.admit = record_admission

        def staged(point):
            assert store.heavy.locked() and not store.writer.closed
            if point == "staged":
                current = next(p for p in orphan.parent.glob(".stage-*") if p != orphan)
                metrics["owned_stage"] = sizes(current)
            if point == "before_commit":
                assert history.list_streamed() == []

        start = perf_counter()
        row = history.save_streamed_fixture(fixture, parent_run_id=legacy["id"], hook=staged)
        metrics["save_seconds"] = round(perf_counter() - start, 3)
        assert codec.verify_artifact(source) == expected
        assert history.list() == [legacy]
        assert history.list_streamed() == [row]
        assert history.verify_streamed(row["id"])["status"] == "verified"
        assert history.show_streamed(row["id"])["manifest"]["artifact"] == expected
        metrics["control_db_bytes"] = (own / "control.sqlite3").stat().st_size
        start = perf_counter()
        with store.heavy:
            mixed = backup.create_owned(
                own, market, repo, scope="application", previous=old["snapshot_id"]
            )
        metrics["backup_seconds"] = round(perf_counter() - start, 3)
        metrics["backup_io"] = mixed["statistics"]
    finally:
        store.close()
    required = {p for p in mixed["files"] if p.startswith("owner/research-v2/")}
    assert required == {f"owner/{h.STREAM_DIRECTORY}/{row['id']}/{file}" for file in h.STREAM_FILES}
    assert not any(path.endswith(".parquet") for path in mixed["files"])
    market.rename(tmp_path / "hidden-market")
    source.rename(tmp_path / "hidden-stage")

    reopened = child(
        """
import json, sys
from pathlib import Path
from liqva.storage import Store
from liqva.study_history import StudyHistory
from tests.integration.test_streamed_study_history import concatenate
store = Store(Path(sys.argv[1]))
try:
    h = StudyHistory(store)
    print(json.dumps([h.show_streamed(sys.argv[2]), concatenate(h, sys.argv[2])]))
finally:
    store.close()
""",
        own,
        row["id"],
    )
    assert reopened.returncode == 0, reopened.stderr.decode()
    reopened_metadata, (page_count, content_hash) = json.loads(reopened.stdout)
    assert reopened_metadata["manifest"]["artifact"] == expected
    assert content_hash == expected["content_sha256"]
    metrics["pages"] = page_count
    hashes = reopened_metadata["manifest"]["provenance"]["source_hashes"]
    assert set(hashes) == set(h.STREAM_SOURCE_FILES)
    for path, checksum in hashes.items():
        assert checksum == h.sha((ROOT / path).read_bytes())
    assert (
        reopened_metadata["manifest"]["provenance"]["dependency_lock_sha256"]
        == hashes["requirements.lock"]
    )

    own.rename(tmp_path / "hidden-owner")
    assert backup.verify_snapshot(repo, mixed["snapshot_id"])["status"] == "backup_verified"
    restored = tmp_path / "restored"
    start = perf_counter()
    backup.restore(repo, mixed["snapshot_id"], restored)
    metrics["restore_seconds"] = round(perf_counter() - start, 3)
    metrics["restore"] = sizes(restored)
    assert not list(restored.rglob("*.parquet"))
    store = Store(restored / "owner")
    try:
        restored_history = h.StudyHistory(store)
        assert restored_history.show(legacy["id"]) == expected_legacy
        assert restored_history.show_streamed(row["id"]) == reopened_metadata
        assert concatenate(restored_history, row["id"]) == (page_count, content_hash)
    finally:
        store.close()
    legacy_only = tmp_path / "restored-old"
    backup.restore(repo, old["snapshot_id"], legacy_only)
    assert h.show(legacy_only / "owner", legacy["id"]) == expected_legacy
    print(canonical(metrics))


def test_completed_job_legacy_schema_rollback_then_mixed_public_dto(tmp_path, monkeypatch):
    source = h.prepare_streamed_fixture(tmp_path / "staged-input", size=24)
    fixture_reader(monkeypatch)
    store = Store(tmp_path / "owner")
    service = StudyJobs(store, tmp_path / "market")
    try:
        history = h.StudyHistory(store)
        job = finished(service, service.start("legacy", StudyRequest(**body()))["job_id"])
        assert job["state"] == "succeeded"
        identifier = job["run_id"]
        original = history.show(identifier)
        original_paths = h.artifact_paths(original["record"])
        original_bytes = {path: (store.root / path).read_bytes() for path in original_paths}

        def fail(point):
            if point == "before_commit":
                raise RuntimeError("rollback")

        with pytest.raises(RuntimeError, match="rollback"):
            history.save_streamed_fixture(source, parent_run_id=identifier, hook=fail)
        with h.metadata(store.root) as db:
            assert (
                h.history_schema(db) == 1 and not db.execute("PRAGMA foreign_key_check").fetchall()
            )
        assert history.show(identifier) == original and service.detail(job["job_id"]) == job

        stream = history.save_streamed_fixture(source, parent_run_id=identifier)
        assert service.detail(job["job_id"]) == job
        with store.db() as db:
            assert h.history_schema(db) == 2
            assert db.execute("PRAGMA foreign_key_check").fetchall() == []
            assert db.execute("PRAGMA foreign_key_list(study_jobs)").fetchone()[2] == "study_runs"
            for run in (identifier, stream["id"]):
                with pytest.raises(sqlite3.IntegrityError, match="immutable_study_run"):
                    db.execute("UPDATE study_runs SET created_us=1 WHERE id=?", (run,))
                with pytest.raises(sqlite3.IntegrityError, match="immutable_study_run"):
                    db.execute("DELETE FROM study_runs WHERE id=?", (run,))
        assert history.show(identifier) == original
        assert {path: (store.root / path).read_bytes() for path in original_paths} == original_bytes
        new_job = finished(service, service.start("post-upgrade", StudyRequest(**body()))["job_id"])
        assert new_job["state"] == "succeeded"
    finally:
        service.close()
        store.close()
    with client_at(tmp_path, monkeypatch, qualified=False) as (client, service):
        headers = login(client)
        records = client.get(BASE + "/history", headers=headers, params={"limit": 1}).json()["data"]
        page = client.get(
            BASE + "/history", headers=headers, params={"after": records[0]["id"]}
        ).json()["data"]
        assert {r["id"] for r in records + page} == {identifier, new_job["run_id"]}
        assert all(set(r) == set(original["record"]) for r in records + page)
        assert client.get(f"{BASE}/history/{stream['id']}", headers=headers).status_code == 404
        assert service.detail(job["job_id"]) == job


@pytest.mark.parametrize(
    "point", ["staged", "published", "schema_ready", "before_commit", "committed"]
)
def test_process_exit_boundary_and_restart(small, point):
    source, store, _ = small
    store.close()
    crashed = child(
        """
import os, sys
from pathlib import Path
from liqva.storage import Store
from liqva.study_history import StudyHistory, prepare_streamed_fixture
store = Store(Path(sys.argv[1]))
def hook(point):
    if point == sys.argv[3]:
        os._exit(74)
fixture = prepare_streamed_fixture(Path(sys.argv[2]), size=24)
StudyHistory(store).save_streamed_fixture(fixture, hook=hook)
""",
        store.root,
        source.directory.with_name("child-staged-input"),
        point,
    )
    assert crashed.returncode == 74, crashed.stderr.decode()
    reopened = Store(store.root)
    try:
        records = h.StudyHistory(reopened).list_streamed()
        assert len(records) == int(point == "committed")
        with h.metadata(reopened.root) as db:
            assert h.history_schema(db) == (2 if records else 0)
        [directory] = list((store.root / h.STREAM_DIRECTORY).iterdir())
        assert directory.name.startswith(".stage-") == (point == "staged")
        if records:
            assert (
                h.StudyHistory(reopened).verify_streamed(records[0]["id"])["status"] == "verified"
            )
    finally:
        reopened.close()


def test_shared_capacity_lineage_collisions_and_owner(small, monkeypatch):
    source, store, history = small
    with store.heavy, pytest.raises(ValueError, match="heavy_busy"):
        history.save_streamed_fixture(source)
    with pytest.raises(StorageError, match="writer_busy"):
        Store(store.root)
    with pytest.raises(ValueError, match="study_not_found"):
        history.save_streamed_fixture(source, parent_run_id=str(uuid4()))
    limits = store.limits
    store.limits = Limits(spill_bytes=1)
    with pytest.raises(StorageError, match="disk_capacity"):
        history.save_streamed_fixture(source)
    store.limits = limits
    assert not (store.root / h.STREAM_DIRECTORY).exists()
    base = store.root / h.STREAM_DIRECTORY
    identifier = uuid4()
    orphan = base / (".stage-" + str(identifier))
    orphan.mkdir(parents=True)
    (orphan / "run.json").write_bytes(b"untouched")
    with monkeypatch.context() as patch:
        patch.setattr(h, "uuid4", lambda: identifier)
        with pytest.raises(FileExistsError):
            history.save_streamed_fixture(source)
    assert (orphan / "run.json").read_bytes() == b"untouched"
    first = history.save_streamed_fixture(source)
    second = history.save_streamed_fixture(source, parent_run_id=first["id"])
    assert first["id"] != second["id"] and first["artifact_id"] == second["artifact_id"]
    assert [row["id"] for row in history.list_streamed(limit=1)] == [second["id"]]
    assert [row["id"] for row in history.list_streamed(after=second["id"])] == [first["id"]]
    with pytest.raises(ValueError, match="study_artifact_cursor"):
        history.page_streamed(
            first["id"], cursor=codec.PageCursor(codec.FORMAT + "_" + "f" * 64, 0)
        )
    with pytest.raises(ValueError, match="study_not_found"):
        history.show(first["id"])
    legacy = history.save(example_result(), h.example_provenance(), parent_run_id=second["id"])
    with pytest.raises(ValueError, match="study_not_found"):
        history.show_streamed(legacy["id"])
    with monkeypatch.context() as patch:
        patch.setattr(h, "MAX_RUNS", 4)  # three committed rows plus one incomplete directory
        with pytest.raises(ValueError, match="study_directory_limit"):
            history.save_streamed_fixture(source)
    with monkeypatch.context() as patch:
        patch.setattr(h, "MAX_ARTIFACTS", 18)  # 14 existing files plus five projected
        with pytest.raises(ValueError, match="study_artifact_limit"):
            history.save_streamed_fixture(source)
    with monkeypatch.context() as patch:
        patch.setattr(h, "uuid4", lambda: first["id"])
        with pytest.raises(ValueError, match="study_run_exists"):
            history.save_streamed_fixture(source)
    assert history.show_streamed(first["id"])["record"] == first


@pytest.mark.parametrize("change", ["trigger", "index", "job_schema"])
def test_unknown_schema_rejected_before_publication(small, change):
    source, store, history = small
    history.save(example_result(), h.example_provenance())
    with store.db() as db:
        db.execute(
            {
                "trigger": "DROP TRIGGER study_runs_no_update",
                "index": "CREATE INDEX unknown ON study_runs(format)",
                "job_schema": "CREATE TABLE study_jobs(id TEXT)",
            }[change]
        )
    with pytest.raises(ValueError, match="schema"):
        history.save_streamed_fixture(source)
    assert not (store.root / h.STREAM_DIRECTORY).exists()


def test_published_legacy_orphan_uuid_is_reserved(small, monkeypatch):
    source, store, history = small
    identifier = uuid4()
    published = store.root / "research-v1" / str(identifier)
    published.mkdir(parents=True)
    (published / "manifest.json").write_bytes(b"orphan")
    monkeypatch.setattr(h, "uuid4", lambda: identifier)
    with pytest.raises(ValueError, match="study_run_exists"):
        history.save_streamed_fixture(source)
    assert not (store.root / h.STREAM_DIRECTORY).exists()
    assert (published / "manifest.json").read_bytes() == b"orphan"


def test_fixture_only_and_source_changed_before_copy(small, tmp_path, monkeypatch):
    source, store, history = small
    inputs = study_fixture._inputs

    def unrelated(size):
        protocol, request, quality = inputs(size)
        bars = protocol.series.bars
        identity = json.loads(bars.dataset.identity_json)
        identity["source_profile"] = "native_history"
        foreign_ref = replace(bars.dataset, identity_json=canonical(identity))
        series = replace(protocol.series, bars=replace(bars, dataset=foreign_ref))
        return replace(protocol, series=series), request, quality

    other = tmp_path / "foreign"
    with monkeypatch.context() as patch:
        patch.setattr(study_fixture, "_inputs", unrelated)
        foreign = h.prepare_streamed_fixture(other, size=24)
    with pytest.raises(ValueError, match="fixture_required"):
        history.save_streamed_fixture(foreign)
    with pytest.raises(ValueError, match="fixture_required"):
        history.save_streamed_fixture(other)
    with pytest.raises(ValueError, match="study_fixture_artifact_changed"):
        history.save_streamed_fixture(replace(source, artifact_id=foreign.artifact_id))

    def mutate(point):
        if point == "admitted":
            with (source.directory / codec.OUTCOMES).open("r+b") as handle:
                handle.write(b"x")

    with pytest.raises(ValueError, match="study_artifact_changed"):
        history.save_streamed_fixture(source, hook=mutate)
    assert list((store.root / h.STREAM_DIRECTORY).iterdir()) == []
    assert history.list_streamed() == []


@pytest.mark.parametrize("damage", ["missing_marker", "content", "run", "source", "link"])
def test_required_file_damage_fails_reads_backup_and_restore(tmp_path, damage):
    own, market, _, _ = seed(tmp_path)
    source = h.prepare_streamed_fixture(tmp_path / "staged-input", size=24)
    store = Store(own)
    repo = tmp_path / "repo"
    try:
        history = h.StudyHistory(store)
        row = history.save_streamed_fixture(source)
        with store.heavy:
            prior = backup.create_owned(own, market, repo, scope="application")
        sid = prior["snapshot_id"]
        name = {
            "missing_marker": "artifact/complete",
            "content": "artifact/outcomes.jsonl",
            "run": "run.json",
            "source": "source.json",
            "link": "artifact/manifest.json",
        }[damage]
        logical = f"owner/{h.STREAM_DIRECTORY}/{row['id']}/{name}"
        files = (
            own / logical.removeprefix("owner/"),
            repo / prior["files"][logical]["storage"],
        )

        def break_file(path):
            raw = path.read_bytes()
            if damage == "missing_marker":
                path.unlink()
            elif damage == "link":
                outside = tmp_path / ("linked-" + str(uuid4()))
                outside.write_bytes(raw)
                os.link(outside, path.with_name("linked"))
                path.with_name("linked").replace(path)
            else:
                path.write_bytes(b"x" + raw[1:])

        try:
            break_file(files[0])
        except OSError as exc:
            if damage == "link" and getattr(exc, "winerror", None) in (5, 1314):
                pytest.skip("physical hardlinks unavailable in this execution context")
            raise
        with pytest.raises((FileNotFoundError, ValueError)):
            history.page_streamed(row["id"])
        with store.heavy, pytest.raises((FileNotFoundError, ValueError)):
            backup.create_owned(own, market, repo, scope="application", previous=sid)
        assert backup.verify_snapshot(repo, sid)["status"] == "backup_verified"
        assert [p.name for p in (repo / "snapshots").iterdir()] == [sid]
        break_file(files[1])
        with pytest.raises((FileNotFoundError, ValueError)):
            backup.verify_snapshot(repo, sid)
        destination = tmp_path / "restored-damaged"
        with pytest.raises((FileNotFoundError, ValueError)):
            backup.restore(repo, sid, destination)
        assert not destination.exists()
    finally:
        store.close()


def add_runs(store, source_id, runs):
    """Saved rows with chosen ids and times; listing reads the catalog, not the artifacts."""
    columns = h.STREAM_COLUMNS
    with store.db() as db:
        for identifier, created_us in runs:
            db.execute(
                f"INSERT INTO study_runs({columns}) SELECT {columns.replace('created_us', '?')} "
                "FROM study_runs WHERE id=?".replace("SELECT id,", "SELECT ?,"),
                (identifier, created_us, source_id),
            )


@pytest.mark.parametrize("streamed", [False, True], ids=["legacy", "streamed"])
def test_history_is_newest_first_with_stable_pages(small, streamed):
    source, store, history = small
    streamed_id = history.save_streamed_fixture(source)["id"]
    legacy_id = history.save(example_result(), h.example_provenance())["id"]
    mine, other = (streamed_id, legacy_id) if streamed else (legacy_id, streamed_id)
    listing = history.list_streamed if streamed else history.list

    def run(n):
        return f"{n:08x}-0000-4000-8000-000000000000"

    # The id order contradicts time; three runs share one microsecond across a page border.
    times = {run(9): 10, run(1): 40, run(5): 20, run(2): 20, run(7): 20, run(3): 30}
    add_runs(store, mine, times.items())
    expected = [mine, run(1), run(3), run(7), run(5), run(2), run(9)]
    assert [row["id"] for row in listing()] == expected
    for limit in (1, 2, 3, 4):
        seen, after = [], None
        while page := listing(after=after, limit=limit):
            seen += [row["id"] for row in page]
            after = page[-1]["id"]
        assert seen == expected

    first = [row["id"] for row in listing(limit=4)]
    newest = run(4)
    with store.db() as db:
        (latest,) = db.execute("SELECT max(created_us) FROM study_runs").fetchone()
    add_runs(store, mine, [(newest, latest + 1)])
    assert first + [row["id"] for row in listing(after=first[-1])] == expected
    assert listing(limit=1)[0]["id"] == newest
    assert listing(after=run(9)) == []
    for unknown in (str(uuid4()), other):
        with pytest.raises(StorageError, match="^invalid_cursor$"):
            listing(after=unknown)


def test_history_cursor_needs_a_saved_run(tmp_path, monkeypatch):
    unknown = str(uuid4())
    with client_at(tmp_path, monkeypatch, qualified=False) as (client, service):
        headers = login(client)
        for path in (BASE + "/history", BASE + "/streamed/history"):
            response = client.get(path, headers=headers, params={"after": unknown})
            assert response.status_code == 400
            assert response.json()["error"]["code"] == "invalid_cursor"
        history = h.StudyHistory(service.store)
        first = history.save(example_result(), h.example_provenance())["id"]
        second = history.save(example_result(), h.example_provenance())["id"]
        rows = client.get(BASE + "/history", headers=headers).json()["data"]
        assert [row["id"] for row in rows] == [second, first]
        root = service.store.root
    code = "from liqva.study_history import main; main()"
    listed = child(code, "list", "--owner-root", root, "--after", second)
    assert listed.returncode == 0, listed.stderr
    assert [row["id"] for row in json.loads(listed.stdout)] == [first]
    refused = child(code, "list", "--owner-root", root, "--after", unknown)
    assert refused.returncode != 0 and b"invalid_cursor" in refused.stderr
