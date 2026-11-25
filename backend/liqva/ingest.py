"""Operator-provisioned catalogue and bounded ZIP-to-canonical adapter. No network."""

from collections.abc import Generator, Iterator
from contextlib import contextmanager
import csv
from dataclasses import dataclass
from datetime import date, datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import stat
from typing import BinaryIO
from uuid import NAMESPACE_URL, uuid5
import zipfile

from liqva.domain import (
    Feed,
    Identity,
    Market,
    Profile,
    Span,
    Trade,
    decimal_value,
    epoch_us,
    integer_value,
)

MAX_ZIP = 2 * 1024**3
MAX_EXPANDED = 20 * 1024**3
MAX_LINE = 64 * 1024
HEADERS = {
    (Market.SPOT, Feed.RAW): (
        "id",
        "price",
        "qty",
        "quoteQty",
        "time",
        "isBuyerMaker",
        "isBestMatch",
    ),
    (Market.SPOT, Feed.AGG): ("a", "p", "q", "f", "l", "T", "m", "M"),
    (Market.PERP, Feed.RAW): ("id", "price", "qty", "quote_qty", "time", "is_buyer_maker"),
    (Market.PERP, Feed.AGG): (
        "agg_trade_id",
        "price",
        "quantity",
        "first_trade_id",
        "last_trade_id",
        "transact_time",
        "is_buyer_maker",
    ),
}


def digest(handle: BinaryIO) -> str:
    handle.seek(0)
    hasher = hashlib.sha256()
    while chunk := handle.read(1024 * 1024):
        hasher.update(chunk)
    handle.seek(0)
    return hasher.hexdigest()


@contextmanager
def contained_open(root: Path, relative: str) -> Iterator[BinaryIO]:
    root = root.resolve(strict=True)
    candidate = root / relative
    if candidate.is_absolute() and not candidate.resolve().is_relative_to(root):
        raise ValueError("source_outside_root")
    if ".." in Path(relative).parts or ":" in relative or relative.startswith(("/", "\\")):
        raise ValueError("invalid_source_path")
    current = candidate
    while current != root:
        info = current.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, "st_file_attributes", 0) & 0x400:
            raise ValueError("source_link")
        current = current.parent
    with candidate.open("rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise ValueError("source_not_regular")
        if os.name == "nt":
            import ctypes
            import msvcrt
            from ctypes import wintypes

            function = ctypes.windll.kernel32.GetFinalPathNameByHandleW
            function.argtypes = [wintypes.HANDLE, wintypes.LPWSTR, wintypes.DWORD, wintypes.DWORD]
            function.restype = wintypes.DWORD
            buffer = ctypes.create_unicode_buffer(32768)
            size = function(msvcrt.get_osfhandle(handle.fileno()), buffer, len(buffer), 0)
            if not size or size >= len(buffer):
                raise ValueError("source_handle_path")
            final = Path(buffer.value.removeprefix("\\\\?\\")).resolve()
        else:
            final = Path(f"/proc/self/fd/{handle.fileno()}").resolve()
        if not final.is_relative_to(root) or final != candidate.resolve():
            raise ValueError("source_handle_outside_root")
        yield handle


def flag(text: str, *, spot_archive: bool = False) -> bool:
    if spot_archive and text in ("True", "False"):
        return text == "True"
    if text not in ("true", "false"):
        raise ValueError("invalid_boolean")
    return text == "true"


def parse_row(row: list[str], identity: Identity, day: str) -> Trade:
    if len(row) != len(HEADERS[identity.market, identity.feed]):
        raise ValueError("unsupported_schema")
    spot_archive = identity.market == Market.SPOT and identity.profile == Profile.ARCHIVE
    if identity.feed == Feed.RAW:
        event_id, price, qty, quote, timestamp, maker = row[:6]
        decimal_value(quote, 16, positive=True)  # provenance, not authoritative quote sum
        first = last = None
        if identity.market == Market.SPOT:
            flag(row[6], spot_archive=spot_archive)
    else:
        event_id, price, qty, first_text, last_text, timestamp, maker = row[:7]
        first, last = integer_value(first_text), integer_value(last_text)
        if identity.market == Market.SPOT:
            flag(row[7], spot_archive=spot_archive)
    precision = "us" if identity.market == Market.SPOT else "ms"
    time = epoch_us(timestamp, precision)
    if datetime.fromtimestamp(time // 1000000, timezone.utc).date().isoformat() != day:
        raise ValueError("trade_outside_date")
    return Trade(
        identity,
        integer_value(event_id),
        time,
        integer_value(timestamp),
        precision,
        decimal_value(price, positive=True),
        decimal_value(qty, positive=True),
        flag(maker, spot_archive=spot_archive),
        first,
        last,
    )


def zip_trades(
    handle: BinaryIO, identity: Identity, day: str
) -> Generator[tuple[int, Trade], None, None]:
    date.fromisoformat(day)
    if os.fstat(handle.fileno()).st_size > MAX_ZIP:
        raise ValueError("zip_size_limit")
    with zipfile.ZipFile(handle) as archive:
        members = archive.infolist()
        if len(members) != 1:
            raise ValueError("zip_single_csv_required")
        member = members[0]
        name = member.filename
        if (
            PurePosixPath(name).name != name
            or name.startswith(("/", "\\"))
            or any(char in name for char in ("\\", ":"))
            or not name.endswith(".csv")
            or member.is_dir()
            or member.flag_bits & 1
            or stat.S_IFMT(member.external_attr >> 16) not in (0, stat.S_IFREG)
        ):
            raise ValueError("unsafe_zip_member")
        if member.file_size > MAX_EXPANDED or member.file_size > max(1, member.compress_size) * 200:
            raise ValueError("zip_expansion_limit")
        with archive.open(member) as stream:
            total = 0
            ordinal = 0
            first_line = True
            while True:
                line = stream.readline(MAX_LINE + 1)
                if not line:
                    break  # ZipExtFile validates CRC when reaching EOF
                total += len(line)
                if len(line) > MAX_LINE or total > MAX_EXPANDED:
                    raise ValueError("decompressed_byte_limit")
                ordinal += 1
                row = next(csv.reader([line.decode("utf-8").rstrip("\r\n")], strict=True))
                if first_line and tuple(row) == HEADERS[identity.market, identity.feed]:
                    first_line = False
                    continue
                first_line = False
                yield ordinal, parse_row(row, identity, day)


@dataclass(frozen=True)
class Source:
    source_file_id: str
    root: Path
    relative: str
    sha256: str
    size: int
    identity: Identity
    day: str
    complete: tuple[Span, ...]
    excluded: tuple[Span, ...]
    validation_method: str
    evidence_ref: str

    @property
    def schema_id(self) -> str:
        return f"{self.identity.market}-{self.identity.feed}-v1"

    def trades(self) -> Iterator[tuple[int, Trade]]:
        with contained_open(self.root, self.relative) as handle:
            if digest(handle) != self.sha256:
                raise ValueError("source_changed")
            yield from zip_trades(handle, self.identity, self.day)
            if digest(handle) != self.sha256:
                raise ValueError("source_changed")


def catalogue(root: Path) -> list[Source]:
    """Read only operator-controlled sources.json; no recursive disk/research scan."""
    entries = json.loads((root / "sources.json").read_text(encoding="utf-8"))
    if not isinstance(entries, list) or len(entries) > 100:
        raise ValueError("invalid_source_registry")
    sources = []
    for entry in entries:
        if set(entry) != {"file", "market", "feed", "profile", "date", "qualification"}:
            raise ValueError("invalid_source_registry")
        identity = Identity(Market(entry["market"]), Feed(entry["feed"]), Profile(entry["profile"]))
        day = date.fromisoformat(entry["date"])
        with contained_open(root, entry["file"]) as handle:
            sha256 = digest(handle)
            size = os.fstat(handle.fileno()).st_size
            probe = zip_trades(handle, identity, day.isoformat())
            try:
                next(probe)
            except StopIteration:
                raise ValueError("empty_source") from None
            finally:
                probe.close()
        with contained_open(root, entry["qualification"]) as handle:
            qualification = json.load(io.TextIOWrapper(handle, encoding="utf-8"))
        expected = {
            "source_sha256",
            "schema_id",
            "mode",
            "market",
            "feed",
            "date",
            "complete_spans",
            "excluded_spans",
            "validation_method",
            "evidence_ref",
        }
        if set(qualification) != expected or any(
            qualification[k] != v
            for k, v in {
                "source_sha256": sha256,
                "schema_id": f"{identity.market}-{identity.feed}-v1",
                "mode": "historical_research",
                "market": identity.market.value,
                "feed": identity.feed.value,
                "date": day.isoformat(),
            }.items()
        ):
            raise ValueError("qualification_mismatch")
        if not qualification["validation_method"] or not qualification["evidence_ref"]:
            raise ValueError("qualification_evidence_required")
        spans = []
        for key in ("complete_spans", "excluded_spans"):
            values = tuple(
                Span(epoch_us(a, "us"), epoch_us(b, "us", endpoint=True))
                for a, b in qualification[key]
            )
            if len(values) > 1440:
                raise ValueError("qualification_span_limit")
            for span in values:
                for time in (span.start_us, span.end_us - 1):
                    if datetime.fromtimestamp(time // 1000000, timezone.utc).date() != day:
                        raise ValueError("qualification_outside_date")
            spans.append(values)
        source_id = str(uuid5(NAMESPACE_URL, f"{identity}:{day}:{sha256}"))
        sources.append(
            Source(
                source_id,
                root.resolve(),
                entry["file"],
                sha256,
                size,
                identity,
                day.isoformat(),
                spans[0],
                spans[1],
                qualification["validation_method"],
                qualification["evidence_ref"],
            )
        )
    if len({source.source_file_id for source in sources}) != len(sources):
        raise ValueError("duplicate_source_registry")
    return sources
