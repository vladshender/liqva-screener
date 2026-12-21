"""Offline artifact identity, arithmetic, file safety and page acceptance."""

import hashlib
import json
import os
import stat
import subprocess
import sys
from asyncio import CancelledError
from dataclasses import replace
from decimal import Inexact, ROUND_UP, localcontext
from itertools import batched, chain
from types import SimpleNamespace

import pytest
from test_event_study import fixture, protocol
from test_event_study_stream import (
    BASE,
    MISSING,
    STEP,
    UNKNOWN,
    available,
    make_protocol,
    oracle,
    synthetic,
)

from liqva import study_artifact as artifact, study_stream_transport as wire
from liqva.domain.event_study import study_stream
from liqva.domain.features import iter_swings
from liqva.domain.fvg import FvgSeriesRef, FvgSpec, iter_fvgs
from liqva.domain.v2 import digest
from liqva.study_history import Provenance
from liqva.study_worker import BarFile


def encoded(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def line(value):
    return encoded(value) + b"\n"


def inputs(records, series, batch):
    return (
        batched(records(), batch),
        iter_swings(chain.from_iterable(batched(records(), batch)), series),
    )


def small(stage, *, size=70, pad=0):
    series, base_records = synthetic(size)
    protocol = make_protocol(series, size, controls=(available(0),))

    def records():
        for record in base_records():
            if pad:
                bar = replace(record.value.bar, reasons="x" * pad)
                record = replace(record, value=replace(record.value, bar=bar))
            yield record

    return artifact.write_artifact(stage, *inputs(records, series, 127), protocol)


def reseal(stage, *, content=None, changes=None):
    path = stage / artifact.MANIFEST
    manifest = json.loads(path.read_bytes())
    manifest.pop("artifact_id")
    if content is not None:
        (stage / artifact.OUTCOMES).write_bytes(content)
        manifest.update(
            byte_count=len(content),
            row_count=len(content.splitlines()),
            content_sha256=hashlib.sha256(content).hexdigest(),
        )
    manifest.update(changes or {})
    manifest["artifact_id"] = digest(artifact.FORMAT, manifest)
    path.write_bytes(encoded(manifest))
    return manifest


@pytest.mark.parametrize("change", ["missing", "duplicate", "off_grid", "without_opt_in"])
def test_baseline_decode_rejects_incomplete_or_unexpected_keys(tmp_path, change):
    series, records = synthetic(12)
    spec = replace(make_protocol(series, 12, horizons=2), baseline=True)
    stage = tmp_path / "baseline"
    original = artifact.write_artifact(stage, *inputs(records, series, 4), spec)
    assert artifact.verify_artifact(stage) == original
    rows = [json.loads(raw) for raw in (stage / artifact.OUTCOMES).read_bytes().splitlines()]
    first = spec.baseline_times()[0]
    index = next(i for i, r in enumerate(rows) if r["cohort"] == "baseline")
    protocol = original["protocol"].copy()
    if change == "missing":
        rows = [
            r for r in rows if not (r["cohort"] == "baseline" and int(r["event_time_us"]) == first)
        ]
    elif change == "duplicate":
        rows.append(rows[index])
    elif change == "off_grid":
        rows[index].update(event_time_us=str(first + 1), available_at_us=str(first + 1))
    else:
        del protocol["baseline"]
    identity = (
        spec.protocol_id if protocol.get("baseline") else replace(spec, baseline=None).protocol_id
    )
    reseal(
        stage,
        content=b"".join(map(line, rows)),
        changes={"protocol": protocol, "protocol_id": identity},
    )
    error = {
        "missing": "anchor_horizons",
        "duplicate": "duplicate",
        "off_grid": "baseline",
        "without_opt_in": "row_key",
    }
    with pytest.raises(ValueError, match=f"study_artifact_{error[change]}"):
        artifact.verify_artifact(stage)


def test_large_deterministic_artifact_and_exact_page_concatenation(tmp_path):
    size = 20_482
    series, records = synthetic(size)
    controls = (
        available(0),
        available(1),
        available(12) + 1,
        available(MISSING - 2),
        available(UNKNOWN),
        available(UNKNOWN + 1),
        available(12800),
        available(16000),
        available(size - 1),
    )
    protocol = make_protocol(series, size, controls=controls, overlap="reject")
    expected = []
    sums = study_stream(
        *inputs(records, series, 127),
        protocol,
        on_outcome=lambda row: expected.append(line(row.payload())),
    )
    expected_content = b"".join(expected)
    independent = oracle(size, controls, 5)
    assert len(expected) == len(independent) == 3240
    assert len(expected_content) > 1024**2
    # The prior exact oracle supplies row keys/reasons independently of the codec.
    for raw in expected:
        row = json.loads(raw)
        key = tuple(
            row[k] if k == "cohort" else int(row[k])
            for k in ("cohort", "available_at_us", "event_time_us", "horizon_us")
        )
        assert row["reason"] == independent[key][3]
    baseline = None
    for batch in (1, 127, 4096):
        stage = tmp_path / str(batch)
        manifest = artifact.write_artifact(stage, *inputs(records, series, batch), protocol)
        assert (stage / artifact.OUTCOMES).read_bytes() == expected_content
        assert (stage / artifact.COMPLETE).read_bytes() == b""
        assert manifest["summaries"] == [s.payload() for s in sums]
        assert manifest["content_sha256"] == hashlib.sha256(expected_content).hexdigest()
        assert manifest["byte_count"] == len(expected_content)
        assert manifest["row_count"] == 3240
        raw_manifest = (stage / artifact.MANIFEST).read_bytes()
        assert raw_manifest == encoded(manifest)
        if baseline is None:
            baseline = raw_manifest
        assert raw_manifest == baseline
    cursor = None
    offset = 0
    while offset < len(expected):
        page = artifact.read_page(stage, cursor=cursor)
        assert page.rows and page.offset == offset and page.row_count == len(expected)
        assert page.artifact_id == manifest["artifact_id"]
        assert page.rows == tuple(expected[offset : offset + len(page.rows)])
        assert len(page.rows) <= 100 and sum(map(len, page.rows)) <= artifact.MAX_PAGE_BYTES
        offset += len(page.rows)
        cursor = page.next_cursor
        assert (cursor is None) == (offset == len(expected))


def test_fvg_artifact_bytes_and_witnesses_are_batch_independent(tmp_path):
    swing, records = fixture((100, 101, 103, 110, 105, 100, 90, 92, 96, 96, 97))
    series = FvgSeriesRef(swing.bars, FvgSpec(60, "bullish"))
    step = series.bars.step
    start = records[0].event_time_us
    study_protocol = protocol(series, horizons=(step,), end=start + 11 * step)
    expected = [
        (1, "0.067961165049"),
        (2, "-0.045454545455"),
        (3, "-0.047619047619"),
        (7, "0.000000000000"),
        (8, None),
    ]
    previous = None
    for batch in (1, 2, 7):
        stage = tmp_path / str(batch)
        manifest = artifact.write_artifact(
            stage,
            batched(records, batch),
            iter_fvgs(chain.from_iterable(batched(records, batch)), series),
            study_protocol,
        )
        assert artifact.verify_artifact(stage) == manifest
        page = artifact.read_page(stage)
        rows = [json.loads(r) for r in page.rows]
        assert page.next_cursor is None
        assert [(int(r["event_time_us"]), r["return_ratio"]) for r in rows] == [
            (start + i * step, value) for i, value in expected
        ]
        assert [r["reason"] for r in rows] == [None] * 4 + ["horizon_outside_range"]
        assert all(len(r["input_refs"]) == 3 for r in rows)
        assert manifest["protocol_id"] == study_protocol.protocol_id
        result = (manifest, page)
        if previous is not None:
            assert result == previous
        previous = result

    rejecting = replace(study_protocol, horizons_us=(2 * step,), overlap="reject")
    stage = tmp_path / "overlap"
    artifact.write_artifact(stage, batched(records, 2), iter_fvgs(records, series), rejecting)
    rows = [json.loads(r) for r in artifact.read_page(stage).rows]
    assert sorted((int(r["event_time_us"]), r["reason"]) for r in rows) == [
        (start + step, None),
        (start + 2 * step, "overlap_rejected"),
        (start + 3 * step, None),
        (start + 7 * step, "horizon_outside_range"),
        (start + 8 * step, "overlap_rejected"),
    ]


def test_fvg_worker_input_is_native_and_rule_version_bound():
    swing, records = fixture()
    step = swing.bars.step
    end = records[0].event_time_us + len(records) * step
    sources = Provenance(b"{}", "{}")
    bars = BarFile(len(records), 700, "0" * 64)
    legacy = protocol(swing, horizons=(step,), end=end)
    fvg = replace(legacy, series=FvgSeriesRef(swing.bars, FvgSpec(60, "bearish")))
    assert len({legacy.protocol_id, fvg.protocol_id, legacy.input_ref_id, fvg.input_ref_id}) == 4
    for model, expected_version in (
        (legacy, wire.NATIVE_INPUT_VERSION),
        (fvg, wire.NATIVE_FVG_INPUT_VERSION),
    ):
        staged = json.loads(wire.input_bytes(model, bars, 3, sources, native=True))
        assert staged["version"] == expected_version
        assert wire._prepared(staged, sources) == (model, bars, 3)
        foreign = wire.NATIVE_FVG_INPUT_VERSION if model is legacy else wire.NATIVE_INPUT_VERSION
        with pytest.raises(ValueError, match="study_native_rule_version"):
            wire._prepared({**staged, "version": foreign}, sources)
    with pytest.raises(ValueError, match="study_stream_rule_requires_native"):
        wire.input_bytes(fvg, bars, 3, sources)


def test_cursor_empty_end_wrong_artifact_and_replacement(tmp_path):
    stage, other = tmp_path / "stage", tmp_path / "other"
    first = small(stage)
    other_manifest = small(other, size=40)
    page = artifact.read_page(stage, limit=1)
    assert page.next_cursor == artifact.PageCursor(first["artifact_id"], 1)
    assert first["artifact_id"] != other_manifest["artifact_id"]
    end = artifact.read_page(
        stage, cursor=artifact.PageCursor(first["artifact_id"], first["row_count"])
    )
    assert not end.rows and end.offset == end.row_count > 0 and end.next_cursor is None
    for offset in (-1, True, first["row_count"] + 1, 4097):
        with pytest.raises(ValueError, match="cursor"):
            artifact.read_page(stage, cursor=artifact.PageCursor(first["artifact_id"], offset))
    with pytest.raises(ValueError, match="cursor"):
        artifact.read_page(other, cursor=page.next_cursor)
    with pytest.raises(ValueError, match="page_limit"):
        artifact.read_page(stage, limit=101)
    with pytest.raises(ValueError, match="page_limit"):
        artifact.read_page(stage, limit=True)
    stage.rename(tmp_path / "old")
    other.rename(stage)
    with pytest.raises(ValueError, match="cursor"):
        artifact.read_page(stage, cursor=page.next_cursor)
    empty_stage = tmp_path / "empty"
    series, _ = synthetic(1)
    manifest = artifact.write_artifact(empty_stage, (), (), make_protocol(series, 1))
    assert manifest["row_count"] == manifest["byte_count"] == 0
    assert manifest["content_sha256"] == hashlib.sha256(b"").hexdigest()
    empty = artifact.read_page(empty_stage)
    assert not empty.rows and empty.offset == empty.row_count == 0 and empty.next_cursor is None


def test_page_byte_budget_keeps_contiguous_rows(tmp_path):
    stage = tmp_path / "stage"
    manifest = small(stage, size=99, pad=10_000)
    expected = (stage / artifact.OUTCOMES).read_bytes().splitlines(keepends=True)
    page = artifact.read_page(stage)
    consumed = sum(map(len, page.rows))
    assert 0 < len(page.rows) < manifest["row_count"] < artifact.MAX_PAGE_ROWS
    assert page.rows == tuple(expected[: len(page.rows)])
    assert consumed <= artifact.MAX_PAGE_BYTES < consumed + len(expected[len(page.rows)])
    following = artifact.read_page(stage, cursor=page.next_cursor)
    assert following.offset == len(page.rows)
    assert following.rows == tuple(
        expected[following.offset : following.offset + len(following.rows)]
    )


@pytest.mark.parametrize("failure", ["bars", "features", "cancel", "line", "flush", "verify"])
def test_failure_leaves_no_completion_marker(tmp_path, monkeypatch, failure):
    stage = tmp_path / "stage"
    series, records = synthetic(70)
    protocol = make_protocol(series, 70, controls=(available(0),))
    bar_batches, features = inputs(records, series, 127)

    def fail_after(rows, error):
        yield from rows
        assert (stage / artifact.OUTCOMES).stat().st_size > 0
        assert not (stage / artifact.COMPLETE).exists()
        raise error

    def early_bars():
        yield tuple(record for record in records() if record.event_time_us < BASE + 35 * STEP)
        assert not (stage / artifact.COMPLETE).exists()

    def late_features():
        for feature in features:
            if feature.event_time_us > BASE + 63 * STEP:
                raise RuntimeError("late features")
            yield feature

    def reject(*_args, **_kwargs):
        raise OSError(failure)

    if failure == "bars":
        bar_batches = fail_after(bar_batches, RuntimeError("late bars"))
    elif failure == "cancel":
        bar_batches = fail_after(bar_batches, CancelledError())
    elif failure == "flush":
        monkeypatch.setattr(artifact, "_flush", reject)
    elif failure == "verify":
        monkeypatch.setattr(artifact, "_scan_rows", reject)
    with pytest.raises(
        {"cancel": CancelledError, "flush": OSError, "verify": OSError, "line": ValueError}.get(
            failure, RuntimeError
        )
    ):
        if failure == "line":
            small(stage, pad=24_000)
        elif failure == "features":
            artifact.write_artifact(stage, early_bars(), late_features(), protocol)
        else:
            artifact.write_artifact(stage, bar_batches, features, protocol)
    assert not (stage / artifact.COMPLETE).exists()
    with pytest.raises(FileNotFoundError):
        artifact.read_page(stage)


@pytest.mark.parametrize(
    ("damage", "error"),
    [
        ("missing_marker", FileNotFoundError),
        ("missing_manifest", FileNotFoundError),
        ("extra_file", ValueError),
        ("truncated", ValueError),
        ("trailing_data", ValueError),
        ("content_hash", ValueError),
        ("noncanonical_manifest", ValueError),
        ("recomputed_version", ValueError),
        ("recomputed_summary", ValueError),
        ("recomputed_input_id", ValueError),
        ("recomputed_bad_shape", ValueError),
        ("recomputed_bad_ref", ValueError),
        ("recomputed_bad_return", ValueError),
        ("recomputed_bad_null", ValueError),
        ("recomputed_bad_horizon", ValueError),
        ("recomputed_noncanonical_row", ValueError),
        ("recomputed_duplicate", ValueError),
        ("recomputed_missing_horizon", ValueError),
    ],
)
def test_invalid_artifact_never_returns_even_first_page(tmp_path, damage, error):
    stage = tmp_path / "stage"
    manifest = small(stage)
    content = stage / artifact.OUTCOMES
    meta = stage / artifact.MANIFEST
    raw = content.read_bytes()
    if damage == "missing_marker":
        (stage / artifact.COMPLETE).unlink()
    elif damage == "missing_manifest":
        meta.unlink()
    elif damage == "extra_file":
        (stage / "foreign.json").touch()
    elif damage == "truncated":
        content.write_bytes(raw[:-1])
    elif damage == "trailing_data":
        reseal(stage, content=raw + b"junk")
    elif damage == "content_hash":
        reseal(stage, changes={"content_sha256": "a" * 64})
    elif damage == "noncanonical_manifest":
        meta.write_bytes(meta.read_bytes() + b"\n")
    elif damage == "recomputed_version":
        reseal(stage, changes={"format": "foreign-v2"})
    elif damage == "recomputed_summary":
        summaries = manifest["summaries"]
        summaries[0]["mean_return"] = "0.123456789012"
        reseal(stage, changes={"summaries": summaries})
    elif damage == "recomputed_input_id":
        reseal(stage, changes={"input_ref_id": "study-input_" + "a" * 64})
    else:
        lines = raw.splitlines(keepends=True)
        row = json.loads(lines[-1])
        if damage == "recomputed_bad_shape":
            row["extra"] = 1
        elif damage == "recomputed_bad_ref":
            row["input_refs"][0]["start_us"] = "1"
        elif damage == "recomputed_bad_return":
            row["return_ratio"] = "0.000000000000"
        elif damage == "recomputed_bad_null":
            row["reason"] = "invented_reason"
        elif damage == "recomputed_bad_horizon":
            row["horizon_us"] = str(9 * STEP)
        if damage == "recomputed_noncanonical_row":
            lines[-1] = line(row)[:-1] + b" \n"
        elif damage == "recomputed_duplicate":
            lines.append(lines[-1])
            # Recompute the duplicate's full summary contribution as well.
            h = next(
                s
                for s in manifest["summaries"]
                if s["cohort"] == row["cohort"] and s["horizon_us"] == row["horizon_us"]
            )
            h["anchors"] += 1
            assert row["return_ratio"] == h["mean_return"]
            h["eligible"] += 1
            h["mean_denominator"] += 1
        elif damage == "recomputed_missing_horizon":
            lines.pop()
        else:
            lines[-1] = line(row)
        reseal(stage, content=b"".join(lines), changes={"summaries": manifest["summaries"]})
    with pytest.raises(error):
        artifact.read_page(stage, limit=1)


def test_payload_encoding_and_resource_cap_plus_one(tmp_path, monkeypatch):
    stage = tmp_path / "stage"
    manifest = small(stage)
    raw = (stage / artifact.OUTCOMES).read_bytes()
    largest = max(len(r) for r in raw.splitlines(keepends=True))
    monkeypatch.setattr(artifact, "MAX_LINE_BYTES", largest)
    monkeypatch.setattr(artifact, "MAX_CONTENT_BYTES", len(raw))
    monkeypatch.setattr(artifact, "MAX_MANIFEST_BYTES", (stage / artifact.MANIFEST).stat().st_size)
    monkeypatch.setattr(artifact, "MAX_STREAM_RESULTS", manifest["row_count"])
    assert artifact.verify_artifact(stage) == manifest
    with monkeypatch.context() as limits:
        limits.setattr(artifact, "MAX_LINE_BYTES", largest - 1)
        with pytest.raises(ValueError, match="line_or_count"):
            artifact.verify_artifact(stage)
    with monkeypatch.context() as limits:
        limits.setattr(artifact, "MAX_CONTENT_BYTES", len(raw) - 1)
        with pytest.raises(ValueError, match="count|bytes"):
            artifact.verify_artifact(stage)
    with monkeypatch.context() as limits:
        limits.setattr(artifact, "MAX_MANIFEST_BYTES", artifact.MAX_MANIFEST_BYTES - 1)
        with pytest.raises(ValueError, match="bytes"):
            artifact.verify_artifact(stage)
    monkeypatch.setattr(artifact, "MAX_STREAM_RESULTS", manifest["row_count"] - 1)
    with pytest.raises(ValueError, match="count"):
        artifact.verify_artifact(stage)


def test_actual_count_cap_and_oversized_file(tmp_path):
    stage = tmp_path / "stage"
    size = 1025
    series, records = synthetic(size, period=2)
    protocol = make_protocol(series, size, horizons=8)
    manifest = artifact.write_artifact(stage, *inputs(records, series, 127), protocol)
    assert manifest["row_count"] == artifact.MAX_STREAM_RESULTS == 4096
    reseal(stage, changes={"row_count": 4097})
    with pytest.raises(ValueError, match="count"):
        artifact.read_page(stage)
    (stage / artifact.MANIFEST).write_bytes(encoded(manifest))
    with (stage / artifact.OUTCOMES).open("r+b") as handle:
        handle.truncate(artifact.MAX_CONTENT_BYTES + 1)
    with pytest.raises(ValueError, match="bytes"):
        artifact.read_page(stage)


def test_reader_detects_file_changed_after_scan(tmp_path, monkeypatch):
    stage = tmp_path / "stage"
    small(stage)
    scan_rows = artifact._scan_rows

    def change(*args):
        page = scan_rows(*args)
        with (stage / artifact.OUTCOMES).open("ab") as handle:
            handle.write(b"x")
        return page

    monkeypatch.setattr(artifact, "_scan_rows", change)
    with pytest.raises(ValueError, match="changed"):
        artifact.read_page(stage, limit=1)


def test_writer_refuses_to_clobber_and_reader_rejects_traversal(tmp_path):
    stage = tmp_path / "stage"
    manifest = small(stage)
    original = (stage / artifact.OUTCOMES).read_bytes()
    with pytest.raises(FileExistsError):
        small(stage)
    assert artifact.verify_artifact(stage) == manifest
    assert (stage / artifact.OUTCOMES).read_bytes() == original
    with pytest.raises(ValueError, match="stage_path"):
        artifact.read_page(stage / ".." / stage.name)


def test_writer_detects_replacement_between_verification_and_marker(tmp_path, monkeypatch):
    stage = tmp_path / "stage"

    def replace_file(path):
        file = path / artifact.OUTCOMES
        renamed = path.parent / "original"
        file.rename(renamed)
        file.write_bytes(renamed.read_bytes())

    monkeypatch.setattr(artifact, "sync_directory", replace_file)
    with pytest.raises(ValueError, match="changed"):
        small(stage)
    assert not (stage / artifact.COMPLETE).exists()


@pytest.mark.parametrize("linked", [artifact.OUTCOMES, artifact.MANIFEST, artifact.COMPLETE])
@pytest.mark.parametrize("kind", ["symlink", "hardlink"])
def test_physical_file_links_fail_closed(tmp_path, linked, kind):
    stage = tmp_path / "stage"
    small(stage)
    file = stage / linked
    target = tmp_path / linked
    file.rename(target)
    try:
        if kind == "symlink":
            file.symlink_to(target)
        else:
            os.link(target, file)
    except (NotImplementedError, OSError) as exc:
        pytest.skip(f"physical {kind} unavailable: {exc}")
    with pytest.raises(ValueError, match="file_or_link"):
        artifact.read_page(stage)
    assert target.exists()


def test_physical_stage_symlink_rejected_on_read_and_create(tmp_path):
    stage, link = tmp_path / "stage", tmp_path / "link"
    manifest = small(stage)
    try:
        link.symlink_to(stage, target_is_directory=True)
    except (NotImplementedError, OSError) as exc:
        pytest.skip(f"physical directory symlink unavailable: {exc}")
    with pytest.raises(ValueError, match="link"):
        artifact.read_page(link)
    with pytest.raises(ValueError, match="link"):
        small(link / "new")
    assert artifact.verify_artifact(stage) == manifest and not (stage / "new").exists()


@pytest.mark.skipif(sys.platform != "win32", reason="physical Windows junction")
def test_physical_junction_refused_on_read_and_create(tmp_path):
    stage, link = tmp_path / "stage", tmp_path / "link"
    manifest = small(stage)
    junction = subprocess.run(
        ["cmd", "/c", "mklink", "/J", str(link), str(stage)],
        capture_output=True,
        timeout=10,
    )
    if junction.returncode != 0:
        pytest.skip(f"physical Windows junction unavailable: {junction.stderr!r}")
    try:
        assert link.is_junction()
        with pytest.raises(ValueError, match="link"):
            artifact.read_page(link)
        with pytest.raises(ValueError, match="link"):
            small(link / "new")
        assert artifact.verify_artifact(stage) == manifest and not (stage / "new").exists()
    finally:
        assert link.parent == tmp_path and link.is_junction() and link.resolve() == stage.resolve()
        link.rmdir()


def test_exact_verification_uses_own_decimal_context(tmp_path):
    stage = tmp_path / "stage"
    manifest = small(stage)
    with localcontext() as context:
        context.prec, context.rounding, context.traps[Inexact] = 2, ROUND_UP, True
        assert artifact.verify_artifact(stage) == manifest


def assert_invalid_artifact(stage, reason):
    for read in (artifact.verify_artifact, artifact.read_page):
        with pytest.raises(ValueError, match=reason):
            read(stage)


@pytest.mark.parametrize("coverage", ["complete", "unknown", "excluded"])
def test_scale_b_f01_eligible_return_requires_complete_intermediate_slots(tmp_path, coverage):
    stage = tmp_path / "stage"
    series, records = fixture(
        (100, 110, 120, 130, 140, 150),
        coverage=("complete", coverage, "complete", "complete", "complete", "complete"),
    )
    spec = protocol(series, controls=(available(0),), horizons=(2 * STEP,))
    manifest = artifact.write_artifact(stage, (tuple(records),), (), spec)
    row = json.loads((stage / artifact.OUTCOMES).read_bytes())
    if coverage == "complete":
        # Each slot is a separate adjacent complete span.
        assert row["return_ratio"] == "0.200000000000"
        assert artifact.verify_artifact(stage) == manifest
        return
    assert row["reason"] == coverage
    row.update(
        reason=None,
        end={
            "bar_start_us": str(BASE + 2 * STEP),
            "bar_end_us": str(BASE + 3 * STEP),
            "available_at_us": str(available(2)),
            "price": "120",
        },
        return_ratio="0.200000000000",
    )
    summaries = manifest["summaries"]
    summaries[1].update(
        eligible=1,
        censored=0,
        excluded=0,
        mean_return="0.200000000000",
        mean_denominator=1,
        censored_reasons={},
    )
    reseal(stage, content=line(row), changes={"summaries": summaries})
    assert_invalid_artifact(stage, "eligible_quality")


def test_scale_b_f02_first_anchor_cannot_be_rejected(tmp_path):
    stage = tmp_path / "stage"
    series, records = fixture((100, 120, 130))
    spec = protocol(series, controls=(available(0),), overlap="reject")
    manifest = artifact.write_artifact(stage, (tuple(records),), (), spec)
    row = json.loads((stage / artifact.OUTCOMES).read_bytes())
    assert row["return_ratio"] == "0.200000000000"
    row.update(start=None, end=None, return_ratio=None, reason="overlap_rejected")
    summaries = manifest["summaries"]
    summaries[1].update(
        eligible=0,
        censored=1,
        overlap_rejected=1,
        mean_return=None,
        mean_denominator=0,
        censored_reasons={"overlap_rejected": 1},
    )
    reseal(stage, content=line(row), changes={"summaries": summaries})
    assert_invalid_artifact(stage, "overlap")


def test_scale_b_f02_reservation_survives_censoring_and_is_per_cohort(tmp_path):
    stage = tmp_path / "stage"
    series, records = fixture(
        (90, 120, 100, 100, 100, 110, 120, 130),
        coverage=("complete",) * 3 + ("unknown",) + ("complete",) * 4,
    )
    first, inside, touching = (str(available(i)) for i in (2, 3, 4))
    spec = protocol(
        series,
        controls=tuple(map(int, (first, inside, touching))),
        horizons=(STEP, 2 * STEP),
        overlap="reject",
    )
    manifest = artifact.write_artifact(stage, (tuple(records),), iter_swings(records, series), spec)
    rows = [json.loads(raw) for raw in (stage / artifact.OUTCOMES).read_bytes().splitlines()]
    assert rows[0]["available_at_us"] == inside  # Immediate rejection precedes older pending rows.
    assert {(row["cohort"], row["available_at_us"], row["reason"]) for row in rows} == {
        ("event", first, "unknown"),
        ("control", first, "unknown"),
        ("control", inside, "overlap_rejected"),
        ("control", touching, None),
    }
    assert artifact.verify_artifact(stage) == manifest
    for row in rows:
        if row["available_at_us"] == inside:
            row["reason"] = "missing_prefix"
    for summary in manifest["summaries"]:
        if summary["cohort"] == "control":
            summary["overlap_rejected"] = 0
            summary["censored_reasons"] = {"missing_prefix": 1, "unknown": 1}
    reseal(stage, content=b"".join(map(line, rows)), changes={"summaries": manifest["summaries"]})
    assert_invalid_artifact(stage, "overlap")


def test_scale_b_f02_overlap_status_agrees_across_horizons(tmp_path):
    stage = tmp_path / "stage"
    series, _ = fixture()
    spec = protocol(series, controls=(available(0),), horizons=(STEP, 2 * STEP), overlap="reject")
    manifest = artifact.write_artifact(stage, (), (), spec)
    rows = [json.loads(raw) for raw in (stage / artifact.OUTCOMES).read_bytes().splitlines()]
    assert [row["reason"] for row in rows] == ["missing_prefix", "missing_prefix"]
    rows[1]["reason"] = "overlap_rejected"
    summaries = manifest["summaries"]
    summaries[-1].update(overlap_rejected=1, censored_reasons={"overlap_rejected": 1})
    reseal(stage, content=b"".join(map(line, rows)), changes={"summaries": summaries})
    assert_invalid_artifact(stage, "overlap")


def test_scale_b_ci01_portable_stat_still_rejects_reparse_points(monkeypatch):
    # Linux typeshed does not expose the Windows-only stat constant.
    monkeypatch.setattr(artifact, "stat", SimpleNamespace(S_ISREG=stat.S_ISREG))
    info = SimpleNamespace(st_mode=stat.S_IFREG, st_nlink=1, st_file_attributes=0)
    artifact._regular(info)
    info.st_file_attributes = 0x400
    with pytest.raises(ValueError, match="file_or_link"):
        artifact._regular(info)


def test_path_and_baseline_together_verify_and_summarize(tmp_path):
    """B2-R2-01: both opt-ins at once; every cohort carries a path, statistics read it."""
    from decimal import Decimal

    from liqva.domain.path_outcome import Barriers
    from liqva.domain.study_statistics import ReturnObservation, summarize_returns

    series, records = synthetic(70)
    spec = replace(
        make_protocol(series, 70, horizons=2, controls=(available(0),)),
        path_barriers=Barriers(50, 50),
        baseline=True,
    )
    assert {"path_barriers", "baseline"} <= set(spec.payload())
    stage = tmp_path / "both"
    observations = {}

    def collect(key, horizon, start, end, ratio):
        observations.setdefault((key[0], horizon), []).append(
            ReturnObservation(key, start, end, ratio)
        )

    manifest = artifact.write_artifact(stage, *inputs(records, series, 16), spec)
    assert artifact.verify_artifact(stage, collect=collect) == manifest
    assert artifact._protocol(manifest["protocol"]) == spec
    rows = [json.loads(raw) for raw in (stage / artifact.OUTCOMES).read_bytes().splitlines()]
    assert {row["cohort"] for row in rows} == {"event", "control", "baseline"}
    assert all(set(row["path"]) >= {"mfe_ratio", "mae_ratio", "touch"} for row in rows)
    baseline = [row for row in rows if row["cohort"] == "baseline"]
    assert {int(row["event_time_us"]) for row in baseline} == set(spec.baseline_times())
    assert any(row["path"]["touch"] is not None for row in baseline)
    cells, comparisons = summarize_returns(
        manifest["summaries"], observations, manifest["content_sha256"]
    )
    assert {cell["cohort"] for cell in cells} == {"event", "control", "baseline"}
    reference = [c.get("comparison_cohort", "control") for c in comparisons]
    assert sorted(set(reference)) == ["baseline", "control"]
    for cell in cells:
        if cell["eligible"]:
            assert Decimal(cell["minimum_return"]) <= Decimal(cell["maximum_return"])
    # Removing a path from one baseline row is a decoding failure, not a quiet downgrade.
    broken = rows[:]
    index = rows.index(baseline[0])
    broken[index] = {k: v for k, v in baseline[0].items() if k != "path"}
    reseal(stage, content=b"".join(line(row) for row in broken))
    with pytest.raises(ValueError):
        artifact.verify_artifact(stage)
