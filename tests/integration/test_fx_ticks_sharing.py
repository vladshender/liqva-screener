"""Many readers or one writer: the tick store across real processes and threads."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import threading

import pytest

from liqva import fx_m1, fx_study, fx_ticks
from liqva.fx_calendar import zone_info
from liqva.services.hypothesis_jobs import HypothesisJobs
from tests.integration.test_fx_ticks import DAY, PROFILE, row, source
from tests.integration.test_hypothesis_jobs import finished
from tests.unit.test_fx_m1 import MIN

pytest_plugins = ["tests.integration.test_hypothesis_jobs"]

BACKEND = str(Path(__file__).resolve().parents[2] / "backend")
READING = "fx_ticks_store_being_read"
IMPORTING = "fx_ticks_import_running"

# Each child announces the point it reached and stays there until its stdin is closed.
PRELUDE = """
import os, sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
from liqva import fx_m1, fx_ticks
root = Path(sys.argv[2])
profile = fx_m1.Profile.mt5("EURUSD", "MetaQuotes-Demo")
def pause():
    print("ready", flush=True)
    sys.stdin.read()
"""
READER = """
with fx_ticks.reader(root, sys.argv[3]) as reader:
    pause()
    assert reader.quality(reader.bounds)
"""
WRITER = """
name = sys.argv[4]
original = getattr(fx_ticks, name)
def paused(*args, **kwargs):
    if name == "_stage":
        pause()
        return original(*args, **kwargs)
    original(*args, **kwargs)
    pause()
setattr(fx_ticks, name, paused)
fx_ticks.ingest(root, Path(sys.argv[3]), profile)
"""
KILLED = """
stage, derive = fx_ticks._stage, fx_ticks._derive_minutes
def spilling(db, *args):
    db.execute("PRAGMA cache_size=1")
    return stage(db, *args)
def killed(*args, **kwargs):
    derive(*args, **kwargs)
    os._exit(23)
fx_ticks._stage, fx_ticks._derive_minutes = spilling, killed
fx_ticks.ingest(root, Path(sys.argv[3]), profile)
"""


def command(script, *args):
    return [sys.executable, "-I", "-c", PRELUDE + script, BACKEND, *map(str, args)]


@contextmanager
def child(script, *args):
    process = subprocess.Popen(
        command(script, *args), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True
    )
    try:
        assert process.stdout.readline().strip() == "ready"
        yield
        process.communicate(timeout=20)
        assert process.returncode == 0
    finally:
        process.kill()
        process.communicate()


@pytest.fixture
def store(tmp_path):
    root = tmp_path / "store"
    pin = fx_ticks.ingest(
        root, source(tmp_path / "first.csv", *(row(f"12:0{n}:00.000") for n in range(3))), PROFILE
    )
    following = source(tmp_path / "next.csv", *(row(f"12:0{n}:00.000") for n in range(2, 5)))
    return root, pin["revision_id"], following


def files(root):
    return {p.name: p.read_bytes() for p in root.iterdir() if p.name != "writer.lock"}


def test_processes_and_threads_read_together(store, tmp_path):
    root, revision, _ = store
    m1_root = tmp_path / "m1"
    bars = tmp_path / "m1.csv"
    bars.write_text(
        f"{fx_m1.HEADER}\n{DAY}\t12:00:00\t1.20000\t1.20000\t1.20000\t1.20000\t1\t0\t3\n",
        encoding="ascii",
    )
    m1 = fx_m1.ingest(m1_root, bars, PROFILE)

    def compare():
        return fx_ticks.reconcile_stores(
            root, revision, m1_root, m1["series_id"], m1["revision_id"]
        )["compared_minutes"]

    together = threading.Barrier(4, timeout=20)

    def read():
        with fx_ticks.reader(root, revision) as reader:
            together.wait()
            return len(reader.quality(reader.bounds))

    with child(READER, root, revision), child(READER, root, revision):
        assert len(list(fx_ticks.active_study_series(root))) == 1
        assert fx_ticks.verify(root)["pass"]
        assert compare() == 1
        with ThreadPoolExecutor(4) as pool:
            assert len({f.result() for f in [pool.submit(read) for _ in range(4)]}) == 1


def test_writer_is_refused_at_once_while_a_reader_is_open(store, monkeypatch):
    root, revision, export = store
    before = files(root)

    def untouched(*_args):
        pytest.fail("a refused import must not read the export")

    def refused():
        for write in (
            lambda: fx_ticks.ingest(root, export, PROFILE),
            lambda: fx_ticks.backfill(root),
        ):
            with pytest.raises(ValueError, match=f"^{READING}$"):
                write()
        assert files(root) == before

    with monkeypatch.context() as patch:
        patch.setattr(fx_ticks, "_stage", untouched)
        with child(READER, root, revision):
            refused()
        with fx_ticks.reader(root, revision):
            refused()
    assert fx_ticks.ingest(root, export, PROFILE)["parent"] == revision


@pytest.mark.parametrize("point", ["_stage", "_derive_minutes"], ids=["start", "before-commit"])
def test_readers_are_refused_during_an_import(store, point):
    root, revision, export = store
    with child(WRITER, root, export, point):
        for read in (
            lambda: list(fx_ticks.active_study_series(root)),
            lambda: fx_ticks.verify(root),
            lambda: fx_ticks.reader(root, revision).__enter__(),
        ):
            with pytest.raises(ValueError, match=f"^{IMPORTING}$"):
                read()
        with pytest.raises(ValueError, match="^owned_by_app_or_headless$"):
            fx_ticks.ingest(root, export, PROFILE)
    assert fx_ticks.verify(root)["revisions"] == 2


def test_killed_import_is_rolled_back_by_the_next_reader(store, tmp_path):
    root, revision, _ = store
    before = files(root)
    export = source(
        tmp_path / "long.csv",
        *(row(f"12:{n // 60 + 2:02}:{n % 60:02}.000") for n in range(3000)),
    )
    killed = subprocess.run(command(KILLED, root, export), stdin=subprocess.DEVNULL, timeout=60)
    assert killed.returncode == 23
    # Partly written pages reached the database, so only the journal can restore it.
    left = files(root)
    assert left[f"{fx_ticks.DATABASE}-journal"][0] != 0
    assert left[fx_ticks.DATABASE] != before[fx_ticks.DATABASE]
    with ThreadPoolExecutor(4) as pool:
        listed = list(pool.map(lambda _: list(fx_ticks.active_study_series(root)), range(4)))
    manifest = revision.removeprefix(fx_ticks.REVISION_PREFIX)
    assert {entry["manifest_sha256"] for [entry] in listed} == {manifest}
    assert files(root) == before
    assert fx_ticks.verify(root) == {"pass": True, "revisions": 1, "series": 1}


def test_reader_cannot_write(store):
    root, *_ = store
    with fx_ticks._database(root) as db, pytest.raises(sqlite3.OperationalError, match="readonly"):
        db.execute("INSERT INTO minute_pending VALUES(1)")


def test_only_a_vanished_journal_passes_the_link_check(store, monkeypatch):
    root, revision, _ = store
    journal = root / f"{fx_ticks.DATABASE}-journal"
    lstat = Path.lstat
    unlinked = {}

    def raced(path):
        info = lstat(root / fx_ticks.DATABASE if path.name in unlinked else path)
        # What Linux reports for a file removed between the lookup and the stat.
        return os.stat_result((*info[:3], 0, *info[4:])) if path.name in unlinked else info

    monkeypatch.setattr(Path, "lstat", raced)
    unlinked[journal.name] = True
    with fx_ticks.reader(root, revision):
        pass
    unlinked.clear()
    unlinked[fx_ticks.DATABASE] = True
    with pytest.raises(ValueError, match="fx_ticks_file_or_link"):
        list(fx_ticks.active_study_series(root))
    unlinked.clear()
    other = root / "other"
    other.write_bytes(b"")
    os.link(other, journal)
    with pytest.raises(ValueError, match="fx_ticks_file_or_link"):
        list(fx_ticks.active_study_series(root))


def test_readers_racing_with_imports_see_whole_revisions(store, tmp_path):
    root, *_ = store
    stop = threading.Event()

    def poll():
        seen = set()
        while not stop.is_set():
            try:
                [entry] = fx_ticks.active_study_series(root)
                seen.add(entry["coverage"]["observed_minutes"])
            except ValueError as exc:
                assert str(exc) == IMPORTING
        return seen

    with ThreadPoolExecutor(3) as pool:
        polls = [pool.submit(poll) for _ in range(3)]
        try:
            expected = {"2"}
            for n in range(3, 11):
                export = source(
                    tmp_path / f"{n}.csv", row(f"12:{n - 1:02}:00.000"), row(f"12:{n:02}:00.000")
                )
                while True:
                    try:
                        fx_ticks.ingest(root, export, PROFILE)
                        break
                    except ValueError as exc:
                        assert str(exc) == READING
                    assert not any(p.done() for p in polls)
                expected.add(str(n))
        finally:
            stop.set()
        assert set().union(*(p.result() for p in polls)) <= expected
    assert fx_ticks.verify(root)["revisions"] == 9


def test_hypothesis_on_ticks_starts_while_the_store_is_being_checked(hypothesis_input, tmp_path):
    store, req = hypothesis_input
    root = store.root / "fx-m1"
    start, end = int(req.start_us), int(req.end_us)
    lines = []
    for minute in range(start, end + MIN, MIN):
        wall = datetime.fromtimestamp(minute // 1_000_000, timezone.utc).astimezone(
            zone_info(PROFILE.zone)
        )
        price = ("1.00000", "1.00200", "1.00100")[min(2, (minute - start) // MIN // 60)]
        lines.append(row(f"{wall:%H:%M:%S}.000", price, price, day=f"{wall:%Y.%m.%d}"))
    pin = fx_ticks.ingest(root, source(tmp_path / "ticks.csv", *lines), PROFILE)
    [entry] = [e for e in fx_study.list_series(root) if e["series_family"] == fx_ticks.FAMILY]
    ticks = req.model_copy(
        update={
            k: entry[k] for k in ("series_family", "series_id", "revision_id", "manifest_sha256")
        }
    )
    jobs = HypothesisJobs(store)
    try:
        with child(READER, root, pin["revision_id"]):
            job = finished(jobs, "during-check", ticks)
            assert job["state"] == "succeeded", json.dumps(job)
            assert len(fx_study.list_series(root)) == 2
    finally:
        jobs.close()
