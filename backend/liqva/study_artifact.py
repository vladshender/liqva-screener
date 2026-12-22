"""Internal staged Study artifacts and sequential, verified pages."""

import hashlib
import json
import os
import re
import stat
from collections.abc import Callable, Iterable, Iterator
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from decimal import Context, Decimal, ROUND_HALF_EVEN
from pathlib import Path
from typing import Any, BinaryIO

from liqva.crypto_ingest import safe_directory, sync_directory
from liqva.domain.completed_bars import QualityPolicy, QualitySpan
from liqva.domain.dataset_ref import DatasetRef
from liqva.domain.path_outcome import Barriers, outcome_return
from liqva.domain.event_study import (
    ALGORITHM,
    AVAILABILITY,
    MAX_ANCHORS,
    MAX_HORIZONS,
    MAX_STREAM_ANCHORS,
    MAX_STREAM_RESULTS,
    NUMERIC,
    Cohort,
    Endpoint,
    Outcome,
    StudyFeature,
    StudyProtocol,
    SummaryCounts,
    checked_endpoint_price,
    reserve_anchor,
    scheduled_bar,
    study_stream,
)
from liqva.domain.event_source import detector, detector_for
from liqva.domain.features import BarRecord, BarRef, BarSeriesRef
from liqva.domain.v2 import MAX_TIME_US, TimeRange, digest
from liqva.ingest import contained_open
from liqva.storage import canonical

FORMAT = "streamed-study-artifact-v1"
OUTCOMES = "outcomes.jsonl"
MANIFEST = "manifest.json"
COMPLETE = "complete"
MAX_LINE_BYTES = 64 * 1024
MAX_CONTENT_BYTES = 32 * 1024**2
MAX_MANIFEST_BYTES = 1024**2
MAX_PAGE_ROWS = 100
MAX_PAGE_BYTES = 256 * 1024
WINDOWS_REPARSE_POINT = 0x400
NO_START = frozenset(("overlap_rejected", "excess_start_delay", "missing_prefix"))
NEEDS_START = frozenset(("gap", "excess_end_delay", "missing_end", "horizon_outside_range"))
QUALITY_REASONS = frozenset(("unknown", "excluded", "empty_ohlc"))
CENSORED_REASONS = NO_START | NEEDS_START | QUALITY_REASONS
ReturnCollector = Callable[[tuple[Cohort, int, int], int, int, int, Decimal], None]


@dataclass(frozen=True)
class PageCursor:
    artifact_id: str
    offset: int


@dataclass(frozen=True)
class ArtifactPage:
    artifact_id: str
    row_count: int
    offset: int
    rows: tuple[bytes, ...]
    next_cursor: PageCursor | None


def _encoded(value: object) -> bytes:
    return canonical(value).encode("utf-8")


def _decode(raw: bytes) -> dict[str, Any]:
    try:
        value = json.loads(raw.decode("utf-8"))
        if isinstance(value, dict) and _encoded(value) == raw:
            return value
    except (ValueError, RecursionError):
        pass
    raise ValueError("study_artifact_noncanonical_json")


def _uint(value: object) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"0|[1-9][0-9]{0,18}", value):
        raise ValueError("study_artifact_integer")
    number = int(value)
    if number > MAX_TIME_US:
        raise ValueError("study_artifact_integer")
    return number


def _count(value: object, maximum: int) -> int:
    if type(value) is not int or not 0 <= value <= maximum:
        raise ValueError("study_artifact_count")
    return value


def _dataset_fields(dataset: DatasetRef) -> tuple[str, ...]:
    fields = (
        dataset.instrument_id,
        dataset.series_id,
        dataset.revision_id,
        dataset.manifest_sha256,
        dataset.identity_json,
        dataset.provenance_json,
    )
    if (
        any(not isinstance(v, str) for v in fields)
        or not re.fullmatch(r"[0-9a-f]{64}", dataset.manifest_sha256)
        or (dataset.pin_id is not None and not isinstance(dataset.pin_id, str))
    ):
        raise ValueError("study_artifact_dataset")
    return fields if dataset.pin_id is None else (*fields, dataset.pin_id)


def _protocol(value: Any) -> StudyProtocol:
    # Construct the accepted typed protocol and round-trip every nested wire field.
    try:
        bars = value["series"]["bars"]
        q = bars["quality"]
        spans = q["spans"]
        if not isinstance(spans, list) or len(spans) > 4096:
            raise ValueError("study_artifact_quality")
        dataset = DatasetRef(**bars["dataset"])
        _dataset_fields(dataset)
        bar_series = BarSeriesRef(
            dataset,
            _uint(bars["timeframe_s"]),
            _uint(bars["lag_us"]),
            bars["config_id"],
            QualityPolicy(
                q["profile_id"],
                tuple(
                    QualitySpan(
                        TimeRange(_uint(s["range"]["start_us"]), _uint(s["range"]["end_us"])),
                        s["coverage"],
                        s["evidence_id"],
                    )
                    for s in spans
                ),
            ),
            bars["algorithm"],
        )
        spec = value["series"]["spec"]
        bounds = value["range"]
        horizons, controls = value["horizons_us"], value["controls_us"]
        if (
            not isinstance(horizons, list)
            or not 1 <= len(horizons) <= MAX_HORIZONS
            or not isinstance(controls, list)
            or len(controls) > MAX_ANCHORS
        ):
            raise ValueError("study_artifact_protocol")
        rule = detector(spec["algorithm"])
        series = rule.series(bar_series, rule.spec_from_wire(spec, _uint))
        protocol = StudyProtocol(
            series,
            TimeRange(_uint(bounds["start_us"]), _uint(bounds["end_us"])),
            tuple(map(_uint, horizons)),
            _uint(value["max_delay_us"]),
            tuple(map(_uint, controls)),
            value["overlap"],
            value["basis"],
            _barriers(value["path_barriers"]) if "path_barriers" in value else None,
            value.get("baseline"),
            _release_delays(value["fx_release_delays"]) if "fx_release_delays" in value else None,
        )
        if _encoded(protocol.payload()) != _encoded(value):
            raise ValueError("study_artifact_protocol")
        return protocol
    except (AttributeError, KeyError, TypeError, ValueError) as exc:
        raise ValueError("study_artifact_protocol") from exc


def _release_delays(value: Any) -> tuple[tuple[int, int], ...]:
    from liqva.fx_m1 import MAX_OUTPUT_BARS

    if (
        not isinstance(value, list)
        or len(value) > MAX_OUTPUT_BARS
        or any(not isinstance(row, list) or len(row) != 2 for row in value)
    ):
        raise ValueError("study_artifact_release_delays")
    return tuple((_uint(index), _uint(delay)) for index, delay in value)


def _barriers(value: Any) -> Barriers:
    if not isinstance(value, dict) or set(value) != {"upper_bps", "lower_bps"}:
        raise ValueError("study_artifact_protocol")
    return Barriers(
        *(None if value[k] is None else _uint(value[k]) for k in ("upper_bps", "lower_bps"))
    )


def _path(
    value: Any,
    protocol: StudyProtocol,
    ratio: Decimal | None,
    start: Endpoint | None,
    end: Endpoint | None,
) -> None:
    """Shape and invariants; values need the bars and are recomputed on rerun."""
    barriers = protocol.path_barriers
    assert barriers is not None
    keys = {"mfe_ratio", "mae_ratio", "touch", "touch_available_at_us", "reason"}
    if not isinstance(value, dict) or set(value) != keys:
        raise ValueError("study_artifact_path")
    if ratio is None:
        if value != {**dict.fromkeys(keys), "reason": "outcome_unavailable"}:
            raise ValueError("study_artifact_path")
        return
    assert start is not None and end is not None
    try:
        mfe, mae = Decimal(value["mfe_ratio"]), Decimal(value["mae_ratio"])
    except (TypeError, ArithmeticError):
        raise ValueError("study_artifact_path") from None
    touch, at = value["touch"], value["touch_available_at_us"]
    if (
        value["reason"] is not None
        or format(mfe, "f") != value["mfe_ratio"]
        or format(mae, "f") != value["mae_ratio"]
        or mfe.as_tuple().exponent != -12
        or mae.as_tuple().exponent != -12
        or not mfe >= ratio >= mae
        or mfe < 0
        or mae > 0
        or touch not in _touches(barriers)
        or (at is None) != (touch in ("none", None))
        or (at is not None and not _valid_touch(_uint(at), protocol, start, end))
    ):
        raise ValueError("study_artifact_path")
    # LQA-R2-06: a touch implies the excursion reached that barrier; `none` implies neither
    # excursion passed one (rounding can only bring a near miss up to the level).
    up = Decimal(barriers.upper_bps) / 10_000 if barriers.upper_bps else None
    down = -Decimal(barriers.lower_bps) / 10_000 if barriers.lower_bps else None
    if (
        (touch in ("upper", "ambiguous") and (up is None or mfe < up))
        or (touch in ("lower", "ambiguous") and (down is None or mae > down))
        or (
            touch == "none" and ((up is not None and mfe > up) or (down is not None and mae < down))
        )
    ):
        raise ValueError("study_artifact_path")


def _valid_touch(at: int, protocol: StudyProtocol, start: Endpoint, end: Endpoint) -> bool:
    if not start.available_at_us <= at <= end.available_at_us:
        return False
    if at == start.available_at_us:
        if protocol.fx_release_delays is None:
            return False
        next_close = protocol.series.bars.close_at_or_after(start.bar_end_us + 1)
        return next_close <= end.bar_end_us and protocol.release_at(next_close) == at
    scheduled = scheduled_bar(at, protocol)
    return scheduled is not None and scheduled[1] == at


def _touches(barriers: Barriers) -> tuple[str | None, ...]:
    if not barriers.any:
        return (None,)
    return (
        "none",
        *(("upper",) if barriers.upper_bps else ()),
        *(("lower",) if barriers.lower_bps else ()),
        *(("ambiguous",) if barriers.upper_bps and barriers.lower_bps else ()),
    )


def _metadata(protocol: StudyProtocol) -> dict[str, object]:
    return {
        "format": FORMAT,
        "algorithm": ALGORITHM,
        "numeric_profile": NUMERIC,
        "availability": AVAILABILITY,
        "protocol": protocol.payload(),
        "protocol_id": protocol.protocol_id,
        "input_ref_id": protocol.input_ref_id,
    }


def _endpoint(value: Any, protocol: StudyProtocol) -> Endpoint | None:
    if value is None:
        return None
    if not isinstance(value, dict) or set(value) != {
        "bar_start_us",
        "bar_end_us",
        "available_at_us",
        "price",
    }:
        raise ValueError("study_artifact_endpoint")
    price = value["price"]
    if not isinstance(price, str) or not re.fullmatch(
        r"(0|[1-9][0-9]{0,29})(\.[0-9]{1,8})?", price
    ):
        raise ValueError("study_artifact_endpoint_price")
    start = _uint(value["bar_start_us"])
    end = _uint(value["bar_end_us"])
    available = _uint(value["available_at_us"])
    series = protocol.series.bars
    if (
        not series.valid_bounds(start, end)
        or available != protocol.release_at(end)
        or not protocol.range.contains(available)
        or series.quality.at(start, end)[0] != "complete"
    ):
        raise ValueError("study_artifact_endpoint_time")
    return Endpoint(start, end, available, checked_endpoint_price(Decimal(price)))


def _refs(refs: Any, protocol: StudyProtocol, event: int, available: int) -> None:
    series = protocol.series
    bars = series.bars
    left, right = detector_for(series).window(series.spec)
    if not isinstance(refs, list) or len(refs) != left + right + 1:
        raise ValueError("study_artifact_refs")
    parsed: list[BarRef] = []
    for value in refs:
        if (
            not isinstance(value, dict)
            or set(value) != {"start_us", "end_us", "available_at_us", "coverage", "reasons"}
            or value["coverage"] != "complete"
            or not isinstance(value["reasons"], str)
        ):
            raise ValueError("study_artifact_refs")
        ref = BarRef(
            bars,
            _uint(value["start_us"]),
            _uint(value["end_us"]),
            _uint(value["available_at_us"]),
            value["coverage"],
            value["reasons"],
        )
        if ref.available_at_us != protocol.release_at(ref.end_us):
            raise ValueError("study_artifact_refs_release")
        parsed.append(ref)
    if parsed[left].start_us != event or any(
        a.end_us != b.start_us for a, b in zip(parsed, parsed[1:])
    ):
        raise ValueError("study_artifact_refs")
    if available != parsed[-1].available_at_us:
        raise ValueError("study_artifact_confirmation")
    if bars.quality.at(parsed[0].start_us, parsed[-1].end_us)[0] != "complete":
        raise ValueError("study_artifact_refs_quality")


def _row(
    row: dict[str, Any], protocol: StudyProtocol, baseline: set[int] | None = None
) -> tuple[tuple[Cohort, int, int], int, Decimal | None, str | None]:
    if set(row) != {
        "cohort",
        "event_time_us",
        "available_at_us",
        "horizon_us",
        "start",
        "end",
        "return_ratio",
        "reason",
        "input_refs",
    } | ({"path"} if protocol.path_barriers is not None else set()):
        raise ValueError("study_artifact_row_shape")
    cohort = row["cohort"]
    event, available, horizon = map(
        _uint, (row["event_time_us"], row["available_at_us"], row["horizon_us"])
    )
    if (
        cohort not in protocol.cohorts
        or horizon not in protocol.horizons_us
        or not protocol.range.contains(available)
    ):
        raise ValueError("study_artifact_row_key")
    if cohort == "event":
        _refs(row["input_refs"], protocol, event, available)
    else:
        slots: tuple[int, ...] | set[int] = protocol.controls_us
        if cohort == "baseline":
            slots = protocol.baseline_times() if baseline is None else baseline
        if event != available or available not in slots or row["input_refs"] != []:
            raise ValueError("study_artifact_" + cohort)

    start, end = (_endpoint(row[k], protocol) for k in ("start", "end"))
    scheduled = scheduled_bar(available, protocol)
    late_start = scheduled is not None and scheduled[1] - available > protocol.max_delay_us
    if start is not None and (start.bar_end_us, start.available_at_us) != scheduled:
        raise ValueError("study_artifact_start")
    target = (scheduled[1] if scheduled is not None else available) + horizon
    scheduled_end = scheduled_bar(target, protocol)
    late_end = scheduled_end is not None and scheduled_end[1] - target > protocol.max_delay_us
    reason = row["reason"]
    ratio = None
    if reason is None:
        if (
            start is None
            or end is None
            or late_start
            or late_end
            or (end.bar_end_us, end.available_at_us) != scheduled_end
        ):
            raise ValueError("study_artifact_eligible")
        if protocol.series.bars.quality.at(start.bar_start_us, end.bar_end_us)[0] != "complete":
            raise ValueError("study_artifact_eligible_quality")
        ratio = outcome_return(start.price, end.price)
        if row["return_ratio"] != format(ratio, "f"):
            raise ValueError("study_artifact_return")
    elif (
        not isinstance(reason, str)
        or reason not in CENSORED_REASONS
        or end is not None
        or row["return_ratio"] is not None
        or (reason in NO_START and start is not None)
        or (reason in NEEDS_START and start is None)
        or (reason == "overlap_rejected" and protocol.overlap != "reject")
        or (reason != "overlap_rejected" and late_start != (reason == "excess_start_delay"))
        or (scheduled is None and reason not in ("overlap_rejected", "missing_prefix"))
        or (start is not None and late_end != (reason == "excess_end_delay"))
        or (
            reason in ("missing_end", "horizon_outside_range")
            and (target >= protocol.range.end_us) != (reason == "horizon_outside_range")
        )
    ):
        raise ValueError("study_artifact_censoring")
    if protocol.path_barriers is not None:
        _path(row["path"], protocol, ratio, start, end)
    return (cohort, available, event), horizon, ratio, reason


def _fingerprint(info: os.stat_result) -> tuple[int, ...]:
    return (
        info.st_dev,
        info.st_ino,
        info.st_mode,
        info.st_nlink,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
    )


def _file_id(info: os.stat_result) -> tuple[int, int]:
    return info.st_dev, info.st_ino


def _stage(path: Path) -> Path:
    if ".." in path.parts or any(":" in part for part in path.parts if part != path.anchor):
        raise ValueError("study_artifact_stage_path")
    return safe_directory(path)


def _owned_stage(stage: Path, identity: tuple[int, int]) -> None:
    if _file_id(_stage(stage).lstat()) != identity:
        raise ValueError("study_artifact_changed")


def _regular(info: os.stat_result) -> None:
    if (
        not stat.S_ISREG(info.st_mode)
        or info.st_nlink != 1
        or getattr(info, "st_file_attributes", 0) & WINDOWS_REPARSE_POINT
    ):
        raise ValueError("study_artifact_file_or_link")


@contextmanager
def _open(stage: Path, name: str, maximum: int) -> Iterator[tuple[BinaryIO, int]]:
    path = stage / name
    before = path.lstat()
    _regular(before)
    if before.st_size > maximum:
        raise ValueError("study_artifact_bytes")
    with contained_open(stage, name) as handle:
        opened = os.fstat(handle.fileno())
        _regular(opened)
        # Windows lstat and fstat can report different ctime for the same
        # unchanged file. Compare each view to itself after reading.
        if _file_id(opened) != _file_id(before) or opened.st_size != before.st_size:
            raise ValueError("study_artifact_changed")
        yield handle, opened.st_size
        after = path.lstat()
        _regular(after)
        if _fingerprint(before) != _fingerprint(after) or _fingerprint(opened) != _fingerprint(
            os.fstat(handle.fileno())
        ):
            raise ValueError("study_artifact_changed")


def _scan(
    stage: Path,
    *,
    complete: bool,
    limit: int,
    cursor: PageCursor | None,
    check: Callable[[], None] = lambda: None,
    collect: ReturnCollector | None = None,
) -> tuple[dict[str, Any], ArtifactPage]:
    check()
    stage = _stage(stage)
    directory = stage.lstat()
    if not stat.S_ISDIR(directory.st_mode):
        raise ValueError("study_artifact_stage_path")
    names = {OUTCOMES, MANIFEST, COMPLETE} if complete else {OUTCOMES, MANIFEST}
    with os.scandir(stage) as entries:
        if any(entry.name not in names for entry in entries):
            raise ValueError("study_artifact_stage_entries")
    with ExitStack() as handles:
        if complete:
            marker, _ = handles.enter_context(_open(stage, COMPLETE, 0))
            if marker.read(1):
                raise ValueError("study_artifact_marker")
        meta, meta_size = handles.enter_context(_open(stage, MANIFEST, MAX_MANIFEST_BYTES))
        raw_meta = meta.read(MAX_MANIFEST_BYTES + 1)
        if len(raw_meta) != meta_size:
            raise ValueError("study_artifact_manifest_bytes")
        manifest = _decode(raw_meta)
        artifact_id = manifest.pop("artifact_id", None)
        if artifact_id != digest(FORMAT, manifest):
            raise ValueError("study_artifact_identity")
        protocol = _protocol(manifest.get("protocol"))
        metadata = _metadata(protocol)
        if set(manifest) != {
            *metadata,
            "row_count",
            "byte_count",
            "content_sha256",
            "summaries",
        } or any(manifest[k] != v for k, v in metadata.items()):
            raise ValueError("study_artifact_manifest")
        count = _count(manifest["row_count"], MAX_STREAM_RESULTS)
        byte_count = _count(manifest["byte_count"], MAX_CONTENT_BYTES)
        checksum = manifest["content_sha256"]
        if not isinstance(checksum, str) or not re.fullmatch(r"[0-9a-f]{64}", checksum):
            raise ValueError("study_artifact_hash")
        offset = cursor.offset if cursor else 0
        if cursor is not None and (cursor.artifact_id != artifact_id or offset > count):
            raise ValueError("study_artifact_cursor")
        content, content_size = handles.enter_context(_open(stage, OUTCOMES, MAX_CONTENT_BYTES))
        if content_size != byte_count:
            raise ValueError("study_artifact_content_bytes")
        rows = _scan_rows(
            content,
            protocol,
            count,
            byte_count,
            checksum,
            manifest["summaries"],
            offset,
            limit,
            check,
            collect,
        )
    if _fingerprint(_stage(stage).lstat()) != _fingerprint(directory):
        raise ValueError("study_artifact_changed")
    check()
    manifest["artifact_id"] = artifact_id
    watermark = offset + len(rows)
    next_cursor = PageCursor(artifact_id, watermark) if watermark < count and limit else None
    return manifest, ArtifactPage(artifact_id, count, offset, rows, next_cursor)


def _scan_rows(
    content: BinaryIO,
    protocol: StudyProtocol,
    count: int,
    byte_count: int,
    checksum: str,
    summaries: Any,
    offset: int,
    limit: int,
    check: Callable[[], None],
    collect: ReturnCollector | None,
) -> tuple[bytes, ...]:
    horizons = {h: 1 << index for index, h in enumerate(protocol.horizons_us)}
    full_mask = (1 << len(horizons)) - 1
    anchors: dict[tuple[Cohort, int, int], tuple[int, bytes, bool]] = {}
    cells = {(c, h): SummaryCounts() for c in protocol.cohorts for h in horizons}
    baseline = set(protocol.baseline_times())
    numeric = Context(prec=100, rounding=ROUND_HALF_EVEN)
    hasher = hashlib.sha256()
    page: list[bytes] = []
    seen = size = page_size = 0
    while raw := content.readline(MAX_LINE_BYTES + 1):
        check()
        size += len(raw)
        if (
            len(raw) > MAX_LINE_BYTES
            or size > byte_count
            or seen >= count
            or not raw.endswith(b"\n")
        ):
            raise ValueError("study_artifact_line_or_count")
        hasher.update(raw)
        row = _decode(raw[:-1])
        key, horizon, ratio, reason = _row(row, protocol, baseline)
        evidence = hashlib.sha256(_encoded([row["start"], row["input_refs"]])).digest()
        rejected = reason == "overlap_rejected"
        mask, previous_evidence, previous_rejection = anchors.get(key, (0, evidence, rejected))
        bit = horizons[horizon]
        if mask & bit:
            raise ValueError("study_artifact_duplicate")
        if not mask and len(anchors) >= MAX_STREAM_ANCHORS:
            raise ValueError("study_artifact_anchor_limit")
        if previous_rejection != rejected:
            raise ValueError("study_artifact_overlap_horizons")
        if previous_evidence != evidence:
            raise ValueError("study_artifact_anchor_evidence")
        anchors[key] = (mask | bit, evidence, rejected)
        cell = (key[0], horizon)
        cells[cell].add(ratio, reason, numeric)
        if collect is not None and ratio is not None:
            collect(
                key,
                horizon,
                int(row["start"]["available_at_us"]),
                int(row["end"]["available_at_us"]),
                ratio,
            )
        if (
            seen == offset + len(page)
            and len(page) < limit
            and page_size + len(raw) <= MAX_PAGE_BYTES
        ):
            page.append(raw)
            page_size += len(raw)
        seen += 1
    if seen != count or size != byte_count or checksum != hasher.hexdigest():
        raise ValueError("study_artifact_integrity")
    if (
        any(mask != full_mask for mask, _, _ in anchors.values())
        or sum(key[0] == "control" for key in anchors) != len(protocol.controls_us)
        or {key[1] for key in anchors if key[0] == "baseline"} != baseline
    ):
        raise ValueError("study_artifact_anchor_horizons")
    if protocol.overlap == "reject":
        # Outcome resolution order can differ from reservation order.
        reserved = dict.fromkeys(protocol.cohorts, -1)
        for key in sorted(anchors):
            cohort, available, _ = key
            rejected, reserved[cohort] = reserve_anchor(protocol, available, reserved[cohort])
            if rejected != anchors[key][2]:
                raise ValueError("study_artifact_overlap_reservation")
    if _encoded(summaries) != _encoded(
        [value.summary(c, h).payload() for (c, h), value in cells.items()]
    ):
        raise ValueError("study_artifact_summaries")
    return tuple(page)


def _flush(handle: BinaryIO) -> None:
    handle.flush()
    os.fsync(handle.fileno())


def write_artifact(
    stage: Path,
    bar_batches: Iterable[tuple[BarRecord, ...]],
    feature_results: Iterable[StudyFeature],
    protocol: StudyProtocol,
    *,
    check: Callable[[], None] = lambda: None,
) -> dict[str, Any]:
    """Exclusively create a fresh stage. The caller owns its lifetime and both inputs."""
    check()
    bars = protocol.series.bars
    if sum(map(len, (*_dataset_fields(bars.dataset), bars.config_id))) > MAX_MANIFEST_BYTES:
        raise ValueError("study_artifact_manifest_bytes")
    stage = _stage(stage)
    stage.mkdir(mode=0o700)
    directory_id = _file_id(stage.lstat())
    hasher = hashlib.sha256()
    count = size = 0
    with (stage / OUTCOMES).open("xb") as content:

        def sink(outcome: Outcome) -> None:
            nonlocal count, size
            check()
            if sum(len(ref.reasons) for ref in outcome.input_refs) > MAX_LINE_BYTES:
                raise ValueError("study_artifact_output_bytes")
            raw = _encoded(outcome.payload()) + b"\n"
            if len(raw) > MAX_LINE_BYTES or size + len(raw) > MAX_CONTENT_BYTES:
                raise ValueError("study_artifact_output_bytes")
            content.write(raw)
            hasher.update(raw)
            count += 1
            size += len(raw)

        summaries = study_stream(bar_batches, feature_results, protocol, on_outcome=sink)
        _flush(content)
        file_id = _file_id(os.fstat(content.fileno()))
    _owned_stage(stage, directory_id)
    if _file_id((stage / OUTCOMES).lstat()) != file_id:
        raise ValueError("study_artifact_changed")
    manifest = {
        **_metadata(protocol),
        "row_count": count,
        "byte_count": size,
        "content_sha256": hasher.hexdigest(),
        "summaries": [s.payload() for s in summaries],
    }
    manifest["artifact_id"] = digest(FORMAT, manifest)
    raw = _encoded(manifest)
    if len(raw) > MAX_MANIFEST_BYTES:
        raise ValueError("study_artifact_manifest_bytes")
    with (stage / MANIFEST).open("xb") as handle:
        handle.write(raw)
        _flush(handle)
    files = tuple(stage / name for name in (OUTCOMES, MANIFEST))
    before = tuple(_fingerprint(path.lstat()) for path in files)
    verified, _ = _scan(stage, complete=False, limit=0, cursor=None, check=check)
    if verified != manifest:
        raise ValueError("study_artifact_changed")
    sync_directory(stage)
    _owned_stage(stage, directory_id)
    if before != tuple(_fingerprint(path.lstat()) for path in files):
        raise ValueError("study_artifact_changed")
    # The empty file is complete at exclusive creation. Data and metadata were
    # synced, closed and verified above. A caller may discard an incomplete stage.
    check()
    (stage / COMPLETE).touch(mode=0o600, exist_ok=False)
    return verified


def verify_artifact(
    stage: Path, *, check: Callable[[], None] = lambda: None, collect: ReturnCollector | None = None
) -> dict[str, Any]:
    return _scan(stage, complete=True, limit=0, cursor=None, check=check, collect=collect)[0]


def read_page(
    stage: Path, *, limit: int = MAX_PAGE_ROWS, cursor: PageCursor | None = None
) -> ArtifactPage:
    return _verified_page(stage, limit=limit, cursor=cursor)[1]


def _verified_page(
    stage: Path,
    *,
    limit: int,
    cursor: PageCursor | None,
    check: Callable[[], None] = lambda: None,
) -> tuple[dict[str, Any], ArtifactPage]:
    if type(limit) is not int or not 1 <= limit <= MAX_PAGE_ROWS:
        raise ValueError("study_artifact_page_limit")
    if cursor is not None and (
        not isinstance(cursor, PageCursor)
        or type(cursor.offset) is not int
        or not 0 <= cursor.offset <= MAX_STREAM_RESULTS
        or not isinstance(cursor.artifact_id, str)
        or not re.fullmatch(FORMAT + r"_[0-9a-f]{64}", cursor.artifact_id)
    ):
        raise ValueError("study_artifact_cursor")
    return _scan(stage, complete=True, limit=limit, cursor=cursor, check=check)
