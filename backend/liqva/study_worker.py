"""Fixed trusted child: bounded JSON staging -> accepted pure kernel. No Store or owner."""

from collections.abc import Callable, Iterable, Iterator
from dataclasses import asdict, dataclass
from decimal import Decimal
import hashlib
import json
import os
from pathlib import Path
import sys
from typing import Any

from liqva.domain.completed_bars import CompletedBar, QualityPolicy, QualitySpan
from liqva.domain.dataset_ref import DatasetRef
from liqva.domain.event_study import StudyProtocol, _wire, study
from liqva.domain.features import BarRecord, BarSeriesRef, FeatureSeriesRef, SwingSpec, iter_swings
from liqva.domain.indicators import Bar
from liqva.domain.v2 import TimeRange

MAX_BARS = 4096
MAX_INPUT_BYTES = 8 * 1024**2
MAX_LINE = 16384
VERSION = "study-worker-input-v1"
BAR_DECIMALS = (
    "open",
    "high",
    "low",
    "close",
    "buy_base",
    "sell_base",
    "volume_base",
    "delta_base",
    "quote_volume",
)


def encoded(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()


def protocol(value: dict[str, Any]) -> StudyProtocol:
    bars = value["series"]["bars"]
    q = bars["quality"]
    quality = QualityPolicy(
        q["profile_id"],
        tuple(
            QualitySpan(
                TimeRange(int(s["range"]["start_us"]), int(s["range"]["end_us"])),
                s["coverage"],
                s["evidence_id"],
            )
            for s in q["spans"]
        ),
    )
    series = BarSeriesRef(
        DatasetRef(**bars["dataset"]),
        int(bars["timeframe_s"]),
        int(bars["lag_us"]),
        bars["config_id"],
        quality,
        bars["algorithm"],
    )
    spec = value["series"]["spec"]
    feature = FeatureSeriesRef(
        series,
        SwingSpec(int(spec["timeframe_s"]), int(spec["left"]), int(spec["right"]), spec["side"]),
    )
    return StudyProtocol(
        feature,
        TimeRange(int(value["range"]["start_us"]), int(value["range"]["end_us"])),
        tuple(map(int, value["horizons_us"])),
        int(value["max_delay_us"]),
        tuple(map(int, value["controls_us"])),
        value["overlap"],
        value["basis"],
    )


@dataclass(frozen=True)
class BarFile:
    count: int
    size: int
    sha256: str


def encode_bar(bar: CompletedBar) -> bytes:
    return encoded(_wire(asdict(bar))) + b"\n"


def stage_bars(
    path: Path,
    batches: Iterable[Iterable[CompletedBar]],
    check: Callable[[], None],
    *,
    max_bars: int = MAX_BARS,
    max_bytes: int = MAX_INPUT_BYTES,
    sync: bool = False,
) -> BarFile:
    checksum = hashlib.sha256()
    count = total = 0
    with path.open("xb") as handle:
        for batch in batches:
            check()
            for bar in batch:
                if sync:
                    check()
                raw = encode_bar(bar)
                count += 1
                total += len(raw)
                if count > max_bars or len(raw) > MAX_LINE or total > max_bytes:
                    raise ValueError("study_input_limit")
                handle.write(raw)
                checksum.update(raw)
        if sync:
            handle.flush()
            os.fsync(handle.fileno())
    return BarFile(count, total, checksum.hexdigest())


def decode_bar(value: dict[str, Any], series: BarSeriesRef) -> BarRecord:
    b = value["bar"]
    for key in ("start_us", "end_us", "execution_count", "aggregate_event_count"):
        if b[key] is not None:
            b[key] = int(b[key])
    for key in BAR_DECIMALS:
        if b[key] is not None:
            b[key] = Decimal(b[key])
    value["bar"] = Bar(**b)
    for key in ("anchor_us", "algorithm_available_at_us", "segment_start_us"):
        if value[key] is not None:
            value[key] = int(value[key])
    if value["cvd_base"] is not None:
        value["cvd_base"] = Decimal(value["cvd_base"])
    return BarRecord(series, CompletedBar(**value))


def records(path: Path, series: BarSeriesRef) -> Iterator[BarRecord]:
    total = 0
    with path.open("rb") as handle:
        for count in range(MAX_BARS + 1):
            if (path.parent / "cancel").exists():
                raise ValueError("cancelled")
            raw = handle.readline(MAX_LINE + 1)
            if not raw:
                return
            total += len(raw)
            if count == MAX_BARS or len(raw) > MAX_LINE or total > MAX_INPUT_BYTES:
                raise ValueError("study_input_limit")
            value = json.loads(raw)
            yield decode_bar(value, series)


def execute(directory: Path) -> None:
    with (directory / "input.json").open("rb") as handle:
        raw = handle.read(1024**2 + 1)
    if len(raw) > 1024**2:
        raise ValueError("study_metadata_limit")
    value = json.loads(raw)
    if set(value) != {"version", "protocol", "bars_sha256"} or value["version"] != VERSION:
        raise ValueError("study_input_version")
    path = directory / "bars.jsonl"
    if path.stat().st_size > MAX_INPUT_BYTES:
        raise ValueError("study_input_limit")
    with path.open("rb") as handle:
        if hashlib.file_digest(handle, "sha256").hexdigest() != value["bars_sha256"]:
            raise ValueError("study_input_hash")
    spec = protocol(value["protocol"])
    if not isinstance(spec.series, FeatureSeriesRef):
        raise ValueError("study_input_version")
    result = study(
        ((b,) for b in records(path, spec.series.bars)),
        iter_swings(records(path, spec.series.bars), spec.series),
        spec,
    )
    output = encoded(result.payload())
    if len(output) > 1024**2:
        raise ValueError("study_output_limit")
    (directory / "output.json").write_bytes(output)
    (directory / "receipt.json").write_bytes(
        encoded(
            {
                "version": VERSION,
                "input_sha256": hashlib.sha256(raw).hexdigest(),
                "output_sha256": hashlib.sha256(output).hexdigest(),
            }
        )
    )


if __name__ == "__main__":
    try:
        execute(Path(sys.argv[1]))
    except BaseException:
        sys.exit(1)
