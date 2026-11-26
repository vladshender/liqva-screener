"""Operator-provisioned catalogue and bounded ZIP-to-canonical adapter. No network."""

from collections.abc import Generator, Iterator
from contextlib import contextmanager
import csv
from dataclasses import dataclass
from datetime import date, datetime, timezone
import hashlib
import json
import os
import sys
from pathlib import Path, PurePosixPath
import stat
import struct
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
MAX_REGISTRY_BYTES = 256 * 1024
MAX_QUALIFICATION_BYTES = 256 * 1024
MAX_ZIP_DIRECTORY = 64 * 1024
MAX_SPANS = 1440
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
        if sys.platform == "win32":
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


def bounded_json(handle: BinaryIO, limit: int) -> object:
    """Bound actual reads as well as the current opened-handle size."""
    if os.fstat(handle.fileno()).st_size > limit:
        raise ValueError("json_byte_limit")
    raw = handle.read(limit + 1)
    if len(raw) > limit:
        raise ValueError("json_byte_limit")
    return json.loads(raw.decode("utf-8"))


def zip_preflight(handle: BinaryIO) -> None:
    """Bound single-disk directory metadata before ZipFile allocates ZipInfo objects.

    Accept ordinary ZIP and fixed ZIP64 end records, one central entry, no
    prepended/trailing data. Extended ZIP64 end records are outside this adapter.
    Payload/CRC/expanded-byte checks remain the streaming parser's responsibility.
    """
    size = os.fstat(handle.fileno()).st_size
    if size > MAX_ZIP:
        raise ValueError("zip_size_limit")
    handle.seek(max(0, size - (65535 + 22)))
    tail = handle.read(65535 + 22)
    index = tail.rfind(b"PK\x05\x06")
    if index < 0 or len(tail) - index < 22:
        raise zipfile.BadZipFile("missing end record")
    _, disk, cd_disk, count_disk, count, cd_size, cd_offset, comment = struct.unpack_from(
        "<4s4H2LH", tail, index
    )
    end_offset = size - len(tail) + index
    if index + 22 + comment != len(tail) or disk or cd_disk:
        raise ValueError("zip_metadata_limit")
    metadata_start = end_offset
    if end_offset >= 20:
        handle.seek(end_offset - 20)
        locator = handle.read(20)
        if locator[:4] == b"PK\x06\x07":
            _, zip64_disk, zip64_offset, disks = struct.unpack("<4sLQL", locator)
            if zip64_disk or disks != 1 or zip64_offset + 56 != end_offset - 20:
                raise ValueError("zip_metadata_limit")
            handle.seek(zip64_offset)
            record = handle.read(56)
            if len(record) != 56:
                raise zipfile.BadZipFile("short ZIP64 record")
            signature, record_size, _, _, disk64, cd_disk64, n_disk, n, length, offset = (
                struct.unpack("<4sQ2H2L4Q", record)
            )
            if signature != b"PK\x06\x06" or record_size != 44 or disk64 or cd_disk64:
                raise ValueError("zip_metadata_limit")
            if any(
                old != sentinel and old != new
                for old, sentinel, new in (
                    (count_disk, 65535, n_disk),
                    (count, 65535, n),
                    (cd_size, 0xFFFFFFFF, length),
                    (cd_offset, 0xFFFFFFFF, offset),
                )
            ):
                raise ValueError("zip_metadata_limit")
            count_disk, count, cd_size, cd_offset = n_disk, n, length, offset
            metadata_start = zip64_offset
    if count_disk != 1 or count != 1:
        raise ValueError("zip_single_csv_required")
    if not 46 <= cd_size <= MAX_ZIP_DIRECTORY or cd_offset + cd_size != metadata_start:
        raise ValueError("zip_metadata_limit")
    handle.seek(cd_offset)
    header = handle.read(46)
    if len(header) != 46 or header[:4] != b"PK\x01\x02":
        raise zipfile.BadZipFile("invalid central directory")
    if struct.unpack_from("<H", header, 34)[0] or struct.unpack_from("<L", header, 42)[0]:
        raise ValueError("zip_metadata_limit")
    name_size, extra_size, comment_size = struct.unpack_from("<3H", header, 28)
    if 46 + name_size + extra_size + comment_size != cd_size:
        raise ValueError("zip_metadata_limit")
    handle.seek(0)
    if handle.read(4) != b"PK\x03\x04":
        raise zipfile.BadZipFile("invalid local header")
    handle.seek(0)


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
    zip_preflight(handle)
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
            zip_preflight(handle)
            if digest(handle) != self.sha256:
                raise ValueError("source_changed")
            yield from zip_trades(handle, self.identity, self.day)
            if digest(handle) != self.sha256:
                raise ValueError("source_changed")


def catalogue(root: Path) -> list[Source]:
    """Read only operator-controlled sources.json; no recursive disk/research scan."""
    with contained_open(root, "sources.json") as handle:
        entries = bounded_json(handle, MAX_REGISTRY_BYTES)
    if not isinstance(entries, list) or len(entries) > 100:
        raise ValueError("invalid_source_registry")
    sources = []
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) != {
            "file",
            "market",
            "feed",
            "profile",
            "date",
            "qualification",
        }:
            raise ValueError("invalid_source_registry")
        identity = Identity(Market(entry["market"]), Feed(entry["feed"]), Profile(entry["profile"]))
        day = date.fromisoformat(entry["date"])
        with contained_open(root, entry["file"]) as handle:
            zip_preflight(handle)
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
            qualification = bounded_json(handle, MAX_QUALIFICATION_BYTES)
        if not isinstance(qualification, dict):
            raise ValueError("qualification_mismatch")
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
            raw_spans = qualification[key]
            if not isinstance(raw_spans, list) or len(raw_spans) > MAX_SPANS:
                raise ValueError("qualification_span_limit")
            values = tuple(
                Span(epoch_us(a, "us"), epoch_us(b, "us", endpoint=True)) for a, b in raw_spans
            )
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
