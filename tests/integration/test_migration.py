import csv
from dataclasses import replace
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys

import duckdb
import pytest

from liqva.domain.indicators import MINUTE
from liqva.migration import dry_run, legacy_snapshot
from liqva.services.bars import Bars
from liqva.storage import Store, StorageError, canonical, file_hash, series_key
from tests.integration.test_storage import changed, run, setup

GOLDEN = Path(__file__).resolve().parents[1] / "golden/v1"
START = 1794873600000000


def hashes(root: Path, *, exclude_lock: bool = False) -> dict[str, str]:
    return {
        p.relative_to(root).as_posix(): file_hash(p)
        for p in root.rglob("*")
        if p.is_file() and not (exclude_lock and p == root / "writer.lock")
    }


def fixture(tmp_path: Path, *, second_revision: bool = False) -> tuple[Path, str, dict, list]:
    store, sources, jobs = setup(tmp_path)
    try:
        first = run(jobs, sources[0])
        assert first["state"] == "succeeded"
        key = series_key(sources[0].identity)
        snapshot, bars = Bars(store).read(key, START, START + 6 * MINUTE, 60, first["revision_id"])
        if second_revision:
            newer = replace(
                changed(
                    sources[0], "999,100,1,100,1794960000000000,false,true\n", day="2026-11-18"
                ),
                complete=(),
                excluded=(),
            )
            jobs.sources[newer.source_file_id] = newer
            assert run(jobs, newer)["state"] == "succeeded"
            assert store.snapshot(key)["revision_id"] != snapshot["revision_id"]
        return store.root, key, snapshot, bars
    finally:
        jobs.close()
        store.close()


def cli(root: Path, series: str, output: Path, *args: str) -> subprocess.CompletedProcess[str]:
    repo = Path(__file__).resolve().parents[2]
    return subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "liqva.migration",
            "--source-root",
            str(root),
            "--series-id",
            series,
            "--output-root",
            str(output),
            *args,
        ],
        cwd=repo,
        env={**os.environ, "PYTHONPATH": str(repo / "backend"), "PYTHONUTF8": "1"},
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )


def test_pinned_reader_golden_queries_and_repeatable_cli_dry_run(tmp_path: Path) -> None:
    root, series, pinned, bars = fixture(tmp_path, second_revision=True)
    # A saved opaque revision reference remains valid; no new durable pin system is claimed.
    saved_ref = root / "saved-reference.json"
    saved_ref.write_text(canonical({"series_id": series, "revision_id": pinned["revision_id"]}))
    before = hashes(root)
    with legacy_snapshot(root, series, pinned["revision_id"]) as reader:
        assert reader.manifest == pinned
        assert reader.active_id != pinned["revision_id"]
        actual = [t for t, _, _, _ in reader.trades()]
    with (GOLDEN / "source_spot_raw.csv").open() as handle:
        original = list(csv.reader(handle))
    assert [t.event_id for t in actual] == [int(row[0]) for row in original]
    assert [Fraction(t.price) for t in actual] == [Fraction(row[1]) for row in original]
    assert [Fraction(t.qty) for t in actual] == [Fraction(row[2]) for row in original]
    assert [t.original_timestamp for t in actual] == [int(row[4]) for row in original]
    assert [t.buyer_is_maker for t in actual] == [row[5] == "true" for row in original]
    assert bars[0]["volume_base"] == "0.70000000"
    assert bars[0]["delta_base"] == "0.30000000"
    first = dry_run(root, series, pinned["revision_id"])
    assert first == dry_run(root, series, pinned["revision_id"])
    assert first["validation"] == "pass" and first["source_unchanged"] is True
    assert first["source"]["series_id"] == pinned["series_id"] == series
    assert first["source"]["revision_id"] == pinned["revision_id"]
    assert first["source"]["control_sha256"] == before["control.sqlite3"]
    assert len(first["mappings"]) == 7
    assert first["conflicts"] == first["unsupported"] == []
    assert first["target"]["identity"]["source_profile_version"] == "legacy-v1"
    assert first["target"]["identity"]["numeric_profile"]["price_scale"] == "8"
    assert [m["source_event_id"] for m in first["mappings"]] == [row[0] for row in original]
    output = tmp_path / "dry-run-output"
    result = cli(root, series, output, "--revision-id", pinned["revision_id"])
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout) == first
    assert json.loads((output / "mapping-report.json").read_text()) == first
    assert list(p.name for p in output.iterdir()) == ["mapping-report.json"]
    assert (
        hashes(root) == before
    )  # DB, artifacts, jobs, active pointers and saved refs byte-identical.
    # Rollback is no activation: v1 queries still address the original pinned revision/IDs.
    store = Store(root)
    try:
        same_snapshot, same_bars = Bars(store).read(
            series, START, START + 6 * MINUTE, 60, pinned["revision_id"]
        )
        assert same_snapshot == pinned and same_bars == bars
        assert store.snapshot(series)["revision_id"] == first["source"]["active_id"]
    finally:
        store.close()


def test_busy_root_rejected_across_process_and_reader_holds_writer_slot(tmp_path: Path) -> None:
    root, series, _, _ = fixture(tmp_path)
    store = Store(root)
    try:
        result = cli(root, series, tmp_path / "busy-report")
        assert result.returncode == 1
        assert json.loads(result.stdout)["unsupported"] == ["legacy_writer_busy"]
    finally:
        store.close()
    before = hashes(root)
    lock_bytes = (root / "writer.lock").read_bytes()
    with legacy_snapshot(root, series) as reader:
        # Windows denies other handles reading a locked byte (unlike POSIX flock).
        assert hashes(root, exclude_lock=True) == {
            p: h for p, h in before.items() if p != "writer.lock"
        }
        with pytest.raises(StorageError, match="writer_busy"):
            Store(root)
    # Existing Store opens a+b and appends its sentinel before trying the OS lock.
    # Attribute that explicit contender's lock-metadata write; all facts/DB stay identical.
    assert (root / "writer.lock").read_bytes() == lock_bytes + b"0"
    assert {p: h for p, h in hashes(root).items() if p != "writer.lock"} == {
        p: h for p, h in before.items() if p != "writer.lock"
    }
    with pytest.raises(ValueError, match="legacy_reader_closed"):
        reader.trades()
    # The OS lock must be released after context exit, including errors.
    with legacy_snapshot(root, series):
        pass


def test_row_limit_uncheckpointed_root_and_output_containment(tmp_path: Path) -> None:
    root, series, _, _ = fixture(tmp_path)
    before = hashes(root)
    report = dry_run(root, series, max_rows=1)
    assert report["validation"] == "fail" and report["unsupported"] == ["dry_run_row_limit"]
    for limit in (0, 10001):
        assert dry_run(root, series, max_rows=limit)["unsupported"] == ["invalid_row_limit"]
    result = cli(root, series, root / "forbidden-new-root")
    assert result.returncode == 2 and not (root / "forbidden-new-root").exists()
    output = tmp_path / "existing-report"
    output.mkdir()
    sentinel = output / "mapping-report.json"
    sentinel.write_bytes(b"preserve me")
    assert cli(root, series, output).returncode == 2
    assert sentinel.read_bytes() == b"preserve me"
    assert hashes(root) == before
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = root / ("control.sqlite3" + suffix)
        sidecar.write_bytes(b"not a clean checkpoint")
        assert dry_run(root, series)["unsupported"] == ["legacy_root_not_quiescent"]
        sidecar.unlink()
    assert hashes(root) == before


def update_manifest(root: Path, snapshot: dict) -> None:
    text = canonical(snapshot)
    db = sqlite3.connect(root / "control.sqlite3")
    try:
        db.execute(
            "UPDATE dataset_revisions SET manifest_json=?,manifest_hash=? WHERE id=?",
            (text, hashlib.sha256(text.encode()).hexdigest(), snapshot["revision_id"]),
        )
        db.commit()
    finally:
        db.close()


def test_conflicting_event_facts_are_reported_without_outcome_filtering(tmp_path: Path) -> None:
    root, series, snapshot, _ = fixture(tmp_path)
    part = snapshot["partitions"]["2026-11-17"]
    item = next(f for f in part["files"] if f["kind"] == "trades")
    path = root / item["path"]
    duplicate = tmp_path / "conflict.parquet"
    with duckdb.connect() as db:
        db.execute(
            "COPY (SELECT * FROM read_parquet($source) UNION ALL "
            "SELECT * REPLACE (CAST(qty_base+1 AS DECIMAL(38,8)) AS qty_base) "
            "FROM read_parquet($source) WHERE source_event_id=9007199254740993) "
            "TO $target (FORMAT PARQUET)",
            {"source": str(path), "target": str(duplicate)},
        )
    path.write_bytes(duplicate.read_bytes())
    item["sha256"] = file_hash(path)
    part["rows"] = "8"
    update_manifest(root, snapshot)
    before = hashes(root)
    report = dry_run(root, series)
    assert report["validation"] == "fail" and report["source_unchanged"] is True
    assert len(report["conflicts"]) == 1
    assert report["conflicts"][0]["source_event_id"] == "9007199254740993"
    assert len(report["mappings"]) == 7 and not report["unsupported"]
    assert hashes(root) == before


@pytest.mark.parametrize(
    "case",
    ["hash", "traversal", "unsupported_schema", "unavailable_revision", "unknown_instrument"],
)
def test_corrupt_unsafe_unsupported_snapshots_fail_closed(tmp_path: Path, case: str) -> None:
    root, series, snapshot, _ = fixture(tmp_path)
    part = snapshot["partitions"]["2026-11-17"]
    if case == "hash":
        (root / part["files"][0]["path"]).write_bytes(b"corrupt")
    elif case == "traversal":
        part["files"][0]["path"] = "../outside.parquet"
        update_manifest(root, snapshot)
    elif case == "unsupported_schema":
        snapshot["version"] = "snapshot-v999"
        update_manifest(root, snapshot)
    elif case == "unavailable_revision":
        db = sqlite3.connect(root / "control.sqlite3")
        try:
            db.execute("UPDATE dataset_revisions SET available=0")
            db.commit()
        finally:
            db.close()
    else:
        identity = {**snapshot["identity"], "symbol": "ETHUSDT"}
        db = sqlite3.connect(root / "control.sqlite3")
        try:
            db.execute("UPDATE series SET identity_json=?", (canonical(identity),))
            db.commit()
        finally:
            db.close()
    before = hashes(root)
    report = dry_run(root, series)
    assert report["validation"] == "fail" and report["unsupported"]
    assert not report["mappings"]
    assert hashes(root) == before


def test_fractional_source_id_schema_cannot_be_truncated_to_integer(tmp_path: Path) -> None:
    root, series, snapshot, _ = fixture(tmp_path)
    part = snapshot["partitions"]["2026-11-17"]
    item = next(f for f in part["files"] if f["kind"] == "trades")
    path = root / item["path"]
    unsupported = tmp_path / "fractional-id.parquet"
    with duckdb.connect() as db:
        db.execute(
            "COPY (SELECT * REPLACE (CAST(1.5 AS DECIMAL(38,1)) AS source_event_id) "
            "FROM read_parquet($source)) TO $target (FORMAT PARQUET)",
            {"source": str(path), "target": str(unsupported)},
        )
    path.write_bytes(unsupported.read_bytes())
    item["sha256"] = file_hash(path)
    update_manifest(root, snapshot)
    before = hashes(root)
    report = dry_run(root, series)
    assert report["validation"] == "fail"
    assert report["unsupported"] == ["unsupported_legacy_trade_schema"]
    assert not report["mappings"] and hashes(root) == before


def test_manifest_limit_counts_utf8_bytes_before_loading_json(tmp_path: Path) -> None:
    root, series, snapshot, _ = fixture(tmp_path)
    snapshot["synthetic_padding"] = "\u0436" * 600000
    text = json.dumps(snapshot, ensure_ascii=False, separators=(",", ":"))
    assert len(text) < 1024**2 < len(text.encode("utf-8"))
    db = sqlite3.connect(root / "control.sqlite3")
    try:
        db.execute(
            "UPDATE dataset_revisions SET manifest_json=?,manifest_hash=?",
            (text, hashlib.sha256(text.encode("utf-8")).hexdigest()),
        )
        db.commit()
    finally:
        db.close()
    before = hashes(root)
    report = dry_run(root, series)
    assert report["validation"] == "fail"
    assert report["unsupported"] == ["legacy_revision_unavailable_or_large"]
    assert hashes(root) == before


@pytest.mark.parametrize("name", ["control.sqlite3", "writer.lock"])
def test_control_file_symlink_cannot_escape_source_root(tmp_path: Path, name: str) -> None:
    root, series, _, _ = fixture(tmp_path)
    path = root / name
    outside = tmp_path / ("outside-" + name)
    path.rename(outside)
    try:
        path.symlink_to(outside)
    except OSError:
        pytest.skip("OS does not grant symlink creation for this isolated fixture")
    before = hashes(root)
    outside_hash = file_hash(outside)
    report = dry_run(root, series)
    assert report["validation"] == "fail"
    assert report["unsupported"] == ["legacy_artifact_unavailable"]
    assert hashes(root) == before and file_hash(outside) == outside_hash
