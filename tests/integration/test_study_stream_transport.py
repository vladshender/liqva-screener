"""Offline acceptance through the actual streamed Study worker process."""

from collections import Counter
from dataclasses import replace
from decimal import Decimal
from fractions import Fraction
from itertools import batched
import json
import os
import sqlite3
from pathlib import Path
import subprocess
import sys
from time import perf_counter
from uuid import uuid4

from pydantic import ValidationError
import pytest

from liqva import study_artifact as codec
from liqva import backup, study_history as history, study_lifetime
from liqva import study_stream_transport as wire
from liqva.crypto_ingest import Control
from liqva.domain.features import BarRecord, iter_swings
from liqva.services import study_stream as parent
from liqva.services.study_jobs import StudyJobs
from liqva.storage import Limits, StorageError, Store, canonical, file_hash
from liqva.study_fixture import BASE, MAX_TRANSPORT_BARS, MINUTE, transport_bars, transport_inputs
from liqva.study_history import CODEC_FILES, sha
from liqva.study_job_contract import MAX_BARS, MAX_INPUT_BYTES, StreamJob, StudyRequest
from liqva.study_lifetime import WorkerRecoveryBusy, lease
from liqva.study_worker import MAX_LINE, BarFile, encode_bar, stage_bars
from scripts.event_study_example import example_result
from tests.integration.test_scoped_backup import seed
from tests.integration.test_streamed_study_history import child, concatenate
from tests.integration.test_study_jobs import body, client_at, fixture_reader, login, post

SIZE = 20480
SCALE = 10**12


@pytest.fixture
def store(tmp_path):
    store = Store(tmp_path / "owner")
    try:
        yield store
    finally:
        store.close()


def assert_clean(store):
    base = store.root / wire.STAGE_ROOT
    assert not base.exists() or not list(base.iterdir())
    assert not store.heavy.locked()
    assert not store.writer.closed
    with store.db() as db:
        assert (
            db.execute("SELECT name FROM sqlite_master WHERE name LIKE 'study_%'").fetchall() == []
        )


def oracle():
    # Closed-form positions from the fixed price pattern. No kernel helpers.
    def price(i):
        return 120 if i % 32 == 15 else 100 + (i % 32 // 2) % 2

    for i in range(15, SIZE - 1, 32):
        for h in range(1, 6):
            start = i + 1
            end = start + h
            tick = round((Fraction(price(end), price(start)) - 1) * SCALE)
            yield (BASE + i * MINUTE, BASE + (i + 2) * MINUTE + 7, h * MINUTE), (start, end, tick)


@pytest.fixture(scope="module")
def direct_transport(tmp_path_factory):
    protocol, request, quality = transport_inputs(SIZE)

    def records():
        return (BarRecord(protocol.series.bars, b) for b in transport_bars(SIZE, request, quality))

    direct = tmp_path_factory.mktemp("direct-transport") / "artifact"
    expected = codec.write_artifact(
        direct, batched(records(), 113), iter_swings(records(), protocol.series), protocol
    )
    return direct, expected


def test_large_worker_matches_direct_bytes_and_independent_oracle(
    store, direct_transport, monkeypatch
):
    direct, expected = direct_transport
    want = dict(oracle())
    counts = Counter()
    totals = Counter()
    with (direct / codec.OUTCOMES).open("rb") as handle:
        for line in handle:
            row = json.loads(line)
            key = tuple(
                int(row[field]) for field in ("event_time_us", "available_at_us", "horizon_us")
            )
            start, end, ticks = want.pop(key)
            assert (row["cohort"], row["reason"]) == ("event", None)
            for field, i in (("start", start), ("end", end)):
                assert int(row[field]["bar_start_us"]) == BASE + i * MINUTE
                assert int(row[field]["available_at_us"]) == BASE + (i + 1) * MINUTE + 7
            assert Fraction(row["return_ratio"]) * SCALE == ticks
            assert int(row["input_refs"][1]["start_us"]) == key[0]
            counts[key[2]] += 1
            totals[key[2]] += ticks
    assert not want
    for summary in expected["summaries"]:
        horizon = int(summary["horizon_us"])
        if summary["cohort"] == "event":
            assert int(summary["eligible"]) == counts[horizon]
            assert Decimal(summary["mean_return"]) == Decimal(
                f"{round(Fraction(totals[horizon], counts[horizon]))}e-12"
            )
        else:
            assert int(summary["anchors"]) == 0
    assert expected["row_count"] == 3200
    assert expected["byte_count"] > 1024**2

    spawn = parent.spawn_worker
    children = []

    def track(*args, **kwargs):
        child = spawn(*args, **kwargs)
        children.append(child)
        return child

    monkeypatch.setattr(parent, "spawn_worker", track)

    def compare(stage):
        assert children[-1].returncode == 0
        assert store.heavy.locked() and not store.writer.closed
        with pytest.raises(WorkerRecoveryBusy):
            lease(store.root)
        assert stage.manifest_json == (direct / codec.MANIFEST).read_bytes()
        assert stage.bars.count == SIZE and stage.bars.size > 8 * 1024**2
        assert stage.bars.sha256 == file_hash(stage._path.parent / wire.BARS)
        hashes = {name: file_hash(stage._path / name) for name in CODEC_FILES}
        assert hashes == {name: file_hash(direct / name) for name in CODEC_FILES}
        assert "requirements.lock" in json.loads(stage.provenance.source_json)
        page_started = perf_counter()
        page = stage.page()
        page_seconds = perf_counter() - page_started
        assert page.artifact_id == stage.artifact_id and page.next_cursor.offset == 100
        assert len(page.rows) == 100 and sum(map(len, page.rows)) <= codec.MAX_PAGE_BYTES
        with (direct / codec.OUTCOMES).open("rb") as handle:
            assert page.rows == tuple(handle.readline() for _ in range(100))
        disk = sum(file.stat().st_size for file in stage._path.iterdir())
        disk += sum(file.stat().st_size for file in stage._path.parent.iterdir() if file.is_file())
        return stage, hashes, disk, page_seconds

    runs = []
    for batch in (1, 127):
        started = perf_counter()
        stage, hashes, disk, page_seconds = parent.run_fixture(
            store, Control(), compare, size=SIZE, batch=batch
        )
        runs.append((stage.artifact_id, hashes))
        print(
            f"batch={batch} bars={stage.bars.count}/{stage.bars.size} "
            f"outcomes={expected['row_count']}/{expected['byte_count']} "
            f"stage_bytes={disk} total_s={perf_counter() - started:.3f} page_s={page_seconds:.3f}"
        )
        assert disk < parent.PEAK_BYTES
        assert_clean(store)
        with pytest.raises(ValueError, match="stage_closed"):
            stage.page()
    assert runs[0] == runs[1]


def test_full_bar_count_boundary_and_v1_request_cap(store):
    stage = parent.run_fixture(
        store, Control(), lambda handle: handle, size=MAX_TRANSPORT_BARS, batch=wire.MAX_BATCH
    )
    assert stage.bars.count == MAX_TRANSPORT_BARS
    assert json.loads(stage.manifest_json)["row_count"] == 3840
    with pytest.raises(ValueError, match="fixture_size"):
        parent.run_fixture(store, Control(), pytest.fail, size=MAX_TRANSPORT_BARS + 1, batch=1)
    with pytest.raises(ValueError, match="stream_batch"):
        parent.run_fixture(store, Control(), pytest.fail, size=8, batch=wire.MAX_BATCH + 1)
    req = body()
    start = int(req["start_us"])
    StudyRequest.model_validate({**req, "end_us": str(start + MAX_BARS * MINUTE)})
    with pytest.raises(ValidationError, match="study_bounds"):
        StudyRequest.model_validate({**req, "end_us": str(start + (MAX_BARS + 1) * MINUTE)})
    assert (MAX_BARS, MAX_INPUT_BYTES, wire.MAX_BARS_BYTES) == (
        4096,
        8 * 1024**2,
        32 * 1024**2,
    )
    assert_clean(store)


def test_staged_row_and_byte_boundaries(tmp_path):
    _, request, quality = transport_inputs(8)
    bar = next(transport_bars(8, request, quality))
    base = replace(bar, bar=replace(bar.bar, reasons=""))
    line = replace(base, bar=replace(base.bar, reasons="x" * (MAX_LINE - len(encode_bar(base)))))
    assert len(encode_bar(line)) == MAX_LINE
    path = tmp_path / wire.BARS
    staged = stage_bars(path, [(line, line)], lambda: None, max_bars=2, max_bytes=2 * MAX_LINE)
    assert staged.size == 2 * MAX_LINE and staged.count == 2
    wire.verify_bars(tmp_path, staged, lambda: None)
    for count, cap, rows in (
        (2, 2 * MAX_LINE - 1, (line, line)),
        (1, 2 * MAX_LINE, (line, line)),
        (1, 2 * MAX_LINE, (replace(line, bar=replace(line.bar, reasons=line.bar.reasons + "x")),)),
    ):
        path.unlink()
        with pytest.raises(ValueError, match="study_input_limit"):
            stage_bars(path, [rows], lambda: None, max_bars=count, max_bytes=cap)
    path.write_bytes(b"x" * (MAX_LINE + 1) + b"\n")
    with pytest.raises(ValueError, match="study_input_limit"):
        wire.verify_bars(tmp_path, BarFile(1, path.stat().st_size, file_hash(path)), lambda: None)


def test_actual_streamed_input_byte_cap(tmp_path):
    _, request, quality = transport_inputs(8)
    bar = next(transport_bars(8, request, quality))
    base = replace(bar, bar=replace(bar.bar, reasons=""))
    exact_row = replace(
        base, bar=replace(base.bar, reasons="x" * (MAX_LINE - len(encode_bar(base))))
    )
    count = wire.MAX_BARS_BYTES // MAX_LINE
    path = tmp_path / wire.BARS
    staged = stage_bars(
        path, ((exact_row,) for _ in range(count)), lambda: None, max_bytes=wire.MAX_BARS_BYTES
    )
    assert staged.size == wire.MAX_BARS_BYTES
    wire.verify_bars(tmp_path, staged, lambda: None)
    with path.open("ab") as file:
        file.write(b"\n")
    with pytest.raises(ValueError, match="artifact_bytes"):
        wire.verify_bars(tmp_path, staged, lambda: None)


@pytest.mark.parametrize(
    "damage", ["version", "ref", "source", "bars", "resealed-input", "resealed-bars"]
)
def test_actual_child_rejects_bad_inputs(store, monkeypatch, damage):
    spawn = parent.spawn_worker
    children = []

    def modify(lifetime, stage, **kwargs):
        input_path = stage / wire.INPUT
        spec = json.loads(input_path.read_bytes())
        if damage == "bars":
            bars = stage / wire.BARS
            raw = bars.read_bytes()
            bars.write_bytes(raw.replace(b'"100', b'"200', 1))
            assert bars.read_bytes() != raw
        elif damage == "version":
            spec["version"] = "study-worker-input-v1"
        elif damage == "ref":
            spec["protocol"]["series"]["bars"]["dataset"]["manifest_sha256"] = "a" * 64
        elif damage == "source":
            spec["source_sha256"] = "0" * 64
        elif damage == "resealed-input":
            spec["batch"] = 2  # valid bytes, valid worker receipt, foreign parent preparation
        else:
            bars = stage / wire.BARS
            first, rest = bars.read_bytes().split(b"\n", maxsplit=1)
            row = json.loads(first)
            row["bar"]["quote_volume"] = "0"
            bars.write_bytes(codec._encoded(row) + b"\n" + rest)
            spec["bars"]["sha256"] = file_hash(bars)
            spec["bars"]["size"] = bars.stat().st_size
        replaced = codec._encoded(spec)
        input_path.write_bytes(replaced)
        if damage in {"version", "ref", "source"}:
            # Test strict metadata checks past a valid launch binding.
            kwargs["streamed_input_sha256"] = sha(replaced)
        child = spawn(lifetime, stage, **kwargs)
        children.append(child)
        return child

    monkeypatch.setattr(parent, "spawn_worker", modify)
    with pytest.raises(ValueError, match="study_stream_child_failed"):
        parent.run_fixture(store, Control(), pytest.fail, size=80, batch=1)
    assert children[0].returncode not in (None, 0)
    assert_clean(store)


@pytest.mark.parametrize("binding", [None, "unknown-binding", "0" * 64])
def test_actual_child_requires_launch_binding(store, monkeypatch, binding):
    popen = study_lifetime.subprocess.Popen
    invoked = []

    def tamper(arguments, **options):
        if "--streamed-v1" not in arguments:
            return popen(arguments, **options)
        arguments = list(arguments)
        invoked.append(arguments)
        i = arguments.index("--streamed-v1") + 2
        assert len(arguments[i]) == 64
        if binding is None:
            del arguments[i]
        else:
            arguments[i] = binding
        return popen(arguments, **options)

    def inspect(base, base_id, stage, stage_id):
        assert not (stage / wire.ARTIFACT).exists()
        assert not (stage / wire.RECEIPT).exists()
        cleanup(base, base_id, stage, stage_id)

    cleanup = parent._cleanup
    monkeypatch.setattr(study_lifetime.subprocess, "Popen", tamper)
    monkeypatch.setattr(parent, "_cleanup", inspect)
    with pytest.raises(ValueError, match="study_stream_child_failed"):
        parent.run_fixture(store, Control(), pytest.fail, size=80, batch=11)
    assert len(invoked) == 1
    assert_clean(store)


def test_child_rejects_temporary_input_swap_after_parent_preparation(store, monkeypatch):
    genuine = parent.run_fixture(store, Control(), lambda v: v.page(), size=80, batch=11)
    genuine_row = json.loads(genuine.rows[0])
    assert genuine_row["return_ratio"] == "0.000000000000"

    real_spawn, real_wait = parent.spawn_worker, parent._wait
    originals = {}
    observed = []

    def swap(lifetime, stage, **options):
        metadata = stage / wire.INPUT
        bars = stage / wire.BARS
        originals[wire.INPUT], originals[wire.BARS] = metadata.read_bytes(), bars.read_bytes()
        rows = originals[wire.BARS].splitlines(keepends=True)
        changed = json.loads(rows[17])
        for field in ("open", "high", "low", "close"):
            changed["bar"][field] = "103"
        changed["bar"]["quote_volume"] = "103.0000000000000000"
        rows[17] = codec._encoded(changed) + b"\n"
        bars.write_bytes(b"".join(rows))
        spec = json.loads(originals[wire.INPUT])
        spec["bars"] = {"count": len(rows), "size": bars.stat().st_size, "sha256": file_hash(bars)}
        metadata.write_bytes(codec._encoded(spec))
        return real_spawn(lifetime, stage, **options)

    def restore(child, stage, check, stage_id):
        try:
            real_wait(child, stage, check, stage_id)
        finally:
            assert child.returncode is not None
            observed.append(child.returncode)
            for name, raw in originals.items():
                (stage / name).write_bytes(raw)
            if child.returncode == 0:
                manifest = codec.verify_artifact(stage / wire.ARTIFACT)
                (stage / wire.RECEIPT).write_bytes(
                    wire.receipt_bytes(originals[wire.INPUT], manifest)
                )
            else:
                assert not (stage / wire.ARTIFACT).exists()
                assert not (stage / wire.RECEIPT).exists()

    monkeypatch.setattr(parent, "spawn_worker", swap)
    monkeypatch.setattr(parent, "_wait", restore)
    with pytest.raises(ValueError, match="study_stream_child_failed"):
        parent.run_fixture(store, Control(), lambda v: v.page(), size=80, batch=11)
    assert len(observed) == 1 and observed[0] != 0
    assert_clean(store)


@pytest.mark.parametrize(
    ("damage", "error"),
    [
        ("receipt_version", "receipt_mismatch"),
        ("receipt_ref", "receipt_mismatch"),
        ("receipt_large", "stage_size"),
        ("bars_receipt", "bars_identity"),
        ("content_receipt", "artifact_integrity"),
        ("truncate", "content_bytes"),
        ("foreign", "artifact_ref"),
    ],
)
def test_parent_rejects_changes_after_actual_exit(store, monkeypatch, damage, error):
    wait = parent._wait

    def modify(child, stage, check, stage_id):
        wait(child, stage, check, stage_id)
        assert child.returncode == 0
        artifact = stage / wire.ARTIFACT
        content = artifact / codec.OUTCOMES
        receipt_path = stage / wire.RECEIPT
        receipt = json.loads(receipt_path.read_bytes())
        if damage == "receipt_version":
            receipt["version"] = wire.INPUT_VERSION
        elif damage == "receipt_ref":
            receipt["input_ref_id"] = "foreign"
        elif damage == "receipt_large":
            receipt_path.write_bytes(b" " * (wire.MAX_RECEIPT + 1))
            return
        elif damage == "bars_receipt":
            bars = stage / wire.BARS
            bars.write_bytes(bars.read_bytes().replace(b'"100', b'"200', 1))
            receipt["content_sha256"] = file_hash(bars)
        elif damage == "content_receipt":
            raw = content.read_bytes()
            # Swap two valid lines; lengths, summaries and decoded semantics remain valid.
            a, b, rest = raw.split(b"\n", maxsplit=2)
            content.write_bytes(b"\n".join((b, a, rest)))
            receipt["content_sha256"] = file_hash(content)
        elif damage == "truncate":
            content.write_bytes(content.read_bytes()[:-5])
        else:
            for name in CODEC_FILES:
                (artifact / name).unlink()
            artifact.rmdir()
            protocol, request, quality = transport_inputs(81)

            def records():
                return (
                    BarRecord(protocol.series.bars, b) for b in transport_bars(81, request, quality)
                )

            foreign = codec.write_artifact(
                artifact, batched(records(), 2), iter_swings(records(), protocol.series), protocol
            )
            receipt_path.write_bytes(wire.receipt_bytes((stage / wire.INPUT).read_bytes(), foreign))
            return
        receipt_path.write_bytes(codec._encoded(receipt))

    monkeypatch.setattr(parent, "_wait", modify)
    with pytest.raises(ValueError, match=error):
        parent.run_fixture(store, Control(), pytest.fail, size=80, batch=11)
    assert_clean(store)


@pytest.mark.parametrize("missing", [wire.RECEIPT, f"{wire.ARTIFACT}/{codec.COMPLETE}"])
def test_exit_zero_without_receipt_or_complete_marker_is_failure(store, monkeypatch, missing):
    wait = parent._wait

    def remove(child, stage, check, stage_id):
        wait(child, stage, check, stage_id)
        (stage / missing).unlink()

    monkeypatch.setattr(parent, "_wait", remove)
    with pytest.raises(FileNotFoundError):
        parent.run_fixture(store, Control(), pytest.fail, size=80, batch=11)
    assert_clean(store)


def test_peak_admission_counts_orphans_and_checks_before_mutation(store):
    store.limits = Limits(spill_bytes=parent.PEAK_BYTES - 1)
    with pytest.raises(StorageError, match="disk_capacity"):
        parent.run_fixture(store, Control(), pytest.fail, size=8, batch=1)
    base = store.root / wire.STAGE_ROOT
    assert not base.exists()
    orphan = base / str(uuid4())
    orphan.mkdir(parents=True)
    partial = orphan / wire.INPUT
    partial.write_bytes(b"partial")
    exact = parent.PEAK_BYTES + parent.FILE_ALLOWANCE + partial.stat().st_size
    store.limits = Limits(spill_bytes=exact - 1)
    with pytest.raises(StorageError, match="disk_capacity"):
        parent.run_fixture(store, Control(), pytest.fail, size=8, batch=1)
    store.limits = Limits(spill_bytes=exact)
    parent.run_fixture(store, Control(), lambda v: v.page(), size=8, batch=1)
    assert list(base.iterdir()) == [orphan] and partial.read_bytes() == b"partial"
    for _ in range(parent.MAX_STAGES - 1):
        (base / str(uuid4())).mkdir()
    store.limits = Limits()
    with pytest.raises(ValueError, match="stage_limit"):
        parent.run_fixture(store, Control(), pytest.fail, size=8, batch=1)
    assert len(list(base.iterdir())) == parent.MAX_STAGES and not store.heavy.locked()


@pytest.mark.parametrize("damage", ["hardlink", "directory_link"])
def test_orphan_and_cleanup_refuse_physical_links(store, monkeypatch, tmp_path, damage):
    exterior = tmp_path / "unrelated"
    exterior.mkdir()
    target = exterior / codec.OUTCOMES
    target.write_bytes(b"preserve")
    wait = parent._wait
    introduced = []

    def modify(child, stage, check, stage_id):
        wait(child, stage, check, stage_id)
        artifact = stage / wire.ARTIFACT
        if damage == "hardlink":
            path = artifact / codec.OUTCOMES
            path.unlink()
            os.link(target, path)
        else:
            for name in CODEC_FILES:
                (artifact / name).unlink()
            artifact.rmdir()
            path = artifact
            if sys.platform == "win32":
                subprocess.run(
                    ["cmd.exe", "/c", "mklink", "/J", str(path), str(exterior)],
                    check=True,
                    capture_output=True,
                )
            else:
                path.symlink_to(exterior, target_is_directory=True)
        introduced.append(path)

    monkeypatch.setattr(parent, "_wait", modify)
    try:
        with pytest.raises(ValueError, match="file_or_link|output_link"):
            parent.run_fixture(store, Control(), pytest.fail, size=80, batch=11)
        assert len(introduced) == 1 and target.read_bytes() == b"preserve"
        # Both acceptance and the job admission refuse the orphan before a new stage or row.
        with pytest.raises(ValueError, match="file_or_link|output_link"):
            parent.run_fixture(store, Control(), pytest.fail, size=80, batch=11)
        service = StudyJobs(store, None)
        try:
            with pytest.raises(ValueError, match="file_or_link|output_link"):
                service.start_streamed_fixture("unsafe-orphan", size=80, batch=11)
            with store.db() as db:
                assert db.execute("SELECT count(*) FROM study_jobs").fetchone()[0] == 0
        finally:
            service.close()
    finally:
        for path in introduced:
            if damage == "directory_link" and sys.platform == "win32":
                path.rmdir()
            else:
                path.unlink()
    assert target.read_bytes() == b"preserve"


@pytest.mark.parametrize("reason", ["cancel", "timeout", "crash"])
def test_abort_retains_owner_and_heavy_until_actual_reap(store, monkeypatch, reason):
    control = Control()
    spawn = parent.spawn_worker
    cleanup = parent._cleanup
    children = []
    cleaned = []
    observed = []
    original_reap = parent.reap_worker

    def reap(child):
        assert store.heavy.locked() and not store.writer.closed
        observed.append(child)
        original_reap(child)

    def started(*args, **kwargs):
        child = spawn(*args, **kwargs)
        assert child.poll() is None
        children.append(child)
        if reason == "cancel":
            control.cancel()
        elif reason == "timeout":
            clock.expired = True
        else:
            child.kill()
        return child

    class Clock:
        expired = False

        def monotonic(self):
            return parent.RUN_SECONDS + 1 if self.expired else 0

    clock = Clock()

    def clean(*args):
        child = children[0]
        assert child.returncode not in (None, 0)
        assert child.wait(timeout=0) == child.returncode
        assert store.heavy.locked() and not store.writer.closed
        cleaned.append(child)
        cleanup(*args)

    monkeypatch.setattr(parent, "time", clock)
    monkeypatch.setattr(parent, "CANCEL_GRACE", 0)
    monkeypatch.setattr(parent, "spawn_worker", started)
    monkeypatch.setattr(parent, "reap_worker", reap)
    monkeypatch.setattr(parent, "_cleanup", clean)
    error = {"cancel": "ingest_cancelled", "timeout": "stream_timeout", "crash": "child_failed"}[
        reason
    ]
    with pytest.raises(ValueError, match=error):
        parent.run_fixture(store, control, pytest.fail, size=80, batch=11)
    assert cleaned == children
    if reason != "crash":
        assert observed == children
    assert_clean(store)


@pytest.mark.parametrize("phase", ["preparing", "validating", "consuming"])
def test_cancel_in_parent_phases_preserves_lifecycle(store, monkeypatch, phase):
    control = Control()
    records = parent.transport_bars
    verify = codec.verify_artifact

    if phase == "preparing":

        def cancel_during_bars(*args):
            yield next(records(*args))
            control.cancel()
            yield next(records(*args))

        monkeypatch.setattr(parent, "transport_bars", cancel_during_bars)
        monkeypatch.setattr(parent, "spawn_worker", lambda *args, **kw: pytest.fail("spawned"))
    elif phase == "validating":

        def cancel_during_verify(stage, *, check):
            def cancelled():
                control.cancel()
                check()

            return verify(stage, check=cancelled)

        monkeypatch.setattr(codec, "verify_artifact", cancel_during_verify)

    def consumer(stage):
        assert phase == "consuming"
        assert store.heavy.locked() and not store.writer.closed
        control.cancel()
        stage.page()

    with pytest.raises(ValueError, match="ingest_cancelled"):
        parent.run_fixture(store, control, consumer, size=80, batch=2)
    assert_clean(store)


# 02B2 uses the same required CI transport partition as the real-worker 02B1 tests.


def terminal(service, queued, *, streamed=True):
    assert service.thread is not None
    service.thread.join(timeout=75)
    assert not service.thread.is_alive()
    detail = service.detail_streamed if streamed else service.detail
    return detail(queued["job_id"])


def typed_job(size=80, batch=11):
    return StreamJob.prepare(size, batch, sha(wire.source_evidence().source_json))


def test_streamed_job_mixed_backup_and_exact_pages(tmp_path, monkeypatch, direct_transport):
    own, market, _, _ = seed(tmp_path)
    repo = tmp_path / "backup"
    _, expected = direct_transport
    fixture_reader(monkeypatch)
    fixture = history.prepare_streamed_fixture(tmp_path / "old-producer", size=24)
    store = Store(own)
    service = StudyJobs(store, market)
    runs = history.StudyHistory(store)
    measured = {}
    try:
        legacy = terminal(service, service.start("legacy", StudyRequest(**body())), streamed=False)
        assert legacy["state"] == "succeeded"
        legacy_manifest = runs.show(legacy["run_id"])
        old = runs.save_streamed_fixture(fixture)
        old_manifest = runs.show_streamed(old["id"])
        service.native_root = None
        admission = history.admit_stream_publication(store)
        measured["reserve"] = parent.PEAK_BYTES + admission.peak_bytes + parent.FILE_ALLOWANCE
        measured["sqlite_reserve"] = admission.sqlite_bytes

        def trace(point):
            assert store.heavy.locked() and not store.writer.closed
            if point == "staged":
                [worker_stage] = list((own / wire.STAGE_ROOT).iterdir())
                [publication_stage] = (own / history.STREAM_DIRECTORY).glob(".stage-*")
                for tag, path in (
                    ("worker_bytes", worker_stage),
                    ("copy_bytes", publication_stage),
                ):
                    measured[tag] = sum(
                        file.stat().st_size for file in path.rglob("*") if file.is_file()
                    )
            elif point == "before_commit":
                assert service.child.returncode == 0
                assert len(runs.list_streamed()) == 1
                measured["sqlite_and_wal"] = sum(
                    p.stat().st_size for p in own.glob("control.sqlite3*")
                )

        service.hook = trace
        started = perf_counter()
        job = terminal(service, service.start_streamed_fixture("transport", size=SIZE, batch=127))
        measured["publish_seconds"] = round(perf_counter() - started, 3)
        assert job["state"] == "succeeded"
        assert job["run_id"] != job["job_id"]
        assert measured["worker_bytes"] + measured["copy_bytes"] < measured["reserve"]
        manifest = runs.show_streamed(job["run_id"])
        assert manifest["manifest"]["artifact"] == expected
        execution = manifest["manifest"]["execution"]
        assert execution["job_id"] == job["job_id"]
        assert execution["request"] == typed_job(SIZE, 127).payload()
        assert execution["bars"]["count"] == SIZE and execution["bars"]["size"] > 8 * 1024**2
        with store.db() as db:
            assert db.execute("PRAGMA foreign_key_check").fetchall() == []
            assert db.execute("SELECT count(*) FROM study_runs WHERE format=2").fetchone()[0] == 2
            db.execute(
                "INSERT INTO study_jobs VALUES(?,?,?,'running','worker',1,1,NULL,NULL)",
                (str(uuid4()), "restore-active", canonical(typed_job().payload())),
            )
        assert not list((own / wire.STAGE_ROOT).iterdir())
        orphan = own / wire.STAGE_ROOT / str(uuid4())
        orphan.mkdir()
        (orphan / wire.INPUT).write_bytes(b"partial")
        started = perf_counter()
        with store.heavy:
            snap = backup.create_owned(own, market, repo, scope="application")
        measured["backup_seconds"] = round(perf_counter() - started, 3)
        assert not any(wire.STAGE_ROOT in name for name in snap["files"])
    finally:
        service.close()
        store.close()

    store = Store(own)
    service = StudyJobs(store, None)
    try:
        assert service.detail_streamed(job["job_id"]) == job
        assert service.start_streamed_fixture("transport", size=SIZE, batch=127) == job
        assert service.thread is None
        assert concatenate(history.StudyHistory(store), job["run_id"]) == (
            32,
            expected["content_sha256"],
        )
    finally:
        service.close()
        store.close()

    own.rename(tmp_path / "hidden-owner")
    market.rename(tmp_path / "hidden-market")
    restored = tmp_path / "restored"
    started = perf_counter()
    backup.restore(repo, snap["snapshot_id"], restored)
    measured["restore_seconds"] = round(perf_counter() - started, 3)
    store = Store(restored / "owner")
    service = StudyJobs(store, None)
    try:
        runs = history.StudyHistory(store)
        assert runs.show(legacy["run_id"]) == legacy_manifest
        assert service.detail(legacy["job_id"]) == legacy
        assert runs.show_streamed(old["id"]) == old_manifest
        assert runs.show_streamed(job["run_id"]) == manifest
        for file, checksum in manifest["manifest"]["provenance"]["source_hashes"].items():
            assert file_hash(Path(__file__).resolve().parents[2] / file) == checksum
        assert service.detail_streamed(job["job_id"]) == job
        active = service.start_streamed_fixture("restore-active", size=80, batch=11)
        assert (active["state"], active["error_code"]) == ("interrupted", "restored_interrupted")
        assert service.thread is None
        assert concatenate(runs, job["run_id"]) == (32, expected["content_sha256"])
        assert not (store.root / wire.STAGE_ROOT).exists()
        print(measured)
    finally:
        service.close()
        store.close()

    (tmp_path / "hidden-owner").rename(own)
    (tmp_path / "hidden-market").rename(market)
    original_body = canonical(execution["request"])
    with sqlite3.connect(own / "control.sqlite3") as db:
        wrong = canonical({**execution["request"], "batch": 1})
        db.execute("UPDATE study_jobs SET body_json=? WHERE id=?", (wrong, job["job_id"]))
    with pytest.raises(ValueError, match="study_stream_job_run_mismatch"):
        backup.create(own, market, repo, scope="application", previous=snap["snapshot_id"])
    with sqlite3.connect(own / "control.sqlite3") as db:
        db.execute("UPDATE study_jobs SET body_json=? WHERE id=?", (original_body, job["job_id"]))
    source = own / history.STREAM_DIRECTORY / job["run_id"] / "source.json"
    source.unlink()
    with pytest.raises((ValueError, OSError)):
        backup.create(
            own,
            market,
            repo,
            scope="application",
            previous=snap["snapshot_id"],
        )
    assert backup.verify_snapshot(repo, snap["snapshot_id"])["status"] == "backup_verified"


def test_streamed_ledger_cross_mode_http_and_corrupt_version(tmp_path, monkeypatch):
    with client_at(tmp_path, monkeypatch, qualified=False) as (client, service):
        # This fixture creates an unavailable v1 reader. The internal path needs its own root topology.
        service.native_root = None
        headers = login(client)
        job = terminal(service, service.start_streamed_fixture("same", size=80, batch=11))
        assert job["state"] == "succeeded"
        prefix = "/api/v2/research"
        (record,) = client.get(prefix + "/streamed/history").json()["data"]["runs"]
        assert record["id"] == job["run_id"] and record["mode"] == "synthetic"
        assert record["summary"] is None
        assert client.get(f"{prefix}/jobs/{job['job_id']}", headers=headers).status_code == 404
        assert (
            client.post(
                f"{prefix}/jobs/{job['job_id']}/cancel", headers=headers, json={}
            ).status_code
            == 404
        )
        assert client.get(f"{prefix}/history/{job['run_id']}", headers=headers).status_code == 404
        assert post(client, headers, key="same").status_code == 409
        with pytest.raises(StorageError, match="idempotency_conflict"):
            service.start_streamed_fixture("same", size=81, batch=11)
        with service.store.db() as db:
            db.execute(
                "INSERT INTO study_jobs VALUES(?,?,?,'interrupted','interrupted',1,1,?,NULL)",
                (str(uuid4()), "legacy", canonical(body()), "process_interrupted"),
            )
        with pytest.raises(StorageError, match="idempotency_conflict"):
            service.start_streamed_fixture("legacy", size=80, batch=11)
        with service.store.db() as db:
            db.execute(
                "UPDATE study_jobs SET body_json=? WHERE id=?", (canonical(body()), job["job_id"])
            )
        with pytest.raises(StorageError, match="study_ledger_unavailable"):
            service.detail(job["job_id"])
        with service.store.db() as db:
            bogus = {**typed_job().payload(), "version": "unknown"}
            db.execute(
                "UPDATE study_jobs SET body_json=? WHERE id=?", (canonical(bogus), job["job_id"])
            )
        with pytest.raises(ValueError, match="job_version_or_refs"):
            StudyJobs(service.store, None)
        del bogus["version"]
        with service.store.db() as db:
            db.execute(
                "UPDATE study_jobs SET body_json=? WHERE id=?", (canonical(bogus), job["job_id"])
            )
        with pytest.raises(ValueError, match="job_version_or_refs"):
            StudyJobs(service.store, None)


def test_streamed_job_combined_peak_admission_counts_orphans(store):
    service = StudyJobs(store, None)
    fixture = history.prepare_streamed_fixture(store.root.parent / "outside", size=24)
    runs = history.StudyHistory(store)
    runs.save_streamed_fixture(fixture)
    history_orphan = store.root / history.STREAM_DIRECTORY / (".stage-" + str(uuid4()))
    history_orphan.mkdir()
    (history_orphan / "source.json").write_bytes(b"partial-history")
    worker_orphan = store.root / wire.STAGE_ROOT / str(uuid4())
    worker_orphan.mkdir(parents=True)
    (worker_orphan / wire.INPUT).write_bytes(b"partial-worker")
    try:
        reservation = history.admit_stream_publication(store)
        peak = (
            parent.PEAK_BYTES
            + reservation.peak_bytes
            + 2 * parent.FILE_ALLOWANCE
            + len(b"partial-worker")
            + len(b"partial-history")
        )
        store.limits = Limits(spill_bytes=peak - 1)
        with pytest.raises(StorageError, match="disk_capacity"):
            service.start_streamed_fixture("admission", size=80, batch=11)
        with store.db() as db:
            assert db.execute("SELECT count(*) FROM study_jobs").fetchone()[0] == 0
        assert list(worker_orphan.parent.iterdir()) == [worker_orphan]
        store.limits = Limits(spill_bytes=peak)
        job = terminal(service, service.start_streamed_fixture("admission", size=80, batch=11))
        assert job["state"] == "succeeded"
        assert (worker_orphan / wire.INPUT).read_bytes() == b"partial-worker"
        assert (history_orphan / "source.json").read_bytes() == b"partial-history"
    finally:
        service.close()


@pytest.mark.parametrize(
    "fault", ["cancel_before", "late", "postcommit_fault", "input_binding", "source"]
)
def test_streamed_job_cancel_validation_and_commit_boundary(store, monkeypatch, fault):
    service = StudyJobs(store, None)
    calls = []
    real_source = wire.source_evidence

    def drift():
        actual = real_source()
        calls.append(actual)
        if len(calls) == 2:
            return replace(actual, source_json=b"{}")
        return actual

    class Deadline:
        expired = False

        def monotonic(self):
            return parent.RUN_SECONDS + 1 if self.expired else 0

    clock = Deadline()

    def hook(point):
        assert store.heavy.locked() and not store.writer.closed
        if point == "prepared" and fault == "input_binding":
            [stage] = list((store.root / wire.STAGE_ROOT).iterdir())
            path = stage / wire.INPUT
            contents = json.loads(path.read_bytes())
            path.write_bytes(codec._encoded({**contents, "batch": 2}))
        if point == "staged" and fault == "cancel_before":
            assert service.child.returncode == 0
            assert service.cancel_streamed(service.active_id)["state"] == "cancel_requested"
        if point == "committing" and fault == "late":
            assert service.cancel_streamed(service.active_id)["state"] == "committing"
            service.control.cancel()  # e.g. owning app shutdown after entering committing
            clock.expired = True
        if point == "committed" and fault == "postcommit_fault":
            raise OSError("post-commit error")

    if fault == "source":
        monkeypatch.setattr(wire, "source_evidence", drift)
    if fault == "late":
        monkeypatch.setattr(parent, "time", clock)
    service.hook = hook
    try:
        job = terminal(service, service.start_streamed_fixture(fault, size=80, batch=11))
        expected = {
            "cancel_before": "cancelled",
            "late": "succeeded",
            "postcommit_fault": "succeeded",
            "input_binding": "failed",
            "source": "failed",
        }
        assert job["state"] == expected[fault]
        assert service.start_streamed_fixture(fault, size=80, batch=11) == job
        assert len(history.StudyHistory(store).list_streamed()) == int(
            fault in {"late", "postcommit_fault"}
        )
        assert not list((store.root / wire.STAGE_ROOT).iterdir())
        assert not store.heavy.locked()
    finally:
        service.close()


@pytest.mark.parametrize("point", ["published", "before_commit", "committed"])
def test_streamed_job_actual_process_exit_exposes_neither_or_both(tmp_path, point):
    root = tmp_path / "owner"
    store = Store(root)
    try:
        service = StudyJobs(store, None)
        legacy = history.StudyHistory(store).save(example_result(), history.example_provenance())
        legacy_job_id = str(uuid4())
        with store.db() as db:
            db.execute(
                "INSERT INTO study_jobs VALUES(?,?,?,'succeeded','succeeded',1,1,NULL,?)",
                (legacy_job_id, "existing-legacy", canonical(body()), legacy["id"]),
            )
        service.close()
    finally:
        store.close()
    crash = child(
        """
import os, sys
from pathlib import Path
from liqva.storage import Store
from liqva.services.study_jobs import StudyJobs
store = Store(Path(sys.argv[1]))
service = StudyJobs(store, None)
def hook(point):
    if point == sys.argv[2]:
        assert service.child.returncode == 0
        assert store.heavy.locked() and not store.writer.closed
        os._exit(74)
service.hook = hook
service.start_streamed_fixture("crash", size=80, batch=11)
service.thread.join()
""",
        root,
        point,
    )
    assert crash.returncode == 74, crash.stderr.decode()
    committed = point == "committed"
    store = Store(root)
    service = StudyJobs(store, None)
    try:
        job = service.start_streamed_fixture("crash", size=80, batch=11)
        assert job["state"] == ("succeeded" if committed else "interrupted")
        assert service.thread is None
        assert service.detail(legacy_job_id)["run_id"] == legacy["id"]
        runs = history.StudyHistory(store).list_streamed()
        assert len(runs) == int(committed)
        [published] = (root / history.STREAM_DIRECTORY).iterdir()
        [worker_orphan] = (root / wire.STAGE_ROOT).iterdir()
        assert (worker_orphan / wire.RECEIPT).is_file()
        with store.db() as db:
            assert db.execute("PRAGMA foreign_key_check").fetchall() == []
            assert history.history_schema(db) == (2 if committed else 1)
        if committed:
            assert job["run_id"] == published.name == runs[0]["id"]
            assert history.StudyHistory(store).page_streamed(job["run_id"]).rows
        else:
            assert job["run_id"] is None
    finally:
        service.close()
        store.close()
