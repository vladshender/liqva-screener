"""Fixed streamed Study stage wire format shared by the trusted parent and child."""

from collections.abc import Callable, Generator
from contextlib import closing
from dataclasses import asdict, replace
import hashlib
import json
from itertools import batched
from pathlib import Path
import re
import time
from typing import Any

from liqva import study_artifact as codec
from liqva.domain.event_study import StudyProtocol
from liqva.domain.features import BarRecord, iter_swings
from liqva.study_fixture import MAX_TRANSPORT_BARS, transport_inputs
from liqva.study_history import (
    FIXTURE_QUALITY,
    STREAM_SOURCE_FILES,
    Provenance,
    _snapshot,
    run_id,
    sha,
)
from liqva.study_worker import BAR_DECIMALS, BarFile, MAX_LINE, decode_bar, encode_bar

INPUT_VERSION = "study-stream-worker-input-v1"
RECEIPT_VERSION = "study-stream-worker-receipt-v1"
STAGE_ROOT = "research-worker-stream-v1"
ARTIFACT = "artifact"
INPUT = "input.json"
BARS = "bars.jsonl"
RECEIPT = "receipt.json"
CANCEL = "cancel"
MAX_BARS_BYTES = 32 * 1024**2
MAX_METADATA = 1024**2
MAX_RECEIPT = 2048
MAX_BATCH = 256
STAGE_FILES = {INPUT: MAX_METADATA, BARS: MAX_BARS_BYTES, RECEIPT: MAX_RECEIPT, CANCEL: 0}
ARTIFACT_FILES = {
    codec.OUTCOMES: codec.MAX_CONTENT_BYTES,
    codec.MANIFEST: codec.MAX_MANIFEST_BYTES,
    codec.COMPLETE: 0,
}
SOURCE_FILES = STREAM_SOURCE_FILES + (
    "backend/liqva/study_child.py",
    "backend/liqva/study_worker.py",
    "backend/liqva/study_stream_transport.py",
    "backend/liqva/services/study_stream.py",
    "backend/liqva/services/study_jobs.py",
    "backend/liqva/study_job_contract.py",
    "backend/liqva/backup.py",
)
DECIMAL_TEXT = re.compile(r"-?[0-9]{1,40}(?:\.[0-9]{1,38})?")


def source_evidence() -> Provenance:
    snapshot = _snapshot(SOURCE_FILES, True)
    profile = json.loads(snapshot.profile_json)
    profile.update(executor="built-in-streamed-study-executor-v1", quality_spec=FIXTURE_QUALITY)
    return replace(snapshot, profile_json=codec._encoded(profile).decode("ascii"))


def input_bytes(protocol: StudyProtocol, bars: BarFile, batch: int, sources: Provenance) -> bytes:
    raw = codec._encoded(
        {
            "version": INPUT_VERSION,
            "protocol": protocol.payload(),
            "bars": asdict(bars),
            "batch": batch,
            "source_sha256": sha(sources.source_json),
        }
    )
    if len(raw) > MAX_METADATA:
        raise ValueError("study_stream_metadata_limit")
    return raw


def read_bytes(directory: Path, name: str, limit: int) -> bytes:
    with codec._open(codec._stage(directory), name, limit) as (handle, size):
        raw = handle.read(limit + 1)
        if len(raw) != size:
            raise ValueError("study_stream_stage_bytes")
        return raw


def write_bytes(directory: Path, name: str, raw: bytes) -> None:
    with (directory / name).open("xb") as handle:
        handle.write(raw)
        codec._flush(handle)


def _bar_lines(directory: Path, expected: BarFile, check: Callable[[], None]) -> Generator[bytes]:
    checksum = hashlib.sha256()
    count = total = 0
    with codec._open(codec._stage(directory), BARS, MAX_BARS_BYTES) as (handle, size):
        if size != expected.size:
            raise ValueError("study_stream_bars_size")
        while raw := handle.readline(MAX_LINE + 1):
            check()
            count += 1
            total += len(raw)
            if (
                count > expected.count
                or total > expected.size
                or len(raw) > MAX_LINE
                or not raw.endswith(b"\n")
            ):
                raise ValueError("study_input_limit")
            checksum.update(raw)
            yield raw
    if BarFile(count, total, checksum.hexdigest()) != expected:
        raise ValueError("study_stream_bars_identity")


def verify_bars(directory: Path, bars: BarFile, check: Callable[[], None]) -> None:
    for _ in _bar_lines(directory, bars, check):
        pass
    check()


def _records(
    directory: Path, bars: BarFile, protocol: StudyProtocol, check: Callable[[], None]
) -> Generator[BarRecord]:
    with closing(_bar_lines(directory, bars, check)) as lines:
        for raw in lines:
            value = codec._decode(raw[:-1])
            for number in (value["cvd_base"], *(value["bar"][key] for key in BAR_DECIMALS)):
                if number is not None and (
                    not isinstance(number, str) or not DECIMAL_TEXT.fullmatch(number)
                ):
                    raise ValueError("study_stream_bar_decimal")
            record = decode_bar(value, protocol.series.bars)
            if encode_bar(record.value) != raw:
                raise ValueError("study_stream_bar_encoding")
            yield record


def batch_size(value: object) -> int:
    if type(value) is not int or not 1 <= value <= MAX_BATCH:
        raise ValueError("study_stream_batch")
    return value


def _prepared(value: dict[str, Any], sources: Provenance) -> tuple[StudyProtocol, BarFile, int]:
    if (
        set(value) != {"version", "protocol", "bars", "batch", "source_sha256"}
        or value["version"] != INPUT_VERSION
    ):
        raise ValueError("study_stream_input_version")
    if value["source_sha256"] != sha(sources.source_json):
        raise ValueError("study_stream_source_changed")
    fields = value["bars"]
    if not isinstance(fields, dict) or set(fields) != {"count", "size", "sha256"}:
        raise ValueError("study_stream_bars_identity")
    count, size, digest = fields["count"], fields["size"], fields["sha256"]
    if (
        type(count) is not int
        or not 8 <= count <= MAX_TRANSPORT_BARS
        or type(size) is not int
        or not count <= size <= MAX_BARS_BYTES
        or not isinstance(digest, str)
        or not re.fullmatch(r"[0-9a-f]{64}", digest)
    ):
        raise ValueError("study_stream_bars_identity")
    protocol, _, _ = transport_inputs(count)
    if value["protocol"] != protocol.payload():
        raise ValueError("study_stream_fixture_protocol")
    return protocol, BarFile(count, size, digest), batch_size(value["batch"])


def receipt_bytes(raw: bytes, artifact: dict[str, Any]) -> bytes:
    return codec._encoded(
        {
            "version": RECEIPT_VERSION,
            "input_sha256": sha(raw),
            "artifact_id": artifact["artifact_id"],
            "protocol_id": artifact["protocol_id"],
            "input_ref_id": artifact["input_ref_id"],
            "manifest_sha256": sha(codec._encoded(artifact)),
            "content_sha256": artifact["content_sha256"],
            "marker_sha256": sha(b""),
        }
    )


def execute_stream(directory: Path, expected_input_sha256: str) -> None:
    directory = codec._stage(directory)
    if directory.parent.name != STAGE_ROOT or directory != Path.cwd():
        raise ValueError("study_stream_stage_directory")
    run_id(directory.name)
    last_check = 0.0

    def check() -> None:
        nonlocal last_check
        at = time.monotonic()
        if at - last_check >= 0.02:
            last_check = at
            try:
                (directory / CANCEL).lstat()
            except FileNotFoundError:
                return
            raise ValueError("cancelled")

    check()
    raw = read_bytes(directory, INPUT, MAX_METADATA)
    # This digest comes from the parent's launch arguments, outside the mutable stage.
    if (
        not re.fullmatch(r"[0-9a-f]{64}", expected_input_sha256)
        or sha(raw) != expected_input_sha256
    ):
        raise ValueError("study_stream_prepared_input_mismatch")
    sources = source_evidence()
    protocol, bars, batch = _prepared(codec._decode(raw), sources)
    with (
        closing(_records(directory, bars, protocol, check)) as primary,
        closing(_records(directory, bars, protocol, check)) as features,
    ):
        codec.write_artifact(
            directory / ARTIFACT,
            batched(primary, batch),
            iter_swings(features, protocol.series, check=check),
            protocol,
            check=check,
        )
    artifact = codec.verify_artifact(directory / ARTIFACT, check=check)
    if source_evidence() != sources or read_bytes(directory, INPUT, MAX_METADATA) != raw:
        raise ValueError("study_stream_inputs_changed")
    check()
    write_bytes(directory, RECEIPT, receipt_bytes(raw, artifact))
